"""Verified streaming writer for HFM LIVE XAUUSD tick archive objects.

Pass write_tick_archive_facts directly to source_admission.apply_snapshot or
reconcile_quarantine. It writes occurrence quality and typed facts through
DuckDB Appenders on the caller's open transaction; it never commits or moves a
source checkpoint.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import os
import stat
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import BinaryIO

import duckdb

from archive_catalogue import safe_join, source_object_id
from csv_records import read_csv_records
from source_admission import FactWriteContext, FactWriteResult
from tick_fact_storage import (
    TickRowStructuralError,
    convert_tick_row,
    tick_header_fingerprint,
    validate_tick_v1_header,
)

EXPECTED_ACCOUNT_MODE = "LIVE"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_NAMESPACE = "hfm-mt5-ticks-v1"
APPENDER_BATCH_SIZE = 4096
HASH_BLOCK_SIZE = 1024 * 1024


@dataclass
class TickArchiveWriteStats:
    """Opt-in in-memory timing and row accounting for one archive write."""

    compressed_bytes: int = 0
    decompressed_bytes: int = 0
    observed_records: int = 0
    complete_records: int = 0
    appended_occurrences: int = 0
    stream_elapsed_ns: int = 0
    quality_appender_flush_ns: int = 0
    quality_appender_batch_rows: list[int] = field(default_factory=list)
    quality_rows_appended: int = 0
    max_quality_batch_rows: int = 0
    fact_appender_flush_ns: int = 0
    fact_appender_batch_rows: list[int] = field(default_factory=list)
    fact_rows_appended: int = 0
    max_fact_batch_rows: int = 0
    persisted_range_verify_ns: int = 0
    persisted_occurrence_rows: int = 0
    persisted_accepted_rows: int = 0
    persisted_degraded_rows: int = 0
    persisted_rejected_rows: int = 0
    persisted_fact_rows: int = 0


class TickArchiveWriteError(RuntimeError):
    """The verified archive cannot be streamed into the normalized tick store."""


class _HashingRawReader(io.RawIOBase):
    """Hash decompressed gzip bytes while the CSV parser consumes the same stream."""

    def __init__(self, source: BinaryIO, *, prefix_limit: int) -> None:
        super().__init__()
        if prefix_limit < 0:
            raise ValueError("prefix_limit must be non-negative")
        self._source = source
        self._prefix_limit = prefix_limit
        self.full_digest = hashlib.sha256()
        self.prefix_digest = hashlib.sha256()
        self.total_bytes = 0
        self.prefix_bytes = 0
        self.last_byte: int | None = None

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: bytearray | memoryview) -> int:
        if self.closed:
            raise ValueError("I/O operation on closed hashing reader")
        data = self._source.read(len(buffer))
        if not data:
            return 0

        size = len(data)
        buffer[:size] = data
        self.full_digest.update(data)
        self.total_bytes += size
        self.last_byte = data[-1]

        remaining = self._prefix_limit - self.prefix_bytes
        if remaining > 0:
            prefix_chunk = data[:remaining]
            self.prefix_digest.update(prefix_chunk)
            self.prefix_bytes += len(prefix_chunk)
        return size

    def close(self) -> None:
        if not self.closed:
            try:
                self._source.close()
            finally:
                super().close()


def _validate_context_source(context: FactWriteContext) -> tuple[str, Path]:
    key = context.key
    source = context.verified_source
    run_parts = key.run_id.split("|")
    if (
        key.source_namespace != EXPECTED_NAMESPACE
        or len(run_parts) != 3
        or run_parts[0] != EXPECTED_ACCOUNT_MODE
        or run_parts[1] != EXPECTED_SERVER
        or not run_parts[2]
    ):
        raise TickArchiveWriteError(
            "writer accepts only the exact LIVE / HFMarketsKE-Live2 tick namespace"
        )
    relative_source = PurePosixPath(key.source_relative_path)
    if (
        relative_source.is_absolute()
        or ".." in relative_source.parts
        or "\\" in key.source_relative_path
        or relative_source.as_posix() != key.source_relative_path
        or not relative_source.name.startswith("ticks_XAUUSD_")
        or not relative_source.name.endswith(".csv")
    ):
        raise TickArchiveWriteError(
            "source_relative_path is not an HFM XAUUSD tick CSV path"
        )

    expected_object_id = source_object_id(
        key.run_id,
        key.source_relative_path,
        source.sha256,
    )
    if expected_object_id != source.source_object_id:
        raise TickArchiveWriteError(
            "verified archive source_object_id does not match run/path/SHA-256"
        )

    archive_root = Path(source.archive_root)
    archive_relative = PurePosixPath(source.archive_relative_path)
    try:
        path = safe_join(archive_root, *archive_relative.parts)
    except (OSError, ValueError) as exc:
        raise TickArchiveWriteError(f"unsafe verified archive path: {exc}") from exc
    return run_parts[2], path


def _verify_persisted_range(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
) -> tuple[int, int, int, int]:
    """Independently query the in-transaction ledger/facts before returning success."""
    expected = context.expected_occurrence_count
    if expected == 0:
        return 0, 0, 0, 0

    source = context.verified_source
    start = context.expected_ordinal_start
    end = context.expected_ordinal_end
    quality = db.execute(
        """
        SELECT
            COUNT(*),
            MIN(data_record_ordinal),
            MAX(data_record_ordinal),
            COUNT(*) FILTER (WHERE quality_status='ACCEPTED'),
            COUNT(*) FILTER (WHERE quality_status='DEGRADED'),
            COUNT(*) FILTER (WHERE quality_status='REJECTED'),
            COUNT(*) FILTER (
                WHERE source_object_id <> ? OR source_sha256 <> ?
            )
        FROM tick_occurrence_quality
        WHERE source_epoch_id=? AND data_record_ordinal BETWEEN ? AND ?
        """,
        (
            source.source_object_id,
            source.sha256,
            context.source_epoch_id,
            start,
            end,
        ),
    ).fetchone()
    occurrence_count, minimum, maximum, accepted, degraded, rejected, bad_source = quality
    if (
        occurrence_count != expected
        or minimum != start
        or maximum != end
        or bad_source != 0
        or accepted + degraded + rejected != expected
    ):
        raise TickArchiveWriteError(
            "persisted occurrence ledger is incomplete or has mismatched provenance: "
            f"expected={expected} range={start}-{end} "
            f"observed={occurrence_count} range={minimum}-{maximum} "
            f"accepted={accepted} degraded={degraded} rejected={rejected} "
            f"bad_source={bad_source}"
        )

    fact_count = db.execute(
        """
        SELECT COUNT(*)
        FROM tick_facts
        WHERE source_epoch_id=? AND data_record_ordinal BETWEEN ? AND ?
        """,
        (context.source_epoch_id, start, end),
    ).fetchone()[0]
    mismatched_fact_parents = db.execute(
        """
        SELECT COUNT(*)
        FROM tick_occurrence_quality AS q
        LEFT JOIN tick_facts AS f
          ON f.source_epoch_id=q.source_epoch_id
         AND f.data_record_ordinal=q.data_record_ordinal
        WHERE q.source_epoch_id=?
          AND q.data_record_ordinal BETWEEN ? AND ?
          AND (
            (q.quality_status IN ('ACCEPTED','DEGRADED') AND f.source_epoch_id IS NULL)
            OR
            (q.quality_status='REJECTED' AND f.source_epoch_id IS NOT NULL)
          )
        """,
        (context.source_epoch_id, start, end),
    ).fetchone()[0]
    if fact_count != accepted + degraded or mismatched_fact_parents != 0:
        raise TickArchiveWriteError(
            "persisted tick facts do not match the ACCEPTED/DEGRADED occurrence ledger: "
            f"facts={fact_count} accepted={accepted} degraded={degraded} "
            f"parent_mismatches={mismatched_fact_parents}"
        )
    return occurrence_count, accepted, degraded, rejected


def write_tick_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    batch_size: int = APPENDER_BATCH_SIZE,
    stats: TickArchiveWriteStats | None = None,
) -> FactWriteResult:
    """Stream one verified gzip object into quality/fact tables within caller txn.

    The entire current archive is parsed and hashed. For APPEND, previously
    accepted logical records are validated but not reinserted; the raw-byte
    prefix is independently checked against the existing checkpoint.
    """
    if (
        not isinstance(batch_size, int)
        or isinstance(batch_size, bool)
        or batch_size < 1
        or batch_size > APPENDER_BATCH_SIZE
    ):
        raise ValueError(f"batch_size must be between 1 and {APPENDER_BATCH_SIZE}")
    if stats is not None and not isinstance(stats, TickArchiveWriteStats):
        raise TypeError("stats must be a TickArchiveWriteStats instance or None")

    expected_run_id, archive_path = _validate_context_source(context)
    source = context.verified_source
    before_path_stat = archive_path.stat()
    if not stat.S_ISREG(before_path_stat.st_mode) or archive_path.is_symlink():
        raise TickArchiveWriteError("verified archive object is not a regular non-symlink file")

    previous_size = context.previous_accepted_original_size
    previous_hash = context.previous_accepted_prefix_sha256
    if previous_size < 0 or previous_size > source.original_size:
        raise TickArchiveWriteError("accepted source prefix size is outside the current archive")
    if previous_size == 0:
        if previous_hash is not None:
            raise TickArchiveWriteError("empty accepted prefix must not have a SHA-256")
    elif (
        not isinstance(previous_hash, str)
        or len(previous_hash) != 64
        or any(character not in "0123456789abcdef" for character in previous_hash)
    ):
        raise TickArchiveWriteError("accepted source prefix SHA-256 is invalid")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    file_descriptor = os.open(str(archive_path), flags)
    occurrence_rows: list[tuple[object, ...]] = []
    fact_rows: list[tuple[object, ...]] = []
    observed_records = 0
    complete_records = 0
    incomplete_tail = False
    new_occurrence_count = 0
    sentinel = object()
    opened_compressed_bytes: int | None = None
    stream_started_ns: int | None = None
    hashing_reader: _HashingRawReader | None = None

    try:
        with os.fdopen(file_descriptor, "rb", closefd=True) as raw_file:
            opened_stat = os.fstat(raw_file.fileno())
            if (
                not stat.S_ISREG(opened_stat.st_mode)
                or (
                    opened_stat.st_dev,
                    opened_stat.st_ino,
                )
                != (
                    before_path_stat.st_dev,
                    before_path_stat.st_ino,
                )
            ):
                raise TickArchiveWriteError(
                    "archive object changed between safe path validation and open"
                )

            opened_compressed_bytes = opened_stat.st_size
            if stats is not None:
                stream_started_ns = time.perf_counter_ns()

            gzip_stream = gzip.GzipFile(fileobj=raw_file, mode="rb")
            hashing_reader = _HashingRawReader(
                gzip_stream,
                prefix_limit=previous_size,
            )
            try:
                with io.BufferedReader(
                    hashing_reader,
                    buffer_size=HASH_BLOCK_SIZE,
                ) as buffered:
                    with io.TextIOWrapper(
                        buffered,
                        encoding="utf-8-sig",
                        errors="strict",
                        newline="",
                    ) as text_stream:
                        headers, records = read_csv_records(text_stream)
                        try:
                            validate_tick_v1_header(headers)
                        except TickRowStructuralError as exc:
                            raise TickArchiveWriteError(
                                f"tick source header does not match ordered v1 schema: {exc}"
                            ) from exc
                        header_fingerprint = tick_header_fingerprint(headers)
                        if header_fingerprint != source.header_fingerprint:
                            raise TickArchiveWriteError(
                                "streamed tick header fingerprint differs from verified descriptor"
                            )

                        def flush_batch() -> None:
                            # Do not keep two Appenders active on one connection.
                            # Each Appender is scoped to one table; sequential
                            # open/flush/close preserves the caller's transaction.
                            if occurrence_rows:
                                batch_rows = len(occurrence_rows)
                                flush_started_ns = (
                                    time.perf_counter_ns() if stats is not None else 0
                                )
                                with db.appender("tick_occurrence_quality") as quality_appender:
                                    quality_appender.append_rows(occurrence_rows)
                                    quality_appender.flush()
                                if stats is not None:
                                    stats.quality_appender_flush_ns += (
                                        time.perf_counter_ns() - flush_started_ns
                                    )
                                    stats.quality_appender_batch_rows.append(batch_rows)
                                    stats.quality_rows_appended += batch_rows
                                    stats.max_quality_batch_rows = max(
                                        stats.max_quality_batch_rows, batch_rows
                                    )
                            if fact_rows:
                                batch_rows = len(fact_rows)
                                flush_started_ns = (
                                    time.perf_counter_ns() if stats is not None else 0
                                )
                                with db.appender("tick_facts") as fact_appender:
                                    fact_appender.append_rows(fact_rows)
                                    fact_appender.flush()
                                if stats is not None:
                                    stats.fact_appender_flush_ns += (
                                        time.perf_counter_ns() - flush_started_ns
                                    )
                                    stats.fact_appender_batch_rows.append(batch_rows)
                                    stats.fact_rows_appended += batch_rows
                                    stats.max_fact_batch_rows = max(
                                        stats.max_fact_batch_rows, batch_rows
                                    )
                            occurrence_rows.clear()
                            fact_rows.clear()

                        row_iterator = iter(records)
                        while True:
                            try:
                                row = next(row_iterator)
                            except StopIteration:
                                break
                            except csv.Error as exc:
                                if (
                                    str(exc) == "unexpected end of data"
                                    and not source.ends_with_line_terminator
                                ):
                                    observed_records += 1
                                    incomplete_tail = True
                                    break
                                raise TickArchiveWriteError(
                                    f"malformed tick CSV quoting/structure: {exc}"
                                ) from exc

                            observed_records += 1
                            ordinal = row.data_record_ordinal
                            if row.is_blank:
                                raise TickArchiveWriteError(
                                    f"blank logical tick record at ordinal {ordinal}"
                                )
                            if row.has_surplus_fields:
                                raise TickArchiveWriteError(
                                    f"surplus CSV fields at logical tick ordinal {ordinal}"
                                )
                            if row.has_missing_fields or any(
                                value is None for value in row.values()
                            ):
                                if not source.ends_with_line_terminator:
                                    try:
                                        following = next(row_iterator, sentinel)
                                    except csv.Error as exc:
                                        raise TickArchiveWriteError(
                                            f"malformed CSV after short row at ordinal {ordinal}: {exc}"
                                        ) from exc
                                    if following is sentinel:
                                        incomplete_tail = True
                                        break
                                raise TickArchiveWriteError(
                                    f"incomplete non-terminal tick row at ordinal {ordinal}"
                                )

                            expected_ordinal = complete_records + 1
                            if ordinal != expected_ordinal:
                                raise TickArchiveWriteError(
                                    "logical CSV ordinal discontinuity: "
                                    f"expected={expected_ordinal} observed={ordinal}"
                                )

                            try:
                                converted = convert_tick_row(
                                    row,
                                    data_record_ordinal=ordinal,
                                    expected_run_id=expected_run_id,
                                )
                            except TickRowStructuralError as exc:
                                raise TickArchiveWriteError(
                                    f"tick source identity/shape failure at ordinal {ordinal}: {exc}"
                                ) from exc

                            complete_records += 1
                            if ordinal <= context.previous_accepted_record_count:
                                continue

                            expected_new_ordinal = (
                                context.expected_ordinal_start + new_occurrence_count
                            )
                            if ordinal != expected_new_ordinal:
                                raise TickArchiveWriteError(
                                    "new tick occurrence is outside the expected append suffix: "
                                    f"expected={expected_new_ordinal} observed={ordinal}"
                                )

                            occurrence_rows.append(
                                (
                                    context.source_epoch_id,
                                    ordinal,
                                    source.source_object_id,
                                    source.sha256,
                                    converted.occurrence.quality_status,
                                    converted.occurrence.issue_codes_json,
                                )
                            )
                            if converted.fact_values is not None:
                                fact_rows.append(
                                    (
                                        context.source_epoch_id,
                                        ordinal,
                                        *converted.fact_values,
                                    )
                                )
                            new_occurrence_count += 1

                            if len(occurrence_rows) >= batch_size:
                                flush_batch()

                        # A final tail candidate is not an occurrence. It is
                        # represented in the full-object digest/checkpoint,
                        # but becomes a fact only when a later revision completes it.
                        remainder = text_stream.read()
                        if remainder:
                            raise TickArchiveWriteError(
                                "unparsed bytes remain after the final logical CSV record"
                            )
                        flush_batch()
            finally:
                # TextIOWrapper/BufferedReader closes the hashing reader, which
                # closes gzip_stream. Calling close again is safe.
                if not hashing_reader.closed:
                    hashing_reader.close()

            after_open_stat = os.fstat(raw_file.fileno())
            after_path_stat = archive_path.stat()
            if (
                opened_stat.st_dev != after_open_stat.st_dev
                or opened_stat.st_ino != after_open_stat.st_ino
                or opened_stat.st_size != after_open_stat.st_size
                or opened_stat.st_mtime_ns != after_open_stat.st_mtime_ns
                or after_open_stat.st_dev != after_path_stat.st_dev
                or after_open_stat.st_ino != after_path_stat.st_ino
                or after_open_stat.st_size != after_path_stat.st_size
                or after_open_stat.st_mtime_ns != after_path_stat.st_mtime_ns
            ):
                raise TickArchiveWriteError("immutable archive object changed while it was being parsed")

            actual_sha256 = hashing_reader.full_digest.hexdigest()
            if (
                hashing_reader.total_bytes != source.original_size
                or actual_sha256 != source.sha256
            ):
                raise TickArchiveWriteError(
                    "streamed archive decompressed hash/size differs from verified source descriptor: "
                    f"size={hashing_reader.total_bytes}/{source.original_size} "
                    f"sha256={actual_sha256}/{source.sha256}"
                )
            if (hashing_reader.last_byte in (0x0A, 0x0D)) != source.ends_with_line_terminator:
                raise TickArchiveWriteError(
                    "archive final line-terminator state differs from verified source descriptor"
                )
            if complete_records != source.complete_record_count:
                raise TickArchiveWriteError(
                    "streamed complete tick count differs from verified source descriptor: "
                    f"complete={complete_records}/{source.complete_record_count}"
                )
            if observed_records != source.observed_record_count:
                raise TickArchiveWriteError(
                    "streamed observed logical tick count differs from verified source descriptor: "
                    f"observed={observed_records}/{source.observed_record_count}"
                )
            if incomplete_tail != (observed_records > complete_records):
                raise TickArchiveWriteError("incomplete-tail classification differs from streamed row accounting")
            if hashing_reader.prefix_bytes != previous_size:
                raise TickArchiveWriteError(
                    "current archive is shorter than the previously accepted raw-byte prefix"
                )
            if previous_size and hashing_reader.prefix_digest.hexdigest() != previous_hash:
                raise TickArchiveWriteError(
                    "current archive bytes do not match the accepted checkpoint prefix"
                )
            if new_occurrence_count != context.expected_occurrence_count:
                raise TickArchiveWriteError(
                    "streamed append suffix count differs from admission context: "
                    f"expected={context.expected_occurrence_count} actual={new_occurrence_count}"
                )
            if new_occurrence_count:
                committed_start = context.expected_ordinal_start
                committed_end = context.expected_ordinal_end
            else:
                committed_start = committed_end = None

            if stats is not None:
                if stream_started_ns is None or hashing_reader is None:
                    raise RuntimeError("writer metrics timing state was not initialized")
                stats.stream_elapsed_ns += time.perf_counter_ns() - stream_started_ns
                stats.compressed_bytes += opened_compressed_bytes or 0
                stats.decompressed_bytes += hashing_reader.total_bytes
                stats.observed_records += observed_records
                stats.complete_records += complete_records
                stats.appended_occurrences += new_occurrence_count

    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise TickArchiveWriteError(f"gzip integrity/CRC failure: {exc}") from exc
    except UnicodeError as exc:
        raise TickArchiveWriteError(f"tick CSV is not valid UTF-8-SIG: {exc}") from exc
    except OSError as exc:
        raise TickArchiveWriteError(f"cannot read immutable tick archive: {exc}") from exc

    verify_started_ns = time.perf_counter_ns() if stats is not None else 0
    occurrence_count, accepted_count, degraded_count, rejected_count = _verify_persisted_range(
        db,
        context,
    )
    fact_count = accepted_count + degraded_count
    if stats is not None:
        stats.persisted_range_verify_ns += time.perf_counter_ns() - verify_started_ns
        stats.persisted_occurrence_rows += occurrence_count
        stats.persisted_accepted_rows += accepted_count
        stats.persisted_degraded_rows += degraded_count
        stats.persisted_rejected_rows += rejected_count
        stats.persisted_fact_rows += fact_count
    return FactWriteResult(
        source_epoch_id=context.source_epoch_id,
        source_object_id=source.source_object_id,
        source_sha256=source.sha256,
        original_size=source.original_size,
        header_fingerprint=source.header_fingerprint,
        complete_record_count=source.complete_record_count,
        committed_ordinal_start=committed_start,
        committed_ordinal_end=committed_end,
        occurrence_count=occurrence_count,
        accepted_count=accepted_count,
        degraded_count=degraded_count,
        rejected_count=rejected_count,
        fact_count=fact_count,
    )
