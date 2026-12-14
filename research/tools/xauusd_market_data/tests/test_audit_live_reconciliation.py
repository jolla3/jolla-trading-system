from __future__ import annotations

import gzip
import hashlib
import json
import os
import sys
import tempfile
import unittest
import sqlite3
import argparse
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import audit_live_reconciliation as audit


class LiveAuditUnitTests(unittest.TestCase):
    def _audit_fixture(self, *, status: str = "STOPPED", current: bytes = b"a,b\n1,2\n",
                       catalogue_bytes: bytes | None = None,
                       snapshot: bool = False) -> dict:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        source = root / "source" / "20261118_215514_99190"
        archive = root / "archive"
        source.mkdir(parents=True)
        archive.mkdir()
        (source / "manifest.csv").write_text(
            "field,value\nrun_id,20261118_215514_99190\naccount_mode,LIVE\n"
            "server,HFMarketsKE-Live2\nconfigured_symbols,XAUUSD\n"
            "collector_name,JollaGoldReadOnlyCollector\ncollector_version,1.05\n"
            f"run_status,STARTING\nrun_status,RUNNING\nrun_status,{status}\n",
            encoding="utf-8",
        )
        (source / "data.csv").write_bytes(current)
        db_path = root / "index.sqlite3"
        db = sqlite3.connect(db_path)
        db.executescript("""
            CREATE TABLE runs (run_id TEXT, account_mode TEXT, server TEXT);
            CREATE TABLE source_path_heads (
              run_id TEXT, relative_path TEXT, head_sha256 TEXT,
              head_source_object_id TEXT, head_size INTEGER,
              updated_utc TEXT, observation_count INTEGER
            );
            CREATE TABLE source_file_observations (
              id INTEGER PRIMARY KEY, run_id TEXT, relative_path TEXT,
              observed_sha256 TEXT, observed_size INTEGER, relationship TEXT,
              previous_sha256 TEXT, source_object_id TEXT, observed_utc TEXT
            );
            CREATE TABLE source_objects (
              source_object_id TEXT, run_id TEXT, relative_path TEXT,
              sha256 TEXT, original_size INTEGER, archive_path TEXT,
              content_type TEXT, header_fingerprint TEXT, record_count INTEGER,
              first_observed_utc TEXT
            );
            CREATE TABLE snapshot_objects (
              snapshot_object_id TEXT, snapshot_id TEXT, run_id TEXT,
              account_mode TEXT, server TEXT, sha256 TEXT, original_size INTEGER,
              archive_path TEXT, schema_version TEXT, published_utc TEXT
            );
        """)
        run_key = "LIVE|HFMarketsKE-Live2|20261118_215514_99190"
        db.execute("INSERT INTO runs VALUES (?,?,?)",
                   (run_key, "LIVE", "HFMarketsKE-Live2"))
        if catalogue_bytes is not None:
            old_hash = hashlib.sha256(catalogue_bytes).hexdigest()
            current_hash = hashlib.sha256(current).hexdigest()
            object_id = "old-object"
            rel_archive = Path("objects") / "old.csv.gz"
            (archive / rel_archive).parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(archive / rel_archive, "wb") as stream:
                stream.write(catalogue_bytes)
            db.execute("INSERT INTO source_objects VALUES (?,?,?,?,?,?,?,?,?,?)", (
                object_id, run_key, "data.csv", old_hash, len(catalogue_bytes),
                rel_archive.as_posix(), "csv", None, 1, "now"))
            db.execute("INSERT INTO source_file_observations VALUES (?,?,?,?,?,?,?,?,?)", (
                1, run_key, "data.csv", old_hash, len(catalogue_bytes),
                "FIRST_SEEN", None, object_id, "now"))
            db.execute("INSERT INTO source_path_heads VALUES (?,?,?,?,?,?,?)", (
                run_key, "data.csv", old_hash, object_id, len(catalogue_bytes),
                "now", 1))
        if snapshot:
            payload = b'{"snapshot":"x"}'
            rel = Path("snapshots") / "x.json.gz"
            (archive / rel).parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(archive / rel, "wb") as stream:
                stream.write(payload)
            db.execute("INSERT INTO snapshot_objects VALUES (?,?,?,?,?,?,?,?,?,?)", (
                "snap-object", "x", None, "LIVE", "HFMarketsKE-Live2",
                hashlib.sha256(payload).hexdigest(), len(payload), rel.as_posix(),
                "v1", "now"))
        db.commit()
        db.close()
        return audit.audit(argparse.Namespace(
            source=source.parent, archive=archive, catalogue=db_path,
            observation_window=0,
        ))

    def test_stopped_new_files_are_eligible(self) -> None:
        report = self._audit_fixture()
        run = report["runs"][0]
        self.assertEqual(run["eligibility"], "ELIGIBLE_FOR_OPERATOR_REVIEW")
        self.assertEqual(
            {item["classification"] for item in report["source_paths"]},
            {"NEW"},
        )

    def test_running_stable_files_remain_partial(self) -> None:
        report = self._audit_fixture(status="RUNNING")
        self.assertEqual(report["runs"][0]["eligibility"], "PARTIAL_REVIEW_ONLY")

    def test_modified_prefix_blocks_with_path_evidence(self) -> None:
        report = self._audit_fixture(catalogue_bytes=b"a,b\n9,9\n")
        run = report["runs"][0]
        self.assertEqual(run["eligibility"], "BLOCKED")
        self.assertEqual(
            next(item["classification"] for item in report["source_paths"]
                 if item["relative_path"] == "data.csv"),
            "PREFIX_CHANGED",
        )
        self.assertEqual(run["eligibility_blockers"][0]["source_path"], "data.csv")

    def test_append_only_is_distinct_from_new(self) -> None:
        report = self._audit_fixture(
            catalogue_bytes=b"a,b\n1,2\n",
            current=b"a,b\n1,2\n3,4\n",
        )
        self.assertEqual(
            next(item["classification"] for item in report["source_paths"]
                 if item["relative_path"] == "data.csv"),
            "APPEND_ONLY",
        )

    def test_snapshot_objects_are_verified_separately(self) -> None:
        archive = self._audit_fixture(snapshot=True)["archive"]
        self.assertEqual(archive["source_object_count"], 0)
        self.assertEqual(archive["snapshot_object_count"], 1)
        self.assertEqual(archive["snapshot_integrity_failure_count"], 0)

    def test_manifest_preserves_order_and_rejects_singleton_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.csv"
            path.write_text(
                "field,value\n"
                "run_id,r1\n"
                "run_status,STARTING\n"
                "run_status,RUNNING\n"
                "collector_version,1.06\n"
                "collector_version,1.07\n",
                encoding="utf-8",
            )
            parsed = audit.parse_manifest(path)
        self.assertEqual(parsed["run_status_history"], ["STARTING", "RUNNING"])
        self.assertEqual(parsed["occurrences"][1:3], [
            ["run_status", "STARTING"], ["run_status", "RUNNING"]
        ])
        self.assertEqual(parsed["duplicates"], ["collector_version"])

    def test_lifecycle_does_not_promote_running_to_stopped(self) -> None:
        self.assertEqual(
            audit.classify_lifecycle(["STARTING", "RUNNING"], []),
            "RUNNING_PARTIAL",
        )
        self.assertEqual(
            audit.classify_lifecycle(["STARTING", "RUNNING", "STOPPED"], []),
            "STOPPED",
        )
        self.assertEqual(
            audit.classify_lifecycle(["STARTING", "RUNNING"], ["contradiction"]),
            "CONTRADICTORY",
        )

    def test_global_stat_window_detects_replacement(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.csv"
            path.write_bytes(b"a")
            stats = audit.bounded_stats([path], 0)
            self.assertIsNotNone(stats[path])
            path.write_bytes(b"bb")
            # The old observation cannot be reused after identity changes.
            digest, size, error = audit.hash_stable(path, stats[path])
        self.assertEqual((digest, size), ("", 0))
        self.assertIn("changed", error or "")

    def test_archive_verification_streams_and_rejects_hash_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = b"field,value\r\nx,y\r\n"
            rel = Path("objects") / (hashlib.sha256(payload).hexdigest() + ".csv.gz")
            (root / rel).parent.mkdir()
            with gzip.open(root / rel, "wb") as stream:
                stream.write(payload)
            good = audit._archive_verify(
                root, str(rel), hashlib.sha256(payload).hexdigest(), len(payload)
            )
            bad = audit._archive_verify(root, str(rel), "0" * 64, len(payload))
        self.assertIsNone(good[2])
        self.assertIn("HASH_MISMATCH", bad[2] or "")

    def test_csv_findings_use_logical_ordinals_and_preserve_nul(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.csv"
            path.write_bytes(b"a,b\r\n1,ok\r\n2,\x00bad\r\n3\r\n")
            result = audit.inspect_csv_file(path)
        self.assertEqual(result["logical_records"], 3)
        self.assertEqual(result["nul_records"], 1)
        self.assertEqual(
            [item["logical_ordinal"] for item in result["findings"]
             if item["kind"] == "NUL"],
            [2],
        )
        self.assertIn(
            3,
            [item["logical_ordinal"] for item in result["findings"]
             if item["kind"] == "ROW_WIDTH"],
        )


if __name__ == "__main__":
    unittest.main()
