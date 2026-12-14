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

from csv_records import CsvRecord, read_csv_records

from archive_catalogue import (
    ArchiveObjectConflict,
    ArchivePathError,
    CatalogueCrash,
    commit_source_observation,
    connect_catalogue,
    canonical_csv_row_json,
    header_fingerprint,
    optional_csv_int,
    optional_csv_row_int,
    insert_event_occurrences_from_bytes,
    plan_source_observation,
    record_run_assessments,
    recover_unreferenced_archive_objects,
    reconstruct_quality_event_occurrences,
    safe_join,
    read_verified_archived_csv,
    verify_catalogue_integrity,
    verify_archived_gzip,
)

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

# The collector appends lifecycle transitions under this key.  All other
# manifest keys are singleton facts, including identity/admission keys.  This
# is intentionally a closed classification: a newly introduced repeated key
# fails validation until its writer semantics are reviewed.
REPEATABLE_MANIFEST_FIELDS = frozenset({"run_status"})

APPROVED_RUN_IDS = frozenset({
    "20261116_125446_93500228",
    "20261116_125554_93567973",
    "20261118_215514_99190",
    "20261118_215906_331088",
    "20261119_114955_50180016",
    "20261119_184903_179736",
    "20261127_203034_38833531",
    "20261207_222820_108564573",
    "20261210_195054_10760995",
})
EXPECTED_ACCOUNT = "HFM"
EXPECTED_MODE = "LIVE"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"
EXPECTED_COLLECTOR_NAME = "JollaGoldReadOnlyCollector"
SUPPORTED_COLLECTOR_VERSIONS = frozenset({"1.05", "1.06"})
EVENT_SYMBOL_LABELS = frozenset({
    "XAUUSD_PERIOD_M1",
    "XAUUSD_PERIOD_M5",
    "XAUUSD_PERIOD_M15",
    "XAUUSD_PERIOD_H1",
    "XAUUSD_PERIOD_H4",
})
EXPECTED_SCOPE = (EXPECTED_MODE, EXPECTED_SERVER)



@dataclass(frozen=True)
class ManifestOccurrence:
    field: str
    value: str
    line_number: int


@dataclass(frozen=True)
class CsvInspection:
    headers: tuple[str, ...]
    row_count: int
    issues: tuple[str, ...]
    symbols: tuple[str, ...]
    manifest: dict[str, str]
    manifest_occurrences: dict[str, tuple[ManifestOccurrence, ...]]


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


def read_csv_rows(path: Path) -> tuple[list[str], Iterator[CsvRecord]]:
    stream = path.open("r", encoding="utf-8-sig", newline="")
    try:
        headers, records = read_csv_records(stream)
    except Exception:
        stream.close()
        raise

    if not headers:
        stream.close()
        return [], iter(())

    def rows() -> Iterator[CsvRecord]:
        try:
            yield from records
        finally:
            stream.close()

    return headers, rows()


