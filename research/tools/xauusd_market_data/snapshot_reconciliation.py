#!/usr/bin/env python3
"""Audit and explicitly reconcile XAUUSD published-snapshot catalogue coverage.

Audit is read-only apart from the shared publisher lock file. Apply mode registers
only validated snapshot bytes through archive_catalogue.archive_published_snapshot.
"""

from __future__ import annotations

import argparse
import errno
import gzip
import hashlib
import json
import os
import re
import sqlite3
import stat
import sys
import zlib
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import archive_catalogue as catalogue
import publish_snapshots as publisher

MAX_SNAPSHOT_BYTES = 2_000_000
MAX_PUBLISHED_JSON_FILES = 250_000
MAX_SNAPSHOT_GZIP_FILES = 250_000
MAX_CATALOGUE_ROWS = 500_000
HASH_BLOCK_SIZE = 64 * 1024
EXPECTED_ACCOUNT_MODE = "real"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"
SNAPSHOT_ARCHIVE_DIR = PurePosixPath("snapshots/real/HFMarketsKE-Live2")
SNAPSHOT_ARCHIVE_NAME = re.compile(r"^([0-9a-f]{64})\.json\.gz$")

CATALOGUE_COLUMNS = (
    "snapshot_object_id",
    "snapshot_id",
    "run_id",
    "account_mode",
    "server",
    "sha256",
    "original_size",
    "archive_path",
    "schema_version",
    "published_utc",
)


class ReconciliationError(RuntimeError):
    """The audit could not establish a safe, complete input snapshot."""


@dataclass(frozen=True)
class SnapshotRow:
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
class SnapshotIdentity:
    snapshot_id: str
    account_mode: str
    server: str
    schema_version: str
    broker_server_capture_time: str
    sha256: str
    original_size: int
    source_kind: str
    source_path: str


def _resolve_existing_directory(value: Path, label: str) -> Path:
    value = Path(value)
    try:
        if value.is_symlink():
            raise ReconciliationError(f"{label} must not be a symlink: {value}")
        resolved = value.resolve(strict=True)
    except OSError as exc:
        raise ReconciliationError(f"{label} is unavailable: {value}: {exc}") from exc
    if not resolved.is_dir():
        raise ReconciliationError(f"{label} is not a directory: {resolved}")
    return resolved


def _existing_catalogue_path(archive_root: Path) -> Path:
    path = archive_root / "index.sqlite3"
    try:
        if path.is_symlink() or not path.is_file():
            raise ReconciliationError(
                f"existing regular catalogue database is required: {path}"
            )
        return path.resolve(strict=True)
    except OSError as exc:
        raise ReconciliationError(f"cannot inspect catalogue database {path}: {exc}") from exc


def _check_catalogue_schema(db: sqlite3.Connection) -> None:
    tables = {
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    required_tables = {"snapshot_objects", "catalogue_schema_migrations"}
    missing = required_tables - tables
    if missing:
        raise ReconciliationError(
            f"catalogue schema is missing required tables: {sorted(missing)}"
        )
    columns = {
        row[1]
        for row in db.execute("PRAGMA table_info(snapshot_objects)")
    }
    missing_columns = set(CATALOGUE_COLUMNS) - columns
    if missing_columns:
        raise ReconciliationError(
            f"snapshot_objects schema is missing columns: {sorted(missing_columns)}"
        )
    migration = db.execute(
        "SELECT 1 FROM catalogue_schema_migrations WHERE migration_id=?",
        (catalogue.SCHEMA_MIGRATION_ID,),
    ).fetchone()
    if migration is None:
        raise ReconciliationError(
            f"required catalogue migration is not recorded: {catalogue.SCHEMA_MIGRATION_ID}"
        )


def _read_catalogue_snapshot(db_path: Path) -> list[SnapshotRow]:
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            db_path.as_uri() + "?mode=ro",
            uri=True,
            timeout=1.0,
            isolation_level=None,
        )
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        _check_catalogue_schema(connection)
        query = (
            "SELECT " + ", ".join(CATALOGUE_COLUMNS)
            + " FROM snapshot_objects ORDER BY snapshot_id, snapshot_object_id"
        )
        raw_rows = connection.execute(query).fetchmany(MAX_CATALOGUE_ROWS + 1)
        if len(raw_rows) > MAX_CATALOGUE_ROWS:
            raise ReconciliationError(
                f"catalogue has more than {MAX_CATALOGUE_ROWS} snapshot rows; use a narrower catalogue view"
            )
        rows = [SnapshotRow(*row) for row in raw_rows]
        connection.execute("COMMIT")
        return rows
    except ReconciliationError:
        raise
    except sqlite3.Error as exc:
        raise ReconciliationError(f"cannot read a consistent snapshot catalogue view: {exc}") from exc
    finally:
        if connection is not None:
            try:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            connection.close()


def _open_catalogue_for_apply(db_path: Path) -> sqlite3.Connection:
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(
            db_path.as_uri() + "?mode=rw",
            uri=True,
            timeout=5.0,
            isolation_level=None,
        )
        connection.execute("PRAGMA busy_timeout=5000")
        _check_catalogue_schema(connection)
        return connection
    except (sqlite3.Error, ReconciliationError) as exc:
        if connection is not None:
            try:
                connection.close()
            except sqlite3.Error:
                pass
        if isinstance(exc, ReconciliationError):
            raise
        raise ReconciliationError(f"cannot open existing catalogue for explicit apply: {exc}") from exc


