from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import archive_catalogue as catalogue
import catalogue_snapshot as csv_inventory
import normalized_store_schema as store_schema
from collector_csv_contracts import CLOCK_SAMPLE_SOURCE_NAMESPACE
from source_admission import (
    AcceptedCheckpoint,
    AdmissionAction,
    FactWriteResult,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
    SourcePathKey,
    VerifiedTickSource,
    apply_snapshot,
    initialize_state,
    read_source_path_state,
)


RUN_ID = "LIVE|HFMarketsKE-Live2|run-1"
RUN_ROOT = "JollaResearch/HFM/LIVE/HFMarketsKE-Live2/run-1"


class CsvInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-m11-csv-inventory-")
        self.root = Path(self.temp.name)
        self.catalogue_path = self.root / "index.sqlite3"
        db = catalogue.connect_catalogue(self.catalogue_path)
        try:
            self._insert_run(
                db, RUN_ID, "LIVE", "HFMarketsKE-Live2"
            )
            self._insert_run(
                db, "DEMO|HFMarketsKE-Live2|demo-run", "DEMO", "HFMarketsKE-Live2"
            )
            self._insert_run(
                db, "LIVE|OtherServer|other-run", "LIVE", "OtherServer"
            )
            for relative in (
                f"{RUN_ROOT}/ticks_XAUUSD_20261120_1000.csv",
                f"{RUN_ROOT}/quote_snapshots.csv",
                f"{RUN_ROOT}/clock_samples.csv",
                f"{RUN_ROOT}/manifest.csv",
            ):
                self._insert_head(db, RUN_ID, relative)
            self._insert_head(
                db,
                "DEMO|HFMarketsKE-Live2|demo-run",
                "unsupported-demo.csv",
            )
            self._insert_head(
                db,
                "LIVE|OtherServer|other-run",
                "unsupported-other-server.csv",
            )
            db.commit()
        finally:
            db.close()

    def tearDown(self) -> None:
        self.temp.cleanup()

    @staticmethod
    def _insert_run(db, run_id: str, mode: str, server: str) -> None:
        db.execute(
            """
            INSERT INTO runs
                (run_id, source_path, account_mode, server,
                 first_seen_utc, last_ingested_utc)
            VALUES (?, ?, ?, ?, '2026-11-20T00:00:00Z', '2026-11-20T00:00:00Z')
            """,
            (run_id, "/synthetic/catalogue-fixture", mode, server),
        )

    @staticmethod
    def _insert_head(db, run_id: str, relative_path: str) -> None:
        digest = hashlib.sha256(
            (run_id + "|" + relative_path).encode("utf-8")
        ).hexdigest()
        db.execute(
            """
            INSERT INTO source_path_heads
                (run_id, relative_path, head_sha256, head_source_object_id,
                 head_size, updated_utc, observation_count)
            VALUES (?, ?, ?, ?, 10, '2026-11-20T00:00:00Z', 1)
            """,
            (run_id, relative_path, digest, "synthetic-" + digest[:12]),
        )

    def test_inventory_is_bounded_keyset_paged_and_manifest_precedes_clock(self) -> None:
        before = self.catalogue_path.read_bytes()
        first = csv_inventory.read_source_path_inventory_page(
            self.catalogue_path, limit=2
        )
        self.assertEqual(
            [item.source_relative_path.rsplit("/", 1)[-1] for item in first.keys],
            ["manifest.csv", "clock_samples.csv"],
        )
        self.assertTrue(first.has_more)
        self.assertIsNotNone(first.next_cursor)

        second = csv_inventory.read_source_path_inventory_page(
            self.catalogue_path, after=first.next_cursor, limit=2
        )
        self.assertEqual(
            [item.source_relative_path.rsplit("/", 1)[-1] for item in second.keys],
            ["quote_snapshots.csv", "ticks_XAUUSD_20261120_1000.csv"],
        )
        self.assertFalse(second.has_more)
        self.assertIsNone(second.next_cursor)
        self.assertEqual(
            len({item for item in first.keys + second.keys}),
            4,
        )
        self.assertEqual(self.catalogue_path.read_bytes(), before)

    def test_inventory_excludes_other_account_modes_and_servers(self) -> None:
        page = csv_inventory.read_source_path_inventory_page(
            self.catalogue_path, limit=16
        )
        self.assertEqual(len(page.keys), 4)
        self.assertTrue(all(key.run_id == RUN_ID for key in page.keys))

    def test_inventory_rejects_unregistered_paths_in_exact_run_scope(self) -> None:
        db = catalogue.connect_catalogue(self.catalogue_path)
        try:
            self._insert_head(db, RUN_ID, f"{RUN_ROOT}/unknown.csv")
            db.commit()
        finally:
            db.close()
        with self.assertRaises(csv_inventory.CatalogueIntegrityError):
            csv_inventory.read_source_path_inventory_page(
                self.catalogue_path, limit=16
            )

    def test_inventory_refuses_unbounded_or_invalid_page_sizes(self) -> None:
        for limit in (0, -1, 513, True):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    csv_inventory.read_source_path_inventory_page(
                        self.catalogue_path, limit=limit
                    )


class AdmissionStateReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = duckdb.connect(":memory:")
        initialize_state(self.db)
        self.key = SourcePathKey(
            "hfm-mt5-ticks-v1",
            RUN_ID,
            f"{RUN_ROOT}/ticks_XAUUSD_20261120_1000.csv",
        )

    def tearDown(self) -> None:
        self.db.close()

    def _accepted_snapshot(self):
        payload = b"synthetic-source-object"
        digest = hashlib.sha256(payload).hexdigest()
        object_id = "synthetic-" + digest[:16]
        revision = ObservedRevision(
            observation_id=1,
            relationship="FIRST_SEEN",
            source_object_id=object_id,
            sha256=digest,
            original_size=len(payload),
            record_count=0,
            header_fingerprint="synthetic-header-v1",
            previous_sha256=None,
            archive_verified=True,
        )
        head = ObservedHead(
            observation_id=1,
            observation_count=1,
            source_object_id=object_id,
            sha256=digest,
            original_size=len(payload),
            record_count=0,
            header_fingerprint="synthetic-header-v1",
            archive_verified=True,
        )
        snapshot = PathSnapshot(
            account_mode="LIVE",
            server="HFMarketsKE-Live2",
            symbol="XAUUSD",
            observations=(revision,),
            head=head,
        )
        verified = VerifiedTickSource(
            archive_root="/tmp/xauusd-m11-synthetic",
            archive_relative_path=f"objects/{digest}.csv.gz",
            source_object_id=object_id,
            sha256=digest,
            original_size=len(payload),
            complete_record_count=0,
            observed_record_count=0,
            header_fingerprint="synthetic-header-v1",
            ends_with_line_terminator=True,
        )

        def writer(db, context):
            count = context.expected_occurrence_count
            start = context.expected_ordinal_start if count else None
            end = context.expected_ordinal_end if count else None
            return FactWriteResult(
                source_epoch_id=context.source_epoch_id,
                source_object_id=context.verified_source.source_object_id,
                source_sha256=context.verified_source.sha256,
                original_size=context.verified_source.original_size,
                header_fingerprint=context.verified_source.header_fingerprint,
                complete_record_count=context.verified_source.complete_record_count,
                committed_ordinal_start=start,
                committed_ordinal_end=end,
                occurrence_count=count,
                accepted_count=count,
                degraded_count=0,
                rejected_count=0,
                fact_count=count,
            )

        return snapshot, verified, writer, digest

    def test_unseen_and_active_source_state_are_public_read_only_views(self) -> None:
        unseen = read_source_path_state(self.db, self.key)
        self.assertEqual(unseen.state, "UNSEEN")
        self.assertIsNone(unseen.checkpoint)

        snapshot, verified, writer, digest = self._accepted_snapshot()
        result = apply_snapshot(
            self.db,
            self.key,
            snapshot,
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest,
            decision_id="m11-active-state-baseline",
            source_epoch_id="m11-active-state-epoch",
            verified_source=verified,
            write_facts=writer,
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)

        active = read_source_path_state(self.db, self.key)
        self.assertEqual(active.state, "ACTIVE")
        self.assertEqual(active.active_source_epoch_id, "m11-active-state-epoch")
        self.assertIsNone(active.active_quarantine_event_id)
        self.assertIsInstance(active.checkpoint, AcceptedCheckpoint)
        self.assertEqual(active.checkpoint.sha256, digest)
        self.assertEqual(active.last_observed_observation_id, 1)

    def test_integrity_quarantine_supports_non_tick_csv_families(self) -> None:
        clock_key = SourcePathKey(
            CLOCK_SAMPLE_SOURCE_NAMESPACE,
            RUN_ID,
            f"{RUN_ROOT}/clock_samples.csv",
        )
        result = csv_inventory.apply_catalogue_integrity_failure(
            self.db,
            clock_key,
            error=csv_inventory.CatalogueIntegrityError(
                "CATALOGUE_SCHEMA_INVALID",
                "synthetic catalogue schema integrity failure",
            ),
            decision_id="m11-clock-catalogue-integrity",
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)

        state = read_source_path_state(self.db, clock_key)
        self.assertEqual(state.state, "QUARANTINED")
        self.assertIsNone(state.active_source_epoch_id)
        self.assertEqual(
            state.active_quarantine_event_id,
            result.quarantine_event_id,
        )
        self.assertIsNone(state.checkpoint)

    def test_transient_catalogue_unavailability_cannot_quarantine(self) -> None:
        clock_key = SourcePathKey(
            CLOCK_SAMPLE_SOURCE_NAMESPACE,
            RUN_ID,
            f"{RUN_ROOT}/clock_samples.csv",
        )
        with self.assertRaises(TypeError):
            csv_inventory.apply_catalogue_integrity_failure(
                self.db,
                clock_key,
                error=csv_inventory.CatalogueUnavailableError(
                    "synthetic transient database lock"
                ),
                decision_id="m11-transient-must-retry",
            )
        state = read_source_path_state(self.db, clock_key)
        self.assertEqual(state.state, "UNSEEN")
        self.assertIsNone(state.active_quarantine_event_id)

    def test_integrity_quarantine_rejects_unregistered_csv_paths(self) -> None:
        unsupported = SourcePathKey(
            CLOCK_SAMPLE_SOURCE_NAMESPACE,
            RUN_ID,
            f"{RUN_ROOT}/not-a-clock-file.csv",
        )
        result = csv_inventory.apply_catalogue_integrity_failure(
            self.db,
            unsupported,
            error=csv_inventory.CatalogueIntegrityError(
                "SOURCE_PATH_NOT_ALLOWED", "synthetic unsupported path"
            ),
            decision_id="m11-unsupported-catalogue-failure",
        )
        self.assertEqual(result.action, AdmissionAction.REJECTED_SCOPE)


class NormalizedStoreSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = duckdb.connect(":memory:")

    def tearDown(self) -> None:
        self.db.close()

    def test_constraint_signature_ignores_only_duckdb_catalog_position(self) -> None:
        fields = store_schema._SCHEMA_CONSTRAINT_FIELDS + ("is_deferred",)
        source = (
            "main",
            "child",
            4,
            "FOREIGN KEY",
            "FOREIGN KEY (parent_id) REFERENCES parent(id)",
            None,
            [1],
            ["parent_id"],
            "child_parent_id_fkey",
            "parent",
            ["id"],
            False,
        )
        restored = list(source)
        restored[fields.index("constraint_index")] = 19
        self.assertEqual(
            store_schema._semantic_constraint_rows([source], fields),
            store_schema._semantic_constraint_rows([tuple(restored)], fields),
        )

        # Every semantic field remains part of the signature, including
        # deferred status, names, expressions, affected columns and FK target.
        mutations = {
            "schema_name": "other",
            "table_name": "other_child",
            "constraint_type": "UNIQUE",
            "constraint_text": "UNIQUE(parent_id)",
            "expression": "parent_id IS NOT NULL",
            "constraint_column_indexes": [2],
            "constraint_column_names": ["other_parent_id"],
            "constraint_name": "different_constraint_name",
            "referenced_table": "other_parent",
            "referenced_column_names": ["other_id"],
            "is_deferred": True,
        }
        for field, changed_value in mutations.items():
            with self.subTest(field=field):
                changed = list(source)
                changed[fields.index(field)] = changed_value
                self.assertNotEqual(
                    store_schema._semantic_constraint_rows([source], fields),
                    store_schema._semantic_constraint_rows([tuple(changed)], fields),
                )

        # Duplicate metadata rows remain significant rather than collapsing
        # into a set.
        self.assertEqual(
            len(store_schema._semantic_constraint_rows([source, source], fields)),
            2,
        )

    def test_preflight_requires_explicit_initialization_and_all_tables(self) -> None:
        with self.assertRaises(store_schema.NormalizedStoreSchemaError):
            store_schema.preflight_normalized_store(self.db)

        first = store_schema.initialize_normalized_store(self.db)
        second = store_schema.initialize_normalized_store(self.db)
        checked = store_schema.preflight_normalized_store(self.db)
        self.assertEqual(first.schema_version, store_schema.SCHEMA_VERSION)
        self.assertEqual(second, first)
        self.assertEqual(checked, first)
        self.assertEqual(first.table_count, len(store_schema.REQUIRED_TABLES) + 1)

    def test_preflight_rejects_missing_projection_table(self) -> None:
        store_schema.initialize_normalized_store(self.db)
        self.db.execute("DROP TABLE clock_samples")
        with self.assertRaisesRegex(
            store_schema.NormalizedStoreSchemaError,
            "clock_samples",
        ):
            store_schema.preflight_normalized_store(self.db)

    def test_preflight_rejects_changed_required_table_columns(self) -> None:
        store_schema.initialize_normalized_store(self.db)
        self.db.execute("ALTER TABLE clock_samples DROP COLUMN terminal_connected")
        with self.assertRaisesRegex(
            store_schema.NormalizedStoreSchemaError,
            "fingerprint",
        ):
            store_schema.preflight_normalized_store(self.db)

    def test_preflight_rejects_removed_primary_key_with_identical_columns(self) -> None:
        store_schema.initialize_normalized_store(self.db)
        before = self.db.execute(
            """
            SELECT table_name, column_name, data_type, ordinal_position, is_nullable
            FROM information_schema.columns
            WHERE table_schema='main' AND table_name='normalized_store_schema'
            ORDER BY ordinal_position
            """
        ).fetchall()
        marker = self.db.execute(
            """
            SELECT schema_name, schema_version, schema_fingerprint, initialized_at
            FROM normalized_store_schema
            """
        ).fetchone()

        # Rebuild only the independent marker table with identical columns and
        # nullability but without its primary key.
        self.db.execute("DROP TABLE normalized_store_schema")
        self.db.execute(
            """
            CREATE TABLE normalized_store_schema (
                schema_name VARCHAR NOT NULL,
                schema_version INTEGER NOT NULL,
                schema_fingerprint VARCHAR NOT NULL,
                initialized_at TIMESTAMP NOT NULL
            )
            """
        )
        self.db.execute(
            """
            INSERT INTO normalized_store_schema
                (schema_name, schema_version, schema_fingerprint, initialized_at)
            VALUES (?, ?, ?, ?)
            """,
            marker,
        )
        after = self.db.execute(
            """
            SELECT table_name, column_name, data_type, ordinal_position, is_nullable
            FROM information_schema.columns
            WHERE table_schema='main' AND table_name='normalized_store_schema'
            ORDER BY ordinal_position
            """
        ).fetchall()
        self.assertEqual(after, before)
        with self.assertRaisesRegex(
            store_schema.NormalizedStoreSchemaError,
            "fingerprint",
        ):
            store_schema.preflight_normalized_store(self.db)

    def test_preflight_rejects_unknown_schema_version(self) -> None:
        store_schema.initialize_normalized_store(self.db)
        self.db.execute(
            "UPDATE normalized_store_schema SET schema_version=999"
        )
        with self.assertRaisesRegex(
            store_schema.NormalizedStoreSchemaError,
            "incompatible",
        ):
            store_schema.preflight_normalized_store(self.db)

    def test_initializer_refuses_an_unversioned_nonempty_database(self) -> None:
        self.db.execute("CREATE TABLE operator_owned_table (value INTEGER)")
        with self.assertRaisesRegex(
            store_schema.NormalizedStoreSchemaError,
            "unversioned",
        ):
            store_schema.initialize_normalized_store(self.db)
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_name='operator_owned_table' AND table_schema='main'"
            ).fetchone()[0],
            1,
        )

    def test_existing_database_file_guard_refuses_missing_empty_and_symlink_paths(self) -> None:
        with tempfile.TemporaryDirectory(prefix="xauusd-m11-db-guard-") as directory:
            root = Path(directory)
            missing = root / "missing.duckdb"
            with self.assertRaises(store_schema.NormalizedStoreSchemaError):
                store_schema.require_existing_database_file(missing)

            empty = root / "empty.duckdb"
            empty.touch()
            with self.assertRaisesRegex(
                store_schema.NormalizedStoreSchemaError,
                "empty",
            ):
                store_schema.require_existing_database_file(empty)

            target = root / "target.duckdb"
            target.write_bytes(b"synthetic-nonempty-db-placeholder")
            link = root / "link.duckdb"
            link.symlink_to(target)
            with self.assertRaisesRegex(
                store_schema.NormalizedStoreSchemaError,
                "symlink",
            ):
                store_schema.require_existing_database_file(link)


if __name__ == "__main__":
    unittest.main()
