from __future__ import annotations

import hashlib
import sys
import unittest
from datetime import datetime
from decimal import Decimal
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import market_analysis as analysis  # noqa: E402


SOURCE_HASH = hashlib.sha256(b"synthetic-analysis-fixture-v1").hexdigest()
D = Decimal


def tick(
    sequence: int,
    time_msc: int,
    bid: str = "100.00",
    ask: str = "100.10",
    last: str = "0.00",
    flags: int = analysis.TICK_FLAG_BID,
    quality: str = "ACCEPTED",
    run_id: str = "synthetic-run",
) -> analysis.TickObservation:
    return analysis.TickObservation(
        tick_sequence=sequence,
        time_msc_server=time_msc,
        bid=D(bid),
        ask=D(ask),
        last=D(last),
        flags=flags,
        quality_status=quality,
        occurrence_id=f"synthetic:{sequence}",
        run_id=run_id,
    )


def verified_interval(
    start_msc: int, end_msc: int, run_id: str = "synthetic-run"
) -> analysis.VerifiedInterval:
    return analysis.VerifiedInterval(start_msc, end_msc, run_id=run_id)


def bar(
    timeframe: str,
    open_time: int,
    *,
    open_price: str = "100",
    high: str = "110",
    low: str = "90",
    close: str = "105",
    volume: int = 5,
    completed: bool = True,
    quality: str = "ACCEPTED",
    occurrence: str = "",
    real_volume: int = 0,
    spread_points: int = 0,
    run_id: str = "synthetic-run",
) -> analysis.BarObservation:
    return analysis.BarObservation(
        timeframe=timeframe,
        open_time_msc=open_time,
        open=D(open_price),
        high=D(high),
        low=D(low),
        close=D(close),
        tick_volume=volume,
        real_volume=real_volume,
        spread_points=spread_points,
        is_completed=completed,
        quality_status=quality,
        occurrence_id=occurrence,
        run_id=run_id,
    )


class AnalysisInputContractTests(unittest.TestCase):
    def test_sha256_fingerprint_is_required(self) -> None:
        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_spread_distribution(
                [], verified_intervals=[], tick_size=D("0.01"), source_set_fingerprint="synthetic"
            )

    def test_tick_sequence_must_be_strictly_increasing(self) -> None:
        rows = [tick(2, 100), tick(1, 200)]
        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_tick_frequency(
                rows,
                window=analysis.AnalysisWindow(0, 1000),
                verified_intervals=[verified_interval(0, 1000)],
                source_set_fingerprint=SOURCE_HASH,
            )

    def test_tick_event_time_must_not_move_backwards(self) -> None:
        rows = [tick(1, 200), tick(2, 100)]
        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_spread_distribution(
                rows,
                verified_intervals=[verified_interval(0, 1000)],
                tick_size=D("0.01"),
                source_set_fingerprint=SOURCE_HASH,
            )

    def test_mixed_collector_runs_are_rejected(self) -> None:
        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_spread_distribution(
                [
                    tick(1, 100, run_id="capture-a"),
                    tick(2, 200, run_id="capture-b"),
                ],
                verified_intervals=[verified_interval(0, 1000, run_id="capture-a")],
                tick_size=D("0.01"),
                source_set_fingerprint=SOURCE_HASH,
            )

        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_tick_frequency(
                [tick(1, 100, run_id="capture-a")],
                window=analysis.AnalysisWindow(0, 1000),
                verified_intervals=[
                    verified_interval(0, 1000, run_id="capture-b")
                ],
                source_set_fingerprint=SOURCE_HASH,
            )

    def test_result_metadata_retains_exact_run_identity(self) -> None:
        result = analysis.analyze_spread_distribution(
            [tick(1, 100, run_id="hfm-run-20261119")],
            verified_intervals=[verified_interval(0, 1000, run_id="hfm-run-20261119")],
            tick_size=D("0.01"),
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.metadata.run_id, "hfm-run-20261119")

    def test_aware_clock_datetime_is_rejected_at_observation_construction(self) -> None:
        from datetime import timezone

        with self.assertRaises(analysis.AnalysisInputError):
            analysis.ClockObservation(
                poll_sequence=1,
                server_time_calculated=datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc),
                last_quote_server_time=datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc),
                gmt_time=datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc),
                local_time=datetime(2026, 11, 19, 13, 0, tzinfo=timezone.utc),
                clock_quality="calculated_only",
                run_id="synthetic-run",
            )


