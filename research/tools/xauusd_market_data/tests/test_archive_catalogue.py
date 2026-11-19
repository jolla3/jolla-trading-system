#!/usr/bin/env python3
"""Tests for SQLite archive/catalogue hardening."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archive_catalogue as ac
import ingest


class ArchiveCatalogueTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.db_path = self.archive / "index.sqlite3"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _connect(self) -> sqlite3.Connection:
        return ac.connect_catalogue(self.db_path)

    def _write_events(self, path: Path, rows: list[list[str]]) -> bytes:
        headers = [
            "capture_server_time_calculated",
            "last_quote_server_time",
            "capture_gmt_time",
            "poll_sequence",
            "code",
            "symbol",
            "detail",
        ]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(headers)
            w.writerows(rows)
        return path.read_bytes()

    def test_fresh_migration_idempotent(self) -> None:
        db = self._connect()
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for expected in (
            "source_objects", "source_file_observations", "source_path_heads",
            "quality_event_occurrences", "quality_event_recovery_gaps",
            "quality_assessments", "snapshot_objects", "archive_integrity_findings",
            "catalogue_schema_migrations", "runs", "chunks", "quality_events",
        ):
            self.assertIn(expected, tables)
        ac.apply_hardening_migration(db)
        count = db.execute(
            "SELECT COUNT(*) FROM catalogue_schema_migrations WHERE migration_id=?",
            (ac.SCHEMA_MIGRATION_ID,),
        ).fetchone()[0]
        self.assertEqual(count, 1)
        db.close()

    def test_existing_database_migration_bootstrap_no_fabricated_transitions(self) -> None:
        """Bootstrap must use MIGRATION_BOOTSTRAP only; never invent A→B sequences."""
        conn = sqlite3.connect(self.db_path)
        conn.executescript(
            """
            CREATE TABLE runs (
                run_id TEXT PRIMARY KEY, source_path TEXT NOT NULL,
                account_mode TEXT, server TEXT, broker_company TEXT,
                account_currency TEXT, collector_version TEXT, run_status TEXT,
                first_seen_utc TEXT NOT NULL, last_ingested_utc TEXT NOT NULL
            );
            CREATE TABLE chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL, relative_path TEXT NOT NULL, sha256 TEXT NOT NULL,
                original_size INTEGER NOT NULL, archive_path TEXT NOT NULL,
                row_count INTEGER, validation_status TEXT NOT NULL, ingested_utc TEXT NOT NULL,
                UNIQUE(run_id, relative_path, sha256)
            );
            """
        )
        conn.execute(
            "INSERT INTO runs VALUES ('LIVE|S|r1','/x','LIVE','S',NULL,NULL,'1.05','ok','t','t')"
        )
        # Two hashes for same path — ordering unknown
        conn.execute(
            "INSERT INTO chunks (run_id,relative_path,sha256,original_size,archive_path,row_count,validation_status,ingested_utc) "
            "VALUES ('LIVE|S|r1','events.csv','aaa',10,'runs/a.gz',2,'valid','t')"
        )
        conn.execute(
            "INSERT INTO chunks (run_id,relative_path,sha256,original_size,archive_path,row_count,validation_status,ingested_utc) "
            "VALUES ('LIVE|S|r1','events.csv','bbb',20,'runs/b.gz',3,'valid','t')"
        )
        conn.commit()
        conn.close()

        db = self._connect()
        # Both objects registered
        objs = db.execute(
            "SELECT sha256 FROM source_objects WHERE relative_path='events.csv' ORDER BY sha256"
        ).fetchall()
        self.assertEqual([r[0] for r in objs], ["aaa", "bbb"])
        # Exactly one observation, labelled bootstrap
        obs = db.execute(
            "SELECT relationship, notes FROM source_file_observations"
        ).fetchall()
        self.assertEqual(len(obs), 1)
        self.assertEqual(obs[0][0], ac.RELATIONSHIP_MIGRATION_BOOTSTRAP)
        self.assertIn("transition ordering unknown", obs[0][1])
        self.assertIn("distinct_hashes_for_path=2", obs[0][1])
        # Head is the later-inserted chunk (bbb)
        head = db.execute("SELECT head_sha256 FROM source_path_heads").fetchone()
        self.assertEqual(head[0], "bbb")
        db.close()

    def test_first_seen_and_unchanged(self) -> None:
        db = self._connect()
        plan1 = ac.plan_source_observation(
            db, run_id="r1", relative_path="events.csv",
            observed_sha256="h1", observed_size=100,
        )
        self.assertEqual(plan1.relationship, ac.RELATIONSHIP_FIRST_SEEN)
        ac.commit_source_observation(
            db, plan1, run_id="r1", relative_path="events.csv",
            observed_sha256="h1", observed_size=100, archive_path="a.gz",
        )
        plan2 = ac.plan_source_observation(
            db, run_id="r1", relative_path="events.csv",
            observed_sha256="h1", observed_size=100,
        )
        self.assertEqual(plan2.relationship, ac.RELATIONSHIP_UNCHANGED)
        self.assertFalse(plan2.is_new_head)
        count = db.execute("SELECT COUNT(*) FROM source_file_observations").fetchone()[0]
        self.assertEqual(count, 1)
        db.close()

    def test_commit_source_observation_persists_header_fingerprint(self) -> None:
        db = self._connect()
        headers = ["field", "value"]
        fingerprint = ac.header_fingerprint(headers)
        plan = ac.plan_source_observation(
            db, run_id="r1", relative_path="manifest.csv",
            observed_sha256="a" * 64, observed_size=100,
        )
        soid = ac.commit_source_observation(
            db, plan, run_id="r1", relative_path="manifest.csv",
            observed_sha256="a" * 64, observed_size=100,
            archive_path="manifest.csv.gz", header_fp=fingerprint,
        )
        stored = db.execute(
            "SELECT header_fingerprint FROM source_objects WHERE source_object_id=?",
            (soid,),
        ).fetchone()[0]
        self.assertEqual(stored, fingerprint)
        db.close()

    def test_unchanged_observation_backfills_null_without_new_observation(self) -> None:
        db = self._connect()
        plan1 = ac.plan_source_observation(
            db, run_id="r1", relative_path="manifest.csv",
            observed_sha256="b" * 64, observed_size=100,
        )
        soid = ac.commit_source_observation(
            db, plan1, run_id="r1", relative_path="manifest.csv",
            observed_sha256="b" * 64, observed_size=100,
            archive_path="manifest.csv.gz",
        )
        before_count = db.execute(
            "SELECT COUNT(*) FROM source_file_observations"
        ).fetchone()[0]
        before_generation = ac.load_head(db, "r1", "manifest.csv")["observation_count"]

        plan2 = ac.plan_source_observation(
            db, run_id="r1", relative_path="manifest.csv",
            observed_sha256="b" * 64, observed_size=100,
        )
        self.assertEqual(plan2.relationship, ac.RELATIONSHIP_UNCHANGED)
        fingerprint = ac.header_fingerprint(["field", "value"])
        same_id = ac.commit_source_observation(
            db, plan2, run_id="r1", relative_path="manifest.csv",
            observed_sha256="b" * 64, observed_size=100,
            archive_path="manifest.csv.gz", header_fp=fingerprint,
        )
        self.assertEqual(same_id, soid)
        self.assertEqual(
            db.execute(
                "SELECT header_fingerprint FROM source_objects WHERE source_object_id=?",
                (soid,),
            ).fetchone()[0],
            fingerprint,
        )
        self.assertEqual(
            db.execute("SELECT COUNT(*) FROM source_file_observations").fetchone()[0],
            before_count,
        )
        self.assertEqual(
            ac.load_head(db, "r1", "manifest.csv")["observation_count"],
            before_generation,
        )
        db.close()

    def test_conflicting_non_null_header_fingerprint_is_not_overwritten(self) -> None:
        db = self._connect()
        first = ac.header_fingerprint(["field", "value"])
        conflict = ac.header_fingerprint(["field", "other"])
        plan1 = ac.plan_source_observation(
            db, run_id="r1", relative_path="manifest.csv",
            observed_sha256="c" * 64, observed_size=100,
        )
        soid = ac.commit_source_observation(
            db, plan1, run_id="r1", relative_path="manifest.csv",
            observed_sha256="c" * 64, observed_size=100,
            archive_path="manifest.csv.gz", header_fp=first,
        )
        plan2 = ac.plan_source_observation(
            db, run_id="r1", relative_path="manifest.csv",
            observed_sha256="c" * 64, observed_size=100,
        )
        with self.assertRaises(ac.ArchiveObjectConflict):
            ac.commit_source_observation(
                db, plan2, run_id="r1", relative_path="manifest.csv",
                observed_sha256="c" * 64, observed_size=100,
                archive_path="manifest.csv.gz", header_fp=conflict,
            )
        stored = db.execute(
            "SELECT header_fingerprint FROM source_objects WHERE source_object_id=?",
            (soid,),
        ).fetchone()[0]
        self.assertEqual(stored, first)
        db.close()

    def test_commit_source_observation_rejects_conflicting_archive_identity(self) -> None:
        db = self._connect()
        digest = "d" * 64
        plan1 = ac.plan_source_observation(
            db, run_id="r1", relative_path="manifest.csv",
            observed_sha256=digest, observed_size=100,
        )
        soid = ac.commit_source_observation(
            db, plan1, run_id="r1", relative_path="manifest.csv",
            observed_sha256=digest, observed_size=100,
            archive_path="original.gz",
        )
        db.execute(
            "DELETE FROM source_path_heads WHERE run_id=? AND relative_path=?",
            ("r1", "manifest.csv"),
        )
        plan2 = ac.plan_source_observation(
            db, run_id="r1", relative_path="manifest.csv",
            observed_sha256=digest, observed_size=100,
        )
        with self.assertRaises(ac.ArchiveObjectConflict):
            ac.commit_source_observation(
                db, plan2, run_id="r1", relative_path="manifest.csv",
                observed_sha256=digest, observed_size=100,
                archive_path="different.gz",
                header_fp=ac.header_fingerprint(["field", "value"]),
            )
        stored = db.execute(
            "SELECT archive_path, header_fingerprint FROM source_objects WHERE source_object_id=?",
            (soid,),
        ).fetchone()
        self.assertEqual(stored[0], "original.gz")
        self.assertIsNone(stored[1])
        db.close()

    def test_a_b_a_reversion(self) -> None:
        db = self._connect()
        for sha, size in [("A", 10), ("B", 20), ("A", 10)]:
            plan = ac.plan_source_observation(
                db, run_id="r1", relative_path="f.csv",
                observed_sha256=sha, observed_size=size,
            )
            ac.commit_source_observation(
                db, plan, run_id="r1", relative_path="f.csv",
                observed_sha256=sha, observed_size=size, archive_path=f"{sha}.gz",
            )
        rows = db.execute(
            "SELECT relationship FROM source_file_observations ORDER BY id"
        ).fetchall()
        self.assertEqual(
            [r[0] for r in rows],
            [ac.RELATIONSHIP_FIRST_SEEN, ac.RELATIONSHIP_PREFIX_UNKNOWN, ac.RELATIONSHIP_REVERSION],
        )
        head = ac.load_head(db, "r1", "f.csv")
        self.assertEqual(head["head_sha256"], "A")
        db.close()

    def test_append_only_suffix_events(self) -> None:
        db = self._connect()
        p = self.root / "events.csv"
        identical_row = ["t1", "q1", "g1", "1", "CODE", "XAUUSD", "same"]
        data1 = self._write_events(p, [identical_row])
        sha1 = hashlib.sha256(data1).hexdigest()
        plan = ac.plan_source_observation(
            db, run_id="r1", relative_path="events.csv",
            observed_sha256=sha1, observed_size=len(data1),
        )
        soid1 = ac.commit_source_observation(
            db, plan, run_id="r1", relative_path="events.csv",
            observed_sha256=sha1, observed_size=len(data1), archive_path="e1.gz",
        )
        n1, c1 = ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id=soid1, source_sha256=sha1, data=data1,
        )
        self.assertEqual(n1, 1)
        self.assertEqual(c1, 0)

        data2 = self._write_events(p, [identical_row, identical_row])
        sha2 = hashlib.sha256(data2).hexdigest()
        plan2 = ac.plan_source_observation(
            db, run_id="r1", relative_path="events.csv",
            observed_sha256=sha2, observed_size=len(data2),
            previous_bytes=data1, observed_bytes=data2,
        )
        self.assertEqual(plan2.relationship, ac.RELATIONSHIP_APPEND_ONLY)
        soid2 = ac.commit_source_observation(
            db, plan2, run_id="r1", relative_path="events.csv",
            observed_sha256=sha2, observed_size=len(data2), archive_path="e2.gz",
        )
        n2, c2 = ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id=soid2, source_sha256=sha2, data=data2,
            minimum_new_record_number=3,
        )
        self.assertEqual(n2, 1)
        self.assertEqual(c2, 0)
        total = db.execute("SELECT COUNT(*) FROM quality_event_occurrences").fetchone()[0]
        self.assertEqual(total, 2)
        fps = db.execute(
            "SELECT source_record_number, row_fingerprint FROM quality_event_occurrences "
            "ORDER BY source_record_number"
        ).fetchall()
        self.assertEqual(fps[0][0], 2)
        self.assertEqual(fps[1][0], 3)
        self.assertEqual(fps[0][1], fps[1][1])
        db.close()

    def test_identical_occurrences_preserved(self) -> None:
        db = self._connect()
        data = self._write_events(
            self.root / "events.csv",
            [
                ["t", "q", "g", "1", "C", "XAUUSD", "same"],
                ["t", "q", "g", "1", "C", "XAUUSD", "same"],
            ],
        )
        n, conf = ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id="oid", source_sha256="s", data=data,
        )
        self.assertEqual(n, 2)
        self.assertEqual(conf, 0)
        db.close()

    def test_shrink_detection(self) -> None:
        db = self._connect()
        plan = ac.plan_source_observation(
            db, run_id="r1", relative_path="f.csv",
            observed_sha256="big", observed_size=100,
        )
        ac.commit_source_observation(
            db, plan, run_id="r1", relative_path="f.csv",
            observed_sha256="big", observed_size=100, archive_path="b.gz",
        )
        plan2 = ac.plan_source_observation(
            db, run_id="r1", relative_path="f.csv",
            observed_sha256="small", observed_size=40,
        )
        self.assertEqual(plan2.relationship, ac.RELATIONSHIP_SHRUNK)
        db.close()

    def test_publish_gzip_idempotent_and_crash(self) -> None:
        data = b"hello-evidence"
        rel = "runs/LIVE/s/r1/events.csv.abc123.gz"
        sha, size, out = ac.publish_immutable_gzip(self.archive, rel, data)
        self.assertEqual(sha, hashlib.sha256(data).hexdigest())
        sha2, size2, out2 = ac.publish_immutable_gzip(self.archive, rel, data)
        self.assertEqual(sha, sha2)
        with self.assertRaises(ac.ArchiveObjectConflict):
            ac.publish_immutable_gzip(self.archive, rel, b"different")
        rel2 = "runs/LIVE/s/r1/other.csv.def456.gz"
        with self.assertRaises(ac.CatalogueCrash):
            ac.publish_immutable_gzip(self.archive, rel2, data, crash_point="before_rename")
        temps = list(self.archive.rglob("*.tmp"))
        self.assertTrue(temps)

    def test_path_traversal_rejected(self) -> None:
        with self.assertRaises(ac.ArchivePathError):
            ac.safe_join(self.archive, "..", "etc", "passwd")
        with self.assertRaises(ac.ArchivePathError):
            ac.safe_join(self.archive, "runs", "..", "..", "secret")

    def test_symlink_escape_rejected(self) -> None:
        outside = self.root / "outside.txt"
        outside.write_text("secret")
        link_dir = self.archive / "runs"
        link_dir.mkdir()
        link = link_dir / "escape"
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest("symlinks not supported")
        with self.assertRaises(ac.ArchivePathError):
            ac.safe_join(self.archive, "runs", "escape")

    def test_verify_missing_and_corrupt(self) -> None:
        findings = ac.verify_archived_gzip(self.archive, "missing.gz", "abc", 10)
        self.assertIn("MISSING_ARCHIVE", findings)
        bad = self.archive / "bad.gz"
        bad.write_bytes(b"not-gzip")
        findings2 = ac.verify_archived_gzip(self.archive, "bad.gz", "abc", 10)
        self.assertIn("GZIP_CORRUPT", findings2)

    def test_snapshot_archival_idempotent(self) -> None:
        db = self._connect()
        payload = json.dumps({"snapshot_id": "s1", "symbol": "XAUUSD"}).encode()
        oid1 = ac.archive_published_snapshot(
            db, self.archive, snapshot_id="s1", payload=payload,
            account_mode="real", server="HFMarketsKE-Live2",
        )
        oid2 = ac.archive_published_snapshot(
            db, self.archive, snapshot_id="s1", payload=payload,
            account_mode="real", server="HFMarketsKE-Live2",
        )
        self.assertEqual(oid1, oid2)
        count = db.execute("SELECT COUNT(*) FROM snapshot_objects").fetchone()[0]
        self.assertEqual(count, 1)
        # Verify gzip content
        row = db.execute(
            "SELECT archive_path, sha256, original_size FROM snapshot_objects"
        ).fetchone()
        findings = ac.verify_archived_gzip(self.archive, row[0], row[1], row[2])
        self.assertEqual(findings, [])
        path = ac.safe_join(self.archive, *Path(row[0]).parts)
        with gzip.open(path, "rb") as fh:
            self.assertEqual(fh.read(), payload)
        db.close()

    def test_snapshot_retry_repairs_missing_archive_from_exact_payload(self) -> None:
        db = self._connect()
        payload = json.dumps({"snapshot_id": "missing-repair", "symbol": "XAUUSD"}).encode()
        object_id = ac.archive_published_snapshot(
            db, self.archive, snapshot_id="missing-repair", payload=payload,
            account_mode="real", server="HFMarketsKE-Live2",
        )
        row = db.execute(
            "SELECT archive_path, sha256, original_size FROM snapshot_objects "
            "WHERE snapshot_object_id=?", (object_id,)
        ).fetchone()
        path = ac.safe_join(self.archive, *Path(row[0]).parts)
        path.unlink()

        retry_id = ac.archive_published_snapshot(
            db, self.archive, snapshot_id="missing-repair", payload=payload,
            account_mode="real", server="HFMarketsKE-Live2",
        )

        self.assertEqual(retry_id, object_id)
        self.assertEqual(ac.verify_archived_gzip(self.archive, row[0], row[1], row[2]), [])
        self.assertEqual(
            db.execute(
                "SELECT COUNT(*) FROM snapshot_objects WHERE snapshot_id='missing-repair'"
            ).fetchone()[0],
            1,
        )
        findings = {
            item[0] for item in db.execute(
                "SELECT finding_code FROM archive_integrity_findings WHERE object_id=?",
                (object_id,),
            )
        }
        self.assertIn("MISSING_ARCHIVE", findings)
        self.assertIn("ARCHIVE_REPAIRED", findings)
        db.close()

    def test_snapshot_retry_rejects_corrupt_archive_without_overwriting(self) -> None:
        db = self._connect()
        payload = json.dumps({"snapshot_id": "corrupt-retry", "symbol": "XAUUSD"}).encode()
        object_id = ac.archive_published_snapshot(
            db, self.archive, snapshot_id="corrupt-retry", payload=payload,
            account_mode="real", server="HFMarketsKE-Live2",
        )
        row = db.execute(
            "SELECT archive_path, sha256, original_size FROM snapshot_objects "
            "WHERE snapshot_object_id=?", (object_id,)
        ).fetchone()
        path = ac.safe_join(self.archive, *Path(row[0]).parts)
        corrupt_bytes = b"INTENTIONALLY CORRUPTED"
        path.write_bytes(corrupt_bytes)

        with self.assertRaises(ac.ArchiveObjectConflict):
            ac.archive_published_snapshot(
                db, self.archive, snapshot_id="corrupt-retry", payload=payload,
                account_mode="real", server="HFMarketsKE-Live2",
            )

        self.assertEqual(path.read_bytes(), corrupt_bytes)
        self.assertIn(
            "GZIP_CORRUPT",
            ac.verify_archived_gzip(self.archive, row[0], row[1], row[2]),
        )
        finding = db.execute(
            """
            SELECT 1 FROM archive_integrity_findings
            WHERE finding_code='GZIP_CORRUPT' AND object_kind='snapshot_object'
              AND object_id=? AND archive_path=?
            """,
            (object_id, row[0]),
        ).fetchone()
        self.assertIsNotNone(finding)
        db.close()

    def test_snapshot_retry_registers_archive_orphan_after_crash(self) -> None:
        db = self._connect()
        payload = json.dumps({"snapshot_id": "orphan-retry", "symbol": "XAUUSD"}).encode()

        with self.assertRaises(ac.CatalogueCrash):
            ac.archive_published_snapshot(
                db, self.archive, snapshot_id="orphan-retry", payload=payload,
                account_mode="real", server="HFMarketsKE-Live2",
                crash_point="after_rename_before_catalogue",
            )
        self.assertEqual(
            db.execute(
                "SELECT COUNT(*) FROM snapshot_objects WHERE snapshot_id='orphan-retry'"
            ).fetchone()[0],
            0,
        )

        object_id = ac.archive_published_snapshot(
            db, self.archive, snapshot_id="orphan-retry", payload=payload,
            account_mode="real", server="HFMarketsKE-Live2",
        )
        row = db.execute(
            "SELECT archive_path, sha256, original_size FROM snapshot_objects "
            "WHERE snapshot_object_id=?", (object_id,)
        ).fetchone()
        self.assertEqual(ac.verify_archived_gzip(self.archive, row[0], row[1], row[2]), [])
        self.assertEqual(
            db.execute(
                "SELECT COUNT(*) FROM snapshot_objects WHERE snapshot_id='orphan-retry'"
            ).fetchone()[0],
            1,
        )
        db.close()

    def test_assessment_versioning(self) -> None:
        db = self._connect()
        plan = ac.plan_source_observation(
            db, run_id="r1", relative_path="a.csv",
            observed_sha256="h1", observed_size=1,
        )
        ac.commit_source_observation(
            db, plan, run_id="r1", relative_path="a.csv",
            observed_sha256="h1", observed_size=1, archive_path="a.gz",
        )
        id1 = ac.record_run_assessments(db, run_id="r1", findings={"ok": True})
        id2 = ac.record_run_assessments(db, run_id="r1", findings={"ok": True})
        self.assertEqual(id1, id2)
        plan2 = ac.plan_source_observation(
            db, run_id="r1", relative_path="a.csv",
            observed_sha256="h2", observed_size=2,
        )
        ac.commit_source_observation(
            db, plan2, run_id="r1", relative_path="a.csv",
            observed_sha256="h2", observed_size=2, archive_path="a2.gz",
        )
        id3 = ac.record_run_assessments(db, run_id="r1", findings={"ok": True})
        self.assertNotEqual(id1, id3)
        row = db.execute(
            "SELECT supersedes FROM quality_assessments WHERE assessment_id=?", (id3,)
        ).fetchone()
        self.assertEqual(row[0], id1)
        id4 = ac.record_run_assessments(
            db, run_id="r1", findings={"ok": True}, ruleset_version="v2"
        )
        self.assertNotEqual(id3, id4)
        db.close()

    def test_assessment_identity_tracks_a_b_a_and_unchanged_is_noop(self) -> None:
        db = self._connect()
        run_id = "assessment-a-b-a"
        findings = {"validation": "same"}

        def observe(sha: str, size: int):
            plan = ac.plan_source_observation(
                db,
                run_id=run_id,
                relative_path="events.csv",
                observed_sha256=sha,
                observed_size=size,
            )
            object_id = ac.commit_source_observation(
                db,
                plan,
                run_id=run_id,
                relative_path="events.csv",
                observed_sha256=sha,
                observed_size=size,
                archive_path=f"{sha}.events.csv.gz",
            )
            return plan, object_id

        first_plan, first_object = observe("A", 10)
        self.assertEqual(first_plan.relationship, ac.RELATIONSHIP_FIRST_SEEN)
        assessment_a1 = ac.record_run_assessments(
            db, run_id=run_id, findings=findings
        )
        generation_a1 = ac.load_head(db, run_id, "events.csv")["observation_count"]

        unchanged_plan, unchanged_object = observe("A", 10)
        self.assertEqual(unchanged_plan.relationship, ac.RELATIONSHIP_UNCHANGED)
        self.assertEqual(unchanged_object, first_object)
        self.assertEqual(
            ac.record_run_assessments(db, run_id=run_id, findings=findings),
            assessment_a1,
        )
        self.assertEqual(
            ac.load_head(db, run_id, "events.csv")["observation_count"],
            generation_a1,
        )

        plan_b, _object_b = observe("B", 20)
        self.assertNotEqual(plan_b.relationship, ac.RELATIONSHIP_UNCHANGED)
        assessment_b = ac.record_run_assessments(
            db, run_id=run_id, findings=findings
        )
        self.assertNotEqual(assessment_b, assessment_a1)
        # Force equal timestamps to exercise the deterministic rowid tie-breaker.
        db.execute(
            "UPDATE quality_assessments SET created_utc='2026-11-17T00:00:00Z' "
            "WHERE run_id=?",
            (run_id,),
        )

        plan_a2, object_a2 = observe("A", 10)
        self.assertEqual(plan_a2.relationship, ac.RELATIONSHIP_REVERSION)
        self.assertEqual(object_a2, first_object)
        assessment_a2 = ac.record_run_assessments(
            db, run_id=run_id, findings=findings
        )
        self.assertNotEqual(assessment_a2, assessment_a1)
        self.assertNotEqual(assessment_a2, assessment_b)

        supersedes_b = db.execute(
            "SELECT supersedes FROM quality_assessments WHERE assessment_id=?",
            (assessment_b,),
        ).fetchone()[0]
        supersedes_a2 = db.execute(
            "SELECT supersedes FROM quality_assessments WHERE assessment_id=?",
            (assessment_a2,),
        ).fetchone()[0]
        self.assertEqual(supersedes_b, assessment_a1)
        self.assertEqual(supersedes_a2, assessment_b)

        count_before_unchanged = db.execute(
            "SELECT COUNT(*) FROM quality_assessments WHERE run_id=?",
            (run_id,),
        ).fetchone()[0]
        generation_a2 = ac.load_head(db, run_id, "events.csv")["observation_count"]

        final_unchanged, final_object = observe("A", 10)
        self.assertEqual(final_unchanged.relationship, ac.RELATIONSHIP_UNCHANGED)
        self.assertEqual(final_object, first_object)
        self.assertEqual(
            ac.record_run_assessments(db, run_id=run_id, findings=findings),
            assessment_a2,
        )
        self.assertEqual(
            ac.load_head(db, run_id, "events.csv")["observation_count"],
            generation_a2,
        )
        self.assertEqual(
            db.execute(
                "SELECT COUNT(*) FROM quality_assessments WHERE run_id=?",
                (run_id,),
            ).fetchone()[0],
            count_before_unchanged,
        )
        db.close()

    def test_recovery_gap_on_missing_archive(self) -> None:
        db = self._connect()
        db.execute(
            "INSERT INTO source_objects VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("oid1", "r1", "events.csv", "deadbeef", 5, "no-such.gz", "csv", None, 1, "t"),
        )
        result = ac.reconstruct_quality_event_occurrences(db, self.archive, run_id="r1")
        inserted, gaps = result[0], result[1]
        self.assertEqual(inserted, 0)
        self.assertEqual(gaps, 1)
        gap_rows = db.execute("SELECT reason FROM quality_event_recovery_gaps").fetchall()
        self.assertTrue(any("MISSING" in r[0] for r in gap_rows))
        db.close()

    def test_crash_after_rename_recovery(self) -> None:
        data = b"payload-data"
        rel = "runs/x/y.gz"
        with self.assertRaises(ac.CatalogueCrash):
            ac.publish_immutable_gzip(self.archive, rel, data, crash_point="after_rename")
        path = self.archive / rel
        self.assertTrue(path.is_file())
        findings = ac.verify_archived_gzip(
            self.archive, rel, hashlib.sha256(data).hexdigest(), len(data)
        )
        self.assertEqual(findings, [])

    def test_v1_04_v1_05_compatible_via_ingest(self) -> None:
        for version in ("1.04", "1.05"):
            with self.subTest(version=version):
                run_dir = self.root / f"run_{version}"
                run_dir.mkdir()
                manifest = run_dir / "manifest.csv"
                with manifest.open("w", newline="") as fh:
                    w = csv.writer(fh)
                    w.writerow(["field", "value"])
                    w.writerow(["run_id", f"run{version}"])
                    w.writerow(["account_mode", "DEMO"])
                    w.writerow(["server", "HFMarketsKE-Demo2"])
                    w.writerow(["collector_version", version])
                    w.writerow(["run_status", "complete"])
                self._write_events(
                    run_dir / "events.csv",
                    [["t", "q", "g", "1", "INFO", "XAUUSD", "ok"]],
                )
                for p in run_dir.rglob("*.csv"):
                    os.utime(p, (0, 0))
                db = self._connect()
                archived, skipped, issues = ingest.process_run(
                    run_dir, self.archive, db, settle_seconds=0.0
                )
                self.assertGreaterEqual(archived, 1)
                occ = db.execute(
                    "SELECT COUNT(*) FROM quality_event_occurrences WHERE run_id LIKE ?",
                    (f"%run{version}%",),
                ).fetchone()[0]
                self.assertGreaterEqual(occ, 1)
                db.close()

    def test_integrity_and_repair(self) -> None:
        db = self._connect()
        data = b"repair-me"
        rel = "runs/repair.gz"
        sha = hashlib.sha256(data).hexdigest()
        soid = ac.source_object_id("r1", "f.csv", sha)
        db.execute(
            "INSERT INTO source_objects VALUES (?,?,?,?,?,?,?,?,?,?)",
            (soid, "r1", "f.csv", sha, len(data), rel, "csv", None, 0, "t"),
        )
        findings = ac.verify_catalogue_integrity(db, self.archive)
        self.assertTrue(any(f[0] == "MISSING_ARCHIVE" for f in findings))
        ok = ac.repair_missing_archive_from_bytes(
            db, self.archive, source_object_id=soid, data=data
        )
        self.assertTrue(ok)
        findings2 = ac.verify_archived_gzip(self.archive, rel, sha, len(data))
        self.assertEqual(findings2, [])
        db.close()


class PublisherArchiveIntegrationTests(unittest.TestCase):
    """Integration tests for publish_snapshots --archive-root."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.handoff = self.root / "handoff"
        self.handoff.mkdir()
        self.published = self.root / "published"
        self.published.mkdir()
        # Ensure same-device for atomic publish (all under one temp dir)
        self.assertEqual(self.handoff.stat().st_dev, self.published.stat().st_dev)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _make_valid_payload(self, snapshot_id: str = "XAUUSD_20261116_1200_12345") -> bytes:
        # Minimal valid-enough packet for archive path (schema validation may still run)
        packet = {
            "schema_version": "xauusd.market-state.v1",
            "snapshot_id": snapshot_id,
            "symbol": "XAUUSD",
            "server": "HFMarketsKE-Live2",
            "account_environment": "LIVE",
            "company": "HFM",
            "capture_time": "2026-11-16T12:00:00Z",
            "quote": {"bid": 2600.0, "ask": 2600.1, "time": "2026-11-16T12:00:00Z"},
            "bars": {tf: [{"open": 1, "high": 2, "low": 0.5, "close": 1.5, "time": "2026-11-16T12:00:00Z"}] * 64 for tf in ("M1", "M5", "M15", "H1", "H4")},
            "forming_bars": {tf: {"open": 1, "high": 2, "low": 0.5, "close": 1.5, "time": "2026-11-16T12:00:00Z"} for tf in ("M1", "M5", "M15", "H1", "H4")},
            "tick_cursor": {"last_msc": 0, "coverage": "partial"},
        }
        return json.dumps(packet, sort_keys=True).encode()

    def test_archive_root_registers_snapshot(self) -> None:
        """Direct archive_published_snapshot path used by publisher."""
        db = ac.connect_catalogue(self.archive / "index.sqlite3")
        payload = self._make_valid_payload()
        digest = hashlib.sha256(payload).hexdigest()
        soid = ac.archive_published_snapshot(
            db, self.archive,
            snapshot_id="XAUUSD_20261116_1200_12345",
            payload=payload,
            account_mode="real",
            server="HFMarketsKE-Live2",
            schema_version="xauusd.market-state.v1",
        )
        db.commit()
        row = db.execute(
            "SELECT snapshot_id, sha256, original_size, archive_path FROM snapshot_objects"
        ).fetchone()
        self.assertEqual(row[0], "XAUUSD_20261116_1200_12345")
        self.assertEqual(row[1], digest)
        self.assertEqual(row[2], len(payload))
        findings = ac.verify_archived_gzip(self.archive, row[3], row[1], row[2])
        self.assertEqual(findings, [])
        path = ac.safe_join(self.archive, *Path(row[3]).parts)
        with gzip.open(path, "rb") as fh:
            self.assertEqual(fh.read(), payload)
        # Retry idempotent
        soid2 = ac.archive_published_snapshot(
            db, self.archive,
            snapshot_id="XAUUSD_20261116_1200_12345",
            payload=payload,
            account_mode="real",
            server="HFMarketsKE-Live2",
        )
        self.assertEqual(soid, soid2)
        count = db.execute("SELECT COUNT(*) FROM snapshot_objects").fetchone()[0]
        self.assertEqual(count, 1)
        db.close()

    def test_interrupted_publication_before_rename(self) -> None:
        payload = self._make_valid_payload()
        db = ac.connect_catalogue(self.archive / "index.sqlite3")
        try:
            with self.assertRaises(ac.CatalogueCrash):
                ac.archive_published_snapshot(
                    db,
                    self.archive,
                    snapshot_id="crash_test",
                    payload=payload,
                    crash_point="before_rename",
                )
        finally:
            db.close()
        temps = list(self.archive.rglob("*.tmp"))
        self.assertTrue(temps)
        # No catalogue row should exist for incomplete publish when crash before rename
        # (archive_published_snapshot registers after publish_immutable_gzip returns)
        db = ac.connect_catalogue(self.archive / "index.sqlite3")
        count = db.execute(
            "SELECT COUNT(*) FROM snapshot_objects WHERE snapshot_id='crash_test'"
        ).fetchone()[0]
        self.assertEqual(count, 0)
        actions = ac.recover_unreferenced_archive_objects(db, self.archive)
        self.assertTrue(any("retained temp" in a for a in actions))
        db.close()

    def test_publish_once_with_archive_root_optional(self) -> None:
        """publish_once without archive_root still works (no catalogue dependency)."""
        import publish_snapshots as pub
        try:
            import jsonschema  # noqa: F401
        except ImportError:
            self.skipTest("jsonschema not installed")
        results, errors = pub.publish_once(
            self.handoff, self.published, expected_environment="LIVE"
        )
        self.assertEqual(results, [])
        self.assertEqual(errors, [])



