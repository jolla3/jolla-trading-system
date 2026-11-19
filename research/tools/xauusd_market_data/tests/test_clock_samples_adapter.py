from __future__ import annotations

import csv
import gzip
import hashlib
import io
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import duckdb

import catalogue_snapshot
from archive_catalogue import header_fingerprint, source_object_id
from clock_samples_storage import (
    CLOCK_FACT_TABLE,
    CLOCK_MANIFEST_BINDING_TABLE,
    CLOCK_QUALITY_TABLE,
    ClockManifestEpochChangedError,
    ClockManifestScopeError,
    ClockSampleSequenceError,
    convert_clock_sample_row,
)
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_CONTRACT,
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    CLOCK_SAMPLE_V1_HEADERS,
    EXPECTED_MODE,
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    MANIFEST_HISTORY_V1_HEADERS,
    SourceContractError,
    validate_source_key,
)
from manifest_history_storage import (
    MANIFEST_SCOPE_TABLE,
    get_verified_xauusd_manifest_scope,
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
    initialize_source_family_storage,
    write_source_family_facts,
)

SOURCE_RUN_ID = "clock-sample-adapter-test"
RUN_ID = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{SOURCE_RUN_ID}"
STAMP = "2026.11.19 10:01:10"


def clock_row(**overrides: object) -> dict[str, str]:
    values = {
        "poll_sequence": "5",
        "server_time_calculated": "2026.11.19 10:01:10",
        "last_quote_server_time": "2026.11.19 10:01:09",
        "gmt_time": "2026.11.19 07:01:10",
        "local_time": "2026.11.19 13:01:10",
        "calculated_server_minus_gmt_seconds": "10800",
        "last_quote_lag_ms": "1000",
        "clock_quality": "fresh_quote_crosscheck",
        "terminal_connected": "true",
        "terminal_trade_allowed": "false",
    }
    values.update({key: str(value) for key, value in overrides.items()})
    return values


def manifest_pairs() -> list[tuple[str, str]]:
    return [
        ("collector_name", "JollaGoldReadOnlyCollector"),
        ("collector_version", "1.06"),
        ("run_id", SOURCE_RUN_ID),
        ("account_mode", "LIVE"),
        ("broker_company", "HFM"),
        ("server", EXPECTED_SERVER),
        ("account_currency", "USD"),
        ("account_leverage", "100"),
        ("account_margin_mode", "ACCOUNT_MARGIN_MODE_RETAIL_HEDGING"),
        ("account_trade_allowed", "false"),
        ("account_expert_allowed", "false"),
        ("terminal_trade_allowed", "false"),
        ("terminal_build", "5000"),
        ("configured_symbols", "XAUUSD"),
        ("timer_milliseconds", "250"),
        ("max_ticks_per_poll", "20000"),
        ("bar_retry_seconds", "5"),
        ("initial_tick_lookback_minutes", "30"),
        ("run_status", "STARTING"),
        ("run_status", "RUNNING"),
        ("start_server_time_calculated", STAMP),
        ("start_last_quote_server_time", STAMP),
        ("start_gmt_time", "2026.11.19 07:01:10"),
        ("tick_stream_state_XAUUSD_1", "INITIALIZING"),
    ]


