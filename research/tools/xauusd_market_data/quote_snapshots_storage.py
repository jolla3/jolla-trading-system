"""Typed, provenance-preserving storage for v1.06 quote snapshots."""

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
    QUOTE_SNAPSHOT_SOURCE_CONTRACT,
    QUOTE_SNAPSHOT_V1_HEADERS,
)
from source_admission import FactWriteContext, FactWriteResult

QUOTE_QUALITY_TABLE = "quote_snapshot_occurrence_quality"
QUOTE_FACT_TABLE = "quote_snapshots"

_TIMESTAMP_FORMAT = "%Y.%m.%d %H:%M:%S"
_DECIMAL_TOKEN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z", flags=re.ASCII)
_PRICE_FIELDS = ("bid", "ask", "spread_price", "last")
_MISSING_SENTINEL = {
    "tick_time_server": "",
    "tick_time_msc_server": "0",
    "quote_age_calculated_ms": "-1",
    "bid": "",
    "ask": "",
    "spread_price": "",
    "last": "",
    "volume": "0",
    "volume_real": "",
    "tick_flags": "0",
}

QUOTE_SNAPSHOT_DDL = f"""
CREATE TABLE IF NOT EXISTS {QUOTE_QUALITY_TABLE} (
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

CREATE TABLE IF NOT EXISTS {QUOTE_FACT_TABLE} (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    run_id VARCHAR NOT NULL,
    poll_sequence BIGINT NOT NULL CHECK (poll_sequence > 0),
    symbol VARCHAR NOT NULL CHECK (symbol = 'XAUUSD'),
    capture_server_time_calculated VARCHAR NOT NULL,
    last_quote_server_time VARCHAR NOT NULL,
    capture_gmt_time VARCHAR NOT NULL,
    capture_local_time VARCHAR NOT NULL,
    calculated_server_minus_gmt_seconds BIGINT NOT NULL,
    last_quote_lag_ms BIGINT NOT NULL,
    clock_quality VARCHAR NOT NULL,
    tick_time_server VARCHAR,
    tick_time_msc_server BIGINT,
    quote_age_calculated_ms BIGINT,
    bid DECIMAL(18, 10),
    ask DECIMAL(18, 10),
    spread_price DECIMAL(18, 10),
    last DECIMAL(18, 10),
    volume BIGINT,
    volume_real DECIMAL(18, 8),
    tick_flags BIGINT,
    status VARCHAR NOT NULL
        CHECK (status IN ('missing', 'quote_observed', 'future_tick')),
    CHECK (
        (status = 'missing'
         AND tick_time_server IS NULL
         AND tick_time_msc_server IS NULL
         AND quote_age_calculated_ms IS NULL
         AND bid IS NULL AND ask IS NULL AND spread_price IS NULL
         AND last IS NULL AND volume IS NULL AND volume_real IS NULL
         AND tick_flags IS NULL)
        OR
        (status = 'quote_observed'
         AND tick_time_server IS NOT NULL
         AND tick_time_msc_server IS NOT NULL
         AND quote_age_calculated_ms IS NOT NULL
         AND quote_age_calculated_ms >= 0
         AND bid IS NOT NULL AND ask IS NOT NULL AND spread_price IS NOT NULL
         AND last IS NOT NULL AND volume IS NOT NULL AND volume_real IS NOT NULL
         AND tick_flags IS NOT NULL
         AND bid > 0 AND ask >= bid AND spread_price = ask - bid
         AND last >= 0 AND volume >= 0 AND volume_real >= 0 AND tick_flags >= 0)
        OR
        (status = 'future_tick'
         AND tick_time_server IS NOT NULL
         AND tick_time_msc_server IS NOT NULL
         AND quote_age_calculated_ms IS NOT NULL
         AND quote_age_calculated_ms < 0
         AND bid IS NOT NULL AND ask IS NOT NULL AND spread_price IS NOT NULL
         AND last IS NOT NULL AND volume IS NOT NULL AND volume_real IS NOT NULL
         AND tick_flags IS NOT NULL
         AND bid > 0 AND ask >= bid AND spread_price = ask - bid
         AND last >= 0 AND volume >= 0 AND volume_real >= 0 AND tick_flags >= 0)
    ),
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES {QUOTE_QUALITY_TABLE}(source_epoch_id, data_record_ordinal)
);
"""

