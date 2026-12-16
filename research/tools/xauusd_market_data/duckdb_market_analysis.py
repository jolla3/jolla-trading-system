#!/usr/bin/env python3
"""Read-only adapter from normalized DuckDB schema v2 to pure market analysis.

The adapter validates source lineage, tick/poll reconciliation and the
collector cursor chain before constructing verified half-open intervals.
It never writes to the database and never changes market_analysis formulas.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, Sequence

import duckdb

import market_analysis as analysis


EXPECTED_SYMBOL = "XAUUSD"
_SHA256_HEX = set("0123456789abcdef")


class DuckDBAnalysisError(ValueError):
    """Normalized source data cannot safely support descriptive analysis."""


class UnsupportedCursorAdvanceError(DuckDBAnalysisError):
    """The millisecond interval model cannot represent an occurrence-only advance."""


@dataclass(frozen=True, order=True)
class SourceIdentity:
    source_epoch_id: str
    source_relative_path: str
    source_object_id: str
    source_sha256: str


@dataclass(frozen=True)
class SymbolSpecification:
    tick_size: Decimal | None
    point: Decimal | None
    quality_status: str
    issue_codes: tuple[str, ...]
    source: SourceIdentity


@dataclass(frozen=True)
class RunAnalysisInput:
    run_id: str
    symbol: str
    ticks: tuple[analysis.TickObservation, ...]
    verified_intervals: tuple[analysis.VerifiedInterval, ...]
    window: analysis.AnalysisWindow
    source_set_fingerprint: str
    tick_quality: Mapping[str, Any]
    poll_quality: Mapping[str, Any]
    cursor_summary: Mapping[str, int]
    source_identities: tuple[SourceIdentity, ...]
    symbol_specification: SymbolSpecification | None


@dataclass(frozen=True)
class RunAnalysisReport:
    run_id: str
    symbol: str
    source_set_fingerprint: str
    time_basis: str
    window: analysis.AnalysisWindow
    observed_tick_count: int
    observed_event_time_start_msc: int
    observed_event_time_end_msc_inclusive: int
    verified_intervals: tuple[analysis.VerifiedInterval, ...]
    verified_coverage_ms: int
    tick_quality: Mapping[str, Any]
    poll_quality: Mapping[str, Any]
    cursor_summary: Mapping[str, int]
    source_identities: tuple[SourceIdentity, ...]
    symbol_specification: SymbolSpecification | None
    metrics: Mapping[str, Any]


def _rows(connection: duckdb.DuckDBPyConnection, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    cursor = connection.execute(sql, list(params))
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _table_columns(connection: duckdb.DuckDBPyConnection, table: str) -> set[str]:
    # Table names are fixed internal constants, never user input.
    rows = connection.execute(f"PRAGMA table_info('{table}')").fetchall()
    return {str(row[1]) for row in rows}


def _require_schema(connection: duckdb.DuckDBPyConnection) -> None:
    required = {
        "tick_facts": {
            "source_epoch_id", "data_record_ordinal", "symbol", "run_id",
            "batch_sequence", "tick_sequence", "tick_time_msc_server",
            "flags", "bid", "ask", "last", "boundary_status", "copy_error",
            "batch_returned_count", "batch_fresh_count", "batch_capped",
        },
        "tick_occurrence_quality": {
            "source_epoch_id", "data_record_ordinal", "source_object_id",
            "source_sha256", "quality_status", "issue_codes_json",
        },
        "tick_poll_metrics": {
            "source_epoch_id", "data_record_ordinal", "run_id", "poll_sequence",
            "symbol", "batch_sequence", "cursor_initialized_before",
            "cursor_msc_before", "cursor_occurrences_before", "returned_count",
            "copy_error", "api_status", "boundary_status", "batch_capped",
            "cursor_msc_after", "cursor_occurrences_after", "rows_persisted",
            "outcome",
        },
        "tick_poll_metric_occurrence_quality": {
            "source_epoch_id", "data_record_ordinal", "source_object_id",
            "source_sha256", "quality_status", "issue_codes_json",
        },
        "source_path_epochs": {
            "source_epoch_id", "run_id", "source_relative_path",
        },
        "symbol_specifications": {
            "source_epoch_id", "data_record_ordinal", "symbol", "tick_size", "point",
        },
        "symbol_specification_occurrence_quality": {
            "source_epoch_id", "data_record_ordinal", "source_object_id",
            "source_sha256", "quality_status", "issue_codes_json",
        },
    }
    for table, expected in required.items():
        actual = _table_columns(connection, table)
        if not actual:
            raise DuckDBAnalysisError(f"required table is missing or unreadable: {table}")
        missing = expected - actual
        if missing:
            raise DuckDBAnalysisError(
                f"{table} is missing required columns: {', '.join(sorted(missing))}"
            )


def _parse_issue_codes(value: Any, *, table: str, epoch_id: str, ordinal: int) -> tuple[str, ...]:
    if value is None or value == "":
        return ()
    try:
        decoded = json.loads(value) if isinstance(value, str) else value
    except (TypeError, json.JSONDecodeError) as exc:
        raise DuckDBAnalysisError(
            f"invalid issue_codes_json in {table} at {epoch_id}:{ordinal}"
        ) from exc
    if not isinstance(decoded, list) or any(not isinstance(item, str) or not item for item in decoded):
        raise DuckDBAnalysisError(
            f"issue_codes_json must be a list of nonblank strings in {table} at {epoch_id}:{ordinal}"
        )
    return tuple(decoded)


def _quality_status(value: Any, *, table: str, epoch_id: str, ordinal: int) -> str:
    status = str(value or "").upper()
    if status not in {"ACCEPTED", "DEGRADED", "REJECTED"}:
        raise DuckDBAnalysisError(
            f"invalid quality_status {value!r} in {table} at {epoch_id}:{ordinal}"
        )
    return status


def _decimal(value: Any, *, field: str, ordinal: int) -> Decimal:
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise DuckDBAnalysisError(f"invalid Decimal value for {field} at ordinal {ordinal}") from exc
    if not result.is_finite():
        raise DuckDBAnalysisError(f"non-finite Decimal value for {field} at ordinal {ordinal}")
    return result


def _int(value: Any, *, field: str, ordinal: int) -> int:
    if isinstance(value, bool) or value is None:
        raise DuckDBAnalysisError(f"missing or invalid integer {field} at ordinal {ordinal}")
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise DuckDBAnalysisError(f"invalid integer {field} at ordinal {ordinal}") from exc


def _read_run_epochs(
    connection: duckdb.DuckDBPyConnection, run_id: str
) -> dict[str, dict[str, Any]]:
    epochs = _rows(
        connection,
        """
        SELECT source_epoch_id, run_id, source_relative_path
        FROM source_path_epochs
        WHERE run_id = ?
        ORDER BY source_epoch_id
        """,
        (run_id,),
    )
    by_id: dict[str, dict[str, Any]] = {}
    for row in epochs:
        epoch_id = str(row["source_epoch_id"] or "")
        path = str(row["source_relative_path"] or "")
        if not epoch_id or not path or row["run_id"] != run_id:
            raise DuckDBAnalysisError("source_path_epochs contains incomplete or cross-run lineage")
        if epoch_id in by_id:
            raise DuckDBAnalysisError(f"duplicate source_epoch_id in source_path_epochs: {epoch_id}")
        by_id[epoch_id] = row
    return by_id


def _source_identity(
    row: Mapping[str, Any],
    epochs: Mapping[str, Mapping[str, Any]],
    identities: dict[str, SourceIdentity],
    *,
    table: str,
) -> SourceIdentity:
    epoch_id = str(row.get("source_epoch_id") or "")
    epoch = epochs.get(epoch_id)
    if epoch is None:
        raise DuckDBAnalysisError(f"{table} references an unknown source_epoch_id: {epoch_id}")
    if row.get("epoch_run_id") != epoch.get("run_id"):
        raise DuckDBAnalysisError(f"{table} source epoch crosses collector runs: {epoch_id}")
    object_id = str(row.get("source_object_id") or "")
    sha256 = str(row.get("source_sha256") or "").lower()
    if (
        not object_id
        or len(sha256) != 64
        or any(char not in _SHA256_HEX for char in sha256)
    ):
        raise DuckDBAnalysisError(f"{table} has incomplete source object identity for {epoch_id}")
    identity = SourceIdentity(
        source_epoch_id=epoch_id,
        source_relative_path=str(epoch["source_relative_path"]),
        source_object_id=object_id,
        source_sha256=sha256,
    )
    previous = identities.get(epoch_id)
    if previous is not None and previous != identity:
        raise DuckDBAnalysisError(f"source identity changes within one source epoch: {epoch_id}")
    identities[epoch_id] = identity
    return identity


def _load_quality_joined_rows(
    connection: duckdb.DuckDBPyConnection,
    *,
    run_id: str,
    facts_table: str,
    quality_table: str,
    epoch_ids: Sequence[str],
) -> list[dict[str, Any]]:
    if facts_table == "tick_facts":
        order_by = "f.tick_sequence, f.source_epoch_id, f.data_record_ordinal"
        columns = """
            f.source_epoch_id, f.data_record_ordinal, f.symbol, f.run_id,
            f.batch_sequence, f.tick_sequence, f.tick_time_msc_server,
            f.flags, f.bid, f.ask, f.last, f.boundary_status, f.copy_error,
            f.batch_returned_count, f.batch_fresh_count, f.batch_capped,
            q.source_object_id, q.source_sha256, q.quality_status, q.issue_codes_json,
            e.run_id AS epoch_run_id
        """
    else:
        order_by = "f.poll_sequence, f.source_epoch_id, f.data_record_ordinal"
        columns = """
            f.source_epoch_id, f.data_record_ordinal, f.run_id, f.poll_sequence,
            f.symbol, f.batch_sequence, f.cursor_initialized_before,
            f.cursor_msc_before, f.cursor_occurrences_before,
            f.returned_count, f.copy_error, f.api_status, f.boundary_status,
            f.batch_capped, f.cursor_msc_after, f.cursor_occurrences_after,
            f.rows_persisted, f.outcome,
            q.source_object_id, q.source_sha256, q.quality_status, q.issue_codes_json,
            e.run_id AS epoch_run_id
        """
    facts_count = connection.execute(
        f"SELECT COUNT(*) FROM {facts_table} WHERE run_id = ?", [run_id]
    ).fetchone()[0]
    joined = _rows(
        connection,
        f"""
        SELECT {columns}
        FROM {facts_table} f
        LEFT JOIN {quality_table} q
          ON q.source_epoch_id = f.source_epoch_id
         AND q.data_record_ordinal = f.data_record_ordinal
        LEFT JOIN source_path_epochs e
          ON e.source_epoch_id = f.source_epoch_id
        WHERE f.run_id = ?
        ORDER BY {order_by}
        """,
        (run_id,),
    )
    if len(joined) != facts_count:
        raise DuckDBAnalysisError(
            f"{facts_table} quality join expanded or lost rows: facts={facts_count}, joined={len(joined)}"
        )
    for row in joined:
        if row["quality_status"] is None:
            raise DuckDBAnalysisError(
                f"missing quality occurrence for {facts_table} at "
                f"{row['source_epoch_id']}:{row['data_record_ordinal']}"
            )
        if row["epoch_run_id"] != run_id:
            raise DuckDBAnalysisError(
                f"{facts_table} source epoch is missing or belongs to another run"
            )
    # Every quality occurrence for the selected source epochs must have a fact.
    if epoch_ids:
        placeholders = ",".join("?" for _ in epoch_ids)
        orphan_count = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM {quality_table} q
            LEFT JOIN {facts_table} f
              ON f.source_epoch_id = q.source_epoch_id
             AND f.data_record_ordinal = q.data_record_ordinal
             AND f.run_id = ?
            WHERE q.source_epoch_id IN ({placeholders})
              AND f.source_epoch_id IS NULL
              AND UPPER(q.quality_status) <> 'REJECTED'
            """,
            [run_id, *epoch_ids],
        ).fetchone()[0]
        if orphan_count:
            raise DuckDBAnalysisError(
                f"{quality_table} has {orphan_count} orphan quality occurrence(s) in selected source epochs"
            )
    return joined


