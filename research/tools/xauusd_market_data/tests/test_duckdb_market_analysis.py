from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import duckdb_market_analysis as adapter  # noqa: E402


RUN_ID = "LIVE|HFMarketsKE-Live2|synthetic-adapter-test"
TICK_SHA = hashlib.sha256(b"tick-source").hexdigest()
POLL_SHA = hashlib.sha256(b"poll-source").hexdigest()
SPEC_SHA = hashlib.sha256(b"spec-source").hexdigest()


def poll(
    sequence: int,
    batch: int,
    *,
    boundary: str = "VERIFIED",
    before: tuple[int, int] | None = (1_000, 1),
    after: tuple[int, int] | None = (1_100, 1),
    returned: int = 2,
    persisted: int = 1,
    quality: str = "ACCEPTED",
    outcome: str = "OK",
    api_status: str = "OK",
    copy_error: int = 0,
    capped: bool = False,
    initialized: bool = True,
) -> dict[str, object]:
    return {
        "poll_sequence": sequence,
        "batch_sequence": batch,
        "symbol": "XAUUSD",
        "boundary_status": boundary,
        "cursor_initialized_before": initialized,
        "cursor_msc_before": before[0] if before else None,
        "cursor_occurrences_before": before[1] if before else None,
        "cursor_msc_after": after[0] if after else None,
        "cursor_occurrences_after": after[1] if after else None,
        "returned_count": returned,
        "rows_persisted": persisted,
        "quality_status": quality,
        "outcome": outcome,
        "api_status": api_status,
        "copy_error": copy_error,
        "batch_capped": capped,
    }


def fact(
    sequence: int,
    batch: int,
    time_msc: int,
    *,
    boundary: str,
    returned: int,
    fresh: int,
    quality: str = "ACCEPTED",
    copy_error: int = 0,
    capped: bool = False,
) -> dict[str, object]:
    return {
        "tick_sequence": sequence,
        "tick_time_msc_server": time_msc,
        "batch_sequence": batch,
        "symbol": "XAUUSD",
        "boundary_status": boundary,
        "copy_error": copy_error,
        "batch_returned_count": returned,
        "batch_fresh_count": fresh,
        "batch_capped": capped,
        "quality_status": quality,
    }


def seeded_batches() -> dict[int, list[dict[str, object]]]:
    return {
        1: [
            fact(1, 1, 1_000, boundary="INITIAL_WINDOW", returned=2, fresh=2, quality="DEGRADED"),
            fact(2, 1, 1_000, boundary="INITIAL_WINDOW", returned=2, fresh=2, quality="DEGRADED"),
        ],
        2: [
            fact(3, 2, 1_100, boundary="VERIFIED", returned=3, fresh=1),
        ],
    }


def seeded_polls() -> list[dict[str, object]]:
    return [
        poll(
            1,
            1,
            boundary="INITIAL_WINDOW",
            before=None,
            after=(1_000, 2),
            returned=2,
            persisted=2,
            initialized=False,
        ),
        poll(
            2,
            2,
            boundary="VERIFIED",
            before=(1_000, 2),
            after=(1_100, 1),
            returned=3,
            persisted=1,
        ),
    ]


