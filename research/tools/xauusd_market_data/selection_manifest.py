"""Exact, read-only catalogue resolution for bounded normalized-worker runs.

The manifest is an operator-reviewed input, not an admission override.  Every
CSV entry names the current source head and every JSON entry names one exact
catalogued snapshot object.  Resolution verifies catalogue identity, lifecycle,
archive bytes and the existing CSV/JSON validators before DuckDB is opened for
writing.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import catalogue_snapshot as csv_catalogue
import json_snapshot_storage as json_storage
import publish_snapshots as publisher
from collector_csv_contracts import EXPECTED_MODE, EXPECTED_SERVER, EXPECTED_SYMBOL
from source_admission import SourcePathKey, evaluate_source_path, read_source_path_state


MANIFEST_VERSION = 1
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)


class SelectionManifestError(ValueError):
    """The selection is malformed, stale, substituted or ineligible."""


@dataclass(frozen=True)
class ResolvedCsv:
    key: SourcePathKey
    object_id: str
    sha256: str
    original_size: int
    archive_path: str
    observation_id: int
    observation_count: int
    relationship: str


@dataclass(frozen=True)
class ResolvedJson:
    row: json_storage.SnapshotCatalogueRow


@dataclass(frozen=True)
class ResolvedSelection:
    csv: tuple[ResolvedCsv, ...]
    json: tuple[ResolvedJson, ...]

    @property
    def csv_keys(self) -> frozenset[SourcePathKey]:
        return frozenset(item.key for item in self.csv)

    @property
    def json_ids(self) -> frozenset[str]:
        return frozenset(item.row.snapshot_object_id for item in self.json)


def _sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or SHA256_RE.fullmatch(value) is None:
        raise SelectionManifestError(f"{label} must be a lowercase 64-character SHA-256")
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise SelectionManifestError(f"{label} must be non-empty text")
    return value


def _load(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as stream:
            value = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SelectionManifestError(f"cannot read selection manifest {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise SelectionManifestError("selection manifest root must be an object")
    if value.get("manifest_version") != MANIFEST_VERSION:
        raise SelectionManifestError(f"unsupported selection manifest version: {value.get('manifest_version')!r}")
    scope = value.get("scope")
    if scope != {
        "account_mode": EXPECTED_MODE,
        "server": EXPECTED_SERVER,
        "symbol": EXPECTED_SYMBOL,
    }:
        raise SelectionManifestError("selection scope must be exactly LIVE/HFMarketsKE-Live2/XAUUSD")
    csv = value.get("csv")
    json_objects = value.get("json")
    if not isinstance(csv, list) or not isinstance(json_objects, list) or not csv and not json_objects:
        raise SelectionManifestError("selection manifest must contain a non-empty CSV or JSON selection")
    return value


def _read_sqlite_rows(catalogue_path: Path, csv_entries: list[dict[str, Any]]) -> dict[tuple[str, str], sqlite3.Row]:
    path = Path(catalogue_path).expanduser()
    try:
        connection = sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=1.0)
    except OSError as exc:
        raise SelectionManifestError(f"cannot open SQLite catalogue read-only: {exc}") from exc
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        result: dict[tuple[str, str], sqlite3.Row] = {}
        for item in csv_entries:
            run_id = _text(item.get("run_id"), "CSV run_id")
            relative_path = _text(item.get("relative_path"), "CSV relative_path")
            rows = connection.execute(
                """
                SELECT r.run_id, r.account_mode, r.server, r.run_status,
                       h.head_sha256, h.head_source_object_id, h.head_size,
                       h.observation_count,
                       so.source_object_id, so.sha256, so.original_size,
                       so.archive_path, so.content_type
                FROM runs r
                JOIN source_path_heads h ON h.run_id=r.run_id
                                         AND h.relative_path=?
                JOIN source_objects so ON so.source_object_id=h.head_source_object_id
                WHERE r.run_id=?
                """,
                (relative_path, run_id),
            ).fetchall()
            if len(rows) != 1:
                raise SelectionManifestError(
                    f"CSV catalogue object is missing or ambiguous: {run_id}/{relative_path}"
                )
            result[(run_id, relative_path)] = rows[0]
        connection.execute("COMMIT")
        return result
    except SelectionManifestError:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    except sqlite3.Error as exc:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise SelectionManifestError(f"SQLite selection read failed: {exc}") from exc
    finally:
        connection.close()


def resolve_selection(
    manifest_path: Path,
    *,
    catalogue_path: Path,
    archive_root: Path,
) -> ResolvedSelection:
    """Resolve and fully verify one exact selection without opening DuckDB."""
    raw = _load(Path(manifest_path).expanduser())
    csv_entries = raw["csv"]
    json_entries = raw["json"]
    if any(not isinstance(item, dict) for item in (*csv_entries, *json_entries)):
        raise SelectionManifestError("CSV and JSON selections must contain objects")

    csv_ids: set[str] = set()
    csv_keys: set[tuple[str, str]] = set()
    for item in csv_entries:
        object_id = _sha(item.get("object_id"), "CSV object_id")
        if object_id in csv_ids:
            raise SelectionManifestError(f"duplicate CSV object_id: {object_id}")
        csv_ids.add(object_id)
        key = (_text(item.get("run_id"), "CSV run_id"), _text(item.get("relative_path"), "CSV relative_path"))
        if key in csv_keys:
            raise SelectionManifestError(f"duplicate CSV run/path: {key!r}")
        csv_keys.add(key)

    json_ids: set[str] = set()
    for item in json_entries:
        object_id = _sha(item.get("object_id"), "JSON object_id")
        if object_id in json_ids:
            raise SelectionManifestError(f"duplicate JSON object_id: {object_id}")
        json_ids.add(object_id)

    sqlite_rows = _read_sqlite_rows(Path(catalogue_path), csv_entries)
    resolved_csv: list[ResolvedCsv] = []
    for item in csv_entries:
        run_id = item["run_id"]
        relative_path = item["relative_path"]
        row = sqlite_rows[(run_id, relative_path)]
        if row["run_status"] != "STOPPED":
            raise SelectionManifestError(f"CSV run is not STOPPED: {run_id}")
        expected = (
            item["object_id"], run_id, relative_path, item["sha256"],
            item["original_size"], item["archive_path"], item["observation_id"],
            item["observation_count"],
        )
        actual = (
            row["source_object_id"], row["run_id"], relative_path, row["sha256"],
            row["original_size"], row["archive_path"], None, row["observation_count"],
        )
        if expected[:6] != actual[:6] or item["object_id"] != row["head_source_object_id"]:
            raise SelectionManifestError(f"CSV catalogue metadata mismatch: {run_id}/{relative_path}")
        key = SourcePathKey(item["source_namespace"], run_id, relative_path)
        bundle = csv_catalogue.build_path_snapshot(Path(catalogue_path), Path(archive_root), key)
        head = bundle.snapshot.head
        latest = bundle.snapshot.observations[-1]
        if (
            head.source_object_id != item["object_id"]
            or head.sha256 != item["sha256"]
            or head.original_size != item["original_size"]
            or head.observation_id != item["observation_id"]
            or head.observation_count != item["observation_count"]
            or latest.relationship != item["relationship"]
            or bundle.verified_tick_source.archive_relative_path != item["archive_path"]
        ):
            raise SelectionManifestError(f"CSV source head changed or metadata was substituted: {run_id}/{relative_path}")
        resolved_csv.append(ResolvedCsv(
            key, item["object_id"], item["sha256"], item["original_size"],
            item["archive_path"], item["observation_id"], item["observation_count"],
            item["relationship"],
        ))

    rows = json_storage.read_catalogued_snapshot_rows(
        Path(catalogue_path),
        snapshot_ids=[item["snapshot_id"] for item in json_entries],
    )
    by_id = {row.snapshot_object_id: row for row in rows}
    if set(by_id) != json_ids:
        raise SelectionManifestError("JSON selection contains an unknown or missing object_id")
    resolved_json: list[ResolvedJson] = []
    validator = publisher.load_schema_validator(publisher.DEFAULT_SCHEMA_PATH)
    for item in json_entries:
        row = by_id.get(item["object_id"])
        if row is None:
            raise SelectionManifestError(f"JSON object is not catalogued: {item['object_id']}")
        expected = (
            row.snapshot_object_id, row.snapshot_id, row.run_id, row.account_mode,
            row.server, row.sha256, row.original_size, row.archive_path,
            row.schema_version,
        )
        supplied = tuple(item.get(name) for name in (
            "object_id", "snapshot_id", "run_id", "account_mode", "server",
            "sha256", "original_size", "archive_path", "schema_version",
        ))
        if supplied != expected:
            raise SelectionManifestError(f"JSON catalogue metadata mismatch: {row.snapshot_id}")
        projection = json_storage.build_snapshot_projection(
            Path(archive_root), row, validate_schema=validator
        )
        if projection.parent.data_quality_status != "valid":
            raise SelectionManifestError(
                f"JSON snapshot is degraded/ineligible: {row.snapshot_id} "
                f"({projection.parent.data_quality_status})"
            )
        resolved_json.append(ResolvedJson(row))

    return ResolvedSelection(tuple(resolved_csv), tuple(resolved_json))


def validate_csv_admission_without_writes(
    selection: ResolvedSelection,
    db: Any,
    catalogue_path: Path,
    archive_root: Path,
) -> None:
    """Run the same source snapshot/state/admission decision logic read-only."""
    manifest_gate = False
    for item in selection.csv:
        state = read_source_path_state(db, item.key)
        if state.state == "QUARANTINED":
            raise SelectionManifestError(f"selected source is quarantined: {item.key}")
        bundle = csv_catalogue.build_path_snapshot(catalogue_path, archive_root, item.key, state.checkpoint)
        decision = evaluate_source_path(
            bundle.snapshot,
            state.checkpoint,
            exact_prefix_matches_checkpoint=bundle.exact_prefix_matches_checkpoint,
        )
        if decision.action.value in {"QUARANTINE", "BLOCKED", "REJECTED_SCOPE"}:
            raise SelectionManifestError(f"selected source is not admissible: {item.key}: {decision.reason_code}")
        if item.key.source_namespace.endswith("manifest-history-v1"):
            manifest_gate = decision.action.value in {"BASELINE", "APPEND", "NOOP"}
        if item.key.source_namespace.endswith("clock-samples-v1") and not manifest_gate:
            raise SelectionManifestError(f"selected clock source lacks an admitted manifest: {item.key}")