def _load_rejected_orphan_quality(
    connection: duckdb.DuckDBPyConnection,
    *,
    run_id: str,
    facts_table: str,
    quality_table: str,
) -> list[dict[str, Any]]:
    """Retain valid REJECTED occurrences, which intentionally have no fact row."""
    return _rows(
        connection,
        f"""
        SELECT q.source_epoch_id, q.data_record_ordinal,
               q.source_object_id, q.source_sha256,
               q.quality_status, q.issue_codes_json,
               e.run_id AS epoch_run_id
        FROM {quality_table} q
        JOIN source_path_epochs e
          ON e.source_epoch_id = q.source_epoch_id
        LEFT JOIN {facts_table} f
          ON f.source_epoch_id = q.source_epoch_id
         AND f.data_record_ordinal = q.data_record_ordinal
         AND f.run_id = ?
        WHERE e.run_id = ?
          AND UPPER(q.quality_status) = 'REJECTED'
          AND f.source_epoch_id IS NULL
        ORDER BY q.source_epoch_id, q.data_record_ordinal
        """,
        (run_id, run_id),
    )


def _quality_summary(rows: Sequence[Mapping[str, Any]], *, table: str) -> dict[str, Any]:
    status_counts: Counter[str] = Counter()
    issue_counts: Counter[str] = Counter()
    for row in rows:
        status = _quality_status(
            row["quality_status"],
            table=table,
            epoch_id=str(row["source_epoch_id"]),
            ordinal=int(row["data_record_ordinal"]),
        )
        status_counts[status] += 1
        issue_codes = _parse_issue_codes(
            row["issue_codes_json"],
            table=table,
            epoch_id=str(row["source_epoch_id"]),
            ordinal=int(row["data_record_ordinal"]),
        )
        issue_counts.update(issue_codes)
    return {
        "occurrence_count": len(rows),
        "status_counts": {key: status_counts.get(key, 0) for key in ("ACCEPTED", "DEGRADED", "REJECTED")},
        "issue_code_counts": dict(sorted(issue_counts.items())),
    }


