"""Explicit setup and fail-closed preflight for the normalized research store.

This module is the only setup entry point for the combined ten-family CSV
projection and immutable JSON snapshot lineage schema. Worker code must call
preflight_normalized_store(); it must never call the initializer as a fallback.
"""

from __future__ import annotations

import hashlib
import json
import stat
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import duckdb

from json_snapshot_storage import initialize_json_snapshot_schema
from source_family_dispatch import initialize_source_family_storage


SCHEMA_NAME = "xauusd-normalized-research-store"
SCHEMA_VERSION = 2
SCHEMA_TABLE = "normalized_store_schema"
SUPPORTED_DUCKDB_VERSION = "2.0.0"
EXPECTED_SCHEMA_FINGERPRINT = "094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208"

_SCHEMA_CONSTRAINT_FIELDS = (
    "schema_name",
    "table_name",
    "constraint_index",
    "constraint_type",
    "constraint_text",
    "expression",
    "constraint_column_indexes",
    "constraint_column_names",
    "constraint_name",
    "referenced_table",
    "referenced_column_names",
)

REQUIRED_TABLES = frozenset({
    "source_path_epochs",
    "source_path_checkpoints",
    "source_path_control",
    "source_admission_events",
    "tick_occurrence_quality",
    "tick_facts",
    "tick_poll_metric_occurrence_quality",
    "tick_poll_metrics",
    "collector_event_occurrence_quality",
    "collector_events",
    "quote_snapshot_occurrence_quality",
    "quote_snapshots",
    "collector_manifest_occurrence_quality",
    "collector_manifest_entries",
    "collector_manifest_run_scope",
    "clock_sample_occurrence_quality",
    "clock_samples",
    "clock_source_manifest_bindings",
    "completed_bar_occurrence_quality",
    "completed_bars",
    "forming_bar_sample_occurrence_quality",
    "forming_bar_samples",
    "session_schedule_occurrence_quality",
    "session_schedules",
    "symbol_specification_occurrence_quality",
    "symbol_specifications",
    "snapshot_object_facts",
    "snapshot_json_occurrences",
})


class NormalizedStoreSchemaError(RuntimeError):
    """The existing normalized database is missing or has incompatible schema."""


@dataclass(frozen=True)
class NormalizedStoreSchemaInfo:
    schema_name: str
    schema_version: int
    schema_fingerprint: str
    table_count: int


def require_existing_database_file(database_path: str | Path) -> Path:
    """Validate an existing non-empty regular database file without opening it.

    This guard deliberately does not create parent directories, files, or
    DuckDB databases. A later connection must still pass schema preflight.
    """
    path = Path(database_path).expanduser()
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise NormalizedStoreSchemaError(
            f"normalized DuckDB database does not exist: {path}"
        ) from exc
    except OSError as exc:
        raise NormalizedStoreSchemaError(
            f"cannot inspect normalized DuckDB database path {path}: {exc}"
        ) from exc

    if stat.S_ISLNK(info.st_mode):
        raise NormalizedStoreSchemaError(
            f"normalized DuckDB database path must not be a symlink: {path}"
        )
    if not stat.S_ISREG(info.st_mode):
        raise NormalizedStoreSchemaError(
            f"normalized DuckDB database path must be a regular file: {path}"
        )
    if info.st_size <= 0:
        raise NormalizedStoreSchemaError(
            f"normalized DuckDB database file is empty: {path}"
        )
    try:
        return path.resolve(strict=True)
    except OSError as exc:
        raise NormalizedStoreSchemaError(
            f"cannot resolve normalized DuckDB database path {path}: {exc}"
        ) from exc


