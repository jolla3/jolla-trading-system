"""Typed storage and conversion for collector v1.06 tick-poll observations."""

from __future__ import annotations

from typing import Any, Mapping

import duckdb

from collector_csv_common import (
    CollectorRowConversion,
    CollectorRowStructuralError,
    conversion,
    optional_text,
    required_text,
    strict_bool,
    strict_int,
    strict_timestamp,
    validate_run_identity,
)
from collector_csv_contracts import (
    POLL_METRICS_SOURCE_CONTRACT,
    POLL_METRICS_SOURCE_NAMESPACE,
    POLL_METRICS_V1_HEADERS,
)
from source_admission import FactWriteContext, FactWriteResult

POLL_QUALITY_TABLE = "tick_poll_metric_occurrence_quality"
POLL_FACT_TABLE = "tick_poll_metrics"

POLL_METRICS_DDL = f"""
CREATE TABLE IF NOT EXISTS {POLL_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {POLL_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    run_id VARCHAR NOT NULL,
    poll_sequence BIGINT NOT NULL CHECK (poll_sequence > 0),
    symbol VARCHAR NOT NULL CHECK (symbol = 'XAUUSD'),
    batch_sequence BIGINT NOT NULL CHECK (batch_sequence >= 0),
    requested_from_msc BIGINT NOT NULL CHECK (requested_from_msc > 0),
    requested_count BIGINT NOT NULL CHECK (requested_count > 0),
    cursor_initialized_before BOOLEAN NOT NULL,
    cursor_msc_before BIGINT NOT NULL CHECK (cursor_msc_before >= 0),
    cursor_occurrences_before BIGINT NOT NULL CHECK (cursor_occurrences_before >= 0),
    call_started_server_time_calculated VARCHAR NOT NULL,
    call_finished_server_time_calculated VARCHAR NOT NULL,
    call_started_gmt_time VARCHAR NOT NULL,
    call_finished_gmt_time VARCHAR NOT NULL,
    started_monotonic_us BIGINT NOT NULL CHECK (started_monotonic_us >= 0),
    finished_monotonic_us BIGINT NOT NULL CHECK (finished_monotonic_us >= started_monotonic_us),
    duration_us BIGINT NOT NULL CHECK (duration_us = finished_monotonic_us - started_monotonic_us),
    returned_count BIGINT NOT NULL CHECK (returned_count >= -1 AND returned_count <= requested_count),
    copy_error BIGINT NOT NULL CHECK (copy_error >= 0),
    api_status VARCHAR NOT NULL,
    boundary_status VARCHAR NOT NULL,
    batch_capped BOOLEAN NOT NULL,
    cursor_msc_after BIGINT NOT NULL CHECK (cursor_msc_after >= 0),
    cursor_occurrences_after BIGINT NOT NULL CHECK (cursor_occurrences_after >= 0),
    rows_persisted BIGINT NOT NULL CHECK (rows_persisted >= 0 AND rows_persisted <= CASE WHEN returned_count > 0 THEN returned_count ELSE 0 END),
    outcome VARCHAR NOT NULL,
    CHECK ((cursor_msc_before = 0) = (cursor_occurrences_before = 0)),
    CHECK ((cursor_msc_after = 0) = (cursor_occurrences_after = 0)),
    CHECK (cursor_initialized_before OR (cursor_msc_before = 0 AND cursor_occurrences_before = 0)),
    CHECK ((returned_count = requested_count) = batch_capped),
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {POLL_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);
"""


class PollMetricConversionError(RuntimeError):
    """Internal conversion failure. Source identity failures use structural errors."""


