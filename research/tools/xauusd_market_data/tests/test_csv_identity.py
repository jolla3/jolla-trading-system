from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archive_catalogue as ac
import ingest


EVENT_HEADERS = (
    "capture_server_time_calculated,last_quote_server_time,capture_gmt_time,"
    "poll_sequence,code,symbol,detail"
)
EVENT_ONE = "t1,q1,g1,1,C,XAUUSD,first"
EVENT_TWO = "t2,q2,g2,2,C,XAUUSD,second"
EVENT_THREE = "t3,q3,g3,3,C,XAUUSD,third"


class CanonicalCsvIdentityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def connect(self) -> sqlite3.Connection:
        return ac.connect_catalogue(self.root / "index.sqlite3")

    def test_inspector_counts_blank_records_and_reports_shape_with_source_numbers(self):
        path = self.root / "sample.csv"
        path.write_text(
            "a,b,c\n"
            "1,2,3\n"
            "\n"
            "4,5\n"
            "6,7,8,9\n",
            encoding="utf-8",
            newline="",
        )

        result = ingest.inspect_csv(path)

        self.assertEqual(result.row_count, 4)
        self.assertIn("blank_csv_record:3", result.issues)
        self.assertIn("missing_csv_fields:4:c", result.issues)
        self.assertIn("malformed_csv_row:4", result.issues)
        self.assertIn("surplus_csv_fields:5:1", result.issues)
        self.assertIn("malformed_csv_row:5", result.issues)

    def test_quality_event_file_and_bytes_importers_keep_legacy_record_numbers(self):
        data = (
            EVENT_HEADERS + "\n"
            + EVENT_ONE + "\n"
            + "\n"
            + EVENT_TWO + "\n"
        ).encode("utf-8")
        db = self.connect()
        try:
            # The production schema requires quality_events.run_id to reference
            # an existing run. process_run() creates this parent before import;
            # this focused importer test must model that prerequisite itself.
            now = "2026-01-01T00:00:00Z"
            db.executemany(
                """
                INSERT INTO runs
                (run_id, source_path, first_seen_utc, last_ingested_utc)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (run_id, str(self.root), now, now)
                    for run_id in ("file-run", "bytes-run")
                ],
            )
            path = self.root / "events.csv"
            path.write_bytes(data)
            ingest.insert_quality_events(db, "file-run", path, "file-sha")
            ingest.insert_quality_events_from_bytes(
                db, "bytes-run", "events.csv", "bytes-sha", data
            )

            for run_id in ("file-run", "bytes-run"):
                rows = db.execute(
                    "SELECT row_number, detail FROM quality_events "
                    "WHERE run_id=? ORDER BY row_number",
                    (run_id,),
                ).fetchall()
                self.assertEqual(rows, [(2, "first"), (4, "second")])
        finally:
            db.close()

    def test_event_occurrence_append_floor_respects_blank_record_positions(self):
        first_revision = (
            EVENT_HEADERS + "\n"
            + EVENT_ONE + "\n"
            + "\n"
            + EVENT_TWO + "\n"
        ).encode("utf-8")
        appended_revision = first_revision + (
            "\n" + EVENT_THREE + "\n"
        ).encode("utf-8")

        db = self.connect()
        try:
            inserted, conflicts = ac.insert_event_occurrences_from_bytes(
                db,
                run_id="events-run",
                source_relative_path="events.csv",
                source_object_id="object-1",
                source_sha256=hashlib.sha256(first_revision).hexdigest(),
                data=first_revision,
            )
            self.assertEqual((inserted, conflicts), (2, 0))

            inserted, conflicts = ac.insert_event_occurrences_from_bytes(
                db,
                run_id="events-run",
                source_relative_path="events.csv",
                source_object_id="object-2",
                source_sha256=hashlib.sha256(appended_revision).hexdigest(),
                data=appended_revision,
                minimum_new_record_number=5,
            )
            self.assertEqual((inserted, conflicts), (1, 0))

            rows = db.execute(
                "SELECT source_record_number, detail FROM quality_event_occurrences "
                "WHERE run_id=? ORDER BY source_record_number",
                ("events-run",),
            ).fetchall()
            self.assertEqual(rows, [(2, "first"), (4, "second"), (6, "third")])

            replay_inserted, replay_conflicts = ac.insert_event_occurrences_from_bytes(
                db,
                run_id="events-run",
                source_relative_path="events.csv",
                source_object_id="object-2",
                source_sha256=hashlib.sha256(appended_revision).hexdigest(),
                data=appended_revision,
                minimum_new_record_number=5,
            )
            self.assertEqual((replay_inserted, replay_conflicts), (0, 0))
        finally:
            db.close()

    def test_parser_metadata_does_not_change_legacy_row_fingerprint(self):
        from csv_records import read_csv_records
        from io import StringIO

        headers, records = read_csv_records(
            StringIO(EVENT_HEADERS + "\n" + EVENT_ONE + "\n", newline="")
        )
        self.assertEqual(len(headers), 7)
        row = next(records)
        legacy = {
            "capture_server_time_calculated": "t1",
            "last_quote_server_time": "q1",
            "capture_gmt_time": "g1",
            "poll_sequence": "1",
            "code": "C",
            "symbol": "XAUUSD",
            "detail": "first",
        }
        self.assertEqual(
            ac.canonical_csv_row_json(row),
            json.dumps(legacy, sort_keys=True, ensure_ascii=False),
        )
        self.assertEqual(
            hashlib.sha256(ac.canonical_csv_row_json(row).encode("utf-8")).hexdigest(),
            hashlib.sha256(
                ac.canonical_csv_row_json(legacy).encode("utf-8")
            ).hexdigest(),
        )


if __name__ == "__main__":
    unittest.main()
