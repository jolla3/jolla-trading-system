#!/usr/bin/env python3
"""Read-only SQLite catalogue snapshots and immutable tick-archive verification.

This module is deliberately not imported by ingest.py. It reads one logical
source path from a short SQLite read transaction, closes that transaction,
then verifies immutable gzip/CSV objects before returning admission inputs.
It never accesses MT5 Common Files and never writes or migrates SQLite.
"""

from __future__ import annotations

import csv
import errno
import gzip
import hashlib
import re
import sqlite3
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from archive_catalogue import header_fingerprint, safe_join, source_object_id
from csv_records import read_csv_records
from source_admission import (
    AcceptedCheckpoint,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
    SourcePathKey,
    VerifiedTickSource,
    AdmissionResult,
    apply_catalogue_failure,
)
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    COLLECTOR_EVENTS_SOURCE_NAMESPACE,
    COLLECTOR_EVENTS_V1_HEADERS,
    KNOWN_V105_MALFORMED_EVENT_DETAIL_PREFIX,
    KNOWN_V105_MALFORMED_EVENT_ORDINAL,
    KNOWN_V105_MALFORMED_EVENT_PATH,
    KNOWN_V105_MALFORMED_EVENT_RUN_ID,
    KNOWN_V105_MALFORMED_EVENT_RUN_ID_FIELD,
    KNOWN_V105_MALFORMED_EVENT_SHA256,
    KNOWN_V105_MALFORMED_EVENT_SURPLUS_FIELD,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    SOURCE_CONTRACTS,
    SUPPORTED_NORMALIZED_COLLECTOR_VERSIONS,
    CsvSourceContract,
    SourceContractError,
    TICK_SOURCE_CONTRACT,
    source_contract_for_namespace,
    validate_source_key,
)


EXPECTED_MODE = "LIVE"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"
SOURCE_NAMESPACE = "hfm-mt5-ticks-v1"
REQUIRED_TICK_HEADERS = {
    "symbol",
    "run_id",
    "batch_sequence",
    "tick_sequence",
    "tick_time_server",
    "tick_time_msc_server",
    "flags",
    "bid",
    "ask",
}
READ_BATCH_SIZE = 256
MAX_INVENTORY_PAGE_SIZE = 512
DEFAULT_INVENTORY_PAGE_SIZE = 128
HASH_BLOCK_SIZE = 1024 * 1024


class CatalogueSnapshotError(RuntimeError):
    """Base class for typed catalogue snapshot failures."""


class CatalogueUnavailableError(CatalogueSnapshotError):
    """The catalogue or filesystem is temporarily unavailable; do not quarantine."""


class CatalogueIntegrityError(CatalogueSnapshotError):
    """The readable catalogue/archive evidence is inconsistent or untrusted."""

    def __init__(
        self,
        reason_code: str,
        detail: str,
        *,
        observed_observation_id: int | None = None,
        source_object_id: str | None = None,
        observed_relationship: str | None = None,
    ) -> None:
        super().__init__(detail)
        self.reason_code = reason_code
        self.detail = detail
        self.observed_observation_id = observed_observation_id
        self.source_object_id = source_object_id
        self.observed_relationship = observed_relationship


@dataclass(frozen=True)
class SnapshotBundle:
    snapshot: PathSnapshot
    exact_prefix_matches_checkpoint: bool | None
    accepted_prefix_sha256: str
    verified_tick_source: VerifiedTickSource


@dataclass(frozen=True)
class SourcePathInventoryCursor:
    """Stable keyset cursor for the read-only CSV source-path inventory."""

    run_id: str
    sort_priority: int
    source_relative_path: str


@dataclass(frozen=True)
class SourcePathInventoryPage:
    keys: tuple[SourcePathKey, ...]
    next_cursor: SourcePathInventoryCursor | None
    has_more: bool


@dataclass(frozen=True)
class _ObjectMetadata:
    source_object_id: str
    run_id: str
    relative_path: str
    sha256: str
    original_size: int
    archive_path: str
    record_count: int | None
    header_fingerprint: str | None
    chunk_row_count: int | None
    chunk_archive_path: str
    chunk_validation_status: str


@dataclass(frozen=True)
class _ObservationMetadata:
    observation_id: int
    relationship: str
    observed_sha256: str
    observed_size: int
    previous_sha256: str | None
    source_object_id: str
    object: _ObjectMetadata


@dataclass(frozen=True)
class _CatalogueView:
    account_mode: str
    server: str
    collector_version: str
    source_run_id: str
    head_sha256: str
    head_source_object_id: str
    head_size: int
    observation_count: int
    observations: tuple[_ObservationMetadata, ...]
    head_observation: _ObservationMetadata
    accepted_object: _ObjectMetadata | None


@dataclass(frozen=True)
class _VerifiedObject:
    path: Path
    record_count: int
    observed_row_count: int
    header_fingerprint: str
    ends_with_line_terminator: bool


def _integrity(
    code: str,
    detail: str,
    observation: _ObservationMetadata | None = None,
) -> CatalogueIntegrityError:
    return CatalogueIntegrityError(
        code,
        detail,
        observed_observation_id=observation.observation_id if observation else None,
        source_object_id=observation.source_object_id if observation else None,
        observed_relationship=observation.relationship if observation else None,
    )


def _classify_sqlite_error(exc: sqlite3.Error) -> CatalogueSnapshotError:
    message = str(exc).lower()
    if any(token in message for token in ("locked", "busy", "unable to open", "readonly", "permission", "disk i/o")):
        return CatalogueUnavailableError(f"SQLite catalogue is unavailable: {exc}")
    if any(token in message for token in ("no such table", "no such column", "malformed", "not a database")):
        return CatalogueIntegrityError("CATALOGUE_SCHEMA_OR_DATABASE_INVALID", str(exc))
    return CatalogueUnavailableError(f"SQLite catalogue read failed: {exc}")


