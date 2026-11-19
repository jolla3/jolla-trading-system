from __future__ import annotations

import contextlib
import hashlib
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import profile_tick_archive_writer as profile  # noqa: E402


class TickArchiveProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="xauusd-p1-profile-tests-")
        self.root = Path(self.temporary.name)
        self.catalogue, self.archive_root, self.archive_file = (
            profile._create_synthetic_catalogue(self.root, row_count=13)
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _add_head(self, relative_path: str) -> None:
        with contextlib.closing(sqlite3.connect(self.catalogue)) as db, db:
            db.execute(
                """
                INSERT INTO source_path_heads
                (run_id, relative_path, head_sha256, head_source_object_id, head_size, observation_count)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (
                    "LIVE|HFMarketsKE-Live2|p1-synthetic-run",
                    relative_path,
                    "b" * 64,
                    "non-tick-test-object",
                    128,
                ),
            )

    def test_manifest_is_repeatable_read_only_and_skips_other_xauusd_families(self) -> None:
        self._add_head("bars_XAUUSD_M15.csv")
        catalogue_before = hashlib.sha256(self.catalogue.read_bytes()).hexdigest()
        archive_before = hashlib.sha256(self.archive_file.read_bytes()).hexdigest()

        first = profile._collect_manifest(self.catalogue, self.archive_root)
        second = profile._collect_manifest(self.catalogue, self.archive_root)

        self.assertEqual(first["manifest_sha256"], second["manifest_sha256"])
        self.assertEqual(len(first["sources"]), 1)
        self.assertEqual(first["sources"][0]["source_relative_path"], "ticks_XAUUSD_20261118_10.csv")
        self.assertEqual(
            hashlib.sha256(self.catalogue.read_bytes()).hexdigest(),
            catalogue_before,
        )
        self.assertEqual(
            hashlib.sha256(self.archive_file.read_bytes()).hexdigest(),
            archive_before,
        )

    def test_malformed_xauusd_tick_path_fails_closed(self) -> None:
        self._add_head("hourly/ticks_XAUUSD_20261118_10.csv/child.csv")
        with self.assertRaisesRegex(profile.ProfileError, "invalid relative path"):
            profile._collect_manifest(self.catalogue, self.archive_root)

    def test_manifest_digest_mismatch_aborts_before_scratch_writes(self) -> None:
        scratch = self.root / "scratch"
        scratch.mkdir()
        catalogue_before = hashlib.sha256(self.catalogue.read_bytes()).hexdigest()
        archive_before = hashlib.sha256(self.archive_file.read_bytes()).hexdigest()

        with self.assertRaisesRegex(profile.ProfileError, "does not match"):
            profile._profile_real_sources(
                self.catalogue,
                self.archive_root,
                scratch,
                "0" * 64,
            )

        self.assertEqual(list(scratch.iterdir()), [])
        self.assertEqual(
            hashlib.sha256(self.catalogue.read_bytes()).hexdigest(),
            catalogue_before,
        )
        self.assertEqual(
            hashlib.sha256(self.archive_file.read_bytes()).hexdigest(),
            archive_before,
        )

    def test_new_tick_head_after_manifest_review_fails_closed(self) -> None:
        manifest = profile._collect_manifest(self.catalogue, self.archive_root)
        self._add_head("ticks_XAUUSD_20261118_11.csv")
        with self.assertRaisesRegex(profile.ProfileError, "head set changed"):
            profile._assert_catalogue_head_set_matches_manifest(
                self.catalogue,
                manifest,
            )

    def test_real_profile_runs_synthetic_gate_before_three_repetitions(self) -> None:
        manifest = profile._collect_manifest(self.catalogue, self.archive_root)
        synthetic_result = {
            "status": "SYNTHETIC_END_TO_END_SELF_TEST_PASS",
            "synthetic_only": True,
            "market_observations": 0,
            "temporary_root_removed": True,
        }
        with tempfile.TemporaryDirectory(
            prefix="xauusd-p1-profile-scratch-",
            dir=str(self.root.parent),
        ) as scratch:
            with (
                patch.object(
                    profile,
                    "_require_ext4_scratch_root",
                    return_value=(Path(scratch), "ext4", "/tmp"),
                ),
                patch.object(
                    profile,
                    "run_synthetic_self_test",
                    return_value=synthetic_result,
                ) as synthetic_gate,
                patch.object(
                    profile,
                    "_profile_repetition",
                    side_effect=lambda *args: {"repetition": args[-1]},
                ) as repetitions,
            ):
                result = profile._profile_real_sources(
                    self.catalogue,
                    self.archive_root,
                    Path(scratch),
                    manifest["manifest_sha256"],
                )

        self.assertEqual(synthetic_gate.call_count, 1)
        self.assertEqual(repetitions.call_count, profile.REAL_REPETITIONS)
        self.assertEqual(result["synthetic_gate"]["status"], "SYNTHETIC_END_TO_END_SELF_TEST_PASS")
        self.assertEqual(result["source_path_count"], 1)
        self.assertEqual(len(result["repetitions"]), 3)

    def test_synthetic_end_to_end_profile_export_import_rebuild_and_cleanup(self) -> None:
        result = profile.run_synthetic_self_test()

        self.assertEqual(result["status"], "SYNTHETIC_END_TO_END_SELF_TEST_PASS")
        self.assertTrue(result["synthetic_only"])
        self.assertEqual(result["market_observations"], 0)
        self.assertEqual(result["source_path_count"], 1)
        self.assertEqual(result["synthetic_complete_records"], 31)
        self.assertTrue(result["sqlite_catalogue_unchanged"])
        self.assertTrue(result["immutable_archive_unchanged"])
        self.assertTrue(result["temporary_database_export_import_rebuild_process_handoff_cleaned"])
        self.assertTrue(result["temporary_root_removed"])
        run = result["one_repetition_result"]
        self.assertEqual(run["ingestion"]["source_rows"], 31)
        self.assertEqual(run["ingestion"]["occurrence_rows"], 31)
        self.assertEqual(run["ingestion"]["typed_fact_rows"], 31)
        self.assertEqual(
            run["restore_import_rebuild"]["equivalence"]["exact_ordered_rows_compared"]["tick_facts"],
            31,
        )


if __name__ == "__main__":
    unittest.main()
