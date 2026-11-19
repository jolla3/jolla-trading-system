"""Occurrence-preserving typed storage for v1.06 broker weekly session schedules."""

from __future__ import annotations

import re
from typing import Any, Mapping

import duckdb

from collector_csv_common import (
    CollectorRowConversion,
    CollectorRowStructuralError,
    conversion,
    required_text,
    strict_int,
)
from collector_csv_contracts import (
    EXPECTED_SYMBOL,
    SESSIONS_SOURCE_CONTRACT,
    SESSIONS_V1_HEADERS,
)
from source_admission import FactWriteContext, FactWriteResult

SESSION_QUALITY_TABLE = "session_schedule_occurrence_quality"
SESSION_FACT_TABLE = "session_schedules"

_SESSION_TYPES = {"QUOTE", "TRADE"}
_WEEKDAYS = {
    "SUNDAY",
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
    "SATURDAY",
}
_HHMM = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]\Z", flags=re.ASCII)

SESSION_SCHEDULE_DDL = f"""
CREATE TABLE IF NOT EXISTS {SESSION_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {SESSION_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    symbol VARCHAR NOT NULL CHECK (symbol = 'XAUUSD'),
    session_type VARCHAR NOT NULL CHECK (session_type IN ('QUOTE', 'TRADE')),
    day VARCHAR NOT NULL
        CHECK (day IN ('SUNDAY','MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY')),
    session_index BIGINT NOT NULL CHECK (session_index BETWEEN 0 AND 15),
    from_seconds_after_midnight BIGINT NOT NULL CHECK (from_seconds_after_midnight >= 0),
    to_seconds_after_midnight BIGINT NOT NULL CHECK (to_seconds_after_midnight >= 0),
    from_hhmm VARCHAR NOT NULL CHECK (regexp_full_match(from_hhmm, '[01][0-9]:[0-5][0-9]|2[0-3]:[0-5][0-9]')),
    to_hhmm VARCHAR NOT NULL CHECK (regexp_full_match(to_hhmm, '[01][0-9]:[0-5][0-9]|2[0-3]:[0-5][0-9]')),
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {SESSION_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);
"""

SESSION_FACT_VALUE_COLUMNS = SESSIONS_V1_HEADERS


def initialize_sessions_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create session facts and occurrence-quality tables."""
    db.execute(SESSION_SCHEDULE_DDL)


def _display_hhmm(seconds: int) -> str:
    minute_of_day = (seconds % 86400) // 60
    return f"{minute_of_day // 60:02d}:{minute_of_day % 60:02d}"


def _rejected(issue: str) -> CollectorRowConversion:
    return conversion("REJECTED", {issue}, None)


def convert_session_schedule_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> CollectorRowConversion:
    """Convert one broker weekly-schedule row without changing source time values."""
    if (
        not isinstance(data_record_ordinal, int)
        or isinstance(data_record_ordinal, bool)
        or data_record_ordinal <= 0
    ):
        raise ValueError("INVALID_DATA_RECORD_ORDINAL")
    if not isinstance(expected_run_id, str) or not expected_run_id:
        raise CollectorRowStructuralError("verified source run identity is missing")

    try:
        symbol = required_text(row, "symbol")
    except ValueError as exc:
        raise CollectorRowStructuralError(
            f"session row symbol identity is incomplete: {exc}"
        ) from exc
    if symbol != EXPECTED_SYMBOL:
        raise CollectorRowStructuralError(
            f"session row symbol must be {EXPECTED_SYMBOL!r}, observed {symbol!r}"
        )

    try:
        session_type = required_text(row, "session_type")
        day = required_text(row, "day")
        session_index = strict_int(row.get("session_index"), "session_index", minimum=0)
        from_seconds = strict_int(
            row.get("from_seconds_after_midnight"),
            "from_seconds_after_midnight",
            minimum=0,
        )
        to_seconds = strict_int(
            row.get("to_seconds_after_midnight"),
            "to_seconds_after_midnight",
            minimum=0,
        )
        from_hhmm = required_text(row, "from_hhmm")
        to_hhmm = required_text(row, "to_hhmm")
    except ValueError as exc:
        return _rejected(str(exc))

    if session_type not in _SESSION_TYPES:
        return _rejected("UNKNOWN_SESSION_TYPE")
    if day not in _WEEKDAYS:
        return _rejected("UNKNOWN_SESSION_DAY")
    if session_index > 15:
        return _rejected("SESSION_INDEX_OUT_OF_COLLECTOR_RANGE")
    if _HHMM.fullmatch(from_hhmm) is None:
        return _rejected("INVALID_FROM_HHMM")
    if _HHMM.fullmatch(to_hhmm) is None:
        return _rejected("INVALID_TO_HHMM")
    # The collector's TimeToString(TIME_MINUTES) emits the display hour/minute.
    # Match that representation but keep each raw integer unchanged. Any
    # cross-midnight interpretation belongs to a later explicit schedule rule.
    if from_hhmm != _display_hhmm(from_seconds):
        return _rejected("FROM_HHMM_DOES_NOT_MATCH_SECONDS")
    if to_hhmm != _display_hhmm(to_seconds):
        return _rejected("TO_HHMM_DOES_NOT_MATCH_SECONDS")

    values = (
        symbol,
        session_type,
        day,
        session_index,
        from_seconds,
        to_seconds,
        from_hhmm,
        to_hhmm,
    )
    if len(values) != len(SESSION_FACT_VALUE_COLUMNS):
        raise RuntimeError("session fact order drifted from the v1.06 CSV contract")
    return conversion("ACCEPTED", set(), values)


def write_sessions_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Write one immutable run-local schedule file in the caller's transaction."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    return write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=SESSIONS_SOURCE_CONTRACT,
        quality_table=SESSION_QUALITY_TABLE,
        fact_table=SESSION_FACT_TABLE,
        converter=convert_session_schedule_row,
        batch_size=batch_size,
    )
