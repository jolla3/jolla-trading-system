#!/usr/bin/env python3
"""Synthetic-first, manifest-bound operational profile for the HFM LIVE XAUUSD tick writer.

This program never opens a production research.duckdb path. Real-source runs
read SQLite/archive inputs only and create every DuckDB/export/spill artifact
inside a temporary directory beneath an explicitly supplied scratch root.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Sequence

import duckdb

from archive_catalogue import safe_join, source_object_id
from catalogue_snapshot import build_path_snapshot
from duckdb_writer_lock import locked_duckdb_connection
from source_admission import AdmissionAction, SourcePathKey, initialize_state, apply_snapshot
from tick_archive_writer import TickArchiveWriteStats, write_tick_archive_facts
from tick_fact_storage import TICK_V1_HEADERS, initialize_tick_fact_schema, tick_header_fingerprint


ACCOUNT_MODE = "LIVE"
SERVER = "HFMarketsKE-Live2"
SYMBOL = "XAUUSD"
NAMESPACE = "hfm-mt5-ticks-v1"
DUCKDB_VERSION = "2.0.0"
THREADS = 2
MEMORY_LIMIT = "4GB"
APPENDER_BATCH_SIZE = 4096
RSS_GUARD_BYTES = 8 * 1024**3
REAL_REPETITIONS = 3
MANIFEST_SCHEMA_VERSION = 1
TICK_PATH_PATTERN = re.compile(r"(?:.*/)?ticks_XAUUSD_[A-Za-z0-9_.-]+\.csv\Z", re.ASCII)


class ProfileError(RuntimeError):
    """The operational profile cannot continue without weakening its evidence."""


@dataclass(frozen=True)
class CatalogueHead:
    key: SourcePathKey
    head_sha256: str
    head_source_object_id: str
    head_size: int
    observation_count: int


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _file_bytes(path: Path) -> int:
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


def _database_sizes(database_path: Path) -> dict[str, int]:
    return {
        "database_bytes": _file_bytes(database_path),
        "wal_bytes": _file_bytes(Path(str(database_path) + ".wal")),
        "writer_lock_sidecar_bytes": _file_bytes(
            Path(str(database_path) + ".writer.lock")
        ),
    }


def _tree_bytes(root: Path) -> int:
    total = 0
    if not root.exists():
        return 0
    for current, _directories, files in os.walk(root):
        for name in files:
            path = Path(current) / name
            try:
                if path.is_file() and not path.is_symlink():
                    total += path.stat().st_size
            except FileNotFoundError:
                raise ProfileError(f"temporary file disappeared during size scan: {path}")
    return total


def _peak_rss_bytes() -> int:
    """Linux process high-water RSS, not host-wide memory usage."""
    status = Path("/proc/self/status")
    if not status.is_file():
        raise ProfileError("Linux /proc/self/status is required for the P1 RSS guard")
    for line in status.read_text(encoding="ascii").splitlines():
        if line.startswith("VmHWM:"):
            fields = line.split()
            if len(fields) >= 2 and fields[1].isdigit():
                return int(fields[1]) * 1024
    raise ProfileError("VmHWM is unavailable; refusing an unmeasured memory run")


def _enforce_rss_guard() -> int:
    peak = _peak_rss_bytes()
    if peak >= RSS_GUARD_BYTES:
        raise ProfileError(
            f"process peak RSS reached the 8 GiB abort ceiling: {peak} bytes"
        )
    return peak


def _mount_filesystem(path: Path) -> tuple[str, str]:
    target = path.resolve(strict=True)
    mountinfo = Path("/proc/self/mountinfo")
    if not mountinfo.is_file():
        raise ProfileError("Linux /proc/self/mountinfo is required")
    candidates: list[tuple[int, str, str]] = []
    for line in mountinfo.read_text(encoding="utf-8").splitlines():
        before, separator, after = line.partition(" - ")
        if not separator:
            continue
        left = before.split()
        right = after.split()
        if len(left) < 5 or not right:
            continue
        mount_point = (
            left[4]
            .replace("\\040", " ")
            .replace("\\011", "\t")
            .replace("\\134", "\\")
        )
        mount_path = Path(mount_point)
        try:
            target.relative_to(mount_path)
        except ValueError:
            continue
        candidates.append((len(str(mount_path)), right[0], str(mount_path)))
    if not candidates:
        raise ProfileError(f"cannot identify filesystem mounted beneath {target}")
    _length, filesystem, mount_point = max(candidates)
    return filesystem, mount_point


def _require_ext4_scratch_root(path: Path) -> tuple[Path, str, str]:
    expanded = path.expanduser()
    if expanded.is_symlink():
        raise ProfileError("scratch root must not be a symlink")
    try:
        resolved = expanded.resolve(strict=True)
    except OSError as exc:
        raise ProfileError(f"scratch root must already exist: {path}: {exc}") from exc
    if not resolved.is_dir():
        raise ProfileError(f"scratch root is not a directory: {resolved}")
    filesystem, mount_point = _mount_filesystem(resolved)
    if filesystem != "ext4":
        raise ProfileError(
            f"P1 profile scratch root must be on local ext4; found {filesystem} at {mount_point}"
        )
    return resolved, filesystem, mount_point


def _read_catalogue_heads(catalogue_path: Path) -> list[CatalogueHead]:
    if catalogue_path.is_symlink() or not catalogue_path.is_file():
        raise ProfileError("SQLite catalogue must be an existing regular non-symlink file")
    resolved = catalogue_path.expanduser().resolve(strict=True)
    uri = f"{resolved.as_uri()}?mode=ro"
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=2.0, isolation_level=None)
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        required = {
            "runs": {"run_id", "account_mode", "server"},
            "source_path_heads": {
                "run_id", "relative_path", "head_sha256",
                "head_source_object_id", "head_size", "observation_count",
            },
        }
        for table, expected in required.items():
            columns = {
                row[1] for row in connection.execute(f"PRAGMA table_info({table})")
            }
            if not expected.issubset(columns):
                raise ProfileError(
                    f"catalogue table {table!r} lacks required columns: "
                    f"{sorted(expected - columns)}"
                )

        rows = connection.execute(
            """
            SELECT
                r.run_id,
                r.account_mode,
                r.server,
                h.relative_path,
                h.head_sha256,
                h.head_source_object_id,
                h.head_size,
                h.observation_count
            FROM runs AS r
            JOIN source_path_heads AS h ON h.run_id=r.run_id
            WHERE r.account_mode=? AND r.server=?
            ORDER BY r.run_id, h.relative_path
            """,
            (ACCOUNT_MODE, SERVER),
        ).fetchall()
        heads: list[CatalogueHead] = []
        for (
            run_id,
            account_mode,
            server,
            relative_path,
            head_sha256,
            head_source_object_id,
            head_size,
            observation_count,
        ) in rows:
            if not isinstance(relative_path, str):
                raise ProfileError("catalogue contains a non-text source path")
            if "ticks_XAUUSD_" not in relative_path:
                # LIVE catalogues also contain XAUUSD bars, quotes and other
                # source families. They are outside this tick-only profile.
                continue
            if TICK_PATH_PATTERN.fullmatch(relative_path) is None:
                raise ProfileError(
                    f"catalogued XAUUSD tick path has an invalid relative path: {relative_path!r}"
                )
            if (account_mode, server) != (ACCOUNT_MODE, SERVER):
                raise ProfileError("catalogue source scope changed during enumeration")
            if (
                not isinstance(run_id, str)
                or not run_id.startswith(f"{ACCOUNT_MODE}|{SERVER}|")
                or not run_id.split("|", 2)[2]
            ):
                raise ProfileError(f"source run ID is not fully qualified: {run_id!r}")
            if (
                not isinstance(head_sha256, str)
                or re.fullmatch(r"[0-9a-f]{64}", head_sha256) is None
                or not isinstance(head_source_object_id, str)
                or not head_source_object_id
                or not isinstance(head_size, int)
                or isinstance(head_size, bool)
                or head_size <= 0
                or not isinstance(observation_count, int)
                or isinstance(observation_count, bool)
                or observation_count <= 0
            ):
                raise ProfileError(
                    f"catalogue head metadata is invalid for {run_id} / {relative_path}"
                )
            heads.append(
                CatalogueHead(
                    SourcePathKey(NAMESPACE, run_id, relative_path),
                    head_sha256,
                    head_source_object_id,
                    head_size,
                    observation_count,
                )
            )
        if not heads:
            raise ProfileError(
                "no HFM / LIVE / HFMarketsKE-Live2 / XAUUSD tick source paths were found"
            )
        if len({(item.key.run_id, item.key.source_relative_path) for item in heads}) != len(heads):
            raise ProfileError("catalogue enumeration returned duplicate source path heads")
        return heads
    except sqlite3.Error as exc:
        raise ProfileError(f"read-only SQLite catalogue enumeration failed: {exc}") from exc
    finally:
        if connection is not None:
            if connection.in_transaction:
                connection.execute("ROLLBACK")
            connection.close()


def _bundle_entry(
    head: CatalogueHead,
    bundle: Any,
    archive_root: Path,
) -> dict[str, Any]:
    snapshot = bundle.snapshot
    source = bundle.verified_tick_source
    if source.observed_record_count != source.complete_record_count:
        raise ProfileError(
            f"incomplete final append tail is not eligible for P1 profiling: "
            f"{head.key.run_id} / {head.key.source_relative_path} "
            f"observed={source.observed_record_count} complete={source.complete_record_count}"
        )
    if (
        snapshot.account_mode != ACCOUNT_MODE
        or snapshot.server != SERVER
        or snapshot.symbol != SYMBOL
        or snapshot.head.archive_verified is not True
        or source.source_object_id != head.head_source_object_id
        or source.sha256 != head.head_sha256
        or source.original_size != head.head_size
        or snapshot.head.observation_count != head.observation_count
        or snapshot.head.source_object_id != head.head_source_object_id
        or snapshot.head.sha256 != head.head_sha256
    ):
        raise ProfileError(
            f"catalogue snapshot head does not match read-only enumeration for "
            f"{head.key.run_id} / {head.key.source_relative_path}"
        )
    if len(snapshot.observations) != head.observation_count:
        raise ProfileError("verified observation history length differs from head generation")
    history: list[dict[str, Any]] = []
    for revision in snapshot.observations:
        if revision.archive_verified is not True:
            raise ProfileError(
                f"unverified historical source revision {revision.observation_id} "
                f"for {head.key.source_relative_path}"
            )
        history.append(
            {
                "observation_id": revision.observation_id,
                "relationship": revision.relationship,
                "source_object_id": revision.source_object_id,
                "sha256": revision.sha256,
                "decompressed_bytes": revision.original_size,
                "complete_records": revision.record_count,
                "header_fingerprint": revision.header_fingerprint,
                "archive_verified": revision.archive_verified,
            }
        )

    archive_relative = PurePosixPath(source.archive_relative_path)
    if (
        archive_relative.is_absolute()
        or ".." in archive_relative.parts
        or archive_relative.as_posix() != source.archive_relative_path
    ):
        raise ProfileError("verified archive descriptor contains an unsafe relative path")
    try:
        archive_path = safe_join(archive_root, *archive_relative.parts)
        archive_stat = archive_path.lstat()
    except (OSError, ValueError) as exc:
        raise ProfileError(f"cannot resolve current immutable archive object: {exc}") from exc
    import stat as stat_module
    if not stat_module.S_ISREG(archive_stat.st_mode) or archive_path.is_symlink():
        raise ProfileError("current immutable archive object is not a regular file")

    return {
        "run_id": head.key.run_id,
        "source_namespace": head.key.source_namespace,
        "source_relative_path": head.key.source_relative_path,
        "head": {
            "observation_id": snapshot.head.observation_id,
            "observation_count": snapshot.head.observation_count,
            "source_object_id": source.source_object_id,
            "sha256": source.sha256,
            "decompressed_bytes": source.original_size,
            "complete_records": source.complete_record_count,
            "observed_records": source.observed_record_count,
            "header_fingerprint": source.header_fingerprint,
            "ends_with_line_terminator": source.ends_with_line_terminator,
        },
        "archive": {
            "relative_path": source.archive_relative_path,
            "compressed_bytes": archive_stat.st_size,
            "device": archive_stat.st_dev,
            "inode": archive_stat.st_ino,
            "mtime_ns": archive_stat.st_mtime_ns,
        },
        "history": history,
    }


def _collect_manifest(catalogue_path: Path, archive_root: Path) -> dict[str, Any]:
    catalogue_path = catalogue_path.expanduser()
    if catalogue_path.is_symlink():
        raise ProfileError("SQLite catalogue path must not be a symlink")
    catalogue_path = catalogue_path.resolve(strict=True)
    archive_root = archive_root.expanduser()
    if archive_root.is_symlink():
        raise ProfileError("archive root must not be a symlink")
    archive_root = archive_root.resolve(strict=True)
    if not archive_root.is_dir():
        raise ProfileError("archive root must be an existing directory")

    before = _read_catalogue_heads(catalogue_path)
    entries: list[dict[str, Any]] = []
    for head in before:
        bundle = build_path_snapshot(
            catalogue_path,
            archive_root,
            head.key,
            checkpoint=None,
        )
        entries.append(_bundle_entry(head, bundle, archive_root))
    after = _read_catalogue_heads(catalogue_path)
    before_identity = [
        (
            item.key.run_id, item.key.source_relative_path, item.head_sha256,
            item.head_source_object_id, item.head_size, item.observation_count,
        )
        for item in before
    ]
    after_identity = [
        (
            item.key.run_id, item.key.source_relative_path, item.head_sha256,
            item.head_source_object_id, item.head_size, item.observation_count,
        )
        for item in after
    ]
    if before_identity != after_identity:
        raise ProfileError(
            "SQLite catalogue source-head generation changed during manifest construction"
        )

    payload = {
        "manifest_schema_version": MANIFEST_SCHEMA_VERSION,
        "scope": {
            "provider": "HFM",
            "account_mode": ACCOUNT_MODE,
            "server": SERVER,
            "symbol": SYMBOL,
            "source_namespace": NAMESPACE,
        },
        "sources": entries,
    }
    digest = hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()
    return {**payload, "manifest_sha256": digest}


def _assert_manifest_entry_unchanged(
    frozen_entry: dict[str, Any],
    head: CatalogueHead,
    catalogue_path: Path,
    archive_root: Path,
) -> Any:
    bundle = build_path_snapshot(
        catalogue_path,
        archive_root,
        head.key,
        checkpoint=None,
    )
    fresh = _bundle_entry(head, bundle, archive_root)
    if _canonical_json(fresh) != _canonical_json(frozen_entry):
        raise ProfileError(
            "source identity/archive file signature differs from the reviewed manifest for "
            f"{head.key.run_id} / {head.key.source_relative_path}"
        )
    return bundle


def _head_from_manifest(entry: dict[str, Any]) -> CatalogueHead:
    head = entry["head"]
    return CatalogueHead(
        SourcePathKey(
            entry["source_namespace"],
            entry["run_id"],
            entry["source_relative_path"],
        ),
        head["sha256"],
        head["source_object_id"],
        head["decompressed_bytes"],
        head["observation_count"],
    )


def _assert_catalogue_head_set_matches_manifest(
    catalogue_path: Path,
    manifest: dict[str, Any],
) -> None:
    """Fail if tick paths/heads were added, removed or revised after manifest review."""
    current = _read_catalogue_heads(catalogue_path)
    actual = [
        (
            item.key.run_id,
            item.key.source_relative_path,
            item.head_sha256,
            item.head_source_object_id,
            item.head_size,
            item.observation_count,
        )
        for item in current
    ]
    expected = [
        (
            entry["run_id"],
            entry["source_relative_path"],
            entry["head"]["sha256"],
            entry["head"]["source_object_id"],
            entry["head"]["decompressed_bytes"],
            entry["head"]["observation_count"],
        )
        for entry in manifest["sources"]
    ]
    if actual != expected:
        raise ProfileError(
            "catalogue XAUUSD tick source-head set changed after manifest review; "
            "discard this profile and create/review a new dry-run manifest"
        )


def _source_rows_per_second(rows: int, elapsed_ns: int) -> float | None:
    if elapsed_ns <= 0:
        return None
    return rows / (elapsed_ns / 1_000_000_000)


def _sql_literal(value: str | Path) -> str:
    text = str(value)
    return "'" + text.replace("'", "''") + "'"


def _state_counts(db: duckdb.DuckDBPyConnection) -> dict[str, int]:
    names = (
        "source_path_epochs",
        "source_path_checkpoints",
        "source_path_control",
        "source_admission_events",
        "tick_occurrence_quality",
        "tick_facts",
    )
    counts: dict[str, int] = {}
    for name in names:
        counts[name] = int(db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
    return counts


def _verify_database(db: duckdb.DuckDBPyConnection) -> dict[str, int]:
    counts = _state_counts(db)
    if not (
        counts["source_path_epochs"]
        == counts["source_path_checkpoints"]
        == counts["source_path_control"]
        == counts["source_admission_events"]
    ):
        raise ProfileError(f"admission state cardinalities disagree: {counts}")
    if db.execute(
        "SELECT COUNT(*) FROM source_path_control WHERE state <> 'ACTIVE'"
    ).fetchone()[0]:
        raise ProfileError("profile database contains a non-ACTIVE source control")
    quality = db.execute(
        """
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE quality_status='ACCEPTED'),
            COUNT(*) FILTER (WHERE quality_status='DEGRADED'),
            COUNT(*) FILTER (WHERE quality_status='REJECTED')
        FROM tick_occurrence_quality
        """
    ).fetchone()
    facts = counts["tick_facts"]
    if quality[0] != counts["tick_occurrence_quality"]:
        raise ProfileError("quality occurrence count changed during invariant query")
    if facts != quality[1] + quality[2]:
        raise ProfileError(
            f"typed fact count does not equal ACCEPTED + DEGRADED: facts={facts}, "
            f"accepted={quality[1]}, degraded={quality[2]}"
        )
    if quality[0] != quality[1] + quality[2] + quality[3]:
        raise ProfileError("quality statuses do not account for every occurrence")
    mismatch = db.execute(
        """
        SELECT COUNT(*)
        FROM source_path_checkpoints AS c
        LEFT JOIN (
            SELECT source_epoch_id, COUNT(*) AS n
            FROM tick_occurrence_quality GROUP BY source_epoch_id
        ) AS q USING (source_epoch_id)
        WHERE c.record_count <> COALESCE(q.n, 0)
        """
    ).fetchone()[0]
    if mismatch:
        raise ProfileError("checkpoint record counts do not match per-epoch quality rows")
    return counts


def _path_epoch_accounting(
    db: duckdb.DuckDBPyConnection,
    epoch_id: str,
    expected_records: int,
) -> dict[str, int]:
    quality = db.execute(
        """
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE quality_status='ACCEPTED'),
            COUNT(*) FILTER (WHERE quality_status='DEGRADED'),
            COUNT(*) FILTER (WHERE quality_status='REJECTED')
        FROM tick_occurrence_quality WHERE source_epoch_id=?
        """,
        (epoch_id,),
    ).fetchone()
    facts = int(
        db.execute(
            "SELECT COUNT(*) FROM tick_facts WHERE source_epoch_id=?",
            (epoch_id,),
        ).fetchone()[0]
    )
    checkpoint = db.execute(
        "SELECT record_count FROM source_path_checkpoints WHERE source_epoch_id=?",
        (epoch_id,),
    ).fetchone()
    quality_count, accepted, degraded, rejected = map(int, quality)
    if quality_count != expected_records:
        raise ProfileError(
            f"occurrence count mismatch for epoch {epoch_id}: "
            f"expected={expected_records}, actual={quality_count}"
        )
    if accepted + degraded + rejected != expected_records:
        raise ProfileError(f"quality status accounting mismatch for epoch {epoch_id}")
    if facts != accepted + degraded:
        raise ProfileError(f"fact accounting mismatch for epoch {epoch_id}")
    if checkpoint is None or int(checkpoint[0]) != expected_records:
        raise ProfileError(f"accepted checkpoint mismatch for epoch {epoch_id}")
    return {
        "occurrence_rows": quality_count,
        "accepted_rows": accepted,
        "degraded_rows": degraded,
        "rejected_rows": rejected,
        "typed_fact_rows": facts,
    }


def _writer_config(spill_directory: Path) -> dict[str, object]:
    return {
        "threads": str(THREADS),
        "memory_limit": MEMORY_LIMIT,
        "temp_directory": str(spill_directory),
    }


def _ingest_database(
    catalogue_path: Path,
    archive_root: Path,
    database_path: Path,
    spill_directory: Path,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    spill_directory.mkdir(parents=True, exist_ok=True)
    manifest_sha = manifest["manifest_sha256"]
    path_results: list[dict[str, Any]] = []
    total_started = time.perf_counter_ns()
    setup_started = time.perf_counter_ns()

    with locked_duckdb_connection(
        database_path,
        config=_writer_config(spill_directory),
    ) as db:
        initialize_state(db)
        initialize_tick_fact_schema(db)
        setup_elapsed_ns = time.perf_counter_ns() - setup_started

        for entry in manifest["sources"]:
            head = _head_from_manifest(entry)
            key = head.key
            preflight_started = time.perf_counter_ns()
            bundle = _assert_manifest_entry_unchanged(
                entry,
                head,
                catalogue_path,
                archive_root,
            )
            preflight_elapsed_ns = time.perf_counter_ns() - preflight_started
            source = bundle.verified_tick_source

            stable_identity = hashlib.sha256(
                (
                    manifest_sha
                    + "\0"
                    + key.run_id
                    + "\0"
                    + key.source_relative_path
                ).encode("utf-8")
            ).hexdigest()
            epoch_id = "p1-" + stable_identity[:40]
            decision_id = "p1-baseline-" + stable_identity[:40]
            stats = TickArchiveWriteStats()

            def write_with_metrics(
                connection: duckdb.DuckDBPyConnection,
                context: Any,
            ):
                return write_tick_archive_facts(connection, context, stats=stats)

            transaction_started = time.perf_counter_ns()
            result = apply_snapshot(
                db,
                key,
                bundle.snapshot,
                exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
                accepted_prefix_sha256=bundle.accepted_prefix_sha256,
                decision_id=decision_id,
                source_epoch_id=epoch_id,
                verified_source=source,
                write_facts=write_with_metrics,
            )
            transaction_elapsed_ns = time.perf_counter_ns() - transaction_started
            if result.action is not AdmissionAction.BASELINE:
                raise ProfileError(
                    f"fresh disposable database expected BASELINE, got "
                    f"{result.action.value}: {result.reason_code} ({result.detail})"
                )
            accounting = _path_epoch_accounting(
                db,
                epoch_id,
                source.complete_record_count,
            )
            if (
                stats.complete_records != source.complete_record_count
                or stats.observed_records != source.observed_record_count
                or stats.appended_occurrences != source.complete_record_count
                or stats.quality_rows_appended != accounting["occurrence_rows"]
                or stats.fact_rows_appended != accounting["typed_fact_rows"]
                or stats.persisted_occurrence_rows != accounting["occurrence_rows"]
                or stats.persisted_accepted_rows != accounting["accepted_rows"]
                or stats.persisted_degraded_rows != accounting["degraded_rows"]
                or stats.persisted_rejected_rows != accounting["rejected_rows"]
                or stats.persisted_fact_rows != accounting["typed_fact_rows"]
            ):
                raise ProfileError(
                    f"writer metrics do not match persisted accounting for "
                    f"{key.source_relative_path}"
                )

            peak_rss = _enforce_rss_guard()
            path_results.append(
                {
                    "run_id": key.run_id,
                    "source_relative_path": key.source_relative_path,
                    "action": result.action.value,
                    "head_source_object_id": source.source_object_id,
                    "head_sha256": source.sha256,
                    "compressed_archive_bytes": stats.compressed_bytes,
                    "decompressed_source_bytes": stats.decompressed_bytes,
                    "observed_logical_records": stats.observed_records,
                    "complete_logical_records": stats.complete_records,
                    **accounting,
                    "catalogue_archive_preflight_elapsed_ns": preflight_elapsed_ns,
                    "writer_stream_elapsed_ns": stats.stream_elapsed_ns,
                    "quality_appender_flush_elapsed_ns": stats.quality_appender_flush_ns,
                    "quality_appender_batches_rows": list(stats.quality_appender_batch_rows),
                    "quality_appender_rows": stats.quality_rows_appended,
                    "quality_appender_max_batch_rows": stats.max_quality_batch_rows,
                    "fact_appender_flush_elapsed_ns": stats.fact_appender_flush_ns,
                    "fact_appender_batches_rows": list(stats.fact_appender_batch_rows),
                    "fact_appender_rows": stats.fact_rows_appended,
                    "fact_appender_max_batch_rows": stats.max_fact_batch_rows,
                    "persisted_range_verification_elapsed_ns": stats.persisted_range_verify_ns,
                    "full_apply_snapshot_transaction_elapsed_ns": transaction_elapsed_ns,
                    "source_rows_per_writer_stream_second": _source_rows_per_second(
                        source.complete_record_count, stats.stream_elapsed_ns
                    ),
                    "occurrence_rows_per_writer_stream_second": _source_rows_per_second(
                        accounting["occurrence_rows"], stats.stream_elapsed_ns
                    ),
                    "typed_fact_rows_per_writer_stream_second": _source_rows_per_second(
                        accounting["typed_fact_rows"], stats.stream_elapsed_ns
                    ),
                    "source_rows_per_transaction_second": _source_rows_per_second(
                        source.complete_record_count, transaction_elapsed_ns
                    ),
                    "occurrence_rows_per_transaction_second": _source_rows_per_second(
                        accounting["occurrence_rows"], transaction_elapsed_ns
                    ),
                    "typed_fact_rows_per_transaction_second": _source_rows_per_second(
                        accounting["typed_fact_rows"], transaction_elapsed_ns
                    ),
                    "source_rows_per_preflight_plus_transaction_second": _source_rows_per_second(
                        source.complete_record_count,
                        preflight_elapsed_ns + transaction_elapsed_ns,
                    ),
                    "database_and_wal_after_path_commit": _database_sizes(database_path),
                    "process_peak_rss_bytes_after_path": peak_rss,
                }
            )

        state_before_checkpoint = _verify_database(db)
        storage_before_checkpoint = _database_sizes(database_path)
        checkpoint_started = time.perf_counter_ns()
        db.execute("CHECKPOINT")
        checkpoint_elapsed_ns = time.perf_counter_ns() - checkpoint_started
        storage_after_checkpoint = _database_sizes(database_path)
        state_after_checkpoint = _verify_database(db)
        if state_before_checkpoint != state_after_checkpoint:
            raise ProfileError("database state counts changed across CHECKPOINT")

    storage_after_close = _database_sizes(database_path)
    total_elapsed_ns = time.perf_counter_ns() - total_started
    total_peak_rss = _enforce_rss_guard()
    total_source_rows = sum(item["complete_logical_records"] for item in path_results)
    total_occurrences = sum(item["occurrence_rows"] for item in path_results)
    total_facts = sum(item["typed_fact_rows"] for item in path_results)
    total_preflight_ns = sum(
        item["catalogue_archive_preflight_elapsed_ns"] for item in path_results
    )
    total_transaction_ns = sum(
        item["full_apply_snapshot_transaction_elapsed_ns"] for item in path_results
    )
    total_stream_ns = sum(item["writer_stream_elapsed_ns"] for item in path_results)
    return {
        "database_name": database_path.name,
        "setup_and_schema_elapsed_ns": setup_elapsed_ns,
        "paths": path_results,
        "source_rows": total_source_rows,
        "occurrence_rows": total_occurrences,
        "typed_fact_rows": total_facts,
        "catalogue_archive_preflight_total_elapsed_ns": total_preflight_ns,
        "full_transaction_total_elapsed_ns": total_transaction_ns,
        "writer_stream_total_elapsed_ns": total_stream_ns,
        "source_rows_per_writer_stream_second": _source_rows_per_second(
            total_source_rows, total_stream_ns
        ),
        "occurrence_rows_per_writer_stream_second": _source_rows_per_second(
            total_occurrences, total_stream_ns
        ),
        "typed_fact_rows_per_writer_stream_second": _source_rows_per_second(
            total_facts, total_stream_ns
        ),
        "source_rows_per_transaction_second": _source_rows_per_second(
            total_source_rows, total_transaction_ns
        ),
        "occurrence_rows_per_transaction_second": _source_rows_per_second(
            total_occurrences, total_transaction_ns
        ),
        "typed_fact_rows_per_transaction_second": _source_rows_per_second(
            total_facts, total_transaction_ns
        ),
        "source_rows_per_preflight_plus_transaction_second": _source_rows_per_second(
            total_source_rows, total_preflight_ns + total_transaction_ns
        ),
        "database_and_wal_before_checkpoint": storage_before_checkpoint,
        "database_and_wal_after_checkpoint": storage_after_checkpoint,
        "database_and_wal_after_close": storage_after_close,
        "checkpoint_elapsed_ns": checkpoint_elapsed_ns,
        "final_state_counts": state_after_checkpoint,
        "total_elapsed_ns": total_elapsed_ns,
        "process_peak_rss_bytes": total_peak_rss,
    }


def _child_verify(mode: str, database_path: Path) -> dict[str, Any]:
    if not database_path.is_file() or database_path.is_symlink():
        raise ProfileError("child verification requires an existing regular database file")
    spill_directory = database_path.parent / "spill"
    spill_directory.mkdir(exist_ok=True)
    if mode == "writer":
        with locked_duckdb_connection(
            database_path,
            config=_writer_config(spill_directory),
        ) as db:
            counts = _verify_database(db)
    elif mode == "reader":
        db = duckdb.connect(
            str(database_path),
            read_only=True,
            config=_writer_config(spill_directory),
        )
        try:
            counts = _verify_database(db)
        finally:
            db.close()
    else:
        raise ProfileError(f"unknown child verification mode: {mode}")
    return {
        "mode": mode,
        "state_counts": counts,
        "process_peak_rss_bytes": _enforce_rss_guard(),
    }


def _run_child_verification(mode: str, database_path: Path) -> dict[str, Any]:
    command = [
        sys.executable,
        "-B",
        str(Path(__file__).resolve()),
        "--_child-verify",
        mode,
        str(database_path),
    ]
    started = time.perf_counter_ns()
    result = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    elapsed_ns = time.perf_counter_ns() - started
    if result.returncode != 0:
        raise ProfileError(
            f"{mode} child verification failed (exit {result.returncode}): "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ProfileError(
            f"{mode} child returned non-JSON output: {result.stdout[:500]!r}"
        ) from exc
    return {"elapsed_ns": elapsed_ns, **payload}


def _test_process_lifecycle(database_path: Path) -> dict[str, Any]:
    writer_first = _run_child_verification("writer", database_path)
    reader = _run_child_verification("reader", database_path)
    writer_after_reader = _run_child_verification("writer", database_path)
    expected = writer_first["state_counts"]
    if (
        reader["state_counts"] != expected
        or writer_after_reader["state_counts"] != expected
    ):
        raise ProfileError("writer/reader process handoff changed database state")
    return {
        "writer_reopen_elapsed_ns": writer_first["elapsed_ns"],
        "writer_reopen_peak_rss_bytes": writer_first["process_peak_rss_bytes"],
        "separate_read_only_process_elapsed_ns": reader["elapsed_ns"],
        "read_only_process_peak_rss_bytes": reader["process_peak_rss_bytes"],
        "writer_reacquire_after_reader_elapsed_ns": writer_after_reader["elapsed_ns"],
        "writer_reacquire_peak_rss_bytes": writer_after_reader["process_peak_rss_bytes"],
        "state_counts": expected,
    }


STABLE_TABLE_QUERIES: tuple[tuple[str, str], ...] = (
    (
        "tick_occurrence_quality",
        """
        SELECT * FROM tick_occurrence_quality
        ORDER BY source_epoch_id, data_record_ordinal
        """,
    ),
    (
        "tick_facts",
        "SELECT * FROM tick_facts ORDER BY source_epoch_id, data_record_ordinal",
    ),
    (
        "source_path_epochs",
        """
        SELECT source_epoch_id, source_namespace, run_id, source_relative_path,
               state, opening_decision_id, closing_decision_id
        FROM source_path_epochs ORDER BY source_epoch_id
        """,
    ),
    (
        "source_path_checkpoints",
        """
        SELECT source_epoch_id, source_object_id, source_sha256, original_size,
               record_count, header_fingerprint, prefix_sha256,
               accepted_observation_id, accepted_observation_count
        FROM source_path_checkpoints ORDER BY source_epoch_id
        """,
    ),
    (
        "source_path_control",
        """
        SELECT source_namespace, run_id, source_relative_path, active_source_epoch_id,
               state, active_quarantine_event_id, last_observed_observation_id
        FROM source_path_control
        ORDER BY source_namespace, run_id, source_relative_path
        """,
    ),
    (
        "source_admission_events",
        """
        SELECT decision_id, event_type, source_namespace, run_id, source_relative_path,
               source_epoch_id, observed_observation_id, source_object_id,
               observed_relationship, reason_code, detail, prior_quarantine_event_id,
               operator_id, operator_reason, evidence_json, ruleset_version
        FROM source_admission_events ORDER BY decision_id
        """,
    ),
)


def _table_info(db: duckdb.DuckDBPyConnection, table: str) -> list[tuple[Any, ...]]:
    return db.execute(f"PRAGMA table_info('{table}')").fetchall()


def _constraint_metadata(
    db: duckdb.DuckDBPyConnection,
    table: str,
) -> tuple[tuple[Any, ...], ...]:
    rows = db.execute(
        """
        SELECT constraint_type, constraint_text, expression,
               constraint_column_names, referenced_table,
               referenced_column_names
        FROM duckdb_constraints()
        WHERE table_name=?
        """,
        (table,),
    ).fetchall()
    normalized = [
        (
            row[0],
            row[1],
            row[2],
            tuple(row[3] or ()),
            row[4],
            tuple(row[5] or ()),
        )
        for row in rows
    ]
    return tuple(sorted(normalized, key=repr))


def _constraint_types(
    db: duckdb.DuckDBPyConnection,
    table: str,
) -> tuple[str, ...]:
    return tuple(sorted({row[0] for row in _constraint_metadata(db, table)}))


def _compare_databases(
    original_path: Path,
    imported_path: Path,
    rebuilt_path: Path,
) -> dict[str, Any]:
    paths = (original_path, imported_path, rebuilt_path)
    connections: list[duckdb.DuckDBPyConnection] = []
    compared_rows: dict[str, int] = {}
    try:
        for index, path in enumerate(paths):
            spill_directory = path.parent / f"comparison-spill-{index + 1}"
            spill_directory.mkdir(exist_ok=True)
            connections.append(
                duckdb.connect(
                    str(path),
                    read_only=True,
                    config=_writer_config(spill_directory),
                )
            )
        for table, _query in STABLE_TABLE_QUERIES:
            infos = [_table_info(db, table) for db in connections]
            if infos[0] != infos[1] or infos[0] != infos[2]:
                raise ProfileError(f"schema columns differ after restore/rebuild for {table}")
            constraints = [_constraint_metadata(db, table) for db in connections]
            if constraints[0] != constraints[1] or constraints[0] != constraints[2]:
                raise ProfileError(
                    f"constraint definitions differ after restore/rebuild for {table}: "
                    f"original={constraints[0]!r}, import={constraints[1]!r}, "
                    f"rebuild={constraints[2]!r}"
                )

        for table, query in STABLE_TABLE_QUERIES:
            cursors = [db.execute(query) for db in connections]
            offset = 0
            while True:
                batches = [cursor.fetchmany(4096) for cursor in cursors]
                _enforce_rss_guard()
                lengths = [len(batch) for batch in batches]
                if lengths == [0, 0, 0]:
                    break
                if len(set(lengths)) != 1:
                    raise ProfileError(
                        f"row count differs after restore/rebuild in {table} at row {offset}"
                    )
                if batches[0] != batches[1] or batches[0] != batches[2]:
                    for index, rows in enumerate(zip(*batches)):
                        if not (rows[0] == rows[1] == rows[2]):
                            raise ProfileError(
                                f"exact value mismatch after restore/rebuild in {table} "
                                f"at row {offset + index}: original/import/rebuild differ"
                            )
                    raise ProfileError(
                        f"exact ordered data mismatch after restore/rebuild in {table}"
                    )
                offset += lengths[0]
            compared_rows[table] = offset
    finally:
        for db in connections:
            db.close()
    return {
        "exact_ordered_rows_compared": compared_rows,
        "volatile_fields_excluded_by_explicit_rule": {
            "source_path_epochs": ["opened_at", "closed_at"],
            "source_path_checkpoints": ["updated_at"],
            "source_path_control": ["updated_at"],
            "source_admission_events": ["occurred_at"],
        },
        "decimal_values_compared_as_duckdb_decimal_values": True,
    }


def _check_imported_constraints(database_path: Path, spill_directory: Path) -> dict[str, Any]:
    with locked_duckdb_connection(
        database_path,
        config=_writer_config(spill_directory),
    ) as db:
        for table in ("tick_occurrence_quality", "tick_facts"):
            kinds = set(_constraint_types(db, table))
            if not {"CHECK", "PRIMARY KEY", "FOREIGN KEY"}.issubset(kinds):
                raise ProfileError(
                    f"restored {table} is missing expected CHECK/PRIMARY KEY/FOREIGN KEY constraints: "
                    f"{sorted(kinds)}"
                )

        epoch_row = db.execute(
            "SELECT source_epoch_id FROM source_path_epochs ORDER BY source_epoch_id LIMIT 1"
        ).fetchone()
        if epoch_row is None:
            raise ProfileError("cannot probe imported constraints: no source epoch exists")
        epoch_id = epoch_row[0]
        next_ordinal = int(
            db.execute(
                "SELECT COALESCE(MAX(data_record_ordinal), 0) + 1 "
                "FROM tick_occurrence_quality WHERE source_epoch_id=?",
                (epoch_id,),
            ).fetchone()[0]
        )
        quality_row = db.execute(
            """
            SELECT source_epoch_id, data_record_ordinal, source_object_id,
                   source_sha256, quality_status, issue_codes_json
            FROM tick_occurrence_quality
            WHERE source_epoch_id=? ORDER BY data_record_ordinal LIMIT 1
            """,
            (epoch_id,),
        ).fetchone()
        fact_row = db.execute(
            """
            SELECT * FROM tick_facts
            WHERE source_epoch_id=? ORDER BY data_record_ordinal LIMIT 1
            """,
            (epoch_id,),
        ).fetchone()
        fact_columns = [
            row[1] for row in db.execute("PRAGMA table_info('tick_facts')").fetchall()
        ]
        if quality_row is None or fact_row is None:
            raise ProfileError("cannot probe imported PK/FK/CHECK constraints without source rows")
        fact_values = dict(zip(fact_columns, fact_row))
        checkpoint = db.execute(
            """
            SELECT source_object_id, source_sha256
            FROM source_path_checkpoints WHERE source_epoch_id=?
            """,
            (epoch_id,),
        ).fetchone()
        if checkpoint is None:
            raise ProfileError("cannot probe imported fact CHECK without a source checkpoint")

        def run_probe(
            name: str,
            statements: Sequence[tuple[str, Sequence[Any]]],
            expected_error_tokens: tuple[str, ...],
        ) -> None:
            db.execute("BEGIN TRANSACTION")
            caught: Exception | None = None
            try:
                for sql, parameters in statements:
                    db.execute(sql, parameters)
            except Exception as exc:
                caught = exc
            finally:
                try:
                    db.execute("ROLLBACK")
                except Exception as exc:
                    raise ProfileError(
                        f"could not roll back imported constraint probe {name}: {exc}"
                    ) from exc
            message = str(caught).lower() if caught is not None else ""
            if caught is None or not any(token in message for token in expected_error_tokens):
                raise ProfileError(
                    f"imported {name} negative probe did not fail on the expected constraint: "
                    f"{caught!r}"
                )

        quality_insert = """
            INSERT INTO tick_occurrence_quality
            (source_epoch_id, data_record_ordinal, source_object_id,
             source_sha256, quality_status, issue_codes_json)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        run_probe(
            "quality primary key",
            [(quality_insert, quality_row)],
            ("primary key", "duplicate key", "unique constraint"),
        )
        run_probe(
            "quality CHECK",
            [
                (
                    quality_insert,
                    (
                        epoch_id,
                        next_ordinal,
                        checkpoint[0],
                        checkpoint[1],
                        "INVALID_QUALITY_STATUS",
                        "[]",
                    ),
                )
            ],
            ("check constraint", "check constraint failed"),
        )

        missing_parent_fact = dict(fact_values)
        missing_parent_fact["data_record_ordinal"] = next_ordinal + 1
        insert_columns = ", ".join(f'"{column}"' for column in fact_columns)
        placeholders = ", ".join("?" for _ in fact_columns)
        fact_insert = (
            f"INSERT INTO tick_facts ({insert_columns}) "
            f"VALUES ({placeholders})"
        )
        run_probe(
            "fact foreign key",
            [
                (
                    fact_insert,
                    tuple(missing_parent_fact[column] for column in fact_columns),
                )
            ],
            ("foreign key",),
        )

        check_parent = (
            epoch_id,
            next_ordinal,
            checkpoint[0],
            checkpoint[1],
            "ACCEPTED",
            "[]",
        )
        invalid_fact = dict(fact_values)
        invalid_fact["data_record_ordinal"] = next_ordinal
        invalid_fact["bid"] = -1
        run_probe(
            "fact CHECK",
            [
                (quality_insert, check_parent),
                (
                    fact_insert,
                    tuple(invalid_fact[column] for column in fact_columns),
                ),
            ],
            ("check constraint", "check constraint failed"),
        )
        counts = _verify_database(db)

    return {
        "constraint_definitions_compared": True,
        "negative_probes": {
            "quality_primary_key": "rejected",
            "quality_check": "rejected",
            "fact_foreign_key": "rejected",
            "fact_check": "rejected",
        },
        "state_counts_after_rolled_back_probes": counts,
    }

