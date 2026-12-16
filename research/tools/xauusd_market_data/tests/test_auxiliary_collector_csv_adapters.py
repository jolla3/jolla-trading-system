from __future__ import annotations

import csv
import gzip
import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import duckdb

import catalogue_snapshot
from archive_catalogue import header_fingerprint, source_object_id
from catalogue_snapshot import CatalogueIntegrityError
from collector_csv_common import CollectorRowStructuralError
from collector_csv_contracts import (
    COLLECTOR_EVENTS_SOURCE_CONTRACT,
    COLLECTOR_EVENTS_SOURCE_NAMESPACE,
    COLLECTOR_EVENTS_V1_HEADERS,
    POLL_METRICS_SOURCE_CONTRACT,
    POLL_METRICS_SOURCE_NAMESPACE,
    POLL_METRICS_V1_HEADERS,
    SourceContractError,
    validate_source_key,
)
from collector_events_storage import (
    EVENT_FACT_TABLE,
    EVENT_QUALITY_TABLE,
    convert_collector_event_row,
    initialize_collector_events_schema,
    write_collector_events_archive_facts,
)
from source_admission import (
    FactWriteContext,
    SourcePathKey,
    VerifiedTickSource,
    initialize_state,
)
from tick_poll_metrics_storage import (
    POLL_FACT_TABLE,
    POLL_QUALITY_TABLE,
    convert_tick_poll_metric_row,
    initialize_tick_poll_metrics_schema,
    write_tick_poll_metrics_archive_facts,
)

RUN_ID = "LIVE|HFMarketsKE-Live2|run-aux-test"
SOURCE_RUN_ID = "run-aux-test"
STAMP = "2026.11.17 10:00:00"


def poll_row(**overrides: object) -> dict[str, str]:
    values = {
        "run_id": SOURCE_RUN_ID,
        "poll_sequence": "1",
        "symbol": "XAUUSD",
        "batch_sequence": "0",
        "requested_from_msc": "1794909600000",
        "requested_count": "20000",
        "cursor_initialized_before": "false",
        "cursor_msc_before": "0",
        "cursor_occurrences_before": "0",
        "call_started_server_time_calculated": STAMP,
        "call_finished_server_time_calculated": STAMP,
        "call_started_gmt_time": STAMP,
        "call_finished_gmt_time": STAMP,
        "started_monotonic_us": "100",
        "finished_monotonic_us": "110",
        "duration_us": "10",
        "returned_count": "0",
        "copy_error": "0",
        "api_status": "EMPTY",
        "boundary_status": "NOT_APPLICABLE",
        "batch_capped": "false",
        "cursor_msc_after": "0",
        "cursor_occurrences_after": "0",
        "rows_persisted": "0",
        "outcome": "NO_NEW_TICKS",
    }
    values.update({key: str(value) for key, value in overrides.items()})
    return values


def event_row(**overrides: object) -> dict[str, str]:
    values = {
        "capture_server_time_calculated": STAMP,
        "last_quote_server_time": STAMP,
        "capture_gmt_time": STAMP,
        "capture_local_time": STAMP,
        "calculated_server_minus_gmt_seconds": "10800",
        "last_quote_lag_ms": "10",
        "clock_quality": "fresh_quote_crosscheck",
        "poll_sequence": "0",
        "code": "COLLECTOR_STARTED",
        "symbol": "",
        "detail": "",
        "run_id": SOURCE_RUN_ID,
        "batch_sequence": "0",
        "interval_start_msc": "0",
        "interval_end_msc": "0",
    }
    values.update({key: str(value) for key, value in overrides.items()})
    return values