class CursorIntervalTests(unittest.TestCase):
    def test_initial_window_seeds_but_does_not_itself_create_coverage(self) -> None:
        intervals, summary = adapter._build_verified_intervals(
            seeded_polls()[:1], {1: seeded_batches()[1]}, run_id=RUN_ID
        )
        self.assertEqual(intervals, ())
        self.assertEqual(summary["valid_initial_seeds"], 1)

    def test_verified_transition_creates_half_open_interval(self) -> None:
        intervals, summary = adapter._build_verified_intervals(
            seeded_polls(), seeded_batches(), run_id=RUN_ID
        )
        self.assertEqual(
            [(item.start_msc, item.end_msc) for item in intervals],
            [(1_000, 1_101)],
        )
        self.assertEqual(summary["verified_advancing_polls"], 1)

    def test_successful_zero_persisted_unchanged_cursor_is_a_noop(self) -> None:
        polls = seeded_polls() + [
            poll(
                3,
                3,
                before=(1_100, 1),
                after=(1_100, 1),
                returned=1,
                persisted=0,
            )
        ]
        intervals, summary = adapter._build_verified_intervals(
            polls, seeded_batches(), run_id=RUN_ID
        )
        self.assertEqual(len(intervals), 1)
        self.assertEqual(summary["verified_noop_polls"], 1)

    def test_api_error_with_unchanged_cursor_does_not_extend_or_break_retry_anchor(self) -> None:
        polls = seeded_polls()[:1] + [
            poll(
                2,
                2,
                boundary="NOT_APPLICABLE",
                before=(1_000, 2),
                after=(1_000, 2),
                returned=-1,
                persisted=0,
                outcome="API_ERROR",
                api_status="ERROR",
                copy_error=4_022,
            ),
            poll(
                3,
                3,
                before=(1_000, 2),
                after=(1_100, 1),
                returned=3,
                persisted=1,
            ),
        ]
        batches = {
            1: seeded_batches()[1],
            3: [fact(3, 3, 1_100, boundary="VERIFIED", returned=3, fresh=1)],
        }
        intervals, summary = adapter._build_verified_intervals(
            polls, batches, run_id=RUN_ID
        )
        self.assertEqual([(x.start_msc, x.end_msc) for x in intervals], [(1_000, 1_101)])
        self.assertEqual(summary["unchanged_unqualified_polls"], 1)

    def test_broken_before_cursor_stops_later_coverage(self) -> None:
        polls = seeded_polls() + [
            poll(3, 3, before=(1_050, 1), after=(1_200, 1), returned=2, persisted=1),
            poll(4, 4, before=(1_200, 1), after=(1_300, 1), returned=2, persisted=1),
        ]
        batches = seeded_batches()
        batches[3] = [fact(4, 3, 1_200, boundary="VERIFIED", returned=2, fresh=1)]
        batches[4] = [fact(5, 4, 1_300, boundary="VERIFIED", returned=2, fresh=1)]
        intervals, summary = adapter._build_verified_intervals(
            polls, batches, run_id=RUN_ID
        )
        self.assertEqual([(x.start_msc, x.end_msc) for x in intervals], [(1_000, 1_101)])
        self.assertEqual(summary["cursor_chain_breaks"], 1)

    def test_cursor_regression_does_not_create_an_interval(self) -> None:
        polls = seeded_polls()[:1] + [
            poll(2, 2, before=(1_000, 2), after=(900, 1), returned=3, persisted=1)
        ]
        batches = {
            1: seeded_batches()[1],
            2: [fact(3, 2, 900, boundary="VERIFIED", returned=3, fresh=1)],
        }
        intervals, summary = adapter._build_verified_intervals(
            polls, batches, run_id=RUN_ID
        )
        self.assertEqual(intervals, ())
        self.assertEqual(summary["cursor_regressions"], 1)

    def test_same_millisecond_occurrence_advance_fails_closed(self) -> None:
        polls = seeded_polls()[:1] + [
            poll(2, 2, before=(1_000, 2), after=(1_000, 3), returned=3, persisted=1)
        ]
        batches = {
            1: seeded_batches()[1],
            2: [fact(3, 2, 1_000, boundary="VERIFIED", returned=3, fresh=1)],
        }
        with self.assertRaises(adapter.UnsupportedCursorAdvanceError):
            adapter._build_verified_intervals(polls, batches, run_id=RUN_ID)

    def test_capped_batch_cannot_create_or_reseed_coverage(self) -> None:
        polls = seeded_polls()[:1] + [
            poll(
                2, 2, before=(1_000, 2), after=(1_200, 1), returned=3,
                persisted=1, capped=True, outcome="CAP_CONTINUE",
            ),
            poll(3, 3, before=(1_200, 1), after=(1_300, 1), returned=2, persisted=1),
        ]
        batches = {
            1: seeded_batches()[1],
            2: [fact(3, 2, 1_200, boundary="VERIFIED", returned=3, fresh=1, capped=True)],
            3: [fact(4, 3, 1_300, boundary="VERIFIED", returned=2, fresh=1)],
        }
        intervals, summary = adapter._build_verified_intervals(
            polls, batches, run_id=RUN_ID
        )
        self.assertEqual(intervals, ())
        self.assertGreaterEqual(summary["cursor_chain_breaks"], 1)

    def test_missing_cursor_pair_stops_coverage(self) -> None:
        polls = seeded_polls()[:1] + [
            poll(2, 2, before=None, after=(1_100, 1), returned=2, persisted=1)
        ]
        batches = {
            1: seeded_batches()[1],
            2: [fact(3, 2, 1_100, boundary="VERIFIED", returned=2, fresh=1)],
        }
        intervals, _ = adapter._build_verified_intervals(polls, batches, run_id=RUN_ID)
        self.assertEqual(intervals, ())

    def test_poll_sequence_must_be_contiguous(self) -> None:
        polls = seeded_polls()
        polls[1] = {**polls[1], "poll_sequence": 3}
        with self.assertRaises(adapter.DuckDBAnalysisError):
            adapter._build_verified_intervals(polls, seeded_batches(), run_id=RUN_ID)

    def test_poll_persisted_count_must_match_tick_facts(self) -> None:
        with self.assertRaises(adapter.DuckDBAnalysisError):
            adapter._build_verified_intervals(
                seeded_polls(),
                {1: seeded_batches()[1], 2: []},
                run_id=RUN_ID,
            )

    def test_tick_batch_metadata_must_match_poll(self) -> None:
        batches = seeded_batches()
        batches[2][0] = {**batches[2][0], "batch_returned_count": 99}
        with self.assertRaises(adapter.DuckDBAnalysisError):
            adapter._build_verified_intervals(seeded_polls(), batches, run_id=RUN_ID)