def _cursor_pair(row: Mapping[str, Any], suffix: str) -> tuple[int, int] | None:
    msc = row.get(f"cursor_msc_{suffix}")
    occurrences = row.get(f"cursor_occurrences_{suffix}")
    msc_valid = msc is not None and int(msc) > 0
    occurrences_valid = occurrences is not None and int(occurrences) > 0
    if msc_valid and occurrences_valid:
        return int(msc), int(occurrences)
    if not msc_valid and not occurrences_valid:
        return None
    # A half-populated pair is not a usable cursor identity.
    return None


def _batch_last_cursor(facts: Sequence[Mapping[str, Any]]) -> tuple[int, int] | None:
    if not facts:
        return None
    ordered = sorted(facts, key=lambda row: int(row["tick_sequence"]))
    last_msc = int(ordered[-1]["tick_time_msc_server"])
    occurrences = sum(1 for row in ordered if int(row["tick_time_msc_server"]) == last_msc)
    return last_msc, occurrences


def _build_verified_intervals(
    polls: Sequence[Mapping[str, Any]],
    facts_by_batch: Mapping[int, Sequence[Mapping[str, Any]]],
    *,
    run_id: str,
) -> tuple[tuple[analysis.VerifiedInterval, ...], dict[str, int]]:
    """Validate poll/batch reconciliation and project only trusted cursor advances."""
    poll_batches: set[int] = set()
    poll_sequences: list[int] = []
    summary: Counter[str] = Counter()
    intervals: list[analysis.VerifiedInterval] = []

    for poll in polls:
        poll_sequence = int(poll["poll_sequence"])
        batch_sequence = int(poll["batch_sequence"])
        poll_sequences.append(poll_sequence)
        if batch_sequence <= 0 or batch_sequence in poll_batches:
            raise DuckDBAnalysisError(f"duplicate or invalid batch_sequence in run {run_id}")
        poll_batches.add(batch_sequence)
        facts = list(facts_by_batch.get(batch_sequence, ()))
        persisted = int(poll["rows_persisted"])
        if persisted < 0 or len(facts) != persisted:
            raise DuckDBAnalysisError(
                f"poll/tick reconciliation failed for run={run_id} batch={batch_sequence}: "
                f"rows_persisted={persisted}, tick_facts={len(facts)}"
            )
        for fact in facts:
            comparisons = (
                ("symbol", fact["symbol"], poll["symbol"]),
                ("boundary_status", fact["boundary_status"], poll["boundary_status"]),
                ("copy_error", int(fact["copy_error"]), int(poll["copy_error"])),
                ("batch_returned_count", int(fact["batch_returned_count"]), int(poll["returned_count"])),
                ("batch_fresh_count", int(fact["batch_fresh_count"]), persisted),
                ("batch_capped", bool(fact["batch_capped"]), bool(poll["batch_capped"])),
            )
            for name, actual, expected in comparisons:
                if actual != expected:
                    raise DuckDBAnalysisError(
                        f"tick/poll batch metadata mismatch for batch={batch_sequence}: "
                        f"{name}={actual!r}, expected={expected!r}"
                    )

    if poll_sequences != list(range(1, len(poll_sequences) + 1)):
        raise DuckDBAnalysisError("poll_sequence values must be unique, ordered and contiguous from 1")
    unknown_batches = set(facts_by_batch) - poll_batches
    if unknown_batches:
        raise DuckDBAnalysisError(
            f"tick facts reference batch sequences with no poll record: {sorted(unknown_batches)[:8]}"
        )

    anchor: tuple[int, int] | None = None
    for poll in polls:
        boundary = str(poll["boundary_status"] or "")
        outcome = str(poll["outcome"] or "")
        api_status = str(poll["api_status"] or "")
        quality = str(poll["quality_status"] or "").upper()
        copy_error = int(poll["copy_error"])
        capped = bool(poll["batch_capped"])
        persisted = int(poll["rows_persisted"])
        returned = int(poll["returned_count"])
        before = _cursor_pair(poll, "before")
        after = _cursor_pair(poll, "after")
        facts = list(facts_by_batch.get(int(poll["batch_sequence"]), ()))

        clean_base = (
            quality == "ACCEPTED"
            and api_status == "OK"
            and copy_error == 0
            and not capped
            and outcome == "OK"
        )

        if boundary == "INITIAL_WINDOW":
            summary["initial_window_polls"] += 1
            seed_ok = (
                clean_base
                and poll["cursor_initialized_before"] is False
                and after is not None
                and persisted > 0
                and returned == persisted
            )
            if seed_ok:
                if any(str(fact["quality_status"]).upper() != "DEGRADED" for fact in facts):
                    raise DuckDBAnalysisError(
                        "successful INITIAL_WINDOW tick facts must remain DEGRADED"
                    )
                if any(str(fact["boundary_status"]) != "INITIAL_WINDOW" for fact in facts):
                    raise DuckDBAnalysisError("initial-window poll contains non-initial tick facts")
                if _batch_last_cursor(facts) != after:
                    raise DuckDBAnalysisError(
                        f"initial-window cursor does not match final persisted tick in batch {poll['batch_sequence']}"
                    )
                anchor = after
                summary["valid_initial_seeds"] += 1
            else:
                anchor = None
                summary["invalid_initial_windows"] += 1
            continue

        if boundary == "VERIFIED":
            summary["verified_boundary_polls"] += 1
        qualifies = (
            boundary == "VERIFIED"
            and clean_base
            and poll["cursor_initialized_before"] is True
            and before is not None
            and after is not None
        )
        if qualifies:
            if anchor is None:
                summary["unqualified_polls"] += 1
                continue
            if before != anchor:
                anchor = None
                summary["cursor_chain_breaks"] += 1
                continue
            if after < before:
                anchor = None
                summary["cursor_regressions"] += 1
                continue
            if after[0] == before[0]:
                if after[1] > before[1]:
                    raise UnsupportedCursorAdvanceError(
                        "same-millisecond occurrence-only cursor advance cannot be represented "
                        "by VerifiedInterval; continuity analysis stopped"
                    )
                if after == before and persisted == 0 and returned == before[1]:
                    summary["verified_noop_polls"] += 1
                    continue
                anchor = None
                summary["invalid_unchanged_cursor_polls"] += 1
                continue
            if persisted <= 0:
                anchor = None
                summary["advancing_polls_without_persisted_ticks"] += 1
                continue
            if returned - persisted != before[1]:
                anchor = None
                summary["cursor_overlap_reconciliation_failures"] += 1
                continue
            if _batch_last_cursor(facts) != after:
                anchor = None
                summary["after_cursor_fact_mismatches"] += 1
                continue
            intervals.append(
                analysis.VerifiedInterval(
                    start_msc=before[0],
                    end_msc=after[0] + 1,
                    run_id=run_id,
                )
            )
            anchor = after
            summary["verified_advancing_polls"] += 1
            continue

        # A failed/no-op poll may be retried from the same trusted cursor. It
        # cannot move the anchor or contribute coverage. Any persisted rows,
        # cap, changed/missing cursor, or unexpected response breaks the chain.
        safe_retry = (
            anchor is not None
            and before == anchor
            and after == anchor
            and persisted == 0
            and not capped
            and (returned == -1 or returned == before[1])
        )
        if safe_retry:
            summary["unchanged_unqualified_polls"] += 1
        else:
            if anchor is not None:
                summary["cursor_chain_breaks"] += 1
            anchor = None
            summary["unqualified_polls"] += 1

    # Merge only overlapping/adjacent segments from this single collector run.
    merged: list[analysis.VerifiedInterval] = []
    for item in sorted(intervals, key=lambda value: (value.start_msc, value.end_msc)):
        if not merged or item.start_msc > merged[-1].end_msc:
            merged.append(item)
        else:
            previous = merged[-1]
            merged[-1] = analysis.VerifiedInterval(
                start_msc=previous.start_msc,
                end_msc=max(previous.end_msc, item.end_msc),
                run_id=run_id,
            )

    return tuple(merged), {key: int(value) for key, value in sorted(summary.items())}


