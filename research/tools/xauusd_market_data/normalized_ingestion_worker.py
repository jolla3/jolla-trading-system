#!/usr/bin/env python3
"""Finite, single-writer normalized XAUUSD research ingestion worker.

This process consumes only the immutable SQLite catalogue/archive interfaces.
It does not invoke raw ingestion, initialize/migrate DuckDB, reconcile source
state, or perform any LIVE terminal/collector operation.
"""

from __future__ import annotations

import argparse
import json
import stat
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import duckdb

import catalogue_snapshot as csv_catalogue
import json_snapshot_storage as json_storage
import publish_snapshots as publisher
import selection_manifest as selection
from clock_samples_storage import (
    ClockManifestEpochChangedError,
    ClockManifestScopeError,
    ClockSampleSequenceError,
)
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    EXPECTED_MODE,
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
)
from duckdb_writer_lock import locked_duckdb_connection
from manifest_history_storage import get_verified_xauusd_manifest_scope
from normalized_store_schema import (
    SCHEMA_VERSION,
    NormalizedStoreSchemaError,
    preflight_normalized_store,
    require_existing_database_file,
)
from source_admission import (
    AdmissionAction,
    SourceAdmissionStateError,
    SourcePathKey,
    apply_snapshot,
    read_source_path_state,
)
from source_family_dispatch import write_source_family_facts


EXIT_COMPLETE = 0
EXIT_INTEGRITY = 1
EXIT_RETRYABLE = 2
EXIT_FATAL = 3
MAX_FAILURE_SAMPLES = 20


@dataclass(frozen=True)
class WorkerConfig:
    catalogue_path: Path
    archive_root: Path
    database_path: Path
    selection_manifest_path: Path | None = None
    plan_only: bool = False
    full_catalogue: bool = False


@dataclass(frozen=True)
class WorkerResult:
    summary: Mapping[str, Any]
    exit_code: int


def _base_summary() -> dict[str, Any]:
    return {
        "scope": {
            "account_mode": EXPECTED_MODE,
            "server": EXPECTED_SERVER,
            "symbol": EXPECTED_SYMBOL,
        },
        "schema_version": None,
        "csv": {
            "pages": 0,
            "candidates": 0,
            "actions": {action.value: 0 for action in AdmissionAction},
            "complete": False,
            "stopped_reason": None,
        },
        "json": {
            "pages": 0,
            "candidates": 0,
            "inserted": 0,
            "noop": 0,
            "complete": False,
            "stopped_reason": None,
        },
        "quarantined": 0,
        "already_quarantined": 0,
        "blocked": 0,
        "dependency_blocked": 0,
        "deferred": 0,
        "retryable_failures": 0,
        "integrity_failures": 0,
        "fatal_failures": 0,
        "failure_samples": [],
        "elapsed_ms": 0,
        "not_global_snapshot": True,
        "plan_only": False,
        "selection_manifest": None,
        "exit_status": EXIT_FATAL,
    }


def _sample_failure(
    summary: dict[str, Any],
    *,
    stream: str,
    category: str,
    detail: str,
    candidate: str | None = None,
) -> None:
    item: dict[str, str] = {
        "stream": stream,
        "category": category,
        "detail": str(detail)[:1000],
    }
    if candidate is not None:
        item["candidate"] = candidate
    samples = summary["failure_samples"]
    if len(samples) < MAX_FAILURE_SAMPLES:
        samples.append(item)
    location = f" candidate={candidate}" if candidate else ""
    print(
        f"normalized-ingestion-worker stream={stream} category={category}{location}: {detail}",
        file=sys.stderr,
    )


def _record_integrity(
    summary: dict[str, Any],
    *,
    stream: str,
    detail: str,
    candidate: str | None = None,
) -> None:
    summary["integrity_failures"] += 1
    _sample_failure(
        summary,
        stream=stream,
        category="INTEGRITY",
        detail=detail,
        candidate=candidate,
    )