class TickFrequencyTests(unittest.TestCase):
    def test_rate_uses_verified_coverage_not_full_wall_clock_span(self) -> None:
        rows = [
            tick(1, 100, flags=analysis.TICK_FLAG_BID),
            tick(2, 500, flags=analysis.TICK_FLAG_LAST),
            tick(3, 900, flags=analysis.TICK_FLAG_ASK, quality="DEGRADED"),
            tick(4, 2500, flags=analysis.TICK_FLAG_BID),
            tick(5, 3200, flags=analysis.TICK_FLAG_BID),
        ]
        result = analysis.analyze_tick_frequency(
            rows,
            window=analysis.AnalysisWindow(0, 4000),
            verified_intervals=[
                verified_interval(0, 1500),
                verified_interval(3000, 4000),
            ],
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.covered_duration_ms, 2500)
        self.assertEqual(result.coverage_fraction, D("0.625"))
        self.assertEqual(result.tick_count, 3)
        self.assertEqual(result.quote_update_count, 2)
        self.assertEqual(result.metadata.excluded_count, 2)
        self.assertEqual(result.metadata.degraded_count, 1)
        self.assertEqual(result.metadata.rejected_count, 0)
        self.assertEqual(result.ticks_per_second, D("1.2"))
        self.assertEqual(result.quote_updates_per_second, D("0.8"))

    def test_overlapping_coverage_intervals_are_unioned_not_double_counted(self) -> None:
        result = analysis.analyze_tick_frequency(
            [tick(1, 100), tick(2, 1100)],
            window=analysis.AnalysisWindow(0, 2000),
            verified_intervals=[
                verified_interval(0, 1500),
                verified_interval(1000, 2000),
            ],
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.covered_duration_ms, 2000)
        self.assertEqual(result.coverage_fraction, D("1"))
        self.assertEqual(result.ticks_per_second, D("1"))


class SpreadTests(unittest.TestCase):
    def test_spread_distribution_uses_quote_updates_and_preserves_units(self) -> None:
        rows = [
            tick(1, 100, "100.00", "100.30", flags=analysis.TICK_FLAG_BID),
            tick(2, 200, "100.00", "100.50", flags=analysis.TICK_FLAG_ASK),
            tick(3, 300, "100.00", "100.70", flags=analysis.TICK_FLAG_LAST),
            tick(4, 400, "100.00", "100.40", flags=analysis.TICK_FLAG_BID, quality="DEGRADED"),
            tick(5, 500, "100.50", "100.40", flags=analysis.TICK_FLAG_ASK),
            tick(6, 600, flags=analysis.TICK_FLAG_ASK, quality="REJECTED"),
            tick(7, 1500, "101.00", "101.20", flags=analysis.TICK_FLAG_BID),
        ]
        result = analysis.analyze_spread_distribution(
            rows,
            verified_intervals=[verified_interval(0, 1000)],
            tick_size=D("0.01"),
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.valid_quote_count, 2)
        self.assertEqual(result.non_quote_update_count, 1)
        self.assertEqual(result.invalid_quote_count, 1)
        self.assertEqual(result.outside_verified_intervals_count, 1)
        self.assertEqual(result.degraded_tick_count, 1)
        self.assertEqual(result.rejected_tick_count, 1)
        self.assertEqual(result.metadata.degraded_count, 1)
        self.assertEqual(result.metadata.rejected_count, 1)
        self.assertEqual(result.min_price_units, D("0.30"))
        self.assertEqual(result.max_price_units, D("0.50"))
        self.assertEqual(result.mean_price_units, D("0.40"))
        self.assertEqual(result.median_price_units, D("0.40"))
        self.assertEqual(result.p95_price_units, D("0.50"))
        self.assertEqual(result.median_points, D("40"))
        self.assertEqual(result.metadata.excluded_count, 5)

    def test_empty_spread_sample_returns_null_statistics(self) -> None:
        result = analysis.analyze_spread_distribution(
            [tick(1, 100, flags=analysis.TICK_FLAG_LAST)],
            verified_intervals=[verified_interval(0, 1000)],
            tick_size=D("0.01"),
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.valid_quote_count, 0)
        self.assertIsNone(result.median_price_units)
        self.assertIsNone(result.p95_points)