def _main_tables(db: duckdb.DuckDBPyConnection) -> frozenset[str]:
    rows = db.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema='main' AND table_type='BASE TABLE'
        """
    ).fetchall()
    return frozenset(row[0] for row in rows)


def _require_supported_duckdb_runtime() -> None:
    version = getattr(duckdb, "__version__", None)
    if version != SUPPORTED_DUCKDB_VERSION:
        raise NormalizedStoreSchemaError(
            "normalized store requires DuckDB "
            f"{SUPPORTED_DUCKDB_VERSION}; found {version!r}"
        )


def _constraint_metadata_fields(
    db: duckdb.DuckDBPyConnection,
) -> tuple[str, ...]:
    """Return the exact constraint metadata fields supported by this runtime."""
    metadata = db.execute("SELECT * FROM duckdb_constraints() LIMIT 0")
    available_fields = {item[0] for item in metadata.description}
    constraint_fields = list(_SCHEMA_CONSTRAINT_FIELDS)
    if "is_deferred" in available_fields:
        constraint_fields.append("is_deferred")
    missing_fields = sorted(set(constraint_fields) - available_fields)
    if missing_fields:
        raise NormalizedStoreSchemaError(
            "DuckDB constraint metadata is incomplete: "
            + ", ".join(missing_fields)
        )
    return tuple(constraint_fields)


def _read_required_schema_components(
    db: duckdb.DuckDBPyConnection,
) -> tuple[tuple[tuple[object, ...], ...], tuple[str, ...], tuple[tuple[object, ...], ...]]:
    """Read exact v2 table columns and raw constraint metadata."""
    expected_tables = REQUIRED_TABLES | {SCHEMA_TABLE}
    actual_tables = _main_tables(db)
    if actual_tables != expected_tables:
        missing = expected_tables - actual_tables
        unexpected = actual_tables - expected_tables
        details = []
        if missing:
            details.append("missing: " + ", ".join(sorted(missing)))
        if unexpected:
            details.append("unexpected: " + ", ".join(sorted(unexpected)))
        raise NormalizedStoreSchemaError(
            "normalized store main-table set differs from the versioned contract ("
            + "; ".join(details)
            + ")"
        )

    table_names = sorted(expected_tables)
    placeholders = ",".join("?" for _ in table_names)
    columns = tuple(
        tuple(row)
        for row in db.execute(
            f"""
            SELECT table_name, column_name, data_type,
                   ordinal_position, is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'main'
              AND table_name IN ({placeholders})
            ORDER BY table_name, ordinal_position
            """,
            table_names,
        ).fetchall()
    )
    if {row[0] for row in columns} != expected_tables:
        raise NormalizedStoreSchemaError(
            "normalized store is missing required table columns"
        )

    constraint_fields = _constraint_metadata_fields(db)
    selected_fields = ", ".join(constraint_fields)
    constraints = tuple(
        tuple(row)
        for row in db.execute(
            f"""
            SELECT {selected_fields}
            FROM duckdb_constraints()
            WHERE schema_name = 'main'
              AND table_name IN ({placeholders})
            ORDER BY schema_name, table_name, constraint_index
            """,
            table_names,
        ).fetchall()
    )
    return columns, constraint_fields, constraints


def _raw_schema_fingerprint(
    columns: tuple[tuple[object, ...], ...],
    constraint_fields: tuple[str, ...],
    constraints: tuple[tuple[object, ...], ...],
) -> str:
    """Preserve the original pinned fingerprint over pristine DDL ordering."""
    payload = {
        "columns": [list(row) for row in columns],
        "constraint_fields": list(constraint_fields),
        "constraints": [list(row) for row in constraints],
    }
    canonical = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _semantic_constraint_rows(
    constraints: tuple[tuple[object, ...], ...] | list[tuple[object, ...]],
    constraint_fields: tuple[str, ...] | list[str],
) -> tuple[str, ...]:
    """Canonical constraint multiset, excluding only positional constraint_index.

    DuckDB documents constraint_index as the constraint's position in its table
    definition. EXPORT/IMPORT may reconstruct the same constraints at different
    positions. All semantic fields, including generated names and FK targets,
    remain part of this signature.
    """
    try:
        positional_index = tuple(constraint_fields).index("constraint_index")
    except ValueError as exc:
        raise NormalizedStoreSchemaError(
            "DuckDB constraint metadata has no constraint_index field"
        ) from exc

    canonical_rows = []
    for row in constraints:
        if len(row) != len(constraint_fields):
            raise NormalizedStoreSchemaError(
                "DuckDB constraint metadata row does not match its field declaration"
            )
        semantic_values = [
            value
            for index, value in enumerate(row)
            if index != positional_index
        ]
        canonical_rows.append(
            json.dumps(
                semantic_values,
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            )
        )
    # Keep duplicate constraints significant: this is a multiset, not a set.
    return tuple(sorted(canonical_rows))


@lru_cache(maxsize=1)
def _reference_schema_contract(
) -> tuple[
    tuple[tuple[object, ...], ...],
    tuple[str, ...],
    tuple[str, ...],
    str,
]:
    """Build and pin the expected schema contract from the checked-in DDL.

    The reference database is in-memory and never touches a user's database
    file. Its original positional fingerprint must still match the checked-in
    v2 constant, so a DDL change cannot silently redefine the contract.
    """
    reference_db = duckdb.connect(":memory:")
    try:
        initialize_source_family_storage(reference_db)
        initialize_json_snapshot_schema(reference_db)
        reference_db.execute(
            f"""
            CREATE TABLE {SCHEMA_TABLE} (
                schema_name VARCHAR PRIMARY KEY,
                schema_version INTEGER NOT NULL,
                schema_fingerprint VARCHAR NOT NULL,
                initialized_at TIMESTAMP NOT NULL
            )
            """
        )
        columns, constraint_fields, constraints = _read_required_schema_components(
            reference_db
        )
        pinned_fingerprint = _raw_schema_fingerprint(
            columns,
            constraint_fields,
            constraints,
        )
        if pinned_fingerprint != EXPECTED_SCHEMA_FINGERPRINT:
            raise NormalizedStoreSchemaError(
                "checked-in schema v2 DDL no longer matches its independently pinned fingerprint: "
                f"{pinned_fingerprint}"
            )
        return (
            columns,
            constraint_fields,
            _semantic_constraint_rows(constraints, constraint_fields),
            pinned_fingerprint,
        )
    finally:
        reference_db.close()


def _required_schema_fingerprint(
    db: duckdb.DuckDBPyConnection,
) -> str:
    """Validate exact v2 semantics while tolerating catalog-position changes."""
    actual_columns, actual_fields, actual_constraints = (
        _read_required_schema_components(db)
    )
    (
        expected_columns,
        expected_fields,
        expected_semantic_constraints,
        expected_fingerprint,
    ) = _reference_schema_contract()

    if actual_columns != expected_columns:
        raise NormalizedStoreSchemaError(
            "normalized store live column fingerprint differs from the checked-in schema v2 contract"
        )
    if actual_fields != expected_fields:
        raise NormalizedStoreSchemaError(
            "normalized store DuckDB constraint metadata fields differ from the checked-in schema v2 contract"
        )

    actual_semantic_constraints = _semantic_constraint_rows(
        actual_constraints,
        actual_fields,
    )
    expected_counts = Counter(expected_semantic_constraints)
    actual_counts = Counter(actual_semantic_constraints)
    if actual_counts != expected_counts:
        missing = list((expected_counts - actual_counts).elements())
        unexpected = list((actual_counts - expected_counts).elements())
        raise NormalizedStoreSchemaError(
            "normalized store live semantic constraint fingerprint differs from the checked-in schema v2 contract "
            f"(missing={len(missing)}, unexpected={len(unexpected)}, "
            f"missing_sample={missing[:3]!r}, unexpected_sample={unexpected[:3]!r})"
        )

    # Return the original pinned fingerprint. The live constraints have been
    # matched as a multiset against the exact DDL that independently produces
    # this value; only their non-semantic catalog positions were normalized.
    return expected_fingerprint


def preflight_normalized_store(
    db: duckdb.DuckDBPyConnection,
) -> NormalizedStoreSchemaInfo:
    """Verify the exact pinned v2 schema and marker; never mutate."""
    _require_supported_duckdb_runtime()
    tables = _main_tables(db)
    if SCHEMA_TABLE not in tables:
        raise NormalizedStoreSchemaError(
            "normalized store has no explicit schema initialization marker"
        )

    columns = {
        row[1]
        for row in db.execute(
            f"PRAGMA table_info('{SCHEMA_TABLE}')"
        ).fetchall()
    }
    required_metadata_columns = {
        "schema_name", "schema_version", "schema_fingerprint", "initialized_at"
    }
    if not required_metadata_columns.issubset(columns):
        raise NormalizedStoreSchemaError(
            "normalized store schema marker has an incomplete column set"
        )

    metadata = db.execute(
        f"SELECT schema_name, schema_version, schema_fingerprint FROM {SCHEMA_TABLE}"
    ).fetchall()
    if len(metadata) != 1:
        raise NormalizedStoreSchemaError(
            "normalized store must contain exactly one schema marker row"
        )
    schema_name, schema_version, stored_fingerprint = metadata[0]
    if schema_name != SCHEMA_NAME or schema_version != SCHEMA_VERSION:
        raise NormalizedStoreSchemaError(
            "normalized store schema marker is incompatible: "
            f"expected {SCHEMA_NAME!r} version {SCHEMA_VERSION}, "
            f"found {schema_name!r} version {schema_version!r}"
        )

    expected_tables = REQUIRED_TABLES | {SCHEMA_TABLE}
    if tables != expected_tables:
        missing = expected_tables - tables
        unexpected = tables - expected_tables
        details = []
        if missing:
            details.append("missing: " + ", ".join(sorted(missing)))
        if unexpected:
            details.append("unexpected: " + ", ".join(sorted(unexpected)))
        raise NormalizedStoreSchemaError(
            "normalized store main-table set differs from the versioned contract ("
            + "; ".join(details)
            + ")"
        )

    actual_fingerprint = _required_schema_fingerprint(db)
    if stored_fingerprint != EXPECTED_SCHEMA_FINGERPRINT:
        raise NormalizedStoreSchemaError(
            "normalized store marker fingerprint differs from the checked-in schema v2 fingerprint"
        )
    if actual_fingerprint != EXPECTED_SCHEMA_FINGERPRINT:
        raise NormalizedStoreSchemaError(
            "normalized store live column/constraint fingerprint differs from the checked-in schema v2 fingerprint"
        )

    return NormalizedStoreSchemaInfo(
        schema_name=SCHEMA_NAME,
        schema_version=SCHEMA_VERSION,
        schema_fingerprint=actual_fingerprint,
        table_count=len(tables),
    )


def initialize_normalized_store(
    db: duckdb.DuckDBPyConnection,
) -> NormalizedStoreSchemaInfo:
    """Explicitly initialize a pristine DuckDB database in one transaction.

    Existing initialized stores are validated and returned unchanged. Existing
    user tables without the version marker are not silently adopted or repaired.
    """
    _require_supported_duckdb_runtime()
    existing = _main_tables(db)
    if SCHEMA_TABLE in existing:
        return preflight_normalized_store(db)
    if existing:
        raise NormalizedStoreSchemaError(
            "refusing to adopt a non-empty unversioned DuckDB database; "
            "use a separately reviewed migration"
        )

    db.execute("BEGIN TRANSACTION")
    try:
        initialize_source_family_storage(db)
        initialize_json_snapshot_schema(db)
        db.execute(
            f"""
            CREATE TABLE {SCHEMA_TABLE} (
                schema_name VARCHAR PRIMARY KEY,
                schema_version INTEGER NOT NULL,
                schema_fingerprint VARCHAR NOT NULL,
                initialized_at TIMESTAMP NOT NULL
            )
            """
        )
        schema_fingerprint = _required_schema_fingerprint(db)
        if schema_fingerprint != EXPECTED_SCHEMA_FINGERPRINT:
            raise NormalizedStoreSchemaError(
                "initializer DDL does not match the independently pinned schema v2 fingerprint: "
                f"{schema_fingerprint}"
            )
        db.execute(
            f"""
            INSERT INTO {SCHEMA_TABLE}
                (schema_name, schema_version, schema_fingerprint, initialized_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (SCHEMA_NAME, SCHEMA_VERSION, schema_fingerprint),
        )
        info = preflight_normalized_store(db)
        db.execute("COMMIT")
        return info
    except BaseException:
        try:
            db.execute("ROLLBACK")
        except Exception:
            pass
        raise
