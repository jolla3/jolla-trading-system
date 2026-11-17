#!/usr/bin/env python3
"""Verify typed FileWrite/string-array parity and append edge cases in Common Files."""

from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path
from typing import NoReturn

TEST_ROOT = "jolla_csv_typed_schema_parity_20261117"
BIG_POSITIVE = "9007199254740991"
BIG_NEGATIVE = "-9007199254740123"

HEADERS: dict[str, list[str]] = {
    "events": [
        "capture_server_time_calculated", "last_quote_server_time",
        "capture_gmt_time", "capture_local_time",
        "calculated_server_minus_gmt_seconds", "last_quote_lag_ms",
        "clock_quality", "poll_sequence", "code", "symbol", "detail",
        "run_id", "batch_sequence", "interval_start_msc", "interval_end_msc",
    ],
    "metrics": [
        "run_id", "poll_sequence", "symbol", "batch_sequence",
        "requested_from_msc", "requested_count", "cursor_initialized_before",
        "cursor_msc_before", "cursor_occurrences_before",
        "call_started_server_time_calculated", "call_finished_server_time_calculated",
        "call_started_gmt_time", "call_finished_gmt_time",
        "started_monotonic_us", "finished_monotonic_us", "duration_us",
        "returned_count", "copy_error", "api_status", "boundary_status",
        "batch_capped", "cursor_msc_after", "cursor_occurrences_after",
        "rows_persisted", "outcome",
    ],
    "manifest": ["field", "value"],
    "clock": [
        "poll_sequence", "server_time_calculated", "last_quote_server_time",
        "gmt_time", "local_time", "calculated_server_minus_gmt_seconds",
        "last_quote_lag_ms", "clock_quality", "terminal_connected",
        "terminal_trade_allowed",
    ],
    "symbols": [
        "observed_server_time_calculated", "last_quote_server_time", "reason",
        "symbol", "description", "path", "base_currency", "profit_currency",
        "margin_currency", "digits", "point", "contract_size", "tick_size",
        "tick_value", "tick_value_profit", "tick_value_loss", "volume_min",
        "volume_max", "volume_step", "volume_limit", "trade_calc_mode",
        "trade_mode", "execution_mode", "filling_mode_flags", "order_mode_flags",
        "stops_level_points", "freeze_level_points", "swap_mode", "swap_long",
        "swap_short", "bid", "ask", "quote_time_server", "has_tick",
        "spec_fingerprint",
    ],
    "sessions": [
        "symbol", "session_type", "day", "session_index",
        "from_seconds_after_midnight", "to_seconds_after_midnight",
        "from_hhmm", "to_hhmm",
    ],
    "quotes": [
        "poll_sequence", "symbol", "capture_server_time_calculated",
        "last_quote_server_time", "capture_gmt_time", "capture_local_time",
        "calculated_server_minus_gmt_seconds", "last_quote_lag_ms",
        "clock_quality", "tick_time_server", "tick_time_msc_server",
        "quote_age_calculated_ms", "bid", "ask", "spread_price", "last",
        "volume", "volume_real", "tick_flags", "status",
    ],
    "ticks": [
        "symbol", "run_id", "batch_sequence", "tick_sequence",
        "tick_time_server", "tick_time_msc_server",
        "receive_server_time_calculated", "last_quote_server_time",
        "receive_gmt_time", "receive_local_time",
        "calculated_server_minus_gmt_seconds", "last_quote_lag_ms",
        "clock_quality", "tick_age_calculated_server_ms", "flags",
        "bid", "ask", "last", "volume", "volume_real", "boundary_status",
        "copy_error", "batch_returned_count", "batch_fresh_count", "batch_capped",
    ],
    "bars": [
        "symbol", "timeframe", "bar_open_server_time", "open", "high", "low",
        "close", "tick_volume", "real_volume", "spread_points", "is_completed",
        "is_historical_seed",
    ],
    "forming": [
        "symbol", "timeframe", "bar_open_server_time",
        "sampled_server_time_calculated", "last_quote_server_time",
        "open", "high", "low", "close", "tick_volume", "real_volume",
        "spread_points", "status",
    ],
}

