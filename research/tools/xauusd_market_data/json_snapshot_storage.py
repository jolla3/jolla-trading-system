"""Immutable JSON snapshot object and child-occurrence lineage adapter.

The SQLite archive catalogue is read-only inventory. DuckDB receives one
verified snapshot parent and its pointer-addressed JSON array occurrences in
the caller's transaction. This is deliberately separate from CSV epochs and
the CSV source-family dispatcher.
"""

from __future__ import annotations

import errno
import gzip
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import zlib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

import duckdb

import archive_catalogue as catalogue
import publish_snapshots as publisher

EXPECTED_ACCOUNT_MODE = "real"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"
EXPECTED_SCHEMA_VERSION = "xauusd.market-state.v1"
SNAPSHOT_ARCHIVE_DIR = PurePosixPath("snapshots/real/HFMarketsKE-Live2")
MAX_SNAPSHOT_BYTES = 2_000_000
MAX_ARCHIVE_BYTES = 3_000_000
HASH_BLOCK_SIZE = 64 * 1024
MAX_JSON_DEPTH = 128
MAX_SNAPSHOT_CHILDREN = 100_000
MAX_PROJECTED_VALUE_BYTES = 8_000_000
MAX_SNAPSHOT_CATALOGUE_PAGE_SIZE = 256
DEFAULT_SNAPSHOT_CATALOGUE_PAGE_SIZE = 128
SNAPSHOT_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}\Z", flags=re.ASCII)
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)

PARENT_TABLE = "snapshot_object_facts"
CHILD_TABLE = "snapshot_json_occurrences"

CHILD_FAMILIES = (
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
    "schema_defined_nested_value",
)

SNAPSHOT_JSON_DDL = f"""
CREATE TABLE IF NOT EXISTS {PARENT_TABLE} (
    snapshot_object_id VARCHAR PRIMARY KEY,
    snapshot_id VARCHAR NOT NULL UNIQUE,
    snapshot_sha256 VARCHAR NOT NULL
        CHECK (regexp_full_match(snapshot_sha256, '[0-9a-f]{{64}}')),
    original_size BIGINT NOT NULL
        CHECK (original_size BETWEEN 1 AND {MAX_SNAPSHOT_BYTES}),
    archive_path VARCHAR NOT NULL,
    schema_version VARCHAR NOT NULL CHECK (schema_version = '{EXPECTED_SCHEMA_VERSION}'),
    account_mode VARCHAR NOT NULL CHECK (account_mode = '{EXPECTED_ACCOUNT_MODE}'),
    server VARCHAR NOT NULL CHECK (server = '{EXPECTED_SERVER}'),
    symbol VARCHAR NOT NULL CHECK (symbol = '{EXPECTED_SYMBOL}'),
    captured_at_server VARCHAR NOT NULL,
    decision_scope_kind VARCHAR NOT NULL,
    decision_scope_horizon VARCHAR,
    contract_fingerprint VARCHAR NOT NULL
        CHECK (regexp_full_match(contract_fingerprint, '[0-9A-Fa-f]{{64}}')),
    data_quality_status VARCHAR NOT NULL
        CHECK (data_quality_status IN ('valid', 'degraded', 'invalid', 'unknown')),
    catalogue_published_utc VARCHAR NOT NULL,
    child_count BIGINT NOT NULL CHECK (child_count >= 0),
    UNIQUE (snapshot_object_id, snapshot_sha256)
);

CREATE TABLE IF NOT EXISTS {CHILD_TABLE} (
    parent_snapshot_object_id VARCHAR NOT NULL,
    parent_snapshot_sha256 VARCHAR NOT NULL
        CHECK (regexp_full_match(parent_snapshot_sha256, '[0-9a-f]{{64}}')),
    json_pointer VARCHAR NOT NULL CHECK (length(json_pointer) > 0),
    collection_pointer VARCHAR,
    array_index BIGINT,
    child_family VARCHAR NOT NULL
        CHECK (child_family IN ({", ".join(repr(x) for x in CHILD_FAMILIES)})),
    value_kind VARCHAR NOT NULL
        CHECK (value_kind IN ('OBJECT', 'ARRAY', 'STRING', 'NUMBER', 'INTEGER', 'BOOLEAN', 'NULL')),
    value_json VARCHAR NOT NULL,
    CHECK (
        (child_family = 'forming_bar' AND collection_pointer IS NULL AND array_index IS NULL)
        OR
        (child_family != 'forming_bar' AND collection_pointer IS NOT NULL
         AND array_index IS NOT NULL AND array_index >= 0)
    ),
    PRIMARY KEY (parent_snapshot_object_id, json_pointer),
    FOREIGN KEY (parent_snapshot_object_id, parent_snapshot_sha256)
        REFERENCES {PARENT_TABLE}(snapshot_object_id, snapshot_sha256)
);
"""


class SnapshotLineageError(RuntimeError):
    """A catalogue snapshot object or extracted lineage failed validation."""


class SnapshotCatalogueUnavailableError(SnapshotLineageError):
    """A known transient SQLite catalogue read failure."""


class SnapshotArchiveUnavailableError(SnapshotLineageError):
    """A known transient filesystem/archive read failure."""


_TRANSIENT_SQLITE_CODES = frozenset(
    getattr(sqlite3, name)
    for name in ("SQLITE_BUSY", "SQLITE_LOCKED", "SQLITE_IOERR", "SQLITE_CANTOPEN", "SQLITE_PROTOCOL")
    if hasattr(sqlite3, name)
)
_TRANSIENT_FILESYSTEM_ERRNOS = frozenset(
    getattr(errno, name)
    for name in (
        "EACCES", "EPERM", "EBUSY", "EAGAIN", "EWOULDBLOCK", "EINTR",
        "EIO", "ETIMEDOUT", "ESTALE", "ENFILE", "EMFILE",
    )
    if hasattr(errno, name)
)


def _sqlite_primary_error_code(exc: sqlite3.Error) -> int | None:
    code = getattr(exc, "sqlite_errorcode", None)
    return code & 0xFF if isinstance(code, int) else None