def csv_bytes(headers: tuple[str, ...], rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([row[name] for name in headers])
    return buffer.getvalue().encode("utf-8")


def csv_row_bytes(headers: tuple[str, ...], row: dict[str, str]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([row[name] for name in headers])
    return buffer.getvalue().encode("utf-8")


class AuxiliaryCollectorCsvAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-aux-csv-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.db = duckdb.connect(str(self.root / "aux-test.duckdb"))
        initialize_state(self.db)
        initialize_tick_poll_metrics_schema(self.db)
        initialize_collector_events_schema(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def add_epoch(
        self, namespace: str, relative_path: str, epoch_id: str, *, run_id: str = RUN_ID
    ) -> None:
        self.db.execute(
            """
            INSERT INTO source_path_epochs (
                source_epoch_id, source_namespace, run_id, source_relative_path,
                state, opening_decision_id, opened_at
            )
            VALUES (?, ?, ?, ?, 'ACTIVE', ?, current_timestamp)
            """,
            (epoch_id, namespace, run_id, relative_path, f"open-{epoch_id}"),
        )

    def make_source(
        self,
        *,
        namespace: str,
        relative_path: str,
        raw: bytes,
        complete_records: int,
        observed_records: int | None = None,
        ends_with_line_terminator: bool | None = None,
        run_id: str = RUN_ID,
        catalogued_collector_version: str | None = None,
    ) -> VerifiedTickSource:
        digest = hashlib.sha256(raw).hexdigest()
        object_id = source_object_id(run_id, relative_path, digest)
        archive_relative = f"objects/{object_id}.csv.gz"
        archive_path = self.archive_root / archive_relative
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        archive_path.write_bytes(gzip.compress(raw, mtime=0))
        headers = (
            POLL_METRICS_V1_HEADERS
            if namespace == POLL_METRICS_SOURCE_NAMESPACE
            else COLLECTOR_EVENTS_V1_HEADERS
        )
        if observed_records is None:
            observed_records = complete_records
        if ends_with_line_terminator is None:
            ends_with_line_terminator = raw.endswith((b"\n", b"\r"))
        return VerifiedTickSource(
            archive_root=str(self.archive_root.resolve()),
            archive_relative_path=archive_relative,
            source_object_id=object_id,
            sha256=digest,
            original_size=len(raw),
            complete_record_count=complete_records,
            observed_record_count=observed_records,
            header_fingerprint=header_fingerprint(headers),
            ends_with_line_terminator=ends_with_line_terminator,
            catalogued_collector_version=catalogued_collector_version,
        )

    def context(
        self,
        *,
        namespace: str,
        relative_path: str,
        epoch_id: str,
        source: VerifiedTickSource,
        previous_records: int,
        previous_size: int,
        previous_hash: str | None,
        expected_start: int,
        expected_end: int,
        run_id: str = RUN_ID,
    ) -> FactWriteContext:
        return FactWriteContext(
            action="BASELINE" if previous_records == 0 else "APPEND",
            key=SourcePathKey(namespace, run_id, relative_path),
            source_epoch_id=epoch_id,
            verified_source=source,
            previous_accepted_record_count=previous_records,
            previous_accepted_original_size=previous_size,
            previous_accepted_prefix_sha256=previous_hash,
            expected_ordinal_start=expected_start,
            expected_ordinal_end=expected_end,
        )

    def _allowlisted_v105_event_context(
        self,
        *,
        raw: bytes,
        epoch: str,
        complete_records: int,
    ):
        run_id = "LIVE|HFMarketsKE-Live2|20261116_125446_93500228"
        relative = "events.csv"
        self.add_epoch(
            COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative,
            epoch,
            run_id=run_id,
        )
        source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=complete_records,
            run_id=run_id,
            catalogued_collector_version="1.05",
        )
        context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=complete_records,
            run_id=run_id,
        )
        return source, context

    def run_in_transaction(self, callback, context):
        self.db.execute("BEGIN TRANSACTION")
        try:
            result = callback(self.db, context)
            self.db.execute("COMMIT")
            return result
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def test_explicit_source_contracts_reject_wrong_scope_and_path(self) -> None:
        run_id, contract = validate_source_key(
            SourcePathKey(
                POLL_METRICS_SOURCE_NAMESPACE,
                RUN_ID,
                "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/tick_poll_metrics.csv",
            )
        )
        self.assertEqual(run_id, SOURCE_RUN_ID)
        self.assertEqual(contract, POLL_METRICS_SOURCE_CONTRACT)
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    COLLECTOR_EVENTS_SOURCE_NAMESPACE,
                    "DEMO|HFMarketsKE-Live2|run-aux-test",
                    "events.csv",
                )
            )
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    COLLECTOR_EVENTS_SOURCE_NAMESPACE,
                    RUN_ID,
                    "ticks_XAUUSD_20261117_1000.csv",
                )
            )

    def test_catalogue_preflight_uses_exact_family_headers_and_event_identity(self) -> None:
        cases = (
            (
                POLL_METRICS_V1_HEADERS,
                [poll_row()],
                POLL_METRICS_SOURCE_CONTRACT,
                "tick_poll_metrics.csv",
            ),
            (
                COLLECTOR_EVENTS_V1_HEADERS,
                [event_row(symbol="", detail="")],
                COLLECTOR_EVENTS_SOURCE_CONTRACT,
                "events.csv",
            ),
        )
        for headers, rows, contract, filename in cases:
            with self.subTest(filename=filename):
                relative = (
                    "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/"
                    f"run-aux-test/{filename}"
                )
                raw = csv_bytes(headers, rows)
                archive = self.root / f"{filename}.gz"
                archive.write_bytes(gzip.compress(raw, mtime=0))
                metadata = catalogue_snapshot._ObjectMetadata(
                    source_object_id=hashlib.sha256((filename + raw.hex()).encode()).hexdigest(),
                    run_id=RUN_ID,
                    relative_path=relative,
                    sha256=hashlib.sha256(raw).hexdigest(),
                    original_size=len(raw),
                    archive_path=f"objects/{filename}.gz",
                    record_count=1,
                    header_fingerprint=header_fingerprint(headers),
                    chunk_row_count=1,
                    chunk_archive_path=f"objects/{filename}.gz",
                    chunk_validation_status="valid",
                )
                verified = catalogue_snapshot._parse_tick_csv(
                    archive,
                    metadata,
                    SOURCE_RUN_ID,
                    allow_incomplete_tail=True,
                    ends_with_line_terminator=True,
                    contract=contract,
                )
                self.assertEqual(verified.record_count, 1)
                self.assertEqual(verified.observed_row_count, 1)

        reversed_headers = tuple(reversed(COLLECTOR_EVENTS_V1_HEADERS))
        reversed_raw = csv_bytes(reversed_headers, [event_row()])
        reversed_archive = self.root / "reversed-events.csv.gz"
        reversed_archive.write_bytes(gzip.compress(reversed_raw, mtime=0))
        reversed_metadata = catalogue_snapshot._ObjectMetadata(
            source_object_id="reversed-event-source",
            run_id=RUN_ID,
            relative_path="events.csv",
            sha256=hashlib.sha256(reversed_raw).hexdigest(),
            original_size=len(reversed_raw),
            archive_path="objects/reversed-events.csv.gz",
            record_count=1,
            header_fingerprint=header_fingerprint(reversed_headers),
            chunk_row_count=1,
            chunk_archive_path="objects/reversed-events.csv.gz",
            chunk_validation_status="valid",
        )
        with self.assertRaises(CatalogueIntegrityError) as caught:
            catalogue_snapshot._parse_tick_csv(
                reversed_archive,
                reversed_metadata,
                SOURCE_RUN_ID,
                allow_incomplete_tail=True,
                ends_with_line_terminator=True,
                contract=COLLECTOR_EVENTS_SOURCE_CONTRACT,
            )
        self.assertEqual(caught.exception.reason_code, "CSV_HEADER_ORDER_MISMATCH")

    def test_poll_converter_retains_empty_and_error_poll_outcomes(self) -> None:
        empty = convert_tick_poll_metric_row(
            poll_row(),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(empty.quality_status, "ACCEPTED")
        self.assertEqual(empty.fact_values[16], 0)
        self.assertEqual(empty.fact_values[18], "EMPTY")
        self.assertEqual(empty.fact_values[24], "NO_NEW_TICKS")

        failed = convert_tick_poll_metric_row(
            poll_row(
                poll_sequence="2",
                started_monotonic_us="120",
                finished_monotonic_us="128",
                duration_us="8",
                returned_count="-1",
                copy_error="4401",
                api_status="ERROR",
                outcome="API_ERROR",
            ),
            data_record_ordinal=2,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(failed.quality_status, "DEGRADED")
        self.assertIn("API_ERROR", failed.issue_codes)
        self.assertEqual(failed.fact_values[16], -1)

    def test_poll_converter_covers_positive_batches_and_pause_outcomes(self) -> None:
        cases = (
            (
                "initial-window",
                poll_row(
                    poll_sequence="3",
                    batch_sequence="1",
                    started_monotonic_us="130",
                    finished_monotonic_us="150",
                    duration_us="20",
                    returned_count="120",
                    api_status="OK",
                    boundary_status="INITIAL_WINDOW",
                    cursor_msc_after="1794909600123",
                    cursor_occurrences_after="2",
                    rows_persisted="120",
                    outcome="OK",
                ),
                "ACCEPTED",
            ),
            (
                "partial-api-error",
                poll_row(
                    poll_sequence="4",
                    batch_sequence="2",
                    cursor_initialized_before="true",
                    cursor_msc_before="1794909600000",
                    cursor_occurrences_before="1",
                    started_monotonic_us="160",
                    finished_monotonic_us="170",
                    duration_us="10",
                    returned_count="100",
                    copy_error="4401",
                    api_status="PARTIAL_ERROR",
                    boundary_status="VERIFIED",
                    cursor_msc_after="1794909600000",
                    cursor_occurrences_after="1",
                    rows_persisted="80",
                    outcome="PARTIAL_API_ERROR_PAUSED",
                ),
                "DEGRADED",
            ),
            (
                "unverified-boundary",
                poll_row(
                    poll_sequence="5",
                    batch_sequence="3",
                    cursor_initialized_before="true",
                    cursor_msc_before="1794909600000",
                    cursor_occurrences_before="1",
                    started_monotonic_us="180",
                    finished_monotonic_us="190",
                    duration_us="10",
                    returned_count="100",
                    api_status="OK",
                    boundary_status="UNVERIFIED",
                    cursor_msc_after="1794909600000",
                    cursor_occurrences_after="1",
                    rows_persisted="100",
                    outcome="UNVERIFIED_PAUSED",
                ),
                "DEGRADED",
            ),
            (
                "persistence-failure",
                poll_row(
                    poll_sequence="6",
                    batch_sequence="4",
                    started_monotonic_us="200",
                    finished_monotonic_us="210",
                    duration_us="10",
                    returned_count="100",
                    api_status="OK",
                    boundary_status="INITIAL_WINDOW",
                    outcome="PERSISTENCE_FAILED",
                ),
                "DEGRADED",
            ),
            (
                "capped-continue",
                poll_row(
                    poll_sequence="7",
                    batch_sequence="5",
                    started_monotonic_us="220",
                    finished_monotonic_us="230",
                    duration_us="10",
                    returned_count="20000",
                    api_status="OK",
                    boundary_status="INITIAL_WINDOW",
                    batch_capped="true",
                    cursor_msc_after="1794909600123",
                    cursor_occurrences_after="2",
                    rows_persisted="20000",
                    outcome="CAP_CONTINUE",
                ),
                "DEGRADED",
            ),
        )
        for name, row, expected_quality in cases:
            with self.subTest(name=name):
                result = convert_tick_poll_metric_row(
                    row,
                    data_record_ordinal=1,
                    expected_run_id=SOURCE_RUN_ID,
                )
                self.assertEqual(result.quality_status, expected_quality)
                self.assertIsNotNone(result.fact_values)

    def test_poll_converter_rejects_contradictory_or_malformed_complete_rows(self) -> None:
        bad_duration = convert_tick_poll_metric_row(
            poll_row(duration_us="11"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(bad_duration.quality_status, "REJECTED")
        self.assertIsNone(bad_duration.fact_values)
        self.assertIn("DURATION_DIFFERS_FROM_MONOTONIC_INTERVAL", bad_duration.issue_codes)

        mismatch = convert_tick_poll_metric_row(
            poll_row(api_status="OK"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(mismatch.quality_status, "REJECTED")
        with self.assertRaises(CollectorRowStructuralError):
            convert_tick_poll_metric_row(
                poll_row(run_id="another-run"),
                data_record_ordinal=1,
                expected_run_id=SOURCE_RUN_ID,
            )

    def test_event_converter_preserves_empty_payload_and_new_codes(self) -> None:
        ordinary = convert_collector_event_row(
            event_row(),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(ordinary.quality_status, "ACCEPTED")
        self.assertEqual(ordinary.fact_values[8], "COLLECTOR_STARTED")
        self.assertEqual(ordinary.fact_values[9], "")
        self.assertEqual(ordinary.fact_values[10], "")

        future = convert_collector_event_row(
            event_row(
                code="A_NEW_EVENT_CODE",
                symbol="XAUUSD_M1",
                detail="new collector event detail",
                clock_quality="future_clock_mode",
                last_quote_lag_ms="7000",
            ),
            data_record_ordinal=2,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(future.quality_status, "DEGRADED")
        self.assertIn("UNKNOWN_CLOCK_QUALITY", future.issue_codes)
        self.assertEqual(future.fact_values[8], "A_NEW_EVENT_CODE")
        self.assertEqual(future.fact_values[9], "XAUUSD_M1")

    def test_poll_writer_keeps_distinct_source_rows_and_quality(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/tick_poll_metrics.csv"
        epoch = "poll-epoch"
        self.add_epoch(POLL_METRICS_SOURCE_NAMESPACE, relative, epoch)
        rows = [
            poll_row(),
            poll_row(
                poll_sequence="2",
                started_monotonic_us="120",
                finished_monotonic_us="128",
                duration_us="8",
                returned_count="-1",
                copy_error="4401",
                api_status="ERROR",
                outcome="API_ERROR",
            ),
        ]
        raw = csv_bytes(POLL_METRICS_V1_HEADERS, rows)
        source = self.make_source(
            namespace=POLL_METRICS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=2,
        )
        context = self.context(
            namespace=POLL_METRICS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=2,
        )

        result = self.run_in_transaction(write_tick_poll_metrics_archive_facts, context)

        self.assertEqual(
            (result.occurrence_count, result.accepted_count, result.degraded_count, result.rejected_count, result.fact_count),
            (2, 1, 1, 0, 2),
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, quality_status FROM {POLL_QUALITY_TABLE} ORDER BY 1"
            ).fetchall(),
            [(1, "ACCEPTED"), (2, "DEGRADED")],
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, poll_sequence, outcome FROM {POLL_FACT_TABLE} ORDER BY 1"
            ).fetchall(),
            [(1, 1, "NO_NEW_TICKS"), (2, 2, "API_ERROR")],
        )

    def test_event_writer_keeps_identical_domain_rows_as_two_occurrences(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        duplicate = event_row()
        raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [duplicate, duplicate])
        source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=2,
        )
        context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=2,
        )

        result = self.run_in_transaction(write_collector_events_archive_facts, context)

        self.assertEqual(result.occurrence_count, 2)
        self.assertEqual(result.fact_count, 2)
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, code, poll_sequence FROM {EVENT_FACT_TABLE} ORDER BY 1"
            ).fetchall(),
            [(1, "COLLECTOR_STARTED", 0), (2, "COLLECTOR_STARTED", 0)],
        )

    def test_event_writer_appends_only_new_ordinals_after_exact_raw_prefix(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-append-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        first_row = event_row()
        first_raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [first_row])
        first_source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=first_raw,
            complete_records=1,
        )
        first_context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=first_source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=1,
        )
        self.run_in_transaction(write_collector_events_archive_facts, first_context)

        second_row = event_row(code="TIMER_LAG", detail="timer delayed")
        appended_raw = first_raw + csv_row_bytes(COLLECTOR_EVENTS_V1_HEADERS, second_row)
        appended_source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=appended_raw,
            complete_records=2,
        )
        appended_context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=appended_source,
            previous_records=1,
            previous_size=len(first_raw),
            previous_hash=hashlib.sha256(first_raw).hexdigest(),
            expected_start=2,
            expected_end=2,
        )

        result = self.run_in_transaction(write_collector_events_archive_facts, appended_context)

        self.assertEqual(result.occurrence_count, 1)
        self.assertEqual(result.committed_ordinal_start, 2)
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, code FROM {EVENT_FACT_TABLE} ORDER BY 1"
            ).fetchall(),
            [(1, "COLLECTOR_STARTED"), (2, "TIMER_LAG")],
        )

    def test_noop_replay_verifies_archive_without_duplicate_occurrences(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-noop-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [event_row()])
        source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=1,
        )
        baseline_context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=1,
        )
        self.run_in_transaction(write_collector_events_archive_facts, baseline_context)

        noop_context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=1,
            previous_size=len(raw),
            previous_hash=hashlib.sha256(raw).hexdigest(),
            expected_start=2,
            expected_end=1,
        )
        result = self.run_in_transaction(
            write_collector_events_archive_facts,
            noop_context,
        )

        self.assertEqual(
            (result.occurrence_count, result.accepted_count, result.degraded_count, result.rejected_count, result.fact_count),
            (0, 0, 0, 0, 0),
        )
        self.assertIsNone(result.committed_ordinal_start)
        self.assertIsNone(result.committed_ordinal_end)
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE}").fetchone()[0],
            1,
        )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE}").fetchone()[0],
            1,
        )

    def test_malformed_utf8_rolls_back_rows_already_appended(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-invalid-utf8-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [event_row()]) + b"\xff\n"
        source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=2,
        )
        context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=2,
        )

        with self.assertRaisesRegex(RuntimeError, "not valid UTF-8"):
            self.run_in_transaction(
                lambda db, ctx: write_collector_events_archive_facts(
                    db, ctx, batch_size=1
                ),
                context,
            )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE}").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE}").fetchone()[0],
            0,
        )

    def test_gzip_crc_failure_rolls_back_rows_already_appended(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-gzip-crc-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [event_row()])
        source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=1,
        )
        archive_path = self.archive_root / source.archive_relative_path
        compressed = bytearray(archive_path.read_bytes())
        compressed[-8] ^= 0x01
        archive_path.write_bytes(compressed)
        context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=1,
        )

        with self.assertRaisesRegex(RuntimeError, "gzip integrity/CRC failure"):
            self.run_in_transaction(
                lambda db, ctx: write_collector_events_archive_facts(
                    db, ctx, batch_size=1
                ),
                context,
            )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE}").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE}").fetchone()[0],
            0,
        )

    def test_changed_accepted_prefix_rolls_back_a_flushed_append_batch(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-prefix-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        first_row = event_row()
        first_raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [first_row])
        first_source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=first_raw,
            complete_records=1,
        )
        first_context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=first_source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=1,
        )
        self.run_in_transaction(write_collector_events_archive_facts, first_context)

        changed_prefix = csv_bytes(
            COLLECTOR_EVENTS_V1_HEADERS,
            [event_row(detail="tampered accepted prefix")],
        )
        append_row = event_row(code="TIMER_LAG", detail="timer delayed")
        changed_raw = changed_prefix + csv_row_bytes(COLLECTOR_EVENTS_V1_HEADERS, append_row)
        changed_source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=changed_raw,
            complete_records=2,
        )
        changed_context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=changed_source,
            previous_records=1,
            previous_size=len(first_raw),
            previous_hash=hashlib.sha256(first_raw).hexdigest(),
            expected_start=2,
            expected_end=2,
        )

        with self.assertRaisesRegex(RuntimeError, "accepted checkpoint prefix"):
            self.run_in_transaction(
                lambda db, ctx: write_collector_events_archive_facts(
                    db, ctx, batch_size=1
                ),
                changed_context,
            )
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, code FROM {EVENT_FACT_TABLE} ORDER BY 1"
            ).fetchall(),
            [(1, "COLLECTOR_STARTED")],
        )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE}").fetchone()[0],
            1,
        )

    def test_incomplete_terminal_event_tail_is_deferred_not_promoted(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-tail-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        complete_row = event_row(code="COLLECTOR_STARTED")
        raw_complete = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [complete_row])
        raw = raw_complete + b"2026.11.17 10:00:01,2026.11.17"
        source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=1,
            observed_records=2,
            ends_with_line_terminator=False,
        )
        context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=1,
        )

        result = self.run_in_transaction(write_collector_events_archive_facts, context)

        self.assertEqual(result.occurrence_count, 1)
        self.assertEqual(result.complete_record_count, 1)
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE}").fetchone()[0],
            1,
        )

    def test_v105_allowlisted_shifted_event_is_rejected_with_provenance_and_replays(self) -> None:
        run_suffix = "20261116_125446_93500228"
        lines = [",".join(COLLECTOR_EVENTS_V1_HEADERS)]
        for ordinal in range(1, 21):
            row = event_row(
                run_id=run_suffix,
                poll_sequence=str(ordinal),
                code="TICK_CURSOR_PAUSED_COPY_ERROR" if ordinal == 3 else "COLLECTOR_STARTED",
                symbol="XAUUSD" if ordinal == 3 else "",
                detail="Rows were preserved" if ordinal == 3 else "",
            )
            values = [row[name] for name in COLLECTOR_EVENTS_V1_HEADERS]
            if ordinal == 3:
                # Reproduce the archived unquoted comma inside detail. The
                # parser sees the run suffix in batch_sequence, one column late.
                values[11] = (
                    " but CopyTicks reported an error; continuity is unproven so cursor will not advance"
                )
                values[12] = run_suffix
                values[13] = "1"
                values[14] = "1794613499938"
                values.append("1794614399938")
            lines.append(",".join(values))
        raw = ("\n".join(lines) + "\n").encode("utf-8")
        source, context = self._allowlisted_v105_event_context(
            raw=raw,
            epoch="v105-known-malformed-event-epoch",
            complete_records=20,
        )

        with patch("collector_events_storage.KNOWN_V105_MALFORMED_EVENT_SHA256", source.sha256), patch(
            "auxiliary_csv_writer.KNOWN_V105_MALFORMED_EVENT_SHA256", source.sha256
        ):
            result = self.run_in_transaction(write_collector_events_archive_facts, context)
        self.assertEqual(
            (result.occurrence_count, result.accepted_count, result.degraded_count,
             result.rejected_count, result.fact_count),
            (20, 19, 0, 1, 19),
        )
        occurrence = self.db.execute(
            f"SELECT source_object_id, source_sha256, quality_status, issue_codes_json "
            f"FROM {EVENT_QUALITY_TABLE} WHERE source_epoch_id=? AND data_record_ordinal=3",
            ("v105-known-malformed-event-epoch",),
        ).fetchone()
        self.assertEqual(occurrence[0], source.source_object_id)
        self.assertEqual(occurrence[1], source.sha256)
        self.assertEqual(occurrence[2], "REJECTED")
        self.assertIn("SURPLUS_CSV_FIELDS", occurrence[3])
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE} "
                "WHERE source_epoch_id=? AND data_record_ordinal=3",
                ("v105-known-malformed-event-epoch",),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE} WHERE source_epoch_id=?",
                ("v105-known-malformed-event-epoch",),
            ).fetchone()[0],
            19,
        )

        noop_context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path="events.csv",
            epoch_id="v105-known-malformed-event-epoch",
            source=source,
            previous_records=20,
            previous_size=len(raw),
            previous_hash=source.sha256,
            expected_start=21,
            expected_end=20,
            run_id="LIVE|HFMarketsKE-Live2|20261116_125446_93500228",
        )
        with patch("collector_events_storage.KNOWN_V105_MALFORMED_EVENT_SHA256", source.sha256), patch(
            "auxiliary_csv_writer.KNOWN_V105_MALFORMED_EVENT_SHA256", source.sha256
        ):
            replay = self.run_in_transaction(write_collector_events_archive_facts, noop_context)
        self.assertEqual((replay.occurrence_count, replay.fact_count, replay.rejected_count), (0, 0, 0))
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE} WHERE source_epoch_id=?",
                ("v105-known-malformed-event-epoch",),
            ).fetchone()[0],
            20,
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE} WHERE source_epoch_id=?",
                ("v105-known-malformed-event-epoch",),
            ).fetchone()[0],
            19,
        )

    def test_v105_allowlisted_ordinal_must_remain_one_surplus_field(self) -> None:
        raw = csv_bytes(
            COLLECTOR_EVENTS_V1_HEADERS,
            [event_row(run_id="20261116_125446_93500228") for _ in range(3)],
        )
        source, context = self._allowlisted_v105_event_context(
            raw=raw,
            epoch="v105-allowlist-no-longer-matches-epoch",
            complete_records=3,
        )
        with patch("collector_events_storage.KNOWN_V105_MALFORMED_EVENT_SHA256", source.sha256), patch(
            "auxiliary_csv_writer.KNOWN_V105_MALFORMED_EVENT_SHA256", source.sha256
        ):
            with self.assertRaisesRegex(RuntimeError, "no longer has exactly one surplus field"):
                self.run_in_transaction(write_collector_events_archive_facts, context)
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE} WHERE source_epoch_id=?",
                ("v105-allowlist-no-longer-matches-epoch",),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE} WHERE source_epoch_id=?",
                ("v105-allowlist-no-longer-matches-epoch",),
            ).fetchone()[0],
            0,
        )

    def test_short_and_surplus_width_rows_abort_and_roll_back(self) -> None:
        for suffix, epoch in (
            (b"too,few,fields\n", "event-short-row-epoch"),
            (b"1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16\n", "event-surplus-row-epoch"),
        ):
            with self.subTest(epoch=epoch):
                relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
                self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
                raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, [event_row()]) + suffix
                source = self.make_source(
                    namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
                    relative_path=relative,
                    raw=raw,
                    complete_records=2,
                )
                context = self.context(
                    namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
                    relative_path=relative,
                    epoch_id=epoch,
                    source=source,
                    previous_records=0,
                    previous_size=0,
                    previous_hash=None,
                    expected_start=1,
                    expected_end=2,
                )

                with self.assertRaises(RuntimeError):
                    self.run_in_transaction(
                        lambda db, ctx: write_collector_events_archive_facts(
                            db, ctx, batch_size=1
                        ),
                        context,
                    )
                self.assertEqual(
                    self.db.execute(
                        f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE} WHERE source_epoch_id=?",
                        (epoch,),
                    ).fetchone()[0],
                    0,
                )
                self.assertEqual(
                    self.db.execute(
                        f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE} WHERE source_epoch_id=?",
                        (epoch,),
                    ).fetchone()[0],
                    0,
                )

    def test_wrong_run_identity_aborts_writer_without_inserting_facts(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/events.csv"
        epoch = "event-identity-epoch"
        self.add_epoch(COLLECTOR_EVENTS_SOURCE_NAMESPACE, relative, epoch)
        raw = csv_bytes(
            COLLECTOR_EVENTS_V1_HEADERS,
            [event_row(run_id="other-run")],
        )
        source = self.make_source(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=1,
        )
        context = self.context(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=1,
        )

        with self.assertRaisesRegex(RuntimeError, "source identity failure"):
            self.run_in_transaction(write_collector_events_archive_facts, context)
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_QUALITY_TABLE}").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {EVENT_FACT_TABLE}").fetchone()[0],
            0,
        )

    def test_rejected_complete_poll_row_is_kept_only_in_quality_ledger(self) -> None:
        relative = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-aux-test/tick_poll_metrics.csv"
        epoch = "poll-rejected-epoch"
        self.add_epoch(POLL_METRICS_SOURCE_NAMESPACE, relative, epoch)
        raw = csv_bytes(POLL_METRICS_V1_HEADERS, [poll_row(duration_us="99")])
        source = self.make_source(
            namespace=POLL_METRICS_SOURCE_NAMESPACE,
            relative_path=relative,
            raw=raw,
            complete_records=1,
        )
        context = self.context(
            namespace=POLL_METRICS_SOURCE_NAMESPACE,
            relative_path=relative,
            epoch_id=epoch,
            source=source,
            previous_records=0,
            previous_size=0,
            previous_hash=None,
            expected_start=1,
            expected_end=1,
        )

        result = self.run_in_transaction(write_tick_poll_metrics_archive_facts, context)

        self.assertEqual(result.rejected_count, 1)
        self.assertEqual(result.fact_count, 0)
        self.assertEqual(
            self.db.execute(
                f"SELECT quality_status FROM {POLL_QUALITY_TABLE}"
            ).fetchone()[0],
            "REJECTED",
        )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {POLL_FACT_TABLE}").fetchone()[0],
            0,
        )


if __name__ == "__main__":
    unittest.main()