def _validate_checkpoint(checkpoint: AcceptedCheckpoint | None) -> None:
    if checkpoint is None:
        return
    if (
        not isinstance(checkpoint.accepted_observation_id, int)
        or isinstance(checkpoint.accepted_observation_id, bool)
        or checkpoint.accepted_observation_id <= 0
        or not isinstance(checkpoint.accepted_observation_count, int)
        or isinstance(checkpoint.accepted_observation_count, bool)
        or checkpoint.accepted_observation_count <= 0
        or not isinstance(checkpoint.original_size, int)
        or isinstance(checkpoint.original_size, bool)
        or checkpoint.original_size <= 0
        or not isinstance(checkpoint.record_count, int)
        or isinstance(checkpoint.record_count, bool)
        or checkpoint.record_count < 0
        or not isinstance(checkpoint.source_epoch_id, str)
        or not checkpoint.source_epoch_id.strip()
        or not isinstance(checkpoint.source_object_id, str)
        or not checkpoint.source_object_id.strip()
        or not isinstance(checkpoint.sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", checkpoint.sha256) is None
        or not isinstance(checkpoint.prefix_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", checkpoint.prefix_sha256) is None
        or not isinstance(checkpoint.header_fingerprint, str)
        or not checkpoint.header_fingerprint
    ):
        raise CatalogueIntegrityError(
            "ACCEPTED_CHECKPOINT_INVALID",
            "DuckDB accepted checkpoint contains invalid cursor, object, size, count, schema or digest metadata",
        )


def _validate_key(key: SourcePathKey) -> str:
    try:
        contract = source_contract_for_namespace(key.source_namespace)
    except SourceContractError as exc:
        raise CatalogueIntegrityError(
            "SOURCE_NAMESPACE_NOT_ALLOWED",
            str(exc),
        ) from exc
    parts = key.run_id.split("|", 2)
    if len(parts) != 3:
        raise CatalogueIntegrityError(
            "RUN_ID_SCOPE_INVALID",
            "Catalogue run_id must be MODE|SERVER|source_run_id",
        )
    mode, server, source_run_id = parts
    if mode != EXPECTED_MODE or server != EXPECTED_SERVER or not source_run_id:
        raise CatalogueIntegrityError(
            "SOURCE_SCOPE_NOT_ALLOWED",
            "Only LIVE / HFMarketsKE-Live2 source runs may enter this path",
        )
    relative = key.source_relative_path
    path = PurePosixPath(relative)
    if (
        not relative
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in relative
        or path.as_posix() != relative
        or re.fullmatch(contract.relative_path_pattern, relative) is None
    ):
        raise CatalogueIntegrityError(
            "SOURCE_PATH_NOT_ALLOWED",
            f"Source path does not match the {contract.source_namespace!r} filename contract",
        )
    try:
        validated_run_id, validated_contract = validate_source_key(key)
    except SourceContractError as exc:
        raise CatalogueIntegrityError(
            "SOURCE_PATH_NOT_ALLOWED",
            str(exc),
        ) from exc
    if validated_run_id != source_run_id or validated_contract != contract:
        raise CatalogueIntegrityError(
            "SOURCE_PATH_RUN_BINDING_MISMATCH",
            "Source-path run binding differs from the validated source key",
        )
    return source_run_id


def _validate_run_source_path(source_path: Any, key: SourcePathKey) -> None:
    """Bind a run-local catalogue key to the original HFM source-run directory."""
    source_run_id = _validate_key(key)
    if not isinstance(source_path, str) or not source_path:
        raise CatalogueIntegrityError(
            "RUN_SOURCE_PATH_INVALID",
            f"runs.source_path is missing or invalid for {key.run_id!r}",
        )
    path = PurePosixPath(source_path)
    expected_suffix = (
        "JollaResearch",
        "HFM",
        EXPECTED_MODE,
        EXPECTED_SERVER,
        source_run_id,
    )
    if (
        not path.is_absolute()
        or path.as_posix() != source_path
        or ".." in path.parts
        or "\\" in source_path
        or len(path.parts) < len(expected_suffix) + 1
        or tuple(path.parts[-len(expected_suffix):]) != expected_suffix
    ):
        raise CatalogueIntegrityError(
            "RUN_SOURCE_PATH_IDENTITY_MISMATCH",
            "runs.source_path does not bind the catalogue run_id to the exact "
            "JollaResearch/HFM/LIVE/HFMarketsKE-Live2 source run directory",
        )


def _required_schema(connection: sqlite3.Connection) -> None:
    required = {
        "runs": {"run_id", "source_path", "account_mode", "server", "collector_version"},
        "source_path_heads": {
            "run_id", "relative_path", "head_sha256",
            "head_source_object_id", "head_size", "observation_count",
        },
        "source_file_observations": {
            "id", "run_id", "relative_path", "observed_sha256",
            "observed_size", "relationship", "previous_sha256", "source_object_id",
        },
        "source_objects": {
            "source_object_id", "run_id", "relative_path", "sha256",
            "original_size", "archive_path", "record_count", "header_fingerprint",
        },
        "chunks": {
            "run_id", "relative_path", "sha256", "archive_path",
            "row_count", "validation_status",
        },
    }
    for table, required_columns in required.items():
        rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
        actual = {row["name"] for row in rows}
        missing = required_columns - actual
        if not rows or missing:
            raise CatalogueIntegrityError(
                "CATALOGUE_SCHEMA_INVALID",
                f"Required catalogue table {table!r} is missing or lacks columns {sorted(missing)}",
            )

    head_columns = connection.execute(
        "PRAGMA table_info(source_path_heads)"
    ).fetchall()
    head_primary_key = [
        row["name"]
        for row in sorted(head_columns, key=lambda item: item["pk"])
        if row["pk"]
    ]
    if head_primary_key != ["run_id", "relative_path"]:
        raise CatalogueIntegrityError(
            "CATALOGUE_SCHEMA_INVALID",
            "source_path_heads must have the composite primary key (run_id, relative_path)",
        )





def apply_catalogue_integrity_failure(
    db,
    key: SourcePathKey,
    *,
    error: CatalogueIntegrityError,
    decision_id: str,
) -> AdmissionResult:
    """Persist only a typed catalogue-integrity failure as source quarantine.

    CatalogueUnavailableError and ordinary filesystem/SQLite I/O exceptions
    are deliberately rejected. They must remain retryable and must not mutate
    durable admission state.
    """
    if not isinstance(error, CatalogueIntegrityError):
        raise TypeError(
            "error must be a CatalogueIntegrityError; unavailable/transient failures are retryable"
        )
    return apply_catalogue_failure(
        db,
        key,
        decision_id=decision_id,
        reason_code=error.reason_code,
        detail=error.detail,
        observed_observation_id=error.observed_observation_id,
        source_object_id=error.source_object_id,
        observed_relationship=error.observed_relationship,
    )


def _inventory_source_namespace(relative_path: str) -> str:
    if not isinstance(relative_path, str) or not relative_path:
        raise CatalogueIntegrityError(
            "SOURCE_PATH_NOT_ALLOWED",
            "Catalogue inventory contains an empty or non-text source path",
        )
    matches = [
        contract
        for contract in SOURCE_CONTRACTS.values()
        if re.fullmatch(contract.relative_path_pattern, relative_path) is not None
    ]
    if len(matches) != 1:
        code = "SOURCE_PATH_CONTRACT_AMBIGUOUS" if matches else "SOURCE_PATH_NOT_ALLOWED"
        raise CatalogueIntegrityError(
            code,
            f"Catalogue path {relative_path!r} does not resolve to exactly one allow-listed XAUUSD CSV family",
        )
    return matches[0].source_namespace


def _inventory_sort_priority(source_namespace: str) -> int:
    if source_namespace == MANIFEST_HISTORY_SOURCE_NAMESPACE:
        return 0
    if source_namespace == CLOCK_SAMPLE_SOURCE_NAMESPACE:
        return 1
    return 2


def read_source_path_inventory_page(
    catalogue_path: Path,
    *,
    after: SourcePathInventoryCursor | None = None,
    limit: int = DEFAULT_INVENTORY_PAGE_SIZE,
    timeout: float = 1.0,
) -> SourcePathInventoryPage:
    """Return one bounded, read-only keyset page of exact-scope CSV source paths.

    Candidates are ordered by run ID, then manifest, clock, then other CSV
    families. This guarantees that a run's manifest candidate precedes its
    clock-sample candidate without materializing the full catalogue.
    """
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_INVENTORY_PAGE_SIZE:
        raise ValueError(
            f"limit must be between 1 and {MAX_INVENTORY_PAGE_SIZE}"
        )
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
        raise ValueError("timeout must be a positive number")
    if after is not None:
        if not isinstance(after, SourcePathInventoryCursor):
            raise TypeError("after must be a SourcePathInventoryCursor")
        try:
            cursor_namespace = _inventory_source_namespace(after.source_relative_path)
            cursor_key = SourcePathKey(
                cursor_namespace, after.run_id, after.source_relative_path
            )
            validate_source_key(cursor_key)
        except (SourceContractError, ValueError) as exc:
            raise ValueError("after cursor does not identify a valid allow-listed CSV path") from exc
        if (
            not isinstance(after.sort_priority, int)
            or isinstance(after.sort_priority, bool)
            or after.sort_priority != _inventory_sort_priority(cursor_namespace)
        ):
            raise ValueError("after cursor sort priority does not match its source family")

    path = Path(catalogue_path).expanduser()
    if path.is_symlink() or not path.is_file():
        raise CatalogueUnavailableError(
            f"existing regular SQLite catalogue is required: {path}"
        )

    connection: sqlite3.Connection | None = None
    try:
        uri = path.resolve(strict=True).as_uri() + "?mode=ro"
        connection = sqlite3.connect(
            uri, uri=True, timeout=float(timeout), isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        _required_schema(connection)

        priority_sql = """
            CASE
                WHEN h.relative_path = 'manifest.csv' THEN 0
                WHEN h.relative_path = 'clock_samples.csv' THEN 1
                ELSE 2
            END
        """
        prefix = f"{EXPECTED_MODE}|{EXPECTED_SERVER}|"
        query = f"""
            SELECT r.run_id, r.source_path, h.relative_path,
                   {priority_sql} AS sort_priority
            FROM runs AS r
            INNER JOIN source_path_heads AS h ON h.run_id = r.run_id
            WHERE r.account_mode = ?
              AND r.server = ?
              AND substr(r.run_id, 1, ?) = ?
        """
        params: list[Any] = [EXPECTED_MODE, EXPECTED_SERVER, len(prefix), prefix]
        if after is not None:
            query += """
                AND (
                    r.run_id > ?
                    OR (
                       r.run_id = ?
                       AND (
                           sort_priority > ?
                           OR (
                               sort_priority = ?
                               AND h.relative_path > ?
                           )
                       )
                   )
                )
            """
            params.extend((
                after.run_id,
                after.run_id,
                after.sort_priority,
                after.sort_priority,
                after.source_relative_path,
            ))
        query += """
            ORDER BY r.run_id, sort_priority, h.relative_path
            LIMIT ?
        """
        params.append(limit + 1)
        cursor = connection.execute(query, params)
        raw = cursor.fetchmany(limit + 1)
        has_more = len(raw) > limit
        selected = raw[:limit]

        keys: list[SourcePathKey] = []
        for row in selected:
            run_id = row["run_id"]
            relative_path = row["relative_path"]
            try:
                namespace = _inventory_source_namespace(relative_path)
                _validate_run_source_path(
                    row["source_path"],
                    SourcePathKey(namespace, run_id, relative_path),
                )
                key = SourcePathKey(namespace, run_id, relative_path)
                validate_source_key(key)
            except (SourceContractError, ValueError) as exc:
                raise CatalogueIntegrityError(
                    "SOURCE_PATH_NOT_ALLOWED",
                    f"Catalogue candidate is outside the exact HFM LIVE XAUUSD CSV contracts: {exc}",
                ) from exc
            expected_priority = _inventory_sort_priority(namespace)
            if row["sort_priority"] != expected_priority:
                raise CatalogueIntegrityError(
                    "SOURCE_INVENTORY_ORDER_INVALID",
                    "Catalogue path priority disagrees with its validated source family",
                )
            keys.append(key)

        next_cursor = None
        if has_more and keys:
            last = keys[-1]
            next_cursor = SourcePathInventoryCursor(
                run_id=last.run_id,
                sort_priority=_inventory_sort_priority(last.source_namespace),
                source_relative_path=last.source_relative_path,
            )

        connection.execute("COMMIT")
        return SourcePathInventoryPage(tuple(keys), next_cursor, has_more)
    except CatalogueSnapshotError:
        if connection is not None and connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    except sqlite3.Error as exc:
        if connection is not None and connection.in_transaction:
            connection.execute("ROLLBACK")
        raise _classify_sqlite_error(exc) from exc
    except (PermissionError, OSError) as exc:
        if connection is not None and connection.in_transaction:
            connection.execute("ROLLBACK")
        raise CatalogueUnavailableError(
            f"Cannot read SQLite source-path inventory: {exc}"
        ) from exc
    finally:
        if connection is not None:
            connection.close()


def _fetchmany(cursor: sqlite3.Cursor) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = []
    while True:
        batch = cursor.fetchmany(READ_BATCH_SIZE)
        if not batch:
            return rows
        rows.extend(batch)


def _object_from_row(row: sqlite3.Row) -> _ObjectMetadata:
    if row["so_id"] is None:
        raise _integrity(
            "SOURCE_OBJECT_MISSING",
            f"No source_objects row for observation {row['obs_id']}",
        )
    if row["chunk_sha256"] is None:
        raise _integrity(
            "CHUNK_METADATA_MISSING",
            f"No chunks row for observation {row['obs_id']}",
        )
    obj = _ObjectMetadata(
        source_object_id=row["so_id"],
        run_id=row["so_run_id"],
        relative_path=row["so_relative_path"],
        sha256=row["so_sha256"],
        original_size=row["so_original_size"],
        archive_path=row["so_archive_path"],
        record_count=row["so_record_count"],
        header_fingerprint=row["so_header_fingerprint"],
        chunk_row_count=row["chunk_row_count"],
        chunk_archive_path=row["chunk_archive_path"],
        chunk_validation_status=row["chunk_validation_status"],
    )
    if (
        not isinstance(obj.run_id, str)
        or not obj.run_id
        or not isinstance(obj.relative_path, str)
        or not obj.relative_path
        or not isinstance(obj.sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", obj.sha256) is None
        or not isinstance(obj.original_size, int)
        or isinstance(obj.original_size, bool)
        or obj.original_size <= 0
        or (obj.record_count is not None and (
            not isinstance(obj.record_count, int)
            or isinstance(obj.record_count, bool)
            or obj.record_count < 0
        ))
        or (obj.chunk_row_count is not None and (
            not isinstance(obj.chunk_row_count, int)
            or isinstance(obj.chunk_row_count, bool)
            or obj.chunk_row_count < 0
        ))
        or (obj.header_fingerprint is not None and (
            not isinstance(obj.header_fingerprint, str)
            or re.fullmatch(r"[0-9a-f]{64}", obj.header_fingerprint) is None
        ))
        or obj.run_id != row["run_id"]
        or obj.relative_path != row["relative_path"]
        or obj.sha256 != row["observed_sha256"]
        or obj.original_size != row["observed_size"]
        or obj.source_object_id != source_object_id(obj.run_id, obj.relative_path, obj.sha256)
        or row["source_object_id"] != obj.source_object_id
    ):
        raise _integrity(
            "SOURCE_OBJECT_IDENTITY_MISMATCH",
            f"source_objects identity does not match observation {row['obs_id']}",
        )
    if obj.archive_path != obj.chunk_archive_path:
        raise _integrity(
            "CHUNK_ARCHIVE_PATH_MISMATCH",
            f"chunks and source_objects disagree on archive path for observation {row['obs_id']}",
        )
    if not isinstance(obj.archive_path, str) or not obj.archive_path:
        raise _integrity(
            "SOURCE_ARCHIVE_PATH_MISSING",
            f"Source object {obj.source_object_id} has no archive path",
        )
    return obj


def _observation_from_row(row: sqlite3.Row) -> _ObservationMetadata:
    observation_id = row["obs_id"]
    if not isinstance(observation_id, int) or isinstance(observation_id, bool) or observation_id <= 0:
        raise _integrity("OBSERVATION_ID_INVALID", "Observation ID is not a positive integer")
    if not isinstance(row["observed_sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", row["observed_sha256"]) is None:
        raise _integrity("OBSERVATION_HASH_INVALID", f"Observation {observation_id} has an invalid SHA-256")
    if not isinstance(row["observed_size"], int) or isinstance(row["observed_size"], bool) or row["observed_size"] <= 0:
        raise _integrity("OBSERVATION_SIZE_INVALID", f"Observation {observation_id} has an invalid byte count")
    obj = _object_from_row(row)
    return _ObservationMetadata(
        observation_id=observation_id,
        relationship=row["relationship"],
        observed_sha256=row["observed_sha256"],
        observed_size=row["observed_size"],
        previous_sha256=row["previous_sha256"],
        source_object_id=row["source_object_id"],
        object=obj,
    )


OBSERVATION_SELECT = """
SELECT
    o.id AS obs_id,
    o.run_id AS run_id,
    o.relative_path AS relative_path,
    o.observed_sha256 AS observed_sha256,
    o.observed_size AS observed_size,
    o.relationship AS relationship,
    o.previous_sha256 AS previous_sha256,
    o.source_object_id AS source_object_id,
    so.source_object_id AS so_id,
    so.run_id AS so_run_id,
    so.relative_path AS so_relative_path,
    so.sha256 AS so_sha256,
    so.original_size AS so_original_size,
    so.archive_path AS so_archive_path,
    so.record_count AS so_record_count,
    so.header_fingerprint AS so_header_fingerprint,
    c.sha256 AS chunk_sha256,
    c.row_count AS chunk_row_count,
    c.archive_path AS chunk_archive_path,
    c.validation_status AS chunk_validation_status
FROM source_file_observations AS o
LEFT JOIN source_objects AS so
    ON so.source_object_id=o.source_object_id
LEFT JOIN chunks AS c
    ON c.run_id=o.run_id
   AND c.relative_path=o.relative_path
   AND c.sha256=o.observed_sha256
"""


def _read_metadata_snapshot(
    catalogue_path: Path,
    key: SourcePathKey,
    checkpoint: AcceptedCheckpoint | None,
    *,
    complete_history: bool,
    timeout: float,
) -> _CatalogueView:
    source_run_id = _validate_key(key)
    _validate_checkpoint(checkpoint)
    connection: sqlite3.Connection | None = None
    try:
        path = catalogue_path.expanduser().resolve()
        uri = f"{path.as_uri()}?mode=ro"
        connection = sqlite3.connect(
            uri,
            uri=True,
            timeout=timeout,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        _required_schema(connection)

        runs = connection.execute(
            "SELECT source_path, account_mode, server, collector_version FROM runs WHERE run_id=?",
            (key.run_id,),
        ).fetchall()
        if len(runs) != 1:
            raise CatalogueIntegrityError(
                "RUN_METADATA_MISSING_OR_DUPLICATE",
                f"Expected one runs row for {key.run_id!r}, found {len(runs)}",
            )
        account_mode, server = runs[0]["account_mode"], runs[0]["server"]
        collector_version = runs[0]["collector_version"]
        if collector_version not in SUPPORTED_NORMALIZED_COLLECTOR_VERSIONS:
            raise CatalogueIntegrityError(
                "RUN_COLLECTOR_VERSION_UNSUPPORTED",
                f"runs.collector_version must be one of {sorted(SUPPORTED_NORMALIZED_COLLECTOR_VERSIONS)!r}; observed {collector_version!r}",
            )
        _validate_run_source_path(runs[0]["source_path"], key)
        if account_mode != EXPECTED_MODE or server != EXPECTED_SERVER:
            raise CatalogueIntegrityError(
                "RUN_SCOPE_MISMATCH",
                "runs metadata does not match LIVE / HFMarketsKE-Live2",
            )

        heads = connection.execute(
            """
            SELECT head_sha256, head_source_object_id, head_size, observation_count
            FROM source_path_heads
            WHERE run_id=? AND relative_path=?
            """,
            (key.run_id, key.source_relative_path),
        ).fetchall()
        if len(heads) != 1:
            raise CatalogueIntegrityError(
                "OBSERVED_HEAD_MISSING_OR_DUPLICATE",
                f"Expected one source_path_heads row, found {len(heads)}",
            )
        head_row = heads[0]
        if (
            not isinstance(head_row["head_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", head_row["head_sha256"]) is None
            or not isinstance(head_row["head_source_object_id"], str)
            or not head_row["head_source_object_id"]
            or not isinstance(head_row["head_size"], int)
            or isinstance(head_row["head_size"], bool)
            or head_row["head_size"] <= 0
        ):
            raise CatalogueIntegrityError(
                "OBSERVED_HEAD_METADATA_INVALID",
                "source_path_heads contains invalid head hash, object ID or size",
            )
        total_count = connection.execute(
            """
            SELECT COUNT(*) AS n FROM source_file_observations
            WHERE run_id=? AND relative_path=?
            """,
            (key.run_id, key.source_relative_path),
        ).fetchone()["n"]
        if (
            not isinstance(head_row["observation_count"], int)
            or isinstance(head_row["observation_count"], bool)
            or head_row["observation_count"] <= 0
            or total_count != head_row["observation_count"]
        ):
            raise CatalogueIntegrityError(
                "OBSERVATION_GENERATION_MISMATCH",
                f"Path observation count {total_count} disagrees with head generation {head_row['observation_count']}",
            )

        accepted_object: _ObjectMetadata | None = None
        if checkpoint is not None and not complete_history:
            cursor_rows = connection.execute(
                OBSERVATION_SELECT + """
                WHERE o.run_id=? AND o.relative_path=? AND o.id=?
                """,
                (key.run_id, key.source_relative_path, checkpoint.accepted_observation_id),
            ).fetchall()
            through_count = connection.execute(
                """
                SELECT COUNT(*) AS n FROM source_file_observations
                WHERE run_id=? AND relative_path=? AND id<=?
                """,
                (key.run_id, key.source_relative_path, checkpoint.accepted_observation_id),
            ).fetchone()["n"]
            if len(cursor_rows) != 1 or through_count != checkpoint.accepted_observation_count:
                raise CatalogueIntegrityError(
                    "ACCEPTED_OBSERVATION_CURSOR_MISSING",
                    "Accepted observation cursor does not exist on this path or its path-generation count differs",
                )
            cursor_observation = _observation_from_row(cursor_rows[0])
            if (
                cursor_observation.source_object_id != checkpoint.source_object_id
                or cursor_observation.observed_sha256 != checkpoint.sha256
                or cursor_observation.observed_size != checkpoint.original_size
            ):
                raise _integrity(
                    "ACCEPTED_OBSERVATION_IDENTITY_MISMATCH",
                    "Accepted cursor row does not match the DuckDB accepted checkpoint",
                    cursor_observation,
                )
            accepted_object = cursor_observation.object
            suffix_cursor = connection.execute(
                OBSERVATION_SELECT + """
                WHERE o.run_id=? AND o.relative_path=? AND o.id>?
                ORDER BY o.id
                """,
                (key.run_id, key.source_relative_path, checkpoint.accepted_observation_id),
            )
            raw_suffix = _fetchmany(suffix_cursor)
            if checkpoint.accepted_observation_count + len(raw_suffix) != head_row["observation_count"]:
                raise _integrity(
                    "OBSERVATION_SUFFIX_GENERATION_MISMATCH",
                    "Accepted path generation plus suffix count does not equal observed head generation",
                )
            observations = tuple(_observation_from_row(row) for row in raw_suffix)
            latest = observations[-1] if observations else cursor_observation
        else:
            full_cursor = connection.execute(
                OBSERVATION_SELECT + """
                WHERE o.run_id=? AND o.relative_path=?
                ORDER BY o.id
                """,
                (key.run_id, key.source_relative_path),
            )
            raw_history = _fetchmany(full_cursor)
            if len(raw_history) != total_count:
                raise CatalogueIntegrityError(
                    "OBSERVATION_HISTORY_INCOMPLETE",
                    "Materialized source history count differs from the catalogue count",
                )
            observations = tuple(_observation_from_row(row) for row in raw_history)
            if not observations:
                raise CatalogueIntegrityError(
                    "OBSERVATION_HISTORY_MISSING",
                    "Observed head exists without source_file_observations",
                )
            latest = observations[-1]
            if checkpoint is not None:
                cursor_candidates = [
                    item for item in observations
                    if item.observation_id == checkpoint.accepted_observation_id
                ]
                through_count = len([
                    item for item in observations
                    if item.observation_id <= checkpoint.accepted_observation_id
                ])
                if len(cursor_candidates) != 1 or through_count != checkpoint.accepted_observation_count:
                    raise CatalogueIntegrityError(
                        "ACCEPTED_OBSERVATION_CURSOR_MISSING",
                        "Accepted cursor is absent from complete path history or has the wrong generation",
                    )
                cursor_observation = cursor_candidates[0]
                if (
                    cursor_observation.source_object_id != checkpoint.source_object_id
                    or cursor_observation.observed_sha256 != checkpoint.sha256
                    or cursor_observation.observed_size != checkpoint.original_size
                ):
                    raise _integrity(
                        "ACCEPTED_OBSERVATION_IDENTITY_MISMATCH",
                        "Accepted cursor row does not match the DuckDB accepted checkpoint",
                        cursor_observation,
                    )
                accepted_object = cursor_observation.object

        ids = [item.observation_id for item in observations]
        if any(left >= right for left, right in zip(ids, ids[1:])):
            raise CatalogueIntegrityError(
                "OBSERVATION_ORDER_INVALID",
                "Source observations are not strictly increasing",
            )
        if (
            latest.observed_sha256 != head_row["head_sha256"]
            or latest.source_object_id != head_row["head_source_object_id"]
            or latest.observed_size != head_row["head_size"]
            or latest.object.sha256 != head_row["head_sha256"]
        ):
            raise _integrity(
                "HEAD_HISTORY_MISMATCH",
                "source_path_heads does not match the final source observation",
                latest,
            )
        if checkpoint is not None:
            if checkpoint.accepted_observation_count > head_row["observation_count"]:
                raise CatalogueIntegrityError(
                    "OBSERVATION_GENERATION_REGRESSION",
                    "Observed path generation is behind the accepted checkpoint",
                )

        return _CatalogueView(
            account_mode=account_mode,
            server=server,
            collector_version=collector_version,
            source_run_id=source_run_id,
            head_sha256=head_row["head_sha256"],
            head_source_object_id=head_row["head_source_object_id"],
            head_size=head_row["head_size"],
            observation_count=head_row["observation_count"],
            observations=observations,
            head_observation=latest,
            accepted_object=accepted_object,
        )
    except CatalogueSnapshotError:
        raise
    except sqlite3.Error as exc:
        raise _classify_sqlite_error(exc) from exc
    except PermissionError as exc:
        raise CatalogueUnavailableError(f"Cannot read SQLite catalogue: {exc}") from exc
    except OSError as exc:
        raise CatalogueUnavailableError(f"SQLite catalogue filesystem error: {exc}") from exc
    finally:
        if connection is not None:
            try:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            connection.close()


def _archive_path(archive_root: Path, metadata: _ObjectMetadata) -> Path:
    try:
        parts = PurePosixPath(metadata.archive_path).parts
        relative = PurePosixPath(metadata.archive_path)
        if (
            not parts
            or relative.is_absolute()
            or "\\" in metadata.archive_path
            or relative.as_posix() != metadata.archive_path
        ):
            raise ValueError("archive path must be a normalized safe relative POSIX path")
        return safe_join(archive_root, *parts)
    except PermissionError as exc:
        raise CatalogueUnavailableError(
            f"Archive path metadata is not readable for {metadata.source_object_id}: {exc}"
        ) from exc
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM, errno.EIO, errno.ETIMEDOUT):
            raise CatalogueUnavailableError(
                f"Archive path I/O failed for {metadata.source_object_id}: {exc}"
            ) from exc
        raise _integrity(
            "ARCHIVE_PATH_UNSAFE",
            f"Unsafe archive path for source object {metadata.source_object_id}: {exc}",
        ) from exc
    except ValueError as exc:
        raise _integrity(
            "ARCHIVE_PATH_UNSAFE",
            f"Unsafe archive path for source object {metadata.source_object_id}: {exc}",
        ) from exc


def _stream_gzip_digest(path: Path, expected_hash: str, expected_size: int) -> bool:
    digest = hashlib.sha256()
    size = 0
    last_byte: int | None = None
    try:
        with gzip.open(path, "rb") as stream:
            while True:
                block = stream.read(HASH_BLOCK_SIZE)
                if not block:
                    break
                digest.update(block)
                size += len(block)
                last_byte = block[-1]
    except FileNotFoundError as exc:
        raise CatalogueIntegrityError("ARCHIVE_MISSING", f"Archive object is missing: {path}") from exc
    except PermissionError as exc:
        raise CatalogueUnavailableError(f"Archive object is not readable: {path}: {exc}") from exc
    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise CatalogueIntegrityError("ARCHIVE_GZIP_CORRUPT", f"Gzip integrity/CRC failure for {path}: {exc}") from exc
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM, errno.EIO, errno.ETIMEDOUT):
            raise CatalogueUnavailableError(f"Archive I/O failed for {path}: {exc}") from exc
        raise CatalogueIntegrityError("ARCHIVE_GZIP_CORRUPT", f"Cannot read gzip object {path}: {exc}") from exc
    if size != expected_size or digest.hexdigest() != expected_hash:
        raise CatalogueIntegrityError(
            "ARCHIVE_CONTENT_MISMATCH",
            f"Decompressed archive hash/size mismatch for {path}",
        )
    return last_byte in (0x0A, 0x0D)


def _parse_tick_csv(
    path: Path,
    metadata: _ObjectMetadata,
    source_run_id: str,
    *,
    allow_incomplete_tail: bool,
    ends_with_line_terminator: bool,
    contract: CsvSourceContract = TICK_SOURCE_CONTRACT,
    allow_known_malformed_event_row: bool = False,
) -> _VerifiedObject:
    observed_rows = 0
    complete_records = 0

    try:
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stream:
            # Header parsing errors are always integrity failures. Only an error
            # raised while reading the data iterator can represent a partial tail.
            headers, records = read_csv_records(stream)
            if not headers:
                raise CatalogueIntegrityError("CSV_HEADER_MISSING", f"No CSV header in {path}")
            if len(headers) != len(set(headers)):
                raise CatalogueIntegrityError("CSV_HEADER_DUPLICATE", f"Duplicate CSV header names in {path}")
            missing = contract.required_headers - set(headers)
            if contract.ordered_headers is not None and tuple(headers) != contract.ordered_headers:
                raise CatalogueIntegrityError(
                    "CSV_HEADER_ORDER_MISMATCH",
                    f"CSV header does not exactly match the ordered {contract.source_namespace!r} contract in {path}",
                )
            if missing:
                raise CatalogueIntegrityError(
                    "CSV_HEADER_INCOMPLETE",
                    f"CSV {path} is missing required headers {sorted(missing)}",
                )

            fingerprint = header_fingerprint(headers)
            sentinel = object()
            exact_malformed_event_object = (
                allow_known_malformed_event_row
                and contract.source_namespace == COLLECTOR_EVENTS_SOURCE_NAMESPACE
                and tuple(headers) == COLLECTOR_EVENTS_V1_HEADERS
                and metadata.run_id == KNOWN_V105_MALFORMED_EVENT_RUN_ID
                and metadata.relative_path == KNOWN_V105_MALFORMED_EVENT_PATH
                and metadata.sha256 == KNOWN_V105_MALFORMED_EVENT_SHA256
            )

            try:
                for row in records:
                    observed_rows += 1
                    row_number = row.csv_record_number

                    if row.is_blank:
                        raise CatalogueIntegrityError(
                            "CSV_ROW_SHAPE_INVALID",
                            f"CSV record {row_number} is blank in {path}",
                        )
                    if row.has_surplus_fields:
                        exact_malformed_row = (
                            exact_malformed_event_object
                            and row.data_record_ordinal == KNOWN_V105_MALFORMED_EVENT_ORDINAL
                            and len(row.surplus_fields) == 1
                            and row.surplus_fields[0] == KNOWN_V105_MALFORMED_EVENT_SURPLUS_FIELD
                            and not row.has_missing_fields
                            and row.get("code") == "TICK_CURSOR_PAUSED_COPY_ERROR"
                            and row.get("symbol") == "XAUUSD"
                            and row.get("detail") == KNOWN_V105_MALFORMED_EVENT_DETAIL_PREFIX
                            and row.get("run_id") == KNOWN_V105_MALFORMED_EVENT_RUN_ID_FIELD
                            and row.get("batch_sequence") == source_run_id
                            and row.get("interval_start_msc") == "1"
                            and row.get("interval_end_msc") == "1794613499938"
                        )
                        if not exact_malformed_row:
                            raise CatalogueIntegrityError(
                                "CSV_ROW_SHAPE_INVALID",
                                f"CSV record {row_number} has extra fields in {path}",
                            )
                        # Count the complete logical occurrence for provenance. The
                        # event writer still persists it as REJECTED with no fact.
                        complete_records += 1
                        continue

                    has_missing_cells = row.has_missing_fields or any(
                        value is None for value in row.values()
                    )
                    present_symbol = (
                        row.get(contract.symbol_field)
                        if contract.symbol_field is not None
                        else None
                    )
                    present_run_id = (
                        row.get(contract.run_id_field)
                        if contract.run_id_field is not None
                        else None
                    )
                    missing_identity = (
                        (contract.run_id_field is not None and present_run_id is None)
                        or (
                            contract.symbol_field is not None
                            and present_symbol is None
                        )
                    )
                    if has_missing_cells or missing_identity:
                        if (
                            contract.required_symbol is not None
                            and present_symbol not in (None, contract.required_symbol)
                        ):
                            raise CatalogueIntegrityError(
                                "CSV_SYMBOL_MISMATCH",
                                f"CSV record {row_number} symbol does not match {contract.required_symbol} in {path}",
                            )
                        if present_run_id not in (None, source_run_id):
                            raise CatalogueIntegrityError(
                                "CSV_RUN_ID_MISMATCH",
                                f"CSV record {row_number} run_id does not match catalogue source run",
                            )

                        if not allow_incomplete_tail or ends_with_line_terminator:
                            raise CatalogueIntegrityError(
                                "CSV_ROW_SHAPE_INVALID",
                                f"CSV record {row_number} is incomplete outside an unterminated append tail in {path}",
                            )
                        if next(records, sentinel) is not sentinel:
                            raise CatalogueIntegrityError(
                                "CSV_ROW_SHAPE_INVALID",
                                f"An incomplete CSV record is not the final logical record in {path}",
                            )
                        break

                    if (
                        contract.run_id_field is not None
                        and row.get(contract.run_id_field) != source_run_id
                    ):
                        raise CatalogueIntegrityError(
                            "CSV_RUN_ID_MISMATCH",
                            f"CSV record {row_number} run_id does not match catalogue source run",
                        )
                    if (
                        contract.symbol_field is not None
                        and row.get(contract.symbol_field) != contract.required_symbol
                    ):
                        raise CatalogueIntegrityError(
                            "CSV_SYMBOL_MISMATCH",
                            f"CSV record {row_number} symbol does not match {contract.required_symbol} in {path}",
                        )
                    complete_records += 1

            except csv.Error as exc:
                # csv.reader(strict=True) does not yield an unterminated quoted
                # final record. The old DictReader path counted that tail as an
                # observed row, so retain that count for catalogue metadata parity
                # while admitting no fact from it. This narrow EOF case is DEFER
                # eligible only when the source bytes do not end in CR/LF.
                if (
                    str(exc) == "unexpected end of data"
                    and allow_incomplete_tail
                    and not ends_with_line_terminator
                ):
                    observed_rows += 1
                else:
                    raise CatalogueIntegrityError(
                        "CSV_PARSE_OR_GZIP_FAILURE",
                        f"Cannot parse archived tick CSV {path}: {exc}",
                    ) from exc

    except CatalogueSnapshotError:
        raise
    except PermissionError as exc:
        raise CatalogueUnavailableError(f"CSV archive is not readable: {path}: {exc}") from exc
    except (UnicodeError, csv.Error, gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise CatalogueIntegrityError(
            "CSV_PARSE_OR_GZIP_FAILURE",
            f"Cannot parse archived tick CSV {path}: {exc}",
        ) from exc
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM, errno.EIO, errno.ETIMEDOUT):
            raise CatalogueUnavailableError(f"CSV archive I/O failed for {path}: {exc}") from exc
        raise CatalogueIntegrityError("CSV_READ_FAILURE", f"Cannot read archived tick CSV {path}: {exc}") from exc

    # The observed count includes a short or unterminated quoted final append
    # candidate. The complete fact count deliberately excludes that candidate.
    if metadata.record_count is not None and observed_rows != metadata.record_count:
        raise CatalogueIntegrityError(
            "SOURCE_OBJECT_RECORD_COUNT_MISMATCH",
            f"Derived CSV row count {observed_rows} differs from source_objects.record_count {metadata.record_count}",
        )
    if metadata.chunk_row_count is not None and observed_rows != metadata.chunk_row_count:
        raise CatalogueIntegrityError(
            "CHUNK_RECORD_COUNT_MISMATCH",
            f"Derived CSV row count {observed_rows} differs from chunks.row_count {metadata.chunk_row_count}",
        )
    if metadata.header_fingerprint is not None and fingerprint != metadata.header_fingerprint:
        raise CatalogueIntegrityError(
            "SOURCE_OBJECT_HEADER_FINGERPRINT_MISMATCH",
            "Derived CSV header fingerprint differs from stored source_objects.header_fingerprint",
        )
    return _VerifiedObject(
        path=path,
        record_count=complete_records,
        observed_row_count=observed_rows,
        header_fingerprint=fingerprint,
        ends_with_line_terminator=ends_with_line_terminator,
    )


def _verify_object(
    archive_root: Path,
    metadata: _ObjectMetadata,
    source_run_id: str,
    cache: dict[str, _VerifiedObject],
    contract: CsvSourceContract = TICK_SOURCE_CONTRACT,
    allow_known_malformed_event_row: bool = False,
) -> _VerifiedObject:
    cached = cache.get(metadata.source_object_id)
    if cached is not None:
        return cached
    path = _archive_path(archive_root, metadata)
    ends_with_line_terminator = _stream_gzip_digest(
        path, metadata.sha256, metadata.original_size
    )
    verified = _parse_tick_csv(
        path,
        metadata,
        source_run_id,
        allow_incomplete_tail=True,
        ends_with_line_terminator=ends_with_line_terminator,
        contract=contract,
        allow_known_malformed_event_row=allow_known_malformed_event_row,
    )
    cache[metadata.source_object_id] = verified
    return verified


def _compare_accepted_prefix(
    current: _VerifiedObject,
    accepted: _VerifiedObject,
    accepted_size: int,
    expected_prefix_sha256: str,
) -> bool:
    digest = hashlib.sha256()
    remaining = accepted_size
    equal = True
    try:
        with gzip.open(current.path, "rb") as current_stream, gzip.open(accepted.path, "rb") as accepted_stream:
            while remaining:
                size = min(HASH_BLOCK_SIZE, remaining)
                current_block = current_stream.read(size)
                accepted_block = accepted_stream.read(size)
                if len(current_block) != size or len(accepted_block) != size:
                    return False
                digest.update(accepted_block)
                if current_block != accepted_block:
                    equal = False
                remaining -= size
    except FileNotFoundError as exc:
        raise CatalogueIntegrityError("ACCEPTED_OR_CURRENT_ARCHIVE_MISSING", str(exc)) from exc
    except PermissionError as exc:
        raise CatalogueUnavailableError(f"Cannot compare source prefixes: {exc}") from exc
    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise CatalogueIntegrityError("PREFIX_COMPARE_GZIP_FAILURE", str(exc)) from exc
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM, errno.EIO, errno.ETIMEDOUT):
            raise CatalogueUnavailableError(f"Prefix comparison I/O failed: {exc}") from exc
        raise CatalogueIntegrityError("PREFIX_COMPARE_READ_FAILURE", str(exc)) from exc
    return equal and digest.hexdigest() == expected_prefix_sha256


def _revision(
    observation: _ObservationMetadata,
    verified: _VerifiedObject | None,
) -> ObservedRevision:
    return ObservedRevision(
        observation_id=observation.observation_id,
        relationship=observation.relationship,
        source_object_id=observation.source_object_id,
        sha256=observation.observed_sha256,
        original_size=observation.observed_size,
        record_count=verified.record_count if verified is not None else observation.object.record_count,
        header_fingerprint=(
            verified.header_fingerprint
            if verified is not None
            else observation.object.header_fingerprint
        ),
        previous_sha256=observation.previous_sha256,
        archive_verified=verified is not None,
        chunk_validation_status=observation.object.chunk_validation_status,
    )


def build_path_snapshot(
    catalogue_path: Path,
    archive_root: Path,
    key: SourcePathKey,
    checkpoint: AcceptedCheckpoint | None = None,
    *,
    reconciliation: bool = False,
    timeout: float = 1.0,
) -> SnapshotBundle:
    """Read one consistent catalogue snapshot, then verify immutable archives.

    With no checkpoint, the complete source history is verified for a baseline.
    With a checkpoint, only events after its exact accepted cursor are returned,
    while the cursor itself is checked and its archived object verifies the
    accepted prefix. Reconciliation returns complete chronology but verifies only
    the selected current head archive.
    """
    try:
        contract = source_contract_for_namespace(key.source_namespace)
    except SourceContractError as exc:
        raise CatalogueIntegrityError(
            "SOURCE_NAMESPACE_NOT_ALLOWED",
            str(exc),
        ) from exc
    complete_history = checkpoint is None or reconciliation
    view = _read_metadata_snapshot(
        catalogue_path,
        key,
        checkpoint,
        complete_history=complete_history,
        timeout=timeout,
    )
    cache: dict[str, _VerifiedObject] = {}
    head_observation = view.head_observation
    allow_known_malformed_event_row = (
        view.collector_version == "1.05"
        and key.run_id == KNOWN_V105_MALFORMED_EVENT_RUN_ID
        and key.source_relative_path == KNOWN_V105_MALFORMED_EVENT_PATH
        and contract.source_namespace == COLLECTOR_EVENTS_SOURCE_NAMESPACE
    )

    if reconciliation:
        current_verified = _verify_object(
            archive_root, head_observation.object, view.source_run_id, cache, contract,
            allow_known_malformed_event_row=allow_known_malformed_event_row,
        )
        revisions = tuple(
            _revision(
                item,
                current_verified if item.observation_id == head_observation.observation_id else None,
            )
            for item in view.observations
        )
        exact_prefix: bool | None = None
        accepted_prefix_sha256 = head_observation.observed_sha256

    elif checkpoint is None:
        verified_by_id: dict[str, _VerifiedObject] = {}
        for item in view.observations:
            verified_by_id[item.source_object_id] = _verify_object(
                archive_root, item.object, view.source_run_id, cache, contract,
                allow_known_malformed_event_row=allow_known_malformed_event_row,
            )
        current_verified = verified_by_id[head_observation.source_object_id]
        revisions = tuple(
            _revision(item, verified_by_id[item.source_object_id])
            for item in view.observations
        )
        exact_prefix = None
        accepted_prefix_sha256 = head_observation.observed_sha256

    else:
        accepted_metadata = view.accepted_object
        if accepted_metadata is None:
            raise CatalogueIntegrityError(
                "ACCEPTED_SOURCE_OBJECT_MISSING",
                "Accepted checkpoint object is missing from the captured SQLite metadata snapshot",
            )
        accepted_verified = _verify_object(
            archive_root, accepted_metadata, view.source_run_id, cache, contract,
            allow_known_malformed_event_row=allow_known_malformed_event_row,
        )
        if (
            accepted_metadata.source_object_id != checkpoint.source_object_id
            or accepted_metadata.sha256 != checkpoint.sha256
            or accepted_metadata.original_size != checkpoint.original_size
            or accepted_verified.record_count != checkpoint.record_count
            or accepted_verified.header_fingerprint != checkpoint.header_fingerprint
        ):
            raise CatalogueIntegrityError(
                "ACCEPTED_SOURCE_OBJECT_MISMATCH",
                "Verified accepted source object does not match DuckDB checkpoint metadata",
            )

        verified_by_id: dict[str, _VerifiedObject] = {}
        for item in view.observations:
            verified_by_id[item.source_object_id] = _verify_object(
                archive_root, item.object, view.source_run_id, cache, contract,
                allow_known_malformed_event_row=allow_known_malformed_event_row,
            )
        if head_observation.source_object_id == checkpoint.source_object_id:
            current_verified = accepted_verified
        else:
            current_verified = verified_by_id[head_observation.source_object_id]
        revisions = tuple(
            _revision(item, verified_by_id[item.source_object_id])
            for item in view.observations
        )
        exact_prefix = _compare_accepted_prefix(
            current_verified,
            accepted_verified,
            checkpoint.original_size,
            checkpoint.prefix_sha256,
        )
        accepted_prefix_sha256 = head_observation.observed_sha256

    head = ObservedHead(
        observation_id=head_observation.observation_id,
        observation_count=view.observation_count,
        source_object_id=head_observation.source_object_id,
        sha256=head_observation.observed_sha256,
        original_size=head_observation.observed_size,
        record_count=current_verified.record_count,
        header_fingerprint=current_verified.header_fingerprint,
        archive_verified=True,
    )
    snapshot = PathSnapshot(
        account_mode=view.account_mode,
        server=view.server,
        symbol=EXPECTED_SYMBOL,
        observations=revisions,
        head=head,
    )
    verified_tick_source = VerifiedTickSource(
        archive_root=str(archive_root.expanduser().resolve()),
        archive_relative_path=head_observation.object.archive_path,
        source_object_id=head_observation.source_object_id,
        sha256=head_observation.observed_sha256,
        original_size=head_observation.observed_size,
        complete_record_count=current_verified.record_count,
        observed_record_count=current_verified.observed_row_count,
        header_fingerprint=current_verified.header_fingerprint,
        ends_with_line_terminator=current_verified.ends_with_line_terminator,
        catalogued_collector_version=view.collector_version,
    )
    return SnapshotBundle(
        snapshot=snapshot,
        exact_prefix_matches_checkpoint=exact_prefix,
        accepted_prefix_sha256=accepted_prefix_sha256,
        verified_tick_source=verified_tick_source,
    )
