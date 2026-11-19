"""Typed, time-stamped, occurrence-preserving v1.06 symbol specifications."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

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
    EXPECTED_SYMBOL,
    SYMBOL_SPECIFICATION_SOURCE_CONTRACT,
    SYMBOL_SPECIFICATION_V1_HEADERS,
)
from source_admission import FactWriteContext, FactWriteResult

SYMBOL_SPECIFICATION_QUALITY_TABLE = "symbol_specification_occurrence_quality"
SYMBOL_SPECIFICATION_FACT_TABLE = "symbol_specifications"

_TIMESTAMP_FIELDS = (
    "observed_server_time_calculated",
    "last_quote_server_time",
)
_TEXT_FIELDS = (
    "description",
    "path",
    "base_currency",
    "profit_currency",
    "margin_currency",
)
_ENUM_FIELDS = (
    "trade_calc_mode",
    "trade_mode",
    "execution_mode",
    "swap_mode",
)
_DECIMAL_SCALES = {
    "point": 10,
    "contract_size": 10,
    "tick_size": 10,
    "tick_value": 10,
    "tick_value_profit": 10,
    "tick_value_loss": 10,
    "volume_min": 8,
    "volume_max": 8,
    "volume_step": 8,
    "volume_limit": 8,
    "swap_long": 8,
    "swap_short": 8,
}
_INTEGER_FIELDS = (
    "filling_mode_flags",
    "order_mode_flags",
    "stops_level_points",
    "freeze_level_points",
)
_DECIMAL_TOKEN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z", flags=re.ASCII)
_FINGERPRINT = re.compile(r"[0-9A-F]{64}\Z", flags=re.ASCII)

SYMBOL_SPECIFICATION_DDL = f"""
CREATE TABLE IF NOT EXISTS {SYMBOL_SPECIFICATION_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {SYMBOL_SPECIFICATION_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    observed_server_time_calculated VARCHAR NOT NULL,
    last_quote_server_time VARCHAR NOT NULL,
    reason VARCHAR NOT NULL CHECK (reason IN ('RUN_START','SPECIFICATION_CHANGED')),
    symbol VARCHAR NOT NULL CHECK (symbol = 'XAUUSD'),
    description VARCHAR NOT NULL,
    path VARCHAR NOT NULL,
    base_currency VARCHAR NOT NULL,
    profit_currency VARCHAR NOT NULL,
    margin_currency VARCHAR NOT NULL,
    digits BIGINT NOT NULL CHECK (digits BETWEEN 0 AND 10),
    point DECIMAL(28,10) NOT NULL CHECK (point > 0),
    contract_size DECIMAL(28,10) NOT NULL CHECK (contract_size > 0),
    tick_size DECIMAL(28,10) NOT NULL CHECK (tick_size > 0),
    tick_value DECIMAL(28,10) NOT NULL CHECK (tick_value >= 0),
    tick_value_profit DECIMAL(28,10) NOT NULL CHECK (tick_value_profit >= 0),
    tick_value_loss DECIMAL(28,10) NOT NULL CHECK (tick_value_loss >= 0),
    volume_min DECIMAL(28,8) NOT NULL CHECK (volume_min > 0),
    volume_max DECIMAL(28,8) NOT NULL CHECK (volume_max >= volume_min),
    volume_step DECIMAL(28,8) NOT NULL CHECK (volume_step > 0),
    volume_limit DECIMAL(28,8) NOT NULL CHECK (volume_limit >= 0),
    trade_calc_mode VARCHAR NOT NULL,
    trade_mode VARCHAR NOT NULL,
    execution_mode VARCHAR NOT NULL,
    filling_mode_flags BIGINT NOT NULL CHECK (filling_mode_flags >= 0),
    order_mode_flags BIGINT NOT NULL CHECK (order_mode_flags >= 0),
    stops_level_points BIGINT NOT NULL CHECK (stops_level_points >= 0),
    freeze_level_points BIGINT NOT NULL CHECK (freeze_level_points >= 0),
    swap_mode VARCHAR NOT NULL,
    swap_long DECIMAL(28,8) NOT NULL,
    swap_short DECIMAL(28,8) NOT NULL,
    bid DECIMAL(28,10),
    ask DECIMAL(28,10),
    quote_time_server VARCHAR,
    has_tick BOOLEAN NOT NULL,
    spec_fingerprint VARCHAR NOT NULL
        CHECK (regexp_full_match(spec_fingerprint, '[0-9A-F]{{64}}')),
    CHECK (
        (has_tick AND bid IS NOT NULL AND ask IS NOT NULL AND quote_time_server IS NOT NULL)
        OR
        (NOT has_tick AND bid IS NULL AND ask IS NULL AND quote_time_server IS NULL)
    ),
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {SYMBOL_SPECIFICATION_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);
"""

SYMBOL_SPECIFICATION_FACT_VALUE_COLUMNS = SYMBOL_SPECIFICATION_V1_HEADERS


def initialize_symbol_specifications_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create symbol-specification facts and occurrence-quality tables."""
    db.execute(SYMBOL_SPECIFICATION_DDL)


def _strict_decimal(token: Any, field: str, *, scale: int) -> Decimal:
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
    precision = 28
    if integer_digits > precision - scale:
        raise ValueError(f"DECIMAL_INTEGER_WIDTH_EXCEEDED:{field}")
    if fractional_digits > scale:
        raise ValueError(f"DECIMAL_SCALE_EXCEEDED:{field}")
    return value


def _optional_raw_text(row: Mapping[str, Any], field: str) -> str:
    value = row.get(field)
    if not isinstance(value, str):
        raise ValueError(f"INVALID_TEXT:{field}")
    return value


def _rejected(issue: str) -> CollectorRowConversion:
    return conversion("REJECTED", {issue}, None)


def convert_symbol_specification_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> CollectorRowConversion:
    """Convert one startup/spec-change observation without rebuilding its fingerprint."""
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
            f"symbol-specification row identity is incomplete: {exc}"
        ) from exc
    if symbol != EXPECTED_SYMBOL:
        raise CollectorRowStructuralError(
            f"symbol-specification row symbol must be {EXPECTED_SYMBOL!r}, observed {symbol!r}"
        )

    try:
        observed_server_time = strict_timestamp(
            row.get("observed_server_time_calculated"),
            "observed_server_time_calculated",
        )
        last_quote_server_time = strict_timestamp(
            row.get("last_quote_server_time"),
            "last_quote_server_time",
        )
        reason = required_text(row, "reason")
        text_values = {
            field: _optional_raw_text(row, field)
            for field in _TEXT_FIELDS
        }
        digits = strict_int(row.get("digits"), "digits", minimum=0)
        decimals = {
            field: _strict_decimal(row.get(field), field, scale=scale)
            for field, scale in _DECIMAL_SCALES.items()
        }
        enum_values = {
            field: required_text(row, field)
            for field in _ENUM_FIELDS
        }
        integers = {
            field: strict_int(row.get(field), field, minimum=0)
            for field in _INTEGER_FIELDS
        }
        has_tick = strict_bool(row.get("has_tick"), "has_tick")
        fingerprint = required_text(row, "spec_fingerprint")
    except ValueError as exc:
        return _rejected(str(exc))

    if reason not in {"RUN_START", "SPECIFICATION_CHANGED"}:
        return _rejected("UNKNOWN_SPECIFICATION_REASON")
    if digits > 10:
        return _rejected("DIGITS_EXCEED_STORAGE_SCALE")
    if not _FINGERPRINT.fullmatch(fingerprint):
        return _rejected("INVALID_SPEC_FINGERPRINT")

    if decimals["point"] <= 0:
        return _rejected("NON_POSITIVE_POINT")
    if decimals["contract_size"] <= 0:
        return _rejected("NON_POSITIVE_CONTRACT_SIZE")
    if decimals["tick_size"] <= 0:
        return _rejected("NON_POSITIVE_TICK_SIZE")
    if decimals["volume_min"] <= 0:
        return _rejected("NON_POSITIVE_VOLUME_MIN")
    if decimals["volume_max"] < decimals["volume_min"]:
        return _rejected("VOLUME_MAX_BELOW_MIN")
    if decimals["volume_step"] <= 0:
        return _rejected("NON_POSITIVE_VOLUME_STEP")
    if decimals["volume_limit"] < 0:
        return _rejected("NEGATIVE_VOLUME_LIMIT")

    issues: set[str] = set()
    for field in ("tick_value", "tick_value_profit", "tick_value_loss"):
        if decimals[field] < 0:
            return _rejected(f"NEGATIVE_{field.upper()}")
        if decimals[field] == 0:
            issues.add(f"ZERO_{field.upper()}")

    bid: Decimal | None
    ask: Decimal | None
    quote_time_server: str | None
    if has_tick:
        try:
            bid_token = required_text(row, "bid")
            ask_token = required_text(row, "ask")
            quote_time_server = strict_timestamp(
                row.get("quote_time_server"),
                "quote_time_server",
            )
            bid = _strict_decimal(bid_token, "bid", scale=digits)
            ask = _strict_decimal(ask_token, "ask", scale=digits)
        except ValueError as exc:
            return _rejected(str(exc))
        if bid <= 0:
            issues.add("NON_POSITIVE_SYMBOL_TICK_BID")
        if ask < bid:
            issues.add("SYMBOL_TICK_ASK_BELOW_BID")
    else:
        if any(row.get(field) != "" for field in ("bid", "ask", "quote_time_server")):
            return _rejected("HAS_TICK_FALSE_PAYLOAD_NOT_EMPTY")
        bid = ask = quote_time_server = None
        issues.add("SYMBOL_TICK_UNAVAILABLE")

    values = (
        observed_server_time,
        last_quote_server_time,
        reason,
        symbol,
        text_values["description"],
        text_values["path"],
        text_values["base_currency"],
        text_values["profit_currency"],
        text_values["margin_currency"],
        digits,
        decimals["point"],
        decimals["contract_size"],
        decimals["tick_size"],
        decimals["tick_value"],
        decimals["tick_value_profit"],
        decimals["tick_value_loss"],
        decimals["volume_min"],
        decimals["volume_max"],
        decimals["volume_step"],
        decimals["volume_limit"],
        enum_values["trade_calc_mode"],
        enum_values["trade_mode"],
        enum_values["execution_mode"],
        integers["filling_mode_flags"],
        integers["order_mode_flags"],
        integers["stops_level_points"],
        integers["freeze_level_points"],
        enum_values["swap_mode"],
        decimals["swap_long"],
        decimals["swap_short"],
        bid,
        ask,
        quote_time_server,
        has_tick,
        fingerprint,
    )
    if len(values) != len(SYMBOL_SPECIFICATION_FACT_VALUE_COLUMNS):
        raise RuntimeError("symbol-specification fact order drifted from the v1.06 CSV contract")
    return conversion("DEGRADED" if issues else "ACCEPTED", issues, values)


def write_symbol_specifications_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Write one immutable run-local specification stream in the caller's transaction."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    return write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=SYMBOL_SPECIFICATION_SOURCE_CONTRACT,
        quality_table=SYMBOL_SPECIFICATION_QUALITY_TABLE,
        fact_table=SYMBOL_SPECIFICATION_FACT_TABLE,
        converter=convert_symbol_specification_row,
        batch_size=batch_size,
    )
