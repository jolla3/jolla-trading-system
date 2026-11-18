#!/usr/bin/env python3
"""Hardened SQLite archive catalogue for XAUUSD research evidence.

Additive tables preserve legacy runs/chunks/quality_events while providing:
- append-only source-file transition history (including A→B→A)
- stable quality-event occurrence identity (run_id, path, record_number)
- content-addressed snapshot JSON archival
- crash-safe publication and recovery
- versioned quality assessments

Legacy tables are never dropped. Migrations are idempotent and safe to re-run.

Bootstrap from historical chunks creates only explicitly labelled
MIGRATION_BOOTSTRAP observations. When multiple hashes exist for one path,
ordering cannot be reconstructed from chunks alone; each distinct hash is
registered as a source_object, but only one head is set and no fabricated
transition sequence is invented.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

SCHEMA_MIGRATION_ID = "0002_archive_catalogue_hardening"
RULESET_VERSION = "quality-ruleset-v1"

HARDENING_DDL = """
CREATE TABLE IF NOT EXISTS catalogue_schema_migrations (
    migration_id TEXT PRIMARY KEY,
    applied_utc TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS source_objects (
    source_object_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    original_size INTEGER NOT NULL,
    archive_path TEXT NOT NULL,
    content_type TEXT NOT NULL DEFAULT 'csv',
    header_fingerprint TEXT,
    record_count INTEGER,
    first_observed_utc TEXT NOT NULL,
    UNIQUE(run_id, relative_path, sha256)
);

CREATE TABLE IF NOT EXISTS source_file_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    observed_sha256 TEXT NOT NULL,
    observed_size INTEGER NOT NULL,
    relationship TEXT NOT NULL,
    previous_sha256 TEXT,
    source_object_id TEXT,
    observed_utc TEXT NOT NULL,
    source_mtime_ns INTEGER,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS source_path_heads (
    run_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    head_sha256 TEXT NOT NULL,
    head_source_object_id TEXT,
    head_size INTEGER NOT NULL,
    updated_utc TEXT NOT NULL,
    observation_count INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (run_id, relative_path)
);

CREATE TABLE IF NOT EXISTS quality_event_occurrences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_relative_path TEXT NOT NULL,
    source_record_number INTEGER NOT NULL,
    source_object_id TEXT,
    source_sha256 TEXT,
    row_fingerprint TEXT,
    capture_server_time_calculated TEXT,
    last_quote_server_time TEXT,
    code TEXT,
    symbol TEXT,
    detail TEXT,
    batch_sequence INTEGER,
    interval_start_msc INTEGER,
    interval_end_msc INTEGER,
    recovered_utc TEXT,
    UNIQUE(run_id, source_relative_path, source_record_number)
);

CREATE TABLE IF NOT EXISTS quality_event_recovery_gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_relative_path TEXT,
    reason TEXT NOT NULL,
    detail TEXT,
    observed_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quality_event_occurrence_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_relative_path TEXT NOT NULL,
    source_record_number INTEGER NOT NULL,
    existing_fingerprint TEXT,
    new_fingerprint TEXT,
    existing_source_object_id TEXT,
    new_source_object_id TEXT,
    detail TEXT,
    observed_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quality_assessments (
    assessment_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    scope TEXT NOT NULL,
    source_set_fingerprint TEXT NOT NULL,
    ruleset_version TEXT NOT NULL,
    findings_json TEXT NOT NULL,
    created_utc TEXT NOT NULL,
    supersedes TEXT
);

CREATE TABLE IF NOT EXISTS snapshot_objects (
    snapshot_object_id TEXT PRIMARY KEY,
    snapshot_id TEXT NOT NULL,
    run_id TEXT,
    account_mode TEXT,
    server TEXT,
    sha256 TEXT NOT NULL,
    original_size INTEGER NOT NULL,
    archive_path TEXT NOT NULL,
    schema_version TEXT,
    published_utc TEXT NOT NULL,
    UNIQUE(snapshot_id, sha256)
);