def create_fixture_database(path: Path) -> None:
    connection = duckdb.connect(str(path))
    connection.execute("""
        CREATE TABLE source_path_epochs (
            source_epoch_id VARCHAR, run_id VARCHAR, source_relative_path VARCHAR
        );
        CREATE TABLE tick_facts (
            source_epoch_id VARCHAR, data_record_ordinal BIGINT, symbol VARCHAR,
            run_id VARCHAR, batch_sequence BIGINT, tick_sequence BIGINT,
            tick_time_msc_server BIGINT, flags BIGINT, bid DECIMAL(18,10),
            ask DECIMAL(18,10), last DECIMAL(18,10), boundary_status VARCHAR,
            copy_error BIGINT, batch_returned_count BIGINT,
            batch_fresh_count BIGINT, batch_capped BOOLEAN
        );
        CREATE TABLE tick_occurrence_quality (
            source_epoch_id VARCHAR, data_record_ordinal BIGINT,
            source_object_id VARCHAR, source_sha256 VARCHAR,
            quality_status VARCHAR, issue_codes_json VARCHAR
        );
        CREATE TABLE tick_poll_metrics (
            source_epoch_id VARCHAR, data_record_ordinal BIGINT, run_id VARCHAR,
            poll_sequence BIGINT, symbol VARCHAR, batch_sequence BIGINT,
            cursor_initialized_before BOOLEAN, cursor_msc_before BIGINT,
            cursor_occurrences_before BIGINT, returned_count BIGINT,
            copy_error BIGINT, api_status VARCHAR, boundary_status VARCHAR,
            batch_capped BOOLEAN, cursor_msc_after BIGINT,
            cursor_occurrences_after BIGINT, rows_persisted BIGINT, outcome VARCHAR
        );
        CREATE TABLE tick_poll_metric_occurrence_quality (
            source_epoch_id VARCHAR, data_record_ordinal BIGINT,
            source_object_id VARCHAR, source_sha256 VARCHAR,
            quality_status VARCHAR, issue_codes_json VARCHAR
        );
        CREATE TABLE symbol_specifications (
            source_epoch_id VARCHAR, data_record_ordinal BIGINT,
            observed_server_time_calculated VARCHAR, symbol VARCHAR,
            tick_size DECIMAL(28,10), point DECIMAL(28,10)
        );
        CREATE TABLE symbol_specification_occurrence_quality (
            source_epoch_id VARCHAR, data_record_ordinal BIGINT,
            source_object_id VARCHAR, source_sha256 VARCHAR,
            quality_status VARCHAR, issue_codes_json VARCHAR
        );
    """)
    connection.executemany(
        "INSERT INTO source_path_epochs VALUES (?, ?, ?)",
        [
            ("tick-epoch", RUN_ID, "ticks/2026-11-01/ticks.csv"),
            ("poll-epoch", RUN_ID, "ticks/tick_poll_metrics.csv"),
            ("spec-epoch", RUN_ID, "ticks/symbol_specifications.csv"),
        ],
    )
    tick_rows = [
        ("tick-epoch", 1, "XAUUSD", RUN_ID, 1, 1, 1_000, 2, "2500.00", "2500.10", "0", "INITIAL_WINDOW", 0, 2, 2, False),
        ("tick-epoch", 2, "XAUUSD", RUN_ID, 1, 2, 1_000, 4, "2500.00", "2500.10", "0", "INITIAL_WINDOW", 0, 2, 2, False),
        ("tick-epoch", 3, "XAUUSD", RUN_ID, 2, 3, 1_100, 2, "2500.01", "2500.11", "0", "VERIFIED", 0, 3, 1, False),
    ]
    connection.executemany(
        "INSERT INTO tick_facts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        tick_rows,
    )
    connection.executemany(
        "INSERT INTO tick_occurrence_quality VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("tick-epoch", 1, "tick-object", TICK_SHA, "DEGRADED", '["BOUNDARY_INITIAL_WINDOW"]'),
            ("tick-epoch", 2, "tick-object", TICK_SHA, "DEGRADED", '["BOUNDARY_INITIAL_WINDOW"]'),
            ("tick-epoch", 3, "tick-object", TICK_SHA, "ACCEPTED", "[]"),
        ],
    )
    poll_rows = [
        ("poll-epoch", 1, RUN_ID, 1, "XAUUSD", 1, False, 0, 0, 2, 0, "OK", "INITIAL_WINDOW", False, 1_000, 2, 2, "OK"),
        ("poll-epoch", 2, RUN_ID, 2, "XAUUSD", 2, True, 1_000, 2, 3, 0, "OK", "VERIFIED", False, 1_100, 1, 1, "OK"),
    ]
    connection.executemany(
        "INSERT INTO tick_poll_metrics VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        poll_rows,
    )
    connection.executemany(
        "INSERT INTO tick_poll_metric_occurrence_quality VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("poll-epoch", 1, "poll-object", POLL_SHA, "ACCEPTED", "[]"),
            ("poll-epoch", 2, "poll-object", POLL_SHA, "ACCEPTED", "[]"),
        ],
    )
    connection.execute(
        "INSERT INTO symbol_specifications VALUES (?, ?, ?, ?, ?, ?)",
        ("spec-epoch", 1, "2026-11-01 12:00:00", "XAUUSD", "0.01", "0.01"),
    )
    connection.execute(
        "INSERT INTO symbol_specification_occurrence_quality VALUES (?, ?, ?, ?, ?, ?)",
        ("spec-epoch", 1, "spec-object", SPEC_SHA, "ACCEPTED", "[]"),
    )
    connection.close()


