"""Typed storage and conversion for collector v1.06 operational events."""

from __future__ import annotations

from typing import Any, Mapping

import duckdb

from collector_csv_common import (
    CollectorRowConversion,
    CollectorRowStructuralError,
    conversion,
    optional_text,
    required_text,
    strict_int,
    strict_timestamp,
    validate_run_identity,
)
from collector_csv_contracts import (
    COLLECTOR_EVENTS_SOURCE_CONTRACT,
    COLLECTOR_EVENTS_V1_HEADERS,
    KNOWN_V105_MALFORMED_EVENT_DETAIL_PREFIX,
    KNOWN_V105_MALFORMED_EVENT_ORDINAL,
    KNOWN_V105_MALFORMED_EVENT_PATH,
    KNOWN_V105_MALFORMED_EVENT_RUN_ID,
    KNOWN_V105_MALFORMED_EVENT_RUN_ID_FIELD,
    KNOWN_V105_MALFORMED_EVENT_SHA256,
    KNOWN_V105_MALFORMED_EVENT_SURPLUS_FIELD,
)
from source_admission import FactWriteContext, FactWriteResult

EVENT_QUALITY_TABLE = "collector_event_occurrence_quality"
EVENT_FACT_TABLE = "collector_events"
_KNOWN_MALFORMED_EVENT_ROW = (
    KNOWN_V105_MALFORMED_EVENT_RUN_ID,
    KNOWN_V105_MALFORMED_EVENT_PATH,
    KNOWN_V105_MALFORMED_EVENT_ORDINAL,
)

COLLECTOR_EVENTS_DDL = f"""
CREATE TABLE IF NOT EXISTS {EVENT_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {EVENT_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    capture_server_time_calculated VARCHAR NOT NULL,
    last_quote_server_time VARCHAR NOT NULL,
    capture_gmt_time VARCHAR NOT NULL,
    capture_local_time VARCHAR NOT NULL,
    calculated_server_minus_gmt_seconds BIGINT NOT NULL,
    last_quote_lag_ms BIGINT NOT NULL,
    clock_quality VARCHAR NOT NULL,
    poll_sequence BIGINT NOT NULL CHECK (poll_sequence >= 0),
    code VARCHAR NOT NULL CHECK (length(code) > 0),
    symbol VARCHAR NOT NULL,
    detail VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    batch_sequence BIGINT NOT NULL CHECK (batch_sequence >= 0),
    interval_start_msc BIGINT NOT NULL CHECK (interval_start_msc >= 0),
    interval_end_msc BIGINT NOT NULL CHECK (interval_end_msc >= 0),
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {EVENT_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);
"""


