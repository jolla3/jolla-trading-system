from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

from duckdb_csv_ordinality import (  # noqa: E402
    fixtures,
    parse_python_reference,
    probe_gzip_crc,
    compressed_fixture,
    require_duckdb,
    run_fixture_matrix,
)


class CanonicalOrdinalityExperimentTests(unittest.TestCase):
    def test_reference_reader_keeps_blank_and_empty_records_distinct(self) -> None:
        headers, rows = parse_python_reference(
            b"id,payload\n1,\n\n3,\"\"\n"
        )
        self.assertEqual(headers, ["id", "payload"])
        self.assertEqual([row.ordinal for row in rows], [1, 2, 3])
        self.assertEqual(rows[0].values, ("1", ""))
        self.assertFalse(rows[0].blank)
        self.assertTrue(rows[1].blank)
        self.assertFalse(rows[1].malformed_width)
        self.assertEqual(rows[1].values, (None, None))
        self.assertFalse(rows[2].blank)
        self.assertEqual(rows[2].values, ("3", ""))

    def test_reference_reader_counts_multiline_as_one_logical_record(self) -> None:
        headers, rows = parse_python_reference(
            b'id,payload\r\n1,"first line\r\nsecond line"\r\n2,last\r\n'
        )
        self.assertEqual(headers, ["id", "payload"])
        self.assertEqual([row.ordinal for row in rows], [1, 2])
        self.assertEqual(rows[0].values, ("1", "first line\r\nsecond line"))

    def test_reference_reader_marks_short_and_surplus_rows(self) -> None:
        headers, rows = parse_python_reference(
            b"id,payload,tag\n1,short\n2,wide,C,extra\n"
        )
        self.assertEqual(headers, ["id", "payload", "tag"])
        self.assertTrue(rows[0].malformed_width)
        self.assertEqual(rows[0].values, ("1", "short", None))
        self.assertTrue(rows[1].malformed_width)
        self.assertEqual(rows[1].values, ("2", "wide", "C"))

    def test_reference_reader_rejects_unterminated_quoted_field(self) -> None:
        with self.assertRaises(csv.Error):
            parse_python_reference(b'id,payload\n1,"unterminated')

    def test_fixture_matrix_covers_required_parser_edges(self) -> None:
        valid, reject = fixtures()
        names = {item.name for item in valid + reject}
        self.assertTrue(
            {
                "utf8_bom",
                "crlf",
                "blank_logical_record",
                "quoted_delimiter",
                "quoted_multiline",
                "empty_fields",
                "terminal_newline",
                "no_terminal_newline",
                "short_record_width",
                "surplus_record_width",
                "unterminated_quote",
            }.issubset(names)
        )

    def test_duckdb_integration_matrix_executes_on_the_pinned_runtime(self) -> None:
        try:
            import duckdb
        except ImportError:
            self.skipTest("DuckDB is not installed in this interpreter")
        self.assertEqual(duckdb.__version__, "2.0.0")
        require_duckdb()
        results = run_fixture_matrix()
        self.assertEqual(len(results), 24)
        self.assertTrue(
            all(result.status in {
                "PASS_PARITY",
                "PASS_STRICT_REJECTION",
                "PASS_BOTH_REJECT",
                "NO_GO_ACCEPTED_MALFORMED",
                "NO_GO_PARSER_DISAGREEMENT",
                "NO_GO_DUCKDB_REJECTED",
                "NO_GO_PARITY_MISMATCH",
            } for result in results)
        )
        statuses = {
            (result.name, result.parallel): result.status
            for result in results
        }
        self.assertEqual(statuses[("blank_logical_record", False)], "NO_GO_PARITY_MISMATCH")
        self.assertEqual(statuses[("blank_logical_record", True)], "NO_GO_PARITY_MISMATCH")
        self.assertEqual(statuses[("unterminated_quote", False)], "NO_GO_ACCEPTED_MALFORMED")
        self.assertEqual(statuses[("unterminated_quote", True)], "PASS_STRICT_REJECTION")

    def test_python_gzip_detects_corrupt_crc_but_duckdb_scan_does_not(self) -> None:
        valid, _ = fixtures()
        payload = valid[0].payload
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.csv.gz"
            compressed_fixture(path, payload)
            headers, _ = parse_python_reference(payload)
            python_rejected, duckdb_rejected = probe_gzip_crc(path, headers)
        self.assertTrue(python_rejected)
        self.assertFalse(duckdb_rejected)


if __name__ == "__main__":
    unittest.main()
