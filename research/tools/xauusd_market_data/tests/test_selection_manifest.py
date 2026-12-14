from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent
for item in (str(TOOL_DIR), str(TEST_DIR)):
    if item not in sys.path:
        sys.path.insert(0, item)
from types import SimpleNamespace
from unittest import mock

import duckdb

import normalized_ingestion_worker as worker
import selection_manifest as selection
from source_admission import AdmissionAction, AdmissionResult, SourcePathKey, SourcePathState
from catalogue_snapshot import SourcePathInventoryPage


class SelectionManifestTests(unittest.TestCase):
    def _manifest(self, *, csv=None, json_objects=None) -> dict:
        return {
            "manifest_version": 1,
            "scope": {
                "account_mode": "LIVE",
                "server": "HFMarketsKE-Live2",
                "symbol": "XAUUSD",
            },
            "csv": [] if csv is None else csv,
            "json": [] if json_objects is None else json_objects,
        }

    def test_empty_malformed_and_duplicate_ids_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "selection.json"
            for value in (
                self._manifest(),
                self._manifest(csv=[{
                    "object_id": "not-a-sha256",
                    "run_id": "LIVE|HFMarketsKE-Live2|run",
                    "relative_path": "ticks_XAUUSD_20261211_0000.csv",
                }]),
                self._manifest(json_objects=[{"object_id": "bad"}]),
                self._manifest(json_objects=[
                    {"object_id": "a" * 64},
                    {"object_id": "a" * 64},
                ]),
            ):
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(selection.SelectionManifestError):
                    selection.resolve_selection(path, catalogue_path=path, archive_root=Path(root))

    def test_invalid_manifest_cannot_fall_back_to_full_catalogue(self) -> None:
        config = worker.WorkerConfig(Path("/missing"), Path("/missing"), Path("/missing"))
        with mock.patch.object(worker, "_validate_input_paths", return_value=(
            Path("/catalogue"), Path("/archive"), Path("/database")
        )):
            result = worker.run_worker(config)
        self.assertEqual(result.exit_code, worker.EXIT_FATAL)
        self.assertIn("explicit selection manifest", result.summary["failure_samples"][0]["detail"])

    def test_csv_stream_excludes_every_unselected_key(self) -> None:
        chosen = SourcePathKey("family", "LIVE|HFMarketsKE-Live2|run-a", "chosen.csv")
        other = SourcePathKey("family", "LIVE|HFMarketsKE-Live2|run-a", "other.csv")
        selected = selection.ResolvedSelection((
            selection.ResolvedCsv(chosen, "a" * 64, "b" * 64, 1, "chosen.gz", 1, 1, "FIRST_SEEN"),
        ), ())
        bundle = SimpleNamespace(
            snapshot=SimpleNamespace(
                account_mode="LIVE", server="HFMarketsKE-Live2", symbol="XAUUSD",
                observations=(SimpleNamespace(relationship="FIRST_SEEN"),),
                head=SimpleNamespace(source_object_id="a" * 64, sha256="b" * 64,
                                     original_size=1, observation_id=1,
                                     observation_count=1),
            ),
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256="b" * 64,
            verified_tick_source=SimpleNamespace(archive_relative_path="chosen.gz"),
        )
        summary = worker._base_summary()
        db = duckdb.connect(":memory:")
        try:
            with mock.patch.object(
                worker.csv_catalogue, "read_source_path_inventory_page",
                return_value=SourcePathInventoryPage((chosen, other), None, False),
            ), mock.patch.object(worker, "read_source_path_state",
                return_value=SourcePathState("UNSEEN", None, None, None, None)), \
                mock.patch.object(worker.csv_catalogue, "build_path_snapshot", return_value=bundle), \
                mock.patch.object(worker, "apply_snapshot", return_value=AdmissionResult(
                    AdmissionAction.BASELINE, "BASELINE", "ok", "epoch"
                )) as apply:
                self.assertTrue(worker._run_csv_stream(
                    db, catalogue_path=Path("."), archive_root=Path("."),
                    summary=summary, selected=selected,
                ))
            self.assertEqual(apply.call_count, 1)
            self.assertEqual(summary["csv"]["candidates"], 1)
        finally:
            db.close()

    def test_bounded_csv_stream_does_not_validate_unselected_inventory_paths(self) -> None:
        chosen = SourcePathKey("family", "LIVE|HFMarketsKE-Live2|run-a", "chosen.csv")
        selected = selection.ResolvedSelection((
            selection.ResolvedCsv(
                chosen, "a" * 64, "b" * 64, 1, "chosen.gz", 1, 1, "FIRST_SEEN"
            ),
        ), ())
        bundle = SimpleNamespace(
            snapshot=SimpleNamespace(
                account_mode="LIVE", server="HFMarketsKE-Live2", symbol="XAUUSD",
                observations=(SimpleNamespace(relationship="FIRST_SEEN"),),
                head=SimpleNamespace(
                    source_object_id="a" * 64, sha256="b" * 64,
                    original_size=1, observation_id=1, observation_count=1,
                ),
            ),
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256="b" * 64,
            verified_tick_source=SimpleNamespace(archive_relative_path="chosen.gz"),
        )
        summary = worker._base_summary()
        db = duckdb.connect(":memory:")
        try:
            with mock.patch.object(
                worker.csv_catalogue,
                "read_source_path_inventory_page",
                side_effect=AssertionError("global inventory must not be read"),
            ), mock.patch.object(
                worker, "read_source_path_state",
                return_value=SourcePathState("UNSEEN", None, None, None, None),
            ), mock.patch.object(
                worker.csv_catalogue, "build_path_snapshot", return_value=bundle
            ), mock.patch.object(
                worker, "apply_snapshot",
                return_value=AdmissionResult(
                    AdmissionAction.BASELINE, "BASELINE", "ok", "epoch"
                ),
            ):
                self.assertTrue(worker._run_csv_stream(
                    db, catalogue_path=Path("."), archive_root=Path("."),
                    summary=summary, selected=selected,
                ))
            self.assertEqual(summary["csv"]["candidates"], 1)
            self.assertEqual(summary["integrity_failures"], 0)
        finally:
            db.close()

    def test_plan_only_uses_read_only_connection_and_does_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            catalogue = root / "catalogue"
            archive = root / "archive"
            database = root / "database.duckdb"
            catalogue.write_bytes(b"catalogue")
            archive.mkdir()
            db = duckdb.connect(str(database))
            from normalized_store_schema import initialize_normalized_store
            initialize_normalized_store(db)
            db.close()
            selected = selection.ResolvedSelection((), ())
            with mock.patch.object(worker.selection, "resolve_selection", return_value=selected), \
                mock.patch.object(worker.selection, "validate_csv_admission_without_writes") as validate:
                result = worker.run_worker(worker.WorkerConfig(
                    catalogue, archive, database,
                    selection_manifest_path=root / "selection.json",
                    plan_only=True,
                ))
            self.assertEqual(result.exit_code, worker.EXIT_COMPLETE)
            validate.assert_called_once()
            self.assertTrue(result.summary["plan_only"])
            check = duckdb.connect(str(database), read_only=True)
            try:
                self.assertEqual(check.execute("SELECT COUNT(*) FROM source_path_control").fetchone()[0], 0)
            finally:
                check.close()