def initialize_collector_events_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create collector-event fact and occurrence-quality tables."""
    db.execute(COLLECTOR_EVENTS_DDL)


def convert_collector_event_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> CollectorRowConversion:
    """Convert one event without treating event code or payload as identity."""
    if (
        not isinstance(data_record_ordinal, int)
        or isinstance(data_record_ordinal, bool)
        or data_record_ordinal <= 0
    ):
        raise ValueError("INVALID_DATA_RECORD_ORDINAL")
    validate_run_identity(row, expected_run_id=expected_run_id)

    issues: set[str] = set()
    try:
        capture_server_time_calculated = strict_timestamp(
            row.get("capture_server_time_calculated"),
            "capture_server_time_calculated",
        )
        last_quote_server_time = strict_timestamp(
            row.get("last_quote_server_time"),
            "last_quote_server_time",
        )
        capture_gmt_time = strict_timestamp(row.get("capture_gmt_time"), "capture_gmt_time")
        capture_local_time = strict_timestamp(row.get("capture_local_time"), "capture_local_time")
        calculated_server_minus_gmt_seconds = strict_int(
            row.get("calculated_server_minus_gmt_seconds"),
            "calculated_server_minus_gmt_seconds",
        )
        last_quote_lag_ms = strict_int(row.get("last_quote_lag_ms"), "last_quote_lag_ms")
        clock_quality = required_text(row, "clock_quality")
        poll_sequence = strict_int(row.get("poll_sequence"), "poll_sequence", minimum=0)
        code = required_text(row, "code")
        symbol = optional_text(row, "symbol")
        detail = optional_text(row, "detail")
        run_id = required_text(row, "run_id")
        batch_sequence = strict_int(row.get("batch_sequence"), "batch_sequence", minimum=0)
        interval_start_msc = strict_int(row.get("interval_start_msc"), "interval_start_msc", minimum=0)
        interval_end_msc = strict_int(row.get("interval_end_msc"), "interval_end_msc", minimum=0)
    except ValueError as exc:
        return conversion("REJECTED", {str(exc)}, None)

    if clock_quality not in {"fresh_quote_crosscheck", "calculated_only"}:
        issues.add("UNKNOWN_CLOCK_QUALITY")
    elif clock_quality == "fresh_quote_crosscheck" and abs(last_quote_lag_ms) > 5000:
        issues.add("CLOCK_QUALITY_LABEL_CONTRADICTS_LAG")
    elif clock_quality == "calculated_only" and abs(last_quote_lag_ms) <= 5000:
        issues.add("CLOCK_QUALITY_LABEL_CONTRADICTS_LAG")

    if interval_start_msc > 0 and interval_end_msc > 0 and interval_end_msc < interval_start_msc:
        issues.add("INTERVAL_ENDPOINT_ORDER_REVERSED")
    if (interval_start_msc == 0) != (interval_end_msc == 0):
        issues.add("PARTIAL_INTERVAL_ENDPOINTS")

    fact_values = (
        capture_server_time_calculated,
        last_quote_server_time,
        capture_gmt_time,
        capture_local_time,
        calculated_server_minus_gmt_seconds,
        last_quote_lag_ms,
        clock_quality,
        poll_sequence,
        code,
        symbol,
        detail,
        run_id,
        batch_sequence,
        interval_start_msc,
        interval_end_msc,
    )
    if len(fact_values) != len(COLLECTOR_EVENTS_V1_HEADERS):
        raise RuntimeError("event fact column order drifted from collector CSV contract")
    return conversion("DEGRADED" if issues else "ACCEPTED", issues, fact_values)


def write_collector_events_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Boundedly load one events source object in the caller-owned transaction."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    rejected_surplus_field_ordinals = (
        frozenset({_KNOWN_MALFORMED_EVENT_ROW[2]})
        if (
            context.key.run_id == _KNOWN_MALFORMED_EVENT_ROW[0]
            and context.key.source_relative_path == _KNOWN_MALFORMED_EVENT_ROW[1]
            and context.verified_source.catalogued_collector_version == "1.05"
            and context.verified_source.sha256 == KNOWN_V105_MALFORMED_EVENT_SHA256
        )
        else frozenset()
    )

    def verified_event_converter(
        row: Mapping[str, Any],
        *,
        data_record_ordinal: int,
        expected_run_id: str,
    ) -> CollectorRowConversion:
        if rejected_surplus_field_ordinals and data_record_ordinal == KNOWN_V105_MALFORMED_EVENT_ORDINAL:
            surplus = getattr(row, "surplus_fields", ())
            if not (
                len(surplus) == 1
                and surplus[0] == KNOWN_V105_MALFORMED_EVENT_SURPLUS_FIELD
                and row.get("code") == "TICK_CURSOR_PAUSED_COPY_ERROR"
                and row.get("symbol") == "XAUUSD"
                and row.get("detail") == KNOWN_V105_MALFORMED_EVENT_DETAIL_PREFIX
                and row.get("run_id") == KNOWN_V105_MALFORMED_EVENT_RUN_ID_FIELD
                and row.get("batch_sequence") == expected_run_id
                and row.get("interval_start_msc") == "1"
                and row.get("interval_end_msc") == "1794613499938"
            ):
                raise CollectorRowStructuralError(
                    "the SHA-bound malformed event no longer has its exact shifted identity layout"
                )
            # The unquoted comma shifted the CSV run suffix into batch_sequence.
            # Restore only the identity cell for the ordinary converter check;
            # the generic writer then forces this occurrence to REJECTED/no-fact.
            identity_checked_row = dict(row)
            identity_checked_row["run_id"] = expected_run_id
            return convert_collector_event_row(
                identity_checked_row,
                data_record_ordinal=data_record_ordinal,
                expected_run_id=expected_run_id,
            )
        return convert_collector_event_row(
            row,
            data_record_ordinal=data_record_ordinal,
            expected_run_id=expected_run_id,
        )

    return write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=COLLECTOR_EVENTS_SOURCE_CONTRACT,
        quality_table=EVENT_QUALITY_TABLE,
        fact_table=EVENT_FACT_TABLE,
        converter=verified_event_converter,
        batch_size=batch_size,
        rejected_surplus_field_ordinals=rejected_surplus_field_ordinals,
    )
