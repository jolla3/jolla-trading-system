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
    COMPLETED_BAR_SOURCE_CONTRACT,
    COMPLETED_BAR_SOURCE_NAMESPACE,
    COMPLETED_BAR_V1_HEADERS,
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    FORMING_BAR_SAMPLE_SOURCE_CONTRACT,
    FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
    FORMING_BAR_SAMPLE_V1_HEADERS,
    SUPPORTED_BAR_TIMEFRAMES,
    SourceContractError,
    validate_source_key,
)
from completed_bars_storage import (
    COMPLETED_BAR_FACT_TABLE,
    COMPLETED_BAR_QUALITY_TABLE,
    CompletedBarOrderError,
    convert_completed_bar_row,
    write_completed_bars_archive_facts,
)
from forming_bar_samples_storage import (
    FORMING_BAR_FACT_TABLE,
    FORMING_BAR_QUALITY_TABLE,
    convert_forming_bar_sample_row,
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
    resolve_source_fact_writer,
    write_source_family_facts,
)

RUN_ID_PREFIX = "LIVE|HFMarketsKE-Live2|"
COMPLETED_STAMP = "2026.11.19 10:00:00"
FORMING_STAMP = "2026.11.19 10:00:05"


def completed_row(**overrides: object) -> dict[str, str]:
    values = {
        "symbol": "XAUUSD",
        "timeframe": "PERIOD_M1",
        "bar_open_server_time": COMPLETED_STAMP,
        "open": "4000.100",
        "high": "4000.300",
        "low": "4000.000",
        "close": "4000.200",
        "tick_volume": "12",
        "real_volume": "0",
        "spread_points": "20",
        "is_completed": "true",
        "is_historical_seed": "true",
    }
    values.update({key: str(value) for key, value in overrides.items()})
    return values


