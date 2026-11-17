#!/usr/bin/env python3
"""Safely backfill NULL source-object CSV header fingerprints from immutable archives.

Default mode is read-only. Use --apply to perform one all-or-nothing SQLite
transaction, or --verify-only to require every scoped fingerprint to match.
This utility never creates a catalogue or mutates archived/source files.
"""

from __future__ import annotations

import argparse
import contextlib
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from archive_catalogue import (
    ArchiveObjectConflict,
    persist_source_object_header_fingerprint,
    read_verified_archived_csv,
)


@dataclass(frozen=True)
class SourceObject:
    source_object_id: str
    run_id: str
    relative_path: str
    sha256: str
    original_size: int
    archive_path: str
    content_type: str
    stored_fingerprint: str | None
    computed_fingerprint: str


@dataclass(frozen=True)
class ScanResult:
    objects: tuple[SourceObject, ...]
    errors: tuple[str, ...]

    @property
    def missing_count(self) -> int:
        return sum(item.stored_fingerprint is None for item in self.objects)

    @property
    def matching_count(self) -> int:
        return len(self.objects) - self.missing_count


def _readonly_connection(catalogue: Path) -> sqlite3.Connection:
    resolved = catalogue.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"catalogue is not a regular file: {resolved}")
    uri = f"file:{quote(str(resolved), safe='/')}?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA busy_timeout=30000")
    return db


def _writable_connection(catalogue: Path) -> sqlite3.Connection:
    resolved = catalogue.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"catalogue is not a regular file: {resolved}")
    # mode=rw is deliberate: sqlite3.connect(path) would silently create
    # a new empty catalogue if the file disappeared between the preflight
    # existence check and connection establishment.
    uri = f"file:{quote(str(resolved), safe='/')}?mode=rw"
    db = sqlite3.connect(uri, uri=True, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=30000")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def scan_source_objects(
    db: sqlite3.Connection,
    archive_root: Path,
    *,
    account_mode: str,
    server: str,
) -> ScanResult:
    """Verify every scoped CSV archive and calculate its exact header fingerprint."""
    rows = db.execute(
        """
        SELECT
            so.source_object_id,
            so.run_id,
            so.relative_path,
            so.sha256,
            so.original_size,
            so.archive_path,
            so.content_type,
            so.header_fingerprint,
            r.account_mode AS run_account_mode,
            r.server AS run_server
        FROM source_objects AS so
        LEFT JOIN runs AS r ON r.run_id = so.run_id
        WHERE so.run_id LIKE ?
        ORDER BY so.run_id, so.relative_path, so.sha256
        """,
        (f"{account_mode}|{server}|%",),
    ).fetchall()

    if not rows:
        return ScanResult((), (f"empty_scope:{account_mode}/{server}",))

    objects: list[SourceObject] = []
    errors: list[str] = []

    for row in rows:
        soid = row["source_object_id"]
        if (
            row["run_account_mode"] != account_mode
            or row["run_server"] != server
        ):
            errors.append(
                f"{soid}:run_scope_metadata_mismatch:"
                f"stored={row['run_account_mode']!r}/{row['run_server']!r}"
            )
            continue
        try:
            if row["content_type"] != "csv":
                raise ArchiveObjectConflict(
                    f"unsupported_content_type:{row['content_type']!r}"
                )
            if not row["archive_path"]:
                raise ArchiveObjectConflict("empty_archive_path")
            if not isinstance(row["original_size"], int) or row["original_size"] < 0:
                raise ArchiveObjectConflict("invalid_original_size")
            if not isinstance(row["sha256"], str) or len(row["sha256"]) != 64:
                raise ArchiveObjectConflict("invalid_catalogue_sha256")

            _data, fingerprint = read_verified_archived_csv(
                archive_root,
                row["archive_path"],
                row["sha256"],
                row["original_size"],
            )
            stored = row["header_fingerprint"]
            if stored is not None and stored != fingerprint:
                raise ArchiveObjectConflict(
                    f"header_fingerprint_conflict:stored={stored!r}:computed={fingerprint}"
                )

            objects.append(
                SourceObject(
                    source_object_id=soid,
                    run_id=row["run_id"],
                    relative_path=row["relative_path"],
                    sha256=row["sha256"],
                    original_size=row["original_size"],
                    archive_path=row["archive_path"],
                    content_type=row["content_type"],
                    stored_fingerprint=stored,
                    computed_fingerprint=fingerprint,
                )
            )
        except (ArchiveObjectConflict, OSError, ValueError) as exc:
            errors.append(f"{soid}:{exc}")

    return ScanResult(tuple(objects), tuple(errors))


