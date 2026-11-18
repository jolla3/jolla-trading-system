from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from archive_catalogue import (  # noqa: E402
    commit_source_observation,
    connect_catalogue,
    header_fingerprint,
    plan_source_observation,
)
from audit_collector_cadence import (  # noqa: E402
    audit_collector_cadence,
)


RUN_SHORT = "test_run_001"
RUN_ID = f"LIVE|HFMarketsKE-Live2|{RUN_SHORT}"
MANIFEST_HEADER = ["field", "value"]
METRIC_HEADER = [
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
TICK_HEADER = [
    "symbol", "run_id", "batch_sequence", "tick_sequence",
    "tick_time_server", "tick_time_msc_server",
    "receive_server_time_calculated", "last_quote_server_time",
    "receive_gmt_time", "receive_local_time",
    "calculated_server_minus_gmt_seconds", "last_quote_lag_ms",
    "clock_quality", "tick_age_calculated_server_ms", "flags",
    "bid", "ask", "last", "volume", "volume_real",
    "boundary_status", "copy_error", "batch_returned_count",
    "batch_fresh_count", "batch_capped",
]
EVENT_HEADER = ["capture_server_time_calculated","last_quote_server_time","capture_gmt_time","capture_local_time","calculated_server_minus_gmt_seconds","last_quote_lag_ms","clock_quality","poll_sequence","code","symbol","detail","run_id","batch_sequence","interval_start_msc","interval_end_msc"]


def csv_bytes(headers: list[str], rows: list[list[str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def manifest_bytes(
    status: str = "STOPPED",
    poll_count: int = 2,
    version: str = "1.05",
    extra_fields: list[tuple[str, str]] | None = None,
) -> bytes:
    fields = [
        ("collector_name", "JollaGoldReadOnlyCollector"),
        ("collector_version", version),
        ("run_id", RUN_SHORT),
        ("account_mode", "LIVE"),
        ("broker_company", "HFM"),
        ("server", "HFMarketsKE-Live2"),
        ("configured_symbols", "XAUUSD"),
        ("timer_milliseconds", "500"),
        ("max_ticks_per_poll", "20000"),
        ("initial_tick_lookback_minutes", "15"),
        ("run_status", "STARTING"),
        ("run_status", "RUNNING"),
    ]
    if status == "STOPPED":
        fields.append(("run_status", "STOPPED"))
    if status == "STOPPED":
        fields.extend([
            ("poll_count", str(poll_count)),
            ("stop_server_time_calculated", "2026.11.16 12:00:01"),
        ])
    if extra_fields:
        fields.extend(extra_fields)
    fields.append(("start_server_time_calculated", "2026.11.16 11:00:00"))
    return csv_bytes(MANIFEST_HEADER, [[key, value] for key, value in fields])


def metric_row(
    sequence: int,
    started: int,
    *,
    initialized: bool,
    persisted: int,
    returned: int | None = None,
    outcome: str = "OK",
    boundary: str | None = None,
) -> list[str]:
    returned_count = persisted if returned is None else returned
    duration = 20_000
    status = "OK" if returned_count > 0 else "EMPTY"
    boundary_status = boundary or ("VERIFIED" if initialized else "INITIAL_WINDOW")
    capped = returned_count >= 20_000
    return [
        RUN_SHORT, str(sequence), "XAUUSD", str(sequence),
        "1794830000000", "20000", str(initialized).lower(),
        "1794830000000", "0",
        "2026.11.16 11:00:00", "2026.11.16 11:00:00",
        "2026.11.16 09:00:00", "2026.11.16 09:00:00",
        str(started), str(started + duration), str(duration),
        str(returned_count), "0", status, boundary_status,
        str(capped).lower(), "1794830000000", "1",
        str(persisted), outcome,
    ]


def event_row(code: str, poll_sequence: int, *, batch_sequence: int = 0,
              interval_start_msc: int = 0, interval_end_msc: int = 0,
              detail: str = "fixture", symbol: str = "XAUUSD") -> list[str]:
    return [
        "2026.11.16 11:00:00", "2026.11.16 11:00:00",
        "2026.11.16 09:00:00", "2026.11.16 12:00:00",
        "7200", "0", "fresh_quote_crosscheck", str(poll_sequence),
        code, symbol, detail, RUN_SHORT, str(batch_sequence),
        str(interval_start_msc), str(interval_end_msc),
    ]


def tick_row(sequence: int, timestamp: int) -> list[str]:
    return [
        "XAUUSD", RUN_SHORT, str(sequence), str(sequence),
        "2026.11.16 11:00:00", str(timestamp),
        "2026.11.16 11:00:00", "2026.11.16 11:00:00",
        "2026.11.16 09:00:00", "2026.11.16 12:00:00",
        "7200", "0", "fresh_quote_crosscheck", "0",
        "6", "2000.00", "2000.10", "2000.05", "0", "0.0",
        "VERIFIED", "0", "1", "1", "false",
    ]


class CadenceAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.catalogue = self.archive / "index.sqlite3"
        self.db = connect_catalogue(self.catalogue)
        self.db.execute(
            """
            INSERT INTO runs
            (run_id, source_path, account_mode, server, broker_company,
             account_currency, collector_version, run_status, first_seen_utc, last_ingested_utc)
            VALUES (?, ?, 'LIVE', 'HFMarketsKE-Live2', 'HFM', 'USD', '1.05',
                    'RUNNING', '2026-11-16T00:00:00Z', '2026-11-16T00:00:00Z')
            """,
            (RUN_ID, "/fixture/run"),
        )
        self.previous: dict[str, bytes] = {}
        # Model an archived RUNNING manifest followed by the STOPPED append.
        self.add_source("manifest.csv", manifest_bytes(status="RUNNING"))
        metrics = csv_bytes(METRIC_HEADER, [
            metric_row(1, 1_000_000, initialized=False, persisted=1),
            metric_row(2, 1_500_000, initialized=True, persisted=1),
        ])
        self.add_source("tick_poll_metrics.csv", metrics)
        self.add_source(
            "ticks_XAUUSD_20261116_11.csv",
            csv_bytes(TICK_HEADER, [
                tick_row(1, 1_794_830_000_000),
                tick_row(2, 1_794_830_000_500),
            ]),
        )
        self.add_source("events.csv", csv_bytes(EVENT_HEADER, [
            event_row("TERMINAL_CONNECTED", 1),
        ]))
        self.db.commit()

    def finalize_stopped(self, poll_count: int) -> None:
        original = self.previous["manifest.csv"]
        stream = io.StringIO(newline="")
        stream.write(original.decode("utf-8"))
        writer = csv.writer(stream, lineterminator="\r\n")
        writer.writerow(["run_status", "STOPPED"])
        writer.writerow(["poll_count", str(poll_count)])
        writer.writerow(["stop_server_time_calculated", "2026.11.16 12:00:01"])
        self.add_source("manifest.csv", stream.getvalue().encode("utf-8"))
        original_events = self.previous["events.csv"]
        stream_events = io.StringIO(newline="")
        stream_events.write(original_events.decode("utf-8"))
        event_writer = csv.writer(stream_events, lineterminator="\r\n")
        event_writer.writerow(event_row("COLLECTOR_STOPPED", poll_count))
        self.add_source("events.csv", stream_events.getvalue().encode("utf-8"))
        self.db.execute("UPDATE runs SET run_status='STOPPED' WHERE run_id=?", (RUN_ID,))
        self.db.commit()

    def tearDown(self) -> None:
        self.db.close()
        self.temporary.cleanup()

    def add_source(self, relative_path: str, data: bytes) -> None:
        digest = hashlib.sha256(data).hexdigest()
        archive_relative = (
            Path("runs") / "LIVE" / "HFMarketsKE-Live2" / RUN_SHORT
            / f"{Path(relative_path).name}.{digest[:16]}.gz"
        )
        destination = self.archive / archive_relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(gzip.compress(data, mtime=0))
        from csv_records import read_csv_records

        headers, records = read_csv_records(io.StringIO(data.decode("utf-8-sig"), newline=""))
        record_count = sum(1 for _ in records)
        plan = plan_source_observation(
            self.db,
            run_id=RUN_ID,
            relative_path=relative_path,
            observed_sha256=digest,
            observed_size=len(data),
            previous_bytes=self.previous.get(relative_path),
            observed_bytes=data,
        )
        commit_source_observation(
            self.db,
            plan,
            run_id=RUN_ID,
            relative_path=relative_path,
            observed_sha256=digest,
            observed_size=len(data),
            archive_path=str(archive_relative),
            record_count=record_count,
            header_fp=header_fingerprint(headers),
        )
        self.previous[relative_path] = data

    def replace_source_history_for_fixture(self, relative_path: str, data: bytes) -> None:
        """Start a fresh one-observation history for content-focused tests.

        Use this only when a test is exercising CSV semantics, not archive
        revision semantics. Real source histories remain append-only.
        """
        self.db.execute(
            "DELETE FROM source_file_observations WHERE run_id=? AND relative_path=?",
            (RUN_ID, relative_path),
        )
        self.db.execute(
            "DELETE FROM source_path_heads WHERE run_id=? AND relative_path=?",
            (RUN_ID, relative_path),
        )
        self.db.execute(
            "DELETE FROM source_objects WHERE run_id=? AND relative_path=?",
            (RUN_ID, relative_path),
        )
        self.db.commit()
        self.previous.pop(relative_path, None)
        self.add_source(relative_path, data)

    def test_complete_stopped_run_reports_measured_intervals_and_reconciles_rows(self) -> None:
        self.finalize_stopped(2)
        before = hashlib.sha256(self.catalogue.read_bytes()).hexdigest()
        report = audit_collector_cadence(self.catalogue, self.archive)
        after = hashlib.sha256(self.catalogue.read_bytes()).hexdigest()

        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_COMPLETE")
        self.assertEqual(before, after)
        self.assertEqual(len(report["runs"]), 1)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_CAPTURE_COMPLETE")
        self.assertTrue(run["slo_evidence_eligible"])
        self.assertEqual(run["poll_metrics"]["record_count"], 2)
        self.assertEqual(run["poll_metrics"]["adjacent_start_to_start_interval_ms"]["p50"], 500.0)
        self.assertEqual(run["poll_metrics"]["startup_rows_persisted"], 1)
        self.assertEqual(run["poll_metrics"]["steady_state_rows_persisted"], 1)
        self.assertEqual(run["row_reconciliation"]["status"], "MATCH")
        self.assertEqual(run["tick_sources"]["logical_record_count"], 2)
        self.assertEqual(run["events"]["event_code_counts"]["COLLECTOR_STOPPED"], 1)
        self.assertTrue(run["events"]["collector_stopped_event_verified"])
        self.assertFalse(report["read_only_guarantees"]["production_research_duckdb_created"])

    def test_append_only_metric_revision_is_verified_as_a_byte_prefix(self) -> None:
        extra = metric_row(3, 2_000_000, initialized=True, persisted=1)
        original = self.previous["tick_poll_metrics.csv"]
        stream = io.StringIO(newline="")
        stream.write(original.decode("utf-8"))
        writer = csv.writer(stream, lineterminator="\r\n")
        writer.writerow(extra)
        appended = stream.getvalue().encode("utf-8")
        self.add_source("tick_poll_metrics.csv", appended)
        # Extend the tick object and manifest to keep this stopped capture complete.
        self.add_source(
            "ticks_XAUUSD_20261116_11.csv",
            csv_bytes(TICK_HEADER, [
                tick_row(1, 1_794_830_000_000),
                tick_row(2, 1_794_830_000_500),
                tick_row(3, 1_794_830_001_000),
            ]),
        )
        self.finalize_stopped(3)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_CAPTURE_COMPLETE")
        self.assertEqual(run["verified_source_object_count"], 8)
        self.assertEqual(run["poll_metrics"]["record_count"], 3)

    def test_shrunk_metric_revision_is_blocked_as_non_append_history(self) -> None:
        shorter = csv_bytes(METRIC_HEADER, [
            metric_row(1, 1_000_000, initialized=False, persisted=1),
        ])
        self.add_source("tick_poll_metrics.csv", shorter)
        transition = self.db.execute(
            """
            SELECT relationship
            FROM source_file_observations
            WHERE run_id=? AND relative_path=?
            ORDER BY id DESC LIMIT 1
            """,
            (RUN_ID, "tick_poll_metrics.csv"),
        ).fetchone()
        self.assertEqual(transition[0], "SHRUNK")
        # The audit opens an independent read-only SQLite connection. Commit
        # the fixture revision so that connection sees the SHRUNK observation.
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_BLOCKED")
        self.assertEqual(len(report["blocked_runs"]), 1)
        self.assertIn("tick_poll_metrics.csv", report["blocked_runs"][0]["reason"])
        self.assertIn("unsupported history transition SHRUNK", report["blocked_runs"][0]["reason"])

    def test_missing_initial_poll_sequences_are_counted(self) -> None:
        metrics = csv_bytes(METRIC_HEADER, [
            metric_row(3, 2_000_000, initialized=True, persisted=2),
        ])
        self.replace_source_history_for_fixture("tick_poll_metrics.csv", metrics)
        self.finalize_stopped(4)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_METRIC_TRACE_INCOMPLETE")
        self.assertEqual(run["poll_metrics"]["missing_poll_sequence_prefix_count"], 2)
        self.assertEqual(run["poll_metrics"]["missing_poll_sequence_count"], 2)

    def test_unsupported_legacy_collector_is_excluded_not_global_blocker(self) -> None:
        other_id = "LIVE|HFMarketsKE-Live2|legacy_run_002"
        self.db.execute(
            """
            INSERT INTO runs
            (run_id, source_path, account_mode, server, broker_company,
             account_currency, collector_version, run_status, first_seen_utc, last_ingested_utc)
            VALUES (?, ?, 'LIVE', 'HFMarketsKE-Live2', 'HFM', 'USD', '1.04',
                    'STOPPED', '2026-11-13T00:00:00Z', '2026-11-13T00:00:00Z')
            """,
            (other_id, "/fixture/legacy"),
        )
        old_manifest = csv_bytes(MANIFEST_HEADER, [
            ["collector_name", "JollaGoldReadOnlyCollector"],
            ["collector_version", "1.04"],
            ["run_id", "legacy_run_002"],
            ["account_mode", "LIVE"],
            ["broker_company", "HFM"],
            ["server", "HFMarketsKE-Live2"],
            ["configured_symbols", "XAUUSD"],
            ["run_status", "STOPPED"],
        ])
        digest = hashlib.sha256(old_manifest).hexdigest()
        rel = Path("runs/LIVE/HFMarketsKE-Live2/legacy_run_002")
        apath = rel / f"manifest.csv.{digest[:16]}.gz"
        dest = self.archive / apath
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(gzip.compress(old_manifest, mtime=0))
        plan = plan_source_observation(
            self.db, run_id=other_id, relative_path="manifest.csv",
            observed_sha256=digest, observed_size=len(old_manifest),
            previous_bytes=None, observed_bytes=old_manifest,
        )
        commit_source_observation(
            self.db, plan, run_id=other_id, relative_path="manifest.csv",
            observed_sha256=digest, observed_size=len(old_manifest),
            archive_path=str(apath), record_count=8,
            header_fp=header_fingerprint(MANIFEST_HEADER),
        )
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_COMPLETE")
        self.assertEqual(len(report["runs"]), 1)
        self.assertEqual(len(report["excluded_runs"]), 1)
        self.assertIn("collector version", report["excluded_runs"][0]["reason"])

    def test_poll_sequence_gap_and_final_poll_count_mismatch_are_not_hidden(self) -> None:
        metrics = csv_bytes(METRIC_HEADER, [
            metric_row(1, 1_000_000, initialized=False, persisted=1),
            metric_row(3, 2_000_000, initialized=True, persisted=1),
        ])
        self.replace_source_history_for_fixture("tick_poll_metrics.csv", metrics)
        self.finalize_stopped(4)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_METRIC_TRACE_INCOMPLETE")
        self.assertFalse(run["slo_evidence_eligible"])
        self.assertEqual(run["poll_metrics"]["missing_poll_sequence_count"], 1)
        self.assertEqual(run["poll_metrics"]["unmeasured_timer_callbacks_after_last_metric"], 1)

    def test_batch_level_reconciliation_catches_swapped_batch_labels(self) -> None:
        first = metric_row(1, 1_000_000, initialized=False, persisted=1)
        second = metric_row(2, 1_500_000, initialized=True, persisted=1)
        first[3], second[3] = "1", "10"
        self.replace_source_history_for_fixture("tick_poll_metrics.csv", csv_bytes(METRIC_HEADER, [first, second]))
        self.finalize_stopped(2)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["row_reconciliation"]["status"], "MISMATCH")
        self.assertEqual(run["row_reconciliation"]["difference"], 0)
        self.assertEqual(len(run["row_reconciliation"]["batch_mismatches"]), 2)
        self.assertEqual(run["capture_state"], "STOPPED_TICK_ACCOUNTING_INCOMPLETE")
        self.assertFalse(run["slo_evidence_eligible"])

    def test_final_copyticks_error_is_unresolved_even_when_rows_reconcile(self) -> None:
        first = metric_row(1, 1_000_000, initialized=False, persisted=2, returned=2)
        first[3] = "1"
        final_error = metric_row(2, 1_500_000, initialized=True, persisted=0, returned=-1, outcome="API_ERROR")
        final_error[3] = "1"
        final_error[18] = "ERROR"
        final_error[17] = "4800"
        self.replace_source_history_for_fixture("tick_poll_metrics.csv", csv_bytes(METRIC_HEADER, [first, final_error]))
        tick_rows = [tick_row(1, 1_794_830_000_000), tick_row(2, 1_794_830_000_500)]
        tick_rows[1][2] = "1"
        self.replace_source_history_for_fixture("ticks_XAUUSD_20261116_11.csv", csv_bytes(TICK_HEADER, tick_rows))
        self.finalize_stopped(2)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["row_reconciliation"]["status"], "MATCH")
        self.assertEqual(run["capture_state"], "STOPPED_WITH_UNRESOLVED_FINAL_POLL")
        self.assertFalse(run["slo_evidence_eligible"])

    def test_first_recorded_poll_must_show_uninitialized_cursor(self) -> None:
        first = metric_row(1, 1_000_000, initialized=True, persisted=2, returned=2)
        first[3] = "1"
        second = metric_row(2, 1_500_000, initialized=True, persisted=0, returned=0, outcome="NO_NEW_TICKS")
        second[3] = "1"
        self.replace_source_history_for_fixture("tick_poll_metrics.csv", csv_bytes(METRIC_HEADER, [first, second]))
        tick_rows = [tick_row(1, 1_794_830_000_000), tick_row(2, 1_794_830_000_500)]
        tick_rows[1][2] = "1"
        self.replace_source_history_for_fixture("ticks_XAUUSD_20261116_11.csv", csv_bytes(TICK_HEADER, tick_rows))
        self.finalize_stopped(2)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_METRIC_TRACE_INCOMPLETE")
        self.assertFalse(run["poll_metrics"]["initial_cursor_state_verified"])
        self.assertFalse(run["slo_evidence_eligible"])

    def test_terminal_pause_is_reported_as_capture_not_steady_state_success(self) -> None:
        metrics = csv_bytes(METRIC_HEADER, [
            metric_row(1, 1_000_000, initialized=False, persisted=1),
            metric_row(
                2, 1_500_000, initialized=True, persisted=1,
                outcome="UNVERIFIED_PAUSED", boundary="UNVERIFIED",
            ),
        ])
        self.replace_source_history_for_fixture("tick_poll_metrics.csv", metrics)
        self.finalize_stopped(4)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_AFTER_TICK_CAPTURE_PAUSE")
        self.assertTrue(run["poll_metrics"]["terminal_pause"])
        self.assertFalse(run["slo_evidence_eligible"])

    def test_running_capture_is_explicitly_partial(self) -> None:
        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "RUNNING_PARTIAL")
        self.assertFalse(run["slo_evidence_eligible"])
        self.assertEqual(run["poll_metrics"]["unmeasured_timer_callbacks_after_last_metric"], None)

    def test_corrupt_archive_object_blocks_run(self) -> None:
        head = self.db.execute(
            "SELECT archive_path FROM source_objects WHERE run_id=? AND relative_path=?",
            (RUN_ID, "tick_poll_metrics.csv"),
        ).fetchone()
        path = self.archive / head[0]
        path.write_bytes(b"not a gzip archive")

        report = audit_collector_cadence(self.catalogue, self.archive)
        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_BLOCKED")
        self.assertEqual(len(report["blocked_runs"]), 1)

    def test_metrics_header_must_match_exact_v105_ordered_schema(self) -> None:
        headers = list(METRIC_HEADER) + ["unexpected_extension"]
        rows = [metric_row(1, 1_000_000, initialized=False, persisted=1)]
        rows[0].append("unexpected")
        self.replace_source_history_for_fixture("tick_poll_metrics.csv", csv_bytes(headers, rows))
        self.finalize_stopped(2)

        report = audit_collector_cadence(self.catalogue, self.archive)
        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_BLOCKED")
        self.assertIn("exact ordered header supported by v1.05/v1.06", report["blocked_runs"][0]["reason"])

    def test_timer_lag_is_reported_without_being_mislabelled_tick_loss(self) -> None:
        original = self.previous["events.csv"]
        stream = io.StringIO(newline="")
        stream.write(original.decode("utf-8"))
        writer = csv.writer(stream, lineterminator="\r\n")
        writer.writerow(event_row("TIMER_LAG", 2))
        self.add_source("events.csv", stream.getvalue().encode("utf-8"))
        self.finalize_stopped(2)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["events"]["timer_lag_event_count"], 1)
        self.assertEqual(run["capture_state"], "STOPPED_CAPTURE_COMPLETE")
        self.assertTrue(run["slo_evidence_eligible"])

    def test_tick_pause_event_blocks_slo_even_if_poll_and_rows_look_complete(self) -> None:
        original = self.previous["events.csv"]
        stream = io.StringIO(newline="")
        stream.write(original.decode("utf-8"))
        writer = csv.writer(stream, lineterminator="\r\n")
        writer.writerow(event_row("TICK_CURSOR_STALLED", 2, batch_sequence=1))
        self.add_source("events.csv", stream.getvalue().encode("utf-8"))
        self.finalize_stopped(2)

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_TICK_DATA_DEGRADED")
        self.assertFalse(run["slo_evidence_eligible"])
        self.assertEqual(run["events"]["tick_quality_event_count"], 1)

    def test_catalogue_manifest_status_mismatch_blocks_run(self) -> None:
        self.finalize_stopped(2)
        self.db.execute("UPDATE runs SET run_status='RUNNING' WHERE run_id=?", (RUN_ID,))
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_BLOCKED")
        self.assertIn("catalogue/manifest run_status mismatch", report["blocked_runs"][0]["reason"])


    def test_v106_explicit_tick_stream_lifecycle_is_reconciled(self) -> None:
        extra = [
            ("tick_stream_state_XAUUSD_1", "INITIALIZING"),
            ("tick_stream_state_XAUUSD_2", "ACTIVE"),
            ("tick_stream_state_XAUUSD_3", "STALLED_UNVERIFIED"),
        ]
        self.replace_source_history_for_fixture(
            "manifest.csv",
            manifest_bytes(status="RUNNING", version="1.06", extra_fields=extra),
        )
        self.db.execute(
            "UPDATE runs SET collector_version='1.06' WHERE run_id=?",
            (RUN_ID,),
        )
        rows = [
            event_row(
                "TICK_STREAM_STATUS", 0,
                detail="from=NOT_STARTED to=INITIALIZING reason=collector_started",
            ),
            event_row("TERMINAL_CONNECTED", 1),
            event_row(
                "TICK_STREAM_STATUS", 1,
                detail="from=INITIALIZING to=ACTIVE reason=verified_batch",
            ),
            event_row(
                "TICK_CURSOR_PAUSED_UNVERIFIED", 3,
                detail="cursor overlap unverified",
                batch_sequence=2,
                interval_start_msc=1794830000000,
                interval_end_msc=1794830000500,
            ),
            event_row(
                "TICK_STREAM_STATUS", 3,
                detail="from=ACTIVE to=STALLED_UNVERIFIED reason=boundary_mismatch",
            ),
        ]
        self.replace_source_history_for_fixture("events.csv", csv_bytes(EVENT_HEADER, rows))
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_COMPLETE")
        lifecycle = report["runs"][0]["tick_stream_lifecycle"]
        self.assertEqual(lifecycle["contract_version"], "1.06")
        self.assertEqual(lifecycle["status_source"], "EXPLICIT_EVENT_AND_MANIFEST_HISTORY")
        self.assertEqual(lifecycle["initial_status"], "INITIALIZING")
        self.assertEqual(lifecycle["final_status"], "STALLED_UNVERIFIED")
        self.assertEqual(len(lifecycle["transitions"]), 3)
        self.assertFalse(report["runs"][0]["slo_evidence_eligible"])

    def test_v106_stopped_lifecycle_requires_final_manifest_match(self) -> None:
        extra = [
            ("tick_stream_state_XAUUSD_1", "INITIALIZING"),
            ("tick_stream_state_XAUUSD_2", "ACTIVE"),
            ("tick_stream_final_status_XAUUSD", "ACTIVE"),
            ("tick_stream_final_cursor_stalled_XAUUSD", "false"),
        ]
        self.replace_source_history_for_fixture(
            "manifest.csv",
            manifest_bytes(status="STOPPED", version="1.06", extra_fields=extra),
        )
        self.db.execute(
            "UPDATE runs SET collector_version='1.06' WHERE run_id=?",
            (RUN_ID,),
        )
        self.replace_source_history_for_fixture("events.csv", csv_bytes(EVENT_HEADER, [
            event_row(
                "TICK_STREAM_STATUS", 0,
                detail="from=NOT_STARTED to=INITIALIZING reason=collector_started",
            ),
            event_row("TERMINAL_CONNECTED", 1),
            event_row(
                "TICK_STREAM_STATUS", 1,
                detail="from=INITIALIZING to=ACTIVE reason=verified_batch",
            ),
            event_row("COLLECTOR_STOPPED", 2),
        ]))
        self.db.execute("UPDATE runs SET run_status='STOPPED' WHERE run_id=?", (RUN_ID,))
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        lifecycle = report["runs"][0]["tick_stream_lifecycle"]
        self.assertEqual(lifecycle["final_status"], "ACTIVE")
        self.assertEqual(lifecycle["final_manifest_status"], "ACTIVE")
        self.assertTrue(report["runs"][0]["slo_evidence_eligible"])

    def test_v106_discontinuous_tick_stream_transition_chain_blocks(self) -> None:
        extra = [
            ("tick_stream_state_XAUUSD_1", "INITIALIZING"),
            ("tick_stream_state_XAUUSD_2", "ACTIVE"),
            ("tick_stream_state_XAUUSD_3", "STALLED_UNVERIFIED"),
        ]
        self.replace_source_history_for_fixture(
            "manifest.csv",
            manifest_bytes(status="RUNNING", version="1.06", extra_fields=extra),
        )
        self.db.execute(
            "UPDATE runs SET collector_version='1.06' WHERE run_id=?",
            (RUN_ID,),
        )
        rows = [
            event_row(
                "TICK_STREAM_STATUS", 0,
                detail="from=NOT_STARTED to=INITIALIZING reason=collector_started",
            ),
            event_row("TERMINAL_CONNECTED", 1),
            event_row(
                "TICK_STREAM_STATUS", 1,
                detail="from=INITIALIZING to=ACTIVE reason=verified_batch",
            ),
            event_row(
                "TICK_STREAM_STATUS", 2,
                detail="from=ACTIVE to=STALLED_UNVERIFIED reason=boundary_mismatch",
            ),
            event_row(
                "TICK_STREAM_STATUS", 3,
                detail="from=ACTIVE to=ACTIVE reason=invalid_chain",
            ),
        ]
        self.replace_source_history_for_fixture("events.csv", csv_bytes(EVENT_HEADER, rows))
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        self.assertEqual(report["status"], "READ_ONLY_CADENCE_AUDIT_BLOCKED")
        self.assertIn("transition chain is discontinuous", report["blocked_runs"][0]["reason"])


    def test_v106_stopped_without_active_tick_stream_is_not_slo_eligible(self) -> None:
        extra = [
            ("tick_stream_state_XAUUSD_1", "INITIALIZING"),
            ("tick_stream_final_status_XAUUSD", "INITIALIZING"),
            ("tick_stream_final_cursor_stalled_XAUUSD", "false"),
        ]
        self.replace_source_history_for_fixture(
            "manifest.csv",
            manifest_bytes(status="STOPPED", version="1.06", extra_fields=extra),
        )
        self.db.execute(
            "UPDATE runs SET collector_version='1.06', run_status='STOPPED' WHERE run_id=?",
            (RUN_ID,),
        )
        self.replace_source_history_for_fixture("events.csv", csv_bytes(EVENT_HEADER, [
            event_row(
                "TICK_STREAM_STATUS", 0,
                detail="from=NOT_STARTED to=INITIALIZING reason=collector_started",
            ),
            event_row("TERMINAL_CONNECTED", 1),
            event_row("COLLECTOR_STOPPED", 2),
        ]))
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        run = report["runs"][0]
        self.assertEqual(run["capture_state"], "STOPPED_TICK_STREAM_NOT_ACTIVE")
        self.assertFalse(run["slo_evidence_eligible"])
        self.assertEqual(run["tick_stream_lifecycle"]["final_status"], "INITIALIZING")

    def test_v105_stalled_status_is_derived_from_legacy_pause_event(self) -> None:
        rows = [
            event_row("TERMINAL_CONNECTED", 1),
            event_row(
                "TICK_CURSOR_PAUSED_UNVERIFIED", 2,
                detail="legacy pause",
                batch_sequence=2,
                interval_start_msc=1794830000000,
                interval_end_msc=1794830000500,
            ),
        ]
        self.add_source("events.csv", csv_bytes(EVENT_HEADER, rows))
        self.db.commit()

        report = audit_collector_cadence(self.catalogue, self.archive)
        lifecycle = report["runs"][0]["tick_stream_lifecycle"]
        self.assertEqual(lifecycle["contract_version"], "1.05")
        self.assertEqual(lifecycle["status_source"], "LEGACY_TERMINAL_EVENTS")
        self.assertEqual(lifecycle["final_status"], "STALLED_UNVERIFIED")

    def test_event_time_burst_windows_use_tick_event_timestamps(self) -> None:
        report = audit_collector_cadence(self.catalogue, self.archive)
        burst = report["runs"][0]["tick_sources"]["observed_event_time_burst_windows"]
        self.assertEqual(burst["1s"]["maximum_tick_count_in_any_window"], 2)
        self.assertEqual(burst["1s"]["observed_rate_ticks_per_second"], 2.0)

if __name__ == "__main__":
    unittest.main()