def _read_stable_published_file(path: Path) -> bytes:
    try:
        before_path = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise ReconciliationError(f"cannot stat published snapshot: {path}: {exc}") from exc
    if not stat.S_ISREG(before_path.st_mode):
        raise ReconciliationError(f"published snapshot is not a regular file: {path}")
    if not 0 < before_path.st_size <= MAX_SNAPSHOT_BYTES:
        raise ReconciliationError(
            f"published snapshot size must be 1..{MAX_SNAPSHOT_BYTES} bytes: {path}"
        )

    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise ReconciliationError(f"cannot safely open published snapshot: {path}: {exc}") from exc

    try:
        before_fd = os.fstat(fd)
        if not stat.S_ISREG(before_fd.st_mode):
            raise ReconciliationError(f"opened published snapshot is not a regular file: {path}")
        identity = (before_path.st_dev, before_path.st_ino, before_path.st_size, before_path.st_mtime_ns)
        opened = (before_fd.st_dev, before_fd.st_ino, before_fd.st_size, before_fd.st_mtime_ns)
        if identity != opened:
            raise ReconciliationError(f"published snapshot changed before read: {path}")

        chunks: list[bytes] = []
        total = 0
        while True:
            block = os.read(fd, min(HASH_BLOCK_SIZE, MAX_SNAPSHOT_BYTES + 1 - total))
            if not block:
                break
            chunks.append(block)
            total += len(block)
            if total > MAX_SNAPSHOT_BYTES:
                raise ReconciliationError(f"published snapshot exceeds {MAX_SNAPSHOT_BYTES} bytes: {path}")

        after_fd = os.fstat(fd)
        after_path = path.stat(follow_symlinks=False)
        final_fd = (after_fd.st_dev, after_fd.st_ino, after_fd.st_size, after_fd.st_mtime_ns)
        final_path = (after_path.st_dev, after_path.st_ino, after_path.st_size, after_path.st_mtime_ns)
        if final_fd != opened or final_path != opened or total != before_path.st_size:
            raise ReconciliationError(f"published snapshot changed while being read: {path}")
        return b"".join(chunks)
    finally:
        os.close(fd)


def _stream_gzip_payload(
    archive_path: Path,
    *,
    expected_sha256: str | None = None,
    expected_size: int | None = None,
) -> tuple[bytes | None, str | None]:
    digest = hashlib.sha256()
    chunks: list[bytes] = []
    total = 0
    fd: int | None = None
    try:
        before_path = archive_path.stat(follow_symlinks=False)
        if not stat.S_ISREG(before_path.st_mode):
            return None, "ARCHIVE_NOT_REGULAR_FILE"
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(archive_path, flags)
        raw = os.fdopen(fd, "rb")
        fd = None
        with raw:
            before_fd = os.fstat(raw.fileno())
            initial = (
                before_path.st_dev, before_path.st_ino,
                before_path.st_size, before_path.st_mtime_ns,
            )
            opened = (
                before_fd.st_dev, before_fd.st_ino,
                before_fd.st_size, before_fd.st_mtime_ns,
            )
            if initial != opened or not stat.S_ISREG(before_fd.st_mode):
                return None, "ARCHIVE_CHANGED_BEFORE_READ"

            with gzip.GzipFile(fileobj=raw, mode="rb") as stream:
                while True:
                    block = stream.read(HASH_BLOCK_SIZE)
                    if not block:
                        break
                    total += len(block)
                    if total > MAX_SNAPSHOT_BYTES:
                        return None, f"DECOMPRESSED_SIZE_EXCEEDS_LIMIT:{MAX_SNAPSHOT_BYTES}"
                    digest.update(block)
                    chunks.append(block)

            after_fd = os.fstat(raw.fileno())
            after_path = archive_path.stat(follow_symlinks=False)
            finished = (
                after_fd.st_dev, after_fd.st_ino,
                after_fd.st_size, after_fd.st_mtime_ns,
            )
            final_path = (
                after_path.st_dev, after_path.st_ino,
                after_path.st_size, after_path.st_mtime_ns,
            )
            if finished != opened or final_path != opened:
                return None, "ARCHIVE_CHANGED_DURING_READ"

    except FileNotFoundError:
        return None, "ARCHIVE_MISSING"
    except PermissionError as exc:
        return None, f"ARCHIVE_UNAVAILABLE:{exc}"
    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        return None, f"GZIP_CORRUPT:{exc}"
    except OSError as exc:
        if exc.errno in {errno.ELOOP, errno.EACCES, errno.EPERM}:
            return None, f"ARCHIVE_UNAVAILABLE:{exc}"
        return None, f"ARCHIVE_IO_ERROR:{exc}"
    finally:
        if fd is not None:
            os.close(fd)

    actual_sha = digest.hexdigest()
    if expected_size is not None and total != expected_size:
        return None, f"ARCHIVE_SIZE_MISMATCH:{total}!={expected_size}"
    if expected_sha256 is not None and actual_sha != expected_sha256:
        return None, f"ARCHIVE_SHA256_MISMATCH:{actual_sha}!={expected_sha256}"
    return b"".join(chunks), None


