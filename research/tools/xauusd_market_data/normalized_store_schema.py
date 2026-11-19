"""Explicit setup and fail-closed preflight for the normalized research store.

This module is the only setup entry point for the combined ten-family CSV
projection and immutable JSON snapshot lineage schema. Worker code must call
preflight_normalized_store(); it must never call the initializer as a fallback.
"""

from __future__ import annotations

import hashlib
import stat
from dataclasses import dataclass
from pathlib import Path

import duckdb

from json_snapshot_storage import initialize_json_snapshot_schema
from source_family_dispatch import initialize_source_family_storage


SCHEMA_NAME = "xauusd-normalized-research-store"
SCHEMA_VERSION = 1
SCHEMA_TABLE = "normalized_store_schema"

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



def _required_schema_fingerprint(
    db: duckdb.DuckDBPyConnection,
) -> str:
    rows = db.execute(
        """
        SELECT table_name, column_name, data_type, ordinal_position, is_nullable
        FROM information_schema.columns
        WHERE table_schema='main'
        """
    ).fetchall()
    selected = sorted(
        tuple(row)
        for row in rows
        if row[0] in REQUIRED_TABLES
    )
    present = {row[0] for row in selected}
    if present != REQUIRED_TABLES:
        missing = REQUIRED_TABLES - present
        raise NormalizedStoreSchemaError(
            "normalized store required table columns are missing: "
            + ", ".join(sorted(missing))
        )
    canonical = "\n".join(
        "\t".join(str(value) for value in row)
        for row in selected
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def preflight_normalized_store(
    db: duckdb.DuckDBPyConnection,
) -> NormalizedStoreSchemaInfo:
    """Verify schema marker and every required fact/control table; never mutate."""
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

    missing = REQUIRED_TABLES - tables
    if missing:
        raise NormalizedStoreSchemaError(
            "normalized store is missing required tables: "
            + ", ".join(sorted(missing))
        )

    actual_fingerprint = _required_schema_fingerprint(db)
    if stored_fingerprint != actual_fingerprint:
        raise NormalizedStoreSchemaError(
            "normalized store table/column schema fingerprint differs from its initialized version"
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
        schema_fingerprint = _required_schema_fingerprint(db)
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
