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
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    QUOTE_SNAPSHOT_SOURCE_CONTRACT,
    QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
    QUOTE_SNAPSHOT_V1_HEADERS,
    SourceContractError,
    validate_source_key,
)
from quote_snapshots_storage import (
    QUOTE_FACT_TABLE,
    QUOTE_QUALITY_TABLE,
    convert_quote_snapshot_row,
    initialize_quote_snapshots_schema,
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
    initialize_state,
)
from source_family_dispatch import (
    initialize_source_family_storage,
    write_source_family_facts,
)

RUN_ID = "LIVE|HFMarketsKE-Live2|quote-adapter-test"
SOURCE_RUN_ID = "quote-adapter-test"
CAPTURE = "2026.11.19 10:00:10"
LAST_QUOTE = "2026.11.19 10:00:10"
GMT = "2026.11.19 07:00:10"
LOCAL = "2026.11.19 13:00:10"
TICK_TIME = "2026.11.19 10:00:09"


def epoch_milliseconds(value: str) -> int:
    parsed = datetime.strptime(value, "%Y.%m.%d %H:%M:%S")
    delta = parsed - datetime(1970, 1, 1)
    return (delta.days * 86400 + delta.seconds) * 1000


def quote_row(**overrides: object) -> dict[str, str]:
    values = {
        "poll_sequence": "1",
        "symbol": "XAUUSD",
        "capture_server_time_calculated": CAPTURE,
        "last_quote_server_time": LAST_QUOTE,
        "capture_gmt_time": GMT,
        "capture_local_time": LOCAL,
        "calculated_server_minus_gmt_seconds": "10800",
        "last_quote_lag_ms": "0",
        "clock_quality": "fresh_quote_crosscheck",
        "tick_time_server": TICK_TIME,
        "tick_time_msc_server": str(epoch_milliseconds(TICK_TIME)),
        "quote_age_calculated_ms": "1000",
        "bid": "4000.12000",
        "ask": "4000.22000",
        "spread_price": "0.10000",
        "last": "4000.17000",
        "volume": "12",
        "volume_real": "1.25000000",
        "tick_flags": "6",
        "status": "quote_observed",
    }
    values.update({key: str(value) for key, value in overrides.items()})
    return values


def missing_quote_row(**overrides: object) -> dict[str, str]:
    values = quote_row(
        tick_time_server="",
        tick_time_msc_server="0",
        quote_age_calculated_ms="-1",
        bid="",
        ask="",
        spread_price="",
        last="",
        volume="0",
        volume_real="",
        tick_flags="0",
        status="missing",
    )
    values.update({key: str(value) for key, value in overrides.items()})
    return values