def _archive_path(archive_root: Path, relative: str) -> Path:
    pure = PurePosixPath(relative)
    if (
        not relative
        or pure.is_absolute()
        or ".." in pure.parts
        or "\\" in relative
        or pure.as_posix() != relative
    ):
        raise ReconciliationError(f"unsafe catalogue archive path: {relative!r}")
    try:
        return catalogue.safe_join(archive_root, *pure.parts)
    except (catalogue.ArchivePathError, OSError) as exc:
        raise ReconciliationError(f"unsafe/unavailable catalogue archive path {relative!r}: {exc}") from exc


def _snapshot_archive_relative(sha256: str) -> str:
    return str(SNAPSHOT_ARCHIVE_DIR / f"{sha256}.json.gz")


def _validate_identity(
    payload: bytes,
    *,
    source_kind: str,
    source_path: str,
    validate_schema: Any,
) -> SnapshotIdentity:
    packet = publisher._decode_json(payload, f"{source_kind} snapshot {source_path}")
    publisher.validate_published_snapshot_contract(
        packet,
        validate_schema,
        expected_environment="LIVE",
    )
    instrument = packet["instrument"]
    snapshot_id = packet["snapshot_id"]
    return SnapshotIdentity(
        snapshot_id=snapshot_id,
        account_mode=instrument["account_mode"],
        server=instrument["server"],
        schema_version=packet["schema_version"],
        broker_server_capture_time=packet["captured_at"]["value"],
        sha256=publisher.sha256_bytes(payload),
        original_size=len(payload),
        source_kind=source_kind,
        source_path=source_path,
    )


def _scan_published_json(
    published_dir: Path,
    validate_schema: Any,
) -> tuple[list[SnapshotIdentity], list[dict[str, Any]]]:
    identities: list[SnapshotIdentity] = []
    findings: list[dict[str, Any]] = []
    entries = sorted(published_dir.iterdir(), key=lambda item: item.name)
    if len(entries) > MAX_PUBLISHED_JSON_FILES:
        raise ReconciliationError(
            f"published directory has more than {MAX_PUBLISHED_JSON_FILES} entries"
        )
    for path in entries:
        if not path.name.endswith(".json"):
            continue
        if path.is_symlink():
            findings.append({
                "path": str(path),
                "status": "INVALID_PUBLISHED_JSON",
                "reason": "SYMLINK_NOT_ALLOWED",
            })
            continue
        if not path.is_file():
            findings.append({
                "path": str(path),
                "status": "INVALID_PUBLISHED_JSON",
                "reason": "NOT_A_REGULAR_FILE",
            })
            continue
        try:
            payload = _read_stable_published_file(path)
            identity = _validate_identity(
                payload,
                source_kind="published_json",
                source_path=path.name,
                validate_schema=validate_schema,
            )
            if path.name != f"{identity.snapshot_id}.json":
                raise ReconciliationError(
                    f"filename does not match embedded snapshot_id {identity.snapshot_id!r}"
                )
            identities.append(identity)
            findings.append({
                "path": path.name,
                "snapshot_id": identity.snapshot_id,
                "sha256": identity.sha256,
                "original_size": identity.original_size,
                "status": "VALIDATED_PUBLISHED_JSON",
            })
        except (publisher.HandoffError, ReconciliationError, OSError) as exc:
            findings.append({
                "path": str(path),
                "status": "INVALID_PUBLISHED_JSON",
                "reason": str(exc),
            })
    return identities, findings


