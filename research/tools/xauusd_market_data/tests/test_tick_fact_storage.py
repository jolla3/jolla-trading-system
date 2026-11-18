from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import tick_fact_storage as storage  # noqa: E402
from source_admission import initialize_state  # noqa: E402


EXPECTED_RUN_ID = "fixture-run"


def valid_row() -> dict[str, str]:
    return {
        "symbol": "XAUUSD",
        "run_id": EXPECTED_RUN_ID,
        "batch_sequence": "4",
        "tick_sequence": "10",
        "tick_time_server": "2026.11.18 10:00:00",
        "tick_time_msc_server": "1794996000000",
        "receive_server_time_calculated": "2026.11.18 10:00:01",
        "last_quote_server_time": "2026.11.18 10:00:00",
        "receive_gmt_time": "2026.11.18 08:00:01",
        "receive_local_time": "2026.11.18 11:00:01",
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


class TickHeaderAndConversionTests(unittest.TestCase):
    def test_exact_ordered_v1_header_is_required(self) -> None:
        storage.validate_tick_v1_header(storage.TICK_V1_HEADERS)
        altered = list(storage.TICK_V1_HEADERS)
        altered[0], altered[1] = altered[1], altered[0]
        with self.assertRaises(storage.TickRowStructuralError):
            storage.validate_tick_v1_header(altered)
        with self.assertRaises(storage.TickRowStructuralError):
            storage.validate_tick_v1_header(storage.TICK_V1_HEADERS[:-1])

    def test_header_fingerprint_matches_archive_catalogue_algorithm(self) -> None:
        import hashlib

        expected = hashlib.sha256(
            "|".join(storage.TICK_V1_HEADERS).encode("utf-8")
        ).hexdigest()
        self.assertEqual(storage.tick_header_fingerprint(storage.TICK_V1_HEADERS), expected)

    def test_valid_row_preserves_exact_decimal_and_zero_values(self) -> None:
        converted = storage.convert_tick_row(
            valid_row(), data_record_ordinal=1, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "ACCEPTED")
        self.assertEqual(converted.occurrence.issue_codes, ())
        self.assertIsNotNone(converted.fact_values)

        mapped = dict(zip(storage.FACT_VALUE_COLUMNS, converted.fact_values))
        self.assertEqual(mapped["bid"], Decimal("3855.30"))
        self.assertEqual(mapped["ask"], Decimal("3855.66"))
        self.assertEqual(mapped["last"], Decimal("0.00"))
        self.assertEqual(mapped["volume"], 0)
        self.assertEqual(mapped["volume_real"], Decimal("0.00000000"))
        self.assertEqual(mapped["batch_capped"], False)
        self.assertIsInstance(mapped["bid"], Decimal)
        self.assertIsInstance(mapped["volume_real"], Decimal)
        self.assertEqual(mapped["tick_time_server"], "2026.11.18 10:00:00")

    def test_degraded_boundary_copy_error_cap_and_unknown_clock_are_visible(self) -> None:
        row = valid_row()
        row["boundary_status"] = "INITIAL_WINDOW"
        row["copy_error"] = "4401"
        row["batch_capped"] = "true"
        row["clock_quality"] = "future_clock_label"
        converted = storage.convert_tick_row(
            row, data_record_ordinal=7, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "DEGRADED")
        self.assertEqual(
            converted.occurrence.issue_codes,
            (
                "BATCH_CAPPED",
                "BOUNDARY_INITIAL_WINDOW",
                "COPY_TICKS_ERROR",
                "UNKNOWN_CLOCK_QUALITY",
            ),
        )
        self.assertEqual(
            converted.occurrence.issue_codes_json,
            '["BATCH_CAPPED","BOUNDARY_INITIAL_WINDOW","COPY_TICKS_ERROR","UNKNOWN_CLOCK_QUALITY"]',
        )
        self.assertIsNotNone(converted.fact_values)

    def test_unknown_boundary_is_retained_as_degraded_not_silently_accepted(self) -> None:
        row = valid_row()
        row["boundary_status"] = "NEW_COLLECTOR_STATE"
        converted = storage.convert_tick_row(
            row, data_record_ordinal=1, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "DEGRADED")
        self.assertEqual(converted.occurrence.issue_codes, ("UNKNOWN_BOUNDARY_STATUS",))

    def test_excess_decimal_scale_is_rejected_without_rounding(self) -> None:
        row = valid_row()
        row["bid"] = "3855.12345678901"
        converted = storage.convert_tick_row(
            row, data_record_ordinal=2, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "REJECTED")
        self.assertEqual(converted.occurrence.issue_codes, ("DECIMAL_SCALE_EXCEEDED:bid",))
        self.assertIsNone(converted.fact_values)

    def test_decimal_integer_width_is_rejected_without_clipping(self) -> None:
        row = valid_row()
        row["ask"] = "100000000.00"
        converted = storage.convert_tick_row(
            row, data_record_ordinal=3, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "REJECTED")
        self.assertEqual(
            converted.occurrence.issue_codes,
            ("DECIMAL_INTEGER_WIDTH_EXCEEDED:ask",),
        )
        self.assertIsNone(converted.fact_values)

    def test_volume_real_scale_is_limited_to_collector_eight_places(self) -> None:
        row = valid_row()
        row["volume_real"] = "0.000000001"
        converted = storage.convert_tick_row(
            row, data_record_ordinal=4, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "REJECTED")
        self.assertEqual(
            converted.occurrence.issue_codes,
            ("DECIMAL_SCALE_EXCEEDED:volume_real",),
        )

    def test_invalid_quote_and_negative_volume_are_rejected(self) -> None:
        row = valid_row()
        row["ask"] = "3855.29"
        row["volume"] = "-1"
        converted = storage.convert_tick_row(
            row, data_record_ordinal=5, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "REJECTED")
        self.assertEqual(
            converted.occurrence.issue_codes,
            ("CROSSED_BID_ASK", "NEGATIVE_VOLUME"),
        )
        self.assertIsNone(converted.fact_values)

    def test_invalid_integer_boolean_and_timestamp_are_rejected(self) -> None:
        row = valid_row()
        row["tick_sequence"] = "1_000"
        row["batch_capped"] = "TRUE"
        row["tick_time_server"] = "2026-11-18 10:00:00"
        converted = storage.convert_tick_row(
            row, data_record_ordinal=6, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "REJECTED")
        self.assertEqual(
            converted.occurrence.issue_codes,
            (
                "INVALID_BOOLEAN:batch_capped",
                "INVALID_INTEGER:tick_sequence",
                "INVALID_TIMESTAMP:tick_time_server",
            ),
        )

    def test_signed_int64_overflow_is_rejected(self) -> None:
        row = valid_row()
        row["tick_time_msc_server"] = str(2**63)
        converted = storage.convert_tick_row(
            row, data_record_ordinal=8, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "REJECTED")
        self.assertEqual(
            converted.occurrence.issue_codes,
            ("INTEGER_OUT_OF_INT64_RANGE:tick_time_msc_server",),
        )

    def test_empty_fields_are_not_coerced_to_zero(self) -> None:
        row = valid_row()
        row["last"] = ""
        converted = storage.convert_tick_row(
            row, data_record_ordinal=9, expected_run_id=EXPECTED_RUN_ID
        )
        self.assertEqual(converted.occurrence.quality_status, "REJECTED")
        self.assertEqual(converted.occurrence.issue_codes, ("EMPTY_FIELD:last",))
        self.assertIsNone(converted.fact_values)

    def test_row_identity_mismatch_blocks_source_path(self) -> None:
        row = valid_row()
        row["symbol"] = "XAUUSD247"
        with self.assertRaises(storage.TickRowStructuralError):
            storage.convert_tick_row(
                row, data_record_ordinal=10, expected_run_id=EXPECTED_RUN_ID
            )

        row = valid_row()
        row["run_id"] = "another-run"
        with self.assertRaises(storage.TickRowStructuralError):
            storage.convert_tick_row(
                row, data_record_ordinal=10, expected_run_id=EXPECTED_RUN_ID
            )

    def test_short_or_overwide_csv_rows_are_structural_failures(self) -> None:
        row = valid_row()
        del row["ask"]
        with self.assertRaises(storage.TickRowStructuralError):
            storage.convert_tick_row(
                row, data_record_ordinal=11, expected_run_id=EXPECTED_RUN_ID
            )

        row = valid_row()
        row[None] = ["extra"]
        with self.assertRaises(storage.TickRowStructuralError):
            storage.convert_tick_row(
                row, data_record_ordinal=11, expected_run_id=EXPECTED_RUN_ID
            )


class TickFactSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = duckdb.connect(":memory:")
        initialize_state(self.db)
        storage.initialize_tick_fact_schema(self.db)

    def tearDown(self) -> None:
        self.db.close()

    def test_schema_declares_exact_decimal_types_and_source_fields(self) -> None:
        described = {
            row[0]: row[1]
            for row in self.db.execute("DESCRIBE tick_facts").fetchall()
        }
        self.assertEqual(described["bid"], "DECIMAL(18,10)")
        self.assertEqual(described["ask"], "DECIMAL(18,10)")
        self.assertEqual(described["last"], "DECIMAL(18,10)")
        self.assertEqual(described["volume_real"], "DECIMAL(18,8)")
        self.assertEqual(described["tick_time_msc_server"], "BIGINT")
        self.assertEqual(described["batch_capped"], "BOOLEAN")
        self.assertEqual(
            set(described) - {"source_epoch_id", "data_record_ordinal"},
            set(storage.TICK_V1_HEADERS),
        )

    def test_quality_and_fact_rows_share_composite_occurrence_identity(self) -> None:
        self.db.execute(
            """
            INSERT INTO source_path_epochs
            (source_epoch_id, source_namespace, run_id, source_relative_path,
             state, opening_decision_id, opened_at)
            VALUES ('epoch-1', 'hfm-mt5-ticks-v1',
                    'LIVE|HFMarketsKE-Live2|fixture-run',
                    'ticks_XAUUSD_20261118_10.csv',
                    'ACTIVE', 'decision-1', CURRENT_TIMESTAMP)
            """
        )
        converted = storage.convert_tick_row(
            valid_row(), data_record_ordinal=1, expected_run_id=EXPECTED_RUN_ID
        )
        self.db.execute(
            """
            INSERT INTO tick_occurrence_quality
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                "epoch-1",
                converted.occurrence.data_record_ordinal,
                "object-1",
                "a" * 64,
                converted.occurrence.quality_status,
                converted.occurrence.issue_codes_json,
            ),
        )
        self.db.execute(
            """
            INSERT INTO tick_facts VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            ("epoch-1", 1, *converted.fact_values),
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM tick_occurrence_quality").fetchone()[0],
            1,
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM tick_facts").fetchone()[0],
            1,
        )

    def test_fact_cannot_exist_without_occurrence_quality_parent(self) -> None:
        converted = storage.convert_tick_row(
            valid_row(), data_record_ordinal=1, expected_run_id=EXPECTED_RUN_ID
        )
        with self.assertRaises(duckdb.ConstraintException):
            self.db.execute(
                """
                INSERT INTO tick_facts VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                ("missing-epoch", 1, *converted.fact_values),
            )


if __name__ == "__main__":
    unittest.main()