class ProcessRunIntegrationTests(unittest.TestCase):
    """Integration tests through ingest.process_run for classification and archive safety."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.db_path = self.archive / "index.sqlite3"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _make_run(self, name: str, events_rows: list[list[str]], version: str = "1.05") -> Path:
        run_dir = self.root / name
        run_dir.mkdir()
        with (run_dir / "manifest.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["field", "value"])
            w.writerow(["run_id", name])
            w.writerow(["account_mode", "DEMO"])
            w.writerow(["server", "HFMarketsKE-Demo2"])
            w.writerow(["collector_version", version])
            w.writerow(["run_status", "complete"])
        headers = [
            "capture_server_time_calculated", "last_quote_server_time",
            "capture_gmt_time", "poll_sequence", "code", "symbol", "detail",
        ]
        with (run_dir / "events.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(headers)
            w.writerows(events_rows)
        for f in run_dir.rglob("*.csv"):
            os.utime(f, (0, 0))
        return run_dir

    def test_process_run_first_and_unchanged(self) -> None:
        run_dir = self._make_run("r_first", [["t", "q", "g", "1", "INFO", "XAUUSD", "ok"]])
        db = ac.connect_catalogue(self.db_path)
        a1, s1, i1 = ingest.process_run(run_dir, self.archive, db, 0.0)
        self.assertGreaterEqual(a1, 1)
        obs = db.execute("SELECT relationship FROM source_file_observations ORDER BY id").fetchall()
        self.assertEqual(obs[0][0], ac.RELATIONSHIP_FIRST_SEEN)
        a2, s2, i2 = ingest.process_run(run_dir, self.archive, db, 0.0)
        self.assertEqual(a2, 0)
        obs2 = db.execute(
            "SELECT COUNT(*) FROM source_file_observations WHERE relative_path='events.csv'"
        ).fetchone()[0]
        self.assertEqual(obs2, 1)  # unchanged is no-op for events
        db.close()

    def test_process_run_append_classified(self) -> None:
        run_dir = self._make_run("r_app", [["t1", "q1", "g1", "1", "C", "XAUUSD", "a"]])
        db = ac.connect_catalogue(self.db_path)
        ingest.process_run(run_dir, self.archive, db, 0.0)
        # Append a row
        headers = [
            "capture_server_time_calculated", "last_quote_server_time",
            "capture_gmt_time", "poll_sequence", "code", "symbol", "detail",
        ]
        with (run_dir / "events.csv").open("w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(headers)
            w.writerow(["t1", "q1", "g1", "1", "C", "XAUUSD", "a"])
            w.writerow(["t2", "q2", "g2", "2", "C", "XAUUSD", "b"])
        os.utime(run_dir / "events.csv", (0, 0))
        ingest.process_run(run_dir, self.archive, db, 0.0)
        rels = [r[0] for r in db.execute(
            "SELECT relationship FROM source_file_observations WHERE relative_path='events.csv' ORDER BY id"
        ).fetchall()]
        self.assertIn(ac.RELATIONSHIP_FIRST_SEEN, rels)
        # Second should be APPEND_ONLY if previous archive verified
        self.assertTrue(
            ac.RELATIONSHIP_APPEND_ONLY in rels or ac.RELATIONSHIP_PREFIX_UNKNOWN in rels
            or ac.RELATIONSHIP_PREFIX_CHANGED in rels
        )
        if ac.RELATIONSHIP_APPEND_ONLY in rels:
            self.assertEqual(rels[-1], ac.RELATIONSHIP_APPEND_ONLY)
        db.close()

    def test_snapshot_identity_four_cases(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        p1 = b'{"id": "s1", "v": 1}'
        p2 = b'{"id": "s1", "v": 2}'
        p3 = b'{"shared": true}'
        id1 = ac.archive_published_snapshot(db, self.archive, snapshot_id="s1", payload=p1)
        id1b = ac.archive_published_snapshot(db, self.archive, snapshot_id="s1", payload=p1)
        self.assertEqual(id1, id1b)
        with self.assertRaises(ac.ArchiveObjectConflict):
            ac.archive_published_snapshot(db, self.archive, snapshot_id="s1", payload=p2)
        id_a = ac.archive_published_snapshot(db, self.archive, snapshot_id="sa", payload=p3)
        id_b = ac.archive_published_snapshot(db, self.archive, snapshot_id="sb", payload=p3)
        self.assertNotEqual(id_a, id_b)
        # Both persisted
        for oid in (id_a, id_b, id1):
            row = db.execute(
                "SELECT 1 FROM snapshot_objects WHERE snapshot_object_id=?", (oid,)
            ).fetchone()
            self.assertIsNotNone(row)
        # Same content shares archive path
        paths = db.execute(
            "SELECT archive_path FROM snapshot_objects WHERE snapshot_id IN ('sa','sb')"
        ).fetchall()
        self.assertEqual(paths[0][0], paths[1][0])
        db.close()

    def test_orphan_gz_discovery(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        # Write a complete gzip with no catalogue row
        orphan = self.archive / "runs" / "orphan.gz"
        orphan.parent.mkdir(parents=True, exist_ok=True)
        with orphan.open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zf:
                zf.write(b"orphan-payload")
        actions = ac.recover_unreferenced_archive_objects(db, self.archive)
        self.assertTrue(any("orphan" in a for a in actions))
        findings = db.execute(
            "SELECT finding_code FROM archive_integrity_findings WHERE finding_code='ORPHAN_ARCHIVE'"
        ).fetchall()
        self.assertTrue(findings)
        # Idempotent
        actions2 = ac.recover_unreferenced_archive_objects(db, self.archive)
        db.close()

    def test_occurrence_conflict_recorded(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        data1 = b"capture_server_time_calculated,last_quote_server_time,capture_gmt_time,poll_sequence,code,symbol,detail\nt1,q1,g1,1,C,XAUUSD,first\n"
        # Force same record number with different fingerprint via second insert attempt
        n1, c1 = ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id="o1", source_sha256="s1", data=data1,
        )
        self.assertEqual(n1, 1)
        data2 = b"capture_server_time_calculated,last_quote_server_time,capture_gmt_time,poll_sequence,code,symbol,detail\nt1,q1,g1,1,C,XAUUSD,CHANGED\n"
        n2, c2 = ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id="o2", source_sha256="s2", data=data2,
        )
        self.assertEqual(n2, 0)
        self.assertEqual(c2, 1)
        conf = db.execute("SELECT COUNT(*) FROM quality_event_occurrence_conflicts").fetchone()[0]
        self.assertEqual(conf, 1)
        db.close()




class FinalCorrectnessTests(unittest.TestCase):
    """Regression tests for final correctness defects."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.db_path = self.archive / "index.sqlite3"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_existing_conflict_archive_not_deleted(self) -> None:
        """Pre-existing conflicting archive must remain byte-for-byte unchanged."""
        rel = Path("runs/DEMO/S/r1/events.csv.deadbeefdeadbeef.gz")
        dest = self.archive / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        original = b"PREEXISTING-CONFLICT-BYTES-DO-NOT-TOUCH"
        with dest.open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zf:
                zf.write(original)
        before = dest.read_bytes()

        # Source with different content
        src = self.root / "events.csv"
        src.write_text("a,b\n1,2\n")
        expected = hashlib.sha256(src.read_bytes()).hexdigest()
        with self.assertRaises((ac.ArchiveObjectConflict, Exception)):
            ingest.gzip_copy_immutable(
                src, dest, archive_root=self.archive, expected_sha256=expected
            )
        after = dest.read_bytes()
        self.assertEqual(before, after, "conflicting archive was mutated or deleted")

    def test_atomic_no_replace_race(self) -> None:
        """Second publisher must not overwrite first; conflict or reuse only."""
        data_a = b"winner-content-aaaaaaaa"
        data_b = b"loser-content-bbbbbbbb"
        rel = "runs/race/obj.gz"
        sha_a, _, _ = ac.publish_immutable_gzip(self.archive, rel, data_a)
        with self.assertRaises(ac.ArchiveObjectConflict):
            ac.publish_immutable_gzip(self.archive, rel, data_b)
        path = ac.safe_join(self.archive, *Path(rel).parts)
        with gzip.open(path, "rb") as fh:
            self.assertEqual(fh.read(), data_a)

    def test_path_escape_rejected(self) -> None:
        outside = self.root / "outside.csv"
        outside.write_text("x")
        with self.assertRaises(ac.ArchivePathError):
            ingest.gzip_copy_immutable(
                outside, self.root / "escape.gz",
                archive_root=self.archive, expected_sha256="x" * 64,
            )

    def test_orphan_scan_idempotent(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        orphan = self.archive / "runs" / "orphan2.gz"
        orphan.parent.mkdir(parents=True, exist_ok=True)
        with orphan.open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zf:
                zf.write(b"orphan-payload-2")
        a1 = ac.recover_unreferenced_archive_objects(db, self.archive)
        a2 = ac.recover_unreferenced_archive_objects(db, self.archive)
        count = db.execute(
            "SELECT COUNT(*) FROM archive_integrity_findings WHERE finding_code='ORPHAN_ARCHIVE'"
        ).fetchone()[0]
        self.assertEqual(count, 1, "duplicate orphan findings")
        db.close()

    def test_snapshot_full_sha_path(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        payload = b'{"snap": true}'
        digest = hashlib.sha256(payload).hexdigest()
        ac.archive_published_snapshot(db, self.archive, snapshot_id="fullsha", payload=payload)
        row = db.execute("SELECT archive_path, sha256 FROM snapshot_objects").fetchone()
        self.assertIn(digest, row[0])
        self.assertEqual(row[1], digest)
        db.close()

    def test_corrupt_snapshot_not_overwritten(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        payload = b'{"ok": 1}'
        digest = hashlib.sha256(payload).hexdigest()
        soid = ac.archive_published_snapshot(db, self.archive, snapshot_id="c1", payload=payload)
        row = db.execute(
            "SELECT archive_path FROM snapshot_objects WHERE snapshot_object_id=?", (soid,)
        ).fetchone()
        path = ac.safe_join(self.archive, *Path(row[0]).parts)
        path.write_bytes(b"CORRUPT")
        before = path.read_bytes()
        ok = ac.repair_missing_archive_from_bytes(
            db, self.archive, snapshot_object_id=soid, data=payload
        )
        self.assertFalse(ok)
        self.assertEqual(path.read_bytes(), before)
        db.close()

    def test_conflict_reconstruction_idempotent(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        data1 = (
            b"capture_server_time_calculated,last_quote_server_time,capture_gmt_time,"
            b"poll_sequence,code,symbol,detail\nt1,q1,g1,1,C,XAUUSD,first\n"
        )
        data2 = (
            b"capture_server_time_calculated,last_quote_server_time,capture_gmt_time,"
            b"poll_sequence,code,symbol,detail\nt1,q1,g1,1,C,XAUUSD,CHANGED\n"
        )
        ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id="o1", source_sha256="s1", data=data1,
        )
        ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id="o2", source_sha256="s2", data=data2,
        )
        n2, c2 = ac.insert_event_occurrences_from_bytes(
            db, run_id="r1", source_relative_path="events.csv",
            source_object_id="o2", source_sha256="s2", data=data2,
        )
        self.assertEqual(c2, 0)  # already recorded — no new conflict row
        count = db.execute("SELECT COUNT(*) FROM quality_event_occurrence_conflicts").fetchone()[0]
        self.assertEqual(count, 1)
        db.close()

    def test_canonical_csv_row_json_preserves_legacy_rows_and_encodes_surplus_fields(self) -> None:
        normal = {
            "capture_server_time_calculated": "t1",
            "last_quote_server_time": "q1",
            "code": "INFO",
            "symbol": "XAUUSD",
            "detail": "normal",
        }
        self.assertEqual(
            ac.canonical_csv_row_json(normal),
            json.dumps(normal, sort_keys=True, ensure_ascii=False),
        )

        overwide = {"symbol": "XAUUSD", "detail": "kept", None: ["unexpected", "still-kept"]}
        encoded = json.loads(ac.canonical_csv_row_json(overwide))
        self.assertEqual(encoded["symbol"], "XAUUSD")
        self.assertEqual(encoded["detail"], "kept")
        self.assertEqual(encoded["__csv_extra_fields__"], ["unexpected", "still-kept"])
        self.assertIsNone(ac.optional_csv_int("not-an-integer"))
        self.assertEqual(ac.optional_csv_int("42"), 42)

    def test_optional_csv_int_rejects_identifiers_and_sqlite_overflow(self) -> None:
        self.assertIsNone(ac.optional_csv_int("20261116_125446_93500228"))
        self.assertIsNone(ac.optional_csv_int("9223372036854775808"))
        self.assertIsNone(ac.optional_csv_int("-9223372036854775809"))
        self.assertIsNone(ac.optional_csv_int("1_000"))
        self.assertEqual(ac.optional_csv_int("9223372036854775807"), 2**63 - 1)
        self.assertEqual(ac.optional_csv_int("-9223372036854775808"), -(2**63))
        self.assertEqual(ac.optional_csv_int("+42"), 42)
        self.assertIsNone(ac.optional_csv_int("not-an-integer"))
        self.assertIsNone(ac.optional_csv_int(""))

    def test_optional_csv_row_int_rejects_misaligned_records(self) -> None:
        self.assertEqual(ac.optional_csv_row_int({"value": "7"}, "value"), 7)
        self.assertIsNone(
            ac.optional_csv_row_int({"value": "7", None: ["extra"]}, "value")
        )
        self.assertIsNone(
            ac.optional_csv_row_int({"value": "7", "other": None}, "value")
        )

    def test_event_occurrences_index_overwide_rows_and_invalid_optional_integers(self) -> None:
        db = ac.connect_catalogue(self.db_path)
        data = (
            b"capture_server_time_calculated,last_quote_server_time,capture_gmt_time,"
            b"poll_sequence,code,symbol,detail,batch_sequence,interval_start_msc,interval_end_msc\n"
            b"t1,q1,g1,1,INFO,XAUUSD,overwide,not-int,100,200,extra-cell\n"
        )
        inserted, conflicts = ac.insert_event_occurrences_from_bytes(
            db, run_id="r-overwide", source_relative_path="events.csv",
            source_object_id="obj-overwide", source_sha256=hashlib.sha256(data).hexdigest(),
            data=data,
        )
        self.assertEqual((inserted, conflicts), (1, 0))
        row = db.execute(
            """
            SELECT batch_sequence, interval_start_msc, interval_end_msc, row_fingerprint
            FROM quality_event_occurrences
            WHERE run_id='r-overwide' AND source_record_number=2
            """
        ).fetchone()
        self.assertEqual(row[:3], (None, None, None))
        self.assertEqual(
            row[3],
            hashlib.sha256(
                ac.canonical_csv_row_json({
                    "capture_server_time_calculated": "t1",
                    "last_quote_server_time": "q1",
                    "capture_gmt_time": "g1",
                    "poll_sequence": "1",
                    "code": "INFO",
                    "symbol": "XAUUSD",
                    "detail": "overwide",
                    "batch_sequence": "not-int",
                    "interval_start_msc": "100",
                    "interval_end_msc": "200",
                    None: ["extra-cell"],
                }).encode("utf-8")
            ).hexdigest(),
        )
        db.close()



class TargetedSymlinkAndVerifyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_internal_symlink_rejected(self) -> None:
        target = self.archive / "real_dir"
        target.mkdir()
        link = self.archive / "link_dir"
        try:
            link.symlink_to(target)
        except OSError:
            self.skipTest("symlinks not supported")
        with self.assertRaises(ac.ArchivePathError):
            ac.safe_join(self.archive, "link_dir", "file.gz")

    def test_external_symlink_rejected(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        link = self.archive / "escape"
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest("symlinks not supported")
        with self.assertRaises(ac.ArchivePathError):
            ac.safe_join(self.archive, "escape", "x.gz")

    def test_dotdot_rejected(self) -> None:
        with self.assertRaises(ac.ArchivePathError):
            ac.safe_join(self.archive, "runs", "..", "etc")

    def test_reconstruction_order_deterministic(self) -> None:
        db = ac.connect_catalogue(self.archive / "index.sqlite3")
        versions = []
        for i, label in enumerate(["bbb", "aaa"]):
            data = (
                b"capture_server_time_calculated,last_quote_server_time,capture_gmt_time,"
                b"poll_sequence,code,symbol,detail\n"
                + f"t{i},q,g,1,C,XAUUSD,row{label}\n".encode()
            )
            real_sha = hashlib.sha256(data).hexdigest()
            soid = ac.source_object_id("r1", "events.csv", real_sha)
            rel = f"runs/{label}.gz"
            ac.publish_immutable_gzip(self.archive, rel, data)
            db.execute(
                "INSERT INTO source_objects VALUES (?,?,?,?,?,?,?,?,?,?)",
                (soid, "r1", "events.csv", real_sha, len(data), rel, "csv", None, 1, "t"),
            )
            versions.append((label, real_sha, soid, len(data), data))
        # Observations in order: aaa first (FIRST_SEEN), then bbb (PREFIX_CHANGED)
        # even though objects were inserted bbb-first
        by_label = {v[0]: v for v in versions}
        for label, rel_name in [("aaa", "FIRST_SEEN"), ("bbb", "PREFIX_CHANGED")]:
            _, sha, soid, size, _ = by_label[label]
            db.execute(
                """INSERT INTO source_file_observations
                   (run_id, relative_path, observed_sha256, observed_size, relationship,
                    previous_sha256, source_object_id, observed_utc, notes)
                   VALUES ('r1','events.csv',?,?,?,NULL,?,?,'')""",
                (sha, size, rel_name, soid, f"2026-01-0{1 if label=='aaa' else 2}T00:00:00Z"),
            )
        db.commit()
        ac.reconstruct_quality_event_occurrences(db, self.archive, run_id="r1")
        first = db.execute(
            "SELECT source_sha256, row_fingerprint FROM quality_event_occurrences "
            "WHERE source_record_number=2 ORDER BY id LIMIT 1"
        ).fetchone()
        self.assertIsNotNone(first)
        db.execute("DELETE FROM quality_event_occurrences")
        db.commit()
        ac.reconstruct_quality_event_occurrences(db, self.archive, run_id="r1")
        second = db.execute(
            "SELECT source_sha256, row_fingerprint FROM quality_event_occurrences "
            "WHERE source_record_number=2 ORDER BY id LIMIT 1"
        ).fetchone()
        self.assertEqual(first, second)
        # Earliest non-bootstrap observation is aaa
        self.assertEqual(first[0], by_label["aaa"][1])
        db.close()

    def test_corrupt_existing_archive_no_occurrences(self) -> None:
        """Corrupt existing archive must not produce trusted occurrences."""
        run_dir = self.root / "run_corrupt"
        run_dir.mkdir()
        with (run_dir / "manifest.csv").open("w", newline="") as fh:
            import csv as csvmod
            w = csvmod.writer(fh)
            w.writerow(["field", "value"])
            for k, v in [("run_id", "rc"), ("account_mode", "DEMO"),
                         ("server", "HFMarketsKE-Demo2"), ("collector_version", "1.05"),
                         ("run_status", "complete")]:
                w.writerow([k, v])
        headers = ["capture_server_time_calculated", "last_quote_server_time",
                   "capture_gmt_time", "poll_sequence", "code", "symbol", "detail"]
        with (run_dir / "events.csv").open("w", newline="") as fh:
            import csv as csvmod
            w = csvmod.writer(fh)
            w.writerow(headers)
            w.writerow(["t", "q", "g", "1", "INFO", "XAUUSD", "ok"])
        for f in run_dir.rglob("*.csv"):
            os.utime(f, (0, 0))
        db = ac.connect_catalogue(self.archive / "index.sqlite3")
        ingest.process_run(run_dir, self.archive, db, 0.0)
        # Corrupt the archived events
        rows = db.execute(
            "SELECT archive_path FROM source_objects WHERE relative_path='events.csv'"
        ).fetchall()
        self.assertTrue(rows)
        for (apath,) in rows:
            path = self.archive / apath
            path.write_bytes(b"NOT-GZIP-CORRUPT")
        # Clear occurrences and re-process existing chunk path
        db.execute("DELETE FROM quality_event_occurrences")
        db.commit()
        ingest.process_run(run_dir, self.archive, db, 0.0)
        occ = db.execute("SELECT COUNT(*) FROM quality_event_occurrences").fetchone()[0]
        self.assertEqual(occ, 0, "corrupt archive must not yield occurrences")
        gaps = db.execute("SELECT COUNT(*) FROM quality_event_recovery_gaps").fetchone()[0]
        self.assertGreaterEqual(gaps, 1)
        db.close()



if __name__ == "__main__":
    unittest.main()
