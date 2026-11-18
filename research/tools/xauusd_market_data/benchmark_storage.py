#!/usr/bin/env python3
"""Reproducible SQLite/DuckDB XAUUSD tick-store host benchmark.

Research-only. Reads the pinned, closed HFM LIVE XAUUSD source fixture.
Creates disposable databases under a temporary directory on the user's home
filesystem and removes them on exit. It never writes to the raw source tree,
the archive catalogue, or the production research.duckdb path.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

from csv_records import CsvRecord, read_csv_records

try:
    import duckdb
except ImportError as exc:  # pragma: no cover - exercised by CLI invocation
    raise SystemExit(
        "DuckDB is not installed in this interpreter. Use "
        "$HOME/.venvs/jolla-xauusd-research/bin/python."
    ) from exc


TOOL_VERSION = "1.0.0"
EXPECTED_RUN_ID = "20261116_125554_93567973"
EXPECTED_SYMBOL = "XAUUSD"
EXPECTED_ROW_COUNT = 183_272
EXPECTED_SOURCE_ROW_COUNT = 183_273
EXPECTED_MIN_SEQUENCE = 1
EXPECTED_MAX_SEQUENCE = 183_273
EXPECTED_BENCHMARK_MAX_SEQUENCE = 183_272
CHUNK_ROWS = 4_096
QUERY_REPEATS = 5
FLOAT_REL_TOL = 1e-12
FLOAT_ABS_TOL = 1e-10
DUCKDB_THREADS = 2
DUCKDB_MEMORY_LIMIT = "4GB"

RAW_FIELDS = (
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

INTEGER_FIELDS = {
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
}
FLOAT_FIELDS = {"bid", "ask", "last", "volume_real"}
BOOLEAN_FIELDS = {"batch_capped"}
TEXT_FIELDS = set(RAW_FIELDS) - INTEGER_FIELDS - FLOAT_FIELDS - BOOLEAN_FIELDS
TIME_FIELDS = (
    "tick_time_server",
    "receive_server_time_calculated",
    "last_quote_server_time",
    "receive_gmt_time",
    "receive_local_time",
)

PROVENANCE_FIELDS = (
    "source_relative_path",
    "source_sha256",
    "source_row_number",
)
ALL_FIELDS = RAW_FIELDS + PROVENANCE_FIELDS

DUCK_TYPES = {
    **{name: "BIGINT" for name in INTEGER_FIELDS},
    **{name: "DOUBLE" for name in FLOAT_FIELDS},
    **{name: "BOOLEAN" for name in BOOLEAN_FIELDS},
    **{name: "VARCHAR" for name in TEXT_FIELDS},
    "source_relative_path": "VARCHAR",
    "source_sha256": "VARCHAR",
    "source_row_number": "BIGINT",
}
SQLITE_TYPES = {
    **{name: "INTEGER" for name in INTEGER_FIELDS},
    **{name: "REAL" for name in FLOAT_FIELDS},
    **{name: "INTEGER" for name in BOOLEAN_FIELDS},
    **{name: "TEXT" for name in TEXT_FIELDS},
    "source_relative_path": "TEXT",
    "source_sha256": "TEXT",
    "source_row_number": "INTEGER",
}

EXPECTED_FILES = {
    "ticks_XAUUSD_20261116_11.csv": {
        "sha256": "dac7c983e629cdca81ac3f7ec97522bcae88c89b62cfa95187816300f8a8d89a",
        "rows": 5657,
        "first_sequence": 1,
        "last_sequence": 5657,
    },
    "ticks_XAUUSD_20261116_12.csv": {
        "sha256": "8fee2208c6d407fc1df95d93f60d8448f0d891f3da4425d2ef2c23c198f3e962",
        "rows": 17079,
        "first_sequence": 5658,
        "last_sequence": 22736,
    },
    "ticks_XAUUSD_20261116_13.csv": {
        "sha256": "1427d0f49fc716148190ce7bf60adfb289e8048b217d1e408793ee5fe704267c",
        "rows": 14509,
        "first_sequence": 22737,
        "last_sequence": 37245,
    },
    "ticks_XAUUSD_20261116_14.csv": {
        "sha256": "f3bf3aee5fcd82d0ca15a9f34a09768dff6298339480f687c204aeeae5c061ff",
        "rows": 18952,
        "first_sequence": 37246,
        "last_sequence": 56197,
    },
    "ticks_XAUUSD_20261116_15.csv": {
        "sha256": "1255aef4d22a32752b12f393d301efc13eb0c9c84a348443a288455db6242865",
        "rows": 28472,
        "first_sequence": 56198,
        "last_sequence": 84669,
    },
    "ticks_XAUUSD_20261116_16.csv": {
        "sha256": "87fde09c9ccd5dc7db3cc977dff0ee356bacf47e6d8249924f143510e803a41c",
        "rows": 36642,
        "first_sequence": 84670,
        "last_sequence": 121311,
    },
    "ticks_XAUUSD_20261116_17.csv": {
        "sha256": "a071a9ec33fed57e75297f3d015e8d78cb89606760395af19430086e2656b795",
        "rows": 36000,
        "first_sequence": 121312,
        "last_sequence": 157311,
    },
    "ticks_XAUUSD_20261116_18.csv": {
        "sha256": "920d21bd1f6af7fa1210bd56ca02fe18207482641f5885a5f2d48caf4867fffd",
        "rows": 25962,
        "first_sequence": 157312,
        "last_sequence": 183273,
    },
}

POINT_SEQUENCES = (1, 5657, 84669, 121311, 183272)
INDEX_NAME = "idx_ticks_identity"


class BenchmarkError(RuntimeError):
    pass


@dataclass(frozen=True)
class SourceFile:
    path: Path
    relative_path: str
    sha256: str
    bytes: int
    rows: int
    first_sequence: int
    last_sequence: int


@dataclass
class FixtureReference:
    files: list[SourceFile]
    row_count: int
    min_sequence: int
    max_sequence: int
    min_time_msc: int
    max_time_msc: int
    average_spread: float
    maximum_spread: float
    total_quote_lag_ms: int
    category_counts: dict[tuple[str, str], int]
    category_average_spread: dict[tuple[str, str], float]
    category_max_quote_lag_ms: dict[tuple[str, str], int]
    window_bounds: list[tuple[int, int]]
    window_counts: list[int]
    window_average_spread: list[float | None]
    window_maximum_spread: list[float | None]
    window_average_quote_lag_ms: list[float | None]
    sampled_rows: dict[int, tuple[Any, ...]]
    source_category_counts: dict[str, dict[str, int]]


@dataclass
class EngineMetrics:
    engine: str
    repeat: int
    load_commit_seconds: float
    index_seconds: float
    checkpoint_seconds: float
    bytes_before_checkpoint: int
    bytes_after_checkpoint: int
    database_path: str


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def bytes_for_paths(paths: Iterable[Path]) -> int:
    total = 0
    for path in paths:
        try:
            if path.is_file():
                total += path.stat().st_size
        except FileNotFoundError:
            pass
    return total


def sqlite_files(database_path: Path) -> list[Path]:
    return [
        database_path,
        Path(str(database_path) + "-wal"),
        Path(str(database_path) + "-shm"),
    ]


def duckdb_files(database_path: Path) -> list[Path]:
    return [database_path, Path(str(database_path) + ".wal")]


def parse_source_value(field: str, raw: str, location: str) -> Any:
    if raw is None or raw == "":
        raise BenchmarkError(f"Blank field {field!r} at {location}")
    if "\n" in raw or "\r" in raw:
        raise BenchmarkError(f"Multiline field {field!r} at {location}; physical row lineage is unsafe")
    try:
        if field in INTEGER_FIELDS:
            return int(raw)
        if field in FLOAT_FIELDS:
            value = float(raw)
            if not math.isfinite(value):
                raise ValueError("non-finite")
            return value
        if field in BOOLEAN_FIELDS:
            normalized = raw.strip().lower()
            if normalized == "true":
                return True
            if normalized == "false":
                return False
            raise ValueError("expected true/false")
        if field in TEXT_FIELDS:
            return raw
    except ValueError as exc:
        raise BenchmarkError(
            f"Invalid {field}={raw!r} at {location}: {exc}"
        ) from exc
    raise BenchmarkError(f"Unknown source field {field!r}")


def iter_source_records(
    path: Path,
    *,
    expected_rows: int | None = None,
) -> Iterator[CsvRecord]:
    """Yield strict, structurally valid records from one pinned benchmark CSV.

    The source row number is the one-based logical CSV record number including
    the header. Blank, short and over-wide records are rejected rather than
    silently shifting provenance or fixture row counts.
    """
    observed_rows = 0
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            headers, records = read_csv_records(source)
            if tuple(headers) != RAW_FIELDS:
                raise BenchmarkError(
                    f"Header mismatch in {path.name}: expected={RAW_FIELDS!r}, "
                    f"actual={tuple(headers)!r}"
                )

            for row in records:
                source_record_number = row.csv_record_number
                if row.is_blank:
                    raise BenchmarkError(
                        f"Blank logical CSV record at {path.name}:{source_record_number}"
                    )
                if row.has_missing_fields or row.has_surplus_fields:
                    raise BenchmarkError(
                        f"Malformed CSV record at {path.name}:{source_record_number}: "
                        f"missing_fields={list(row.missing_fields)!r}, "
                        f"surplus_field_count={len(row.surplus_fields)}"
                    )
                observed_rows += 1
                yield row

    except (UnicodeError, csv.Error) as exc:
        raise BenchmarkError(
            f"Invalid CSV encoding/structure in {path.name}: {exc}"
        ) from exc

    if expected_rows is not None and observed_rows != expected_rows:
        raise BenchmarkError(
            f"Unexpected row count in {path.name}: "
            f"expected={expected_rows} actual={observed_rows}"
        )


def typed_row(
    row: dict[str, str],
    relative_path: str,
    file_hash: str,
    source_record_number: int,
) -> tuple[Any, ...]:
    location = f"{relative_path}:{source_record_number}"
    values = [parse_source_value(field, row.get(field), location) for field in RAW_FIELDS]
    values.extend((relative_path, file_hash, source_record_number))
    return tuple(values)


def compare_value(
    kind: str,
    left: Any,
    right: Any,
    *,
    rel_tol: float = FLOAT_REL_TOL,
    abs_tol: float = FLOAT_ABS_TOL,
) -> tuple[bool, str]:
    if left is None or right is None:
        return (left is None and right is None, "NULL mismatch")
    if kind == "bool":
        left_valid = isinstance(left, bool) or (
            isinstance(left, int) and not isinstance(left, bool) and left in (0, 1)
        )
        right_valid = isinstance(right, bool) or (
            isinstance(right, int) and not isinstance(right, bool) and right in (0, 1)
        )
        if not left_valid or not right_valid:
            return False, f"invalid boolean representation: {type(left).__name__}, {type(right).__name__}"
        return bool(left) == bool(right), "boolean mismatch"
    if kind == "int":
        valid_left = isinstance(left, int) and not isinstance(left, bool)
        valid_right = isinstance(right, int) and not isinstance(right, bool)
        if not valid_left or not valid_right:
            return False, f"integer type mismatch: {type(left).__name__}, {type(right).__name__}"
        return left == right, "integer value mismatch"
    if kind == "float":
        valid_left = isinstance(left, (int, float)) and not isinstance(left, bool)
        valid_right = isinstance(right, (int, float)) and not isinstance(right, bool)
        if not valid_left or not valid_right:
            return False, f"float type mismatch: {type(left).__name__}, {type(right).__name__}"
        same = math.isclose(float(left), float(right), rel_tol=rel_tol, abs_tol=abs_tol)
        return same, f"float mismatch (rel_tol={rel_tol}, abs_tol={abs_tol})"
    if kind == "text":
        if not isinstance(left, str) or not isinstance(right, str):
            return False, f"text type mismatch: {type(left).__name__}, {type(right).__name__}"
        return left == right, "text mismatch"
    return type(left) is type(right) and left == right, "value/type mismatch"


def assert_comparable(
    left: Sequence[Any],
    right: Sequence[Any],
    kinds: Sequence[str],
    context: str,
) -> None:
    if len(left) != len(right) or len(left) != len(kinds):
        raise BenchmarkError(
            f"{context}: result shape mismatch left={len(left)} right={len(right)} "
            f"expected_columns={len(kinds)}"
        )
    for index, (a, b, kind) in enumerate(zip(left, right, kinds)):
        matched, reason = compare_value(kind, a, b)
        if not matched:
            raise BenchmarkError(
                f"{context}: column_index={index}, kind={kind}, reason={reason}; "
                f"left={a!r} ({type(a).__name__}), "
                f"right={b!r} ({type(b).__name__})"
            )


def field_kind(field: str) -> str:
    if field in BOOLEAN_FIELDS:
        return "bool"
    if field in INTEGER_FIELDS or field == "source_row_number":
        return "int"
    if field in FLOAT_FIELDS:
        return "float"
    return "text"


ROW_KINDS = [field_kind(field) for field in ALL_FIELDS]
PLACEHOLDERS = ",".join("?" for _ in ALL_FIELDS)
COLUMN_SQL = ", ".join('"' + name + '"' for name in ALL_FIELDS)
RAW_COLUMN_SQL = ", ".join('"' + name + '"' for name in RAW_FIELDS)
SQLITE_CREATE_TABLE = (
    "CREATE TABLE ticks ("
    + ", ".join(f'"{name}" {SQLITE_TYPES[name]}' for name in ALL_FIELDS)
    + ")"
)
DUCKDB_CREATE_TABLE = (
    "CREATE TABLE ticks ("
    + ", ".join(f'"{name}" {DUCK_TYPES[name]}' for name in ALL_FIELDS)
    + ")"
)


def fixture_paths(run_dir: Path) -> list[Path]:
    paths = [run_dir / name for name in EXPECTED_FILES]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise BenchmarkError("Missing required fixture file(s): " + ", ".join(missing))
    return paths


def audit_fixture(run_dir: Path) -> FixtureReference:
    """Revalidate the exact pinned fixture before any database is created."""
    if not run_dir.is_dir():
        raise BenchmarkError(f"Run directory does not exist: {run_dir}")

    files: list[SourceFile] = []
    total_rows = 0
    eligible_rows = 0
    expected_sequence = 1
    previous_tick_msc: int | None = None
    batch_metadata: dict[int, tuple[Any, ...]] = {}
    batch_actual_counts: Counter[int] = Counter()
    category_counts: Counter[tuple[str, str]] = Counter()
    source_category_counts: dict[str, Counter[str]] = {
        "clock_quality": Counter(),
        "boundary_status": Counter(),
        "batch_capped": Counter(),
    }

    spreads: list[float] = []
    quote_lags: list[int] = []
    min_time_msc: int | None = None
    max_time_msc: int | None = None
    sampled_rows: dict[int, tuple[Any, ...]] = {}
    window_spreads: list[list[float]] = [[], [], [], []]
    window_quote_lags: list[list[int]] = [[], [], [], []]
    window_counts = [0, 0, 0, 0]
    source_first_sequence: int | None = None
    source_last_sequence: int | None = None

    # First pass: verify exact source hashes and headers, then audit every row.
    for path in fixture_paths(run_dir):
        expected = EXPECTED_FILES[path.name]
        before_hash = sha256_file(path)
        if before_hash != expected["sha256"]:
            raise BenchmarkError(
                f"Source hash changed for {path.name}: expected={expected['sha256']} "
                f"actual={before_hash}. Refusing to benchmark a different fixture."
            )

        file_rows = 0
        first_sequence: int | None = None
        last_sequence: int | None = None

        for row in iter_source_records(path, expected_rows=expected["rows"]):
                source_record_number = row.csv_record_number
                file_rows += 1
                total_rows += 1
                row_typed = typed_row(
                    row,
                    path.name,
                    before_hash,
                    source_record_number,
                )
                data = dict(zip(ALL_FIELDS, row_typed))
                for time_field in TIME_FIELDS:
                    try:
                        datetime.strptime(data[time_field], "%Y.%m.%d %H:%M:%S")
                    except ValueError as exc:
                        raise BenchmarkError(
                            f"Invalid broker/calculated time {time_field}="
                            f"{data[time_field]!r} at {path.name}:{source_record_number}"
                        ) from exc

                if data["symbol"] != EXPECTED_SYMBOL:
                    raise BenchmarkError(
                        f"Unexpected symbol at {path.name}:{source_record_number}: {data['symbol']!r}"
                    )
                if data["run_id"] != EXPECTED_RUN_ID:
                    raise BenchmarkError(
                        f"Unexpected run ID at {path.name}:{source_record_number}: {data['run_id']!r}"
                    )

                sequence = data["tick_sequence"]
                if sequence != expected_sequence:
                    raise BenchmarkError(
                        f"Tick sequence discontinuity at {path.name}:{source_record_number}: "
                        f"expected={expected_sequence}, observed={sequence}"
                    )
                expected_sequence += 1
                first_sequence = sequence if first_sequence is None else first_sequence
                last_sequence = sequence
                source_first_sequence = sequence if source_first_sequence is None else source_first_sequence
                source_last_sequence = sequence

                tick_msc = data["tick_time_msc_server"]
                if previous_tick_msc is not None and tick_msc < previous_tick_msc:
                    raise BenchmarkError(
                        f"Broker tick time moved backwards at {path.name}:{source_record_number}"
                    )
                previous_tick_msc = tick_msc

                if data["bid"] <= 0 or data["ask"] < data["bid"]:
                    raise BenchmarkError(
                        f"Invalid bid/ask at {path.name}:{source_record_number}: "
                        f"bid={data['bid']} ask={data['ask']}"
                    )
                if data["copy_error"] != 0:
                    raise BenchmarkError(
                        f"Non-zero CopyTicks error at {path.name}:{source_record_number}"
                    )
                if data["batch_capped"]:
                    raise BenchmarkError(
                        f"Capped batch in benchmark fixture at {path.name}:{source_record_number}"
                    )
                if data["boundary_status"] not in {"INITIAL_WINDOW", "VERIFIED"}:
                    raise BenchmarkError(
                        f"Unverified boundary in benchmark fixture at {path.name}:{source_record_number}"
                    )

                metadata = (
                    data["boundary_status"],
                    data["copy_error"],
                    data["batch_returned_count"],
                    data["batch_fresh_count"],
                    data["batch_capped"],
                )
                batch = data["batch_sequence"]
                previous_metadata = batch_metadata.setdefault(batch, metadata)
                if previous_metadata != metadata:
                    raise BenchmarkError(
                        f"Batch metadata differs within batch {batch} at "
                        f"{path.name}:{source_record_number}"
                    )
                batch_actual_counts[batch] += 1

                for category in source_category_counts:
                    category_value = str(data[category])
                    if category == "batch_capped":
                        category_value = category_value.lower()
                    source_category_counts[category][category_value] += 1

                if sequence <= EXPECTED_BENCHMARK_MAX_SEQUENCE:
                    eligible_rows += 1
                    spread = data["ask"] - data["bid"]
                    spreads.append(spread)
                    quote_lags.append(data["last_quote_lag_ms"])
                    category = (data["boundary_status"], data["clock_quality"])
                    category_counts[category] += 1

                    if min_time_msc is None or tick_msc < min_time_msc:
                        min_time_msc = tick_msc
                    if max_time_msc is None or tick_msc > max_time_msc:
                        max_time_msc = tick_msc

                    if sequence in POINT_SEQUENCES:
                        sampled_rows[sequence] = row_typed

                # The sample is one continuous sequence; retain all tick times
                # for the independent four-window reference after the first pass.

        if file_rows != expected["rows"]:
            raise BenchmarkError(
                f"Unexpected row count in {path.name}: expected={expected['rows']} actual={file_rows}"
            )
        if first_sequence != expected["first_sequence"] or last_sequence != expected["last_sequence"]:
            raise BenchmarkError(
                f"Unexpected sequence range in {path.name}: "
                f"{first_sequence}..{last_sequence}"
            )
        after_hash = sha256_file(path)
        if after_hash != before_hash:
            raise BenchmarkError(f"Source changed while being audited: {path.name}")

        files.append(
            SourceFile(
                path=path,
                relative_path=path.name,
                sha256=before_hash,
                bytes=path.stat().st_size,
                rows=file_rows,
                first_sequence=first_sequence or 0,
                last_sequence=last_sequence or 0,
            )
        )

    if total_rows != EXPECTED_SOURCE_ROW_COUNT:
        raise BenchmarkError(
            f"Expected {EXPECTED_SOURCE_ROW_COUNT} physical rows; got {total_rows}"
        )
    if eligible_rows != EXPECTED_ROW_COUNT:
        raise BenchmarkError(
            f"Expected {EXPECTED_ROW_COUNT} eligible benchmark rows; got {eligible_rows}"
        )
    if source_first_sequence != EXPECTED_MIN_SEQUENCE or source_last_sequence != EXPECTED_MAX_SEQUENCE:
        raise BenchmarkError(
            f"Unexpected full source sequence range {source_first_sequence}..{source_last_sequence}"
        )

    # Every closed batch is complete except the intentionally excluded final
    # batch 50850, whose second fresh row is in the next hourly file.
    mismatches = []
    for batch, metadata in batch_metadata.items():
        actual = batch_actual_counts[batch]
        expected_fresh = metadata[3]
        if actual != expected_fresh:
            mismatches.append((batch, expected_fresh, actual))
    if mismatches != [(50850, 2, 1)]:
        raise BenchmarkError(
            f"Unexpected partial-batch inventory: {mismatches!r}; "
            "the only accepted partial boundary is batch 50850 with 1/2 rows"
        )

    expected_clock = {"calculated_only": 4887, "fresh_quote_crosscheck": 178386}
    expected_boundary = {"INITIAL_WINDOW": 4624, "VERIFIED": 178649}
    expected_cap = {"false": EXPECTED_SOURCE_ROW_COUNT}
    if dict(source_category_counts["clock_quality"]) != expected_clock:
        raise BenchmarkError(
            f"Unexpected clock quality counts: {dict(source_category_counts['clock_quality'])}"
        )
    if dict(source_category_counts["boundary_status"]) != expected_boundary:
        raise BenchmarkError(
            f"Unexpected boundary counts: {dict(source_category_counts['boundary_status'])}"
        )
    if dict(source_category_counts["batch_capped"]) != expected_cap:
        raise BenchmarkError(
            f"Unexpected cap counts: {dict(source_category_counts['batch_capped'])}"
        )

    # Re-read the exact fixture's eligible time values to build independent
    # four-window summaries. This work is outside all timed database loads.
    eligible_times: list[tuple[int, float, int]] = []
    for source_file in files:
        for row in iter_source_records(source_file.path, expected_rows=source_file.rows):
                sequence = int(row["tick_sequence"])
                if sequence > EXPECTED_BENCHMARK_MAX_SEQUENCE:
                    continue
                eligible_times.append(
                    (
                        int(row["tick_time_msc_server"]),
                        float(row["ask"]) - float(row["bid"]),
                        int(row["last_quote_lag_ms"]),
                    )
                )

    if len(eligible_times) != EXPECTED_ROW_COUNT:
        raise BenchmarkError("Independent window reference row count mismatch")

    assert min_time_msc is not None and max_time_msc is not None
    span = max_time_msc - min_time_msc + 1
    window_bounds: list[tuple[int, int]] = []
    window_spreads = [[], [], [], []]
    window_quote_lags = [[], [], [], []]
    for index in range(4):
        start = min_time_msc + (span * index // 4)
        end = min_time_msc + (span * (index + 1) // 4)
        if index == 3:
            end = max_time_msc + 1
        window_bounds.append((start, end))

    for tick_msc, spread, quote_lag in eligible_times:
        index = next(
            (
                candidate
                for candidate, (start, end) in enumerate(window_bounds)
                if start <= tick_msc < end
            ),
            None,
        )
        if index is None:
            raise BenchmarkError(f"Tick timestamp outside benchmark windows: {tick_msc}")
        window_counts[index] += 1
        window_spreads[index].append(spread)
        window_quote_lags[index].append(quote_lag)

    for index in range(4):
        if window_counts[index] != len(window_spreads[index]):
            raise BenchmarkError("Window reference accounting mismatch")

    category_spreads: dict[tuple[str, str], list[float]] = defaultdict(list)
    category_lags: dict[tuple[str, str], list[int]] = defaultdict(list)
    for source_file in files:
        for row in iter_source_records(source_file.path, expected_rows=source_file.rows):
                if int(row["tick_sequence"]) > EXPECTED_BENCHMARK_MAX_SEQUENCE:
                    continue
                key = (row["boundary_status"], row["clock_quality"])
                category_spreads[key].append(float(row["ask"]) - float(row["bid"]))
                category_lags[key].append(int(row["last_quote_lag_ms"]))

    return FixtureReference(
        files=files,
        row_count=eligible_rows,
        min_sequence=EXPECTED_MIN_SEQUENCE,
        max_sequence=EXPECTED_BENCHMARK_MAX_SEQUENCE,
        min_time_msc=min_time_msc,
        max_time_msc=max_time_msc,
        average_spread=math.fsum(spreads) / len(spreads),
        maximum_spread=max(spreads),
        total_quote_lag_ms=sum(quote_lags),
        category_counts=dict(category_counts),
        category_average_spread={
            key: math.fsum(values) / len(values)
            for key, values in category_spreads.items()
        },
        category_max_quote_lag_ms={
            key: max(values)
            for key, values in category_lags.items()
        },
        window_bounds=window_bounds,
        window_counts=window_counts,
        window_average_spread=[
            math.fsum(values) / len(values) if values else None
            for values in window_spreads
        ],
        window_maximum_spread=[
            max(values) if values else None
            for values in window_spreads
        ],
        window_average_quote_lag_ms=[
            math.fsum(values) / len(values) if values else None
            for values in window_quote_lags
        ],
        sampled_rows=sampled_rows,
        source_category_counts={
            name: dict(counter) for name, counter in source_category_counts.items()
        },
    )


def iter_typed_rows(files: Sequence[SourceFile]) -> Iterator[tuple[Any, ...]]:
    count = 0
    for source_file in files:
        for row in iter_source_records(source_file.path, expected_rows=source_file.rows):
                source_record_number = row.csv_record_number
                sequence = int(row["tick_sequence"])
                if sequence > EXPECTED_BENCHMARK_MAX_SEQUENCE:
                    continue
                count += 1
                yield typed_row(
                    row,
                    source_file.relative_path,
                    source_file.sha256,
                    source_record_number,
                )
    if count != EXPECTED_ROW_COUNT:
        raise BenchmarkError(f"Loader yielded {count} rows, expected {EXPECTED_ROW_COUNT}")


def chunks(iterator: Iterable[tuple[Any, ...]], size: int) -> Iterator[list[tuple[Any, ...]]]:
    block: list[tuple[Any, ...]] = []
    for row in iterator:
        block.append(row)
        if len(block) >= size:
            yield block
            block = []
    if block:
        yield block


def create_duckdb_connection(database_path: Path, temp_path: Path):
    config = {
        "threads": str(DUCKDB_THREADS),
        "memory_limit": DUCKDB_MEMORY_LIMIT,
        "temp_directory": str(temp_path),
    }
    connection = duckdb.connect(str(database_path), config=config)
    connection.execute(f"SET threads={DUCKDB_THREADS}")
    connection.execute(f"SET memory_limit='{DUCKDB_MEMORY_LIMIT}'")
    return connection


def create_duckdb_table(connection) -> None:
    connection.execute(DUCKDB_CREATE_TABLE)


def native_csv_insert_one(
    connection,
    source_file: SourceFile,
    *,
    maximum_sequence: int,
) -> None:
    """Insert one source CSV with explicit types and deterministic record lineage."""
    columns_sql = "{ " + ", ".join(
        f"{sql_literal(name)}: {sql_literal(DUCK_TYPES[name])}"
        for name in RAW_FIELDS
    ) + " }"
    path_sql = sql_literal(source_file.path.as_posix())
    source_sql = f"""
        INSERT INTO ticks ({COLUMN_SQL})
        SELECT
            {RAW_COLUMN_SQL},
            ? AS source_relative_path,
            ? AS source_sha256,
            source_row_number
        FROM (
            SELECT
                *,
                row_number() OVER (ORDER BY tick_sequence) + 1 AS source_row_number
            FROM read_csv(
                {path_sql},
                delim=',',
                header=true,
                auto_detect=false,
                columns={columns_sql},
                encoding='utf-8'
            )
        ) AS parsed
        WHERE "tick_sequence" <= ?
        ORDER BY "tick_sequence"
    """
    connection.execute(
        source_sql,
        [source_file.relative_path, source_file.sha256, maximum_sequence],
    )


def run_sqlite_load(database_path: Path, reference: FixtureReference, repeat: int) -> EngineMetrics:
    connection = sqlite3.connect(database_path)
    try:
        journal_mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        if str(journal_mode).lower() != "wal":
            raise BenchmarkError(f"SQLite refused WAL mode: {journal_mode!r}")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA wal_autocheckpoint=0")
        synchronous = connection.execute("PRAGMA synchronous").fetchone()[0]
        if synchronous != 2:
            raise BenchmarkError(f"SQLite synchronous is not FULL: {synchronous}")
        connection.execute(SQLITE_CREATE_TABLE)

        started = time.perf_counter()
        connection.execute("BEGIN IMMEDIATE")
        inserted = 0
        for block in chunks(iter_typed_rows(reference.files), CHUNK_ROWS):
            connection.executemany(
                f"INSERT INTO ticks ({COLUMN_SQL}) VALUES ({PLACEHOLDERS})",
                block,
            )
            inserted += len(block)
        if inserted != EXPECTED_ROW_COUNT:
            raise BenchmarkError(f"SQLite inserted {inserted} rows")
        connection.commit()
        load_seconds = time.perf_counter() - started

        index_started = time.perf_counter()
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            f"CREATE UNIQUE INDEX {INDEX_NAME} "
            "ON ticks(run_id, symbol, tick_sequence)"
        )
        connection.commit()
        index_seconds = time.perf_counter() - index_started

        before_checkpoint = bytes_for_paths(sqlite_files(database_path))
        checkpoint_started = time.perf_counter()
        checkpoint_result = connection.execute(
            "PRAGMA wal_checkpoint(TRUNCATE)"
        ).fetchone()
        checkpoint_seconds = time.perf_counter() - checkpoint_started
        if checkpoint_result and checkpoint_result[0] != 0:
            raise BenchmarkError(f"SQLite WAL checkpoint busy/error: {checkpoint_result!r}")
        connection.close()
        after_checkpoint = bytes_for_paths(sqlite_files(database_path))

        return EngineMetrics(
            engine="sqlite_executemany",
            repeat=repeat,
            load_commit_seconds=load_seconds,
            index_seconds=index_seconds,
            checkpoint_seconds=checkpoint_seconds,
            bytes_before_checkpoint=before_checkpoint,
            bytes_after_checkpoint=after_checkpoint,
            database_path=str(database_path),
        )
    except Exception:
        try:
            connection.rollback()
        except Exception:
            pass
        connection.close()
        raise


def run_duckdb_appender_load(
    database_path: Path,
    temp_path: Path,
    reference: FixtureReference,
    repeat: int,
) -> EngineMetrics:
    connection = create_duckdb_connection(database_path, temp_path)
    try:
        create_duckdb_table(connection)
        started = time.perf_counter()
        connection.execute("BEGIN TRANSACTION")
        inserted = 0
        with connection.appender("ticks") as appender:
            for block in chunks(iter_typed_rows(reference.files), CHUNK_ROWS):
                appender.append_rows(block)
                appender.flush()
                inserted += len(block)
        if inserted != EXPECTED_ROW_COUNT:
            raise BenchmarkError(f"DuckDB Appender inserted {inserted} rows")
        connection.execute("COMMIT")
        load_seconds = time.perf_counter() - started

        index_started = time.perf_counter()
        connection.execute("BEGIN TRANSACTION")
        connection.execute(
            f"CREATE UNIQUE INDEX {INDEX_NAME} "
            "ON ticks(run_id, symbol, tick_sequence)"
        )
        connection.execute("COMMIT")
        index_seconds = time.perf_counter() - index_started

        before_checkpoint = bytes_for_paths(duckdb_files(database_path))
        checkpoint_started = time.perf_counter()
        connection.execute("CHECKPOINT")
        checkpoint_seconds = time.perf_counter() - checkpoint_started
        connection.close()
        after_checkpoint = bytes_for_paths(duckdb_files(database_path))

        return EngineMetrics(
            engine="duckdb_appender",
            repeat=repeat,
            load_commit_seconds=load_seconds,
            index_seconds=index_seconds,
            checkpoint_seconds=checkpoint_seconds,
            bytes_before_checkpoint=before_checkpoint,
            bytes_after_checkpoint=after_checkpoint,
            database_path=str(database_path),
        )
    except Exception:
        try:
            connection.execute("ROLLBACK")
        except Exception:
            pass
        connection.close()
        raise


def run_duckdb_native_load(
    database_path: Path,
    temp_path: Path,
    reference: FixtureReference,
    repeat: int,
) -> EngineMetrics:
    connection = create_duckdb_connection(database_path, temp_path)
    try:
        create_duckdb_table(connection)
        started = time.perf_counter()
        connection.execute("BEGIN TRANSACTION")
        inserted_files = 0
        for source_file in reference.files:
            native_csv_insert_one(
                connection,
                source_file,
                maximum_sequence=EXPECTED_BENCHMARK_MAX_SEQUENCE,
            )
            inserted_files += 1
        if inserted_files != len(reference.files):
            raise BenchmarkError(
                f"DuckDB native CSV path read {inserted_files} files, "
                f"expected {len(reference.files)}"
            )
        connection.execute("COMMIT")
        load_seconds = time.perf_counter() - started

        index_started = time.perf_counter()
        connection.execute("BEGIN TRANSACTION")
        connection.execute(
            f"CREATE UNIQUE INDEX {INDEX_NAME} "
            "ON ticks(run_id, symbol, tick_sequence)"
        )
        connection.execute("COMMIT")
        index_seconds = time.perf_counter() - index_started

        before_checkpoint = bytes_for_paths(duckdb_files(database_path))
        checkpoint_started = time.perf_counter()
        connection.execute("CHECKPOINT")
        checkpoint_seconds = time.perf_counter() - checkpoint_started
        connection.close()
        after_checkpoint = bytes_for_paths(duckdb_files(database_path))

        return EngineMetrics(
            engine="duckdb_native_csv",
            repeat=repeat,
            load_commit_seconds=load_seconds,
            index_seconds=index_seconds,
            checkpoint_seconds=checkpoint_seconds,
            bytes_before_checkpoint=before_checkpoint,
            bytes_after_checkpoint=after_checkpoint,
            database_path=str(database_path),
        )
    except Exception:
        try:
            connection.execute("ROLLBACK")
        except Exception:
            pass
        connection.close()
        raise


def open_read_connection(engine: str, database_path: Path):
    if engine == "sqlite_executemany":
        # The disposable SQLite file remains in a writable temp directory.
        # Reopen read/write because WAL mode may need to recreate -shm/-wal
        # after the explicit checkpoint and close; the query suite issues SELECTs only.
        return sqlite3.connect(database_path)
    return duckdb.connect(
        str(database_path),
        read_only=True,
        config={
            "threads": str(DUCKDB_THREADS),
            "memory_limit": DUCKDB_MEMORY_LIMIT,
        },
    )


def compare_full_tables(
    sqlite_path: Path,
    duck_path: Path,
    duck_engine: str,
    repeat: int,
) -> None:
    sqlite_connection = open_read_connection("sqlite_executemany", sqlite_path)
    duck_connection = open_read_connection(duck_engine, duck_path)
    left_cursor = sqlite_connection.execute(
        f"SELECT {COLUMN_SQL} FROM ticks ORDER BY tick_sequence"
    )
    right_cursor = duck_connection.execute(
        f"SELECT {COLUMN_SQL} FROM ticks ORDER BY tick_sequence"
    )
    checked = 0
    try:
        while True:
            left_rows = left_cursor.fetchmany(CHUNK_ROWS)
            right_rows = right_cursor.fetchmany(CHUNK_ROWS)
            if len(left_rows) != len(right_rows):
                raise BenchmarkError(
                    f"repeat={repeat} {duck_engine}: row batch length mismatch "
                    f"at checked={checked}: sqlite={len(left_rows)} duckdb={len(right_rows)}"
                )
            if not left_rows:
                break
            for row_offset, (left, right) in enumerate(zip(left_rows, right_rows)):
                global_row = checked + row_offset + 1
                if len(left) != len(right):
                    raise BenchmarkError(
                        f"repeat={repeat} {duck_engine}: row width mismatch at {global_row}"
                    )
                for col_index, (a, b, kind) in enumerate(zip(left, right, ROW_KINDS)):
                    matched, reason = compare_value(kind, a, b)
                    if not matched:
                        field = ALL_FIELDS[col_index]
                        raise BenchmarkError(
                            f"repeat={repeat} {duck_engine}: first row mismatch at "
                            f"ordered_row={global_row}, field={field}, kind={kind}, reason={reason}; "
                            f"sqlite={a!r} ({type(a).__name__}), "
                            f"duckdb={b!r} ({type(b).__name__})"
                        )
            checked += len(left_rows)
    finally:
        sqlite_connection.close()
        duck_connection.close()

    if checked != EXPECTED_ROW_COUNT:
        raise BenchmarkError(
            f"repeat={repeat} {duck_engine}: compared {checked} rows, expected {EXPECTED_ROW_COUNT}"
        )
    print(
        f"CORRECTNESS repeat={repeat} engine={duck_engine}: "
        f"exact ordered rows/provenance={checked:,} PASS"
    )


def query_definitions(reference: FixtureReference):
    full_summary_sql = """
        SELECT
            COUNT(*) AS row_count,
            MIN(tick_sequence) AS min_sequence,
            MAX(tick_sequence) AS max_sequence,
            MIN(tick_time_msc_server) AS min_tick_msc,
            MAX(tick_time_msc_server) AS max_tick_msc,
            AVG(ask - bid) AS average_spread,
            MAX(ask - bid) AS maximum_spread,
            SUM(last_quote_lag_ms) AS total_quote_lag_ms
        FROM ticks
    """
    quality_sql = """
        SELECT
            boundary_status,
            clock_quality,
            COUNT(*) AS row_count,
            AVG(ask - bid) AS average_spread,
            MAX(last_quote_lag_ms) AS maximum_quote_lag_ms
        FROM ticks
        GROUP BY boundary_status, clock_quality
        ORDER BY boundary_status, clock_quality
    """
    time_sql = """
        SELECT
            COUNT(*) AS row_count,
            AVG(ask - bid) AS average_spread,
            MAX(ask - bid) AS maximum_spread,
            AVG(last_quote_lag_ms) AS average_quote_lag_ms
        FROM ticks
        WHERE tick_time_msc_server >= ? AND tick_time_msc_server < ?
    """
    point_sql = (
        f"SELECT {COLUMN_SQL} FROM ticks "
        "WHERE run_id=? AND symbol=? AND tick_sequence=?"
    )

    definitions: dict[str, tuple[str, list[Any], list[str]]] = {
        "full_summary": (
            full_summary_sql,
            [],
            ["int", "int", "int", "int", "int", "float", "float", "int"],
        ),
        "quality_aggregate": (
            quality_sql,
            [],
            ["text", "text", "int", "float", "int"],
        ),
    }
    for index, (start, end) in enumerate(reference.window_bounds):
        definitions[f"time_window_{index}"] = (
            time_sql,
            [start, end],
            ["int", "float", "float", "float"],
        )
    for sequence in POINT_SEQUENCES:
        definitions[f"point_lookup_{sequence}"] = (
            point_sql,
            [EXPECTED_RUN_ID, EXPECTED_SYMBOL, sequence],
            ROW_KINDS,
        )
    return definitions


def query_plan(connection, engine: str, sql: str, params: Sequence[Any]) -> str:
    prefix = "EXPLAIN QUERY PLAN " if engine == "sqlite_executemany" else "EXPLAIN "
    rows = connection.execute(prefix + sql, list(params)).fetchall()
    return "\n".join(" | ".join(str(value) for value in row) for row in rows)


def run_query_suite(
    engine: str,
    database_path: Path,
    reference: FixtureReference,
    *,
    print_plan: bool,
) -> tuple[dict[str, list[tuple[Any, ...]]], dict[str, list[float]]]:
    connection = open_read_connection(engine, database_path)
    definitions = query_definitions(reference)
    results: dict[str, list[tuple[Any, ...]]] = {}
    timings: dict[str, list[float]] = {}
    try:
        for name, (sql, params, kinds) in definitions.items():
            if print_plan and name.startswith("point_lookup_"):
                plan = query_plan(connection, engine, sql, params)
                print(f"QUERY PLAN engine={engine} query={name}:\n{plan[:2500]}")

            elapsed_samples: list[float] = []
            stable_rows: list[tuple[Any, ...]] | None = None
            for iteration in range(QUERY_REPEATS):
                started = time.perf_counter()
                rows = connection.execute(sql, params).fetchall()
                elapsed_samples.append(time.perf_counter() - started)
                if stable_rows is None:
                    stable_rows = rows
                else:
                    if len(stable_rows) != len(rows):
                        raise BenchmarkError(
                            f"{engine} {name}: result row count changed between repetitions"
                        )
                    for row_index, (previous, current) in enumerate(zip(stable_rows, rows)):
                        try:
                            assert_comparable(
                                previous,
                                current,
                                kinds,
                                f"{engine} {name} repeat={iteration + 1} row={row_index}",
                            )
                        except BenchmarkError as exc:
                            raise BenchmarkError(f"Non-deterministic query result: {exc}") from exc
            results[name] = stable_rows or []
            timings[name] = elapsed_samples
    finally:
        connection.close()

    assert_query_reference(engine, results, reference)
    return results, timings


def assert_query_reference(
    engine: str,
    results: dict[str, list[tuple[Any, ...]]],
    reference: FixtureReference,
) -> None:
    summary = results["full_summary"]
    if len(summary) != 1:
        raise BenchmarkError(f"{engine} full_summary: expected one result row, got {len(summary)}")
    expected_summary = (
        reference.row_count,
        reference.min_sequence,
        reference.max_sequence,
        reference.min_time_msc,
        reference.max_time_msc,
        reference.average_spread,
        reference.maximum_spread,
        reference.total_quote_lag_ms,
    )
    assert_comparable(
        expected_summary,
        summary[0],
        ["int", "int", "int", "int", "int", "float", "float", "int"],
        f"{engine} independent Python full-summary reference",
    )

    quality_expected = []
    for key in sorted(reference.category_counts):
        quality_expected.append(
            (
                key[0],
                key[1],
                reference.category_counts[key],
                reference.category_average_spread[key],
                reference.category_max_quote_lag_ms[key],
            )
        )
    quality_actual = results["quality_aggregate"]
    if len(quality_expected) != len(quality_actual):
        raise BenchmarkError(
            f"{engine} quality aggregate row count mismatch: "
            f"expected={len(quality_expected)} actual={len(quality_actual)}"
        )
    quality_kinds = ["text", "text", "int", "float", "int"]
    for index, (expected, actual) in enumerate(zip(quality_expected, quality_actual)):
        assert_comparable(
            expected,
            actual,
            quality_kinds,
            f"{engine} independent Python quality reference row={index}",
        )

    for index in range(4):
        name = f"time_window_{index}"
        rows = results[name]
        if len(rows) != 1:
            raise BenchmarkError(f"{engine} {name}: expected one row, got {len(rows)}")
        expected = (
            reference.window_counts[index],
            reference.window_average_spread[index],
            reference.window_maximum_spread[index],
            reference.window_average_quote_lag_ms[index],
        )
        assert_comparable(
            expected,
            rows[0],
            ["int", "float", "float", "float"],
            f"{engine} independent Python window reference {index}",
        )

    for sequence in POINT_SEQUENCES:
        name = f"point_lookup_{sequence}"
        rows = results[name]
        if len(rows) != 1:
            raise BenchmarkError(f"{engine} {name}: expected exactly one row, got {len(rows)}")
        expected = reference.sampled_rows.get(sequence)
        if expected is None:
            raise BenchmarkError(f"Python source reference missing sampled tick {sequence}")
        assert_comparable(
            expected,
            rows[0],
            ROW_KINDS,
            f"{engine} independent Python source-row reference sequence={sequence}",
        )


def compare_query_results(
    base_engine: str,
    base_results: dict[str, list[tuple[Any, ...]]],
    other_engine: str,
    other_results: dict[str, list[tuple[Any, ...]]],
    reference: FixtureReference,
) -> None:
    definitions = query_definitions(reference)
    for name, (_, _, kinds) in definitions.items():
        left_rows = base_results[name]
        right_rows = other_results[name]
        if len(left_rows) != len(right_rows):
            raise BenchmarkError(
                f"Query mismatch {name}: {base_engine} rows={len(left_rows)} "
                f"{other_engine} rows={len(right_rows)}"
            )
        for row_index, (left, right) in enumerate(zip(left_rows, right_rows)):
            assert_comparable(
                left,
                right,
                kinds,
                f"query={name} row={row_index} {base_engine} vs {other_engine}",
            )


def median_ms(samples_seconds: Sequence[float]) -> float:
    return statistics.median(samples_seconds) * 1000.0


def bytes_human(size: int) -> str:
    return f"{size / (1024 * 1024):.2f} MiB"


def verify_sources_unchanged(reference: FixtureReference) -> None:
    for source_file in reference.files:
        actual = sha256_file(source_file.path)
        if actual != source_file.sha256:
            raise BenchmarkError(
                f"Source changed during benchmark: {source_file.relative_path}; "
                f"before={source_file.sha256} after={actual}"
            )


def mount_type_for(path: Path) -> str | None:
    """Return the filesystem type of the longest matching /proc/mounts entry."""
    target = str(path.resolve())
    best_mount = ""
    best_type: str | None = None
    try:
        lines = Path("/proc/mounts").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        mountpoint = parts[1].replace("\\040", " ")
        if target == mountpoint or target.startswith(mountpoint.rstrip("/") + "/"):
            if len(mountpoint) > len(best_mount):
                best_mount = mountpoint
                best_type = parts[2]
    return best_type


def print_fixture_summary(reference: FixtureReference, run_dir: Path) -> None:
    print("========== PINNED SOURCE FIXTURE ==========")
    print(f"run_id={EXPECTED_RUN_ID}")
    print(f"symbol={EXPECTED_SYMBOL}")
    print(f"source_run_dir={run_dir}")
    print(f"physical_rows={EXPECTED_SOURCE_ROW_COUNT:,}")
    print(f"eligible_rows={reference.row_count:,}")
    print(
        f"eligible_sequence={reference.min_sequence}..{reference.max_sequence}; "
        f"excluded_sequence={EXPECTED_MAX_SEQUENCE} (batch 50850 crosses hourly boundary)"
    )
    print(f"timestamp_msc={reference.min_time_msc}..{reference.max_time_msc}")
    print(f"average_spread_reference={reference.average_spread:.15g}")
    print(f"maximum_spread_reference={reference.maximum_spread:.15g}")
    print(f"quote_lag_sum_reference={reference.total_quote_lag_ms}")
    print("source files and SHA-256:")
    for source_file in reference.files:
        print(
            f"  {source_file.relative_path}: rows={source_file.rows:,} "
            f"bytes={source_file.bytes:,} sha256={source_file.sha256}"
        )


def run_benchmark(run_dir: Path, repetitions: int = 3) -> None:
    if repetitions != 3:
        raise BenchmarkError(
            "Acceptance mode requires exactly three repetitions. "
            "Use --self-test for a quick code-path check."
        )
    home = Path.home()
    filesystem = mount_type_for(home)
    if filesystem != "ext4":
        raise BenchmarkError(
            f"Home filesystem must be the previously verified ext4 filesystem; got {filesystem!r}"
        )
    disk = shutil.disk_usage(home)
    if disk.free < 3 * 1024**3:
        raise BenchmarkError(
            f"Need at least 3 GiB free on the home filesystem; available={bytes_human(disk.free)}"
        )

    reference = audit_fixture(run_dir)
    print_fixture_summary(reference, run_dir)
    print()
    print("========== BENCHMARK CONFIGURATION ==========")
    print(f"tool_version={TOOL_VERSION}")
    print(f"python={sys.version.split()[0]}")
    print(f"duckdb={duckdb.__version__}")
    print(f"sqlite={sqlite3.sqlite_version}")
    print(f"filesystem={filesystem}")
    print(f"free_disk_before={bytes_human(disk.free)}")
    print(f"duckdb_threads={DUCKDB_THREADS}")
    print(f"duckdb_memory_limit={DUCKDB_MEMORY_LIMIT}")
    print(f"chunk_rows={CHUNK_ROWS}")
    print(f"sqlite_profile=journal_mode=WAL,synchronous=FULL,wal_autocheckpoint=0")
    print(f"repetitions={repetitions},query_repeats={QUERY_REPEATS}")
    print(
        f"float_tolerance=rel:{FLOAT_REL_TOL},abs:{FLOAT_ABS_TOL}; "
        "integers/keys/text/booleans/provenance exact"
    )
    print("order_rotation=sqlite/appender/native; appender/native/sqlite; native/sqlite/appender")
    print()

    load_order = (
        ("sqlite_executemany", "duckdb_appender", "duckdb_native_csv"),
        ("duckdb_appender", "duckdb_native_csv", "sqlite_executemany"),
        ("duckdb_native_csv", "sqlite_executemany", "duckdb_appender"),
    )
    load_functions = {
        "sqlite_executemany": run_sqlite_load,
        "duckdb_appender": run_duckdb_appender_load,
        "duckdb_native_csv": run_duckdb_native_load,
    }
    all_metrics: list[EngineMetrics] = []
    all_query_times: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )

    with tempfile.TemporaryDirectory(
        prefix="jolla-xauusd-storage-benchmark-",
        dir=home,
    ) as temporary_root:
        root = Path(temporary_root)

        for repeat_index in range(repetitions):
            repeat = repeat_index + 1
            repeat_root = root / f"repeat-{repeat}"
            repeat_root.mkdir()
            print(f"========== REPEAT {repeat}/{repetitions} ==========")
            metrics_by_engine: dict[str, EngineMetrics] = {}
            database_by_engine: dict[str, Path] = {}

            for ordinal, engine in enumerate(load_order[repeat_index], start=1):
                database_path = repeat_root / f"{engine}.db"
                temp_path = repeat_root / f"{engine}-spill"
                temp_path.mkdir()
                print(f"LOAD_START repeat={repeat} order={ordinal} engine={engine}")
                metric = load_functions[engine](
                    database_path,
                    *( [reference, repeat] if engine == "sqlite_executemany"
                       else [temp_path, reference, repeat] )
                )
                metrics_by_engine[engine] = metric
                database_by_engine[engine] = database_path
                all_metrics.append(metric)
                total_seconds = (
                    metric.load_commit_seconds
                    + metric.index_seconds
                    + metric.checkpoint_seconds
                )
                print(
                    f"LOAD_RESULT repeat={repeat} engine={engine} "
                    f"load_commit={metric.load_commit_seconds:.6f}s "
                    f"unique_index={metric.index_seconds:.6f}s "
                    f"checkpoint={metric.checkpoint_seconds:.6f}s "
                    f"total={total_seconds:.6f}s "
                    f"pre_checkpoint={bytes_human(metric.bytes_before_checkpoint)} "
                    f"final_db={bytes_human(metric.bytes_after_checkpoint)}"
                )

            sqlite_path = database_by_engine["sqlite_executemany"]
            for duck_engine in ("duckdb_appender", "duckdb_native_csv"):
                compare_full_tables(
                    sqlite_path,
                    database_by_engine[duck_engine],
                    duck_engine,
                    repeat,
                )

            query_results: dict[str, dict[str, list[tuple[Any, ...]]]] = {}
            for engine in ("sqlite_executemany", "duckdb_appender", "duckdb_native_csv"):
                results, timings = run_query_suite(
                    engine,
                    database_by_engine[engine],
                    reference,
                    print_plan=(repeat == 1),
                )
                query_results[engine] = results
                for query_name, samples in timings.items():
                    all_query_times[engine][query_name].extend(samples)
                print(
                    f"QUERY_REFERENCE repeat={repeat} engine={engine}: "
                    "Python source-derived aggregates and five source point-lookups PASS"
                )

            compare_query_results(
                "sqlite_executemany",
                query_results["sqlite_executemany"],
                "duckdb_appender",
                query_results["duckdb_appender"],
                reference,
            )
            compare_query_results(
                "sqlite_executemany",
                query_results["sqlite_executemany"],
                "duckdb_native_csv",
                query_results["duckdb_native_csv"],
                reference,
            )
            print(
                f"QUERY_EQUIVALENCE repeat={repeat}: "
                "all three stores match exact keys/fields and float tolerances PASS"
            )
            print()

            # Remove this repeat before creating the next one. All results and
            # measurements needed for the final report are already in memory.
            for engine in ("sqlite_executemany", "duckdb_appender", "duckdb_native_csv"):
                database_by_engine[engine] = Path("/nonexistent")
            shutil.rmtree(repeat_root)

        verify_sources_unchanged(reference)

    print("========== THREE-REPEAT INGESTION SUMMARY ==========")
    for engine in ("sqlite_executemany", "duckdb_appender", "duckdb_native_csv"):
        entries = [item for item in all_metrics if item.engine == engine]
        load = [item.load_commit_seconds for item in entries]
        index = [item.index_seconds for item in entries]
        checkpoint = [item.checkpoint_seconds for item in entries]
        total = [
            item.load_commit_seconds + item.index_seconds + item.checkpoint_seconds
            for item in entries
        ]
        final_sizes = [item.bytes_after_checkpoint for item in entries]
        print(
            f"{engine}: "
            f"load_commit_median={statistics.median(load):.6f}s "
            f"index_median={statistics.median(index):.6f}s "
            f"checkpoint_median={statistics.median(checkpoint):.6f}s "
            f"durable_total_median={statistics.median(total):.6f}s "
            f"durable_total_range={min(total):.6f}..{max(total):.6f}s "
            f"final_db_median={bytes_human(int(statistics.median(final_sizes)))}"
        )

    print()
    print("========== WARM QUERY MEDIANS ==========")
    for engine in ("sqlite_executemany", "duckdb_appender", "duckdb_native_csv"):
        print(engine + ":")
        for query_name in sorted(all_query_times[engine]):
            samples = all_query_times[engine][query_name]
            print(
                f"  {query_name}: median={median_ms(samples):.4f}ms "
                f"range={min(samples) * 1000:.4f}..{max(samples) * 1000:.4f}ms "
                f"n={len(samples)}"
            )

    print()
    print("========== FINAL VALIDATION ==========")
    verify_sources_unchanged(reference)
    print("Source hashes before/after all benchmark runs: PASS")
    print("Full ordered row/provenance equivalence, all repeats: PASS")
    print("Independent Python aggregates and point lookups, all repeats: PASS")
    print("SQLite WAL/FULL commits and checkpoints: PASS")
    print("Temporary databases removed: PASS")
    print("Production research.duckdb created: NO")
    print("Active MT5 collector modified: NO")
    print("Storage engine performance acceptance: NOT DECIDED")
    print("BENCHMARK_EXECUTION=SUCCESS")
    print(
        "Interpretation limit: native CSV includes DuckDB parsing; it is an "
        "end-to-end ingestion path, not a pure engine-speed comparison."
    )


def self_test() -> None:
    """Small, disposable integration test for comparator and DuckDB 2.0 CSV/Appender paths."""
    passed = 0

    def check(condition: bool, message: str) -> None:
        nonlocal passed
        if not condition:
            raise BenchmarkError(f"SELF-TEST FAILED: {message}")
        passed += 1

    check(compare_value("float", 1.0, 1.0 + 1e-12)[0], "small float noise should pass")
    check(not compare_value("float", 1.0, 1.01)[0], "material float difference should fail")
    check(compare_value("int", 7, 7)[0], "equal integers should pass")
    check(not compare_value("int", 7, 7.0)[0], "integer/float type mismatch should fail")
    check(compare_value("bool", 0, False)[0], "SQLite 0 and DuckDB FALSE should compare")
    check(compare_value("bool", 1, True)[0], "SQLite 1 and DuckDB TRUE should compare")
    check(not compare_value("bool", 1, False)[0], "different boolean values should fail")
    check(compare_value("text", "XAUUSD", "XAUUSD")[0], "exact text should pass")
    check(not compare_value("text", "XAUUSD", "XAUUSD247")[0], "different keys should fail")
    check(compare_value("int", None, None)[0], "paired NULL should pass")
    check(not compare_value("int", None, 0)[0], "NULL/zero mismatch should fail")

    sample = {
        "symbol": "XAUUSD",
        "run_id": "self-test-run",
        "batch_sequence": "1",
        "tick_sequence": "1",
        "tick_time_server": "2026.11.16 12:00:00",
        "tick_time_msc_server": "1794820000000",
        "receive_server_time_calculated": "2026.11.16 12:00:01",
        "last_quote_server_time": "2026.11.16 12:00:00",
        "receive_gmt_time": "2026.11.16 10:00:01",
        "receive_local_time": "2026.11.16 13:00:01",
        "calculated_server_minus_gmt_seconds": "7200",
        "last_quote_lag_ms": "1000",
        "clock_quality": "fresh_quote_crosscheck",
        "tick_age_calculated_server_ms": "1000",
        "flags": "1030",
        "bid": "3855.30",
        "ask": "3855.66",
        "last": "0.00",
        "volume": "0",
        "volume_real": "0.00000000",
        "boundary_status": "VERIFIED",
        "copy_error": "0",
        "batch_returned_count": "1",
        "batch_fresh_count": "1",
        "batch_capped": "false",
    }

    with tempfile.TemporaryDirectory(prefix="jolla-xauusd-benchmark-selftest-") as tmp:
        root = Path(tmp)
        source_path = root / "ticks_self_test.csv"
        # Collector files may be UTF-8 with or without a BOM. Exercise
        # DuckDB's native CSV reader against the BOM form explicitly.
        with source_path.open("w", encoding="utf-8-sig", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=RAW_FIELDS)
            writer.writeheader()
            writer.writerow(sample)
            sample2 = dict(sample)
            sample2["tick_sequence"] = "2"
            sample2["tick_time_msc_server"] = "1794820000001"
            sample2["tick_time_server"] = "2026.11.16 12:00:01"
            writer.writerow(sample2)

        file_hash = sha256_file(source_path)
        source_file = SourceFile(
            path=source_path,
            relative_path=source_path.name,
            sha256=file_hash,
            bytes=source_path.stat().st_size,
            rows=2,
            first_sequence=1,
            last_sequence=2,
        )
        database = root / "native-self-test.duckdb"
        (root / "spill").mkdir(exist_ok=True)
        connection = create_duckdb_connection(database, root / "spill")
        create_duckdb_table(connection)
        connection.execute("BEGIN TRANSACTION")
        native_csv_insert_one(connection, source_file, maximum_sequence=2)
        connection.execute("COMMIT")
        native_rows = connection.execute(
            f"SELECT {COLUMN_SQL} FROM ticks ORDER BY tick_sequence"
        ).fetchall()
        check(len(native_rows) == 2, "DuckDB 2.0 explicit-schema read_csv inserted two rows")
        check(native_rows[0][ALL_FIELDS.index("source_row_number")] == 2, "native CSV row number=2")
        check(native_rows[1][ALL_FIELDS.index("source_row_number")] == 3, "native CSV row number=3")
        connection.execute(
            f"CREATE UNIQUE INDEX {INDEX_NAME} ON ticks(run_id, symbol, tick_sequence)"
        )
        check(
            connection.execute("SELECT COUNT(*) FROM ticks").fetchone()[0] == 2,
            "native CSV table query",
        )

        # Appender smoke uses a separate table with exactly the same typed schema.
        connection.execute("CREATE TABLE appender_test AS SELECT * FROM ticks WHERE false")
        with connection.appender("appender_test") as appender:
            appender.append_rows(native_rows)
            appender.flush()
        appender_count = connection.execute(
            "SELECT COUNT(*) FROM appender_test"
        ).fetchone()[0]
        check(appender_count == 2, "DuckDB Appender inserted and flushed two rows")
        connection.close()

    print("SELF_TEST_RESULTS:")
    print(f"  comparator and type/null diagnostics: {11} checks passed")
    print("  DuckDB 2.0 explicit-schema native CSV ingestion: PASS")
    print("  deterministic source row lineage: PASS")
    print("  compound unique index creation: PASS")
    print("  DuckDB Appender flush: PASS")
    print(f"SELF_TEST_CHECKS={passed}")
    print("BENCHMARK_SELF_TEST=SUCCESS")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Three-path SQLite/DuckDB benchmark for the pinned HFM LIVE XAUUSD tick fixture."
    )
    parser.add_argument(
        "--run-dir",
        type=Path,
        help="Exact HFM LIVE/HFMarketsKE-Live2/run_id directory containing the eight pinned hourly CSV chunks.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run small disposable comparator, DuckDB native CSV, Appender and index tests.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            self_test()
            return 0
        if args.run_dir is None:
            parser.error("--run-dir is required unless --self-test is used")
        run_benchmark(args.run_dir.expanduser().resolve(), repetitions=3)
        return 0
    except BenchmarkError as exc:
        print(f"BENCHMARK_ABORTED: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(
            f"BENCHMARK_ABORTED: unexpected {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
