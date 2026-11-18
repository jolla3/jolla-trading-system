#!/usr/bin/env python3
"""DuckDB 2.0.0 gzip CSV logical-ordinality and append-cost experiment.

This is an isolated experiment, not a production normalizer. It creates only
temporary .csv.gz files and DuckDB databases under TemporaryDirectory.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import statistics
import sys
import tempfile
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from csv_records import read_csv_records

EXPECTED_DUCKDB_VERSION = "2.0.0"
APPENDER_BATCH_ROWS = 4096
DEFAULT_BENCHMARK_ROWS = 183_273
DEFAULT_REPETITIONS = 3


class ExperimentError(RuntimeError):
    pass


@dataclass(frozen=True)
class Fixture:
    name: str
    payload: bytes
    expect_strict_rejection: bool = False


@dataclass(frozen=True)
class ReferenceRow:
    ordinal: int
    values: tuple[str | None, ...]
    blank: bool
    malformed_width: bool


@dataclass(frozen=True)
class FixtureResult:
    name: str
    parallel: bool
    status: str
    python_rows: int
    duckdb_rows: int
    detail: str


def require_duckdb():
    try:
        import duckdb
    except ImportError as exc:  # pragma: no cover - environment diagnostic
        raise ExperimentError(
            "DuckDB is missing. Use $HOME/.venvs/jolla-xauusd-research/bin/python."
        ) from exc
    if duckdb.__version__ != EXPECTED_DUCKDB_VERSION:
        raise ExperimentError(
            f"Wrong DuckDB version: expected {EXPECTED_DUCKDB_VERSION}, "
            f"found {duckdb.__version__}"
        )
    return duckdb


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def sql_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def fixtures() -> tuple[list[Fixture], list[Fixture]]:
    """Return parity fixtures and fixtures that must fail closed."""
    valid = [
        Fixture("basic_lf", b"id,payload\n1,first\n2,second\n"),
        Fixture("utf8_bom", b"\xef\xbb\xbfid,payload\n1,first\n2,second\n"),
        Fixture("crlf", b"id,payload\r\n1,first\r\n2,second\r\n"),
        Fixture("blank_logical_record", b"id,payload\n1,first\n\n2,second\n"),
        Fixture("quoted_delimiter", b'id,payload\n1,"a,b"\n2,plain\n'),
        Fixture(
            "quoted_multiline",
            b'id,payload\n1,"first line\nsecond line"\n2,last\n',
        ),
        Fixture("empty_fields", b'id,payload\n1,\n2,""\n3,value\n'),
        Fixture("terminal_newline", b"id,payload\n1,first\n2,last\n"),
        Fixture("no_terminal_newline", b"id,payload\n1,first\n2,last"),
    ]
    reject = [
        Fixture(
            "short_record_width",
            b"id,payload,tag\n1,one,A\n2,short\n",
            expect_strict_rejection=True,
        ),
        Fixture(
            "surplus_record_width",
            b"id,payload,tag\n1,one,A\n2,wide,C,extra\n",
            expect_strict_rejection=True,
        ),
        Fixture(
            "unterminated_quote",
            b'id,payload\n1,"unterminated',
            expect_strict_rejection=True,
        ),
    ]
    return valid, reject


def parse_python_reference(payload: bytes) -> tuple[list[str], list[ReferenceRow]]:
    """Parse with the accepted canonical reader, preserving logical ordinals."""
    with io.TextIOWrapper(
        io.BytesIO(payload), encoding="utf-8-sig", newline=""
    ) as stream:
        headers, records = read_csv_records(stream)
        result = [
            ReferenceRow(
                ordinal=row.data_record_ordinal,
                values=tuple(row.get(header) for header in headers),
                blank=row.is_blank,
                malformed_width=(not row.is_blank) and (row.has_missing_fields or row.has_surplus_fields),
            )
            for row in records
        ]
    return headers, result


def compressed_fixture(path: Path, payload: bytes) -> None:
    path.write_bytes(gzip.compress(payload, mtime=0))


def read_duckdb_fixture(
    path: Path, headers: list[str], *, parallel: bool
) -> list[tuple[Any, ...]]:
    duckdb = require_duckdb()
    if not headers:
        raise ExperimentError("Fixture has no CSV header")
    columns = "{" + ", ".join(
        f"{sql_literal(name)}: 'VARCHAR'" for name in headers
    ) + "}"
    force_not_null = "[" + ", ".join(sql_literal(name) for name in headers) + "]"
    selected = ", ".join(sql_identifier(name) for name in headers)
    source = (
        "read_csv("
        + sql_literal(str(path))
        + ", auto_detect=false, header=true, delim=',', quote='\"', escape='\"'"
        + ", compression='gzip', strict_mode=true, null_padding=false"
        + ", allow_quoted_nulls=false, force_not_null="
        + force_not_null
        + ", columns="
        + columns
        + ", parallel="
        + ("true" if parallel else "false")
        + ")"
    )
    connection = duckdb.connect(":memory:")
    try:
        connection.execute("SET threads=2")
        query = (
            f"SELECT {selected}, ordinality "
            f"FROM {source} WITH ORDINALITY ORDER BY ordinality"
        )
        return connection.execute(query).fetchall()
    finally:
        connection.close()


def run_fixture_case(fixture: Fixture, *, parallel: bool) -> FixtureResult:
    try:
        headers, reference = parse_python_reference(fixture.payload)
        python_error = None
    except (UnicodeError, csv.Error) as exc:
        # Preserve a parseable header so DuckDB is actually asked to scan the
        # malformed data record rather than failing the harness for no schema.
        try:
            decoded = fixture.payload.decode("utf-8-sig")
            headers = next(csv.reader(io.StringIO(decoded, newline="")), [])
        except (UnicodeError, csv.Error):
            headers = []
        reference = []
        python_error = f"{type(exc).__name__}: {exc}"

    malformed = any(row.malformed_width for row in reference)
    must_reject = fixture.expect_strict_rejection or malformed

    with tempfile.TemporaryDirectory(prefix="jolla-duckdb-ordinality-case-") as tmp:
        path = Path(tmp) / f"{fixture.name}.csv.gz"
        compressed_fixture(path, fixture.payload)
        try:
            observed = read_duckdb_fixture(path, headers, parallel=parallel)
            duckdb_error = None
        except Exception as exc:
            observed = []
            duckdb_error = f"{type(exc).__name__}: {exc}"

    if must_reject:
        if duckdb_error is not None:
            return FixtureResult(
                fixture.name, parallel, "PASS_STRICT_REJECTION",
                len(reference), 0, duckdb_error.splitlines()[0][:240]
            )
        return FixtureResult(
            fixture.name, parallel, "NO_GO_ACCEPTED_MALFORMED",
            len(reference), len(observed),
            "DuckDB strict scan accepted a source that the canonical contract marks malformed"
        )

    if python_error is not None:
        if duckdb_error is not None:
            return FixtureResult(
                fixture.name, parallel, "PASS_BOTH_REJECT",
                0, 0, python_error.splitlines()[0][:120]
            )
        return FixtureResult(
            fixture.name, parallel, "NO_GO_PARSER_DISAGREEMENT",
            0, len(observed), "Python rejected input but DuckDB returned rows"
        )

    if duckdb_error is not None:
        return FixtureResult(
            fixture.name, parallel, "NO_GO_DUCKDB_REJECTED",
            len(reference), 0, duckdb_error.splitlines()[0][:240]
        )

    expected = [
        tuple(row.values) + (row.ordinal,)
        for row in reference
    ]
    if observed != expected:
        mismatch = next(
            (
                index for index, pair in enumerate(zip(expected, observed))
                if pair[0] != pair[1]
            ),
            min(len(expected), len(observed)),
        )
        exp = expected[mismatch] if mismatch < len(expected) else "<end>"
        got = observed[mismatch] if mismatch < len(observed) else "<end>"
        return FixtureResult(
            fixture.name, parallel, "NO_GO_PARITY_MISMATCH",
            len(expected), len(observed),
            f"first_mismatch_index={mismatch} expected={exp!r} observed={got!r}"
        )

    # The ordinal column from WITH ORDINALITY is the canonical data-record
    # ordinal. The legacy CSV record number (header inclusive) is ordinal + 1.
    return FixtureResult(
        fixture.name, parallel, "PASS_PARITY",
        len(expected), len(observed), "values and one-based data ordinals match"
    )


def run_fixture_matrix() -> list[FixtureResult]:
    valid, reject = fixtures()
    results: list[FixtureResult] = []
    for parallel in (False, True):
        for fixture in valid + reject:
            results.append(run_fixture_case(fixture, parallel=parallel))
    return results


def print_fixture_results(results: list[FixtureResult]) -> bool:
    print("DUCKDB_CSV_ORDINALITY_CASES:")
    for result in results:
        print(
            f"  {result.name} parallel={str(result.parallel).lower()} "
            f"status={result.status} "
            f"python_rows={result.python_rows} duckdb_rows={result.duckdb_rows}"
        )
        if result.detail:
            print(f"    {result.detail}")
    failures = [item for item in results if item.status.startswith("NO_GO")]
    print(f"ORDINALITY_CASES={len(results)}")
    print(f"ORDINALITY_NO_GO_CASES={len(failures)}")
    print("DUCKDB_ORDINALITY_PARITY=" + ("PASS" if not failures else "NO_GO"))
    return not failures


def probe_gzip_crc(path: Path, headers: list[str]) -> tuple[bool, bool]:
    """Return whether Python gzip and DuckDB reject a deliberately bad CRC."""
    duckdb = require_duckdb()
    damaged = bytearray(path.read_bytes())
    if len(damaged) < 18:
        raise ExperimentError("Compressed probe fixture is unexpectedly short")
    damaged[-8] ^= 0x01
    with tempfile.TemporaryDirectory(prefix="jolla-duckdb-crc-probe-") as tmp:
        corrupt_path = Path(tmp) / "bad-crc.csv.gz"
        corrupt_path.write_bytes(damaged)
        python_rejected = False
        try:
            with gzip.open(corrupt_path, "rb") as source:
                while source.read(1024 * 1024):
                    pass
        except (OSError, EOFError, zlib.error):
            python_rejected = True

        columns = "{" + ", ".join(
            f"{sql_literal(name)}: 'VARCHAR'" for name in headers
        ) + "}"
        source_sql = (
            "read_csv("
            + sql_literal(str(corrupt_path))
            + ", auto_detect=false, header=true, delim=',', compression='gzip'"
            + ", strict_mode=true, columns="
            + columns
            + ", parallel=false)"
        )
        connection = duckdb.connect(":memory:")
        try:
            try:
                connection.execute(f"SELECT COUNT(*) FROM {source_sql}").fetchone()
                duckdb_rejected = False
            except Exception:
                duckdb_rejected = True
        finally:
            connection.close()
    return python_rejected, duckdb_rejected


def cost_row(sequence: int, raw_fields: tuple[str, ...]) -> dict[str, str]:

    row = {
        "symbol": "XAUUSD",
        "run_id": "duckdb-ordinality-synthetic",
        "batch_sequence": str((sequence - 1) // 10_000 + 1),
        "tick_sequence": str(sequence),
        "tick_time_server": "2026.11.18 12:00:00",
        "tick_time_msc_server": str(1_795_000_000_000 + sequence),
        "receive_server_time_calculated": "2026.11.18 12:00:01",
        "last_quote_server_time": "2026.11.18 12:00:00",
        "receive_gmt_time": "2026.11.18 10:00:01",
        "receive_local_time": "2026.11.18 13:00:01",
        "calculated_server_minus_gmt_seconds": "7200",
        "last_quote_lag_ms": "1000",
        "clock_quality": "fresh_quote_crosscheck",
        "tick_age_calculated_server_ms": "1000",
        "flags": "1030",
        "bid": "3855.30",
        "ask": "3855.66",
        "last": "0.00",
        "volume": "0",
        "volume_real": "0.00000000",
        "boundary_status": "VERIFIED",
        "copy_error": "0",
        "batch_returned_count": "1",
        "batch_fresh_count": "1",
        "batch_capped": "false",
    }
    return {name: row[name] for name in raw_fields}


def create_cost_fixture(
    path: Path, row_count: int, raw_fields: tuple[str, ...]
) -> tuple[str, int]:

    with gzip.open(path, "wt", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        writer.writerow(raw_fields)
        for sequence in range(1, row_count + 1):
            row = cost_row(sequence, raw_fields)
            writer.writerow([row[name] for name in raw_fields])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest, path.stat().st_size


def duckdb_csv_source(path: Path, *, parallel: bool) -> str:
    from benchmark_storage import RAW_FIELDS

    columns = "{" + ", ".join(
        f"{sql_literal(name)}: 'VARCHAR'" for name in RAW_FIELDS
    ) + "}"
    force_not_null = "[" + ", ".join(
        sql_literal(name) for name in RAW_FIELDS
    ) + "]"
    return (
        "read_csv("
        + sql_literal(str(path))
        + ", auto_detect=false, header=true, delim=',', quote='\"', escape='\"'"
        + ", compression='gzip', strict_mode=true, null_padding=false"
        + ", allow_quoted_nulls=false, force_not_null="
        + force_not_null
        + ", columns="
        + columns
        + ", parallel="
        + ("true" if parallel else "false")
        + ")"
    )


def configure_benchmark_connection(connection, temp_dir: Path) -> None:
    temp_dir.mkdir(parents=True, exist_ok=True)
    connection.execute("SET threads=2")
    connection.execute("SET memory_limit='4GB'")
    connection.execute("SET temp_directory=" + sql_literal(str(temp_dir)))


def run_native_cost(
    path: Path, root: Path, prefix_rows: int
) -> tuple[float, float, float, int]:
    duckdb = require_duckdb()
    database = root / "native.duckdb"
    connection = duckdb.connect(str(database))
    configure_benchmark_connection(connection, root / "native-spill")
    from benchmark_storage import RAW_FIELDS

    source = duckdb_csv_source(path, parallel=True)
    selected = ", ".join(sql_identifier(name) for name in RAW_FIELDS)
    try:
        started = time.perf_counter()
        full_count = connection.execute(
            f"SELECT COUNT(*) FROM {source} WITH ORDINALITY"
        ).fetchone()[0]
        full_scan_seconds = time.perf_counter() - started

        started = time.perf_counter()
        filtered_count = connection.execute(
            f"SELECT COUNT(*) FROM {source} WITH ORDINALITY "
            f"WHERE ordinality > {prefix_rows}"
        ).fetchone()[0]
        filtered_scan_seconds = time.perf_counter() - started
        expected = full_count - prefix_rows
        if filtered_count != expected:
            raise ExperimentError(
                f"Native filtered scan count mismatch: expected={expected} actual={filtered_count}"
            )

        started = time.perf_counter()
        connection.execute(
            "CREATE TABLE suffix AS "
            f"SELECT {selected}, ordinality + 1 AS source_csv_record_number "
            f"FROM {source} WITH ORDINALITY "
            f"WHERE ordinality > {prefix_rows}"
        )
        connection.execute("CHECKPOINT")
        filtered_store_seconds = time.perf_counter() - started

        count, first_number, last_number = connection.execute(
            "SELECT COUNT(*), MIN(source_csv_record_number), "
            "MAX(source_csv_record_number) FROM suffix"
        ).fetchone()
        if count != expected:
            raise ExperimentError(
                f"Native suffix count mismatch: expected={expected} actual={count}"
            )
        if count and (first_number != prefix_rows + 2 or last_number != full_count + 1):
            raise ExperimentError(
                f"Native suffix ordinal mismatch: first={first_number} last={last_number}"
            )
        return full_scan_seconds, filtered_scan_seconds, filtered_store_seconds, count
    finally:
        connection.close()


def run_python_appender_cost(
    path: Path, root: Path, prefix_rows: int, expected_rows: int
) -> tuple[float, int]:
    duckdb = require_duckdb()
    from benchmark_storage import RAW_FIELDS

    database = root / "python-appender.duckdb"
    connection = duckdb.connect(str(database))
    configure_benchmark_connection(connection, root / "python-spill")
    definitions = ", ".join(
        f"{sql_identifier(name)} VARCHAR" for name in RAW_FIELDS
    )
    definitions += ', "source_csv_record_number" BIGINT'
    started = time.perf_counter()
    connection.execute(f"CREATE TABLE suffix ({definitions})")
    parsed_rows = 0
    pending: list[tuple[Any, ...]] = []
    try:
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as source:
            headers, records = read_csv_records(source)
            if tuple(headers) != tuple(RAW_FIELDS):
                raise ExperimentError("Synthetic gzip fixture header changed")
            with connection.appender("suffix") as appender:
                for row in records:
                    parsed_rows += 1
                    if row.is_blank or row.has_missing_fields or row.has_surplus_fields:
                        raise ExperimentError(
                            f"Malformed synthetic fixture row at {row.csv_record_number}"
                        )
                    if row.data_record_ordinal > prefix_rows:
                        pending.append(
                            tuple(row.get(name) for name in RAW_FIELDS)
                            + (row.csv_record_number,)
                        )
                        if len(pending) >= APPENDER_BATCH_ROWS:
                            appender.append_rows(pending)
                            pending.clear()
                if pending:
                    appender.append_rows(pending)
                appender.flush()
        if parsed_rows != expected_rows:
            raise ExperimentError(
                f"Python parser row count mismatch: expected={expected_rows} actual={parsed_rows}"
            )
        connection.execute("CHECKPOINT")
        elapsed = time.perf_counter() - started
        count, first_number, last_number = connection.execute(
            "SELECT COUNT(*), MIN(source_csv_record_number), "
            "MAX(source_csv_record_number) FROM suffix"
        ).fetchone()
        expected_suffix = expected_rows - prefix_rows
        if count != expected_suffix:
            raise ExperimentError(
                f"Python Appender suffix count mismatch: expected={expected_suffix} actual={count}"
            )
        if count and (
            first_number != prefix_rows + 2 or last_number != expected_rows + 1
        ):
            raise ExperimentError(
                f"Python Appender ordinal mismatch: first={first_number} last={last_number}"
            )
        return elapsed, count
    finally:
        connection.close()


def run_cost_benchmark(
    *, row_count: int, prefix_rows: int, repetitions: int
) -> None:
    require_duckdb()
    if row_count < 10:
        raise ExperimentError("--benchmark-rows must be at least 10")
    if not 0 <= prefix_rows < row_count:
        raise ExperimentError("--prefix-rows must be between 0 and rows-1")
    if repetitions < 1 or repetitions > 10:
        raise ExperimentError("--repetitions must be between 1 and 10")

    from benchmark_storage import RAW_FIELDS

    with tempfile.TemporaryDirectory(prefix="jolla-duckdb-ordinality-bench-") as tmp:
        root = Path(tmp)
        source_path = root / "synthetic_ticks.csv.gz"
        digest, compressed_bytes = create_cost_fixture(source_path, row_count, RAW_FIELDS)
        native_full: list[float] = []
        native_filtered_scan: list[float] = []
        native_filtered_store: list[float] = []
        python_appender: list[float] = []
        for repeat in range(1, repetitions + 1):
            native_root = root / f"native-{repeat}"
            appender_root = root / f"appender-{repeat}"
            native_root.mkdir()
            appender_root.mkdir()
            full, filtered_scan, filtered_store, native_count = run_native_cost(
                source_path, native_root, prefix_rows
            )
            appender_seconds, appender_count = run_python_appender_cost(
                source_path, appender_root, prefix_rows, row_count
            )
            if native_count != appender_count:
                raise ExperimentError(
                    f"Path count mismatch: native={native_count} appender={appender_count}"
                )
            native_full.append(full)
            native_filtered_scan.append(filtered_scan)
            native_filtered_store.append(filtered_store)
            python_appender.append(appender_seconds)
            print(
                f"BENCH_REPEAT={repeat} native_full_scan_s={full:.6f} "
                f"native_ordinal_filter_scan_s={filtered_scan:.6f} "
                f"native_ordinal_filter_store_s={filtered_store:.6f} "
                f"python_strict_appender_store_s={appender_seconds:.6f} "
                f"suffix_rows={native_count}"
            )

        print("COST_BENCHMARK:")
        print(f"  duckdb_version={require_duckdb().__version__}")
        print(f"  synthetic_rows={row_count} prefix_rows={prefix_rows}")
        print(f"  suffix_rows={row_count - prefix_rows}")
        print(f"  csv_columns={len(RAW_FIELDS)}")
        print(f"  compressed_bytes={compressed_bytes}")
        print(f"  compressed_sha256={digest}")
        print(f"  repetitions={repetitions}")
        print(f"  native_full_scan_median_s={statistics.median(native_full):.6f}")
        print(f"  native_ordinal_filter_scan_median_s={statistics.median(native_filtered_scan):.6f}")
        print(f"  native_ordinal_filter_store_median_s={statistics.median(native_filtered_store):.6f}")
        print(f"  python_strict_appender_store_median_s={statistics.median(python_appender):.6f}")
        print(
            "  filter_vs_full_scan_ratio="
            f"{statistics.median(native_filtered_scan) / statistics.median(native_full):.3f}"
        )
        print(
            "  interpretation=synthetic 25-column parser-path comparison; "
            "not production-normalizer throughput or a measurement of the pinned LIVE gzip objects"
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="DuckDB 2.0.0 gzip CSV logical-ordinality and cost experiment."
    )
    parser.add_argument(
        "--self-test", action="store_true",
        help="Run canonical Python versus DuckDB 2.0.0 gzip CSV parity fixtures."
    )
    parser.add_argument(
        "--benchmark", action="store_true",
        help="Compare native gzip ordinal filtering with strict Python parsing plus bounded DuckDB Appender."
    )
    parser.add_argument(
        "--benchmark-rows", type=int, default=DEFAULT_BENCHMARK_ROWS,
        help=f"Synthetic source rows (default: {DEFAULT_BENCHMARK_ROWS})."
    )
    parser.add_argument(
        "--prefix-rows", type=int,
        help="Accepted prefix row count; default is 90 percent of --benchmark-rows."
    )
    parser.add_argument(
        "--repetitions", type=int, default=DEFAULT_REPETITIONS,
        help=f"Cost benchmark repetitions (default: {DEFAULT_REPETITIONS})."
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.self_test and not args.benchmark:
        raise SystemExit("Choose --self-test, --benchmark, or both.")
    try:
        duckdb = require_duckdb()
        print(f"DUCKDB_VERSION={duckdb.__version__}")
        parity_pass = True
        if args.self_test:
            valid, _ = fixtures()
            results = run_fixture_matrix()
            parity_pass = print_fixture_results(results)
            # The CRC probe is diagnostic. Python archive verification remains
            # authoritative even if DuckDB does not itself reject a bad trailer.
            first_payload = valid[0].payload
            with tempfile.TemporaryDirectory(prefix="jolla-duckdb-crc-source-") as tmp:
                source_path = Path(tmp) / "crc-source.csv.gz"
                compressed_fixture(source_path, first_payload)
                headers, _ = parse_python_reference(first_payload)
                py_crc, duckdb_crc = probe_gzip_crc(source_path, headers)
            print(f"PYTHON_GZIP_CRC_CORRUPTION_REJECTED={str(py_crc).lower()}")
            print(f"DUCKDB_GZIP_CRC_CORRUPTION_REJECTED={str(duckdb_crc).lower()}")
            print("GZIP_INTEGRITY_POLICY=verify_immutable_archive_to_eof_before_admission")
            print("ORDINALITY_EXPERIMENT=" + ("GO" if parity_pass else "NO_GO"))
        if args.benchmark:
            prefix = (
                args.prefix_rows
                if args.prefix_rows is not None
                else int(args.benchmark_rows * 0.90)
            )
            run_cost_benchmark(
                row_count=args.benchmark_rows,
                prefix_rows=prefix,
                repetitions=args.repetitions,
            )
        return 0 if parity_pass else 3
    except ExperimentError as exc:
        print(f"ORDINALITY_EXPERIMENT_ABORTED: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(
            f"ORDINALITY_EXPERIMENT_ABORTED: unexpected {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