def _fingerprint(
    run_id: str,
    sources: Sequence[SourceIdentity],
    specification: SymbolSpecification | None,
) -> str:
    payload = {
        "contract": "xauusd-normalized-analysis-source-set-v1",
        "run_id": run_id,
        "symbol": EXPECTED_SYMBOL,
        "sources": [asdict(item) for item in sorted(set(sources))],
        "symbol_specification": (
            {
                "source": asdict(specification.source),
                "tick_size": str(specification.tick_size) if specification.tick_size is not None else None,
                "point": str(specification.point) if specification.point is not None else None,
                "quality_status": specification.quality_status,
                "issue_codes": list(specification.issue_codes),
            }
            if specification is not None
            else None
        ),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_run_analysis(db_path: str | Path, run_id: str) -> RunAnalysisInput:
    """Load and validate one exact XAUUSD collector run from a read-only DuckDB."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise DuckDBAnalysisError("run_id must be a nonblank exact collector run identifier")
    if not run_id.startswith("LIVE|HFMarketsKE-Live2|"):
        raise DuckDBAnalysisError(
            "only LIVE|HFMarketsKE-Live2| XAUUSD collector runs are authorized"
        )
    path = Path(db_path).expanduser()
    if not path.is_file():
        raise DuckDBAnalysisError(f"database file does not exist: {path}")

    connection = duckdb.connect(str(path), read_only=True)
    try:
        _require_schema(connection)
        epochs = _read_run_epochs(connection, run_id)
        if not epochs:
            raise DuckDBAnalysisError(f"no source_path_epochs found for run_id={run_id}")
        epoch_ids = sorted(epochs)

        tick_rows = _load_quality_joined_rows(
            connection,
            run_id=run_id,
            facts_table="tick_facts",
            quality_table="tick_occurrence_quality",
            epoch_ids=epoch_ids,
        )
        poll_rows = _load_quality_joined_rows(
            connection,
            run_id=run_id,
            facts_table="tick_poll_metrics",
            quality_table="tick_poll_metric_occurrence_quality",
            epoch_ids=epoch_ids,
        )
        tick_rejected_orphans = _load_rejected_orphan_quality(
            connection,
            run_id=run_id,
            facts_table="tick_facts",
            quality_table="tick_occurrence_quality",
        )
        poll_rejected_orphans = _load_rejected_orphan_quality(
            connection,
            run_id=run_id,
            facts_table="tick_poll_metrics",
            quality_table="tick_poll_metric_occurrence_quality",
        )
        if not tick_rows:
            raise DuckDBAnalysisError(
                f"run_id={run_id} has no tick facts; tick-derived metrics cannot be computed"
            )
        if not poll_rows:
            raise DuckDBAnalysisError(f"run_id={run_id} has no tick poll metrics")

        identities: dict[str, SourceIdentity] = {}
        ticks: list[analysis.TickObservation] = []
        for row in tick_rows:
            ordinal = int(row["data_record_ordinal"])
            if row["symbol"] != EXPECTED_SYMBOL or row["run_id"] != run_id:
                raise DuckDBAnalysisError("tick facts contain an unexpected symbol or collector run")
            quality = _quality_status(
                row["quality_status"],
                table="tick_occurrence_quality",
                epoch_id=str(row["source_epoch_id"]),
                ordinal=ordinal,
            )
            if quality == "REJECTED":
                raise DuckDBAnalysisError("rejected tick occurrence unexpectedly has a fact row")
            issues = _parse_issue_codes(
                row["issue_codes_json"],
                table="tick_occurrence_quality",
                epoch_id=str(row["source_epoch_id"]),
                ordinal=ordinal,
            )
            _ = issues  # Parsed here so malformed issue evidence fails before analysis.
            _source_identity(
                row, epochs, identities, table="tick_occurrence_quality"
            )
            ticks.append(
                analysis.TickObservation(
                    tick_sequence=_int(row["tick_sequence"], field="tick_sequence", ordinal=ordinal),
                    time_msc_server=_int(
                        row["tick_time_msc_server"], field="tick_time_msc_server", ordinal=ordinal
                    ),
                    bid=_decimal(row["bid"], field="bid", ordinal=ordinal),
                    ask=_decimal(row["ask"], field="ask", ordinal=ordinal),
                    last=_decimal(row["last"], field="last", ordinal=ordinal),
                    flags=_int(row["flags"], field="flags", ordinal=ordinal),
                    run_id=run_id,
                    quality_status=quality,
                    occurrence_id=f"{row['source_epoch_id']}:{ordinal}",
                )
            )

        sequences = [tick.tick_sequence for tick in ticks]
        if sequences != list(range(1, len(sequences) + 1)):
            raise DuckDBAnalysisError(
                "run-wide tick_sequence must be unique and contiguous from 1"
            )
        previous_time = 0
        for tick in ticks:
            if tick.time_msc_server < previous_time:
                raise DuckDBAnalysisError("tick event time moves backwards in run-wide sequence")
            previous_time = tick.time_msc_server

        poll_quality_summary = _quality_summary(
            poll_rows + poll_rejected_orphans,
            table="tick_poll_metric_occurrence_quality",
        )
        for row in poll_rows + poll_rejected_orphans:
            ordinal = int(row["data_record_ordinal"])
            if row["run_id"] != run_id or row["symbol"] != EXPECTED_SYMBOL:
                raise DuckDBAnalysisError("tick poll metrics contain an unexpected symbol or run")
            quality = str(row["quality_status"]).upper()
            if quality == "REJECTED":
                raise DuckDBAnalysisError("rejected poll occurrence unexpectedly has a fact row")
            _source_identity(
                row, epochs, identities, table="tick_poll_metric_occurrence_quality"
            )
        for row in poll_rejected_orphans:
            _source_identity(
                row, epochs, identities, table="tick_poll_metric_occurrence_quality"
            )

        tick_quality_summary = _quality_summary(
            tick_rows + tick_rejected_orphans,
            table="tick_occurrence_quality",
        )
        for row in tick_rejected_orphans:
            _source_identity(
                row, epochs, identities, table="tick_occurrence_quality"
            )

        facts_by_batch: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in tick_rows:
            facts_by_batch[int(row["batch_sequence"])].append(row)

        intervals, cursor_summary = _build_verified_intervals(
            poll_rows, facts_by_batch, run_id=run_id
        )

        spec_rows = _rows(
            connection,
            """
            SELECT s.source_epoch_id, s.data_record_ordinal, s.symbol,
                   s.tick_size, s.point,
                   q.source_object_id, q.source_sha256, q.quality_status, q.issue_codes_json,
                   e.run_id AS epoch_run_id
            FROM symbol_specifications s
            LEFT JOIN symbol_specification_occurrence_quality q
              ON q.source_epoch_id = s.source_epoch_id
             AND q.data_record_ordinal = s.data_record_ordinal
            LEFT JOIN source_path_epochs e
              ON e.source_epoch_id = s.source_epoch_id
            WHERE e.run_id = ?
            ORDER BY s.observed_server_time_calculated, s.source_epoch_id, s.data_record_ordinal
            """,
            (run_id,),
        )
        specification: SymbolSpecification | None = None
        if len(spec_rows) > 1:
            raise DuckDBAnalysisError(
                f"run_id={run_id} has multiple symbol specifications; effective spec is ambiguous"
            )
        if spec_rows:
            row = spec_rows[0]
            ordinal = int(row["data_record_ordinal"])
            if row["symbol"] != EXPECTED_SYMBOL or row["epoch_run_id"] != run_id:
                raise DuckDBAnalysisError("symbol specification has unexpected symbol or run lineage")
            if row["quality_status"] is None:
                raise DuckDBAnalysisError("symbol specification is missing its quality occurrence")
            spec_quality = _quality_status(
                row["quality_status"],
                table="symbol_specification_occurrence_quality",
                epoch_id=str(row["source_epoch_id"]),
                ordinal=ordinal,
            )
            if spec_quality == "REJECTED":
                raise DuckDBAnalysisError("rejected symbol specification unexpectedly has a fact row")
            spec_issues = _parse_issue_codes(
                row["issue_codes_json"],
                table="symbol_specification_occurrence_quality",
                epoch_id=str(row["source_epoch_id"]),
                ordinal=ordinal,
            )
            spec_source = _source_identity(
                row, epochs, identities, table="symbol_specification_occurrence_quality"
            )
            tick_size = _decimal(row["tick_size"], field="tick_size", ordinal=ordinal)
            point = _decimal(row["point"], field="point", ordinal=ordinal)
            specification = SymbolSpecification(
                tick_size=tick_size if tick_size > 0 else None,
                point=point if point > 0 else None,
                quality_status=spec_quality,
                issue_codes=spec_issues,
                source=spec_source,
            )

        if any(tick.run_id != run_id for tick in ticks):
            raise DuckDBAnalysisError("mixed collector runs are not permitted")
        start_msc = min(tick.time_msc_server for tick in ticks)
        end_msc = max(tick.time_msc_server for tick in ticks) + 1
        if end_msc <= start_msc:
            raise DuckDBAnalysisError("observed tick event-time window is invalid")

        source_identities = tuple(sorted(identities.values()))
        fingerprint = _fingerprint(run_id, source_identities, specification)
        return RunAnalysisInput(
            run_id=run_id,
            symbol=EXPECTED_SYMBOL,
            ticks=tuple(ticks),
            verified_intervals=intervals,
            window=analysis.AnalysisWindow(start_msc, end_msc),
            source_set_fingerprint=fingerprint,
            tick_quality=tick_quality_summary,
            poll_quality=poll_quality_summary,
            cursor_summary=cursor_summary,
            source_identities=source_identities,
            symbol_specification=specification,
        )
    finally:
        connection.close()


def analyze_run(run_input: RunAnalysisInput) -> RunAnalysisReport:
    """Run the existing pure metrics against one validated collector run."""
    tick_frequency = analysis.analyze_tick_frequency(
        run_input.ticks,
        window=run_input.window,
        verified_intervals=run_input.verified_intervals,
        source_set_fingerprint=run_input.source_set_fingerprint,
    )
    quote_gaps = analysis.analyze_quote_gaps(
        run_input.ticks,
        verified_intervals=run_input.verified_intervals,
        source_set_fingerprint=run_input.source_set_fingerprint,
    )
    volatility = analysis.analyze_volatility(
        run_input.ticks,
        verified_intervals=run_input.verified_intervals,
        source_set_fingerprint=run_input.source_set_fingerprint,
        price_basis="mid",
    )
    spread = None
    if (
        run_input.symbol_specification is not None
        and run_input.symbol_specification.tick_size is not None
        and run_input.symbol_specification.tick_size > 0
    ):
        spread = analysis.analyze_spread_distribution(
            run_input.ticks,
            verified_intervals=run_input.verified_intervals,
            tick_size=run_input.symbol_specification.tick_size,
            source_set_fingerprint=run_input.source_set_fingerprint,
        )

    coverage_ms = sum(
        interval.end_msc - interval.start_msc
        for interval in run_input.verified_intervals
    )
    return RunAnalysisReport(
        run_id=run_input.run_id,
        symbol=run_input.symbol,
        source_set_fingerprint=run_input.source_set_fingerprint,
        time_basis=analysis.TIME_BASIS_SERVER_MSC,
        window=run_input.window,
        observed_tick_count=len(run_input.ticks),
        observed_event_time_start_msc=run_input.window.start_msc,
        observed_event_time_end_msc_inclusive=run_input.window.end_msc - 1,
        verified_intervals=run_input.verified_intervals,
        verified_coverage_ms=coverage_ms,
        tick_quality=run_input.tick_quality,
        poll_quality=run_input.poll_quality,
        cursor_summary=run_input.cursor_summary,
        source_identities=run_input.source_identities,
        symbol_specification=run_input.symbol_specification,
        metrics={
            "tick_frequency": tick_frequency,
            "spread_distribution": spread,
            "quote_gaps": quote_gaps,
            "realized_volatility_mid": volatility,
        },
    )


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "__dataclass_fields__"):
        return {key: _jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only descriptive analysis of one normalized XAUUSD collector run"
    )
    parser.add_argument("--db", required=True, type=Path, help="schema-v2 DuckDB file")
    parser.add_argument("--run-id", required=True, help="exact collector run identifier")
    args = parser.parse_args(argv)
    try:
        run_input = load_run_analysis(args.db, args.run_id)
        report = analyze_run(run_input)
    except (DuckDBAnalysisError, analysis.AnalysisInputError, duckdb.Error) as exc:
        print(f"analysis rejected: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(_jsonable(report), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
