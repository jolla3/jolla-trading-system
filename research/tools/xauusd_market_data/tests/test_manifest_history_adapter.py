from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import duckdb

from archive_catalogue import header_fingerprint, source_object_id
from collector_csv_contracts import (
    EXPECTED_MODE,
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    MANIFEST_HISTORY_SOURCE_CONTRACT,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    MANIFEST_HISTORY_V1_HEADERS,
    SourceContractError,
    validate_source_key,
)
from collector_csv_common import CollectorRowStructuralError
from manifest_history_storage import (
    MANIFEST_FACT_TABLE,
    MANIFEST_QUALITY_TABLE,
    MANIFEST_SCOPE_TABLE,
    convert_manifest_history_row,
    has_verified_xauusd_manifest_scope,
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

SOURCE_RUN_ID = "manifest-history-test"
RUN_ID = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{SOURCE_RUN_ID}"
STAMP = "2026.11.19 10:00:00"


def manifest_rows(
    *,
    configured_symbols: str = "XAUUSD",
    run_statuses: tuple[str, ...] = ("STARTING", "RUNNING"),
    collector_version: str = "1.06",
    extra: tuple[tuple[str, str], ...] = (),
) -> list[tuple[str, str]]:
    rows = [
        ("collector_name", "JollaGoldReadOnlyCollector"),
        ("collector_version", collector_version),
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
        ("configured_symbols", configured_symbols),
        ("timer_milliseconds", "250"),
        ("max_ticks_per_poll", "20000"),
        ("bar_retry_seconds", "5"),
        ("initial_tick_lookback_minutes", "30"),
    ]
    rows.extend(("run_status", status) for status in run_statuses)
    if "RUNNING" in run_statuses:
        rows.extend(
            [
                ("start_server_time_calculated", STAMP),
                ("start_last_quote_server_time", STAMP),
                ("start_gmt_time", STAMP),
            ]
        )
        if collector_version == "1.06":
            rows.append(("tick_stream_state_XAUUSD_1", "INITIALIZING"))
    if run_statuses and run_statuses[-1] == "STOPPED":
        rows.extend(
            [
                ("stop_reason", "0"),
                ("stop_server_time_calculated", STAMP),
                ("stop_last_quote_server_time", STAMP),
                ("stop_gmt_time", STAMP),
                ("poll_count", "1"),
                ("deinit_local_time", STAMP),
            ]
        )
        if collector_version == "1.06":
            rows.extend(
                [
                    ("tick_stream_final_status_XAUUSD", "INITIALIZING"),
                    ("tick_stream_final_cursor_stalled_XAUUSD", "false"),
                ]
            )
    rows.extend(extra)
    return rows


def csv_bytes(rows: list[tuple[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(MANIFEST_HISTORY_V1_HEADERS)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def csv_row_bytes(row: tuple[str, str]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(row)
    return buffer.getvalue().encode("utf-8")


class ManifestHistoryAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-manifest-history-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.db = duckdb.connect(str(self.root / "manifest-test.duckdb"))
        initialize_source_family_storage(self.db)
        self.relative_path = "manifest.csv"

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def make_source(
        self,
        raw: bytes,
        *,
        complete_records: int,
        catalogued_collector_version: str = "1.06",
    ) -> VerifiedTickSource:
        digest = hashlib.sha256(raw).hexdigest()
        object_id = source_object_id(RUN_ID, self.relative_path, digest)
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
            header_fingerprint=header_fingerprint(MANIFEST_HISTORY_V1_HEADERS),
            ends_with_line_terminator=raw.endswith((b"\n", b"\r")),
            catalogued_collector_version=catalogued_collector_version,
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
        source: VerifiedTickSource,
        snapshot: PathSnapshot,
        *,
        decision_id: str,
        exact_prefix_matches_checkpoint: bool | None,
        source_epoch_id: str | None = None,
    ):
        key = SourcePathKey(
            MANIFEST_HISTORY_SOURCE_NAMESPACE,
            RUN_ID,
            self.relative_path,
        )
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

    def admit_baseline(
        self,
        rows: list[tuple[str, str]],
        *,
        source_epoch_id: str = "manifest-test-epoch",
        decision_id: str = "manifest-test-baseline",
        catalogued_collector_version: str = "1.06",
    ):
        raw = csv_bytes(rows)
        source = self.make_source(
            raw,
            complete_records=len(rows),
            catalogued_collector_version=catalogued_collector_version,
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        result = self.admit(
            source,
            snapshot,
            decision_id=decision_id,
            exact_prefix_matches_checkpoint=None,
            source_epoch_id=source_epoch_id,
        )
        return result, source, raw

    def scope_row(self, epoch_id: str = "manifest-test-epoch"):
        return self.db.execute(
            f"""
            SELECT scope_status, configured_symbols_raw, configured_symbols_json,
                   run_status, run_status_history_json, issue_codes_json,
                   source_record_count, source_object_id, source_sha256
            FROM {MANIFEST_SCOPE_TABLE}
            WHERE source_epoch_id=?
            """,
            (epoch_id,),
        ).fetchone()

    def test_contract_matches_collector_header_and_has_no_row_identity_columns(self) -> None:
        self.assertEqual(MANIFEST_HISTORY_V1_HEADERS, ("field", "value"))
        self.assertIsNone(MANIFEST_HISTORY_SOURCE_CONTRACT.run_id_field)
        self.assertIsNone(MANIFEST_HISTORY_SOURCE_CONTRACT.symbol_field)
        self.assertIsNone(MANIFEST_HISTORY_SOURCE_CONTRACT.required_symbol)

        root = Path(__file__).resolve().parents[4]
        source = (
            root / "research" / "tools" / "mt5" / "JollaGoldReadOnlyCollector.mq5"
        ).read_text(encoding="utf-8")
        body = source.split("void AppendManifest(", 1)[1].split(
            "void SetTickStreamStatus(", 1
        )[0]
        observed = tuple(re.findall(r'header\[\d+\]="([^"]+)";', body))
        self.assertEqual(observed, MANIFEST_HISTORY_V1_HEADERS)

    def test_source_key_requires_exact_live_server_and_manifest_filename(self) -> None:
        source_run_id, contract = validate_source_key(
            SourcePathKey(MANIFEST_HISTORY_SOURCE_NAMESPACE, RUN_ID, self.relative_path)
        )
        self.assertEqual(source_run_id, SOURCE_RUN_ID)
        self.assertEqual(contract, MANIFEST_HISTORY_SOURCE_CONTRACT)

        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    MANIFEST_HISTORY_SOURCE_NAMESPACE,
                    f"DEMO|{EXPECTED_SERVER}|{SOURCE_RUN_ID}",
                    self.relative_path,
                )
            )
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    MANIFEST_HISTORY_SOURCE_NAMESPACE,
                    f"{EXPECTED_MODE}|OTHER-SERVER|{SOURCE_RUN_ID}",
                    self.relative_path,
                )
            )
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    MANIFEST_HISTORY_SOURCE_NAMESPACE,
                    RUN_ID,
                    self.relative_path.replace("manifest.csv", "events.csv"),
                )
            )
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    MANIFEST_HISTORY_SOURCE_NAMESPACE,
                    RUN_ID,
                    self.relative_path.replace("manifest.csv", "nested/manifest.csv"),
                )
            )
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    MANIFEST_HISTORY_SOURCE_NAMESPACE,
                    RUN_ID,
                    f"JollaResearch/HFM/LIVE/{EXPECTED_SERVER}/{SOURCE_RUN_ID}/manifest.csv",
                )
            )

    def test_manifest_run_id_is_bound_to_the_verified_source_path(self) -> None:
        converted = convert_manifest_history_row(
            {"field": "run_id", "value": SOURCE_RUN_ID},
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
            expected_collector_version="1.06",
        )
        self.assertEqual(converted.quality_status, "ACCEPTED")
        with self.assertRaises(CollectorRowStructuralError):
            convert_manifest_history_row(
                {"field": "run_id", "value": "other-run"},
                data_record_ordinal=1,
                expected_run_id=SOURCE_RUN_ID,
                expected_collector_version="1.06",
            )
        with self.assertRaises(CollectorRowStructuralError):
            convert_manifest_history_row(
                {"field": "server", "value": "OTHER-SERVER"},
                data_record_ordinal=1,
                expected_run_id=SOURCE_RUN_ID,
                expected_collector_version="1.06",
            )

    def test_v105_manifest_is_verified_without_v106_tick_telemetry(self) -> None:
        rows = manifest_rows(
            collector_version="1.05",
            run_statuses=("STARTING", "RUNNING", "STOPPED"),
        )
        self.assertFalse(any(field.startswith("tick_stream_") for field, _ in rows))
        result, source, _ = self.admit_baseline(
            rows,
            source_epoch_id="manifest-v105-epoch",
            decision_id="manifest-v105-baseline",
            catalogued_collector_version="1.05",
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        scope = self.scope_row("manifest-v105-epoch")
        self.assertEqual(scope[0], "VERIFIED_XAUUSD")
        self.assertEqual(scope[4], '["STARTING","RUNNING","STOPPED"]')
        telemetry_count = self.db.execute(
            f"SELECT COUNT(*) FROM {MANIFEST_FACT_TABLE} "
            "WHERE source_epoch_id=? AND field LIKE 'tick_stream_%'",
            ("manifest-v105-epoch",),
        ).fetchone()[0]
        self.assertEqual(telemetry_count, 0)
        version_row = self.db.execute(
            f"SELECT value FROM {MANIFEST_FACT_TABLE} "
            "WHERE source_epoch_id=? AND field='collector_version'",
            ("manifest-v105-epoch",),
        ).fetchone()
        self.assertEqual(version_row[0], "1.05")

    def test_manifest_collector_version_must_match_catalogued_version(self) -> None:
        with self.assertRaises(CollectorRowStructuralError):
            convert_manifest_history_row(
                {"field": "collector_version", "value": "1.05"},
                data_record_ordinal=1,
                expected_run_id=SOURCE_RUN_ID,
                expected_collector_version="1.06",
            )
        with self.assertRaises(CollectorRowStructuralError):
            convert_manifest_history_row(
                {"field": "collector_version", "value": "1.06"},
                data_record_ordinal=1,
                expected_run_id=SOURCE_RUN_ID,
                expected_collector_version="1.99",
            )

    def test_partial_starting_manifest_is_preserved_but_does_not_authorize_clocks(self) -> None:
        rows = manifest_rows(run_statuses=("STARTING",))
        result, _, _ = self.admit_baseline(rows)
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        scope = self.scope_row()
        self.assertEqual(scope[0], "PENDING")
        self.assertEqual(scope[4], '["STARTING"]')
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

    def test_append_promotes_complete_history_to_verified_scope_without_flattening_status(self) -> None:
        first_rows = manifest_rows(run_statuses=("STARTING",))
        baseline, first_source, first_raw = self.admit_baseline(first_rows)
        self.assertEqual(baseline.action, AdmissionAction.BASELINE)
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

        appended_rows = [
            ("run_status", "RUNNING"),
            ("start_server_time_calculated", STAMP),
            ("start_last_quote_server_time", STAMP),
            ("start_gmt_time", STAMP),
            ("tick_stream_state_XAUUSD_1", "INITIALIZING"),
            ("future_collector_extension", "preserve-me"),
        ]
        raw = first_raw + b"".join(csv_row_bytes(row) for row in appended_rows)
        appended_source = self.make_source(
            raw,
            complete_records=len(first_rows) + len(appended_rows),
        )
        appended_snapshot = self.snapshot_for(
            appended_source,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=first_source.sha256,
        )
        appended = self.admit(
            appended_source,
            appended_snapshot,
            decision_id="manifest-test-append",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(appended.action, AdmissionAction.APPEND)
        self.assertEqual(appended.source_epoch_id, baseline.source_epoch_id)
        self.assertTrue(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

        scope = self.scope_row(baseline.source_epoch_id)
        self.assertEqual(scope[0], "VERIFIED_XAUUSD")
        self.assertEqual(scope[2], '["XAUUSD"]')
        self.assertEqual(scope[4], '["STARTING","RUNNING"]')
        self.assertEqual(scope[6], len(first_rows) + len(appended_rows))
        statuses = self.db.execute(
            f"""
            SELECT data_record_ordinal, value
            FROM {MANIFEST_FACT_TABLE}
            WHERE source_epoch_id=? AND field='run_status'
            ORDER BY data_record_ordinal
            """,
            (baseline.source_epoch_id,),
        ).fetchall()
        self.assertEqual(statuses, [(first_rows.index(("run_status", "STARTING")) + 1, "STARTING"),
                                    (len(first_rows) + 1, "RUNNING")])
        extension_quality = self.db.execute(
            f"""
            SELECT quality_status, issue_codes_json
            FROM {MANIFEST_QUALITY_TABLE}
            WHERE source_epoch_id=? AND data_record_ordinal=?
            """,
            (baseline.source_epoch_id, len(first_rows) + len(appended_rows)),
        ).fetchone()
        self.assertEqual(extension_quality[0], "DEGRADED")
        self.assertEqual(extension_quality[1], '["UNKNOWN_MANIFEST_FIELD"]')

    def test_multi_symbol_configuration_is_out_of_scope(self) -> None:
        result, _, _ = self.admit_baseline(
            manifest_rows(configured_symbols="XAUUSD,EURUSD")
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(self.scope_row()[0], "OUT_OF_SCOPE")
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

    def test_duplicate_configured_symbol_token_is_contradictory(self) -> None:
        self.admit_baseline(
            manifest_rows(configured_symbols="XAUUSD,XAUUSD")
        )
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("CONFIGURED_SYMBOLS_DUPLICATE_TOKEN", scope[5])
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

    def test_empty_configured_symbol_token_is_contradictory(self) -> None:
        self.admit_baseline(
            manifest_rows(configured_symbols="XAUUSD,")
        )
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("CONFIGURED_SYMBOLS_EMPTY_TOKEN", scope[5])

    def test_empty_configured_symbols_value_is_preserved_but_cannot_prove_scope(self) -> None:
        self.admit_baseline(manifest_rows(configured_symbols=""))
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertEqual(scope[1], "")
        quality = self.db.execute(
            f"""
            SELECT quality_status, issue_codes_json
            FROM {MANIFEST_QUALITY_TABLE}
            WHERE source_epoch_id=? AND data_record_ordinal=?
            """,
            ("manifest-test-epoch", 14),
        ).fetchone()
        self.assertEqual(quality, ("DEGRADED", '["EMPTY_MANIFEST_VALUE:configured_symbols"]'))

    def test_malformed_optional_value_is_preserved_as_degraded_raw_evidence(self) -> None:
        rows = manifest_rows()
        terminal_build_index = rows.index(("terminal_build", "5000"))
        rows[terminal_build_index] = ("terminal_build", "not-an-integer")
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "VERIFIED_XAUUSD")
        ordinal = terminal_build_index + 1
        fact = self.db.execute(
            f"""
            SELECT field, value FROM {MANIFEST_FACT_TABLE}
            WHERE source_epoch_id=? AND data_record_ordinal=?
            """,
            ("manifest-test-epoch", ordinal),
        ).fetchone()
        quality = self.db.execute(
            f"""
            SELECT quality_status, issue_codes_json
            FROM {MANIFEST_QUALITY_TABLE}
            WHERE source_epoch_id=? AND data_record_ordinal=?
            """,
            ("manifest-test-epoch", ordinal),
        ).fetchone()
        self.assertEqual(fact, ("terminal_build", "not-an-integer"))
        self.assertEqual(quality, ("DEGRADED", '["INVALID_INTEGER:terminal_build"]'))

    def test_duplicate_critical_singleton_is_not_last_write_wins(self) -> None:
        rows = manifest_rows() + [("configured_symbols", "XAUUSD")]
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("DUPLICATE_MANIFEST_FIELD:configured_symbols", scope[5])

    def test_duplicate_run_id_is_contradictory_even_when_values_match(self) -> None:
        rows = manifest_rows() + [("run_id", SOURCE_RUN_ID)]
        self.admit_baseline(rows)
        self.assertEqual(self.scope_row()[0], "CONTRADICTORY")

    def test_duplicate_optional_singleton_is_also_contradictory(self) -> None:
        rows = manifest_rows() + [("broker_company", "HFM")]
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("DUPLICATE_MANIFEST_FIELD:broker_company", scope[5])

    def test_invalid_run_status_order_is_contradictory(self) -> None:
        self.admit_baseline(
            manifest_rows(run_statuses=("STARTING", "RUNNING", "STARTING"))
        )
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("RUN_STATUS_HISTORY_INVALID", scope[5])

    def test_failed_run_does_not_authorize_clock_samples(self) -> None:
        self.admit_baseline(
            manifest_rows(run_statuses=("STARTING", "FAILED_TIMER"))
        )
        self.assertEqual(self.scope_row()[0], "PENDING")
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

    def test_unknown_extension_key_is_degraded_but_does_not_break_valid_scope(self) -> None:
        self.admit_baseline(
            manifest_rows(extra=(("future_extension_key", "future-value"),))
        )
        scope = self.scope_row()
        self.assertEqual(scope[0], "VERIFIED_XAUUSD")
        ordinal = len(manifest_rows()) + 1
        quality = self.db.execute(
            f"""
            SELECT quality_status, issue_codes_json
            FROM {MANIFEST_QUALITY_TABLE}
            WHERE source_epoch_id=? AND data_record_ordinal=?
            """,
            ("manifest-test-epoch", ordinal),
        ).fetchone()
        self.assertEqual(quality, ("DEGRADED", '["UNKNOWN_MANIFEST_FIELD"]'))
        self.assertTrue(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

    def test_tick_stream_transition_sequence_gap_blocks_scope_projection(self) -> None:
        rows = manifest_rows(extra=(
            ("tick_stream_state_XAUUSD_3", "ACTIVE"),
        ))
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("TICK_STREAM_TRANSITION_SEQUENCE_INVALID", scope[5])

    def test_tick_stream_for_unconfigured_symbol_blocks_xauusd_scope(self) -> None:
        rows = manifest_rows(extra=(
            ("tick_stream_state_EURUSD_1", "INITIALIZING"),
        ))
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("TICK_STREAM_SYMBOL_NOT_CONFIGURED", scope[5])

    def test_final_status_and_cursor_fields_must_be_paired_and_follow_stopped(self) -> None:
        rows = manifest_rows(extra=(
            ("tick_stream_final_status_XAUUSD", "INITIALIZING"),
        ))
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("INCOMPLETE_FINAL_TICK_STREAM_FIELDS", scope[5])

    def test_valid_stopped_manifest_preserves_transition_and_final_status(self) -> None:
        rows = manifest_rows(run_statuses=("STARTING", "RUNNING"))
        rows.extend(
            [
                ("run_status", "STOPPED"),
                ("stop_reason", "0"),
                ("stop_server_time_calculated", STAMP),
                ("stop_last_quote_server_time", STAMP),
                ("stop_gmt_time", STAMP),
                ("poll_count", "1"),
                ("tick_stream_state_XAUUSD_2", "ACTIVE"),
                ("tick_stream_final_status_XAUUSD", "ACTIVE"),
                ("tick_stream_final_cursor_stalled_XAUUSD", "false"),
                ("deinit_local_time", STAMP),
            ]
        )
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "VERIFIED_XAUUSD")
        self.assertEqual(scope[3], "STOPPED")
        self.assertTrue(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

    def test_wrong_final_status_is_contradictory(self) -> None:
        rows = manifest_rows(run_statuses=("STARTING", "RUNNING"))
        rows.extend(
            [
                ("run_status", "STOPPED"),
                ("tick_stream_state_XAUUSD_2", "ACTIVE"),
                ("tick_stream_final_status_XAUUSD", "STALLED_UNVERIFIED"),
                ("tick_stream_final_cursor_stalled_XAUUSD", "false"),
            ]
        )
        self.admit_baseline(rows)
        scope = self.scope_row()
        self.assertEqual(scope[0], "CONTRADICTORY")
        self.assertIn("FINAL_TICK_STREAM_STATUS_MISMATCH", scope[5])

    def test_active_manifest_projection_must_match_the_current_checkpoint(self) -> None:
        result, source, _ = self.admit_baseline(manifest_rows())
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertTrue(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

        self.db.execute(
            """
            UPDATE source_path_checkpoints
            SET source_sha256=?
            WHERE source_epoch_id=?
            """,
            ("0" * 64, result.source_epoch_id),
        )
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

        self.db.execute(
            """
            UPDATE source_path_checkpoints
            SET source_sha256=?
            WHERE source_epoch_id=?
            """,
            (source.sha256, result.source_epoch_id),
        )
        self.assertTrue(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

        self.db.execute(
            """
            UPDATE source_path_control
            SET active_source_epoch_id='superseded-manifest-epoch'
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
            """,
            (
                MANIFEST_HISTORY_SOURCE_NAMESPACE,
                RUN_ID,
                self.relative_path,
            ),
        )
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))
        self.db.execute(
            """
            UPDATE source_path_control
            SET active_source_epoch_id=?
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
            """,
            (
                result.source_epoch_id,
                MANIFEST_HISTORY_SOURCE_NAMESPACE,
                RUN_ID,
                self.relative_path,
            ),
        )
        self.assertTrue(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

        self.db.execute(
            """
            UPDATE source_path_control
            SET state='QUARANTINED', active_quarantine_event_id='test-quarantine'
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
            """,
            (
                MANIFEST_HISTORY_SOURCE_NAMESPACE,
                RUN_ID,
                self.relative_path,
            ),
        )
        self.assertFalse(has_verified_xauusd_manifest_scope(self.db, RUN_ID))

    def test_wrong_run_scope_query_fails_closed(self) -> None:
        self.admit_baseline(manifest_rows())
        self.assertFalse(
            has_verified_xauusd_manifest_scope(
                self.db,
                f"DEMO|{EXPECTED_SERVER}|{SOURCE_RUN_ID}",
            )
        )
        self.assertFalse(
            has_verified_xauusd_manifest_scope(
                self.db,
                f"{EXPECTED_MODE}|OTHER-SERVER|{SOURCE_RUN_ID}",
            )
        )

    def test_gzip_crc_failure_after_appender_batch_rolls_back_everything(self) -> None:
        rows = [
            (f"future_extension_{index}", f"value-{index}")
            for index in range(1, 4098)
        ]
        raw = csv_bytes(rows)
        source = self.make_source(raw, complete_records=len(rows))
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
                source,
                snapshot,
                decision_id="manifest-crc-baseline",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="manifest-crc-epoch",
            )
        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            MANIFEST_QUALITY_TABLE,
            MANIFEST_FACT_TABLE,
            MANIFEST_SCOPE_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )


if __name__ == "__main__":
    unittest.main()
