from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TOOL_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent
for item in (str(TOOL_DIR), str(TEST_DIR)):
    if item not in sys.path:
        sys.path.insert(0, item)

import duckdb

import archive_catalogue as catalogue
import json_snapshot_storage as json_storage
import normalized_ingestion_worker as worker
import publish_snapshots as publisher
from catalogue_snapshot import SourcePathInventoryCursor, SourcePathInventoryPage
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    EXPECTED_MODE,
    EXPECTED_SERVER,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    TICK_SOURCE_NAMESPACE,
)
from tick_fact_storage import TICK_V1_HEADERS
from source_admission import (
    AdmissionAction,
    AdmissionResult,
    SourcePathKey,
    SourcePathState,
    VerifiedTickSource,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
)
from test_publish_snapshots import make_packet


class NormalizedIngestionWorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-m11-worker-")
        self.root = Path(self.temp.name)
        self.catalogue_path = self.root / "index.sqlite3"
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        connection = catalogue.connect_catalogue(self.catalogue_path)
        connection.close()
        self.database_path = self._new_database(self.root / "research.duckdb")

    def tearDown(self) -> None:
        self.temp.cleanup()

    @staticmethod
    def _new_database(path: Path) -> Path:
        db = duckdb.connect(str(path))
        try:
            from normalized_store_schema import initialize_normalized_store
            initialize_normalized_store(db)
        finally:
            db.close()
        return path

    def _config(self, *, root: Path | None = None) -> worker.WorkerConfig:
        root = root or self.root
        return worker.WorkerConfig(
            catalogue_path=root / "index.sqlite3",
            archive_root=root / "archive",
            database_path=root / "research.duckdb",
            full_catalogue=True,
        )

    @staticmethod
    def _payload(snapshot_id: str) -> bytes:
        packet = make_packet(snapshot_id)
        return json.dumps(
            packet,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

    def _register_json_snapshot(
        self,
        *,
        snapshot_id: str = "XAUUSD_20261120_0930_worker",
        root: Path | None = None,
    ) -> dict:
        root = root or self.root
        payload = self._payload(snapshot_id)
        connection = catalogue.connect_catalogue(root / "index.sqlite3")
        try:
            object_id = catalogue.archive_published_snapshot(
                connection,
                root / "archive",
                snapshot_id=snapshot_id,
                payload=payload,
                account_mode="real",
                server=EXPECTED_SERVER,
                run_id=None,
                schema_version=publisher.SCHEMA_VERSION,
            )
            connection.commit()
            row = connection.execute(
                """
                SELECT snapshot_object_id, snapshot_id, run_id, account_mode, server,
                       sha256, original_size, archive_path, schema_version, published_utc
                FROM snapshot_objects
                WHERE snapshot_object_id=?
                """,
                (object_id,),
            ).fetchone()
            self.assertIsNotNone(row)
            return dict(zip(
                (
                    "snapshot_object_id", "snapshot_id", "run_id", "account_mode",
                    "server", "sha256", "original_size", "archive_path",
                    "schema_version", "published_utc",
                ),
                row,
                strict=True,
            ))
        finally:
            connection.close()

    def _register_tick_source(
        self,
        *,
        root: Path | None = None,
        source_run_id: str = "worker-csv-run",
    ) -> tuple[str, str]:
        root = root or self.root
        run_id = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{source_run_id}"
        filename = "ticks_XAUUSD_20261118_1000.csv"
        relative_path = (
            f"JollaResearch/HFM/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
            f"{source_run_id}/{filename}"
        )
        # The inventory adapter requires the collector's identity fields, but
        # the transactional tick archive writer validates the complete ordered
        # 25-column v1 contract. Keep this end-to-end fixture on that canonical
        # contract rather than the smaller identity-header subset.
        headers = list(TICK_V1_HEADERS)
        row = {
            "symbol": "XAUUSD",
            "run_id": source_run_id,
            "batch_sequence": "1",
            "tick_sequence": "1",
            "tick_time_server": "2026.11.18 10:00:00",
            "tick_time_msc_server": "1794996000000",
            "receive_server_time_calculated": "2026.11.18 10:00:01",
            "last_quote_server_time": "2026.11.18 10:00:00",
            "receive_gmt_time": "2026.11.18 08:00:01",
            "receive_local_time": "2026.11.18 11:00:01",
            "calculated_server_minus_gmt_seconds": "7200",
            "last_quote_lag_ms": "1000",
            "clock_quality": "fresh_quote_crosscheck",
            "tick_age_calculated_server_ms": "1000",
            "flags": "1030",
            "bid": "4000.00",
            "ask": "4000.10",
            "last": "0.00",
            "volume": "0",
            "volume_real": "0.00000000",
            "boundary_status": "VERIFIED",
            "copy_error": "0",
            "batch_returned_count": "1",
            "batch_fresh_count": "1",
            "batch_capped": "false",
        }
        self.assertEqual(tuple(headers), TICK_V1_HEADERS)
        rows = [[row[field] for field in headers]]
        from io import StringIO
        buffer = StringIO(newline="")
        csv.writer(buffer, lineterminator="\n").writerow(headers)
        csv.writer(buffer, lineterminator="\n").writerows(rows)
        payload = buffer.getvalue().encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        header_fp = catalogue.header_fingerprint(headers)
        archive_relative = (
            f"runs/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
            f"{source_run_id}/{filename}.{digest[:16]}.gz"
        )

        connection = catalogue.connect_catalogue(root / "index.sqlite3")
        try:
            now = catalogue.utc_now()
            connection.execute(
                """
                INSERT INTO runs
                    (run_id, source_path, account_mode, server,
                     first_seen_utc, last_ingested_utc)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    "/synthetic/immutable-catalogue-fixture",
                    EXPECTED_MODE,
                    EXPECTED_SERVER,
                    now,
                    now,
                ),
            )
            _, original_size, stored_archive_path = catalogue.publish_immutable_gzip(
                root / "archive",
                archive_relative,
                payload,
                expected_sha256=digest,
            )
            plan = catalogue.plan_source_observation(
                connection,
                run_id=run_id,
                relative_path=relative_path,
                observed_sha256=digest,
                observed_size=original_size,
            )
            catalogue.commit_source_observation(
                connection,
                plan,
                run_id=run_id,
                relative_path=relative_path,
                observed_sha256=digest,
                observed_size=original_size,
                archive_path=stored_archive_path,
                content_type="csv",
                record_count=1,
                header_fp=header_fp,
            )
            connection.execute(
                """
                INSERT INTO chunks
                    (run_id, relative_path, sha256, original_size, archive_path,
                     row_count, validation_status, ingested_utc)
                VALUES (?, ?, ?, ?, ?, ?, 'valid', ?)
                """,
                (
                    run_id,
                    relative_path,
                    digest,
                    original_size,
                    stored_archive_path,
                    1,
                    catalogue.utc_now(),
                ),
            )
            connection.commit()
        finally:
            connection.close()
        return run_id, relative_path


    def _register_csv_sources(
        self,
        *,
        source_run_id: str,
        sources: list[tuple[str, tuple[str, ...], list[list[str]]]],
    ) -> dict[str, str]:
        """Publish and catalogue a real multi-family synthetic CSV run."""
        run_id = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{source_run_id}"
        connection = catalogue.connect_catalogue(self.catalogue_path)
        published: dict[str, str] = {}
        try:
            now = catalogue.utc_now()
            connection.execute(
                """
                INSERT INTO runs
                    (run_id, source_path, account_mode, server,
                     first_seen_utc, last_ingested_utc)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    "/synthetic/immutable-multi-family-worker-fixture",
                    EXPECTED_MODE,
                    EXPECTED_SERVER,
                    now,
                    now,
                ),
            )
            for filename, headers, rows in sources:
                relative_path = (
                    f"JollaResearch/HFM/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
                    f"{source_run_id}/{filename}"
                )
                buffer = io.StringIO(newline="")
                writer = csv.writer(buffer, lineterminator="\n")
                writer.writerow(headers)
                writer.writerows(rows)
                payload = buffer.getvalue().encode("utf-8")
                digest = hashlib.sha256(payload).hexdigest()
                archive_relative = (
                    f"runs/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
                    f"{source_run_id}/{filename}.{digest[:16]}.gz"
                )
                _, original_size, stored_archive_path = catalogue.publish_immutable_gzip(
                    self.archive_root,
                    archive_relative,
                    payload,
                    expected_sha256=digest,
                )
                plan = catalogue.plan_source_observation(
                    connection,
                    run_id=run_id,
                    relative_path=relative_path,
                    observed_sha256=digest,
                    observed_size=original_size,
                )
                self.assertEqual(plan.relationship, "FIRST_SEEN")
                catalogue.commit_source_observation(
                    connection,
                    plan,
                    run_id=run_id,
                    relative_path=relative_path,
                    observed_sha256=digest,
                    observed_size=original_size,
                    archive_path=stored_archive_path,
                    content_type="csv",
                    record_count=len(rows),
                    header_fp=catalogue.header_fingerprint(headers),
                )
                connection.execute(
                    """
                    INSERT INTO chunks
                        (run_id, relative_path, sha256, original_size, archive_path,
                         row_count, validation_status, ingested_utc)
                    VALUES (?, ?, ?, ?, ?, ?, 'valid', ?)
                    """,
                    (
                        run_id,
                        relative_path,
                        digest,
                        original_size,
                        stored_archive_path,
                        len(rows),
                        catalogue.utc_now(),
                    ),
                )
                published[filename] = stored_archive_path
            connection.commit()
        finally:
            connection.close()
        return published

    def _append_tick_partial_tail(self, *, run_id: str, relative_path: str) -> str:
        """Add a byte-exact APPEND_ONLY observation with one incomplete final row."""
        connection = catalogue.connect_catalogue(self.catalogue_path)
        try:
            previous = connection.execute(
                """
                SELECT sha256, archive_path
                FROM chunks
                WHERE run_id=? AND relative_path=?
                ORDER BY id DESC
                LIMIT 1
                """,
                (run_id, relative_path),
            ).fetchone()
            self.assertIsNotNone(previous)
            previous_sha256, previous_archive = previous
            previous_raw = gzip.decompress(
                (self.archive_root / previous_archive).read_bytes()
            )

            values = [
                "XAUUSD",
                run_id.split("|", 2)[2],
                "1",
                "2",
                "2026.11.18 10:00:01",
                "1794996001000",
                "2026.11.18 10:00:02",
                "2026.11.18 10:00:01",
                "2026.11.18 08:00:02",
                "2026.11.18 11:00:02",
                "7200",
                "1000",
                "fresh_quote_crosscheck",
                "1000",
                "1030",
                "4000.00",
                "4000.10",
                "0.00",
                "0",
                "0.00000000",
                "VERIFIED",
                "0",
                "1",
                "1",
                "false",
            ]
            fragment = io.StringIO(newline="")
            csv.writer(fragment, lineterminator="\n").writerow(values[:-1])
            raw = previous_raw + fragment.getvalue().rstrip("\n").encode("utf-8")
            digest = hashlib.sha256(raw).hexdigest()
            filename = Path(relative_path).name
            archive_relative = (
                f"runs/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
                f"{run_id.split('|', 2)[2]}/{filename}.{digest[:16]}.gz"
            )
            _, original_size, stored_archive_path = catalogue.publish_immutable_gzip(
                self.archive_root,
                archive_relative,
                raw,
                expected_sha256=digest,
            )
            plan = catalogue.plan_source_observation(
                connection,
                run_id=run_id,
                relative_path=relative_path,
                observed_sha256=digest,
                observed_size=original_size,
                previous_bytes=previous_raw,
                observed_bytes=raw,
            )
            self.assertEqual(plan.relationship, "APPEND_ONLY")
            # Catalogue counts describe observed logical CSV rows, including
            # the unterminated final candidate. The verifier separately derives
            # one complete row for fact admission and one incomplete tail row.
            observed_row_count = 2
            catalogue.commit_source_observation(
                connection,
                plan,
                run_id=run_id,
                relative_path=relative_path,
                observed_sha256=digest,
                observed_size=original_size,
                archive_path=stored_archive_path,
                content_type="csv",
                record_count=observed_row_count,
                header_fp=catalogue.header_fingerprint(TICK_V1_HEADERS),
            )
            connection.execute(
                """
                INSERT INTO chunks
                    (run_id, relative_path, sha256, original_size, archive_path,
                     row_count, validation_status, ingested_utc)
                VALUES (?, ?, ?, ?, ?, ?, 'valid', ?)
                """,
                (
                    run_id,
                    relative_path,
                    digest,
                    original_size,
                    stored_archive_path,
                    observed_row_count,
                    catalogue.utc_now(),
                ),
            )
            connection.commit()
            metadata_counts = connection.execute(
                """
                SELECT so.record_count, c.row_count
                FROM source_objects AS so
                JOIN chunks AS c
                  ON c.run_id=so.run_id
                 AND c.relative_path=so.relative_path
                 AND c.sha256=so.sha256
                WHERE so.run_id=? AND so.relative_path=? AND so.sha256=?
                """,
                (run_id, relative_path, digest),
            ).fetchone()
            self.assertEqual(metadata_counts, (2, 2))
            return digest
        finally:
            connection.close()

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = os.pathsep.join(
            [str(TOOL_DIR), str(TEST_DIR), env.get("PYTHONPATH", "")]
        )
        return subprocess.run(
            [sys.executable, "-B", str(TOOL_DIR / "normalized_ingestion_worker.py"), *args],
            cwd=str(TOOL_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )

    def _kill_worker_at_boundary(
        self,
        *,
        mode: str,
        root: Path,
    ) -> None:
        marker = root / f"{mode}.ready"
        script = textwrap.dedent(
            """
            import sys
            import time
            from pathlib import Path
            from normalized_ingestion_worker import WorkerConfig, run_worker

            mode = sys.argv[1]
            marker = Path(sys.argv[2])
            catalogue = Path(sys.argv[3])
            archive_root = Path(sys.argv[4])
            database = Path(sys.argv[5])

            def pause():
                marker.write_text("ready", encoding="utf-8")
                while True:
                    time.sleep(1)

            class Hooks:
                def after_csv_fact_write(self, *args):
                    if mode == "csv-before":
                        pause()

                def after_csv_commit(self, *args):
                    if mode == "csv-after":
                        pause()

                def before_json_commit(self, *args):
                    if mode == "json-before":
                        pause()

                def after_json_commit(self, *args):
                    if mode == "json-after":
                        pause()

            result = run_worker(
                WorkerConfig(catalogue, archive_root, database, full_catalogue=True),
                hooks=Hooks(),
            )
            print(result.exit_code)
            """
        )
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = str(TOOL_DIR) + os.pathsep + str(TEST_DIR)
        process = subprocess.Popen(
            [
                sys.executable,
                "-B",
                "-c",
                script,
                mode,
                str(marker),
                str(root / "index.sqlite3"),
                str(root / "archive"),
                str(root / "research.duckdb"),
            ],
            cwd=str(TOOL_DIR),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 30
        while not marker.exists():
            if process.poll() is not None:
                stdout, stderr = process.communicate()
                self.fail(
                    f"worker exited before {mode} boundary; "
                    f"returncode={process.returncode}\nstdout={stdout}\nstderr={stderr}"
                )
            if time.monotonic() >= deadline:
                process.kill()
                stdout, stderr = process.communicate(timeout=10)
                self.fail(
                    f"worker did not reach {mode} boundary; "
                    f"stdout={stdout}\nstderr={stderr}"
                )
            time.sleep(0.025)
        process.kill()
        stdout, stderr = process.communicate(timeout=15)
        self.assertEqual(process.returncode, -signal.SIGKILL, (stdout, stderr))

    def test_empty_catalogue_completes_both_streams(self) -> None:
        result = worker.run_worker(self._config())
        self.assertEqual(result.exit_code, worker.EXIT_COMPLETE)
        self.assertTrue(result.summary["csv"]["complete"])
        self.assertTrue(result.summary["json"]["complete"])
        self.assertEqual(result.summary["csv"]["candidates"], 0)
        self.assertEqual(result.summary["json"]["candidates"], 0)
        self.assertEqual(result.summary["schema_version"], 2)
        self.assertTrue(result.summary["not_global_snapshot"])
        self.assertTrue(Path(f"{self.database_path}.writer.lock").is_file())

    def test_csv_baseline_and_exact_replay_use_existing_admission_writer(self) -> None:
        run_id, relative_path = self._register_tick_source()
        first = worker.run_worker(self._config())
        self.assertEqual(first.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(first.summary["csv"]["actions"]["BASELINE"], 1)
        self.assertEqual(first.summary["json"]["complete"], True)

        db = duckdb.connect(str(self.database_path), read_only=True)
        try:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0],
                1,
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM source_path_control").fetchone()[0],
                1,
            )
        finally:
            db.close()

        second = worker.run_worker(self._config())
        self.assertEqual(second.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(second.summary["csv"]["actions"]["NOOP"], 1)
        db = duckdb.connect(str(self.database_path), read_only=True)
        try:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 1)
            state = db.execute(
                """
                SELECT state FROM source_path_control
                WHERE run_id=? AND source_relative_path=?
                """,
                (run_id, relative_path),
            ).fetchone()
            self.assertEqual(state, ("ACTIVE",))
        finally:
            db.close()

    def test_json_projection_inserts_once_then_replays_as_noop(self) -> None:
        self._register_json_snapshot()
        first = worker.run_worker(self._config())
        self.assertEqual(first.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(first.summary["json"]["inserted"], 1)
        self.assertEqual(first.summary["json"]["noop"], 0)

        second = worker.run_worker(self._config())
        self.assertEqual(second.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(second.summary["json"]["inserted"], 0)
        self.assertEqual(second.summary["json"]["noop"], 1)

        db = duckdb.connect(str(self.database_path), read_only=True)
        try:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM snapshot_object_facts").fetchone()[0],
                1,
            )
            parent_count = db.execute("SELECT child_count FROM snapshot_object_facts").fetchone()[0]
            actual_children = db.execute("SELECT COUNT(*) FROM snapshot_json_occurrences").fetchone()[0]
            self.assertEqual(parent_count, actual_children)
        finally:
            db.close()

    def test_missing_json_archive_is_integrity_failure_not_retryable(self) -> None:
        row = self._register_json_snapshot()
        (self.archive_root / row["archive_path"]).unlink()
        result = worker.run_worker(self._config())
        self.assertEqual(result.exit_code, worker.EXIT_INTEGRITY)
        self.assertEqual(result.summary["integrity_failures"], 1)
        self.assertEqual(result.summary["retryable_failures"], 0)
        self.assertTrue(result.summary["json"]["complete"])
        self.assertEqual(result.summary["json"]["inserted"], 0)

    def test_typed_json_catalogue_unavailability_is_retryable_at_stream_level(self) -> None:
        error = json_storage.SnapshotCatalogueUnavailableError("synthetic SQLite busy")
        with mock.patch.object(
            worker.json_storage,
            "read_catalogued_snapshot_page",
            side_effect=error,
        ):
            result = worker.run_worker(self._config())
        self.assertEqual(result.exit_code, worker.EXIT_RETRYABLE)
        self.assertTrue(result.summary["csv"]["complete"])
        self.assertFalse(result.summary["json"]["complete"])
        self.assertEqual(result.summary["retryable_failures"], 1)

    def test_schema_v1_is_rejected_without_worker_migration(self) -> None:
        db = duckdb.connect(str(self.database_path))
        try:
            db.execute("UPDATE normalized_store_schema SET schema_version=1")
        finally:
            db.close()
        result = worker.run_worker(self._config())
        self.assertEqual(result.exit_code, worker.EXIT_FATAL)
        self.assertEqual(result.summary["schema_version"], None)
        self.assertEqual(result.summary["csv"]["pages"], 0)
        self.assertEqual(result.summary["json"]["pages"], 0)
        db = duckdb.connect(str(self.database_path), read_only=True)
        try:
            self.assertEqual(
                db.execute("SELECT schema_version FROM normalized_store_schema").fetchone()[0],
                1,
            )
        finally:
            db.close()

    def test_missing_database_is_not_created_or_opened(self) -> None:
        missing = self.root / "missing.duckdb"
        result = worker.run_worker(
            worker.WorkerConfig(
                catalogue_path=self.catalogue_path,
                archive_root=self.archive_root,
                database_path=missing,
            )
        )
        self.assertEqual(result.exit_code, worker.EXIT_FATAL)
        self.assertFalse(missing.exists())
        self.assertFalse(Path(f"{missing}.writer.lock").exists())

    def test_cli_requires_explicit_paths_and_runs_the_real_entrypoint(self) -> None:
        missing_args = self._run_cli()
        self.assertEqual(missing_args.returncode, worker.EXIT_FATAL)
        missing_summary = json.loads(missing_args.stdout)
        self.assertEqual(missing_summary["exit_status"], worker.EXIT_FATAL)

        complete = self._run_cli(
            "--catalogue", str(self.catalogue_path),
            "--archive-root", str(self.archive_root),
            "--database", str(self.database_path),
            "--full-catalogue",
        )
        self.assertEqual(complete.returncode, worker.EXIT_COMPLETE, complete.stderr)
        output = json.loads(complete.stdout)
        self.assertTrue(output["csv"]["complete"])
        self.assertTrue(output["json"]["complete"])

    def test_manifest_gate_survives_page_boundary_before_clock(self) -> None:
        run_id = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|gate-cross-page"
        manifest_path = (
            f"JollaResearch/HFM/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
            "gate-cross-page/manifest.csv"
        )
        clock_path = (
            f"JollaResearch/HFM/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
            "gate-cross-page/clock_samples.csv"
        )
        manifest_key = SourcePathKey(MANIFEST_HISTORY_SOURCE_NAMESPACE, run_id, manifest_path)
        clock_key = SourcePathKey(CLOCK_SAMPLE_SOURCE_NAMESPACE, run_id, clock_path)
        cursor = SourcePathInventoryCursor(run_id, 0, manifest_path)
        pages = [
            SourcePathInventoryPage((manifest_key,), cursor, True),
            SourcePathInventoryPage((clock_key,), None, False),
        ]
        bundle = SimpleNamespace(
            snapshot=object(),
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256="a" * 64,
            verified_tick_source=object(),
        )
        states = SourcePathState("UNSEEN", None, None, None, None)
        results = [
            AdmissionResult(AdmissionAction.BASELINE, "BASELINE", "manifest accepted", "manifest-epoch"),
            AdmissionResult(AdmissionAction.BASELINE, "BASELINE", "clock accepted", "clock-epoch"),
        ]

        summary = worker._base_summary()
        db = duckdb.connect(":memory:")
        try:
            with mock.patch.object(
                worker.csv_catalogue,
                "read_source_path_inventory_page",
                side_effect=pages,
            ) as inventory, mock.patch.object(
                worker,
                "read_source_path_state",
                return_value=states,
            ), mock.patch.object(
                worker.csv_catalogue,
                "build_path_snapshot",
                return_value=bundle,
            ) as build, mock.patch.object(
                worker,
                "apply_snapshot",
                side_effect=results,
            ) as apply, mock.patch.object(
                worker,
                "get_verified_xauusd_manifest_scope",
                return_value=SimpleNamespace(source_epoch_id="manifest-epoch"),
            ) as scope:
                completed = worker._run_csv_stream(
                    db,
                    catalogue_path=self.catalogue_path,
                    archive_root=self.archive_root,
                    summary=summary,
                )
        finally:
            db.close()
        self.assertTrue(completed)
        self.assertEqual(inventory.call_count, 2)
        self.assertEqual(build.call_count, 2)
        self.assertEqual(apply.call_count, 2)
        scope.assert_called_once_with(mock.ANY, run_id)
        self.assertEqual(summary["dependency_blocked"], 0)
        self.assertTrue(summary["csv"]["complete"])

    def test_manifest_gate_does_not_leak_into_a_later_run(self) -> None:
        run_a = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|gate-run-a"
        run_b = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|gate-run-b"
        manifest_path = f"JollaResearch/HFM/{EXPECTED_MODE}/{EXPECTED_SERVER}/gate-run-a/manifest.csv"
        clock_path = f"JollaResearch/HFM/{EXPECTED_MODE}/{EXPECTED_SERVER}/gate-run-b/clock_samples.csv"
        manifest_key = SourcePathKey(MANIFEST_HISTORY_SOURCE_NAMESPACE, run_a, manifest_path)
        clock_key = SourcePathKey(CLOCK_SAMPLE_SOURCE_NAMESPACE, run_b, clock_path)
        pages = [SourcePathInventoryPage((manifest_key, clock_key), None, False)]
        bundle = SimpleNamespace(
            snapshot=object(),
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256="b" * 64,
            verified_tick_source=object(),
        )
        result = AdmissionResult(AdmissionAction.BASELINE, "BASELINE", "manifest accepted", "epoch-a")
        summary = worker._base_summary()
        db = duckdb.connect(":memory:")
        try:
            with mock.patch.object(
                worker.csv_catalogue,
                "read_source_path_inventory_page",
                side_effect=pages,
            ), mock.patch.object(
                worker,
                "read_source_path_state",
                return_value=SourcePathState("UNSEEN", None, None, None, None),
            ), mock.patch.object(
                worker.csv_catalogue,
                "build_path_snapshot",
                return_value=bundle,
            ), mock.patch.object(
                worker,
                "apply_snapshot",
                return_value=result,
            ) as apply, mock.patch.object(
                worker,
                "get_verified_xauusd_manifest_scope",
                return_value=SimpleNamespace(source_epoch_id="epoch-a"),
            ):
                completed = worker._run_csv_stream(
                    db,
                    catalogue_path=self.catalogue_path,
                    archive_root=self.archive_root,
                    summary=summary,
                )
            self.assertTrue(completed)
            self.assertEqual(apply.call_count, 1)
            self.assertEqual(summary["dependency_blocked"], 1)
            self.assertEqual(summary["blocked"], 1)
        finally:
            db.close()


    def test_worker_admits_all_ten_csv_families_end_to_end(self) -> None:
        from collector_csv_contracts import (
            CLOCK_SAMPLE_SOURCE_NAMESPACE,
            CLOCK_SAMPLE_V1_HEADERS,
            COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            COLLECTOR_EVENTS_V1_HEADERS,
            COMPLETED_BAR_SOURCE_NAMESPACE,
            COMPLETED_BAR_V1_HEADERS,
            FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
            FORMING_BAR_SAMPLE_V1_HEADERS,
            MANIFEST_HISTORY_V1_HEADERS,
            MANIFEST_HISTORY_SOURCE_NAMESPACE,
            POLL_METRICS_SOURCE_NAMESPACE,
            POLL_METRICS_V1_HEADERS,
            QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
            QUOTE_SNAPSHOT_V1_HEADERS,
            SESSIONS_SOURCE_NAMESPACE,
            SESSIONS_V1_HEADERS,
            SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
            SYMBOL_SPECIFICATION_V1_HEADERS,
        )
        from test_bar_source_adapters import completed_row, forming_row
        from test_clock_samples_adapter import clock_row
        from test_manifest_history_adapter import manifest_rows
        from test_quote_snapshot_adapter import quote_row
        from test_session_symbol_specification_adapters import (
            session_row,
            specification_row,
        )
        from test_source_family_dispatch import event_row, poll_row
        from test_source_family_dispatch import (
            EVENT_FACT_TABLE,
            MANIFEST_FACT_TABLE,
            POLL_FACT_TABLE,
            QUOTE_FACT_TABLE,
        )
        from clock_samples_storage import CLOCK_FACT_TABLE
        from completed_bars_storage import COMPLETED_BAR_FACT_TABLE
        from forming_bar_samples_storage import FORMING_BAR_FACT_TABLE
        from sessions_storage import SESSION_FACT_TABLE
        from symbol_specifications_storage import SYMBOL_SPECIFICATION_FACT_TABLE

        source_run_id = "worker-all-ten-families"
        tick = {
            "symbol": "XAUUSD",
            "run_id": source_run_id,
            "batch_sequence": "1",
            "tick_sequence": "1",
            "tick_time_server": "2026.11.18 10:00:00",
            "tick_time_msc_server": "1794996000000",
            "receive_server_time_calculated": "2026.11.18 10:00:01",
            "last_quote_server_time": "2026.11.18 10:00:00",
            "receive_gmt_time": "2026.11.18 08:00:01",
            "receive_local_time": "2026.11.18 11:00:01",
            "calculated_server_minus_gmt_seconds": "7200",
            "last_quote_lag_ms": "1000",
            "clock_quality": "fresh_quote_crosscheck",
            "tick_age_calculated_server_ms": "1000",
            "flags": "1030",
            "bid": "4000.00",
            "ask": "4000.10",
            "last": "0.00",
            "volume": "0",
            "volume_real": "0.00000000",
            "boundary_status": "VERIFIED",
            "copy_error": "0",
            "batch_returned_count": "1",
            "batch_fresh_count": "1",
            "batch_capped": "false",
        }
        manifest = [
            (field, source_run_id if field == "run_id" else value)
            for field, value in manifest_rows()
        ]
        poll = poll_row(run_id=source_run_id)
        event = event_row(run_id=source_run_id)
        sources = [
            ("ticks_XAUUSD_20261118_1000.csv", TICK_V1_HEADERS, [[tick[field] for field in TICK_V1_HEADERS]]),
            ("tick_poll_metrics.csv", POLL_METRICS_V1_HEADERS, [[poll[field] for field in POLL_METRICS_V1_HEADERS]]),
            ("events.csv", COLLECTOR_EVENTS_V1_HEADERS, [[event[field] for field in COLLECTOR_EVENTS_V1_HEADERS]]),
            ("quote_snapshots.csv", QUOTE_SNAPSHOT_V1_HEADERS, [[quote_row()[field] for field in QUOTE_SNAPSHOT_V1_HEADERS]]),
            ("manifest.csv", MANIFEST_HISTORY_V1_HEADERS, [list(pair) for pair in manifest]),
            ("clock_samples.csv", CLOCK_SAMPLE_V1_HEADERS, [[clock_row()[field] for field in CLOCK_SAMPLE_V1_HEADERS]]),
            ("bars_XAUUSD_PERIOD_M1_20261119.csv", COMPLETED_BAR_V1_HEADERS, [[completed_row()[field] for field in COMPLETED_BAR_V1_HEADERS]]),
            ("forming_bars.csv", FORMING_BAR_SAMPLE_V1_HEADERS, [[forming_row()[field] for field in FORMING_BAR_SAMPLE_V1_HEADERS]]),
            ("sessions.csv", SESSIONS_V1_HEADERS, [[session_row()[field] for field in SESSIONS_V1_HEADERS]]),
            ("symbols.csv", SYMBOL_SPECIFICATION_V1_HEADERS, [[specification_row()[field] for field in SYMBOL_SPECIFICATION_V1_HEADERS]]),
        ]
        self._register_csv_sources(source_run_id=source_run_id, sources=sources)

        result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_COMPLETE, result.summary)
        self.assertEqual(result.summary["csv"]["candidates"], 10)
        self.assertEqual(result.summary["csv"]["actions"]["BASELINE"], 10)
        self.assertEqual(result.summary["csv"]["actions"]["DEFER"], 0)
        self.assertEqual(result.summary["quarantined"], 0)
        self.assertEqual(result.summary["retryable_failures"], 0)
        self.assertEqual(result.summary["integrity_failures"], 0)
        self.assertTrue(result.summary["csv"]["complete"])
        self.assertTrue(result.summary["json"]["complete"])

        expected_namespaces = {
            TICK_SOURCE_NAMESPACE,
            POLL_METRICS_SOURCE_NAMESPACE,
            COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
            MANIFEST_HISTORY_SOURCE_NAMESPACE,
            CLOCK_SAMPLE_SOURCE_NAMESPACE,
            COMPLETED_BAR_SOURCE_NAMESPACE,
            FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
            SESSIONS_SOURCE_NAMESPACE,
            SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
        }
        db = duckdb.connect(str(self.database_path), read_only=True)
        try:
            controls = db.execute(
                """
                SELECT source_namespace, state
                FROM source_path_control
                WHERE run_id=?
                ORDER BY source_namespace
                """,
                (f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{source_run_id}",),
            ).fetchall()
            self.assertEqual({row[0] for row in controls}, expected_namespaces)
            self.assertEqual({row[1] for row in controls}, {"ACTIVE"})
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0],
                10,
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM source_admission_events WHERE event_type='BASELINE_ACCEPTED'").fetchone()[0],
                10,
            )
            self.assertEqual(
                db.execute("SELECT scope_status FROM collector_manifest_run_scope").fetchone(),
                ("VERIFIED_XAUUSD",),
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM clock_source_manifest_bindings").fetchone()[0],
                1,
            )
            for table in (
                "tick_facts",
                POLL_FACT_TABLE,
                EVENT_FACT_TABLE,
                QUOTE_FACT_TABLE,
                MANIFEST_FACT_TABLE,
                CLOCK_FACT_TABLE,
                COMPLETED_BAR_FACT_TABLE,
                FORMING_BAR_FACT_TABLE,
                SESSION_FACT_TABLE,
                SYMBOL_SPECIFICATION_FACT_TABLE,
            ):
                self.assertGreater(
                    db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                    0,
                    table,
                )
        finally:
            db.close()


    def test_typed_csv_page_integrity_stops_only_csv_without_quarantine(self) -> None:
        error = worker.csv_catalogue.CatalogueIntegrityError(
            "INVENTORY_CORRUPT",
            "synthetic unreadable candidate inventory",
        )
        with mock.patch.object(
            worker.csv_catalogue,
            "read_source_path_inventory_page",
            side_effect=error,
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_INTEGRITY)
        self.assertEqual(result.summary["csv"]["stopped_reason"], "CATALOGUE_INTEGRITY")
        self.assertFalse(result.summary["csv"]["complete"])
        self.assertTrue(result.summary["json"]["complete"])
        self.assertEqual(result.summary["quarantined"], 0)

    def test_unknown_csv_admission_failure_is_fatal_and_stops_worker(self) -> None:
        self._register_tick_source(source_run_id="worker-fatal-admission-run")
        with mock.patch.object(
            worker,
            "apply_snapshot",
            side_effect=RuntimeError("synthetic unclassified writer failure"),
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_FATAL)
        self.assertEqual(result.summary["csv"]["stopped_reason"], "ADMISSION_WRITE_FAILURE")
        self.assertEqual(result.summary["fatal_failures"], 1)
        self.assertEqual(result.summary["json"]["pages"], 0)
        self.assertFalse(result.summary["json"]["complete"])

    def test_unexpected_json_page_error_is_fatal_after_csv_completes(self) -> None:
        with mock.patch.object(
            worker.json_storage,
            "read_catalogued_snapshot_page",
            side_effect=RuntimeError("synthetic unexpected JSON page failure"),
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_FATAL)
        self.assertTrue(result.summary["csv"]["complete"])
        self.assertEqual(result.summary["json"]["stopped_reason"], "UNEXPECTED_PAGE_ERROR")
        self.assertFalse(result.summary["json"]["complete"])
        self.assertEqual(result.summary["fatal_failures"], 1)

    def test_real_partial_tail_append_is_deferred_without_checkpoint_advance(self) -> None:
        run_id, relative_path = self._register_tick_source(source_run_id="worker-defer-run")
        first = worker.run_worker(self._config())
        self.assertEqual(first.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(first.summary["csv"]["actions"]["BASELINE"], 1)

        deferred_digest = self._append_tick_partial_tail(run_id=run_id, relative_path=relative_path)
        deferred = worker.run_worker(self._config())

        self.assertEqual(deferred.exit_code, worker.EXIT_RETRYABLE, deferred.summary)
        self.assertEqual(deferred.summary["csv"]["actions"]["DEFER"], 1)
        self.assertEqual(deferred.summary["deferred"], 1)
        self.assertEqual(deferred.summary["retryable_failures"], 1)
        self.assertEqual(deferred.summary["csv"]["complete"], True)
        db = duckdb.connect(str(self.database_path), read_only=True)
        try:
            checkpoint = db.execute(
                """
                SELECT accepted_observation_id, accepted_observation_count,
                       record_count, source_sha256
                FROM source_path_checkpoints
                """
            ).fetchone()
            self.assertEqual(checkpoint[0:3], (1, 1, 1))
            self.assertNotEqual(checkpoint[3], deferred_digest)
            state = db.execute(
                "SELECT state FROM source_path_control WHERE run_id=? AND source_relative_path=?",
                (run_id, relative_path),
            ).fetchone()
            self.assertEqual(state, ("ACTIVE",))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 1)
        finally:
            db.close()

    def test_typed_catalogue_integrity_failure_persists_quarantine(self) -> None:
        run_id, relative_path = self._register_tick_source(source_run_id="worker-quarantine-run")
        connection = catalogue.connect_catalogue(self.catalogue_path)
        try:
            archive_relative = connection.execute(
                "SELECT archive_path FROM chunks WHERE run_id=? AND relative_path=?",
                (run_id, relative_path),
            ).fetchone()[0]
        finally:
            connection.close()
        archive_path = self.archive_root / archive_relative
        compressed = bytearray(archive_path.read_bytes())
        compressed[-8] ^= 0x01
        archive_path.write_bytes(compressed)

        result = worker.run_worker(self._config())
        self.assertEqual(result.exit_code, worker.EXIT_INTEGRITY, result.summary)
        self.assertEqual(result.summary["quarantined"], 1)
        self.assertEqual(result.summary["integrity_failures"], 1)
        self.assertEqual(result.summary["retryable_failures"], 0)

        from source_admission import read_source_path_state

        db = duckdb.connect(str(self.database_path))
        try:
            state = read_source_path_state(
                db,
                SourcePathKey(TICK_SOURCE_NAMESPACE, run_id, relative_path),
            )
            self.assertEqual(state.state, "QUARANTINED")
        finally:
            db.close()

    def test_transient_csv_candidate_error_never_quarantines(self) -> None:
        run_id, relative_path = self._register_tick_source(source_run_id="worker-transient-csv-run")
        with mock.patch.object(
            worker.csv_catalogue,
            "build_path_snapshot",
            side_effect=worker.csv_catalogue.CatalogueUnavailableError("synthetic archive I/O"),
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_RETRYABLE)
        self.assertEqual(result.summary["retryable_failures"], 1)
        self.assertEqual(result.summary["quarantined"], 0)
        db = duckdb.connect(str(self.database_path), read_only=True)
        try:
            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*) FROM source_path_control WHERE run_id=? AND source_relative_path=?",
                    (run_id, relative_path),
                ).fetchone()[0],
                0,
            )
        finally:
            db.close()

    def test_typed_csv_page_unavailability_stops_only_csv_stream(self) -> None:
        with mock.patch.object(
            worker.csv_catalogue,
            "read_source_path_inventory_page",
            side_effect=worker.csv_catalogue.CatalogueUnavailableError("synthetic SQLite busy"),
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_RETRYABLE)
        self.assertEqual(result.summary["csv"]["stopped_reason"], "CATALOGUE_UNAVAILABLE")
        self.assertFalse(result.summary["csv"]["complete"])
        self.assertTrue(result.summary["json"]["complete"])
        self.assertEqual(result.summary["json"]["pages"], 1)

    def test_typed_json_page_integrity_stops_only_json_stream(self) -> None:
        error = json_storage.SnapshotLineageError("synthetic malformed JSON catalogue")
        with mock.patch.object(
            worker.json_storage,
            "read_catalogued_snapshot_page",
            side_effect=error,
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_INTEGRITY)
        self.assertTrue(result.summary["csv"]["complete"])
        self.assertEqual(result.summary["json"]["stopped_reason"], "CATALOGUE_INTEGRITY")
        self.assertFalse(result.summary["json"]["complete"])

    def test_unexpected_csv_page_error_is_fatal_and_skips_json(self) -> None:
        with mock.patch.object(
            worker.csv_catalogue,
            "read_source_path_inventory_page",
            side_effect=RuntimeError("synthetic unexpected page failure"),
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_FATAL)
        self.assertEqual(result.summary["csv"]["stopped_reason"], "UNEXPECTED_PAGE_ERROR")
        self.assertEqual(result.summary["fatal_failures"], 1)
        self.assertEqual(result.summary["json"]["pages"], 0)
        self.assertFalse(result.summary["json"]["complete"])

    def test_typed_json_archive_unavailability_is_retryable_at_candidate_level(self) -> None:
        row = self._register_json_snapshot()
        error = json_storage.SnapshotArchiveUnavailableError("synthetic archive EIO")
        with mock.patch.object(
            worker.json_storage,
            "build_snapshot_projection",
            side_effect=error,
        ):
            result = worker.run_worker(self._config())

        self.assertEqual(result.exit_code, worker.EXIT_RETRYABLE)
        self.assertEqual(result.summary["retryable_failures"], 1)
        self.assertEqual(result.summary["integrity_failures"], 0)
        self.assertEqual(result.summary["json"]["candidates"], 1)
        self.assertEqual(result.summary["json"]["inserted"], 0)
        self.assertTrue(result.summary["json"]["complete"])

    def test_exit_code_precedence_is_fatal_then_integrity_then_retryable(self) -> None:
        complete = worker._base_summary()
        complete["csv"]["complete"] = True
        complete["json"]["complete"] = True
        self.assertEqual(worker._exit_code(complete), worker.EXIT_COMPLETE)

        retryable = dict(complete)
        retryable["retryable_failures"] = 1
        retryable["deferred"] = 1
        self.assertEqual(worker._exit_code(retryable), worker.EXIT_RETRYABLE)

        integrity = dict(retryable)
        integrity["integrity_failures"] = 1
        self.assertEqual(worker._exit_code(integrity), worker.EXIT_INTEGRITY)

        fatal = dict(integrity)
        fatal["fatal_failures"] = 1
        self.assertEqual(worker._exit_code(fatal), worker.EXIT_FATAL)

    def test_sigkill_json_before_commit_rolls_back_and_replays(self) -> None:
        root = self.root / "json-before"
        root.mkdir()
        (root / "archive").mkdir()
        connection = catalogue.connect_catalogue(root / "index.sqlite3")
        connection.close()
        self._new_database(root / "research.duckdb")
        self._register_json_snapshot(root=root)
        self._kill_worker_at_boundary(mode="json-before", root=root)

        db = duckdb.connect(str(root / "research.duckdb"), read_only=True)
        try:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM snapshot_object_facts").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM snapshot_json_occurrences").fetchone()[0], 0)
        finally:
            db.close()

        retry = worker.run_worker(self._config(root=root))
        self.assertEqual(retry.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(retry.summary["json"]["inserted"], 1)

    def test_sigkill_json_after_commit_preserves_complete_projection_as_noop(self) -> None:
        root = self.root / "json-after"
        root.mkdir()
        (root / "archive").mkdir()
        connection = catalogue.connect_catalogue(root / "index.sqlite3")
        connection.close()
        self._new_database(root / "research.duckdb")
        self._register_json_snapshot(root=root)
        self._kill_worker_at_boundary(mode="json-after", root=root)

        db = duckdb.connect(str(root / "research.duckdb"), read_only=True)
        try:
            parents = db.execute("SELECT COUNT(*) FROM snapshot_object_facts").fetchone()[0]
            children = db.execute("SELECT COUNT(*) FROM snapshot_json_occurrences").fetchone()[0]
            self.assertEqual(parents, 1)
            self.assertGreater(children, 0)
            expected = db.execute("SELECT child_count FROM snapshot_object_facts").fetchone()[0]
            self.assertEqual(children, expected)
        finally:
            db.close()

        retry = worker.run_worker(self._config(root=root))
        self.assertEqual(retry.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(retry.summary["json"]["noop"], 1)

    def test_sigkill_csv_before_commit_rolls_back_facts_and_checkpoint(self) -> None:
        root = self.root / "csv-before"
        root.mkdir()
        (root / "archive").mkdir()
        connection = catalogue.connect_catalogue(root / "index.sqlite3")
        connection.close()
        self._new_database(root / "research.duckdb")
        self._register_tick_source(root=root, source_run_id="csv-before-run")
        self._kill_worker_at_boundary(mode="csv-before", root=root)

        db = duckdb.connect(str(root / "research.duckdb"), read_only=True)
        try:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM source_path_control").fetchone()[0], 0)
        finally:
            db.close()

        retry = worker.run_worker(self._config(root=root))
        self.assertEqual(retry.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(retry.summary["csv"]["actions"]["BASELINE"], 1)

    def test_sigkill_csv_after_commit_keeps_facts_and_replays_as_noop(self) -> None:
        root = self.root / "csv-after"
        root.mkdir()
        (root / "archive").mkdir()
        connection = catalogue.connect_catalogue(root / "index.sqlite3")
        connection.close()
        self._new_database(root / "research.duckdb")
        self._register_tick_source(root=root, source_run_id="csv-after-run")
        self._kill_worker_at_boundary(mode="csv-after", root=root)

        db = duckdb.connect(str(root / "research.duckdb"), read_only=True)
        try:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM source_path_control").fetchone()[0], 1)
        finally:
            db.close()

        retry = worker.run_worker(self._config(root=root))
        self.assertEqual(retry.exit_code, worker.EXIT_COMPLETE)
        self.assertEqual(retry.summary["csv"]["actions"]["NOOP"], 1)


if __name__ == "__main__":
    unittest.main()
