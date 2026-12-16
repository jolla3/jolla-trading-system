"""Typed, ordered and provenance-preserving storage for collector manifests.

The v1.05 and v1.06 manifests are append-only two-column field/value streams.
They must never be collapsed into a last-write-wins dictionary. Collector
version is checked against the verified SQLite catalogue descriptor. The
run-scope projection is authoritative only for the active source epoch.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Mapping

import duckdb

from collector_csv_common import (
    CollectorRowConversion,
    CollectorRowStructuralError,
    conversion,
    required_text,
    strict_int,
    strict_timestamp,
)
from collector_csv_contracts import (
    EXPECTED_MODE,
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    MANIFEST_HISTORY_SOURCE_CONTRACT,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    SUPPORTED_NORMALIZED_COLLECTOR_VERSIONS,
)
from source_admission import FactWriteContext, FactWriteResult

MANIFEST_QUALITY_TABLE = "collector_manifest_occurrence_quality"
MANIFEST_FACT_TABLE = "collector_manifest_entries"
MANIFEST_SCOPE_TABLE = "collector_manifest_run_scope"

_COLLECTOR_NAME = "JollaGoldReadOnlyCollector"

_RUN_STATUS_VALUES = {
    "STARTING",
    "RUNNING",
    "FAILED_NO_SYMBOLS",
    "FAILED_TIMER",
    "STOPPED",
}
_VALID_RUN_STATUS_HISTORIES = {
    ("STARTING",),
    ("STARTING", "RUNNING"),
    ("STARTING", "RUNNING", "STOPPED"),
    ("STARTING", "FAILED_NO_SYMBOLS"),
    ("STARTING", "FAILED_TIMER"),
}
_TICK_STREAM_STATUS_VALUES = {
    "INITIALIZING",
    "RETRYING_SYMBOL_INFO_ERROR",
    "RETRYING_COPY_ERROR",
    "STALLED_PERSISTENCE",
    "STALLED_COPY_ERROR",
    "STALLED_UNVERIFIED",
    "STALLED_CAP_NO_PROGRESS",
    "ACTIVE",
}

_BOOLEAN_FIELDS = {
    "account_trade_allowed",
    "account_expert_allowed",
    "terminal_trade_allowed",
}
_INTEGER_FIELDS = {
    "account_leverage",
    "terminal_build",
    "timer_milliseconds",
    "max_ticks_per_poll",
    "bar_retry_seconds",
    "initial_tick_lookback_minutes",
    "stop_reason",
    "poll_count",
}
_TIMESTAMP_FIELDS = {
    "start_server_time_calculated",
    "start_last_quote_server_time",
    "start_gmt_time",
    "stop_server_time_calculated",
    "stop_last_quote_server_time",
    "stop_gmt_time",
    "deinit_local_time",
}
_REQUIRED_SCOPE_FIELDS = {
    "collector_name",
    "collector_version",
    "run_id",
    "account_mode",
    "server",
    "configured_symbols",
}
_SINGLETON_FIELDS = {
    *_REQUIRED_SCOPE_FIELDS,
    "broker_company",
    "account_currency",
    "account_leverage",
    "account_margin_mode",
    *_BOOLEAN_FIELDS,
    "terminal_build",
    "timer_milliseconds",
    "max_ticks_per_poll",
    "bar_retry_seconds",
    "initial_tick_lookback_minutes",
    *_TIMESTAMP_FIELDS,
    "stop_reason",
    "poll_count",
}
_TICK_STATE_KEY = re.compile(
    r"tick_stream_state_(?P<symbol>[A-Za-z0-9_#.?*/:-]+)_(?P<transition>[1-9][0-9]*)\Z",
    flags=re.ASCII,
)
_FINAL_STATUS_KEY = re.compile(
    r"tick_stream_final_status_(?P<symbol>[A-Za-z0-9_#.?*/:-]+)\Z",
    flags=re.ASCII,
)
_FINAL_STALLED_KEY = re.compile(
    r"tick_stream_final_cursor_stalled_(?P<symbol>[A-Za-z0-9_#.?*/:-]+)\Z",
    flags=re.ASCII,
)

MANIFEST_HISTORY_DDL = f"""
CREATE TABLE IF NOT EXISTS {MANIFEST_QUALITY_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    source_object_id VARCHAR NOT NULL,
    source_sha256 VARCHAR NOT NULL CHECK (length(source_sha256) = 64),
    quality_status VARCHAR NOT NULL
        CHECK (quality_status IN ('ACCEPTED', 'DEGRADED', 'REJECTED')),
    issue_codes_json VARCHAR NOT NULL,
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id)
        REFERENCES source_path_epochs(source_epoch_id)
);

