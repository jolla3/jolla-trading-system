#!/usr/bin/env python3
"""Read-only ingestor for Jolla's HFM MT5 research collector.

The MT5 source tree is never modified or deleted. Stable source files are
content-addressed, gzip-compressed into the archive, and indexed in SQLite.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

REQUIRED_HEADERS: dict[str, set[str]] = {
    "manifest.csv": {"field", "value"},
    "symbols.csv": {"observed_server_time_calculated", "last_quote_server_time", "reason", "symbol", "trade_mode"},
    "sessions.csv": {"symbol", "session_type", "day", "from_seconds_after_midnight", "to_seconds_after_midnight"},
    "events.csv": {"capture_server_time_calculated", "last_quote_server_time", "capture_gmt_time", "poll_sequence", "code", "symbol", "detail"},
    "clock_samples.csv": {"poll_sequence", "server_time_calculated", "last_quote_server_time", "gmt_time", "calculated_server_minus_gmt_seconds", "clock_quality"},
    "quote_snapshots.csv": {"poll_sequence", "symbol", "capture_server_time_calculated", "last_quote_server_time", "tick_time_msc_server", "quote_age_calculated_ms", "bid", "ask", "clock_quality", "status"},
    "forming_bars.csv": {"symbol", "timeframe", "bar_open_server_time", "sampled_server_time_calculated", "last_quote_server_time", "open", "high", "low", "close", "status"},
    "tick_poll_metrics.csv": {"run_id", "poll_sequence", "symbol", "requested_from_msc", "requested_count", "started_monotonic_us", "finished_monotonic_us", "duration_us", "returned_count", "copy_error", "api_status", "boundary_status", "outcome"},
}



@dataclass(frozen=True)
class CsvInspection:
    headers: tuple[str, ...]
    row_count: int
    issues: tuple[str, ...]
    symbols: tuple[str, ...]
    manifest: dict[str, str]


@dataclass(frozen=True)
class TickRunIssue:
    symbol: str
    relative_path: str
    issue_code: str
    detail: str
    tick_sequence: int | None = None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_csv_rows(path: Path) -> tuple[list[str], Iterator[dict[str, str]]]:
    stream = path.open("r", encoding="utf-8-sig", newline="")
    reader = csv.DictReader(stream)
    headers = list(reader.fieldnames or [])
    if not headers:
        stream.close()
        return [], iter(())

    def rows() -> Iterator[dict[str, str]]:
        try:
            yield from reader
        finally:
            stream.close()

    return headers, rows()


def inspect_csv(path: Path) -> CsvInspection:
    issues: list[str] = []
    headers, rows = read_csv_rows(path)
    if not headers:
        return CsvInspection((), 0, ("missing_header",), (), {})

    if len(headers) != len(set(headers)):
        issues.append("duplicate_header_names")

    required = REQUIRED_HEADERS.get(path.name)
    if path.name.startswith("ticks_"):
        required = {
            "symbol", "run_id", "batch_sequence", "tick_sequence",
            "tick_time_server", "tick_time_msc_server", "flags", "bid", "ask",
        }
    elif path.name.startswith("bars_"):
        required = {
            "symbol", "timeframe", "bar_open_server_time", "open", "high",
            "low", "close", "tick_volume", "real_volume", "spread_points",
            "is_completed",
        }
    if required:
        missing = sorted(required - set(headers))
        if missing:
            issues.append("missing_headers:" + ",".join(missing))

    manifest: dict[str, str] = {}
    symbols: set[str] = set()
    row_count = 0
    previous_tick_msc: int | None = None
    previous_tick_sequence: int | None = None
    previous_bar_time = None

    for line_number, row in enumerate(rows, start=2):
        row_count += 1
        if None in row or any(value is None for value in row.values()):
            issues.append(f"malformed_csv_row:{line_number}")
            continue

        symbol = row.get("symbol")
        if symbol:
            symbols.add(symbol)

        if path.name == "manifest.csv":
            key = row.get("field", "")
            if key:
                manifest[key] = row.get("value", "")

        if path.name.startswith("ticks_"):
            try:
                tick_msc = int(row["tick_time_msc_server"])
                tick_sequence = int(row["tick_sequence"])
                batch_sequence = int(row["batch_sequence"])
                bid = float(row["bid"])
                ask = float(row["ask"])
            except (KeyError, ValueError):
                issues.append(f"invalid_tick_sequence_time_or_quote:{line_number}")
                continue
            if not math.isfinite(bid) or not math.isfinite(ask) or bid < 0 or ask < 0:
                issues.append(f"invalid_tick_quote_values:{line_number}")
            if bid > 0 and ask > 0 and ask < bid:
                issues.append(f"crossed_tick_quote:{line_number}")
            if previous_tick_sequence is not None and tick_sequence <= previous_tick_sequence:
                issues.append(f"non_increasing_tick_sequence:{line_number}")
            if previous_tick_msc is not None and tick_msc < previous_tick_msc:
                issues.append(f"tick_time_went_backwards:{line_number}")
            previous_tick_sequence = tick_sequence
            previous_tick_msc = tick_msc

            quality_fields = {
                "boundary_status", "copy_error", "batch_returned_count",
                "batch_fresh_count", "batch_capped",
            }
            quality_present = quality_fields.intersection(headers)
            if quality_present and quality_present != quality_fields:
                issues.append("partial_tick_quality_schema")
            elif quality_present:
                boundary_status = row.get("boundary_status", "")
                if boundary_status not in {"INITIAL_WINDOW", "VERIFIED", "UNVERIFIED"}:
                    issues.append(f"invalid_tick_boundary_status:{line_number}")
                try:
                    copy_error = int(row["copy_error"])
                    returned_count = int(row["batch_returned_count"])
                    fresh_count = int(row["batch_fresh_count"])
                except (KeyError, ValueError):
                    issues.append(f"invalid_tick_batch_metadata:{line_number}")
                    continue
                if returned_count < 0 or fresh_count < 0 or fresh_count > returned_count:
                    issues.append(f"invalid_tick_batch_counts:{line_number}")
                if row.get("batch_capped", "").lower() not in {"true", "false"}:
                    issues.append(f"invalid_tick_batch_cap_flag:{line_number}")
                if boundary_status == "UNVERIFIED":
                    issues.append(f"unverified_tick_batch:{batch_sequence}")
                if copy_error != 0:
                    issues.append(f"tick_batch_copy_error:{batch_sequence}:{copy_error}")

        if path.name == "tick_poll_metrics.csv":
            try:
                started_us = int(row["started_monotonic_us"])
                finished_us = int(row["finished_monotonic_us"])
                duration_us = int(row["duration_us"])
                returned_count = int(row["returned_count"])
                copy_error = int(row["copy_error"])
                int(row["requested_from_msc"])
                int(row["requested_count"])
                int(row["poll_sequence"])
            except (KeyError, ValueError):
                issues.append(f"invalid_tick_poll_metric_fields:{line_number}")
                continue
            if finished_us < started_us or duration_us != finished_us - started_us:
                issues.append(f"invalid_tick_poll_duration:{line_number}")
            if returned_count < -1 or duration_us < 0:
                issues.append(f"invalid_tick_poll_counts:{line_number}")
            if row.get("api_status") not in {"OK", "PARTIAL_ERROR", "ERROR", "EMPTY", "EMPTY_ERROR"}:
                issues.append(f"invalid_tick_poll_api_status:{line_number}")
            if row.get("boundary_status") not in {
                "NOT_APPLICABLE", "INITIAL_WINDOW", "VERIFIED", "UNVERIFIED"
            }:
                issues.append(f"invalid_tick_poll_boundary_status:{line_number}")
            if copy_error != 0:
                issues.append(f"tick_poll_copy_error:{row.get('poll_sequence', line_number)}:{copy_error}")
            if row.get("outcome") in {
                "PERSISTENCE_FAILED", "UNVERIFIED_PAUSED",
                "PARTIAL_API_ERROR_PAUSED", "CAP_NO_PROGRESS_PAUSED",
            }:
                issues.append(f"tick_poll_degraded_outcome:{row.get('poll_sequence', line_number)}:{row.get('outcome')}")

        if path.name.startswith("bars_"):
            try:
                bar_time = time.strptime(row["bar_open_server_time"], "%Y.%m.%d %H:%M:%S")
                opening = float(row["open"])
                high = float(row["high"])
                low = float(row["low"])
                close = float(row["close"])
                tick_volume = int(row["tick_volume"])
                real_volume = int(row["real_volume"])
                spread_points = int(row["spread_points"])
            except (KeyError, ValueError):
                issues.append(f"invalid_bar_fields:{line_number}")
                continue
            if previous_bar_time is not None and bar_time <= previous_bar_time:
                issues.append(f"bar_time_not_strictly_increasing:{line_number}")
            previous_bar_time = bar_time
            prices = (opening, high, low, close)
            if any(not math.isfinite(value) or value <= 0 for value in prices):
                issues.append(f"invalid_bar_price:{line_number}")
            elif high < max(opening, low, close) or low > min(opening, high, close):
                issues.append(f"inconsistent_ohlc:{line_number}")
            if tick_volume < 0 or real_volume < 0 or spread_points < 0:
                issues.append(f"negative_bar_volume_or_spread:{line_number}")

    return CsvInspection(
        tuple(headers), row_count, tuple(issues), tuple(sorted(symbols)), manifest
    )


def stable_stat(path: Path, settle_seconds: float) -> os.stat_result | None:
    try:
        before = path.stat()
        if not path.is_file():
            return None
        age = time.time() - before.st_mtime
        if age < settle_seconds:
            return None
        time.sleep(min(0.25, max(0.0, settle_seconds / 10.0)))
        after = path.stat()
        if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
            return None
        return after
    except OSError:
        return None


def gzip_copy_immutable(source: Path, destination: Path) -> tuple[str, int] | None:
    """Copy a stable source to a temporary gzip, verify source stayed unchanged, then replace."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    before = source.stat()
    fd, temp_name = tempfile.mkstemp(prefix=".ingest-", suffix=".tmp", dir=destination.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    digest = hashlib.sha256()
    original_size = 0

    try:
        with source.open("rb") as src, temp_path.open("wb") as raw_out:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw_out, mtime=0) as zipped:
                for block in iter(lambda: src.read(1024 * 1024), b""):
                    digest.update(block)
                    original_size += len(block)
                    zipped.write(block)
            raw_out.flush()
            os.fsync(raw_out.fileno())

        after = source.stat()
        if (
            before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns
            or original_size != after.st_size
        ):
            temp_path.unlink(missing_ok=True)
            return None

        os.replace(temp_path, destination)
        return digest.hexdigest(), original_size
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def connect_database(path: Path) -> sqlite3.Connection:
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
    return connection


