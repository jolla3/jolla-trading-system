from __future__ import annotations

import csv
import gzip
import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import duckdb

import tick_archive_writer
from archive_catalogue import header_fingerprint, source_object_id
from clock_samples_storage import (
    CLOCK_FACT_TABLE,
    CLOCK_MANIFEST_BINDING_TABLE,
    CLOCK_QUALITY_TABLE,
    write_clock_samples_archive_facts,
)
from completed_bars_storage import (
    COMPLETED_BAR_FACT_TABLE,
    COMPLETED_BAR_QUALITY_TABLE,
    write_completed_bars_archive_facts,
)
from forming_bar_samples_storage import (
    FORMING_BAR_FACT_TABLE,
    FORMING_BAR_QUALITY_TABLE,
    write_forming_bar_samples_archive_facts,
)
from sessions_storage import (
    SESSION_FACT_TABLE,
    SESSION_QUALITY_TABLE,
    write_sessions_archive_facts,
)
from symbol_specifications_storage import (
    SYMBOL_SPECIFICATION_FACT_TABLE,
    SYMBOL_SPECIFICATION_QUALITY_TABLE,
    write_symbol_specifications_archive_facts,
)
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    COMPLETED_BAR_SOURCE_NAMESPACE,
    FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
    SESSIONS_SOURCE_NAMESPACE,
    SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
    COLLECTOR_EVENTS_SOURCE_NAMESPACE,
    COLLECTOR_EVENTS_V1_HEADERS,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    POLL_METRICS_SOURCE_NAMESPACE,
    POLL_METRICS_V1_HEADERS,
    QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
    TICK_SOURCE_NAMESPACE,
)
from collector_events_storage import (
    EVENT_FACT_TABLE,
    EVENT_QUALITY_TABLE,
    write_collector_events_archive_facts,
)
from manifest_history_storage import (
    MANIFEST_FACT_TABLE,
    MANIFEST_QUALITY_TABLE,
    MANIFEST_SCOPE_TABLE,
    write_manifest_history_archive_facts,
)
from quote_snapshots_storage import (
    QUOTE_FACT_TABLE,
    QUOTE_QUALITY_TABLE,
    write_quote_snapshots_archive_facts,
)
from source_admission import (
    AdmissionAction,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
    SourcePathKey,
    VerifiedTickSource,
    apply_snapshot,
)
from source_family_dispatch import (
    UnsupportedSourceFamilyError,
    initialize_source_family_storage,
    resolve_source_fact_writer,
    write_source_family_facts,
)
from tick_poll_metrics_storage import (
    POLL_FACT_TABLE,
    POLL_QUALITY_TABLE,
    write_tick_poll_metrics_archive_facts,
)

RUN_ID = "LIVE|HFMarketsKE-Live2|source-family-dispatch-test"
SOURCE_RUN_ID = "source-family-dispatch-test"
STAMP = "2026.11.19 10:00:00"


