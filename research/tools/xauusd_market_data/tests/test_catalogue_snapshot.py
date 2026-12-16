from __future__ import annotations

import contextlib
import csv
import gzip
import hashlib
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import catalogue_snapshot as adapter
import duckdb
from archive_catalogue import header_fingerprint, source_object_id
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    COMPLETED_BAR_SOURCE_NAMESPACE,
    FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    SESSIONS_SOURCE_NAMESPACE,
    SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
)
from source_admission import (
    AcceptedCheckpoint,
    AdmissionAction,
    SourcePathKey,
    apply_catalogue_failure,
    evaluate_source_path,
    initialize_state,
)


RUN_ID = "LIVE|HFMarketsKE-Live2|run-1"
SOURCE_RUN_ID = "run-1"
RELATIVE = "ticks_XAUUSD_20261117_1000.csv"
KEY = SourcePathKey(adapter.SOURCE_NAMESPACE, RUN_ID, RELATIVE)
HEADERS = [
    "symbol", "run_id", "batch_sequence", "tick_sequence",
    "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask",
]


def csv_bytes(rows: list[list[str]]) -> bytes:
    import io
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADERS)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8")


def sample_row(sequence: int) -> list[str]:
    return [
        "XAUUSD", SOURCE_RUN_ID, "1", str(sequence),
        "2026.11.17 10:00:00", str(1794909600000 + sequence),
        "3", "4000.00", "4000.10",
    ]


class CatalogueSnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-catalogue-snapshot-")
        self.root = Path(self.temp.name)
        self.catalogue_path = self.root / "index.sqlite3"
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self._create_catalogue()
        self.db = sqlite3.connect(self.catalogue_path)
        self.db.execute(
            """
            INSERT INTO runs (run_id, source_path, account_mode, server, collector_version)
            VALUES (?, ?, 'LIVE', 'HFMarketsKE-Live2', '1.06')
            """,
            (
                RUN_ID,
                str(
                    self.root / "JollaResearch" / "HFM" / "LIVE"
                    / "HFMarketsKE-Live2" / SOURCE_RUN_ID
                ),
            ),
        )
        self.db.commit()
        self.db.close()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _create_catalogue(self) -> None:
        db = sqlite3.connect(self.catalogue_path)
        db.executescript(
            """
            CREATE TABLE runs (
                run_id TEXT PRIMARY KEY, source_path TEXT NOT NULL,
                account_mode TEXT, server TEXT, collector_version TEXT
            );
            CREATE TABLE source_objects (
                source_object_id TEXT PRIMARY KEY, run_id TEXT, relative_path TEXT,
                sha256 TEXT, original_size INTEGER, archive_path TEXT,
                record_count INTEGER, header_fingerprint TEXT
            );
            CREATE TABLE source_file_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, relative_path TEXT,
                observed_sha256 TEXT, observed_size INTEGER, relationship TEXT,
                previous_sha256 TEXT, source_object_id TEXT
            );
            CREATE TABLE source_path_heads (
                run_id TEXT, relative_path TEXT, head_sha256 TEXT,
                head_source_object_id TEXT, head_size INTEGER,
                observation_count INTEGER,
                PRIMARY KEY (run_id, relative_path)
            );
            CREATE TABLE chunks (
                run_id TEXT, relative_path TEXT, sha256 TEXT, archive_path TEXT,
                row_count INTEGER, validation_status TEXT,
                UNIQUE (run_id, relative_path, sha256)
            );
            """
        )
        db.commit()
        db.close()

    def _add_revision(
        self,
        data: bytes,
        relationship: str,
        previous_sha256: str | None,
        *,
        record_id_gap: bool = False,
        stored_record_count: int | None = None,
    ) -> tuple[int, str, str, int]:
        digest = hashlib.sha256(data).hexdigest()
        object_id = source_object_id(RUN_ID, RELATIVE, digest)
        archive_rel = f"runs/LIVE/HFMarketsKE-Live2/run-1/{Path(RELATIVE).name}.{digest[:16]}.gz"
        archive_path = self.archive_root / archive_rel
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        archive_path.write_bytes(gzip.compress(data, mtime=0))
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            if record_id_gap:
                db.execute(
                    """
                    INSERT INTO source_file_observations
                    (run_id, relative_path, observed_sha256, observed_size,
                     relationship, previous_sha256, source_object_id)
                    VALUES ('LIVE|HFMarketsKE-Live2|other-run', 'ticks_XAUUSD_other.csv',
                            ?, ?, 'FIRST_SEEN', NULL, 'other-object')
                    """,
                    ("a" * 64, 10, ),
                )
            db.execute(
                """
                INSERT INTO source_objects
                (source_object_id, run_id, relative_path, sha256, original_size,
                 archive_path, record_count, header_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    object_id, RUN_ID, RELATIVE, digest, len(data), archive_rel,
                    stored_record_count if stored_record_count is not None else data.count(b"\n") - 1,
                ),
            )
            db.execute(
                """
                INSERT INTO chunks
                (run_id, relative_path, sha256, archive_path, row_count, validation_status)
                VALUES (?, ?, ?, ?, ?, 'valid')
                """,
                (
                    RUN_ID, RELATIVE, digest, archive_rel,
                    stored_record_count if stored_record_count is not None else data.count(b"\n") - 1,
                ),
            )
            cursor = db.execute(
                """
                INSERT INTO source_file_observations
                (run_id, relative_path, observed_sha256, observed_size,
                 relationship, previous_sha256, source_object_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (RUN_ID, RELATIVE, digest, len(data), relationship, previous_sha256, object_id),
            )
            observation_id = int(cursor.lastrowid)
            count = db.execute(
                "SELECT COUNT(*) FROM source_file_observations WHERE run_id=? AND relative_path=?",
                (RUN_ID, RELATIVE),
            ).fetchone()[0]
            db.execute(
                """
                INSERT INTO source_path_heads
                (run_id, relative_path, head_sha256, head_source_object_id, head_size, observation_count)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, relative_path) DO UPDATE SET
                    head_sha256=excluded.head_sha256,
                    head_source_object_id=excluded.head_source_object_id,
                    head_size=excluded.head_size,
                    observation_count=excluded.observation_count
                """,
                (RUN_ID, RELATIVE, digest, object_id, len(data), count),
            )
        return observation_id, object_id, digest, len(data)

    def _first_data(self) -> bytes:
        return csv_bytes([sample_row(1)])

    def _checkpoint(self, bundle: adapter.SnapshotBundle) -> AcceptedCheckpoint:
        head = bundle.snapshot.head
        return AcceptedCheckpoint(
            source_epoch_id="epoch-1",
            source_object_id=head.source_object_id,
            sha256=head.sha256,
            original_size=head.original_size,
            record_count=head.record_count,
            header_fingerprint=head.header_fingerprint,
            prefix_sha256=head.sha256,
            accepted_observation_id=head.observation_id,
            accepted_observation_count=head.observation_count,
        )

    def test_exact_v105_malformed_event_object_verifies_only_with_allowlist(self) -> None:
        from collector_csv_contracts import (
            COLLECTOR_EVENTS_SOURCE_CONTRACT,
            COLLECTOR_EVENTS_V1_HEADERS,
        )

        run_id = "LIVE|HFMarketsKE-Live2|20261116_125446_93500228"
        suffix = run_id.rsplit("|", 1)[-1]
        lines = [",".join(COLLECTOR_EVENTS_V1_HEADERS)]
        for ordinal in range(1, 21):
            values = [
                "2026.11.16 11:54:47", "2026.11.14 15:53:19",
                "2026.11.16 09:54:47", "2026.11.16 12:54:47",
                "7200", "158488000", "calculated_only", str(ordinal),
                "TICK_CURSOR_PAUSED_COPY_ERROR" if ordinal == 3 else "COLLECTOR_STARTED",
                "XAUUSD" if ordinal == 3 else "",
                "Rows were preserved" if ordinal == 3 else "",
                suffix, "1", "1794613499938", "1794614399938",
            ]
            if ordinal == 3:
                values[11] = (
                    " but CopyTicks reported an error; continuity is unproven so cursor will not advance"
                )
                values[12] = suffix
                values[13] = "1"
                values[14] = "1794613499938"
                values.append("1794614399938")
            lines.append(",".join(values))
        data = ("\\n".join(lines) + "\\n").encode("utf-8")
        digest = hashlib.sha256(data).hexdigest()
        archive_path = self.archive_root / "known-v105-events.csv.gz"
        archive_path.write_bytes(gzip.compress(data, mtime=0))
        metadata = adapter._ObjectMetadata(
            source_object_id="known-v105-event-object",
            run_id=run_id,
            relative_path="events.csv",
            sha256=digest,
            original_size=len(data),
            archive_path="known-v105-events.csv.gz",
            record_count=20,
            header_fingerprint=header_fingerprint(COLLECTOR_EVENTS_V1_HEADERS),
            chunk_row_count=20,
            chunk_archive_path="known-v105-events.csv.gz",
            chunk_validation_status="valid",
        )

        with patch.object(adapter, "KNOWN_V105_MALFORMED_EVENT_SHA256", digest):
            verified = adapter._parse_tick_csv(
                archive_path, metadata, suffix,
                allow_incomplete_tail=False,
                ends_with_line_terminator=True,
                contract=COLLECTOR_EVENTS_SOURCE_CONTRACT,
                allow_known_malformed_event_row=True,
            )
        self.assertEqual(verified.record_count, 20)
        self.assertEqual(verified.observed_row_count, 20)

        with patch.object(adapter, "KNOWN_V105_MALFORMED_EVENT_SHA256", "0" * 64):
            with self.assertRaises(adapter.CatalogueIntegrityError):
                adapter._parse_tick_csv(
                    archive_path, metadata, suffix,
                    allow_incomplete_tail=False,
                    ends_with_line_terminator=True,
                    contract=COLLECTOR_EVENTS_SOURCE_CONTRACT,
                    allow_known_malformed_event_row=True,
                )

    def test_catalogue_run_source_path_is_bound_to_run_id(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        bundle = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertTrue(bundle.snapshot.head.archive_verified)

        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE runs SET source_path=? WHERE run_id=?",
                (
                    str(
                        self.root / "JollaResearch" / "HFM" / "LIVE"
                        / "HFMarketsKE-Live2" / "different-run"
                    ),
                    RUN_ID,
                ),
            )

        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "RUN_SOURCE_PATH_IDENTITY_MISMATCH")

    def test_run_local_auxiliary_names_resolve_to_exact_families(self) -> None:
        cases = (
            ("manifest.csv", MANIFEST_HISTORY_SOURCE_NAMESPACE),
            ("clock_samples.csv", CLOCK_SAMPLE_SOURCE_NAMESPACE),
            ("bars_XAUUSD_PERIOD_H1_20261207.csv", COMPLETED_BAR_SOURCE_NAMESPACE),
            ("forming_bars.csv", FORMING_BAR_SAMPLE_SOURCE_NAMESPACE),
            ("sessions.csv", SESSIONS_SOURCE_NAMESPACE),
            ("symbols.csv", SYMBOL_SPECIFICATION_SOURCE_NAMESPACE),
        )
        for relative_path, expected_namespace in cases:
            with self.subTest(relative_path=relative_path):
                namespace = adapter._inventory_source_namespace(relative_path)
                self.assertEqual(namespace, expected_namespace)
                key = SourcePathKey(namespace, RUN_ID, relative_path)
                self.assertEqual(adapter._validate_key(key), SOURCE_RUN_ID)

    def test_run_local_inventory_prioritizes_manifest_then_clock(self) -> None:
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.executemany(
                """
                INSERT INTO source_path_heads
                (run_id, relative_path, head_sha256, head_source_object_id,
                 head_size, observation_count)
                VALUES (?, ?, ?, ?, 10, 1)
                """,
                (
                    (RUN_ID, "ticks_XAUUSD_20261117_1000.csv", "a" * 64, "tick-object"),
                    (RUN_ID, "clock_samples.csv", "b" * 64, "clock-object"),
                    (RUN_ID, "manifest.csv", "c" * 64, "manifest-object"),
                ),
            )

        page = adapter.read_source_path_inventory_page(self.catalogue_path)
        self.assertEqual(
            [key.source_relative_path for key in page.keys],
            ["manifest.csv", "clock_samples.csv", "ticks_XAUUSD_20261117_1000.csv"],
        )

    def test_baseline_is_verified_and_sqlite_is_unchanged(self) -> None:
        data = self._first_data()
        self._add_revision(data, "FIRST_SEEN", None)
        before = self.catalogue_path.read_bytes()
        bundle = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        after = self.catalogue_path.read_bytes()
        self.assertEqual(before, after)
        self.assertEqual(bundle.snapshot.head.record_count, 1)
        self.assertTrue(bundle.snapshot.head.archive_verified)
        self.assertEqual(bundle.snapshot.observations[0].header_fingerprint, header_fingerprint(HEADERS))
        self.assertEqual(bundle.accepted_prefix_sha256, hashlib.sha256(data).hexdigest())
        self.assertIsNone(bundle.exact_prefix_matches_checkpoint)
        verified = bundle.verified_tick_source
        self.assertEqual(verified.archive_root, str(self.archive_root.resolve()))
        self.assertEqual(verified.source_object_id, bundle.snapshot.head.source_object_id)
        self.assertEqual(verified.sha256, hashlib.sha256(data).hexdigest())
        self.assertEqual(verified.original_size, len(data))
        self.assertEqual(verified.complete_record_count, 1)
        self.assertEqual(verified.observed_record_count, 1)
        self.assertEqual(verified.header_fingerprint, header_fingerprint(HEADERS))
        self.assertTrue(verified.ends_with_line_terminator)
        self.assertEqual(verified.catalogued_collector_version, "1.06")

    def test_supported_v105_catalogued_version_is_carried_on_verified_source(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE runs SET collector_version='1.05' WHERE run_id=?",
                (RUN_ID,),
            )
        bundle = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(bundle.verified_tick_source.catalogued_collector_version, "1.05")

    def test_unsupported_or_missing_catalogued_collector_version_is_integrity_failure(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        for version in ("1.99", None):
            with self.subTest(version=version):
                with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
                    db.execute(
                        "UPDATE runs SET collector_version=? WHERE run_id=?",
                        (version, RUN_ID),
                    )
                with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
                    adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
                self.assertEqual(caught.exception.reason_code, "RUN_COLLECTOR_VERSION_UNSUPPORTED")

    def test_global_observation_id_gaps_are_valid(self) -> None:
        data = self._first_data()
        first_id, _, _, _ = self._add_revision(data, "FIRST_SEEN", None)
        second_data = data + (",".join(sample_row(2)) + "\n").encode()
        second_id, _, _, _ = self._add_revision(
            second_data, "APPEND_ONLY", hashlib.sha256(data).hexdigest(), record_id_gap=True
        )
        self.assertGreater(second_id, first_id + 1)
        bundle = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual([x.observation_id for x in bundle.snapshot.observations], [first_id, second_id])
        self.assertEqual(bundle.snapshot.head.observation_count, 2)

    def test_generation_mismatch_is_integrity_failure(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE source_path_heads SET observation_count=4 WHERE run_id=? AND relative_path=?",
                (RUN_ID, RELATIVE),
            )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "OBSERVATION_GENERATION_MISMATCH")

    def test_head_last_observation_mismatch_is_integrity_failure(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE source_path_heads SET head_sha256=? WHERE run_id=? AND relative_path=?",
                ("f" * 64, RUN_ID, RELATIVE),
            )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "HEAD_HISTORY_MISMATCH")

    def test_missing_head_can_be_quarantined_without_fabricated_identity(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute("DELETE FROM source_path_heads WHERE run_id=? AND relative_path=?", (RUN_ID, RELATIVE))
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "OBSERVED_HEAD_MISSING_OR_DUPLICATE")

        state = duckdb.connect(str(self.root / "quarantine.duckdb"))
        try:
            initialize_state(state)
            result = apply_catalogue_failure(
                state,
                KEY,
                decision_id="missing-head",
                reason_code=caught.exception.reason_code,
                detail=caught.exception.detail,
                observed_observation_id=caught.exception.observed_observation_id,
                source_object_id=caught.exception.source_object_id,
                observed_relationship=caught.exception.observed_relationship,
            )
            self.assertEqual(result.action, AdmissionAction.QUARANTINE)
            event = state.execute(
                "SELECT observed_observation_id, source_object_id FROM source_admission_events"
            ).fetchone()
            self.assertEqual(event, (None, None))
            control = state.execute(
                "SELECT state, last_observed_observation_id FROM source_path_control"
            ).fetchone()
            self.assertEqual(control, ("QUARANTINED", 0))
        finally:
            state.close()

    def test_accepted_cursor_returns_only_suffix_and_checks_exact_prefix(self) -> None:
        first_data = self._first_data()
        self._add_revision(first_data, "FIRST_SEEN", None)
        initial = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(initial)

        second_data = first_data + (",".join(sample_row(2)) + "\n").encode()
        self._add_revision(second_data, "APPEND_ONLY", checkpoint.sha256)
        bundle = adapter.build_path_snapshot(
            self.catalogue_path, self.archive_root, KEY, checkpoint
        )
        self.assertEqual(len(bundle.snapshot.observations), 1)
        self.assertGreater(bundle.snapshot.observations[0].observation_id, checkpoint.accepted_observation_id)
        self.assertTrue(bundle.exact_prefix_matches_checkpoint)
        self.assertEqual(bundle.accepted_prefix_sha256, bundle.snapshot.head.sha256)
        self.assertEqual(bundle.snapshot.head.record_count, 2)

    def test_unchanged_accepted_head_is_a_verified_noop_snapshot(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        initial = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(initial)
        bundle = adapter.build_path_snapshot(
            self.catalogue_path, self.archive_root, KEY, checkpoint
        )
        self.assertEqual(bundle.snapshot.observations, ())
        self.assertTrue(bundle.snapshot.head.archive_verified)
        self.assertTrue(bundle.exact_prefix_matches_checkpoint)
        decision = evaluate_source_path(
            bundle.snapshot,
            checkpoint,
            exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
        )
        self.assertEqual(decision.action, AdmissionAction.NOOP)

    def test_catalogue_append_label_cannot_hide_prefix_mismatch(self) -> None:
        first = self._first_data()
        self._add_revision(first, "FIRST_SEEN", None)
        initial = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(initial)
        replaced_first_row = sample_row(1)
        replaced_first_row[7] = "4100.00"
        non_append = csv_bytes([replaced_first_row, sample_row(2)])
        self._add_revision(
            non_append, "APPEND_ONLY", checkpoint.sha256
        )
        bundle = adapter.build_path_snapshot(
            self.catalogue_path, self.archive_root, KEY, checkpoint
        )
        self.assertFalse(bundle.exact_prefix_matches_checkpoint)
        decision = evaluate_source_path(
            bundle.snapshot,
            checkpoint,
            exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
        )
        self.assertEqual(decision.action, AdmissionAction.QUARANTINE)
        self.assertEqual(decision.reason_code, "ACCEPTED_PREFIX_MISMATCH")

    def test_missing_chunk_metadata_is_an_integrity_failure(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute("DELETE FROM chunks WHERE run_id=?", (RUN_ID,))
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CHUNK_METADATA_MISSING")

    def test_incomplete_final_append_row_is_deferred_not_quarantined(self) -> None:
        initial_data = self._first_data()
        self._add_revision(initial_data, "FIRST_SEEN", None)
        initial = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(initial)

        partial_data = initial_data + b"XAUUSD,run-1,1"
        self._add_revision(
            partial_data,
            "APPEND_ONLY",
            checkpoint.sha256,
            stored_record_count=2,
        )
        bundle = adapter.build_path_snapshot(
            self.catalogue_path, self.archive_root, KEY, checkpoint
        )
        self.assertEqual(bundle.snapshot.head.record_count, checkpoint.record_count)
        self.assertTrue(bundle.exact_prefix_matches_checkpoint)
        self.assertEqual(bundle.snapshot.observations[-1].record_count, checkpoint.record_count)
        decision = evaluate_source_path(
            bundle.snapshot,
            checkpoint,
            exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
        )
        self.assertEqual(decision.action, AdmissionAction.DEFER)
        self.assertEqual(decision.reason_code, "APPEND_SUFFIX_NOT_COMPLETE_YET")

    def test_partial_final_record_can_be_completed_by_later_append(self) -> None:
        initial_data = self._first_data()
        self._add_revision(initial_data, "FIRST_SEEN", None)
        initial = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(initial)

        partial_data = initial_data + b"XAUUSD,run-1,1"
        partial_hash = hashlib.sha256(partial_data).hexdigest()
        self._add_revision(
            partial_data,
            "APPEND_ONLY",
            checkpoint.sha256,
            stored_record_count=2,
        )
        completed_data = partial_data + (
            ",2,2026.11.17 10:00:00,1794909600002,3,4000.00,4000.10\n"
        ).encode()
        self._add_revision(
            completed_data,
            "APPEND_ONLY",
            partial_hash,
            stored_record_count=2,
        )
        bundle = adapter.build_path_snapshot(
            self.catalogue_path, self.archive_root, KEY, checkpoint
        )
        self.assertTrue(bundle.exact_prefix_matches_checkpoint)
        self.assertEqual(bundle.snapshot.head.record_count, 2)
        self.assertEqual([item.record_count for item in bundle.snapshot.observations], [1, 2])
        decision = evaluate_source_path(
            bundle.snapshot,
            checkpoint,
            exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
        )
        self.assertEqual(decision.action, AdmissionAction.APPEND)

    def test_blank_logical_tick_record_is_rejected(self) -> None:
        malformed = self._first_data() + b"\n"
        self._add_revision(
            malformed,
            "FIRST_SEEN",
            None,
            stored_record_count=2,
        )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CSV_ROW_SHAPE_INVALID")

    def test_unterminated_quoted_final_append_record_is_deferred(self) -> None:
        initial_data = self._first_data()
        self._add_revision(initial_data, "FIRST_SEEN", None)
        initial = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(initial)

        partial_data = initial_data + (
            'XAUUSD,run-1,1,2,2026.11.17 10:00:00,1794909600002,3,4000.00,"4000.10'
        ).encode()
        self._add_revision(
            partial_data,
            "APPEND_ONLY",
            checkpoint.sha256,
            stored_record_count=2,
        )
        bundle = adapter.build_path_snapshot(
            self.catalogue_path, self.archive_root, KEY, checkpoint
        )
        self.assertTrue(bundle.exact_prefix_matches_checkpoint)
        self.assertEqual(bundle.snapshot.head.record_count, checkpoint.record_count)

        decision = evaluate_source_path(
            bundle.snapshot,
            checkpoint,
            exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
        )
        self.assertEqual(decision.action, AdmissionAction.DEFER)
        self.assertEqual(decision.reason_code, "APPEND_SUFFIX_NOT_COMPLETE_YET")

    def test_newline_terminated_unterminated_quoted_record_is_rejected(self) -> None:
        malformed = self._first_data() + (
            'XAUUSD,run-1,1,2,2026.11.17 10:00:00,1794909600002,3,4000.00,"4000.10\n'
        ).encode()
        self._add_revision(
            malformed,
            "FIRST_SEEN",
            None,
            stored_record_count=2,
        )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CSV_PARSE_OR_GZIP_FAILURE")

    def test_malformed_quote_before_eof_is_not_deferred(self) -> None:
        malformed = self._first_data() + (
            'XAUUSD,run-1,1,2,2026.11.17 10:00:00,1794909600002,3,4000.00,"4000.10"tail'
        ).encode()
        self._add_revision(
            malformed,
            "FIRST_SEEN",
            None,
            stored_record_count=2,
        )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CSV_PARSE_OR_GZIP_FAILURE")

    def test_newline_terminated_short_csv_row_is_not_an_incomplete_append_tail(self) -> None:
        malformed = self._first_data() + b"XAUUSD,run-1,1\n"
        self._add_revision(
            malformed,
            "FIRST_SEEN",
            None,
            stored_record_count=2,
        )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CSV_ROW_SHAPE_INVALID")

    def test_accepted_cursor_missing_on_path_fails_closed(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        initial = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(initial)
        wrong = AcceptedCheckpoint(
            **{
                **checkpoint.__dict__,
                "accepted_observation_id": checkpoint.accepted_observation_id + 99,
            }
        )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY, wrong)
        self.assertEqual(caught.exception.reason_code, "ACCEPTED_OBSERVATION_CURSOR_MISSING")

    def test_gzip_crc_trailer_corruption_is_rejected(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            archive_rel = db.execute(
                "SELECT archive_path FROM source_objects WHERE run_id=?",
                (RUN_ID,),
            ).fetchone()[0]
        archive = self.archive_root / archive_rel
        raw = bytearray(archive.read_bytes())
        raw[-8] ^= 0x01
        archive.write_bytes(raw)
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "ARCHIVE_GZIP_CORRUPT")

    def test_source_object_record_count_mismatch_is_rejected(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE source_objects SET record_count=99 WHERE run_id=?",
                (RUN_ID,),
            )
            db.execute(
                "UPDATE chunks SET row_count=1 WHERE run_id=?",
                (RUN_ID,),
            )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "SOURCE_OBJECT_RECORD_COUNT_MISMATCH")

    def test_corrupt_gzip_is_integrity_failure(self) -> None:
        data = self._first_data()
        _, _, digest, _ = self._add_revision(data, "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            archive_path = db.execute(
                "SELECT archive_path FROM source_objects WHERE sha256=?", (digest,)
            ).fetchone()[0]
        target = self.archive_root / archive_path
        target.write_bytes(b"not a gzip")
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertIn(caught.exception.reason_code, {"ARCHIVE_GZIP_CORRUPT", "ARCHIVE_CONTENT_MISMATCH"})

    def test_wrong_symbol_in_archived_csv_is_rejected(self) -> None:
        bad = sample_row(1)
        bad[0] = "XAUUSD247"
        self._add_revision(csv_bytes([bad]), "FIRST_SEEN", None)
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CSV_SYMBOL_MISMATCH")

    def test_nullable_header_fingerprint_is_derived_and_checked(self) -> None:
        data = self._first_data()
        _, _, digest, _ = self._add_revision(data, "FIRST_SEEN", None)
        bundle = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(bundle.snapshot.head.header_fingerprint, header_fingerprint(HEADERS))
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE source_objects SET header_fingerprint=? WHERE sha256=?",
                ("0" * 64, digest),
            )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "SOURCE_OBJECT_HEADER_FINGERPRINT_MISMATCH")

    def test_archive_symlink_is_rejected(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            archive_rel = db.execute(
                "SELECT archive_path FROM source_objects WHERE run_id=?",
                (RUN_ID,),
            ).fetchone()[0]
        target = self.archive_root / archive_rel
        real_target = self.root / "outside.gz"
        real_target.write_bytes(target.read_bytes())
        target.unlink()
        target.symlink_to(real_target)
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "ARCHIVE_PATH_UNSAFE")

    def test_source_object_identity_mismatch_is_rejected(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE source_objects SET run_id=? WHERE run_id=?",
                ("LIVE|HFMarketsKE-Live2|forged-run", RUN_ID),
            )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "SOURCE_OBJECT_IDENTITY_MISMATCH")

    def test_catalogue_row_count_mismatch_is_rejected(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE chunks SET row_count=99 WHERE run_id=?",
                (RUN_ID,),
            )
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CHUNK_RECORD_COUNT_MISMATCH")

    def test_archive_path_traversal_is_rejected(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            db.execute(
                "UPDATE source_objects SET archive_path=? WHERE run_id=?",
                ("../../outside.gz", RUN_ID),
            )
            db.execute(
                "UPDATE chunks SET archive_path=? WHERE run_id=?",
                ("../../outside.gz", RUN_ID),
            )
        with self.assertRaises(adapter.CatalogueIntegrityError):
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)

    def test_missing_accepted_archive_blocks_append_but_not_reconciliation_snapshot(self) -> None:
        first = self._first_data()
        self._add_revision(first, "FIRST_SEEN", None)
        baseline = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        checkpoint = self._checkpoint(baseline)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            archive_rel = db.execute(
                "SELECT archive_path FROM source_objects WHERE source_object_id=?",
                (checkpoint.source_object_id,),
            ).fetchone()[0]
        (self.archive_root / archive_rel).unlink()

        second = first + (",".join(sample_row(2)) + "\n").encode()
        self._add_revision(second, "APPEND_ONLY", checkpoint.sha256)
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(
                self.catalogue_path, self.archive_root, KEY, checkpoint
            )
        self.assertEqual(caught.exception.reason_code, "ARCHIVE_MISSING")

        reconciled = adapter.build_path_snapshot(
            self.catalogue_path,
            self.archive_root,
            KEY,
            checkpoint,
            reconciliation=True,
        )
        self.assertTrue(reconciled.snapshot.head.archive_verified)
        self.assertFalse(reconciled.snapshot.observations[0].archive_verified)

    def test_reconciliation_does_not_require_old_archive_to_exist(self) -> None:
        first = self._first_data()
        first_id, _, _, _ = self._add_revision(first, "FIRST_SEEN", None)
        second = first + (",".join(sample_row(2)) + "\n").encode()
        second_id, _, _, _ = self._add_revision(second, "APPEND_ONLY", hashlib.sha256(first).hexdigest())
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as db, db:
            first_archive = db.execute(
                "SELECT archive_path FROM source_objects WHERE sha256=?",
                (hashlib.sha256(first).hexdigest(),),
            ).fetchone()[0]
        (self.archive_root / first_archive).unlink()

        bundle = adapter.build_path_snapshot(
            self.catalogue_path, self.archive_root, KEY, reconciliation=True
        )
        self.assertEqual(
            [item.observation_id for item in bundle.snapshot.observations],
            [first_id, second_id],
        )
        self.assertFalse(bundle.snapshot.observations[0].archive_verified)
        self.assertTrue(bundle.snapshot.observations[-1].archive_verified)
        self.assertEqual(bundle.snapshot.head.record_count, 2)

    def test_read_transaction_is_closed_before_archive_verification(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        first = self._first_data()
        first_hash = hashlib.sha256(first).hexdigest()
        second = first + (",".join(sample_row(2)) + "\n").encode()
        original = adapter._verify_object
        writer_completed: list[bool] = []

        def verify_then_write(
            root,
            metadata,
            source_run_id,
            cache,
            contract=adapter.TICK_SOURCE_CONTRACT,
        ):
            self._add_revision(second, "APPEND_ONLY", first_hash)
            writer_completed.append(True)
            return original(root, metadata, source_run_id, cache, contract)

        with patch.object(adapter, "_verify_object", side_effect=verify_then_write):
            bundle = adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(writer_completed, [True])
        self.assertEqual(bundle.snapshot.head.observation_count, 1)
        with contextlib.closing(sqlite3.connect(self.catalogue_path)) as reader, reader:
            current_generation = reader.execute(
                "SELECT observation_count FROM source_path_heads WHERE run_id=? AND relative_path=?",
                (RUN_ID, RELATIVE),
            ).fetchone()[0]
        self.assertEqual(current_generation, 2)

    def test_transient_exclusive_lock_does_not_create_catalogue_quarantine(self) -> None:
        self._add_revision(self._first_data(), "FIRST_SEEN", None)
        locker = sqlite3.connect(self.catalogue_path, timeout=0.1)
        try:
            locker.execute("BEGIN EXCLUSIVE")
            with self.assertRaises(adapter.CatalogueUnavailableError):
                adapter.build_path_snapshot(
                    self.catalogue_path, self.archive_root, KEY, timeout=0.01
                )
        finally:
            locker.rollback()
            locker.close()

    def test_csv_run_id_must_match_catalogued_run(self) -> None:
        row = sample_row(1)
        row[1] = "other-run"
        self._add_revision(csv_bytes([row]), "FIRST_SEEN", None)
        with self.assertRaises(adapter.CatalogueIntegrityError) as caught:
            adapter.build_path_snapshot(self.catalogue_path, self.archive_root, KEY)
        self.assertEqual(caught.exception.reason_code, "CSV_RUN_ID_MISMATCH")


if __name__ == "__main__":
    unittest.main()
