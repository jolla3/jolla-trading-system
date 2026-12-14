from __future__ import annotations

import contextlib
import csv
import gzip
import io
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ingest


class IngestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_csv(self, path: Path, headers: list[str], rows: list[list[str]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(headers)
            writer.writerows(rows)

    def test_tick_inspector_allows_same_millisecond_occurrences(self) -> None:
        path = self.root / "ticks_XAUUSD_20261116_0800.csv"
        self.write_csv(
            path,
            ["symbol", "run_id", "batch_sequence", "tick_sequence",
             "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask"],
            [
                ["XAUUSD", "r1", "1", "1", "2026.11.16 08:00:00", "1794816000000", "3", "4000.00", "4000.10"],
                ["XAUUSD", "r1", "1", "2", "2026.11.16 08:00:00", "1794816000000", "2", "4000.01", "4000.10"],
                ["XAUUSD", "r1", "2", "3", "2026.11.16 08:00:00", "1794816000001", "1", "4000.02", "4000.10"],
            ],
        )
        result = ingest.inspect_csv(path)
        self.assertEqual(result.row_count, 3)
        self.assertEqual(result.issues, ())
        self.assertEqual(result.symbols, ("XAUUSD",))

    def test_tick_inspector_flags_backwards_time_and_sequence(self) -> None:
        path = self.root / "ticks_XAUUSD_20261116_0800.csv"
        self.write_csv(
            path,
            ["symbol", "run_id", "batch_sequence", "tick_sequence",
             "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask"],
            [
                ["XAUUSD", "r1", "1", "2", "2026.11.16 08:00:00", "1794816000001", "3", "4000.00", "4000.10"],
                ["XAUUSD", "r1", "1", "1", "2026.11.16 08:00:00", "1794816000000", "2", "4000.01", "4000.10"],
            ],
        )
        result = ingest.inspect_csv(path)
        self.assertIn("non_increasing_tick_sequence:3", result.issues)
        self.assertIn("tick_time_went_backwards:3", result.issues)

    def test_bar_inspector_accepts_valid_ohlc_and_flags_invalid_rows(self) -> None:
        path = self.root / "bars_XAUUSD_M1_20261116.csv"
        self.write_csv(
            path,
            ["symbol", "timeframe", "bar_open_server_time", "open", "high", "low",
             "close", "tick_volume", "real_volume", "spread_points", "is_completed"],
            [
                ["XAUUSD", "PERIOD_M1", "2026.11.16 08:00:00", "4000.00", "4000.50",
                 "3999.80", "4000.20", "120", "0", "12", "true"],
                ["XAUUSD", "PERIOD_M1", "2026.11.16 08:01:00", "4000.20", "4000.10",
                 "3999.90", "4000.00", "90", "0", "11", "true"],
            ],
        )
        result = ingest.inspect_csv(path)
        self.assertIn("inconsistent_ohlc:3", result.issues)

    def test_bar_inspector_flags_non_increasing_server_time(self) -> None:
        path = self.root / "bars_XAUUSD_M1_20261116.csv"
        self.write_csv(
            path,
            ["symbol", "timeframe", "bar_open_server_time", "open", "high", "low",
             "close", "tick_volume", "real_volume", "spread_points", "is_completed"],
            [
                ["XAUUSD", "PERIOD_M1", "2026.11.16 08:01:00", "4000.00", "4000.50",
                 "3999.80", "4000.20", "120", "0", "12", "true"],
                ["XAUUSD", "PERIOD_M1", "2026.11.16 08:00:00", "4000.20", "4000.50",
                 "3999.90", "4000.00", "90", "0", "11", "true"],
            ],
        )
        result = ingest.inspect_csv(path)
        self.assertIn("bar_time_not_strictly_increasing:3", result.issues)

    def test_gzip_copy_preserves_source_and_bytes(self) -> None:
        source = self.root / "source.csv"
        source.write_bytes(b"header,value\nx,1\n")
        archive_root = self.root / "archive"
        archive_root.mkdir(parents=True, exist_ok=True)
        destination = archive_root / "source.csv.gz"
        expected = ingest.sha256_file(source)
        result = ingest.gzip_copy_immutable(
            source, destination, archive_root=archive_root, expected_sha256=expected
        )
        self.assertIsNotNone(result)
        digest, size, newly_created = result
        self.assertTrue(newly_created)
        self.assertEqual(size, source.stat().st_size)
        with gzip.open(destination, "rb") as stream:
            self.assertEqual(stream.read(), source.read_bytes())
        self.assertEqual(source.read_bytes(), b"header,value\nx,1\n")
        self.assertEqual(digest, expected)

    def test_archive_path_isolated_by_mode_and_server(self) -> None:
        relative = Path("ticks_XAUUSD_20261116_0800.csv")
        a = ingest.relative_archive_path("DEMO", "HFMarketsKE-Demo2", "run-1", relative, "a" * 64)
        b = ingest.relative_archive_path("LIVE", "HFMarketsKE-Live2", "run-1", relative, "a" * 64)
        c = ingest.relative_archive_path("LIVE", "HFMarketsKE-Live2", "run-1", relative, "b" * 64)
        self.assertNotEqual(a, b)
        self.assertNotEqual(b, c)
        self.assertIn("DEMO", str(a))
        self.assertIn("LIVE", str(b))

    def test_process_run_indexes_live_files_without_mutating_source(self) -> None:
        source_root = self.root / "mt5-common" / "JollaResearch" / "HFM"
        run_dir = source_root / "LIVE" / "HFMarketsKE-Live2" / "run-1"
        self.write_csv(
            run_dir / "manifest.csv",
            ["field", "value"],
            [
                ["run_id", "run-1"],
                ["account_mode", "LIVE"],
                ["server", "HFMarketsKE-Live2"],
                ["broker_company", "HFM Investments Ltd"],
                ["account_currency", "KES"],
                ["collector_name", "JollaGoldReadOnlyCollector"],
                ["collector_version", "1.04"],
                ["run_status", "STOPPED"],
            ],
        )
        self.write_csv(
            run_dir / "symbols.csv",
            ["observed_server_time_calculated", "last_quote_server_time", "reason", "symbol", "trade_mode", "spec_fingerprint"],
            [["2026.11.16 08:00:00", "2026.11.16 08:00:00", "RUN_START", "XAUUSD", "SYMBOL_TRADE_MODE_FULL", "f" * 64]],
        )
        self.write_csv(
            run_dir / "sessions.csv",
            ["symbol", "session_type", "day", "from_seconds_after_midnight", "to_seconds_after_midnight"],
            [["XAUUSD", "QUOTE", "MONDAY", "3600", "86340"]],
        )
        self.write_csv(
            run_dir / "events.csv",
            ["capture_server_time_calculated", "last_quote_server_time", "capture_gmt_time", "capture_local_time", "calculated_server_minus_gmt_seconds", "last_quote_lag_ms", "clock_quality", "poll_sequence", "code", "symbol", "detail"],
            [
                ["2026.11.16 08:00:00", "2026.11.16 08:00:00", "2026.11.16 06:00:00", "2026.11.16 09:00:00", "7200", "0", "fresh_quote_crosscheck", "1", "TICK_BATCH_CAP_HIT", "XAUUSD", "cap"],
                ["2026.11.16 08:00:00", "2026.11.16 08:00:00", "2026.11.16 06:00:00", "2026.11.16 09:00:00", "7200", "0", "fresh_quote_crosscheck", "1", "TICK_BATCH_CAP_HIT", "XAUUSD", "cap"],
            ],
        )
        original_files = {p: p.read_bytes() for p in run_dir.rglob("*.csv")}

        archive_root = self.root / "archive"
        db_path = archive_root / "index.sqlite3"
        db = ingest.connect_database(db_path)
        try:
            archived, skipped, issues = ingest.process_run(
                run_dir, archive_root, db, settle_seconds=0
            )
            self.assertGreaterEqual(archived, 4)
            self.assertEqual(issues, 0)
            self.assertGreaterEqual(skipped, 0)

            run_ids = db.execute("SELECT run_id FROM runs").fetchall()
            self.assertEqual(run_ids, [("LIVE|HFMarketsKE-Live2|run-1",)])

            spec_count = db.execute("SELECT COUNT(*) FROM symbol_specs").fetchone()[0]
            self.assertEqual(spec_count, 1)

            event_count = db.execute("SELECT COUNT(*) FROM quality_events").fetchone()[0]
            self.assertEqual(event_count, 1, "identical event rows should be de-duplicated")

            chunk_count = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            self.assertEqual(chunk_count, archived)

            # Every newly archived source object stores the fingerprint calculated
            # from the exact gzip bytes that were verified before registration.
            objects = db.execute(
                """
                SELECT source_object_id, archive_path, sha256, original_size, header_fingerprint
                FROM source_objects WHERE run_id=? ORDER BY relative_path
                """,
                ("LIVE|HFMarketsKE-Live2|run-1",),
            ).fetchall()
            self.assertEqual(len(objects), 4)
            for object_id, archive_path, digest, size, fingerprint in objects:
                self.assertIsNotNone(fingerprint)
                _data, verified_fingerprint = ingest.read_verified_archived_csv(
                    archive_root, archive_path, digest, size
                )
                self.assertEqual(fingerprint, verified_fingerprint)

            observation_count_before = db.execute(
                "SELECT COUNT(*) FROM source_file_observations WHERE run_id=?",
                ("LIVE|HFMarketsKE-Live2|run-1",),
            ).fetchone()[0]
            generations_before = db.execute(
                "SELECT relative_path, observation_count FROM source_path_heads "
                "WHERE run_id=? ORDER BY relative_path",
                ("LIVE|HFMarketsKE-Live2|run-1",),
            ).fetchall()

            # An unchanged rescan must reconcile metadata but not add an
            # observation or advance any path-head generation.
            with mock.patch.object(
                ingest, "read_verified_archived_csv",
                wraps=ingest.read_verified_archived_csv,
            ) as archive_reader:
                archived_again, skipped_again, issues_again = ingest.process_run(
                    run_dir, archive_root, db, settle_seconds=0
                )
                self.assertEqual(archive_reader.call_count, 0)
            self.assertEqual(archived_again, 0)
            self.assertGreaterEqual(skipped_again, 4)
            self.assertEqual(issues_again, 0)
            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*) FROM source_file_observations WHERE run_id=?",
                    ("LIVE|HFMarketsKE-Live2|run-1",),
                ).fetchone()[0],
                observation_count_before,
            )
            self.assertEqual(
                db.execute(
                    "SELECT relative_path, observation_count FROM source_path_heads "
                    "WHERE run_id=? ORDER BY relative_path",
                    ("LIVE|HFMarketsKE-Live2|run-1",),
                ).fetchall(),
                generations_before,
            )
        finally:
            db.close()

        for path, original in original_files.items():
            self.assertEqual(path.read_bytes(), original, "source files must remain untouched")

    def test_process_run_append_only_revision_persists_verified_header_fingerprint(self) -> None:
        from archive_catalogue import header_fingerprint

        source_root = self.root / "mt5-common" / "JollaResearch" / "HFM"
        run_dir = source_root / "LIVE" / "HFMarketsKE-Live2" / "run-append"
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", "run-append"],
            ["account_mode", "LIVE"],
            ["server", "HFMarketsKE-Live2"],
            ["broker_company", "HFM Investments Ltd"],
            ["account_currency", "KES"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
            ["run_status", "RUNNING"],
        ])
        event_headers = [
            "capture_server_time_calculated", "last_quote_server_time",
            "capture_gmt_time", "capture_local_time",
            "calculated_server_minus_gmt_seconds", "last_quote_lag_ms",
            "clock_quality", "poll_sequence", "code", "symbol", "detail",
        ]
        event_path = run_dir / "events.csv"
        self.write_csv(event_path, event_headers, [[
            "2026.11.16 08:00:00", "2026.11.16 08:00:00",
            "2026.11.16 06:00:00", "2026.11.16 09:00:00",
            "7200", "0", "fresh_quote_crosscheck", "1",
            "FIRST_EVENT", "XAUUSD", "first",
        ]])

        archive_root = self.root / "archive"
        db = ingest.connect_database(archive_root / "index.sqlite3")
        run_id = "LIVE|HFMarketsKE-Live2|run-append"
        try:
            first_archived, _, first_issues = ingest.process_run(
                run_dir, archive_root, db, settle_seconds=0
            )
            self.assertEqual(first_archived, 2)
            self.assertEqual(first_issues, 0)

            with event_path.open("a", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, lineterminator="\r\n")
                writer.writerow([
                    "2026.11.16 08:00:01", "2026.11.16 08:00:01",
                    "2026.11.16 06:00:01", "2026.11.16 09:00:01",
                    "7200", "0", "fresh_quote_crosscheck", "2",
                    "SECOND_EVENT", "XAUUSD", "second",
                ])

            second_archived, _, second_issues = ingest.process_run(
                run_dir, archive_root, db, settle_seconds=0
            )
            self.assertEqual(second_archived, 1)
            self.assertEqual(second_issues, 0)

            objects = db.execute(
                """
                SELECT sha256, archive_path, original_size, header_fingerprint
                FROM source_objects WHERE run_id=? AND relative_path='events.csv'
                ORDER BY first_observed_utc, sha256
                """,
                (run_id,),
            ).fetchall()
            self.assertEqual(len(objects), 2)
            for digest, archive_path, size, stored_fp in objects:
                self.assertEqual(stored_fp, header_fingerprint(event_headers))
                _data, computed_fp = ingest.read_verified_archived_csv(
                    archive_root, archive_path, digest, size
                )
                self.assertEqual(stored_fp, computed_fp)

            relationships = db.execute(
                """
                SELECT relationship FROM source_file_observations
                WHERE run_id=? AND relative_path='events.csv'
                ORDER BY id
                """,
                (run_id,),
            ).fetchall()
            self.assertEqual(
                [row[0] for row in relationships],
                ["FIRST_SEEN", "APPEND_ONLY"],
            )
        finally:
            db.close()

    def test_process_run_recovers_existing_chunk_with_verified_header_fingerprint(self) -> None:
        from archive_catalogue import header_fingerprint

        source_root = self.root / "mt5-common" / "JollaResearch" / "HFM"
        run_dir = source_root / "LIVE" / "HFMarketsKE-Live2" / "run-recovery"
        manifest_headers = ["field", "value"]
        manifest_rows = [
            ["run_id", "run-recovery"],
            ["account_mode", "LIVE"],
            ["server", "HFMarketsKE-Live2"],
            ["broker_company", "HFM Investments Ltd"],
            ["account_currency", "KES"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
            ["run_status", "STOPPED"],
        ]
        self.write_csv(run_dir / "manifest.csv", manifest_headers, manifest_rows)
        source = run_dir / "manifest.csv"
        source_bytes = source.read_bytes()
        digest = ingest.sha256_file(source)
        size = source.stat().st_size

        archive_root = self.root / "archive"
        relative = Path("manifest.csv")
        archive_rel = ingest.relative_archive_path(
            "LIVE", "HFMarketsKE-Live2", "run-recovery", relative, digest
        )
        archive_file = archive_root / archive_rel
        archive_file.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(archive_file, "wb") as stream:
            stream.write(source_bytes)

        db = ingest.connect_database(archive_root / "index.sqlite3")
        run_id = "LIVE|HFMarketsKE-Live2|run-recovery"
        try:
            db.execute(
                """
                INSERT INTO runs
                (run_id, source_path, account_mode, server, broker_company,
                 account_currency, collector_version, run_status,
                 first_seen_utc, last_ingested_utc)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, str(run_dir), "LIVE", "HFMarketsKE-Live2",
                     "HFM Investments Ltd", "KES", "1.05", "STOPPED", "t", "t",
                ),
            )
            db.execute(
                """
                INSERT INTO chunks
                (run_id, relative_path, sha256, original_size, archive_path,
                 row_count, validation_status, ingested_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, "manifest.csv", digest, size, str(archive_rel),
                    len(manifest_rows), "valid", "t",
                ),
            )
            db.commit()

            archived, skipped, issues = ingest.process_run(
                run_dir, archive_root, db, settle_seconds=0
            )
            self.assertEqual(archived, 0)
            self.assertEqual(skipped, 1)
            self.assertEqual(issues, 0)

            row = db.execute(
                "SELECT header_fingerprint FROM source_objects WHERE run_id=? AND relative_path=?",
                (run_id, "manifest.csv"),
            ).fetchone()
            self.assertEqual(row[0], header_fingerprint(manifest_headers))
            observation_count = db.execute(
                "SELECT COUNT(*) FROM source_file_observations WHERE run_id=?",
                (run_id,),
            ).fetchone()[0]
            self.assertEqual(observation_count, 1)
        finally:
            db.close()

        self.assertEqual(source.read_bytes(), source_bytes)

    def test_tick_inspector_flags_unverified_and_partial_error_batches(self) -> None:
        path = self.root / "ticks_XAUUSD_20261116_0800.csv"
        self.write_csv(
            path,
            ["symbol", "run_id", "batch_sequence", "tick_sequence",
             "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask",
             "boundary_status", "copy_error", "batch_returned_count",
             "batch_fresh_count", "batch_capped"],
            [
                ["XAUUSD", "r1", "1", "1", "2026.11.16 08:00:00", "1794816000000",
                 "3", "4000.00", "4000.10", "UNVERIFIED", "0", "2", "2", "false"],
                ["XAUUSD", "r1", "2", "2", "2026.11.16 08:00:01", "1794816001000",
                 "3", "4000.01", "4000.11", "VERIFIED", "4806", "1", "1", "false"],
            ],
        )
        result = ingest.inspect_csv(path)
        self.assertIn("unverified_tick_batch:1", result.issues)
        self.assertIn("tick_batch_copy_error:2:4806", result.issues)

    def test_run_tick_inspection_detects_missing_sequence_across_hour_files(self) -> None:
        first = self.root / "ticks_XAUUSD_20261116_0800.csv"
        second = self.root / "ticks_XAUUSD_20261116_0900.csv"
        headers = ["symbol", "run_id", "batch_sequence", "tick_sequence",
                   "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask"]
        self.write_csv(first, headers, [
            ["XAUUSD", "r1", "1", "1", "2026.11.16 08:00:00", "1794816000000", "3", "4000", "4000.1"],
            ["XAUUSD", "r1", "1", "2", "2026.11.16 08:00:01", "1794816001000", "3", "4000", "4000.1"],
        ])
        self.write_csv(second, headers, [
            ["XAUUSD", "r1", "2", "4", "2026.11.16 09:00:00", "1794819600000", "3", "4001", "4001.1"],
        ])
        issues, paths_by_symbol = ingest.inspect_tick_run(self.root, [first, second])
        self.assertTrue(any(issue.issue_code == "tick_sequence_gap" for issue in issues))
        self.assertEqual(paths_by_symbol["XAUUSD"], {first.name, second.name})

    def test_run_tick_inspection_allows_same_batch_to_span_hour_files(self) -> None:
        first = self.root / "ticks_XAUUSD_20261116_0800.csv"
        second = self.root / "ticks_XAUUSD_20261116_0900.csv"
        headers = ["symbol", "run_id", "batch_sequence", "tick_sequence",
                   "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask",
                   "boundary_status", "copy_error", "batch_returned_count",
                   "batch_fresh_count", "batch_capped"]
        metadata = ["INITIAL_WINDOW", "0", "2", "2", "false"]
        self.write_csv(first, headers, [[
            "XAUUSD", "r1", "1", "1", "2026.11.16 08:59:59", "1794819599000",
            "3", "4000", "4000.1", *metadata
        ]])
        self.write_csv(second, headers, [[
            "XAUUSD", "r1", "1", "2", "2026.11.16 09:00:00", "1794819600000",
            "3", "4000.1", "4000.2", *metadata
        ]])
        issues, _ = ingest.inspect_tick_run(self.root, [first, second])
        self.assertEqual(issues, [])

    def test_process_run_persists_run_level_tick_gap_and_degrades_symbol_chunks(self) -> None:
        source_root = self.root / "mt5-common" / "JollaResearch" / "HFM"
        run_dir = source_root / "DEMO" / "HFMarketsKE-Demo2" / "run-gap"
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", "run-gap"], ["account_mode", "DEMO"],
            ["server", "HFMarketsKE-Demo2"],
            ["collector_name", "JollaGoldReadOnlyCollector"], ["collector_version", "1.05"],
        ])
        headers = ["symbol", "run_id", "batch_sequence", "tick_sequence",
                   "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask"]
        self.write_csv(run_dir / "ticks_XAUUSD_20261116_0800.csv", headers, [[
            "XAUUSD", "run-gap", "1", "1", "2026.11.16 08:00:00",
            "1794816000000", "3", "4000", "4000.1"
        ]])
        self.write_csv(run_dir / "ticks_XAUUSD_20261116_0900.csv", headers, [[
            "XAUUSD", "run-gap", "2", "3", "2026.11.16 09:00:00",
            "1794819600000", "3", "4001", "4001.1"
        ]])
        db = ingest.connect_database(self.root / "archive" / "index.sqlite3")
        try:
            archived, _, issue_count = ingest.process_run(run_dir, self.root / "archive", db, 0)
            self.assertEqual(archived, 3)
            self.assertGreaterEqual(issue_count, 1)
            run_issue_count = db.execute(
                "SELECT COUNT(*) FROM run_quality_issues WHERE run_id=? AND issue_code='tick_sequence_gap'",
                ("DEMO|HFMarketsKE-Demo2|run-gap",),
            ).fetchone()[0]
            self.assertEqual(run_issue_count, 1)
            statuses = db.execute(
                "SELECT validation_status FROM chunks WHERE run_id=? AND relative_path LIKE 'ticks_%' ORDER BY relative_path",
                ("DEMO|HFMarketsKE-Demo2|run-gap",),
            ).fetchall()
            self.assertEqual(statuses, [("degraded",), ("degraded",)])
        finally:
            db.close()

    def test_tick_poll_metrics_accept_measured_call(self) -> None:
        path = self.root / "tick_poll_metrics.csv"
        headers = ["run_id", "poll_sequence", "symbol", "batch_sequence",
                   "requested_from_msc", "requested_count", "cursor_initialized_before",
                   "cursor_msc_before", "cursor_occurrences_before",
                   "call_started_server_time_calculated", "call_finished_server_time_calculated",
                   "call_started_gmt_time", "call_finished_gmt_time",
                   "started_monotonic_us", "finished_monotonic_us", "duration_us",
                   "returned_count", "copy_error", "api_status", "boundary_status",
                   "batch_capped", "cursor_msc_after", "cursor_occurrences_after",
                   "rows_persisted", "outcome"]
        self.write_csv(path, headers, [[
            "r1", "1", "XAUUSD", "1", "1794816000000", "20000", "false",
            "0", "0", "2026.11.16 08:00:00", "2026.11.16 08:00:00",
            "2026.11.16 06:00:00", "2026.11.16 06:00:00",
            "1000", "2500", "1500", "20", "0", "OK", "INITIAL_WINDOW",
            "false", "1794816001000", "1", "20", "OK",
        ]])
        result = ingest.inspect_csv(path)
        self.assertEqual(result.issues, ())

    def test_run_tick_inspection_flags_partial_batch_persistence(self) -> None:
        path = self.root / "ticks_XAUUSD_20261116_0800.csv"
        headers = ["symbol", "run_id", "batch_sequence", "tick_sequence",
                   "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask",
                   "boundary_status", "copy_error", "batch_returned_count",
                   "batch_fresh_count", "batch_capped"]
        self.write_csv(path, headers, [[
            "XAUUSD", "r1", "7", "1", "2026.11.16 08:00:00", "1794816000000",
            "3", "4000", "4000.1", "VERIFIED", "0", "4", "3", "false"
        ]])
        issues, _ = ingest.inspect_tick_run(self.root, [path])
        self.assertTrue(any(
            issue.issue_code == "tick_batch_persisted_count_mismatch"
            for issue in issues
        ))

    def test_process_run_defers_all_tick_chunks_while_one_chunk_is_unstable(self) -> None:
        from unittest.mock import patch

        source_root = self.root / "mt5-common" / "JollaResearch" / "HFM"
        run_dir = source_root / "DEMO" / "HFMarketsKE-Demo2" / "run-pending"
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", "run-pending"], ["account_mode", "DEMO"],
            ["server", "HFMarketsKE-Demo2"],
            ["collector_name", "JollaGoldReadOnlyCollector"], ["collector_version", "1.05"],
        ])
        headers = ["symbol", "run_id", "batch_sequence", "tick_sequence",
                   "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask"]
        first = run_dir / "ticks_XAUUSD_20261116_0800.csv"
        second = run_dir / "ticks_XAUUSD_20261116_0900.csv"
        self.write_csv(first, headers, [[
            "XAUUSD", "run-pending", "1", "1", "2026.11.16 08:00:00",
            "1794816000000", "3", "4000", "4000.1"
        ]])
        self.write_csv(second, headers, [[
            "XAUUSD", "run-pending", "2", "2", "2026.11.16 09:00:00",
            "1794819600000", "3", "4001", "4001.1"
        ]])
        original_stable_stat = ingest.stable_stat

        def unstable_one(path: Path, settle_seconds: float):
            if path == second:
                return None
            return original_stable_stat(path, settle_seconds)

        db = ingest.connect_database(self.root / "archive" / "index.sqlite3")
        try:
            with patch.object(ingest, "stable_stat", side_effect=unstable_one):
                _, skipped, _ = ingest.process_run(run_dir, self.root / "archive", db, 0)
            self.assertGreaterEqual(skipped, 2)
            tick_count = db.execute(
                "SELECT COUNT(*) FROM chunks WHERE run_id=? AND relative_path LIKE 'ticks_%'",
                ("DEMO|HFMarketsKE-Demo2|run-pending",),
            ).fetchone()[0]
            self.assertEqual(tick_count, 0)
        finally:
            db.close()

    def test_process_run_persists_copyticks_error_even_without_tick_rows(self) -> None:
        source_root = self.root / "mt5-common" / "JollaResearch" / "HFM"
        run_dir = source_root / "DEMO" / "HFMarketsKE-Demo2" / "run-api-error"
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", "run-api-error"], ["account_mode", "DEMO"],
            ["server", "HFMarketsKE-Demo2"],
            ["collector_name", "JollaGoldReadOnlyCollector"], ["collector_version", "1.05"],
        ])
        metric_headers = [
            "run_id", "poll_sequence", "symbol", "batch_sequence",
            "requested_from_msc", "requested_count", "cursor_initialized_before",
            "cursor_msc_before", "cursor_occurrences_before",
            "call_started_server_time_calculated", "call_finished_server_time_calculated",
            "call_started_gmt_time", "call_finished_gmt_time",
            "started_monotonic_us", "finished_monotonic_us", "duration_us",
            "returned_count", "copy_error", "api_status", "boundary_status",
            "batch_capped", "cursor_msc_after", "cursor_occurrences_after",
            "rows_persisted", "outcome",
        ]
        self.write_csv(run_dir / "tick_poll_metrics.csv", metric_headers, [[
            "run-api-error", "1", "XAUUSD", "0", "1794816000000", "20000",
            "false", "0", "0", "2026.11.16 08:00:00", "2026.11.16 08:00:00",
            "2026.11.16 06:00:00", "2026.11.16 06:00:00",
            "1000", "2000", "1000", "-1", "4806", "ERROR",
            "NOT_APPLICABLE", "false", "0", "0", "0", "API_ERROR",
        ]])
        db = ingest.connect_database(self.root / "archive" / "index.sqlite3")
        try:
            archived, _, issues = ingest.process_run(run_dir, self.root / "archive", db, 0)
            self.assertEqual(archived, 2)
            self.assertGreaterEqual(issues, 1)
            count = db.execute(
                "SELECT COUNT(*) FROM run_quality_issues WHERE run_id=? AND issue_code='copyticks_api_error'",
                ("DEMO|HFMarketsKE-Demo2|run-api-error",),
            ).fetchone()[0]
            self.assertEqual(count, 1)
        finally:
            db.close()

    def test_run_tick_inspection_flags_repeated_batch_and_duplicate_sequence(self) -> None:
        first = self.root / "ticks_XAUUSD_20261116_0800.csv"
        second = self.root / "ticks_XAUUSD_20261116_0900.csv"
        headers = ["symbol", "run_id", "batch_sequence", "tick_sequence",
                   "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask"]
        row = ["XAUUSD", "r1", "4", "10", "2026.11.16 08:00:00",
               "1794816000000", "3", "4000", "4000.1"]
        self.write_csv(first, headers, [row])
        repeated = row.copy()
        repeated[4] = "2026.11.16 09:00:00"
        repeated[5] = "1794819600000"
        self.write_csv(second, headers, [repeated])
        issues, _ = ingest.inspect_tick_run(self.root, [first, second])
        self.assertTrue(any(
            issue.issue_code == "tick_sequence_duplicate_or_reset"
            for issue in issues
        ))

    def test_filter_run_directories_excludes_demo_before_manifest_parsing(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        live_run = source_root / "LIVE" / "HFMarketsKE-Live2" / "20261116_125446_93500228"
        demo_run = source_root / "DEMO" / "HFMarketsKE-Demo2" / "demo-run"
        live_run.mkdir(parents=True)
        demo_run.mkdir(parents=True)
        (live_run / "manifest.csv").write_text(
            "\n".join([
                "field,value",
                "run_id,20261116_125446_93500228",
                "account_mode,LIVE",
                "server,HFMarketsKE-Live2",
                "broker_company,HFM",
                "configured_symbols,XAUUSD",
            ]) + "\n",
            encoding="utf-8",
        )
        (demo_run / "manifest.csv").write_bytes(bytes([0xFF, 0xFE]))

        discovered = ingest.find_run_directories(source_root)
        selected = ingest.filter_run_directories(
            source_root, discovered, ("LIVE", "HFMarketsKE-Live2")
        )
        self.assertEqual(selected, [live_run])

    def test_scoped_dry_run_ignores_malformed_demo_and_does_not_create_archive(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        live_run = source_root / "LIVE" / "HFMarketsKE-Live2" / "20261116_125446_93500228"
        demo_run = source_root / "DEMO" / "HFMarketsKE-Demo2" / "demo-run"
        self.write_csv(live_run / "manifest.csv", ["field", "value"], [
            ["run_id", "20261116_125446_93500228"],
            ["account_mode", "LIVE"],
            ["server", "HFMarketsKE-Live2"],
            ["broker_company", "HFM"],
            ["configured_symbols", "XAUUSD"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
            ["run_status", "STOPPED"],
        ])
        demo_run.mkdir(parents=True)
        (demo_run / "manifest.csv").write_bytes(bytes([0xFF, 0xFE]))
        archive_root = self.root / "archive"

        argv = [
            "ingest.py", "--source", str(source_root), "--archive", str(archive_root),
            "--account-mode", "LIVE", "--server", "HFMarketsKE-Live2",
            "--dry-run", "--settle-seconds", "0",
        ]
        output = io.StringIO()
        with mock.patch.object(sys, "argv", argv):
            with mock.patch.object(
                ingest, "stable_stat", side_effect=lambda path, _: path.stat()
            ):
                with contextlib.redirect_stdout(output):
                    result = ingest.main()
        self.assertEqual(result, 0)
        self.assertIn("LIVE|HFMarketsKE-Live2|20261116_125446_93500228", output.getvalue())
        self.assertNotIn("DEMO|", output.getvalue())
        self.assertIn("DRY_RUN_SUMMARY selected_runs=1 stable_csv_files=1", output.getvalue())
        self.assertFalse(archive_root.exists())

    def test_selected_dry_run_manifest_error_returns_nonzero(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        live_run = source_root / "LIVE" / "HFMarketsKE-Live2" / "20261116_125554_93567973"
        live_run.mkdir(parents=True)
        (live_run / "manifest.csv").write_bytes(bytes([0xFF, 0xFE]))
        archive_root = self.root / "archive"

        argv = [
            "ingest.py", "--source", str(source_root), "--archive", str(archive_root),
            "--account-mode", "LIVE", "--server", "HFMarketsKE-Live2", "--dry-run",
            "--settle-seconds", "0",
        ]
        output = io.StringIO()
        errors = io.StringIO()
        with mock.patch.object(sys, "argv", argv):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                result = ingest.main()
        self.assertEqual(result, 1)
        self.assertIn("errors=1", output.getvalue())
        self.assertIn("ERROR run=", errors.getvalue())
        self.assertFalse(archive_root.exists())

    def test_scoped_archive_preflight_rejects_manifest_path_mismatch_without_creating_db(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        run_dir = source_root / "LIVE" / "HFMarketsKE-Live2" / "20261118_215514_99190"
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", "20261118_215514_99190"],
            ["account_mode", "DEMO"],
            ["server", "HFMarketsKE-Demo2"],
        ])
        archive_root = self.root / "archive"

        argv = [
            "ingest.py", "--source", str(source_root), "--archive", str(archive_root),
            "--account-mode", "LIVE", "--server", "HFMarketsKE-Live2",
        ]
        errors = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(errors):
            result = ingest.main()

        self.assertEqual(result, 1)
        self.assertIn("manifest scope mismatch", errors.getvalue())
        self.assertFalse(archive_root.exists())

    def test_scoped_empty_selection_fails_without_creating_archive(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        demo_run = source_root / "DEMO" / "HFMarketsKE-Demo2" / "demo-run"
        self.write_csv(demo_run / "manifest.csv", ["field", "value"], [
            ["run_id", "demo-run"],
            ["account_mode", "DEMO"],
            ["server", "HFMarketsKE-Demo2"],
        ])
        archive_root = self.root / "archive"
        argv = [
            "ingest.py", "--source", str(source_root), "--archive", str(archive_root),
            "--account-mode", "LIVE", "--server", "HFMarketsKE-Live2", "--dry-run",
        ]
        errors = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(errors):
            result = ingest.main()

        self.assertEqual(result, 2)
        self.assertIn("no approved HFM LIVE/HFMarketsKE-Live2 source runs", errors.getvalue())
        self.assertFalse(archive_root.exists())

    def test_account_mode_and_server_must_be_paired(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        source_root.mkdir(parents=True)
        archive_root = self.root / "archive"
        argv = [
            "ingest.py", "--source", str(source_root), "--archive", str(archive_root),
            "--account-mode", "LIVE", "--dry-run",
        ]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as raised:
                ingest.main()
        self.assertEqual(raised.exception.code, 2)
        self.assertFalse(archive_root.exists())

    def test_process_run_indexes_overwide_events_and_flags_invalid_optional_integers(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        run_dir = source_root / "LIVE" / "HFMarketsKE-Live2" / "run-overwide-events"
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", "run-overwide-events"],
            ["account_mode", "LIVE"],
            ["server", "HFMarketsKE-Live2"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
            ["run_status", "STOPPED"],
        ])

        event_headers = [
            "capture_server_time_calculated", "last_quote_server_time",
            "capture_gmt_time", "poll_sequence", "code", "symbol", "detail",
            "batch_sequence", "interval_start_msc", "interval_end_msc",
        ]
        events_path = run_dir / "events.csv"
        self.write_csv(events_path, event_headers, [
            ["t1", "q1", "g1", "1", "INFO", "XAUUSD", "surplus",
             "20261116_125446_93500228", "7", "100", "200"],
            ["t2", "q2", "g2", "2", "WARN", "XAUUSD", "bad optional integers",
             "not-int", "bad-start", "bad-end"],
        ])
        raw_events = events_path.read_bytes()

        archive_root = self.root / "archive"
        db = ingest.connect_database(archive_root / "index.sqlite3")
        try:
            archived, _, issues = ingest.process_run(run_dir, archive_root, db, 0)
            self.assertEqual(archived, 2)
            self.assertGreaterEqual(issues, 5)

            recorded_issues = {
                row[0] for row in db.execute(
                    "SELECT issue FROM ingest_issues WHERE relative_path='events.csv'"
                )
            }
            self.assertIn("malformed_csv_row:2", recorded_issues)
            self.assertIn("invalid_event_integer:batch_sequence:2", recorded_issues)

            event_chunk = db.execute(
                "SELECT validation_status FROM chunks WHERE relative_path='events.csv'"
            ).fetchone()
            self.assertEqual(event_chunk, ("degraded",))
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM quality_events").fetchone()[0], 2
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM quality_event_occurrences").fetchone()[0], 2
            )
            bad_optional = db.execute(
                """
                SELECT batch_sequence, interval_start_msc, interval_end_msc
                FROM quality_events WHERE detail='bad optional integers'
                """
            ).fetchone()
            self.assertEqual(bad_optional, (None, None, None))

            malformed_event = db.execute(
                """
                SELECT batch_sequence, interval_start_msc, interval_end_msc
                FROM quality_events WHERE detail='surplus'
                """
            ).fetchone()
            self.assertEqual(malformed_event, (None, None, None))

            occurrence = db.execute(
                """
                SELECT batch_sequence, interval_start_msc, interval_end_msc
                FROM quality_event_occurrences
                WHERE run_id='LIVE|HFMarketsKE-Live2|run-overwide-events'
                  AND source_record_number=2
                """
            ).fetchone()
            self.assertEqual(occurrence, (None, None, None))

            archive_path = db.execute(
                "SELECT archive_path FROM source_objects WHERE relative_path='events.csv'"
            ).fetchone()[0]
            with gzip.open(archive_root / archive_path, "rb") as stream:
                self.assertEqual(stream.read(), raw_events)
            self.assertEqual(events_path.read_bytes(), raw_events)
        finally:
            db.close()

    def test_main_adopts_matching_preexisting_gzip_before_orphan_recovery(self) -> None:
        source_root = self.root / "Common" / "Files" / "JollaResearch" / "HFM"
        run_id = "20261116_125446_93500228"
        run_dir = source_root / "LIVE" / "HFMarketsKE-Live2" / run_id
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", run_id],
            ["account_mode", "LIVE"],
            ["server", "HFMarketsKE-Live2"],
            ["broker_company", "HFM"],
            ["configured_symbols", "XAUUSD"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
            ["run_status", "STOPPED"],
        ])
        events_path = run_dir / "events.csv"
        event_headers = [
            "capture_server_time_calculated", "last_quote_server_time",
            "capture_gmt_time", "poll_sequence", "code", "symbol", "detail",
        ]
        self.write_csv(events_path, event_headers, [
            ["t1", "q1", "g1", "1", "INFO", "XAUUSD", "existing immutable bytes"],
        ])
        original_events = events_path.read_bytes()
        digest = ingest.sha256_file(events_path)

        archive_root = self.root / "archive"
        relative = ingest.relative_archive_path(
            "LIVE", "HFMarketsKE-Live2", run_id, Path("events.csv"), digest
        )
        existing_object = archive_root / relative
        ingest.gzip_copy_immutable(
            events_path, existing_object, archive_root=archive_root,
            expected_sha256=digest,
        )
        for other_run_id in sorted(ingest.APPROVED_RUN_IDS - {run_id}):
            self.write_csv(
                source_root / "LIVE" / "HFMarketsKE-Live2" / other_run_id / "manifest.csv",
                ["field", "value"],
                [
                    ["run_id", other_run_id],
                    ["account_mode", "LIVE"],
                    ["server", "HFMarketsKE-Live2"],
                    ["broker_company", "HFM"],
                    ["configured_symbols", "XAUUSD"],
                    ["collector_name", "JollaGoldReadOnlyCollector"],
                    ["collector_version", "1.05"],
                ],
            )

        argv = [
            "ingest.py", "--source", str(source_root), "--archive", str(archive_root),
            "--account-mode", "LIVE", "--server", "HFMarketsKE-Live2",
            "--settle-seconds", "0",
        ]
        output = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(output):
            result = ingest.main()

        self.assertEqual(result, 0, output.getvalue())
        self.assertIn(f"RUN {run_id}: archived=2", output.getvalue())

        db = sqlite3.connect(f"file:{archive_root / 'index.sqlite3'}?mode=ro", uri=True)
        try:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM source_objects").fetchone()[0], 10
            )
            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*) FROM archive_integrity_findings "
                    "WHERE finding_code='ORPHAN_ARCHIVE'"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        finally:
            db.close()

        with gzip.open(existing_object, "rb") as stream:
            self.assertEqual(stream.read(), original_events)
        self.assertEqual(events_path.read_bytes(), original_events)

    def test_manifest_without_header_is_rejected(self) -> None:
        path = self.root / "manifest.csv"
        path.write_text("", encoding="utf-8")
        result = ingest.inspect_csv(path)
        self.assertIn("missing_header", result.issues)

    def test_manifest_duplicate_singleton_and_nul_bytes_are_validation_issues(self) -> None:
        path = self.root / "manifest.csv"
        path.write_bytes(
            b"field,value\n"
            b"run_id,approved\n"
            b"run_id,overwritten\n"
            b"account_mode,LIVE\n"
            b"configured_symbols,XAU" + bytes([0]) + b"USD\n"
        )
        result = ingest.inspect_csv(path)
        self.assertIn("duplicate_manifest_field:run_id", result.issues)
        self.assertIn("nul_byte_in_value:5:value", result.issues)
        self.assertEqual(result.manifest["run_id"], "approved")
        self.assertEqual(
            [(item.line_number, item.value) for item in result.manifest_occurrences["run_id"]],
            [(2, "approved"), (3, "overwritten")],
        )

    def test_manifest_singleton_repeated_three_times_reports_one_issue(self) -> None:
        path = self.root / "manifest.csv"
        original = (
            b"field,value\n"
            b"run_id,first\n"
            b"run_id,second\n"
            b"run_id,third\n"
        )
        path.write_bytes(original)

        result = ingest.inspect_csv(path)

        self.assertEqual(result.issues.count("duplicate_manifest_field:run_id"), 1)
        self.assertEqual(
            [(item.value, item.line_number)
             for item in result.manifest_occurrences["run_id"]],
            [("first", 2), ("second", 3), ("third", 4)],
        )
        self.assertEqual(result.manifest["run_id"], "first")
        self.assertEqual(path.read_bytes(), original)

    def test_manifest_run_status_is_ordered_append_only_history(self) -> None:
        path = self.root / "manifest.csv"
        original = (
            b"field,value\r\n"
            b"run_id,r1\r\n"
            b"account_mode,LIVE\r\n"
            b"server,HFMarketsKE-Live2\r\n"
            b"configured_symbols,XAUUSD\r\n"
            b"run_status,STARTING\r\n"
            b"run_status,RUNNING\r\n"
            b"run_status,STOPPED\r\n"
        )
        path.write_bytes(original)

        result = ingest.inspect_csv(path)

        self.assertEqual(result.issues, ())
        self.assertEqual(result.manifest["run_status"], "STOPPED")
        self.assertEqual(
            [(item.line_number, item.value)
             for item in result.manifest_occurrences["run_status"]],
            [(6, "STARTING"), (7, "RUNNING"), (8, "STOPPED")],
        )
        run_dir = self.root / "r1"
        run_dir.mkdir()
        (run_dir / "manifest.csv").write_bytes(original)
        self.assertEqual(ingest.parse_run_metadata(run_dir)[1]["run_status"], "STOPPED")
        self.assertEqual(path.read_bytes(), original)

    def test_manifest_duplicate_identity_and_admission_fields_are_rejected_once(self) -> None:
        fields = ["run_id", "account_mode", "server", "configured_symbols", "account"]
        rows = ["field,value"]
        for field in fields:
            rows.extend([f"{field},first", f"{field},second"])
        path = self.root / "manifest.csv"
        original = ("\n".join(rows) + "\n").encode("utf-8")
        path.write_bytes(original)

        result = ingest.inspect_csv(path)

        for field in fields:
            self.assertEqual(
                result.issues.count(f"duplicate_manifest_field:{field}"), 1
            )
        self.assertEqual(path.read_bytes(), original)

    def test_manifest_unknown_duplicate_is_rejected_once(self) -> None:
        path = self.root / "manifest.csv"
        original = (
            b"field,value\n"
            b"future_field,one\n"
            b"future_field,two\n"
        )
        path.write_bytes(original)

        result = ingest.inspect_csv(path)

        self.assertEqual(
            result.issues.count("duplicate_manifest_field:future_field"), 1
        )
        self.assertEqual(
            [(item.value, item.line_number)
             for item in result.manifest_occurrences["future_field"]],
            [("one", 2), ("two", 3)],
        )
        self.assertEqual(path.read_bytes(), original)

    def test_nul_in_surplus_csv_value_is_reported_and_bytes_are_unchanged(self) -> None:
        path = self.root / "events.csv"
        original = (
            b"symbol,code\n"
            b"XAUUSD,ok,extra-" + bytes([0]) + b"-value\n"
        )
        path.write_bytes(original)

        result = ingest.inspect_csv(path)

        self.assertIn("surplus_csv_fields:2:1", result.issues)
        self.assertIn("nul_byte_in_surplus_value:2:0", result.issues)
        self.assertEqual(path.read_bytes(), original)

    def test_approved_run_requires_exact_hfm_hierarchy_and_manifest_account(self) -> None:
        run_id = "20261116_125446_93500228"
        source = self.root / "HFM"
        correct = source / "LIVE" / ingest.EXPECTED_SERVER / run_id
        correct_metadata = {
            "run_id": run_id,
            "account_mode": "LIVE",
            "server": ingest.EXPECTED_SERVER,
            "configured_symbols": "XAUUSD",
            "collector_name": ingest.EXPECTED_COLLECTOR_NAME,
            "collector_version": "1.05",
        }
        ingest.validate_approved_run(correct, correct_metadata, source)

        wrong_account_dir = (
            self.root / "OTHER" / "LIVE" / ingest.EXPECTED_SERVER / run_id
        )
        with self.assertRaisesRegex(ValueError, "exact source hierarchy"):
            ingest.validate_approved_run(wrong_account_dir, correct_metadata, self.root / "OTHER")

        incorrect_manifest_account = dict(correct_metadata, account="HFM-LIVE")
        with self.assertRaisesRegex(ValueError, "manifest account mismatch"):
            ingest.validate_approved_run(correct, incorrect_manifest_account, source)

    def test_symbol_scope_allows_only_event_timeframe_labels(self) -> None:
        path = self.root / "events.csv"
        self.write_csv(
            path,
            ["symbol", "code"],
            [["XAUUSD", "ok"], ["XAUUSD_PERIOD_M15", "collector"], ["EURUSD", "bad"]],
        )
        result = ingest.inspect_csv(path)
        self.assertIn("unexpected_symbol:4:EURUSD", result.issues)
        self.assertEqual(result.symbols, ("XAUUSD",))

        ordinary = self.root / "symbols.csv"
        self.write_csv(ordinary, ["symbol"], [["XAUUSD"], ["XAUUSD_PERIOD_M15"]])
        self.assertIn("unexpected_symbol:3:XAUUSD_PERIOD_M15", ingest.inspect_csv(ordinary).issues)

    def test_approved_run_filter_ignores_unrelated_directories_without_parsing(self) -> None:
        source = self.root / "HFM"
        approved = source / "LIVE" / ingest.EXPECTED_SERVER / "20261116_125446_93500228"
        unrelated = source / "DEMO" / "not-a-server" / "20261127_203034_38833531"
        approved.mkdir(parents=True)
        unrelated.mkdir(parents=True)
        (approved / "manifest.csv").write_text("not csv", encoding="utf-8")
        (unrelated / "manifest.csv").write_bytes(bytes([0xFF, 0xFE]))
        selected = ingest.filter_approved_run_directories(
            source, ingest.find_run_directories(source), None
        )
        self.assertEqual(selected, [approved])

    def test_cli_run_id_selection_missing_and_duplicate_requests(self) -> None:
        source = self.root / "HFM"
        selected_id = "20261116_125446_93500228"
        unrelated_id = "20261116_125554_93567973"
        selected = source / "LIVE" / ingest.EXPECTED_SERVER / selected_id
        unrelated = source / "LIVE" / ingest.EXPECTED_SERVER / unrelated_id
        malformed = source / "DEMO" / "not-a-server" / "not-approved"
        self.write_csv(selected / "manifest.csv", ["field", "value"], [
            ["run_id", selected_id], ["account_mode", "LIVE"],
            ["server", ingest.EXPECTED_SERVER], ["configured_symbols", "XAUUSD"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
        ])
        self.write_csv(unrelated / "manifest.csv", ["field", "value"], [
            ["run_id", unrelated_id], ["account_mode", "LIVE"],
            ["server", ingest.EXPECTED_SERVER], ["configured_symbols", "XAUUSD"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
        ])
        malformed.mkdir(parents=True)
        (malformed / "manifest.csv").write_bytes(bytes([0xFF, 0xFE]))
        archive = self.root / "archive"

        def run(*run_ids: str) -> tuple[int, str, str]:
            argv = [
                "ingest.py", "--source", str(source), "--archive", str(archive),
                "--account-mode", "LIVE", "--server", ingest.EXPECTED_SERVER,
                "--dry-run", "--settle-seconds", "0",
            ]
            for run_id in run_ids:
                argv.extend(["--run-id", run_id])
            output, errors = io.StringIO(), io.StringIO()
            with mock.patch.object(sys, "argv", argv):
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    result = ingest.main()
            return result, output.getvalue(), errors.getvalue()

        with mock.patch.object(ingest, "stable_stat", side_effect=lambda path, _: path.stat()):
            result, output, errors = run(selected_id)
        self.assertEqual(result, 0, errors)
        self.assertIn(f"selected_runs=1", output)
        self.assertIn(f"|{selected_id} ", output)
        self.assertNotIn(unrelated_id, output)
        self.assertNotIn("not-approved", output)

        result, _output, errors = run("20261118_215514_99190")
        self.assertEqual(result, 2)
        self.assertIn("requested approved run directory not found", errors)

        with self.assertRaises(SystemExit) as raised:
            run(selected_id, selected_id)
        self.assertEqual(raised.exception.code, 2)

    def test_duplicate_manifest_singleton_blocks_selected_run_preflight(self) -> None:
        source = self.root / "HFM"
        run_id = "20261116_125446_93500228"
        run_dir = source / "LIVE" / ingest.EXPECTED_SERVER / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "manifest.csv").write_text(
            "field,value\n"
            f"run_id,{run_id}\n"
            f"run_id,{run_id}\n"
            "account_mode,LIVE\n"
            f"server,{ingest.EXPECTED_SERVER}\n"
            "configured_symbols,XAUUSD\n",
            encoding="utf-8",
        )
        archive = self.root / "archive"
        argv = [
            "ingest.py", "--source", str(source), "--archive", str(archive),
            "--account-mode", "LIVE", "--server", ingest.EXPECTED_SERVER,
            "--run-id", run_id, "--dry-run",
        ]
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", argv):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                result = ingest.main()
        self.assertEqual(result, 1)
        self.assertIn("duplicate_manifest_field:run_id", errors.getvalue())
        self.assertIn("errors=1", output.getvalue())
        self.assertFalse(archive.exists())

    def test_non_dry_run_rejects_incomplete_approved_set_before_archive_creation(self) -> None:
        source = self.root / "HFM"
        run_id = "20261116_125446_93500228"
        run_dir = source / "LIVE" / ingest.EXPECTED_SERVER / run_id
        self.write_csv(run_dir / "manifest.csv", ["field", "value"], [
            ["run_id", run_id], ["account_mode", "LIVE"],
            ["server", ingest.EXPECTED_SERVER], ["broker_company", "HFM"],
            ["configured_symbols", "XAUUSD"],
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.05"],
        ])
        archive = self.root / "archive"
        argv = [
            "ingest.py", "--source", str(source), "--archive", str(archive),
            "--account-mode", "LIVE", "--server", ingest.EXPECTED_SERVER,
        ]
        errors = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(errors):
            result = ingest.main()
        self.assertEqual(result, 1)
        self.assertIn("exactly the nine approved run IDs", errors.getvalue())
        self.assertFalse(archive.exists())


if __name__ == "__main__":
    unittest.main()