ROWS: dict[str, list[str]] = {
    "events": [
        "2026.11.17 16:10:00", "2026.11.17 16:10:00",
        "2026.11.17 13:10:00", "2026.11.17 19:10:00",
        "10800", BIG_NEGATIVE, "calculated_only", "101", "CSV_TYPED_EVENT",
        "XAUUSD", "History synchronization pending; retry scheduled",
        "CSV_TYPED_RUN_001", "7000000001", "1794920000000", "1794920000123",
    ],
    "metrics": [
        "CSV_TYPED_RUN_001", "101", "XAUUSD", "707", "1794920000000",
        "20000", "true", "1794920000000", "2", "2026.11.17 16:10:00",
        "2026.11.17 16:10:01", "2026.11.17 13:10:00",
        "2026.11.17 13:10:01", BIG_POSITIVE, str(int(BIG_POSITIVE) + 1234),
        "1234", "3", "0", "OK", "VERIFIED", "false", "1794920001000",
        "2", "3", "OK",
    ],
    "manifest": ["collector_version", "1.05"],
    "clock": [
        "101", "2026.11.17 16:10:00", "2026.11.17 16:10:01",
        "2026.11.17 13:10:00", "2026.11.17 19:10:00",
        "10800", "-1250", "fresh_quote_crosscheck", "true", "false",
    ],
    "symbols": [
        "2026.11.17 16:10:00", "2026.11.17 16:10:01",
        "SPECIFICATION_CHANGED", "XAUUSD", "Gold spot contract",
        "Metals\\Gold\\Spot", "XAU", "USD", "USD", "2",
        "0.0100000000", "100.0000000000", "0.0100000000",
        "1.0000000000", "1.0000000000", "1.0000000000",
        "0.01000000", "100.00000000", "0.01000000", "0.00000000",
        "SYMBOL_CALC_MODE_CFD", "SYMBOL_TRADE_MODE_FULL",
        "SYMBOL_TRADE_EXECUTION_MARKET", "3", "127", "25", "10",
        "SYMBOL_SWAP_MODE_POINTS", "0.00000000", "0.00000000",
        "", "", "", "false",
        "0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF",
    ],
    "sessions": [
        "XAUUSD", "QUOTE", "TUESDAY", "7", "3600", "86399", "01:00", "23:59",
    ],
    "quotes": [
        "101", "XAUUSD", "2026.11.17 16:10:00", "2026.11.17 16:10:01",
        "2026.11.17 13:10:00", "2026.11.17 19:10:00", "10800", "-1250",
        "calculated_only", "", "0",
        "-1", "", "", "", "", "0",
        "", "0", "missing",
    ],
    "ticks": [
        "XAUUSD", "CSV_TYPED_RUN_001", "707", BIG_POSITIVE,
        "2026.11.17 16:09:59", "1794920000123",
        "2026.11.17 16:10:00", "2026.11.17 16:10:01",
        "2026.11.17 13:10:00", "2026.11.17 19:10:00",
        "10800", "-1250", "fresh_quote_crosscheck", "-1000", "1030",
        "3856.17", "3856.58", "0.00", "0", "0.00000000", "VERIFIED",
        "0", "3", "2", "false",
    ],
    "bars": [
        "XAUUSD", "M1", "2026.11.17 16:09:00", "3855.000", "3856.500",
        "3854.500", "3856.250", BIG_POSITIVE, "0", "35", "true", "false",
    ],
    "forming": [
        "XAUUSD", "M1", "2026.11.17 16:10:00",
        "2026.11.17 16:10:01", "2026.11.17 16:10:01",
        "3855.500", "3856.500", "3855.250", "3856.250",
        "1234567890123", "0", "35", "forming_sample",
    ],
}

EXTRA_ROWS: dict[str, list[list[str]]] = {
    "sessions": [["XAUUSD", "TRADE", "WEDNESDAY", "9", "0", "86399", "00:00", "23:59"]],
}