def apply_scan_result(
    catalogue: Path,
    archive_root: Path,
    scan: ScanResult,
    *,
    account_mode: str,
    server: str,
) -> tuple[int, int]:
    """Revalidate and apply NULL-only updates in one immediate transaction."""
    if scan.errors or not scan.objects:
        raise ValueError("refusing apply without a complete successful preflight")

    db = _writable_connection(catalogue)
    updated = already_correct = 0
    try:
        db.execute("BEGIN IMMEDIATE")

        # The candidate set must still be the complete scoped object set at
        # transaction start. This catches rows added/deleted between preflight
        # and the write lock, before any fingerprint is changed.
        scope_rows = db.execute(
            """
            SELECT so.source_object_id, r.account_mode, r.server
            FROM source_objects AS so
            LEFT JOIN runs AS r ON r.run_id = so.run_id
            WHERE so.run_id LIKE ?
            ORDER BY so.source_object_id
            """,
            (f"{account_mode}|{server}|%",),
        ).fetchall()
        expected_ids = {item.source_object_id for item in scan.objects}
        current_ids = {row["source_object_id"] for row in scope_rows}
        if current_ids != expected_ids:
            raise ArchiveObjectConflict(
                "scoped source-object set changed between preflight and apply"
            )
        if any(
            row["account_mode"] != account_mode or row["server"] != server
            for row in scope_rows
        ):
            raise ArchiveObjectConflict(
                "source run scope metadata changed between preflight and apply"
            )

        for planned in scan.objects:
            current = db.execute(
                """
                SELECT
                    so.source_object_id,
                    so.run_id,
                    so.relative_path,
                    so.sha256,
                    so.original_size,
                    so.archive_path,
                    so.content_type,
                    so.header_fingerprint,
                    r.account_mode,
                    r.server
                FROM source_objects AS so
                INNER JOIN runs AS r ON r.run_id = so.run_id
                WHERE so.source_object_id=?
                """,
                (planned.source_object_id,),
            ).fetchone()

            if current is None:
                raise ArchiveObjectConflict(
                    f"catalogue object disappeared after preflight: {planned.source_object_id}"
                )

            identity = (
                current["source_object_id"],
                current["run_id"],
                current["relative_path"],
                current["sha256"],
                current["original_size"],
                current["archive_path"],
                current["content_type"],
                current["account_mode"],
                current["server"],
            )
            expected = (
                planned.source_object_id,
                planned.run_id,
                planned.relative_path,
                planned.sha256,
                planned.original_size,
                planned.archive_path,
                planned.content_type,
                account_mode,
                server,
            )
            if identity != expected:
                raise ArchiveObjectConflict(
                    f"catalogue identity/scope changed after preflight: {planned.source_object_id}"
                )

            # Re-read and verify the gzip again inside the write transaction.
            # A source-object fingerprint is never based solely on a prior scan.
            _data, verified_fingerprint = read_verified_archived_csv(
                archive_root,
                current["archive_path"],
                current["sha256"],
                current["original_size"],
            )
            if verified_fingerprint != planned.computed_fingerprint:
                raise ArchiveObjectConflict(
                    f"archive header changed after preflight: {planned.source_object_id}"
                )

            stored = current["header_fingerprint"]
            if stored is not None and stored != verified_fingerprint:
                raise ArchiveObjectConflict(
                    f"concurrent header fingerprint conflict: {planned.source_object_id}"
                )
            if stored is None:
                if persist_source_object_header_fingerprint(
                    db, planned.source_object_id, verified_fingerprint
                ):
                    updated += 1
                else:
                    already_correct += 1
            else:
                already_correct += 1

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return updated, already_correct