def _scan_snapshot_gzip_orphans(
    archive_root: Path,
    catalogue_rows: list[SnapshotRow],
    validate_schema: Any,
) -> tuple[list[SnapshotIdentity], list[dict[str, Any]]]:
    identities: list[SnapshotIdentity] = []
    findings: list[dict[str, Any]] = []
    catalogued_paths = {row.archive_path for row in catalogue_rows}
    relative_dir = str(SNAPSHOT_ARCHIVE_DIR)
    try:
        directory = _archive_path(archive_root, relative_dir)
    except ReconciliationError as exc:
        findings.append({
            "path": relative_dir,
            "status": "SNAPSHOT_ARCHIVE_DIRECTORY_UNAVAILABLE",
            "reason": str(exc),
        })
        return identities, findings

    if not directory.exists():
        return identities, findings
    if directory.is_symlink() or not directory.is_dir():
        findings.append({
            "path": relative_dir,
            "status": "UNIDENTIFIABLE_GZIP_ORPHAN",
            "reason": "CANONICAL_SNAPSHOT_ARCHIVE_DIRECTORY_IS_NOT_A_REGULAR_DIRECTORY",
        })
        return identities, findings

    entries = sorted(directory.iterdir(), key=lambda item: item.name)
    if len(entries) > MAX_SNAPSHOT_GZIP_FILES:
        raise ReconciliationError(
            f"snapshot archive directory has more than {MAX_SNAPSHOT_GZIP_FILES} entries"
        )
    for path in entries:
        if path.suffix != ".gz":
            continue
        try:
            relative_path = path.relative_to(archive_root).as_posix()
        except ValueError:
            continue
        if relative_path in catalogued_paths:
            continue
        if path.is_symlink() or not path.is_file():
            findings.append({
                "path": relative_path,
                "status": "UNIDENTIFIABLE_GZIP_ORPHAN",
                "reason": "SYMLINK_OR_NON_REGULAR_FILE",
            })
            continue
        match = SNAPSHOT_ARCHIVE_NAME.fullmatch(path.name)
        if match is None:
            findings.append({
                "path": relative_path,
                "status": "UNIDENTIFIABLE_GZIP_ORPHAN",
                "reason": "NON_CANONICAL_SNAPSHOT_ARCHIVE_NAME",
            })
            continue
        expected_hash = match.group(1)
        payload, error = _stream_gzip_payload(path, expected_sha256=expected_hash)
        if error is not None or payload is None:
            findings.append({
                "path": relative_path,
                "status": "UNIDENTIFIABLE_GZIP_ORPHAN",
                "sha256_from_path": expected_hash,
                "reason": error or "GZIP_PAYLOAD_UNAVAILABLE",
            })
            continue
        try:
            identity = _validate_identity(
                payload,
                source_kind="snapshot_gzip_orphan",
                source_path=relative_path,
                validate_schema=validate_schema,
            )
            if identity.account_mode != EXPECTED_ACCOUNT_MODE or identity.server != EXPECTED_SERVER:
                raise ReconciliationError("orphan payload identity does not match canonical LIVE archive path")
            identities.append(identity)
            findings.append({
                "path": relative_path,
                "snapshot_id": identity.snapshot_id,
                "sha256": identity.sha256,
                "original_size": identity.original_size,
                "status": "VALIDATED_GZIP_ORPHAN",
            })
        except (publisher.HandoffError, ReconciliationError) as exc:
            findings.append({
                "path": relative_path,
                "status": "UNIDENTIFIABLE_GZIP_ORPHAN",
                "sha256_from_path": expected_hash,
                "reason": str(exc),
            })
    return identities, findings


def _expected_object_id(snapshot_id: str, digest: str) -> str:
    return hashlib.sha256(
        ("snapshot" + chr(0) + snapshot_id + chr(0) + digest).encode("utf-8")
    ).hexdigest()


def _validate_catalogue_row(identity: SnapshotIdentity, row: SnapshotRow) -> str | None:
    expected_archive = _snapshot_archive_relative(identity.sha256)
    expected_object_id = _expected_object_id(identity.snapshot_id, identity.sha256)
    if row.snapshot_id != identity.snapshot_id:
        return "SNAPSHOT_ID_MISMATCH"
    if row.snapshot_object_id != expected_object_id:
        return "SNAPSHOT_OBJECT_ID_MISMATCH"
    if row.run_id is not None:
        return "UNEXPECTED_RUN_ID_NOT_SUPPLIED_BY_EXPORTER"
    if row.account_mode != identity.account_mode:
        return "ACCOUNT_MODE_MISMATCH"
    if row.server != identity.server:
        return "SERVER_MISMATCH"
    if row.sha256 != identity.sha256:
        return "SHA256_MISMATCH"
    if row.original_size != identity.original_size:
        return "ORIGINAL_SIZE_MISMATCH"
    if row.archive_path != expected_archive:
        return "ARCHIVE_PATH_MISMATCH"
    if row.schema_version != identity.schema_version:
        return "SCHEMA_VERSION_MISMATCH"
    return None


def _verify_catalogue_row_archive(
    archive_root: Path,
    row: SnapshotRow,
    validate_schema: Any,
) -> tuple[str, str | None, SnapshotIdentity | None]:
    try:
        path = _archive_path(archive_root, row.archive_path)
    except ReconciliationError as exc:
        return "ARCHIVE_PATH_UNSAFE", str(exc), None
    payload, error = _stream_gzip_payload(
        path,
        expected_sha256=row.sha256,
        expected_size=row.original_size,
    )
    if error is not None:
        if error == "ARCHIVE_MISSING":
            return "ARCHIVE_MISSING", error, None
        return "ARCHIVE_CORRUPT_OR_UNAVAILABLE", error, None
    if payload is None:
        return "ARCHIVE_CORRUPT_OR_UNAVAILABLE", "ARCHIVE_PAYLOAD_MISSING", None
    try:
        identity = _validate_identity(
            payload,
            source_kind="catalogued_snapshot_archive",
            source_path=row.archive_path,
            validate_schema=validate_schema,
        )
    except (publisher.HandoffError, ReconciliationError) as exc:
        return "ARCHIVE_CONTENT_INVALID", str(exc), None
    mismatch = _validate_catalogue_row(identity, row)
    if mismatch is not None:
        return "ARCHIVE_CATALOGUE_IDENTITY_MISMATCH", mismatch, identity
    return "ARCHIVE_VERIFIED", None, identity