CREATE TABLE IF NOT EXISTS archive_integrity_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_code TEXT NOT NULL,
    object_kind TEXT NOT NULL,
    object_id TEXT,
    archive_path TEXT,
    detail TEXT NOT NULL,
    observed_utc TEXT NOT NULL
);
"""

RELATIONSHIP_FIRST_SEEN = "FIRST_SEEN"
RELATIONSHIP_UNCHANGED = "UNCHANGED"
RELATIONSHIP_APPEND_ONLY = "APPEND_ONLY"
RELATIONSHIP_PREFIX_CHANGED = "PREFIX_CHANGED"
RELATIONSHIP_PREFIX_UNKNOWN = "PREFIX_UNKNOWN"
RELATIONSHIP_SHRUNK = "SHRUNK"
RELATIONSHIP_REVERSION = "REVERSION"
RELATIONSHIP_MIGRATION_BOOTSTRAP = "MIGRATION_BOOTSTRAP"


class CatalogueCrash(Exception):
    def __init__(self, point: str) -> None:
        super().__init__(point)
        self.point = point


class ArchivePathError(ValueError):
    pass


class ArchiveObjectConflict(RuntimeError):
    pass


@dataclass(frozen=True)
class ObservationPlan:
    relationship: str
    is_new_head: bool
    previous_sha256: str | None
    source_object_id: str | None
    notes: str = ""


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_csv_row_json(row: dict[Any, Any]) -> str:
    """Serialize a DictReader row deterministically, retaining surplus fields.

    Well-formed rows keep the exact historical JSON representation. csv.DictReader
    stores values beyond the header under a None key; move those values under a
    collision-safe string key so mixed None/string keys never reach json sorting.
    """
    normalized: dict[str, Any] = {}
    for key, value in row.items():
        if key is None:
            continue
        normalized[key if isinstance(key, str) else str(key)] = value

    if None in row:
        extra_key = "__csv_extra_fields__"
        while extra_key in normalized:
            extra_key = "_" + extra_key
        normalized[extra_key] = row[None]

    return json.dumps(normalized, sort_keys=True, ensure_ascii=False)


def optional_csv_int(value: Any) -> int | None:
    """Parse a strict decimal SQLite INTEGER without coercing identifiers or overflow.

    Python's int() accepts underscore-separated digit groups, so values such as
    collector run IDs can otherwise become enormous integers and raise
    OverflowError when bound to SQLite. Preserve the original source text in the
    immutable CSV/fingerprint and represent invalid optional values as SQL NULL.
    """
    if value is None or value == "":
        return None

    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str):
        text = value.strip()
        if not re.fullmatch(r"[+-]?[0-9]+", text, flags=re.ASCII):
            return None
        try:
            parsed = int(text, 10)
        except ValueError:
            return None
    else:
        return None

    if parsed < -(2**63) or parsed > (2**63 - 1):
        return None
    return parsed


def optional_csv_row_int(row: dict[Any, Any], field: str) -> int | None:
    """Project an optional integer only when the entire CSV record is aligned.

    DictReader uses a None key for surplus columns and None values for missing
    cells. Either condition makes every positional projection from that event
    record unsafe, even when individual cells happen to look numeric.
    """
    if None in row or any(value is None for value in row.values()):
        return None
    return optional_csv_int(row.get(field))


def source_object_id(run_id: str, relative_path: str, sha256: str) -> str:
    return hashlib.sha256(f"{run_id}\0{relative_path}\0{sha256}".encode("utf-8")).hexdigest()


def safe_join(root: Path, *parts: str | Path) -> Path:
    """Join path under archive root. Rejects ALL symlinks and .. / absolute escapes.

    Policy: any symlink in any path component is rejected, whether the target
    is inside or outside the archive root. Lexical validation runs before resolve.
    """
    root = root.resolve()
    # Lexical checks first (before resolve, which follows symlinks)
    for part in parts:
        part_s = str(part)
        if part_s.startswith("/") or part_s.startswith("\\"):
            raise ArchivePathError(f"absolute path component rejected: {part_s}")
        for segment in Path(part_s).parts:
            if segment == ".." or segment == ".":
                if segment == "..":
                    raise ArchivePathError(f"path traversal rejected: {parts}")
            if segment.startswith("/") or ":" in segment and len(segment) > 1 and segment[1] == ":":
                raise ArchivePathError(f"absolute segment rejected: {segment}")

    current = root
    for part in Path(*parts).parts if parts else ():
        if part in ("..",):
            raise ArchivePathError(f"path traversal rejected at component: {part}")
        current = current / part
        if current.is_symlink():
            raise ArchivePathError(
                f"symlink rejected in archive path (targets inside root also forbidden): {current}"
            )
    # Final resolve must still be under root
    resolved = current.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ArchivePathError(f"path escapes archive root: {resolved}") from exc
    # Post-resolve: ensure no symlink was followed to a different tree
    # (already checked component-wise; resolve of non-symlink leaf is fine)
    return resolved


def fsync_directory(path: Path) -> None:
    """Fsync directory. Raises OSError on failure — callers must not claim durable publish."""
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)



def header_fingerprint(headers: Sequence[str]) -> str:
    return hashlib.sha256("|".join(headers).encode("utf-8")).hexdigest()


def connect_catalogue(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.execute("PRAGMA synchronous=FULL")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS runs (
            run_id TEXT PRIMARY KEY,
            source_path TEXT NOT NULL,
            account_mode TEXT,
            server TEXT,
            broker_company TEXT,
            account_currency TEXT,
            collector_version TEXT,
            run_status TEXT,
            first_seen_utc TEXT NOT NULL,
            last_ingested_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL REFERENCES runs(run_id),
            relative_path TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            original_size INTEGER NOT NULL,
            archive_path TEXT NOT NULL,
            row_count INTEGER,
            validation_status TEXT NOT NULL,
            ingested_utc TEXT NOT NULL,
            UNIQUE(run_id, relative_path, sha256)
        );
        CREATE TABLE IF NOT EXISTS symbol_specs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL REFERENCES runs(run_id),
            source_sha256 TEXT NOT NULL,
            observed_server_time_calculated TEXT,
            reason TEXT,
            symbol TEXT,
            spec_fingerprint TEXT,
            row_json TEXT NOT NULL,
            UNIQUE(run_id, symbol, observed_server_time_calculated, reason, spec_fingerprint)
        );
        CREATE TABLE IF NOT EXISTS quality_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL REFERENCES runs(run_id),
            source_sha256 TEXT NOT NULL,
            row_fingerprint TEXT NOT NULL,
            row_number INTEGER NOT NULL,
            capture_server_time_calculated TEXT,
            last_quote_server_time TEXT,
            code TEXT,
            symbol TEXT,
            detail TEXT,
            batch_sequence INTEGER,
            interval_start_msc INTEGER,
            interval_end_msc INTEGER,
            UNIQUE(run_id, row_fingerprint)
        );
        CREATE TABLE IF NOT EXISTS run_quality_issues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL REFERENCES runs(run_id),
            symbol TEXT NOT NULL,
            relative_path TEXT NOT NULL,
            issue_code TEXT NOT NULL,
            detail TEXT NOT NULL,
            tick_sequence INTEGER,
            observed_utc TEXT NOT NULL,
            UNIQUE(run_id, symbol, relative_path, issue_code, detail)
        );
        CREATE TABLE IF NOT EXISTS ingest_issues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            relative_path TEXT NOT NULL,
            issue TEXT NOT NULL,
            observed_utc TEXT NOT NULL,
            UNIQUE(run_id, relative_path, issue)
        );
        """
    )
    quality_columns = {row[1] for row in connection.execute("PRAGMA table_info(quality_events)")}
    for name, declaration in (
        ("batch_sequence", "INTEGER"),
        ("interval_start_msc", "INTEGER"),
        ("interval_end_msc", "INTEGER"),
    ):
        if name not in quality_columns:
            connection.execute(f"ALTER TABLE quality_events ADD COLUMN {name} {declaration}")
    apply_hardening_migration(connection)
    return connection


def apply_hardening_migration(db: sqlite3.Connection) -> None:
    db.executescript(HARDENING_DDL)
    row = db.execute(
        "SELECT 1 FROM catalogue_schema_migrations WHERE migration_id=?",
        (SCHEMA_MIGRATION_ID,),
    ).fetchone()
    if row:
        return
    backfill_unknown_heads(db)
    db.execute(
        "INSERT INTO catalogue_schema_migrations (migration_id, applied_utc, notes) VALUES (?, ?, ?)",
        (
            SCHEMA_MIGRATION_ID,
            utc_now(),
            "Additive tables for source transition history, occurrence identity, "
            "snapshot objects, integrity findings and versioned assessments. "
            "Legacy tables preserved. Bootstrap observations are MIGRATION_BOOTSTRAP "
            "only; multi-hash path ordering from legacy chunks is not reconstructed. "
            "Rollback unsupported; original evidence retained.",
        ),
    )
    db.commit()


