from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import profile_market_analysis as profiler  # noqa: E402


class ProfileWorkloadTests(unittest.TestCase):
    def test_tick_case_has_exact_count_and_explicit_synthetic_identity(self) -> None:
        case = profiler.build_profile_case("tick_frequency", 48)
        result = case.run()

        self.assertEqual(case.record_count, 48)
        self.assertEqual(case.interval_count, 4)
        self.assertEqual(result.metadata.run_id, profiler.SYNTHETIC_RUN_ID)
        self.assertEqual(result.metadata.source_set_fingerprint, profiler.SOURCE_FINGERPRINT)
        self.assertEqual(result.metadata.input_count, 48)

    def test_all_seven_cases_execute_with_synthetic_run_identity(self) -> None:
        self.assertEqual(len(profiler.FUNCTIONS), 7)
        for function in profiler.FUNCTIONS:
            with self.subTest(function=function):
                case = profiler.build_profile_case(function, 32)
                result = case.run()
                self.assertEqual(result.metadata.run_id, profiler.SYNTHETIC_RUN_ID)
                self.assertEqual(
                    result.metadata.source_set_fingerprint,
                    profiler.SOURCE_FINGERPRINT,
                )

    def test_bar_workload_contains_missing_forming_duplicate_and_conflicting_cases(self) -> None:
        case = profiler.build_profile_case("bar_integrity", 400)
        result = case.run()

        self.assertEqual(case.expected_slot_count, 400)
        self.assertGreater(result.forming_observation_count, 0)
        self.assertGreater(result.duplicate_sightings, 0)
        self.assertGreater(result.conflicting_key_count, 0)
        self.assertGreater(len(result.missing_expected_slots), 0)

    def test_session_workload_uses_disjoint_caller_supplied_windows(self) -> None:
        case = profiler.build_profile_case("sessions", 48)
        result = case.run()

        self.assertEqual(case.session_count, 4)
        self.assertEqual(len(result.sessions), 4)
        self.assertEqual(result.metadata.run_id, profiler.SYNTHETIC_RUN_ID)

    def test_same_workload_has_stable_result_digest(self) -> None:
        first = profiler.profile_one("spread_distribution", 64)
        second = profiler.profile_one("spread_distribution", 64)

        self.assertEqual(first["result_sha256"], second["result_sha256"])
        self.assertEqual(first["record_count"], 64)
        self.assertGreaterEqual(first["peak_rss_kib"], first["input_rss_kib"])

    def test_peak_rss_includes_current_samples_when_high_water_lags(self) -> None:
        case = profiler.ProfileCase(run=lambda: "synthetic-result", record_count=1)
        with (
            patch.object(profiler, "build_profile_case", return_value=case),
            patch.object(profiler, "_current_rss_kib", side_effect=(20_000, 20_200)),
            patch.object(profiler, "_peak_rss_kib", side_effect=(19_800, 20_100)),
        ):
            result = profiler.profile_one("spread_distribution", 1)

        self.assertEqual(result["input_rss_kib"], 20_000)
        self.assertEqual(result["peak_rss_kib"], 20_200)
        self.assertEqual(result["peak_increment_kib"], 200)

    def test_invalid_function_and_count_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            profiler.build_profile_case("not-a-metric", 10)
        with self.assertRaises(ValueError):
            profiler.build_profile_case("tick_frequency", 0)
        with self.assertRaises(ValueError):
            profiler.build_profile_case("tick_frequency", True)

    def test_fresh_worker_accepts_bar_count_below_expected_slot_count(self) -> None:
        payload = profiler._run_fresh_worker("bar_integrity", 32, 30)

        self.assertEqual(payload["requested_count"], 32)
        self.assertEqual(payload["record_count"], 31)
        self.assertEqual(payload["expected_slot_count"], 32)

    def test_worker_emits_one_machine_readable_result(self) -> None:
        script = TOOL_DIR / "profile_market_analysis.py"
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        completed = subprocess.run(
            [
                sys.executable,
                "-B",
                str(script),
                "--_worker",
                "clock_consistency",
                "24",
            ],
            check=False,
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["function"], "clock_consistency")
        self.assertEqual(payload["record_count"], 24)
        self.assertEqual(payload["run_id"], profiler.SYNTHETIC_RUN_ID)
        self.assertEqual(payload["scenario"], "synthetic-structural-mix-v1")


if __name__ == "__main__":
    unittest.main()
