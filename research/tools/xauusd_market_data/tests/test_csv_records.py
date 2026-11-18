from __future__ import annotations

import csv
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from csv_records import read_csv_records


class CsvRecordTests(unittest.TestCase):
    def parse(self, data: str):
        stream = io.StringIO(data, newline="")
        headers, records = read_csv_records(stream)
        return headers, list(records)

    def test_ordinals_are_logical_and_header_inclusive_key_is_preserved(self):
        headers, records = self.parse("id,payload\n1,first\n2,second\n")
        self.assertEqual(headers, ["id", "payload"])
        self.assertEqual(
            [(r.data_record_ordinal, r.csv_record_number) for r in records],
            [(1, 2), (2, 3)],
        )

    def test_blank_record_is_retained_and_advances_identity(self):
        _, records = self.parse("id,payload\n1,first\n\n2,second\n")
        self.assertEqual(len(records), 3)
        self.assertTrue(records[1].is_blank)
        self.assertEqual(records[1].data_record_ordinal, 2)
        self.assertEqual(records[1].csv_record_number, 3)
        self.assertEqual(records[2]["id"], "2")
        self.assertEqual(records[2].data_record_ordinal, 3)
        self.assertEqual(records[2].csv_record_number, 4)

    def test_multiline_field_has_separate_physical_line_range(self):
        _, records = self.parse(
            "id,payload\n"
            '"1","first line\n'
            'second line"\n'
            "2,last\n"
        )
        self.assertEqual(records[0]["payload"], "first line\nsecond line")
        self.assertEqual(
            (records[0].physical_line_start, records[0].physical_line_end),
            (2, 3),
        )
        self.assertEqual(
            (records[1].physical_line_start, records[1].physical_line_end),
            (4, 4),
        )

    def test_short_and_surplus_rows_remain_visible(self):
        _, records = self.parse("id,payload,tag\n1,short\n2,wide,C,extra\n")
        short, surplus = records
        self.assertTrue(short.has_missing_fields)
        self.assertIsNone(short["tag"])
        self.assertEqual(short.missing_fields, ("tag",))
        self.assertTrue(surplus.has_surplus_fields)
        self.assertEqual(surplus[None], ["extra"])
        self.assertEqual(surplus.surplus_fields, ("extra",))

    def test_empty_fields_remain_empty_strings(self):
        _, records = self.parse('id,payload,tag\n1,,A\n2,"",B\n')
        self.assertEqual(records[0]["payload"], "")
        self.assertEqual(records[1]["payload"], "")
        self.assertTrue(all(r.is_well_formed for r in records))

    def test_terminal_newline_does_not_create_an_extra_record(self):
        _, records = self.parse("id,payload\n1,first\n2,last\n")
        self.assertEqual(len(records), 2)

    def test_strict_parser_rejects_unterminated_quoted_data(self):
        with self.assertRaises(csv.Error):
            self.parse('id,payload\n1,"unterminated')


if __name__ == "__main__":
    unittest.main()
