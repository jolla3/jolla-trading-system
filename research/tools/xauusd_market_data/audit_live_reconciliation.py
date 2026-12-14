#!/usr/bin/env python3
"""Read-only reconciliation audit for the exact HFM LIVE source tree.

This is intentionally separate from ingest.py.  It discovers every direct run
directory, observes all CSV files with one bounded stat window, hashes only
stable files, and reads the existing catalogue in SQLite mode=ro/query_only.
It never creates a directory, database, archive object, lock, or normalized
database.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any

from csv_records import read_csv_records
from ingest import (
    APPROVED_RUN_IDS,
    EXPECTED_COLLECTOR_NAME,
    EXPECTED_MODE,
    EXPECTED_SERVER,
    EXPECTED_SYMBOL,
    SUPPORTED_COLLECTOR_VERSIONS,
)
from archive_catalogue import safe_join


IDENTITY_FIELDS = {
    "account_mode", "server", "configured_symbols", "collector_name",
    "collector_version", "broker_company",
}
RUN_STATUSES = {"STARTING", "RUNNING", "STOPPED", "FAILED"}
ARCHIVE_BLOCKING = {
    "MISSING_ARCHIVE", "GZIP_CORRUPT", "SIZE_MISMATCH", "HASH_MISMATCH",
    "PATH_ESCAPE", "SYMLINK",
}
REVISION_CONFLICTS = {
    "REVERSION", "SHRUNK", "PREFIX_CHANGED", "PREFIX_UNKNOWN",
    "CATALOGUE_INCONSISTENT", "MISSING_FROM_SOURCE",
}


def _regular_under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return not path.is_symlink() and path.is_file()


def discover_runs(source_root: Path) -> tuple[list[Path], list[str]]:
    root = source_root.resolve(strict=True)
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f"source root must be an existing regular directory: {root}")
    runs: list[Path] = []
    errors: list[str] = []
    for entry in sorted(root.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            errors.append(f"symlink run directory rejected: {entry}")
        elif entry.is_dir():
            try:
                if entry.resolve(strict=True).parent != root:
                    errors.append(f"run directory escapes source root: {entry}")
                else:
                    runs.append(entry)
            except OSError as exc:
                errors.append(f"cannot resolve run directory {entry}: {exc}")
    return runs, errors


def csv_files(run_dir: Path) -> tuple[list[Path], list[str]]:
    root = run_dir.resolve(strict=True)
    found: list[Path] = []
    errors: list[str] = []
    for path in sorted(run_dir.rglob("*.csv")):
        if path.is_symlink():
            errors.append(f"symlink CSV rejected: {path}")
            continue
        try:
            resolved = path.resolve(strict=True)
        except OSError as exc:
            errors.append(f"CSV cannot be resolved: {path}: {exc}")
            continue
        if not _regular_under(resolved, root):
            errors.append(f"CSV escapes run root or is not regular: {path}")
            continue
        found.append(path)
    return found, errors


def bounded_stats(paths: list[Path], window_seconds: float) -> dict[Path, os.stat_result | None]:
    """Take one global two-observation window, never one sleep per file."""
    before: dict[Path, os.stat_result | None] = {}
    for path in paths:
        try:
            stat = path.stat()
            before[path] = stat if (stat.st_mode & 0o170000) == 0o100000 else None
        except OSError:
            before[path] = None
    if window_seconds > 0:
        time.sleep(window_seconds)
    after: dict[Path, os.stat_result | None] = {}
    for path in paths:
        try:
            stat = path.stat()
            after[path] = stat if (stat.st_mode & 0o170000) == 0o100000 else None
        except OSError:
            after[path] = None
    result: dict[Path, os.stat_result | None] = {}
    for path in paths:
        a, b = before[path], after[path]
        result[path] = b if a and b and (
            a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns
        ) == (b.st_dev, b.st_ino, b.st_size, b.st_mtime_ns) else None
    return result


def hash_stable(path: Path, observed: os.stat_result) -> tuple[str, int, str | None]:
    before = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        observed.st_dev, observed.st_ino, observed.st_size, observed.st_mtime_ns
    ):
        return "", 0, "identity changed before hashing"
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        return "", 0, str(exc)
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
    ):
        return "", 0, "identity changed during hashing"
    return digest.hexdigest(), after.st_size, None


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_manifest(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "occurrences": [], "values": {}, "duplicates": [], "issues": [],
        "run_status_history": [], "tick_stream_state_history": [],
    }
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            headers, records = read_csv_records(stream)
            if headers != ["field", "value"]:
                result["issues"].append(f"manifest header is {headers!r}")
            for row in records:
                if not row.is_well_formed:
                    result["issues"].append(
                        f"malformed manifest logical ordinal {row.data_record_ordinal}"
                    )
                    continue
                field, value = row["field"], row["value"]
                result["occurrences"].append([field, value])
                if field == "run_status":
                    result["run_status_history"].append(value)
                elif field.startswith("tick_stream_state_"):
                    result["tick_stream_state_history"].append([field, value])
                elif field in result["values"]:
                    result["duplicates"].append(field)
                else:
                    result["values"][field] = value
    except (OSError, UnicodeDecodeError, csv.Error, ValueError) as exc:
        result["issues"].append(f"manifest parse failure: {exc}")
    return result


def classify_lifecycle(history: list[str], issues: list[str]) -> str:
    if issues or not history or any(status not in RUN_STATUSES for status in history):
        return "CONTRADICTORY"
    if history[-1] == "STOPPED":
        return "STOPPED"
    if history[-1] == "RUNNING":
        return "RUNNING_PARTIAL"
    if history[-1] == "FAILED":
        return "FAILED"
    return "STARTING"


def inspect_csv_file(path: Path) -> dict[str, Any]:
    finding: list[dict[str, Any]] = []
    row_count = 0
    nul_count = 0
    encoding_error = None
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            headers, records = read_csv_records(stream)
            for row in records:
                row_count += 1
                ordinal = row.data_record_ordinal
                values = list(row.values()) + list(row.surplus_fields)
                if any(isinstance(value, str) and "\x00" in value for value in values):
                    nul_count += 1
                    finding.append({"kind": "NUL", "logical_ordinal": ordinal})
                if row.is_blank or row.has_missing_fields or row.has_surplus_fields:
                    finding.append({
                        "kind": "ROW_WIDTH",
                        "logical_ordinal": ordinal,
                        "width": len(row) - (1 if None in row else 0) + len(row.surplus_fields),
                        "expected_width": len(headers),
                        "blank": row.is_blank,
                    })
    except UnicodeDecodeError as exc:
        encoding_error = str(exc)
        finding.append({"kind": "INVALID_ENCODING", "detail": encoding_error})
    except (OSError, csv.Error, ValueError) as exc:
        finding.append({"kind": "CSV_PARSE_ERROR", "detail": str(exc)})
    return {"logical_records": row_count, "nul_records": nul_count,
            "findings": finding, "encoding_error": encoding_error}


def inspect_tick_quality(path: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            headers, records = read_csv_records(stream)
            for row in records:
                if not row.is_well_formed:
                    continue
                if path.name == "events.csv":
                    code = str(row.get("code", ""))
                    if (
                        code.startswith(("COPY_TICKS", "CURSOR_", "TICK_INTERVAL",
                                         "TICK_CURSOR", "TICK_BATCH", "TICK_ROW",
                                         "TICK_CHUNK", "TICK_STREAM_STATUS"))
                        or code in {"SYMBOL_INFO_TICK_FAILED", "NO_TICK_ANCHOR"}
                    ):
                        findings.append({
                            "source": "events.csv",
                            "logical_ordinal": row.data_record_ordinal,
                            "code": code,
                            "detail": row.get("detail", ""),
                            "poll_sequence": row.get("poll_sequence", ""),
                            "batch_sequence": row.get("batch_sequence", ""),
                        })
                elif path.name == "tick_poll_metrics.csv":
                    outcome = str(row.get("outcome", ""))
                    copy_error = str(row.get("copy_error", "0"))
                    boundary = str(row.get("boundary_status", ""))
                    if (
                        copy_error not in {"", "0"}
                        or boundary == "UNVERIFIED"
                        or outcome in {
                            "PARTIAL_API_ERROR_PAUSED", "UNVERIFIED_PAUSED",
                            "CAP_NO_PROGRESS_PAUSED", "PERSISTENCE_FAILED",
                            "API_ERROR", "EMPTY_WITH_ERROR",
                        }
                    ):
                        findings.append({
                            "source": "tick_poll_metrics.csv",
                            "logical_ordinal": row.data_record_ordinal,
                            "poll_sequence": row.get("poll_sequence", ""),
                            "batch_sequence": row.get("batch_sequence", ""),
                            "copy_error": copy_error,
                            "boundary_status": boundary,
                            "outcome": outcome,
                        })
    except (OSError, UnicodeDecodeError, csv.Error, ValueError):
        pass
    return findings


def _db_snapshot(db_path: Path) -> tuple[sqlite3.Connection, dict[str, Any]]:
    if db_path.is_symlink() or not db_path.is_file():
        raise FileNotFoundError(f"catalogue must be an existing regular non-symlink file: {db_path}")
    uri = db_path.resolve(strict=True).as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True, timeout=2.0)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    db.execute("BEGIN")
    tables = {row["name"] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    required = {"runs", "source_path_heads", "source_file_observations", "source_objects"}
    missing = required - tables
    if missing:
        db.close()
        raise RuntimeError(f"catalogue schema missing tables: {sorted(missing)}")
    runs: dict[str, dict[str, Any]] = {}
    for row in db.execute(
        "SELECT * FROM runs WHERE account_mode=? AND server=?",
        (EXPECTED_MODE, EXPECTED_SERVER),
    ):
        runs[str(row["run_id"])] = dict(row)
    heads: dict[tuple[str, str], dict[str, Any]] = {}
    for row in db.execute(
        """SELECT * FROM source_path_heads h
           JOIN runs r ON r.run_id=h.run_id
           WHERE r.account_mode=? AND r.server=?""",
        (EXPECTED_MODE, EXPECTED_SERVER),
    ):
        heads[(str(row["run_id"]), str(row["relative_path"]))] = dict(row)
    objects = [dict(row) for row in db.execute(
        """SELECT s.* FROM source_objects s JOIN runs r ON r.run_id=s.run_id
           WHERE r.account_mode=? AND r.server=?""",
        (EXPECTED_MODE, EXPECTED_SERVER),
    )]
    snapshot_objects = []
    if "snapshot_objects" in tables:
        snapshot_objects = [dict(row) for row in db.execute(
            """SELECT * FROM snapshot_objects
               WHERE lower(account_mode) IN ('live', 'real') AND server=?""",
            (EXPECTED_SERVER,),
        )]
    observations = [dict(row) for row in db.execute(
        """SELECT o.* FROM source_file_observations o JOIN runs r ON r.run_id=o.run_id
           WHERE r.account_mode=? AND r.server=? ORDER BY o.id""",
        (EXPECTED_MODE, EXPECTED_SERVER),
    )]
    return db, {"runs": runs, "heads": heads, "objects": objects,
                 "snapshot_objects": snapshot_objects,
                 "observations": observations, "tables": tables,
                 "catalogue_inconsistencies": _catalogue_inconsistencies(
                     runs, heads, objects, observations
                 )}


def _catalogue_inconsistencies(
    runs: dict[str, dict[str, Any]],
    heads: dict[tuple[str, str], dict[str, Any]],
    objects: list[dict[str, Any]],
    observations: list[dict[str, Any]],
) -> dict[tuple[str, str], list[str]]:
    """Find contradictions without treating a missing source file as one."""
    bad: dict[tuple[str, str], list[str]] = {}
    def add(key: tuple[str, str], reason: str) -> None:
        bad.setdefault(key, []).append(reason)

    objects_by_id = {str(o["source_object_id"]): o for o in objects}
    observations_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for observation in observations:
        key = (str(observation["run_id"]), str(observation["relative_path"]))
        observations_by_key.setdefault(key, []).append(observation)
        object_id = observation.get("source_object_id")
        obj = objects_by_id.get(str(object_id)) if object_id is not None else None
        if obj is None:
            add(key, f"observation source_object_id {object_id!r} has no source_objects row")
        elif (
            str(obj["run_id"]) != key[0]
            or str(obj["relative_path"]) != key[1]
            or str(obj["sha256"]) != str(observation["observed_sha256"])
            or int(obj["original_size"]) != int(observation["observed_size"])
        ):
            add(key, "observation metadata disagrees with its source object")
    for key, head in heads.items():
        history = observations_by_key.get(key, [])
        if not history:
            add(key, "source_path_heads has no source_file_observations history")
            continue
        last = history[-1]
        if (
            str(head["head_sha256"]) != str(last["observed_sha256"])
            or int(head["head_size"]) != int(last["observed_size"])
            or str(head.get("head_source_object_id")) != str(last.get("source_object_id"))
            or int(head["observation_count"]) != len(history)
        ):
            add(key, "source_path_heads disagrees with final observation metadata")
    # Observations for a run absent from the scoped runs are themselves corrupt
    # catalogue state, but retain a useful path identity in the report.
    for key in observations_by_key:
        if key[0] not in runs:
            add(key, f"observation references unknown scoped run {key[0]!r}")
    return bad


def _archive_verify(root: Path, rel: str, expected_hash: str, expected_size: int) -> tuple[str, int, str | None]:
    try:
        path = safe_join(root, *Path(rel).parts)
    except Exception as exc:
        return "", 0, f"PATH_ESCAPE: {exc}"
    if path.is_symlink():
        return "", 0, "SYMLINK"
    if not path.is_file():
        return "", 0, "MISSING_ARCHIVE"
    digest = hashlib.sha256()
    size = 0
    try:
        with gzip.open(path, "rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
                size += len(block)
    except (OSError, EOFError, ValueError, gzip.BadGzipFile) as exc:
        return "", 0, f"GZIP_CORRUPT: {exc}"
    actual = digest.hexdigest()
    if size != expected_size:
        return actual, size, f"SIZE_MISMATCH:{size}!={expected_size}"
    if actual != expected_hash:
        return actual, size, f"HASH_MISMATCH:{actual}!={expected_hash}"
    return actual, size, None


def audit(args: argparse.Namespace) -> dict[str, Any]:
    source = args.source.expanduser().resolve(strict=True)
    archive = args.archive.expanduser().resolve(strict=True)
    db_path = args.catalogue.expanduser().resolve(strict=True)
    catalogue_hash_before = hash_file(db_path)
    runs, discovery_errors = discover_runs(source)
    db, cat = _db_snapshot(db_path)
    try:
        source_objects = cat["objects"]
        snapshot_objects = cat["snapshot_objects"]
        all_objects = {
            str(o["archive_path"]) for o in source_objects
        } | {str(o["archive_path"]) for o in snapshot_objects}
        archive_findings: list[dict[str, Any]] = []
        source_archive_findings: list[dict[str, Any]] = []
        snapshot_archive_findings: list[dict[str, Any]] = []
        for obj, kind, id_key in (
            [(o, "source", "source_object_id") for o in source_objects]
            + [(o, "snapshot", "snapshot_object_id") for o in snapshot_objects]
        ):
            actual, size, error = _archive_verify(
                archive, str(obj["archive_path"]), str(obj["sha256"]), int(obj["original_size"])
            )
            if error:
                finding = {
                    "kind": error.split(":", 1)[0], "archive_path": obj["archive_path"],
                    "object_id": obj[id_key], "object_kind": kind,
                    "detail": error,
                }
                archive_findings.append(finding)
                (source_archive_findings if kind == "source" else snapshot_archive_findings).append(finding)
        referenced = all_objects
        orphan_objects = []
        for path in archive.rglob("*.gz"):
            rel_path = str(path.relative_to(archive))
            if path.is_symlink() or rel_path not in referenced:
                orphan_objects.append(rel_path)

        source_paths: list[dict[str, Any]] = []
        run_reports: list[dict[str, Any]] = []
        classifications = Counter()
        current_catalogue_keys: set[tuple[str, str]] = set()
        run_blockers: dict[str, list[dict[str, Any]]] = {}
        for run_dir in runs:
            manifest_path = run_dir / "manifest.csv"
            manifest = parse_manifest(manifest_path) if manifest_path.is_file() else {
                "values": {}, "occurrences": [], "duplicates": [],
                "issues": ["manifest.csv missing"], "run_status_history": [],
                "tick_stream_state_history": [],
            }
            values = manifest["values"]
            identity_issues = list(manifest["issues"])
            short_id = run_dir.name
            if values.get("run_id") != short_id:
                identity_issues.append(f"manifest run_id {values.get('run_id')!r} != directory {short_id!r}")
            if values.get("account_mode") != EXPECTED_MODE:
                identity_issues.append(f"account_mode={values.get('account_mode')!r}")
            if values.get("server") != EXPECTED_SERVER:
                identity_issues.append(f"server={values.get('server')!r}")
            configured = [x.strip() for x in values.get("configured_symbols", "").split(",") if x.strip()]
            if configured != [EXPECTED_SYMBOL]:
                identity_issues.append(f"configured_symbols={configured!r}")
            if values.get("collector_name") != EXPECTED_COLLECTOR_NAME:
                identity_issues.append(
                    f"collector_name={values.get('collector_name')!r}"
                )
            if values.get("collector_version") not in SUPPORTED_COLLECTOR_VERSIONS:
                identity_issues.append(
                    f"collector_version={values.get('collector_version')!r}"
                )
            if manifest["duplicates"]:
                identity_issues.append("repeated singleton fields: " + ",".join(sorted(set(manifest["duplicates"]))))
            lifecycle = classify_lifecycle(manifest["run_status_history"], identity_issues)
            files, file_errors = csv_files(run_dir)
            stats = bounded_stats(files, args.observation_window)
            stable = unstable = total_bytes = 0
            run_findings: list[dict[str, Any]] = []
            for path in files:
                stat = stats[path]
                rel = path.relative_to(run_dir).as_posix()
                key = (f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{short_id}", rel)
                current_catalogue_keys.add(key)
                if stat is None:
                    unstable += 1
                    source_paths.append({"run_id": short_id, "relative_path": rel,
                                         "classification": "UNSTABLE"})
                    classifications["UNSTABLE"] += 1
                    run_findings.append({"path": rel, "kind": "UNSTABLE"})
                    run_blockers.setdefault(short_id, []).append({
                        "source_path": rel,
                        "classification": "UNSTABLE",
                        "catalogue_evidence": cat["heads"].get(key),
                        "reason": "file identity, size or mtime changed during the bounded observation",
                    })
                    continue
                digest, size, error = hash_stable(path, stat)
                if error:
                    unstable += 1
                    classifications["UNSTABLE"] += 1
                    source_paths.append({"run_id": short_id, "relative_path": rel,
                                         "classification": "UNSTABLE", "detail": error})
                    run_findings.append({"path": rel, "kind": "UNSTABLE", "detail": error})
                    run_blockers.setdefault(short_id, []).append({
                        "source_path": rel,
                        "classification": "UNSTABLE",
                        "catalogue_evidence": cat["heads"].get(key),
                        "reason": error,
                    })
                    continue
                stable += 1
                total_bytes += size
                parsed = inspect_csv_file(path)
                if parsed["findings"]:
                    for item in parsed["findings"]:
                        item.update({"path": rel})
                        run_findings.append(item)
                head = cat["heads"].get(key)
                history = [o for o in cat["observations"]
                           if o["run_id"] == key[0] and o["relative_path"] == rel]
                catalogue_issue = cat["catalogue_inconsistencies"].get(key)
                if catalogue_issue:
                    classification = "CATALOGUE_INCONSISTENT"
                    detail = "; ".join(catalogue_issue)
                elif head is None:
                    classification = "NEW"
                    detail = None
                elif str(head["head_sha256"]) == digest:
                    classification = "UNCHANGED"
                    detail = None
                elif any(str(o["observed_sha256"]) == digest for o in history):
                    classification = "REVERSION"
                    detail = "hash was previously observed"
                elif size < int(head["head_size"]):
                    classification = "SHRUNK"
                    detail = f"size {size} < catalogue head {head['head_size']}"
                else:
                    previous = next((o for o in reversed(history)
                                     if str(o["observed_sha256"]) == str(head["head_sha256"])), None)
                    if previous is None:
                        classification, detail = "PREFIX_UNKNOWN", "catalogue head object/history unavailable"
                    else:
                        obj = next((o for o in cat["objects"]
                                    if o["source_object_id"] == previous["source_object_id"]), None)
                        if obj is None:
                            classification, detail = "PREFIX_UNKNOWN", "catalogue source object unavailable"
                        else:
                            _, _, archive_error = _archive_verify(
                                archive, str(obj["archive_path"]),
                                str(obj["sha256"]), int(obj["original_size"])
                            )
                            if archive_error:
                                classification, detail = "PREFIX_UNKNOWN", archive_error
                            else:
                                try:
                                    old = gzip.open(safe_join(archive, *Path(obj["archive_path"]).parts), "rb")
                                    with old:
                                        remaining = int(obj["original_size"])
                                        prefix = True
                                        with path.open("rb") as current:
                                            while remaining:
                                                block = old.read(min(1024 * 1024, remaining))
                                                if not block or current.read(len(block)) != block:
                                                    prefix = False
                                                    break
                                                remaining -= len(block)
                                    classification = "APPEND_ONLY" if prefix else "PREFIX_CHANGED"
                                    detail = None if prefix else "catalogue head bytes are not an exact prefix"
                                except OSError as exc:
                                    classification, detail = "PREFIX_UNKNOWN", str(exc)
                classifications[classification] += 1
                row = {"run_id": short_id, "relative_path": rel,
                       "size": size, "mtime_ns": stat.st_mtime_ns,
                       "file_identity": f"{stat.st_dev}:{stat.st_ino}",
                       "sha256": digest, "classification": classification}
                if detail:
                    row["detail"] = detail
                source_paths.append(row)
                if classification in REVISION_CONFLICTS:
                    run_blockers.setdefault(short_id, []).append({
                        "source_path": rel,
                        "classification": classification,
                        "catalogue_evidence": {
                            "head": head,
                            "observations": history,
                        },
                        "reason": detail or f"{classification} is unresolved",
                    })
            # Quality is a separate axis from raw revision identity.
            tick_quality: list[dict[str, Any]] = []
            for quality_name in ("events.csv", "tick_poll_metrics.csv"):
                quality_path = run_dir / quality_name
                if quality_path in files and stats.get(quality_path) is not None:
                    tick_quality.extend(inspect_tick_quality(quality_path))
            run_findings.extend({"kind": "DISCOVERY", "detail": e} for e in file_errors)
            exact_identity = not identity_issues
            if not exact_identity:
                run_blockers.setdefault(short_id, []).append({
                    "source_path": "manifest.csv",
                    "classification": "MANIFEST_IDENTITY_CONFLICT",
                    "catalogue_evidence": cat["runs"].get(
                        f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{short_id}"
                    ),
                    "reason": "; ".join(identity_issues),
                })
            if short_id not in APPROVED_RUN_IDS:
                run_blockers.setdefault(short_id, []).append({
                    "source_path": ".",
                    "classification": "RUN_NOT_IN_APPROVED_INGESTION_ALLOWLIST",
                    "catalogue_evidence": None,
                    "reason": (
                        "run is outside the existing approved ingestion run set; "
                        "the audit does not expand that allowlist"
                    ),
                })
            # Raw evidence is enough to distinguish run lifecycle from tick stream.
            tick_status = (
                manifest["tick_stream_state_history"][-1][1]
                if manifest["tick_stream_state_history"] else "UNKNOWN"
            )
            if lifecycle == "RUNNING_PARTIAL" and any(
                "STALLED_UNVERIFIED" in str(v) for _, v in manifest["tick_stream_state_history"]
            ):
                tick_status = "STALLED_UNVERIFIED"
            # Archive failures are path/object integrity conflicts, not quality
            # findings. They block only the run that references the bad object.
            for finding in source_archive_findings:
                obj = next((o for o in source_objects
                            if o["source_object_id"] == finding["object_id"]), None)
                if obj and str(obj["run_id"]) == f"{EXPECTED_MODE}|{EXPECTED_SERVER}|{short_id}":
                    run_blockers.setdefault(short_id, []).append({
                        "source_path": obj["relative_path"],
                        "classification": finding["kind"],
                        "catalogue_evidence": obj,
                        "reason": finding["detail"],
                    })
            eligibility = (
                "OUT_OF_SCOPE" if not exact_identity and any(
                    "account_mode" in x or "server" in x or
                    "configured_symbols" in x or "collector_name" in x or
                    "collector_version" in x for x in identity_issues
                ) else
                "PARTIAL_REVIEW_ONLY" if exact_identity and lifecycle == "RUNNING_PARTIAL"
                else "ELIGIBLE_FOR_OPERATOR_REVIEW" if exact_identity and lifecycle == "STOPPED"
                and unstable == 0 and not run_blockers.get(short_id)
                else "BLOCKED"
            )
            if eligibility == "ELIGIBLE_FOR_OPERATOR_REVIEW" and run_findings:
                # Malformed/degraded rows remain visible but do not by themselves
                # block raw archival; unresolved integrity/revision findings do.
                pass
            run_reports.append({
                "run_id": short_id,
                "historical_allowlist": short_id in APPROVED_RUN_IDS,
                "collector_name": values.get("collector_name"),
                "collector_version": values.get("collector_version"),
                "manifest_identity": {
                    "account_mode": values.get("account_mode"),
                    "server": values.get("server"),
                    "configured_symbols": configured,
                },
                "run_status_history": manifest["run_status_history"],
                "lifecycle": lifecycle,
                "tick_stream_status": tick_status,
                "tick_quality_findings": tick_quality,
                "csv_count": len(files), "stable_csv_count": stable,
                "unstable_csv_count": unstable, "total_bytes": total_bytes,
                "eligibility": eligibility,
                "identity_issues": identity_issues,
                "eligibility_blockers": run_blockers.get(short_id, []),
                "analytical_eligibility": (
                    "DEGRADED" if tick_quality or run_findings else "UNASSESSED"
                ),
                "findings": run_findings,
            })
        # Catalogue heads with no current source counterpart are explicit
        # missing-source findings, not silently ignored historical rows.
        catalogue_path_keys = set(cat["heads"]) | {
            (str(o["run_id"]), str(o["relative_path"])) for o in cat["observations"]
        }
        for key in catalogue_path_keys:
            if key not in current_catalogue_keys:
                short_id = key[0].split("|", 2)[-1]
                row = {
                    "run_id": short_id,
                    "relative_path": key[1],
                    "classification": "MISSING_FROM_SOURCE",
                    "detail": "catalogue head has no current CSV path",
                }
                source_paths.append(row)
                classifications["MISSING_FROM_SOURCE"] += 1
                run_blockers.setdefault(short_id, []).append({
                    "source_path": key[1],
                    "classification": "MISSING_FROM_SOURCE",
                    "catalogue_evidence": {
                        "head": cat["heads"].get(key),
                        "observations": [
                            o for o in cat["observations"]
                            if (str(o["run_id"]), str(o["relative_path"])) == key
                        ],
                    },
                    "reason": "catalogue path has no current source CSV file",
                })
        for report in run_reports:
            if report["run_id"] in run_blockers and report["eligibility"] == "ELIGIBLE_FOR_OPERATOR_REVIEW":
                report["eligibility"] = "BLOCKED"
                report["eligibility_blockers"] = run_blockers[report["run_id"]]
        catalogue_hash_after = hash_file(db_path)
        return {
            "source_root": str(source), "archive_root": str(archive),
            "catalogue": str(db_path), "discovered_run_count": len(runs),
            "catalogue_sha256_before": catalogue_hash_before,
            "catalogue_sha256_after": catalogue_hash_after,
            "catalogue_changed_during_audit": catalogue_hash_before != catalogue_hash_after,
            "discovery_errors": discovery_errors,
            "runs": run_reports, "source_paths": source_paths,
            "revision_classifications": dict(sorted(classifications.items())),
            "archive": {
                "source_object_count": len(source_objects),
                "snapshot_object_count": len(snapshot_objects),
                "catalogue_referenced_object_count": len(source_objects) + len(snapshot_objects),
                "source_integrity_failure_count": len(source_archive_findings),
                "snapshot_integrity_failure_count": len(snapshot_archive_findings),
                "missing_corrupt_mismatched_count": len(archive_findings),
                "findings": archive_findings,
                "orphan_count": len(orphan_objects),
                "orphans": orphan_objects,
            },
            "limitations": [
                "No source or catalogue bytes were written.",
                "Catalogue-referenced objects outside LIVE/HFMarketsKE-Live2 were not audited.",
                "Stable source files are an observation, not proof that a RUNNING run is complete.",
                "Tick continuity is not inferred from sequence continuity or row counts.",
                "The source tree is not an atomic snapshot; only files observed by the bounded "
                "CSV inventory window are reported as changed, and non-CSV changes are not inferred.",
            ],
        }
    finally:
        db.rollback()
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--observation-window", type=float, default=0.25)
    args = parser.parse_args()
    if args.observation_window < 0:
        parser.error("--observation-window must be >= 0")
    try:
        report = audit(args)
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        print(f"AUDIT_BLOCKED: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if report["discovery_errors"] or any(
        run["eligibility"] == "BLOCKED" for run in report["runs"]
    ) else 0


if __name__ == "__main__":
    raise SystemExit(main())
