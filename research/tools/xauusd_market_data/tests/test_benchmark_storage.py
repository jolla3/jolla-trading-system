from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import benchmark_storage as benchmark  # noqa: E402


class BenchmarkComparatorTests(unittest.TestCase):
    def test_tiny_float_noise_is_tolerated(self) -> None:
        matched, _ = benchmark.compare_value("float", 0.35088033087432846, 0.350880330874345)
        self.assertTrue(matched)

    def test_material_float_difference_is_rejected(self) -> None:
        matched, reason = benchmark.compare_value("float", 3855.30, 3855.31)
        self.assertFalse(matched)
        self.assertIn("float mismatch", reason)

    def test_integer_values_are_exact_and_not_coerced(self) -> None:
        self.assertTrue(benchmark.compare_value("int", 183272, 183272)[0])
        self.assertFalse(benchmark.compare_value("int", 183272, 183272.0)[0])
        self.assertFalse(benchmark.compare_value("int", 183272, 183273)[0])

    def test_boolean_values_accept_sqlite_integer_representation(self) -> None:
        self.assertTrue(benchmark.compare_value("bool", 0, False)[0])
        self.assertTrue(benchmark.compare_value("bool", 1, True)[0])
        self.assertFalse(benchmark.compare_value("bool", 1, False)[0])
        self.assertFalse(benchmark.compare_value("bool", 2, True)[0])

    def test_text_keys_are_exact(self) -> None:
        self.assertTrue(benchmark.compare_value("text", "XAUUSD", "XAUUSD")[0])
        self.assertFalse(benchmark.compare_value("text", "XAUUSD", "XAUUSD247")[0])

    def test_null_does_not_equal_zero(self) -> None:
        self.assertTrue(benchmark.compare_value("int", None, None)[0])
        self.assertFalse(benchmark.compare_value("int", None, 0)[0])

    def test_result_shape_mismatch_is_diagnostic(self) -> None:
        with self.assertRaisesRegex(benchmark.BenchmarkError, "shape mismatch"):
            benchmark.assert_comparable((1, 2), (1,), ["int", "int"], "shape test")

    def test_field_type_mapping_covers_every_column(self) -> None:
        self.assertEqual(set(benchmark.ALL_FIELDS), set(benchmark.DUCK_TYPES))
        self.assertEqual(set(benchmark.ALL_FIELDS), set(benchmark.SQLITE_TYPES))
        self.assertEqual(len(benchmark.ALL_FIELDS), len(benchmark.ROW_KINDS))

    def test_source_row_conversion_preserves_provenance_and_zero_values(self) -> None:
        raw = {
            "symbol": "XAUUSD",
            "run_id": "test-run",
            "batch_sequence": "4",
            "tick_sequence": "10",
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
        result = benchmark.typed_row(raw, "ticks_test.csv", "a" * 64, 2)
        mapped = dict(zip(benchmark.ALL_FIELDS, result))
        self.assertEqual(mapped["batch_sequence"], 4)
        self.assertEqual(mapped["tick_sequence"], 10)
        self.assertIs(mapped["batch_capped"], False)
        self.assertEqual(mapped["last"], 0.0)
        self.assertEqual(mapped["volume"], 0)
        self.assertEqual(mapped["source_relative_path"], "ticks_test.csv")
        self.assertEqual(mapped["source_sha256"], "a" * 64)
        self.assertEqual(mapped["source_row_number"], 2)

    def test_source_conversion_rejects_empty_and_invalid_boolean(self) -> None:
        with self.assertRaisesRegex(benchmark.BenchmarkError, "Blank field"):
            benchmark.parse_source_value("bid", "", "fixture.csv:2")
        with self.assertRaisesRegex(benchmark.BenchmarkError, "Invalid batch_capped"):
            benchmark.parse_source_value("batch_capped", "yes", "fixture.csv:2")

    def test_strict_source_reader_preserves_logical_source_record_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ticks_test.csv"
            row = ["x"] * len(benchmark.RAW_FIELDS)
            path.write_text(
                ",".join(benchmark.RAW_FIELDS) + "\\n"
                + ",".join(row) + "\\n"
                + ",".join(row) + "\\n",
                encoding="utf-8",
                newline="",
            )
            records = list(benchmark.iter_source_records(path, expected_rows=2))
            self.assertEqual([item.csv_record_number for item in records], [2, 3])

    def test_strict_source_reader_rejects_blank_logical_record(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ticks_test.csv"
            row = ",".join(["x"] * len(benchmark.RAW_FIELDS))
            path.write_text(
                ",".join(benchmark.RAW_FIELDS) + "\\n\\n" + row + "\\n",
                encoding="utf-8",
                newline="",
            )
            with self.assertRaisesRegex(
                benchmark.BenchmarkError, r"Blank logical CSV record.*:2"
            ):
                list(benchmark.iter_source_records(path, expected_rows=2))

    def test_strict_source_reader_rejects_short_and_overwide_records(self) -> None:
        valid = ["x"] * len(benchmark.RAW_FIELDS)
        cases = (
            ("short", valid[:-1]),
            ("overwide", valid + ["extra"]),
        )
        for label, row in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "ticks_test.csv"
                path.write_text(
                    ",".join(benchmark.RAW_FIELDS) + "\\n"
                    + ",".join(row) + "\\n",
                    encoding="utf-8",
                    newline="",
                )
                with self.assertRaisesRegex(
                    benchmark.BenchmarkError, r"Malformed CSV record.*:2"
                ):
                    list(benchmark.iter_source_records(path, expected_rows=1))

    def test_strict_source_reader_rejects_malformed_quoting(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ticks_test.csv"
            path.write_text(
                ",".join(benchmark.RAW_FIELDS) + '\\n"unterminated',
                encoding="utf-8",
                newline="",
            )
            with self.assertRaisesRegex(
                benchmark.BenchmarkError, "Invalid CSV encoding/structure"
            ):
                list(benchmark.iter_source_records(path))

    def test_strict_source_reader_enforces_exact_row_count(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ticks_test.csv"
            row = ",".join(["x"] * len(benchmark.RAW_FIELDS))
            path.write_text(
                ",".join(benchmark.RAW_FIELDS) + "\\n" + row + "\\n",
                encoding="utf-8",
                newline="",
            )
            with self.assertRaisesRegex(
                benchmark.BenchmarkError, "expected=2 actual=1"
            ):
                list(benchmark.iter_source_records(path, expected_rows=2))

    def test_duckdb_2_native_csv_appender_and_index_self_test(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            benchmark.self_test()
        self.assertIn("BENCHMARK_SELF_TEST=SUCCESS", output.getvalue())
        self.assertIn("DuckDB Appender flush: PASS", output.getvalue())


if __name__ == "__main__":
    unittest.main()