def safe_component(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip())
    return cleaned[:160] or "unknown"


def parse_run_metadata(run_dir: Path) -> tuple[str, dict[str, str]]:
    manifest_path = run_dir / "manifest.csv"
    if not manifest_path.is_file():
        raise ValueError(f"missing manifest.csv: {run_dir}")
    inspection = inspect_csv(manifest_path)
    if inspection.issues:
        raise ValueError("invalid manifest: " + ";".join(inspection.issues))
    manifest = inspection.manifest
    run_id = manifest.get("run_id") or run_dir.name
    return run_id, manifest


def relative_archive_path(
    mode: str, server: str, run_id: str, relative: Path, digest: str
) -> Path:
    filename = relative.name + "." + digest[:16] + ".gz"
    return (
        Path("runs") / safe_component(mode) / safe_component(server)
        / safe_component(run_id) / relative.parent / filename
    )


def insert_symbol_specs(
    db: sqlite3.Connection, run_id: str, path: Path, source_hash: str
) -> None:
    if path.name != "symbols.csv":
        return
    _, rows = read_csv_rows(path)
    for row in rows:
        db.execute(
            """
            INSERT OR IGNORE INTO symbol_specs
            (run_id, source_sha256, observed_server_time_calculated, reason, symbol, spec_fingerprint, row_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, source_hash, row.get("observed_server_time_calculated"), row.get("reason"),
                row.get("symbol"), row.get("spec_fingerprint"),
                json.dumps(row, sort_keys=True, ensure_ascii=False),
            ),
        )


def insert_quality_events(
    db: sqlite3.Connection, run_id: str, path: Path, source_hash: str
) -> None:
    if path.name != "events.csv":
        return
    _, rows = read_csv_rows(path)
    for row_number, row in enumerate(rows, start=2):
        db.execute(
            """
            INSERT OR IGNORE INTO quality_events
            (run_id, source_sha256, row_fingerprint, row_number, capture_server_time_calculated,
             last_quote_server_time, code, symbol, detail, batch_sequence, interval_start_msc, interval_end_msc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, source_hash,
                hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest(),
                row_number, row.get("capture_server_time_calculated"), row.get("last_quote_server_time"),
                row.get("code"), row.get("symbol"), row.get("detail"),
                int(row["batch_sequence"]) if row.get("batch_sequence") else None,
                int(row["interval_start_msc"]) if row.get("interval_start_msc") else None,
                int(row["interval_end_msc"]) if row.get("interval_end_msc") else None,
            ),
        )