def forming_row(**overrides: object) -> dict[str, str]:
    values = {
        "symbol": "XAUUSD",
        "timeframe": "PERIOD_M1",
        "bar_open_server_time": COMPLETED_STAMP,
        "sampled_server_time_calculated": FORMING_STAMP,
        "last_quote_server_time": FORMING_STAMP,
        "open": "4000.100",
        "high": "4000.300",
        "low": "4000.000",
        "close": "4000.200",
        "tick_volume": "12",
        "real_volume": "0",
        "spread_points": "20",
        "status": "forming_sample",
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


class BarSourceAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo_root = Path(__file__).resolve().parents[4]
        cls.collector_path = (
            cls.repo_root / "research" / "tools" / "mt5" / "JollaGoldReadOnlyCollector.mq5"
        )
        cls.collector = cls.collector_path.read_text(encoding="utf-8")

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-bar-adapters-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.db = duckdb.connect(str(self.root / "bars-test.duckdb"))
        initialize_source_family_storage(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def completed_path(self, run: str, timeframe: str = "PERIOD_M1", date: str = "20261119") -> str:
        return f"bars_XAUUSD_{timeframe}_{date}.csv"

    def forming_path(self, run: str) -> str:
        return "forming_bars.csv"

    def make_source(
        self,
        *,
        run: str,
        relative_path: str,
        headers: tuple[str, ...],
        raw: bytes,
        complete_records: int,
    ) -> VerifiedTickSource:
        full_run_id = RUN_ID_PREFIX + run
        digest = hashlib.sha256(raw).hexdigest()
        object_id = source_object_id(full_run_id, relative_path, digest)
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
        run: str,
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
        run: str,
        relative_path: str,
        source: VerifiedTickSource,
        snapshot: PathSnapshot,
        decision_id: str,
        exact_prefix_matches_checkpoint: bool | None,
        source_epoch_id: str | None = None,
        fact_writer=None,
    ):
        key = SourcePathKey(namespace, RUN_ID_PREFIX + run, relative_path)
        return apply_snapshot(
            self.db,
            key,
            snapshot,
            exact_prefix_matches_checkpoint=exact_prefix_matches_checkpoint,
            accepted_prefix_sha256=source.sha256,
            decision_id=decision_id,
            source_epoch_id=source_epoch_id,
            verified_source=source,
            write_facts=fact_writer or write_source_family_facts,
        )

    def test_exact_v106_headers_match_mql5_writer_methods(self) -> None:
        completed_body = self.collector.split("bool WriteCompletedBars(", 1)[1].split(
            "void WriteFormingBarSnapshots(", 1
        )[0]
        forming_body = self.collector.split("void WriteFormingBarSnapshots(", 1)[1].split(
            "void CollectBars(", 1
        )[0]
        completed_headers = tuple(
            re.findall(r'header\[\d+\]="([^"]+)";', completed_body)
        )
        forming_headers = tuple(
            re.findall(r'header\[\d+\]="([^"]+)";', forming_body)
        )
        self.assertEqual(completed_headers, COMPLETED_BAR_V1_HEADERS)
        self.assertEqual(forming_headers, FORMING_BAR_SAMPLE_V1_HEADERS)
        self.assertEqual(len(completed_headers), 12)
        self.assertEqual(len(forming_headers), 13)

    def test_contracts_are_xauusd_only_and_restrict_exact_filenames(self) -> None:
        self.assertEqual(COMPLETED_BAR_SOURCE_CONTRACT.required_symbol, "XAUUSD")
        self.assertEqual(FORMING_BAR_SAMPLE_SOURCE_CONTRACT.required_symbol, "XAUUSD")
        self.assertEqual(len(SUPPORTED_BAR_TIMEFRAMES), 5)

        for timeframe in SUPPORTED_BAR_TIMEFRAMES:
            key = SourcePathKey(
                COMPLETED_BAR_SOURCE_NAMESPACE,
                RUN_ID_PREFIX + "contract-run",
                self.completed_path("contract-run", timeframe),
            )
            run, contract = validate_source_key(key)
            self.assertEqual(run, "contract-run")
            self.assertIs(contract, COMPLETED_BAR_SOURCE_CONTRACT)

        forming_key = SourcePathKey(
            FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
            RUN_ID_PREFIX + "contract-run",
            self.forming_path("contract-run"),
        )
        self.assertIs(validate_source_key(forming_key)[1], FORMING_BAR_SAMPLE_SOURCE_CONTRACT)

        bad_paths = (
            self.completed_path("contract-run", "PERIOD_M30"),
            self.completed_path("contract-run", "PERIOD_M1", "20261340"),
            self.completed_path("contract-run", "PERIOD_M1", "2026111"),
            "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/contract-run/sub/bars_XAUUSD_PERIOD_M1_20261119.csv",
        )
        for bad_path in bad_paths:
            with self.subTest(path=bad_path):
                with self.assertRaises(SourceContractError):
                    validate_source_key(
                        SourcePathKey(
                            COMPLETED_BAR_SOURCE_NAMESPACE,
                            RUN_ID_PREFIX + "contract-run",
                            bad_path,
                        )
                    )

        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
                    RUN_ID_PREFIX + "other-run",
                    self.forming_path("contract-run"),
                )
            )

    def test_catalogue_run_directory_is_bound_to_run_id(self) -> None:
        key = SourcePathKey(
            COMPLETED_BAR_SOURCE_NAMESPACE,
            RUN_ID_PREFIX + "selected-run",
            self.completed_path("selected-run"),
        )
        catalogue_snapshot._validate_run_source_path(
            "/synthetic/JollaResearch/HFM/LIVE/HFMarketsKE-Live2/selected-run",
            key,
        )
        with self.assertRaisesRegex(CatalogueIntegrityError, "source run directory"):
            catalogue_snapshot._validate_run_source_path(
                "/synthetic/JollaResearch/HFM/LIVE/HFMarketsKE-Live2/other-run",
                key,
            )

    def test_completed_converter_preserves_decimal_and_seed_flag(self) -> None:
        converted = convert_completed_bar_row(
            completed_row(),
            data_record_ordinal=1,
            expected_run_id="completed-run",
            expected_timeframe="PERIOD_M1",
            expected_date="20261119",
        )
        self.assertEqual(converted.quality_status, "ACCEPTED")
        self.assertEqual(converted.fact_values[3], Decimal("4000.100"))
        self.assertEqual(converted.fact_values[7], 12)
        self.assertEqual(converted.fact_values[8], 0)
        self.assertTrue(converted.fact_values[10])
        self.assertTrue(converted.fact_values[11])

    def test_completed_numeric_and_ohlc_failures_are_rejected_without_facts(self) -> None:
        bad_cases = (
            ({"open": "NaN"}, "INVALID_DECIMAL:open"),
            ({"tick_volume": "-1"}, "INTEGER_OUT_OF_RANGE:tick_volume"),
            ({"tick_volume": "1.5"}, "INVALID_INTEGER:tick_volume"),
            ({"spread_points": "-1"}, "INTEGER_OUT_OF_RANGE:spread_points"),
            ({"is_completed": "false"}, "COMPLETED_BAR_FLAG_FALSE"),
            ({"high": "4000.150"}, "OHLC_ENVELOPE_INVALID"),
            ({"low": "0"}, "NON_POSITIVE_OHLC"),
        )
        for overrides, expected_issue in bad_cases:
            with self.subTest(overrides=overrides):
                result = convert_completed_bar_row(
                    completed_row(**overrides),
                    data_record_ordinal=1,
                    expected_run_id="completed-run",
                    expected_timeframe="PERIOD_M1",
                    expected_date="20261119",
                )
                self.assertEqual(result.quality_status, "REJECTED")
                self.assertIsNone(result.fact_values)
                self.assertIn(expected_issue, result.issue_codes)

    def test_completed_row_identity_and_filename_date_mismatches_fail_closed(self) -> None:
        bad_cases = (
            (completed_row(symbol="XAUUSD247"), "symbol"),
            (completed_row(timeframe="PERIOD_M5"), "timeframe"),
            (
                completed_row(bar_open_server_time="2026.11.20 10:00:00"),
                "date",
            ),
        )
        for row, message in bad_cases:
            with self.subTest(row=row):
                with self.assertRaisesRegex(ValueError, message):
                    convert_completed_bar_row(
                        row,
                        data_record_ordinal=1,
                        expected_run_id="completed-run",
                        expected_timeframe="PERIOD_M1",
                        expected_date="20261119",
                    )

    def test_forming_converter_keeps_raw_clocks_and_accepts_repeated_bar_open(self) -> None:
        first = convert_forming_bar_sample_row(
            forming_row(),
            data_record_ordinal=1,
            expected_run_id="forming-run",
        )
        second = convert_forming_bar_sample_row(
            forming_row(sampled_server_time_calculated="2026.11.19 10:00:10"),
            data_record_ordinal=2,
            expected_run_id="forming-run",
        )
        self.assertEqual(first.quality_status, "ACCEPTED")
        self.assertEqual(second.quality_status, "ACCEPTED")
        self.assertEqual(first.fact_values[2], "2026.11.19 10:00:00")
        self.assertEqual(first.fact_values[3], "2026.11.19 10:00:05")
        self.assertEqual(first.fact_values[4], "2026.11.19 10:00:05")
        self.assertEqual(first.fact_values[2], second.fact_values[2])

    def test_forming_converter_rejects_bad_status_and_ohlc(self) -> None:
        status = convert_forming_bar_sample_row(
            forming_row(status="completed"),
            data_record_ordinal=1,
            expected_run_id="forming-run",
        )
        self.assertEqual(status.quality_status, "REJECTED")
        self.assertIn("UNKNOWN_FORMING_BAR_STATUS", status.issue_codes)
        self.assertIsNone(status.fact_values)

        ohlc = convert_forming_bar_sample_row(
            forming_row(low="4000.250"),
            data_record_ordinal=1,
            expected_run_id="forming-run",
        )
        self.assertEqual(ohlc.quality_status, "REJECTED")
        self.assertIn("OHLC_ENVELOPE_INVALID", ohlc.issue_codes)

        with self.assertRaisesRegex(ValueError, "symbol"):
            convert_forming_bar_sample_row(
                forming_row(symbol="XAUUSD247"),
                data_record_ordinal=1,
                expected_run_id="forming-run",
            )
        with self.assertRaisesRegex(ValueError, "timeframe"):
            convert_forming_bar_sample_row(
                forming_row(timeframe="PERIOD_M30"),
                data_record_ordinal=1,
                expected_run_id="forming-run",
            )

    def test_completed_baseline_append_retains_seed_flag_and_occurrence_order(self) -> None:
        run = "completed-baseline-run"
        relative = self.completed_path(run)
        first_raw = csv_bytes(
            COMPLETED_BAR_V1_HEADERS,
            [completed_row(bar_open_server_time="2026.11.19 10:00:00")],
        )
        first_source = self.make_source(
            run=run,
            relative_path=relative,
            headers=COMPLETED_BAR_V1_HEADERS,
            raw=first_raw,
            complete_records=1,
        )
        first_snapshot = self.snapshot_for(
            first_source,
            run=run,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        baseline = self.admit(
            namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
            run=run,
            relative_path=relative,
            source=first_source,
            snapshot=first_snapshot,
            decision_id="completed-baseline",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="completed-bar-epoch",
        )
        self.assertEqual(baseline.action, AdmissionAction.BASELINE)

        second_row = completed_row(
            bar_open_server_time="2026.11.19 10:01:00",
            is_historical_seed="false",
            open="4000.200",
            high="4000.400",
            low="4000.100",
            close="4000.300",
        )
        appended_raw = first_raw + csv_row_bytes(COMPLETED_BAR_V1_HEADERS, second_row)
        appended_source = self.make_source(
            run=run,
            relative_path=relative,
            headers=COMPLETED_BAR_V1_HEADERS,
            raw=appended_raw,
            complete_records=2,
        )
        appended_snapshot = self.snapshot_for(
            appended_source,
            run=run,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=first_source.sha256,
        )
        appended = self.admit(
            namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
            run=run,
            relative_path=relative,
            source=appended_source,
            snapshot=appended_snapshot,
            decision_id="completed-append",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(appended.action, AdmissionAction.APPEND)
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, bar_open_server_time, is_historical_seed "
                f"FROM {COMPLETED_BAR_FACT_TABLE} ORDER BY data_record_ordinal"
            ).fetchall(),
            [
                (1, "2026.11.19 10:00:00", True),
                (2, "2026.11.19 10:01:00", False),
            ],
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, quality_status FROM {COMPLETED_BAR_QUALITY_TABLE} "
                "ORDER BY data_record_ordinal"
            ).fetchall(),
            [(1, "ACCEPTED"), (2, "ACCEPTED")],
        )

    def test_completed_out_of_order_append_rolls_back_facts_and_checkpoint(self) -> None:
        run = "completed-order-run"
        relative = self.completed_path(run)
        first_raw = csv_bytes(
            COMPLETED_BAR_V1_HEADERS,
            [completed_row(bar_open_server_time="2026.11.19 10:01:00")],
        )
        first_source = self.make_source(
            run=run,
            relative_path=relative,
            headers=COMPLETED_BAR_V1_HEADERS,
            raw=first_raw,
            complete_records=1,
        )
        baseline = self.admit(
            namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
            run=run,
            relative_path=relative,
            source=first_source,
            snapshot=self.snapshot_for(
                first_source,
                run=run,
                observation_id=1,
                observation_count=1,
                relationship="FIRST_SEEN",
                previous_sha256=None,
            ),
            decision_id="completed-order-baseline",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="completed-order-epoch",
        )
        earlier = completed_row(bar_open_server_time="2026.11.19 10:00:00")
        appended_raw = first_raw + csv_row_bytes(COMPLETED_BAR_V1_HEADERS, earlier)
        appended_source = self.make_source(
            run=run,
            relative_path=relative,
            headers=COMPLETED_BAR_V1_HEADERS,
            raw=appended_raw,
            complete_records=2,
        )
        with self.assertRaises(CompletedBarOrderError):
            self.admit(
                namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
                run=run,
                relative_path=relative,
                source=appended_source,
                snapshot=self.snapshot_for(
                    appended_source,
                    run=run,
                    observation_id=2,
                    observation_count=2,
                    relationship="APPEND_ONLY",
                    previous_sha256=first_source.sha256,
                ),
                decision_id="completed-order-append",
                exact_prefix_matches_checkpoint=True,
            )
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, bar_open_server_time FROM {COMPLETED_BAR_FACT_TABLE} "
                "WHERE source_epoch_id=? ORDER BY data_record_ordinal",
                (baseline.source_epoch_id,),
            ).fetchall(),
            [(1, "2026.11.19 10:01:00")],
        )
        self.assertEqual(
            self.db.execute(
                "SELECT record_count FROM source_path_checkpoints WHERE source_epoch_id=?",
                (baseline.source_epoch_id,),
            ).fetchone(),
            (1,),
        )

    def test_forming_baseline_preserves_interleaved_duplicate_state_occurrences(self) -> None:
        run = "forming-interleaved-run"
        relative = self.forming_path(run)
        first = forming_row(timeframe="PERIOD_M1")
        second = forming_row(
            timeframe="PERIOD_M5",
            sampled_server_time_calculated="2026.11.19 10:00:03",
        )
        third = forming_row(timeframe="PERIOD_M1")
        raw = csv_bytes(FORMING_BAR_SAMPLE_V1_HEADERS, [first, second, third])
        source = self.make_source(
            run=run,
            relative_path=relative,
            headers=FORMING_BAR_SAMPLE_V1_HEADERS,
            raw=raw,
            complete_records=3,
        )
        result = self.admit(
            namespace=FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
            run=run,
            relative_path=relative,
            source=source,
            snapshot=self.snapshot_for(
                source,
                run=run,
                observation_id=1,
                observation_count=1,
                relationship="FIRST_SEEN",
                previous_sha256=None,
            ),
            decision_id="forming-interleaved-baseline",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="forming-interleaved-epoch",
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, timeframe, bar_open_server_time, "
                f"sampled_server_time_calculated FROM {FORMING_BAR_FACT_TABLE} "
                "ORDER BY data_record_ordinal"
            ).fetchall(),
            [
                (1, "PERIOD_M1", COMPLETED_STAMP, FORMING_STAMP),
                (2, "PERIOD_M5", COMPLETED_STAMP, "2026.11.19 10:00:03"),
                (3, "PERIOD_M1", COMPLETED_STAMP, FORMING_STAMP),
            ],
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*) FROM {FORMING_BAR_QUALITY_TABLE}"
            ).fetchone()[0],
            3,
        )

    def test_forming_append_keeps_duplicate_values_as_new_source_occurrences(self) -> None:
        run = "forming-append-run"
        relative = self.forming_path(run)
        row = forming_row()
        first_raw = csv_bytes(FORMING_BAR_SAMPLE_V1_HEADERS, [row])
        first_source = self.make_source(
            run=run,
            relative_path=relative,
            headers=FORMING_BAR_SAMPLE_V1_HEADERS,
            raw=first_raw,
            complete_records=1,
        )
        baseline = self.admit(
            namespace=FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
            run=run,
            relative_path=relative,
            source=first_source,
            snapshot=self.snapshot_for(
                first_source,
                run=run,
                observation_id=1,
                observation_count=1,
                relationship="FIRST_SEEN",
                previous_sha256=None,
            ),
            decision_id="forming-append-baseline",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="forming-append-epoch",
        )
        # The synthetic duplicate is intentional: source ordinal, not OHLC or
        # bar-open time, identifies a collector observation.
        appended_raw = first_raw + csv_row_bytes(FORMING_BAR_SAMPLE_V1_HEADERS, row)
        appended_source = self.make_source(
            run=run,
            relative_path=relative,
            headers=FORMING_BAR_SAMPLE_V1_HEADERS,
            raw=appended_raw,
            complete_records=2,
        )
        appended = self.admit(
            namespace=FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
            run=run,
            relative_path=relative,
            source=appended_source,
            snapshot=self.snapshot_for(
                appended_source,
                run=run,
                observation_id=2,
                observation_count=2,
                relationship="APPEND_ONLY",
                previous_sha256=first_source.sha256,
            ),
            decision_id="forming-append-append",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(appended.action, AdmissionAction.APPEND)
        self.assertEqual(appended.source_epoch_id, baseline.source_epoch_id)
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, bar_open_server_time FROM {FORMING_BAR_FACT_TABLE} "
                "ORDER BY data_record_ordinal"
            ).fetchall(),
            [(1, COMPLETED_STAMP), (2, COMPLETED_STAMP)],
        )

    def test_completed_rejected_numeric_occurrence_is_kept_without_a_fact(self) -> None:
        run = "completed-rejected-row-run"
        relative = self.completed_path(run)
        raw = csv_bytes(
            COMPLETED_BAR_V1_HEADERS,
            [completed_row(open="-1")],
        )
        source = self.make_source(
            run=run,
            relative_path=relative,
            headers=COMPLETED_BAR_V1_HEADERS,
            raw=raw,
            complete_records=1,
        )
        result = self.admit(
            namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
            run=run,
            relative_path=relative,
            source=source,
            snapshot=self.snapshot_for(
                source,
                run=run,
                observation_id=1,
                observation_count=1,
                relationship="FIRST_SEEN",
                previous_sha256=None,
            ),
            decision_id="completed-rejected-row",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="completed-rejected-row-epoch",
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, quality_status, issue_codes_json "
                f"FROM {COMPLETED_BAR_QUALITY_TABLE}"
            ).fetchone(),
            (1, "REJECTED", '["NON_POSITIVE_OHLC"]'),
        )
        self.assertEqual(
            self.db.execute(f"SELECT COUNT(*) FROM {COMPLETED_BAR_FACT_TABLE}").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT record_count FROM source_path_checkpoints WHERE source_epoch_id=?",
                (result.source_epoch_id,),
            ).fetchone(),
            (1,),
        )

    def test_identical_completed_bar_sightings_across_runs_are_not_deduplicated(self) -> None:
        for run in ("same-bar-run-a", "same-bar-run-b"):
            relative = self.completed_path(run)
            raw = csv_bytes(COMPLETED_BAR_V1_HEADERS, [completed_row()])
            source = self.make_source(
                run=run,
                relative_path=relative,
                headers=COMPLETED_BAR_V1_HEADERS,
                raw=raw,
                complete_records=1,
            )
            self.admit(
                namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
                run=run,
                relative_path=relative,
                source=source,
                snapshot=self.snapshot_for(
                    source,
                    run=run,
                    observation_id=1,
                    observation_count=1,
                    relationship="FIRST_SEEN",
                    previous_sha256=None,
                ),
                decision_id=f"identical-bar-{run}",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id=f"identical-bar-epoch-{run}",
            )
        self.assertEqual(
            self.db.execute(
                f"SELECT COUNT(*), COUNT(DISTINCT source_epoch_id), "
                f"COUNT(DISTINCT data_record_ordinal) FROM {COMPLETED_BAR_FACT_TABLE} "
                "WHERE bar_open_server_time=? AND timeframe='PERIOD_M1'",
                (COMPLETED_STAMP,),
            ).fetchone(),
            (2, 2, 1),
        )

    def test_completed_crc_failure_after_flushed_batch_rolls_back_admission(self) -> None:
        run = "completed-crc-run"
        relative = self.completed_path(run)
        rows = [
            completed_row(
                bar_open_server_time="2026.11.19 10:00:00",
            ),
            completed_row(
                bar_open_server_time="2026.11.19 10:01:00",
                open="4000.200",
                high="4000.400",
                low="4000.100",
                close="4000.300",
                is_historical_seed="false",
            ),
        ]
        raw = csv_bytes(COMPLETED_BAR_V1_HEADERS, rows)
        source = self.make_source(
            run=run,
            relative_path=relative,
            headers=COMPLETED_BAR_V1_HEADERS,
            raw=raw,
            complete_records=2,
        )
        archive_path = self.archive_root / source.archive_relative_path
        corrupted = bytearray(archive_path.read_bytes())
        corrupted[-8] ^= 0x01
        archive_path.write_bytes(corrupted)
        with self.assertRaisesRegex(RuntimeError, "gzip integrity/CRC failure"):
            self.admit(
                namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
                run=run,
                relative_path=relative,
                source=source,
                snapshot=self.snapshot_for(
                    source,
                    run=run,
                    observation_id=1,
                    observation_count=1,
                    relationship="FIRST_SEEN",
                    previous_sha256=None,
                ),
                decision_id="completed-crc-failure",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="completed-crc-epoch",
                fact_writer=lambda db, context: write_completed_bars_archive_facts(
                    db, context, batch_size=1
                ),
            )
        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            COMPLETED_BAR_QUALITY_TABLE,
            COMPLETED_BAR_FACT_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )

    def test_dispatcher_has_eight_exact_routes_and_creates_both_bar_schemas(self) -> None:
        from completed_bars_storage import write_completed_bars_archive_facts
        from forming_bar_samples_storage import write_forming_bar_samples_archive_facts

        self.assertIs(
            resolve_source_fact_writer(COMPLETED_BAR_SOURCE_NAMESPACE),
            write_completed_bars_archive_facts,
        )
        self.assertIs(
            resolve_source_fact_writer(FORMING_BAR_SAMPLE_SOURCE_NAMESPACE),
            write_forming_bar_samples_archive_facts,
        )
        tables = {row[0] for row in self.db.execute("SHOW TABLES").fetchall()}
        self.assertTrue(
            {
                COMPLETED_BAR_FACT_TABLE,
                COMPLETED_BAR_QUALITY_TABLE,
                FORMING_BAR_FACT_TABLE,
                FORMING_BAR_QUALITY_TABLE,
            }.issubset(tables)
        )


if __name__ == "__main__":
    unittest.main()