def backfill_unknown_heads(db: sqlite3.Connection) -> None:
    """Register historical chunks as source_objects and create explicit bootstrap state.

    Ordering of multiple hashes for the same path cannot be reconstructed from the
    chunks table alone (no observation timestamps for transitions). Therefore:
    - Every distinct (run_id, path, sha256) becomes a source_object.
    - Exactly one MIGRATION_BOOTSTRAP observation is written per path.
    - The head is set to the chunk with the highest id (most recently inserted
      into legacy chunks), with an explicit note that transition history is unknown.
    - No fabricated A→B→A or PREFIX_CHANGED sequences are invented.
    """
    now = utc_now()
    rows = db.execute(
        """
        SELECT id, run_id, relative_path, sha256, original_size, archive_path, row_count
        FROM chunks
        ORDER BY id
        """
    ).fetchall()

    # Collect all objects and the last-seen chunk id per path for head selection
    path_last: dict[tuple[str, str], tuple[str, int, str, int | None]] = {}
    for chunk_id, run_id, relative_path, sha256, original_size, archive_path, row_count in rows:
        soid = source_object_id(run_id, relative_path, sha256)
        db.execute(
            """
            INSERT OR IGNORE INTO source_objects
            (source_object_id, run_id, relative_path, sha256, original_size, archive_path,
             content_type, record_count, first_observed_utc)
            VALUES (?, ?, ?, ?, ?, ?, 'csv', ?, ?)
            """,
            (soid, run_id, relative_path, sha256, original_size, archive_path, row_count, now),
        )
        path_last[(run_id, relative_path)] = (sha256, original_size, soid, chunk_id)

    for (run_id, relative_path), (sha256, original_size, soid, chunk_id) in path_last.items():
        # Count how many distinct hashes existed for this path
        hash_count = db.execute(
            "SELECT COUNT(DISTINCT sha256) FROM chunks WHERE run_id=? AND relative_path=?",
            (run_id, relative_path),
        ).fetchone()[0]
        notes = (
            f"bootstrapped from legacy chunks (chunk_id={chunk_id}); "
            f"distinct_hashes_for_path={hash_count}; "
            "transition ordering unknown — not reconstructed"
        )
        db.execute(
            """
            INSERT INTO source_file_observations
            (run_id, relative_path, observed_sha256, observed_size, relationship,
             previous_sha256, source_object_id, observed_utc, notes)
            VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                run_id,
                relative_path,
                sha256,
                original_size,
                RELATIONSHIP_MIGRATION_BOOTSTRAP,
                soid,
                now,
                notes,
            ),
        )
        existing_head = db.execute(
            "SELECT observation_count FROM source_path_heads WHERE run_id=? AND relative_path=?",
            (run_id, relative_path),
        ).fetchone()
        if existing_head is None:
            db.execute(
                """
                INSERT INTO source_path_heads
                (run_id, relative_path, head_sha256, head_source_object_id, head_size,
                 updated_utc, observation_count)
                VALUES (?, ?, ?, ?, ?, ?, 1)
                """,
                (run_id, relative_path, sha256, soid, original_size, now),
            )
        # else: preserve existing head and observation_count (non-destructive)


def load_head(db: sqlite3.Connection, run_id: str, relative_path: str) -> dict[str, Any] | None:
    row = db.execute(
        """
        SELECT head_sha256, head_source_object_id, head_size, updated_utc, observation_count
        FROM source_path_heads
        WHERE run_id=? AND relative_path=?
        """,
        (run_id, relative_path),
    ).fetchone()
    if not row:
        return None
    return {
        "head_sha256": row[0],
        "head_source_object_id": row[1],
        "head_size": row[2],
        "updated_utc": row[3],
        "observation_count": row[4],
    }


def _sha_seen_before(db: sqlite3.Connection, run_id: str, relative_path: str, sha256: str) -> bool:
    row = db.execute(
        """
        SELECT 1 FROM source_file_observations
        WHERE run_id=? AND relative_path=? AND observed_sha256=?
        LIMIT 1
        """,
        (run_id, relative_path, sha256),
    ).fetchone()
    if row:
        return True
    row = db.execute(
        "SELECT 1 FROM source_objects WHERE run_id=? AND relative_path=? AND sha256=? LIMIT 1",
        (run_id, relative_path, sha256),
    ).fetchone()
    return row is not None


def classify_relationship(
    previous_sha256: str | None,
    previous_size: int | None,
    observed_sha256: str,
    observed_size: int,
    *,
    prefix_matches: bool | None = None,
    sha_seen_historically: bool = False,
    previous_unavailable: bool = False,
) -> str:
    if previous_sha256 is None:
        return RELATIONSHIP_FIRST_SEEN
    if previous_sha256 == observed_sha256:
        return RELATIONSHIP_UNCHANGED
    if sha_seen_historically:
        return RELATIONSHIP_REVERSION
    if observed_size < (previous_size or 0):
        return RELATIONSHIP_SHRUNK
    if previous_unavailable or prefix_matches is None:
        return RELATIONSHIP_PREFIX_UNKNOWN
    if prefix_matches is True:
        return RELATIONSHIP_APPEND_ONLY
    return RELATIONSHIP_PREFIX_CHANGED



def streaming_prefix_match(
    previous_path: Path,
    observed_path: Path,
    previous_size: int,
) -> bool | None:
    """Stream-compare observed file prefix against previous gzip decompressed content.
    Returns True/False, or None on IO failure.
    """
    try:
        with gzip.open(previous_path, "rb") as prev, observed_path.open("rb") as obs:
            remaining = previous_size
            while remaining > 0:
                chunk_size = min(1024 * 1024, remaining)
                pchunk = prev.read(chunk_size)
                ochunk = obs.read(chunk_size)
                if not pchunk or pchunk != ochunk:
                    return False
                remaining -= len(pchunk)
            return True
    except OSError:
        return None


def load_source_object(db: sqlite3.Connection, soid: str) -> dict | None:
    row = db.execute(
        """
        SELECT source_object_id, run_id, relative_path, sha256, original_size, archive_path
        FROM source_objects WHERE source_object_id=?
        """,
        (soid,),
    ).fetchone()
    if not row:
        return None
    return {
        "source_object_id": row[0], "run_id": row[1], "relative_path": row[2],
        "sha256": row[3], "original_size": row[4], "archive_path": row[5],
    }


def plan_source_observation(
    db: sqlite3.Connection,
    *,
    run_id: str,
    relative_path: str,
    observed_sha256: str,
    observed_size: int,
    archive_root: Path | None = None,
    observed_path: Path | None = None,
    previous_bytes: bytes | None = None,
    observed_bytes: bytes | None = None,
) -> ObservationPlan:
    """Plan head transition. Prefer archive_root+observed_path for verified
    streaming prefix comparison against the previous head archive.
    """
    head = load_head(db, run_id, relative_path)
    if head is None:
        return ObservationPlan(
            relationship=RELATIONSHIP_FIRST_SEEN,
            is_new_head=True,
            previous_sha256=None,
            source_object_id=source_object_id(run_id, relative_path, observed_sha256),
        )
    prev_sha = head["head_sha256"]
    prev_size = head["head_size"]
    if prev_sha == observed_sha256:
        return ObservationPlan(
            relationship=RELATIONSHIP_UNCHANGED,
            is_new_head=False,
            previous_sha256=prev_sha,
            source_object_id=head["head_source_object_id"],
        )

    prefix_matches: bool | None = None
    previous_unavailable = False
    notes = ""

    if previous_bytes is not None and observed_bytes is not None:
        prefix_matches = observed_bytes.startswith(previous_bytes)
    elif archive_root is not None and observed_path is not None and head.get("head_source_object_id"):
        prev_obj = load_source_object(db, head["head_source_object_id"])
        if prev_obj is None:
            previous_unavailable = True
            notes = "previous source_object missing"
        else:
            findings = verify_archived_gzip(
                archive_root, prev_obj["archive_path"], prev_obj["sha256"], prev_obj["original_size"]
            )
            if findings:
                previous_unavailable = True
                notes = f"previous archive findings={','.join(findings)}"
            else:
                try:
                    prev_path = safe_join(archive_root, *Path(prev_obj["archive_path"]).parts)
                    prefix_matches = streaming_prefix_match(
                        prev_path, observed_path, prev_obj["original_size"]
                    )
                    if prefix_matches is None:
                        previous_unavailable = True
                        notes = "prefix comparison IO failure"
                except ArchivePathError as exc:
                    previous_unavailable = True
                    notes = f"previous archive path error: {exc}"
    else:
        previous_unavailable = True
        notes = "no verified previous archive for prefix comparison"

    historical = _sha_seen_before(db, run_id, relative_path, observed_sha256)
    rel = classify_relationship(
        prev_sha, prev_size, observed_sha256, observed_size,
        prefix_matches=prefix_matches,
        sha_seen_historically=historical,
        previous_unavailable=previous_unavailable,
    )
    return ObservationPlan(
        relationship=rel,
        is_new_head=True,
        previous_sha256=prev_sha,
        source_object_id=source_object_id(run_id, relative_path, observed_sha256),
        notes=notes,
    )


def persist_source_object_header_fingerprint(
    db: sqlite3.Connection,
    source_object_id_value: str,
    fingerprint: str,
) -> bool:
    """Populate a NULL header fingerprint or verify an existing value.

    Returns True only when this call changed NULL to the supplied fingerprint.
    The caller is responsible for deriving the value from exact archived bytes
    after archive hash/size/CRC verification.
    """
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint, flags=re.ASCII):
        raise ValueError("header fingerprint must be a lowercase SHA-256 hex digest")

    row = db.execute(
        "SELECT header_fingerprint FROM source_objects WHERE source_object_id=?",
        (source_object_id_value,),
    ).fetchone()
    if row is None:
        raise ArchiveObjectConflict(
            f"source object missing during header fingerprint update: {source_object_id_value}"
        )

    stored = row[0]
    if stored is None:
        cursor = db.execute(
            """
            UPDATE source_objects
            SET header_fingerprint=?
            WHERE source_object_id=? AND header_fingerprint IS NULL
            """,
            (fingerprint, source_object_id_value),
        )
        if cursor.rowcount == 1:
            return True
        row = db.execute(
            "SELECT header_fingerprint FROM source_objects WHERE source_object_id=?",
            (source_object_id_value,),
        ).fetchone()
        if row is None:
            raise ArchiveObjectConflict(
                f"source object disappeared during header fingerprint update: {source_object_id_value}"
            )
        stored = row[0]

    if stored != fingerprint:
        raise ArchiveObjectConflict(
            f"header fingerprint conflict for source object {source_object_id_value}: "
            f"stored={stored!r} computed={fingerprint!r}"
        )
    return False


def assert_source_object_identity(
    db: sqlite3.Connection,
    *,
    source_object_id_value: str,
    run_id: str,
    relative_path: str,
    sha256: str,
    original_size: int,
    archive_path: str,
    content_type: str,
) -> None:
    """Refuse to attach verified metadata to a conflicting catalogue identity."""
    row = db.execute(
        """
        SELECT run_id, relative_path, sha256, original_size, archive_path, content_type
        FROM source_objects WHERE source_object_id=?
        """,
        (source_object_id_value,),
    ).fetchone()
    expected = (
        run_id, relative_path, sha256, original_size, archive_path, content_type
    )
    if row is None or tuple(row) != expected:
        raise ArchiveObjectConflict(
            f"source object identity conflict for {source_object_id_value}: "
            f"stored={None if row is None else tuple(row)!r} expected={expected!r}"
        )


def commit_source_observation(
    db: sqlite3.Connection,
    plan: ObservationPlan,
    *,
    run_id: str,
    relative_path: str,
    observed_sha256: str,
    observed_size: int,
    archive_path: str,
    content_type: str = "csv",
    record_count: int | None = None,
    header_fp: str | None = None,
    source_mtime_ns: int | None = None,
    notes: str = "",
) -> str:
    now = utc_now()
    soid = plan.source_object_id or source_object_id(run_id, relative_path, observed_sha256)
    if plan.relationship == RELATIONSHIP_UNCHANGED:
        # Metadata-only reconciliation is permitted for unchanged bytes. The
        # caller must derive header_fp from the exact hash/size-verified archive.
        if header_fp is not None:
            assert_source_object_identity(
                db, source_object_id_value=soid, run_id=run_id,
                relative_path=relative_path, sha256=observed_sha256,
                original_size=observed_size, archive_path=archive_path,
                content_type=content_type,
            )
            persist_source_object_header_fingerprint(db, soid, header_fp)
        return soid

    db.execute(
        """
        INSERT OR IGNORE INTO source_objects
        (source_object_id, run_id, relative_path, sha256, original_size, archive_path,
         content_type, header_fingerprint, record_count, first_observed_utc)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            soid, run_id, relative_path, observed_sha256, observed_size, archive_path,
            content_type, header_fp, record_count, now,
        ),
    )
    # INSERT OR IGNORE does not fill a NULL metadata field on an existing row.
    # Verify the full object identity before attaching a derived fingerprint.
    if header_fp is not None:
        assert_source_object_identity(
            db, source_object_id_value=soid, run_id=run_id,
            relative_path=relative_path, sha256=observed_sha256,
            original_size=observed_size, archive_path=archive_path,
            content_type=content_type,
        )
        persist_source_object_header_fingerprint(db, soid, header_fp)
    db.execute(
        """
        INSERT INTO source_file_observations
        (run_id, relative_path, observed_sha256, observed_size, relationship,
         previous_sha256, source_object_id, observed_utc, source_mtime_ns, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id, relative_path, observed_sha256, observed_size, plan.relationship,
            plan.previous_sha256, soid, now, source_mtime_ns, notes or plan.notes,
        ),
    )
    db.execute(
        """
        INSERT INTO source_path_heads
        (run_id, relative_path, head_sha256, head_source_object_id, head_size,
         updated_utc, observation_count)
        VALUES (?, ?, ?, ?, ?, ?, 1)
        ON CONFLICT(run_id, relative_path) DO UPDATE SET
            head_sha256=excluded.head_sha256,
            head_source_object_id=excluded.head_source_object_id,
            head_size=excluded.head_size,
            updated_utc=excluded.updated_utc,
            observation_count=source_path_heads.observation_count + 1
        """,
        (run_id, relative_path, observed_sha256, soid, observed_size, now),
    )
    return soid


def publish_immutable_gzip(
    archive_root: Path,
    relative_archive_path: str | Path,
    data: bytes,
    *,
    expected_sha256: str | None = None,
    crash_point: str | None = None,
) -> tuple[str, int, str]:
    """Publish content-addressed gzip with atomic no-replace semantics.

    Uses O_EXCL / link-into-place so concurrent writers cannot overwrite.
    Platform assumption: same-filesystem temp dir under destination parent;
    os.link is atomic and fails with EEXIST if destination exists.
    """
    digest = sha256_bytes(data)
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError(f"data hash {digest} != expected {expected_sha256}")
    original_size = len(data)
    rel = Path(relative_archive_path)
    dest = safe_join(archive_root, *rel.parts)
    dest.parent.mkdir(parents=True, exist_ok=True)

    def _verify_existing() -> tuple[str, int, str]:
        if dest.is_symlink():
            raise ArchivePathError(f"destination is a symlink: {rel}")
        try:
            with gzip.open(dest, "rb") as existing:
                existing_data = existing.read()
        except OSError as exc:
            raise ArchiveObjectConflict(
                f"corrupt existing archive object (not overwritten): {rel}: {exc}"
            ) from exc
        if existing_data != data:
            raise ArchiveObjectConflict(
                f"archive object already exists with different content: {rel}"
            )
        return digest, original_size, str(rel)

    if dest.exists():
        return _verify_existing()

    fd, temp_name = tempfile.mkstemp(prefix=".archive-", suffix=".tmp", dir=dest.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        with temp_path.open("wb") as raw_out:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, mtime=0) as zipped:
                zipped.write(data)
            raw_out.flush()
            os.fsync(raw_out.fileno())
        if crash_point == "before_rename":
            raise CatalogueCrash("before_rename")
        # Atomic no-replace: link fails if dest exists
        try:
            os.link(temp_path, dest)
        except FileExistsError:
            temp_path.unlink(missing_ok=True)
            return _verify_existing()
        finally:
            temp_path.unlink(missing_ok=True)
        fsync_directory(dest.parent)  # raises on failure
        if crash_point == "after_rename":
            raise CatalogueCrash("after_rename")
        return digest, original_size, str(rel)
    except CatalogueCrash:
        raise
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def verify_archived_gzip(
    archive_root: Path,
    archive_path: str | Path,
    expected_sha256: str,
    expected_size: int,
) -> list[str]:
    findings: list[str] = []
    try:
        path = safe_join(archive_root, *Path(archive_path).parts)
    except ArchivePathError:
        return ["PATH_ESCAPE"]
    if not path.is_file():
        return ["MISSING_ARCHIVE"]
    try:
        with gzip.open(path, "rb") as stream:
            data = stream.read()
    except OSError:
        return ["GZIP_CORRUPT"]
    if len(data) != expected_size:
        findings.append("SIZE_MISMATCH")
    if sha256_bytes(data) != expected_sha256:
        findings.append("HASH_MISMATCH")
    return findings


def read_verified_archived_csv(
    archive_root: Path,
    archive_path: str | Path,
    expected_sha256: str,
    expected_size: int,
) -> tuple[bytes, str]:
    """Read an immutable CSV gzip and return (bytes, exact-header fingerprint).

    The gzip stream is consumed through EOF, exercising CRC/trailer validation.
    Only after both decompressed size and SHA-256 match the catalogue identity
    is the first logical CSV record decoded and fingerprinted.
    """
    import csv
    import io
    import zlib

    try:
        path = safe_join(archive_root, *Path(archive_path).parts)
    except ArchivePathError as exc:
        raise ArchiveObjectConflict(f"archive path rejected: {archive_path}: {exc}") from exc
    if not path.is_file():
        raise ArchiveObjectConflict(f"archive object is missing: {archive_path}")

    try:
        with gzip.open(path, "rb") as stream:
            data = stream.read()
    except (OSError, EOFError, zlib.error) as exc:
        raise ArchiveObjectConflict(f"archive gzip is corrupt: {archive_path}: {exc}") from exc

    actual_size = len(data)
    actual_sha256 = sha256_bytes(data)
    if actual_size != expected_size or actual_sha256 != expected_sha256:
        raise ArchiveObjectConflict(
            f"archive identity mismatch for {archive_path}: "
            f"size={actual_size}/{expected_size} sha256={actual_sha256}/{expected_sha256}"
        )

    try:
        text = data.decode("utf-8-sig", errors="strict")
        from csv_records import read_csv_records

        headers, _records = read_csv_records(io.StringIO(text, newline=""))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ArchiveObjectConflict(
            f"archive CSV header is invalid for {archive_path}: {exc}"
        ) from exc

    if not headers or any(not field for field in headers) or len(headers) != len(set(headers)):
        raise ArchiveObjectConflict(
            f"archive CSV header is empty, contains blank fields or duplicate names: {archive_path}"
        )

    return data, header_fingerprint(headers)


def verified_archived_csv_header_fingerprint(
    archive_root: Path,
    archive_path: str | Path,
    expected_sha256: str,
    expected_size: int,
) -> str:
    """Verify one immutable CSV gzip and return its exact header fingerprint."""
    _data, fingerprint = read_verified_archived_csv(
        archive_root, archive_path, expected_sha256, expected_size
    )
    return fingerprint


def insert_event_occurrences_from_bytes(
    db: sqlite3.Connection,
    *,
    run_id: str,
    source_relative_path: str,
    source_object_id: str | None,
    source_sha256: str | None,
    data: bytes,
    minimum_new_record_number: int = 2,
) -> tuple[int, int]:
    """Insert from verified archived bytes. Returns (inserted, conflicts)."""
    import csv
    import io
    from csv_records import read_csv_records

    try:
        text_data = data.decode("utf-8-sig", errors="strict")
        headers, records = read_csv_records(io.StringIO(text_data, newline=""))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ArchiveObjectConflict(
            f"archived event CSV is invalid for {source_relative_path}: {exc}"
        ) from exc

    if not headers:
        return 0, 0
    inserted = 0
    conflicts = 0
    for row in records:
        # Legacy occurrence keys include the header as record 1.
        # Blank logical records advance the key but are not event facts.
        idx = row.csv_record_number
        if row.is_blank or idx < minimum_new_record_number:
            continue
        fingerprint = hashlib.sha256(
            canonical_csv_row_json(row).encode("utf-8")
        ).hexdigest()
        existing = db.execute(
            """
            SELECT row_fingerprint, source_object_id FROM quality_event_occurrences
            WHERE run_id=? AND source_relative_path=? AND source_record_number=?
            """,
            (run_id, source_relative_path, idx),
        ).fetchone()
        if existing:
            if existing[0] != fingerprint:
                already = db.execute(
                    """
                    SELECT 1 FROM quality_event_occurrence_conflicts
                    WHERE run_id=? AND source_relative_path=? AND source_record_number=?
                      AND existing_fingerprint=? AND new_fingerprint=?
                      AND IFNULL(new_source_object_id,'')=IFNULL(?, '')
                    LIMIT 1
                    """,
                    (run_id, source_relative_path, idx, existing[0], fingerprint, source_object_id),
                ).fetchone()
                if not already:
                    db.execute(
                        """
                        INSERT INTO quality_event_occurrence_conflicts
                        (run_id, source_relative_path, source_record_number,
                         existing_fingerprint, new_fingerprint,
                         existing_source_object_id, new_source_object_id, detail, observed_utc)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (run_id, source_relative_path, idx, existing[0], fingerprint,
                         existing[1], source_object_id,
                         "fingerprint mismatch at stable occurrence key", utc_now()),
                    )
                    conflicts += 1
            continue
        db.execute(
            """
            INSERT INTO quality_event_occurrences
            (run_id, source_relative_path, source_record_number, source_object_id,
             source_sha256, row_fingerprint, capture_server_time_calculated,
             last_quote_server_time, code, symbol, detail, batch_sequence,
             interval_start_msc, interval_end_msc, recovered_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, source_relative_path, idx, source_object_id, source_sha256,
                fingerprint,
                row.get("capture_server_time_calculated"),
                row.get("last_quote_server_time"),
                row.get("code"), row.get("symbol"), row.get("detail"),
                optional_csv_row_int(row, "batch_sequence"),
                optional_csv_row_int(row, "interval_start_msc"),
                optional_csv_row_int(row, "interval_end_msc"),
                utc_now(),
            ),
        )
        inserted += 1
    return inserted, conflicts



def record_recovery_gap(
    db: sqlite3.Connection,
    *,
    run_id: str,
    source_relative_path: str | None,
    reason: str,
    detail: str = "",
) -> None:
    db.execute(
        """
        INSERT INTO quality_event_recovery_gaps
        (run_id, source_relative_path, reason, detail, observed_utc)
        VALUES (?, ?, ?, ?, ?)
        """,
        (run_id, source_relative_path, reason, detail, utc_now()),
    )


def reconstruct_quality_event_occurrences(
    db: sqlite3.Connection,
    archive_root: Path,
    *,
    run_id: str | None = None,
) -> tuple[int, int]:
    """Rebuild occurrences from archived events.csv with deterministic ordering.

    Ordering:
    - Prefer earliest source_file_observations.id for the object (post-migration chronology).
    - Bootstrap-only objects (MIGRATION_BOOTSTRAP, no later observations) sort after
      observed versions, keyed by source_object_id for stability — transition order
      among pure bootstrap multi-hash paths is explicitly unordered/unknown.
    - Never invent historical transition sequences.
    """
    query = """
        SELECT so.source_object_id, so.run_id, so.relative_path, so.sha256,
               so.original_size, so.archive_path,
               (SELECT MIN(o.id) FROM source_file_observations o
                WHERE o.source_object_id = so.source_object_id
                  AND o.relationship != 'MIGRATION_BOOTSTRAP') AS first_obs_id,
               (SELECT MIN(o.id) FROM source_file_observations o
                WHERE o.source_object_id = so.source_object_id) AS any_obs_id
        FROM source_objects so
        WHERE so.relative_path LIKE '%events.csv' OR so.relative_path = 'events.csv'
    """
    params: list[Any] = []
    if run_id:
        query += " AND so.run_id=?"
        params.append(run_id)
    # Observed (non-bootstrap) first by observation id; then bootstrap by object id
    query += """
        ORDER BY so.run_id, so.relative_path,
                 CASE WHEN first_obs_id IS NULL THEN 1 ELSE 0 END,
                 first_obs_id ASC,
                 any_obs_id ASC,
                 so.source_object_id ASC
    """
    rows = db.execute(query, params).fetchall()
    inserted_total = 0
    gaps = 0
    for soid, rid, rel, sha, size, apath, _fo, _ao in rows:
        findings = verify_archived_gzip(archive_root, apath, sha, size)
        if findings:
            record_recovery_gap(
                db, run_id=rid, source_relative_path=rel,
                reason=";".join(findings), detail=f"archive_path={apath}",
            )
            gaps += 1
            continue
        path = safe_join(archive_root, *Path(apath).parts)
        with gzip.open(path, "rb") as stream:
            data = stream.read()
        ins, conf = insert_event_occurrences_from_bytes(
            db, run_id=rid, source_relative_path=rel,
            source_object_id=soid, source_sha256=sha, data=data,
            minimum_new_record_number=2,
        )
        inserted_total += ins
    return inserted_total, gaps


def source_set_fingerprint(db: sqlite3.Connection, run_id: str) -> str:
    """Fingerprint current source content and each path's observed revision generation.

    The generation distinguishes A→B→A even when the current content hash returns
    to A. Unchanged observations do not advance source_path_heads.observation_count,
    so identical rescans retain the same fingerprint and assessment identity.
    """
    rows = db.execute(
        """
        SELECT relative_path, head_sha256, head_source_object_id, observation_count
        FROM source_path_heads
        WHERE run_id=?
        ORDER BY relative_path
        """,
        (run_id,),
    ).fetchall()
    return hashlib.sha256(
        json.dumps(rows, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def record_run_assessments(
    db: sqlite3.Connection,
    *,
    run_id: str,
    findings: list[dict[str, Any]] | dict[str, Any],
    ruleset_version: str = RULESET_VERSION,
    scope: str = "run",
) -> str:
    ssf = source_set_fingerprint(db, run_id)
    findings_json = json.dumps(findings, sort_keys=True, ensure_ascii=False)
    assessment_id = hashlib.sha256(
        f"{run_id}\0{scope}\0{ssf}\0{ruleset_version}\0{findings_json}".encode("utf-8")
    ).hexdigest()
    existing = db.execute(
        "SELECT assessment_id FROM quality_assessments WHERE assessment_id=?",
        (assessment_id,),
    ).fetchone()
    if existing:
        return assessment_id
    prev = db.execute(
        """
        SELECT assessment_id FROM quality_assessments
        WHERE run_id=? AND scope=?
        ORDER BY created_utc DESC, rowid DESC LIMIT 1
        """,
        (run_id, scope),
    ).fetchone()
    supersedes = prev[0] if prev else None
    db.execute(
        """
        INSERT INTO quality_assessments
        (assessment_id, run_id, scope, source_set_fingerprint, ruleset_version,
         findings_json, created_utc, supersedes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (assessment_id, run_id, scope, ssf, ruleset_version, findings_json, utc_now(), supersedes),
    )
    return assessment_id


def _record_archive_integrity_finding(
    db: sqlite3.Connection,
    *,
    finding_code: str,
    object_kind: str,
    object_id: str,
    archive_path: str,
    detail: str,
) -> None:
    """Append one deduplicated integrity finding for an immutable archive object."""
    exists = db.execute(
        """
        SELECT 1 FROM archive_integrity_findings
        WHERE finding_code=? AND object_kind=? AND object_id=?
          AND archive_path=? AND detail=?
        LIMIT 1
        """,
        (finding_code, object_kind, object_id, archive_path, detail),
    ).fetchone()
    if exists:
        return
    db.execute(
        """
        INSERT INTO archive_integrity_findings
        (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (finding_code, object_kind, object_id, archive_path, detail, utc_now()),
    )


def archive_published_snapshot(
    db: sqlite3.Connection,
    archive_root: Path,
    *,
    snapshot_id: str,
    payload: bytes,
    account_mode: str | None = None,
    server: str | None = None,
    run_id: str | None = None,
    schema_version: str | None = None,
    crash_point: str | None = None,
) -> str:
    """Archive snapshot JSON with verified, recoverable idempotency.

    Same snapshot_id + same content + healthy archive -> idempotent success.
    A missing archive may be rebuilt only from exact hash/size-matching bytes.
    A corrupt or conflicting archive is preserved and causes a hard failure.
    Same snapshot_id + different content -> ArchiveObjectConflict.
    Different snapshot_ids + same content -> separate rows sharing one gzip object.
    Returned ID always corresponds to a persisted and verified row.
    """
    digest = sha256_bytes(payload)
    size = len(payload)
    soid = hashlib.sha256(f"snapshot\0{snapshot_id}\0{digest}".encode("utf-8")).hexdigest()

    existing_same_id = db.execute(
        "SELECT snapshot_object_id, sha256 FROM snapshot_objects WHERE snapshot_id=?",
        (snapshot_id,),
    ).fetchall()
    if existing_same_id:
        if any(existing_sha != digest for _existing_id, existing_sha in existing_same_id):
            raise ArchiveObjectConflict(
                f"snapshot_id {snapshot_id} already registered with different SHA-256"
            )

        existing_id = existing_same_id[0][0]
        row = db.execute(
            """
            SELECT archive_path, sha256, original_size
            FROM snapshot_objects WHERE snapshot_object_id=?
            """,
            (existing_id,),
        ).fetchone()
        if row is None:
            raise ArchiveObjectConflict(
                f"snapshot_id {snapshot_id} has an identity row that cannot be loaded"
            )
        archive_path, stored_sha256, stored_size = row
        if stored_sha256 != digest or stored_size != size:
            raise ArchiveObjectConflict(
                f"snapshot_id {snapshot_id} catalogue metadata does not match supplied bytes"
            )

        findings = verify_archived_gzip(archive_root, archive_path, stored_sha256, stored_size)
        if not findings:
            return existing_id

        for finding in findings:
            _record_archive_integrity_finding(
                db,
                finding_code=finding,
                object_kind="snapshot_object",
                object_id=existing_id,
                archive_path=archive_path,
                detail=f"existing snapshot archive failed verification: {finding}",
            )

        # Only a genuinely missing object may be reconstructed from the exact
        # payload whose hash and size match the immutable catalogue metadata.
        # Corrupt, mismatched, path-escaping and symlinked objects are never replaced.
        if findings == ["MISSING_ARCHIVE"]:
            try:
                repaired = repair_missing_archive_from_bytes(
                    db,
                    archive_root,
                    snapshot_object_id=existing_id,
                    data=payload,
                )
            except (OSError, ArchiveObjectConflict, ArchivePathError) as exc:
                raise ArchiveObjectConflict(
                    f"snapshot archive is missing and exact-byte repair failed: {archive_path}: {exc}"
                ) from exc
            if repaired:
                remaining = verify_archived_gzip(
                    archive_root, archive_path, stored_sha256, stored_size
                )
                if not remaining:
                    _record_archive_integrity_finding(
                        db,
                        finding_code="ARCHIVE_REPAIRED",
                        object_kind="snapshot_object",
                        object_id=existing_id,
                        archive_path=archive_path,
                        detail="missing gzip archive reconstructed from exact hash/size-verified payload",
                    )
                    return existing_id
                for finding in remaining:
                    _record_archive_integrity_finding(
                        db,
                        finding_code=finding,
                        object_kind="snapshot_object",
                        object_id=existing_id,
                        archive_path=archive_path,
                        detail=f"snapshot archive failed verification after repair: {finding}",
                    )

        raise ArchiveObjectConflict(
            f"existing snapshot archive is not trustworthy and was preserved: "
            f"snapshot_id={snapshot_id}, findings={','.join(findings)}"
        )

    # Content-addressed path shared across snapshot_ids with identical bytes.
    rel = (
        Path("snapshots")
        / (account_mode or "unknown")
        / (server or "unknown")
        / f"{digest}.json.gz"
    )
    publish_immutable_gzip(
        archive_root, rel, payload, expected_sha256=digest, crash_point=crash_point
    )
    if crash_point == "after_rename_before_catalogue":
        raise CatalogueCrash("after_rename_before_catalogue")

    findings = verify_archived_gzip(archive_root, rel, digest, size)
    if findings:
        for finding in findings:
            _record_archive_integrity_finding(
                db,
                finding_code=finding,
                object_kind="snapshot_archive_candidate",
                object_id=soid,
                archive_path=str(rel),
                detail=f"new snapshot archive failed post-publication verification: {finding}",
            )
        raise ArchiveObjectConflict(
            f"new snapshot archive failed verification: {','.join(findings)}"
        )

    now = utc_now()
    db.execute(
        """
        INSERT INTO snapshot_objects
        (snapshot_object_id, snapshot_id, run_id, account_mode, server, sha256,
         original_size, archive_path, schema_version, published_utc)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            soid, snapshot_id, run_id, account_mode, server, digest,
            size, str(rel), schema_version, now,
        ),
    )
    row = db.execute(
        "SELECT snapshot_object_id FROM snapshot_objects WHERE snapshot_object_id=?",
        (soid,),
    ).fetchone()
    if not row:
        raise RuntimeError(f"snapshot_object_id {soid} not persisted")

    findings = verify_archived_gzip(archive_root, rel, digest, size)
    if findings:
        for finding in findings:
            _record_archive_integrity_finding(
                db,
                finding_code=finding,
                object_kind="snapshot_object",
                object_id=soid,
                archive_path=str(rel),
                detail=f"snapshot archive failed final verification: {finding}",
            )
        raise ArchiveObjectConflict(
            f"snapshot archive failed final verification: {','.join(findings)}"
        )
    return soid