CREATE TABLE IF NOT EXISTS {MANIFEST_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    field VARCHAR NOT NULL CHECK (length(field) > 0),
    value VARCHAR NOT NULL,
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {MANIFEST_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);

CREATE TABLE IF NOT EXISTS {MANIFEST_SCOPE_TABLE} (
    source_epoch_id VARCHAR PRIMARY KEY,
    run_id VARCHAR NOT NULL,
    source_relative_path VARCHAR NOT NULL,
    source_object_id VARCHAR NOT NULL,
    source_sha256 VARCHAR NOT NULL CHECK (length(source_sha256) = 64),
    scope_status VARCHAR NOT NULL
        CHECK (scope_status IN ('PENDING', 'VERIFIED_XAUUSD', 'OUT_OF_SCOPE', 'CONTRADICTORY')),
    collector_name VARCHAR,
    collector_version VARCHAR,
    account_mode VARCHAR,
    server VARCHAR,
    broker_company VARCHAR,
    configured_symbols_raw VARCHAR,
    configured_symbols_json VARCHAR,
    run_status VARCHAR,
    run_status_history_json VARCHAR NOT NULL,
    issue_codes_json VARCHAR NOT NULL,
    source_record_count BIGINT NOT NULL CHECK (source_record_count >= 0),
    FOREIGN KEY (source_epoch_id)
        REFERENCES source_path_epochs(source_epoch_id)
);
"""


class ManifestHistoryError(RuntimeError):
    """A collector manifest cannot establish a coherent run history."""


def initialize_manifest_history_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create raw ordered manifest, quality and derived run-scope tables."""
    db.execute(MANIFEST_HISTORY_DDL)


def _rejected(issue: str) -> CollectorRowConversion:
    return conversion("REJECTED", {issue}, None)


def _tick_stream_key(field: str) -> re.Match[str] | None:
    return _TICK_STATE_KEY.fullmatch(field)


def _known_manifest_field(field: str) -> bool:
    return (
        field in _SINGLETON_FIELDS
        or field == "run_status"
        or _tick_stream_key(field) is not None
        or _FINAL_STATUS_KEY.fullmatch(field) is not None
        or _FINAL_STALLED_KEY.fullmatch(field) is not None
    )


def convert_manifest_history_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
    expected_collector_version: str | None = None,
) -> CollectorRowConversion:
    """Convert one ordered field/value occurrence without flattening its key.

    Complete field/value pairs remain in the fact table even when a known
    optional value is malformed. Their quality row carries the issue code.
    Only a row with no usable field/value pair is REJECTED and has no fact.
    """
    if (
        not isinstance(data_record_ordinal, int)
        or isinstance(data_record_ordinal, bool)
        or data_record_ordinal <= 0
    ):
        raise ValueError("INVALID_DATA_RECORD_ORDINAL")
    if not isinstance(expected_run_id, str) or not expected_run_id:
        raise CollectorRowStructuralError("verified source run identity is missing")
    if expected_collector_version not in SUPPORTED_NORMALIZED_COLLECTOR_VERSIONS:
        raise CollectorRowStructuralError("verified catalogue collector version is missing or unsupported")

    try:
        field = required_text(row, "field")
        value = row.get("value")
        if not isinstance(value, str):
            raise ValueError("INVALID_MANIFEST_VALUE")
    except ValueError as exc:
        return _rejected(str(exc))

    if field != field.strip():
        return conversion(
            "DEGRADED",
            {"MANIFEST_FIELD_HAS_SURROUNDING_WHITESPACE"},
            (field, value),
        )

    # These values must independently agree with the path/catalogue scope.
    expected_identity = {
        "collector_name": _COLLECTOR_NAME,
        "collector_version": expected_collector_version,
        "run_id": expected_run_id,
        "account_mode": EXPECTED_MODE,
        "server": EXPECTED_SERVER,
    }
    if field in expected_identity and value != expected_identity[field]:
        raise CollectorRowStructuralError(
            f"manifest {field!r} does not match the verified collector/source identity"
        )

    if field in _BOOLEAN_FIELDS:
        if value not in {"true", "false"}:
            return conversion("DEGRADED", {f"INVALID_BOOLEAN:{field}"}, (field, value))
    elif field in _INTEGER_FIELDS:
        try:
            strict_int(value, field, minimum=0)
        except ValueError as exc:
            return conversion("DEGRADED", {str(exc)}, (field, value))
    elif field in _TIMESTAMP_FIELDS:
        try:
            strict_timestamp(value, field)
        except ValueError as exc:
            return conversion("DEGRADED", {str(exc)}, (field, value))
    elif field in {
        "collector_name",
        "collector_version",
        "run_id",
        "account_mode",
        "broker_company",
        "server",
        "account_currency",
        "account_margin_mode",
        "configured_symbols",
    }:
        if not value:
            return conversion(
                "DEGRADED",
                {f"EMPTY_MANIFEST_VALUE:{field}"},
                (field, value),
            )
    elif field == "run_status":
        if value not in _RUN_STATUS_VALUES:
            return conversion("DEGRADED", {"UNKNOWN_RUN_STATUS"}, (field, value))
    else:
        state_match = _tick_stream_key(field)
        final_status_match = _FINAL_STATUS_KEY.fullmatch(field)
        final_stalled_match = _FINAL_STALLED_KEY.fullmatch(field)
        if expected_collector_version == "1.05" and (
            state_match is not None
            or final_status_match is not None
            or final_stalled_match is not None
            or field.startswith("tick_stream_state_")
            or field.startswith("tick_stream_final_")
        ):
            raise CollectorRowStructuralError(
                "v1.05 manifest contains v1.06-only tick-stream telemetry"
            )
        if state_match is not None or final_status_match is not None:
            if value not in _TICK_STREAM_STATUS_VALUES:
                return conversion(
                    "DEGRADED",
                    {"UNKNOWN_TICK_STREAM_STATUS"},
                    (field, value),
                )
        elif final_stalled_match is not None:
            if value not in {"true", "false"}:
                return conversion(
                    "DEGRADED",
                    {"INVALID_BOOLEAN:tick_stream_final_cursor_stalled"},
                    (field, value),
                )
        elif field.startswith("tick_stream_state_"):
            return conversion(
                "DEGRADED",
                {"MALFORMED_TICK_STREAM_TRANSITION_KEY"},
                (field, value),
            )
        else:
            return conversion(
                "DEGRADED" if not _known_manifest_field(field) else "ACCEPTED",
                {"UNKNOWN_MANIFEST_FIELD"} if not _known_manifest_field(field) else set(),
                (field, value),
            )

    return conversion("ACCEPTED", set(), (field, value))

