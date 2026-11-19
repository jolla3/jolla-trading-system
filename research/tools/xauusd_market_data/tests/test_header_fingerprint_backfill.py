from __future__ import annotations

import contextlib
import csv
import gzip
import hashlib
import io
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import archive_catalogue as ac
import backfill_header_fingerprints as backfill


class HeaderFingerprintBackfillTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.catalogue = self.archive / "index.sqlite3"
        self._create_catalogue()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _create_catalogue(self) -> None:
        with contextlib.closing(sqlite3.connect(self.catalogue)) as db, db:
            db.executescript(
                """
                CREATE TABLE runs (
                    run_id TEXT PRIMARY KEY,
                    account_mode TEXT,
                    server TEXT
                );
                CREATE TABLE source_objects (
                    source_object_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    original_size INTEGER NOT NULL,
                    archive_path TEXT NOT NULL,
                    content_type TEXT NOT NULL DEFAULT 'csv',
                    header_fingerprint TEXT,
                    UNIQUE(run_id, relative_path, sha256)
                );
                """
            )
            db.execute(
                "INSERT INTO runs VALUES (?, ?, ?)",
                ("LIVE|HFMarketsKE-Live2|run-1", "LIVE", "HFMarketsKE-Live2"),
            )
            db.execute(
                "INSERT INTO runs VALUES (?, ?, ?)",
                ("DEMO|HFMarketsKE-Demo2|run-2", "DEMO", "HFMarketsKE-Demo2"),
            )

    @staticmethod
    def _csv_bytes(headers: list[str], rows: list[list[str]] | None = None, *, bom: bool = False) -> bytes:
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, lineterminator="\r\n")
        writer.writerow(headers)
        writer.writerows(rows or [])
        payload = stream.getvalue().encode("utf-8")
        return (b"\xef\xbb\xbf" + payload) if bom else payload

    def _add_object(
        self,
        object_id: str,
        relative_path: str,
        data: bytes,
        *,
        mode: str = "LIVE",
        server: str = "HFMarketsKE-Live2",
        stored_fingerprint: str | None = None,
        content_type: str = "csv",
        archive_path: str | None = None,
        write_archive: bool = True,
    ) -> tuple[str, str]:
        run_id = (
            "LIVE|HFMarketsKE-Live2|run-1"
            if mode == "LIVE"
            else "DEMO|HFMarketsKE-Demo2|run-2"
        )
        rel_archive = archive_path or f"objects/{object_id}.csv.gz"
        if write_archive:
            target = self.archive / rel_archive
            target.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(target, "wb") as stream:
                stream.write(data)

        digest = hashlib.sha256(data).hexdigest()
        with contextlib.closing(sqlite3.connect(self.catalogue)) as db, db:
            db.execute(
                """
                INSERT INTO source_objects
                (source_object_id, run_id, relative_path, sha256, original_size,
                 archive_path, content_type, header_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    object_id, run_id, relative_path, digest, len(data),
                    rel_archive, content_type, stored_fingerprint,
                ),
            )
        return digest, rel_archive

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.catalogue)
        db.row_factory = sqlite3.Row
        return db

    def _scan(self):
        with contextlib.closing(backfill._readonly_connection(self.catalogue)) as db:
            return backfill.scan_source_objects(
                db, self.archive,
                account_mode="LIVE",
                server="HFMarketsKE-Live2",
            )

    def test_dry_run_verifies_scope_and_does_not_write(self) -> None:
        data_a = self._csv_bytes(["field", "value"], [["run_id", "r1"]], bom=True)
        data_b = self._csv_bytes(["symbol", "bid", "ask"], [["XAUUSD", "4000", "4000.1"]])
        self._add_object("a", "manifest.csv", data_a)
        self._add_object("b", "quotes.csv", data_b)
        self._add_object(
            "demo", "manifest.csv", data_a,
            mode="DEMO", server="HFMarketsKE-Demo2",
        )

        before = self._connect()
        try:
            nulls_before = before.execute(
                "SELECT COUNT(*) FROM source_objects WHERE header_fingerprint IS NULL"
            ).fetchone()[0]
        finally:
            before.close()

        scan = self._scan()
        self.assertEqual(scan.errors, ())
        self.assertEqual(len(scan.objects), 2)
        self.assertEqual(scan.missing_count, 2)

        after = self._connect()
        try:
            nulls_after = after.execute(
                "SELECT COUNT(*) FROM source_objects WHERE header_fingerprint IS NULL"
            ).fetchone()[0]
        finally:
            after.close()
        self.assertEqual(nulls_after, nulls_before)

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = backfill.main([
                "--catalogue", str(self.catalogue),
                "--archive", str(self.archive),
                "--account-mode", "LIVE",
                "--server", "HFMarketsKE-Live2",
            ])
        self.assertEqual(result, 0)
        self.assertIn("HEADER_FP_DRY_RUN=PASS would_update=2", output.getvalue())

        unchanged = self._connect()
        try:
            self.assertEqual(
                unchanged.execute(
                    "SELECT COUNT(*) FROM source_objects WHERE header_fingerprint IS NULL"
                ).fetchone()[0],
                nulls_before,
            )
        finally:
            unchanged.close()

    def test_apply_updates_only_nulls_and_is_idempotent(self) -> None:
        data_a = self._csv_bytes(["field", "value"], [["run_id", "r1"]])
        data_b = self._csv_bytes(["symbol", "bid", "ask"], [["XAUUSD", "4000", "4000.1"]])
        fp_a = ac.header_fingerprint(["field", "value"])
        fp_b = ac.header_fingerprint(["symbol", "bid", "ask"])
        self._add_object("a", "manifest.csv", data_a)
        self._add_object("b", "quote_snapshots.csv", data_b, stored_fingerprint=fp_b)

        scan = self._scan()
        self.assertEqual(scan.errors, ())
        self.assertEqual(scan.missing_count, 1)
        updated, already = backfill.apply_scan_result(
            self.catalogue, self.archive, scan,
            account_mode="LIVE", server="HFMarketsKE-Live2",
        )
        self.assertEqual((updated, already), (1, 1))

        verify = self._scan()
        self.assertEqual(verify.errors, ())
        self.assertEqual(verify.missing_count, 0)
        self.assertEqual(verify.matching_count, 2)

        updated_again, already_again = backfill.apply_scan_result(
            self.catalogue, self.archive, verify,
            account_mode="LIVE", server="HFMarketsKE-Live2",
        )
        self.assertEqual((updated_again, already_again), (0, 2))

        db = self._connect()
        try:
            rows = db.execute(
                "SELECT source_object_id, header_fingerprint FROM source_objects "
                "WHERE source_object_id IN ('a','b') ORDER BY source_object_id"
            ).fetchall()
        finally:
            db.close()
        self.assertEqual(rows[0]["header_fingerprint"], ac.header_fingerprint(["field", "value"]))
        self.assertEqual(rows[1]["header_fingerprint"], ac.header_fingerprint(["symbol", "bid", "ask"]))

    def test_conflicting_non_null_fingerprint_blocks_every_update(self) -> None:
        good = self._csv_bytes(["field", "value"])
        other = self._csv_bytes(["symbol", "bid", "ask"])
        self._add_object("a", "manifest.csv", good)
        self._add_object(
            "b", "quotes.csv", other,
            stored_fingerprint="0" * 64,
        )

        scan = self._scan()
        self.assertEqual(len(scan.errors), 1)
        self.assertIn("header_fingerprint_conflict", scan.errors[0])
        with self.assertRaises(ValueError):
            backfill.apply_scan_result(
                self.catalogue, self.archive, scan,
                account_mode="LIVE", server="HFMarketsKE-Live2",
            )

        db = self._connect()
        try:
            value = db.execute(
                "SELECT header_fingerprint FROM source_objects WHERE source_object_id='a'"
            ).fetchone()[0]
        finally:
            db.close()
        self.assertIsNone(value)

    def test_missing_or_hash_mismatched_archive_blocks_all_updates(self) -> None:
        good = self._csv_bytes(["field", "value"])
        digest, rel = self._add_object("a", "manifest.csv", good)
        self._add_object(
            "b", "events.csv", good,
            archive_path="objects/missing.csv.gz",
            write_archive=False,
        )
        self._add_object("bad-hash", "symbols.csv", good)
        with contextlib.closing(sqlite3.connect(self.catalogue)) as db, db:
            db.execute(
                "UPDATE source_objects SET sha256=? WHERE source_object_id='bad-hash'",
                ("0" * 64,),
            )
        scan = self._scan()
        self.assertEqual(scan.missing_count, 1)
        self.assertEqual(len(scan.errors), 2)
        self.assertTrue(any("missing" in error.lower() for error in scan.errors))
        self.assertTrue(any("identity mismatch" in error.lower() for error in scan.errors))
        with self.assertRaises(ValueError):
            backfill.apply_scan_result(
                self.catalogue, self.archive, scan,
                account_mode="LIVE", server="HFMarketsKE-Live2",
            )
        db = self._connect()
        try:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM source_objects WHERE header_fingerprint IS NOT NULL").fetchone()[0],
                0,
            )
        finally:
            db.close()

    def test_corrupt_gzip_and_size_mismatch_are_rejected(self) -> None:
        data = self._csv_bytes(["field", "value"])
        self._add_object("bad-gzip", "a.csv", data)
        self._add_object("bad-size", "b.csv", data)
        with (self.archive / "objects/bad-gzip.csv.gz").open("wb") as stream:
            stream.write(b"not-a-gzip")
        with contextlib.closing(sqlite3.connect(self.catalogue)) as db, db:
            db.execute(
                "UPDATE source_objects SET original_size=original_size+1 "
                "WHERE source_object_id='bad-size'"
            )
        scan = self._scan()
        self.assertEqual(len(scan.errors), 2)
        self.assertEqual(scan.objects, ())

    def test_path_escape_and_symlink_are_rejected(self) -> None:
        data = self._csv_bytes(["field", "value"])
        self._add_object("escape", "a.csv", data, archive_path="../outside.gz", write_archive=False)
        self._add_object("link", "b.csv", data, archive_path="objects/link.csv.gz", write_archive=False)
        target = self.archive / "objects/real.csv.gz"
        target.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(target, "wb") as stream:
            stream.write(data)
        (self.archive / "objects/link.csv.gz").symlink_to(target)

        scan = self._scan()
        self.assertEqual(len(scan.errors), 2)
        self.assertEqual(scan.objects, ())

    def test_invalid_utf8_empty_and_duplicate_headers_fail_closed(self) -> None:
        fixtures = {
            "invalid": b"\xff\xfe\xfa",
            "empty": b"",
            "duplicate": self._csv_bytes(["field", "field"]),
        }
        for object_id, data in fixtures.items():
            self._add_object(object_id, f"{object_id}.csv", data)
        scan = self._scan()
        self.assertEqual(len(scan.errors), 3)
        self.assertEqual(scan.objects, ())

    def test_empty_scope_is_an_error(self) -> None:
        with contextlib.closing(self._connect()) as db:
            result = backfill.scan_source_objects(
                db, self.archive,
                account_mode="LIVE",
                server="wrong-server",
            )
        self.assertEqual(result.objects, ())
        self.assertEqual(len(result.errors), 1)
        self.assertIn("empty_scope", result.errors[0])

    def test_apply_rolls_back_when_a_later_object_conflicts(self) -> None:
        data = self._csv_bytes(["field", "value"])
        self._add_object("a", "a.csv", data)
        self._add_object("b", "b.csv", data)
        scan = self._scan()
        original = backfill.persist_source_object_header_fingerprint

        def fail_second(db, object_id, fingerprint):
            if object_id == "b":
                raise ac.ArchiveObjectConflict("injected concurrent conflict")
            return original(db, object_id, fingerprint)

        with mock.patch.object(
            backfill, "persist_source_object_header_fingerprint", side_effect=fail_second
        ):
            with self.assertRaises(ac.ArchiveObjectConflict):
                backfill.apply_scan_result(
                    self.catalogue, self.archive, scan,
                    account_mode="LIVE", server="HFMarketsKE-Live2",
                )

        db = self._connect()
        try:
            values = db.execute(
                "SELECT header_fingerprint FROM source_objects ORDER BY source_object_id"
            ).fetchall()
        finally:
            db.close()
        self.assertEqual([row[0] for row in values], [None, None])

    def test_new_source_object_after_preflight_aborts_complete_scope_apply(self) -> None:
        data = self._csv_bytes(["field", "value"])
        self._add_object("a", "a.csv", data)
        scan = self._scan()
        self._add_object("b", "b.csv", data)

        with self.assertRaises(ac.ArchiveObjectConflict):
            backfill.apply_scan_result(
                self.catalogue, self.archive, scan,
                account_mode="LIVE", server="HFMarketsKE-Live2",
            )

        db = self._connect()
        try:
            values = db.execute(
                "SELECT header_fingerprint FROM source_objects ORDER BY source_object_id"
            ).fetchall()
        finally:
            db.close()
        self.assertEqual([row[0] for row in values], [None, None])

    def test_catalogue_identity_change_after_preflight_aborts(self) -> None:
        data = self._csv_bytes(["field", "value"])
        self._add_object("a", "a.csv", data)
        scan = self._scan()
        with contextlib.closing(sqlite3.connect(self.catalogue)) as db, db:
            db.execute(
                "UPDATE source_objects SET archive_path='objects/changed.csv.gz' "
                "WHERE source_object_id='a'"
            )
        with self.assertRaises(ac.ArchiveObjectConflict):
            backfill.apply_scan_result(
                self.catalogue, self.archive, scan,
                account_mode="LIVE", server="HFMarketsKE-Live2",
            )

        db = self._connect()
        try:
            self.assertIsNone(
                db.execute(
                    "SELECT header_fingerprint FROM source_objects WHERE source_object_id='a'"
                ).fetchone()[0]
            )
        finally:
            db.close()

    def test_cli_apply_updates_and_independently_verifies(self) -> None:
        data = self._csv_bytes(["field", "value"], [["run_id", "r1"]], bom=True)
        self._add_object("a", "manifest.csv", data)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = backfill.main([
                "--catalogue", str(self.catalogue),
                "--archive", str(self.archive),
                "--account-mode", "LIVE",
                "--server", "HFMarketsKE-Live2",
                "--apply",
            ])
        self.assertEqual(result, 0)
        self.assertIn("HEADER_FP_APPLY=PASS updated=1", output.getvalue())
        self.assertIn("HEADER_FP_POST_VERIFY=PASS objects=1", output.getvalue())

    def test_cli_dry_run_and_verify_only_do_not_create_or_migrate_catalogue(self) -> None:
        data = self._csv_bytes(["field", "value"])
        fp = ac.header_fingerprint(["field", "value"])
        self._add_object("a", "a.csv", data, stored_fingerprint=fp)

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = backfill.main([
                "--catalogue", str(self.catalogue),
                "--archive", str(self.archive),
                "--account-mode", "LIVE",
                "--server", "HFMarketsKE-Live2",
                "--verify-only",
            ])
        self.assertEqual(result, 0)
        self.assertIn("HEADER_FP_VERIFY=PASS", output.getvalue())

        missing_catalogue = self.root / "does-not-exist.sqlite3"
        error_output = io.StringIO()
        with contextlib.redirect_stderr(error_output):
            result = backfill.main([
                "--catalogue", str(missing_catalogue),
                "--archive", str(self.archive),
                "--account-mode", "LIVE",
                "--server", "HFMarketsKE-Live2",
            ])
        self.assertEqual(result, 1)
        self.assertFalse(missing_catalogue.exists())


if __name__ == "__main__":
    unittest.main()
