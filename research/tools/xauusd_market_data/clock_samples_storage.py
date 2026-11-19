"""Typed clock samples admitted only under a verified XAUUSD manifest epoch."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

import duckdb

from collector_csv_common import (
    CollectorRowConversion,
    conversion,
    required_text,
    strict_bool,
    strict_int,
    strict_timestamp,
)
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_CONTRACT,
    CLOCK_SAMPLE_V1_HEADERS,
)
from manifest_history_storage import (
    MANIFEST_SCOPE_TABLE,
    get_verified_xauusd_manifest_scope,
)
from source_admission import FactWriteContext, FactWriteResult

CLOCK_QUALITY_TABLE = "clock_sample_occurrence_quality"
CLOCK_FACT_TABLE = "clock_samples"
CLOCK_MANIFEST_BINDING_TABLE = "clock_source_manifest_bindings"

_CLOCK_QUALITY_LABELS = {"fresh_quote_crosscheck", "calculated_only"}
_TIMESTAMP_FORMAT = "%Y.%m.%d %H:%M:%S"

CLOCK_SAMPLE_DDL = f"""
CREATE TABLE IF NOT EXISTS {CLOCK_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {CLOCK_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    poll_sequence BIGINT NOT NULL CHECK (poll_sequence > 0),
    server_time_calculated VARCHAR NOT NULL,
    last_quote_server_time VARCHAR NOT NULL,
    gmt_time VARCHAR NOT NULL,
    local_time VARCHAR NOT NULL,
    calculated_server_minus_gmt_seconds BIGINT NOT NULL,
    last_quote_lag_ms BIGINT NOT NULL,
    clock_quality VARCHAR NOT NULL,
    terminal_connected BOOLEAN NOT NULL,
    terminal_trade_allowed BOOLEAN NOT NULL,
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {CLOCK_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);

CREATE TABLE IF NOT EXISTS {CLOCK_MANIFEST_BINDING_TABLE} (
    clock_source_epoch_id VARCHAR PRIMARY KEY,
    run_id VARCHAR NOT NULL,
    manifest_source_epoch_id VARCHAR NOT NULL,
    manifest_source_relative_path VARCHAR NOT NULL,
    initial_manifest_source_object_id VARCHAR NOT NULL,
    initial_manifest_source_sha256 VARCHAR NOT NULL
        CHECK (length(initial_manifest_source_sha256) = 64),
    initial_manifest_record_count BIGINT NOT NULL
        CHECK (initial_manifest_record_count >= 0),
    bound_at TIMESTAMP NOT NULL,
    FOREIGN KEY (clock_source_epoch_id)
        REFERENCES source_path_epochs(source_epoch_id),
    FOREIGN KEY (manifest_source_epoch_id)
        REFERENCES source_path_epochs(source_epoch_id)
);
"""

CLOCK_FACT_VALUE_COLUMNS = CLOCK_SAMPLE_V1_HEADERS


class ClockManifestScopeError(RuntimeError):
    """The clock source has no current, verified XAUUSD manifest authorization."""


class ClockManifestEpochChangedError(RuntimeError):
    """An existing clock epoch cannot be extended under a different manifest epoch."""


class ClockSampleSequenceError(RuntimeError):
    """Persisted clock poll_sequence values are not strictly increasing."""


def initialize_clock_samples_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create typed clock facts, occurrence quality and manifest binding tables."""
    db.execute(CLOCK_SAMPLE_DDL)


def _datetime(token: str, field: str) -> datetime:
    value = datetime.strptime(token, _TIMESTAMP_FORMAT)
    if value.strftime(_TIMESTAMP_FORMAT) != token:
        raise ValueError(f"INVALID_TIMESTAMP_FORMAT:{field}")
    return value


def _whole_seconds(left: datetime, right: datetime) -> int:
    delta = left - right
    return delta.days * 86400 + delta.seconds


def _rejected(issue: str) -> CollectorRowConversion:
    return conversion("REJECTED", {issue}, None)


def convert_clock_sample_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> CollectorRowConversion:
    """Convert one source occurrence while preserving its naive clock strings."""
    if (
        not isinstance(data_record_ordinal, int)
        or isinstance(data_record_ordinal, bool)
        or data_record_ordinal <= 0
    ):
        raise ValueError("INVALID_DATA_RECORD_ORDINAL")
    if not isinstance(expected_run_id, str) or not expected_run_id:
        raise ValueError("INVALID_EXPECTED_RUN_ID")

    try:
        poll_sequence = strict_int(row.get("poll_sequence"), "poll_sequence", minimum=1)
        server_time = strict_timestamp(row.get("server_time_calculated"), "server_time_calculated")
        last_quote_time = strict_timestamp(row.get("last_quote_server_time"), "last_quote_server_time")
        gmt_time = strict_timestamp(row.get("gmt_time"), "gmt_time")
        local_time = strict_timestamp(row.get("local_time"), "local_time")
        server_minus_gmt = strict_int(
            row.get("calculated_server_minus_gmt_seconds"),
            "calculated_server_minus_gmt_seconds",
        )
        last_quote_lag_ms = strict_int(row.get("last_quote_lag_ms"), "last_quote_lag_ms")
        clock_quality = required_text(row, "clock_quality")
        terminal_connected = strict_bool(row.get("terminal_connected"), "terminal_connected")
        terminal_trade_allowed = strict_bool(
            row.get("terminal_trade_allowed"),
            "terminal_trade_allowed",
        )
    except ValueError as exc:
        return _rejected(str(exc))

    server_dt = _datetime(server_time, "server_time_calculated")
    last_quote_dt = _datetime(last_quote_time, "last_quote_server_time")
    gmt_dt = _datetime(gmt_time, "gmt_time")
    _datetime(local_time, "local_time")

    if server_minus_gmt != _whole_seconds(server_dt, gmt_dt):
        return _rejected("CALCULATED_SERVER_GMT_OFFSET_MISMATCH")
    if last_quote_lag_ms != _whole_seconds(server_dt, last_quote_dt) * 1000:
        return _rejected("LAST_QUOTE_LAG_MISMATCH")

    issues: set[str] = set()
    expected_quality = (
        "fresh_quote_crosscheck"
        if abs(last_quote_lag_ms) <= 5000
        else "calculated_only"
    )
    if clock_quality not in _CLOCK_QUALITY_LABELS:
        issues.add("UNKNOWN_CLOCK_QUALITY")
    elif clock_quality != expected_quality:
        issues.add("CLOCK_QUALITY_LABEL_CONTRADICTS_LAG")

    if not terminal_connected:
        issues.add("TERMINAL_DISCONNECTED")

    values = (
        poll_sequence,
        server_time,
        last_quote_time,
        gmt_time,
        local_time,
        server_minus_gmt,
        last_quote_lag_ms,
        clock_quality,
        terminal_connected,
        terminal_trade_allowed,
    )
    if len(values) != len(CLOCK_FACT_VALUE_COLUMNS):
        raise RuntimeError("clock fact value order drifted from the v1.06 CSV contract")
    return conversion("DEGRADED" if issues else "ACCEPTED", issues, values)


def _bind_manifest_epoch(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
) -> None:
    """Bind a clock source epoch to one manifest epoch, not one frozen manifest revision.

    The manifest is append-only. Its current object hash and record count can
    change while the source epoch stays ACTIVE and VERIFIED_XAUUSD. We re-check
    that current projection/checkpoint pair on every clock append, but only the
    manifest source epoch itself is immutable for this clock source epoch.
    """
    scope = get_verified_xauusd_manifest_scope(db, context.key.run_id)
    if scope is None:
        raise ClockManifestScopeError(
            "clock samples require the current ACTIVE, non-quarantined VERIFIED_XAUUSD manifest scope"
        )

    existing_rows = db.execute(
        f"""
        SELECT run_id, manifest_source_epoch_id, manifest_source_relative_path
        FROM {CLOCK_MANIFEST_BINDING_TABLE}
        WHERE clock_source_epoch_id=?
        """,
        (context.source_epoch_id,),
    ).fetchall()
    if len(existing_rows) > 1:
        raise ClockManifestScopeError(
            "clock source epoch has multiple manifest bindings; reconcile before writing"
        )
    existing = existing_rows[0] if existing_rows else None

    if existing is None:
        if context.action not in {"BASELINE", "RECONCILIATION"}:
            raise ClockManifestScopeError(
                "existing clock source epoch is missing its original manifest binding; reconcile before writing"
            )
        db.execute(
            f"""
            INSERT INTO {CLOCK_MANIFEST_BINDING_TABLE} (
                clock_source_epoch_id, run_id, manifest_source_epoch_id,
                manifest_source_relative_path,
                initial_manifest_source_object_id,
                initial_manifest_source_sha256,
                initial_manifest_record_count, bound_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                context.source_epoch_id,
                context.key.run_id,
                scope.source_epoch_id,
                scope.source_relative_path,
                scope.source_object_id,
                scope.source_sha256,
                scope.record_count,
                datetime.now(timezone.utc).replace(tzinfo=None),
            ),
        )
        return

    bound_run_id, bound_manifest_epoch_id, bound_manifest_path = existing
    if (
        bound_run_id != context.key.run_id
        or bound_manifest_epoch_id != scope.source_epoch_id
        or bound_manifest_path != scope.source_relative_path
    ):
        raise ClockManifestEpochChangedError(
            "clock source epoch is bound to a different manifest epoch; reconcile the clock path before appending"
        )


def _verify_monotonic_poll_sequence(
    db: duckdb.DuckDBPyConnection,
    source_epoch_id: str,
) -> None:
    has_regression = db.execute(
        f"""
        SELECT EXISTS (
            SELECT 1
            FROM (
                SELECT
                    poll_sequence,
                    LAG(poll_sequence) OVER (ORDER BY data_record_ordinal) AS previous_poll_sequence
                FROM {CLOCK_FACT_TABLE}
                WHERE source_epoch_id=?
            ) AS ordered_samples
            WHERE previous_poll_sequence IS NOT NULL
              AND poll_sequence <= previous_poll_sequence
        )
        """,
        (source_epoch_id,),
    ).fetchall()[0][0]
    if has_regression:
        raise ClockSampleSequenceError(
            "clock poll_sequence must strictly increase in logical source-record order"
        )


def write_clock_samples_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Write clock facts after manifest authorization in the caller's transaction."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    # This must run before the first clock fact write and inside apply_snapshot().
    _bind_manifest_epoch(db, context)

    result = write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=CLOCK_SAMPLE_SOURCE_CONTRACT,
        quality_table=CLOCK_QUALITY_TABLE,
        fact_table=CLOCK_FACT_TABLE,
        converter=convert_clock_sample_row,
        batch_size=batch_size,
    )

    _verify_monotonic_poll_sequence(db, context.source_epoch_id)
    return result
