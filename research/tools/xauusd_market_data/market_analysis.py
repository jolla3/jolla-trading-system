"""Pure, versioned descriptive measurements for HFM LIVE XAUUSD research.

This module has no MT5, filesystem, SQLite or DuckDB dependency. Callers must
supply already parsed observations, explicit source-set fingerprints, verified
time intervals and (for bar checks) closure-aware expected bar slots.

The module never assigns UTC to broker-server timestamps and never invents
missing observations. It is suitable for deterministic synthetic tests; a
synthetic source fingerprint does not make test output market evidence.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_CEILING, localcontext
from typing import Iterable, Sequence


FORMULA_VERSIONS = {
    "tick_frequency": "tick-frequency-v1",
    "spread_distribution": "spread-distribution-v1",
    "quote_gaps": "quote-interarrival-v1",
    "realized_volatility": "realized-log-volatility-v1",
    "session_summary": "session-summary-v1",
    "bar_integrity": "bar-integrity-v1",
    "clock_consistency": "clock-consistency-v1",
}

TIME_BASIS_SERVER_MSC = "broker_server_time_msc_not_utc"
TIME_BASIS_RAW_CLOCK = "raw_naive_clock_observations_no_timezone_assignment"

# MQL5 ENUM_TICK_FLAGS values: BID=2, ASK=4, LAST=8.
TICK_FLAG_BID = 2
TICK_FLAG_ASK = 4
TICK_FLAG_LAST = 8
QUOTE_UPDATE_FLAGS = TICK_FLAG_BID | TICK_FLAG_ASK

_VALID_QUALITY = {"ACCEPTED", "DEGRADED", "REJECTED"}
_SHA256_HEX = set("0123456789abcdef")


class AnalysisInputError(ValueError):
    """Input cannot safely support the requested measurement."""


@dataclass(frozen=True)
class AnalysisWindow:
    start_msc: int
    end_msc: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.start_msc, bool)
            or isinstance(self.end_msc, bool)
            or not isinstance(self.start_msc, int)
            or not isinstance(self.end_msc, int)
            or self.start_msc < 0
            or self.end_msc <= self.start_msc
        ):
            raise AnalysisInputError("window must be a positive half-open millisecond interval")


@dataclass(frozen=True)
class VerifiedInterval:
    """A half-open interval whose source/cursor continuity was verified upstream."""

    start_msc: int
    end_msc: int
    run_id: str

    def __post_init__(self) -> None:
        if (
            isinstance(self.start_msc, bool)
            or isinstance(self.end_msc, bool)
            or not isinstance(self.start_msc, int)
            or not isinstance(self.end_msc, int)
            or self.start_msc < 0
            or self.end_msc <= self.start_msc
        ):
            raise AnalysisInputError("verified interval must be a positive half-open interval")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise AnalysisInputError("verified interval requires a nonblank run_id")


@dataclass(frozen=True)
class TickObservation:
    tick_sequence: int
    time_msc_server: int
    bid: Decimal
    ask: Decimal
    last: Decimal
    flags: int
    run_id: str
    quality_status: str = "ACCEPTED"
    occurrence_id: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.tick_sequence, bool) or not isinstance(self.tick_sequence, int) or self.tick_sequence <= 0:
            raise AnalysisInputError("tick_sequence must be a positive integer")
        if isinstance(self.time_msc_server, bool) or not isinstance(self.time_msc_server, int) or self.time_msc_server <= 0:
            raise AnalysisInputError("time_msc_server must be a positive integer")
        if isinstance(self.flags, bool) or not isinstance(self.flags, int) or self.flags < 0:
            raise AnalysisInputError("flags must be a non-negative integer")
        if self.quality_status not in _VALID_QUALITY:
            raise AnalysisInputError(f"unknown tick quality status: {self.quality_status!r}")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise AnalysisInputError("tick requires a nonblank run_id")
        for name in ("bid", "ask", "last"):
            value = getattr(self, name)
            if not isinstance(value, Decimal) or not value.is_finite():
                raise AnalysisInputError(f"{name} must be a finite Decimal")


@dataclass(frozen=True)
class SessionWindow:
    label: str
    start_msc: int
    end_msc: int
    run_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label.strip():
            raise AnalysisInputError("session label must not be blank")
        if (
            isinstance(self.start_msc, bool)
            or isinstance(self.end_msc, bool)
            or not isinstance(self.start_msc, int)
            or not isinstance(self.end_msc, int)
            or self.start_msc < 0
            or self.end_msc <= self.start_msc
        ):
            raise AnalysisInputError("session must be a positive half-open interval")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise AnalysisInputError("session requires a nonblank run_id")


@dataclass(frozen=True)
class BarObservation:
    timeframe: str
    open_time_msc: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    tick_volume: int
    real_volume: int
    spread_points: int
    run_id: str
    is_completed: bool = True
    quality_status: str = "ACCEPTED"
    occurrence_id: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.timeframe, str) or not self.timeframe.strip():
            raise AnalysisInputError("bar timeframe must not be blank")
        if (
            isinstance(self.open_time_msc, bool)
            or not isinstance(self.open_time_msc, int)
            or self.open_time_msc <= 0
        ):
            raise AnalysisInputError("bar open time must be a positive integer")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise AnalysisInputError("bar requires a nonblank run_id")
        if not isinstance(self.is_completed, bool):
            raise AnalysisInputError("is_completed must be a boolean")
        for name in ("tick_volume", "real_volume", "spread_points"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise AnalysisInputError(f"{name} must be a non-negative integer")
        if self.quality_status not in _VALID_QUALITY:
            raise AnalysisInputError(f"unknown bar quality status: {self.quality_status!r}")
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            if not isinstance(value, Decimal) or not value.is_finite():
                raise AnalysisInputError(f"bar {name} must be a finite Decimal")


@dataclass(frozen=True)
class ExpectedBarSlot:
    """A completed-bar slot supplied by a separately verified session calendar."""

    timeframe: str
    open_time_msc: int
    run_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.timeframe, str) or not self.timeframe.strip():
            raise AnalysisInputError("expected bar slot requires a timeframe")
        if (
            isinstance(self.open_time_msc, bool)
            or not isinstance(self.open_time_msc, int)
            or self.open_time_msc <= 0
        ):
            raise AnalysisInputError("expected bar slot requires a positive integer open time")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise AnalysisInputError("expected bar slot requires a nonblank run_id")


@dataclass(frozen=True)
class ClockObservation:
    poll_sequence: int
    server_time_calculated: datetime
    last_quote_server_time: datetime
    gmt_time: datetime
    local_time: datetime
    clock_quality: str
    run_id: str
    quality_status: str = "ACCEPTED"

    def __post_init__(self) -> None:
        if isinstance(self.poll_sequence, bool) or not isinstance(self.poll_sequence, int) or self.poll_sequence <= 0:
            raise AnalysisInputError("poll_sequence must be a positive integer")
        if self.quality_status not in _VALID_QUALITY:
            raise AnalysisInputError(f"unknown clock quality status: {self.quality_status!r}")
        if not isinstance(self.run_id, str) or not self.run_id.strip():
            raise AnalysisInputError("clock observation requires a nonblank run_id")
        for name in ("server_time_calculated", "last_quote_server_time", "gmt_time", "local_time"):
            value = getattr(self, name)
            if not isinstance(value, datetime):
                raise AnalysisInputError(f"{name} must be a datetime")
            if value.tzinfo is not None:
                raise AnalysisInputError(
                    f"{name} must remain timezone-naive; this module does not assign UTC"
                )


@dataclass(frozen=True)
class MetricMetadata:
    formula_version: str
    source_set_fingerprint: str
    run_id: str
    time_basis: str
    input_count: int
    eligible_count: int
    excluded_count: int
    degraded_count: int
    rejected_count: int


@dataclass(frozen=True)
class TickFrequencyResult:
    metadata: MetricMetadata
    window: AnalysisWindow
    covered_duration_ms: int
    coverage_fraction: Decimal
    tick_count: int
    quote_update_count: int
    ticks_per_second: Decimal | None
    quote_updates_per_second: Decimal | None


@dataclass(frozen=True)
class SpreadDistributionResult:
    metadata: MetricMetadata
    tick_size: Decimal
    valid_quote_count: int
    non_quote_update_count: int
    invalid_quote_count: int
    outside_verified_intervals_count: int
    degraded_tick_count: int
    rejected_tick_count: int
    min_price_units: Decimal | None
    max_price_units: Decimal | None
    mean_price_units: Decimal | None
    median_price_units: Decimal | None
    p90_price_units: Decimal | None
    p95_price_units: Decimal | None
    p99_price_units: Decimal | None
    median_points: Decimal | None
    p95_points: Decimal | None


@dataclass(frozen=True)
class QuoteGapResult:
    metadata: MetricMetadata
    covered_interval_count: int
    intervals_without_quote_updates: int
    non_quote_update_count: int
    invalid_quote_count: int
    outside_verified_intervals_count: int
    degraded_tick_count: int
    rejected_tick_count: int
    gap_count: int
    min_gap_ms: int | None
    median_gap_ms: Decimal | None
    p90_gap_ms: Decimal | None
    p95_gap_ms: Decimal | None
    max_gap_ms: int | None


@dataclass(frozen=True)
class VolatilityResult:
    metadata: MetricMetadata
    price_basis: str
    price_sample_count: int
    return_count: int
    invalid_price_count: int
    realized_log_volatility: Decimal | None
    mean_absolute_log_return: Decimal | None
    max_absolute_log_return: Decimal | None


@dataclass(frozen=True)
class SessionSlice:
    label: str
    window: AnalysisWindow
    covered_duration_ms: int
    coverage_fraction: Decimal
    tick_count: int
    quote_update_count: int
    ticks_per_second: Decimal | None
    median_spread_price_units: Decimal | None
    p95_spread_price_units: Decimal | None
    median_spread_points: Decimal | None
    p95_spread_points: Decimal | None
    valid_spread_count: int


@dataclass(frozen=True)
class SessionSummaryResult:
    metadata: MetricMetadata
    sessions: tuple[SessionSlice, ...]


@dataclass(frozen=True)
class BarIntegrityResult:
    metadata: MetricMetadata
    completed_observation_count: int
    forming_observation_count: int
    degraded_observation_count: int
    rejected_observation_count: int
    invalid_ohlc_count: int
    unusable_expected_slots: tuple[ExpectedBarSlot, ...]
    out_of_order_count: int
    out_of_order_occurrences: tuple[str, ...]
    duplicate_sightings: int
    conflicting_key_count: int
    conflicting_sightings: int
    missing_expected_slots: tuple[ExpectedBarSlot, ...]
    invalid_ohlc_occurrences: tuple[str, ...]


@dataclass(frozen=True)
class ClockConsistencyResult:
    metadata: MetricMetadata
    server_minus_gmt_min_ms: int | None
    server_minus_gmt_median_ms: Decimal | None
    server_minus_gmt_max_ms: int | None
    local_minus_gmt_median_ms: Decimal | None
    quote_lag_median_ms: Decimal | None
    offset_change_count: int
    estimated_offset_drift_ms_per_hour: Decimal | None
    fresh_quote_crosscheck_count: int
    calculated_only_count: int
    interpretation: str = (
        "calculated server-minus-GMT is a terminal-derived estimate, not independent UTC proof"
    )


def _validate_fingerprint(value: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(char not in _SHA256_HEX for char in value.lower())
    ):
        raise AnalysisInputError("source_set_fingerprint must be a 64-character SHA-256 hex digest")
    return value.lower()


def _single_run_id(*groups: Iterable[object]) -> str:
    """Reject mixed source runs rather than pooling independent capture histories."""
    run_ids: set[str] = set()
    for group in groups:
        for item in group:
            run_id = getattr(item, "run_id", None)
            if not isinstance(run_id, str) or not run_id.strip():
                raise AnalysisInputError("every source observation must carry a nonblank run_id")
            run_ids.add(run_id)
            if len(run_ids) > 1:
                raise AnalysisInputError("one analysis call must not mix collector runs")
    return next(iter(run_ids), "EMPTY_INPUT")


def _quality_status_counts(observations: Iterable[object]) -> tuple[int, int]:
    degraded = rejected = 0
    for observation in observations:
        status = getattr(observation, "quality_status", None)
        if status == "DEGRADED":
            degraded += 1
        elif status == "REJECTED":
            rejected += 1
    return degraded, rejected


def _metadata(
    formula: str,
    fingerprint: str,
    run_id: str,
    time_basis: str,
    input_count: int,
    eligible_count: int,
    degraded_count: int = 0,
    rejected_count: int = 0,
) -> MetricMetadata:
    if input_count < eligible_count:
        raise AnalysisInputError("eligible sample count cannot exceed input count")
    if degraded_count < 0 or rejected_count < 0 or degraded_count + rejected_count > input_count:
        raise AnalysisInputError("quality-state counts exceed the input sample count")
    return MetricMetadata(
        formula_version=formula,
        source_set_fingerprint=_validate_fingerprint(fingerprint),
        run_id=run_id,
        time_basis=time_basis,
        input_count=input_count,
        eligible_count=eligible_count,
        excluded_count=input_count - eligible_count,
        degraded_count=degraded_count,
        rejected_count=rejected_count,
    )


def _validate_ticks(ticks: Iterable[TickObservation]) -> list[TickObservation]:
    materialized = list(ticks)
    previous_sequence = 0
    previous_time = 0
    for tick in materialized:
        if not isinstance(tick, TickObservation):
            raise AnalysisInputError("ticks must contain TickObservation values")
        if tick.tick_sequence <= previous_sequence:
            raise AnalysisInputError("tick_sequence must be strictly increasing in source order")
        if tick.time_msc_server < previous_time:
            raise AnalysisInputError("tick event time moves backwards in source sequence")
        previous_sequence = tick.tick_sequence
        previous_time = tick.time_msc_server
    _single_run_id(materialized)
    return materialized


def _merge_intervals(intervals: Iterable[VerifiedInterval]) -> list[VerifiedInterval]:
    materialized = list(intervals)
    if any(not isinstance(item, VerifiedInterval) for item in materialized):
        raise AnalysisInputError("intervals must contain VerifiedInterval values")
    _single_run_id(materialized)
    ordered = sorted(materialized, key=lambda item: (item.start_msc, item.end_msc))
    merged: list[VerifiedInterval] = []
    for item in ordered:
        if not merged or item.start_msc > merged[-1].end_msc:
            merged.append(item)
        else:
            previous = merged[-1]
            merged[-1] = VerifiedInterval(
                previous.start_msc,
                max(previous.end_msc, item.end_msc),
                item.run_id,
            )
    return merged


def _clip_intervals(
    intervals: Sequence[VerifiedInterval], window: AnalysisWindow
) -> list[VerifiedInterval]:
    clipped = []
    for item in intervals:
        start = max(item.start_msc, window.start_msc)
        end = min(item.end_msc, window.end_msc)
        if start < end:
            clipped.append(VerifiedInterval(start, end, item.run_id))
    return _merge_intervals(clipped)


def _covered_duration(intervals: Sequence[VerifiedInterval]) -> int:
    return sum(item.end_msc - item.start_msc for item in intervals)


def _interval_starts(intervals: Sequence[VerifiedInterval]) -> list[int]:
    return [item.start_msc for item in intervals]


def _interval_index(time_msc: int, intervals: Sequence[VerifiedInterval], starts: Sequence[int]) -> int | None:
    index = bisect_right(starts, time_msc) - 1
    if index >= 0 and intervals[index].start_msc <= time_msc < intervals[index].end_msc:
        return index
    return None


def _is_quote_update(tick: TickObservation) -> bool:
    return bool(tick.flags & QUOTE_UPDATE_FLAGS)


def _valid_quote(tick: TickObservation) -> bool:
    return tick.bid > 0 and tick.ask > 0 and tick.ask >= tick.bid


def _quantile_nearest_rank(values: Sequence[Decimal], percentile: Decimal) -> Decimal:
    if not values:
        raise AnalysisInputError("cannot calculate quantile of an empty sample")
    if not Decimal(0) < percentile <= Decimal(1):
        raise AnalysisInputError("percentile must be in (0, 1]")
    ordered = sorted(values)
    rank = int((percentile * len(ordered)).to_integral_value(rounding=ROUND_CEILING))
    return ordered[max(0, rank - 1)]


def _distribution(values: Sequence[Decimal]) -> tuple[
    Decimal | None, Decimal | None, Decimal | None, Decimal | None,
    Decimal | None, Decimal | None, Decimal | None
]:
    if not values:
        return (None, None, None, None, None, None, None)
    ordered = sorted(values)
    n = len(ordered)
    with localcontext() as context:
        context.prec = 28
        mean = sum(ordered, Decimal(0)) / Decimal(n)
        if n % 2:
            median = ordered[n // 2]
        else:
            median = (ordered[n // 2 - 1] + ordered[n // 2]) / Decimal(2)
    return (
        ordered[0],
        ordered[-1],
        mean,
        median,
        _quantile_nearest_rank(ordered, Decimal("0.90")),
        _quantile_nearest_rank(ordered, Decimal("0.95")),
        _quantile_nearest_rank(ordered, Decimal("0.99")),
    )


def analyze_tick_frequency(
    ticks: Iterable[TickObservation],
    *,
    window: AnalysisWindow,
    verified_intervals: Iterable[VerifiedInterval],
    source_set_fingerprint: str,
) -> TickFrequencyResult:
    """Count all tick events and Bid/Ask update events per verified second.

    The rate denominator is the union of explicitly verified intervals clipped
    to the requested half-open window, never the wall-clock span between first
    and last tick.
    """
    rows = _validate_ticks(ticks)
    source_intervals = _merge_intervals(verified_intervals)
    run_id = _single_run_id(rows, source_intervals)
    intervals = _clip_intervals(source_intervals, window)
    covered_ms = _covered_duration(intervals)
    starts = _interval_starts(intervals)
    in_window = [t for t in rows if window.start_msc <= t.time_msc_server < window.end_msc]
    eligible = [
        t for t in in_window
        if t.quality_status == "ACCEPTED"
        and _interval_index(t.time_msc_server, intervals, starts) is not None
    ]
    quote_updates = sum(1 for tick in eligible if _is_quote_update(tick))
    degraded_count, rejected_count = _quality_status_counts(in_window)
    coverage = Decimal(covered_ms) / Decimal(window.end_msc - window.start_msc)
    with localcontext() as context:
        context.prec = 28
        ticks_rate = (
            Decimal(len(eligible)) * Decimal(1000) / Decimal(covered_ms)
            if covered_ms else None
        )
        quote_rate = (
            Decimal(quote_updates) * Decimal(1000) / Decimal(covered_ms)
            if covered_ms else None
        )
    return TickFrequencyResult(
        metadata=_metadata(
            FORMULA_VERSIONS["tick_frequency"],
            source_set_fingerprint,
            run_id,
            TIME_BASIS_SERVER_MSC,
            len(in_window),
            len(eligible),
            degraded_count,
            rejected_count,
        ),
        window=window,
        covered_duration_ms=covered_ms,
        coverage_fraction=coverage,
        tick_count=len(eligible),
        quote_update_count=quote_updates,
        ticks_per_second=ticks_rate,
        quote_updates_per_second=quote_rate,
    )


def analyze_spread_distribution(
    ticks: Iterable[TickObservation],
    *,
    verified_intervals: Iterable[VerifiedInterval],
    tick_size: Decimal,
    source_set_fingerprint: str,
) -> SpreadDistributionResult:
    """Measure spreads only on valid accepted Bid/Ask update ticks.

    Quantiles use the nearest-rank method. The function does not round spread
    values to display digits or infer a tick size from observed prices.
    """
    if not isinstance(tick_size, Decimal) or not tick_size.is_finite() or tick_size <= 0:
        raise AnalysisInputError("tick_size must be a positive finite Decimal")
    rows = _validate_ticks(ticks)
    intervals = _merge_intervals(verified_intervals)
    run_id = _single_run_id(rows, intervals)
    starts = _interval_starts(intervals)
    values: list[Decimal] = []
    non_quote = invalid = outside_coverage = degraded = rejected = 0
    for tick in rows:
        if tick.quality_status == "DEGRADED":
            degraded += 1
            continue
        if tick.quality_status == "REJECTED":
            rejected += 1
            continue
        if _interval_index(tick.time_msc_server, intervals, starts) is None:
            outside_coverage += 1
            continue
        if not _is_quote_update(tick):
            non_quote += 1
            continue
        if not _valid_quote(tick):
            invalid += 1
            continue
        values.append(tick.ask - tick.bid)
    stats = _distribution(values)
    degraded_count, rejected_count = _quality_status_counts(rows)
    return SpreadDistributionResult(
        metadata=_metadata(
            FORMULA_VERSIONS["spread_distribution"],
            source_set_fingerprint,
            run_id,
            TIME_BASIS_SERVER_MSC,
            len(rows),
            len(values),
            degraded_count,
            rejected_count,
        ),
        tick_size=tick_size,
        valid_quote_count=len(values),
        non_quote_update_count=non_quote,
        invalid_quote_count=invalid,
        outside_verified_intervals_count=outside_coverage,
        degraded_tick_count=degraded,
        rejected_tick_count=rejected,
        min_price_units=stats[0],
        max_price_units=stats[1],
        mean_price_units=stats[2],
        median_price_units=stats[3],
        p90_price_units=stats[4],
        p95_price_units=stats[5],
        p99_price_units=stats[6],
        median_points=(stats[3] / tick_size if stats[3] is not None else None),
        p95_points=(stats[5] / tick_size if stats[5] is not None else None),
    )


def analyze_quote_gaps(
    ticks: Iterable[TickObservation],
    *,
    verified_intervals: Iterable[VerifiedInterval],
    source_set_fingerprint: str,
) -> QuoteGapResult:
    """Measure quote-update inter-arrival gaps without bridging unverified time.

    A quote update is a tick whose MQL5 flags contain BID or ASK. Gaps are
    calculated only between updates within the same verified interval.
    """
    rows = _validate_ticks(ticks)
    intervals = _merge_intervals(verified_intervals)
    run_id = _single_run_id(rows, intervals)
    starts = _interval_starts(intervals)
    non_quote_updates = invalid_quotes = outside_coverage = 0
    degraded_ticks = rejected_ticks = 0
    eligible: list[TickObservation] = []
    for tick in rows:
        if tick.quality_status == "DEGRADED":
            degraded_ticks += 1
            continue
        if tick.quality_status == "REJECTED":
            rejected_ticks += 1
            continue
        if _interval_index(tick.time_msc_server, intervals, starts) is None:
            outside_coverage += 1
            continue
        if not _is_quote_update(tick):
            non_quote_updates += 1
            continue
        if not _valid_quote(tick):
            invalid_quotes += 1
            continue
        eligible.append(tick)
    by_interval: list[list[TickObservation]] = [[] for _ in intervals]
    for tick in eligible:
        index = _interval_index(tick.time_msc_server, intervals, starts)
        assert index is not None
        by_interval[index].append(tick)
    gaps: list[Decimal] = []
    empty_intervals = 0
    for group in by_interval:
        if not group:
            empty_intervals += 1
            continue
        for previous, current in zip(group, group[1:]):
            gaps.append(Decimal(current.time_msc_server - previous.time_msc_server))
    stats = _distribution(gaps)
    degraded_count, rejected_count = _quality_status_counts(rows)
    return QuoteGapResult(
        metadata=_metadata(
            FORMULA_VERSIONS["quote_gaps"],
            source_set_fingerprint,
            run_id,
            TIME_BASIS_SERVER_MSC,
            len(rows),
            len(eligible),
            degraded_count,
            rejected_count,
        ),
        covered_interval_count=len(intervals),
        intervals_without_quote_updates=empty_intervals,
        non_quote_update_count=non_quote_updates,
        invalid_quote_count=invalid_quotes,
        outside_verified_intervals_count=outside_coverage,
        degraded_tick_count=degraded_ticks,
        rejected_tick_count=rejected_ticks,
        gap_count=len(gaps),
        min_gap_ms=(int(stats[0]) if stats[0] is not None else None),
        median_gap_ms=stats[3],
        p90_gap_ms=stats[4],
        p95_gap_ms=stats[5],
        max_gap_ms=(int(stats[1]) if stats[1] is not None else None),
    )


def _selected_price(tick: TickObservation, basis: str) -> Decimal | None:
    if basis == "mid":
        return (tick.bid + tick.ask) / Decimal(2) if _valid_quote(tick) else None
    if basis == "bid":
        return tick.bid if _valid_quote(tick) else None
    if basis == "ask":
        return tick.ask if _valid_quote(tick) else None
    if basis == "last":
        return tick.last if tick.last > 0 and tick.flags & TICK_FLAG_LAST else None
    raise AnalysisInputError("price_basis must be one of: mid, bid, ask, last")


def analyze_volatility(
    ticks: Iterable[TickObservation],
    *,
    verified_intervals: Iterable[VerifiedInterval],
    source_set_fingerprint: str,
    price_basis: str = "mid",
) -> VolatilityResult:
    """Calculate unannualized realized log volatility on explicit price updates.

    Mid/Bid/Ask use Bid/Ask update ticks; Last uses Last-update ticks. Returns
    are never calculated across separate verified intervals.
    """
    if price_basis not in {"mid", "bid", "ask", "last"}:
        raise AnalysisInputError("price_basis must be one of: mid, bid, ask, last")
    rows = _validate_ticks(ticks)
    intervals = _merge_intervals(verified_intervals)
    run_id = _single_run_id(rows, intervals)
    starts = _interval_starts(intervals)
    groups: list[list[Decimal]] = [[] for _ in intervals]
    eligible_count = 0
    invalid_price_count = 0
    for tick in rows:
        if tick.quality_status != "ACCEPTED":
            continue
        index = _interval_index(tick.time_msc_server, intervals, starts)
        if index is None:
            continue
        if price_basis == "last":
            selected_update = bool(tick.flags & TICK_FLAG_LAST)
        else:
            selected_update = _is_quote_update(tick)
        if not selected_update:
            continue
        price = _selected_price(tick, price_basis)
        if price is None or price <= 0:
            invalid_price_count += 1
            continue
        eligible_count += 1
        groups[index].append(price)

    degraded_count, rejected_count = _quality_status_counts(rows)
    squared_return_sum = Decimal(0)
    absolute_return_sum = Decimal(0)
    return_count = 0
    max_absolute_return: Decimal | None = None
    with localcontext() as context:
        context.prec = 28
        for group in groups:
            for previous, current in zip(group, group[1:]):
                if previous <= 0 or current <= 0:
                    continue
                log_return = (current / previous).ln()
                squared_return_sum += log_return * log_return
                absolute_return = abs(log_return)
                absolute_return_sum += absolute_return
                if max_absolute_return is None or absolute_return > max_absolute_return:
                    max_absolute_return = absolute_return
                return_count += 1
        if return_count:
            realized = squared_return_sum.sqrt()
            mean_abs = absolute_return_sum / Decimal(return_count)
        else:
            realized = mean_abs = max_absolute_return = None

    return VolatilityResult(
        metadata=_metadata(
            FORMULA_VERSIONS["realized_volatility"],
            source_set_fingerprint,
            run_id,
            TIME_BASIS_SERVER_MSC,
            len(rows),
            eligible_count,
            degraded_count,
            rejected_count,
        ),
        price_basis=price_basis,
        price_sample_count=eligible_count,
        return_count=return_count,
        invalid_price_count=invalid_price_count,
        realized_log_volatility=realized,
        mean_absolute_log_return=mean_abs,
        max_absolute_log_return=max_absolute_return,
    )


def analyze_sessions(
    ticks: Iterable[TickObservation],
    *,
    sessions: Iterable[SessionWindow],
    verified_intervals: Iterable[VerifiedInterval],
    tick_size: Decimal,
    source_set_fingerprint: str,
) -> SessionSummaryResult:
    """Summarize activity/spread over caller-supplied broker-time session windows.

    The caller owns session schedule interpretation and timezone mapping. This
    function rejects overlapping session windows and never labels sessions
    Asian/London/New York on its own.
    """
    rows = _validate_ticks(ticks)
    if not isinstance(tick_size, Decimal) or not tick_size.is_finite() or tick_size <= 0:
        raise AnalysisInputError("tick_size must be a positive finite Decimal")
    supplied_sessions = list(sessions)
    if any(not isinstance(item, SessionWindow) for item in supplied_sessions):
        raise AnalysisInputError("sessions must contain SessionWindow values")
    ordered_sessions = sorted(supplied_sessions, key=lambda item: (item.start_msc, item.end_msc))
    for previous, current in zip(ordered_sessions, ordered_sessions[1:]):
        if current.start_msc < previous.end_msc:
            raise AnalysisInputError("session windows must not overlap")
    intervals = _merge_intervals(verified_intervals)
    run_id = _single_run_id(rows, intervals, ordered_sessions)
    output: list[SessionSlice] = []
    total_eligible = 0
    for session in ordered_sessions:
        window = AnalysisWindow(session.start_msc, session.end_msc)
        clipped = _clip_intervals(intervals, window)
        starts = _interval_starts(clipped)
        in_window = [t for t in rows if session.start_msc <= t.time_msc_server < session.end_msc]
        eligible = [
            t for t in in_window
            if t.quality_status == "ACCEPTED"
            and _interval_index(t.time_msc_server, clipped, starts) is not None
        ]
        total_eligible += len(eligible)
        covered = _covered_duration(clipped)
        coverage = Decimal(covered) / Decimal(session.end_msc - session.start_msc)
        rate = (
            Decimal(len(eligible)) * Decimal(1000) / Decimal(covered)
            if covered else None
        )
        spread_rows = [t for t in eligible if _is_quote_update(t) and _valid_quote(t)]
        spreads = [t.ask - t.bid for t in spread_rows]
        spread_stats = _distribution(spreads)
        output.append(
            SessionSlice(
                label=session.label,
                window=window,
                covered_duration_ms=covered,
                coverage_fraction=coverage,
                tick_count=len(eligible),
                quote_update_count=sum(1 for t in eligible if _is_quote_update(t)),
                ticks_per_second=rate,
                median_spread_price_units=spread_stats[3],
                p95_spread_price_units=spread_stats[5],
                median_spread_points=(
                    spread_stats[3] / tick_size if spread_stats[3] is not None else None
                ),
                p95_spread_points=(
                    spread_stats[5] / tick_size if spread_stats[5] is not None else None
                ),
                valid_spread_count=len(spreads),
            )
        )
    degraded_count, rejected_count = _quality_status_counts(rows)
    return SessionSummaryResult(
        metadata=_metadata(
            FORMULA_VERSIONS["session_summary"],
            source_set_fingerprint,
            run_id,
            TIME_BASIS_SERVER_MSC,
            len(rows),
            total_eligible,
            degraded_count,
            rejected_count,
        ),
        sessions=tuple(output),
    )


def _valid_ohlc(bar: BarObservation) -> bool:
    return (
        bar.tick_volume >= 0
        and bar.low > 0
        and bar.high >= bar.low
        and bar.low <= bar.open <= bar.high
        and bar.low <= bar.close <= bar.high
    )


def _bar_payload_differs(first: BarObservation, other: BarObservation) -> bool:
    return (
        first.open != other.open
        or first.high != other.high
        or first.low != other.low
        or first.close != other.close
        or first.tick_volume != other.tick_volume
        or first.real_volume != other.real_volume
        or first.spread_points != other.spread_points
    )


def analyze_bar_integrity(
    bars: Iterable[BarObservation],
    *,
    expected_slots: Iterable[ExpectedBarSlot],
    source_set_fingerprint: str,
) -> BarIntegrityResult:
    """Check completed OHLC bars against caller-supplied expected open slots.

    Expected slots must already account for broker sessions and scheduled
    closures. Forming bars are counted separately and never satisfy a completed
    slot. Identical sightings and conflicting payloads remain distinguishable.
    """
    rows = list(bars)
    expected = list(expected_slots)
    if any(not isinstance(item, BarObservation) for item in rows):
        raise AnalysisInputError("bars must contain BarObservation values")
    if any(not isinstance(item, ExpectedBarSlot) for item in expected):
        raise AnalysisInputError("expected_slots must contain ExpectedBarSlot values")
    run_id = _single_run_id(rows, expected)
    expected_key_set: set[tuple[str, int]] = set()
    for slot in expected:
        key = (slot.timeframe, slot.open_time_msc)
        if key in expected_key_set:
            raise AnalysisInputError("expected bar slots contain duplicate keys")
        expected_key_set.add(key)
    del expected_key_set

    # One state map represents every completed key, including keys seen only
    # with degraded, rejected or invalid observations. Valid sightings retain
    # only their first payload and aggregate duplicate/conflict counters.
    completed_state_by_key: dict[
        tuple[str, int], tuple[BarObservation | None, int, bool]
    ] = {}
    forming = degraded = rejected = invalid = 0
    invalid_refs: list[str] = []
    out_of_order_refs: list[str] = []
    previous_open_by_timeframe: dict[str, int] = {}
    valid_observations = 0
    duplicate_sightings = 0
    conflicting_keys = 0
    conflicting_sightings = 0

    for index, bar in enumerate(rows):
        previous_open = previous_open_by_timeframe.get(bar.timeframe)
        if previous_open is not None and bar.open_time_msc < previous_open:
            out_of_order_refs.append(bar.occurrence_id or f"bar-index-{index}")
        if previous_open is None or bar.open_time_msc > previous_open:
            previous_open_by_timeframe[bar.timeframe] = bar.open_time_msc
        if not bar.is_completed:
            forming += 1
            continue

        key = (bar.timeframe, bar.open_time_msc)
        state = completed_state_by_key.get(key)
        if state is None:
            first_valid_bar: BarObservation | None = None
            valid_sighting_count = 0
            is_conflicting = False
        else:
            first_valid_bar, valid_sighting_count, is_conflicting = state

        if bar.quality_status == "DEGRADED":
            degraded += 1
        elif bar.quality_status == "REJECTED":
            rejected += 1
        elif not _valid_ohlc(bar):
            invalid += 1
            invalid_refs.append(bar.occurrence_id or f"bar-index-{index}")
        else:
            valid_observations += 1
            if first_valid_bar is None:
                first_valid_bar = bar
                valid_sighting_count = 1
            else:
                duplicate_sightings += 1
                valid_sighting_count += 1
                if not is_conflicting and _bar_payload_differs(first_valid_bar, bar):
                    is_conflicting = True
                    conflicting_keys += 1
                    conflicting_sightings += valid_sighting_count - 1
                elif is_conflicting:
                    conflicting_sightings += 1

        completed_state_by_key[key] = (
            first_valid_bar,
            valid_sighting_count,
            is_conflicting,
        )

    missing_slots: list[ExpectedBarSlot] = []
    unusable_slots: list[ExpectedBarSlot] = []
    for slot in expected:
        state = completed_state_by_key.get((slot.timeframe, slot.open_time_msc))
        if state is None:
            missing_slots.append(slot)
        elif state[1] == 0:
            unusable_slots.append(slot)

    degraded_count, rejected_count = _quality_status_counts(rows)
    return BarIntegrityResult(
        metadata=_metadata(
            FORMULA_VERSIONS["bar_integrity"],
            source_set_fingerprint,
            run_id,
            TIME_BASIS_SERVER_MSC,
            len(rows),
            valid_observations,
            degraded_count,
            rejected_count,
        ),
        completed_observation_count=valid_observations,
        forming_observation_count=forming,
        degraded_observation_count=degraded,
        rejected_observation_count=rejected,
        invalid_ohlc_count=invalid,
        unusable_expected_slots=tuple(unusable_slots),
        out_of_order_count=len(out_of_order_refs),
        out_of_order_occurrences=tuple(out_of_order_refs),
        duplicate_sightings=duplicate_sightings,
        conflicting_key_count=conflicting_keys,
        conflicting_sightings=conflicting_sightings,
        missing_expected_slots=tuple(missing_slots),
        invalid_ohlc_occurrences=tuple(invalid_refs),
    )


def _milliseconds(delta_seconds: Decimal) -> int:
    return int((delta_seconds * Decimal(1000)).to_integral_value())


def _median_decimal(values: Sequence[int]) -> Decimal | None:
    if not values:
        return None
    ordered = sorted(Decimal(value) for value in values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / Decimal(2)


def analyze_clocks(
    observations: Iterable[ClockObservation],
    *,
    source_set_fingerprint: str,
    offset_change_threshold_ms: int = 1000,
) -> ClockConsistencyResult:
    """Summarize raw clock relationships without assigning timezone identity.

    Datetimes must be naive source values. Server-minus-GMT, local-minus-GMT
    and calculated-server-minus-last-quote are reported as observed offsets/
    lags only. TimeGMT and TimeLocal depend on the terminal host configuration.
    """
    if (
        isinstance(offset_change_threshold_ms, bool)
        or not isinstance(offset_change_threshold_ms, int)
        or offset_change_threshold_ms < 0
    ):
        raise AnalysisInputError("offset_change_threshold_ms must be a non-negative integer")
    rows = list(observations)
    run_id = _single_run_id(rows)
    previous_sequence = 0
    for row in rows:
        if not isinstance(row, ClockObservation):
            raise AnalysisInputError("observations must contain ClockObservation values")
        if row.poll_sequence <= previous_sequence:
            raise AnalysisInputError("poll_sequence must be strictly increasing")
        previous_sequence = row.poll_sequence
    eligible = [row for row in rows if row.quality_status == "ACCEPTED"]
    server_offsets = [
        _milliseconds(Decimal(str((row.server_time_calculated - row.gmt_time).total_seconds())))
        for row in eligible
    ]
    local_offsets = [
        _milliseconds(Decimal(str((row.local_time - row.gmt_time).total_seconds())))
        for row in eligible
    ]
    quote_lags = [
        _milliseconds(Decimal(str((row.server_time_calculated - row.last_quote_server_time).total_seconds())))
        for row in eligible
    ]
    changes = sum(
        1 for left, right in zip(server_offsets, server_offsets[1:])
        if abs(right - left) > offset_change_threshold_ms
    )
    degraded_count, rejected_count = _quality_status_counts(rows)
    drift = None
    if len(eligible) >= 2:
        elapsed = Decimal(str((eligible[-1].gmt_time - eligible[0].gmt_time).total_seconds()))
        if elapsed > 0:
            drift = (
                Decimal(server_offsets[-1] - server_offsets[0])
                * Decimal(3600)
                / elapsed
            )
    return ClockConsistencyResult(
        metadata=_metadata(
            FORMULA_VERSIONS["clock_consistency"],
            source_set_fingerprint,
            run_id,
            TIME_BASIS_RAW_CLOCK,
            len(rows),
            len(eligible),
            degraded_count,
            rejected_count,
        ),
        server_minus_gmt_min_ms=min(server_offsets) if server_offsets else None,
        server_minus_gmt_median_ms=_median_decimal(server_offsets),
        server_minus_gmt_max_ms=max(server_offsets) if server_offsets else None,
        local_minus_gmt_median_ms=_median_decimal(local_offsets),
        quote_lag_median_ms=_median_decimal(quote_lags),
        offset_change_count=changes,
        estimated_offset_drift_ms_per_hour=drift,
        fresh_quote_crosscheck_count=sum(
            1 for row in eligible if row.clock_quality == "fresh_quote_crosscheck"
        ),
        calculated_only_count=sum(
            1 for row in eligible if row.clock_quality == "calculated_only"
        ),
    )
