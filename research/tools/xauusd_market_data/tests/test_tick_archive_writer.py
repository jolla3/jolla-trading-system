from __future__ import annotations

import csv
import gzip
import hashlib
import io
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import tick_archive_writer as writer  # noqa: E402
from archive_catalogue import source_object_id  # noqa: E402
from source_admission import (  # noqa: E402
    AdmissionAction,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
    SourcePathKey,
    VerifiedTickSource,
    apply_snapshot,
    initialize_state,
)
from tick_fact_storage import (  # noqa: E402
    TICK_V1_HEADERS,
    initialize_tick_fact_schema,
    tick_header_fingerprint,
)


RUN_ID = "fixture-run"
QUALIFIED_RUN_ID = "LIVE|HFMarketsKE-Live2|fixture-run"


def valid_row(
    *,
    tick_sequence: int = 1,
    bid: str = "3855.30",
    ask: str = "3855.66",
    boundary_status: str = "VERIFIED",
    copy_error: int = 0,
    batch_capped: bool = False,
    clock_quality: str = "fresh_quote_crosscheck",
) -> list[str]:
    return [
        "XAUUSD",
        RUN_ID,
        "1",
        str(tick_sequence),
        "2026.11.18 10:00:00",
        "1794996000000",
        "2026.11.18 10:00:01",
        "2026.11.18 10:00:00",
        "2026.11.18 08:00:01",
        "2026.11.18 11:00:01",
        "7200",
        "1000",
        clock_quality,
        "1000",
        "1030",
        bid,
        ask,
        "0.00",
        "0",
        "0.00000000",
        boundary_status,
        str(copy_error),
        "1",
        "1",
        "true" if batch_capped else "false",
    ]


class TickArchiveWriterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-tick-writer-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        (self.archive_root / "objects").mkdir(parents=True)
        self.db_path = self.root / "writer-test.duckdb"
        self.db = duckdb.connect(str(self.db_path))
        initialize_state(self.db)
        initialize_tick_fact_schema(self.db)
        self.key = SourcePathKey(
            "hfm-mt5-ticks-v1",
            QUALIFIED_RUN_ID,
            "ticks_XAUUSD_20261118_10.csv",
        )

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def csv_bytes(
        self,
        rows: list[list[str]],
        *,
        final_newline: bool = True,
        tail_row: list[str] | None = None,
    ) -> bytes:
        output = io.StringIO(newline="")
        csv_writer = csv.writer(output, lineterminator="\n")
        csv_writer.writerow(TICK_V1_HEADERS)
        for row in rows:
            csv_writer.writerow(row)
        if tail_row is not None:
            csv_writer.writerow(tail_row)
            content = output.getvalue()
            if not final_newline:
                content = content.rstrip("\n")
            return content.encode("utf-8")
        content = output.getvalue()
        if not final_newline:
            content = content.rstrip("\n")
        return content.encode("utf-8")

    def archive_object(
        self,
        raw_csv: bytes,
        *,
        complete_records: int,
        observed_records: int,
        archive_name: str | None = None,
    ) -> VerifiedTickSource:
        digest = hashlib.sha256(raw_csv).hexdigest()
        relative = archive_name or f"objects/{digest}.csv.gz"
        destination = self.archive_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(destination, "wb") as stream:
            stream.write(raw_csv)
        return VerifiedTickSource(
            archive_root=str(self.archive_root.resolve()),
            archive_relative_path=relative,
            source_object_id=source_object_id(
                self.key.run_id,
                self.key.source_relative_path,
                digest,
            ),
            sha256=digest,
            original_size=len(raw_csv),
            complete_record_count=complete_records,
            observed_record_count=observed_records,
            header_fingerprint=tick_header_fingerprint(TICK_V1_HEADERS),
            ends_with_line_terminator=raw_csv.endswith((b"\n", b"\r")),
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
            server="HFMarketsKE-Live2",
            symbol="XAUUSD",
            observations=(revision,),
            head=head,
        )

    def apply_baseline(
        self,
        source: VerifiedTickSource,
        snapshot: PathSnapshot,
        *,
        decision_id: str = "baseline-1",
        callback=writer.write_tick_archive_facts,
    ):
        return apply_snapshot(
            self.db,
            self.key,
            snapshot,
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=snapshot.head.sha256,
            decision_id=decision_id,
            source_epoch_id="epoch-1",
            verified_source=source,
            write_facts=callback,
        )

    def test_baseline_streams_typed_facts_and_quality_in_same_transaction(self) -> None:
        raw = self.csv_bytes([valid_row(tick_sequence=1), valid_row(tick_sequence=2)])
        source = self.archive_object(raw, complete_records=2, observed_records=2)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        result = self.apply_baseline(source, snapshot)

        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(
            self.db.execute(
                """
                SELECT data_record_ordinal, quality_status, source_object_id, source_sha256
                FROM tick_occurrence_quality ORDER BY data_record_ordinal
                """
            ).fetchall(),
            [
                (1, "ACCEPTED", source.source_object_id, source.sha256),
                (2, "ACCEPTED", source.source_object_id, source.sha256),
            ],
        )
        self.assertEqual(
            self.db.execute(
                """
                SELECT data_record_ordinal, bid, ask, last, volume_real
                FROM tick_facts ORDER BY data_record_ordinal
                """
            ).fetchall(),
            [
                (1, Decimal("3855.30"), Decimal("3855.66"), Decimal("0.00"), Decimal("0.00000000")),
                (2, Decimal("3855.30"), Decimal("3855.66"), Decimal("0.00"), Decimal("0.00000000")),
            ],
        )
        checkpoint = self.db.execute(
            "SELECT record_count, original_size, prefix_sha256 FROM source_path_checkpoints"
        ).fetchone()
        self.assertEqual(checkpoint, (2, len(raw), source.sha256))

    def test_rejected_complete_occurrence_is_kept_without_fact(self) -> None:
        rows = [
            valid_row(tick_sequence=1),
            valid_row(tick_sequence=2, bid="3855.70", ask="3855.66"),
        ]
        raw = self.csv_bytes(rows)
        source = self.archive_object(raw, complete_records=2, observed_records=2)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        result = self.apply_baseline(source, snapshot)

        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(
            self.db.execute(
                """
                SELECT data_record_ordinal, quality_status, issue_codes_json
                FROM tick_occurrence_quality ORDER BY data_record_ordinal
                """
            ).fetchall(),
            [
                (1, "ACCEPTED", "[]"),
                (2, "REJECTED", '["CROSSED_BID_ASK"]'),
            ],
        )
        self.assertEqual(
            self.db.execute("SELECT data_record_ordinal FROM tick_facts").fetchall(),
            [(1,)],
        )
        self.assertEqual(
            self.db.execute(
                "SELECT record_count FROM source_path_checkpoints"
            ).fetchone()[0],
            2,
        )

    def test_degraded_source_evidence_remains_a_usable_fact(self) -> None:
        raw = self.csv_bytes(
            [
                valid_row(
                    tick_sequence=1,
                    boundary_status="INITIAL_WINDOW",
                    copy_error=4401,
                    batch_capped=True,
                    clock_quality="future_clock_label",
                )
            ]
        )
        source = self.archive_object(raw, complete_records=1, observed_records=1)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        self.apply_baseline(source, snapshot)

        self.assertEqual(
            self.db.execute(
                "SELECT quality_status, issue_codes_json FROM tick_occurrence_quality"
            ).fetchone(),
            (
                "DEGRADED",
                '["BATCH_CAPPED","BOUNDARY_INITIAL_WINDOW","COPY_TICKS_ERROR","UNKNOWN_CLOCK_QUALITY"]',
            ),
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 1)

    def test_appender_batches_are_bounded_and_all_rows_are_accounted(self) -> None:
        rows = [valid_row(tick_sequence=index + 1) for index in range(5)]
        raw = self.csv_bytes(rows)
        source = self.archive_object(raw, complete_records=5, observed_records=5)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        callback = lambda db, context: writer.write_tick_archive_facts(
            db, context, batch_size=2
        )
        self.apply_baseline(source, snapshot, callback=callback)

        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_occurrence_quality").fetchone()[0], 5)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 5)

    def test_optional_write_stats_match_batches_and_preserve_persisted_rows(self) -> None:
        rows = [valid_row(tick_sequence=index + 1) for index in range(5)]
        raw = self.csv_bytes(rows)
        source = self.archive_object(raw, complete_records=5, observed_records=5)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        stats = writer.TickArchiveWriteStats()
        callback = lambda db, context: writer.write_tick_archive_facts(
            db,
            context,
            batch_size=2,
            stats=stats,
        )
        self.apply_baseline(source, snapshot, callback=callback)

        self.assertEqual(stats.compressed_bytes, (self.archive_root / source.archive_relative_path).stat().st_size)
        self.assertEqual(stats.decompressed_bytes, len(raw))
        self.assertEqual(stats.observed_records, 5)
        self.assertEqual(stats.complete_records, 5)
        self.assertEqual(stats.appended_occurrences, 5)
        self.assertEqual(stats.quality_appender_batch_rows, [2, 2, 1])
        self.assertEqual(stats.fact_appender_batch_rows, [2, 2, 1])
        self.assertEqual(stats.quality_rows_appended, 5)
        self.assertEqual(stats.fact_rows_appended, 5)
        self.assertEqual(stats.max_quality_batch_rows, 2)
        self.assertEqual(stats.max_fact_batch_rows, 2)
        self.assertEqual(stats.persisted_occurrence_rows, 5)
        self.assertEqual(stats.persisted_accepted_rows, 5)
        self.assertEqual(stats.persisted_degraded_rows, 0)
        self.assertEqual(stats.persisted_rejected_rows, 0)
        self.assertEqual(stats.persisted_fact_rows, 5)
        self.assertGreater(stats.stream_elapsed_ns, 0)
        self.assertGreater(stats.quality_appender_flush_ns, 0)
        self.assertGreater(stats.fact_appender_flush_ns, 0)
        self.assertGreater(stats.persisted_range_verify_ns, 0)
        self.assertGreaterEqual(
            stats.stream_elapsed_ns,
            stats.quality_appender_flush_ns + stats.fact_appender_flush_ns,
        )

        uninstrumented_path = self.root / "uninstrumented.duckdb"
        uninstrumented_db = duckdb.connect(str(uninstrumented_path))
        try:
            initialize_state(uninstrumented_db)
            initialize_tick_fact_schema(uninstrumented_db)
            uninstrumented_result = apply_snapshot(
                uninstrumented_db,
                self.key,
                snapshot,
                exact_prefix_matches_checkpoint=None,
                accepted_prefix_sha256=snapshot.head.sha256,
                decision_id="baseline-1",
                source_epoch_id="epoch-1",
                verified_source=source,
                write_facts=writer.write_tick_archive_facts,
            )
            self.assertEqual(uninstrumented_result.action, AdmissionAction.BASELINE)
            self.assertEqual(
                uninstrumented_db.execute(
                    "SELECT * FROM tick_occurrence_quality ORDER BY source_epoch_id, data_record_ordinal"
                ).fetchall(),
                self.db.execute(
                    "SELECT * FROM tick_occurrence_quality ORDER BY source_epoch_id, data_record_ordinal"
                ).fetchall(),
            )
            self.assertEqual(
                uninstrumented_db.execute(
                    "SELECT * FROM tick_facts ORDER BY source_epoch_id, data_record_ordinal"
                ).fetchall(),
                self.db.execute(
                    "SELECT * FROM tick_facts ORDER BY source_epoch_id, data_record_ordinal"
                ).fetchall(),
            )
            self.assertEqual(
                uninstrumented_db.execute(
                    """
                    SELECT source_epoch_id, source_object_id, source_sha256, original_size,
                           record_count, header_fingerprint, prefix_sha256,
                           accepted_observation_id, accepted_observation_count
                    FROM source_path_checkpoints
                    """
                ).fetchall(),
                self.db.execute(
                    """
                    SELECT source_epoch_id, source_object_id, source_sha256, original_size,
                           record_count, header_fingerprint, prefix_sha256,
                           accepted_observation_id, accepted_observation_count
                    FROM source_path_checkpoints
                    """
                ).fetchall(),
            )
        finally:
            uninstrumented_db.close()

    def test_append_skips_accepted_prefix_and_writes_only_new_ordinals(self) -> None:
        first_raw = self.csv_bytes([valid_row(tick_sequence=1)])
        first_source = self.archive_object(first_raw, complete_records=1, observed_records=1)
        first_snapshot = self.path_snapshot(
            first_source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        self.apply_baseline(first_source, first_snapshot)

        append_raw = first_raw + self.csv_bytes([valid_row(tick_sequence=2)])[len(
            ",".join(TICK_V1_HEADERS).encode("utf-8")
        ) + 1 :]
        append_source = self.archive_object(
            append_raw,
            complete_records=2,
            observed_records=2,
        )
        append_snapshot = self.path_snapshot(
            append_source,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=first_source.sha256,
        )

        result = apply_snapshot(
            self.db,
            self.key,
            append_snapshot,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=append_source.sha256,
            decision_id="append-1",
            verified_source=append_source,
            write_facts=writer.write_tick_archive_facts,
        )

        self.assertEqual(result.action, AdmissionAction.APPEND)
        self.assertEqual(
            self.db.execute(
                "SELECT data_record_ordinal FROM tick_occurrence_quality ORDER BY data_record_ordinal"
            ).fetchall(),
            [(1,), (2,)],
        )
        self.assertEqual(
            self.db.execute(
                "SELECT source_object_id FROM tick_occurrence_quality ORDER BY data_record_ordinal"
            ).fetchall(),
            [(first_source.source_object_id,), (append_source.source_object_id,)],
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 2)

    def test_writer_rechecks_raw_prefix_even_when_admission_preflight_claims_match(self) -> None:
        first_raw = self.csv_bytes([valid_row(tick_sequence=1)])
        first_source = self.archive_object(first_raw, complete_records=1, observed_records=1)
        first_snapshot = self.path_snapshot(
            first_source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        self.apply_baseline(first_source, first_snapshot)
        checkpoint_before = self.db.execute(
            "SELECT source_sha256, record_count, prefix_sha256 FROM source_path_checkpoints"
        ).fetchone()

        changed_first_raw = self.csv_bytes([valid_row(tick_sequence=1, bid="3855.31")])
        append_raw = changed_first_raw + self.csv_bytes([valid_row(tick_sequence=2)])[len(
            ",".join(TICK_V1_HEADERS).encode("utf-8")
        ) + 1 :]
        append_source = self.archive_object(
            append_raw, complete_records=2, observed_records=2
        )
        append_snapshot = self.path_snapshot(
            append_source,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=first_source.sha256,
        )

        with self.assertRaisesRegex(writer.TickArchiveWriteError, "accepted checkpoint prefix"):
            apply_snapshot(
                self.db,
                self.key,
                append_snapshot,
                exact_prefix_matches_checkpoint=True,
                accepted_prefix_sha256=append_source.sha256,
                decision_id="prefix-mismatch",
                verified_source=append_source,
                write_facts=writer.write_tick_archive_facts,
            )

        self.assertEqual(
            self.db.execute(
                "SELECT source_sha256, record_count, prefix_sha256 FROM source_path_checkpoints"
            ).fetchone(),
            checkpoint_before,
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_occurrence_quality").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 1)

    def test_incomplete_final_row_is_not_a_quality_occurrence(self) -> None:
        output = io.StringIO(newline="")
        csv_writer = csv.writer(output, lineterminator="\n")
        csv_writer.writerow(TICK_V1_HEADERS)
        csv_writer.writerow(valid_row(tick_sequence=1))
        csv_writer.writerow(valid_row(tick_sequence=2)[:-1])
        raw = output.getvalue().rstrip("\n").encode("utf-8")

        source = self.archive_object(raw, complete_records=1, observed_records=2)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        result = self.apply_baseline(source, snapshot)

        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(
            self.db.execute("SELECT data_record_ordinal FROM tick_occurrence_quality").fetchall(),
            [(1,)],
        )
        self.assertEqual(self.db.execute("SELECT record_count FROM source_path_checkpoints").fetchone()[0], 1)

    def test_partial_tail_completion_commits_the_same_source_ordinal(self) -> None:
        output = io.StringIO(newline="")
        csv_writer = csv.writer(output, lineterminator="\n")
        csv_writer.writerow(TICK_V1_HEADERS)
        csv_writer.writerow(valid_row(tick_sequence=1))
        csv_writer.writerow(valid_row(tick_sequence=2)[:-1])
        partial_raw = output.getvalue().rstrip("\n").encode("utf-8")

        partial_source = self.archive_object(
            partial_raw,
            complete_records=1,
            observed_records=2,
        )
        partial_snapshot = self.path_snapshot(
            partial_source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        self.apply_baseline(partial_source, partial_snapshot)

        # Complete the final 24-field tail by appending only its missing field.
        completed_raw = partial_raw + b",false\n"
        completed_source = self.archive_object(
            completed_raw,
            complete_records=2,
            observed_records=2,
        )
        completed_snapshot = self.path_snapshot(
            completed_source,
            observation_id=2,
            observation_count=2,
            relationship="APPEND_ONLY",
            previous_sha256=partial_source.sha256,
        )

        result = apply_snapshot(
            self.db,
            self.key,
            completed_snapshot,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=completed_source.sha256,
            decision_id="complete-partial-tail",
            verified_source=completed_source,
            write_facts=writer.write_tick_archive_facts,
        )

        self.assertEqual(result.action, AdmissionAction.APPEND)
        self.assertEqual(
            self.db.execute(
                "SELECT data_record_ordinal FROM tick_occurrence_quality ORDER BY data_record_ordinal"
            ).fetchall(),
            [(1,), (2,)],
        )
        self.assertEqual(
            self.db.execute(
                "SELECT data_record_ordinal FROM tick_facts ORDER BY data_record_ordinal"
            ).fetchall(),
            [(1,), (2,)],
        )
        self.assertEqual(
            self.db.execute(
                "SELECT record_count, original_size, prefix_sha256 FROM source_path_checkpoints"
            ).fetchone(),
            (2, len(completed_raw), completed_source.sha256),
        )

    def test_failure_after_first_appender_flush_rolls_back_everything(self) -> None:
        rows = [
            valid_row(tick_sequence=1),
            valid_row(tick_sequence=2),
        ]
        rows[1][0] = "XAUUSD247"
        raw = self.csv_bytes(rows)
        source = self.archive_object(raw, complete_records=2, observed_records=2)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        callback = lambda db, context: writer.write_tick_archive_facts(
            db, context, batch_size=1
        )

        with self.assertRaisesRegex(
            writer.TickArchiveWriteError,
            "symbol identity mismatch",
        ):
            self.apply_baseline(source, snapshot, callback=callback)

        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_path_epochs").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM tick_occurrence_quality").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0],
            0,
        )

    def test_corrupt_gzip_crc_rolls_back_baseline_transaction(self) -> None:
        raw = self.csv_bytes([valid_row()])
        source = self.archive_object(raw, complete_records=1, observed_records=1)
        path = self.archive_root / source.archive_relative_path
        compressed = bytearray(path.read_bytes())
        compressed[-8] ^= 0x01
        path.write_bytes(compressed)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        with self.assertRaises(writer.TickArchiveWriteError):
            self.apply_baseline(source, snapshot)

        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_epochs").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_occurrence_quality").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0], 0)

    def test_duplicate_looking_ticks_are_preserved_by_source_ordinal(self) -> None:
        duplicate = valid_row(tick_sequence=10)
        raw = self.csv_bytes([duplicate, duplicate])
        source = self.archive_object(raw, complete_records=2, observed_records=2)
        snapshot = self.path_snapshot(
            source,
            observation_id=1,
            observation_count=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )

        self.apply_baseline(source, snapshot)

        self.assertEqual(
            self.db.execute(
                "SELECT data_record_ordinal, tick_sequence FROM tick_facts ORDER BY data_record_ordinal"
            ).fetchall(),
            [(1, 10), (2, 10)],
        )


if __name__ == "__main__":
    unittest.main()