class DuckDBAdapterIntegrationTests(unittest.TestCase):
    def test_load_and_analyze_one_run_from_read_only_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "fixture.duckdb"
            create_fixture_database(db_path)

            loaded = adapter.load_run_analysis(db_path, RUN_ID)
            report = adapter.analyze_run(loaded)

            self.assertEqual(loaded.run_id, RUN_ID)
            self.assertEqual(loaded.symbol, "XAUUSD")
            self.assertEqual(len(loaded.ticks), 3)
            self.assertEqual(len(loaded.verified_intervals), 1)
            self.assertEqual(
                (loaded.verified_intervals[0].start_msc, loaded.verified_intervals[0].end_msc),
                (1_000, 1_101),
            )
            self.assertEqual(loaded.symbol_specification.tick_size, __import__("decimal").Decimal("0.01"))
            self.assertEqual(report.metrics["tick_frequency"].tick_count, 1)
            self.assertEqual(report.metrics["spread_distribution"].valid_quote_count, 1)
            self.assertEqual(len(loaded.source_set_fingerprint), 64)

    def test_missing_quality_occurrence_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "fixture.duckdb"
            create_fixture_database(db_path)
            connection = duckdb.connect(str(db_path))
            connection.execute(
                "DELETE FROM tick_occurrence_quality WHERE source_epoch_id='tick-epoch' AND data_record_ordinal=3"
            )
            connection.close()
            with self.assertRaises(adapter.DuckDBAnalysisError):
                adapter.load_run_analysis(db_path, RUN_ID)

    def test_rejected_quality_occurrence_without_fact_is_retained(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "fixture.duckdb"
            create_fixture_database(db_path)
            connection = duckdb.connect(str(db_path))
            connection.execute(
                """
                INSERT INTO tick_occurrence_quality VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "tick-epoch", 99, "tick-object", TICK_SHA,
                    "REJECTED", '["INVALID_TICK_ROW"]',
                ),
            )
            connection.close()
            loaded = adapter.load_run_analysis(db_path, RUN_ID)
            self.assertEqual(loaded.tick_quality["status_counts"]["REJECTED"], 1)
            self.assertEqual(loaded.tick_quality["issue_code_counts"]["INVALID_TICK_ROW"], 1)

    def test_duplicate_quality_occurrence_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "fixture.duckdb"
            create_fixture_database(db_path)
            connection = duckdb.connect(str(db_path))
            connection.execute("""
                INSERT INTO tick_occurrence_quality
                SELECT * FROM tick_occurrence_quality
                WHERE source_epoch_id='tick-epoch' AND data_record_ordinal=3
            """)
            connection.close()
            with self.assertRaises(adapter.DuckDBAnalysisError):
                adapter.load_run_analysis(db_path, RUN_ID)

    def test_deterministic_source_fingerprint(self) -> None:
        spec = adapter.SymbolSpecification(
            tick_size=__import__("decimal").Decimal("0.01"),
            point=__import__("decimal").Decimal("0.01"),
            quality_status="ACCEPTED",
            issue_codes=(),
            source=adapter.SourceIdentity("spec", "spec.csv", "object", SPEC_SHA),
        )
        sources = (
            adapter.SourceIdentity("tick", "ticks.csv", "tick-object", TICK_SHA),
            adapter.SourceIdentity("poll", "poll.csv", "poll-object", POLL_SHA),
        )
        first = adapter._fingerprint(RUN_ID, sources, spec)
        second = adapter._fingerprint(RUN_ID, tuple(reversed(sources)), spec)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)


if __name__ == "__main__":
    unittest.main()