def csv_bytes(rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(QUOTE_SNAPSHOT_V1_HEADERS)
    for row in rows:
        writer.writerow([row[name] for name in QUOTE_SNAPSHOT_V1_HEADERS])
    return buffer.getvalue().encode("utf-8")


def csv_row_bytes(row: dict[str, str]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([row[name] for name in QUOTE_SNAPSHOT_V1_HEADERS])
    return buffer.getvalue().encode("utf-8")


class QuoteSnapshotAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-quote-adapter-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.db = duckdb.connect(str(self.root / "quote-test.duckdb"))
        initialize_source_family_storage(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def relative_path(self) -> str:
        return (
            "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/"
            f"{SOURCE_RUN_ID}/quote_snapshots.csv"
        )

    def make_source(self, raw: bytes, *, complete_records: int) -> VerifiedTickSource:
        digest = hashlib.sha256(raw).hexdigest()
        object_id = source_object_id(RUN_ID, self.relative_path(), digest)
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
            header_fingerprint=header_fingerprint(QUOTE_SNAPSHOT_V1_HEADERS),
            ends_with_line_terminator=raw.endswith((b"\n", b"\r")),
        )

    def path_snapshot(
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
        source: VerifiedTickSource,
        snapshot: PathSnapshot,
        *,
        decision_id: str,
        exact_prefix_matches_checkpoint: bool | None,
        source_epoch_id: str | None = None,
    ):
        key = SourcePathKey(
            QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
            RUN_ID,
            self.relative_path(),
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

    def test_contract_matches_exact_mql5_header_and_has_no_row_run_id(self) -> None:
        self.assertEqual(len(QUOTE_SNAPSHOT_V1_HEADERS), 20)
        self.assertIsNone(QUOTE_SNAPSHOT_SOURCE_CONTRACT.run_id_field)
        self.assertEqual(QUOTE_SNAPSHOT_SOURCE_CONTRACT.symbol_field, "symbol")
        self.assertEqual(QUOTE_SNAPSHOT_SOURCE_CONTRACT.required_symbol, "XAUUSD")
        self.assertNotIn("run_id", QUOTE_SNAPSHOT_V1_HEADERS)

        root = Path(__file__).resolve().parents[4]
        source = (
            root / "research" / "tools" / "mt5" / "JollaGoldReadOnlyCollector.mq5"
        ).read_text(encoding="utf-8")
        body = source.split("void WriteQuoteSnapshot(", 1)[1].split(
            "bool WriteTickBatch(", 1
        )[0]
        observed = tuple(
            re.findall(r'header\[\d+\]="([^"]+)";', body)
        )
        self.assertEqual(observed, QUOTE_SNAPSHOT_V1_HEADERS)

    def test_source_key_requires_exact_live_server_and_quote_filename(self) -> None:
        key = SourcePathKey(
            QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
            RUN_ID,
            self.relative_path(),
        )
        source_run_id, contract = validate_source_key(key)
        self.assertEqual(source_run_id, SOURCE_RUN_ID)
        self.assertEqual(contract, QUOTE_SNAPSHOT_SOURCE_CONTRACT)

        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
                    "DEMO|HFMarketsKE-Live2|quote-adapter-test",
                    self.relative_path(),
                )
            )
        with self.assertRaises(SourceContractError):
            validate_source_key(
                SourcePathKey(
                    QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
                    RUN_ID,
                    "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/"
                    f"{SOURCE_RUN_ID}/clock_samples.csv",
                )
            )

    def test_catalogue_verifier_accepts_path_bound_run_identity_without_row_run_id(self) -> None:
        raw = csv_bytes([quote_row()])
        digest = hashlib.sha256(raw).hexdigest()
        archive_path = self.archive_root / "quote.csv.gz"
        archive_path.write_bytes(gzip.compress(raw, mtime=0))
        metadata = catalogue_snapshot._ObjectMetadata(
            source_object_id="quote-object",
            run_id=RUN_ID,
            relative_path=self.relative_path(),
            sha256=digest,
            original_size=len(raw),
            archive_path="objects/quote.csv.gz",
            record_count=1,
            header_fingerprint=header_fingerprint(QUOTE_SNAPSHOT_V1_HEADERS),
            chunk_row_count=1,
            chunk_archive_path="objects/quote.csv.gz",
            chunk_validation_status="VALID",
        )

        verified = catalogue_snapshot._parse_tick_csv(
            archive_path,
            metadata,
            SOURCE_RUN_ID,
            allow_incomplete_tail=False,
            ends_with_line_terminator=True,
            contract=QUOTE_SNAPSHOT_SOURCE_CONTRACT,
        )
        self.assertEqual(verified.record_count, 1)
        self.assertEqual(
            verified.header_fingerprint,
            header_fingerprint(QUOTE_SNAPSHOT_V1_HEADERS),
        )

    def test_catalogue_verifier_rejects_wrong_quote_symbol(self) -> None:
        raw = csv_bytes([quote_row(symbol="XAUUSD247")])
        digest = hashlib.sha256(raw).hexdigest()
        archive_path = self.archive_root / "wrong-symbol.csv.gz"
        archive_path.write_bytes(gzip.compress(raw, mtime=0))
        metadata = catalogue_snapshot._ObjectMetadata(
            source_object_id="wrong-symbol-object",
            run_id=RUN_ID,
            relative_path=self.relative_path(),
            sha256=digest,
            original_size=len(raw),
            archive_path="objects/wrong-symbol.csv.gz",
            record_count=1,
            header_fingerprint=header_fingerprint(QUOTE_SNAPSHOT_V1_HEADERS),
            chunk_row_count=1,
            chunk_archive_path="objects/wrong-symbol.csv.gz",
            chunk_validation_status="VALID",
        )

        with self.assertRaisesRegex(CatalogueIntegrityError, "symbol"):
            catalogue_snapshot._parse_tick_csv(
                archive_path,
                metadata,
                SOURCE_RUN_ID,
                allow_incomplete_tail=False,
                ends_with_line_terminator=True,
                contract=QUOTE_SNAPSHOT_SOURCE_CONTRACT,
            )

    def test_valid_quote_snapshot_is_accepted_with_exact_decimal_values(self) -> None:
        converted = convert_quote_snapshot_row(
            quote_row(),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(converted.quality_status, "ACCEPTED")
        self.assertEqual(converted.fact_values[12], Decimal("4000.12000"))
        self.assertEqual(converted.fact_values[13], Decimal("4000.22000"))
        self.assertEqual(converted.fact_values[14], Decimal("0.10000"))

    def test_exact_missing_sentinel_is_degraded_and_maps_unavailable_values_to_null(self) -> None:
        converted = convert_quote_snapshot_row(
            missing_quote_row(),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(converted.quality_status, "DEGRADED")
        self.assertIn("MISSING_QUOTE", converted.issue_codes)
        self.assertTrue(all(value is None for value in converted.fact_values[9:19]))

    def test_contradictory_missing_payload_is_rejected_not_coerced(self) -> None:
        converted = convert_quote_snapshot_row(
            missing_quote_row(bid="0.00000"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(converted.quality_status, "REJECTED")
        self.assertIsNone(converted.fact_values)
        self.assertIn("MISSING_STATUS_PAYLOAD_CONTRADICTION", converted.issue_codes)

    def test_future_tick_is_preserved_as_degraded_and_clock_contradiction_is_degraded(self) -> None:
        future_time = "2026.11.19 10:00:11"
        future = quote_row(
            tick_time_server=future_time,
            tick_time_msc_server=str(epoch_milliseconds(future_time)),
            quote_age_calculated_ms="-1000",
            status="future_tick",
            clock_quality="calculated_only",
        )
        converted = convert_quote_snapshot_row(
            future,
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(converted.quality_status, "DEGRADED")
        self.assertIn("FUTURE_TICK", converted.issue_codes)
        self.assertIn("CLOCK_QUALITY_LABEL_CONTRADICTS_LAG", converted.issue_codes)
        self.assertEqual(converted.fact_values[19], "future_tick")

    def test_internal_timestamp_and_spread_inconsistencies_are_rejected(self) -> None:
        bad_age = convert_quote_snapshot_row(
            quote_row(quote_age_calculated_ms="999"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(bad_age.quality_status, "REJECTED")
        self.assertIn("QUOTE_AGE_MISMATCH", bad_age.issue_codes)

        bad_spread = convert_quote_snapshot_row(
            quote_row(spread_price="0.20000"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(bad_spread.quality_status, "REJECTED")
        self.assertIn("SPREAD_DOES_NOT_EQUAL_ASK_MINUS_BID", bad_spread.issue_codes)

        bad_volume_real = convert_quote_snapshot_row(
            quote_row(volume_real="-0.01000000"),
            data_record_ordinal=1,
            expected_run_id=SOURCE_RUN_ID,
        )
        self.assertEqual(bad_volume_real.quality_status, "REJECTED")
        self.assertIn("NEGATIVE_VOLUME_REAL", bad_volume_real.issue_codes)

    def test_wrong_symbol_is_a_structural_identity_failure(self) -> None:
        with self.assertRaisesRegex(ValueError, "symbol must be 'XAUUSD'"):
            convert_quote_snapshot_row(
                quote_row(symbol="XAUUSD247"),
                data_record_ordinal=1,
                expected_run_id=SOURCE_RUN_ID,
            )

    def test_baseline_and_append_preserve_duplicate_poll_sequence_by_ordinal(self) -> None:
        first_row = quote_row(poll_sequence="9")
        first_raw = csv_bytes([first_row])
        first_source = self.make_source(first_raw, complete_records=1)
        first_snapshot = self.path_snapshot(
            first_source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        baseline = self.admit(
            first_source,
            first_snapshot,
            decision_id="quote-baseline",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="quote-source-epoch",
        )
        self.assertEqual(baseline.action, AdmissionAction.BASELINE)

        second_row = quote_row(
            poll_sequence="9",
            bid="4000.13000",
            ask="4000.23000",
            spread_price="0.10000",
        )
        appended_raw = first_raw + csv_row_bytes(second_row)
        appended_source = self.make_source(appended_raw, complete_records=2)
        appended_snapshot = self.path_snapshot(
            appended_source,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=first_source.sha256,
        )
        appended = self.admit(
            appended_source,
            appended_snapshot,
            decision_id="quote-append",
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(appended.action, AdmissionAction.APPEND)
        self.assertEqual(appended.source_epoch_id, baseline.source_epoch_id)

        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, poll_sequence, bid FROM {QUOTE_FACT_TABLE} "
                "ORDER BY data_record_ordinal"
            ).fetchall(),
            [
                (1, 9, Decimal("4000.12000")),
                (2, 9, Decimal("4000.13000")),
            ],
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT data_record_ordinal, quality_status FROM {QUOTE_QUALITY_TABLE} "
                "ORDER BY data_record_ordinal"
            ).fetchall(),
            [(1, "ACCEPTED"), (2, "ACCEPTED")],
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

    def test_missing_quote_persists_nulls_in_fact_and_degraded_quality(self) -> None:
        raw = csv_bytes([missing_quote_row()])
        source = self.make_source(raw, complete_records=1)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        result = self.admit(
            source,
            snapshot,
            decision_id="quote-missing-baseline",
            exact_prefix_matches_checkpoint=None,
            source_epoch_id="quote-missing-epoch",
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(
            self.db.execute(
                f"SELECT status, tick_time_msc_server, bid, ask, spread_price, volume, tick_flags "
                f"FROM {QUOTE_FACT_TABLE}"
            ).fetchone(),
            ("missing", None, None, None, None, None, None),
        )
        self.assertEqual(
            self.db.execute(
                f"SELECT quality_status FROM {QUOTE_QUALITY_TABLE}"
            ).fetchone()[0],
            "DEGRADED",
        )

    def test_wrong_symbol_rolls_back_admission_and_quote_rows(self) -> None:
        raw = csv_bytes([quote_row(symbol="XAUUSD247")])
        source = self.make_source(raw, complete_records=1)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        with self.assertRaisesRegex(RuntimeError, "source identity failure"):
            self.admit(
                source,
                snapshot,
                decision_id="quote-wrong-symbol",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="quote-wrong-symbol-epoch",
            )
        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            QUOTE_QUALITY_TABLE,
            QUOTE_FACT_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )

    def test_gzip_crc_failure_after_appender_batch_rolls_back_everything(self) -> None:
        rows = [
            quote_row(
                poll_sequence=str(index),
                tick_time_server=TICK_TIME,
                tick_time_msc_server=str(epoch_milliseconds(TICK_TIME)),
            )
            for index in range(1, 4098)
        ]
        raw = csv_bytes(rows)
        source = self.make_source(raw, complete_records=len(rows))
        archive_path = self.archive_root / source.archive_relative_path
        corrupted = bytearray(archive_path.read_bytes())
        corrupted[-8] ^= 0x01
        archive_path.write_bytes(corrupted)
        snapshot = self.path_snapshot(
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
                decision_id="quote-crc-baseline",
                exact_prefix_matches_checkpoint=None,
                source_epoch_id="quote-crc-epoch",
            )

        for table in (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            QUOTE_QUALITY_TABLE,
            QUOTE_FACT_TABLE,
        ):
            self.assertEqual(
                self.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0],
                0,
                table,
            )


if __name__ == "__main__":
    unittest.main()
