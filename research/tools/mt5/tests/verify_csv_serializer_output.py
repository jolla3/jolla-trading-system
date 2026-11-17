#!/usr/bin/env python3
"""Verify CSV bytes emitted by CsvSerializerAcceptance.mq5. Read-only."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


FIXTURE_EXPECTED = [
    ["case_id", "field_a", "field_b", "field_c", "field_d"],
    ["plain", "XAUUSD", "LIVE", "ok", "000123"],
    ["comma", "bid,ask", "left,right", "", "2,3"],
    ["quote", 'say "hello"', '"quoted"', "", "end"],
    ["cr", "carriage\rreturn", "", "", ""],
    ["lf", "line\nbreak", "", "", ""],
    ["crlf", "line\r\nbreak", "", "", ""],
    ["unicode", "Kiswahili: café — bei", "Zażółć gęślą jaźń", "", ""],
    ["numeric-strings", "000123", "001.2300", "false", "-0.000"],
    ["mixed", 'comma, quote " and LF\nplus CR\rend', "plain", "", "trailing,comma,"],
]

BENCHMARK_HEADER = [
    "symbol", "run_id", "batch_sequence", "tick_sequence",
    "tick_time_server", "tick_time_msc_server",
    "receive_server_time_calculated", "last_quote_server_time",
    "receive_gmt_time", "receive_local_time",
    "calculated_server_minus_gmt_seconds", "last_quote_lag_ms",
    "clock_quality", "tick_age_calculated_server_ms", "flags",
    "bid", "ask", "last", "volume", "volume_real",
    "boundary_status", "copy_error", "batch_returned_count",
    "batch_fresh_count", "batch_capped",
]
BENCHMARK_ROWS = 20_000


def read_csv(path: Path) -> tuple[list[str], list[list[str]], bytes]:
    raw = path.read_bytes()
    raw.decode("utf-8-sig", errors="strict")
    if b"\x00" in raw:
        raise ValueError(f"{path}: unexpected NUL byte")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream, strict=True))
    if not raw.endswith(b"\r\n"):
        raise ValueError(f"{path}: file does not end with CRLF")
    if not rows:
        raise ValueError(f"{path}: no CSV records")
    return rows[0], rows[1:], raw


def verify_fixtures(path: Path) -> int:
    header, rows, raw = read_csv(path)
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("binary serializer unexpectedly emitted a UTF-8 BOM")
    if header != FIXTURE_EXPECTED[0]:
        raise ValueError(f"fixture header mismatch: {header!r}")
    expected_rows = FIXTURE_EXPECTED[1:]
    if rows != expected_rows:
        for index, (actual, expected) in enumerate(zip(rows, expected_rows), start=2):
            if actual != expected:
                raise ValueError(
                    f"fixture record {index} mismatch: actual={actual!r} expected={expected!r}"
                )
        raise ValueError(
            f"fixture row count mismatch: actual={len(rows)} expected={len(expected_rows)}"
        )
    if any(len(row) != 5 for row in rows):
        raise ValueError("fixture contains a row whose field count is not 5")
    return len(rows) + 1


def expected_benchmark_row(index: int) -> list[str]:
    return [
        "XAUUSD", "CSV_TEST_RUN", "1", str(index),
        "2026.11.17 12:00:00", str(1794920000000 + index - 1),
        "2026.11.17 12:00:01", "2026.11.17 12:00:01",
        "2026.11.17 10:00:01", "2026.11.17 13:00:01",
        "7200", "100", "calculated_only", "1000", "1030",
        "3856.17", "3856.58", "0.00", "0", "0.00000000",
        "VERIFIED", "0", str(BENCHMARK_ROWS), str(BENCHMARK_ROWS), "false",
    ]


def verify_benchmark(path: Path, require_no_bom: bool) -> tuple[int, list[list[str]]]:
    header, rows, raw = read_csv(path)
    if require_no_bom and raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{path}: binary output unexpectedly emitted a UTF-8 BOM")
    if header != BENCHMARK_HEADER:
        raise ValueError(f"{path}: benchmark header mismatch")
    if len(rows) != BENCHMARK_ROWS:
        raise ValueError(
            f"{path}: benchmark row count mismatch: actual={len(rows)} expected={BENCHMARK_ROWS}"
        )

    for index, row in enumerate(rows, start=1):
        if len(row) != len(BENCHMARK_HEADER):
            raise ValueError(f"{path}: record {index + 1} has {len(row)} fields")
        expected = expected_benchmark_row(index)
        if row != expected:
            raise ValueError(
                f"{path}: record {index + 1} mismatch: actual={row!r} expected={expected!r}"
            )
    return len(rows) + 1, rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("binary_benchmark", type=Path)
    parser.add_argument("legacy_benchmark", type=Path)
    args = parser.parse_args()

    try:
        fixture_count = verify_fixtures(args.fixtures)
        binary_count, binary_rows = verify_benchmark(args.binary_benchmark, True)
        legacy_count, legacy_rows = verify_benchmark(args.legacy_benchmark, False)
        if binary_rows != legacy_rows:
            raise ValueError("binary and legacy benchmark rows differ")
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        print(f"CSV_SERIALIZER_VERIFY=FAIL reason={exc}", file=sys.stderr)
        return 1

    print(f"CSV_SERIALIZER_FIXTURES=PASS records={fixture_count} columns=5")
    print(f"CSV_BINARY_BENCHMARK=PASS records={binary_count} columns=25")
    print(f"CSV_LEGACY_BASELINE=PASS records={legacy_count} columns=25")
    print("CSV_SERIALIZER_ROUNDTRIP=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
