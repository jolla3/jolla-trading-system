#!/usr/bin/env python3
"""Independent CSV and byte-parity verifier for the MQL5 byte-buffer benchmark."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROW_COUNTS = (1, 10, 100, 1_000, 5_000, 20_000)
WRITERS = (
    ("per_row_binary", "per_row"),
    ("byte_buffer_64k", "buffer_64k"),
    ("byte_buffer_256k", "buffer_256k"),
    ("legacy_filewrite", "legacy"),
)
PREFIX = "jolla_csv_bytebuf_perf_"

HEADER = [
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


def expected_row(index: int, batch_size: int) -> list[str]:
    return [
        "XAUUSD", "CSV_TEST_RUN", "1", str(index),
        "2026.11.17 12:00:00", str(1794920000000 + index - 1),
        "2026.11.17 12:00:01", "2026.11.17 12:00:01",
        "2026.11.17 10:00:01", "2026.11.17 13:00:01",
        "7200", "100", "calculated_only", "1000", "1030",
        "3856.17", "3856.58", "0.00", "0", "0.00000000",
        "VERIFIED", "0", str(batch_size), str(batch_size), "false",
    ]


def expected_files() -> set[str]:
    return {
        f"{PREFIX}{stem}_{rows}.csv"
        for rows in ROW_COUNTS
        for _, stem in WRITERS
    }


def read_and_check(path: Path, row_count: int) -> tuple[bytes, int]:
    raw = path.read_bytes()
    raw.decode("utf-8", errors="strict")

    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"{path.name}: unexpected UTF-8 BOM")
    if b"\x00" in raw:
        raise ValueError(f"{path.name}: unexpected NUL byte")
    if not raw.endswith(b"\r\n"):
        raise ValueError(f"{path.name}: output does not end with CRLF")

    with path.open("r", encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream, strict=True))

    expected = [HEADER] + [
        expected_row(index, row_count)
        for index in range(1, row_count + 1)
    ]
    if rows != expected:
        common = min(len(rows), len(expected))
        for index in range(common):
            if rows[index] != expected[index]:
                raise ValueError(
                    f"{path.name}: record {index + 1} mismatch "
                    f"actual={rows[index]!r} expected={expected[index]!r}"
                )
        raise ValueError(
            f"{path.name}: record count mismatch actual={len(rows)} "
            f"expected={len(expected)}"
        )

    if any(len(row) != len(HEADER) for row in rows):
        raise ValueError(f"{path.name}: one or more records are not 25 columns")

    return raw, len(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mql5_files", type=Path)
    args = parser.parse_args()
    root = args.mql5_files

    if not root.is_dir():
        print(f"CSV_BYTEBUF_VERIFY=FAIL missing_directory={root}", file=sys.stderr)
        return 1

    expected = expected_files()
    actual = {
        path.name for path in root.glob(f"{PREFIX}*.csv") if path.is_file()
    }
    if actual != expected:
        print(f"CSV_BYTEBUF_INVENTORY=FAIL missing={sorted(expected-actual)}", file=sys.stderr)
        print(f"CSV_BYTEBUF_INVENTORY=FAIL unexpected={sorted(actual-expected)}", file=sys.stderr)
        return 1

    print(f"CSV_BYTEBUF_INVENTORY=PASS files={len(expected)}")

    comparisons = 0
    total_records = 0
    total_bytes = 0

    try:
        for row_count in ROW_COUNTS:
            outputs: dict[str, bytes] = {}
            for writer, stem in WRITERS:
                path = root / f"{PREFIX}{stem}_{row_count}.csv"
                raw, records = read_and_check(path, row_count)
                outputs[writer] = raw
                total_records += records
                total_bytes += len(raw)
                print(
                    f"CSV_BYTEBUF_OUTPUT=PASS rows={row_count} writer={writer} "
                    f"records={records} columns={len(HEADER)} bytes={len(raw)}"
                )

            reference = outputs["legacy_filewrite"]
            for writer, _ in WRITERS:
                if writer == "legacy_filewrite":
                    continue
                if outputs[writer] != reference:
                    raise ValueError(
                        f"rows={row_count}: {writer} differs byte-for-byte from legacy"
                    )
                comparisons += 1

            print(
                f"CSV_BYTEBUF_PARITY=PASS rows={row_count} "
                "per_row=buffer_64k=buffer_256k=legacy"
            )

    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        print(f"CSV_BYTEBUF_VERIFY=FAIL reason={exc}", file=sys.stderr)
        return 1

    print(
        f"CSV_BYTEBUF_VERIFY=PASS sizes={len(ROW_COUNTS)} writers={len(WRITERS)} "
        f"byte_parity_checks={comparisons} records={total_records} bytes={total_bytes}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