def poll_row(**overrides: object) -> dict[str, str]:
    values = {
        "run_id": SOURCE_RUN_ID,
        "poll_sequence": "1",
        "symbol": "XAUUSD",
        "batch_sequence": "0",
        "requested_from_msc": "1795082400000",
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


class SourceFamilyDispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-family-dispatch-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.db = duckdb.connect(str(self.root / "dispatch-test.duckdb"))
        initialize_source_family_storage(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def relative_path(self, filename: str) -> str:
        return (
            "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/"
            f"{SOURCE_RUN_ID}/{filename}"
        )

    def make_source(
        self,
        *,
        relative_path: str,
        headers: tuple[str, ...],
        raw: bytes,
        complete_records: int,
    ) -> VerifiedTickSource:
        digest = hashlib.sha256(raw).hexdigest()
        object_id = source_object_id(RUN_ID, relative_path, digest)
        archive_relative = f"objects/{object_id}.csv.gz"
        archive_path = self.archive_root / archive_relative
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        archive_path.write_bytes(gzip.compress(raw, mtime=0))
        return VerifiedTickSource(
            archive_root=str(self.archive_root.resolve()),
            archive_relative_path=archive_relative,
            source_object_id=object_id,
            sha256=digest,
            original_size=len(raw),
            complete_record_count=complete_records,
            observed_record_count=complete_records,
            header_fingerprint=header_fingerprint(headers),
            ends_with_line_terminator=raw.endswith((b"\n", b"\r")),
        )

    def snapshot_for(
        self,
        source: VerifiedTickSource,
        *,
        observation_id: int,
        observation_count: int,
        relationship: str,
        previous_sha256: str | None,
    ) -> PathSnapshot:
        revision = ObservedRevision(
            observation_id=observation_id,
            relationship=relationship,
            source_object_id=source.source_object_id,
            sha256=source.sha256,
            original_size=source.original_size,
            record_count=source.complete_record_count,
            header_fingerprint=source.header_fingerprint,
            previous_sha256=previous_sha256,
            archive_verified=True,
        )
        head = ObservedHead(
            observation_id=observation_id,
            observation_count=observation_count,
            source_object_id=source.source_object_id,
            sha256=source.sha256,
            original_size=source.original_size,
            record_count=source.complete_record_count,
            header_fingerprint=source.header_fingerprint,
            archive_verified=True,
        )
        return PathSnapshot(
            account_mode="LIVE",
            server="HFMarketsKE-Live2",
            symbol="XAUUSD",
            observations=(revision,),
            head=head,
        )

    def admit(
        self,
        *,
        namespace: str,
        relative_path: str,
        source: VerifiedTickSource,
        snapshot: PathSnapshot,
        decision_id: str,
        exact_prefix_matches_checkpoint: bool | None,
        source_epoch_id: str | None = None,
    ):
        key = SourcePathKey(namespace, RUN_ID, relative_path)
        return apply_snapshot(
            self.db,
            key,
            snapshot,
            exact_prefix_matches_checkpoint=exact_prefix_matches_checkpoint,
            accepted_prefix_sha256=source.sha256,
            decision_id=decision_id,
            source_epoch_id=source_epoch_id,
            verified_source=source,
            write_facts=write_source_family_facts,
        )

    def assert_baseline_and_append(
        self,
        *,
        namespace: str,
        filename: str,
        headers: tuple[str, ...],
        first_row: dict[str, str],
        second_row: dict[str, str],
        fact_table: str,
        quality_table: str,
        fact_query: str,
        expected_facts: list[tuple[object, ...]],
        expected_quality: list[tuple[object, ...]],
    ) -> None:
        relative = self.relative_path(filename)
        first_raw = csv_bytes(headers, [first_row])
        first_source = self.make_source(
            relative_path=relative,
            headers=headers,
            raw=first_raw,
            complete_records=1,
        )
        first_snapshot = self.snapshot_for(
            first_source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        baseline = self.admit(
            namespace=namespace,
            relative_path=relative,
            source=first_source,
            snapshot=first_snapshot,
            decision_id=f"baseline-{filename}",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id=f"epoch-{filename}",
        )
        self.assertEqual(baseline.action, AdmissionAction.BASELINE)

        appended_raw = first_raw + csv_row_bytes(headers, second_row)
        appended_source = self.make_source(
            relative_path=relative,
            headers=headers,
            raw=appended_raw,
            complete_records=2,
        )
        appended_snapshot = self.snapshot_for(
            appended_source,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=first_source.sha256,
        )
        appended = self.admit(
            namespace=namespace,
            relative_path=relative,
            source=appended_source,
            snapshot=appended_snapshot,
            decision_id=f"append-{filename}",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(appended.action, AdmissionAction.APPEND)
        self.assertEqual(appended.source_epoch_id, baseline.source_epoch_id)

        self.assertEqual(
            self.db.execute(f"SELECT {fact_query} FROM {fact_table} ORDER BY 1").fetchall(),
            expected_facts,
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, quality_status FROM {quality_table} ORDER BY 1"
            ).fetchall(),
            expected_quality,
        )
        checkpoint = self.db.execute(
            """
            SELECT record_count, accepted_observation_id, accepted_observation_count
            FROM source_path_checkpoints
            WHERE source_epoch_id=?
            """,
            (baseline.source_epoch_id,),
        ).fetchone()
        self.assertEqual(checkpoint, (2, 2, 2))
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM source_admission_events WHERE source_epoch_id=?",
                (baseline.source_epoch_id,),
            ).fetchone()[0],
            2,
        )

    def test_resolver_maps_only_the_ten_exact_registered_writers(self) -> None:
        self.assertIs(
            resolve_source_fact_writer(TICK_SOURCE_NAMESPACE),
            tick_archive_writer.write_tick_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(POLL_METRICS_SOURCE_NAMESPACE),
            write_tick_poll_metrics_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(COLLECTOR_EVENTS_SOURCE_NAMESPACE),
            write_collector_events_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(QUOTE_SNAPSHOT_SOURCE_NAMESPACE),
            write_quote_snapshots_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(MANIFEST_HISTORY_SOURCE_NAMESPACE),
            write_manifest_history_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(CLOCK_SAMPLE_SOURCE_NAMESPACE),
            write_clock_samples_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(COMPLETED_BAR_SOURCE_NAMESPACE),
            write_completed_bars_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(FORMING_BAR_SAMPLE_SOURCE_NAMESPACE),
            write_forming_bar_samples_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(SESSIONS_SOURCE_NAMESPACE),
            write_sessions_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(SYMBOL_SPECIFICATION_SOURCE_NAMESPACE),
            write_symbol_specifications_archive_facts,
        )

    def test_unknown_namespace_fails_closed_without_tick_fallback(self) -> None:
        with self.assertRaises(UnsupportedSourceFamilyError):
            resolve_source_fact_writer("hfm-mt5-unregistered-v1")
        with self.assertRaises(UnsupportedSourceFamilyError):
            resolve_source_fact_writer("")

    def test_schema_initializer_is_ordered_and_idempotent(self) -> None:
        initialize_source_family_storage(self.db)
        tables = {
            row[0]
            for row in self.db.execute("SHOW TABLES").fetchall()
        }
        self.assertTrue(
            {
                "source_path_epochs",
                "tick_occurrence_quality",
                "tick_facts",
                POLL_QUALITY_TABLE,
                POLL_FACT_TABLE,
                EVENT_QUALITY_TABLE,
                EVENT_FACT_TABLE,
                QUOTE_QUALITY_TABLE,
                QUOTE_FACT_TABLE,
                MANIFEST_QUALITY_TABLE,
                MANIFEST_FACT_TABLE,
                MANIFEST_SCOPE_TABLE,
                CLOCK_QUALITY_TABLE,
                CLOCK_FACT_TABLE,
                CLOCK_MANIFEST_BINDING_TABLE,
                COMPLETED_BAR_QUALITY_TABLE,
                COMPLETED_BAR_FACT_TABLE,
                FORMING_BAR_QUALITY_TABLE,
                FORMING_BAR_FACT_TABLE,
                SESSION_QUALITY_TABLE,
                SESSION_FACT_TABLE,
                SYMBOL_SPECIFICATION_QUALITY_TABLE,
                SYMBOL_SPECIFICATION_FACT_TABLE,
            }.issubset(tables)
        )

    def test_poll_metrics_baseline_and_append_use_the_admission_transaction(self) -> None:
        second = poll_row(
            poll_sequence="2",
            started_monotonic_us="120",
            finished_monotonic_us="128",
            duration_us="8",
            returned_count="-1",
            copy_error="4401",
            api_status="ERROR",
            outcome="API_ERROR",
        )
        self.assert_baseline_and_append(
            namespace=POLL_METRICS_SOURCE_NAMESPACE,
            filename="tick_poll_metrics.csv",
            headers=POLL_METRICS_V1_HEADERS,
            first_row=poll_row(),
            second_row=second,
            fact_table=POLL_FACT_TABLE,
            quality_table=POLL_QUALITY_TABLE,
            fact_query="data_record_ordinal, poll_sequence, outcome",
            expected_facts=[
                (1, 1, "NO_NEW_TICKS"),
                (2, 2, "API_ERROR"),
            ],
            expected_quality=[
                (1, "ACCEPTED"),
                (2, "DEGRADED"),
            ],
        )

    def test_collector_events_baseline_and_append_use_the_admission_transaction(self) -> None:
        second = event_row(code="TIMER_LAG", detail="timer delayed")
        self.assert_baseline_and_append(
            namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
            filename="events.csv",
            headers=COLLECTOR_EVENTS_V1_HEADERS,
            first_row=event_row(),
            second_row=second,
            fact_table=EVENT_FACT_TABLE,
            quality_table=EVENT_QUALITY_TABLE,
            fact_query="data_record_ordinal, code, symbol, detail",
            expected_facts=[
                (1, "COLLECTOR_STARTED", "", ""),
                (2, "TIMER_LAG", "", "timer delayed"),
            ],
            expected_quality=[
                (1, "ACCEPTED"),
                (2, "ACCEPTED"),
            ],
        )

    def test_gzip_crc_failure_rolls_back_dispatch_and_admission_baseline(self) -> None:
        relative = self.relative_path("events.csv")
        rows = [
            event_row(
                poll_sequence=str(index),
                detail=f"synthetic event {index}",
            )
            for index in range(1, 4098)
        ]
        raw = csv_bytes(COLLECTOR_EVENTS_V1_HEADERS, rows)
        source = self.make_source(
            relative_path=relative,
            headers=COLLECTOR_EVENTS_V1_HEADERS,
            raw=raw,
            complete_records=len(rows),
        )
        archive_path = self.archive_root / source.archive_relative_path
        compressed = bytearray(archive_path.read_bytes())
        compressed[-8] ^= 0x01
        archive_path.write_bytes(compressed)
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        with self.assertRaisesRegex(RuntimeError, "gzip integrity/CRC failure"):
            self.admit(
                namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
                relative_path=relative,
                source=source,
                snapshot=snapshot,
                decision_id="crc-failure-baseline",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="crc-failure-epoch",
            )

        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            EVENT_QUALITY_TABLE,
            EVENT_FACT_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )


if __name__ == "__main__":
    unittest.main()
