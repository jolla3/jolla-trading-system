"""Bounded writer for explicitly supported collector CSV source families.

This is not a plugin framework. Callers must pass one of the explicitly
allow-listed collector contracts and their dedicated quality/fact tables.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
import re
import stat
import zlib
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Callable, Mapping

import duckdb

from archive_catalogue import header_fingerprint, safe_join, source_object_id
from collector_csv_common import (
    CollectorRowConversion,
    CollectorRowStructuralError,
    conversion,
)
from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_CONTRACT,
    COMPLETED_BAR_SOURCE_CONTRACT,
    FORMING_BAR_SAMPLE_SOURCE_CONTRACT,
    SESSIONS_SOURCE_CONTRACT,
    SYMBOL_SPECIFICATION_SOURCE_CONTRACT,
    COLLECTOR_EVENTS_SOURCE_CONTRACT,
    KNOWN_V105_MALFORMED_EVENT_SHA256,
    MANIFEST_HISTORY_SOURCE_CONTRACT,
    POLL_METRICS_SOURCE_CONTRACT,
    QUOTE_SNAPSHOT_SOURCE_CONTRACT,
    CsvSourceContract,
    validate_source_key,
)
from csv_records import read_csv_records
from source_admission import FactWriteContext, FactWriteResult

APPENDER_BATCH_SIZE = 4096
HASH_BLOCK_SIZE = 1024 * 1024
_ALLOWED_CONTRACTS = {
    POLL_METRICS_SOURCE_CONTRACT.source_namespace: POLL_METRICS_SOURCE_CONTRACT,
    COLLECTOR_EVENTS_SOURCE_CONTRACT.source_namespace: COLLECTOR_EVENTS_SOURCE_CONTRACT,
    QUOTE_SNAPSHOT_SOURCE_CONTRACT.source_namespace: QUOTE_SNAPSHOT_SOURCE_CONTRACT,
    MANIFEST_HISTORY_SOURCE_CONTRACT.source_namespace: MANIFEST_HISTORY_SOURCE_CONTRACT,
    CLOCK_SAMPLE_SOURCE_CONTRACT.source_namespace: CLOCK_SAMPLE_SOURCE_CONTRACT,
    COMPLETED_BAR_SOURCE_CONTRACT.source_namespace: COMPLETED_BAR_SOURCE_CONTRACT,
    FORMING_BAR_SAMPLE_SOURCE_CONTRACT.source_namespace: FORMING_BAR_SAMPLE_SOURCE_CONTRACT,
    SESSIONS_SOURCE_CONTRACT.source_namespace: SESSIONS_SOURCE_CONTRACT,
    SYMBOL_SPECIFICATION_SOURCE_CONTRACT.source_namespace: SYMBOL_SPECIFICATION_SOURCE_CONTRACT,
}


class CollectorCsvWriteError(RuntimeError):
    """A verified auxiliary source object cannot be safely committed."""


class _HashingRawReader(io.RawIOBase):
    """Hash decompressed bytes and the previously accepted prefix in one read."""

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


RowConverter = Callable[..., CollectorRowConversion]


def _validate_identifier(value: str, field: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[a-z][a-z0-9_]{0,62}", value) is None:
        raise ValueError(f"invalid SQL identifier for {field}")


def _validate_context(
    context: FactWriteContext,
    contract: CsvSourceContract,
) -> tuple[str, Path]:
    expected_contract = _ALLOWED_CONTRACTS.get(contract.source_namespace)
    if expected_contract != contract:
        raise CollectorCsvWriteError(
            "CSV source writer accepts only explicitly registered auxiliary collector contracts"
        )
    try:
        expected_run_id, verified_contract = validate_source_key(context.key)
    except ValueError as exc:
        raise CollectorCsvWriteError(f"invalid collector source key: {exc}") from exc
    if verified_contract != contract:
        raise CollectorCsvWriteError("source key namespace does not match the selected writer contract")

    source = context.verified_source
    expected_object_id = source_object_id(
        context.key.run_id,
        context.key.source_relative_path,
        source.sha256,
    )
    if source.source_object_id != expected_object_id:
        raise CollectorCsvWriteError(
            "verified archive source_object_id does not match run/path/SHA-256"
        )
    if not isinstance(source.header_fingerprint, str) or not source.header_fingerprint:
        raise CollectorCsvWriteError("verified archive header fingerprint is missing")

    archive_root = Path(source.archive_root)
    archive_relative = PurePosixPath(source.archive_relative_path)
    try:
        archive_path = safe_join(archive_root, *archive_relative.parts)
    except (OSError, ValueError) as exc:
        raise CollectorCsvWriteError(f"unsafe verified archive path: {exc}") from exc
    return expected_run_id, archive_path


def _verify_persisted_range(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    quality_table: str,
    fact_table: str,
) -> tuple[int, int, int, int, int]:
    expected = context.expected_occurrence_count
    if expected == 0:
        return 0, 0, 0, 0, 0

    source = context.verified_source
    start = context.expected_ordinal_start
    end = context.expected_ordinal_end
    quality = db.execute(
        f"""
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
        FROM {quality_table}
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
        raise CollectorCsvWriteError(
            "persisted occurrence ledger is incomplete or has mismatched provenance: "
            f"expected={expected} range={start}-{end} "
            f"observed={occurrence_count} range={minimum}-{maximum} "
            f"accepted={accepted} degraded={degraded} rejected={rejected} "
            f"bad_source={bad_source}"
        )

    fact_count = db.execute(
        f"""
        SELECT COUNT(*)
        FROM {fact_table}
        WHERE source_epoch_id=? AND data_record_ordinal BETWEEN ? AND ?
        """,
        (context.source_epoch_id, start, end),
    ).fetchone()[0]
    mismatched_fact_parents = db.execute(
        f"""
        SELECT COUNT(*)
        FROM {quality_table} AS q
        LEFT JOIN {fact_table} AS f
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
        raise CollectorCsvWriteError(
            "persisted facts do not match the ACCEPTED/DEGRADED occurrence ledger: "
            f"facts={fact_count} accepted={accepted} degraded={degraded} "
            f"parent_mismatches={mismatched_fact_parents}"
        )
    return occurrence_count, accepted, degraded, rejected, fact_count


def write_auxiliary_csv_archive_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
    *,
    contract: CsvSourceContract,
    quality_table: str,
    fact_table: str,
    converter: RowConverter,
    batch_size: int = APPENDER_BATCH_SIZE,
    rejected_surplus_field_ordinals: frozenset[int] = frozenset(),
) -> FactWriteResult:
    """Stream one registered collector CSV gzip object inside the caller's admission transaction.

    This function never commits, changes admission state, or writes the SQLite
    catalogue. It rechecks the complete archive and accepted raw-byte prefix.
    """
    if (
        not isinstance(batch_size, int)
        or isinstance(batch_size, bool)
        or batch_size < 1
        or batch_size > APPENDER_BATCH_SIZE
    ):
        raise ValueError(f"batch_size must be between 1 and {APPENDER_BATCH_SIZE}")
    if not callable(converter):
        raise TypeError("converter must be callable")
    _validate_identifier(quality_table, "quality_table")
    _validate_identifier(fact_table, "fact_table")
    if quality_table == fact_table:
        raise ValueError("quality and fact tables must be distinct")

    expected_run_id, archive_path = _validate_context(context, contract)
    if not isinstance(rejected_surplus_field_ordinals, frozenset) or any(
        not isinstance(ordinal, int) or isinstance(ordinal, bool) or ordinal <= 0
        for ordinal in rejected_surplus_field_ordinals
    ):
        raise ValueError("rejected_surplus_field_ordinals must be a frozenset of positive integers")
    if rejected_surplus_field_ordinals and (
        contract != COLLECTOR_EVENTS_SOURCE_CONTRACT
        or context.key.run_id != "LIVE|HFMarketsKE-Live2|20261116_125446_93500228"
        or context.key.source_relative_path != "events.csv"
        or context.verified_source.catalogued_collector_version != "1.05"
        or context.verified_source.sha256 != KNOWN_V105_MALFORMED_EVENT_SHA256
        or rejected_surplus_field_ordinals != frozenset({3})
    ):
        raise CollectorCsvWriteError("surplus-row rejection policy is not valid for this exact catalogued event source")
    source = context.verified_source
    if (
        not isinstance(source.original_size, int)
        or isinstance(source.original_size, bool)
        or source.original_size <= 0
        or not isinstance(source.complete_record_count, int)
        or isinstance(source.complete_record_count, bool)
        or source.complete_record_count < 0
        or not isinstance(source.observed_record_count, int)
        or isinstance(source.observed_record_count, bool)
        or source.observed_record_count < source.complete_record_count
        or source.observed_record_count > source.complete_record_count + 1
    ):
        raise CollectorCsvWriteError("verified source size or row counts are invalid")

    before_path_stat = archive_path.stat()
    if not stat.S_ISREG(before_path_stat.st_mode) or archive_path.is_symlink():
        raise CollectorCsvWriteError("verified archive object is not a regular non-symlink file")

    previous_size = context.previous_accepted_original_size
    previous_hash = context.previous_accepted_prefix_sha256
    if (
        not isinstance(previous_size, int)
        or isinstance(previous_size, bool)
        or previous_size < 0
        or previous_size > source.original_size
    ):
        raise CollectorCsvWriteError("accepted source prefix size is outside the current archive")
    if previous_size == 0:
        if previous_hash is not None:
            raise CollectorCsvWriteError("empty accepted prefix must not have a SHA-256")
    elif (
        not isinstance(previous_hash, str)
        or re.fullmatch(r"[0-9a-f]{64}", previous_hash) is None
    ):
        raise CollectorCsvWriteError("accepted source prefix SHA-256 is invalid")

    if (
        not isinstance(context.previous_accepted_record_count, int)
        or isinstance(context.previous_accepted_record_count, bool)
        or context.previous_accepted_record_count < 0
        or context.previous_accepted_record_count > source.complete_record_count
    ):
        raise CollectorCsvWriteError("accepted logical record count is outside the current archive")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    file_descriptor = os.open(str(archive_path), flags)
    occurrence_rows: list[tuple[Any, ...]] = []
    fact_rows: list[tuple[Any, ...]] = []
    observed_records = 0
    complete_records = 0
    incomplete_tail = False
    new_occurrence_count = 0
    rejected_surplus_seen: set[int] = set()
    sentinel = object()
    hashing_reader: _HashingRawReader | None = None

    try:
        with os.fdopen(file_descriptor, "rb", closefd=True) as raw_file:
            opened_stat = os.fstat(raw_file.fileno())
            if (
                not stat.S_ISREG(opened_stat.st_mode)
                or (opened_stat.st_dev, opened_stat.st_ino)
                != (before_path_stat.st_dev, before_path_stat.st_ino)
            ):
                raise CollectorCsvWriteError(
                    "archive object changed between safe path validation and open"
                )

            gzip_stream = gzip.GzipFile(fileobj=raw_file, mode="rb")
            hashing_reader = _HashingRawReader(gzip_stream, prefix_limit=previous_size)
            try:
                with io.BufferedReader(hashing_reader, buffer_size=HASH_BLOCK_SIZE) as buffered:
                    with io.TextIOWrapper(
                        buffered,
                        encoding="utf-8-sig",
                        errors="strict",
                        newline="",
                    ) as text_stream:
                        headers, records = read_csv_records(text_stream)
                        if not headers:
                            raise CollectorCsvWriteError("collector CSV header is missing")
                        if tuple(headers) != contract.ordered_headers:
                            raise CollectorCsvWriteError(
                                f"CSV header does not match ordered {contract.source_namespace!r} contract"
                            )
                        observed_header_fingerprint = header_fingerprint(headers)
                        if observed_header_fingerprint != source.header_fingerprint:
                            raise CollectorCsvWriteError(
                                "streamed CSV header fingerprint differs from verified source descriptor"
                            )

                        def flush_batch() -> None:
                            if occurrence_rows:
                                with db.appender(quality_table) as appender:
                                    appender.append_rows(occurrence_rows)
                                    appender.flush()
                            if fact_rows:
                                with db.appender(fact_table) as appender:
                                    appender.append_rows(fact_rows)
                                    appender.flush()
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
                                raise CollectorCsvWriteError(
                                    f"malformed collector CSV quoting/structure: {exc}"
                                ) from exc

                            observed_records += 1
                            ordinal = row.data_record_ordinal
                            expected_ordinal = complete_records + 1
                            if ordinal != expected_ordinal:
                                raise CollectorCsvWriteError(
                                    "logical CSV ordinal discontinuity: "
                                    f"expected={expected_ordinal} observed={ordinal}"
                                )
                            if row.is_blank:
                                raise CollectorCsvWriteError(
                                    f"blank logical collector record at ordinal {ordinal}"
                                )
                            allowlisted_surplus = ordinal in rejected_surplus_field_ordinals
                            if allowlisted_surplus:
                                if not row.has_surplus_fields or len(row.surplus_fields) != 1:
                                    raise CollectorCsvWriteError(
                                        "allowlisted malformed event ordinal no longer has exactly one surplus field"
                                    )
                                rejected_surplus_seen.add(ordinal)
                            elif row.has_surplus_fields:
                                raise CollectorCsvWriteError(
                                    f"surplus CSV fields at logical collector ordinal {ordinal}"
                                )
                            if row.has_missing_fields or any(
                                value is None for value in row.values()
                            ):
                                if not source.ends_with_line_terminator:
                                    try:
                                        following = next(row_iterator, sentinel)
                                    except csv.Error as exc:
                                        raise CollectorCsvWriteError(
                                            f"malformed CSV after short row at ordinal {ordinal}: {exc}"
                                        ) from exc
                                    if following is sentinel:
                                        incomplete_tail = True
                                        break
                                raise CollectorCsvWriteError(
                                    f"incomplete non-terminal collector row at ordinal {ordinal}"
                                )

                            try:
                                converted = converter(
                                    row,
                                    data_record_ordinal=ordinal,
                                    expected_run_id=expected_run_id,
                                )
                            except CollectorRowStructuralError as exc:
                                raise CollectorCsvWriteError(
                                    f"collector source identity failure at ordinal {ordinal}: {exc}"
                                ) from exc
                            if allowlisted_surplus:
                                converted = conversion(
                                    "REJECTED",
                                    set(converted.issue_codes) | {"SURPLUS_CSV_FIELDS"},
                                    None,
                                )
                            if (
                                not isinstance(converted, CollectorRowConversion)
                                or converted.quality_status not in {"ACCEPTED", "DEGRADED", "REJECTED"}
                                or not isinstance(converted.issue_codes_json, str)
                                or not isinstance(converted.issue_codes, tuple)
                            ):
                                raise CollectorCsvWriteError(
                                    f"collector converter returned invalid result at ordinal {ordinal}"
                                )
                            try:
                                issue_codes = json.loads(converted.issue_codes_json)
                            except (TypeError, json.JSONDecodeError) as exc:
                                raise CollectorCsvWriteError(
                                    f"collector converter returned invalid issue JSON at ordinal {ordinal}"
                                ) from exc
                            if (
                                not isinstance(issue_codes, list)
                                or not all(isinstance(item, str) for item in issue_codes)
                                or tuple(issue_codes) != converted.issue_codes
                                or list(issue_codes) != sorted(set(issue_codes))
                                or json.dumps(issue_codes, separators=(",", ":"))
                                != converted.issue_codes_json
                            ):
                                raise CollectorCsvWriteError(
                                    f"collector converter issue JSON is not canonical at ordinal {ordinal}"
                                )
                            if converted.quality_status == "ACCEPTED" and issue_codes:
                                raise CollectorCsvWriteError(
                                    "ACCEPTED collector occurrence must not carry issue codes"
                                )
                            if converted.quality_status in {"DEGRADED", "REJECTED"} and not issue_codes:
                                raise CollectorCsvWriteError(
                                    "DEGRADED/REJECTED collector occurrence must carry issue codes"
                                )
                            if converted.quality_status == "REJECTED":
                                if converted.fact_values is not None:
                                    raise CollectorCsvWriteError(
                                        "REJECTED collector occurrence must not contain fact values"
                                    )
                            elif (
                                not isinstance(converted.fact_values, tuple)
                                or len(converted.fact_values) != len(contract.ordered_headers or ())
                            ):
                                raise CollectorCsvWriteError(
                                    "ACCEPTED/DEGRADED collector occurrence must contain one value per source field"
                                )

                            complete_records += 1
                            if ordinal <= context.previous_accepted_record_count:
                                continue

                            expected_new_ordinal = (
                                context.expected_ordinal_start + new_occurrence_count
                            )
                            if ordinal != expected_new_ordinal:
                                raise CollectorCsvWriteError(
                                    "new collector occurrence is outside the expected append suffix: "
                                    f"expected={expected_new_ordinal} observed={ordinal}"
                                )

                            occurrence_rows.append(
                                (
                                    context.source_epoch_id,
                                    ordinal,
                                    source.source_object_id,
                                    source.sha256,
                                    converted.quality_status,
                                    converted.issue_codes_json,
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

                        if rejected_surplus_seen != set(rejected_surplus_field_ordinals):
                            raise CollectorCsvWriteError(
                                "configured malformed-row ordinal was not observed as the exact allowlisted surplus record"
                            )
                        remainder = text_stream.read()
                        if remainder:
                            raise CollectorCsvWriteError(
                                "unparsed bytes remain after the final logical collector CSV record"
                            )
                        flush_batch()
            finally:
                if hashing_reader is not None and not hashing_reader.closed:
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
                raise CollectorCsvWriteError("immutable archive object changed while being parsed")

            if hashing_reader is None:
                raise CollectorCsvWriteError("archive hashing reader was not initialized")
            actual_sha256 = hashing_reader.full_digest.hexdigest()
            if (
                hashing_reader.total_bytes != source.original_size
                or actual_sha256 != source.sha256
            ):
                raise CollectorCsvWriteError(
                    "streamed archive decompressed hash/size differs from verified source descriptor: "
                    f"size={hashing_reader.total_bytes}/{source.original_size} "
                    f"sha256={actual_sha256}/{source.sha256}"
                )
            if (hashing_reader.last_byte in (0x0A, 0x0D)) != source.ends_with_line_terminator:
                raise CollectorCsvWriteError(
                    "archive final line-terminator state differs from verified source descriptor"
                )
            if complete_records != source.complete_record_count:
                raise CollectorCsvWriteError(
                    "streamed complete collector record count differs from verified source descriptor: "
                    f"complete={complete_records}/{source.complete_record_count}"
                )
            if observed_records != source.observed_record_count:
                raise CollectorCsvWriteError(
                    "streamed observed collector record count differs from verified source descriptor: "
                    f"observed={observed_records}/{source.observed_record_count}"
                )
            if incomplete_tail != (observed_records > complete_records):
                raise CollectorCsvWriteError(
                    "incomplete-tail classification differs from streamed collector row accounting"
                )
            if hashing_reader.prefix_bytes != previous_size:
                raise CollectorCsvWriteError(
                    "current archive is shorter than the previously accepted raw-byte prefix"
                )
            if previous_size and hashing_reader.prefix_digest.hexdigest() != previous_hash:
                raise CollectorCsvWriteError(
                    "current archive bytes do not match the accepted checkpoint prefix"
                )
            if new_occurrence_count != context.expected_occurrence_count:
                raise CollectorCsvWriteError(
                    "streamed collector append suffix count differs from admission context: "
                    f"expected={context.expected_occurrence_count} actual={new_occurrence_count}"
                )

    except (gzip.BadGzipFile, EOFError, zlib.error) as exc:
        raise CollectorCsvWriteError(f"gzip integrity/CRC failure: {exc}") from exc
    except UnicodeError as exc:
        raise CollectorCsvWriteError(f"collector CSV is not valid UTF-8-SIG: {exc}") from exc
    except OSError as exc:
        raise CollectorCsvWriteError(f"cannot read immutable collector archive: {exc}") from exc

    if new_occurrence_count:
        committed_start = context.expected_ordinal_start
        committed_end = context.expected_ordinal_end
    else:
        committed_start = committed_end = None

    occurrence_count, accepted_count, degraded_count, rejected_count, fact_count = (
        _verify_persisted_range(
            db,
            context,
            quality_table=quality_table,
            fact_table=fact_table,
        )
    )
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
