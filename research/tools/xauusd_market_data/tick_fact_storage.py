"""Typed v1 XAUUSD tick fact schema and lossless source-row conversion.

This module does not open SQLite archives or move admission checkpoints. It
defines the exact normalized storage contract used by the later transactional
archive writer. Structural CSV failures block a source path; complete rows with
invalid typed/semantic values remain represented as REJECTED occurrences.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

try:
    import duckdb
except ImportError as exc:  # pragma: no cover - pinned research environment
    raise RuntimeError(
        "DuckDB is required. Use the pinned research environment and duckdb==2.0.0."
    ) from exc


EXPECTED_ACCOUNT_MODE = "LIVE"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"

TICK_V1_HEADERS = (
    "symbol",
    "run_id",
    "batch_sequence",
    "tick_sequence",
    "tick_time_server",
    "tick_time_msc_server",
    "receive_server_time_calculated",
    "last_quote_server_time",
    "receive_gmt_time",
    "receive_local_time",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "clock_quality",
    "tick_age_calculated_server_ms",
    "flags",
    "bid",
    "ask",
    "last",
    "volume",
    "volume_real",
    "boundary_status",
    "copy_error",
    "batch_returned_count",
    "batch_fresh_count",
    "batch_capped",
)

PRICE_FIELDS = ("bid", "ask", "last")
DECIMAL_SHAPES = {
    "bid": (18, 10),
    "ask": (18, 10),
    "last": (18, 10),
    "volume_real": (18, 8),
}
INTEGER_FIELDS = (
    "batch_sequence",
    "tick_sequence",
    "tick_time_msc_server",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "tick_age_calculated_server_ms",
    "flags",
    "volume",
    "copy_error",
    "batch_returned_count",
    "batch_fresh_count",
)
TIME_FIELDS = (
    "tick_time_server",
    "receive_server_time_calculated",
    "last_quote_server_time",
    "receive_gmt_time",
    "receive_local_time",
)
KNOWN_BOUNDARY_STATUSES = {"INITIAL_WINDOW", "VERIFIED", "UNVERIFIED"}
KNOWN_CLOCK_QUALITIES = {"fresh_quote_crosscheck", "calculated_only"}

_INTEGER_TOKEN = re.compile(r"[+-]?[0-9]+\Z", flags=re.ASCII)
_DECIMAL_TOKEN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z", flags=re.ASCII)
_DATETIME_FORMAT = "%Y.%m.%d %H:%M:%S"
_INT64_MIN = -(2**63)
_INT64_MAX = 2**63 - 1


class TickRowStructuralError(ValueError):
    """The source row/header cannot safely be assigned a logical fact identity."""


@dataclass(frozen=True)
class TickOccurrence:
    data_record_ordinal: int
    quality_status: str
    issue_codes: tuple[str, ...]
    issue_codes_json: str


@dataclass(frozen=True)
class TickRowConversion:
    occurrence: TickOccurrence
    fact_values: tuple[Any, ...] | None


TICK_FACT_DDL = """
CREATE TABLE IF NOT EXISTS tick_occurrence_quality (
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

CREATE TABLE IF NOT EXISTS tick_facts (
    source_epoch_id VARCHAR NOT NULL,
    data_record_ordinal BIGINT NOT NULL CHECK (data_record_ordinal > 0),
    symbol VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    batch_sequence BIGINT NOT NULL CHECK (batch_sequence > 0),
    tick_sequence BIGINT NOT NULL CHECK (tick_sequence > 0),
    tick_time_server VARCHAR NOT NULL,
    tick_time_msc_server BIGINT NOT NULL CHECK (tick_time_msc_server > 0),
    receive_server_time_calculated VARCHAR NOT NULL,
    last_quote_server_time VARCHAR NOT NULL,
    receive_gmt_time VARCHAR NOT NULL,
    receive_local_time VARCHAR NOT NULL,
    calculated_server_minus_gmt_seconds BIGINT NOT NULL,
    last_quote_lag_ms BIGINT NOT NULL,
    clock_quality VARCHAR NOT NULL,
    tick_age_calculated_server_ms BIGINT NOT NULL,
    flags BIGINT NOT NULL CHECK (flags >= 0),
    bid DECIMAL(18, 10) NOT NULL CHECK (bid > 0),
    ask DECIMAL(18, 10) NOT NULL CHECK (ask >= bid),
    last DECIMAL(18, 10) NOT NULL CHECK (last >= 0),
    volume BIGINT NOT NULL CHECK (volume >= 0),
    volume_real DECIMAL(18, 8) NOT NULL CHECK (volume_real >= 0),
    boundary_status VARCHAR NOT NULL,
    copy_error BIGINT NOT NULL CHECK (copy_error >= 0),
    batch_returned_count BIGINT NOT NULL CHECK (batch_returned_count >= 0),
    batch_fresh_count BIGINT NOT NULL CHECK (
        batch_fresh_count >= 0 AND batch_fresh_count <= batch_returned_count
    ),
    batch_capped BOOLEAN NOT NULL,
    PRIMARY KEY (source_epoch_id, data_record_ordinal),
    FOREIGN KEY (source_epoch_id, data_record_ordinal)
        REFERENCES tick_occurrence_quality(source_epoch_id, data_record_ordinal)
);
"""

FACT_VALUE_COLUMNS = TICK_V1_HEADERS


def initialize_tick_fact_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create the v1 typed occurrence/fact tables after initialize_state()."""
    db.execute(TICK_FACT_DDL)


def tick_header_fingerprint(headers: Sequence[str]) -> str:
    """Match archive_catalogue.header_fingerprint exactly."""
    return hashlib.sha256("|".join(headers).encode("utf-8")).hexdigest()


def validate_tick_v1_header(headers: Sequence[str]) -> None:
    if tuple(headers) != TICK_V1_HEADERS:
        raise TickRowStructuralError(
            "tick CSV header does not exactly match the ordered 25-column v1 schema"
        )


def _strict_int(token: str, field: str) -> int:
    if not isinstance(token, str) or not _INTEGER_TOKEN.fullmatch(token):
        raise ValueError(f"INVALID_INTEGER:{field}")
    value = int(token, 10)
    if value < _INT64_MIN or value > _INT64_MAX:
        raise ValueError(f"INTEGER_OUT_OF_INT64_RANGE:{field}")
    return value


def _strict_decimal(token: str, field: str) -> Decimal:
    if not isinstance(token, str) or not _DECIMAL_TOKEN.fullmatch(token):
        raise ValueError(f"INVALID_DECIMAL:{field}")
    try:
        value = Decimal(token)
    except InvalidOperation as exc:
        raise ValueError(f"INVALID_DECIMAL:{field}") from exc
    if not value.is_finite():
        raise ValueError(f"NON_FINITE_DECIMAL:{field}")

    precision, scale = DECIMAL_SHAPES[field]
    sign, digits, exponent = value.as_tuple()
    del sign
    integer_digits = max(1, len(digits) + exponent)
    fractional_digits = max(0, -exponent)
    if integer_digits > precision - scale:
        raise ValueError(f"DECIMAL_INTEGER_WIDTH_EXCEEDED:{field}")
    if fractional_digits > scale:
        raise ValueError(f"DECIMAL_SCALE_EXCEEDED:{field}")
    return value


def _strict_timestamp(token: str, field: str) -> str:
    if not isinstance(token, str):
        raise ValueError(f"INVALID_TIMESTAMP:{field}")
    try:
        parsed = datetime.strptime(token, _DATETIME_FORMAT)
    except ValueError as exc:
        raise ValueError(f"INVALID_TIMESTAMP:{field}") from exc
    if parsed.strftime(_DATETIME_FORMAT) != token:
        raise ValueError(f"INVALID_TIMESTAMP_FORMAT:{field}")
    return token


def _field(row: Mapping[str, Any], field: str) -> str:
    value = row.get(field)
    if not isinstance(value, str):
        raise ValueError(f"MISSING_FIELD:{field}")
    if value == "":
        raise ValueError(f"EMPTY_FIELD:{field}")
    return value


def _check_source_identity(
    row: Mapping[str, Any],
    *,
    expected_run_id: str,
) -> None:
    try:
        symbol = _field(row, "symbol")
        run_id = _field(row, "run_id")
    except ValueError as exc:
        raise TickRowStructuralError(f"source identity fields are incomplete: {exc}") from exc
    if symbol != EXPECTED_SYMBOL:
        raise TickRowStructuralError(
            f"source symbol identity mismatch: expected {EXPECTED_SYMBOL}, observed {symbol!r}"
        )
    if run_id != expected_run_id:
        raise TickRowStructuralError(
            "source run_id does not match the catalogued collector run identity"
        )


def convert_tick_row(
    row: Mapping[str, Any],
    *,
    data_record_ordinal: int,
    expected_run_id: str,
) -> TickRowConversion:
    """Convert one complete logical row without floats, coercion or rounding.

    Structural errors (record identity/width) raise and block the source path.
    Complete-width rows with invalid field values are REJECTED occurrences so
    the caller can persist occurrence accounting without a tick_facts row.
    """
    if (
        not isinstance(data_record_ordinal, int)
        or isinstance(data_record_ordinal, bool)
        or data_record_ordinal <= 0
        or data_record_ordinal > _INT64_MAX
    ):
        raise ValueError("data_record_ordinal must be a positive signed-BIGINT ordinal")

    if None in row:
        raise TickRowStructuralError("tick row has surplus CSV fields")
    if set(row) != set(TICK_V1_HEADERS):
        raise TickRowStructuralError("tick row columns do not exactly match the v1 CSV schema")
    _check_source_identity(row, expected_run_id=expected_run_id)

    issues: set[str] = set()
    parsed: dict[str, Any] = {}

    for field in TICK_V1_HEADERS:
        try:
            token = _field(row, field)
            if field in INTEGER_FIELDS:
                parsed[field] = _strict_int(token, field)
            elif field in DECIMAL_SHAPES:
                parsed[field] = _strict_decimal(token, field)
            elif field in TIME_FIELDS:
                parsed[field] = _strict_timestamp(token, field)
            elif field == "batch_capped":
                if token not in {"true", "false"}:
                    raise ValueError("INVALID_BOOLEAN:batch_capped")
                parsed[field] = token == "true"
            else:
                parsed[field] = token
        except ValueError as exc:
            issues.add(str(exc))

    if not issues:
        if parsed["batch_sequence"] <= 0:
            issues.add("NON_POSITIVE_BATCH_SEQUENCE")
        if parsed["tick_sequence"] <= 0:
            issues.add("NON_POSITIVE_TICK_SEQUENCE")
        if parsed["tick_time_msc_server"] <= 0:
            issues.add("NON_POSITIVE_TICK_TIME_MSC")
        if parsed["flags"] < 0:
            issues.add("NEGATIVE_TICK_FLAGS")
        if parsed["bid"] <= 0:
            issues.add("NON_POSITIVE_BID")
        if parsed["ask"] <= 0:
            issues.add("NON_POSITIVE_ASK")
        if parsed["ask"] < parsed["bid"]:
            issues.add("CROSSED_BID_ASK")
        if parsed["last"] < 0:
            issues.add("NEGATIVE_LAST")
        if parsed["volume"] < 0:
            issues.add("NEGATIVE_VOLUME")
        if parsed["volume_real"] < 0:
            issues.add("NEGATIVE_VOLUME_REAL")
        if parsed["copy_error"] < 0:
            issues.add("NEGATIVE_COPY_ERROR")
        if parsed["batch_returned_count"] < 0:
            issues.add("NEGATIVE_BATCH_RETURNED_COUNT")
        if parsed["batch_fresh_count"] < 0:
            issues.add("NEGATIVE_BATCH_FRESH_COUNT")
        if parsed["batch_fresh_count"] > parsed["batch_returned_count"]:
            issues.add("BATCH_FRESH_EXCEEDS_RETURNED")

    degraded: set[str] = set()
    if not issues:
        if parsed["boundary_status"] != "VERIFIED":
            if parsed["boundary_status"] in KNOWN_BOUNDARY_STATUSES:
                degraded.add(f"BOUNDARY_{parsed['boundary_status']}")
            else:
                degraded.add("UNKNOWN_BOUNDARY_STATUS")
        if parsed["copy_error"] != 0:
            degraded.add("COPY_TICKS_ERROR")
        if parsed["batch_capped"]:
            degraded.add("BATCH_CAPPED")
        if parsed["clock_quality"] not in KNOWN_CLOCK_QUALITIES:
            degraded.add("UNKNOWN_CLOCK_QUALITY")

    all_issues = tuple(sorted(issues or degraded))
    if issues:
        status = "REJECTED"
        fact_values = None
    else:
        status = "DEGRADED" if degraded else "ACCEPTED"
        fact_values = tuple(parsed[field] for field in FACT_VALUE_COLUMNS)

    occurrence = TickOccurrence(
        data_record_ordinal=data_record_ordinal,
        quality_status=status,
        issue_codes=all_issues,
        issue_codes_json=json.dumps(
            list(all_issues), ensure_ascii=True, separators=(",", ":")
        ),
    )
    return TickRowConversion(occurrence=occurrence, fact_values=fact_values)
