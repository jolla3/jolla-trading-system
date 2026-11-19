#!/usr/bin/env python3
"""Disposable synthetic scale profiler for the pure XAUUSD analysis functions.

No market data, archive, database, MT5 terminal, network or third-party package
is used. Input DTOs are prepared before timing each analysis call.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import resource
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Callable

import market_analysis as analysis


SYNTHETIC_RUN_ID = "synthetic-analysis-profile-v1"
SOURCE_FINGERPRINT = hashlib.sha256(
    b"jolla-xauusd-synthetic-analysis-profile-v1"
).hexdigest()
TICK_SIZE = Decimal("0.01")
DEFAULT_COUNTS = (10_000, 100_000)
DEFAULT_REPEATS = 3
MAX_DEFAULT_COUNT = 1_000_000

FUNCTIONS = (
    "tick_frequency",
    "spread_distribution",
    "quote_gaps",
    "volatility",
    "sessions",
    "bar_integrity",
    "clock_consistency",
)


@dataclass(frozen=True)
class ProfileCase:
    run: Callable[[], object]
    record_count: int
    interval_count: int = 0
    session_count: int = 0
    expected_slot_count: int = 0


def _require_positive_count(count: int) -> None:
    if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
        raise ValueError("observation count must be a positive integer")


def _quality_status(index: int) -> str:
    if index % 997 == 0:
        return "REJECTED"
    if index % 89 == 0:
        return "DEGRADED"
    return "ACCEPTED"


def _tick_fixture(
    count: int,
) -> tuple[list[analysis.TickObservation], list[analysis.VerifiedInterval]]:
    _require_positive_count(count)
    intervals_count = min(4, count)
    intervals: list[analysis.VerifiedInterval] = []
    for bucket in range(intervals_count):
        start_index = (bucket * count) // intervals_count
        end_index = ((bucket + 1) * count) // intervals_count
        intervals.append(
            analysis.VerifiedInterval(
                start_msc=start_index * 3,
                end_msc=(end_index - 1) * 3 + 2,
                run_id=SYNTHETIC_RUN_ID,
            )
        )

    ticks: list[analysis.TickObservation] = []
    for index in range(count):
        bid = Decimal(240_000 + ((index * 17) % 1_000)) / Decimal(100)
        ask = bid - Decimal("0.10") if index % 1_013 == 0 else bid + Decimal("0.20")
        if index % 13 == 0:
            flags = analysis.TICK_FLAG_LAST
            last = bid + Decimal("0.10")
        elif index % 2:
            flags = analysis.TICK_FLAG_BID
            last = Decimal(0)
        else:
            flags = analysis.TICK_FLAG_ASK
            last = Decimal(0)
        ticks.append(
            analysis.TickObservation(
                tick_sequence=index + 1,
                time_msc_server=index * 3 + 1,
                bid=bid,
                ask=ask,
                last=last,
                flags=flags,
                run_id=SYNTHETIC_RUN_ID,
                quality_status=_quality_status(index),
            )
        )
    return ticks, intervals


def _bar_fixture(
    count: int,
) -> tuple[list[analysis.BarObservation], list[analysis.ExpectedBarSlot]]:
    _require_positive_count(count)
    bars: list[analysis.BarObservation] = []
    expected = [
        analysis.ExpectedBarSlot(
            timeframe="M1",
            open_time_msc=(index + 1) * 60_000,
            run_id=SYNTHETIC_RUN_ID,
        )
        for index in range(count)
    ]

    for index in range(count):
        if index % 101 == 0:
            continue

        open_price = Decimal("2500.00")
        close_price = Decimal("2500.00") + Decimal(index % 100) / Decimal(1_000)
        high_price = Decimal("2502.00")
        quality = _quality_status(index)
        if index % 113 == 0:
            close_price = Decimal("2501.00")
            high_price = Decimal("2500.50")

        base = analysis.BarObservation(
            timeframe="M1",
            open_time_msc=(index + 1) * 60_000,
            open=open_price,
            high=high_price,
            low=Decimal("2499.00"),
            close=close_price,
            tick_volume=10 + (index % 200),
            real_volume=index % 50,
            spread_points=20 + (index % 10),
            run_id=SYNTHETIC_RUN_ID,
            is_completed=(index % 197 != 0),
            quality_status=quality,
            occurrence_id=f"bar-{index}",
        )
        bars.append(base)

        if index % 211 == 0:
            bars.append(
                analysis.BarObservation(
                    timeframe=base.timeframe,
                    open_time_msc=base.open_time_msc,
                    open=base.open,
                    high=base.high,
                    low=base.low,
                    close=base.close,
                    tick_volume=base.tick_volume,
                    real_volume=base.real_volume,
                    spread_points=base.spread_points,
                    run_id=SYNTHETIC_RUN_ID,
                    is_completed=base.is_completed,
                    quality_status=base.quality_status,
                    occurrence_id=f"bar-{index}-duplicate",
                )
            )
        elif index % 307 == 0:
            bars.append(
                analysis.BarObservation(
                    timeframe=base.timeframe,
                    open_time_msc=base.open_time_msc,
                    open=base.open,
                    high=base.high,
                    low=base.low,
                    close=base.close + Decimal("0.01"),
                    tick_volume=base.tick_volume,
                    real_volume=base.real_volume,
                    spread_points=base.spread_points,
                    run_id=SYNTHETIC_RUN_ID,
                    is_completed=base.is_completed,
                    quality_status=base.quality_status,
                    occurrence_id=f"bar-{index}-conflict",
                )
            )
    return bars, expected


def _clock_fixture(count: int) -> list[analysis.ClockObservation]:
    _require_positive_count(count)
    origin = datetime(2026, 1, 1, 0, 0, 0)
    rows: list[analysis.ClockObservation] = []
    for index in range(count):
        server = origin + timedelta(seconds=index)
        rows.append(
            analysis.ClockObservation(
                poll_sequence=index + 1,
                server_time_calculated=server,
                last_quote_server_time=server - timedelta(milliseconds=index % 250),
                gmt_time=server - timedelta(hours=2),
                local_time=server + timedelta(hours=1),
                clock_quality=(
                    "calculated_only" if index % 11 == 0 else "fresh_quote_crosscheck"
                ),
                run_id=SYNTHETIC_RUN_ID,
                quality_status=_quality_status(index),
            )
        )
    return rows


def build_profile_case(function: str, count: int) -> ProfileCase:
    """Prepare one deterministic synthetic workload; no timing occurs here."""
    _require_positive_count(count)
    if function not in FUNCTIONS:
        raise ValueError(f"unknown analysis function: {function}")

    if function in {
        "tick_frequency",
        "spread_distribution",
        "quote_gaps",
        "volatility",
        "sessions",
    }:
        ticks, intervals = _tick_fixture(count)
        interval_count = len(intervals)

        if function == "tick_frequency":
            window = analysis.AnalysisWindow(0, count * 3 + 3)
            return ProfileCase(
                run=lambda: analysis.analyze_tick_frequency(
                    ticks,
                    window=window,
                    verified_intervals=intervals,
                    source_set_fingerprint=SOURCE_FINGERPRINT,
                ),
                record_count=len(ticks),
                interval_count=interval_count,
            )
        if function == "spread_distribution":
            return ProfileCase(
                run=lambda: analysis.analyze_spread_distribution(
                    ticks,
                    verified_intervals=intervals,
                    tick_size=TICK_SIZE,
                    source_set_fingerprint=SOURCE_FINGERPRINT,
                ),
                record_count=len(ticks),
                interval_count=interval_count,
            )
        if function == "quote_gaps":
            return ProfileCase(
                run=lambda: analysis.analyze_quote_gaps(
                    ticks,
                    verified_intervals=intervals,
                    source_set_fingerprint=SOURCE_FINGERPRINT,
                ),
                record_count=len(ticks),
                interval_count=interval_count,
            )
        if function == "volatility":
            return ProfileCase(
                run=lambda: analysis.analyze_volatility(
                    ticks,
                    verified_intervals=intervals,
                    source_set_fingerprint=SOURCE_FINGERPRINT,
                    price_basis="mid",
                ),
                record_count=len(ticks),
                interval_count=interval_count,
            )

        sessions = [
            analysis.SessionWindow(
                label=f"synthetic-session-{index + 1}",
                start_msc=interval.start_msc,
                end_msc=interval.end_msc,
                run_id=SYNTHETIC_RUN_ID,
            )
            for index, interval in enumerate(intervals)
        ]
        return ProfileCase(
            run=lambda: analysis.analyze_sessions(
                ticks,
                sessions=sessions,
                verified_intervals=intervals,
                tick_size=TICK_SIZE,
                source_set_fingerprint=SOURCE_FINGERPRINT,
            ),
            record_count=len(ticks),
            interval_count=interval_count,
            session_count=len(sessions),
        )

    if function == "bar_integrity":
        bars, expected = _bar_fixture(count)
        return ProfileCase(
            run=lambda: analysis.analyze_bar_integrity(
                bars,
                expected_slots=expected,
                source_set_fingerprint=SOURCE_FINGERPRINT,
            ),
            record_count=len(bars),
            expected_slot_count=len(expected),
        )

    clocks = _clock_fixture(count)
    return ProfileCase(
        run=lambda: analysis.analyze_clocks(
            clocks,
            source_set_fingerprint=SOURCE_FINGERPRINT,
        ),
        record_count=len(clocks),
    )


def _current_rss_kib() -> int:
    try:
        with open("/proc/self/status", "r", encoding="ascii") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError as exc:
        raise RuntimeError(f"cannot read Linux process RSS from /proc/self/status: {exc}") from exc
    raise RuntimeError("VmRSS was not present in /proc/self/status")


def _peak_rss_kib() -> int:
    # Linux reports ru_maxrss in KiB. This is the process high-water mark,
    # including synthetic input preparation, not only the analysis call.
    if not sys.platform.startswith("linux"):
        raise RuntimeError("this profiler currently requires Linux ru_maxrss semantics")
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def profile_one(function: str, count: int) -> dict[str, object]:
    case = build_profile_case(function, count)
    gc.collect()
    input_rss_kib = _current_rss_kib()
    # VmRSS is a live sample; ru_maxrss is the process high-water mark. Keep
    # both measurements on the same baseline because Linux accounting can
    # briefly report VmRSS above ru_maxrss.
    baseline_peak_rss_kib = max(_peak_rss_kib(), input_rss_kib)

    start_ns = time.perf_counter_ns()
    result = case.run()
    elapsed_seconds = (time.perf_counter_ns() - start_ns) / 1_000_000_000

    peak_rss_kib = max(
        baseline_peak_rss_kib,
        _peak_rss_kib(),
        _current_rss_kib(),
    )
    peak_increment_kib = peak_rss_kib - baseline_peak_rss_kib
    digest = hashlib.sha256(repr(result).encode("utf-8")).hexdigest()
    return {
        "function": function,
        "requested_count": count,
        "scenario": "synthetic-structural-mix-v1",
        "run_id": SYNTHETIC_RUN_ID,
        "record_count": case.record_count,
        "interval_count": case.interval_count,
        "session_count": case.session_count,
        "expected_slot_count": case.expected_slot_count,
        "wall_seconds": elapsed_seconds,
        "input_rss_kib": input_rss_kib,
        "peak_rss_kib": peak_rss_kib,
        "peak_increment_kib": peak_increment_kib,
        "result_type": type(result).__name__,
        "result_sha256": digest,
    }


def _worker_result(function: str, count_text: str) -> int:
    try:
        count = int(count_text)
        payload = profile_one(function, count)
    except (ValueError, RuntimeError, analysis.AnalysisInputError) as exc:
        print(f"PROFILE_ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    return 0


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return number


def _run_fresh_worker(
    function: str,
    count: int,
    timeout_seconds: int,
) -> dict[str, object]:
    script_path = str(Path(__file__).resolve())
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    command = [
        sys.executable,
        "-B",
        script_path,
        "--_worker",
        function,
        str(count),
    ]
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"{function} at {count} records exceeded {timeout_seconds}s timeout"
        ) from exc
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "no diagnostic output"
        raise RuntimeError(
            f"{function} at {count} records failed in worker "
            f"(exit {completed.returncode}): {detail}"
        )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"{function} worker did not return one JSON result: {completed.stdout!r}"
        ) from exc
    if payload.get("function") != function or payload.get("requested_count") != count:
        raise RuntimeError(f"{function} worker returned mismatched workload identity")
    if not isinstance(payload.get("record_count"), int) or payload["record_count"] < 0:
        raise RuntimeError(f"{function} worker returned an invalid observed record count")
    return payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Profile the seven pure market-analysis functions using synthetic-only "
            "workloads. Each repetition runs in a fresh child process."
        )
    )
    parser.add_argument(
        "--counts",
        nargs="+",
        type=_positive_int,
        default=list(DEFAULT_COUNTS),
        help="synthetic input sizes (default: 10000 100000; 1000000 is opt-in)",
    )
    parser.add_argument(
        "--functions",
        nargs="+",
        choices=FUNCTIONS,
        default=list(FUNCTIONS),
        help="analysis entry points to profile (default: all seven)",
    )
    parser.add_argument(
        "--repeats",
        type=_positive_int,
        default=DEFAULT_REPEATS,
        help="fresh-process repetitions per function and count (default: 3)",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=_positive_int,
        default=600,
        help="per-worker timeout (default: 600)",
    )
    parser.add_argument(
        "--allow-large",
        action="store_true",
        help="allow counts above 1000000 after reviewing prior RSS results",
    )
    parser.add_argument(
        "--_worker",
        nargs=2,
        metavar=("FUNCTION", "COUNT"),
        help=argparse.SUPPRESS,
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

    if args._worker:
        return _worker_result(args._worker[0], args._worker[1])

    if any(count > MAX_DEFAULT_COUNT for count in args.counts) and not args.allow_large:
        parser.error("counts above 1000000 require --allow-large after reviewing RSS results")

    print("SYNTHETIC_ONLY: no broker data, MT5, archive or database is read")
    print(
        "FUNCTION RECORDS REP WALL_SECONDS INPUT_RSS_KIB "
        "PEAK_RSS_KIB PEAK_INCREMENT_KIB RESULT_SHA256"
    )

    for function in args.functions:
        for count in args.counts:
            case_rows: list[dict[str, object]] = []
            for repetition in range(1, args.repeats + 1):
                payload = _run_fresh_worker(function, count, args.timeout_seconds)
                payload["repetition"] = repetition
                case_rows.append(payload)
                print(
                    f"{function} {payload['record_count']} {repetition} "
                    f"{payload['wall_seconds']:.6f} {payload['input_rss_kib']} "
                    f"{payload['peak_rss_kib']} {payload['peak_increment_kib']} "
                    f"{payload['result_sha256']}"
                )

            digests = {str(row["result_sha256"]) for row in case_rows}
            if len(digests) != 1:
                raise RuntimeError(
                    f"non-deterministic output digest for {function} at {count} records"
                )
            median_seconds = statistics.median(
                float(row["wall_seconds"]) for row in case_rows
            )
            max_peak_rss = max(int(row["peak_rss_kib"]) for row in case_rows)
            max_increment = max(int(row["peak_increment_kib"]) for row in case_rows)
            print(
                f"MEDIAN {function} {count} {median_seconds:.6f}s "
                f"MAX_PEAK_RSS {max_peak_rss}KiB "
                f"MAX_INCREMENT {max_increment}KiB DIGEST {next(iter(digests))}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
