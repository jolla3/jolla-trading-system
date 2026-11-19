"""Typed, occurrence-preserving storage for v1.06 forming-bar samples."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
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
    EXPECTED_SYMBOL,
    FORMING_BAR_SAMPLE_SOURCE_CONTRACT,
    FORMING_BAR_SAMPLE_V1_HEADERS,
    SUPPORTED_BAR_TIMEFRAMES,
)
from source_admission import FactWriteContext, FactWriteResult

FORMING_BAR_QUALITY_TABLE = "forming_bar_sample_occurrence_quality"
FORMING_BAR_FACT_TABLE = "forming_bar_samples"

_TIMESTAMP_FORMAT = "%Y.%m.%d %H:%M:%S"
_DECIMAL_TOKEN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z", flags=re.ASCII)

FORMING_BAR_SAMPLE_DDL = f"""
CREATE TABLE IF NOT EXISTS {FORMING_BAR_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {FORMING_BAR_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    symbol VARCHAR NOT NULL CHECK (symbol = 'XAUUSD'),
    timeframe VARCHAR NOT NULL
        CHECK (timeframe IN ('PERIOD_M1','PERIOD_M5','PERIOD_M15','PERIOD_H1','PERIOD_H4')),
    bar_open_server_time VARCHAR NOT NULL,
    sampled_server_time_calculated VARCHAR NOT NULL,
    last_quote_server_time VARCHAR NOT NULL,
    open DECIMAL(18, 10) NOT NULL CHECK (open > 0),
    high DECIMAL(18, 10) NOT NULL CHECK (high > 0),
    low DECIMAL(18, 10) NOT NULL CHECK (low > 0),
    close DECIMAL(18, 10) NOT NULL CHECK (close > 0),
    tick_volume BIGINT NOT NULL CHECK (tick_volume >= 0),
    real_volume BIGINT NOT NULL CHECK (real_volume >= 0),
    spread_points BIGINT NOT NULL CHECK (spread_points >= 0),
    status VARCHAR NOT NULL CHECK (status = 'forming_sample'),
    CHECK (low <= open AND low <= close AND high >= open AND high >= close),
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {FORMING_BAR_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);
"""

FORMING_BAR_FACT_VALUE_COLUMNS = FORMING_BAR_SAMPLE_V1_HEADERS


def initialize_forming_bar_samples_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create forming-bar facts and their separate occurrence-quality ledger."""
    db.execute(FORMING_BAR_SAMPLE_DDL)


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


def _validate_timestamp(token: Any, field: str) -> str:
    value = strict_timestamp(token, field)
    try:
        parsed = datetime.strptime(value, _TIMESTAMP_FORMAT)
    except ValueError as exc:
        raise ValueError(f"INVALID_TIMESTAMP:{field}") from exc
    if parsed.strftime(_TIMESTAMP_FORMAT) != value:
        raise ValueError(f"INVALID_TIMESTAMP_FORMAT:{field}")
    return value


def convert_forming_bar_sample_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> CollectorRowConversion:
    """Convert one sampled state; repeated bar-open times are valid occurrences."""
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
            f"forming-bar row identity is incomplete: {exc}"
        ) from exc
    if symbol != EXPECTED_SYMBOL:
        raise CollectorRowStructuralError(
            f"forming-bar symbol must be {EXPECTED_SYMBOL!r}, observed {symbol!r}"
        )
    if timeframe not in SUPPORTED_BAR_TIMEFRAMES:
        raise CollectorRowStructuralError(
            f"forming-bar timeframe is unsupported: {timeframe!r}"
        )

    try:
        bar_open = _validate_timestamp(row.get("bar_open_server_time"), "bar_open_server_time")
        sampled_server = _validate_timestamp(
            row.get("sampled_server_time_calculated"),
            "sampled_server_time_calculated",
        )
        last_quote_server = _validate_timestamp(
            row.get("last_quote_server_time"),
            "last_quote_server_time",
        )
        open_price = _strict_decimal(row.get("open"), "open")
        high_price = _strict_decimal(row.get("high"), "high")
        low_price = _strict_decimal(row.get("low"), "low")
        close_price = _strict_decimal(row.get("close"), "close")
        tick_volume = strict_int(row.get("tick_volume"), "tick_volume", minimum=0)
        real_volume = strict_int(row.get("real_volume"), "real_volume", minimum=0)
        spread_points = strict_int(row.get("spread_points"), "spread_points", minimum=0)
    except ValueError as exc:
        return conversion("REJECTED", {str(exc)}, None)

    if min(open_price, high_price, low_price, close_price) <= 0:
        return conversion("REJECTED", {"NON_POSITIVE_OHLC"}, None)
    if low_price > min(open_price, close_price) or high_price < max(open_price, close_price):
        return conversion("REJECTED", {"OHLC_ENVELOPE_INVALID"}, None)

    try:
        status = required_text(row, "status")
    except ValueError as exc:
        return conversion("REJECTED", {str(exc)}, None)
    if status != "forming_sample":
        return conversion("REJECTED", {"UNKNOWN_FORMING_BAR_STATUS"}, None)

    values = (
        symbol,
        timeframe,
        bar_open,
        sampled_server,
        last_quote_server,
        open_price,
        high_price,
        low_price,
        close_price,
        tick_volume,
        real_volume,
        spread_points,
        status,
    )
    if len(values) != len(FORMING_BAR_FACT_VALUE_COLUMNS):
        raise RuntimeError("forming-bar fact order drifted from the v1.06 CSV contract")
    return conversion("ACCEPTED", set(), values)


def write_forming_bar_samples_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Write one sparse forming-bar observation stream without cadence assumptions."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    return write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=FORMING_BAR_SAMPLE_SOURCE_CONTRACT,
        quality_table=FORMING_BAR_QUALITY_TABLE,
        fact_table=FORMING_BAR_FACT_TABLE,
        converter=convert_forming_bar_sample_row,
        batch_size=batch_size,
    )