SPECIAL_EVENT = 'detail comma, quote "CSV"; CR\rLF\nUnicode café — end'
SPECIAL_MANIFEST = 'value comma, quote "tag"\r\nUnicode café — preserved'
SPECIAL_DESCRIPTION = 'Gold, "Premium"\r\nSpot café — XAU'
SPECIAL_SYMBOL_PATH = "Metals\\Gold, Spot/XAU"
LEGACY_PREFIX = b"id,value,source\r\nlegacy-1,plain-value,legacy\r\n"
LEGACY_APPENDED = ["binary-2", 'new, "quoted"\r\nline café — preserved', "binary"]


def fail(message: str) -> NoReturn:
    raise SystemExit(f"CSV_TYPED_VERIFY=FAIL {message}")


def parse_csv(raw: bytes, name: str) -> list[list[str]]:
    try:
        decoded = raw.decode("utf-8-sig", errors="strict")
        rows = list(csv.reader(io.StringIO(decoded, newline=""), strict=True))
    except (UnicodeDecodeError, csv.Error) as exc:
        fail(f"decode_or_parse path={name} error={exc}")
    return rows


def read_regular(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        fail(f"not_regular_file path={path.name}")
    return path.read_bytes()


def check_rows(name: str, raw: bytes, header: list[str], expected: list[list[str]], *,
               allow_bom: bool = False) -> list[list[str]]:
    if not raw.endswith(b"\r\n"):
        fail(f"missing_crlf path={name}")
    if b"\x00" in raw:
        fail(f"nul_byte path={name}")
    if raw.startswith(b"\xef\xbb\xbf") and not allow_bom:
        fail(f"unexpected_bom path={name}")
    rows = parse_csv(raw, name)
    if not rows or rows[0] != header:
        fail(f"header_mismatch path={name}")
    for i, row in enumerate(rows):
        if len(row) != len(header):
            fail(f"width path={name} record={i+1} expected={len(header)} actual={len(row)}")
    if rows[1:] != expected:
        fail(f"row_value_mismatch path={name}")
    return rows


def expected_names() -> set[str]:
    names: set[str] = set()
    for family in HEADERS:
        names.add(f"typed_{family}_legacy.csv")
        names.add(f"typed_{family}_binary.csv")
    names.update({
        "special_events.csv",
        "special_manifest.csv",
        "special_symbols.csv",
        "empty_file_created_then_written.csv",
        "bom_only_file_appended.csv",
        "legacy_prefix_binary_append.csv",
    })
    return names


def expected_special_symbols() -> list[str]:
    row = ROWS["symbols"].copy()
    row[2] = "SPECIFICATION_CHANGED,REASON"
    row[4] = SPECIAL_DESCRIPTION
    row[5] = SPECIAL_SYMBOL_PATH
    return row


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("common_files_root", type=Path)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()

    common_root = args.common_files_root.expanduser().resolve(strict=True)
    if not common_root.is_dir():
        fail("common_files_root_not_directory")

    test_dir = common_root / TEST_ROOT
    if test_dir.is_symlink() or not test_dir.is_dir():
        fail(f"test_directory_missing_or_symlink path={test_dir}")

    expected = expected_names()
    if len(expected) != 26:
        fail(f"internal_expected_file_count expected=26 actual={len(expected)}")
    actual = {entry.name for entry in test_dir.iterdir()}
    if actual != expected:
        fail(
            f"inventory_mismatch missing={sorted(expected-actual)} "
            f"unexpected={sorted(actual-expected)}"
        )
    for entry in test_dir.iterdir():
        if entry.is_symlink() or not entry.is_file():
            fail(f"unexpected_non_regular_entry path={entry.name}")

    print(f"CSV_TYPED_INVENTORY=PASS files={len(expected)}")

    pair_count = 0
    logical_records = 0
    total_bytes = 0
    for family, header in HEADERS.items():
        legacy_name = f"typed_{family}_legacy.csv"
        binary_name = f"typed_{family}_binary.csv"
        legacy_raw = read_regular(test_dir / legacy_name)
        binary_raw = read_regular(test_dir / binary_name)
        expected_data = [ROWS[family], *EXTRA_ROWS.get(family, [])]
        check_rows(legacy_name, legacy_raw, header, expected_data, allow_bom=True)
        check_rows(binary_name, binary_raw, header, expected_data)
        legacy_payload = legacy_raw[3:] if legacy_raw.startswith(b"\xef\xbb\xbf") else legacy_raw
        if legacy_payload != binary_raw:
            fail(f"typed_payload_byte_parity_mismatch family={family}")
        pair_count += 1
        logical_records += 2 * (1 + len(expected_data))
        total_bytes += len(legacy_raw) + len(binary_raw)

    if pair_count != 10:
        fail(f"schema_pair_count expected=10 actual={pair_count}")
    print("CSV_TYPED_SCHEMA_PARITY=PASS schemas=10 payload_byte_identical_pairs=10 legacy_optional_bom_stripped=true")

    special = {
        "special_events.csv": (HEADERS["events"], 10, SPECIAL_EVENT),
        "special_manifest.csv": (HEADERS["manifest"], 1, SPECIAL_MANIFEST),
        "special_symbols.csv": (HEADERS["symbols"], None, None),
    }
    for name, (header, field_index, field_value) in special.items():
        raw = read_regular(test_dir / name)
        if name == "special_symbols.csv":
            expected_row = expected_special_symbols()
        else:
            expected_row = ROWS["events" if name == "special_events.csv" else "manifest"].copy()
            expected_row[field_index] = field_value
        check_rows(name, raw, header, [expected_row])
        logical_records += 2
        total_bytes += len(raw)
    print("CSV_TYPED_SPECIAL_FIELDS=PASS files=3 exact_widths=true")

    empty_name = "empty_file_created_then_written.csv"
    empty_raw = read_regular(test_dir / empty_name)
    check_rows(empty_name, empty_raw, HEADERS["manifest"], [ROWS["manifest"]])
    logical_records += 2
    total_bytes += len(empty_raw)

    bom_name = "bom_only_file_appended.csv"
    bom_raw = read_regular(test_dir / bom_name)
    if not bom_raw.startswith(b"\xef\xbb\xbf"):
        fail("bom_prefix_not_preserved")
    check_rows(bom_name, bom_raw, HEADERS["manifest"], [ROWS["manifest"]], allow_bom=True)
    logical_records += 2
    total_bytes += len(bom_raw)

    legacy_name = "legacy_prefix_binary_append.csv"
    legacy_raw = read_regular(test_dir / legacy_name)
    legacy_payload = legacy_raw[3:] if legacy_raw.startswith(b"\xef\xbb\xbf") else legacy_raw
    if not legacy_payload.startswith(LEGACY_PREFIX):
        fail("legacy_prefix_changed_or_not_preserved")
    appended_rows = parse_csv(legacy_raw, legacy_name)
    expected_legacy_rows = [
        ["id", "value", "source"],
        ["legacy-1", "plain-value", "legacy"],
        LEGACY_APPENDED,
    ]
    if appended_rows != expected_legacy_rows:
        fail(f"legacy_binary_append_values path={legacy_name}")
    if any(len(row) != 3 for row in appended_rows):
        fail(f"legacy_binary_append_width path={legacy_name}")
    logical_records += len(appended_rows)
    total_bytes += len(legacy_raw)

    print("CSV_TYPED_EDGE_CASES=PASS empty_creation=true bom_only_prefix=3 legacy_prefix_preserved=true")
    print(
        "CSV_TYPED_VERIFY=PASS "
        f"schemas={pair_count} parity_pairs={pair_count} special_files=3 "
        f"logical_records={logical_records} bytes={total_bytes}"
    )

    if args.keep:
        print(f"CSV_TYPED_CLEANUP=SKIPPED kept_files={len(expected)} path={test_dir}")
        return 0

    for name in sorted(expected):
        (test_dir / name).unlink()
    test_dir.rmdir()
    print(
        "CSV_TYPED_CLEANUP=PASS "
        f"removed_files={len(expected)} removed_empty_directory=true"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OSError as exc:
        fail(f"filesystem_error error={exc}")