class QuoteGapTests(unittest.TestCase):
    def test_gaps_do_not_bridge_unverified_intervals(self) -> None:
        rows = [
            tick(1, 100),
            tick(2, 900, flags=analysis.TICK_FLAG_ASK),
            tick(3, 1500),
            tick(4, 2500),
            tick(5, 3000),
        ]
        result = analysis.analyze_quote_gaps(
            rows,
            verified_intervals=[
                verified_interval(0, 1000),
                verified_interval(2000, 4000),
                verified_interval(5000, 6000),
            ],
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.covered_interval_count, 3)
        self.assertEqual(result.intervals_without_quote_updates, 1)
        self.assertEqual(result.gap_count, 2)
        self.assertEqual(result.min_gap_ms, 500)
        self.assertEqual(result.median_gap_ms, D("650"))
        self.assertEqual(result.max_gap_ms, 800)

    def test_quote_gap_does_not_treat_last_only_ticks_as_quotes(self) -> None:
        rows = [
            tick(1, 100),
            tick(2, 200, flags=analysis.TICK_FLAG_LAST),
            tick(3, 300),
            tick(4, 400, "100", "99", flags=analysis.TICK_FLAG_BID),
            tick(5, 500, flags=analysis.TICK_FLAG_ASK, quality="DEGRADED"),
            tick(6, 600, flags=analysis.TICK_FLAG_BID, quality="REJECTED"),
            tick(7, 1500, flags=analysis.TICK_FLAG_BID),
        ]
        result = analysis.analyze_quote_gaps(
            rows,
            verified_intervals=[verified_interval(0, 1000)],
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.gap_count, 1)
        self.assertEqual(result.min_gap_ms, 200)
        self.assertEqual(result.non_quote_update_count, 1)
        self.assertEqual(result.invalid_quote_count, 1)
        self.assertEqual(result.outside_verified_intervals_count, 1)
        self.assertEqual(result.degraded_tick_count, 1)
        self.assertEqual(result.rejected_tick_count, 1)
        self.assertEqual(result.metadata.degraded_count, 1)
        self.assertEqual(result.metadata.rejected_count, 1)


