#!/usr/bin/env python3
"""Read-only range audit for the archived HFM LIVE XAUUSD tick source.

This audit deliberately runs before any DuckDB DECIMAL schema is frozen. It
reads every catalogued historical object whose relative path is a collector
ticks_*.csv file, verifies the immutable gzip object against SQLite metadata,
and profiles the original decimal tokens without converting them to float.

It does not access MT5 Common Files, write to SQLite, create DuckDB files, or
modify archive objects.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
import sqlite3
import sys
import zlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from archive_catalogue import ArchivePathError, safe_join
from csv_records import read_csv_records


EXPECTED_ACCOUNT_MODE = "LIVE"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"
RUN_ID_PREFIX = f"{EXPECTED_ACCOUNT_MODE}|{EXPECTED_SERVER}|"

# Exact ordered v1 header emitted by JollaGoldReadOnlyCollector.mq5.
EXPECTED_TICK_HEADERS = (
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
DECIMAL_FIELDS = PRICE_FIELDS + ("volume_real",)
DECIMAL_TOKEN_RE = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z", flags=re.ASCII)
HASH_BLOCK_SIZE = 1024 * 1024


class AuditError(RuntimeError):
    """The archive cannot support a trustworthy decimal-range conclusion."""


@dataclass
class DecimalProfile:
    count: int = 0
    minimum: Decimal | None = None
    maximum: Decimal | None = None
    max_integer_digits: int = 0
    max_scale: int = 0
    max_single_value_precision: int = 0
    max_token_length: int = 0

    def add(self, value: Decimal, integer_digits: int, scale: int, token: str) -> None:
        self.count += 1
        self.minimum = value if self.minimum is None else min(self.minimum, value)
        self.maximum = value if self.maximum is None else max(self.maximum, value)
        self.max_integer_digits = max(self.max_integer_digits, integer_digits)
        self.max_scale = max(self.max_scale, scale)
        self.max_single_value_precision = max(
            self.max_single_value_precision, integer_digits + scale
        )
        self.max_token_length = max(self.max_token_length, len(token))

    def as_dict(self) -> dict[str, Any]:
        required_precision = max(1, self.max_integer_digits) + self.max_scale
        return {
            "count": self.count,
            "minimum": str(self.minimum) if self.minimum is not None else None,
            "maximum": str(self.maximum) if self.maximum is not None else None,
            "max_integer_digits": self.max_integer_digits,
            "max_scale": self.max_scale,
            "max_single_value_precision": self.max_single_value_precision,
            "required_precision_for_observed_integer_and_scale": required_precision,
            "max_raw_token_length": self.max_token_length,
        }


def parse_decimal_token(token: str, *, field: str, source: str) -> tuple[Decimal, int, int]:
    """Parse a finite plain decimal token and preserve its source scale.

    Scientific notation, whitespace, empty values, NaN and infinities are
    rejected. The collector serializes these fields as ordinary decimal text.
    """
    if not isinstance(token, str) or not DECIMAL_TOKEN_RE.fullmatch(token):
        raise AuditError(f"{source}: invalid {field} decimal token {token!r}")
    try:
        value = Decimal(token)
    except InvalidOperation as exc:
        raise AuditError(f"{source}: invalid {field} decimal token {token!r}") from exc
    if not value.is_finite():
        raise AuditError(f"{source}: non-finite {field} value")

    sign, digits, exponent = value.as_tuple()
    del sign
    integer_digits = max(1, len(digits) + exponent)
    scale = max(0, -exponent)
    return value, integer_digits, scale


def required_decimal_type(profiles: dict[str, DecimalProfile]) -> dict[str, Any]:
    """Calculate a lossless common DECIMAL shape for the observed value groups."""
    price_integer_digits = max(
        profiles[field].max_integer_digits for field in PRICE_FIELDS
    )
    price_scale = max(profiles[field].max_scale for field in PRICE_FIELDS)
    groups = {
        "prices_bid_ask_last": (price_integer_digits, price_scale),
        "volume_real": (
            profiles["volume_real"].max_integer_digits,
            profiles["volume_real"].max_scale,
        ),
    }

    result: dict[str, Any] = {}
    for name, (integer_digits, scale) in groups.items():
        precision = max(1, integer_digits) + scale
        result[name] = {
            "integer_digits_required": max(1, integer_digits),
            "scale_required": scale,
            "precision_required": precision,
            "duckdb_decimal_type": (
                f"DECIMAL({precision},{scale})" if precision <= 38 else None
            ),
            "within_duckdb_decimal_precision_limit": precision <= 38,
        }
    return result


def digest_gzip_object(path: Path) -> tuple[str, int, bool]:
    """Hash the complete decompressed stream, including gzip trailer/CRC checks."""
    digest = hashlib.sha256()
    size = 0
    last_byte: int | None = None
    try:
        with gzip.open(path, "rb") as stream:
            while True:
                block = stream.read(HASH_BLOCK_SIZE)
                if not block:
                    break
                digest.update(block)
                size += len(block)
                last_byte = block[-1]
    except (OSError, EOFError, zlib.error) as exc:
        raise AuditError(f"gzip read/CRC failure for {path}: {exc}") from exc
    return digest.hexdigest(), size, last_byte in (0x0A, 0x0D)


def _same_file_version(before: Any, after: Any) -> bool:
    return (
        before.st_dev == after.st_dev
        and before.st_ino == after.st_ino
        and before.st_size == after.st_size
        and before.st_mtime_ns == after.st_mtime_ns
    )


def audit_tick_object(
    *,
    archive_root: Path,
    source_object_id: str,
    run_id: str,
    relative_path: str,
    expected_sha256: str,
    expected_size: int,
    expected_record_count: int | None,
    archive_path: str,
    profiles: dict[str, DecimalProfile],
) -> tuple[int, bool]:
    """Verify and scan one immutable tick object. Returns (complete rows, tail deferred)."""
    if not run_id.startswith(RUN_ID_PREFIX):
        raise AuditError(f"{source_object_id}: catalogue run ID is outside exact HFM LIVE scope")
    source_run_id = run_id[len(RUN_ID_PREFIX):]
    if not source_run_id:
        raise AuditError(f"{source_object_id}: empty collector run ID")

    try:
        path = safe_join(archive_root, *Path(archive_path).parts)
    except (ArchivePathError, ValueError) as exc:
        raise AuditError(f"{source_object_id}: unsafe archive path {archive_path!r}: {exc}") from exc
    if not path.is_file():
        raise AuditError(f"{source_object_id}: archive object is missing: {archive_path}")

    before = path.stat()
    actual_sha256, actual_size, ends_with_line_terminator = digest_gzip_object(path)
    if actual_sha256 != expected_sha256 or actual_size != expected_size:
        raise AuditError(
            f"{source_object_id}: archive identity mismatch "
            f"sha256={actual_sha256}/{expected_sha256} size={actual_size}/{expected_size}"
        )

    complete_records = 0
    observed_records = 0
    incomplete_tail = False
    sentinel = object()

    try:
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stream:
            headers, records = read_csv_records(stream)
            if tuple(headers) != EXPECTED_TICK_HEADERS:
                raise AuditError(
                    f"{source_object_id}: tick header differs from exact v1 ordered header "
                    f"(observed_columns={len(headers)})"
                )

            while True:
                try:
                    row = next(records)
                except StopIteration:
                    break
                except csv.Error as exc:
                    if (
                        str(exc) == "unexpected end of data"
                        and not ends_with_line_terminator
                    ):
                        # Match the admission parser: an unterminated final quoted
                        # record is a deferred append tail, never a complete tick.
                        observed_records += 1
                        incomplete_tail = True
                        break
                    raise AuditError(
                        f"{source_object_id}: malformed CSV structure: {exc}"
                    ) from exc

                observed_records += 1
                row_ref = (
                    f"{run_id}/{relative_path}:data_record_ordinal="
                    f"{row.data_record_ordinal}"
                )

                if row.is_blank:
                    raise AuditError(f"{row_ref}: blank logical CSV record")
                if row.has_surplus_fields:
                    raise AuditError(f"{row_ref}: surplus CSV fields")
                if row.has_missing_fields or any(value is None for value in row.values()):
                    if not ends_with_line_terminator:
                        if next(records, sentinel) is sentinel:
                            incomplete_tail = True
                            break
                    raise AuditError(f"{row_ref}: incomplete CSV record outside an append tail")

                if row.get("symbol") != EXPECTED_SYMBOL:
                    raise AuditError(
                        f"{row_ref}: symbol {row.get('symbol')!r} is not {EXPECTED_SYMBOL}"
                    )
                if row.get("run_id") != source_run_id:
                    raise AuditError(
                        f"{row_ref}: CSV run_id does not match its catalogued source run"
                    )

                for field in DECIMAL_FIELDS:
                    value, integer_digits, scale = parse_decimal_token(
                        row[field], field=field, source=row_ref
                    )
                    profiles[field].add(value, integer_digits, scale, row[field])

                complete_records += 1

    except AuditError:
        raise
    except (UnicodeError, csv.Error, OSError, EOFError, zlib.error) as exc:
        raise AuditError(f"{source_object_id}: CSV/gzip parse failed: {exc}") from exc

    if expected_record_count is not None and observed_records != expected_record_count:
        raise AuditError(
            f"{source_object_id}: catalogue record_count={expected_record_count} "
            f"but observed logical records={observed_records}"
        )

    after = path.stat()
    if not _same_file_version(before, after):
        raise AuditError(f"{source_object_id}: archive object changed while being audited")

    return complete_records, incomplete_tail


def open_read_only_catalogue(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise AuditError(f"SQLite catalogue does not exist: {path}")
    uri = path.resolve().as_uri() + "?mode=ro"
    try:
        db = sqlite3.connect(uri, uri=True)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only = ON")
        return db
    except sqlite3.Error as exc:
        raise AuditError(f"cannot open SQLite catalogue read-only: {exc}") from exc


def run_audit(catalogue_path: Path, archive_root: Path) -> dict[str, Any]:
    if not archive_root.is_dir():
        raise AuditError(f"archive root does not exist: {archive_root}")

    profiles = {field: DecimalProfile() for field in DECIMAL_FIELDS}
    object_count = 0
    complete_records = 0
    incomplete_tail_objects = 0
    unique_paths: set[tuple[str, str]] = set()

    db = open_read_only_catalogue(catalogue_path)
    try:
        try:
            rows = db.execute(
                """
                SELECT
                    so.source_object_id,
                    so.run_id,
                    so.relative_path,
                    so.sha256,
                    so.original_size,
                    so.record_count,
                    so.archive_path
                FROM source_objects AS so
                JOIN runs AS r ON r.run_id = so.run_id
                WHERE r.account_mode = ?
                  AND r.server = ?
                  AND so.content_type = 'csv'
                  AND (
                    so.relative_path GLOB 'ticks_*.csv'
                    OR so.relative_path GLOB '*/ticks_*.csv'
                  )
                ORDER BY so.run_id, so.relative_path, so.sha256
                """,
                (EXPECTED_ACCOUNT_MODE, EXPECTED_SERVER),
            )
            candidates = rows.fetchall()
        except sqlite3.Error as exc:
            raise AuditError(
                "catalogue schema/query failure; expected runs and source_objects tables: "
                f"{exc}"
            ) from exc

        if not candidates:
            raise AuditError(
                "no catalogued ticks_*.csv source objects found for exact "
                "LIVE / HFMarketsKE-Live2 scope"
            )

        for row in candidates:
            object_count += 1
            unique_paths.add((row["run_id"], row["relative_path"]))
            rows_read, has_tail = audit_tick_object(
                archive_root=archive_root,
                source_object_id=row["source_object_id"],
                run_id=row["run_id"],
                relative_path=row["relative_path"],
                expected_sha256=row["sha256"],
                expected_size=row["original_size"],
                expected_record_count=row["record_count"],
                archive_path=row["archive_path"],
                profiles=profiles,
            )
            complete_records += rows_read
            incomplete_tail_objects += int(has_tail)
    finally:
        db.close()

    for field, profile in profiles.items():
        if profile.count == 0:
            raise AuditError(f"no complete values were observed for decimal field {field}")

    type_requirements = required_decimal_type(profiles)
    summary = {
        "audit": "HFM_LIVE_XAUUSD_TICK_DECIMAL_RANGE_V1",
        "read_only": True,
        "scope": {
            "account_mode": EXPECTED_ACCOUNT_MODE,
            "server": EXPECTED_SERVER,
            "symbol": EXPECTED_SYMBOL,
        },
        "objects_scanned": object_count,
        "source_paths_scanned": len(unique_paths),
        "complete_data_records_scanned": complete_records,
        "objects_with_deferred_incomplete_tail": incomplete_tail_objects,
        "decimal_fields": {
            field: profiles[field].as_dict() for field in DECIMAL_FIELDS
        },
        "lossless_duckdb_type_requirements": type_requirements,
        "schema_freeze_allowed_by_numeric_precision": all(
            item["within_duckdb_decimal_precision_limit"]
            for item in type_requirements.values()
        ),
        "limitations": [
            "Only catalogued ticks_*.csv objects in the exact HFM LIVE scope were scanned.",
            "Incomplete final append tails were excluded from decimal value counts.",
            "No values were converted through binary floating point or rounded.",
            "This audit profiles numeric representability; it does not approve market-data quality.",
        ],
    }
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read-only exact-decimal range audit of all catalogued HFM LIVE "
            "HFMarketsKE-Live2 XAUUSD tick CSV objects."
        )
    )
    parser.add_argument(
        "--catalogue",
        type=Path,
        required=True,
        help="Path to the archive index.sqlite3 catalogue",
    )
    parser.add_argument(
        "--archive-root",
        type=Path,
        required=True,
        help="Root directory containing the immutable gzip archive objects",
    )
    args = parser.parse_args()

    try:
        summary = run_audit(
            args.catalogue.expanduser().resolve(strict=True),
            args.archive_root.expanduser().resolve(strict=True),
        )
    except (AuditError, OSError, sqlite3.Error) as exc:
        print(f"AUDIT_FAILED: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(summary, indent=2, sort_keys=True))
    if not summary["schema_freeze_allowed_by_numeric_precision"]:
        print(
            "AUDIT_BLOCKED: required DuckDB DECIMAL precision exceeds 38; "
            "do not freeze the proposed DECIMAL schema.",
            file=sys.stderr,
        )
        return 2
    print("AUDIT_SUCCESS: exact decimal range profile completed; no schema choice implied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
