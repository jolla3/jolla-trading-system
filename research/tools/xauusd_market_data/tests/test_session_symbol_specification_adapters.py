from __future__ import annotations

import csv
import gzip
import hashlib
import io
import re
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import duckdb

import catalogue_snapshot
from archive_catalogue import header_fingerprint, source_object_id
from catalogue_snapshot import CatalogueIntegrityError
from collector_csv_contracts import (
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    SESSIONS_SOURCE_CONTRACT,
    SESSIONS_SOURCE_NAMESPACE,
    SESSIONS_V1_HEADERS,
    SYMBOL_SPECIFICATION_SOURCE_CONTRACT,
    SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
    SYMBOL_SPECIFICATION_V1_HEADERS,
    SourceContractError,
    validate_source_key,
)
from sessions_storage import (
    SESSION_FACT_TABLE,
    SESSION_QUALITY_TABLE,
    convert_session_schedule_row,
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
from symbol_specifications_storage import (
    SYMBOL_SPECIFICATION_FACT_TABLE,
    SYMBOL_SPECIFICATION_QUALITY_TABLE,
    convert_symbol_specification_row,
)

RUN_ID_PREFIX = "LIVE|HFMarketsKE-Live2|"
SESSION_DAYS = (
    "SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY",
    "THURSDAY", "FRIDAY", "SATURDAY",
)


def session_row(**overrides: object) -> dict[str, str]:
    values = {
        "symbol": "XAUUSD",
        "session_type": "TRADE",
        "day": "MONDAY",
        "session_index": "0",
        "from_seconds_after_midnight": "75600",
        "to_seconds_after_midnight": "28800",
        "from_hhmm": "21:00",
        "to_hhmm": "08:00",
    }
    values.update({key: str(value) for key, value in overrides.items()})
    return values


def specification_row(**overrides: object) -> dict[str, str]:
    values = {
        "observed_server_time_calculated": "2026.11.19 10:00:00",
        "last_quote_server_time": "2026.11.19 09:59:58",
        "reason": "RUN_START",
        "symbol": "XAUUSD",
        "description": "Gold / US Dollar",
        "path": "Metals\\\\Spot Metals",
        "base_currency": "XAU",
        "profit_currency": "USD",
        "margin_currency": "USD",
        "digits": "2",
        "point": "0.0100000000",
        "contract_size": "100.0000000000",
        "tick_size": "0.0100000000",
        "tick_value": "1.0000000000",
        "tick_value_profit": "1.0000000000",
        "tick_value_loss": "1.0000000000",
        "volume_min": "0.01000000",
        "volume_max": "100.00000000",
        "volume_step": "0.01000000",
        "volume_limit": "200.00000000",
        "trade_calc_mode": "SYMBOL_CALC_MODE_CFD",
        "trade_mode": "SYMBOL_TRADE_MODE_FULL",
        "execution_mode": "SYMBOL_TRADE_EXECUTION_MARKET",
        "filling_mode_flags": "3",
        "order_mode_flags": "127",
        "stops_level_points": "0",
        "freeze_level_points": "0",
        "swap_mode": "SYMBOL_SWAP_MODE_POINTS",
        "swap_long": "-2.50000000",
        "swap_short": "1.25000000",
        "bid": "4000.10",
        "ask": "4000.12",
        "quote_time_server": "2026.11.19 09:59:58",
        "has_tick": "true",
        "spec_fingerprint": "A" * 64,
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


class SessionSymbolSpecificationAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo_root = Path(__file__).resolve().parents[4]
        cls.collector = (
            cls.repo_root / "research" / "tools" / "mt5" /
            "JollaGoldReadOnlyCollector.mq5"
        ).read_text(encoding="utf-8")

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-session-spec-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.db = duckdb.connect(str(self.root / "sessions-specifications.duckdb"))
        initialize_source_family_storage(self.db)
        self.run = "session-specification-test"
        self.full_run_id = RUN_ID_PREFIX + self.run
        self.run_root = (
            "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/" + self.run + "/"
        )
        self.sessions_path = self.run_root + "sessions.csv"
        self.specifications_path = self.run_root + "symbols.csv"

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
        corrupt_crc: bool = False,
    ) -> VerifiedTickSource:
        digest = hashlib.sha256(raw).hexdigest()
        object_id = source_object_id(self.full_run_id, relative_path, digest)
        archive_relative = f"objects/{object_id}.csv.gz"
        archive_path = self.archive_root / archive_relative
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        compressed = bytearray(gzip.compress(raw, mtime=0))
        if corrupt_crc:
            compressed[-8] ^= 0x01
        archive_path.write_bytes(compressed)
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
        return apply_snapshot(
            self.db,
            SourcePathKey(namespace, self.full_run_id, relative_path),
            snapshot,
            exact_prefix_matches_checkpoint=exact_prefix_matches_checkpoint,
            accepted_prefix_sha256=source.sha256,
            decision_id=decision_id,
            source_epoch_id=source_epoch_id,
            verified_source=source,
            write_facts=write_source_family_facts,
        )

    def assert_baseline_append(
        self,
        *,
        namespace: str,
        relative_path: str,
        headers: tuple[str, ...],
        first_row: dict[str, str],
        appended_row: dict[str, str],
        fact_table: str,
    ) -> None:
        first_raw = csv_bytes(headers, [first_row])
        first_source = self.make_source(
            relative_path=relative_path,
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
            relative_path=relative_path,
            source=first_source,
            snapshot=first_snapshot,
            decision_id=f"baseline-{namespace}",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id=f"epoch-{namespace}",
        )
        self.assertEqual(baseline.action, AdmissionAction.BASELINE)

        appended_raw = first_raw + csv_row_bytes(headers, appended_row)
        appended_source = self.make_source(
            relative_path=relative_path,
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
            relative_path=relative_path,
            source=appended_source,
            snapshot=appended_snapshot,
            decision_id=f"append-{namespace}",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(appended.action, AdmissionAction.APPEND)
        self.assertEqual(appended.source_epoch_id, baseline.source_epoch_id)

        # Re-observe the exact accepted immutable head. The source-family
        # writer must not replay facts or move the checkpoint on a NOOP.
        no_op_snapshot = PathSnapshot(
            account_mode="LIVE",
            server=EXPECTED_SERVER,
            symbol=EXPECTED_SYMBOL,
            observations=(),
            head=ObservedHead(
                observation_id=2,
                observation_count=2,
                source_object_id=appended_source.source_object_id,
                sha256=appended_source.sha256,
                original_size=appended_source.original_size,
                record_count=2,
                header_fingerprint=appended_source.header_fingerprint,
                archive_verified=True,
            ),
        )
        no_op = self.admit(
            namespace=namespace,
            relative_path=relative_path,
            source=appended_source,
            snapshot=no_op_snapshot,
            decision_id=f"noop-{namespace}",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(no_op.action, AdmissionAction.NOOP)

        occurrences = self.db.execute(
            f"SELECT source_epoch_id, data_record_ordinal FROM {fact_table} ORDER BY data_record_ordinal"
        ).fetchall()
        self.assertEqual(
            occurrences,
            [(baseline.source_epoch_id, 1), (baseline.source_epoch_id, 2)],
        )
        checkpoint = self.db.execute(
            """
            SELECT record_count, accepted_observation_id, accepted_observation_count
            FROM source_path_checkpoints WHERE source_epoch_id=?
            """,
            (baseline.source_epoch_id,),
        ).fetchone()
        self.assertEqual(checkpoint, (2, 2, 2))

    def test_exact_headers_match_both_v106_mql5_writer_methods(self) -> None:
        sessions_body = self.collector.split("void WriteSessions(", 1)[1].split(
            "void WriteQuoteSnapshot(", 1
        )[0]
        sessions_header = tuple(re.findall(r'header\[\d+\]="([^"]+)";', sessions_body))
        self.assertEqual(sessions_header, SESSIONS_V1_HEADERS)

        specifications_body = self.collector.split(
            "void WriteSymbolSpecification(", 1
        )[1].split("void WriteSessions(", 1)[0]
        specifications_header = tuple(
            re.findall(r'header\[\d+\]="([^"]+)";', specifications_body)
        )
        self.assertEqual(specifications_header, SYMBOL_SPECIFICATION_V1_HEADERS)
        self.assertEqual(len(SESSIONS_V1_HEADERS), 8)
        self.assertEqual(len(SYMBOL_SPECIFICATION_V1_HEADERS), 35)

    def test_contracts_are_run_root_bound_and_xauusd_scoped(self) -> None:
        for namespace, contract, path in (
            (SESSIONS_SOURCE_NAMESPACE, SESSIONS_SOURCE_CONTRACT, self.sessions_path),
            (
                SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
                SYMBOL_SPECIFICATION_SOURCE_CONTRACT,
                self.specifications_path,
            ),
        ):
            self.assertIsNone(contract.run_id_field)
            self.assertEqual(contract.symbol_field, "symbol")
            self.assertEqual(contract.required_symbol, EXPECTED_SYMBOL)
            source_run, selected = validate_source_key(
                SourcePathKey(namespace, self.full_run_id, path)
            )
            self.assertEqual(source_run, self.run)
            self.assertEqual(selected, contract)

            for bad_path in (
                path.replace(self.run + "/", "another-run/"),
                path.replace("/" + path.split("/")[-1], "/nested/" + path.split("/")[-1]),
            ):
                with self.subTest(namespace=namespace, bad_path=bad_path):
                    with self.assertRaises(SourceContractError):
                        validate_source_key(
                            SourcePathKey(namespace, self.full_run_id, bad_path)
                        )

        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    SESSIONS_SOURCE_NAMESPACE,
                    "DEMO|HFMarketsKE-Live2|" + self.run,
                    self.sessions_path,
                )
            )

    def test_catalogue_key_validator_applies_the_same_direct_run_folder_binding(self) -> None:
        for namespace, path in (
            (SESSIONS_SOURCE_NAMESPACE, self.sessions_path.replace(self.run, "other-run")),
            (
                SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
                self.specifications_path.replace("symbols.csv", "nested/symbols.csv"),
            ),
        ):
            with self.subTest(namespace=namespace):
                with self.assertRaises(CatalogueIntegrityError):
                    catalogue_snapshot._validate_key(
                        SourcePathKey(namespace, self.full_run_id, path)
                    )

    def test_session_converter_preserves_midnight_end_without_inventing_next_day(self) -> None:
        overnight = convert_session_schedule_row(
            session_row(
                from_seconds_after_midnight="75600",
                to_seconds_after_midnight="0",
                from_hhmm="21:00",
                to_hhmm="00:00",
            ),
            data_record_ordinal=1,
            expected_run_id=self.run,
        )
        self.assertEqual(overnight.quality_status, "ACCEPTED")
        self.assertEqual(overnight.fact_values[4:8], (75600, 0, "21:00", "00:00"))

    def test_session_converter_accepts_all_days_both_types_and_index_15(self) -> None:
        for day in SESSION_DAYS:
            for session_type in ("QUOTE", "TRADE"):
                converted = convert_session_schedule_row(
                    session_row(day=day, session_type=session_type, session_index="15"),
                    data_record_ordinal=1,
                    expected_run_id=self.run,
                )
                self.assertEqual(converted.quality_status, "ACCEPTED", (day, session_type))
                self.assertEqual(converted.fact_values[1:4], (session_type, day, 15))

    def test_session_converter_rejects_invalid_domains_and_display_contradictions(self) -> None:
        cases = (
            ({"session_type": "DEAL"}, "UNKNOWN_SESSION_TYPE"),
            ({"day": "MON"}, "UNKNOWN_SESSION_DAY"),
            ({"session_index": "16"}, "SESSION_INDEX_OUT_OF_COLLECTOR_RANGE"),
            ({"from_seconds_after_midnight": "-1"}, "INTEGER_OUT_OF_RANGE:from_seconds_after_midnight"),
            ({"to_hhmm": "09:30"}, "TO_HHMM_DOES_NOT_MATCH_SECONDS"),
            ({"from_hhmm": "9:00"}, "INVALID_FROM_HHMM"),
        )
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                result = convert_session_schedule_row(
                    session_row(**overrides),
                    data_record_ordinal=1,
                    expected_run_id=self.run,
                )
                self.assertEqual(result.quality_status, "REJECTED")
                self.assertIsNone(result.fact_values)
                self.assertIn(expected, result.issue_codes)

    def test_wrong_session_symbol_fails_source_identity_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "symbol"):
            convert_session_schedule_row(
                session_row(symbol="XAUUSD247"),
                data_record_ordinal=1,
                expected_run_id=self.run,
            )

    def test_symbol_specification_converter_keeps_decimal_precision_and_raw_enums(self) -> None:
        row = specification_row(
            point="0.0100000000",
            contract_size="100.0000000000",
            trade_calc_mode="FUTURE_BROKER_CALC_MODE",
            trade_mode="FUTURE_BROKER_TRADE_MODE",
        )
        result = convert_symbol_specification_row(
            row,
            data_record_ordinal=1,
            expected_run_id=self.run,
        )
        self.assertEqual(result.quality_status, "ACCEPTED")
        self.assertEqual(result.fact_values[10], Decimal("0.0100000000"))
        self.assertEqual(result.fact_values[11], Decimal("100.0000000000"))
        self.assertEqual(result.fact_values[20], "FUTURE_BROKER_CALC_MODE")
        self.assertEqual(result.fact_values[21], "FUTURE_BROKER_TRADE_MODE")
        self.assertEqual(result.fact_values[34], "A" * 64)

    def test_has_tick_false_maps_only_explicit_empty_tick_fields_to_null(self) -> None:
        result = convert_symbol_specification_row(
            specification_row(bid="", ask="", quote_time_server="", has_tick="false"),
            data_record_ordinal=1,
            expected_run_id=self.run,
        )
        self.assertEqual(result.quality_status, "DEGRADED")
        self.assertIn("SYMBOL_TICK_UNAVAILABLE", result.issue_codes)
        self.assertEqual(result.fact_values[30:33], (None, None, None))
        self.assertFalse(result.fact_values[33])

        contradiction = convert_symbol_specification_row(
            specification_row(bid="0.00", ask="", quote_time_server="", has_tick="false"),
            data_record_ordinal=1,
            expected_run_id=self.run,
        )
        self.assertEqual(contradiction.quality_status, "REJECTED")
        self.assertIn("HAS_TICK_FALSE_PAYLOAD_NOT_EMPTY", contradiction.issue_codes)

    def test_symbol_tick_payload_is_parsed_when_has_tick_true(self) -> None:
        result = convert_symbol_specification_row(
            specification_row(
                bid="4000.10",
                ask="4000.12",
                quote_time_server="2026.11.19 09:59:57",
            ),
            data_record_ordinal=1,
            expected_run_id=self.run,
        )
        self.assertEqual(result.quality_status, "ACCEPTED")
        self.assertEqual(result.fact_values[30], Decimal("4000.10"))
        self.assertEqual(result.fact_values[31], Decimal("4000.12"))
        self.assertEqual(result.fact_values[32], "2026.11.19 09:59:57")

    def test_symbol_spec_fingerprint_is_opaque_and_not_recomputed_from_visible_row(self) -> None:
        first = convert_symbol_specification_row(
            specification_row(tick_value="1.2500000000", bid="4000.10", ask="4000.12"),
            data_record_ordinal=1,
            expected_run_id=self.run,
        )
        second = convert_symbol_specification_row(
            specification_row(
                reason="SPECIFICATION_CHANGED",
                tick_value="1.5000000000",
                bid="4000.20",
                ask="4000.22",
                quote_time_server="2026.11.19 10:00:01",
            ),
            data_record_ordinal=2,
            expected_run_id=self.run,
        )
        self.assertEqual(first.quality_status, "ACCEPTED")
        self.assertEqual(second.quality_status, "ACCEPTED")
        self.assertEqual(first.fact_values[34], second.fact_values[34])
        self.assertNotEqual(first.fact_values[13], second.fact_values[13])
        self.assertNotEqual(first.fact_values[30], second.fact_values[30])

    def test_zero_tick_value_is_degraded_but_preserved_not_dropped(self) -> None:
        result = convert_symbol_specification_row(
            specification_row(
                tick_value="0.0000000000",
                tick_value_profit="0.0000000000",
                tick_value_loss="0.0000000000",
            ),
            data_record_ordinal=1,
            expected_run_id=self.run,
        )
        self.assertEqual(result.quality_status, "DEGRADED")
        self.assertIn("ZERO_TICK_VALUE", result.issue_codes)
        self.assertEqual(result.fact_values[13:16], (
            Decimal("0.0000000000"),
            Decimal("0.0000000000"),
            Decimal("0.0000000000"),
        ))

    def test_symbol_spec_invalid_reason_fingerprint_numeric_and_boolean_are_rejected(self) -> None:
        cases = (
            ({"reason": "TIMER"}, "UNKNOWN_SPECIFICATION_REASON"),
            ({"spec_fingerprint": "a" * 64}, "INVALID_SPEC_FINGERPRINT"),
            ({"spec_fingerprint": "ABC"}, "INVALID_SPEC_FINGERPRINT"),
            ({"point": "NaN"}, "INVALID_DECIMAL:point"),
            ({"volume_step": "-0.01000000"}, "NON_POSITIVE_VOLUME_STEP"),
            ({"tick_size": "0"}, "NON_POSITIVE_TICK_SIZE"),
            ({"has_tick": "yes"}, "INVALID_BOOLEAN:has_tick"),
            ({"bid": "4000.123"}, "DECIMAL_SCALE_EXCEEDED:bid"),
        )
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                result = convert_symbol_specification_row(
                    specification_row(**overrides),
                    data_record_ordinal=1,
                    expected_run_id=self.run,
                )
                self.assertEqual(result.quality_status, "REJECTED")
                self.assertIsNone(result.fact_values)
                self.assertIn(expected, result.issue_codes)

    def test_wrong_symbol_specification_identity_fails_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "symbol"):
            convert_symbol_specification_row(
                specification_row(symbol="XAUUSD247"),
                data_record_ordinal=1,
                expected_run_id=self.run,
            )

    def test_both_families_baseline_and_append_preserve_duplicate_occurrences(self) -> None:
        repeated_session = session_row()
        self.assert_baseline_append(
            namespace=SESSIONS_SOURCE_NAMESPACE,
            relative_path=self.sessions_path,
            headers=SESSIONS_V1_HEADERS,
            first_row=repeated_session,
            appended_row=repeated_session,
            fact_table=SESSION_FACT_TABLE,
        )
        repeated_spec = specification_row()
        self.assert_baseline_append(
            namespace=SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
            relative_path=self.specifications_path,
            headers=SYMBOL_SPECIFICATION_V1_HEADERS,
            first_row=repeated_spec,
            appended_row=repeated_spec,
            fact_table=SYMBOL_SPECIFICATION_FACT_TABLE,
        )

    def test_header_only_session_file_is_valid_zero_row_source_not_closed_fact(self) -> None:
        raw = csv_bytes(SESSIONS_V1_HEADERS, [])
        source = self.make_source(
            relative_path=self.sessions_path,
            headers=SESSIONS_V1_HEADERS,
            raw=raw,
            complete_records=0,
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        result = self.admit(
            namespace=SESSIONS_SOURCE_NAMESPACE,
            relative_path=self.sessions_path,
            source=source,
            snapshot=snapshot,
            decision_id="empty-session-schedule",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="empty-session-epoch",
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(result.fact_count, 0)
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {SESSION_FACT_TABLE}").fetchone()[0],
            0,
        )

    def test_sessions_crc_failure_after_appender_flush_rolls_back_admission(self) -> None:
        rows = [session_row(session_index=str(index % 16)) for index in range(4096)]
        raw = csv_bytes(SESSIONS_V1_HEADERS, rows)
        source = self.make_source(
            relative_path=self.sessions_path,
            headers=SESSIONS_V1_HEADERS,
            raw=raw,
            complete_records=len(rows),
            corrupt_crc=True,
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        with self.assertRaisesRegex(RuntimeError, "gzip integrity/CRC failure"):
            self.admit(
                namespace=SESSIONS_SOURCE_NAMESPACE,
                relative_path=self.sessions_path,
                source=source,
                snapshot=snapshot,
                decision_id="sessions-crc-failure",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="sessions-crc-epoch",
            )
        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            SESSION_QUALITY_TABLE,
            SESSION_FACT_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )

    def test_specification_crc_failure_after_appender_flush_rolls_back_admission(self) -> None:
        rows = [specification_row(reason="RUN_START" if index == 0 else "SPECIFICATION_CHANGED")
                for index in range(4096)]
        raw = csv_bytes(SYMBOL_SPECIFICATION_V1_HEADERS, rows)
        source = self.make_source(
            relative_path=self.specifications_path,
            headers=SYMBOL_SPECIFICATION_V1_HEADERS,
            raw=raw,
            complete_records=len(rows),
            corrupt_crc=True,
        )
        snapshot = self.snapshot_for(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        with self.assertRaisesRegex(RuntimeError, "gzip integrity/CRC failure"):
            self.admit(
                namespace=SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
                relative_path=self.specifications_path,
                source=source,
                snapshot=snapshot,
                decision_id="specifications-crc-failure",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="specifications-crc-epoch",
            )
        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            SYMBOL_SPECIFICATION_QUALITY_TABLE,
            SYMBOL_SPECIFICATION_FACT_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )


if __name__ == "__main__":
    unittest.main()
