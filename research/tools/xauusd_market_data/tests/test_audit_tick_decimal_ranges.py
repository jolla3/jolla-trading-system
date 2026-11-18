from __future__ import annotations

import csv
import gzip
import hashlib
import io
import sqlite3
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import audit_tick_decimal_ranges as audit  # noqa: E402


class DecimalTokenTests(unittest.TestCase):
    def test_plain_decimal_preserves_source_scale_and_integer_digits(self) -> None:
        value, integer_digits, scale = audit.parse_decimal_token(
            "3855.3000", field="bid", source="fixture:1"
        )
        self.assertEqual(value, Decimal("3855.3000"))
        self.assertEqual(integer_digits, 4)
        self.assertEqual(scale, 4)

    def test_zero_volume_keeps_eight_decimal_places(self) -> None:
        value, integer_digits, scale = audit.parse_decimal_token(
            "0.00000000", field="volume_real", source="fixture:1"
        )
        self.assertEqual(value, Decimal("0.00000000"))
        self.assertEqual(integer_digits, 1)
        self.assertEqual(scale, 8)

    def test_scientific_notation_and_non_values_are_rejected(self) -> None:
        for token in ("", " ", "1e3", "NaN", "Infinity", ".5", "1.", " 1.0", "1.0 "):
            with self.subTest(token=token):
                with self.assertRaises(audit.AuditError):
                    audit.parse_decimal_token(
                        token, field="bid", source="fixture:1"
                    )

    def test_required_types_cover_widest_integer_and_scale_observed(self) -> None:
        profiles = {field: audit.DecimalProfile() for field in audit.DECIMAL_FIELDS}
        samples = {
            "bid": "3855.30",
            "ask": "3855.66",
            "last": "0.00",
            "volume_real": "0.00012345",
        }
        for field, token in samples.items():
            value, integer_digits, scale = audit.parse_decimal_token(
                token, field=field, source="fixture:1"
            )
            profiles[field].add(value, integer_digits, scale, token)

        requirements = audit.required_decimal_type(profiles)
        self.assertEqual(
            requirements["prices_bid_ask_last"]["duckdb_decimal_type"],
            "DECIMAL(6,2)",
        )
        self.assertEqual(
            requirements["volume_real"]["duckdb_decimal_type"],
            "DECIMAL(9,8)",
        )

    def test_required_type_refuses_precision_over_duckdb_limit(self) -> None:
        profiles = {field: audit.DecimalProfile() for field in audit.DECIMAL_FIELDS}
        for field in audit.DECIMAL_FIELDS:
            token = "9" * 31 + "." + "1" * 8
            value, integer_digits, scale = audit.parse_decimal_token(
                token, field=field, source="fixture:1"
            )
            profiles[field].add(value, integer_digits, scale, token)

        requirements = audit.required_decimal_type(profiles)
        self.assertIsNone(
            requirements["prices_bid_ask_last"]["duckdb_decimal_type"]
        )
        self.assertFalse(
            requirements["prices_bid_ask_last"][
                "within_duckdb_decimal_precision_limit"
            ]
        )