def _raise_catalogue_sqlite_error(exc: sqlite3.Error, context: str) -> None:
    error_type = (
        SnapshotCatalogueUnavailableError
        if _sqlite_primary_error_code(exc) in _TRANSIENT_SQLITE_CODES
        else SnapshotLineageError
    )
    raise error_type(f"{context}: {exc}") from exc


def _raise_catalogue_os_error(exc: OSError, context: str) -> None:
    error_type = (
        SnapshotCatalogueUnavailableError
        if exc.errno in _TRANSIENT_FILESYSTEM_ERRNOS
        else SnapshotLineageError
    )
    raise error_type(f"{context}: {exc}") from exc


def _raise_archive_os_error(exc: OSError, context: str) -> None:
    error_type = (
        SnapshotArchiveUnavailableError
        if exc.errno in _TRANSIENT_FILESYSTEM_ERRNOS
        else SnapshotLineageError
    )
    raise error_type(f"{context}: {exc}") from exc


def _require_catalogue_file(path: Path) -> None:
    try:
        details = path.lstat()
    except FileNotFoundError as exc:
        raise SnapshotLineageError(
            f"existing regular read-only catalogue is required: {path}"
        ) from exc
    except OSError as exc:
        _raise_catalogue_os_error(exc, "cannot inspect read-only snapshot catalogue")
    if stat.S_ISLNK(details.st_mode) or not stat.S_ISREG(details.st_mode):
        raise SnapshotLineageError(
            f"existing regular non-symlink read-only catalogue is required: {path}"
        )


def _rollback_catalogue_read(connection: sqlite3.Connection | None) -> None:
    if connection is None or not connection.in_transaction:
        return
    try:
        connection.execute("ROLLBACK")
    except sqlite3.Error:
        # Closing the connection in the caller's finally block releases any
        # remaining read transaction without hiding the original read error.
        pass


@dataclass(frozen=True)
class SnapshotCatalogueRow:
    snapshot_object_id: str
    snapshot_id: str
    run_id: str | None
    account_mode: str | None
    server: str | None
    sha256: str
    original_size: int
    archive_path: str
    schema_version: str | None
    published_utc: str


@dataclass(frozen=True)
class SnapshotParentValues:
    snapshot_object_id: str
    snapshot_id: str
    snapshot_sha256: str
    original_size: int
    archive_path: str
    schema_version: str
    account_mode: str
    server: str
    symbol: str
    captured_at_server: str
    decision_scope_kind: str
    decision_scope_horizon: str | None
    contract_fingerprint: str
    data_quality_status: str
    catalogue_published_utc: str
    child_count: int

    def as_tuple(self) -> tuple[Any, ...]:
        return tuple(getattr(self, field) for field in self.__dataclass_fields__)


@dataclass(frozen=True)
class SnapshotJsonOccurrence:
    parent_snapshot_object_id: str
    parent_snapshot_sha256: str
    json_pointer: str
    collection_pointer: str | None
    array_index: int | None
    child_family: str
    value_kind: str
    value_json: str

    def as_tuple(self) -> tuple[Any, ...]:
        return tuple(getattr(self, field) for field in self.__dataclass_fields__)


@dataclass(frozen=True)
class SnapshotProjection:
    parent: SnapshotParentValues
    children: tuple[SnapshotJsonOccurrence, ...]


@dataclass(frozen=True)
class SnapshotCataloguePage:
    rows: tuple[SnapshotCatalogueRow, ...]
    next_cursor: tuple[str, str] | None
    has_more: bool


@dataclass(frozen=True)
class SnapshotWriteResult:
    snapshot_object_id: str
    snapshot_id: str
    child_count: int
    status: str


def initialize_json_snapshot_schema(db: duckdb.DuckDBPyConnection) -> None:
    """Create JSON parent/child tables; call after the caller's state setup."""
    db.execute(SNAPSHOT_JSON_DDL)


def expected_snapshot_object_id(snapshot_id: str, payload_sha256: str) -> str:
    return hashlib.sha256(
        ("snapshot" + chr(0) + snapshot_id + chr(0) + payload_sha256).encode("utf-8")
    ).hexdigest()


def expected_snapshot_archive_path(payload_sha256: str) -> str:
    return str(SNAPSHOT_ARCHIVE_DIR / f"{payload_sha256}.json.gz")


def _row_mapping(row: SnapshotCatalogueRow | Mapping[str, Any] | Sequence[Any]) -> dict[str, Any]:
    if isinstance(row, SnapshotCatalogueRow):
        return {
            field: getattr(row, field)
            for field in row.__dataclass_fields__
        }
    if isinstance(row, Mapping):
        return dict(row)
    if isinstance(row, Sequence) and not isinstance(row, (str, bytes, bytearray)):
        if len(row) != 10:
            raise SnapshotLineageError("snapshot catalogue tuple must contain exactly ten fields")
        return dict(zip((
            "snapshot_object_id", "snapshot_id", "run_id", "account_mode", "server",
            "sha256", "original_size", "archive_path", "schema_version", "published_utc",
        ), row, strict=True))
    raise SnapshotLineageError("unsupported snapshot catalogue row representation")


