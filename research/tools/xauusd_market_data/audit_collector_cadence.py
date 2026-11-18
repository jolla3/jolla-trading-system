#!/usr/bin/env python3
"""Read-only audit of archived HFM LIVE XAUUSD collector cadence and tick load.

The tool opens the SQLite archive catalogue in read-only/query-only mode,
verifies immutable source histories and gzip identities, and prints JSON to
stdout. It does not read active MT5 Common Files or create any output files.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from archive_catalogue import (
    read_verified_archived_csv,
    source_object_id,
)
from csv_records import read_csv_records


ACCOUNT_MODE = "LIVE"
SERVER = "HFMarketsKE-Live2"
SYMBOL = "XAUUSD"
COLLECTOR_NAME = "JollaGoldReadOnlyCollector"
SUPPORTED_COLLECTOR_VERSIONS = {"1.05", "1.06"}

METRIC_HEADERS = {
    "run_id",
    "poll_sequence",
    "symbol",
    "batch_sequence",
    "requested_from_msc",
    "requested_count",
    "cursor_initialized_before",
    "cursor_msc_before",
    "cursor_occurrences_before",
    "call_started_server_time_calculated",
    "call_finished_server_time_calculated",
    "call_started_gmt_time",
    "call_finished_gmt_time",
    "started_monotonic_us",
    "finished_monotonic_us",
    "duration_us",
    "returned_count",
    "copy_error",
    "api_status",
    "boundary_status",
    "batch_capped",
    "cursor_msc_after",
    "cursor_occurrences_after",
    "rows_persisted",
    "outcome",
}
TICK_HEADERS = {
    "symbol",
    "run_id",
    "batch_sequence",
    "tick_sequence",
    "tick_time_msc_server",
    "boundary_status",
    "copy_error",
    "batch_returned_count",
    "batch_fresh_count",
    "batch_capped",
}
METRIC_COLUMN_ORDER = (
    "run_id",
    "poll_sequence",
    "symbol",
    "batch_sequence",
    "requested_from_msc",
    "requested_count",
    "cursor_initialized_before",
    "cursor_msc_before",
    "cursor_occurrences_before",
    "call_started_server_time_calculated",
    "call_finished_server_time_calculated",
    "call_started_gmt_time",
    "call_finished_gmt_time",
    "started_monotonic_us",
    "finished_monotonic_us",
    "duration_us",
    "returned_count",
    "copy_error",
    "api_status",
    "boundary_status",
    "batch_capped",
    "cursor_msc_after",
    "cursor_occurrences_after",
    "rows_persisted",
    "outcome",
)
TICK_COLUMN_ORDER = (
    "symbol",
    "run_id",
    "batch_sequence",
    "tick_sequence",
    "tick_time_server",
    "tick_time_msc_server",
    "receive_server_time_calculated",
    "last_quote_server_time",
    "receive_gmt_time",
    "receive_local_time",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "clock_quality",
    "tick_age_calculated_server_ms",
    "flags",
    "bid",
    "ask",
    "last",
    "volume",
    "volume_real",
    "boundary_status",
    "copy_error",
    "batch_returned_count",
    "batch_fresh_count",
    "batch_capped",
)

EVENT_COLUMN_ORDER = (
    "capture_server_time_calculated",
    "last_quote_server_time",
    "capture_gmt_time",
    "capture_local_time",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "clock_quality",
    "poll_sequence",
    "code",
    "symbol",
    "detail",
    "run_id",
    "batch_sequence",
    "interval_start_msc",
    "interval_end_msc",
)
TICK_EVENT_QUALITY_CODES = {
    "COPY_TICKS_EMPTY_WITH_ERROR",
    "COPY_TICKS_ERROR",
    "COPY_TICKS_PARTIAL_ERROR",
    "CURSOR_BOUNDARY_MISMATCH",
    "CURSOR_OVERLAP_MISMATCH",
    "INVALID_TICK_TIME",
    "NON_MONOTONIC_TICK_BATCH",
    "NO_TICK_ANCHOR",
    "OUT_OF_ORDER_TICK",
    "SYMBOL_INFO_TICK_FAILED",
    "SYMBOL_NOT_IN_MARKET_WATCH",
    "TICK_BATCH_PERSISTENCE_FAILED",
    "TICK_CHUNK_OPEN_FAILED",
    "TICK_CURSOR_PAUSED_COPY_ERROR",
    "TICK_CURSOR_PAUSED_UNVERIFIED",
    "TICK_CURSOR_STALLED",
    "TICK_HEADER_WRITE_FAILED",
    "TICK_INTERVAL_QUALITY_DEGRADED",
    "TICK_POLL_METRIC_HEADER_FAILED",
    "TICK_ROW_WRITE_FAILED",
}

METRIC_API_STATUSES = {"OK", "PARTIAL_ERROR", "ERROR", "EMPTY", "EMPTY_ERROR"}
METRIC_BOUNDARY_STATUSES = {"NOT_APPLICABLE", "INITIAL_WINDOW", "VERIFIED", "UNVERIFIED"}
METRIC_OUTCOMES = {
    "API_ERROR",
    "NO_NEW_TICKS",
    "EMPTY_WITH_ERROR",
    "CAP_CONTINUE",
    "CAP_NO_PROGRESS_PAUSED",
    "PERSISTENCE_FAILED",
    "PARTIAL_API_ERROR_PAUSED",
    "UNVERIFIED_PAUSED",
    "OK",
}
PAUSE_OUTCOMES = {
    "CAP_NO_PROGRESS_PAUSED",
    "PERSISTENCE_FAILED",
    "PARTIAL_API_ERROR_PAUSED",
    "UNVERIFIED_PAUSED",
}
UNRESOLVED_TERMINAL_OUTCOMES = PAUSE_OUTCOMES | {
    "API_ERROR",
    "EMPTY_WITH_ERROR",
    "CAP_CONTINUE",
}
TICK_PATH_RE = re.compile(r"ticks_XAUUSD_[0-9]{8}_[0-9]{2}\.csv\Z", re.ASCII)


class CadenceAuditError(RuntimeError):
    """The requested cadence evidence is incomplete or cannot be trusted."""


class CadenceAuditExcluded(RuntimeError):
    """A run is outside the collector contract and is not a cadence candidate."""


@dataclass(frozen=True)
class SourceObject:
    source_object_id: str
    run_id: str
    relative_path: str
    sha256: str
    original_size: int
    archive_path: str
    header_fingerprint: str | None
    record_count: int | None


@dataclass(frozen=True)
class SourceObservation:
    observation_id: int
    sha256: str
    size: int
    relationship: str
    previous_sha256: str | None
    source_object_id: str | None
    object: SourceObject | None


@dataclass(frozen=True)
class SourceHistory:
    relative_path: str
    head_sha256: str
    head_size: int
    head_source_object_id: str
    observation_count: int
    observations: tuple[SourceObservation, ...]


@dataclass(frozen=True)
class RunSnapshot:
    run_id: str
    account_mode: str
    server: str
    broker_company: str
    collector_version: str
    catalogue_run_status: str
    histories: dict[str, SourceHistory]


def _open_readonly_catalogue(path: Path) -> sqlite3.Connection:
    path = path.expanduser()
    if path.is_symlink() or not path.is_file():
        raise CadenceAuditError("catalogue must be an existing regular non-symlink file")
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=2.0)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    connection.execute("BEGIN")
    return connection


def _required_schema(connection: sqlite3.Connection) -> None:
    required = {
        "runs": {
            "run_id", "account_mode", "server", "broker_company",
            "collector_version", "run_status",
        },
        "source_path_heads": {
            "run_id", "relative_path", "head_sha256", "head_source_object_id",
            "head_size", "observation_count",
        },
        "source_file_observations": {
            "id", "run_id", "relative_path", "observed_sha256", "observed_size",
            "relationship", "previous_sha256", "source_object_id",
        },
        "source_objects": {
            "source_object_id", "run_id", "relative_path", "sha256",
            "original_size", "archive_path", "header_fingerprint", "record_count",
        },
    }
    for table, columns in required.items():
        rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
        actual = {row["name"] for row in rows}
        if not rows or not columns.issubset(actual):
            missing = sorted(columns - actual)
            raise CadenceAuditError(f"catalogue schema missing {table} columns: {missing}")


def _snapshot_catalogue(path: Path) -> list[RunSnapshot]:
    connection = _open_readonly_catalogue(path)
    snapshots: list[RunSnapshot] = []
    try:
        _required_schema(connection)
        runs = connection.execute(
            """
            SELECT run_id, account_mode, server, broker_company,
                   collector_version, run_status
            FROM runs
            WHERE account_mode=? AND server=?
            ORDER BY run_id
            """,
            (ACCOUNT_MODE, SERVER),
        ).fetchall()

        for run in runs:
            run_id = str(run["run_id"])
            heads = connection.execute(
                """
                SELECT relative_path, head_sha256, head_source_object_id,
                       head_size, observation_count
                FROM source_path_heads
                WHERE run_id=?
                ORDER BY relative_path
                """,
                (run_id,),
            ).fetchall()
            histories: dict[str, SourceHistory] = {}
            for head in heads:
                relative_path = str(head["relative_path"])
                rows = connection.execute(
                    """
                    SELECT
                        o.id AS observation_id,
                        o.observed_sha256 AS sha256,
                        o.observed_size AS size,
                        o.relationship AS relationship,
                        o.previous_sha256 AS previous_sha256,
                        o.source_object_id AS source_object_id,
                        s.source_object_id AS soid,
                        s.run_id AS object_run_id,
                        s.relative_path AS object_relative_path,
                        s.sha256 AS object_sha256,
                        s.original_size AS object_original_size,
                        s.archive_path AS archive_path,
                        s.header_fingerprint AS header_fingerprint,
                        s.record_count AS record_count
                    FROM source_file_observations AS o
                    LEFT JOIN source_objects AS s
                      ON s.source_object_id=o.source_object_id
                    WHERE o.run_id=? AND o.relative_path=?
                    ORDER BY o.id
                    """,
                    (run_id, relative_path),
                ).fetchall()
                observations: list[SourceObservation] = []
                for row in rows:
                    obj = None
                    if row["soid"] is not None:
                        obj = SourceObject(
                            source_object_id=str(row["soid"]),
                            run_id=str(row["object_run_id"]),
                            relative_path=str(row["object_relative_path"]),
                            sha256=str(row["object_sha256"]),
                            original_size=int(row["object_original_size"]),
                            archive_path=str(row["archive_path"]),
                            header_fingerprint=(
                                None if row["header_fingerprint"] is None
                                else str(row["header_fingerprint"])
                            ),
                            record_count=(
                                None if row["record_count"] is None
                                else int(row["record_count"])
                            ),
                        )
                    observations.append(
                        SourceObservation(
                            observation_id=int(row["observation_id"]),
                            sha256=str(row["sha256"]),
                            size=int(row["size"]),
                            relationship=str(row["relationship"]),
                            previous_sha256=(
                                None if row["previous_sha256"] is None
                                else str(row["previous_sha256"])
                            ),
                            source_object_id=(
                                None if row["source_object_id"] is None
                                else str(row["source_object_id"])
                            ),
                            object=obj,
                        )
                    )
                histories[relative_path] = SourceHistory(
                    relative_path=relative_path,
                    head_sha256=str(head["head_sha256"]),
                    head_size=int(head["head_size"]),
                    head_source_object_id=(
                        "" if head["head_source_object_id"] is None
                        else str(head["head_source_object_id"])
                    ),
                    observation_count=int(head["observation_count"]),
                    observations=tuple(observations),
                )
            snapshots.append(
                RunSnapshot(
                    run_id=run_id,
                    account_mode=str(run["account_mode"]),
                    server=str(run["server"]),
                    broker_company=str(run["broker_company"] or ""),
                    collector_version=str(run["collector_version"] or ""),
                    catalogue_run_status=str(run["run_status"] or ""),
                    histories=histories,
                )
            )
        connection.commit()
    finally:
        connection.close()
    return snapshots


def _parse_csv_bytes(data: bytes, label: str) -> tuple[list[str], list[dict[str, str]]]:
    try:
        decoded = data.decode("utf-8-sig", errors="strict")
        headers, iterator = read_csv_records(io.StringIO(decoded, newline=""))
        records = list(iterator)
    except (UnicodeDecodeError, ValueError, csv.Error) as exc:
        raise CadenceAuditError(f"{label}: strict UTF-8/CSV parse failed: {exc}") from exc

    if not headers:
        raise CadenceAuditError(f"{label}: missing CSV header")
    if len(headers) != len(set(headers)):
        raise CadenceAuditError(f"{label}: duplicate CSV header names")
    result: list[dict[str, str]] = []
    for record in records:
        if not record.is_well_formed:
            raise CadenceAuditError(
                f"{label}: malformed logical record {record.data_record_ordinal}"
            )
        result.append({str(key): str(value) for key, value in record.items()})
    return list(headers), result


def _verify_history(
    history: SourceHistory | None,
    *,
    run_id: str,
    relative_path: str,
    archive_root: Path,
) -> tuple[bytes, str, int]:
    if history is None:
        raise CadenceAuditError(f"{run_id}/{relative_path}: source path head is missing")
    if not history.head_source_object_id:
        raise CadenceAuditError(f"{run_id}/{relative_path}: head source-object ID is missing")
    if history.observation_count != len(history.observations) or not history.observations:
        raise CadenceAuditError(
            f"{run_id}/{relative_path}: observation count/history mismatch "
            f"({history.observation_count}/{len(history.observations)})"
        )

    previous_data: bytes | None = None
    previous_sha: str | None = None
    verified_objects = 0
    final_data = b""
    final_header = ""

    for index, observation in enumerate(history.observations):
        obj = observation.object
        if obj is None:
            raise CadenceAuditError(
                f"{run_id}/{relative_path}: observation {observation.observation_id} "
                "has no source_objects row"
            )
        if (
            obj.source_object_id != observation.source_object_id
            or obj.run_id != run_id
            or obj.relative_path != relative_path
            or obj.sha256 != observation.sha256
            or obj.original_size != observation.size
            or obj.source_object_id != source_object_id(run_id, relative_path, observation.sha256)
        ):
            raise CadenceAuditError(
                f"{run_id}/{relative_path}: source-object identity mismatch at "
                f"observation {observation.observation_id}"
            )

        if index == 0:
            if observation.relationship != "FIRST_SEEN" or observation.previous_sha256 is not None:
                raise CadenceAuditError(
                    f"{run_id}/{relative_path}: history does not begin with FIRST_SEEN"
                )
        else:
            if observation.relationship != "APPEND_ONLY":
                raise CadenceAuditError(
                    f"{run_id}/{relative_path}: unsupported history transition "
                    f"{observation.relationship}"
                )
            if observation.previous_sha256 != previous_sha:
                raise CadenceAuditError(
                    f"{run_id}/{relative_path}: previous_sha256 chain mismatch"
                )
            if previous_data is None or observation.size <= len(previous_data):
                raise CadenceAuditError(
                    f"{run_id}/{relative_path}: append revision did not grow"
                )

        try:
            data, computed_header = read_verified_archived_csv(
                archive_root,
                obj.archive_path,
                obj.sha256,
                obj.original_size,
            )
        except Exception as exc:
            raise CadenceAuditError(
                f"{run_id}/{relative_path}: archive verification failed for "
                f"{obj.archive_path}: {exc}"
            ) from exc

        if obj.header_fingerprint is None or obj.header_fingerprint != computed_header:
            raise CadenceAuditError(
                f"{run_id}/{relative_path}: missing or mismatched stored header fingerprint"
            )
        if obj.record_count is None:
            raise CadenceAuditError(
                f"{run_id}/{relative_path}: stored logical record count is missing"
            )
        _headers, parsed = _parse_csv_bytes(data, f"{run_id}/{relative_path}")
        if len(parsed) != obj.record_count:
            raise CadenceAuditError(
                f"{run_id}/{relative_path}: record_count mismatch "
                f"({len(parsed)}/{obj.record_count})"
            )
        if previous_data is not None and not data.startswith(previous_data):
            raise CadenceAuditError(
                f"{run_id}/{relative_path}: APPEND_ONLY bytes are not an exact prefix extension"
            )

        previous_data = data
        previous_sha = observation.sha256
        final_data = data
        final_header = computed_header
        verified_objects += 1

    last = history.observations[-1]
    if (
        last.sha256 != history.head_sha256
        or last.size != history.head_size
        or last.source_object_id != history.head_source_object_id
    ):
        raise CadenceAuditError(f"{run_id}/{relative_path}: source_path_heads disagrees with history")
    return final_data, final_header, verified_objects


def _parse_manifest(
    data: bytes,
    *,
    snapshot: RunSnapshot,
) -> dict[str, str]:
    headers, rows = _parse_csv_bytes(data, f"{snapshot.run_id}/manifest.csv")
    if not {"field", "value"}.issubset(headers):
        raise CadenceAuditError(f"{snapshot.run_id}: manifest.csv schema mismatch")
    values: dict[str, str] = {}
    run_status_history: list[str] = []
    for row in rows:
        key = row["field"]
        value = row["value"]
        if not key:
            raise CadenceAuditError(f"{snapshot.run_id}: manifest has empty field name")
        if key == "run_status":
            run_status_history.append(value)
        if key in values and key != "run_status" and values[key] != value:
            raise CadenceAuditError(f"{snapshot.run_id}: conflicting duplicate manifest field {key}")
        values[key] = value

    expected_short_id = snapshot.run_id.split("|", 2)[-1]
    if values.get("run_id") != expected_short_id:
        raise CadenceAuditError(f"{snapshot.run_id}: manifest run_id mismatch")
    if values.get("account_mode") != ACCOUNT_MODE or values.get("server") != SERVER:
        raise CadenceAuditError(f"{snapshot.run_id}: manifest account/server scope mismatch")
    company = values.get("broker_company", "")
    if "HFM" not in company.upper() or "HFM" not in snapshot.broker_company.upper():
        raise CadenceAuditError(f"{snapshot.run_id}: HFM company identity is not verified")
    symbols = [part.strip() for part in values.get("configured_symbols", "").split(",") if part.strip()]
    if symbols != [SYMBOL]:
        raise CadenceAuditExcluded(
            f"configured_symbols is not exactly {SYMBOL}: {symbols or 'missing'}"
        )
    if values.get("collector_name") != COLLECTOR_NAME:
        raise CadenceAuditExcluded(
            f"collector identity is outside the supported contract: {values.get('collector_name')!r}"
        )
    if values.get("collector_version") not in SUPPORTED_COLLECTOR_VERSIONS:
        raise CadenceAuditExcluded(
            f"collector version is outside the supported contract: {values.get('collector_version')!r}"
        )
    if snapshot.collector_version and snapshot.collector_version != values["collector_version"]:
        raise CadenceAuditError(f"{snapshot.run_id}: catalogue/manifest collector version mismatch")

    for key in ("timer_milliseconds", "max_ticks_per_poll", "initial_tick_lookback_minutes"):
        try:
            parsed = int(values[key])
        except (KeyError, ValueError) as exc:
            raise CadenceAuditError(f"{snapshot.run_id}: invalid manifest field {key}") from exc
        if parsed <= 0:
            raise CadenceAuditError(f"{snapshot.run_id}: non-positive manifest field {key}")
        values[key] = str(parsed)
    if not 100 <= int(values["timer_milliseconds"]) <= 10000:
        raise CadenceAuditError(f"{snapshot.run_id}: timer input outside collector contract")
    if not 100 <= int(values["max_ticks_per_poll"]) <= 100000:
        raise CadenceAuditError(f"{snapshot.run_id}: tick cap outside collector contract")
    if not 1 <= int(values["initial_tick_lookback_minutes"]) <= 240:
        raise CadenceAuditError(f"{snapshot.run_id}: initial lookback outside collector contract")
    expected_status_history = (
        ["STARTING", "RUNNING", "STOPPED"]
        if values.get("run_status") == "STOPPED"
        else ["STARTING", "RUNNING"]
    )
    if run_status_history != expected_status_history:
        raise CadenceAuditError(
            f"{snapshot.run_id}: invalid collector run_status history "
            f"{run_status_history!r}; expected={expected_status_history!r}"
        )
    return values


def _int_field(row: dict[str, str], field: str, label: str) -> int:
    try:
        value = row[field]
    except KeyError as exc:
        raise CadenceAuditError(f"{label}: missing integer field {field}") from exc
    if not re.fullmatch(r"-?[0-9]+", value, flags=re.ASCII):
        raise CadenceAuditError(f"{label}: non-ASCII-decimal integer field {field}")
    return int(value)


def _bool_field(row: dict[str, str], field: str, label: str) -> bool:
    value = row.get(field, "").lower()
    if value not in {"true", "false"}:
        raise CadenceAuditError(f"{label}: invalid boolean field {field}")
    return value == "true"


def _parse_event_log(
    data: bytes,
    *,
    run_id: str,
    manifest_run_id: str,
    run_status: str,
    final_poll_count: int | None,
) -> dict[str, Any]:
    headers, rows = _parse_csv_bytes(data, f"{run_id}/events.csv")
    if headers != list(EVENT_COLUMN_ORDER):
        raise CadenceAuditError(
            f"{run_id}: events.csv does not match the exact ordered header supported by v1.05/v1.06; "
            f"expected={list(EVENT_COLUMN_ORDER)!r}, actual={headers!r}"
        )

    code_counts: Counter[str] = Counter()
    quality_events: list[dict[str, Any]] = []
    tick_stream_status_events: list[dict[str, Any]] = []
    timer_lag_events: list[dict[str, Any]] = []
    inverted_interval_events: list[dict[str, Any]] = []
    stop_events: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        label = f"{run_id}/events.csv logical record {index}"
        if row["run_id"] != manifest_run_id:
            raise CadenceAuditError(f"{label}: run_id identity mismatch")
        code = row["code"]
        if not code or code != code.strip():
            raise CadenceAuditError(f"{label}: empty/non-canonical event code")
        poll_sequence = _int_field(row, "poll_sequence", label)
        batch_sequence = _int_field(row, "batch_sequence", label)
        interval_start = _int_field(row, "interval_start_msc", label)
        interval_end = _int_field(row, "interval_end_msc", label)
        if min(poll_sequence, batch_sequence, interval_start, interval_end) < 0:
            raise CadenceAuditError(f"{label}: negative event sequence/interval field")
        if interval_start and interval_end and interval_end < interval_start:
            inverted_interval_events.append({
                "code": code,
                "poll_sequence": poll_sequence,
                "batch_sequence": batch_sequence,
                "interval_start_msc": interval_start,
                "interval_end_msc": interval_end,
            })
        code_counts[code] += 1
        item = {
            "code": code,
            "poll_sequence": poll_sequence,
            "symbol": row["symbol"],
            "detail": row["detail"],
            "batch_sequence": batch_sequence,
            "interval_start_msc": interval_start,
            "interval_end_msc": interval_end,
        }
        if code in TICK_EVENT_QUALITY_CODES:
            quality_events.append(item)
        if code == "TICK_STREAM_STATUS":
            if row["symbol"] != SYMBOL:
                raise CadenceAuditError(
                    f"{label}: tick-stream status event has unexpected symbol {row['symbol']!r}"
                )
            if not re.match(r"^from=[A-Z_]+ to=[A-Z_]+ reason=", row["detail"]):
                raise CadenceAuditError(f"{label}: malformed tick-stream status transition")
            tick_stream_status_events.append(item)
        if code == "TIMER_LAG":
            timer_lag_events.append(item)
        if code == "COLLECTOR_STOPPED":
            stop_events.append(item)

    if not rows:
        raise CadenceAuditError(f"{run_id}: events.csv has no records")
    if run_status == "STOPPED":
        if len(stop_events) != 1:
            raise CadenceAuditError(
                f"{run_id}: expected exactly one COLLECTOR_STOPPED event, found {len(stop_events)}"
            )
        if final_poll_count is None or stop_events[0]["poll_sequence"] != final_poll_count:
            raise CadenceAuditError(
                f"{run_id}: COLLECTOR_STOPPED event poll_sequence does not match final poll_count"
            )
    elif stop_events:
        raise CadenceAuditError(f"{run_id}: RUNNING capture contains a COLLECTOR_STOPPED event")

    return {
        "record_count": len(rows),
        "event_code_counts": dict(sorted(code_counts.items())),
        "timer_lag_event_count": len(timer_lag_events),
        "timer_lag_events": timer_lag_events,
        "inverted_interval_event_count": len(inverted_interval_events),
        "inverted_interval_events": inverted_interval_events,
        "tick_quality_event_count": len(quality_events),
        "tick_quality_events": quality_events,
        "tick_stream_status_event_count": len(tick_stream_status_events),
        "tick_stream_status_events": tick_stream_status_events,
        "collector_stopped_event_verified": (
            run_status == "STOPPED"
            and len(stop_events) == 1
            and stop_events[0]["poll_sequence"] == final_poll_count
        ),
    }



def _parse_tick_stream_lifecycle(
    events: dict[str, Any],
    manifest: dict[str, str],
    *,
    run_status: str,
) -> dict[str, Any]:
    version = manifest.get("collector_version", "")
    status_events = events["tick_stream_status_events"]

    # v1.05 did not emit explicit state transitions. Derive only terminal states
    # from the legacy quality events and make the weaker evidence source explicit.
    if version == "1.05":
        legacy_mapping = {
            "TICK_CURSOR_PAUSED_COPY_ERROR": "STALLED_COPY_ERROR",
            "TICK_CURSOR_PAUSED_UNVERIFIED": "STALLED_UNVERIFIED",
            "TICK_BATCH_PERSISTENCE_FAILED": "STALLED_PERSISTENCE",
            "TICK_CURSOR_STALLED": "STALLED_CAP_NO_PROGRESS",
        }
        final_status = "NOT_RECORDED_BY_V1_05"
        for item in events["tick_quality_events"]:
            mapped = legacy_mapping.get(item["code"])
            if mapped:
                final_status = mapped
        return {
            "contract_version": version,
            "status_source": "LEGACY_TERMINAL_EVENTS",
            "initial_status": None,
            "final_status": final_status,
            "final_manifest_status": None,
            "transitions": [],
        }

    if version != "1.06":
        raise CadenceAuditError(
            f"unsupported collector version for tick-stream lifecycle: {version!r}"
        )
    if not status_events:
        raise CadenceAuditError(
            f"{manifest.get('run_id')}: v1.06 events.csv has no TICK_STREAM_STATUS transitions"
        )

    allowed = {
        "NOT_STARTED",
        "INITIALIZING",
        "ACTIVE",
        "RETRYING_SYMBOL_INFO_ERROR",
        "RETRYING_COPY_ERROR",
        "STALLED_PERSISTENCE",
        "STALLED_COPY_ERROR",
        "STALLED_UNVERIFIED",
        "STALLED_CAP_NO_PROGRESS",
    }
    transitions: list[dict[str, Any]] = []
    previous: str | None = None
    for item in status_events:
        match = re.match(r"^from=([A-Z_]+) to=([A-Z_]+) reason=", item["detail"])
        if match is None:
            raise CadenceAuditError("tick-stream status transition could not be parsed")
        from_status, to_status = match.groups()
        if from_status not in allowed or to_status not in allowed:
            raise CadenceAuditError("tick-stream status contains an unknown lifecycle value")
        if previous is not None and from_status != previous:
            raise CadenceAuditError("tick-stream status transition chain is discontinuous")
        previous = to_status
        transitions.append({
            "poll_sequence": item["poll_sequence"],
            "symbol": item["symbol"],
            "from_status": from_status,
            "to_status": to_status,
            "detail": item["detail"],
        })

    if transitions[0]["from_status"] != "NOT_STARTED" or transitions[0]["to_status"] != "INITIALIZING":
        raise CadenceAuditError("v1.06 tick-stream lifecycle does not begin at NOT_STARTED → INITIALIZING")
    poll_sequences = [item["poll_sequence"] for item in transitions]
    if any(current < previous for previous, current in zip(poll_sequences, poll_sequences[1:])):
        raise CadenceAuditError("v1.06 tick-stream transition poll sequence moves backwards")

    prefix = f"tick_stream_state_{SYMBOL}_"
    history: list[tuple[int, str]] = []
    for key, value in manifest.items():
        if not key.startswith(prefix):
            continue
        suffix = key[len(prefix):]
        if not suffix.isascii() or not suffix.isdigit() or int(suffix) <= 0:
            raise CadenceAuditError(f"invalid tick-stream state manifest key {key!r}")
        history.append((int(suffix), value))
    history.sort()

    expected_sequences = list(range(1, len(transitions) + 1))
    if [sequence for sequence, _status in history] != expected_sequences:
        raise CadenceAuditError("tick-stream manifest transition sequence is incomplete")
    if [status for _sequence, status in history] != [
        item["to_status"] for item in transitions
    ]:
        raise CadenceAuditError("tick-stream manifest state history disagrees with events.csv")

    final_status = transitions[-1]["to_status"]
    final_manifest_status = manifest.get(f"tick_stream_final_status_{SYMBOL}")
    if run_status == "STOPPED":
        if final_manifest_status != final_status:
            raise CadenceAuditError(
                "STOPPED v1.06 manifest final tick-stream status disagrees with event history"
            )
        stalled_flag = manifest.get(f"tick_stream_final_cursor_stalled_{SYMBOL}")
        expected_stalled = final_status.startswith("STALLED_")
        if stalled_flag not in {"true", "false"} or (stalled_flag == "true") != expected_stalled:
            raise CadenceAuditError(
                "STOPPED v1.06 cursor-stalled flag disagrees with final tick-stream status"
            )
    elif final_manifest_status is not None:
        raise CadenceAuditError(
            "RUNNING v1.06 manifest unexpectedly contains a final tick-stream status"
        )

    return {
        "contract_version": version,
        "status_source": "EXPLICIT_EVENT_AND_MANIFEST_HISTORY",
        "initial_status": transitions[0]["to_status"],
        "final_status": final_status,
        "final_manifest_status": final_manifest_status,
        "transitions": transitions,
    }


def _quantiles(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "min": None, "p50": None, "p90": None, "p95": None, "p99": None, "max": None}
    ordered = sorted(values)

    def q(p: float) -> float:
        index = max(0, math.ceil(p * len(ordered)) - 1)
        return float(ordered[index])

    return {
        "count": len(ordered),
        "min": float(ordered[0]),
        "p50": q(0.50),
        "p90": q(0.90),
        "p95": q(0.95),
        "p99": q(0.99),
        "max": float(ordered[-1]),
    }


def _parse_poll_metrics(
    data: bytes,
    *,
    run_id: str,
    manifest_run_id: str,
    requested_count: int,
    configured_period_ms: int,
) -> dict[str, Any]:
    headers, rows = _parse_csv_bytes(data, f"{run_id}/tick_poll_metrics.csv")
    if headers != list(METRIC_COLUMN_ORDER):
        raise CadenceAuditError(
            f"{run_id}: tick_poll_metrics.csv does not match the exact ordered header supported by v1.05/v1.06; "
            f"expected={list(METRIC_COLUMN_ORDER)!r}, actual={headers!r}"
        )

    parsed: list[dict[str, Any]] = []
    previous_sequence = 0
    previous_started = -1
    gaps: list[dict[str, int]] = []
    missing_prefix_count = 0
    intervals_ms: list[float] = []
    durations_ms: list[float] = []
    persisted_counts: list[int] = []
    outcomes: Counter[str] = Counter()
    api_statuses: Counter[str] = Counter()
    boundary_statuses: Counter[str] = Counter()
    startup_rows = steady_rows = returned_rows = 0
    cap_hits = 0
    error_polls = 0
    pause_count = 0
    persisted_by_batch: Counter[int] = Counter()
    nonempty_batch_sequences: set[int] = set()

    for index, row in enumerate(rows, start=1):
        label = f"{run_id}/tick_poll_metrics.csv logical record {index}"
        if row["run_id"] != manifest_run_id or row["symbol"] != SYMBOL:
            raise CadenceAuditError(f"{label}: run_id/symbol identity mismatch")

        poll_sequence = _int_field(row, "poll_sequence", label)
        batch_sequence = _int_field(row, "batch_sequence", label)
        requested_from = _int_field(row, "requested_from_msc", label)
        requested = _int_field(row, "requested_count", label)
        started = _int_field(row, "started_monotonic_us", label)
        finished = _int_field(row, "finished_monotonic_us", label)
        duration = _int_field(row, "duration_us", label)
        returned = _int_field(row, "returned_count", label)
        copy_error = _int_field(row, "copy_error", label)
        rows_persisted = _int_field(row, "rows_persisted", label)
        cursor_before = _int_field(row, "cursor_msc_before", label)
        occurrences_before = _int_field(row, "cursor_occurrences_before", label)
        cursor_after = _int_field(row, "cursor_msc_after", label)
        occurrences_after = _int_field(row, "cursor_occurrences_after", label)
        cursor_initialized = _bool_field(row, "cursor_initialized_before", label)
        capped = _bool_field(row, "batch_capped", label)

        if poll_sequence <= previous_sequence:
            raise CadenceAuditError(f"{label}: poll_sequence is not strictly increasing")
        if not previous_sequence and poll_sequence > 1:
            missing_prefix_count = poll_sequence - 1
            gaps.append({
                "after_poll_sequence": 0,
                "before_poll_sequence": poll_sequence,
                "missing_count": missing_prefix_count,
            })
        if previous_sequence:
            delta_sequence = poll_sequence - previous_sequence
            if delta_sequence > 1:
                gaps.append({
                    "after_poll_sequence": previous_sequence,
                    "before_poll_sequence": poll_sequence,
                    "missing_count": delta_sequence - 1,
                })
                # Do not use this span as a normal adjacent-poll interval.
            else:
                intervals_ms.append((started - previous_started) / 1000.0)
        if started < 0 or finished < started or duration != finished - started:
            raise CadenceAuditError(f"{label}: invalid monotonic duration")
        if started <= previous_started:
            if previous_started >= 0:
                raise CadenceAuditError(f"{label}: monotonic start time did not increase")
        if requested != requested_count:
            raise CadenceAuditError(f"{label}: requested_count differs from manifest cap")
        if requested_from < 0 or batch_sequence < 0 or rows_persisted < 0:
            raise CadenceAuditError(f"{label}: negative cursor/batch/persisted value")
        if returned < -1 or rows_persisted > max(returned, 0):
            raise CadenceAuditError(f"{label}: returned/persisted row accounting is invalid")
        if duration < 0:
            raise CadenceAuditError(f"{label}: negative CopyTicks duration")
        if row["api_status"] not in METRIC_API_STATUSES:
            raise CadenceAuditError(f"{label}: unknown api_status {row['api_status']!r}")
        if row["boundary_status"] not in METRIC_BOUNDARY_STATUSES:
            raise CadenceAuditError(f"{label}: unknown boundary_status {row['boundary_status']!r}")
        if row["outcome"] not in METRIC_OUTCOMES:
            raise CadenceAuditError(f"{label}: unknown outcome {row['outcome']!r}")
        if returned >= 0 and capped != (returned >= requested):
            raise CadenceAuditError(f"{label}: batch_capped disagrees with returned/requested count")

        previous_sequence = poll_sequence
        previous_started = started
        outcomes[row["outcome"]] += 1
        api_statuses[row["api_status"]] += 1
        boundary_statuses[row["boundary_status"]] += 1
        durations_ms.append(duration / 1000.0)
        persisted_counts.append(rows_persisted)
        returned_rows += max(returned, 0)
        if cursor_initialized:
            steady_rows += rows_persisted
        else:
            startup_rows += rows_persisted
        if rows_persisted:
            if batch_sequence <= 0 or batch_sequence in nonempty_batch_sequences:
                raise CadenceAuditError(f"{label}: invalid/reused non-empty batch_sequence")
            nonempty_batch_sequences.add(batch_sequence)
            persisted_by_batch[batch_sequence] += rows_persisted
        cap_hits += int(capped)
        error_polls += int(copy_error != 0)
        pause_count += int(row["outcome"] in PAUSE_OUTCOMES)
        parsed.append({
            "poll_sequence": poll_sequence,
            "batch_sequence": batch_sequence,
            "started_monotonic_us": started,
            "finished_monotonic_us": finished,
            "duration_us": duration,
            "returned_count": returned,
            "rows_persisted": rows_persisted,
            "cursor_initialized_before": cursor_initialized,
            "batch_capped": capped,
            "copy_error": copy_error,
            "boundary_status": row["boundary_status"],
            "outcome": row["outcome"],
            "cursor_msc_before": cursor_before,
            "cursor_occurrences_before": occurrences_before,
            "cursor_msc_after": cursor_after,
            "cursor_occurrences_after": occurrences_after,
        })

    if not parsed:
        raise CadenceAuditError(f"{run_id}: tick_poll_metrics.csv has no data records")

    total_span_seconds = (
        parsed[-1]["finished_monotonic_us"] - parsed[0]["started_monotonic_us"]
    ) / 1_000_000.0
    configured_excess_count = sum(value > configured_period_ms for value in intervals_ms)
    terminal_pause = parsed[-1]["outcome"] in PAUSE_OUTCOMES
    terminal_outcome_unresolved = (
        parsed[-1]["outcome"] in UNRESOLVED_TERMINAL_OUTCOMES
    )
    initial_cursor_state_verified = not parsed[0]["cursor_initialized_before"]

    return {
        "record_count": len(parsed),
        "first_poll_sequence": parsed[0]["poll_sequence"],
        "last_poll_sequence": parsed[-1]["poll_sequence"],
        "poll_sequence_gaps": gaps,
        "missing_poll_sequence_count": sum(gap["missing_count"] for gap in gaps),
        "missing_poll_sequence_prefix_count": missing_prefix_count,
        "adjacent_start_to_start_interval_ms": _quantiles(intervals_ms),
        "intervals_above_configured_period_count": configured_excess_count,
        "configured_period_ms": configured_period_ms,
        "copyticks_duration_ms": _quantiles(durations_ms),
        "rows_persisted_per_poll": _quantiles([float(value) for value in persisted_counts]),
        "returned_count_total_including_cursor_overlap": returned_rows,
        "rows_persisted_total": startup_rows + steady_rows,
        "rows_persisted_by_batch_sequence": {
            str(key): value for key, value in sorted(persisted_by_batch.items())
        },
        "startup_rows_persisted": startup_rows,
        "steady_state_rows_persisted": steady_rows,
        "cap_hit_count": cap_hits,
        "api_error_poll_count": error_polls,
        "terminal_pause_outcome_count": pause_count,
        "outcome_counts": dict(sorted(outcomes.items())),
        "api_status_counts": dict(sorted(api_statuses.items())),
        "boundary_status_counts": dict(sorted(boundary_statuses.items())),
        "measured_start_to_final_finish_seconds": total_span_seconds,
        "terminal_pause": terminal_pause,
        "terminal_outcome_unresolved": terminal_outcome_unresolved,
        "initial_cursor_state_verified": initial_cursor_state_verified,
        "last_outcome": parsed[-1]["outcome"],
        "first_started_monotonic_us": parsed[0]["started_monotonic_us"],
        "last_finished_monotonic_us": parsed[-1]["finished_monotonic_us"],
        "last_metric_poll_sequence": parsed[-1]["poll_sequence"],
    }


def _max_count_in_window(sorted_times: list[int], window_ms: int) -> int:
    left = 0
    maximum = 0
    for right, timestamp in enumerate(sorted_times):
        while timestamp - sorted_times[left] >= window_ms:
            left += 1
        maximum = max(maximum, right - left + 1)
    return maximum


def _parse_tick_sources(
    snapshots: RunSnapshot,
    manifest_run_id: str,
    archive_root: Path,
) -> dict[str, Any]:
    tick_paths = sorted(
        path for path in snapshots.histories
        if path.startswith("ticks_") and path.endswith(".csv")
    )
    unexpected = [path for path in tick_paths if not TICK_PATH_RE.fullmatch(path)]
    if unexpected:
        raise CadenceAuditError(
            f"{snapshots.run_id}: unexpected tick source paths {unexpected[:5]}"
        )
    if not tick_paths:
        raise CadenceAuditError(f"{snapshots.run_id}: no archived XAUUSD tick paths")

    tick_times: list[int] = []
    tick_sequences: list[int] = []
    path_summaries: list[dict[str, Any]] = []
    boundary_counts: Counter[str] = Counter()
    copy_error_rows = capped_rows = 0
    tick_rows_by_batch: Counter[int] = Counter()
    verified_object_count = 0

    for relative_path in tick_paths:
        data, _fingerprint, object_count = _verify_history(
            snapshots.histories[relative_path],
            run_id=snapshots.run_id,
            relative_path=relative_path,
            archive_root=archive_root,
        )
        verified_object_count += object_count
        headers, rows = _parse_csv_bytes(data, f"{snapshots.run_id}/{relative_path}")
        if headers != list(TICK_COLUMN_ORDER):
            raise CadenceAuditError(
                f"{snapshots.run_id}/{relative_path}: does not match the exact v1.05 "
                f"ordered tick header; expected={list(TICK_COLUMN_ORDER)!r}, actual={headers!r}"
            )
        path_times: list[int] = []
        path_sequences: list[int] = []
        path_boundary: Counter[str] = Counter()
        for index, row in enumerate(rows, start=1):
            label = f"{snapshots.run_id}/{relative_path} logical record {index}"
            if row["run_id"] != manifest_run_id or row["symbol"] != SYMBOL:
                raise CadenceAuditError(f"{label}: run_id/symbol identity mismatch")
            timestamp = _int_field(row, "tick_time_msc_server", label)
            sequence = _int_field(row, "tick_sequence", label)
            copy_error = _int_field(row, "copy_error", label)
            batch_sequence = _int_field(row, "batch_sequence", label)
            capped = _bool_field(row, "batch_capped", label)
            if batch_sequence <= 0:
                raise CadenceAuditError(f"{label}: non-positive batch_sequence")
            if timestamp <= 0 or sequence <= 0:
                raise CadenceAuditError(f"{label}: non-positive tick timestamp/sequence")
            if row["boundary_status"] not in {"INITIAL_WINDOW", "VERIFIED", "UNVERIFIED"}:
                raise CadenceAuditError(f"{label}: invalid boundary_status")
            if row["boundary_status"] == "UNVERIFIED":
                path_boundary["UNVERIFIED"] += 1
            else:
                path_boundary[row["boundary_status"]] += 1
            copy_error_rows += int(copy_error != 0)
            capped_rows += int(capped)
            tick_rows_by_batch[batch_sequence] += 1
            path_times.append(timestamp)
            path_sequences.append(sequence)
        tick_times.extend(path_times)
        tick_sequences.extend(path_sequences)
        boundary_counts.update(path_boundary)
        path_summaries.append({
            "relative_path": relative_path,
            "logical_records": len(rows),
            "minimum_tick_time_msc": min(path_times) if path_times else None,
            "maximum_tick_time_msc": max(path_times) if path_times else None,
            "minimum_tick_sequence": min(path_sequences) if path_sequences else None,
            "maximum_tick_sequence": max(path_sequences) if path_sequences else None,
            "boundary_status_counts": dict(sorted(path_boundary.items())),
        })

    ordered = sorted(zip(tick_sequences, tick_times), key=lambda pair: pair[0])
    sequence_gaps: list[dict[str, int]] = []
    previous_sequence = 0
    previous_time = -1
    initial_tick_sequence_gap = 0
    if ordered and ordered[0][0] > 1:
        initial_tick_sequence_gap = ordered[0][0] - 1
        sequence_gaps.append({
            "after_tick_sequence": 0,
            "before_tick_sequence": ordered[0][0],
            "missing_count": initial_tick_sequence_gap,
        })
    for sequence, timestamp in ordered:
        if sequence <= previous_sequence:
            raise CadenceAuditError(f"{snapshots.run_id}: duplicate/non-increasing tick_sequence")
        if previous_sequence and sequence > previous_sequence + 1:
            sequence_gaps.append({
                "after_tick_sequence": previous_sequence,
                "before_tick_sequence": sequence,
                "missing_count": sequence - previous_sequence - 1,
            })
        if timestamp < previous_time:
            raise CadenceAuditError(f"{snapshots.run_id}: tick event time moved backwards by sequence")
        previous_sequence = sequence
        previous_time = timestamp

    sorted_times = sorted(tick_times)
    windows = {}
    for label, width_ms in (
        ("1s", 1000),
        ("1m", 60_000),
        ("5m", 300_000),
        ("15m", 900_000),
        ("60m", 3_600_000),
    ):
        maximum_count = _max_count_in_window(sorted_times, width_ms)
        windows[label] = {
            "maximum_tick_count_in_any_window": maximum_count,
            "window_seconds": width_ms / 1000.0,
            "observed_rate_ticks_per_second": maximum_count / (width_ms / 1000.0),
        }

    return {
        "path_count": len(tick_paths),
        "logical_record_count": len(tick_times),
        "path_summaries": path_summaries,
        "tick_sequence_gaps": sequence_gaps,
        "tick_sequence_initial_missing_count": initial_tick_sequence_gap,
        "tick_boundary_status_counts": dict(sorted(boundary_counts.items())),
        "tick_rows_with_copy_error": copy_error_rows,
        "tick_rows_with_unverified_boundary": boundary_counts.get("UNVERIFIED", 0),
        "tick_quality_degraded": bool(copy_error_rows or boundary_counts.get("UNVERIFIED", 0)),
        "tick_rows_marked_batch_capped": capped_rows,
        "rows_by_batch_sequence": {
            str(key): value for key, value in sorted(tick_rows_by_batch.items())
        },
        "event_time_minimum_msc": min(sorted_times) if sorted_times else None,
        "event_time_maximum_msc": max(sorted_times) if sorted_times else None,
        "event_time_span_seconds": (
            (max(sorted_times) - min(sorted_times)) / 1000.0
            if len(sorted_times) > 1 else 0.0
        ),
        "observed_event_time_burst_windows": windows,
        "verified_source_objects": verified_object_count,
    }


def _audit_one_run(
    snapshot: RunSnapshot,
    archive_root: Path,
) -> dict[str, Any]:
    histories = snapshot.histories
    manifest_bytes, _manifest_fp, manifest_objects = _verify_history(
        histories.get("manifest.csv"),
        run_id=snapshot.run_id,
        relative_path="manifest.csv",
        archive_root=archive_root,
    )
    manifest = _parse_manifest(manifest_bytes, snapshot=snapshot)
    if snapshot.catalogue_run_status != manifest["run_status"]:
        raise CadenceAuditError(
            f"{snapshot.run_id}: catalogue/manifest run_status mismatch "
            f"({snapshot.catalogue_run_status!r}/{manifest['run_status']!r})"
        )
    manifest_run_id = manifest["run_id"]
    metrics_history = histories.get("tick_poll_metrics.csv")
    if metrics_history is None:
        raise CadenceAuditError(f"{snapshot.run_id}: tick_poll_metrics.csv head is missing")
    metrics_bytes, _metric_fp, metrics_objects = _verify_history(
        metrics_history,
        run_id=snapshot.run_id,
        relative_path="tick_poll_metrics.csv",
        archive_root=archive_root,
    )
    metrics = _parse_poll_metrics(
        metrics_bytes,
        run_id=snapshot.run_id,
        manifest_run_id=manifest_run_id,
        requested_count=int(manifest["max_ticks_per_poll"]),
        configured_period_ms=int(manifest["timer_milliseconds"]),
    )
    ticks = _parse_tick_sources(snapshot, manifest_run_id, archive_root)
    run_status = manifest["run_status"]
    poll_count: int | None = None
    if run_status == "STOPPED":
        poll_count = _int_field(manifest, "poll_count", snapshot.run_id)
        if poll_count < metrics["last_metric_poll_sequence"]:
            raise CadenceAuditError(f"{snapshot.run_id}: manifest poll_count precedes last metric row")

    event_history = histories.get("events.csv")
    if event_history is None:
        raise CadenceAuditError(f"{snapshot.run_id}: events.csv source path head is missing")
    events_bytes, _events_fp, event_objects = _verify_history(
        event_history,
        run_id=snapshot.run_id,
        relative_path="events.csv",
        archive_root=archive_root,
    )
    events = _parse_event_log(
        events_bytes,
        run_id=snapshot.run_id,
        manifest_run_id=manifest_run_id,
        run_status=run_status,
        final_poll_count=poll_count,
    )
    tick_stream_lifecycle = _parse_tick_stream_lifecycle(
        events, manifest, run_status=run_status
    )
    verified_objects = (
        manifest_objects + metrics_objects + event_objects + ticks["verified_source_objects"]
    )

    if run_status == "STOPPED":
        tail_missing = poll_count - metrics["last_metric_poll_sequence"]
        metric_sequence_complete = (
            metrics["missing_poll_sequence_count"] == 0
            and tail_missing == 0
            and metrics["initial_cursor_state_verified"]
        )
    else:
        tail_missing = None
        metric_sequence_complete = False

    metric_batches = metrics["rows_persisted_by_batch_sequence"]
    tick_batches = ticks["rows_by_batch_sequence"]
    batch_mismatches = {
        key: {
            "metrics_rows_persisted": metric_batches.get(key, 0),
            "archived_tick_rows": tick_batches.get(key, 0),
        }
        for key in sorted(set(metric_batches) | set(tick_batches), key=int)
        if metric_batches.get(key, 0) != tick_batches.get(key, 0)
    }
    tick_rows_match_metrics = (
        metrics["rows_persisted_total"] == ticks["logical_record_count"]
        and not batch_mismatches
    )
    if run_status == "STOPPED":
        if tick_rows_match_metrics:
            row_reconciliation = "MATCH"
        else:
            row_reconciliation = "MISMATCH"
    else:
        row_reconciliation = "PARTIAL_NOT_ASSERTED"

    tick_stream_active_for_slo = (
        manifest["collector_version"] == "1.05"
        or tick_stream_lifecycle["final_status"] == "ACTIVE"
    )
    complete = (
        run_status == "STOPPED"
        and metric_sequence_complete
        and tick_rows_match_metrics
        and not metrics["terminal_outcome_unresolved"]
        and not ticks["tick_sequence_gaps"]
        and not ticks["tick_quality_degraded"]
        and not events["tick_quality_event_count"]
        and tick_stream_active_for_slo
    )
    if run_status != "STOPPED":
        capture_state = "RUNNING_PARTIAL"
    elif metrics["terminal_pause"]:
        capture_state = "STOPPED_AFTER_TICK_CAPTURE_PAUSE"
    elif metrics["terminal_outcome_unresolved"]:
        capture_state = "STOPPED_WITH_UNRESOLVED_FINAL_POLL"
    elif not tick_stream_active_for_slo:
        capture_state = "STOPPED_TICK_STREAM_NOT_ACTIVE"
    elif not metric_sequence_complete:
        capture_state = "STOPPED_METRIC_TRACE_INCOMPLETE"
    elif ticks["tick_quality_degraded"] or events["tick_quality_event_count"]:
        capture_state = "STOPPED_TICK_DATA_DEGRADED"
    elif not tick_rows_match_metrics or ticks["tick_sequence_gaps"]:
        capture_state = "STOPPED_TICK_ACCOUNTING_INCOMPLETE"
    else:
        capture_state = "STOPPED_CAPTURE_COMPLETE"

    return {
        "run_id": snapshot.run_id,
        "capture_state": capture_state,
        "slo_evidence_eligible": complete,
        "collector": {
            "name": manifest["collector_name"],
            "version": manifest["collector_version"],
            "configured_symbols": manifest["configured_symbols"],
            "timer_milliseconds": int(manifest["timer_milliseconds"]),
            "max_ticks_per_poll": int(manifest["max_ticks_per_poll"]),
            "initial_tick_lookback_minutes": int(manifest["initial_tick_lookback_minutes"]),
            "manifest_run_status": run_status,
            "catalogue_run_status": snapshot.catalogue_run_status,
        },
        "manifest": {
            "source_observation_count": histories["manifest.csv"].observation_count,
            "run_start_server_time": manifest.get("start_server_time_calculated"),
            "run_stop_server_time": manifest.get("stop_server_time_calculated"),
            "final_poll_count": poll_count,
        },
        "poll_metrics": {
            **metrics,
            "unmeasured_timer_callbacks_after_last_metric": tail_missing,
            "metric_sequence_complete_for_stopped_run": metric_sequence_complete,
        },
        "tick_sources": {
            key: value for key, value in ticks.items() if key != "verified_source_objects"
        },
        "events": events,
        "tick_stream_lifecycle": tick_stream_lifecycle,
        "row_reconciliation": {
            "status": row_reconciliation,
            "metrics_rows_persisted": metrics["rows_persisted_total"],
            "archived_tick_rows": ticks["logical_record_count"],
            "difference": metrics["rows_persisted_total"] - ticks["logical_record_count"],
            "batch_mismatches": batch_mismatches,
        },
        "verified_source_object_count": verified_objects,
    }


def audit_collector_cadence(catalogue_path: Path, archive_root: Path) -> dict[str, Any]:
    catalogue_path = catalogue_path.expanduser()
    archive_root = archive_root.expanduser()
    if archive_root.is_symlink() or not archive_root.is_dir():
        raise CadenceAuditError("archive root must be an existing regular non-symlink directory")
    snapshots = _snapshot_catalogue(catalogue_path)
    runs: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    candidate_count = len(snapshots)

    for snapshot in snapshots:
        if snapshot.collector_version and snapshot.collector_version not in SUPPORTED_COLLECTOR_VERSIONS:
            excluded.append({
                "run_id": snapshot.run_id,
                "reason": (
                    "catalogue collector version is outside the supported contract: "
                    f"{snapshot.collector_version}"
                ),
            })
            continue
        if "HFM" not in snapshot.broker_company.upper():
            excluded.append({
                "run_id": snapshot.run_id,
                "reason": "catalogue broker_company does not identify HFM",
            })
            continue
        try:
            run_result = _audit_one_run(snapshot, archive_root.resolve(strict=True))
        except CadenceAuditExcluded as exc:
            excluded.append({"run_id": snapshot.run_id, "reason": str(exc)})
            continue
        except CadenceAuditError as exc:
            blocked.append({"run_id": snapshot.run_id, "reason": str(exc)})
            continue
        runs.append(run_result)

    if not snapshots:
        status = "NO_SCOPED_LIVE_RUNS_FOUND"
    elif blocked:
        status = "READ_ONLY_CADENCE_AUDIT_BLOCKED"
    elif not runs:
        status = "NO_VERIFIABLE_XAUUSD_CADENCE_RUNS"
    else:
        status = "READ_ONLY_CADENCE_AUDIT_COMPLETE"

    return {
        "status": status,
        "scope": {
            "account_mode": ACCOUNT_MODE,
            "server": SERVER,
            "symbol": SYMBOL,
            "collector": COLLECTOR_NAME,
        },
        "read_only_guarantees": {
            "sqlite_open_mode": "mode=ro",
            "sqlite_query_only": True,
            "archive_objects_modified": False,
            "active_mt5_common_files_read": False,
            "output_files_created": False,
            "production_research_duckdb_created": False,
        },
        "candidate_run_count": candidate_count,
        "audited_run_count": len(runs),
        "runs": runs,
        "excluded_runs": excluded,
        "blocked_runs": blocked,
        "throughput_slo": "NOT_SET: requires measured input rate and explicit outage/recovery/headroom requirements",
        "recovery_capacity_formula": "mu >= H * lambda * (1 + D/R)",
        "limitations": [
            "MQL5 configured timer period is not proof of actual OnTimer callback cadence.",
            "TIMER_LAG event records are reported separately; they are not themselves proof of lost ticks.",
            "Tick-related error/pause events from events.csv make the run ineligible for an SLO denominator.",
            "CopyTicks duration is API-call time only, not full handler, file-write, archive or normalizer latency.",
            "RUNNING captures are partial and cannot establish complete run cadence.",
            "v1.05 tick-stream state is derived from legacy pause events; v1.06 records explicit per-symbol transitions and manifest history.",
            "Event-time burst maxima describe only the verified archived source windows; missing hours are not zero-activity evidence.",
            "The Python raw archiver is operator-invoked; its scan/freshness schedule is not measured by this audit.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only audit of archived HFM LIVE XAUUSD collector cadence and tick burst load."
    )
    parser.add_argument("--catalogue", type=Path, required=True, help="Existing archive index.sqlite3")
    parser.add_argument("--archive-root", type=Path, required=True, help="Existing immutable gzip archive root")
    args = parser.parse_args(argv)

    try:
        report = audit_collector_cadence(args.catalogue, args.archive_root)
    except (CadenceAuditError, OSError, sqlite3.Error) as exc:
        print(json.dumps({
            "status": "READ_ONLY_CADENCE_AUDIT_FAILED",
            "error": str(exc),
            "throughput_slo": "NOT_SET",
        }, indent=2, sort_keys=True))
        return 1

    print(json.dumps(report, indent=2, sort_keys=True))
    if report["status"] != "READ_ONLY_CADENCE_AUDIT_COMPLETE":
        return 1
    if not report["runs"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