def _print_scan(scan: ScanResult, *, account_mode: str, server: str) -> None:
    print(f"HEADER_FP_SCOPE={account_mode}/{server}")
    print(
        "HEADER_FP_INVENTORY="
        f"objects={len(scan.objects) + len(scan.errors)} "
        f"verified={len(scan.objects)} errors={len(scan.errors)} "
        f"missing={scan.missing_count} matching={scan.matching_count}"
    )
    for error in scan.errors:
        print(f"HEADER_FP_ERROR {error}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Read-only by default: verify immutable CSV gzip objects and backfill "
            "only NULL source_objects.header_fingerprint values."
        )
    )
    parser.add_argument("--catalogue", type=Path, required=True,
                        help="Existing SQLite index.sqlite3; never created or migrated")
    parser.add_argument("--archive", type=Path, required=True,
                        help="Existing immutable gzip archive root")
    parser.add_argument("--account-mode", choices=("LIVE", "DEMO"), required=True)
    parser.add_argument("--server", required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true",
                       help="Explicitly update verified NULL values in one transaction")
    modes.add_argument("--verify-only", action="store_true",
                       help="Read-only: require every stored fingerprint to match")
    args = parser.parse_args(argv)

    try:
        catalogue = args.catalogue.resolve(strict=True)
        archive_root = args.archive.resolve(strict=True)
        if not catalogue.is_file():
            raise ValueError(f"catalogue is not a file: {catalogue}")
        if not archive_root.is_dir():
            raise ValueError(f"archive root is not a directory: {archive_root}")

        with contextlib.closing(_readonly_connection(catalogue)) as db:
            scan = scan_source_objects(
                db, archive_root,
                account_mode=args.account_mode,
                server=args.server,
            )
        _print_scan(scan, account_mode=args.account_mode, server=args.server)

        if scan.errors:
            print("HEADER_FP_PREFLIGHT=FAIL")
            return 1

        if args.verify_only:
            if scan.missing_count:
                print(f"HEADER_FP_VERIFY=FAIL missing={scan.missing_count}")
                return 1
            print(
                f"HEADER_FP_VERIFY=PASS objects={len(scan.objects)} "
                "all_fingerprints_recomputed=true"
            )
            return 0

        if not args.apply:
            print(
                f"HEADER_FP_DRY_RUN=PASS would_update={scan.missing_count} "
                "catalogue_unchanged=true"
            )
            return 0

        updated, already_correct = apply_scan_result(
            catalogue, archive_root, scan,
            account_mode=args.account_mode,
            server=args.server,
        )
        print(
            f"HEADER_FP_APPLY=PASS updated={updated} "
            f"already_correct={already_correct}"
        )

        # Independent fresh read-only recomputation after commit.
        with contextlib.closing(_readonly_connection(catalogue)) as db:
            verified = scan_source_objects(
                db, archive_root,
                account_mode=args.account_mode,
                server=args.server,
            )
        _print_scan(verified, account_mode=args.account_mode, server=args.server)
        if verified.errors or verified.missing_count:
            print("HEADER_FP_POST_VERIFY=FAIL")
            return 1
        print(
            f"HEADER_FP_POST_VERIFY=PASS objects={len(verified.objects)} "
            "all_fingerprints_recomputed=true"
        )
        return 0
    except (OSError, sqlite3.Error, ValueError, ArchiveObjectConflict) as exc:
        print(f"HEADER_FP_FATAL={type(exc).__name__}:{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
