#!/usr/bin/env python3
"""Read-only verifier for CsvSchemaAppendAcceptanceService.mq5 output."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


SCHEMAS: dict[str, tuple[list[str], list[list[str]]]] = {
    "events.csv": (
        [
            "capture_server_time_calculated", "last_quote_server_time",
            "capture_gmt_time", "capture_local_time", "calculated_server_minus_gmt_seconds",
            "last_quote_lag_ms", "clock_quality", "poll_sequence", "code", "symbol", "detail",
            "run_id", "batch_sequence", "interval_start_msc", "interval_end_msc",
        ],
        [
            [
                "2026.11.17 16:10:00", "2026.11.17 16:10:00",
                "2026.11.17 13:10:00", "2026.11.17 19:10:00", "10800",
                "0", "calculated_only", "101", "CSV_TEST_EVENT", "XAUUSD",
                'Detail comma, quote "CSV"; CR\rLF\nUnicode café — end',
                "CSV_TEST_RUN_001", "7", "1794920000000", "1794920000500",
            ],
            [
                "2026.11.17 16:10:01", "2026.11.17 16:10:01",
                "2026.11.17 13:10:01", "2026.11.17 19:10:01", "10800",
                "0", "calculated_only", "102", "CSV_TEST_EVENT_2", "XAUUSD",
                'Second row: comma, quote "two" and CRLF\r\ncafé',
                "CSV_TEST_RUN_001", "8", "1794920000500", "1794920001000",
            ],
        ],
    ),
    "tick_poll_metrics.csv": (
        [
            "run_id", "poll_sequence", "symbol", "batch_sequence",
            "requested_from_msc", "requested_count", "cursor_initialized_before",
            "cursor_msc_before", "cursor_occurrences_before",
            "call_started_server_time_calculated", "call_finished_server_time_calculated",
            "call_started_gmt_time", "call_finished_gmt_time",
            "started_monotonic_us", "finished_monotonic_us", "duration_us",
            "returned_count", "copy_error", "api_status", "boundary_status", "batch_capped",
            "cursor_msc_after", "cursor_occurrences_after", "rows_persisted", "outcome",
        ],
        [
            [
                "CSV_TEST_RUN_001", "101", "XAUUSD", "7",
                "1794920000000", "20000", "true", "1794920000000", "1",
                "2026.11.17 16:10:00", "2026.11.17 16:10:00",
                "2026.11.17 13:10:00", "2026.11.17 13:10:00",
                "1794920000000000", "1794920000005000", "5000",
                "1", "0", "OK", "VERIFIED", "false",
                "1794920001000", "1", "1", "VERIFIED",
            ],
            [
                "CSV_TEST_RUN_001", "102", "XAUUSD", "8",
                "1794920001000", "20000", "true", "1794920001000", "1",
                "2026.11.17 16:10:00", "2026.11.17 16:10:01",
                "2026.11.17 13:10:00", "2026.11.17 13:10:01",
                "1794920000005000", "1794920000010000", "5000",
                "2", "0", "OK", "VERIFIED", "false",
                "1794920002000", "1", "2", "VERIFIED",
            ],
        ],
    ),
    "manifest.csv": (
        ["field", "value"],
        [
            ["run_id", "CSV_TEST_RUN_001"],
            ["diagnostic", 'value, quote "tag"\r\nUnicode café'],
        ],
    ),
    "clock_samples.csv": (
        [
            "poll_sequence", "server_time_calculated", "last_quote_server_time",
            "gmt_time", "local_time", "calculated_server_minus_gmt_seconds",
            "last_quote_lag_ms", "clock_quality", "terminal_connected", "terminal_trade_allowed",
        ],
        [
            [
                "101", "2026.11.17 16:10:00", "2026.11.17 16:10:00",
                "2026.11.17 13:10:00", "2026.11.17 19:10:00", "10800",
                "0", "calculated_only", "false", "false",
            ],
            [
                "102", "2026.11.17 16:10:01", "2026.11.17 16:10:01",
                "2026.11.17 13:10:01", "2026.11.17 19:10:01", "10800",
                "0", "calculated_only", "false", "false",
            ],
        ],
    ),
    "symbols.csv": (
        [
            "observed_server_time_calculated", "last_quote_server_time", "reason", "symbol",
            "description", "path", "base_currency", "profit_currency", "margin_currency",
            "digits", "point", "contract_size", "tick_size", "tick_value", "tick_value_profit",
            "tick_value_loss", "volume_min", "volume_max", "volume_step", "volume_limit",
            "trade_calc_mode", "trade_mode", "execution_mode", "filling_mode_flags",
            "order_mode_flags", "stops_level_points", "freeze_level_points", "swap_mode",
            "swap_long", "swap_short", "bid", "ask", "quote_time_server", "has_tick",
            "spec_fingerprint",
        ],
        [
            [
                "2026.11.17 16:10:00", "2026.11.17 16:10:00", "RUN_START", "XAUUSD",
                'Gold, "Premium"\r\nSpot café', "Metals\\Gold, Spot/XAU", "XAU", "USD", "USD",
                "2", "0.0100000000", "100.0000000000", "0.0100000000", "1.0000000000",
                "1.0000000000", "1.0000000000", "0.01000000", "100.00000000", "0.01000000",
                "0.00000000", "SYMBOL_CALC_MODE_CFD", "SYMBOL_TRADE_MODE_FULL",
                "SYMBOL_TRADE_EXECUTION_MARKET", "3", "127", "0", "0", "SYMBOL_SWAP_MODE_POINTS",
                "0.00000000", "0.00000000", "3856.17", "3856.58", "2026.11.17 16:10:00",
                "true", "0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF",
            ],
            [
                "2026.11.17 16:10:01", "2026.11.17 16:10:01", "SPEC_CHANGE", "XAUUSD",
                "Gold spot, standard", "Metals\\Gold/Spot", "XAU", "USD", "USD",
                "2", "0.0100000000", "100.0000000000", "0.0100000000", "1.0000000000",
                "1.0000000000", "1.0000000000", "0.01000000", "100.00000000", "0.01000000",
                "0.00000000", "SYMBOL_CALC_MODE_CFD", "SYMBOL_TRADE_MODE_FULL",
                "SYMBOL_TRADE_EXECUTION_MARKET", "3", "127", "0", "0", "SYMBOL_SWAP_MODE_POINTS",
                "0.00000000", "0.00000000", "3856.18", "3856.59", "2026.11.17 16:10:01",
                "true", "1123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF",
            ],
        ],
    ),
    "sessions.csv": (
        [
            "symbol", "session_type", "day", "session_index",
            "from_seconds_after_midnight", "to_seconds_after_midnight", "from_hhmm", "to_hhmm",
        ],
        [
            ["XAUUSD", "QUOTE", "TUESDAY", "0", "0", "86399", "00:00", "23:59"],
            ["XAUUSD", "TRADE", "WEDNESDAY", "0", "0", "86399", "00:00", "23:59"],
        ],
    ),
    "quote_snapshots.csv": (
        [
            "poll_sequence", "symbol", "capture_server_time_calculated", "last_quote_server_time",
            "capture_gmt_time", "capture_local_time", "calculated_server_minus_gmt_seconds",
            "last_quote_lag_ms", "clock_quality", "tick_time_server", "tick_time_msc_server",
            "quote_age_calculated_ms", "bid", "ask", "spread_price", "last", "volume",
            "volume_real", "tick_flags", "status",
        ],
        [
            [
                "101", "XAUUSD", "2026.11.17 16:10:00", "2026.11.17 16:10:00",
                "2026.11.17 13:10:00", "2026.11.17 19:10:00", "10800", "0",
                "calculated_only", "2026.11.17 16:09:59", "1794920000000", "1000",
                "3856.17", "3856.58", "0.41", "0.00", "0", "0.00000000", "1030",
                "quote_observed",
            ],
            [
                "102", "XAUUSD", "2026.11.17 16:10:01", "2026.11.17 16:10:01",
                "2026.11.17 13:10:01", "2026.11.17 19:10:01", "10800", "0",
                "calculated_only", "2026.11.17 16:10:00", "1794920001000", "1000",
                "3856.18", "3856.59", "0.41", "0.00", "0", "0.00000000", "1030",
                "quote_observed",
            ],
        ],
    ),
    "ticks_XAUUSD_20261117_16.csv": (
        [
            "symbol", "run_id", "batch_sequence", "tick_sequence",
            "tick_time_server", "tick_time_msc_server", "receive_server_time_calculated",
            "last_quote_server_time", "receive_gmt_time", "receive_local_time",
            "calculated_server_minus_gmt_seconds", "last_quote_lag_ms", "clock_quality",
            "tick_age_calculated_server_ms", "flags", "bid", "ask", "last", "volume",
            "volume_real", "boundary_status", "copy_error", "batch_returned_count",
            "batch_fresh_count", "batch_capped",
        ],
        [
            [
                "XAUUSD", "CSV_TEST_RUN_001", "7", "1", "2026.11.17 16:09:59",
                "1794920000000", "2026.11.17 16:10:00", "2026.11.17 16:10:00",
                "2026.11.17 13:10:00", "2026.11.17 19:10:00", "10800", "0",
                "calculated_only", "1000", "1030", "3856.17", "3856.58", "0.00",
                "0", "0.00000000", "VERIFIED", "0", "2", "2", "false",
            ],
            [
                "XAUUSD", "CSV_TEST_RUN_001", "7", "2", "2026.11.17 16:10:00",
                "1794920001000", "2026.11.17 16:10:01", "2026.11.17 16:10:01",
                "2026.11.17 13:10:01", "2026.11.17 19:10:01", "10800", "0",
                "calculated_only", "1000", "1030", "3856.18", "3856.59", "0.00",
                "0", "0.00000000", "VERIFIED", "0", "2", "2", "false",
            ],
        ],
    ),
    "bars_XAUUSD_M1_20261117.csv": (
        [
            "symbol", "timeframe", "bar_open_server_time", "open", "high", "low", "close",
            "tick_volume", "real_volume", "spread_points", "is_completed", "is_historical_seed",
        ],
        [
            [
                "XAUUSD", "M1", "2026.11.17 16:09:00", "3855.00", "3856.00",
                "3854.50", "3855.50", "123", "0", "35", "true", "true",
            ],
            [
                "XAUUSD", "M1", "2026.11.17 16:10:00", "3855.50", "3856.50",
                "3855.00", "3856.00", "98", "0", "35", "true", "false",
            ],
        ],
    ),
    "forming_bars.csv": (
        [
            "symbol", "timeframe", "bar_open_server_time", "sampled_server_time_calculated",
            "last_quote_server_time", "open", "high", "low", "close", "tick_volume",
            "real_volume", "spread_points", "status",
        ],
        [
            [
                "XAUUSD", "M1", "2026.11.17 16:10:00", "2026.11.17 16:10:01",
                "2026.11.17 16:10:01", "3855.50", "3856.50", "3855.25", "3856.25",
                "45", "0", "35", "forming_sample",
            ],
            [
                "XAUUSD", "M1", "2026.11.17 16:11:00", "2026.11.17 16:11:01",
                "2026.11.17 16:11:01", "3856.25", "3856.75", "3856.00", "3856.50",
                "57", "0", "35", "forming_sample",
            ],
        ],
    ),
}

LEGACY_FILE = "legacy_to_binary_append.csv"
LEGACY_PREFIX = b"id,value,source\r\nlegacy-1,plain-value,legacy\r\n"
LEGACY_EXPECTED = [
    ["id", "value", "source"],
    ["legacy-1", "plain-value", "legacy"],
    ["binary-2", 'new, "quoted"\r\nline café — preserved', "binary"],
]


def read_rows(path: Path) -> tuple[bytes, list[list[str]]]:
    raw = path.read_bytes()
    raw.decode("utf-8-sig", errors="strict")
    if b"\x00" in raw:
        raise ValueError(f"{path.name}: contains a NUL byte")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{path.name}: unexpected UTF-8 BOM")
    if not raw.endswith(b"\r\n"):
        raise ValueError(f"{path.name}: missing final CRLF")
    with path.open("r", encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream, strict=True))
    return raw, rows


def verify_schema(root: Path, name: str, expected_header: list[str], expected_data: list[list[str]]) -> int:
    path = root / name
    raw, rows = read_rows(path)
    expected = [expected_header, *expected_data]

    if rows != expected:
        limit = min(len(rows), len(expected))
        for index in range(limit):
            if rows[index] != expected[index]:
                raise ValueError(
                    f"{name}: logical record {index + 1} mismatch; "
                    f"actual={rows[index]!r} expected={expected[index]!r}"
                )
        raise ValueError(
            f"{name}: record count mismatch; actual={len(rows)} expected={len(expected)}"
        )

    width = len(expected_header)
    if any(len(row) != width for row in rows):
        raise ValueError(f"{name}: row width differs from header width {width}")

    return len(raw), width


def verify_legacy_append(root: Path) -> tuple[int, int]:
    path = root / LEGACY_FILE
    raw = path.read_bytes()
    raw.decode("utf-8-sig", errors="strict")
    if b"\x00" in raw:
        raise ValueError(f"{LEGACY_FILE}: contains a NUL byte")
    if not raw.endswith(b"\r\n"):
        raise ValueError(f"{LEGACY_FILE}: missing final CRLF")

    prefix = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
    if not prefix.startswith(LEGACY_PREFIX):
        raise ValueError(
            f"{LEGACY_FILE}: legacy prefix changed; actual prefix={prefix[:len(LEGACY_PREFIX)]!r}"
        )

    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream, strict=True))
    if rows != LEGACY_EXPECTED:
        raise ValueError(
            f"{LEGACY_FILE}: parsed rows mismatch; actual={rows!r} expected={LEGACY_EXPECTED!r}"
        )
    if any(len(row) != 3 for row in rows):
        raise ValueError(f"{LEGACY_FILE}: expected exactly 3 fields in every row")

    return len(raw), len(LEGACY_PREFIX)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "common_files_root",
        type=Path,
        help="Host filesystem path to the MT5 Terminal/Common/Files directory",
    )
    args = parser.parse_args()

    root = args.common_files_root / "jolla_csv_serializer_schema_acceptance_20261117"
    if not root.is_dir():
        print(f"CSV_SCHEMA_APPEND_VERIFY=FAIL missing directory: {root}", file=sys.stderr)
        return 1

    try:
        total_bytes = 0
        for name, (header, data_rows) in SCHEMAS.items():
            size, width = verify_schema(root, name, header, data_rows)
            total_bytes += size
            print(
                f"CSV_SCHEMA_APPEND_FILE=PASS file={name} "
                f"records=3 columns={width} bytes={size}"
            )

        legacy_size, legacy_prefix_size = verify_legacy_append(root)
        total_bytes += legacy_size
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        print(f"CSV_SCHEMA_APPEND_VERIFY=FAIL reason={exc}", file=sys.stderr)
        return 1

    print(
        "CSV_LEGACY_PREFIX_PRESERVED=PASS "
        f"prefix_bytes={legacy_prefix_size} final_bytes={legacy_size}"
    )
    print(
        f"CSV_SCHEMA_APPEND_ROUNDTRIP=PASS schemas={len(SCHEMAS)} "
        f"records={len(SCHEMAS) * 3} total_bytes={total_bytes}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