def _evaluate_identity(
    identity: SnapshotIdentity,
    rows_by_id: dict[str, list[SnapshotRow]],
    archive_root: Path,
    validate_schema: Any,
) -> tuple[dict[str, Any], bool]:
    rows = rows_by_id.get(identity.snapshot_id, [])
    expected_archive = _snapshot_archive_relative(identity.sha256)
    if len(rows) > 1:
        return ({
            "snapshot_id": identity.snapshot_id,
            "sha256": identity.sha256,
            "status": "CATALOGUE_IDENTITY_CONFLICT",
            "reason": "MULTIPLE_CATALOGUE_ROWS_FOR_SNAPSHOT_ID",
            "catalogue_rows": len(rows),
            "archive_path": expected_archive,
        }, False)
    if not rows:
        try:
            path = _archive_path(archive_root, expected_archive)
        except ReconciliationError as exc:
            return ({
                "snapshot_id": identity.snapshot_id,
                "sha256": identity.sha256,
                "status": "CATALOGUE_ROW_MISSING_ARCHIVE_BLOCKED",
                "reason": str(exc),
                "archive_path": expected_archive,
            }, False)
        if path.exists():
            payload, error = _stream_gzip_payload(
                path,
                expected_sha256=identity.sha256,
                expected_size=identity.original_size,
            )
            if error is not None or payload is None:
                return ({
                    "snapshot_id": identity.snapshot_id,
                    "sha256": identity.sha256,
                    "status": "CATALOGUE_ROW_MISSING_CORRUPT_ARCHIVE_BLOCKED",
                    "reason": error or "EXISTING_ARCHIVE_BYTES_UNAVAILABLE",
                    "archive_path": expected_archive,
                }, False)
            return ({
                "snapshot_id": identity.snapshot_id,
                "sha256": identity.sha256,
                "status": "CATALOGUE_ROW_MISSING_ARCHIVE_PRESENT",
                "reason": "VALIDATED_ARCHIVE_EXISTS_WITHOUT_SNAPSHOT_OBJECT_ROW",
                "archive_path": expected_archive,
            }, True)
        return ({
            "snapshot_id": identity.snapshot_id,
            "sha256": identity.sha256,
            "status": "CATALOGUE_ROW_MISSING",
            "reason": "VALIDATED_SNAPSHOT_HAS_NO_CATALOGUE_ROW_OR_ARCHIVE",
            "archive_path": expected_archive,
        }, True)

    row = rows[0]
    mismatch = _validate_catalogue_row(identity, row)
    if mismatch is not None:
        return ({
            "snapshot_id": identity.snapshot_id,
            "sha256": identity.sha256,
            "status": "CATALOGUE_IDENTITY_CONFLICT",
            "reason": mismatch,
            "catalogue_object_id": row.snapshot_object_id,
            "archive_path": row.archive_path,
        }, False)

    archive_status, detail, _verified_identity = _verify_catalogue_row_archive(
        archive_root, row, validate_schema
    )
    if archive_status == "ARCHIVE_VERIFIED":
        return ({
            "snapshot_id": identity.snapshot_id,
            "sha256": identity.sha256,
            "status": "CATALOGUED_AND_VERIFIED",
            "catalogue_object_id": row.snapshot_object_id,
            "archive_path": row.archive_path,
        }, False)
    if archive_status == "ARCHIVE_MISSING":
        return ({
            "snapshot_id": identity.snapshot_id,
            "sha256": identity.sha256,
            "status": "ARCHIVE_MISSING_REPAIRABLE",
            "reason": detail,
            "catalogue_object_id": row.snapshot_object_id,
            "archive_path": row.archive_path,
        }, True)
    return ({
        "snapshot_id": identity.snapshot_id,
        "sha256": identity.sha256,
        "status": "ARCHIVE_CORRUPT_BLOCKED",
        "reason": detail or archive_status,
        "catalogue_object_id": row.snapshot_object_id,
        "archive_path": row.archive_path,
    }, False)