def inspect_csv(path: Path) -> CsvInspection:
    issues: list[str] = []
    headers, rows = read_csv_rows(path)
    if not headers:
        return CsvInspection((), 0, ("missing_header",), (), {}, {})

    for header in headers:
        if "\x00" in header:
            issues.append(f"nul_byte_in_header:{header!r}")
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
    manifest_occurrences: dict[str, list[ManifestOccurrence]] = {}
    symbols: set[str] = set()
    row_count = 0
    previous_tick_msc: int | None = None
    previous_tick_sequence: int | None = None
    previous_bar_time = None

    for row in rows:
        line_number = row.csv_record_number
        row_count += 1

        if row.is_blank:
            issues.append(f"blank_csv_record:{line_number}")
            continue

        if row.has_missing_fields:
            issues.append(
                f"missing_csv_fields:{line_number}:"
                f"{','.join(row.missing_fields)}"
            )
        if row.has_surplus_fields:
            issues.append(
                f"surplus_csv_fields:{line_number}:{len(row.surplus_fields)}"
            )

        for field, value in row.items():
            if isinstance(field, str) and "\x00" in field:
                issues.append(f"nul_byte_in_field_name:{line_number}:{field!r}")
            if isinstance(value, str) and "\x00" in value:
                issues.append(f"nul_byte_in_value:{line_number}:{field}")
        for surplus_index, value in enumerate(row.surplus_fields):
            if "\x00" in value:
                issues.append(
                    f"nul_byte_in_surplus_value:{line_number}:{surplus_index}"
                )

        malformed_row = (
            None in row or any(value is None for value in row.values())
        )

        if path.name == "events.csv":
            for field in ("batch_sequence", "interval_start_msc", "interval_end_msc"):
                value = row.get(field)
                if value not in (None, "") and optional_csv_int(value) is None:
                    issues.append(f"invalid_event_integer:{field}:{line_number}")

        if malformed_row:
            issues.append(f"malformed_csv_row:{line_number}")
            continue

        symbol = row.get("symbol")
        if symbol:
            allowed_symbols = (
                {EXPECTED_SYMBOL} | EVENT_SYMBOL_LABELS
                if path.name == "events.csv"
                else {EXPECTED_SYMBOL}
            )
            if symbol not in allowed_symbols:
                issues.append(f"unexpected_symbol:{line_number}:{symbol}")
            elif symbol == EXPECTED_SYMBOL:
                symbols.add(symbol)

        if path.name == "manifest.csv":
            key = row.get("field", "")
            if key:
                occurrence = ManifestOccurrence(key, row.get("value", ""), line_number)
                occurrences = manifest_occurrences.setdefault(key, [])
                if len(occurrences) == 1 and key not in REPEATABLE_MANIFEST_FIELDS:
                    issues.append(f"duplicate_manifest_field:{key}")
                occurrences.append(occurrence)
                # AppendManifest() writes history rows; the last row is the
                # collector's effective value. Singleton fields retain their
                # first value and are rejected above, rather than silently
                # overwritten.
                if key not in manifest or key in REPEATABLE_MANIFEST_FIELDS:
                    manifest[key] = occurrence.value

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
        tuple(headers), row_count, tuple(issues), tuple(sorted(symbols)), manifest,
        {key: tuple(values) for key, values in manifest_occurrences.items()},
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


def gzip_copy_immutable(
    source: Path,
    destination: Path,
    *,
    archive_root: Path,
    expected_sha256: str | None = None,
) -> tuple[str, int, bool] | None:
    """Stream source to gzip under archive_root with atomic no-replace semantics.

    Returns (sha256, original_size, newly_created) or None if source changed mid-copy.
    - Existing matching objects are reused (newly_created=False).
    - Existing corrupt/conflicting objects raise ArchiveObjectConflict; never deleted.
    - Destination outside archive_root is rejected (fail closed).
    - Directory fsync failure raises OSError (durability unconfirmed).
    Platform: temp created on same filesystem as dest; os.link for atomic no-replace.
    """
    archive_root = archive_root.resolve()
    # Lexical validation before resolve: destination must be expressible under archive_root
    try:
        # Prefer relative path if already under archive_root without resolving
        if destination.is_absolute():
            try:
                dest_rel = destination.relative_to(archive_root)
            except ValueError:
                # May still be under root via different absolute form
                dest_rel = destination.resolve().relative_to(archive_root)
        else:
            dest_rel = destination
    except ValueError as exc:
        raise ArchivePathError(
            f"destination escapes archive root: {destination} not under {archive_root}"
        ) from exc
    # safe_join rejects symlinks, .., and absolute components
    dest = safe_join(archive_root, *Path(dest_rel).parts)

    dest.parent.mkdir(parents=True, exist_ok=True)

    def _read_existing() -> tuple[str, int]:
        with gzip.open(dest, "rb") as existing:
            existing_data = existing.read()
        return hashlib.sha256(existing_data).hexdigest(), len(existing_data)

    if dest.exists():
        try:
            existing_hash, existing_size = _read_existing()
        except OSError as exc:
            raise ArchiveObjectConflict(
                f"corrupt existing archive (not overwritten): {dest}: {exc}"
            ) from exc
        if expected_sha256 and existing_hash != expected_sha256:
            raise ArchiveObjectConflict(
                f"existing archive hash {existing_hash} != expected {expected_sha256}: {dest}"
            )
        return existing_hash, existing_size, False

    before = source.stat()
    fd, temp_name = tempfile.mkstemp(prefix=".ingest-", suffix=".tmp", dir=dest.parent)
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

        copy_hash = digest.hexdigest()
        if expected_sha256 and copy_hash != expected_sha256:
            temp_path.unlink(missing_ok=True)
            return None

        # Atomic no-replace
        try:
            os.link(temp_path, dest)
        except FileExistsError:
            temp_path.unlink(missing_ok=True)
            try:
                existing_hash, existing_size = _read_existing()
            except OSError as exc:
                raise ArchiveObjectConflict(
                    f"race: unreadable existing object at {dest}: {exc}"
                ) from exc
            if expected_sha256 and existing_hash != expected_sha256:
                raise ArchiveObjectConflict(
                    f"race: different object at {dest}"
                )
            return existing_hash, existing_size, False
        finally:
            temp_path.unlink(missing_ok=True)

        from archive_catalogue import fsync_directory
        fsync_directory(dest.parent)  # raises OSError — durability must be confirmed
        return copy_hash, original_size, True
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise



