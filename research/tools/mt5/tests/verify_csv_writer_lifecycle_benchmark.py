#!/usr/bin/env python3
"""Verify the disposable FILE_COMMON CSV writer lifecycle benchmark outputs."""

from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path
from typing import NoReturn

TEST_ROOT = "jolla_csv_writer_lifecycle_benchmark_20261117"
ROW_COUNTS = (1, 3, 8, 10, 100, 4624)
TRIALS = (1, 2, 3)
BATCH_REPEATS = 5
POLL_APPENDS = 500
WRITERS = ("binary", "legacy")

TICK_HEADER = [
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

POLL_HEADER = [
    "run_id", "poll_sequence", "symbol", "batch_sequence",
    "requested_from_msc", "requested_count", "cursor_initialized_before",
    "cursor_msc_before", "cursor_occurrences_before",
    "call_started_server_time_calculated", "call_finished_server_time_calculated",
    "call_started_gmt_time", "call_finished_gmt_time",
    "started_monotonic_us", "finished_monotonic_us", "duration_us",
    "returned_count", "copy_error", "api_status", "boundary_status",
    "batch_capped", "cursor_msc_after", "cursor_occurrences_after",
    "rows_persisted", "outcome",
]


def fail(message: str) -> NoReturn:
    raise SystemExit(f"CSV_LIFECYCLE_VERIFY=FAIL {message}")


def read_csv(path: Path, expected_header: list[str]) -> tuple[bytes, list[list[str]]]:
    if path.is_symlink() or not path.is_file():
        fail(f"not_a_regular_file path={path.name}")

    raw = path.read_bytes()
    if not raw.endswith(b"\r\n"):
        fail(f"missing_crlf_terminator path={path.name}")
    if raw.startswith(b"\xef\xbb\xbf"):
        fail(f"unexpected_utf8_bom path={path.name}")
    if b"\x00" in raw:
        fail(f"nul_byte path={path.name}")

    try:
        decoded = raw.decode("utf-8", errors="strict")
        records = list(csv.reader(io.StringIO(decoded, newline="")))
    except (UnicodeDecodeError, csv.Error) as exc:
        fail(f"csv_decode path={path.name} error={exc}")

    if not records or records[0] != expected_header:
        fail(f"header_mismatch path={path.name}")
    for number, record in enumerate(records, start=1):
        if len(record) != len(expected_header):
            fail(
                f"width_mismatch path={path.name} logical_record={number} "
                f"expected={len(expected_header)} actual={len(record)}"
            )
    return raw, records


def expected_tick_names() -> set[str]:
    names: set[str] = set()
    for writer in WRITERS:
        for rows in ROW_COUNTS:
            for trial in TRIALS:
                names.add(f"ticks_{writer}_rows_{rows}_trial_{trial}.csv")
    return names


def expected_other_names() -> set[str]:
    names: set[str] = set()
    for writer in WRITERS:
        for trial in TRIALS:
            names.add(f"poll_{writer}_trial_{trial}.csv")
            names.add(f"first_{writer}_trial_{trial}.csv")
    return names


def expected_tick_row(index: int, rows_per_batch: int) -> list[str]:
    batch_sequence = (index - 1) // rows_per_batch + 1
    tick_second = (index - 1) // 1000
    tick_millisecond = (index - 1) % 1000
    receive_second = tick_second + 1
    base_tick_msc = 1_794_906_000_000
    return [
        "XAUUSD",
        "CSV_LIFECYCLE_TEST",
        str(batch_sequence),
        str(index),
        f"2026.11.17 12:00:{tick_second:02d}",
        str(base_tick_msc + index - 1),
        f"2026.11.17 12:00:{receive_second:02d}",
        f"2026.11.17 12:00:{receive_second:02d}",
        f"2026.11.17 09:00:{receive_second:02d}",
        f"2026.11.17 12:00:{receive_second:02d}",
        "10800",
        "0",
        "calculated_only",
        str(1000 - tick_millisecond),
        "1030",
        "3856.17",
        "3856.58",
        "0.00",
        "0",
        "0.00000000",
        "VERIFIED",
        "0",
        str(rows_per_batch),
        str(rows_per_batch),
        "false",
    ]


def expected_poll_row(index: int) -> list[str]:
    base_tick_msc = 1_794_906_000_000
    cursor = base_tick_msc + index
    monotonic = 1_000_000 + index * 10
    return [
        "CSV_LIFECYCLE_TEST",
        str(index),
        "XAUUSD",
        str(index),
        str(cursor),
        "20000",
        "true",
        str(cursor),
        "1",
        "2026.11.17 12:00:05",
        "2026.11.17 12:00:05",
        "2026.11.17 09:00:05",
        "2026.11.17 09:00:05",
        str(monotonic),
        str(monotonic + 5),
        "5",
        "1",
        "0",
        "OK",
        "VERIFIED",
        "false",
        str(cursor + 1),
        "1",
        "1",
        "OK",
    ]


def expected_first_file_row() -> list[str]:
    return expected_tick_row(1, 1)


def validate_tick_file(path: Path, rows_per_batch: int) -> tuple[bytes, int]:
    raw, records = read_csv(path, TICK_HEADER)
    expected_data_rows = BATCH_REPEATS * rows_per_batch
    if len(records) != expected_data_rows + 1:
        fail(
            f"tick_record_count path={path.name} "
            f"expected={expected_data_rows + 1} actual={len(records)}"
        )

    for index, row in enumerate(records[1:], start=1):
        if row != expected_tick_row(index, rows_per_batch):
            fail(f"tick_value_mismatch path={path.name} row={index}")
    return raw, len(records)


def validate_poll_file(path: Path) -> tuple[bytes, int]:
    raw, records = read_csv(path, POLL_HEADER)
    if len(records) != POLL_APPENDS + 1:
        fail(f"poll_record_count path={path.name} expected={POLL_APPENDS + 1} actual={len(records)}")

    for index, row in enumerate(records[1:], start=1):
        if row != expected_poll_row(index):
            fail(f"poll_value_mismatch path={path.name} row={index}")
    return raw, len(records)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "common_files_root",
        type=Path,
        help="Host path to MetaTrader's shared Common/Files directory",
    )
    parser.add_argument(
        "--keep",
        action="store_true",
        help="Keep the 48 verified test files instead of deleting only those files",
    )
    args = parser.parse_args()

    common_root = args.common_files_root.expanduser().resolve(strict=True)
    if not common_root.is_dir():
        fail(f"common_files_root_not_directory path={common_root}")

    test_dir = common_root / TEST_ROOT
    if test_dir.is_symlink() or not test_dir.is_dir():
        fail(f"test_directory_missing_or_symlink path={test_dir}")

    expected_names = expected_tick_names() | expected_other_names()
    actual_names = {entry.name for entry in test_dir.iterdir()}
    if actual_names != expected_names:
        missing = sorted(expected_names - actual_names)
        unexpected = sorted(actual_names - expected_names)
        fail(f"inventory_mismatch missing={missing} unexpected={unexpected}")

    for entry in test_dir.iterdir():
        if entry.is_symlink() or not entry.is_file():
            fail(f"unexpected_non_regular_entry path={entry.name}")

    print(f"CSV_LIFECYCLE_INVENTORY=PASS files={len(expected_names)}")

    parity_pairs = 0
    logical_records = 0
    total_bytes = 0

    for rows in ROW_COUNTS:
        for trial in TRIALS:
            binary_name = f"ticks_binary_rows_{rows}_trial_{trial}.csv"
            legacy_name = f"ticks_legacy_rows_{rows}_trial_{trial}.csv"
            binary_raw, count = validate_tick_file(test_dir / binary_name, rows)
            legacy_raw, _ = validate_tick_file(test_dir / legacy_name, rows)
            if binary_raw != legacy_raw:
                fail(f"tick_byte_parity_mismatch rows={rows} trial={trial}")
            parity_pairs += 1
            logical_records += count * 2
            total_bytes += len(binary_raw) + len(legacy_raw)

    for trial in TRIALS:
        binary_name = f"poll_binary_trial_{trial}.csv"
        legacy_name = f"poll_legacy_trial_{trial}.csv"
        binary_raw, count = validate_poll_file(test_dir / binary_name)
        legacy_raw, _ = validate_poll_file(test_dir / legacy_name)
        if binary_raw != legacy_raw:
            fail(f"poll_byte_parity_mismatch trial={trial}")
        parity_pairs += 1
        logical_records += count * 2
        total_bytes += len(binary_raw) + len(legacy_raw)

    for trial in TRIALS:
        binary_name = f"first_binary_trial_{trial}.csv"
        legacy_name = f"first_legacy_trial_{trial}.csv"
        binary_raw, binary_records = read_csv(test_dir / binary_name, TICK_HEADER)
        legacy_raw, legacy_records = read_csv(test_dir / legacy_name, TICK_HEADER)
        if len(binary_records) != 2 or len(legacy_records) != 2:
            fail(f"first_file_record_count trial={trial}")
        if binary_raw != legacy_raw:
            fail(f"first_file_byte_parity_mismatch trial={trial}")
        row = binary_records[1]
        if row != expected_first_file_row():
            fail(f"first_file_value_mismatch trial={trial}")
        parity_pairs += 1
        logical_records += len(binary_records) + len(legacy_records)
        total_bytes += len(binary_raw) + len(legacy_raw)

    if parity_pairs != 24:
        fail(f"parity_pair_count expected=24 actual={parity_pairs}")

    print(f"CSV_LIFECYCLE_PARITY=PASS byte_identical_pairs={parity_pairs}")
    print(
        "CSV_LIFECYCLE_VERIFY=PASS "
        f"tick_batch_files=36 poll_append_files=6 first_file_files=6 "
        f"logical_records={logical_records} bytes={total_bytes}"
    )

    if args.keep:
        print(f"CSV_LIFECYCLE_CLEANUP=SKIPPED kept_files={len(expected_names)} path={test_dir}")
        return 0

    for name in sorted(expected_names):
        (test_dir / name).unlink()
    test_dir.rmdir()
    print("CSV_LIFECYCLE_CLEANUP=PASS removed_files=48 removed_empty_directory=true")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OSError as exc:
        fail(f"filesystem_error error={exc}")