def recover_unreferenced_archive_objects(
    db: sqlite3.Connection,
    archive_root: Path,
) -> list[str]:
    """Discover temps and completed .gz orphans; record findings idempotently."""
    actions: list[str] = []
    archive_root = archive_root.resolve()
    if not archive_root.is_dir():
        return actions

    catalogued = {row[0] for row in db.execute("SELECT archive_path FROM source_objects")}
    catalogued |= {row[0] for row in db.execute("SELECT archive_path FROM snapshot_objects")}

    def _finding_exists(code: str, apath: str) -> bool:
        row = db.execute(
            "SELECT 1 FROM archive_integrity_findings WHERE finding_code=? AND archive_path=? LIMIT 1",
            (code, apath),
        ).fetchone()
        return row is not None

    for path in archive_root.rglob("*"):
        if not path.is_file():
            continue
        try:
            rel = str(path.relative_to(archive_root))
        except ValueError:
            continue
        # Reject path escape via resolve
        try:
            safe_join(archive_root, *Path(rel).parts)
        except ArchivePathError:
            continue
        if path.name.startswith(".archive-") or path.name.startswith(".ingest-"):
            if ".tmp" in path.name:
                if not _finding_exists("UNPUBLISHED_TEMP_RETAINED", rel):
                    db.execute(
                        """
                        INSERT INTO archive_integrity_findings
                        (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
                        VALUES (?, 'temp', NULL, ?, ?, ?)
                        """,
                        ("UNPUBLISHED_TEMP_RETAINED", rel,
                         "crash before rename; left for operator review", utc_now()),
                    )
                    actions.append(f"retained temp {rel}")
            continue
        if path.suffix != ".gz":
            continue
        if rel in catalogued:
            continue
        try:
            with gzip.open(path, "rb") as stream:
                data = stream.read()
            digest = sha256_bytes(data)
            if not _finding_exists("ORPHAN_ARCHIVE", rel):
                db.execute(
                    """
                    INSERT INTO archive_integrity_findings
                    (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
                    VALUES (?, 'orphan_gz', NULL, ?, ?, ?)
                    """,
                    ("ORPHAN_ARCHIVE", rel,
                     f"complete gzip without catalogue row; sha256={digest}; size={len(data)}; "
                     "not registered (source identity unavailable)", utc_now()),
                )
                actions.append(f"orphan {rel} sha256={digest[:12]}")
        except OSError as exc:
            if not _finding_exists("ORPHAN_ARCHIVE_CORRUPT", rel):
                db.execute(
                    """
                    INSERT INTO archive_integrity_findings
                    (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
                    VALUES (?, 'orphan_gz', NULL, ?, ?, ?)
                    """,
                    ("ORPHAN_ARCHIVE_CORRUPT", rel, f"unreadable: {exc}", utc_now()),
                )
                actions.append(f"corrupt orphan {rel}")
    return actions