def csv_bytes(headers: tuple[str, ...], rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([row[name] for name in headers])
    return buffer.getvalue().encode("utf-8")


def csv_pairs_bytes(headers: tuple[str, ...], pairs: list[tuple[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(pairs)
    return buffer.getvalue().encode("utf-8")


def csv_row_bytes(headers: tuple[str, ...], row: dict[str, str]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([row[name] for name in headers])
    return buffer.getvalue().encode("utf-8")


def csv_pair_bytes(pair: tuple[str, str]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(pair)
    return buffer.getvalue().encode("utf-8")


class ClockSamplesAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-clock-samples-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.db = duckdb.connect(str(self.root / "clock-test.duckdb"))
        initialize_source_family_storage(self.db)
        base = (
            "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/"
            f"{SOURCE_RUN_ID}/"
        )
        self.manifest_path = base + "manifest.csv"
        self.clock_path = base + "clock_samples.csv"

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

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
            account_mode=EXPECTED_MODE,
            server=EXPECTED_SERVER,
            symbol=EXPECTED_SYMBOL,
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

    def admit_manifest_baseline(self):
        raw = csv_pairs_bytes(MANIFEST_HISTORY_V1_HEADERS, manifest_pairs())
        source = self.make_source(
            relative_path=self.manifest_path,
            headers=MANIFEST_HISTORY_V1_HEADERS,
            raw=raw,
            complete_records=len(manifest_pairs()),
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        result = self.admit(
            namespace=MANIFEST_HISTORY_SOURCE_NAMESPACE,
            relative_path=self.manifest_path,
            source=source,
            snapshot=snapshot,
            decision_id="clock-manifest-baseline",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="clock-manifest-epoch",
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        return result, source, raw

    def append_manifest_pair(
        self,
        *,
        previous_source: VerifiedTickSource,
        previous_raw: bytes,
        pair: tuple[str, str],
        observation_id: int = 2,
    ):
        raw = previous_raw + csv_pair_bytes(pair)
        source = self.make_source(
            relative_path=self.manifest_path,
            headers=MANIFEST_HISTORY_V1_HEADERS,
            raw=raw,
            complete_records=previous_source.complete_record_count + 1,
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=observation_id,
            observation_count=observation_id,
            relationship="APPEND_ONLY",
            previous_sha256=previous_source.sha256,
        )
        result = self.admit(
            namespace=MANIFEST_HISTORY_SOURCE_NAMESPACE,
            relative_path=self.manifest_path,
            source=source,
            snapshot=snapshot,
            decision_id=f"clock-manifest-append-{observation_id}",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(result.action, AdmissionAction.APPEND)
        return source, raw

    def admit_clock_baseline(
        self,
        rows: list[dict[str, str]],
        *,
        source_epoch_id: str = "clock-source-epoch",
        decision_id: str = "clock-source-baseline",
    ):
        raw = csv_bytes(CLOCK_SAMPLE_V1_HEADERS, rows)
        source = self.make_source(
            relative_path=self.clock_path,
            headers=CLOCK_SAMPLE_V1_HEADERS,
            raw=raw,
            complete_records=len(rows),
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        result = self.admit(
            namespace=CLOCK_SAMPLE_SOURCE_NAMESPACE,
            relative_path=self.clock_path,
            source=source,
            snapshot=snapshot,
            decision_id=decision_id,
            exact_prefix_matches_checkpoint=None,
            source_epoch_id=source_epoch_id,
        )
        return result, source, raw

    def append_clock_row(
        self,
        *,
        previous_source: VerifiedTickSource,
        previous_raw: bytes,
        row: dict[str, str],
    ):
        raw = previous_raw + csv_row_bytes(CLOCK_SAMPLE_V1_HEADERS, row)
        source = self.make_source(
            relative_path=self.clock_path,
            headers=CLOCK_SAMPLE_V1_HEADERS,
            raw=raw,
            complete_records=previous_source.complete_record_count + 1,
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=previous_source.sha256,
        )
        result = self.admit(
            namespace=CLOCK_SAMPLE_SOURCE_NAMESPACE,
            relative_path=self.clock_path,
            source=source,
            snapshot=snapshot,
            decision_id="clock-source-append",
            exact_prefix_matches_checkpoint=True,
        )
        return result, source, raw

    def binding_row(self):
        return self.db.execute(
            f"""
            SELECT run_id, manifest_source_epoch_id, manifest_source_relative_path,
                   initial_manifest_source_object_id, initial_manifest_source_sha256,
                   initial_manifest_record_count
            FROM {CLOCK_MANIFEST_BINDING_TABLE}
            WHERE clock_source_epoch_id='clock-source-epoch'
            """
        ).fetchone()

    def test_contract_matches_exact_mql5_header_and_has_no_in_row_identity(self) -> None:
        self.assertEqual(CLOCK_SAMPLE_V1_HEADERS, (
            "poll_sequence",
            "server_time_calculated",
            "last_quote_server_time",
            "gmt_time",
            "local_time",
            "calculated_server_minus_gmt_seconds",
            "last_quote_lag_ms",
            "clock_quality",
            "terminal_connected",
            "terminal_trade_allowed",
        ))
        self.assertIsNone(CLOCK_SAMPLE_SOURCE_CONTRACT.run_id_field)
        self.assertIsNone(CLOCK_SAMPLE_SOURCE_CONTRACT.symbol_field)
        self.assertIsNone(CLOCK_SAMPLE_SOURCE_CONTRACT.required_symbol)

        root = Path(__file__).resolve().parents[4]
        source = (
            root / "research" / "tools" / "mt5" / "JollaGoldReadOnlyCollector.mq5"
        ).read_text(encoding="utf-8")
        body = source.split("void WriteClockSample(", 1)[1].split(
            "string Sha256Text(", 1
        )[0]
        observed = tuple(re.findall(r'header\[\d+\]="([^"]+)";', body))
        self.assertEqual(observed, CLOCK_SAMPLE_V1_HEADERS)

    def test_source_key_requires_exact_live_server_clock_filename_and_run_folder(self) -> None:
        source_run_id, contract = validate_source_key(
            SourcePathKey(CLOCK_SAMPLE_SOURCE_NAMESPACE, RUN_ID, self.clock_path)
        )
        self.assertEqual(source_run_id, SOURCE_RUN_ID)
        self.assertEqual(contract, CLOCK_SAMPLE_SOURCE_CONTRACT)

        for bad_run in (
            f"DEMO|{EXPECTED_SERVER}|{SOURCE_RUN_ID}",
            f"{EXPECTED_MODE}|OTHER-SERVER|{SOURCE_RUN_ID}",
        ):
            with self.assertRaises(SourceContractError):
                validate_source_key(
                    SourcePathKey(CLOCK_SAMPLE_SOURCE_NAMESPACE, bad_run, self.clock_path)
                )

        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    CLOCK_SAMPLE_SOURCE_NAMESPACE,
                    RUN_ID,
                    self.clock_path.replace("clock_samples.csv", "nested/clock_samples.csv"),
                )
            )
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    CLOCK_SAMPLE_SOURCE_NAMESPACE,
                    RUN_ID,
                    self.clock_path.replace(SOURCE_RUN_ID, "different-run"),
                )
            )

    def test_catalogue_verifier_accepts_clock_path_identity_without_row_run_id_or_symbol(self) -> None:
        raw = csv_bytes(CLOCK_SAMPLE_V1_HEADERS, [clock_row()])
        digest = hashlib.sha256(raw).hexdigest()
        archive_path = self.archive_root / "clock-catalogue.csv.gz"
        archive_path.write_bytes(gzip.compress(raw, mtime=0))
        metadata = catalogue_snapshot._ObjectMetadata(
            source_object_id="clock-catalogue-object",
            run_id=RUN_ID,
            relative_path=self.clock_path,
            sha256=digest,
            original_size=len(raw),
            archive_path="objects/clock-catalogue.csv.gz",
            record_count=1,
            header_fingerprint=header_fingerprint(CLOCK_SAMPLE_V1_HEADERS),
            chunk_row_count=1,
            chunk_archive_path="objects/clock-catalogue.csv.gz",
            chunk_validation_status="VALID",
        )
        verified = catalogue_snapshot._parse_tick_csv(
            archive_path,
            metadata,
            SOURCE_RUN_ID,
            allow_incomplete_tail=False,
            ends_with_line_terminator=True,
            contract=CLOCK_SAMPLE_SOURCE_CONTRACT,
        )
        self.assertEqual(verified.record_count, 1)
        self.assertEqual(
            verified.header_fingerprint,
            header_fingerprint(CLOCK_SAMPLE_V1_HEADERS),
        )

    def test_converter_preserves_raw_naive_clocks_and_accepts_negative_last_quote_lag(self) -> None:
        row = clock_row(
            server_time_calculated="2026.11.19 10:01:10",
            last_quote_server_time="2026.11.19 10:01:11",
            last_quote_lag_ms="-1000",
        )
        converted = convert_clock_sample_row(
            row,
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(converted.quality_status, "ACCEPTED")
        self.assertEqual(converted.fact_values[1:5], (
            "2026.11.19 10:01:10",
            "2026.11.19 10:01:11",
            "2026.11.19 07:01:10",
            "2026.11.19 13:01:10",
        ))
        self.assertEqual(converted.fact_values[6], -1000)

    def test_converter_rejects_inconsistent_offset_or_quote_lag(self) -> None:
        bad_offset = convert_clock_sample_row(
            clock_row(calculated_server_minus_gmt_seconds="7200"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        bad_lag = convert_clock_sample_row(
            clock_row(last_quote_lag_ms="2000"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(bad_offset.quality_status, "REJECTED")
        self.assertIn("CALCULATED_SERVER_GMT_OFFSET_MISMATCH", bad_offset.issue_codes)
        self.assertEqual(bad_lag.quality_status, "REJECTED")
        self.assertIn("LAST_QUOTE_LAG_MISMATCH", bad_lag.issue_codes)

    def test_clock_quality_threshold_and_terminal_state_are_observations(self) -> None:
        fresh = convert_clock_sample_row(
            clock_row(last_quote_lag_ms="5000", last_quote_server_time="2026.11.19 10:01:05"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        calculated = convert_clock_sample_row(
            clock_row(
                last_quote_lag_ms="6000",
                last_quote_server_time="2026.11.19 10:01:04",
                clock_quality="calculated_only",
                terminal_trade_allowed="true",
            ),
            data_record_ordinal=2,
            expected_run_id=SOURCE_RUN_ID,
        )
        contradiction = convert_clock_sample_row(
            clock_row(
                last_quote_lag_ms="6000",
                last_quote_server_time="2026.11.19 10:01:04",
                clock_quality="fresh_quote_crosscheck",
                terminal_connected="false",
            ),
            data_record_ordinal=3,
            expected_run_id=SOURCE_RUN_ID,
        )
        unknown = convert_clock_sample_row(
            clock_row(clock_quality="future-clock-label"),
            data_record_ordinal=4,
            expected_run_id=SOURCE_RUN_ID,
        )

        self.assertEqual(fresh.quality_status, "ACCEPTED")
        self.assertEqual(calculated.quality_status, "ACCEPTED")
        self.assertTrue(calculated.fact_values[9])
        self.assertEqual(contradiction.quality_status, "DEGRADED")
        self.assertIn("CLOCK_QUALITY_LABEL_CONTRADICTS_LAG", contradiction.issue_codes)
        self.assertIn("TERMINAL_DISCONNECTED", contradiction.issue_codes)
        self.assertEqual(unknown.quality_status, "DEGRADED")
        self.assertIn("UNKNOWN_CLOCK_QUALITY", unknown.issue_codes)

    def test_clock_baseline_refuses_to_commit_without_verified_manifest(self) -> None:
        with self.assertRaisesRegex(ClockManifestScopeError, "require the current ACTIVE"):
            self.admit_clock_baseline([clock_row()])

        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            CLOCK_QUALITY_TABLE,
            CLOCK_FACT_TABLE,
            CLOCK_MANIFEST_BINDING_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )

    def test_baseline_and_append_bind_to_manifest_epoch_not_frozen_manifest_hash(self) -> None:
        manifest_result, manifest_source, manifest_raw = self.admit_manifest_baseline()
        initial_manifest_epoch = manifest_result.source_epoch_id
        self.assertTrue(get_verified_xauusd_manifest_scope(self.db, RUN_ID))

        clock_result, clock_source, clock_raw = self.admit_clock_baseline([clock_row()])
        self.assertEqual(clock_result.action, AdmissionAction.BASELINE)
        initial_binding = self.binding_row()
        self.assertEqual(initial_binding[0], RUN_ID)
        self.assertEqual(initial_binding[1], initial_manifest_epoch)
        self.assertEqual(initial_binding[4], manifest_source.sha256)
        self.assertEqual(initial_binding[5], manifest_source.complete_record_count)

        # A normal manifest append changes its checkpoint hash/count, but not
        # the source epoch or the XAUUSD proof. The clock epoch remains valid.
        newer_manifest_source, _ = self.append_manifest_pair(
            previous_source=manifest_source,
            previous_raw=manifest_raw,
            pair=("future_manifest_extension", "safe-to-preserve"),
        )
        current_scope = get_verified_xauusd_manifest_scope(self.db, RUN_ID)
        self.assertIsNotNone(current_scope)
        self.assertEqual(current_scope.source_epoch_id, initial_manifest_epoch)
        self.assertNotEqual(current_scope.source_sha256, initial_binding[4])
        self.assertEqual(current_scope.source_sha256, newer_manifest_source.sha256)

        second = clock_row(
            poll_sequence="12",
            server_time_calculated="2026.11.19 10:01:15",
            last_quote_server_time="2026.11.19 10:01:14",
            gmt_time="2026.11.19 07:01:15",
            local_time="2026.11.19 13:01:15",
        )
        appended, _, _ = self.append_clock_row(
            previous_source=clock_source,
            previous_raw=clock_raw,
            row=second,
        )
        self.assertEqual(appended.action, AdmissionAction.APPEND)
        self.assertEqual(appended.source_epoch_id, clock_result.source_epoch_id)
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, poll_sequence FROM {CLOCK_FACT_TABLE} "
                "WHERE source_epoch_id=? ORDER BY data_record_ordinal",
                (clock_result.source_epoch_id,),
            ).fetchall(),
            [(1, 5), (2, 12)],
        )
        self.assertEqual(self.binding_row(), initial_binding)
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {CLOCK_MANIFEST_BINDING_TABLE}"
            ).fetchone()[0],
            1,
        )

    def test_clock_append_refuses_quarantined_manifest_and_rolls_back(self) -> None:
        self.admit_manifest_baseline()
        clock_result, clock_source, clock_raw = self.admit_clock_baseline([clock_row()])

        self.db.execute(
            """
            UPDATE source_path_control
            SET state='QUARANTINED', active_quarantine_event_id='manifest-test-quarantine'
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
            """,
            (MANIFEST_HISTORY_SOURCE_NAMESPACE, RUN_ID, self.manifest_path),
        )

        second = clock_row(
            poll_sequence="12",
            server_time_calculated="2026.11.19 10:01:15",
            last_quote_server_time="2026.11.19 10:01:14",
            gmt_time="2026.11.19 07:01:15",
            local_time="2026.11.19 13:01:15",
        )
        with self.assertRaises(ClockManifestScopeError):
            self.append_clock_row(
                previous_source=clock_source,
                previous_raw=clock_raw,
                row=second,
            )

        checkpoint = self.db.execute(
            """
            SELECT record_count FROM source_path_checkpoints
            WHERE source_epoch_id=?
            """,
            (clock_result.source_epoch_id,),
        ).fetchone()[0]
        self.assertEqual(checkpoint, 1)
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {CLOCK_FACT_TABLE} WHERE source_epoch_id=?",
                (clock_result.source_epoch_id,),
            ).fetchone()[0],
            1,
        )

    def test_existing_clock_epoch_binding_path_mismatch_fails_closed(self) -> None:
        self.admit_manifest_baseline()
        clock_result, clock_source, clock_raw = self.admit_clock_baseline([clock_row()])
        self.db.execute(
            f"""
            UPDATE {CLOCK_MANIFEST_BINDING_TABLE}
            SET manifest_source_relative_path=?
            WHERE clock_source_epoch_id=?
            """,
            (
                "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/other-run/manifest.csv",
                clock_result.source_epoch_id,
            ),
        )
        second = clock_row(
            poll_sequence="12",
            server_time_calculated="2026.11.19 10:01:15",
            last_quote_server_time="2026.11.19 10:01:14",
            gmt_time="2026.11.19 07:01:15",
            local_time="2026.11.19 13:01:15",
        )
        with self.assertRaises(ClockManifestEpochChangedError):
            self.append_clock_row(
                previous_source=clock_source,
                previous_raw=clock_raw,
                row=second,
            )
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {CLOCK_FACT_TABLE} WHERE source_epoch_id=?",
                (clock_result.source_epoch_id,),
            ).fetchone()[0],
            1,
        )

    def test_existing_clock_epoch_missing_binding_cannot_rebind_on_append(self) -> None:
        self.admit_manifest_baseline()
        clock_result, clock_source, clock_raw = self.admit_clock_baseline([clock_row()])
        self.db.execute(
            f"DELETE FROM {CLOCK_MANIFEST_BINDING_TABLE} WHERE clock_source_epoch_id=?",
            (clock_result.source_epoch_id,),
        )

        second = clock_row(
            poll_sequence="12",
            server_time_calculated="2026.11.19 10:01:15",
            last_quote_server_time="2026.11.19 10:01:14",
            gmt_time="2026.11.19 07:01:15",
            local_time="2026.11.19 13:01:15",
        )
        with self.assertRaisesRegex(ClockManifestScopeError, "missing its original manifest binding"):
            self.append_clock_row(
                previous_source=clock_source,
                previous_raw=clock_raw,
                row=second,
            )

        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {CLOCK_FACT_TABLE} WHERE source_epoch_id=?",
                (clock_result.source_epoch_id,),
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {CLOCK_MANIFEST_BINDING_TABLE} WHERE clock_source_epoch_id=?",
                (clock_result.source_epoch_id,),
            ).fetchone()[0],
            0,
        )

    def test_new_manifest_epoch_cannot_extend_existing_clock_epoch(self) -> None:
        manifest_result, _, _ = self.admit_manifest_baseline()
        clock_result, clock_source, clock_raw = self.admit_clock_baseline([clock_row()])
        old_manifest_epoch = manifest_result.source_epoch_id
        new_manifest_epoch = "clock-manifest-reconciled-epoch"

        self.db.execute(
            """
            INSERT INTO source_path_epochs (
                source_epoch_id, source_namespace, run_id, source_relative_path,
                state, opening_decision_id, opened_at
            )
            SELECT ?, source_namespace, run_id, source_relative_path,
                   'ACTIVE', ?, CURRENT_TIMESTAMP
            FROM source_path_epochs
            WHERE source_epoch_id=?
            """,
            (new_manifest_epoch, "clock-manifest-reconciled-opening", old_manifest_epoch),
        )
        self.db.execute(
            """
            INSERT INTO source_path_checkpoints (
                source_epoch_id, source_object_id, source_sha256, original_size,
                record_count, header_fingerprint, prefix_sha256,
                accepted_observation_id, accepted_observation_count, updated_at
            )
            SELECT ?, source_object_id, source_sha256, original_size,
                   record_count, header_fingerprint, prefix_sha256,
                   accepted_observation_id, accepted_observation_count, updated_at
            FROM source_path_checkpoints
            WHERE source_epoch_id=?
            """,
            (new_manifest_epoch, old_manifest_epoch),
        )
        self.db.execute(
            f"""
            INSERT INTO {MANIFEST_SCOPE_TABLE} (
                source_epoch_id, run_id, source_relative_path,
                source_object_id, source_sha256, scope_status,
                collector_name, collector_version, account_mode, server,
                broker_company, configured_symbols_raw, configured_symbols_json,
                run_status, run_status_history_json, issue_codes_json,
                source_record_count
            )
            SELECT ?, run_id, source_relative_path,
                   source_object_id, source_sha256, scope_status,
                   collector_name, collector_version, account_mode, server,
                   broker_company, configured_symbols_raw, configured_symbols_json,
                   run_status, run_status_history_json, issue_codes_json,
                   source_record_count
            FROM {MANIFEST_SCOPE_TABLE}
            WHERE source_epoch_id=?
            """,
            (new_manifest_epoch, old_manifest_epoch),
        )
        self.db.execute(
            """
            UPDATE source_path_epochs
            SET state='CLOSED', closing_decision_id='clock-manifest-reconciled-closing',
                closed_at=CURRENT_TIMESTAMP
            WHERE source_epoch_id=?
            """,
            (old_manifest_epoch,),
        )
        self.db.execute(
            """
            UPDATE source_path_control
            SET active_source_epoch_id=?, state='ACTIVE',
                active_quarantine_event_id=NULL
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
            """,
            (
                new_manifest_epoch,
                MANIFEST_HISTORY_SOURCE_NAMESPACE,
                RUN_ID,
                self.manifest_path,
            ),
        )
        current_scope = get_verified_xauusd_manifest_scope(self.db, RUN_ID)
        self.assertIsNotNone(current_scope)
        self.assertEqual(current_scope.source_epoch_id, new_manifest_epoch)

        second = clock_row(
            poll_sequence="12",
            server_time_calculated="2026.11.19 10:01:15",
            last_quote_server_time="2026.11.19 10:01:14",
            gmt_time="2026.11.19 07:01:15",
            local_time="2026.11.19 13:01:15",
        )
        with self.assertRaises(ClockManifestEpochChangedError):
            self.append_clock_row(
                previous_source=clock_source,
                previous_raw=clock_raw,
                row=second,
            )

        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {CLOCK_FACT_TABLE} WHERE source_epoch_id=?",
                (clock_result.source_epoch_id,),
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT manifest_source_epoch_id FROM {CLOCK_MANIFEST_BINDING_TABLE} "
                "WHERE clock_source_epoch_id=?",
                (clock_result.source_epoch_id,),
            ).fetchone()[0],
            old_manifest_epoch,
        )

    def test_non_increasing_poll_sequence_rolls_back_facts_binding_and_checkpoint(self) -> None:
        self.admit_manifest_baseline()
        with self.assertRaises(ClockSampleSequenceError):
            self.admit_clock_baseline(
                [
                    clock_row(poll_sequence="10"),
                    clock_row(poll_sequence="10"),
                ]
            )

        # The pre-existing manifest baseline must remain. The failed clock
        # baseline must not leave any additional admission or clock state.
        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                1,
                table,
            )
        for table in (
            CLOCK_QUALITY_TABLE,
            CLOCK_FACT_TABLE,
            CLOCK_MANIFEST_BINDING_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )

    def test_degraded_clock_occurrence_is_preserved_in_quality_and_fact_tables(self) -> None:
        self.admit_manifest_baseline()
        degraded = clock_row(
            clock_quality="future_quality",
            terminal_connected="false",
            terminal_trade_allowed="true",
        )
        result, _, _ = self.admit_clock_baseline([degraded])
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        quality = self.db.execute(
            f"SELECT quality_status, issue_codes_json FROM {CLOCK_QUALITY_TABLE}"
        ).fetchone()
        self.assertEqual(
            quality,
            ("DEGRADED", '["TERMINAL_DISCONNECTED","UNKNOWN_CLOCK_QUALITY"]'),
        )
        facts = self.db.execute(
            f"SELECT clock_quality, terminal_connected, terminal_trade_allowed "
            f"FROM {CLOCK_FACT_TABLE}"
        ).fetchone()
        self.assertEqual(facts, ("future_quality", False, True))

    def test_gzip_crc_failure_after_appender_batch_rolls_back_clock_binding(self) -> None:
        self.admit_manifest_baseline()
        rows = [
            clock_row(
                poll_sequence=str(index),
                server_time_calculated="2026.11.19 10:01:10",
                last_quote_server_time="2026.11.19 10:01:09",
            )
            for index in range(1, 4098)
        ]
        raw = csv_bytes(CLOCK_SAMPLE_V1_HEADERS, rows)
        source = self.make_source(
            relative_path=self.clock_path,
            headers=CLOCK_SAMPLE_V1_HEADERS,
            raw=raw,
            complete_records=len(rows),
        )
        archive_path = self.archive_root / source.archive_relative_path
        corrupted = bytearray(archive_path.read_bytes())
        corrupted[-8] ^= 0x01
        archive_path.write_bytes(corrupted)
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        with self.assertRaisesRegex(RuntimeError, "gzip integrity/CRC failure"):
            self.admit(
                namespace=CLOCK_SAMPLE_SOURCE_NAMESPACE,
                relative_path=self.clock_path,
                source=source,
                snapshot=snapshot,
                decision_id="clock-crc-baseline",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="clock-crc-epoch",
            )

        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            CLOCK_QUALITY_TABLE,
            CLOCK_FACT_TABLE,
            CLOCK_MANIFEST_BINDING_TABLE,
        ):
            expected = 1 if table in {
                "source_path_epochs",
                "source_path_checkpoints",
                "source_path_control",
                "source_admission_events",
            } else 0
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                expected,
                table,
            )


if __name__ == "__main__":
    unittest.main()