def initialize_tick_poll_metrics_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create poll-metrics fact and occurrence-quality tables."""
    db.execute(POLL_METRICS_DDL)


def _expected_run_id(context: FactWriteContext) -> str:
    parts = context.key.run_id.split("|", 2)
    if len(parts) != 3:
        raise CollectorRowStructuralError("collector source key has invalid run identity")
    return parts[2]


def convert_tick_poll_metric_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> CollectorRowConversion:
    """Convert one complete logical poll record without rounding or coercion."""
    if (
        not isinstance(data_record_ordinal, int)
        or isinstance(data_record_ordinal, bool)
        or data_record_ordinal <= 0
    ):
        raise ValueError("INVALID_DATA_RECORD_ORDINAL")
    validate_run_identity(row, expected_run_id=expected_run_id, symbol="XAUUSD")

    issues: set[str] = set()
    try:
        run_id = required_text(row, "run_id")
        poll_sequence = strict_int(row.get("poll_sequence"), "poll_sequence", minimum=1)
        symbol = required_text(row, "symbol")
        batch_sequence = strict_int(row.get("batch_sequence"), "batch_sequence", minimum=0)
        requested_from_msc = strict_int(row.get("requested_from_msc"), "requested_from_msc", minimum=1)
        requested_count = strict_int(row.get("requested_count"), "requested_count", minimum=1)
        cursor_initialized_before = strict_bool(row.get("cursor_initialized_before"), "cursor_initialized_before")
        cursor_msc_before = strict_int(row.get("cursor_msc_before"), "cursor_msc_before", minimum=0)
        cursor_occurrences_before = strict_int(row.get("cursor_occurrences_before"), "cursor_occurrences_before", minimum=0)
        call_started_server_time_calculated = strict_timestamp(
            row.get("call_started_server_time_calculated"),
            "call_started_server_time_calculated",
        )
        call_finished_server_time_calculated = strict_timestamp(
            row.get("call_finished_server_time_calculated"),
            "call_finished_server_time_calculated",
        )
        call_started_gmt_time = strict_timestamp(row.get("call_started_gmt_time"), "call_started_gmt_time")
        call_finished_gmt_time = strict_timestamp(row.get("call_finished_gmt_time"), "call_finished_gmt_time")
        started_monotonic_us = strict_int(row.get("started_monotonic_us"), "started_monotonic_us", minimum=0)
        finished_monotonic_us = strict_int(row.get("finished_monotonic_us"), "finished_monotonic_us", minimum=0)
        duration_us = strict_int(row.get("duration_us"), "duration_us", minimum=0)
        returned_count = strict_int(row.get("returned_count"), "returned_count", minimum=-1)
        copy_error = strict_int(row.get("copy_error"), "copy_error", minimum=0)
        api_status = required_text(row, "api_status")
        boundary_status = required_text(row, "boundary_status")
        batch_capped = strict_bool(row.get("batch_capped"), "batch_capped")
        cursor_msc_after = strict_int(row.get("cursor_msc_after"), "cursor_msc_after", minimum=0)
        cursor_occurrences_after = strict_int(row.get("cursor_occurrences_after"), "cursor_occurrences_after", minimum=0)
        rows_persisted = strict_int(row.get("rows_persisted"), "rows_persisted", minimum=0)
        outcome = required_text(row, "outcome")
    except ValueError as exc:
        return conversion("REJECTED", {str(exc)}, None)

    rejected: set[str] = set()
    if cursor_msc_before == 0 and cursor_occurrences_before != 0:
        rejected.add("CURSOR_BEFORE_OCCURRENCE_WITHOUT_TIMESTAMP")
    if cursor_msc_before > 0 and cursor_occurrences_before == 0:
        rejected.add("CURSOR_BEFORE_TIMESTAMP_WITHOUT_OCCURRENCE")
    if not cursor_initialized_before and (cursor_msc_before != 0 or cursor_occurrences_before != 0):
        rejected.add("UNINITIALIZED_CURSOR_HAS_VALUE")
    if (cursor_msc_after == 0) != (cursor_occurrences_after == 0):
        rejected.add("CURSOR_AFTER_TIMESTAMP_OCCURRENCE_MISMATCH")
    if finished_monotonic_us < started_monotonic_us:
        rejected.add("MONOTONIC_FINISH_PRECEDES_START")
    elif duration_us != finished_monotonic_us - started_monotonic_us:
        rejected.add("DURATION_DIFFERS_FROM_MONOTONIC_INTERVAL")
    if returned_count < -1 or returned_count > requested_count:
        rejected.add("RETURNED_COUNT_OUT_OF_RANGE")
    if rows_persisted > max(returned_count, 0):
        rejected.add("PERSISTED_ROWS_EXCEED_RETURNED_COUNT")
    if returned_count > 0 and batch_sequence == 0:
        rejected.add("RETURNED_BATCH_HAS_ZERO_SEQUENCE")
    if returned_count <= 0 and batch_capped:
        rejected.add("EMPTY_OR_FAILED_POLL_MARKED_CAPPED")
    if batch_capped != (returned_count == requested_count):
        rejected.add("BATCH_CAP_FLAG_CONTRADICTS_RETURN_COUNT")

    known_api = {"ERROR", "EMPTY", "EMPTY_ERROR", "OK", "PARTIAL_ERROR"}
    expected_api = (
        "ERROR" if returned_count == -1
        else ("EMPTY" if copy_error == 0 else "EMPTY_ERROR") if returned_count == 0
        else ("OK" if copy_error == 0 else "PARTIAL_ERROR")
    )
    if api_status in known_api and api_status != expected_api:
        rejected.add("API_STATUS_CONTRADICTS_RETURN_OR_ERROR")
    elif api_status not in known_api:
        issues.add("UNKNOWN_API_STATUS")

    known_boundaries = {"NOT_APPLICABLE", "INITIAL_WINDOW", "VERIFIED", "UNVERIFIED"}
    if boundary_status in known_boundaries:
        if returned_count <= 0 and boundary_status != "NOT_APPLICABLE":
            rejected.add("EMPTY_POLL_HAS_BOUNDARY_STATUS")
        elif returned_count > 0 and boundary_status == "NOT_APPLICABLE":
            rejected.add("RETURNED_BATCH_MISSING_BOUNDARY_STATUS")
        elif boundary_status == "INITIAL_WINDOW" and cursor_initialized_before:
            rejected.add("INITIAL_WINDOW_WITH_INITIALIZED_CURSOR")
        elif boundary_status == "VERIFIED" and not cursor_initialized_before:
            rejected.add("VERIFIED_BOUNDARY_WITH_UNINITIALIZED_CURSOR")
    else:
        issues.add("UNKNOWN_BOUNDARY_STATUS")

    known_outcomes = {
        "API_ERROR",
        "NO_NEW_TICKS",
        "EMPTY_WITH_ERROR",
        "PERSISTENCE_FAILED",
        "PARTIAL_API_ERROR_PAUSED",
        "UNVERIFIED_PAUSED",
        "CAP_NO_PROGRESS_PAUSED",
        "CAP_CONTINUE",
        "OK",
    }
    if outcome in known_outcomes:
        if returned_count == -1:
            expected_outcomes = {"API_ERROR"}
        elif returned_count == 0 and copy_error == 0:
            expected_outcomes = {"NO_NEW_TICKS"}
        elif returned_count == 0:
            expected_outcomes = {"EMPTY_WITH_ERROR"}
        elif outcome == "PERSISTENCE_FAILED":
            expected_outcomes = {"PERSISTENCE_FAILED"}
        elif copy_error != 0:
            expected_outcomes = {"PARTIAL_API_ERROR_PAUSED"}
        elif boundary_status == "UNVERIFIED":
            expected_outcomes = {"UNVERIFIED_PAUSED"}
        elif boundary_status not in known_boundaries:
            expected_outcomes = (
                {"UNVERIFIED_PAUSED", "CAP_NO_PROGRESS_PAUSED", "CAP_CONTINUE"}
                if batch_capped
                else {"UNVERIFIED_PAUSED", "OK"}
            )
        elif batch_capped:
            expected_outcomes = {"CAP_NO_PROGRESS_PAUSED", "CAP_CONTINUE"}
        else:
            expected_outcomes = {"OK"}
        if outcome not in expected_outcomes:
            rejected.add("OUTCOME_CONTRADICTS_POLL_STATE")
        if outcome in {"CAP_NO_PROGRESS_PAUSED", "CAP_CONTINUE"} and not batch_capped:
            rejected.add("CAP_OUTCOME_WITHOUT_CAPPED_BATCH")
        if outcome == "CAP_NO_PROGRESS_PAUSED" and (
            cursor_msc_after != cursor_msc_before
            or cursor_occurrences_after != cursor_occurrences_before
        ):
            rejected.add("CAP_NO_PROGRESS_OUTCOME_ADVANCED_CURSOR")
    else:
        issues.add("UNKNOWN_POLL_OUTCOME")

    # Non-OK outcomes are preserved as operational evidence rather than dropped.
    degraded_outcomes = {
        "API_ERROR",
        "EMPTY_WITH_ERROR",
        "PERSISTENCE_FAILED",
        "PARTIAL_API_ERROR_PAUSED",
        "UNVERIFIED_PAUSED",
        "CAP_NO_PROGRESS_PAUSED",
        "CAP_CONTINUE",
    }
    if outcome in degraded_outcomes:
        issues.add(outcome)
    if boundary_status == "UNVERIFIED":
        issues.add("UNVERIFIED_CURSOR_BOUNDARY")
    if copy_error != 0:
        issues.add("COPY_TICKS_ERROR")
    if batch_capped:
        issues.add("BATCH_CAPPED")

    if rejected:
        return conversion("REJECTED", rejected, None)

    status = "DEGRADED" if issues else "ACCEPTED"
    fact_values = (
        run_id,
        poll_sequence,
        symbol,
        batch_sequence,
        requested_from_msc,
        requested_count,
        cursor_initialized_before,
        cursor_msc_before,
        cursor_occurrences_before,
        call_started_server_time_calculated,
        call_finished_server_time_calculated,
        call_started_gmt_time,
        call_finished_gmt_time,
        started_monotonic_us,
        finished_monotonic_us,
        duration_us,
        returned_count,
        copy_error,
        api_status,
        boundary_status,
        batch_capped,
        cursor_msc_after,
        cursor_occurrences_after,
        rows_persisted,
        outcome,
    )
    if len(fact_values) != len(POLL_METRICS_V1_HEADERS):
        raise RuntimeError("poll fact column order drifted from collector CSV contract")
    return conversion(status, issues, fact_values)


def write_tick_poll_metrics_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Boundedly load one poll-metrics source object in the caller-owned transaction."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    return write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=POLL_METRICS_SOURCE_CONTRACT,
        quality_table=POLL_QUALITY_TABLE,
        fact_table=POLL_FACT_TABLE,
        converter=convert_tick_poll_metric_row,
        batch_size=batch_size,
    )