def _parse_configured_symbols(raw: str | None) -> tuple[list[str] | None, str | None]:
    if not isinstance(raw, str) or not raw:
        return None, "CONFIGURED_SYMBOLS_MISSING"
    tokens = [part.strip() for part in raw.split(",")]
    if not tokens or any(not token for token in tokens):
        return None, "CONFIGURED_SYMBOLS_EMPTY_TOKEN"
    if len(tokens) != len(set(tokens)):
        return None, "CONFIGURED_SYMBOLS_DUPLICATE_TOKEN"
    return tokens, None


def _project_manifest_history(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
) -> None:
    """Validate the complete accepted epoch and refresh its run-scope projection.

    The query is consumed in bounded batches. Manifest metadata is small by
    design, but the projection does not materialize all source rows at once.
    """
    singleton_values: dict[str, str] = {}
    duplicate_fields: set[str] = set()
    run_status_history: list[str] = []
    tick_transitions: dict[str, list[tuple[int, int, str]]] = {}
    final_status: dict[str, str] = {}
    final_stalled: dict[str, str] = {}
    issue_codes: set[str] = set()
    source_fact_count = 0

    cursor = db.execute(
        f"""
        SELECT data_record_ordinal, field, value
        FROM {MANIFEST_FACT_TABLE}
        WHERE source_epoch_id=?
        ORDER BY data_record_ordinal
        """,
        (context.source_epoch_id,),
    )
    while True:
        batch = cursor.fetchmany(512)
        if not batch:
            break
        for ordinal, field, value in batch:
            source_fact_count += 1
            if field == "run_status":
                run_status_history.append(value)
                continue
            if field in _SINGLETON_FIELDS:
                if field in singleton_values:
                    duplicate_fields.add(field)
                else:
                    singleton_values[field] = value
                continue

            state_match = _tick_stream_key(field)
            if state_match is not None:
                symbol_slug = state_match.group("symbol")
                transition = int(state_match.group("transition"))
                tick_transitions.setdefault(symbol_slug, []).append(
                    (ordinal, transition, value)
                )
                continue

            final_status_match = _FINAL_STATUS_KEY.fullmatch(field)
            if final_status_match is not None:
                slug = final_status_match.group("symbol")
                if slug in final_status:
                    issue_codes.add("DUPLICATE_FINAL_TICK_STREAM_STATUS")
                final_status[slug] = value
                continue

            final_stalled_match = _FINAL_STALLED_KEY.fullmatch(field)
            if final_stalled_match is not None:
                slug = final_stalled_match.group("symbol")
                if slug in final_stalled:
                    issue_codes.add("DUPLICATE_FINAL_TICK_STREAM_CURSOR")
                final_stalled[slug] = value
                continue

            if field.startswith("tick_stream_state_"):
                issue_codes.add("MALFORMED_TICK_STREAM_TRANSITION_KEY")
            else:
                issue_codes.add("UNKNOWN_MANIFEST_FIELDS")

    for slug, transitions in tick_transitions.items():
        ordered = sorted(transitions, key=lambda item: item[0])
        sequence = [item[1] for item in ordered]
        if sequence != list(range(1, len(sequence) + 1)):
            issue_codes.add("TICK_STREAM_TRANSITION_SEQUENCE_INVALID")
        if any(item[2] not in _TICK_STREAM_STATUS_VALUES for item in ordered):
            issue_codes.add("UNKNOWN_TICK_STREAM_STATUS")
        if slug in final_status and ordered and final_status[slug] != ordered[-1][2]:
            issue_codes.add("FINAL_TICK_STREAM_STATUS_MISMATCH")
    for slug, status in final_status.items():
        if status not in _TICK_STREAM_STATUS_VALUES:
            issue_codes.add("UNKNOWN_TICK_STREAM_STATUS")
    for value in final_stalled.values():
        if value not in {"true", "false"}:
            issue_codes.add("INVALID_FINAL_TICK_STREAM_CURSOR")
    for slug in set(final_status) | set(final_stalled):
        if slug not in final_status or slug not in final_stalled:
            issue_codes.add("INCOMPLETE_FINAL_TICK_STREAM_FIELDS")

    if (final_status or final_stalled) and (
        not run_status_history or run_status_history[-1] != "STOPPED"
    ):
        issue_codes.add("FINAL_TICK_STREAM_FIELDS_BEFORE_STOPPED")

    rejected_count = db.execute(
        f"SELECT COUNT(*) FROM {MANIFEST_QUALITY_TABLE} "
        "WHERE source_epoch_id=? AND quality_status='REJECTED'",
        (context.source_epoch_id,),
    ).fetchone()[0]
    source_record_count = db.execute(
        f"SELECT COUNT(*) FROM {MANIFEST_QUALITY_TABLE} WHERE source_epoch_id=?",
        (context.source_epoch_id,),
    ).fetchone()[0]
    if source_record_count != context.verified_source.complete_record_count:
        issue_codes.add("MANIFEST_OCCURRENCE_COUNT_MISMATCH")
    if source_fact_count + rejected_count != source_record_count:
        issue_codes.add("MANIFEST_FACT_QUALITY_COUNT_MISMATCH")
    if rejected_count:
        issue_codes.add("REJECTED_MANIFEST_OCCURRENCES")

    for field in duplicate_fields:
        issue_codes.add(f"DUPLICATE_MANIFEST_FIELD:{field}")

    collector_name = singleton_values.get("collector_name")
    collector_version = singleton_values.get("collector_version")
    catalogued_collector_version = context.verified_source.catalogued_collector_version
    account_mode = singleton_values.get("account_mode")
    server = singleton_values.get("server")
    broker_company = singleton_values.get("broker_company")
    configured_raw = singleton_values.get("configured_symbols")
    parsed_symbols, symbols_error = _parse_configured_symbols(configured_raw)
    if symbols_error:
        issue_codes.add(symbols_error)

    valid_run_status_history = tuple(run_status_history) in _VALID_RUN_STATUS_HISTORIES
    if run_status_history and not valid_run_status_history:
        issue_codes.add("RUN_STATUS_HISTORY_INVALID")

    missing_fields = _REQUIRED_SCOPE_FIELDS.difference(singleton_values)
    if missing_fields:
        issue_codes.add("MANIFEST_SCOPE_FIELDS_MISSING")

    if parsed_symbols == [EXPECTED_SYMBOL]:
        observed_tick_symbols = (
            set(tick_transitions)
            | set(final_status)
            | set(final_stalled)
        )
        if observed_tick_symbols.difference({EXPECTED_SYMBOL}):
            issue_codes.add("TICK_STREAM_SYMBOL_NOT_CONFIGURED")

    critical_history_issues = {
        "RUN_STATUS_HISTORY_INVALID",
        "TICK_STREAM_TRANSITION_SEQUENCE_INVALID",
        "TICK_STREAM_SYMBOL_NOT_CONFIGURED",
        "UNKNOWN_TICK_STREAM_STATUS",
        "MALFORMED_TICK_STREAM_TRANSITION_KEY",
        "DUPLICATE_FINAL_TICK_STREAM_STATUS",
        "DUPLICATE_FINAL_TICK_STREAM_CURSOR",
        "INCOMPLETE_FINAL_TICK_STREAM_FIELDS",
        "FINAL_TICK_STREAM_STATUS_MISMATCH",
        "FINAL_TICK_STREAM_FIELDS_BEFORE_STOPPED",
        "INVALID_FINAL_TICK_STREAM_CURSOR",
        "MANIFEST_OCCURRENCE_COUNT_MISMATCH",
        "MANIFEST_FACT_QUALITY_COUNT_MISMATCH",
        "REJECTED_MANIFEST_OCCURRENCES",
    }
    if duplicate_fields:
        scope_status = "CONTRADICTORY"
    elif issue_codes.intersection(critical_history_issues):
        scope_status = "CONTRADICTORY"
    elif run_status_history and not valid_run_status_history:
        scope_status = "CONTRADICTORY"
    elif symbols_error == "CONFIGURED_SYMBOLS_DUPLICATE_TOKEN":
        scope_status = "CONTRADICTORY"
    elif symbols_error == "CONFIGURED_SYMBOLS_EMPTY_TOKEN":
        scope_status = "CONTRADICTORY"
    elif parsed_symbols is not None and parsed_symbols != [EXPECTED_SYMBOL]:
        scope_status = "OUT_OF_SCOPE"
    elif missing_fields or not run_status_history:
        scope_status = "PENDING"
    elif tuple(run_status_history) in {
        ("STARTING", "FAILED_NO_SYMBOLS"),
        ("STARTING", "FAILED_TIMER"),
        ("STARTING",),
    }:
        scope_status = "PENDING"
    elif (
        collector_name == _COLLECTOR_NAME
        and catalogued_collector_version in SUPPORTED_NORMALIZED_COLLECTOR_VERSIONS
        and collector_version == catalogued_collector_version
        and account_mode == EXPECTED_MODE
        and server == EXPECTED_SERVER
        and parsed_symbols == [EXPECTED_SYMBOL]
        and "RUNNING" in run_status_history
    ):
        scope_status = "VERIFIED_XAUUSD"
    else:
        scope_status = "CONTRADICTORY"

    last_status = run_status_history[-1] if run_status_history else None
    configured_json = (
        json.dumps(parsed_symbols, ensure_ascii=False, separators=(",", ":"))
        if parsed_symbols is not None
        else None
    )
    issue_json = json.dumps(sorted(issue_codes), separators=(",", ":"))
    run_status_json = json.dumps(
        run_status_history,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    db.execute(
        f"DELETE FROM {MANIFEST_SCOPE_TABLE} WHERE source_epoch_id=?",
        (context.source_epoch_id,),
    )
    db.execute(
        f"""
        INSERT INTO {MANIFEST_SCOPE_TABLE} (
            source_epoch_id, run_id, source_relative_path,
            source_object_id, source_sha256, scope_status,
            collector_name, collector_version, account_mode, server,
            broker_company, configured_symbols_raw, configured_symbols_json,
            run_status, run_status_history_json, issue_codes_json,
            source_record_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            context.source_epoch_id,
            context.key.run_id,
            context.key.source_relative_path,
            context.verified_source.source_object_id,
            context.verified_source.sha256,
            scope_status,
            collector_name,
            collector_version,
            account_mode,
            server,
            broker_company,
            configured_raw,
            configured_json,
            last_status,
            run_status_json,
            issue_json,
            source_record_count,
        ),
    )


def write_manifest_history_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Write a verified manifest and refresh its derived projection atomically."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    catalogued_version = context.verified_source.catalogued_collector_version

    def converter(row, *, data_record_ordinal: int, expected_run_id: str):
        return convert_manifest_history_row(
            row,
            data_record_ordinal=data_record_ordinal,
            expected_run_id=expected_run_id,
            expected_collector_version=catalogued_version,
        )

    result = write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=MANIFEST_HISTORY_SOURCE_CONTRACT,
        quality_table=MANIFEST_QUALITY_TABLE,
        fact_table=MANIFEST_FACT_TABLE,
        converter=converter,
        batch_size=batch_size,
    )
    _project_manifest_history(db, context)
    return result


@dataclass(frozen=True)
class VerifiedManifestScope:
    """Current manifest checkpoint that proves one run is XAUUSD-only."""

    run_id: str
    source_relative_path: str
    source_epoch_id: str
    source_object_id: str
    source_sha256: str
    record_count: int


def get_verified_xauusd_manifest_scope(
    db: duckdb.DuckDBPyConnection,
    run_id: str,
) -> VerifiedManifestScope | None:
    """Return current verified scope only for the one active manifest path."""
    if not isinstance(run_id, str):
        return None
    parts = run_id.split("|", 2)
    if len(parts) != 3 or parts[0] != EXPECTED_MODE or parts[1] != EXPECTED_SERVER:
        return None
    rows = db.execute(
        f"""
        SELECT
            c.source_relative_path,
            c.active_source_epoch_id,
            c.state,
            c.active_quarantine_event_id,
            s.scope_status,
            s.source_object_id,
            s.source_sha256,
            s.source_record_count,
            cp.source_epoch_id,
            cp.source_object_id,
            cp.source_sha256,
            cp.record_count
        FROM source_path_control AS c
        LEFT JOIN {MANIFEST_SCOPE_TABLE} AS s
          ON s.source_epoch_id=c.active_source_epoch_id
        LEFT JOIN source_path_checkpoints AS cp
          ON cp.source_epoch_id=c.active_source_epoch_id
        WHERE c.source_namespace=? AND c.run_id=?
          AND EXISTS (
              SELECT 1
              FROM source_path_epochs AS e
              WHERE e.source_epoch_id=c.active_source_epoch_id
                AND e.source_namespace=c.source_namespace
                AND e.run_id=c.run_id
                AND e.source_relative_path=c.source_relative_path
                AND e.state='ACTIVE'
          )
        """,
        (MANIFEST_HISTORY_SOURCE_NAMESPACE, run_id),
    ).fetchall()

    if len(rows) != 1:
        return None
    (
        relative_path,
        epoch_id,
        state,
        quarantine_id,
        scope_status,
        scope_object_id,
        scope_sha256,
        scope_record_count,
        checkpoint_epoch,
        checkpoint_object_id,
        checkpoint_sha256,
        checkpoint_record_count,
    ) = rows[0]
    if PurePosixPath(relative_path).parts != ("manifest.csv",):
        return None
    if not (
        isinstance(epoch_id, str)
        and state == "ACTIVE"
        and quarantine_id is None
        and scope_status == "VERIFIED_XAUUSD"
        and checkpoint_epoch == epoch_id
        and scope_object_id == checkpoint_object_id
        and scope_sha256 == checkpoint_sha256
        and scope_record_count == checkpoint_record_count
        and isinstance(scope_object_id, str)
        and isinstance(scope_sha256, str)
        and re.fullmatch(r"[0-9a-f]{64}", scope_sha256) is not None
        and isinstance(scope_record_count, int)
        and not isinstance(scope_record_count, bool)
        and scope_record_count >= 0
    ):
        return None
    return VerifiedManifestScope(
        run_id=run_id,
        source_relative_path=relative_path,
        source_epoch_id=epoch_id,
        source_object_id=scope_object_id,
        source_sha256=scope_sha256,
        record_count=scope_record_count,
    )


def has_verified_xauusd_manifest_scope(
    db: duckdb.DuckDBPyConnection,
    run_id: str,
) -> bool:
    """Boolean convenience wrapper around the current scope descriptor."""
    return get_verified_xauusd_manifest_scope(db, run_id) is not None
