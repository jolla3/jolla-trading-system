from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from decimal import Decimal
from collections import Counter
from pathlib import Path
from typing import Any

TOOL_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent
for item in (str(TOOL_DIR), str(TEST_DIR)):
    if item not in sys.path:
        sys.path.insert(0, item)

import duckdb

import archive_catalogue as catalogue
import normalized_ingestion_worker as worker
import normalized_store_schema as store_schema
import publish_snapshots as publisher
from duckdb_writer_lock import locked_duckdb_connection
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    CLOCK_SAMPLE_V1_HEADERS,
    COLLECTOR_EVENTS_SOURCE_NAMESPACE,
    COLLECTOR_EVENTS_V1_HEADERS,
    COMPLETED_BAR_SOURCE_NAMESPACE,
    COMPLETED_BAR_V1_HEADERS,
    EXPECTED_MODE,
    EXPECTED_SERVER,
    FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
    FORMING_BAR_SAMPLE_V1_HEADERS,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    MANIFEST_HISTORY_V1_HEADERS,
    POLL_METRICS_SOURCE_NAMESPACE,
    POLL_METRICS_V1_HEADERS,
    QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
    QUOTE_SNAPSHOT_V1_HEADERS,
    SESSIONS_SOURCE_NAMESPACE,
    SESSIONS_V1_HEADERS,
    SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
    SYMBOL_SPECIFICATION_V1_HEADERS,
)
from tick_fact_storage import TICK_V1_HEADERS
from test_bar_source_adapters import completed_row, forming_row
from test_clock_samples_adapter import clock_row
from test_manifest_history_adapter import manifest_rows
from test_publish_snapshots import make_packet
from test_quote_snapshot_adapter import missing_quote_row, quote_row
from test_session_symbol_specification_adapters import (
    session_row,
    specification_row,
)
from test_source_family_dispatch import event_row, poll_row


EXPECTED_TABLES = tuple(sorted(store_schema.REQUIRED_TABLES | {store_schema.SCHEMA_TABLE}))
if len(EXPECTED_TABLES) != 29:
    raise RuntimeError(f"schema-v2 recovery contract expected 29 tables, found {len(EXPECTED_TABLES)}")

CSV_FAMILY_TABLES = (
    ("tick_occurrence_quality", "tick_facts"),
    ("tick_poll_metric_occurrence_quality", "tick_poll_metrics"),
    ("collector_event_occurrence_quality", "collector_events"),
    ("quote_snapshot_occurrence_quality", "quote_snapshots"),
    ("collector_manifest_occurrence_quality", "collector_manifest_entries"),
    ("clock_sample_occurrence_quality", "clock_samples"),
    ("completed_bar_occurrence_quality", "completed_bars"),
    ("forming_bar_sample_occurrence_quality", "forming_bar_samples"),
    ("session_schedule_occurrence_quality", "session_schedules"),
    ("symbol_specification_occurrence_quality", "symbol_specifications"),
)

VOLATILE_COLUMNS = {
    "source_path_epochs": frozenset({"opened_at", "closed_at"}),
    "source_path_checkpoints": frozenset({"updated_at"}),
    "source_path_control": frozenset({"updated_at"}),
    "source_admission_events": frozenset({"occurred_at"}),
    "clock_source_manifest_bindings": frozenset({"bound_at"}),
    store_schema.SCHEMA_TABLE: frozenset({"initialized_at"}),
}

EPOCH_REFERENCE_COLUMNS = frozenset({
    "source_epoch_id",
    "active_source_epoch_id",
    "clock_source_epoch_id",
    "manifest_source_epoch_id",
})
DECISION_REFERENCE_COLUMNS = frozenset({
    "decision_id",
    "opening_decision_id",
    "closing_decision_id",
    "active_quarantine_event_id",
    "prior_quarantine_event_id",
})


class RecoveryEquivalenceError(AssertionError):
    """The schema, restored rows or clean-source rebuild are not equivalent."""


def _csv_fixture_sources(source_run_id: str) -> list[tuple[str, tuple[str, ...], list[list[str]]]]:
    tick = {
        "symbol": "XAUUSD",
        "run_id": source_run_id,
        "batch_sequence": "1",
        "tick_sequence": "1",
        "tick_time_server": "2026.11.18 10:00:00",
        "tick_time_msc_server": "1794996000000",
        "receive_server_time_calculated": "2026.11.18 10:00:01",
        "last_quote_server_time": "2026.11.18 10:00:00",
        "receive_gmt_time": "2026.11.18 08:00:01",
        "receive_local_time": "2026.11.18 11:00:01",
        "calculated_server_minus_gmt_seconds": "7200",
        "last_quote_lag_ms": "1000",
        "clock_quality": "fresh_quote_crosscheck",
        "tick_age_calculated_server_ms": "1000",
        "flags": "1030",
        "bid": "4000.00",
        "ask": "4000.10",
        "last": "0.00",
        "volume": "0",
        "volume_real": "0.00000000",
        "boundary_status": "VERIFIED",
        "copy_error": "0",
        "batch_returned_count": "2",
        "batch_fresh_count": "2",
        "batch_capped": "false",
    }
    manifest = [
        (field, source_run_id if field == "run_id" else value)
        for field, value in manifest_rows()
    ]
    tick_second = {**tick, "tick_sequence": "2"}
    poll = poll_row(run_id=source_run_id)
    poll_second = poll_row(
        run_id=source_run_id,
        poll_sequence="2",
        started_monotonic_us="200",
        finished_monotonic_us="210",
    )
    event = event_row(run_id=source_run_id)
    return [
        (
            "ticks_XAUUSD_20261118_1000.csv",
            TICK_V1_HEADERS,
            [
                [tick[field] for field in TICK_V1_HEADERS],
                [tick_second[field] for field in TICK_V1_HEADERS],
            ],
        ),
        (
            "tick_poll_metrics.csv",
            POLL_METRICS_V1_HEADERS,
            [
                [poll[field] for field in POLL_METRICS_V1_HEADERS],
                [poll_second[field] for field in POLL_METRICS_V1_HEADERS],
            ],
        ),
        ("events.csv", COLLECTOR_EVENTS_V1_HEADERS, [[event[field] for field in COLLECTOR_EVENTS_V1_HEADERS]]),
        (
            "quote_snapshots.csv",
            QUOTE_SNAPSHOT_V1_HEADERS,
            [
                [quote_row(poll_sequence="1")[field] for field in QUOTE_SNAPSHOT_V1_HEADERS],
                [missing_quote_row(poll_sequence="2")[field] for field in QUOTE_SNAPSHOT_V1_HEADERS],
            ],
        ),
        ("manifest.csv", MANIFEST_HISTORY_V1_HEADERS, [list(pair) for pair in manifest]),
        ("clock_samples.csv", CLOCK_SAMPLE_V1_HEADERS, [[clock_row()[field] for field in CLOCK_SAMPLE_V1_HEADERS]]),
        ("bars_XAUUSD_PERIOD_M1_20261119.csv", COMPLETED_BAR_V1_HEADERS, [[completed_row()[field] for field in COMPLETED_BAR_V1_HEADERS]]),
        ("forming_bars.csv", FORMING_BAR_SAMPLE_V1_HEADERS, [[forming_row()[field] for field in FORMING_BAR_SAMPLE_V1_HEADERS]]),
        ("sessions.csv", SESSIONS_V1_HEADERS, [[session_row()[field] for field in SESSIONS_V1_HEADERS]]),
        ("symbols.csv", SYMBOL_SPECIFICATION_V1_HEADERS, [[specification_row()[field] for field in SYMBOL_SPECIFICATION_V1_HEADERS]]),
    ]