QUOTE_FACT_VALUE_COLUMNS = (
    "run_id",
    "poll_sequence",
    "symbol",
    "capture_server_time_calculated",
    "last_quote_server_time",
    "capture_gmt_time",
    "capture_local_time",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "clock_quality",
    "tick_time_server",
    "tick_time_msc_server",
    "quote_age_calculated_ms",
    "bid",
    "ask",
    "spread_price",
    "last",
    "volume",
    "volume_real",
    "tick_flags",
    "status",
)


def initialize_quote_snapshots_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create quote facts and occurrence-quality tables after admission state."""
    db.execute(QUOTE_SNAPSHOT_DDL)


def _strict_decimal(token: Any, field: str, *, precision: int, scale: int) -> Decimal:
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
    if integer_digits > precision - scale:
        raise ValueError(f"DECIMAL_INTEGER_WIDTH_EXCEEDED:{field}")
    if fractional_digits > scale:
        raise ValueError(f"DECIMAL_SCALE_EXCEEDED:{field}")
    return value


def _datetime(token: str, field: str) -> datetime:
    try:
        value = datetime.strptime(token, _TIMESTAMP_FORMAT)
    except ValueError as exc:
        raise ValueError(f"INVALID_TIMESTAMP:{field}") from exc
    if value.strftime(_TIMESTAMP_FORMAT) != token:
        raise ValueError(f"INVALID_TIMESTAMP_FORMAT:{field}")
    return value


def _whole_seconds(left: datetime, right: datetime) -> int:
    delta = left - right
    return delta.days * 86400 + delta.seconds


def _clock_issues(clock_quality: str, last_quote_lag_ms: int) -> set[str]:
    issues: set[str] = set()
    if clock_quality not in {"fresh_quote_crosscheck", "calculated_only"}:
        issues.add("UNKNOWN_CLOCK_QUALITY")
    elif clock_quality == "fresh_quote_crosscheck" and abs(last_quote_lag_ms) > 5000:
        issues.add("CLOCK_QUALITY_LABEL_CONTRADICTS_LAG")
    elif clock_quality == "calculated_only" and abs(last_quote_lag_ms) <= 5000:
        issues.add("CLOCK_QUALITY_LABEL_CONTRADICTS_LAG")
    return issues


def _rejected(issue: str) -> CollectorRowConversion:
    return conversion("REJECTED", {issue}, None)


def convert_quote_snapshot_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> CollectorRowConversion:
    """Convert one source occurrence; run identity comes from the verified path."""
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
            f"quote row symbol identity is incomplete: {exc}"
        ) from exc
    if symbol != EXPECTED_SYMBOL:
        raise CollectorRowStructuralError(
            f"quote row symbol must be {EXPECTED_SYMBOL!r}, observed {symbol!r}"
        )

    try:
        poll_sequence = strict_int(row.get("poll_sequence"), "poll_sequence", minimum=1)
        capture_server = strict_timestamp(
            row.get("capture_server_time_calculated"),
            "capture_server_time_calculated",
        )
        last_quote_server = strict_timestamp(
            row.get("last_quote_server_time"),
            "last_quote_server_time",
        )
        capture_gmt = strict_timestamp(row.get("capture_gmt_time"), "capture_gmt_time")
        capture_local = strict_timestamp(row.get("capture_local_time"), "capture_local_time")
        calculated_offset = strict_int(
            row.get("calculated_server_minus_gmt_seconds"),
            "calculated_server_minus_gmt_seconds",
        )
        last_quote_lag_ms = strict_int(row.get("last_quote_lag_ms"), "last_quote_lag_ms")
        clock_quality = required_text(row, "clock_quality")
        status = required_text(row, "status")
    except ValueError as exc:
        return _rejected(str(exc))

    capture_dt = _datetime(capture_server, "capture_server_time_calculated")
    last_quote_dt = _datetime(last_quote_server, "last_quote_server_time")
    gmt_dt = _datetime(capture_gmt, "capture_gmt_time")
    _datetime(capture_local, "capture_local_time")

    if calculated_offset != _whole_seconds(capture_dt, gmt_dt):
        return _rejected("CALCULATED_SERVER_GMT_OFFSET_MISMATCH")
    if last_quote_lag_ms != _whole_seconds(capture_dt, last_quote_dt) * 1000:
        return _rejected("LAST_QUOTE_LAG_MISMATCH")

    issues = _clock_issues(clock_quality, last_quote_lag_ms)

    if status not in {"missing", "quote_observed", "future_tick"}:
        return _rejected("UNKNOWN_QUOTE_STATUS")

    if status == "missing":
        if any(row.get(field) != value for field, value in _MISSING_SENTINEL.items()):
            return _rejected("MISSING_STATUS_PAYLOAD_CONTRADICTION")
        issues.add("MISSING_QUOTE")
        fact_values = (
            expected_run_id,
            poll_sequence,
            symbol,
            capture_server,
            last_quote_server,
            capture_gmt,
            capture_local,
            calculated_offset,
            last_quote_lag_ms,
            clock_quality,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            status,
        )
        if len(fact_values) != len(QUOTE_FACT_VALUE_COLUMNS):
            raise RuntimeError("quote fact value order drifted from the v1.06 CSV contract")
        return conversion("DEGRADED", issues, fact_values)

    try:
        tick_time_server = strict_timestamp(row.get("tick_time_server"), "tick_time_server")
        tick_time_msc = strict_int(
            row.get("tick_time_msc_server"),
            "tick_time_msc_server",
            minimum=1,
        )
        quote_age_ms = strict_int(
            row.get("quote_age_calculated_ms"),
            "quote_age_calculated_ms",
        )
        decimals = {
            field: _strict_decimal(
                row.get(field),
                field,
                precision=18,
                scale=10,
            )
            for field in _PRICE_FIELDS
        }
        volume = strict_int(row.get("volume"), "volume", minimum=0)
        volume_real = _strict_decimal(
            row.get("volume_real"),
            "volume_real",
            precision=18,
            scale=8,
        )
        tick_flags = strict_int(row.get("tick_flags"), "tick_flags", minimum=0)
    except ValueError as exc:
        return _rejected(str(exc))

    tick_dt = _datetime(tick_time_server, "tick_time_server")
    epoch = datetime(1970, 1, 1)
    tick_epoch_seconds = _whole_seconds(tick_dt, epoch)
    if tick_time_msc // 1000 != tick_epoch_seconds:
        return _rejected("TICK_SECONDS_AND_MILLISECONDS_DISAGREE")

    expected_age_ms = _whole_seconds(capture_dt, tick_dt) * 1000
    if quote_age_ms != expected_age_ms:
        return _rejected("QUOTE_AGE_MISMATCH")

    bid = decimals["bid"]
    ask = decimals["ask"]
    spread = decimals["spread_price"]
    last = decimals["last"]
    if bid <= 0:
        return _rejected("NON_POSITIVE_BID")
    if ask < bid:
        return _rejected("ASK_BELOW_BID")
    if spread != ask - bid:
        return _rejected("SPREAD_DOES_NOT_EQUAL_ASK_MINUS_BID")
    if last < 0:
        return _rejected("NEGATIVE_LAST")

    if status == "quote_observed" and quote_age_ms < 0:
        return _rejected("QUOTE_OBSERVED_HAS_FUTURE_TIMESTAMP")
    if status == "future_tick" and quote_age_ms >= 0:
        return _rejected("FUTURE_TICK_HAS_NON_FUTURE_TIMESTAMP")
    if status == "future_tick":
        issues.add("FUTURE_TICK")

    fact_values = (
        expected_run_id,
        poll_sequence,
        symbol,
        capture_server,
        last_quote_server,
        capture_gmt,
        capture_local,
        calculated_offset,
        last_quote_lag_ms,
        clock_quality,
        tick_time_server,
        tick_time_msc,
        quote_age_ms,
        bid,
        ask,
        spread,
        last,
        volume,
        volume_real,
        tick_flags,
        status,
    )
    if len(fact_values) != len(QUOTE_FACT_VALUE_COLUMNS):
        raise RuntimeError("quote fact value order drifted from the v1.06 CSV contract")
    return conversion("DEGRADED" if issues else "ACCEPTED", issues, fact_values)


def write_quote_snapshots_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = 4096,
) -> FactWriteResult:
    """Write one verified quote CSV inside the caller-owned admission transaction."""
    from auxiliary_csv_writer import write_auxiliary_csv_archive_facts

    return write_auxiliary_csv_archive_facts(
        db,
        context,
        contract=QUOTE_SNAPSHOT_SOURCE_CONTRACT,
        quality_table=QUOTE_QUALITY_TABLE,
        fact_table=QUOTE_FACT_TABLE,
        converter=convert_quote_snapshot_row,
        batch_size=batch_size,
    )
