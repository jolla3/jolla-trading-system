from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent
for item in (str(TOOL_DIR), str(TEST_DIR)):
    if item not in sys.path:
        sys.path.insert(0, item)

import archive_catalogue as catalogue
import publish_snapshots as publisher
import snapshot_reconciliation as reconciliation
from test_publish_snapshots import SNAPSHOT_ID, make_packet


class SnapshotReconciliationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-snapshot-reconcile-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.published_dir = self.root / "published"
        self.published_dir.mkdir()
        self.db_path = self.archive_root / "index.sqlite3"
        db = catalogue.connect_catalogue(self.db_path)
        db.close()
        self.validator = publisher.load_schema_validator(publisher.DEFAULT_SCHEMA_PATH)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def payload(self, snapshot_id: str = SNAPSHOT_ID, *, bid: float = 4000.0) -> bytes:
        packet = make_packet(snapshot_id)
        packet["quote"]["bid"] = bid
        return json.dumps(packet, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def write_published(self, payload: bytes, name: str | None = None) -> Path:
        packet = publisher._decode_json(payload, "test snapshot")
        path = self.published_dir / (name or f"{packet['snapshot_id']}.json")
        path.write_bytes(payload)
        return path

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def register(self, payload: bytes, snapshot_id: str | None = None) -> str:
        packet = publisher._decode_json(payload, "test snapshot")
        db = self.connect()
        try:
            object_id = catalogue.archive_published_snapshot(
                db, self.archive_root,
                snapshot_id=snapshot_id or packet["snapshot_id"],
                payload=payload,
                account_mode="real",
                server="HFMarketsKE-Live2",
                schema_version=publisher.SCHEMA_VERSION,
                run_id=None,
            )
            db.commit()
            return object_id
        finally:
            db.close()

    def archive_only(self, payload: bytes, *, digest_name: str | None = None) -> Path:
        digest = hashlib.sha256(payload).hexdigest()
        relative = (
            Path("snapshots") / "real" / "HFMarketsKE-Live2"
            / f"{digest_name or digest}.json.gz"
        )
        catalogue.publish_immutable_gzip(
            self.archive_root, relative, payload, expected_sha256=digest
        )
        return self.archive_root / relative

    def row_count(self) -> int:
        db = self.connect()
        try:
            return db.execute("SELECT COUNT(*) FROM snapshot_objects").fetchone()[0]
        finally:
            db.close()

    def run_audit(self, *, apply: bool = False) -> dict:
        return reconciliation.reconcile_snapshot_catalogue(
            self.archive_root, self.published_dir, apply=apply
        )

    def test_audit_missing_row_is_read_only_and_reports_identity(self) -> None:
        payload = self.payload()
        self.write_published(payload)
        before_db = hashlib.sha256(self.db_path.read_bytes()).hexdigest()
        before_archive = sorted(
            path.relative_to(self.archive_root).as_posix()
            for path in self.archive_root.rglob("*") if path.is_file()
        )

        report = self.run_audit()

        after_db = hashlib.sha256(self.db_path.read_bytes()).hexdigest()
        after_archive = sorted(
            path.relative_to(self.archive_root).as_posix()
            for path in self.archive_root.rglob("*") if path.is_file()
        )
        self.assertEqual(report["mode"], "AUDIT")
        self.assertEqual(report["status"], "ATTENTION_REQUIRED")
        self.assertEqual(report["snapshot_id_evaluations"][0]["status"], "CATALOGUE_ROW_MISSING")
        self.assertEqual(report["summary"]["validated_published_json"], 1)
        self.assertEqual(
            report["summary"]["validated_snapshot_capture_time_range"]["earliest_observed"],
            "2026-11-16T12:00:00",
        )
        self.assertEqual(before_db, after_db)
        self.assertEqual(before_archive, after_archive)
        self.assertEqual(self.row_count(), 0)

    def test_explicit_apply_registers_exact_published_bytes_and_is_idempotent(self) -> None:
        payload = self.payload()
        self.write_published(payload)

        first = self.run_audit(apply=True)
        second = self.run_audit(apply=True)

        self.assertEqual(first["mode"], "APPLY")
        self.assertEqual(first["status"], "CLEAR")
        self.assertEqual(first["summary"]["apply_succeeded"], 1)
        self.assertEqual(first["apply_results"][0]["status"], "APPLIED_OR_ALREADY_REGISTERED")
        self.assertEqual(second["status"], "CLEAR")
        self.assertEqual(second["summary"]["apply_attempts"], 0)
        self.assertEqual(self.row_count(), 1)
        db = self.connect()
        try:
            row = db.execute(
                "SELECT run_id, account_mode, server, sha256, original_size, schema_version "
                "FROM snapshot_objects"
            ).fetchone()
        finally:
            db.close()
        self.assertEqual(row, (
            None, "real", "HFMarketsKE-Live2",
            hashlib.sha256(payload).hexdigest(), len(payload), publisher.SCHEMA_VERSION,
        ))

    def test_valid_canonical_gzip_orphan_is_recovered_from_embedded_identity(self) -> None:
        payload = self.payload()
        archive = self.archive_only(payload)

        audit = self.run_audit()
        self.assertEqual(audit["snapshot_gzip_orphans"][0]["status"], "RECOVERABLE_GZIP_ORPHAN")
        self.assertEqual(audit["summary"]["recoverable_gzip_orphans"], 1)
        self.assertEqual(self.row_count(), 0)

        applied = self.run_audit(apply=True)
        self.assertEqual(applied["status"], "CLEAR")
        self.assertEqual(applied["summary"]["apply_succeeded"], 1)
        self.assertTrue(archive.is_file())
        self.assertEqual(self.row_count(), 1)

    def test_existing_valid_catalogue_row_is_verified(self) -> None:
        payload = self.payload()
        self.write_published(payload)
        self.register(payload)

        report = self.run_audit()

        self.assertEqual(report["status"], "CLEAR")
        self.assertEqual(report["snapshot_id_evaluations"][0]["status"], "CATALOGUED_AND_VERIFIED")

    def test_missing_archive_is_repaired_only_from_exact_published_payload(self) -> None:
        payload = self.payload()
        self.write_published(payload)
        self.register(payload)
        db = self.connect()
        try:
            archive_path = db.execute("SELECT archive_path FROM snapshot_objects").fetchone()[0]
        finally:
            db.close()
        archive = self.archive_root / archive_path
        archive.unlink()

        audit = self.run_audit()
        self.assertEqual(audit["snapshot_id_evaluations"][0]["status"], "ARCHIVE_MISSING_REPAIRABLE")
        applied = self.run_audit(apply=True)
        self.assertEqual(applied["status"], "CLEAR")
        self.assertTrue(archive.is_file())
        db = self.connect()
        try:
            findings = {
                row[0] for row in db.execute(
                    "SELECT finding_code FROM archive_integrity_findings WHERE object_id IS NOT NULL"
                )
            }
        finally:
            db.close()
        self.assertIn("ARCHIVE_REPAIRED", findings)

    def test_corrupt_existing_archive_is_blocked_and_never_overwritten(self) -> None:
        payload = self.payload()
        self.write_published(payload)
        self.register(payload)
        db = self.connect()
        try:
            archive_path = db.execute("SELECT archive_path FROM snapshot_objects").fetchone()[0]
        finally:
            db.close()
        archive = self.archive_root / archive_path
        corrupt = b"DO NOT OVERWRITE CORRUPT EVIDENCE"
        archive.write_bytes(corrupt)

        report = self.run_audit(apply=True)

        self.assertEqual(report["snapshot_id_evaluations"][0]["status"], "ARCHIVE_CORRUPT_BLOCKED")
        self.assertEqual(report["summary"]["apply_attempts"], 0)
        self.assertEqual(archive.read_bytes(), corrupt)
        self.assertEqual(self.row_count(), 1)

    def test_invalid_gzip_orphan_remains_unregistered(self) -> None:
        relative = Path("snapshots/real/HFMarketsKE-Live2") / (("a" * 64) + ".json.gz")
        path = self.archive_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"not gzip")

        report = self.run_audit(apply=True)

        self.assertEqual(report["snapshot_gzip_orphans"][0]["status"], "UNIDENTIFIABLE_GZIP_ORPHAN")
        self.assertEqual(report["summary"]["apply_attempts"], 0)
        self.assertEqual(self.row_count(), 0)
        self.assertEqual(path.read_bytes(), b"not gzip")

    def test_gzip_path_hash_mismatch_is_not_recoverable(self) -> None:
        payload = self.payload()
        wrong_hash = "0" * 64
        path = self.archive_only(payload, digest_name=wrong_hash)

        report = self.run_audit()

        self.assertEqual(report["snapshot_gzip_orphans"][0]["status"], "UNIDENTIFIABLE_GZIP_ORPHAN")
        self.assertIn("ARCHIVE_SHA256_MISMATCH", report["snapshot_gzip_orphans"][0]["reason"])
        self.assertEqual(self.row_count(), 0)
        self.assertTrue(path.is_file())

    def test_duplicate_json_keys_are_rejected_without_registration(self) -> None:
        (self.published_dir / f"{SNAPSHOT_ID}.json").write_bytes(
            b'{"snapshot_id":"a","snapshot_id":"b"}'
        )

        report = self.run_audit(apply=True)

        self.assertEqual(report["published_files"][0]["status"], "INVALID_PUBLISHED_JSON")
        self.assertEqual(report["summary"]["apply_attempts"], 0)
        self.assertEqual(self.row_count(), 0)

    def test_published_filename_must_match_embedded_snapshot_id(self) -> None:
        self.write_published(self.payload(), name="wrong-name.json")

        report = self.run_audit()

        self.assertEqual(report["published_files"][0]["status"], "INVALID_PUBLISHED_JSON")
        self.assertIn("filename does not match", report["published_files"][0]["reason"])
        self.assertEqual(self.row_count(), 0)

    def test_wrong_server_packet_is_rejected(self) -> None:
        packet = make_packet()
        packet["instrument"]["server"] = "Other-Server"
        payload = json.dumps(packet, separators=(",", ":")).encode()
        self.write_published(payload)

        report = self.run_audit()

        self.assertEqual(report["published_files"][0]["status"], "INVALID_PUBLISHED_JSON")
        self.assertEqual(self.row_count(), 0)

    def test_conflicting_catalogue_rows_for_one_snapshot_id_are_blocked(self) -> None:
        payload = self.payload()
        self.write_published(payload)
        self.register(payload)
        db = self.connect()
        try:
            conflicting_hash = "f" * 64
            conflicting_id = reconciliation._expected_object_id(SNAPSHOT_ID, conflicting_hash)
            db.execute(
                """
                INSERT INTO snapshot_objects
                (snapshot_object_id, snapshot_id, run_id, account_mode, server, sha256,
                 original_size, archive_path, schema_version, published_utc)
                VALUES (?, ?, NULL, 'real', 'HFMarketsKE-Live2', ?, 1,
                        'snapshots/real/HFMarketsKE-Live2/ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff.json.gz',
                        ?, '2026-11-17T00:00:00Z')
                """,
                (conflicting_id, SNAPSHOT_ID, conflicting_hash, publisher.SCHEMA_VERSION),
            )
            db.commit()
        finally:
            db.close()

        report = self.run_audit(apply=True)

        self.assertEqual(report["snapshot_id_evaluations"][0]["status"], "CATALOGUE_IDENTITY_CONFLICT")
        self.assertEqual(report["summary"]["apply_attempts"], 0)
        self.assertEqual(self.row_count(), 2)

    def test_catalogue_only_row_requires_valid_embedded_snapshot(self) -> None:
        payload = b'{"not":"a snapshot"}'
        snapshot_id = "catalogue-only-invalid"
        digest = hashlib.sha256(payload).hexdigest()
        relative = Path("snapshots/real/HFMarketsKE-Live2") / f"{digest}.json.gz"
        catalogue.publish_immutable_gzip(self.archive_root, relative, payload, expected_sha256=digest)
        db = self.connect()
        try:
            object_id = reconciliation._expected_object_id(snapshot_id, digest)
            db.execute(
                """
                INSERT INTO snapshot_objects
                (snapshot_object_id, snapshot_id, run_id, account_mode, server, sha256,
                 original_size, archive_path, schema_version, published_utc)
                VALUES (?, ?, NULL, 'real', 'HFMarketsKE-Live2', ?, ?, ?, ?, '2026-11-17T00:00:00Z')
                """,
                (
                    object_id, snapshot_id, digest, len(payload), relative.as_posix(),
                    publisher.SCHEMA_VERSION,
                ),
            )
            db.commit()
        finally:
            db.close()

        report = self.run_audit()

        self.assertEqual(
            report["catalogued_objects_without_directory_identity"][0]["status"],
            "CATALOGUE_ARCHIVE_CORRUPT",
        )
        self.assertEqual(
            report["catalogued_objects_without_directory_identity"][0]["reason_code"],
            "ARCHIVE_CONTENT_INVALID",
        )
        self.assertIn(
            "ARCHIVE_CONTENT_INVALID",
            report["catalogued_objects_without_directory_identity"][0]["reason"],
        )

    def test_catalogue_only_valid_archive_is_schema_and_identity_verified(self) -> None:
        payload = self.payload()
        self.register(payload)

        report = self.run_audit()

        self.assertEqual(report["status"], "CLEAR")
        self.assertEqual(
            report["catalogued_objects_without_directory_identity"][0]["status"],
            "CATALOGUED_ARCHIVE_ONLY_VERIFIED",
        )
        self.assertEqual(report["summary"]["catalogued_and_verified"], 1)
        self.assertEqual(
            report["summary"]["validated_snapshot_capture_time_range"]["earliest_observed"],
            "2026-11-16T12:00:00",
        )

    def test_empty_catalogue_and_published_directory_report_no_snapshot_evidence(self) -> None:
        report = self.run_audit()
        self.assertEqual(report["status"], "NO_SNAPSHOT_EVIDENCE")
        self.assertEqual(report["summary"]["published_json_files"], 0)
        self.assertEqual(report["summary"]["catalogue_rows"], 0)

    def test_missing_catalogue_schema_is_not_migrated_in_audit_or_apply(self) -> None:
        self.db_path.unlink()
        db = sqlite3.connect(self.db_path)
        try:
            db.execute("CREATE TABLE sentinel (value TEXT NOT NULL)")
            db.execute("INSERT INTO sentinel VALUES ('preserve')")
            db.commit()
        finally:
            db.close()
        before = hashlib.sha256(self.db_path.read_bytes()).hexdigest()

        with self.assertRaises(reconciliation.ReconciliationError):
            self.run_audit()
        with self.assertRaises(reconciliation.ReconciliationError):
            reconciliation._open_catalogue_for_apply(self.db_path)

        after = hashlib.sha256(self.db_path.read_bytes()).hexdigest()
        self.assertEqual(before, after)
        db = sqlite3.connect(self.db_path)
        try:
            tables = {
                row[0] for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            self.assertEqual(tables, {"sentinel"})
            self.assertEqual(db.execute("SELECT value FROM sentinel").fetchone()[0], "preserve")
        finally:
            db.close()

    def test_missing_catalogue_database_is_not_created(self) -> None:
        path = self.archive_root / "index.sqlite3"
        path.unlink()

        with self.assertRaises(reconciliation.ReconciliationError):
            self.run_audit()

        self.assertFalse(path.exists())

    def test_nonfinite_json_values_are_rejected(self) -> None:
        (self.published_dir / f"{SNAPSHOT_ID}.json").write_bytes(
            b'{"snapshot_id":"XAUUSD_20261116_1200_12345","value":NaN}'
        )

        report = self.run_audit()

        self.assertEqual(report["published_files"][0]["status"], "INVALID_PUBLISHED_JSON")
        self.assertIn("non-standard JSON numeric constant", report["published_files"][0]["reason"])
        self.assertEqual(self.row_count(), 0)

    def test_schema_invalid_published_packet_is_rejected(self) -> None:
        (self.published_dir / f"{SNAPSHOT_ID}.json").write_bytes(b"{}")

        report = self.run_audit()

        self.assertEqual(report["published_files"][0]["status"], "INVALID_PUBLISHED_JSON")
        self.assertEqual(self.row_count(), 0)

    def test_wrong_symbol_packet_is_rejected(self) -> None:
        packet = make_packet()
        packet["instrument"]["symbol"] = "XAUUSD247"
        payload = json.dumps(packet, separators=(",", ":")).encode()
        self.write_published(payload)

        report = self.run_audit()

        self.assertEqual(report["published_files"][0]["status"], "INVALID_PUBLISHED_JSON")
        self.assertEqual(self.row_count(), 0)

    def test_catalogued_archive_symlink_is_blocked_without_following(self) -> None:
        payload = self.payload()
        self.write_published(payload)
        self.register(payload)
        db = self.connect()
        try:
            archive_path = db.execute("SELECT archive_path FROM snapshot_objects").fetchone()[0]
        finally:
            db.close()
        archive = self.archive_root / archive_path
        outside = self.root / "outside.gz"
        outside.write_bytes(archive.read_bytes())
        archive.unlink()
        archive.symlink_to(outside)

        report = self.run_audit()

        self.assertEqual(
            report["snapshot_id_evaluations"][0]["status"],
            "ARCHIVE_CORRUPT_BLOCKED",
        )
        self.assertIn(
            "unsafe/unavailable catalogue archive path",
            report["snapshot_id_evaluations"][0]["reason"],
        )
        self.assertEqual(self.row_count(), 1)
        self.assertTrue(outside.is_file())

    def test_noncanonical_gzip_file_in_snapshot_archive_directory_is_reported(self) -> None:
        directory = self.archive_root / "snapshots" / "real" / "HFMarketsKE-Live2"
        directory.mkdir(parents=True)
        path = directory / "mystery.gz"
        path.write_bytes(b"not a recognized snapshot object")

        report = self.run_audit()

        self.assertEqual(report["snapshot_gzip_orphans"][0]["status"], "UNIDENTIFIABLE_GZIP_ORPHAN")
        self.assertEqual(
            report["snapshot_gzip_orphans"][0]["reason"],
            "NON_CANONICAL_SNAPSHOT_ARCHIVE_NAME",
        )

    def test_publisher_lock_serializes_audit(self) -> None:
        lock = publisher._publisher_lock(self.published_dir)
        lock.__enter__()
        try:
            with self.assertRaises(reconciliation.ReconciliationError):
                self.run_audit()
        finally:
            lock.__exit__(None, None, None)

    def test_catalogue_only_duplicate_snapshot_ids_are_conflicts(self) -> None:
        first = self.payload(bid=4000.0)
        second = self.payload(bid=4000.01)
        first_id = publisher._decode_json(first, "first")["snapshot_id"]
        first_digest = hashlib.sha256(first).hexdigest()
        second_digest = hashlib.sha256(second).hexdigest()
        first_path = Path("snapshots/real/HFMarketsKE-Live2") / f"{first_digest}.json.gz"
        second_path = Path("snapshots/real/HFMarketsKE-Live2") / f"{second_digest}.json.gz"
        catalogue.publish_immutable_gzip(
            self.archive_root, first_path, first, expected_sha256=first_digest
        )
        catalogue.publish_immutable_gzip(
            self.archive_root, second_path, second, expected_sha256=second_digest
        )
        db = self.connect()
        try:
            for payload, digest, path in (
                (first, first_digest, first_path),
                (second, second_digest, second_path),
            ):
                db.execute(
                    """
                    INSERT INTO snapshot_objects
                    (snapshot_object_id, snapshot_id, run_id, account_mode, server, sha256,
                     original_size, archive_path, schema_version, published_utc)
                    VALUES (?, ?, NULL, 'real', 'HFMarketsKE-Live2', ?, ?, ?, ?, '2026-11-17T00:00:00Z')
                    """,
                    (
                        reconciliation._expected_object_id(first_id, digest),
                        first_id, digest, len(payload), path.as_posix(), publisher.SCHEMA_VERSION,
                    ),
                )
            db.commit()
        finally:
            db.close()

        report = self.run_audit()

        records = report["catalogued_objects_without_directory_identity"]
        self.assertEqual(len(records), 2)
        self.assertTrue(all(item["status"] == "CATALOGUE_IDENTITY_CONFLICT" for item in records))
        self.assertEqual(report["status"], "ATTENTION_REQUIRED")

    def test_apply_never_creates_missing_database(self) -> None:
        path = self.archive_root / "index.sqlite3"
        path.unlink()

        with self.assertRaises(reconciliation.ReconciliationError):
            reconciliation._open_catalogue_for_apply(path)

        self.assertFalse(path.exists())

    def test_symlinked_canonical_archive_directory_requires_attention(self) -> None:
        outside = self.root / "outside-snapshots"
        outside.mkdir()
        canonical_parent = self.archive_root / "snapshots" / "real"
        canonical_parent.mkdir(parents=True)
        (canonical_parent / "HFMarketsKE-Live2").symlink_to(outside, target_is_directory=True)

        report = self.run_audit()

        statuses = [item["status"] for item in report["snapshot_gzip_orphans"]]
        self.assertIn("SNAPSHOT_ARCHIVE_DIRECTORY_UNAVAILABLE", statuses)
        self.assertEqual(report["status"], "ATTENTION_REQUIRED")

    def test_published_snapshot_symlink_is_never_followed(self) -> None:
        outside = self.root / "outside.json"
        outside.write_bytes(self.payload())
        (self.published_dir / f"{SNAPSHOT_ID}.json").symlink_to(outside)

        report = self.run_audit()

        self.assertEqual(report["published_files"][0]["status"], "INVALID_PUBLISHED_JSON")
        self.assertEqual(report["published_files"][0]["reason"], "SYMLINK_NOT_ALLOWED")
        self.assertEqual(self.row_count(), 0)

    def test_catalogue_only_valid_archive_is_schema_and_identity_verified(self) -> None:
        payload = self.payload()
        self.register(payload)

        report = self.run_audit()

        self.assertEqual(report["status"], "CLEAR")
        self.assertEqual(
            report["catalogued_objects_without_directory_identity"][0]["status"],
            "CATALOGUED_ARCHIVE_ONLY_VERIFIED",
        )

    def test_one_blocked_identity_does_not_prevent_another_from_committing(self) -> None:
        good_id = "XAUUSD_20261116_1200_good"
        bad_id = "XAUUSD_20261116_1200_bad"
        good_payload = self.payload(good_id)
        bad_payload = self.payload(bad_id)
        self.write_published(good_payload)
        self.write_published(bad_payload)
        self.archive_only(bad_payload)
        bad_archive = self.archive_root / "snapshots" / "real" / "HFMarketsKE-Live2" / (
            hashlib.sha256(bad_payload).hexdigest() + ".json.gz"
        )
        bad_archive.write_bytes(b"corrupt existing archive")

        report = self.run_audit(apply=True)

        self.assertEqual(report["status"], "ATTENTION_REQUIRED")
        self.assertEqual(report["summary"]["apply_attempts"], 1)
        self.assertEqual(report["summary"]["apply_succeeded"], 1)
        self.assertEqual(self.row_count(), 1)
        self.assertEqual(bad_archive.read_bytes(), b"corrupt existing archive")
        db = self.connect()
        try:
            ids = {row[0] for row in db.execute("SELECT snapshot_id FROM snapshot_objects")}
        finally:
            db.close()
        self.assertEqual(ids, {good_id})

    def test_published_payload_changed_after_audit_is_not_applied(self) -> None:
        original = self.payload()
        path = self.write_published(original)
        identity = reconciliation._validate_identity(
            original,
            source_kind="published_json",
            source_path=path.name,
            validate_schema=self.validator,
        )
        changed = self.payload(bid=4000.02)
        path.write_bytes(changed)

        applied = reconciliation._apply_identities(
            self.archive_root,
            self.published_dir,
            self.db_path,
            [identity],
            self.validator,
        )

        self.assertEqual(applied[0]["status"], "APPLY_BLOCKED")
        self.assertIn("changed after audit", applied[0]["reason"])
        self.assertEqual(self.row_count(), 0)

    def test_identity_metadata_does_not_retain_full_payload_bytes(self) -> None:
        identity = reconciliation._validate_identity(
            self.payload(),
            source_kind="published_json",
            source_path=f"{SNAPSHOT_ID}.json",
            validate_schema=self.validator,
        )
        self.assertFalse(hasattr(identity, "payload"))
        self.assertEqual(identity.original_size, len(self.payload()))

    def test_published_directory_scan_limit_fails_closed(self) -> None:
        old_limit = reconciliation.MAX_PUBLISHED_JSON_FILES
        reconciliation.MAX_PUBLISHED_JSON_FILES = 1
        try:
            (self.published_dir / "one.json").write_bytes(b"{}")
            (self.published_dir / "two.json").write_bytes(b"{}")
            with self.assertRaisesRegex(
                reconciliation.ReconciliationError,
                "more than 1 entries",
            ):
                self.run_audit()
        finally:
            reconciliation.MAX_PUBLISHED_JSON_FILES = old_limit

    def test_snapshot_gzip_directory_scan_limit_fails_closed(self) -> None:
        old_limit = reconciliation.MAX_SNAPSHOT_GZIP_FILES
        reconciliation.MAX_SNAPSHOT_GZIP_FILES = 1
        directory = self.archive_root / "snapshots" / "real" / "HFMarketsKE-Live2"
        directory.mkdir(parents=True)
        try:
            (directory / "one.gz").write_bytes(b"x")
            (directory / "two.gz").write_bytes(b"x")
            with self.assertRaisesRegex(
                reconciliation.ReconciliationError,
                "more than 1 entries",
            ):
                self.run_audit()
        finally:
            reconciliation.MAX_SNAPSHOT_GZIP_FILES = old_limit

    def test_apply_reloads_and_revalidates_gzip_orphan_bytes(self) -> None:
        payload = self.payload()
        archive = self.archive_only(payload)
        identity = reconciliation._validate_identity(
            payload,
            source_kind="snapshot_gzip_orphan",
            source_path=archive.relative_to(self.archive_root).as_posix(),
            validate_schema=self.validator,
        )
        archive.write_bytes(b"corrupt after audit")

        results = reconciliation._apply_identities(
            self.archive_root,
            self.published_dir,
            self.db_path,
            [identity],
            self.validator,
        )

        self.assertEqual(results[0]["status"], "APPLY_BLOCKED")
        self.assertIn("failed verification after audit", results[0]["reason"])
        self.assertEqual(self.row_count(), 0)


if __name__ == "__main__":
    unittest.main()
