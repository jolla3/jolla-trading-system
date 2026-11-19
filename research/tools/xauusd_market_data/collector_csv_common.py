"""Shared strict primitives for explicitly supported collector CSV families."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

from collector_csv_contracts import EXPECTED_SYMBOL

_INTEGER_TOKEN = re.compile(r"[+-]?[0-9]+\Z", flags=re.ASCII)
_DATETIME_FORMAT = "%Y.%m.%d %H:%M:%S"
_INT64_MIN = -(2**63)
_INT64_MAX = 2**63 - 1


class CollectorRowStructuralError(ValueError):
    """The source row cannot safely be attached to the selected collector run."""


@dataclass(frozen=True)
class CollectorRowConversion:
    quality_status: str
    issue_codes: tuple[str, ...]
    issue_codes_json: str
    fact_values: tuple[Any, ...] | None


def strict_int(token: Any, field: str, *, minimum: int = _INT64_MIN) -> int:
    if not isinstance(token, str) or not _INTEGER_TOKEN.fullmatch(token):
        raise ValueError(f"INVALID_INTEGER:{field}")
    value = int(token, 10)
    if value < minimum or value > _INT64_MAX:
        raise ValueError(f"INTEGER_OUT_OF_RANGE:{field}")
    return value


def strict_bool(token: Any, field: str) -> bool:
    if token == "true":
        return True
    if token == "false":
        return False
    raise ValueError(f"INVALID_BOOLEAN:{field}")


def strict_timestamp(token: Any, field: str) -> str:
    if not isinstance(token, str):
        raise ValueError(f"INVALID_TIMESTAMP:{field}")
    try:
        parsed = datetime.strptime(token, _DATETIME_FORMAT)
    except ValueError as exc:
        raise ValueError(f"INVALID_TIMESTAMP:{field}") from exc
    if parsed.strftime(_DATETIME_FORMAT) != token:
        raise ValueError(f"INVALID_TIMESTAMP_FORMAT:{field}")
    return token


def required_text(row: Mapping[str, Any], field: str) -> str:
    value = row.get(field)
    if not isinstance(value, str) or value == "":
        raise ValueError(f"EMPTY_OR_MISSING_TEXT:{field}")
    return value


def optional_text(row: Mapping[str, Any], field: str) -> str:
    value = row.get(field)
    if value is None:
        raise ValueError(f"MISSING_FIELD:{field}")
    return value


def validate_run_identity(
    row: Mapping[str, Any],
    *,
    expected_run_id: str,
    symbol: str | None = None,
) -> None:
    try:
        observed_run_id = required_text(row, "run_id")
        observed_symbol = required_text(row, "symbol") if symbol is not None else None
    except ValueError as exc:
        raise CollectorRowStructuralError(
            f"collector row identity is incomplete: {exc}"
        ) from exc
    if observed_run_id != expected_run_id:
        raise CollectorRowStructuralError(
            "collector row run_id does not match its catalogued source run"
        )
    if symbol is not None and observed_symbol != symbol:
        raise CollectorRowStructuralError(
            f"collector row symbol must be {symbol!r}, observed {observed_symbol!r}"
        )


def conversion(
    quality_status: str,
    issue_codes: set[str],
    fact_values: tuple[Any, ...] | None,
) -> CollectorRowConversion:
    ordered = tuple(sorted(issue_codes))
    return CollectorRowConversion(
        quality_status=quality_status,
        issue_codes=ordered,
        issue_codes_json=json.dumps(ordered, separators=(",", ":")),
        fact_values=fact_values,
    )