def _register_csv_sources(
    catalogue_path: Path,
    archive_root: Path,
    *,
    source_run_id: str,
) -> None:
    run_id = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{source_run_id}"
    sources = _csv_fixture_sources(source_run_id)
    connection = catalogue.connect_catalogue(catalogue_path)
    try:
        now = catalogue.utc_now()
        connection.execute(
            """
            INSERT INTO runs
                (run_id, source_path, account_mode, server,
                 first_seen_utc, last_ingested_utc)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                "/synthetic/immutable-m11-4-recovery-fixture",
                EXPECTED_MODE,
                EXPECTED_SERVER,
                now,
                now,
            ),
        )
        for filename, headers, rows in sources:
            relative_path = (
                f"JollaResearch/HFM/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
                f"{source_run_id}/{filename}"
            )
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerow(headers)
            writer.writerows(rows)
            payload = buffer.getvalue().encode("utf-8")
            digest = hashlib.sha256(payload).hexdigest()
            archive_relative = (
                f"runs/{EXPECTED_MODE}/{EXPECTED_SERVER}/"
                f"{source_run_id}/{filename}.{digest[:16]}.gz"
            )
            _, original_size, stored_archive_path = catalogue.publish_immutable_gzip(
                archive_root,
                archive_relative,
                payload,
                expected_sha256=digest,
            )
            plan = catalogue.plan_source_observation(
                connection,
                run_id=run_id,
                relative_path=relative_path,
                observed_sha256=digest,
                observed_size=original_size,
            )
            if plan.relationship != "FIRST_SEEN":
                raise RecoveryEquivalenceError(
                    f"synthetic first source observation was not FIRST_SEEN: {relative_path}"
                )
            catalogue.commit_source_observation(
                connection,
                plan,
                run_id=run_id,
                relative_path=relative_path,
                observed_sha256=digest,
                observed_size=original_size,
                archive_path=stored_archive_path,
                content_type="csv",
                record_count=len(rows),
                header_fp=catalogue.header_fingerprint(headers),
            )
            connection.execute(
                """
                INSERT INTO chunks
                    (run_id, relative_path, sha256, original_size, archive_path,
                     row_count, validation_status, ingested_utc)
                VALUES (?, ?, ?, ?, ?, ?, 'valid', ?)
                """,
                (
                    run_id,
                    relative_path,
                    digest,
                    original_size,
                    stored_archive_path,
                    len(rows),
                    catalogue.utc_now(),
                ),
            )
        connection.commit()
    finally:
        connection.close()


def _register_json_snapshot(catalogue_path: Path, archive_root: Path) -> None:
    snapshot_id = "XAUUSD_20261120_1045_M114"
    packet = make_packet(snapshot_id)
    packet["measurements"] = [{
        "name": "recovery_precision_probe",
        "value": 1.0,
        "unit": "ratio",
        "window": "synthetic-recovery",
        "formula_id": "recovery.precision",
        "formula_version": "1",
        "observed_at": packet["captured_at"],
        "input_refs": ["quote.bid", "bars.M15.completed_bars.0"],
        "quality": "valid",
    }]
    packet["external_context"]["macro"] = [{
        "source": "synthetic-feed",
        "series_id": "RECOVERY_SERIES",
        "observation_date": "2026-11-19",
        "value": 1.25,
        "unit": "index",
        "published_at": None,
        "retrieved_at": "2026-11-19T00:00:00Z",
        "vintage_id": None,
        "quality": "observed",
    }]
    packet["external_context"]["events"] = [{
        "event_id": "recovery-event-1",
        "source": "synthetic-feed",
        "name": "Nested recovery payload",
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
    packet["external_context"]["news"] = [{
        "source": "synthetic-feed",
        "publisher": "synthetic-publisher",
        "headline": "Synthetic recovery headline",
        "published_at": None,
        "retrieved_at": "2026-11-19T00:00:00Z",
        "affected_entities": ["XAUUSD"],
        "corroboration": ["second-synthetic-source"],
        "status": "confirmed",
    }]
    for timeframe, series in tuple(packet["bars"].items()):
        packet["bars"][timeframe] = {
            **series,
            "raw_chunk_refs": [f"{timeframe}-recovery-chunk"],
        }
    packet["ticks"]["raw_chunk_refs"] = ["tick-recovery-chunk"]
    packet["provenance"]["source_refs"].append("SECOND_SYNTHETIC_SOURCE")
    packet["provenance"]["calculation_versions"].append("recovery-v2")

    raw = json.dumps(packet, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    raw = raw.replace(
        b'"value":1.0',
        b'"value":1.2345678901234567890123456789012345',
        1,
    )
    connection = catalogue.connect_catalogue(catalogue_path)
    try:
        catalogue.archive_published_snapshot(
            connection,
            archive_root,
            snapshot_id=snapshot_id,
            payload=raw,
            account_mode="real",
            server=EXPECTED_SERVER,
            run_id=None,
            schema_version=publisher.SCHEMA_VERSION,
        )
        connection.commit()
    finally:
        connection.close()


def _source_file_hashes(catalogue_path: Path, archive_root: Path) -> dict[str, str]:
    result = {
        "catalogue/index.sqlite3": hashlib.sha256(catalogue_path.read_bytes()).hexdigest()
    }
    for path in sorted(item for item in archive_root.rglob("*") if item.is_file()):
        result[f"archive/{path.relative_to(archive_root).as_posix()}"] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    return result


def _sql_literal(value: Path) -> str:
    return "'" + str(value.resolve()).replace("'", "''") + "'"


def _initialize_database(path: Path) -> None:
    with locked_duckdb_connection(path) as db:
        store_schema.initialize_normalized_store(db)


def _database_file_bytes(path: Path) -> int:
    total = 0
    for candidate in (path, Path(f"{path}.wal")):
        if candidate.is_file():
            total += candidate.stat().st_size
    return total


def _tree_bytes(path: Path) -> int:
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def _process_peak_rss_bytes() -> int | None:
    status = Path("/proc/self/status")
    if not status.is_file():
        return None
    for line in status.read_text(encoding="ascii").splitlines():
        if line.startswith("VmHWM:"):
            fields = line.split()
            if len(fields) >= 2 and fields[1].isdigit():
                return int(fields[1]) * 1024
    return None


def _freeze_metadata_value(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(_freeze_metadata_value(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_freeze_metadata_value(item) for item in value)
    return value


def _schema_metadata(db: duckdb.DuckDBPyConnection) -> tuple[Any, ...]:
    info = store_schema.preflight_normalized_store(db)
    tables = db.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema='main' AND table_type='BASE TABLE'
        ORDER BY table_name
        """
    ).fetchall()
    names = tuple(row[0] for row in tables)
    if names != EXPECTED_TABLES:
        raise RecoveryEquivalenceError(
            f"schema-v2 table set differs: expected={EXPECTED_TABLES!r}, actual={names!r}"
        )
    metadata = []
    fields = store_schema._constraint_metadata_fields(db)
    selected = ", ".join(fields)
    for table in EXPECTED_TABLES:
        columns = tuple(db.execute(f"PRAGMA table_info('{table}')").fetchall())
        raw_constraints = db.execute(
            f"""
            SELECT {selected}
            FROM duckdb_constraints()
            WHERE schema_name='main' AND table_name=?
            ORDER BY constraint_index
            """,
            (table,),
        ).fetchall()
        constraints = store_schema._semantic_constraint_rows(
            raw_constraints,
            fields,
        )
        metadata.append((table, columns, constraints))
    if info.table_count != 29:
        raise RecoveryEquivalenceError(
            f"schema-v2 preflight reported {info.table_count} tables rather than 29"
        )
    return (info.schema_name, info.schema_version, info.schema_fingerprint, tuple(metadata))