def inspect_tick_run(
    run_dir: Path, tick_paths: list[Path], metric_paths: list[Path] | None = None
) -> tuple[list[TickRunIssue], dict[str, set[str]]]:
    """Validate tick sequence and batch metadata across stable hourly files."""
    issues: list[TickRunIssue] = []
    paths_by_symbol: dict[str, set[str]] = {}
    previous: dict[str, tuple[int, int, str]] = {}
    batch_metadata: dict[tuple[str, int], tuple[str, int, int, int, str]] = {}
    batch_actual_rows: dict[tuple[str, int], int] = {}
    seen_issue_keys: set[tuple[str, str, str, str]] = set()

    def add_issue(symbol: str, path: Path, code: str, detail: str,
                  tick_sequence: int | None = None) -> None:
        relative = str(path.relative_to(run_dir))
        key = (symbol, relative, code, detail)
        if key in seen_issue_keys:
            return
        seen_issue_keys.add(key)
        issues.append(TickRunIssue(symbol, relative, code, detail, tick_sequence))

    for path in sorted(tick_paths, key=lambda item: str(item.relative_to(run_dir))):
        headers, rows = read_csv_rows(path)
        if not headers:
            continue
        for row_number, row in enumerate(rows, start=2):
            if None in row or any(value is None for value in row.values()):
                continue
            symbol = row.get("symbol", "")
            if not symbol:
                continue
            relative = str(path.relative_to(run_dir))
            paths_by_symbol.setdefault(symbol, set()).add(relative)
            try:
                sequence = int(row["tick_sequence"])
                tick_msc = int(row["tick_time_msc_server"])
                batch_sequence = int(row["batch_sequence"])
            except (KeyError, ValueError):
                continue

            prior = previous.get(symbol)
            if prior is None:
                if sequence != 1:
                    add_issue(symbol, path, "tick_sequence_initial_gap",
                              f"expected first tick_sequence=1 observed={sequence} row={row_number}",
                              sequence)
            else:
                previous_sequence, previous_msc, previous_path = prior
                expected = previous_sequence + 1
                if sequence != expected:
                    code = "tick_sequence_gap" if sequence > expected else "tick_sequence_duplicate_or_reset"
                    add_issue(symbol, path, code,
                              f"previous={previous_sequence} expected={expected} observed={sequence} "
                              f"previous_path={previous_path} row={row_number}", sequence)
                if tick_msc < previous_msc:
                    add_issue(symbol, path, "tick_time_went_backwards_across_chunks",
                              f"previous_tick_msc={previous_msc} observed={tick_msc} "
                              f"previous_path={previous_path} row={row_number}", sequence)
            previous[symbol] = (sequence, tick_msc, relative)

            if "boundary_status" in headers:
                try:
                    copy_error = int(row.get("copy_error", "0"))
                    returned_count = int(row.get("batch_returned_count", "0"))
                    fresh_count = int(row.get("batch_fresh_count", "0"))
                except ValueError:
                    continue
                metadata = (
                    row.get("boundary_status", ""),
                    copy_error,
                    returned_count,
                    fresh_count,
                    row.get("batch_capped", ""),
                )
                batch_key = (symbol, batch_sequence)
                batch_actual_rows[batch_key] = batch_actual_rows.get(batch_key, 0) + 1
                prior_metadata = batch_metadata.get(batch_key)
                if prior_metadata is not None and prior_metadata != metadata:
                    add_issue(symbol, path, "tick_batch_metadata_inconsistent",
                              f"batch_sequence={batch_sequence} first={prior_metadata} observed={metadata}",
                              sequence)
                else:
                    batch_metadata[batch_key] = metadata
                if metadata[0] == "UNVERIFIED":
                    add_issue(symbol, path, "unverified_tick_batch",
                              f"batch_sequence={batch_sequence} boundary_status=UNVERIFIED",
                              sequence)
                if copy_error != 0:
                    add_issue(symbol, path, "tick_batch_copy_error",
                              f"batch_sequence={batch_sequence} copy_error={copy_error}",
                              sequence)

    for (symbol, batch_sequence), metadata in batch_metadata.items():
        expected_fresh_rows = metadata[3]
        actual_rows = batch_actual_rows.get((symbol, batch_sequence), 0)
        if actual_rows != expected_fresh_rows:
            matching_path = next(
                (path for path in tick_paths
                 if any(str(path.relative_to(run_dir)) == p for p in paths_by_symbol.get(symbol, set()))),
                tick_paths[0] if tick_paths else run_dir,
            )
            add_issue(symbol, matching_path, "tick_batch_persisted_count_mismatch",
                      f"batch_sequence={batch_sequence} expected_fresh_rows={expected_fresh_rows} "
                      f"actual_persisted_rows={actual_rows}", None)

    for metric_path in metric_paths or []:
        headers, rows = read_csv_rows(metric_path)
        if not headers:
            continue
        for row_number, row in enumerate(rows, start=2):
            if None in row or any(value is None for value in row.values()):
                continue
            symbol = row.get("symbol", "")
            if not symbol:
                continue
            try:
                copy_error = int(row.get("copy_error", "0"))
                poll_sequence = int(row.get("poll_sequence", "0"))
            except ValueError:
                continue
            if copy_error != 0:
                add_issue(symbol, metric_path, "copyticks_api_error",
                          f"poll_sequence={poll_sequence} copy_error={copy_error}", None)
            outcome = row.get("outcome", "")
            if outcome in {
                "PERSISTENCE_FAILED", "UNVERIFIED_PAUSED",
                "PARTIAL_API_ERROR_PAUSED", "CAP_NO_PROGRESS_PAUSED",
            }:
                add_issue(symbol, metric_path, "copyticks_poll_degraded",
                          f"poll_sequence={poll_sequence} outcome={outcome}", None)

    return issues, paths_by_symbol