def _export_import_and_rebuild(
    catalogue_path: Path,
    archive_root: Path,
    original_database: Path,
    root: Path,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    export_directory = root / "duckdb-export"
    import_database = root / "imported-profile.duckdb"
    rebuild_database = root / "rebuilt-profile.duckdb"
    import_spill = root / "import-spill"
    rebuild_spill = root / "rebuild-spill"
    import_spill.mkdir()
    rebuild_spill.mkdir()

    export_started = time.perf_counter_ns()
    with locked_duckdb_connection(
        original_database,
        config=_writer_config(root / "spill"),
    ) as db:
        db.execute(
            f"EXPORT DATABASE {_sql_literal(export_directory)} (FORMAT parquet)"
        )
    export_elapsed_ns = time.perf_counter_ns() - export_started
    if not (export_directory / "schema.sql").is_file() or not (export_directory / "load.sql").is_file():
        raise ProfileError("DuckDB EXPORT did not produce schema.sql and load.sql")
    parquet_files = list(export_directory.rglob("*.parquet"))
    if not parquet_files:
        raise ProfileError("DuckDB EXPORT PARQUET produced no table data files")

    import_started = time.perf_counter_ns()
    with locked_duckdb_connection(
        import_database,
        config=_writer_config(import_spill),
    ) as db:
        db.execute(f"IMPORT DATABASE {_sql_literal(export_directory)}")
    import_elapsed_ns = time.perf_counter_ns() - import_started
    _verify_imported = _run_child_verification("writer", import_database)

    rebuild_started = time.perf_counter_ns()
    rebuild_summary = _ingest_database(
        catalogue_path,
        archive_root,
        rebuild_database,
        rebuild_spill,
        manifest,
    )
    rebuild_elapsed_ns = time.perf_counter_ns() - rebuild_started

    compare_started = time.perf_counter_ns()
    comparison = _compare_databases(
        original_database,
        import_database,
        rebuild_database,
    )
    compare_elapsed_ns = time.perf_counter_ns() - compare_started
    constraints = _check_imported_constraints(import_database, import_spill)

    return {
        "export_elapsed_ns": export_elapsed_ns,
        "exported_directory_bytes": _tree_bytes(export_directory),
        "import_elapsed_ns": import_elapsed_ns,
        "imported_database_and_wal_after_close": _database_sizes(import_database),
        "independent_rebuild_elapsed_ns": rebuild_elapsed_ns,
        "rebuild_ingestion_summary": rebuild_summary,
        "exact_equivalence_elapsed_ns": compare_elapsed_ns,
        "equivalence": comparison,
        "imported_constraint_probe": constraints,
        "export_parquet_file_count": len(parquet_files),
        "temporary_bytes_after_export_import_rebuild": _tree_bytes(root),
    }


def _profile_repetition(
    catalogue_path: Path,
    archive_root: Path,
    scratch_root: Path,
    manifest: dict[str, Any],
    repetition: int,
) -> dict[str, Any]:
    repetition_started_ns = time.perf_counter_ns()
    with tempfile.TemporaryDirectory(
        prefix=f"xauusd-p1-repetition-{repetition}-",
        dir=str(scratch_root),
    ) as temporary:
        root = Path(temporary)
        database_path = root / f"p1-repetition-{repetition}.duckdb"
        spill_directory = root / "spill"
        spill_directory.mkdir()

        ingest = _ingest_database(
            catalogue_path,
            archive_root,
            database_path,
            spill_directory,
            manifest,
        )
        lifecycle = _test_process_lifecycle(database_path)
        restore = _export_import_and_rebuild(
            catalogue_path,
            archive_root,
            database_path,
            root,
            manifest,
        )
        scratch_bytes = _tree_bytes(root)
        peak = _enforce_rss_guard()
        result = {
            "repetition": repetition,
            "cache_note": (
                "OS page cache was not cleared; later repetitions may be warm-cache runs."
            ),
            "ingestion": ingest,
            "process_lifecycle": lifecycle,
            "restore_import_rebuild": restore,
            "temporary_scratch_bytes_before_cleanup": scratch_bytes,
            "process_peak_rss_bytes": peak,
        }
    result["total_repetition_elapsed_ns"] = time.perf_counter_ns() - repetition_started_ns
    return result


def _profile_real_sources(
    catalogue_path: Path,
    archive_root: Path,
    scratch_root: Path,
    expected_manifest_sha256: str,
) -> dict[str, Any]:
    if re.fullmatch(r"[0-9a-f]{64}", expected_manifest_sha256) is None:
        raise ProfileError("--expected-manifest-sha256 must be 64 lowercase hexadecimal characters")
    manifest = _collect_manifest(catalogue_path, archive_root)
    if manifest["manifest_sha256"] != expected_manifest_sha256:
        raise ProfileError(
            "current verified source manifest does not match the reviewed expected digest: "
            f"expected={expected_manifest_sha256}, actual={manifest['manifest_sha256']}"
        )

    scratch_root, filesystem, mount_point = _require_ext4_scratch_root(scratch_root)
    catalogue_parent = catalogue_path.expanduser().resolve(strict=True).parent
    archive_root_resolved = archive_root.expanduser().resolve(strict=True)
    if scratch_root == archive_root_resolved or scratch_root.is_relative_to(archive_root_resolved):
        raise ProfileError("scratch root must not be inside the immutable archive root")
    if scratch_root == catalogue_parent or scratch_root.is_relative_to(catalogue_parent):
        raise ProfileError("scratch root must not be inside the SQLite catalogue directory")
    repository_root = Path(__file__).resolve().parents[3]
    if scratch_root == repository_root or scratch_root.is_relative_to(repository_root):
        raise ProfileError("scratch root must be outside the Git working tree")

    # Never begin a real-source write until the complete synthetic end-to-end
    # harness passes in the same invocation. This keeps the real-source gate
    # fail-closed even when an operator forgets a prior standalone self-test.
    synthetic_gate = run_synthetic_self_test()

    results = []
    for repetition in range(1, REAL_REPETITIONS + 1):
        before_heads_started_ns = time.perf_counter_ns()
        _assert_catalogue_head_set_matches_manifest(catalogue_path, manifest)
        before_heads_elapsed_ns = time.perf_counter_ns() - before_heads_started_ns

        repetition_result = _profile_repetition(
            catalogue_path,
            archive_root,
            scratch_root,
            manifest,
            repetition,
        )

        after_heads_started_ns = time.perf_counter_ns()
        _assert_catalogue_head_set_matches_manifest(catalogue_path, manifest)
        after_heads_elapsed_ns = time.perf_counter_ns() - after_heads_started_ns
        repetition_result["catalogue_head_set_preflight_before_elapsed_ns"] = (
            before_heads_elapsed_ns
        )
        repetition_result["catalogue_head_set_preflight_after_elapsed_ns"] = (
            after_heads_elapsed_ns
        )
        results.append(repetition_result)

    final_manifest_started_ns = time.perf_counter_ns()
    final_manifest = _collect_manifest(catalogue_path, archive_root)
    final_manifest_revalidation_elapsed_ns = (
        time.perf_counter_ns() - final_manifest_started_ns
    )
    if final_manifest["manifest_sha256"] != manifest["manifest_sha256"]:
        raise ProfileError(
            "final verified source manifest changed during the P1 profile; "
            "discard all measurements and review the new source manifest"
        )
    return {
        "status": "P1_PROFILE_COMPLETED_NOT_YET_SLO_ACCEPTED",
        "source_manifest_revalidated_after_all_repetitions": True,
        "final_source_manifest_revalidation_elapsed_ns": (
            final_manifest_revalidation_elapsed_ns
        ),
        "provider": "HFM",
        "scope": f"{ACCOUNT_MODE}/{SERVER}/{SYMBOL}",
        "duckdb_version": duckdb.__version__,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "logical_cpu_count": os.cpu_count(),
        "threads": THREADS,
        "duckdb_memory_limit": MEMORY_LIMIT,
        "appender_batch_size": APPENDER_BATCH_SIZE,
        "process_rss_abort_ceiling_bytes": RSS_GUARD_BYTES,
        "scratch_filesystem": filesystem,
        "scratch_mount_point": mount_point,
        "manifest_sha256": manifest["manifest_sha256"],
        "synthetic_gate": {
            "status": synthetic_gate["status"],
            "synthetic_only": synthetic_gate["synthetic_only"],
            "market_observations": synthetic_gate["market_observations"],
            "temporary_root_removed": synthetic_gate["temporary_root_removed"],
        },
        "source_path_count": len(manifest["sources"]),
        "total_head_complete_records": sum(
            item["head"]["complete_records"] for item in manifest["sources"]
        ),
        "repetitions": results,
        "throughput_slo": "NOT_SET: derive from observed collection cadence, backlog and recovery window",
        "production_research_duckdb_created": False,
    }


def _synthetic_row(index: int, run_name: str) -> list[str]:
    timestamp_msc = 1794996000000 + index * 1000
    return [
        SYMBOL,
        run_name,
        "1",
        str(index + 1),
        "2026.11.18 10:00:00",
        str(timestamp_msc),
        "2026.11.18 10:00:01",
        "2026.11.18 10:00:00",
        "2026.11.18 08:00:01",
        "2026.11.18 11:00:01",
        "7200",
        "1000",
        "fresh_quote_crosscheck",
        "1000",
        "1030",
        "3855.30",
        "3855.66",
        "0.00",
        "0",
        "0.00000000",
        "VERIFIED",
        "0",
        "1",
        "1",
        "false",
    ]


def _create_synthetic_catalogue(root: Path, row_count: int = 31) -> tuple[Path, Path, Path]:
    catalogue_path = root / "synthetic-index.sqlite3"
    archive_root = root / "synthetic-archive"
    archive_root.mkdir()
    run_name = "p1-synthetic-run"
    run_id = f"{ACCOUNT_MODE}|{SERVER}|{run_name}"
    relative_path = "ticks_XAUUSD_20261118_10.csv"

    output = __import__("io").StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(TICK_V1_HEADERS)
    for index in range(row_count):
        writer.writerow(_synthetic_row(index, run_name))
    raw_csv = output.getvalue().encode("utf-8")
    digest = hashlib.sha256(raw_csv).hexdigest()
    object_id = source_object_id(run_id, relative_path, digest)
    archive_relative = f"objects/{digest}.csv.gz"
    archive_path = archive_root / archive_relative
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    archive_path.write_bytes(gzip.compress(raw_csv, mtime=0))
    fingerprint = tick_header_fingerprint(TICK_V1_HEADERS)

    connection = sqlite3.connect(catalogue_path)
    try:
        connection.executescript(
            """
            CREATE TABLE runs (
                run_id TEXT PRIMARY KEY, account_mode TEXT, server TEXT
            );
            CREATE TABLE source_objects (
                source_object_id TEXT PRIMARY KEY, run_id TEXT, relative_path TEXT,
                sha256 TEXT, original_size INTEGER, archive_path TEXT,
                record_count INTEGER, header_fingerprint TEXT
            );
            CREATE TABLE source_file_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, relative_path TEXT,
                observed_sha256 TEXT, observed_size INTEGER, relationship TEXT,
                previous_sha256 TEXT, source_object_id TEXT
            );
            CREATE TABLE source_path_heads (
                run_id TEXT, relative_path TEXT, head_sha256 TEXT,
                head_source_object_id TEXT, head_size INTEGER,
                observation_count INTEGER,
                PRIMARY KEY (run_id, relative_path)
            );
            CREATE TABLE chunks (
                run_id TEXT, relative_path TEXT, sha256 TEXT, archive_path TEXT,
                row_count INTEGER, validation_status TEXT,
                UNIQUE (run_id, relative_path, sha256)
            );
            """
        )
        connection.execute(
            "INSERT INTO runs (run_id, account_mode, server) VALUES (?, ?, ?)",
            (run_id, ACCOUNT_MODE, SERVER),
        )
        connection.execute(
            """
            INSERT INTO source_objects
            (source_object_id, run_id, relative_path, sha256, original_size,
             archive_path, record_count, header_fingerprint)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                object_id, run_id, relative_path, digest, len(raw_csv),
                archive_relative, row_count, fingerprint,
            ),
        )
        connection.execute(
            """
            INSERT INTO chunks
            (run_id, relative_path, sha256, archive_path, row_count, validation_status)
            VALUES (?, ?, ?, ?, ?, 'valid')
            """,
            (run_id, relative_path, digest, archive_relative, row_count),
        )
        cursor = connection.execute(
            """
            INSERT INTO source_file_observations
            (run_id, relative_path, observed_sha256, observed_size,
             relationship, previous_sha256, source_object_id)
            VALUES (?, ?, ?, ?, 'FIRST_SEEN', NULL, ?)
            """,
            (run_id, relative_path, digest, len(raw_csv), object_id),
        )
        observation_id = int(cursor.lastrowid)
        connection.execute(
            """
            INSERT INTO source_path_heads
            (run_id, relative_path, head_sha256, head_source_object_id, head_size, observation_count)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (run_id, relative_path, digest, object_id, len(raw_csv)),
        )
        connection.commit()
    finally:
        connection.close()
    return catalogue_path, archive_root, archive_path


def run_synthetic_self_test() -> dict[str, Any]:
    temporary_root: Path | None = None
    with tempfile.TemporaryDirectory(prefix="xauusd-p1-self-test-") as temporary:
        root = Path(temporary)
        temporary_root = root
        scratch_root = root / "scratch"
        scratch_root.mkdir()
        catalogue_path, archive_root, archive_path = _create_synthetic_catalogue(root)
        catalogue_sha_before = _sha256_file(catalogue_path)
        archive_sha_before = _sha256_file(archive_path)
        manifest = _collect_manifest(catalogue_path, archive_root)
        result = _profile_repetition(
            catalogue_path,
            archive_root,
            scratch_root,
            manifest,
            1,
        )
        if _sha256_file(catalogue_path) != catalogue_sha_before:
            raise ProfileError("synthetic self-test modified its SQLite catalogue")
        if _sha256_file(archive_path) != archive_sha_before:
            raise ProfileError("synthetic self-test modified its immutable gzip fixture")
        if list(scratch_root.iterdir()):
            raise ProfileError("synthetic self-test left temporary profile artifacts behind")
        output = {
            "status": "SYNTHETIC_END_TO_END_SELF_TEST_PASS",
            "synthetic_only": True,
            "market_observations": 0,
            "source_path_count": len(manifest["sources"]),
            "synthetic_complete_records": sum(
                item["head"]["complete_records"] for item in manifest["sources"]
            ),
            "manifest_sha256": manifest["manifest_sha256"],
            "sqlite_catalogue_unchanged": True,
            "immutable_archive_unchanged": True,
            "temporary_database_export_import_rebuild_process_handoff_cleaned": True,
            "one_repetition_result": result,
        }
    if temporary_root is not None and temporary_root.exists():
        raise ProfileError("synthetic self-test temporary root was not removed")
    output["temporary_root_removed"] = True
    return output


def _cli() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Synthetic-first, manifest-bound HFM LIVE XAUUSD typed writer P1 profile."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--profile", action="store_true")
    parser.add_argument("--catalogue", type=Path)
    parser.add_argument("--archive-root", type=Path)
    parser.add_argument("--scratch-root", type=Path)
    parser.add_argument("--allow-real-hfm-live-xauusd", action="store_true")
    parser.add_argument("--expected-manifest-sha256")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if len(args_list) == 3 and args_list[0] == "--_child-verify":
        try:
            result = _child_verify(args_list[1], Path(args_list[2]))
            print(_canonical_json(result))
            return 0
        except Exception as exc:
            print(f"P1_CHILD_ERROR: {exc}", file=sys.stderr)
            return 1

    parser = _cli()
    args = parser.parse_args(args_list)
    try:
        if duckdb.__version__ != DUCKDB_VERSION:
            raise ProfileError(
                f"P1 profile requires DuckDB {DUCKDB_VERSION}; found {duckdb.__version__}"
            )
        if args.self_test:
            if any((
                args.catalogue, args.archive_root, args.scratch_root,
                args.allow_real_hfm_live_xauusd, args.expected_manifest_sha256,
            )):
                raise ProfileError("--self-test does not accept real-source or path arguments")
            result = run_synthetic_self_test()
        else:
            if args.catalogue is None or args.archive_root is None:
                raise ProfileError("--catalogue and --archive-root are required")
            if args.dry_run:
                if args.allow_real_hfm_live_xauusd or args.expected_manifest_sha256 or args.scratch_root:
                    raise ProfileError(
                        "--dry-run is read-only and does not accept profile authorization arguments"
                    )
                result = _collect_manifest(args.catalogue, args.archive_root)
                result["status"] = "READ_ONLY_MANIFEST_READY_NOT_AUTHORIZED_FOR_WRITES"
            else:
                if not args.allow_real_hfm_live_xauusd:
                    raise ProfileError(
                        "--profile requires explicit --allow-real-hfm-live-xauusd opt-in"
                    )
                if not args.expected_manifest_sha256:
                    raise ProfileError(
                        "--profile requires --expected-manifest-sha256 copied from a reviewed dry run"
                    )
                if args.scratch_root is None:
                    raise ProfileError("--profile requires an existing --scratch-root on local ext4")
                result = _profile_real_sources(
                    args.catalogue,
                    args.archive_root,
                    args.scratch_root,
                    args.expected_manifest_sha256,
                )
        print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"P1_PROFILE_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