def connect_database(path: Path) -> sqlite3.Connection:
    """Open catalogue with legacy tables + hardening migration."""
    return connect_catalogue(path)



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


def validate_approved_run(
    run_dir: Path, metadata: dict[str, str], source_root: Path | None = None
) -> None:
    """Validate the immutable admission identity for an approved source run."""
    validation_root = source_root
    if validation_root is None:
        try:
            validation_root = run_dir.resolve().parents[2]
        except IndexError as exc:
            raise ValueError(f"run directory has no HFM source root: {run_dir}") from exc
    try:
        relative = run_dir.resolve().relative_to(validation_root.resolve())
    except ValueError as exc:
        raise ValueError(
            f"run directory is outside HFM source root {validation_root}: {run_dir}"
        ) from exc
    if (
        validation_root.name != EXPECTED_ACCOUNT
        or relative.parts[:2] != (EXPECTED_MODE, EXPECTED_SERVER)
        or len(relative.parts) != 3
    ):
        raise ValueError(
            f"run directory is not beneath exact source hierarchy "
            f"{EXPECTED_ACCOUNT}/{EXPECTED_MODE}/{EXPECTED_SERVER}: {run_dir}"
        )
    if run_dir.name not in APPROVED_RUN_IDS:
        raise ValueError(f"run ID is not approved: {run_dir.name}")
    if metadata.get("run_id") != run_dir.name:
        raise ValueError(
            f"manifest run_id mismatch for {run_dir}: "
            f"expected {run_dir.name!r}, found {metadata.get('run_id')!r}"
        )
    if metadata.get("account_mode") != EXPECTED_MODE:
        raise ValueError(
            f"manifest account_mode mismatch for {run_dir}: "
            f"expected {EXPECTED_MODE!r}, found {metadata.get('account_mode')!r}"
        )
    if metadata.get("server") != EXPECTED_SERVER:
        raise ValueError(
            f"manifest server mismatch for {run_dir}: "
            f"expected {EXPECTED_SERVER!r}, found {metadata.get('server')!r}"
        )
    configured_symbols = metadata.get("configured_symbols")
    if configured_symbols != EXPECTED_SYMBOL:
        raise ValueError(
            f"manifest configured_symbols mismatch for {run_dir}: "
            f"expected {EXPECTED_SYMBOL!r}, found {configured_symbols!r}"
        )
    if metadata.get("collector_name") != EXPECTED_COLLECTOR_NAME:
        raise ValueError(
            f"manifest collector_name mismatch for {run_dir}: "
            f"expected {EXPECTED_COLLECTOR_NAME!r}, "
            f"found {metadata.get('collector_name')!r}"
        )
    if metadata.get("collector_version") not in SUPPORTED_COLLECTOR_VERSIONS:
        raise ValueError(
            f"manifest collector_version is not supported for {run_dir}: "
            f"expected one of {sorted(SUPPORTED_COLLECTOR_VERSIONS)!r}, "
            f"found {metadata.get('collector_version')!r}"
        )
    account = metadata.get("account")
    if account is not None and account != EXPECTED_ACCOUNT:
        raise ValueError(
            f"manifest account mismatch for {run_dir}: "
            f"expected {EXPECTED_ACCOUNT!r}, found {account!r}"
        )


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
        if row.is_blank:
            continue
        db.execute(
            """
            INSERT OR IGNORE INTO symbol_specs
            (run_id, source_sha256, observed_server_time_calculated, reason, symbol, spec_fingerprint, row_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, source_hash, row.get("observed_server_time_calculated"), row.get("reason"),
                row.get("symbol"), row.get("spec_fingerprint"),
                canonical_csv_row_json(row),
            ),
        )


def insert_quality_events(
    db: sqlite3.Connection, run_id: str, path: Path, source_hash: str
) -> None:
    if path.name != "events.csv":
        return
    _, rows = read_csv_rows(path)
    for row in rows:
        row_number = row.csv_record_number
        if row.is_blank:
            continue
        db.execute(
            """
            INSERT OR IGNORE INTO quality_events
            (run_id, source_sha256, row_fingerprint, row_number, capture_server_time_calculated,
             last_quote_server_time, code, symbol, detail, batch_sequence, interval_start_msc, interval_end_msc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, source_hash,
                hashlib.sha256(canonical_csv_row_json(row).encode("utf-8")).hexdigest(),
                row_number, row.get("capture_server_time_calculated"), row.get("last_quote_server_time"),
                row.get("code"), row.get("symbol"), row.get("detail"),
                optional_csv_row_int(row, "batch_sequence"),
                optional_csv_row_int(row, "interval_start_msc"),
                optional_csv_row_int(row, "interval_end_msc"),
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
        for row in rows:
            row_number = row.csv_record_number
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
        for row in rows:
            row_number = row.csv_record_number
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

def filter_run_directories(
    source_root: Path,
    run_directories: list[Path],
    expected_scope: tuple[str, str] | None,
) -> list[Path]:
    """Select runs by source layout before opening any manifest."""
    if expected_scope is None:
        return list(run_directories)

    expected_mode, expected_server = expected_scope
    selected: list[Path] = []
    for run_dir in run_directories:
        try:
            relative = run_dir.relative_to(source_root)
        except ValueError:
            continue
        if (
            len(relative.parts) == 3
            and relative.parts[0] == expected_mode
            and relative.parts[1] == expected_server
        ):
            selected.append(run_dir)
    return selected


def filter_approved_run_directories(
    source_root: Path,
    run_directories: list[Path],
    requested_run_ids: list[str] | None,
) -> list[Path]:
    """Select approved names/layouts without opening unrelated manifests."""
    requested = set(requested_run_ids) if requested_run_ids else APPROVED_RUN_IDS
    selected: list[Path] = []
    for run_dir in run_directories:
        try:
            relative = run_dir.resolve().relative_to(source_root.resolve())
        except ValueError:
            continue
        if (
            source_root.name == EXPECTED_ACCOUNT
            and len(relative.parts) == 3
            and relative.parts[:2] == (EXPECTED_MODE, EXPECTED_SERVER)
            and run_dir.name in APPROVED_RUN_IDS
            and run_dir.name in requested
        ):
            selected.append(run_dir)
    return sorted(selected)


def validate_run_scope(
    run_dir: Path,
    metadata: dict[str, str],
    expected_scope: tuple[str, str] | None,
) -> None:
    """Cross-check selected path scope against the independently parsed manifest."""
    if expected_scope is None:
        return

    expected_mode, expected_server = expected_scope
    if (
        run_dir.parent.parent.name != expected_mode
        or run_dir.parent.name != expected_server
    ):
        raise ValueError(
            f"run directory is outside selected scope "
            f"{expected_mode}/{expected_server}: {run_dir}"
        )
    actual_mode = metadata.get("account_mode")
    actual_server = metadata.get("server")
    if actual_mode != expected_mode or actual_server != expected_server:
        raise ValueError(
            f"manifest scope mismatch for {run_dir}: "
            f"expected {expected_mode}/{expected_server}, "
            f"found {actual_mode!r}/{actual_server!r}"
        )



def insert_symbol_specs_from_bytes(
    db: sqlite3.Connection, run_id: str, filename: str, source_hash: str, data: bytes
) -> None:
    if filename != "symbols.csv":
        return
    import io
    text_data = data.decode("utf-8-sig", errors="strict")
    _headers, rows = read_csv_records(io.StringIO(text_data, newline=""))
    for row in rows:
        if row.is_blank:
            continue
        db.execute(
            """
            INSERT OR IGNORE INTO symbol_specs
            (run_id, source_sha256, observed_server_time_calculated, reason, symbol, spec_fingerprint, row_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, source_hash,
                row.get("observed_server_time_calculated"), row.get("reason"),
                row.get("symbol"),
                hashlib.sha256(canonical_csv_row_json(row).encode("utf-8")).hexdigest(),
                canonical_csv_row_json(row),
            ),
        )


def insert_quality_events_from_bytes(
    db: sqlite3.Connection, run_id: str, filename: str, source_hash: str, data: bytes
) -> None:
    if filename != "events.csv":
        return
    import io
    text_data = data.decode("utf-8-sig", errors="strict")
    _headers, rows = read_csv_records(io.StringIO(text_data, newline=""))
    for row in rows:
        row_number = row.csv_record_number
        if row.is_blank:
            continue
        db.execute(
            """
            INSERT OR IGNORE INTO quality_events
            (run_id, source_sha256, row_fingerprint, row_number, capture_server_time_calculated,
             last_quote_server_time, code, symbol, detail, batch_sequence, interval_start_msc, interval_end_msc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, source_hash,
                hashlib.sha256(canonical_csv_row_json(row).encode("utf-8")).hexdigest(),
                row_number, row.get("capture_server_time_calculated"), row.get("last_quote_server_time"),
                row.get("code"), row.get("symbol"), row.get("detail"),
                optional_csv_row_int(row, "batch_sequence"),
                optional_csv_row_int(row, "interval_start_msc"),
                optional_csv_row_int(row, "interval_end_msc"),
            ),
        )



def ensure_event_occurrences_from_verified_archive(
    db: sqlite3.Connection,
    archive_root: Path,
    *,
    run_id: str,
    relative_path: str,
    digest: str,
    soid: str | None,
    now: str,
) -> None:
    """Insert occurrences only after gzip/hash/size verification. Records gaps on failure."""
    so_row = None
    if soid:
        so_row = db.execute(
            "SELECT archive_path, sha256, original_size, source_object_id FROM source_objects "
            "WHERE source_object_id=?",
            (soid,),
        ).fetchone()
    if so_row is None:
        so_row = db.execute(
            "SELECT archive_path, sha256, original_size, source_object_id FROM source_objects "
            "WHERE run_id=? AND relative_path=? AND sha256=?",
            (run_id, relative_path, digest),
        ).fetchone()
    if so_row is None:
        from archive_catalogue import record_recovery_gap
        record_recovery_gap(
            db, run_id=run_id, source_relative_path=relative_path,
            reason="MISSING_SOURCE_OBJECT",
            detail="no source_objects row for verified occurrence insert",
        )
        return
    apath, exp_sha, exp_size, obj_id = so_row
    findings = verify_archived_gzip(archive_root, apath, exp_sha, exp_size)
    if findings:
        from archive_catalogue import record_recovery_gap
        record_recovery_gap(
            db, run_id=run_id, source_relative_path=relative_path,
            reason=";".join(findings),
            detail=f"archive failed verification: {apath}",
        )
        db.execute(
            """
            INSERT INTO archive_integrity_findings
            (finding_code, object_kind, object_id, archive_path, detail, observed_utc)
            VALUES (?, 'source_object', ?, ?, ?, ?)
            """,
            (findings[0], obj_id, apath, f"occurrence path: {';'.join(findings)}", now),
        )
        return
    path = safe_join(archive_root, *Path(apath).parts)
    with gzip.open(path, "rb") as zf:
        data = zf.read()
    if hashlib.sha256(data).hexdigest() != exp_sha or len(data) != exp_size:
        from archive_catalogue import record_recovery_gap
        record_recovery_gap(
            db, run_id=run_id, source_relative_path=relative_path,
            reason="HASH_MISMATCH",
            detail="post-verify read mismatch",
        )
        return
    insert_event_occurrences_from_bytes(
        db, run_id=run_id, source_relative_path=relative_path,
        source_object_id=obj_id, source_sha256=exp_sha, data=data,
        minimum_new_record_number=2,
    )



def process_run(
    run_dir: Path,
    archive_root: Path,
    db: sqlite3.Connection,
    settle_seconds: float,
    *,
    expected_scope: tuple[str, str] | None = None,
) -> tuple[int, int, int]:
    source_run_id, metadata = parse_run_metadata(run_dir)
    mode = metadata.get("account_mode", "UNKNOWN")
    server = metadata.get("server", "UNKNOWN")
    validate_run_scope(run_dir, metadata, expected_scope)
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
    if tick_set_complete:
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
            original_size = source.stat().st_size
            archive_rel = relative_archive_path(mode, server, source_run_id, relative, digest)
            destination = archive_root / archive_rel

            plan = plan_source_observation(
                db,
                run_id=run_id,
                relative_path=str(relative),
                observed_sha256=digest,
                observed_size=original_size,
                archive_root=archive_root,
                observed_path=source,
            )
            if plan.relationship == "UNCHANGED":
                soid = plan.source_object_id
                if not soid:
                    raise ArchiveObjectConflict(
                        f"unchanged source has no source_object_id: {run_id}/{relative}"
                    )
                source_object = db.execute(
                    """
                    SELECT archive_path, sha256, original_size, header_fingerprint
                    FROM source_objects WHERE source_object_id=?
                    """,
                    (soid,),
                ).fetchone()
                if source_object is None:
                    raise ArchiveObjectConflict(
                        f"unchanged source object is missing from catalogue: {soid}"
                    )
                stored_archive_path, stored_sha256, stored_size, stored_header_fp = source_object
                if stored_sha256 != digest or stored_size != original_size:
                    raise ArchiveObjectConflict(
                        f"unchanged source object metadata conflicts with observed bytes: {soid}"
                    )
                if stored_header_fp is None:
                    # Historical NULL: verify the immutable gzip before backfilling.
                    _archived_data, header_fp = read_verified_archived_csv(
                        archive_root, stored_archive_path, digest, original_size
                    )
                else:
                    # The source hash equals the registered immutable object hash;
                    # compare its parsed header without decompressing the archive
                    # on every ordinary unchanged rescan.
                    header_fp = header_fingerprint(inspection.headers)
                soid = commit_source_observation(
                    db, plan, run_id=run_id, relative_path=str(relative),
                    observed_sha256=digest, observed_size=original_size,
                    archive_path=stored_archive_path, record_count=inspection.row_count,
                    header_fp=header_fp,
                )
                if source.name == "events.csv":
                    ensure_event_occurrences_from_verified_archive(
                        db, archive_root,
                        run_id=run_id, relative_path=str(relative),
                        digest=digest, soid=soid, now=now,
                    )
                skipped += 1
                continue

            existing = db.execute(
                """
                SELECT archive_path, original_size FROM chunks
                WHERE run_id=? AND relative_path=? AND sha256=?
                """,
                (run_id, str(relative), digest),
            ).fetchone()

            if existing:
                stored_archive_path, stored_size = existing
                if stored_size != original_size:
                    raise ArchiveObjectConflict(
                        f"existing chunk size conflicts with source: {run_id}/{relative}"
                    )
                existing_source_object = None
                if plan.source_object_id:
                    existing_source_object = db.execute(
                        "SELECT header_fingerprint FROM source_objects WHERE source_object_id=?",
                        (plan.source_object_id,),
                    ).fetchone()
                if existing_source_object is not None and existing_source_object[0] is not None:
                    header_fp = header_fingerprint(inspection.headers)
                else:
                    _archived_data, header_fp = read_verified_archived_csv(
                        archive_root, stored_archive_path, digest, original_size
                    )
                soid = commit_source_observation(
                    db, plan, run_id=run_id, relative_path=str(relative),
                    observed_sha256=digest, observed_size=original_size,
                    archive_path=stored_archive_path, record_count=inspection.row_count,
                    header_fp=header_fp,
                )
                if source.name == "events.csv":
                    ensure_event_occurrences_from_verified_archive(
                        db, archive_root,
                        run_id=run_id, relative_path=str(relative),
                        digest=digest, soid=soid, now=now,
                    )
                skipped += 1
                continue

            copied = gzip_copy_immutable(source, destination, archive_root=archive_root, expected_sha256=digest)
            if copied is None:
                skipped += 1
                continue
            copy_hash, original_size, newly_created = copied
            if copy_hash != digest:
                # Never delete existing archive evidence
                raise ArchiveObjectConflict(
                    f"archived hash {copy_hash} != source hash {digest} for {source}; "
                    f"existing object preserved at {destination}"
                )

            # Read the published object back, verify gzip CRC/size/hash, and
            # derive the schema fingerprint from those exact immutable bytes.
            archived_data, header_fp = read_verified_archived_csv(
                archive_root, archive_rel, digest, original_size
            )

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
            soid = commit_source_observation(
                db, plan, run_id=run_id, relative_path=str(relative),
                observed_sha256=digest, observed_size=original_size,
                archive_path=str(archive_rel), record_count=inspection.row_count,
                header_fp=header_fp,
            )
            # All content-dependent records from verified archived bytes
            insert_symbol_specs_from_bytes(db, run_id, source.name, digest, archived_data)
            insert_quality_events_from_bytes(db, run_id, source.name, digest, archived_data)
            if source.name == "events.csv":
                insert_event_occurrences_from_bytes(
                    db, run_id=run_id, source_relative_path=str(relative),
                    source_object_id=soid, source_sha256=digest, data=archived_data,
                    minimum_new_record_number=2,
                )
            archived += 1

        issues_count += insert_run_quality_issues(db, run_id, run_tick_issues, now)
        affected_symbols = {issue.symbol for issue in run_tick_issues}
        for symbol in affected_symbols:
            for relative_tick_path in tick_paths_by_symbol.get(symbol, set()):
                db.execute(
                    "UPDATE chunks SET validation_status='degraded' WHERE run_id=? AND relative_path=?",
                    (run_id, relative_tick_path),
                )

        findings = {
            "ingest_issues_count": issues_count,
            "tick_issues": [
                {"symbol": i.symbol, "code": i.issue_code, "detail": i.detail}
                for i in run_tick_issues
            ],
            "archived": archived,
            "skipped": skipped,
        }
        record_run_assessments(db, run_id=run_id, findings=findings, scope="run")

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
    parser.add_argument("--account-mode", choices=("DEMO", "LIVE"),
                        help="Select one source account mode; must be paired with --server")
    parser.add_argument("--server",
                        help="Select one exact broker server; must be paired with --account-mode")
    parser.add_argument(
        "--run-id",
        action="append",
        dest="run_ids",
        metavar="RUN_ID",
        help="Select an approved source run; may be repeated",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Parse selected run manifests and count stable/unstable CSV files only; "
            "does not inspect CSV rows, hash/copy files, or create the archive/catalogue"
        ),
    )
    args = parser.parse_args()

    if (args.account_mode is None) != (args.server is None):
        parser.error("--account-mode and --server must be supplied together")
    expected_scope = (
        (args.account_mode, args.server)
        if args.account_mode is not None and args.server is not None
        else None
    )
    if expected_scope is not None and expected_scope != EXPECTED_SCOPE:
        parser.error(
            f"only the exact source scope {EXPECTED_MODE}/{EXPECTED_SERVER} is admitted"
        )
    if args.run_ids and len(args.run_ids) != len(set(args.run_ids)):
        parser.error("--run-id must not be repeated with the same value")
    if args.run_ids:
        unknown_run_ids = sorted(set(args.run_ids) - APPROVED_RUN_IDS)
        if unknown_run_ids:
            parser.error(
                "unapproved --run-id value(s): " + ",".join(unknown_run_ids)
            )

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

    discovered_runs = find_run_directories(source_root)
    runs = filter_approved_run_directories(source_root, discovered_runs, args.run_ids)
    if args.run_ids and len(runs) != len(args.run_ids):
        missing = sorted(set(args.run_ids) - {run.name for run in runs})
        print(
            "ERROR: requested approved run directory not found: " + ",".join(missing),
            file=sys.stderr,
        )
        return 2
    if not runs:
        print(
            "ERROR: no approved HFM LIVE/HFMarketsKE-Live2 source runs "
            f"found beneath {source_root}",
            file=sys.stderr,
        )
        return 2
    if expected_scope is None:
        expected_scope = EXPECTED_SCOPE

    total_archived = total_skipped = total_issues = 0
    total_stable_csv = total_unstable_csv = 0

    if args.dry_run:
        for run_dir in runs:
            try:
                run_id, metadata = parse_run_metadata(run_dir)
                validate_run_scope(run_dir, metadata, expected_scope)
                validate_approved_run(run_dir, metadata, source_root)
                csv_files = sorted(
                    path for path in run_dir.rglob("*.csv") if path.is_file()
                )
                stable_count = sum(
                    1 for path in csv_files
                    if stable_stat(path, args.settle_seconds) is not None
                )
                unstable_count = len(csv_files) - stable_count
                total_stable_csv += stable_count
                total_unstable_csv += unstable_count
                print(
                    f"RUN {metadata.get('account_mode')}|{metadata.get('server')}|{run_id} "
                    f"stable_csv_files={stable_count} unstable_csv_files={unstable_count}"
                )
            except (OSError, ValueError, sqlite3.Error, RuntimeError, CatalogueCrash) as exc:
                print(f"ERROR run={run_dir}: {exc}", file=sys.stderr)
                total_issues += 1

        print(
            f"DRY_RUN_SUMMARY selected_runs={len(runs)} "
            f"stable_csv_files={total_stable_csv} "
            f"unstable_csv_files={total_unstable_csv} errors={total_issues}"
        )
        return 1 if total_issues else 0

    # For an explicitly scoped archive bootstrap, validate every selected
    # manifest before connect_database can create the archive root or catalogue.
    if expected_scope is not None:
        preflight_errors = 0
        for run_dir in runs:
            try:
                _, metadata = parse_run_metadata(run_dir)
                validate_run_scope(run_dir, metadata, expected_scope)
                validate_approved_run(run_dir, metadata, source_root)
            except (OSError, ValueError, sqlite3.Error, RuntimeError, CatalogueCrash) as exc:
                print(f"ERROR preflight run={run_dir}: {exc}", file=sys.stderr)
                preflight_errors += 1
        if preflight_errors:
            print(
                f"REFUSING ARCHIVE WRITE: selected_scope={expected_scope[0]}/{expected_scope[1]} "
                f"selected_runs={len(runs)} preflight_errors={preflight_errors}",
                file=sys.stderr,
            )
            return 1
        if (
            len(runs) != len(APPROVED_RUN_IDS)
            or {run.name for run in runs} != APPROVED_RUN_IDS
        ):
            print(
                "REFUSING ARCHIVE WRITE: non-dry-run ingestion requires exactly "
                f"the nine approved run IDs; selected={','.join(run.name for run in runs)}",
                file=sys.stderr,
            )
            return 1

    db_path = archive_root / "index.sqlite3"
    db = connect_database(db_path)
    try:
        for run_dir in runs:
            try:
                archived, skipped, issues = process_run(
                    run_dir, archive_root, db, args.settle_seconds,
                    expected_scope=expected_scope,
                )
                total_archived += archived
                total_skipped += skipped
                total_issues += issues
                print(
                    f"RUN {run_dir.name}: archived={archived} skipped_or_unstable={skipped} "
                    f"validation_issues={issues}"
                )
            except (OSError, ValueError, sqlite3.Error, RuntimeError, CatalogueCrash) as exc:
                print(f"ERROR run={run_dir}: {exc}", file=sys.stderr)
                total_issues += 1

        # Let selected runs adopt matching, verified gzip objects left by a prior
        # SQLite rollback before classifying any still-unreferenced objects.
        recovery_actions = recover_unreferenced_archive_objects(db, archive_root)
        if recovery_actions:
            print(f"ARCHIVE_RECOVERY findings={len(recovery_actions)}")

        findings = verify_catalogue_integrity(db, archive_root)
        if findings:
            print(f"INTEGRITY findings={len(findings)}")
        reconstruct_quality_event_occurrences(db, archive_root)
        db.commit()
    finally:
        db.close()

    print(
        f"SUMMARY archived={total_archived} skipped_or_unstable={total_skipped} "
        f"validation_issues={total_issues} index={db_path}"
    )
    return 1 if total_issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