class VolatilityTests(unittest.TestCase):
    def test_realized_volatility_does_not_bridge_unverified_gap(self) -> None:
        rows = [
            tick(1, 100, "100", "100", flags=analysis.TICK_FLAG_BID),
            tick(2, 200, "110", "110", flags=analysis.TICK_FLAG_ASK),
            tick(3, 1500, "500", "500", flags=analysis.TICK_FLAG_BID),
            tick(4, 2500, "120", "120", flags=analysis.TICK_FLAG_BID),
            tick(5, 3000, "100", "100", flags=analysis.TICK_FLAG_ASK),
        ]
        result = analysis.analyze_volatility(
            rows,
            verified_intervals=[
                verified_interval(0, 1000),
                verified_interval(2000, 4000),
            ],
            source_set_fingerprint=SOURCE_HASH,
            price_basis="mid",
        )
        expected_returns = [
            (D("110") / D("100")).ln(),
            (D("100") / D("120")).ln(),
        ]
        expected = sum(value * value for value in expected_returns).sqrt()
        self.assertEqual(result.price_sample_count, 4)
        self.assertEqual(result.metadata.degraded_count, 0)
        self.assertEqual(result.metadata.rejected_count, 0)
        self.assertEqual(result.return_count, 2)
        self.assertAlmostEqual(float(result.realized_log_volatility), float(expected), places=12)
        expected_absolute = sum((abs(value) for value in expected_returns), D("0")) / D(2)
        self.assertAlmostEqual(float(result.mean_absolute_log_return), float(expected_absolute), places=12)
        self.assertEqual(result.max_absolute_log_return, max(abs(value) for value in expected_returns))

    def test_crossed_quotes_are_excluded_from_bid_ask_volatility(self) -> None:
        rows = [
            tick(1, 100, "100", "99", flags=analysis.TICK_FLAG_BID),
            tick(2, 200, "101", "100", flags=analysis.TICK_FLAG_ASK),
        ]
        result = analysis.analyze_volatility(
            rows,
            verified_intervals=[verified_interval(0, 1000)],
            source_set_fingerprint=SOURCE_HASH,
            price_basis="bid",
        )
        self.assertEqual(result.price_sample_count, 0)
        self.assertEqual(result.invalid_price_count, 2)
        self.assertEqual(result.return_count, 0)
        self.assertIsNone(result.realized_log_volatility)

    def test_last_price_requires_last_update_flag_and_nonzero_price(self) -> None:
        rows = [
            tick(1, 100, last="0", flags=analysis.TICK_FLAG_LAST),
            tick(2, 200, last="101", flags=analysis.TICK_FLAG_LAST),
            tick(3, 300, last="102", flags=analysis.TICK_FLAG_BID),
        ]
        result = analysis.analyze_volatility(
            rows,
            verified_intervals=[verified_interval(0, 1000)],
            source_set_fingerprint=SOURCE_HASH,
            price_basis="last",
        )
        self.assertEqual(result.price_sample_count, 1)
        self.assertEqual(result.invalid_price_count, 1)
        self.assertEqual(result.return_count, 0)
        self.assertIsNone(result.realized_log_volatility)