class ArchiveAuditTests(unittest.TestCase):
    def _fixture(self, *, incomplete_tail: bool = False) -> tuple[Path, Path, bytes]:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        archive_root = root / "archive"
        archive_root.mkdir()
        catalogue_path = archive_root / "index.sqlite3"

        header = list(audit.EXPECTED_TICK_HEADERS)
        row = [
            "XAUUSD",
            "fixture-run",
            "1",
            "1",
            "2026.11.18 10:00:00",
            "1794996000000",
            "2026.11.18 10:00:01",
            "2026.11.18 10:00:00",
            "2026.11.18 08:00:01",
            "2026.11.18 11:00:01",
            "7200",
            "1000",
            "fresh_quote_crosscheck",
            "1000",
            "1030",
            "3855.30",
            "3855.66",
            "0.00",
            "0",
            "0.00012345",
            "VERIFIED",
            "0",
            "1",
            "1",
            "false",
        ]
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\\n")
        writer.writerow(header)
        writer.writerow(row)
        if incomplete_tail:
            writer.writerow(row[:-1])
            raw_csv = output.getvalue().encode("utf-8")
            # Keep the partial final logical record unterminated.
            raw_csv = raw_csv.rstrip(b"\\n")
        else:
            raw_csv = output.getvalue().encode("utf-8")

        digest = hashlib.sha256(raw_csv).hexdigest()
        archive_relative = Path("objects") / f"{digest}.csv.gz"
        archive_path = archive_root / archive_relative
        archive_path.parent.mkdir(parents=True)
        with gzip.open(archive_path, "wb") as stream:
            stream.write(raw_csv)

        run_id = "LIVE|HFMarketsKE-Live2|fixture-run"
        db = sqlite3.connect(catalogue_path)
        try:
            db.executescript(
                """
                CREATE TABLE runs (
                    run_id TEXT PRIMARY KEY,
                    account_mode TEXT,
                    server TEXT
                );
                CREATE TABLE source_objects (
                    source_object_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    original_size INTEGER NOT NULL,
                    record_count INTEGER,
                    archive_path TEXT NOT NULL,
                    content_type TEXT NOT NULL
                );
                """
            )
            db.execute(
                "INSERT INTO runs VALUES (?, ?, ?)",
                (run_id, "LIVE", "HFMarketsKE-Live2"),
            )
            db.execute(
                """
                INSERT INTO source_objects
                (source_object_id, run_id, relative_path, sha256, original_size,
                 record_count, archive_path, content_type)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'csv')
                """,
                (
                    "fixture-object",
                    run_id,
                    "ticks_XAUUSD_20261118_10.csv",
                    digest,
                    len(raw_csv),
                    2 if incomplete_tail else 1,
                    archive_relative.as_posix(),
                ),
            )
            db.commit()
        finally:
            db.close()
        return catalogue_path, archive_root, raw_csv

    def test_scans_fixture_values_without_mutating_catalogue(self) -> None:
        catalogue, archive_root, _ = self._fixture()
        before = catalogue.read_bytes()

        summary = audit.run_audit(catalogue, archive_root)

        self.assertEqual(summary["scope"]["symbol"], "XAUUSD")
        self.assertEqual(summary["objects_scanned"], 1)
        self.assertEqual(summary["complete_data_records_scanned"], 1)
        self.assertEqual(
            summary["lossless_duckdb_type_requirements"]["prices_bid_ask_last"][
                "duckdb_decimal_type"
            ],
            "DECIMAL(6,2)",
        )
        self.assertEqual(
            summary["decimal_fields"]["last"]["minimum"],
            "0.00",
        )
        self.assertEqual(catalogue.read_bytes(), before)

    def test_final_incomplete_record_is_deferred_not_profiled(self) -> None:
        catalogue, archive_root, _ = self._fixture(incomplete_tail=True)

        summary = audit.run_audit(catalogue, archive_root)

        self.assertEqual(summary["complete_data_records_scanned"], 1)
        self.assertEqual(summary["objects_with_deferred_incomplete_tail"], 1)
        self.assertEqual(summary["decimal_fields"]["bid"]["count"], 1)

    def test_wrong_symbol_fails_closed(self) -> None:
        catalogue, archive_root, raw_csv = self._fixture()
        changed = raw_csv.replace(b"XAUUSD", b"EURUSD", 1)
        digest = hashlib.sha256(changed).hexdigest()
        archive_path = archive_root / "objects" / f"{digest}.csv.gz"
        with gzip.open(archive_path, "wb") as stream:
            stream.write(changed)

        db = sqlite3.connect(catalogue)
        try:
            db.execute(
                "UPDATE source_objects SET sha256=?, original_size=?, archive_path=?",
                (digest, len(changed), f"objects/{digest}.csv.gz"),
            )
            db.commit()
        finally:
            db.close()

        with self.assertRaisesRegex(audit.AuditError, "is not XAUUSD"):
            audit.run_audit(catalogue, archive_root)


if __name__ == "__main__":
    unittest.main()
