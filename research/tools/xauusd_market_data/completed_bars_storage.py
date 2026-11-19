"""Typed, occurrence-preserving storage for v1.06 completed bars."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath
from typing import Any, Callable, Mapping

import duckdb

from collector_csv_common import (
    CollectorRowConversion,
    CollectorRowStructuralError,
    conversion,
    required_text,
    strict_bool,
    strict_int,
    strict_timestamp,
)
from collector_csv_contracts import (
    COMPLETED_BAR_FILENAME_PATTERN,
    COMPLETED_BAR_SOURCE_CONTRACT,
    COMPLETED_BAR_V1_HEADERS,
    EXPECTED_SYMBOL,
    SUPPORTED_BAR_TIMEFRAMES,
)
from source_admission import FactWriteContext, FactWriteResult

COMPLETED_BAR_QUALITY_TABLE = "completed_bar_occurrence_quality"
COMPLETED_BAR_FACT_TABLE = "completed_bars"

_TIMESTAMP_FORMAT = "%Y.%m.%d %H:%M:%S"
_DECIMAL_TOKEN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z", flags=re.ASCII)

COMPLETED_BAR_DDL = f"""
CREATE TABLE IF NOT EXISTS {COMPLETED_BAR_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {COMPLETED_BAR_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    symbol VARCHAR NOT NULL CHECK (symbol = 'XAUUSD'),
    timeframe VARCHAR NOT NULL
        CHECK (timeframe IN ('PERIOD_M1','PERIOD_M5','PERIOD_M15','PERIOD_H1','PERIOD_H4')),
    bar_open_server_time VARCHAR NOT NULL,
    open DECIMAL(18, 10) NOT NULL CHECK (open > 0),
    high DECIMAL(18, 10) NOT NULL CHECK (high > 0),
    low DECIMAL(18, 10) NOT NULL CHECK (low > 0),
    close DECIMAL(18, 10) NOT NULL CHECK (close > 0),
    tick_volume BIGINT NOT NULL CHECK (tick_volume >= 0),
    real_volume BIGINT NOT NULL CHECK (real_volume >= 0),
    spread_points BIGINT NOT NULL CHECK (spread_points >= 0),
    is_completed BOOLEAN NOT NULL CHECK (is_completed),
    is_historical_seed BOOLEAN NOT NULL,
    CHECK (low <= open AND low <= close AND high >= open AND high >= close),
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {COMPLETED_BAR_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);
"""

COMPLETED_BAR_FACT_VALUE_COLUMNS = COMPLETED_BAR_V1_HEADERS


class CompletedBarPathError(ValueError):
    """The completed-bar source filename cannot establish timeframe/date identity."""


class CompletedBarOrderError(RuntimeError):
    """Completed bars are not strictly increasing in source-record order."""


def initialize_completed_bars_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create completed-bar facts and their occurrence-quality ledger."""
    db.execute(COMPLETED_BAR_DDL)


def _strict_decimal(token: Any, field: str) -> Decimal:
    if not isinstance(token, str) or _DECIMAL_TOKEN.fullmatch(token) is None:
        raise ValueError(f"INVALID_DECIMAL:{field}")
    try:
        value = Decimal(token)
    except InvalidOperation as exc:
        raise ValueError(f"INVALID_DECIMAL:{field}") from exc
    if not value.is_finite():
        raise ValueError(f"NON_FINITE_DECIMAL:{field}")
    _, digits, exponent = value.as_tuple()
    integer_digits = max(1, len(digits) + exponent)
    fractional_digits = max(0, -exponent)
    if integer_digits > 8:
        raise ValueError(f"DECIMAL_INTEGER_WIDTH_EXCEEDED:{field}")
    if fractional_digits > 10:
        raise ValueError(f"DECIMAL_SCALE_EXCEEDED:{field}")
    return value


def _parse_source_path(path: str) -> tuple[str, str]:
    filename = PurePosixPath(path).name
    match = re.fullmatch(COMPLETED_BAR_FILENAME_PATTERN, filename)
    if match is None:
        raise CompletedBarPathError(
            "completed-bar filename does not match the exact timeframe/date contract"
        )
    date_token = match.group("date")
    try:
        parsed_date = datetime.strptime(date_token, "%Y%m%d")
    except ValueError as exc:
        raise CompletedBarPathError("completed-bar filename date is not a valid calendar date") from exc
    if parsed_date.strftime("%Y%m%d") != date_token:
        raise CompletedBarPathError("completed-bar filename date is not canonical")
    timeframe = match.group("timeframe")
    if timeframe not in SUPPORTED_BAR_TIMEFRAMES:
        raise CompletedBarPathError("completed-bar filename timeframe is unsupported")
    return timeframe, date_token


def _bar_datetime(token: str) -> datetime:
    try:
        value = datetime.strptime(token, _TIMESTAMP_FORMAT)
    except ValueError as exc:
        raise ValueError("INVALID_TIMESTAMP:bar_open_server_time") from exc
    if value.strftime(_TIMESTAMP_FORMAT) != token:
        raise ValueError("INVALID_TIMESTAMP_FORMAT:bar_open_server_time")
    return value


def convert_completed_bar_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
    expected_timeframe: str,
    expected_date: str,
) -> CollectorRowConversion:
    """Convert a completed-bar occurrence under its filename-bound identity."""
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
        timeframe = required_text(row, "timeframe")
    except ValueError as exc:
        raise CollectorRowStructuralError(
            f"completed-bar row identity is incomplete: {exc}"
        ) from exc
    if symbol != EXPECTED_SYMBOL:
        raise CollectorRowStructuralError(
            f"completed-bar symbol must be {EXPECTED_SYMBOL!r}, observed {symbol!r}"
        )
    if timeframe not in SUPPORTED_BAR_TIMEFRAMES or timeframe != expected_timeframe:
        raise CollectorRowStructuralError(
            "completed-bar timeframe does not match the supported filename timeframe"
        )

    try:
        bar_open = strict_timestamp(row.get("bar_open_server_time"), "bar_open_server_time")
        parsed_bar_open = _bar_datetime(bar_open)
    except ValueError as exc:
        raise CollectorRowStructuralError(
            f"completed-bar open-time identity is invalid: {exc}"
        ) from exc
    if parsed_bar_open.strftime("%Y%m%d") != expected_date:
        raise CollectorRowStructuralError(
            "completed-bar row date does not match its source filename date"
        )

    try:
        open_price = _strict_decimal(row.get("open"), "open")
        high_price = _strict_decimal(row.get("high"), "high")
        low_price = _strict_decimal(row.get("low"), "low")
        close_price = _strict_decimal(row.get("close"), "close")
        tick_volume = strict_int(row.get("tick_volume"), "tick_volume", minimum=0)
        real_volume = strict_int(row.get("real_volume"), "real_volume", minimum=0)
        spread_points = strict_int(row.get("spread_points"), "spread_points", minimum=0)
        is_completed = strict_bool(row.get("is_completed"), "is_completed")
        is_historical_seed = strict_bool(row.get("is_historical_seed"), "is_historical_seed")
    except ValueError as exc:
        return conversion("REJECTED", {str(exc)}, None)

    if not is_completed:
        return conversion("REJECTED", {"COMPLETED_BAR_FLAG_FALSE"}, None)
    if min(open_price, high_price, low_price, close_price) <= 0:
        return conversion("REJECTED", {"NON_POSITIVE_OHLC"}, None)
    if low_price > min(open_price, close_price) or high_price < max(open_price, close_price):
        return conversion("REJECTED", {"OHLC_ENVELOPE_INVALID"}, None)

    values = (
        symbol,
        timeframe,
        bar_open,
        open_price,
        high_price,
        low_price,
        close_price,
        tick_volume,
        real_volume,
        spread_points,
        is_completed,
        is_historical_seed,
    )
    if len(values) != len(COMPLETED_BAR_FACT_VALUE_COLUMNS):
        raise RuntimeError("completed-bar fact order drifted from the v1.06 CSV contract")
    return conversion("ACCEPTED", set(), values)


def _verify_completed_bar_order(
    db: duckdb.DuckDBPyConnection,
    source_epoch_id: str,
) -> None:
    rows = db.execute(
        f"""
        SELECT data_record_ordinal, bar_open_server_time,
               LAG(bar_open_server_time) OVER (ORDER BY data_record_ordinal) AS previous_bar_open
        FROM {COMPLETED_BAR_FACT_TABLE}
        WHERE source_epoch_id=?
        ORDER BY data_record_ordinal
        """,
        (source_epoch_id,),
    ).fetchall()
    for ordinal, current, previous in rows:
        if previous is not None and current <= previous:
            raise CompletedBarOrderError(
                "completed-bar open times must strictly increase in logical source-record order "
                f"(ordinal={ordinal}, current={current}, previous={previous})"
            )


def write_completed_bars_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Write one run-local completed-bar chunk in the caller's admission transaction."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    expected_timeframe, expected_date = _parse_source_path(
        context.key.source_relative_path
    )

    previous_source_bar_open: datetime | None = None

    def converter(
        row: Mapping[str, Any],
        *,
        data_record_ordinal: int,
        expected_run_id: str,
    ) -> CollectorRowConversion:
        nonlocal previous_source_bar_open
        converted = convert_completed_bar_row(
            row,
            data_record_ordinal=data_record_ordinal,
            expected_run_id=expected_run_id,
            expected_timeframe=expected_timeframe,
            expected_date=expected_date,
        )
        # Check every source occurrence, including rows later classified REJECTED
        # for numeric/domain defects. A rejected price row cannot hide a chronology
        # reversal in the collector's completed-bar file.
        current_source_bar_open = _bar_datetime(row["bar_open_server_time"])
        if (
            previous_source_bar_open is not None
            and current_source_bar_open <= previous_source_bar_open
        ):
            raise CompletedBarOrderError(
                "completed-bar open times must strictly increase in logical source-record order "
                f"(ordinal={data_record_ordinal}, current={current_source_bar_open}, "
                f"previous={previous_source_bar_open})"
            )
        previous_source_bar_open = current_source_bar_open
        return converted

    result = write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=COMPLETED_BAR_SOURCE_CONTRACT,
        quality_table=COMPLETED_BAR_QUALITY_TABLE,
        fact_table=COMPLETED_BAR_FACT_TABLE,
        converter=converter,
        batch_size=batch_size,
    )
    _verify_completed_bar_order(db, context.source_epoch_id)
    return result