def validate_catalogue_row(
    row: SnapshotCatalogueRow | Mapping[str, Any] | Sequence[Any],
) -> SnapshotCatalogueRow:
    """Validate every identity field before touching its gzip archive."""
    values = _row_mapping(row)
    snapshot_id = values.get("snapshot_id")
    digest = values.get("sha256")
    if not isinstance(snapshot_id, str) or SNAPSHOT_ID_RE.fullmatch(snapshot_id) is None:
        raise SnapshotLineageError("catalogue snapshot_id is empty or malformed")
    if not isinstance(digest, str) or SHA256_RE.fullmatch(digest) is None:
        raise SnapshotLineageError("catalogue payload SHA-256 must be lowercase hexadecimal")
    if values.get("run_id") is not None:
        raise SnapshotLineageError("exporter snapshot catalogue run_id must remain NULL")
    if values.get("account_mode") != EXPECTED_ACCOUNT_MODE:
        raise SnapshotLineageError("snapshot catalogue account mode is outside exact LIVE scope")
    if values.get("server") != EXPECTED_SERVER:
        raise SnapshotLineageError("snapshot catalogue server is outside exact HFM LIVE scope")
    if values.get("schema_version") != EXPECTED_SCHEMA_VERSION:
        raise SnapshotLineageError("snapshot catalogue schema version is unsupported")
    size = values.get("original_size")
    if (
        not isinstance(size, int) or isinstance(size, bool)
        or not 0 < size <= MAX_SNAPSHOT_BYTES
    ):
        raise SnapshotLineageError("catalogue original_size is outside the 1..2,000,000 byte limit")
    expected_object_id = expected_snapshot_object_id(snapshot_id, digest)
    if values.get("snapshot_object_id") != expected_object_id:
        raise SnapshotLineageError("catalogue snapshot_object_id does not match deterministic identity")
    expected_path = expected_snapshot_archive_path(digest)
    if values.get("archive_path") != expected_path:
        raise SnapshotLineageError("catalogue archive_path is not the exact content-addressed LIVE path")
    published = values.get("published_utc")
    if not isinstance(published, str) or not published:
        raise SnapshotLineageError("catalogue published_utc is missing")
    return SnapshotCatalogueRow(
        snapshot_object_id=expected_object_id,
        snapshot_id=snapshot_id,
        run_id=None,
        account_mode=EXPECTED_ACCOUNT_MODE,
        server=EXPECTED_SERVER,
        sha256=digest,
        original_size=size,
        archive_path=expected_path,
        schema_version=EXPECTED_SCHEMA_VERSION,
        published_utc=published,
    )