class SessionTests(unittest.TestCase):
    def test_session_summary_uses_only_supplied_windows_and_verified_coverage(self) -> None:
        rows = [
            tick(1, 100, "100", "100.20"),
            tick(2, 500, "100", "100.40", flags=analysis.TICK_FLAG_ASK),
            tick(3, 1500),
            tick(4, 2200, "101", "101.30"),
            tick(5, 2500, "101", "101.50"),
        ]
        result = analysis.analyze_sessions(
            rows,
            sessions=[
                analysis.SessionWindow("session-a", 0, 1000, run_id="synthetic-run"),
                analysis.SessionWindow("session-b", 2000, 3000, run_id="synthetic-run"),
            ],
            verified_intervals=[verified_interval(0, 3000)],
            tick_size=D("0.01"),
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(len(result.sessions), 2)
        self.assertEqual(result.sessions[0].tick_count, 2)
        self.assertEqual(result.sessions[0].ticks_per_second, D("2"))
        self.assertEqual(result.sessions[0].median_spread_price_units, D("0.30"))
        self.assertEqual(result.sessions[0].median_spread_points, D("30"))
        self.assertEqual(result.sessions[0].p95_spread_points, D("40"))
        self.assertEqual(result.sessions[1].tick_count, 2)
        self.assertEqual(result.sessions[1].ticks_per_second, D("2"))
        self.assertEqual(result.metadata.eligible_count, 4)

    def test_overlapping_session_windows_are_rejected(self) -> None:
        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_sessions(
                [],
                sessions=[
                    analysis.SessionWindow("a", 0, 1000, run_id="synthetic-run"),
                    analysis.SessionWindow("b", 900, 2000, run_id="synthetic-run"),
                ],
                verified_intervals=[verified_interval(0, 2000)],
                tick_size=D("0.01"),
                source_set_fingerprint=SOURCE_HASH,
            )


class BarIntegrityTests(unittest.TestCase):
    def test_missing_duplicate_conflict_invalid_and_forming_bars_are_separate(self) -> None:
        rows = [
            bar("M1", 1000, occurrence="one"),
            bar("M1", 1000, occurrence="duplicate"),
            bar("M1", 2000, close="105", occurrence="conflict-a"),
            bar("M1", 2000, close="106", high="111", occurrence="conflict-b"),
            bar("M1", 3000, high="101", close="109", occurrence="invalid"),
            bar("M1", 4000, completed=False, occurrence="forming"),
            bar("M1", 5000, quality="DEGRADED", occurrence="degraded"),
        ]
        result = analysis.analyze_bar_integrity(
            rows,
            expected_slots=[
                analysis.ExpectedBarSlot("M1", 1000, run_id="synthetic-run"),
                analysis.ExpectedBarSlot("M1", 2000, run_id="synthetic-run"),
                analysis.ExpectedBarSlot("M1", 3000, run_id="synthetic-run"),
                analysis.ExpectedBarSlot("M1", 3500, run_id="synthetic-run"),
            ],
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.completed_observation_count, 4)
        self.assertEqual(result.forming_observation_count, 1)
        self.assertEqual(result.degraded_observation_count, 1)
        self.assertEqual(result.invalid_ohlc_count, 1)
        self.assertEqual(result.out_of_order_count, 0)
        self.assertEqual(result.metadata.degraded_count, 1)
        self.assertEqual(result.metadata.rejected_count, 0)
        self.assertEqual(result.duplicate_sightings, 2)
        self.assertEqual(result.conflicting_key_count, 1)
        self.assertEqual(result.conflicting_sightings, 1)
        self.assertEqual(
            [(slot.timeframe, slot.open_time_msc) for slot in result.missing_expected_slots],
            [("M1", 3500)],
        )
        self.assertEqual(
            [(slot.timeframe, slot.open_time_msc) for slot in result.unusable_expected_slots],
            [("M1", 3000)],
        )

    def test_bar_source_order_defects_are_reported(self) -> None:
        result = analysis.analyze_bar_integrity(
            [
                bar("M1", 2000, occurrence="later"),
                bar("M1", 1000, occurrence="earlier-but-late"),
            ],
            expected_slots=[],
            source_set_fingerprint=SOURCE_HASH,
        )
        self.assertEqual(result.out_of_order_count, 1)
        self.assertEqual(result.out_of_order_occurrences, ("earlier-but-late",))

    def test_bars_and_expected_slots_must_belong_to_same_run(self) -> None:
        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_bar_integrity(
                [bar("M1", 1000, run_id="capture-a")],
                expected_slots=[
                    analysis.ExpectedBarSlot("M1", 1000, run_id="capture-b")
                ],
                source_set_fingerprint=SOURCE_HASH,
            )

    def test_expected_slots_must_be_unique(self) -> None:
        with self.assertRaises(analysis.AnalysisInputError):
            analysis.analyze_bar_integrity(
                [],
                expected_slots=[
                    analysis.ExpectedBarSlot("M1", 1000, run_id="synthetic-run"),
                    analysis.ExpectedBarSlot("M1", 1000, run_id="synthetic-run"),
                ],
                source_set_fingerprint=SOURCE_HASH,
            )


    def test_conflict_summary_counts_all_valid_sightings_and_keeps_unusable_distinct(self) -> None:
        rows = [
            bar("M1", 1000, occurrence="first"),
            bar("M1", 1000, occurrence="identical-duplicate"),
            bar("M1", 1000, close="106", occurrence="first-conflict"),
            bar("M1", 1000, close="107", occurrence="later-conflict"),
            bar("M1", 2000, quality="DEGRADED", occurrence="degraded-a"),
            bar("M1", 2000, quality="DEGRADED", occurrence="degraded-b"),
            bar("M1", 3000, high="100", occurrence="invalid-a"),
            bar("M1", 3000, high="100", occurrence="invalid-b"),
        ]
        result = analysis.analyze_bar_integrity(
            rows,
            expected_slots=[
                analysis.ExpectedBarSlot("M1", 1000, run_id="synthetic-run"),
                analysis.ExpectedBarSlot("M1", 2000, run_id="synthetic-run"),
                analysis.ExpectedBarSlot("M1", 3000, run_id="synthetic-run"),
                analysis.ExpectedBarSlot("M1", 4000, run_id="synthetic-run"),
            ],
            source_set_fingerprint=SOURCE_HASH,
        )

        self.assertEqual(result.completed_observation_count, 4)
        self.assertEqual(result.degraded_observation_count, 2)
        self.assertEqual(result.invalid_ohlc_count, 2)
        self.assertEqual(result.duplicate_sightings, 3)
        self.assertEqual(result.conflicting_key_count, 1)
        self.assertEqual(result.conflicting_sightings, 3)
        self.assertEqual(
            [(slot.timeframe, slot.open_time_msc) for slot in result.unusable_expected_slots],
            [("M1", 2000), ("M1", 3000)],
        )
        self.assertEqual(
            [(slot.timeframe, slot.open_time_msc) for slot in result.missing_expected_slots],
            [("M1", 4000)],
        )


class ClockTests(unittest.TestCase):
    def test_clock_offsets_quote_lag_and_drift_remain_explicit_estimates(self) -> None:
        rows = [
            analysis.ClockObservation(
                poll_sequence=1,
                server_time_calculated=datetime(2026, 11, 19, 12, 0, 5),
                last_quote_server_time=datetime(2026, 11, 19, 12, 0, 0),
                gmt_time=datetime(2026, 11, 19, 10, 0, 5),
                local_time=datetime(2026, 11, 19, 13, 0, 5),
                clock_quality="fresh_quote_crosscheck",
                run_id="synthetic-run",
            ),
            analysis.ClockObservation(
                poll_sequence=2,
                server_time_calculated=datetime(2026, 11, 19, 12, 1, 5),
                last_quote_server_time=datetime(2026, 11, 19, 12, 1, 4),
                gmt_time=datetime(2026, 11, 19, 10, 1, 5),
                local_time=datetime(2026, 11, 19, 13, 1, 5),
                clock_quality="fresh_quote_crosscheck",
                run_id="synthetic-run",
            ),
            analysis.ClockObservation(
                poll_sequence=3,
                server_time_calculated=datetime(2026, 11, 19, 12, 2, 6),
                last_quote_server_time=datetime(2026, 11, 19, 12, 2, 5),
                gmt_time=datetime(2026, 11, 19, 10, 2, 5),
                local_time=datetime(2026, 11, 19, 13, 2, 5),
                clock_quality="calculated_only",
                run_id="synthetic-run",
            ),
        ]
        result = analysis.analyze_clocks(
            rows,
            source_set_fingerprint=SOURCE_HASH,
            offset_change_threshold_ms=999,
        )
        self.assertEqual(result.server_minus_gmt_min_ms, 7_200_000)
        self.assertEqual(result.server_minus_gmt_max_ms, 7_201_000)
        self.assertEqual(result.server_minus_gmt_median_ms, D("7200000"))
        self.assertEqual(result.local_minus_gmt_median_ms, D("10800000"))
        self.assertEqual(result.quote_lag_median_ms, D("1000"))
        self.assertEqual(result.offset_change_count, 1)
        self.assertEqual(result.estimated_offset_drift_ms_per_hour, D("30000"))
        self.assertEqual(result.fresh_quote_crosscheck_count, 2)
        self.assertEqual(result.calculated_only_count, 1)
        self.assertIn("not independent UTC proof", result.interpretation)

    def test_degraded_clock_rows_are_counted_as_excluded(self) -> None:
        rows = [
            analysis.ClockObservation(
                poll_sequence=1,
                server_time_calculated=datetime(2026, 11, 19, 12, 0, 0),
                last_quote_server_time=datetime(2026, 11, 19, 12, 0, 0),
                gmt_time=datetime(2026, 11, 19, 10, 0, 0),
                local_time=datetime(2026, 11, 19, 13, 0, 0),
                clock_quality="calculated_only",
                run_id="synthetic-run",
                quality_status="DEGRADED",
            )
        ]
        result = analysis.analyze_clocks(rows, source_set_fingerprint=SOURCE_HASH)
        self.assertEqual(result.metadata.eligible_count, 0)
        self.assertEqual(result.metadata.excluded_count, 1)
        self.assertEqual(result.metadata.degraded_count, 1)
        self.assertEqual(result.metadata.rejected_count, 0)
        self.assertIsNone(result.server_minus_gmt_median_ms)


if __name__ == "__main__":
    unittest.main()