def _record_retryable(
    summary: dict[str, Any],
    *,
    stream: str,
    detail: str,
    candidate: str | None = None,
) -> None:
    summary["retryable_failures"] += 1
    _sample_failure(
        summary,
        stream=stream,
        category="RETRYABLE",
        detail=detail,
        candidate=candidate,
    )


def _record_fatal(
    summary: dict[str, Any],
    *,
    stream: str,
    detail: str,
    candidate: str | None = None,
) -> None:
    summary["fatal_failures"] += 1
    _sample_failure(
        summary,
        stream=stream,
        category="FATAL",
        detail=detail,
        candidate=candidate,
    )


def _candidate_name(key: SourcePathKey) -> str:
    return f"{key.run_id}/{key.source_relative_path}"


def _validate_input_paths(config: WorkerConfig) -> tuple[Path, Path, Path]:
    if not isinstance(config, WorkerConfig):
        raise TypeError("config must be a WorkerConfig")

    catalogue_path = Path(config.catalogue_path).expanduser()
    archive_root = Path(config.archive_root).expanduser()
    database_path = Path(config.database_path).expanduser()

    try:
        catalogue_stat = catalogue_path.lstat()
    except OSError as exc:
        raise ValueError(f"catalogue path cannot be inspected: {catalogue_path}: {exc}") from exc
    if stat.S_ISLNK(catalogue_stat.st_mode) or not stat.S_ISREG(catalogue_stat.st_mode):
        raise ValueError("catalogue must be an existing regular non-symlink file")

    try:
        archive_stat = archive_root.lstat()
    except OSError as exc:
        raise ValueError(f"archive root cannot be inspected: {archive_root}: {exc}") from exc
    if stat.S_ISLNK(archive_stat.st_mode) or not stat.S_ISDIR(archive_stat.st_mode):
        raise ValueError("archive root must be an existing non-symlink directory")

    # This guard runs before locked_duckdb_connection (and therefore before
    # duckdb.connect), so an absent DB cannot be created accidentally.
    existing_database = require_existing_database_file(database_path)
    return (
        catalogue_path.resolve(strict=True),
        archive_root.resolve(strict=True),
        existing_database,
    )


def _call_hook(hooks: Any, name: str, *args: Any) -> None:
    """Internal test seam. No CLI flag or environment failpoint is exposed."""
    if hooks is None:
        return
    callback = getattr(hooks, name, None)
    if callback is not None:
        callback(*args)