def read_catalogued_snapshot_page(
    catalogue_path: Path,
    *,
    after: tuple[str, str] | None = None,
    limit: int = DEFAULT_SNAPSHOT_CATALOGUE_PAGE_SIZE,
    timeout: float = 1.0,
) -> SnapshotCataloguePage:
    """Read one bounded keyset page of immutable JSON snapshot catalogue rows."""
    if (
        not isinstance(limit, int)
        or isinstance(limit, bool)
        or not 1 <= limit <= MAX_SNAPSHOT_CATALOGUE_PAGE_SIZE
    ):
        raise ValueError(
            f"limit must be between 1 and {MAX_SNAPSHOT_CATALOGUE_PAGE_SIZE}"
        )
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
        raise ValueError("timeout must be a positive number")
    if after is not None:
        if (
            not isinstance(after, tuple)
            or len(after) != 2
            or not isinstance(after[0], str)
            or SNAPSHOT_ID_RE.fullmatch(after[0]) is None
            or not isinstance(after[1], str)
            or SHA256_RE.fullmatch(after[1]) is None
        ):
            raise ValueError("after cursor must be a valid (snapshot_id, snapshot_object_id) pair")

    path = Path(catalogue_path).expanduser()
    _require_catalogue_file(path)
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            path.resolve(strict=True).as_uri() + "?mode=ro",
            uri=True,
            timeout=float(timeout),
            isolation_level=None,
        )
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")

        tables = {
            item[0]
            for item in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if not {"snapshot_objects", "catalogue_schema_migrations"}.issubset(tables):
            raise SnapshotLineageError(
                "archive catalogue schema is missing snapshot object tables"
            )
        migration = connection.execute(
            "SELECT 1 FROM catalogue_schema_migrations WHERE migration_id=?",
            (catalogue.SCHEMA_MIGRATION_ID,),
        ).fetchone()
        if migration is None:
            raise SnapshotLineageError(
                "archive catalogue hardening migration is not recorded"
            )
        columns = {
            item[1]
            for item in connection.execute(
                "PRAGMA table_info(snapshot_objects)"
            ).fetchall()
        }
        expected_columns = {
            "snapshot_object_id", "snapshot_id", "run_id", "account_mode", "server",
            "sha256", "original_size", "archive_path", "schema_version", "published_utc",
        }
        if not expected_columns.issubset(columns):
            raise SnapshotLineageError(
                "snapshot_objects catalogue columns are incomplete"
            )

        scope_params = (
            EXPECTED_ACCOUNT_MODE, EXPECTED_SERVER, EXPECTED_SCHEMA_VERSION
        )
        query = """
            SELECT snapshot_object_id, snapshot_id, run_id, account_mode, server,
                   sha256, original_size, archive_path, schema_version, published_utc
            FROM snapshot_objects
            WHERE account_mode=? AND server=? AND schema_version=?
        """
        params: list[Any] = list(scope_params)
        if after is not None:
            query += """
                AND (
                    snapshot_id > ?
                    OR (snapshot_id = ? AND snapshot_object_id > ?)
                )
            """
            params.extend((after[0], after[0], after[1]))
        query += " ORDER BY snapshot_id, snapshot_object_id LIMIT ?"
        params.append(limit + 1)
        raw = connection.execute(query, params).fetchmany(limit + 1)
        has_more = len(raw) > limit
        rows = tuple(validate_catalogue_row(item) for item in raw[:limit])

        if len({item.snapshot_id for item in rows}) != len(rows):
            raise SnapshotLineageError(
                "catalogue page contains multiple object rows for one snapshot_id"
            )
        if after is not None and rows and rows[0].snapshot_id == after[0]:
            raise SnapshotLineageError(
                "duplicate snapshot_id spans the JSON catalogue keyset page boundary"
            )
        if len({item.snapshot_object_id for item in rows}) != len(rows):
            raise SnapshotLineageError(
                "catalogue page contains duplicate snapshot_object_id rows"
            )

        next_cursor = None
        if has_more and rows:
            next_cursor = (rows[-1].snapshot_id, rows[-1].snapshot_object_id)
        connection.execute("COMMIT")
        return SnapshotCataloguePage(rows, next_cursor, has_more)
    except SnapshotLineageError:
        _rollback_catalogue_read(connection)
        raise
    except sqlite3.Error as exc:
        _rollback_catalogue_read(connection)
        _raise_catalogue_sqlite_error(
            exc, "cannot read bounded snapshot catalogue page"
        )
    except OSError as exc:
        _rollback_catalogue_read(connection)
        _raise_catalogue_os_error(
            exc, "cannot open snapshot catalogue for read-only paging"
        )
    finally:
        if connection is not None:
            connection.close()


def read_catalogued_snapshot_rows(
    catalogue_path: Path,
    *,
    snapshot_ids: Sequence[str] | None = None,
    limit: int = 500_000,
) -> tuple[SnapshotCatalogueRow, ...]:
    """Read registered snapshot metadata from SQLite without changing it."""
    path = Path(catalogue_path).expanduser()
    _require_catalogue_file(path)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("limit must be a positive integer")
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            path.resolve(strict=True).as_uri() + "?mode=ro",
            uri=True,
            timeout=1.0,
            isolation_level=None,
        )
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        tables = {
            item[0] for item in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if not {"snapshot_objects", "catalogue_schema_migrations"}.issubset(tables):
            raise SnapshotLineageError("archive catalogue schema is missing snapshot object tables")
        migration = connection.execute(
            "SELECT 1 FROM catalogue_schema_migrations WHERE migration_id=?",
            (catalogue.SCHEMA_MIGRATION_ID,),
        ).fetchone()
        if migration is None:
            raise SnapshotLineageError("archive catalogue hardening migration is not recorded")
        columns = {
            item[1] for item in connection.execute("PRAGMA table_info(snapshot_objects)")
        }
        expected_columns = {
            "snapshot_object_id", "snapshot_id", "run_id", "account_mode", "server",
            "sha256", "original_size", "archive_path", "schema_version", "published_utc",
        }
        if not expected_columns.issubset(columns):
            raise SnapshotLineageError("snapshot_objects catalogue columns are incomplete")
        query = (
            "SELECT snapshot_object_id, snapshot_id, run_id, account_mode, server, sha256, "
            "original_size, archive_path, schema_version, published_utc "
            "FROM snapshot_objects "
            "WHERE account_mode=? AND server=? AND schema_version=?"
        )
        params: list[Any] = [
            EXPECTED_ACCOUNT_MODE, EXPECTED_SERVER, EXPECTED_SCHEMA_VERSION
        ]
        requested_ids: tuple[str, ...] | None = None
        if snapshot_ids is not None:
            requested_ids = tuple(snapshot_ids)
            if not requested_ids:
                connection.execute("COMMIT")
                return ()
            if any(
                not isinstance(item, str) or SNAPSHOT_ID_RE.fullmatch(item) is None
                for item in requested_ids
            ):
                raise ValueError("snapshot_ids contains an invalid identifier")
            placeholders = ",".join("?" for _ in requested_ids)
            query += f" AND snapshot_id IN ({placeholders})"
            params.extend(requested_ids)
        query += " ORDER BY snapshot_id, snapshot_object_id LIMIT ?"
        params.append(limit + 1)
        raw = connection.execute(query, params).fetchall()
        if len(raw) > limit:
            raise SnapshotLineageError(f"catalogue selection exceeds the {limit} object limit")
        rows = tuple(validate_catalogue_row(item) for item in raw)
        row_ids = [item.snapshot_id for item in rows]
        if len(row_ids) != len(set(row_ids)):
            raise SnapshotLineageError("catalogue contains multiple object rows for one snapshot_id")
        object_ids = [item.snapshot_object_id for item in rows]
        if len(object_ids) != len(set(object_ids)):
            raise SnapshotLineageError("catalogue contains duplicate snapshot_object_id rows")
        if requested_ids is not None:
            found_ids = {item.snapshot_id for item in rows}
            missing_ids = sorted(set(requested_ids) - found_ids)
            if missing_ids:
                raise SnapshotLineageError(
                    "requested snapshot IDs are missing or outside exact LIVE scope: "
                    + ", ".join(missing_ids[:20])
                )
        connection.execute("COMMIT")
        return rows
    except SnapshotLineageError:
        _rollback_catalogue_read(connection)
        raise
    except sqlite3.Error as exc:
        _rollback_catalogue_read(connection)
        _raise_catalogue_sqlite_error(
            exc, "cannot read consistent snapshot catalogue view"
        )
    except OSError as exc:
        _rollback_catalogue_read(connection)
        _raise_catalogue_os_error(
            exc, "cannot open snapshot catalogue for read-only inventory"
        )
    finally:
        if connection is not None:
            connection.close()


def _safe_archive_path(archive_root: Path, relative: str) -> Path:
    root = Path(archive_root)
    try:
        root_details = root.lstat()
    except FileNotFoundError as exc:
        raise SnapshotLineageError(
            "archive root must be an existing non-symlink directory"
        ) from exc
    except OSError as exc:
        _raise_archive_os_error(exc, "cannot inspect snapshot archive root")
    if stat.S_ISLNK(root_details.st_mode) or not stat.S_ISDIR(root_details.st_mode):
        raise SnapshotLineageError("archive root must be an existing non-symlink directory")
    pure = PurePosixPath(relative)
    if (
        not relative or pure.is_absolute() or ".." in pure.parts
        or "\\" in relative or pure.as_posix() != relative
    ):
        raise SnapshotLineageError("unsafe snapshot archive relative path")
    try:
        current = root.resolve(strict=True)
    except OSError as exc:
        _raise_archive_os_error(exc, "cannot resolve snapshot archive root")
    for part in pure.parts:
        current = current / part
        try:
            details = current.lstat()
        except FileNotFoundError as exc:
            raise SnapshotLineageError(
                f"catalogued snapshot archive path is missing: {current}"
            ) from exc
        except OSError as exc:
            _raise_archive_os_error(exc, "cannot inspect catalogued snapshot archive path")
        if stat.S_ISLNK(details.st_mode):
            raise SnapshotLineageError("snapshot archive path contains a symlink")
    try:
        final_details = current.lstat()
    except FileNotFoundError as exc:
        raise SnapshotLineageError(
            f"catalogued snapshot archive path is missing: {current}"
        ) from exc
    except OSError as exc:
        _raise_archive_os_error(exc, "cannot inspect catalogued snapshot archive file")
    if not stat.S_ISREG(final_details.st_mode):
        raise SnapshotLineageError("snapshot archive is not a regular file")
    try:
        current.resolve(strict=True).relative_to(root.resolve(strict=True))
    except OSError as exc:
        _raise_archive_os_error(exc, "cannot resolve catalogued snapshot archive path")
    except ValueError as exc:
        raise SnapshotLineageError(
            "snapshot archive resolves outside configured archive root"
        ) from exc
    return current


def read_verified_snapshot_payload(
    archive_root: Path,
    row: SnapshotCatalogueRow | Mapping[str, Any] | Sequence[Any],
) -> bytes:
    """Read one immutable gzip payload and verify EOF/CRC, exact size and SHA."""
    identity = validate_catalogue_row(row)
    path = _safe_archive_path(archive_root, identity.archive_path)
    fd: int | None = None
    try:
        before_path = path.stat(follow_symlinks=False)
        if not stat.S_ISREG(before_path.st_mode) or before_path.st_size <= 0:
            raise SnapshotLineageError("snapshot gzip must be a non-empty regular file")
        if before_path.st_size > MAX_ARCHIVE_BYTES:
            raise SnapshotLineageError("compressed snapshot exceeds archive byte ceiling")
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        raw = os.fdopen(fd, "rb")
        fd = None
        with raw:
            before_fd = os.fstat(raw.fileno())
            identity_before = (
                before_path.st_dev, before_path.st_ino, before_path.st_size, before_path.st_mtime_ns
            )
            opened = (
                before_fd.st_dev, before_fd.st_ino, before_fd.st_size, before_fd.st_mtime_ns
            )
            if identity_before != opened or not stat.S_ISREG(before_fd.st_mode):
                raise SnapshotLineageError("snapshot archive changed before opening")
            digest = hashlib.sha256()
            chunks: list[bytes] = []
            total = 0
            try:
                with gzip.GzipFile(fileobj=raw, mode="rb") as stream:
                    while True:
                        block = stream.read(min(HASH_BLOCK_SIZE, MAX_SNAPSHOT_BYTES + 1 - total))
                        if not block:
                            break
                        total += len(block)
                        if total > MAX_SNAPSHOT_BYTES:
                            raise SnapshotLineageError("decompressed snapshot exceeds 2,000,000 bytes")
                        digest.update(block)
                        chunks.append(block)
            except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
                raise SnapshotLineageError(
                    f"snapshot gzip EOF/CRC verification failed: {exc}"
                ) from exc
            except OSError as exc:
                _raise_archive_os_error(exc, "cannot read snapshot gzip payload")
            after_fd = os.fstat(raw.fileno())
            after_path = path.stat(follow_symlinks=False)
            finished_fd = (
                after_fd.st_dev, after_fd.st_ino, after_fd.st_size, after_fd.st_mtime_ns
            )
            finished_path = (
                after_path.st_dev, after_path.st_ino, after_path.st_size, after_path.st_mtime_ns
            )
            if finished_fd != opened or finished_path != opened:
                raise SnapshotLineageError("snapshot gzip changed while being read")
            if _safe_archive_path(archive_root, identity.archive_path) != path:
                raise SnapshotLineageError("snapshot archive path changed or became unsafe during read")
            payload = b"".join(chunks)
    except SnapshotLineageError:
        raise
    except OSError as exc:
        _raise_archive_os_error(exc, "cannot safely read snapshot gzip")
    finally:
        if fd is not None:
            os.close(fd)

    if total != identity.original_size:
        raise SnapshotLineageError("decompressed snapshot size differs from catalogue original_size")
    if digest.hexdigest() != identity.sha256:
        raise SnapshotLineageError("decompressed snapshot SHA-256 differs from catalogue payload hash")
    return payload


def _assert_finite_standard_numbers(
    value: Any, path: str = "$", depth: int = 0
) -> None:
    """Reject float overflow and hostile nesting before schema traversal."""
    if depth > MAX_JSON_DEPTH:
        raise SnapshotLineageError("snapshot JSON nesting exceeds the 128-level safety limit")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise SnapshotLineageError(f"JSON number is outside finite publisher range at {path}")
    elif isinstance(value, dict):
        for key, child in value.items():
            _assert_finite_standard_numbers(child, f"{path}/{key}", depth + 1)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _assert_finite_standard_numbers(child, f"{path}/{index}", depth + 1)


def _parse_decimal_json(payload: bytes) -> Any:
    try:
        return json.loads(
            payload.decode("utf-8-sig"),
            object_pairs_hook=publisher._reject_duplicate_pairs,
            parse_float=Decimal,
            parse_constant=publisher._reject_nonfinite_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise SnapshotLineageError(f"snapshot is not strict UTF-8 JSON: {exc}") from exc


def _canonical_json(value: Any) -> str:
    """Serialize an extracted value without converting Decimal to binary float."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        try:
            value.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise SnapshotLineageError("snapshot string contains an invalid Unicode surrogate") from exc
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, float):
        if not math.isfinite(value):
            raise SnapshotLineageError("non-finite float cannot be stored in JSON lineage")
        return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise SnapshotLineageError("non-finite Decimal cannot be stored in JSON lineage")
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ",".join(_canonical_json(item) for item in value) + "]"
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise SnapshotLineageError("JSON object contains a non-string key")
        items = sorted(value.items(), key=lambda item: item[0])
        return "{" + ",".join(
            _canonical_json(key) + ":" + _canonical_json(item)
            for key, item in items
        ) + "}"
    raise SnapshotLineageError(f"unsupported JSON value type: {type(value).__name__}")


def _pointer(tokens: Sequence[str]) -> str:
    if not tokens:
        return ""
    return "/" + "/".join(token.replace("~", "~0").replace("/", "~1") for token in tokens)


def _value_kind(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "BOOLEAN"
    if isinstance(value, dict):
        return "OBJECT"
    if isinstance(value, list):
        return "ARRAY"
    if isinstance(value, (Decimal, float)):
        return "NUMBER"
    if isinstance(value, int):
        return "INTEGER"
    if isinstance(value, str):
        return "STRING"
    raise SnapshotLineageError(f"unsupported JSON child type: {type(value).__name__}")


def _child_family(collection_tokens: Sequence[str]) -> str:
    parts = tuple(collection_tokens)
    if len(parts) == 3 and parts[0] == "bars" and parts[1] in {"M1", "M5", "M15", "H1", "H4"} and parts[2] == "completed_bars":
        return "completed_bar"
    if parts == ("measurements",):
        return "measurement"
    if len(parts) == 3 and parts[0] == "measurements" and parts[2] == "input_refs":
        return "measurement_input_ref"
    if parts == ("data_quality", "issues"):
        return "data_quality_issue"
    if parts == ("external_context", "macro"):
        return "external_macro"
    if parts == ("external_context", "events"):
        return "external_event"
    if parts == ("external_context", "news"):
        return "external_news"
    if len(parts) > 2 and parts[0] == "external_context":
        return "external_context_nested_value"
    if parts == ("provenance", "source_refs"):
        return "provenance_source_ref"
    if parts == ("provenance", "calculation_versions"):
        return "calculation_version"
    if len(parts) == 3 and parts[0] == "bars" and parts[1] in {"M1", "M5", "M15", "H1", "H4"} and parts[2] == "raw_chunk_refs":
        return "bar_raw_chunk_ref"
    if parts == ("ticks", "raw_chunk_refs"):
        return "tick_raw_chunk_ref"
    return "schema_defined_nested_value"


def _resolve_json_pointer(value: Any, pointer: str) -> Any:
    """Resolve one RFC 6901 pointer against the parsed source JSON value."""
    if pointer == "":
        return value
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise SnapshotLineageError("invalid JSON Pointer")
    current = value
    for raw_token in pointer[1:].split("/"):
        if re.search(r"~(?![01])", raw_token):
            raise SnapshotLineageError(f"JSON Pointer contains an invalid escape: {pointer}")
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                raise SnapshotLineageError(f"JSON Pointer key does not exist: {pointer}")
            current = current[token]
        elif isinstance(current, list):
            if re.fullmatch(r"(?:0|[1-9][0-9]*)", token, flags=re.ASCII) is None:
                raise SnapshotLineageError(f"JSON Pointer array index is not canonical: {pointer}")
            index = int(token, 10)
            if index >= len(current):
                raise SnapshotLineageError(f"JSON Pointer array index is out of range: {pointer}")
            current = current[index]
        else:
            raise SnapshotLineageError(f"JSON Pointer traverses a scalar value: {pointer}")
    return current


def verify_snapshot_occurrence_pointers(
    packet: Mapping[str, Any],
    children: Sequence[SnapshotJsonOccurrence],
) -> None:
    """Prove every stored pointer/index resolves to the exact parsed child value."""
    for child in children:
        resolved = _resolve_json_pointer(packet, child.json_pointer)
        if _canonical_json(resolved) != child.value_json:
            raise SnapshotLineageError(
                f"JSON Pointer does not resolve to the serialized child value: {child.json_pointer}"
            )
        if child.child_family == "forming_bar":
            if child.collection_pointer is not None or child.array_index is not None:
                raise SnapshotLineageError("forming-bar singleton has array collection metadata")
            continue
        collection = _resolve_json_pointer(packet, child.collection_pointer or "")
        if not isinstance(collection, list):
            raise SnapshotLineageError(
                f"child collection pointer does not resolve to an array: {child.collection_pointer}"
            )
        if child.array_index is None or child.array_index >= len(collection):
            raise SnapshotLineageError(
                f"child array index is outside its source collection: {child.json_pointer}"
            )
        if collection[child.array_index] != resolved:
            raise SnapshotLineageError(
                f"child array index selects a different source value: {child.json_pointer}"
            )


def extract_snapshot_occurrences(
    packet: Mapping[str, Any],
    *,
    parent_snapshot_object_id: str,
    parent_snapshot_sha256: str,
) -> tuple[SnapshotJsonOccurrence, ...]:
    """Extract every array element recursively, plus forming-bar singleton objects."""
    children: list[SnapshotJsonOccurrence] = []

    projected_value_bytes = 0

    def add(
        value: Any,
        *,
        tokens: tuple[str, ...],
        collection_tokens: tuple[str, ...] | None,
        index: int | None,
        family: str,
    ) -> None:
        nonlocal projected_value_bytes
        json_pointer = _pointer(tokens)
        if not json_pointer:
            raise SnapshotLineageError("root JSON value cannot be a child occurrence")
        value_json = _canonical_json(value)
        try:
            projected_value_bytes += len(value_json.encode("utf-8", errors="strict"))
        except UnicodeEncodeError as exc:
            raise SnapshotLineageError("snapshot contains an invalid Unicode surrogate") from exc
        if projected_value_bytes > MAX_PROJECTED_VALUE_BYTES:
            raise SnapshotLineageError("projected JSON child values exceed the bounded 8 MB limit")
        if len(children) >= MAX_SNAPSHOT_CHILDREN:
            raise SnapshotLineageError("snapshot contains too many JSON child occurrences")
        children.append(SnapshotJsonOccurrence(
            parent_snapshot_object_id=parent_snapshot_object_id,
            parent_snapshot_sha256=parent_snapshot_sha256,
            json_pointer=json_pointer,
            collection_pointer=None if collection_tokens is None else _pointer(collection_tokens),
            array_index=index,
            child_family=family,
            value_kind=_value_kind(value),
            value_json=value_json,
        ))

    def walk(value: Any, tokens: tuple[str, ...], depth: int) -> None:
        if depth > MAX_JSON_DEPTH:
            raise SnapshotLineageError("snapshot JSON nesting exceeds the 128-level safety limit")
        if isinstance(value, dict):
            for key, child in value.items():
                try:
                    key.encode("utf-8", errors="strict")
                except UnicodeEncodeError as exc:
                    raise SnapshotLineageError("snapshot object key contains an invalid Unicode surrogate") from exc
                child_tokens = tokens + (key,)
                if (
                    key == "forming_bar"
                    and isinstance(child, dict)
                    and len(tokens) == 2
                    and tokens[0] == "bars"
                    and tokens[1] in {"M1", "M5", "M15", "H1", "H4"}
                ):
                    add(
                        child,
                        tokens=child_tokens,
                        collection_tokens=None,
                        index=None,
                        family="forming_bar",
                    )
                walk(child, child_tokens, depth + 1)
        elif isinstance(value, list):
            family = _child_family(tokens)
            for index, item in enumerate(value):
                child_tokens = tokens + (str(index),)
                add(
                    item,
                    tokens=child_tokens,
                    collection_tokens=tokens,
                    index=index,
                    family=family,
                )
                walk(item, child_tokens, depth + 1)

    walk(packet, (), 0)
    pointers = [item.json_pointer for item in children]
    if len(pointers) != len(set(pointers)):
        raise SnapshotLineageError("extracted JSON pointers are not unique within parent object")
    return tuple(children)


def build_snapshot_projection(
    archive_root: Path,
    row: SnapshotCatalogueRow | Mapping[str, Any] | Sequence[Any],
    *,
    validate_schema: Any = None,
) -> SnapshotProjection:
    """Verify one catalogue archive, validate publisher semantics and build child lineage.

    The existing publisher decoder/semantic validator intentionally expects
    Python int/float values. Validate that original parse first. Then parse the
    same verified bytes again with Decimal for lossless child JSON serialization.
    """
    identity = validate_catalogue_row(row)
    payload = read_verified_snapshot_payload(archive_root, identity)
    validate_schema = validate_schema or publisher.load_schema_validator(publisher.DEFAULT_SCHEMA_PATH)
    try:
        standard_packet = publisher._decode_json(payload, f"snapshot {identity.snapshot_id}")
        _assert_finite_standard_numbers(standard_packet)
        publisher.validate_published_snapshot_contract(
            standard_packet, validate_schema, expected_environment="LIVE"
        )
        decimal_packet = _parse_decimal_json(payload)
    except RecursionError as exc:
        raise SnapshotLineageError("snapshot JSON exceeds parser nesting capacity") from exc
    if not isinstance(decimal_packet, dict):
        raise SnapshotLineageError("validated snapshot root must be a JSON object")
    instrument = decimal_packet.get("instrument")
    captured_at = decimal_packet.get("captured_at")
    decision_scope = decimal_packet.get("decision_scope")
    data_quality = decimal_packet.get("data_quality")
    if not all(isinstance(item, dict) for item in (instrument, captured_at, decision_scope, data_quality)):
        raise SnapshotLineageError("snapshot identity projections are missing required objects")
    if (
        decimal_packet.get("snapshot_id") != identity.snapshot_id
        or decimal_packet.get("schema_version") != identity.schema_version
        or instrument.get("symbol") != EXPECTED_SYMBOL
        or instrument.get("server") != EXPECTED_SERVER
        or instrument.get("account_mode") != EXPECTED_ACCOUNT_MODE
    ):
        raise SnapshotLineageError("embedded snapshot identity differs from verified catalogue row")
    capture_value = captured_at.get("value")
    fingerprint = instrument.get("contract_fingerprint")
    scope_kind = decision_scope.get("kind")
    quality_status = data_quality.get("status")
    horizon = decision_scope.get("horizon")
    if not all(isinstance(value, str) and value for value in (
        capture_value, fingerprint, scope_kind, quality_status
    )):
        raise SnapshotLineageError("snapshot parent metadata contains missing required values")
    if horizon is not None and not isinstance(horizon, str):
        raise SnapshotLineageError("snapshot decision horizon must be a string or null")

    parent_without_count = {
        "snapshot_object_id": identity.snapshot_object_id,
        "snapshot_id": identity.snapshot_id,
        "snapshot_sha256": identity.sha256,
        "original_size": identity.original_size,
        "archive_path": identity.archive_path,
        "schema_version": identity.schema_version,
        "account_mode": identity.account_mode,
        "server": identity.server,
        "symbol": EXPECTED_SYMBOL,
        "captured_at_server": capture_value,
        "decision_scope_kind": scope_kind,
        "decision_scope_horizon": horizon,
        "contract_fingerprint": fingerprint,
        "data_quality_status": quality_status,
        "catalogue_published_utc": identity.published_utc,
    }
    children = extract_snapshot_occurrences(
        decimal_packet,
        parent_snapshot_object_id=identity.snapshot_object_id,
        parent_snapshot_sha256=identity.sha256,
    )
    verify_snapshot_occurrence_pointers(decimal_packet, children)
    parent = SnapshotParentValues(**parent_without_count, child_count=len(children))
    return SnapshotProjection(parent=parent, children=children)


def _read_existing_projection(
    db: duckdb.DuckDBPyConnection,
    snapshot_object_id: str,
) -> tuple[tuple[Any, ...] | None, tuple[tuple[Any, ...], ...]]:
    parent_row = db.execute(
        f"SELECT * FROM {PARENT_TABLE} WHERE snapshot_object_id=?",
        (snapshot_object_id,),
    ).fetchone()
    if parent_row is None:
        return None, ()
    child_rows = db.execute(
        f"SELECT parent_snapshot_object_id, parent_snapshot_sha256, json_pointer, "
        f"collection_pointer, array_index, child_family, value_kind, value_json "
        f"FROM {CHILD_TABLE} WHERE parent_snapshot_object_id=? ORDER BY json_pointer",
        (snapshot_object_id,),
    ).fetchall()
    return tuple(parent_row), tuple(tuple(row) for row in child_rows)


def _require_caller_transaction(db: duckdb.DuckDBPyConnection) -> None:
    """Require an explicit caller transaction; reject separate autocommit statements."""
    first = db.execute("SELECT txid_current()").fetchall()
    second = db.execute("SELECT txid_current()").fetchall()
    if (
        len(first) != 1 or len(second) != 1
        or first[0][0] != second[0][0]
    ):
        raise SnapshotLineageError(
            "snapshot parent and children require one explicit caller-owned DuckDB transaction"
        )


def write_snapshot_projection(
    db: duckdb.DuckDBPyConnection,
    projection: SnapshotProjection,
    *,
    fail_after_child_inserts: int | None = None,
) -> SnapshotWriteResult:
    """Write one complete parent/child projection inside the caller transaction.

    The caller must issue BEGIN/COMMIT/ROLLBACK. This function never owns a
    connection or transaction. Replays compare every persisted value and are
    accepted only when the existing parent and child set are byte-for-byte equal.
    """
    _require_caller_transaction(db)
    parent = projection.parent
    if (
        not isinstance(parent.snapshot_id, str)
        or SNAPSHOT_ID_RE.fullmatch(parent.snapshot_id) is None
        or not isinstance(parent.snapshot_sha256, str)
        or SHA256_RE.fullmatch(parent.snapshot_sha256) is None
    ):
        raise SnapshotLineageError("projection parent snapshot ID/hash is malformed")
    if parent.snapshot_object_id != expected_snapshot_object_id(
        parent.snapshot_id, parent.snapshot_sha256
    ):
        raise SnapshotLineageError("projection parent object ID does not match snapshot ID/hash")
    if (
        not isinstance(parent.snapshot_id, str)
        or SNAPSHOT_ID_RE.fullmatch(parent.snapshot_id) is None
        or not isinstance(parent.snapshot_sha256, str)
        or parent.snapshot_sha256 != parent.snapshot_sha256.lower()
        or SHA256_RE.fullmatch(parent.snapshot_sha256) is None
        or parent.archive_path != expected_snapshot_archive_path(parent.snapshot_sha256)
        or not isinstance(parent.original_size, int)
        or isinstance(parent.original_size, bool)
        or not 0 < parent.original_size <= MAX_SNAPSHOT_BYTES
        or parent.account_mode != EXPECTED_ACCOUNT_MODE
        or parent.server != EXPECTED_SERVER
        or parent.symbol != EXPECTED_SYMBOL
        or parent.schema_version != EXPECTED_SCHEMA_VERSION
        or not isinstance(parent.captured_at_server, str)
        or not parent.captured_at_server
        or not isinstance(parent.decision_scope_kind, str)
        or not parent.decision_scope_kind
        or (
            parent.decision_scope_horizon is not None
            and not isinstance(parent.decision_scope_horizon, str)
        )
        or parent.data_quality_status not in {"valid", "degraded", "invalid", "unknown"}
        or not isinstance(parent.catalogue_published_utc, str)
        or not parent.catalogue_published_utc
        or not isinstance(parent.contract_fingerprint, str)
        or re.fullmatch(r"[0-9A-Fa-f]{64}", parent.contract_fingerprint) is None
        or not isinstance(parent.child_count, int)
        or isinstance(parent.child_count, bool)
        or parent.child_count < 0
    ):
        raise SnapshotLineageError("projection parent metadata differs from exact LIVE snapshot contract")
    if len(projection.children) != parent.child_count:
        raise SnapshotLineageError("projection child count differs from parent declaration")
    pointers = [item.json_pointer for item in projection.children]
    if len(pointers) != len(set(pointers)):
        raise SnapshotLineageError("projection contains duplicate JSON pointers")
    for child in projection.children:
        if (
            child.parent_snapshot_object_id != parent.snapshot_object_id
            or child.parent_snapshot_sha256 != parent.snapshot_sha256
            or child.child_family not in CHILD_FAMILIES
            or child.value_kind not in {"OBJECT", "ARRAY", "STRING", "NUMBER", "INTEGER", "BOOLEAN", "NULL"}
        ):
            raise SnapshotLineageError("projection child identity or family differs from parent contract")
        if not isinstance(child.json_pointer, str) or not child.json_pointer.startswith("/"):
            raise SnapshotLineageError("child JSON Pointer must be a non-empty RFC 6901 pointer")
        if child.child_family == "forming_bar":
            if (
                child.collection_pointer is not None
                or child.array_index is not None
                or re.fullmatch(r"/bars/(?:M1|M5|M15|H1|H4)/forming_bar", child.json_pointer) is None
                or child.value_kind != "OBJECT"
            ):
                raise SnapshotLineageError("forming-bar singleton pointer/index contract is invalid")
        elif (
            not isinstance(child.collection_pointer, str)
            or not child.collection_pointer.startswith("/")
            or not isinstance(child.array_index, int)
            or isinstance(child.array_index, bool)
            or child.array_index < 0
            or child.json_pointer != f"{child.collection_pointer}/{child.array_index}"
        ):
            raise SnapshotLineageError("array child pointer/index identity is inconsistent")
    expected_parent = parent.as_tuple()
    existing_parent, existing_children = _read_existing_projection(
        db, parent.snapshot_object_id
    )
    expected_children = tuple(sorted(
        (child.as_tuple() for child in projection.children),
        key=lambda row: row[2],
    ))
    if existing_parent is not None:
        if existing_parent != expected_parent or existing_children != expected_children:
            raise SnapshotLineageError("existing snapshot parent/child projection conflicts with verified archive")
        return SnapshotWriteResult(
            parent.snapshot_object_id, parent.snapshot_id, parent.child_count, "NOOP"
        )

    same_snapshot = db.execute(
        f"SELECT snapshot_object_id, snapshot_sha256 FROM {PARENT_TABLE} WHERE snapshot_id=?",
        (parent.snapshot_id,),
    ).fetchone()
    if same_snapshot is not None:
        raise SnapshotLineageError("snapshot_id already exists with a different parent object/hash")

    db.execute(
        f"INSERT INTO {PARENT_TABLE} VALUES ({', '.join('?' for _ in expected_parent)})",
        expected_parent,
    )
    columns = (
        "parent_snapshot_object_id", "parent_snapshot_sha256", "json_pointer",
        "collection_pointer", "array_index", "child_family", "value_kind", "value_json",
    )
    placeholders = ", ".join("?" for _ in columns)
    statement = (
        f"INSERT INTO {CHILD_TABLE} ({', '.join(columns)}) "
        f"VALUES ({placeholders})"
    )
    for count, child in enumerate(projection.children, start=1):
        db.execute(statement, child.as_tuple())
        if fail_after_child_inserts is not None and count >= fail_after_child_inserts:
            raise RuntimeError("injected snapshot child-write failure")
    persisted_parent, persisted_children = _read_existing_projection(
        db, parent.snapshot_object_id
    )
    if persisted_parent != expected_parent or persisted_children != expected_children:
        raise SnapshotLineageError("persisted snapshot parent/child verification failed")
    if len(persisted_children) != parent.child_count:
        raise SnapshotLineageError("persisted snapshot child count differs from parent declaration")
    return SnapshotWriteResult(
        parent.snapshot_object_id, parent.snapshot_id, parent.child_count, "INSERTED"
    )
