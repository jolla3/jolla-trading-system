from __future__ import annotations

import errno
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
from dataclasses import replace
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent
for item in (str(TOOL_DIR), str(TEST_DIR)):
    if item not in sys.path:
        sys.path.insert(0, item)

import archive_catalogue as catalogue
import json_snapshot_storage as storage
import publish_snapshots as publisher
from test_publish_snapshots import SNAPSHOT_ID, make_packet


class JsonSnapshotStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-json-lineage-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        self.archive_root.mkdir()
        self.catalogue_path = self.archive_root / "index.sqlite3"
        connection = catalogue.connect_catalogue(self.catalogue_path)
        connection.close()
        self.db = duckdb.connect(":memory:")
        storage.initialize_json_snapshot_schema(self.db)
        self.validator = publisher.load_schema_validator(publisher.DEFAULT_SCHEMA_PATH)

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def payload(self, snapshot_id: str = SNAPSHOT_ID, *, bid: float = 4000.0) -> bytes:
        packet = make_packet(snapshot_id)
        packet["quote"]["bid"] = bid
        return json.dumps(packet, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    def register(self, payload: bytes, *, snapshot_id: str | None = None) -> dict:
        packet = publisher._decode_json(payload, "test snapshot")
        connection = catalogue.connect_catalogue(self.catalogue_path)
        try:
            object_id = catalogue.archive_published_snapshot(
                connection,
                self.archive_root,
                snapshot_id=snapshot_id or packet["snapshot_id"],
                payload=payload,
                account_mode="real",
                server="HFMarketsKE-Live2",
                run_id=None,
                schema_version=publisher.SCHEMA_VERSION,
            )
            connection.commit()
            row = connection.execute(
                """
                SELECT snapshot_object_id, snapshot_id, run_id, account_mode, server,
                       sha256, original_size, archive_path, schema_version, published_utc
                FROM snapshot_objects WHERE snapshot_object_id=?
                """,
                (object_id,),
            ).fetchone()
            self.assertIsNotNone(row)
            return dict(zip((
                "snapshot_object_id", "snapshot_id", "run_id", "account_mode", "server",
                "sha256", "original_size", "archive_path", "schema_version", "published_utc",
            ), row, strict=True))
        finally:
            connection.close()

    def build(self, row: dict) -> storage.SnapshotProjection:
        return storage.build_snapshot_projection(
            self.archive_root, row, validate_schema=self.validator
        )

    def write(self, projection: storage.SnapshotProjection, **kwargs):
        self.db.execute("BEGIN TRANSACTION")
        try:
            result = storage.write_snapshot_projection(self.db, projection, **kwargs)
            self.db.execute("COMMIT")
            return result
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    def counts(self) -> tuple[int, int]:
        return (
            self.db.execute("SELECT COUNT(*) FROM snapshot_object_facts").fetchone()[0],
            self.db.execute("SELECT COUNT(*) FROM snapshot_json_occurrences").fetchone()[0],
        )

    def test_catalogue_object_id_and_path_use_uncompressed_payload_sha256(self) -> None:
        payload = self.payload()
        row = self.register(payload)
        digest = hashlib.sha256(payload).hexdigest()
        self.assertEqual(row["sha256"], digest)
        self.assertEqual(row["archive_path"], storage.expected_snapshot_archive_path(digest))
        self.assertEqual(
            row["snapshot_object_id"],
            storage.expected_snapshot_object_id(SNAPSHOT_ID, digest),
        )
        self.assertIsNone(row["run_id"])

    def test_valid_object_creates_one_parent_and_pointer_addressed_children(self) -> None:
        row = self.register(self.payload())
        projection = self.build(row)

        self.assertEqual(projection.parent.snapshot_object_id, row["snapshot_object_id"])
        self.assertEqual(projection.parent.snapshot_sha256, row["sha256"])
        self.assertEqual(projection.parent.symbol, "XAUUSD")
        self.assertEqual(projection.parent.child_count, len(projection.children))
        self.assertEqual(
            sum(child.child_family == "completed_bar" for child in projection.children),
            5 * 64,
        )
        self.assertEqual(
            sum(child.child_family == "forming_bar" for child in projection.children),
            5,
        )

        result = self.write(projection)

        self.assertEqual(result.status, "INSERTED")
        self.assertEqual(self.counts(), (1, len(projection.children)))
        pointer = "/bars/M15/completed_bars/17"
        child = self.db.execute(
            """
            SELECT parent_snapshot_sha256, collection_pointer, array_index,
                   child_family, value_kind, value_json
            FROM snapshot_json_occurrences WHERE json_pointer=?
            """,
            (pointer,),
        ).fetchone()
        self.assertEqual(child[:5], (
            row["sha256"], "/bars/M15/completed_bars", 17, "completed_bar", "OBJECT"
        ))
        self.assertIn('"close":4000.5', child[5])

    def test_exact_object_replay_is_noop_and_does_not_duplicate_children(self) -> None:
        row = self.register(self.payload())
        projection = self.build(row)
        first = self.write(projection)
        second = self.write(projection)
        self.assertEqual(first.status, "INSERTED")
        self.assertEqual(second.status, "NOOP")
        self.assertEqual(self.counts(), (1, len(projection.children)))

    def test_decimal_parse_retains_numeric_precision_in_child_json(self) -> None:
        payload = self.payload()
        # The existing exporter fixture has an empty measurements array. Add
        # one valid measurement, then inject a high-precision JSON decimal token.
        packet = publisher._decode_json(payload, "fixture")
        packet["measurements"] = [{
            "name": "precision_probe",
            "value": 1.0,
            "unit": "ratio",
            "window": "test",
            "formula_id": "precision.probe",
            "formula_version": "1",
            "observed_at": packet["captured_at"],
            "input_refs": [],
            "quality": "valid",
        }]
        raw = json.dumps(packet, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        raw = raw.replace(
            b'"value":1.0',
            b'"value":1.2345678901234567890123456789012345',
            1,
        )
        row = self.register(raw)
        projection = self.build(row)
        child = next(
            item for item in projection.children
            if item.json_pointer == "/measurements/0"
        )
        self.assertIn(
            '"value":1.2345678901234567890123456789012345',
            child.value_json,
        )

    def test_nested_event_arrays_keep_rfc6901_pointer_escaping_and_family(self) -> None:
        packet = make_packet()
        packet["external_context"]["events"] = [{
            "event_id": "evt-1",
            "source": "test",
            "name": "Nested payload",
            "country_or_currency": "USD",
            "scheduled_at": None,
            "published_at": None,
            "retrieved_at": "2026-11-19T00:00:00Z",
            "consensus": None,
            "previous": None,
            "revised_previous": None,
            "actual": {"nested/key~": [1, {"deeper": [2, 3]}]},
            "quality": "scheduled",
        }]
        raw = json.dumps(packet, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        row = self.register(raw)
        projection = self.build(row)
        event = next(
            item for item in projection.children
            if item.json_pointer == "/external_context/events/0"
        )
        nested = next(
            item for item in projection.children
            if item.json_pointer == "/external_context/events/0/actual/nested~1key~0/0"
        )
        deeper = next(
            item for item in projection.children
            if item.json_pointer == "/external_context/events/0/actual/nested~1key~0/1/deeper/0"
        )
        self.assertEqual(event.child_family, "external_event")
        self.assertEqual(nested.child_family, "external_context_nested_value")
        self.assertEqual(nested.collection_pointer, "/external_context/events/0/actual/nested~1key~0")
        self.assertEqual(nested.array_index, 0)
        self.assertEqual(deeper.value_json, "2")
        self.assertEqual(deeper.array_index, 0)

    def test_every_v1_array_family_and_nested_measurement_references_are_preserved(self) -> None:
        packet = make_packet()
        packet["measurements"] = [{
            "name": "probe",
            "value": 12.5,
            "unit": "ratio",
            "window": "test",
            "formula_id": "probe.v1",
            "formula_version": "1",
            "observed_at": packet["captured_at"],
            "input_refs": ["quote.bid", "bars.M15.completed_bars.0"],
            "quality": "valid",
        }]
        packet["external_context"]["macro"] = [{
            "source": "test-feed",
            "series_id": "SERIES",
            "observation_date": "2026-11-19",
            "value": 1.25,
            "unit": "index",
            "published_at": None,
            "retrieved_at": "2026-11-19T00:00:00Z",
            "vintage_id": None,
            "quality": "observed",
        }]
        packet["external_context"]["news"] = [{
            "source": "test-feed",
            "publisher": "test-publisher",
            "headline": "Test headline",
            "published_at": None,
            "retrieved_at": "2026-11-19T00:00:00Z",
            "affected_entities": ["XAUUSD"],
            "corroboration": ["second-source"],
            "status": "confirmed",
        }]
        for timeframe, series in tuple(packet["bars"].items()):
            packet["bars"][timeframe] = {
                **series,
                "raw_chunk_refs": [f"{timeframe}-chunk"],
            }
        packet["ticks"]["raw_chunk_refs"] = ["tick-chunk"]
        packet["provenance"]["source_refs"].append("source-two")
        packet["provenance"]["calculation_versions"].append("calc-v2")

        raw = json.dumps(packet, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        row = self.register(raw)
        projection = self.build(row)
        by_pointer = {item.json_pointer: item for item in projection.children}

        self.assertEqual(by_pointer["/measurements/0"].child_family, "measurement")
        self.assertEqual(
            by_pointer["/measurements/0/input_refs/1"].child_family,
            "measurement_input_ref",
        )
        self.assertEqual(by_pointer["/external_context/macro/0"].child_family, "external_macro")
        self.assertEqual(by_pointer["/external_context/news/0"].child_family, "external_news")
        self.assertEqual(
            by_pointer["/external_context/news/0/affected_entities/0"].child_family,
            "external_context_nested_value",
        )
        self.assertEqual(by_pointer["/data_quality/issues/0"].child_family, "data_quality_issue")
        self.assertEqual(by_pointer["/provenance/source_refs/1"].child_family, "provenance_source_ref")
        self.assertEqual(
            by_pointer["/provenance/calculation_versions/1"].child_family,
            "calculation_version",
        )
        self.assertEqual(by_pointer["/bars/H4/raw_chunk_refs/0"].child_family, "bar_raw_chunk_ref")
        self.assertEqual(by_pointer["/ticks/raw_chunk_refs/0"].child_family, "tick_raw_chunk_ref")

    def test_snapshot_with_excessive_open_event_nesting_is_rejected_boundedly(self) -> None:
        packet = make_packet()
        nested: dict = {"leaf": [1]}
        for index in range(140):
            nested = {f"level-{index}": nested}
        packet["external_context"]["events"] = [{
            "event_id": "deep-event",
            "source": "test",
            "name": "Deep nested value",
            "country_or_currency": "USD",
            "scheduled_at": None,
            "published_at": None,
            "retrieved_at": "2026-11-19T00:00:00Z",
            "consensus": None,
            "previous": None,
            "revised_previous": None,
            "actual": nested,
            "quality": "scheduled",
        }]
        raw = json.dumps(packet, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        row = self.register_unchecked_for_test(raw)
        with self.assertRaisesRegex(storage.SnapshotLineageError, "nesting"):
            self.build(row)

    def test_equal_values_at_different_array_positions_remain_distinct(self) -> None:
        children = storage.extract_snapshot_occurrences(
            {"measurements": ["same", "same"]},
            parent_snapshot_object_id="a" * 64,
            parent_snapshot_sha256="b" * 64,
        )
        self.assertEqual([item.json_pointer for item in children], [
            "/measurements/0", "/measurements/1"
        ])
        self.assertEqual(children[0].value_json, children[1].value_json)

    def test_empty_arrays_produce_no_occurrences(self) -> None:
        children = storage.extract_snapshot_occurrences(
            {"external_context": {"macro": [], "events": [], "news": []}},
            parent_snapshot_object_id="a" * 64,
            parent_snapshot_sha256="b" * 64,
        )
        self.assertEqual(children, ())

    def test_finite_python_float_occurrences_are_json_numbers(self) -> None:
        children = storage.extract_snapshot_occurrences(
            {"measurements": [1.25, -0.0]},
            parent_snapshot_object_id="a" * 64,
            parent_snapshot_sha256="b" * 64,
        )
        self.assertEqual(
            [(item.value_kind, item.value_json) for item in children],
            [("NUMBER", "1.25"), ("NUMBER", "-0.0")],
        )
        with self.assertRaisesRegex(storage.SnapshotLineageError, "non-finite float"):
            storage.extract_snapshot_occurrences(
                {"measurements": [float("inf")]},
                parent_snapshot_object_id="a" * 64,
                parent_snapshot_sha256="b" * 64,
            )

    def test_forming_bar_is_singleton_pointer_without_array_index(self) -> None:
        packet = make_packet()
        projection_children = storage.extract_snapshot_occurrences(
            packet,
            parent_snapshot_object_id="a" * 64,
            parent_snapshot_sha256="b" * 64,
        )
        forming = [item for item in projection_children if item.child_family == "forming_bar"]
        self.assertEqual(len(forming), 5)
        self.assertTrue(all(item.collection_pointer is None for item in forming))
        self.assertTrue(all(item.array_index is None for item in forming))
        self.assertIn("/bars/H1/forming_bar", {item.json_pointer for item in forming})

    def test_catalogue_selection_is_read_only_and_filters_by_snapshot_id(self) -> None:
        first = self.register(self.payload())
        second_id = "XAUUSD_20261116_1215_second"
        second = self.register(self.payload(second_id), snapshot_id=second_id)
        rows = storage.read_catalogued_snapshot_rows(
            self.catalogue_path, snapshot_ids=[second_id]
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].snapshot_object_id, second["snapshot_object_id"])
        self.assertNotEqual(first["snapshot_object_id"], rows[0].snapshot_object_id)

    def test_keyset_catalogue_pages_are_bounded_deterministic_and_read_only(self) -> None:
        identifiers = ("M11_Page_001", "M11_Page_002", "M11_Page_003")
        for identifier in identifiers:
            self.register(self.payload(identifier), snapshot_id=identifier)

        before = self.catalogue_path.read_bytes()
        first = storage.read_catalogued_snapshot_page(
            self.catalogue_path, limit=2
        )
        second = storage.read_catalogued_snapshot_page(
            self.catalogue_path, after=first.next_cursor, limit=2
        )
        self.assertEqual(
            [row.snapshot_id for row in first.rows],
            list(identifiers[:2]),
        )
        self.assertTrue(first.has_more)
        self.assertEqual(
            first.next_cursor,
            (identifiers[1], first.rows[-1].snapshot_object_id),
        )
        self.assertEqual(
            [row.snapshot_id for row in second.rows],
            [identifiers[2]],
        )
        self.assertFalse(second.has_more)
        self.assertIsNone(second.next_cursor)
        self.assertEqual(self.catalogue_path.read_bytes(), before)

    def test_duplicate_snapshot_identity_across_page_boundary_is_rejected(self) -> None:
        identifier = "M11_Duplicate_Page_Boundary"
        first_payload = self.payload(identifier, bid=4000.0)
        second_payload = self.payload(identifier, bid=4000.01)
        first_row = self.register(first_payload, snapshot_id=identifier)

        # Simulate an already-corrupted catalogue. The supported archive
        # publisher correctly refuses one snapshot_id with different content,
        # so this invalid persisted state must be inserted below that API.
        second_digest = hashlib.sha256(second_payload).hexdigest()
        second_object_id = storage.expected_snapshot_object_id(
            identifier, second_digest
        )
        connection = catalogue.connect_catalogue(self.catalogue_path)
        try:
            connection.execute(
                """
                INSERT INTO snapshot_objects (
                    snapshot_object_id, snapshot_id, run_id, account_mode, server,
                    sha256, original_size, archive_path, schema_version, published_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    second_object_id,
                    identifier,
                    first_row["run_id"],
                    first_row["account_mode"],
                    first_row["server"],
                    second_digest,
                    len(second_payload),
                    storage.expected_snapshot_archive_path(second_digest),
                    first_row["schema_version"],
                    first_row["published_utc"],
                ),
            )
            connection.commit()
        finally:
            connection.close()

        first = storage.read_catalogued_snapshot_page(
            self.catalogue_path, limit=1
        )
        self.assertEqual(len(first.rows), 1)
        self.assertTrue(first.has_more)
        with self.assertRaisesRegex(
            storage.SnapshotLineageError,
            "spans the JSON catalogue keyset page boundary",
        ):
            storage.read_catalogued_snapshot_page(
                self.catalogue_path,
                after=first.next_cursor,
                limit=1,
            )

    def test_keyset_catalogue_page_size_is_hard_bounded(self) -> None:
        with self.assertRaises(ValueError):
            storage.read_catalogued_snapshot_page(
                self.catalogue_path,
                limit=storage.MAX_SNAPSHOT_CATALOGUE_PAGE_SIZE + 1,
            )

    def test_wrong_catalogue_scope_run_id_hash_object_id_and_path_are_rejected(self) -> None:
        row = self.register(self.payload())
        mutations = (
            {"run_id": "invented-run"},
            {"account_mode": "demo"},
            {"server": "HFMarketsKE-Demo2"},
            {"schema_version": "other"},
            {"sha256": "0" * 64},
            {"snapshot_object_id": "0" * 64},
            {"archive_path": "snapshots/real/HFMarketsKE-Live2/not-the-digest.json.gz"},
            {"original_size": True},
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                candidate = {**row, **mutation}
                with self.assertRaises(storage.SnapshotLineageError):
                    storage.validate_catalogue_row(candidate)

    def test_payload_sha_mismatch_is_rejected(self) -> None:
        row = self.register(self.payload())
        wrong = {**row, "sha256": "0" * 64}
        # The deterministic object ID must also match the altered tuple to
        # reach the archive-byte check.
        wrong["snapshot_object_id"] = storage.expected_snapshot_object_id(
            wrong["snapshot_id"], wrong["sha256"]
        )
        wrong["archive_path"] = storage.expected_snapshot_archive_path(wrong["sha256"])
        wrong_archive = self.archive_root / wrong["archive_path"]
        wrong_archive.parent.mkdir(parents=True, exist_ok=True)
        original_archive = self.archive_root / row["archive_path"]
        wrong_archive.write_bytes(original_archive.read_bytes())
        with self.assertRaisesRegex(storage.SnapshotLineageError, "SHA-256"):
            storage.read_verified_snapshot_payload(self.archive_root, wrong)

    def test_archive_crc_corruption_is_rejected(self) -> None:
        row = self.register(self.payload())
        archive = self.archive_root / row["archive_path"]
        content = bytearray(archive.read_bytes())
        content[-8] ^= 0x01
        archive.write_bytes(content)
        with self.assertRaises(storage.SnapshotLineageError):
            storage.read_verified_snapshot_payload(self.archive_root, row)

    def test_archive_symlink_is_rejected_without_following(self) -> None:
        row = self.register(self.payload())
        archive = self.archive_root / row["archive_path"]
        external = self.root / "external.gz"
        external.write_bytes(archive.read_bytes())
        archive.unlink()
        archive.symlink_to(external)
        with self.assertRaises(storage.SnapshotLineageError):
            storage.read_verified_snapshot_payload(self.archive_root, row)
        self.assertTrue(external.is_file())

    def test_sqlite_busy_catalogue_read_is_typed_retryable(self) -> None:
        error = sqlite3.OperationalError("synthetic busy catalogue")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        connection = mock.Mock()
        connection.in_transaction = True

        def execute(sql, *args, **kwargs):
            if sql == "PRAGMA query_only=ON":
                raise error
            return None

        connection.execute.side_effect = execute
        with mock.patch.object(
            storage.sqlite3, "connect", return_value=connection
        ):
            with self.assertRaises(storage.SnapshotCatalogueUnavailableError) as caught:
                storage.read_catalogued_snapshot_page(self.catalogue_path, limit=1)
        self.assertIsInstance(caught.exception, storage.SnapshotLineageError)
        connection.close.assert_called_once()

    def test_sqlite_corruption_remains_a_lineage_failure(self) -> None:
        error = sqlite3.DatabaseError("synthetic corrupt catalogue")
        error.sqlite_errorcode = sqlite3.SQLITE_CORRUPT
        connection = mock.Mock()
        connection.in_transaction = True

        def execute(sql, *args, **kwargs):
            if sql == "PRAGMA query_only=ON":
                raise error
            return None

        connection.execute.side_effect = execute
        with mock.patch.object(
            storage.sqlite3, "connect", return_value=connection
        ):
            with self.assertRaises(storage.SnapshotLineageError) as caught:
                storage.read_catalogued_snapshot_page(self.catalogue_path, limit=1)
        self.assertNotIsInstance(
            caught.exception, storage.SnapshotCatalogueUnavailableError
        )
        connection.close.assert_called_once()

    def test_archive_permission_error_is_typed_retryable(self) -> None:
        row = self.register(self.payload())
        with mock.patch.object(
            storage.os, "open",
            side_effect=PermissionError(errno.EACCES, "synthetic archive permission denial"),
        ):
            with self.assertRaises(storage.SnapshotArchiveUnavailableError) as caught:
                storage.read_verified_snapshot_payload(self.archive_root, row)
        self.assertIsInstance(caught.exception, storage.SnapshotLineageError)

    def test_archive_read_eio_is_typed_retryable(self) -> None:
        row = self.register(self.payload())
        with mock.patch.object(
            storage.gzip.GzipFile, "read",
            side_effect=OSError(errno.EIO, "synthetic archive I/O failure"),
        ):
            with self.assertRaises(storage.SnapshotArchiveUnavailableError):
                storage.read_verified_snapshot_payload(self.archive_root, row)

    def test_missing_archive_is_rejected_not_repaired(self) -> None:
        row = self.register(self.payload())
        (self.archive_root / row["archive_path"]).unlink()
        with self.assertRaises(storage.SnapshotLineageError) as caught:
            storage.read_verified_snapshot_payload(self.archive_root, row)
        self.assertNotIsInstance(
            caught.exception, storage.SnapshotArchiveUnavailableError
        )

    def test_duplicate_json_keys_are_rejected_by_the_snapshot_adapter(self) -> None:
        duplicate = (
            b'{"snapshot_id":"XAUUSD_20261116_1200_duplicate",'
            b'"snapshot_id":"XAUUSD_20261116_1200_duplicate"}'
        )
        row = self.register_unchecked_for_test(duplicate)
        with self.assertRaises(publisher.HandoffError):
            self.build(row)

    def test_non_finite_json_constants_are_rejected_by_the_snapshot_adapter(self) -> None:
        nonfinite = (
            b'{"snapshot_id":"XAUUSD_20261116_1200_nonfinite","value":NaN}'
        )
        row = self.register_unchecked_for_test(nonfinite)
        with self.assertRaises(publisher.HandoffError):
            self.build(row)

    def test_publisher_semantic_contract_is_reused(self) -> None:
        packet = make_packet()
        packet["quote"]["status"] = "stale_in_quote_session"
        raw = json.dumps(packet, separators=(",", ":")).encode("utf-8")
        row = self.register_unchecked_for_test(raw)
        with self.assertRaises(publisher.HandoffError):
            self.build(row)

    def register_unchecked_for_test(self, payload: bytes) -> dict:
        """Make an archive row without applying publisher validation (failure fixture only)."""
        packet = json.loads(payload)
        connection = catalogue.connect_catalogue(self.catalogue_path)
        try:
            object_id = catalogue.archive_published_snapshot(
                connection, self.archive_root,
                snapshot_id=packet["snapshot_id"], payload=payload,
                account_mode="real", server="HFMarketsKE-Live2",
                run_id=None, schema_version=publisher.SCHEMA_VERSION,
            )
            connection.commit()
            row = connection.execute(
                "SELECT snapshot_object_id, snapshot_id, run_id, account_mode, server, "
                "sha256, original_size, archive_path, schema_version, published_utc "
                "FROM snapshot_objects WHERE snapshot_object_id=?",
                (object_id,),
            ).fetchone()
            return dict(zip((
                "snapshot_object_id", "snapshot_id", "run_id", "account_mode", "server",
                "sha256", "original_size", "archive_path", "schema_version", "published_utc",
            ), row, strict=True))
        finally:
            connection.close()

    def test_child_write_failure_rolls_back_parent_and_all_children(self) -> None:
        row = self.register(self.payload())
        projection = self.build(row)
        self.db.execute("BEGIN TRANSACTION")
        with self.assertRaisesRegex(RuntimeError, "injected snapshot child-write failure"):
            storage.write_snapshot_projection(
                self.db, projection, fail_after_child_inserts=3
            )
        self.db.execute("ROLLBACK")
        self.assertEqual(self.counts(), (0, 0))

    def test_parent_hash_and_child_hash_are_both_persisted(self) -> None:
        row = self.register(self.payload())
        projection = self.build(row)
        self.write(projection)
        mismatches = self.db.execute(
            """
            SELECT COUNT(*) FROM snapshot_json_occurrences c
            JOIN snapshot_object_facts p
              ON p.snapshot_object_id=c.parent_snapshot_object_id
            WHERE c.parent_snapshot_sha256 != p.snapshot_sha256
            """
        ).fetchone()[0]
        self.assertEqual(mismatches, 0)

    def test_same_snapshot_id_with_another_hash_is_a_hard_conflict(self) -> None:
        row = self.register(self.payload())
        projection = self.build(row)
        self.write(projection)
        changed = replace(
            projection.parent,
            snapshot_object_id=storage.expected_snapshot_object_id(
                projection.parent.snapshot_id, "f" * 64
            ),
            snapshot_sha256="f" * 64,
        )
        changed_children = tuple(
            replace(
                child,
                parent_snapshot_object_id=changed.snapshot_object_id,
                parent_snapshot_sha256=changed.snapshot_sha256,
            )
            for child in projection.children
        )
        conflicting = storage.SnapshotProjection(changed, changed_children)
        self.db.execute("BEGIN TRANSACTION")
        try:
            with self.assertRaises(storage.SnapshotLineageError):
                storage.write_snapshot_projection(self.db, conflicting)
        finally:
            self.db.execute("ROLLBACK")
        self.assertEqual(self.counts(), (1, len(projection.children)))

    def test_writer_refuses_autocommit_mode(self) -> None:
        row = self.register(self.payload())
        projection = self.build(row)
        with self.assertRaisesRegex(
            storage.SnapshotLineageError,
            "explicit caller-owned DuckDB transaction",
        ):
            storage.write_snapshot_projection(self.db, projection)
        self.assertEqual(self.counts(), (0, 0))

    def test_writer_does_not_commit_callers_transaction(self) -> None:
        row = self.register(self.payload())
        projection = self.build(row)
        self.db.execute("BEGIN TRANSACTION")
        storage.write_snapshot_projection(self.db, projection)
        self.assertEqual(self.counts(), (1, len(projection.children)))
        self.db.execute("ROLLBACK")
        self.assertEqual(self.counts(), (0, 0))


if __name__ == "__main__":
    unittest.main()