def _run_csv_stream(
    db: duckdb.DuckDBPyConnection,
    *,
    catalogue_path: Path,
    archive_root: Path,
    summary: dict[str, Any],
    hooks: Any = None,
    selected: selection.ResolvedSelection | None = None,
) -> bool:
    """Run the bounded CSV keyset sweep; return False only for a fatal stop."""
    cursor = None
    previous_run_id: str | None = None
    current_run_id: str | None = None
    current_manifest_gate = False

    # Selection resolution has already established the exact catalogue
    # identities and archive descriptors for every selected object.  Do not
    # page the global inventory here: inventory-page validation is deliberately
    # strict and an unrelated catalogue path must not participate in a bounded
    # run.  Full-catalogue mode retains the global keyset sweep below.
    bounded_page = (
        csv_catalogue.SourcePathInventoryPage(
            tuple(item.key for item in selected.csv), None, False
        )
        if selected is not None
        else None
    )

    while True:
        try:
            if bounded_page is not None:
                page = bounded_page
                bounded_page = None
            else:
                page = csv_catalogue.read_source_path_inventory_page(
                    catalogue_path,
                    after=cursor,
                )
        except csv_catalogue.CatalogueUnavailableError as exc:
            summary["csv"]["stopped_reason"] = "CATALOGUE_UNAVAILABLE"
            _record_retryable(summary, stream="csv", detail=str(exc))
            return True
        except csv_catalogue.CatalogueIntegrityError as exc:
            summary["csv"]["stopped_reason"] = "CATALOGUE_INTEGRITY"
            _record_integrity(summary, stream="csv", detail=str(exc))
            return True
        except csv_catalogue.CatalogueSnapshotError as exc:
            summary["csv"]["stopped_reason"] = "CATALOGUE_ERROR"
            _record_integrity(summary, stream="csv", detail=str(exc))
            return True
        except Exception as exc:
            summary["csv"]["stopped_reason"] = "UNEXPECTED_PAGE_ERROR"
            _record_fatal(summary, stream="csv", detail=f"{type(exc).__name__}: {exc}")
            return False

        summary["csv"]["pages"] += 1
        for key in page.keys:
            if selected is not None and key not in selected.csv_keys:
                continue
            summary["csv"]["candidates"] += 1
            candidate = _candidate_name(key)

            if current_run_id is None or key.run_id != current_run_id:
                if previous_run_id is not None and key.run_id <= previous_run_id:
                    summary["csv"]["stopped_reason"] = "RUN_ID_ORDER_REGRESSION"
                    _record_integrity(
                        summary,
                        stream="csv",
                        detail="CSV inventory run IDs are not strictly monotonic across candidates/pages",
                        candidate=candidate,
                    )
                    return True
                previous_run_id = key.run_id
                current_run_id = key.run_id
                current_manifest_gate = False

            try:
                state = read_source_path_state(db, key)
            except SourceAdmissionStateError as exc:
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"persisted admission state is inconsistent; no repair attempted: {exc}",
                    candidate=candidate,
                )
                continue
            except Exception as exc:
                _record_fatal(
                    summary,
                    stream="csv",
                    detail=f"cannot read source admission state: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["csv"]["stopped_reason"] = "ADMISSION_STATE_READ_FAILURE"
                return False

            if state.state == "QUARANTINED":
                summary["blocked"] += 1
                summary["quarantined"] += 1
                summary["already_quarantined"] += 1
                summary["csv"]["actions"][AdmissionAction.BLOCKED.value] += 1
                _record_integrity(
                    summary,
                    stream="csv",
                    detail="source path is persistently quarantined; reconciliation remains operator-controlled",
                    candidate=candidate,
                )
                continue
            if state.state not in {"UNSEEN", "ACTIVE"}:
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"unsupported persisted source state {state.state!r}",
                    candidate=candidate,
                )
                continue

            if key.source_namespace == CLOCK_SAMPLE_SOURCE_NAMESPACE and not current_manifest_gate:
                summary["blocked"] += 1
                summary["dependency_blocked"] += 1
                _record_retryable(
                    summary,
                    stream="csv",
                    detail="clock candidate blocked because this run has no current verified manifest admitted earlier in this sweep",
                    candidate=candidate,
                )
                continue

            try:
                bundle = csv_catalogue.build_path_snapshot(
                    catalogue_path,
                    archive_root,
                    key,
                    state.checkpoint,
                )
            except csv_catalogue.CatalogueIntegrityError as exc:
                try:
                    result = csv_catalogue.apply_catalogue_integrity_failure(
                        db,
                        key,
                        error=exc,
                        decision_id=str(uuid.uuid4()),
                    )
                except Exception as persist_exc:
                    _record_fatal(
                        summary,
                        stream="csv",
                        detail=(
                            "failed to persist typed catalogue-integrity quarantine: "
                            f"{type(persist_exc).__name__}: {persist_exc}"
                        ),
                        candidate=candidate,
                    )
                    summary["csv"]["stopped_reason"] = "QUARANTINE_WRITE_FAILURE"
                    return False
                summary["csv"]["actions"][result.action.value] += 1
                summary["quarantined"] += 1
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"{exc.reason_code}: {exc.detail}",
                    candidate=candidate,
                )
                continue
            except csv_catalogue.CatalogueUnavailableError as exc:
                _record_retryable(
                    summary,
                    stream="csv",
                    detail=str(exc),
                    candidate=candidate,
                )
                continue
            except csv_catalogue.CatalogueSnapshotError as exc:
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=str(exc),
                    candidate=candidate,
                )
                continue
            except Exception as exc:
                _record_fatal(
                    summary,
                    stream="csv",
                    detail=f"snapshot verification failed unexpectedly: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["csv"]["stopped_reason"] = "SNAPSHOT_BUILD_FAILURE"
                return False

            if selected is not None:
                chosen = next(item for item in selected.csv if item.key == key)
                if (
                    bundle.snapshot.head.source_object_id != chosen.object_id
                    or bundle.snapshot.head.sha256 != chosen.sha256
                    or bundle.snapshot.head.original_size != chosen.original_size
                    or bundle.verified_tick_source.archive_relative_path != chosen.archive_path
                ):
                    summary["csv"]["stopped_reason"] = "SELECTION_STALE"
                    _record_integrity(
                        summary,
                        stream="csv",
                        detail="selected object is no longer the current catalogue head",
                        candidate=candidate,
                    )
                    return False

            def fact_writer(connection, context):
                written = write_source_family_facts(connection, context)
                _call_hook(hooks, "after_csv_fact_write", key, context, written)
                return written

            try:
                result = apply_snapshot(
                    db,
                    key,
                    bundle.snapshot,
                    exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
                    accepted_prefix_sha256=bundle.accepted_prefix_sha256,
                    decision_id=str(uuid.uuid4()),
                    verified_source=bundle.verified_tick_source,
                    write_facts=fact_writer,
                )
            except ClockManifestScopeError as exc:
                summary["blocked"] += 1
                summary["dependency_blocked"] += 1
                _record_retryable(
                    summary,
                    stream="csv",
                    detail=f"clock writer's in-transaction manifest guard blocked admission: {exc}",
                    candidate=candidate,
                )
                continue
            except (ClockManifestEpochChangedError, ClockSampleSequenceError) as exc:
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"clock binding/sequence policy conflict requires operator review: {exc}",
                    candidate=candidate,
                )
                continue
            except SourceAdmissionStateError as exc:
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"admission state conflict; no repair attempted: {exc}",
                    candidate=candidate,
                )
                continue
            except Exception as exc:
                _record_fatal(
                    summary,
                    stream="csv",
                    detail=f"admission transaction failed unexpectedly: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["csv"]["stopped_reason"] = "ADMISSION_WRITE_FAILURE"
                return False

            summary["csv"]["actions"][result.action.value] += 1
            if result.action == AdmissionAction.QUARANTINE:
                summary["quarantined"] += 1
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"{result.reason_code}: {result.detail}",
                    candidate=candidate,
                )
            elif result.action == AdmissionAction.BLOCKED:
                summary["blocked"] += 1
                summary["quarantined"] += 1
                summary["already_quarantined"] += 1
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"{result.reason_code}: {result.detail}",
                    candidate=candidate,
                )
            elif result.action == AdmissionAction.DEFER:
                summary["deferred"] += 1
                _record_retryable(
                    summary,
                    stream="csv",
                    detail=f"{result.reason_code}: {result.detail}",
                    candidate=candidate,
                )
            elif result.action == AdmissionAction.REJECTED_SCOPE:
                _record_integrity(
                    summary,
                    stream="csv",
                    detail=f"{result.reason_code}: {result.detail}",
                    candidate=candidate,
                )

            if key.source_namespace == MANIFEST_HISTORY_SOURCE_NAMESPACE:
                current_manifest_gate = False
                if result.action in {
                    AdmissionAction.BASELINE,
                    AdmissionAction.APPEND,
                    AdmissionAction.NOOP,
                } and result.source_epoch_id:
                    try:
                        scope = get_verified_xauusd_manifest_scope(db, key.run_id)
                    except Exception as exc:
                        _record_fatal(
                            summary,
                            stream="csv",
                            detail=f"cannot verify manifest projection: {type(exc).__name__}: {exc}",
                            candidate=candidate,
                        )
                        summary["csv"]["stopped_reason"] = "MANIFEST_GATE_READ_FAILURE"
                        return False
                    current_manifest_gate = (
                        scope is not None
                        and scope.source_epoch_id == result.source_epoch_id
                    )

            if result.action in {
                AdmissionAction.BASELINE,
                AdmissionAction.APPEND,
                AdmissionAction.NOOP,
            }:
                try:
                    _call_hook(hooks, "after_csv_commit", key, result)
                except Exception as exc:
                    _record_fatal(
                        summary,
                        stream="csv",
                        detail=f"post-commit test hook failed: {type(exc).__name__}: {exc}",
                        candidate=candidate,
                    )
                    summary["csv"]["stopped_reason"] = "POST_COMMIT_HOOK_FAILURE"
                    return False

        if not page.has_more:
            summary["csv"]["complete"] = True
            return True
        if page.next_cursor is None:
            summary["csv"]["stopped_reason"] = "MISSING_NEXT_CURSOR"
            _record_fatal(
                summary,
                stream="csv",
                detail="inventory page claims more rows but supplied no trustworthy next cursor",
            )
            return False
        cursor = page.next_cursor