def _schema_fingerprint_snapshot(db: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Capture the exact raw column/constraint inputs used by the schema fingerprint."""
    table_names = sorted(store_schema.REQUIRED_TABLES | {store_schema.SCHEMA_TABLE})
    placeholders = ",".join("?" for _ in table_names)
    columns = db.execute(
        f"""
        SELECT table_name, column_name, data_type, ordinal_position, is_nullable
        FROM information_schema.columns
        WHERE table_schema='main' AND table_name IN ({placeholders})
        ORDER BY table_name, ordinal_position
        """,
        table_names,
    ).fetchall()

    metadata = db.execute("SELECT * FROM duckdb_constraints() LIMIT 0")
    available_fields = {item[0] for item in metadata.description}
    fields = list(store_schema._SCHEMA_CONSTRAINT_FIELDS)
    if "is_deferred" in available_fields:
        fields.append("is_deferred")
    if set(fields) - available_fields:
        raise RecoveryEquivalenceError(
            "cannot diagnose schema fingerprint: DuckDB constraint metadata fields are missing"
        )
    selected = ", ".join(fields)
    constraints = db.execute(
        f"""
        SELECT {selected}
        FROM duckdb_constraints()
        WHERE schema_name='main' AND table_name IN ({placeholders})
        ORDER BY schema_name, table_name, constraint_index
        """,
        table_names,
    ).fetchall()
    by_table: dict[str, list[dict[str, Any]]] = {name: [] for name in table_names}
    for row in constraints:
        record = dict(zip(fields, row, strict=True))
        by_table[record["table_name"]].append(record)
    column_fields = (
        "table_name", "column_name", "data_type", "ordinal_position", "is_nullable"
    )
    semantic_constraints = {
        table: store_schema._semantic_constraint_rows(
            [
                tuple(record[field] for field in fields)
                for record in records
            ],
            fields,
        )
        for table, records in by_table.items()
    }
    # This diagnostic must remain available when semantic preflight fails.
    # Report the raw positional fingerprint without routing through the
    # fail-closed semantic validator that this function is explaining.
    raw_fingerprint = store_schema._raw_schema_fingerprint(
        tuple(tuple(row) for row in columns),
        tuple(fields),
        tuple(
            tuple(record[field] for field in fields)
            for table in sorted(by_table)
            for record in sorted(
                by_table[table],
                key=lambda record: record["constraint_index"],
            )
        ),
    )
    return {
        "fingerprint": raw_fingerprint,
        "constraint_fields": tuple(fields),
        "columns": [dict(zip(column_fields, row, strict=True)) for row in columns],
        "constraints": by_table,
        "semantic_constraints": semantic_constraints,
    }


def _schema_fingerprint_difference(
    source_path: Path,
    restored_path: Path,
) -> dict[str, Any]:
    """Explain source-vs-restore fingerprint drift without relaxing preflight."""
    source_db = duckdb.connect(str(source_path), read_only=True)
    restored_db = duckdb.connect(str(restored_path), read_only=True)
    try:
        source = _schema_fingerprint_snapshot(source_db)
        restored = _schema_fingerprint_snapshot(restored_db)

        def counter_delta(
            left_rows: list[dict[str, Any]],
            right_rows: list[dict[str, Any]],
        ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            left_counter = Counter(
                json.dumps(row, sort_keys=True, default=str, separators=(",", ":"))
                for row in left_rows
            )
            right_counter = Counter(
                json.dumps(row, sort_keys=True, default=str, separators=(",", ":"))
                for row in right_rows
            )
            left_only = [
                json.loads(item)
                for item, count in (left_counter - right_counter).items()
                for _ in range(count)
            ]
            right_only = [
                json.loads(item)
                for item, count in (right_counter - left_counter).items()
                for _ in range(count)
            ]
            return left_only, right_only

        source_column_only, restored_column_only = counter_delta(
            source["columns"], restored["columns"]
        )
        column_order_mismatch = source["columns"] != restored["columns"]
        column_differences = []
        if source_column_only or restored_column_only or column_order_mismatch:
            first_order_difference = next(
                (
                    index
                    for index, pair in enumerate(zip(source["columns"], restored["columns"]))
                    if pair[0] != pair[1]
                ),
                min(len(source["columns"]), len(restored["columns"])),
            )
            column_differences.append({
                "source_only_count": len(source_column_only),
                "restored_only_count": len(restored_column_only),
                "ordered_rows_differ": column_order_mismatch,
                "first_order_difference_index": first_order_difference,
                "source_ordered_row": (
                    source["columns"][first_order_difference]
                    if first_order_difference < len(source["columns"]) else None
                ),
                "restored_ordered_row": (
                    restored["columns"][first_order_difference]
                    if first_order_difference < len(restored["columns"]) else None
                ),
                "source_only_sample": source_column_only[:5],
                "restored_only_sample": restored_column_only[:5],
            })

        constraint_differences = []
        for table in sorted(source["constraints"]):
            source_rows = source["constraints"][table]
            restored_rows = restored["constraints"][table]
            source_only, restored_only = counter_delta(source_rows, restored_rows)
            ordered_rows_differ = source_rows != restored_rows
            if source_only or restored_only or ordered_rows_differ:
                first_order_difference = next(
                    (
                        index
                        for index, pair in enumerate(zip(source_rows, restored_rows))
                        if pair[0] != pair[1]
                    ),
                    min(len(source_rows), len(restored_rows)),
                )
                constraint_differences.append({
                    "table": table,
                    "source_constraint_count": len(source_rows),
                    "restored_constraint_count": len(restored_rows),
                    "source_only_count": len(source_only),
                    "restored_only_count": len(restored_only),
                    "ordered_rows_differ": ordered_rows_differ,
                    "first_order_difference_index": first_order_difference,
                    "source_ordered_row": (
                        source_rows[first_order_difference]
                        if first_order_difference < len(source_rows) else None
                    ),
                    "restored_ordered_row": (
                        restored_rows[first_order_difference]
                        if first_order_difference < len(restored_rows) else None
                    ),
                    "source_only_sample": source_only[:3],
                    "restored_only_sample": restored_only[:3],
                })

        semantic_constraint_differences = []
        for table in sorted(source["semantic_constraints"]):
            source_rows = source["semantic_constraints"][table]
            restored_rows = restored["semantic_constraints"][table]
            source_counter = Counter(source_rows)
            restored_counter = Counter(restored_rows)
            source_only = list((source_counter - restored_counter).elements())
            restored_only = list((restored_counter - source_counter).elements())
            if source_only or restored_only:
                semantic_constraint_differences.append({
                    "table": table,
                    "source_only_count": len(source_only),
                    "restored_only_count": len(restored_only),
                    "source_only_sample": source_only[:3],
                    "restored_only_sample": restored_only[:3],
                })

        return {
            "expected_fingerprint": store_schema.EXPECTED_SCHEMA_FINGERPRINT,
            "source_fingerprint": source["fingerprint"],
            "restored_fingerprint": restored["fingerprint"],
            "constraint_fields_source": source["constraint_fields"],
            "constraint_fields_restored": restored["constraint_fields"],
            "column_differences": column_differences,
            "constraint_differences": constraint_differences,
            "semantic_constraint_differences": semantic_constraint_differences,
        }
    finally:
        restored_db.close()
        source_db.close()


def _canonical_identity_maps(
    db: duckdb.DuckDBPyConnection,
) -> tuple[dict[str, Any], dict[str, Any]]:
    epoch_rows = db.execute(
        """
        SELECT source_epoch_id, source_namespace, run_id, source_relative_path,
               opening_decision_id, closing_decision_id
        FROM source_path_epochs
        ORDER BY source_namespace, run_id, source_relative_path
        """
    ).fetchall()
    epoch_map: dict[str, Any] = {}
    path_keys: set[tuple[str, str, str]] = set()
    for epoch_id, namespace, run_id, relative_path, opening_id, closing_id in epoch_rows:
        natural_path = (namespace, run_id, relative_path)
        if natural_path in path_keys:
            raise RecoveryEquivalenceError(
                "canonical rebuild comparison found multiple epochs for one path; "
                "the M11.4 first fixture contract is one baseline epoch per path"
            )
        path_keys.add(natural_path)
        epoch_map[epoch_id] = ("epoch", namespace, run_id, relative_path, 1)

    event_rows = db.execute(
        """
        SELECT decision_id, event_type, source_namespace, run_id,
               source_relative_path, observed_observation_id, source_object_id,
               observed_relationship, reason_code
        FROM source_admission_events
        """
    ).fetchall()
    decision_map: dict[str, Any] = {}
    semantic_keys: set[tuple[Any, ...]] = set()
    for (
        decision_id,
        event_type,
        namespace,
        run_id,
        relative_path,
        observed_id,
        source_object_id,
        relationship,
        reason_code,
    ) in event_rows:
        semantic_key = (
            "event",
            namespace,
            run_id,
            relative_path,
            event_type,
            observed_id,
            source_object_id,
            relationship,
            reason_code,
        )
        if semantic_key in semantic_keys:
            raise RecoveryEquivalenceError(
                "canonical rebuild comparison found an ambiguous duplicate admission-event identity"
            )
        semantic_keys.add(semantic_key)
        decision_map[decision_id] = semantic_key

    if len(epoch_map) != 10 or len(decision_map) != 10:
        raise RecoveryEquivalenceError(
            "canonical comparison expected ten one-to-one CSV epoch and baseline-event identities; "
            f"found epochs={len(epoch_map)}, events={len(decision_map)}"
        )
    for _epoch_id, _namespace, _run, _path, opening_id, closing_id in epoch_rows:
        if opening_id not in decision_map:
            raise RecoveryEquivalenceError("source epoch opening decision has no semantic event mapping")
        if closing_id is not None and closing_id not in decision_map:
            raise RecoveryEquivalenceError("source epoch closing decision has no semantic event mapping")
    return epoch_map, decision_map


def _canonicalize_row(
    table: str,
    columns: tuple[str, ...],
    row: tuple[Any, ...],
    *,
    epoch_map: dict[str, Any],
    decision_map: dict[str, Any],
) -> tuple[Any, ...]:
    volatile = VOLATILE_COLUMNS.get(table, frozenset())
    normalized = []
    for column, value in zip(columns, row, strict=True):
        if column in volatile:
            # Normalize the clock value, not the presence/absence of the value.
            # A NULL/non-NULL difference is semantic state and must remain visible.
            normalized.append(
                None if value is None else ("VOLATILE", table, column)
            )
        elif column in EPOCH_REFERENCE_COLUMNS and value is not None:
            if value not in epoch_map:
                raise RecoveryEquivalenceError(
                    f"{table}.{column} references an unmapped source epoch {value!r}"
                )
            normalized.append(epoch_map[value])
        elif column in DECISION_REFERENCE_COLUMNS and value is not None:
            if value not in decision_map:
                raise RecoveryEquivalenceError(
                    f"{table}.{column} references an unmapped admission decision {value!r}"
                )
            normalized.append(decision_map[value])
        else:
            normalized.append(value)
    return tuple(normalized)


def _table_rows(
    db: duckdb.DuckDBPyConnection,
    table: str,
    *,
    canonical: bool,
    epoch_map: dict[str, Any] | None = None,
    decision_map: dict[str, Any] | None = None,
) -> tuple[tuple[str, ...], tuple[tuple[Any, ...], ...]]:
    info = db.execute(f"PRAGMA table_info('{table}')").fetchall()
    columns = tuple(row[1] for row in info)
    primary_key = tuple(
        row[1] for row in sorted((item for item in info if item[5] > 0), key=lambda item: item[5])
    )
    if not primary_key:
        raise RecoveryEquivalenceError(f"{table} has no primary key for deterministic row comparison")
    rows = db.execute(f'SELECT * FROM "{table}"').fetchall()
    if canonical:
        assert epoch_map is not None and decision_map is not None
        rows = [
            _canonicalize_row(
                table,
                columns,
                tuple(row),
                epoch_map=epoch_map,
                decision_map=decision_map,
            )
            for row in rows
        ]
    else:
        rows = [tuple(row) for row in rows]
    key_indexes = tuple(columns.index(name) for name in primary_key)
    rows.sort(key=lambda row: repr(tuple(row[index] for index in key_indexes)))
    return columns, tuple(rows)


def _row_digest(rows: tuple[tuple[Any, ...], ...]) -> str:
    digest = hashlib.sha256()
    for row in rows:
        digest.update(repr(row).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _database_report(path: Path, *, canonical: bool = False) -> dict[str, Any]:
    db = duckdb.connect(str(path), read_only=True)
    try:
        schema_metadata = _schema_metadata(db)
        if canonical:
            epoch_map, decision_map = _canonical_identity_maps(db)
        else:
            epoch_map, decision_map = {}, {}
        report = {}
        for table in EXPECTED_TABLES:
            columns, rows = _table_rows(
                db,
                table,
                canonical=canonical,
                epoch_map=epoch_map,
                decision_map=decision_map,
            )
            report[table] = {
                "rows": len(rows),
                "sha256": _row_digest(rows),
                "columns": columns,
            }
        return {
            "schema_fingerprint": schema_metadata[2],
            "schema_metadata": schema_metadata,
            "tables": report,
        }
    finally:
        db.close()


def _compare_databases(
    left_path: Path,
    right_path: Path,
    *,
    canonical_rebuild: bool,
) -> dict[str, Any]:
    left = duckdb.connect(str(left_path), read_only=True)
    right = duckdb.connect(str(right_path), read_only=True)
    try:
        left_schema = _schema_metadata(left)
        right_schema = _schema_metadata(right)
        if left_schema != right_schema:
            raise RecoveryEquivalenceError("schema columns or DuckDB constraint metadata differ")
        if canonical_rebuild:
            left_epoch, left_decisions = _canonical_identity_maps(left)
            right_epoch, right_decisions = _canonical_identity_maps(right)
        else:
            left_epoch, left_decisions = {}, {}
            right_epoch, right_decisions = {}, {}

        compared = {}
        for table in EXPECTED_TABLES:
            left_columns, left_rows = _table_rows(
                left,
                table,
                canonical=canonical_rebuild,
                epoch_map=left_epoch,
                decision_map=left_decisions,
            )
            right_columns, right_rows = _table_rows(
                right,
                table,
                canonical=canonical_rebuild,
                epoch_map=right_epoch,
                decision_map=right_decisions,
            )
            if left_columns != right_columns:
                raise RecoveryEquivalenceError(f"{table}: ordered column definitions differ")
            if left_rows != right_rows:
                limit = min(len(left_rows), len(right_rows))
                mismatch = next(
                    (
                        index
                        for index in range(limit)
                        if left_rows[index] != right_rows[index]
                    ),
                    limit,
                )
                raise RecoveryEquivalenceError(
                    f"{table}: exact ordered row mismatch at index {mismatch}; "
                    f"left_rows={len(left_rows)}, right_rows={len(right_rows)}"
                )
            compared[table] = {
                "rows": len(left_rows),
                "sha256": _row_digest(left_rows),
            }
        return {
            "table_count": len(compared),
            "total_rows_compared": sum(item["rows"] for item in compared.values()),
            "canonical_rebuild": canonical_rebuild,
            "tables": compared,
        }
    finally:
        left.close()
        right.close()


def _run_worker_in_process(
    catalogue_path: Path,
    archive_root: Path,
    database_path: Path,
) -> worker.WorkerResult:
    return worker.run_worker(
        worker.WorkerConfig(
            catalogue_path=catalogue_path,
            archive_root=archive_root,
            database_path=database_path,
            full_catalogue=True,
        )
    )


def _run_worker_cli(
    catalogue_path: Path,
    archive_root: Path,
    database_path: Path,
) -> dict[str, Any]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(
        [str(TOOL_DIR), str(TEST_DIR), env.get("PYTHONPATH", "")]
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            str(TOOL_DIR / "normalized_ingestion_worker.py"),
            "--catalogue",
            str(catalogue_path),
            "--archive-root",
            str(archive_root),
            "--database",
            str(database_path),
            "--full-catalogue",
        ],
        cwd=str(TOOL_DIR),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RecoveryEquivalenceError(
            f"worker replay failed for {database_path} with exit {completed.returncode}: "
            f"stdout={completed.stdout!r}, stderr={completed.stderr!r}"
        )
    try:
        summary = json.loads(completed.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        raise RecoveryEquivalenceError(
            f"worker replay did not emit one valid JSON summary: {completed.stdout!r}"
        ) from exc
    return summary


def _child_verify(role: str, database_path: Path) -> dict[str, Any]:
    if role not in {"writer", "reader"}:
        raise ValueError("child verification role must be writer or reader")

    def inspect(db: duckdb.DuckDBPyConnection) -> dict[str, Any]:
        info = store_schema.preflight_normalized_store(db)
        table_names = db.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema='main' AND table_type='BASE TABLE'
            ORDER BY table_name
            """
        ).fetchall()
        counts = {
            table: db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for (table,) in table_names
        }
        table_hashes = {}
        for table in EXPECTED_TABLES:
            _columns, rows = _table_rows(db, table, canonical=False)
            table_hashes[table] = {
                "rows": len(rows),
                "sha256": _row_digest(rows),
            }
        return {
            "role": role,
            "schema_fingerprint": info.schema_fingerprint,
            "table_count": info.table_count,
            "total_rows": sum(counts.values()),
            "counts": counts,
            "table_hashes": table_hashes,
        }

    if role == "writer":
        with locked_duckdb_connection(database_path) as db:
            return inspect(db)
    db = duckdb.connect(str(database_path), read_only=True)
    try:
        return inspect(db)
    finally:
        db.close()


