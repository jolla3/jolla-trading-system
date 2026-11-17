#!/usr/bin/env python3
"""Static contract checks for the production collector's binary CSV migration."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import NoReturn

TEST_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TEST_DIR))
from verify_csv_typed_schema_parity_acceptance import HEADERS  # noqa: E402


FUNCTION_SCHEMAS = {
    "AppendEventRow": "events",
    "AppendTickPollMetric": "metrics",
    "AppendManifest": "manifest",
    "WriteClockSample": "clock",
    "WriteSymbolSpecification": "symbols",
    "WriteSessions": "sessions",
    "WriteQuoteSnapshot": "quotes",
    "WriteTickBatch": "ticks",
    "WriteCompletedBars": "bars",
    "WriteFormingBarSnapshots": "forming",
}
EXPECTED_ROW_DECLARATIONS = {
    "AppendEventRow": 1,
    "AppendTickPollMetric": 1,
    "AppendManifest": 1,
    "WriteClockSample": 1,
    "WriteSymbolSpecification": 1,
    "WriteSessions": 2,
    "WriteQuoteSnapshot": 1,
    "WriteTickBatch": 1,
    "WriteCompletedBars": 1,
    "WriteFormingBarSnapshots": 1,
}
EXPECTED_WRITES_PER_FUNCTION = {
    "AppendEventRow": 2,
    "AppendTickPollMetric": 2,
    "AppendManifest": 2,
    "WriteClockSample": 2,
    "WriteSymbolSpecification": 2,
    "WriteSessions": 3,
    "WriteQuoteSnapshot": 2,
    "WriteTickBatch": 2,
    "WriteCompletedBars": 2,
    "WriteFormingBarSnapshots": 2,
}


def fail(message: str) -> NoReturn:
    raise SystemExit(f"CSV_MIGRATION_CONTRACT=FAIL {message}")


def extract_function(source: str, name: str) -> str:
    match = re.search(r"(?m)^[^\n;{}]*\\b" + re.escape(name) + r"\\s*\\([^;{}]*\\)\\s*\\n\\s*\\{", source)
    if match is None:
        fail(f"function_missing name={name}")
    opening = source.find("{", match.start())
    depth = 0
    in_string = False
    in_char = False
    escaped = False
    line_comment = False
    block_comment = False
    i = opening
    while i < len(source):
        char = source[i]
        nxt = source[i + 1] if i + 1 < len(source) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
        elif block_comment:
            if char == "*" and nxt == "/":
                block_comment = False
                i += 1
        elif in_string or in_char:
            if escaped:
                escaped = False
            elif char == "\\\\":
                escaped = True
            elif in_string and char == '"':
                in_string = False
            elif in_char and char == "'":
                in_char = False
        else:
            if char == "/" and nxt == "/":
                line_comment = True
                i += 1
            elif char == "/" and nxt == "*":
                block_comment = True
                i += 1
            elif char == '"':
                in_string = True
            elif char == "'":
                in_char = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return source[match.start():i + 1]
        i += 1
    fail(f"function_unclosed name={name}")


def check_header(function_name: str, schema_name: str, body: str) -> None:
    declarations = re.findall(r"\\bstring\\s+header\\s*\\[\\s*(\\d+)\\s*\\]\\s*;", body)
    if declarations != [str(len(HEADERS[schema_name]))]:
        fail(
            f"header_array_size function={function_name} "
            f"expected={len(HEADERS[schema_name])} actual={declarations}"
        )
    assignments = {
        int(index): value
        for index, value in re.findall(
            r'\\bheader\\s*\\[\\s*(\\d+)\\s*\\]\\s*=\\s*"((?:\\\\.|[^"\\\\])*)"\\s*;',
            body,
        )
    }
    expected = HEADERS[schema_name]
    actual = [assignments.get(i) for i in range(len(expected))]
    if len(assignments) != len(expected) or actual != expected:
        fail(f"header_mismatch function={function_name} schema={schema_name} actual={actual}")
    if len(re.findall(r"\\bJollaCsvWriteRow\\s*\\(\\s*[^,]+,\\s*header\\s*\\)", body)) != 1:
        fail(f"header_write_count function={function_name}")


def check_rows(function_name: str, expected_width: int, expected_declarations: int, body: str) -> None:
    declarations = re.findall(r"\\bstring\\s+row\\s*\\[\\s*(\\d+)\\s*\\]\\s*;", body)
    if declarations != [str(expected_width)] * expected_declarations:
        fail(
            f"row_array_declarations function={function_name} "
            f"expected={expected_declarations}x{expected_width} actual={declarations}"
        )
    indices = [int(x) for x in re.findall(r"\\brow\\s*\\[\\s*(\\d+)\\s*\\]\\s*=", body)]
    counts = {i: indices.count(i) for i in range(expected_width)}
    if len(indices) != expected_width * expected_declarations or any(
        count != expected_declarations for count in counts.values()
    ):
        fail(f"row_assignments function={function_name} counts={counts} total={len(indices)}")
    row_writes = len(re.findall(r"\\bJollaCsvWriteRow\\s*\\(\\s*[^,]+,\\s*row\\s*\\)", body))
    if row_writes != expected_declarations:
        fail(f"row_write_count function={function_name} expected={expected_declarations} actual={row_writes}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("repository_root", type=Path)
    args = parser.parse_args()
    root = args.repository_root.expanduser().resolve(strict=True)
    collector_path = root / "research/tools/mt5/JollaGoldReadOnlyCollector.mq5"
    helper_path = root / "research/tools/mt5/JollaCsvWriter.mqh"
    if not collector_path.is_file() or not helper_path.is_file():
        fail("collector_or_helper_missing")
    source = collector_path.read_text(encoding="utf-8")
    helper = helper_path.read_text(encoding="utf-8")

    if '#include "JollaCsvWriter.mqh"' not in source:
        fail("shared_helper_include_missing")
    if re.search(r"\\bFileWrite\\s*\\(", source):
        fail("legacy_filewrite_call_remains")
    total_writes = len(re.findall(r"\\bJollaCsvWriteRow\\s*\\(", source))
    if total_writes != 21:
        fail(f"writer_call_count expected=21 actual={total_writes}")

    opener = extract_function(source, "OpenAppendCsv")
    required_flags = "FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ"
    if required_flags not in opener or "FILE_CSV" in opener or "FILE_ANSI" in opener:
        fail("append_open_flags_not_binary_common_read_shared")
    if not re.search(r"if\\s*\\(\\s*!FileSeek\\s*\\(\\s*handle\\s*,\\s*0\\s*,\\s*SEEK_END\\s*\\)\\s*\\)", opener):
        fail("seek_end_not_checked")
    if "FileClose(handle);" not in opener or "return INVALID_HANDLE;" not in opener:
        fail("seek_failure_does_not_close_and_reject_handle")
    new_file = extract_function(source, "IsNewFile")
    if "FileSize(handle)<=3" not in re.sub(r"\\s+", "", new_file):
        fail("is_new_file_threshold_changed")

    for function_name, schema_name in FUNCTION_SCHEMAS.items():
        body = extract_function(source, function_name)
        check_header(function_name, schema_name, body)
        check_rows(
            function_name,
            len(HEADERS[schema_name]),
            EXPECTED_ROW_DECLARATIONS[function_name],
            body,
        )
        writes = len(re.findall(r"\\bJollaCsvWriteRow\\s*\\(", body))
        if writes != EXPECTED_WRITES_PER_FUNCTION[function_name]:
            fail(
                f"function_writer_count function={function_name} "
                f"expected={EXPECTED_WRITES_PER_FUNCTION[function_name]} actual={writes}"
            )

    if "string JollaCsvLongText(const long value)" not in helper:
        fail("signed_integer_conversion_helper_missing")
    if "return IntegerToString(value);" not in helper:
        fail("signed_integer_conversion_not_integer_to_string")
    if "string JollaCsvBoolText(const bool value)" not in helper:
        fail("boolean_conversion_helper_missing")
    if '(value ? "true" : "false")' not in helper:
        fail("boolean_conversion_spelling_changed")

    tick_batch = extract_function(source, "WriteTickBatch")
    if tick_batch.count("FileFlush(handle);") != 2 or tick_batch.count("FileClose(handle);") != 3:
        fail("tick_chunk_open_flush_close_lifecycle_changed")
    forming = extract_function(source, "WriteFormingBarSnapshots")
    if forming.count("FileFlush(handle);") != 1 or forming.count("FileClose(handle);") != 2:
        fail("forming_bar_handle_lifecycle_changed")

    print("CSV_MIGRATION_OPEN_APPEND=PASS binary=true common=true shared_read=true seek_checked=true")
    print("CSV_MIGRATION_HEADERS=PASS schemas=10 exact_order_and_width=true")
    print("CSV_MIGRATION_ROWS=PASS data_row_sites=11 exact_width_assignments=true")
    print("CSV_MIGRATION_WRITES=PASS shared_writer_calls=21 legacy_filewrite_calls=0")
    print("CSV_MIGRATION_LIFECYCLE=PASS tick_chunk_and_forming_bar_handle_boundaries=true")
    print("CSV_MIGRATION_CONTRACT=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