def _rollback_json_transaction(db: duckdb.DuckDBPyConnection) -> None:
    try:
        db.execute("ROLLBACK")
    except Exception as exc:
        raise RuntimeError(
            f"JSON DuckDB rollback failed; transaction outcome cannot be trusted: {exc}"
        ) from exc


def _run_json_stream(
    db: duckdb.DuckDBPyConnection,
    *,
    catalogue_path: Path,
    archive_root: Path,
    summary: dict[str, Any],
    hooks: Any = None,
    selected: selection.ResolvedSelection | None = None,
) -> bool:
    """Run the bounded JSON sweep; return False only for a fatal stop."""
    cursor: tuple[str, str] | None = None
    schema_validator = None

    while True:
        try:
            page = json_storage.read_catalogued_snapshot_page(
                catalogue_path,
                after=cursor,
            )
        except json_storage.SnapshotCatalogueUnavailableError as exc:
            summary["json"]["stopped_reason"] = "CATALOGUE_UNAVAILABLE"
            _record_retryable(summary, stream="json", detail=str(exc))
            return True
        except json_storage.SnapshotLineageError as exc:
            summary["json"]["stopped_reason"] = "CATALOGUE_INTEGRITY"
            _record_integrity(summary, stream="json", detail=str(exc))
            return True
        except Exception as exc:
            summary["json"]["stopped_reason"] = "UNEXPECTED_PAGE_ERROR"
            _record_fatal(summary, stream="json", detail=f"{type(exc).__name__}: {exc}")
            return False

        summary["json"]["pages"] += 1
        for row in page.rows:
            if selected is not None and row.snapshot_object_id not in selected.json_ids:
                continue
            summary["json"]["candidates"] += 1
            if selected is not None:
                chosen = next(item for item in selected.json if item.row.snapshot_object_id == row.snapshot_object_id)
                if row != chosen.row:
                    summary["json"]["stopped_reason"] = "SELECTION_STALE"
                    _record_integrity(
                        summary,
                        stream="json",
                        detail="selected snapshot catalogue identity changed",
                        candidate=row.snapshot_object_id,
                    )
                    return False
            candidate = row.snapshot_id
            try:
                if schema_validator is None:
                    schema_validator = publisher.load_schema_validator(
                        publisher.DEFAULT_SCHEMA_PATH
                    )
                projection = json_storage.build_snapshot_projection(
                    archive_root,
                    row,
                    validate_schema=schema_validator,
                )
            except (
                json_storage.SnapshotCatalogueUnavailableError,
                json_storage.SnapshotArchiveUnavailableError,
            ) as exc:
                _record_retryable(
                    summary,
                    stream="json",
                    detail=str(exc),
                    candidate=candidate,
                )
                continue
            except json_storage.SnapshotLineageError as exc:
                _record_integrity(
                    summary,
                    stream="json",
                    detail=str(exc),
                    candidate=candidate,
                )
                continue
            except publisher.HandoffError as exc:
                _record_integrity(
                    summary,
                    stream="json",
                    detail=str(exc),
                    candidate=candidate,
                )
                continue
            except Exception as exc:
                _record_fatal(
                    summary,
                    stream="json",
                    detail=f"projection build failed unexpectedly: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["json"]["stopped_reason"] = "PROJECTION_BUILD_FAILURE"
                return False

            try:
                db.execute("BEGIN TRANSACTION")
            except Exception as exc:
                _record_fatal(
                    summary,
                    stream="json",
                    detail=f"cannot begin JSON parent/child transaction: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["json"]["stopped_reason"] = "TRANSACTION_BEGIN_FAILURE"
                return False

            try:
                write_result = json_storage.write_snapshot_projection(db, projection)
                _call_hook(hooks, "before_json_commit", row, write_result)
            except json_storage.SnapshotLineageError as exc:
                try:
                    _rollback_json_transaction(db)
                except Exception as rollback_exc:
                    _record_fatal(
                        summary,
                        stream="json",
                        detail=str(rollback_exc),
                        candidate=candidate,
                    )
                    summary["json"]["stopped_reason"] = "ROLLBACK_FAILURE"
                    return False
                _record_integrity(
                    summary,
                    stream="json",
                    detail=str(exc),
                    candidate=candidate,
                )
                continue
            except Exception as exc:
                try:
                    _rollback_json_transaction(db)
                except Exception as rollback_exc:
                    _record_fatal(
                        summary,
                        stream="json",
                        detail=str(rollback_exc),
                        candidate=candidate,
                    )
                    summary["json"]["stopped_reason"] = "ROLLBACK_FAILURE"
                    return False
                _record_fatal(
                    summary,
                    stream="json",
                    detail=f"JSON write/commit preparation failed: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["json"]["stopped_reason"] = "WRITE_FAILURE"
                return False

            try:
                db.execute("COMMIT")
            except Exception as exc:
                # COMMIT may have reached durable storage before the client saw
                # the error. Stop the entire process and never retry in-process.
                try:
                    _rollback_json_transaction(db)
                except Exception:
                    pass
                _record_fatal(
                    summary,
                    stream="json",
                    detail=f"JSON COMMIT outcome is unknown: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["json"]["stopped_reason"] = "COMMIT_OUTCOME_UNKNOWN"
                return False

            try:
                _call_hook(hooks, "after_json_commit", row, write_result)
            except Exception as exc:
                _record_fatal(
                    summary,
                    stream="json",
                    detail=f"post-commit test hook failed: {type(exc).__name__}: {exc}",
                    candidate=candidate,
                )
                summary["json"]["stopped_reason"] = "POST_COMMIT_HOOK_FAILURE"
                return False

            if write_result.status == "INSERTED":
                summary["json"]["inserted"] += 1
            elif write_result.status == "NOOP":
                summary["json"]["noop"] += 1
            else:
                _record_fatal(
                    summary,
                    stream="json",
                    detail=f"JSON writer returned unknown status {write_result.status!r}",
                    candidate=candidate,
                )
                summary["json"]["stopped_reason"] = "UNKNOWN_WRITE_STATUS"
                return False

        if not page.has_more:
            summary["json"]["complete"] = True
            return True
        if page.next_cursor is None:
            summary["json"]["stopped_reason"] = "MISSING_NEXT_CURSOR"
            _record_fatal(
                summary,
                stream="json",
                detail="JSON catalogue page claims more rows but supplied no trustworthy next cursor",
            )
            return False
        cursor = page.next_cursor


def _exit_code(summary: Mapping[str, Any]) -> int:
    if summary["fatal_failures"]:
        return EXIT_FATAL
    if summary["integrity_failures"]:
        return EXIT_INTEGRITY
    if (
        summary["retryable_failures"]
        or summary["deferred"]
        or summary["dependency_blocked"]
    ):
        return EXIT_RETRYABLE
    if not summary["csv"]["complete"] or not summary["json"]["complete"]:
        return EXIT_RETRYABLE
    return EXIT_COMPLETE


def run_worker(config: WorkerConfig, *, hooks: Any = None) -> WorkerResult:
    """Execute one finite CSV-then-JSON sweep against an existing schema-v2 DB.

    Hooks are an internal test-only seam used to kill subprocesses on exact
    transaction boundaries. No environment-variable or CLI failpoint exists.
    """
    summary = _base_summary()
    summary["plan_only"] = bool(config.plan_only)
    started = time.monotonic()

    try:
        catalogue_path, archive_root, database_path = _validate_input_paths(config)
        if config.selection_manifest_path is None and not config.full_catalogue:
            raise ValueError(
                "one explicit selection manifest is required; use --full-catalogue for a complete sweep"
            )
        if config.selection_manifest_path is not None and config.full_catalogue:
            raise ValueError("--selection-manifest and --full-catalogue are mutually exclusive")

        selected = None
        if config.selection_manifest_path is not None:
            selected = selection.resolve_selection(
                config.selection_manifest_path,
                catalogue_path=catalogue_path,
                archive_root=archive_root,
            )
            summary["selection_manifest"] = str(Path(config.selection_manifest_path).expanduser().resolve())

        if config.plan_only:
            db = duckdb.connect(str(database_path), read_only=True)
            try:
                schema_info = preflight_normalized_store(db)
                summary["schema_version"] = schema_info.schema_version
                if selected is None:
                    raise ValueError("--plan-only requires --selection-manifest")
                selection.validate_csv_admission_without_writes(
                    selected, db, catalogue_path, archive_root
                )
                summary["csv"]["candidates"] = len(selected.csv)
                summary["csv"]["pages"] = 1
                summary["csv"]["complete"] = True
                summary["json"]["candidates"] = len(selected.json)
                summary["json"]["pages"] = 1
                summary["json"]["complete"] = True
            finally:
                db.close()
        else:
            with locked_duckdb_connection(database_path) as db:
                schema_info = preflight_normalized_store(db)
                summary["schema_version"] = schema_info.schema_version

                if not _run_csv_stream(
                    db,
                    catalogue_path=catalogue_path,
                    archive_root=archive_root,
                    summary=summary,
                    hooks=hooks,
                    selected=selected,
                ):
                    result = WorkerResult(summary=summary, exit_code=EXIT_FATAL)
                    summary["elapsed_ms"] = round((time.monotonic() - started) * 1000)
                    summary["exit_status"] = result.exit_code
                    return result

                _run_json_stream(
                    db,
                    catalogue_path=catalogue_path,
                    archive_root=archive_root,
                    summary=summary,
                    hooks=hooks,
                    selected=selected,
                )
    except (ValueError, NormalizedStoreSchemaError, OSError, duckdb.Error) as exc:
        _record_fatal(
            summary,
            stream="startup",
            detail=f"{type(exc).__name__}: {exc}",
        )
    except Exception as exc:
        _record_fatal(
            summary,
            stream="worker",
            detail=f"unexpected worker failure: {type(exc).__name__}: {exc}",
        )

    summary["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    code = _exit_code(summary)
    summary["exit_status"] = code
    return WorkerResult(summary=summary, exit_code=code)


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "One-shot normalized research ingestion for exact LIVE / "
            "HFMarketsKE-Live2 / XAUUSD only."
        )
    )
    parser.add_argument("--catalogue", required=True, type=Path)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--database", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selection-manifest", type=Path)
    mode.add_argument(
        "--full-catalogue",
        action="store_true",
        help="explicitly authorize the complete catalogue sweep",
    )
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="resolve and admit the selection read-only; requires --selection-manifest",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _argument_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code == 0:
            return 0
        summary = _base_summary()
        summary["fatal_failures"] = 1
        summary["failure_samples"].append({
            "stream": "cli",
            "category": "FATAL",
            "detail": "all three explicit paths are required; no default paths exist",
        })
        summary["exit_status"] = EXIT_FATAL
        print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
        return EXIT_FATAL

    result = run_worker(
        WorkerConfig(
            catalogue_path=args.catalogue,
            archive_root=args.archive_root,
            database_path=args.database,
            selection_manifest_path=args.selection_manifest,
            plan_only=args.plan_only,
            full_catalogue=args.full_catalogue,
        )
    )
    print(json.dumps(result.summary, sort_keys=True, separators=(",", ":")))
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