def _run_child_verify(role: str, database_path: Path) -> dict[str, Any]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(
        [str(TOOL_DIR), str(TEST_DIR), env.get("PYTHONPATH", "")]
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "--_child-verify",
            role,
            str(database_path),
        ],
        cwd=str(TOOL_DIR),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RecoveryEquivalenceError(
            f"{role} child reopen failed for {database_path}: "
            f"stdout={completed.stdout!r}, stderr={completed.stderr!r}"
        )
    try:
        return json.loads(completed.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        raise RecoveryEquivalenceError(
            f"{role} child did not return a valid verification object: {completed.stdout!r}"
        ) from exc


def _child_handoff(database_path: Path) -> tuple[int, dict[str, Any]]:
    started = time.perf_counter_ns()
    writer_first = _run_child_verify("writer", database_path)
    reader = _run_child_verify("reader", database_path)
    writer_after_reader = _run_child_verify("writer", database_path)
    if not (
        writer_first["counts"] == reader["counts"] == writer_after_reader["counts"]
        and writer_first["schema_fingerprint"]
        == reader["schema_fingerprint"]
        == writer_after_reader["schema_fingerprint"]
        and writer_first["table_hashes"]
        == reader["table_hashes"]
        == writer_after_reader["table_hashes"]
    ):
        raise RecoveryEquivalenceError("writer/read-only/writer process handoff changed database state")
    return time.perf_counter_ns() - started, writer_first


def _assert_complete_worker_summary(
    result: worker.WorkerResult,
    *,
    expected_action: str,
) -> None:
    if result.exit_code != worker.EXIT_COMPLETE:
        raise RecoveryEquivalenceError(f"worker returned {result.exit_code}: {result.summary!r}")
    summary = result.summary
    if (
        summary["csv"]["candidates"] != 10
        or summary["csv"]["actions"][expected_action] != 10
        or not summary["csv"]["complete"]
        or not summary["json"]["complete"]
        or summary["json"]["candidates"] != 1
        or summary["quarantined"] != 0
        or summary["retryable_failures"] != 0
        or summary["integrity_failures"] != 0
        or summary["fatal_failures"] != 0
    ):
        raise RecoveryEquivalenceError(
            f"worker summary does not prove ten-family + JSON {expected_action}: {summary!r}"
        )
    if expected_action == "BASELINE" and summary["json"]["inserted"] != 1:
        raise RecoveryEquivalenceError(f"initial JSON parent was not inserted: {summary!r}")
    if expected_action == "NOOP" and summary["json"]["noop"] != 1:
        raise RecoveryEquivalenceError(f"JSON replay was not a NOOP: {summary!r}")


def _assert_complete_store(database_path: Path) -> dict[str, int]:
    db = duckdb.connect(str(database_path), read_only=True)
    try:
        info = store_schema.preflight_normalized_store(db)
        if info.table_count != 29:
            raise RecoveryEquivalenceError(f"expected 29 tables, found {info.table_count}")
        counts = {
            table: db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            for table in EXPECTED_TABLES
        }
        required_nonempty = {
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            "collector_manifest_run_scope",
            "clock_source_manifest_bindings",
            "snapshot_object_facts",
            "snapshot_json_occurrences",
        }
        required_nonempty.update(table for pair in CSV_FAMILY_TABLES for table in pair)
        for table in required_nonempty:
            if counts[table] <= 0:
                raise RecoveryEquivalenceError(f"complete-store fixture left {table} empty")
        if (
            counts["tick_facts"] != 2
            or counts["tick_occurrence_quality"] != 2
            or counts["quote_snapshots"] != 2
            or counts["quote_snapshot_occurrence_quality"] != 2
            or counts["tick_poll_metrics"] != 2
            or counts["tick_poll_metric_occurrence_quality"] != 2
            or counts["source_path_epochs"] != 10
            or counts["source_path_checkpoints"] != 10
            or counts["source_path_control"] != 10
            or counts["source_admission_events"] != 10
            or counts["collector_manifest_run_scope"] != 1
            or counts["clock_source_manifest_bindings"] != 1
            or counts["snapshot_object_facts"] != 1
        ):
            raise RecoveryEquivalenceError(f"unexpected state or lineage population: {counts!r}")
        scope = db.execute(
            "SELECT scope_status FROM collector_manifest_run_scope"
        ).fetchone()
        if scope != ("VERIFIED_XAUUSD",):
            raise RecoveryEquivalenceError(f"manifest scope is not VERIFIED_XAUUSD: {scope!r}")
        states = {
            row[0]
            for row in db.execute("SELECT DISTINCT state FROM source_path_control").fetchall()
        }
        if states != {"ACTIVE"}:
            raise RecoveryEquivalenceError(f"expected all ten source paths ACTIVE, found {states!r}")
        event_types = {
            row[0]
            for row in db.execute("SELECT DISTINCT event_type FROM source_admission_events").fetchall()
        }
        if event_types != {"BASELINE_ACCEPTED"}:
            raise RecoveryEquivalenceError(f"unexpected baseline admission events: {event_types!r}")
        duplicate_looking_ticks = db.execute(
            """
            SELECT COUNT(*)
            FROM tick_facts
            WHERE tick_time_msc_server=1794996000000
              AND bid=4000.00
              AND ask=4000.10
            """
        ).fetchone()[0]
        if duplicate_looking_ticks != 2:
            raise RecoveryEquivalenceError(
                f"duplicate-looking same-millisecond tick occurrences were lost: {duplicate_looking_ticks}"
            )
        missing_quote = db.execute(
            """
            SELECT COUNT(*)
            FROM quote_snapshots
            WHERE status='missing' AND bid IS NULL AND ask IS NULL
              AND spread_price IS NULL AND last IS NULL AND volume_real IS NULL
            """
        ).fetchone()[0]
        if missing_quote != 1:
            raise RecoveryEquivalenceError(
                f"nullable missing-quote occurrence was not preserved: {missing_quote}"
            )
        child_count_mismatches = db.execute(
            """
            SELECT p.snapshot_object_id
            FROM snapshot_object_facts AS p
            LEFT JOIN snapshot_json_occurrences AS c
              ON c.parent_snapshot_object_id=p.snapshot_object_id
            GROUP BY p.snapshot_object_id, p.child_count
            HAVING p.child_count != COUNT(c.json_pointer)
            """
        ).fetchall()
        if child_count_mismatches:
            raise RecoveryEquivalenceError(
                f"JSON parent child_count differs from persisted child lineage: {child_count_mismatches!r}"
            )
        child_families = {
            row[0]
            for row in db.execute(
                "SELECT DISTINCT child_family FROM snapshot_json_occurrences"
            ).fetchall()
        }
        expected_child_families = {
            "completed_bar",
            "forming_bar",
            "measurement",
            "measurement_input_ref",
            "data_quality_issue",
            "external_macro",
            "external_event",
            "external_news",
            "external_context_nested_value",
            "provenance_source_ref",
            "calculation_version",
            "bar_raw_chunk_ref",
            "tick_raw_chunk_ref",
        }
        missing_families = expected_child_families - child_families
        if missing_families:
            raise RecoveryEquivalenceError(
                f"JSON child fixture omitted expected lineage families: {sorted(missing_families)}"
            )
        high_precision = db.execute(
            """
            SELECT value_json FROM snapshot_json_occurrences
            WHERE json_pointer='/measurements/0'
            """
        ).fetchone()
        if high_precision is None or "1.2345678901234567890123456789012345" not in high_precision[0]:
            raise RecoveryEquivalenceError("JSON child projection lost exact high-precision numeric value")
        nested_pointer = db.execute(
            """
            SELECT COUNT(*) FROM snapshot_json_occurrences
            WHERE json_pointer='/external_context/events/0/actual/nested~1key~0/1/deeper/0'
            """
        ).fetchone()[0]
        if nested_pointer != 1:
            raise RecoveryEquivalenceError("JSON nested RFC 6901 pointer/array lineage is missing")
        return counts
    finally:
        db.close()


def _assert_schema_constraint_drift_is_rejected(
    export_directory: Path,
    target_database: Path,
) -> None:
    with locked_duckdb_connection(target_database) as db:
        db.execute(f"IMPORT DATABASE {_sql_literal(export_directory)}")
    # DuckDB supports this nullability DDL. The column is not a PK; dropping
    # NOT NULL changes the pinned schema-v2 column/constraint fingerprint.
    with locked_duckdb_connection(target_database) as db:
        db.execute("ALTER TABLE tick_facts ALTER COLUMN bid DROP NOT NULL")
    db = duckdb.connect(str(target_database), read_only=True)
    try:
        try:
            store_schema.preflight_normalized_store(db)
        except store_schema.NormalizedStoreSchemaError:
            return
        raise RecoveryEquivalenceError(
            "schema-v2 preflight accepted a database with tick_facts.bid NOT NULL removed"
        )
    finally:
        db.close()


def _assert_incomplete_export_is_rejected(
    export_directory: Path,
    target_database: Path,
) -> None:
    damaged_export = export_directory.parent / "damaged-export"
    damaged_export.mkdir()
    schema_file = export_directory / "schema.sql"
    if not schema_file.is_file():
        raise RecoveryEquivalenceError("complete DuckDB export is missing schema.sql")
    shutil.copy2(schema_file, damaged_export / "schema.sql")
    rejected = False
    try:
        with locked_duckdb_connection(target_database) as db:
            db.execute(f"IMPORT DATABASE {_sql_literal(damaged_export)}")
    except Exception:
        rejected = True
    if not rejected:
        raise RecoveryEquivalenceError("DuckDB accepted an incomplete export without load.sql/data")
    if target_database.exists() and target_database.stat().st_size > 0:
        try:
            db = duckdb.connect(str(target_database), read_only=True)
        except Exception:
            # A database that cannot be reopened is not a valid restore either.
            return
        try:
            try:
                store_schema.preflight_normalized_store(db)
            except Exception:
                pass
            else:
                raise RecoveryEquivalenceError(
                    "incomplete import unexpectedly passed schema-v2 preflight"
                )
        finally:
            db.close()


def _process_profile(root: Path) -> dict[str, Any]:
    fixture_started_ns = time.perf_counter_ns()
    source_root = root / "source"
    source_root.mkdir(parents=True)
    catalogue_path = source_root / "index.sqlite3"
    archive_root = source_root / "archive"
    archive_root.mkdir()
    scratch_root = root / "scratch"
    scratch_root.mkdir()
    connection = catalogue.connect_catalogue(catalogue_path)
    connection.close()
    _register_csv_sources(
        catalogue_path,
        archive_root,
        source_run_id="m11-4-complete-store",
    )
    _register_json_snapshot(catalogue_path, archive_root)
    source_hashes_before = _source_file_hashes(catalogue_path, archive_root)
    fixture_elapsed_ns = time.perf_counter_ns() - fixture_started_ns

    source_database = scratch_root / "source-built.duckdb"
    imported_database = scratch_root / "restored-import.duckdb"
    rebuilt_database = scratch_root / "clean-source-rebuild.duckdb"
    damaged_database = scratch_root / "damaged-import.duckdb"
    constraint_drift_database = scratch_root / "constraint-drift.duckdb"
    export_directory = scratch_root / "source-export"

    _initialize_database(source_database)
    first_started_ns = time.perf_counter_ns()
    first = _run_worker_in_process(catalogue_path, archive_root, source_database)
    first_elapsed_ns = time.perf_counter_ns() - first_started_ns
    _assert_complete_worker_summary(first, expected_action="BASELINE")
    source_counts = _assert_complete_store(source_database)

    export_started_ns = time.perf_counter_ns()
    with locked_duckdb_connection(source_database) as db:
        db.execute(f"EXPORT DATABASE {_sql_literal(export_directory)} (FORMAT parquet)")
    export_elapsed_ns = time.perf_counter_ns() - export_started_ns
    if not (export_directory / "schema.sql").is_file() or not (export_directory / "load.sql").is_file():
        raise RecoveryEquivalenceError("DuckDB export did not produce schema.sql and load.sql")
    if not list(export_directory.rglob("*.parquet")):
        raise RecoveryEquivalenceError("DuckDB export produced no Parquet table data")

    import_started_ns = time.perf_counter_ns()
    with locked_duckdb_connection(imported_database) as db:
        db.execute(f"IMPORT DATABASE {_sql_literal(export_directory)}")
    import_elapsed_ns = time.perf_counter_ns() - import_started_ns
    try:
        imported_counts = _assert_complete_store(imported_database)
    except store_schema.NormalizedStoreSchemaError as exc:
        # Keep preflight fail-closed, but expose the exact metadata delta before
        # the temporary harness cleans up the source and restored databases.
        diagnostic = _schema_fingerprint_difference(
            source_database,
            imported_database,
        )
        raise RecoveryEquivalenceError(
            "restored DB2 failed schema-v2 preflight before row comparison: "
            f"{exc}; raw source-vs-restored schema fingerprint difference="
            + json.dumps(diagnostic, sort_keys=True, separators=(",", ":"), default=str)
        ) from exc
    if imported_counts != source_counts:
        raise RecoveryEquivalenceError("restored import table counts differ from source-built database")
    exact_comparison_started_ns = time.perf_counter_ns()
    exact_comparison = _compare_databases(
        source_database,
        imported_database,
        canonical_rebuild=False,
    )
    exact_comparison_elapsed_ns = time.perf_counter_ns() - exact_comparison_started_ns

    _assert_incomplete_export_is_rejected(export_directory, damaged_database)
    _assert_schema_constraint_drift_is_rejected(
        export_directory,
        constraint_drift_database,
    )

    _initialize_database(rebuilt_database)
    rebuild_started_ns = time.perf_counter_ns()
    rebuilt = _run_worker_in_process(catalogue_path, archive_root, rebuilt_database)
    rebuild_elapsed_ns = time.perf_counter_ns() - rebuild_started_ns
    _assert_complete_worker_summary(rebuilt, expected_action="BASELINE")
    rebuilt_counts = _assert_complete_store(rebuilt_database)
    if rebuilt_counts != source_counts:
        raise RecoveryEquivalenceError("clean-source rebuild table counts differ from source-built database")

    canonical_compare_started_ns = time.perf_counter_ns()
    rebuild_comparison = _compare_databases(
        source_database,
        rebuilt_database,
        canonical_rebuild=True,
    )
    imported_rebuild_comparison = _compare_databases(
        imported_database,
        rebuilt_database,
        canonical_rebuild=True,
    )
    canonical_compare_elapsed_ns = time.perf_counter_ns() - canonical_compare_started_ns

    # Prove that the comparator catches fact, provenance/quality and JSON-child drift.
    negative_probe_started_ns = time.perf_counter_ns()
    db = duckdb.connect(str(imported_database), read_only=True)
    try:
        fact_epoch, fact_ordinal, fact_bid = db.execute(
            "SELECT source_epoch_id, data_record_ordinal, bid FROM tick_facts ORDER BY source_epoch_id, data_record_ordinal LIMIT 1"
        ).fetchone()
        quality_epoch, quality_ordinal, quality_hash, quality_issues = db.execute(
            """
            SELECT source_epoch_id, data_record_ordinal, source_sha256, issue_codes_json
            FROM tick_occurrence_quality
            ORDER BY source_epoch_id, data_record_ordinal LIMIT 1
            """
        ).fetchone()
        child_parent, child_pointer, child_value = db.execute(
            """
            SELECT parent_snapshot_object_id, json_pointer, value_json
            FROM snapshot_json_occurrences ORDER BY parent_snapshot_object_id, json_pointer LIMIT 1
            """
        ).fetchone()
    finally:
        db.close()

    def reject_tamper(table: str, select_key: tuple[Any, ...], update_sql: str, new_value: Any, restore_value: Any) -> None:
        with locked_duckdb_connection(imported_database) as writable:
            writable.execute(update_sql, (new_value, *select_key))
        try:
            try:
                _compare_databases(
                    source_database,
                    imported_database,
                    canonical_rebuild=False,
                )
            except RecoveryEquivalenceError as exc:
                if table not in str(exc):
                    raise RecoveryEquivalenceError(
                        f"tampered {table} was rejected for the wrong reason: {exc}"
                    ) from exc
            else:
                raise RecoveryEquivalenceError(
                    f"exact comparator failed to detect deliberate {table} drift"
                )
        finally:
            with locked_duckdb_connection(imported_database) as writable:
                writable.execute(update_sql, (restore_value, *select_key))
        _compare_databases(
            source_database,
            imported_database,
            canonical_rebuild=False,
        )

    reject_tamper(
        "tick_facts",
        (fact_epoch, fact_ordinal),
        "UPDATE tick_facts SET bid=? WHERE source_epoch_id=? AND data_record_ordinal=?",
        fact_bid + Decimal("0.01"),
        fact_bid,
    )
    changed_hash = "f" * 64 if quality_hash != "f" * 64 else "e" * 64
    reject_tamper(
        "tick_occurrence_quality",
        (quality_epoch, quality_ordinal),
        """
        UPDATE tick_occurrence_quality SET source_sha256=?
        WHERE source_epoch_id=? AND data_record_ordinal=?
        """,
        changed_hash,
        quality_hash,
    )
    reject_tamper(
        "tick_occurrence_quality",
        (quality_epoch, quality_ordinal),
        """
        UPDATE tick_occurrence_quality SET issue_codes_json=?
        WHERE source_epoch_id=? AND data_record_ordinal=?
        """,
        quality_issues + " ",
        quality_issues,
    )
    reject_tamper(
        "snapshot_json_occurrences",
        (child_parent, child_pointer),
        """
        UPDATE snapshot_json_occurrences SET value_json=?
        WHERE parent_snapshot_object_id=? AND json_pointer=?
        """,
        child_value + " ",
        child_value,
    )
    negative_probe_elapsed_ns = time.perf_counter_ns() - negative_probe_started_ns

    handoff_elapsed_ns = 0
    handoff_states = {}
    for label, database_path in (
        ("source", source_database),
        ("imported", imported_database),
        ("rebuilt", rebuilt_database),
    ):
        elapsed, state = _child_handoff(database_path)
        handoff_elapsed_ns += elapsed
        handoff_states[label] = state

    replay_started_ns = time.perf_counter_ns()
    before_replay = {
        "source": _database_report(source_database),
        "imported": _database_report(imported_database),
        "rebuilt": _database_report(rebuilt_database),
    }
    replay_summaries = {}
    for label, database_path in (
        ("source", source_database),
        ("imported", imported_database),
        ("rebuilt", rebuilt_database),
    ):
        summary = _run_worker_cli(catalogue_path, archive_root, database_path)
        if (
            summary["exit_status"] != worker.EXIT_COMPLETE
            or summary["csv"]["actions"]["NOOP"] != 10
            or summary["csv"]["actions"]["BASELINE"] != 0
            or summary["json"]["noop"] != 1
            or summary["json"]["inserted"] != 0
            or not summary["csv"]["complete"]
            or not summary["json"]["complete"]
        ):
            raise RecoveryEquivalenceError(
                f"{label} worker replay was not ten CSV NOOP + one JSON NOOP: {summary!r}"
            )
        replay_summaries[label] = summary

    after_replay = {
        "source": _database_report(source_database),
        "imported": _database_report(imported_database),
        "rebuilt": _database_report(rebuilt_database),
    }
    if before_replay != after_replay:
        raise RecoveryEquivalenceError("worker replay changed persisted facts, quality, lineage or state")
    replay_elapsed_ns = time.perf_counter_ns() - replay_started_ns

    _compare_databases(source_database, imported_database, canonical_rebuild=False)
    final_rebuild_comparison = _compare_databases(
        source_database,
        rebuilt_database,
        canonical_rebuild=True,
    )
    if _source_file_hashes(catalogue_path, archive_root) != source_hashes_before:
        raise RecoveryEquivalenceError("worker/recovery tests modified the immutable source catalogue or archive")

    report = {
        "status": "M11_4_SYNTHETIC_FULL_STORE_RECOVERY_EQUIVALENCE_PASS",
        "synthetic_only": True,
        "market_observations": 0,
        "schema_version": store_schema.SCHEMA_VERSION,
        "table_count": len(EXPECTED_TABLES),
        "source_table_counts": source_counts,
        "worker_initial_summary": first.summary,
        "worker_rebuild_summary": rebuilt.summary,
        "exact_source_to_import": exact_comparison,
        "canonical_source_to_rebuild": final_rebuild_comparison,
        "canonical_import_to_rebuild": imported_rebuild_comparison,
        "negative_drift_probes": {
            "tick_fact_value_detected": True,
            "tick_source_provenance_detected": True,
            "tick_quality_issue_detected": True,
            "json_child_value_detected": True,
        },
        "damaged_export_rejected": True,
        "schema_constraint_drift_rejected": True,
        "child_process_handoff": {
            "writer_reader_writer_passed_for": sorted(handoff_states),
            "total_elapsed_ns": handoff_elapsed_ns,
        },
        "replay_noop": {
            label: {
                "csv_noop": summary["csv"]["actions"]["NOOP"],
                "json_noop": summary["json"]["noop"],
            }
            for label, summary in replay_summaries.items()
        },
        "source_catalogue_archive_unchanged": True,
        "phase_elapsed_ns": {
            "fixture_and_source_registration": fixture_elapsed_ns,
            "initial_worker": first_elapsed_ns,
            "export": export_elapsed_ns,
            "import": import_elapsed_ns,
            "exact_restore_comparison": exact_comparison_elapsed_ns,
            "clean_source_rebuild": rebuild_elapsed_ns,
            "canonical_rebuild_comparison": canonical_compare_elapsed_ns,
            "negative_drift_probes": negative_probe_elapsed_ns,
            "process_handoff": handoff_elapsed_ns,
            "replay": replay_elapsed_ns,
        },
        "resource_observations": {
            "process_peak_rss_bytes": _process_peak_rss_bytes(),
            "child_process_peak_rss_platform_units": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "source_catalogue_bytes": catalogue_path.stat().st_size,
            "compressed_source_archive_bytes": sum(
                item.stat().st_size for item in archive_root.rglob("*") if item.is_file()
            ),
            "source_duckdb_and_wal_bytes": _database_file_bytes(source_database),
            "imported_duckdb_and_wal_bytes": _database_file_bytes(imported_database),
            "rebuilt_duckdb_and_wal_bytes": _database_file_bytes(rebuilt_database),
            "export_directory_bytes": _tree_bytes(export_directory),
            "scratch_tree_bytes_before_cleanup": _tree_bytes(scratch_root),
        },
        "cadence_slo_assigned": False,
        "cadence_slo_note": (
            "A numerical SLO is not derived from synthetic fixtures. It requires a separately reviewed "
            "exact LIVE/HFMarketsKE-Live2/XAUUSD source population, observed arrival cadence and a "
            "confirmatory resource profile."
        ),
    }
    return report


class NormalizedStoreRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="xauusd-m11-4-recovery-")
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_full_schema_v2_export_import_rebuild_reopen_replay_and_profile(self) -> None:
        report = _process_profile(self.root)
        self.assertEqual(report["status"], "M11_4_SYNTHETIC_FULL_STORE_RECOVERY_EQUIVALENCE_PASS")
        self.assertTrue(report["synthetic_only"])
        self.assertEqual(report["market_observations"], 0)
        self.assertEqual(report["table_count"], 29)
        self.assertEqual(report["exact_source_to_import"]["table_count"], 29)
        self.assertEqual(report["canonical_source_to_rebuild"]["table_count"], 29)
        self.assertEqual(report["canonical_import_to_rebuild"]["table_count"], 29)
        self.assertEqual(
            report["replay_noop"],
            {
                "source": {"csv_noop": 10, "json_noop": 1},
                "imported": {"csv_noop": 10, "json_noop": 1},
                "rebuilt": {"csv_noop": 10, "json_noop": 1},
            },
        )
        self.assertTrue(report["damaged_export_rejected"])
        self.assertTrue(report["schema_constraint_drift_rejected"])
        print("M11_4_RECOVERY_PROFILE " + json.dumps(report, sort_keys=True, separators=(",", ":")))
        self.temporary.cleanup()
        self.assertFalse(self.root.exists(), "M11.4 recovery scratch root was not removed")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--_child-verify":
        try:
            print(json.dumps(_child_verify(sys.argv[2], Path(sys.argv[3])), sort_keys=True))
            raise SystemExit(0)
        except Exception as exc:
            print(f"M11_4_CHILD_VERIFY_ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
            raise SystemExit(1)
    unittest.main()