def verify_catalogue_integrity(
    db: sqlite3.Connection,
    archive_root: Path,
) -> list[tuple[str, str, str]]:
    findings: list[tuple[str, str, str]] = []
    for soid, apath, sha, size in db.execute(
        "SELECT source_object_id, archive_path, sha256, original_size FROM source_objects"
    ):
        codes = verify_archived_gzip(archive_root, apath, sha, size)
        for code in codes:
            findings.append((code, soid, apath))
            db.execute(
                """
                INSERT INTO archive_integrity_findings
                (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
                VALUES (?, 'source_object', ?, ?, ?, ?)
                """,
                (code, soid, apath, code, utc_now()),
            )
    for soid, apath, sha, size in db.execute(
        "SELECT snapshot_object_id, archive_path, sha256, original_size FROM snapshot_objects"
    ):
        codes = verify_archived_gzip(archive_root, apath, sha, size)
        for code in codes:
            findings.append((code, soid, apath))
            db.execute(
                """
                INSERT INTO archive_integrity_findings
                (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
                VALUES (?, 'snapshot_object', ?, ?, ?, ?)
                """,
                (code, soid, apath, code, utc_now()),
            )
    return findings


def repair_missing_archive_from_bytes(
    db: sqlite3.Connection,
    archive_root: Path,
    *,
    source_object_id: str | None = None,
    snapshot_object_id: str | None = None,
    data: bytes,
) -> bool:
    """Restore a MISSING archive from matching bytes. Never overwrites corrupt evidence.

    If the path exists but is corrupt/conflicting, records a finding and returns False.
    """
    if source_object_id:
        row = db.execute(
            "SELECT archive_path, sha256, original_size FROM source_objects WHERE source_object_id=?",
            (source_object_id,),
        ).fetchone()
        kind, oid = "source_object", source_object_id
    elif snapshot_object_id:
        row = db.execute(
            "SELECT archive_path, sha256, original_size FROM snapshot_objects WHERE snapshot_object_id=?",
            (snapshot_object_id,),
        ).fetchone()
        kind, oid = "snapshot_object", snapshot_object_id
    else:
        return False
    if not row:
        return False
    apath, sha, size = row
    if sha256_bytes(data) != sha or len(data) != size:
        return False
    try:
        dest = safe_join(archive_root, *Path(apath).parts)
    except ArchivePathError:
        return False
    if dest.exists():
        # Corrupt or conflicting — preserve; do not overwrite
        db.execute(
            """
            INSERT INTO archive_integrity_findings
            (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ("REPAIR_REFUSED_EXISTING", kind, oid, apath,
             "path exists; not overwritten — operator must quarantine corrupt object first",
             utc_now()),
        )
        return False
    try:
        publish_immutable_gzip(archive_root, apath, data, expected_sha256=sha)
        return True
    except ArchiveObjectConflict:
        return False