def insert_run_quality_issues(
    db: sqlite3.Connection, run_id: str, issues: list[TickRunIssue], observed_utc: str
) -> int:
    inserted = 0
    for issue in issues:
        cursor = db.execute(
            """
            INSERT OR IGNORE INTO run_quality_issues
            (run_id, symbol, relative_path, issue_code, detail, tick_sequence, observed_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (run_id, issue.symbol, issue.relative_path, issue.issue_code,
             issue.detail, issue.tick_sequence, observed_utc),
        )
        inserted += max(cursor.rowcount, 0)
    return inserted


def find_run_directories(source_root: Path) -> list[Path]:
    return sorted(
        path for path in source_root.glob("*/*/*")
        if path.is_dir() and (path / "manifest.csv").is_file()
    )


def process_run(
    run_dir: Path,
    archive_root: Path,
    db: sqlite3.Connection,
    settle_seconds: float,
) -> tuple[int, int, int]:
    source_run_id, metadata = parse_run_metadata(run_dir)
    mode = metadata.get("account_mode", "UNKNOWN")
    server = metadata.get("server", "UNKNOWN")
    run_id = f"{mode}|{server}|{source_run_id}"
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    if mode not in {"DEMO", "LIVE"}:
        raise ValueError(f"refusing unexpected account_mode={mode!r} in {run_dir}")

    files = sorted(path for path in run_dir.rglob("*.csv") if path.is_file())
    stable_files = {path: stable_stat(path, settle_seconds) for path in files}
    tick_files = [path for path in files if path.name.startswith("ticks_")]
    metric_files = [path for path in files if path.name == "tick_poll_metrics.csv"]
    stable_metric_files = [path for path in metric_files if stable_files[path] is not None]
    tick_set_complete = all(stable_files[path] is not None for path in tick_files)
    run_tick_issues: list[TickRunIssue] = []
    tick_paths_by_symbol: dict[str, set[str]] = {}
    if tick_files and tick_set_complete:
        run_tick_issues, tick_paths_by_symbol = inspect_tick_run(
            run_dir, tick_files, stable_metric_files
        )
    run_issues_by_path: dict[str, list[str]] = {}
    for issue in run_tick_issues:
        run_issues_by_path.setdefault(issue.relative_path, []).append(
            f"{issue.issue_code}:{issue.detail}"
        )
    archived = skipped = issues_count = 0

    with db:
        db.execute(
            """
            INSERT INTO runs
            (run_id, source_path, account_mode, server, broker_company, account_currency,
             collector_version, run_status, first_seen_utc, last_ingested_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
              last_ingested_utc=excluded.last_ingested_utc,
              run_status=excluded.run_status
            """,
            (
                run_id, str(run_dir), mode, server, metadata.get("broker_company"),
                metadata.get("account_currency"), metadata.get("collector_version"),
                metadata.get("run_status"), now, now,
            ),
        )

        for source in files:
            stat = stable_files[source]
            if stat is None:
                skipped += 1
                continue
            if source.name.startswith("ticks_") and tick_files and not tick_set_complete:
                skipped += 1
                continue

            relative = source.relative_to(run_dir)
            inspection = inspect_csv(source)
            issues = list(inspection.issues)
            issues.extend(run_issues_by_path.get(str(relative), []))
            issues = sorted(set(issues))
            for issue in issues:
                db.execute(
                    "INSERT OR IGNORE INTO ingest_issues(run_id, relative_path, issue, observed_utc) VALUES (?, ?, ?, ?)",
                    (run_id, str(relative), issue, now),
                )
                issues_count += 1

            digest = sha256_file(source)
            archive_rel = relative_archive_path(mode, server, source_run_id, relative, digest)
            destination = archive_root / archive_rel

            existing = db.execute(
                "SELECT 1 FROM chunks WHERE run_id=? AND relative_path=? AND sha256=?",
                (run_id, str(relative), digest),
            ).fetchone()
            if existing:
                skipped += 1
                continue

            copied = gzip_copy_immutable(source, destination)
            if copied is None:
                skipped += 1
                continue
            copy_hash, original_size = copied
            if copy_hash != digest:
                destination.unlink(missing_ok=True)
                raise RuntimeError(f"source changed during hash/copy: {source}")

            status = "valid" if not issues else "degraded"
            db.execute(
                """
                INSERT OR IGNORE INTO chunks
                (run_id, relative_path, sha256, original_size, archive_path,
                 row_count, validation_status, ingested_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, str(relative), digest, original_size, str(archive_rel),
                    inspection.row_count, status, now,
                ),
            )
            insert_symbol_specs(db, run_id, source, digest)
            insert_quality_events(db, run_id, source, digest)
            archived += 1

        issues_count += insert_run_quality_issues(db, run_id, run_tick_issues, now)
        affected_symbols = {issue.symbol for issue in run_tick_issues}
        for symbol in affected_symbols:
            for relative_tick_path in tick_paths_by_symbol.get(symbol, set()):
                db.execute(
                    "UPDATE chunks SET validation_status='degraded' WHERE run_id=? AND relative_path=?",
                    (run_id, relative_tick_path),
                )

    return archived, skipped, issues_count


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Hash, validate, gzip and index stable HFM MT5 research files without modifying sources."
    )
    parser.add_argument("--source", type=Path, required=True,
                        help="MT5 Common Files/JollaResearch/HFM directory")
    parser.add_argument("--archive", type=Path, required=True,
                        help="Local Linux destination for immutable archive and index.sqlite3")
    parser.add_argument("--settle-seconds", type=float, default=3.0,
                        help="Skip source files modified more recently than this (default: 3)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate and count stable files without copying or indexing")
    args = parser.parse_args()

    source_root = args.source.expanduser().resolve()
    archive_root = args.archive.expanduser().resolve()
    if not source_root.is_dir():
        print(f"ERROR: source directory does not exist: {source_root}", file=sys.stderr)
        return 2
    if args.settle_seconds < 0:
        print("ERROR: --settle-seconds must be >= 0", file=sys.stderr)
        return 2
    if archive_root == source_root or source_root in archive_root.parents:
        print("ERROR: archive must not be inside the live MT5 source tree", file=sys.stderr)
        return 2

    runs = find_run_directories(source_root)
    if not runs:
        print(f"No collector run directories found beneath {source_root}")
        return 0

    total_archived = total_skipped = total_issues = 0
    db_path = archive_root / "index.sqlite3"
    db = None if args.dry_run else connect_database(db_path)
    try:
        for run_dir in runs:
            try:
                if args.dry_run:
                    run_id, metadata = parse_run_metadata(run_dir)
                    stable_count = sum(
                        1 for p in run_dir.rglob("*.csv")
                        if stable_stat(p, args.settle_seconds) is not None
                    )
                    print(f"RUN {metadata.get('account_mode')}|{metadata.get('server')}|{run_id} stable_files={stable_count}")
                    continue

                assert db is not None
                archived, skipped, issues = process_run(
                    run_dir, archive_root, db, args.settle_seconds
                )
                total_archived += archived
                total_skipped += skipped
                total_issues += issues
                print(
                    f"RUN {run_dir.name}: archived={archived} skipped_or_unstable={skipped} "
                    f"validation_issues={issues}"
                )
            except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
                print(f"ERROR run={run_dir}: {exc}", file=sys.stderr)
                total_issues += 1
    finally:
        if db is not None:
            db.close()

    if args.dry_run:
        return 0

    print(
        f"SUMMARY archived={total_archived} skipped_or_unstable={total_skipped} "
        f"validation_issues={total_issues} index={db_path}"
    )
    return 1 if total_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