def _audit(
    archive_root: Path,
    published_dir: Path,
    validate_schema: Any,
) -> tuple[dict[str, Any], list[SnapshotIdentity]]:
    db_path = _existing_catalogue_path(archive_root)
    rows = _read_catalogue_snapshot(db_path)
    rows_by_id: dict[str, list[SnapshotRow]] = defaultdict(list)
    for row in rows:
        rows_by_id[row.snapshot_id].append(row)

    published_identities, published_findings = _scan_published_json(
        published_dir, validate_schema
    )
    orphan_identities, orphan_findings = _scan_snapshot_gzip_orphans(
        archive_root, rows, validate_schema
    )

    all_identities = published_identities + orphan_identities
    identities_by_id: dict[str, list[SnapshotIdentity]] = defaultdict(list)
    for identity in all_identities:
        identities_by_id[identity.snapshot_id].append(identity)

    evaluated: dict[str, dict[str, Any]] = {}
    apply_candidates: list[SnapshotIdentity] = []
    conflicting_ids: set[str] = set()
    for snapshot_id, group in identities_by_id.items():
        hashes = {item.sha256 for item in group}
        if len(hashes) > 1:
            conflicting_ids.add(snapshot_id)
            evaluated[snapshot_id] = {
                "snapshot_id": snapshot_id,
                "status": "SNAPSHOT_IDENTITY_CONFLICT",
                "reason": "MULTIPLE_VALID_PAYLOAD_HASHES_FOR_ONE_SNAPSHOT_ID",
                "sha256_values": sorted(hashes),
            }
            continue
        # Prefer the published JSON bytes as the identity anchor when both exist.
        identity = next(
            (item for item in group if item.source_kind == "published_json"),
            group[0],
        )
        result, should_apply = _evaluate_identity(identity, rows_by_id, archive_root, validate_schema)
        evaluated[snapshot_id] = result
        if should_apply:
            apply_candidates.append(identity)

    published_rows: list[dict[str, Any]] = []
    for identity in published_identities:
        if identity.snapshot_id in conflicting_ids:
            result = evaluated[identity.snapshot_id]
        else:
            result = evaluated[identity.snapshot_id]
        published_rows.append({
            "path": identity.source_path,
            "snapshot_id": identity.snapshot_id,
            "sha256": identity.sha256,
            "original_size": identity.original_size,
            "status": result["status"],
            "reason": result.get("reason"),
            "archive_path": result.get("archive_path"),
        })
    for finding in published_findings:
        if finding.get("status") != "VALIDATED_PUBLISHED_JSON":
            published_rows.append(finding)

    orphan_rows: list[dict[str, Any]] = []
    for identity in orphan_identities:
        if identity.snapshot_id in conflicting_ids:
            status = "SNAPSHOT_IDENTITY_CONFLICT"
            reason = evaluated[identity.snapshot_id].get("reason")
        else:
            result = evaluated[identity.snapshot_id]
            if result["status"] == "CATALOGUED_AND_VERIFIED":
                status = "ORPHAN_GZIP_DUPLICATE_OF_CATALOGUED_SNAPSHOT"
                reason = None
            elif result["status"] in {
                "CATALOGUE_ROW_MISSING",
                "CATALOGUE_ROW_MISSING_ARCHIVE_PRESENT",
            }:
                status = "RECOVERABLE_GZIP_ORPHAN"
                reason = None
            else:
                status = result["status"]
                reason = result.get("reason")
        orphan_rows.append({
            "path": identity.source_path,
            "snapshot_id": identity.snapshot_id,
            "sha256": identity.sha256,
            "original_size": identity.original_size,
            "status": status,
            "reason": reason,
        })
    for finding in orphan_findings:
        if finding.get("status") != "VALIDATED_GZIP_ORPHAN":
            orphan_rows.append(finding)

    # Catalogue objects with no matching published file/orphan are still checked.
    # These rows do not have a separate published JSON anchor, so validate the
    # archived packet's strict JSON/schema/embedded identity before calling them healthy.
    catalogued_rows: list[dict[str, Any]] = []
    catalogue_only_capture_times: list[str] = []
    candidate_ids = set(identities_by_id)
    for row in rows:
        if row.snapshot_id in candidate_ids:
            continue
        if len(rows_by_id.get(row.snapshot_id, [])) > 1:
            catalogued_rows.append({
                "snapshot_id": row.snapshot_id,
                "catalogue_object_id": row.snapshot_object_id,
                "status": "CATALOGUE_IDENTITY_CONFLICT",
                "reason": "MULTIPLE_CATALOGUE_ROWS_FOR_SNAPSHOT_ID",
                "catalogue_rows": len(rows_by_id[row.snapshot_id]),
            })
            continue
        if row.account_mode != EXPECTED_ACCOUNT_MODE or row.server != EXPECTED_SERVER:
            catalogued_rows.append({
                "snapshot_id": row.snapshot_id,
                "catalogue_object_id": row.snapshot_object_id,
                "status": "OUT_OF_SCOPE_CATALOGUE_OBJECT",
            })
            continue

        metadata_invalid = (
            not isinstance(row.snapshot_id, str)
            or not row.snapshot_id
            or row.run_id is not None
            or row.account_mode != EXPECTED_ACCOUNT_MODE
            or row.server != EXPECTED_SERVER
            or not isinstance(row.sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", row.sha256) is None
            or not isinstance(row.original_size, int)
            or isinstance(row.original_size, bool)
            or row.original_size <= 0
            or row.original_size > MAX_SNAPSHOT_BYTES
            or row.archive_path != _snapshot_archive_relative(row.sha256)
            or row.snapshot_object_id != _expected_object_id(row.snapshot_id, row.sha256)
            or row.schema_version != publisher.SCHEMA_VERSION
        )
        if metadata_invalid:
            archive_status, detail = "ARCHIVE_CATALOGUE_IDENTITY_MISMATCH", "CATALOGUE_ROW_METADATA_INVALID"
        else:
            archive_status, detail, verified_identity = _verify_catalogue_row_archive(
                archive_root, row, validate_schema
            )
            if archive_status == "ARCHIVE_VERIFIED" and verified_identity is not None:
                catalogue_only_capture_times.append(
                    verified_identity.broker_server_capture_time
                )

        status = {
            "ARCHIVE_VERIFIED": "CATALOGUED_ARCHIVE_ONLY_VERIFIED",
            "ARCHIVE_MISSING": "CATALOGUE_ARCHIVE_MISSING_UNREPAIRABLE",
        }.get(archive_status, "CATALOGUE_ARCHIVE_CORRUPT")
        catalogued_rows.append({
            "snapshot_id": row.snapshot_id,
            "catalogue_object_id": row.snapshot_object_id,
            "sha256": row.sha256,
            "original_size": row.original_size,
            "archive_path": row.archive_path,
            "status": status,
            "reason_code": archive_status,
            "reason": (
                f"{archive_status}: {detail}"
                if detail is not None
                else None
            ),
        })

    attention_statuses = {
        "INVALID_PUBLISHED_JSON",
        "UNIDENTIFIABLE_GZIP_ORPHAN",
        "SNAPSHOT_IDENTITY_CONFLICT",
        "CATALOGUE_IDENTITY_CONFLICT",
        "CATALOGUE_ROW_MISSING_CORRUPT_ARCHIVE_BLOCKED",
        "ARCHIVE_CORRUPT_BLOCKED",
        "CATALOGUE_ARCHIVE_MISSING_UNREPAIRABLE",
        "CATALOGUE_ARCHIVE_CORRUPT",
        "CATALOGUE_ROW_MISSING_ARCHIVE_BLOCKED",
        "CATALOGUE_ROW_MISSING_CORRUPT_ARCHIVE_BLOCKED",
        "CATALOGUE_ROW_METADATA_INVALID",
        "SNAPSHOT_ARCHIVE_DIRECTORY_UNAVAILABLE",
        "ARCHIVE_PATH_UNSAFE",
    }
    statuses = (
        [item.get("status") for item in published_rows]
        + [item.get("status") for item in orphan_rows]
        + [item.get("status") for item in catalogued_rows]
        + [item.get("status") for item in evaluated.values()]
    )
    needs_attention = any(
        status in attention_statuses
        or status in {"CATALOGUE_ROW_MISSING", "CATALOGUE_ROW_MISSING_ARCHIVE_PRESENT",
                      "ARCHIVE_MISSING_REPAIRABLE", "RECOVERABLE_GZIP_ORPHAN"}
        for status in statuses
    )
    has_snapshot_evidence = bool(
        published_rows or orphan_rows or catalogued_rows or evaluated
    )
    report = {
        "status": (
            "ATTENTION_REQUIRED" if needs_attention
            else "CLEAR" if has_snapshot_evidence
            else "NO_SNAPSHOT_EVIDENCE"
        ),
        "mode": "AUDIT",
        "catalogue_database": str(db_path),
        "expected_scope": {
            "account_mode": EXPECTED_ACCOUNT_MODE,
            "server": EXPECTED_SERVER,
            "symbol": EXPECTED_SYMBOL,
        },
        "published_files": published_rows,
        "snapshot_gzip_orphans": orphan_rows,
        "catalogued_objects_without_directory_identity": catalogued_rows,
        "snapshot_id_evaluations": [evaluated[key] for key in sorted(evaluated)],
        "summary": {
            "published_json_files": len(published_rows),
            "validated_published_json": len(published_identities),
            "catalogued_and_verified": (
                sum(
                    item["status"] == "CATALOGUED_AND_VERIFIED"
                    for item in evaluated.values()
                )
                + sum(
                    item["status"] == "CATALOGUED_ARCHIVE_ONLY_VERIFIED"
                    for item in catalogued_rows
                )
            ),
            "catalogue_rows_missing": sum(
                item["status"] in {
                    "CATALOGUE_ROW_MISSING",
                    "CATALOGUE_ROW_MISSING_ARCHIVE_PRESENT",
                    "CATALOGUE_ROW_MISSING_ARCHIVE_BLOCKED",
                    "CATALOGUE_ROW_MISSING_CORRUPT_ARCHIVE_BLOCKED",
                }
                for item in evaluated.values()
            ),
            "archives_missing_repairable": sum(
                item["status"] == "ARCHIVE_MISSING_REPAIRABLE" for item in evaluated.values()
            ),
            "recoverable_gzip_orphans": sum(
                item["status"] == "RECOVERABLE_GZIP_ORPHAN" for item in orphan_rows
            ),
            "unidentifiable_gzip_orphans": sum(
                item["status"] == "UNIDENTIFIABLE_GZIP_ORPHAN" for item in orphan_rows
            ),
            "catalogue_rows": len(rows),
            "catalogued_objects_without_directory_identity": len(catalogued_rows),
            "validated_snapshot_capture_time_range": {
                "clock": "broker_server",
                "earliest_observed": min(
                    [item.broker_server_capture_time for item in all_identities]
                    + catalogue_only_capture_times,
                    default=None,
                ),
                "latest_observed": max(
                    [item.broker_server_capture_time for item in all_identities]
                    + catalogue_only_capture_times,
                    default=None,
                ),
                "validated_snapshot_count": len(identities_by_id) + len(catalogue_only_capture_times),
                "note": "Observed broker-server timestamp strings; no UTC conversion or coverage-gap claim is implied.",
            },
        },
    }
    return report, apply_candidates


def _load_identity_payload(
    archive_root: Path,
    published_dir: Path,
    identity: SnapshotIdentity,
    validate_schema: Any,
) -> bytes:
    if identity.source_kind == "published_json":
        payload = _read_stable_published_file(published_dir / identity.source_path)
    elif identity.source_kind == "snapshot_gzip_orphan":
        archive_path = _archive_path(archive_root, identity.source_path)
        payload, error = _stream_gzip_payload(
            archive_path,
            expected_sha256=identity.sha256,
            expected_size=identity.original_size,
        )
        if error is not None or payload is None:
            raise ReconciliationError(
                f"gzip orphan changed or failed verification after audit: {error or 'NO_PAYLOAD'}"
            )
    else:
        raise ReconciliationError(
            f"unsupported snapshot apply source kind: {identity.source_kind}"
        )

    if (
        len(payload) != identity.original_size
        or publisher.sha256_bytes(payload) != identity.sha256
    ):
        raise ReconciliationError("snapshot bytes changed after audit; refusing stale apply")

    confirmed = _validate_identity(
        payload,
        source_kind=identity.source_kind,
        source_path=identity.source_path,
        validate_schema=validate_schema,
    )
    if (
        confirmed.snapshot_id != identity.snapshot_id
        or confirmed.account_mode != identity.account_mode
        or confirmed.server != identity.server
        or confirmed.schema_version != identity.schema_version
        or confirmed.sha256 != identity.sha256
        or confirmed.original_size != identity.original_size
        or confirmed.broker_server_capture_time != identity.broker_server_capture_time
    ):
        raise ReconciliationError("snapshot identity changed after audit; refusing stale apply")
    return payload


def _apply_identities(
    archive_root: Path,
    published_dir: Path,
    db_path: Path,
    identities: list[SnapshotIdentity],
    validate_schema: Any,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    connection = _open_catalogue_for_apply(db_path)
    try:
        for identity in identities:
            try:
                # Keep no directory-wide payload cache: materialize and verify one
                # bounded payload at a time immediately before its transaction.
                payload = _load_identity_payload(
                    archive_root, published_dir, identity, validate_schema
                )
                connection.execute("BEGIN IMMEDIATE")
                object_id = catalogue.archive_published_snapshot(
                    connection,
                    archive_root,
                    snapshot_id=identity.snapshot_id,
                    payload=payload,
                    account_mode=identity.account_mode,
                    server=identity.server,
                    schema_version=identity.schema_version,
                    run_id=None,
                )
                connection.execute("COMMIT")
                results.append({
                    "snapshot_id": identity.snapshot_id,
                    "sha256": identity.sha256,
                    "status": "APPLIED_OR_ALREADY_REGISTERED",
                    "snapshot_object_id": object_id,
                    "source_kind": identity.source_kind,
                    "source_path": identity.source_path,
                })
            except Exception as exc:
                if connection.in_transaction:
                    connection.execute("ROLLBACK")
                results.append({
                    "snapshot_id": identity.snapshot_id,
                    "sha256": identity.sha256,
                    "status": "APPLY_BLOCKED",
                    "reason": f"{type(exc).__name__}: {exc}",
                    "source_kind": identity.source_kind,
                    "source_path": identity.source_path,
                })
    finally:
        connection.close()
    return results


def reconcile_snapshot_catalogue(
    archive_root: Path,
    published_dir: Path,
    *,
    schema_path: Path = publisher.DEFAULT_SCHEMA_PATH,
    apply: bool = False,
) -> dict[str, Any]:
    archive_root = _resolve_existing_directory(archive_root, "archive_root")
    published_dir = _resolve_existing_directory(published_dir, "published_dir")
    db_path = _existing_catalogue_path(archive_root)
    validate_schema = publisher.load_schema_validator(schema_path)

    try:
        # Use the same lock file as publish_once. It serializes the file scan
        # without holding a SQLite read lock through gzip decompression.
        with publisher._publisher_lock(published_dir):
            report, candidates = _audit(archive_root, published_dir, validate_schema)
            if not apply:
                return report

            report["mode"] = "APPLY"
            apply_results = _apply_identities(
                archive_root,
                published_dir,
                db_path,
                candidates,
                validate_schema,
            )
            final_report, _ = _audit(archive_root, published_dir, validate_schema)
            final_report["mode"] = "APPLY"
            final_report["apply_results"] = apply_results
            final_report["status"] = (
                "CLEAR"
                if final_report["status"] == "CLEAR"
                and all(item["status"] == "APPLIED_OR_ALREADY_REGISTERED" for item in apply_results)
                else "ATTENTION_REQUIRED"
            )
            final_report["summary"]["apply_attempts"] = len(apply_results)
            final_report["summary"]["apply_succeeded"] = sum(
                item["status"] == "APPLIED_OR_ALREADY_REGISTERED" for item in apply_results
            )
            final_report["summary"]["apply_blocked"] = sum(
                item["status"] == "APPLY_BLOCKED" for item in apply_results
            )
            return final_report
    except publisher.HandoffError as exc:
        raise ReconciliationError(str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit or explicitly reconcile XAUUSD snapshot archive catalogue coverage."
    )
    parser.add_argument("--archive-root", type=Path, required=True)
    parser.add_argument("--published-dir", type=Path, required=True)
    parser.add_argument("--schema", type=Path, default=publisher.DEFAULT_SCHEMA_PATH)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Explicitly register only fully validated snapshot identities; default is read-only audit.",
    )
    args = parser.parse_args(argv)

    try:
        report = reconcile_snapshot_catalogue(
            args.archive_root,
            args.published_dir,
            schema_path=args.schema,
            apply=args.apply,
        )
        print(json.dumps(report, sort_keys=True, separators=(",", ":")))
        return 0
    except ReconciliationError as exc:
        print(json.dumps({"status": "FAILED", "error": str(exc)}, sort_keys=True))
        return 2
    except (OSError, sqlite3.Error, publisher.HandoffError) as exc:
        print(json.dumps({"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
