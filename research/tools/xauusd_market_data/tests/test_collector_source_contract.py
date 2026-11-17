from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
COLLECTOR = ROOT / "research" / "tools" / "mt5" / "JollaGoldReadOnlyCollector.mq5"


class CollectorSourceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = COLLECTOR.read_text(encoding="utf-8")

    def test_default_collection_scope_is_xauusd_only(self) -> None:
        defaults = re.findall(
            r'^\s*input string InpSymbols\s*=\s*"([^"]*)";',
            self.source,
            flags=re.MULTILINE,
        )
        self.assertEqual(defaults, ["XAUUSD"])

    def test_csv_writer_uses_binary_utf8_and_detects_bom_only_new_files(self) -> None:
        self.assertIn('#include "JollaCsvWriter.mqh"', self.source)

        opener = self.source.split("int OpenAppendCsv(", 1)[1].split("bool IsNewFile(", 1)[0]
        self.assertIn("FILE_BIN", opener)
        self.assertNotIn("FILE_ANSI", opener)

        shared_writer_path = ROOT / "research" / "tools" / "mt5" / "JollaCsvWriter.mqh"
        shared_writer = shared_writer_path.read_text(encoding="utf-8")
        self.assertIn(
            "StringToCharArray(record,utf8_bytes,0,WHOLE_ARRAY,CP_UTF8)",
            shared_writer,
        )
        self.assertIn(
            "FileWriteArray(file_handle,utf8_bytes,0,payload_bytes)",
            shared_writer,
        )

        new_file_check = self.source.split("bool IsNewFile(", 1)[1].split("void AppendEventRow(", 1)[0]
        self.assertIn("FileSize(handle)<=3", new_file_check)

    def test_unverified_overlap_with_fresh_rows_pauses_without_cursor_advance(self) -> None:
        body = self.source.split("void CollectTicks(", 1)[1].split("string TimeframeName(", 1)[0]
        self.assertIn("if(overlap_mismatch)", body)
        self.assertIn('boundary_status="UNVERIFIED"', body)
        pause = 'if(overlap_mismatch)\n   {\n      g_symbols[index].cursor_stalled=true;'
        self.assertIn(pause, body)
        self.assertNotIn("overlap_mismatch && fresh_count==0", body)
        self.assertLess(body.index("WriteTickBatch(index,fresh_ticks,fresh_count"), body.index(pause))
        self.assertLess(body.index(pause), body.index("g_symbols[index].last_tick_msc=next_msc;"))

    def test_tick_writer_stops_after_failed_row_to_avoid_sequence_reuse(self) -> None:
        body = self.source.split("bool WriteTickBatch(", 1)[1].split("void CollectTicks(", 1)[0]
        failure = body.index("TICK_ROW_WRITE_FAILED")
        following = body.index("break;", failure)
        self.assertLess(failure, following)

    def test_copyticks_metrics_cover_error_empty_and_data_paths(self) -> None:
        body = self.source.split("void CollectTicks(", 1)[1].split("string TimeframeName(", 1)[0]
        self.assertGreaterEqual(body.count("AppendTickPollMetric("), 5)
        self.assertIn("GetMicrosecondCount()", body)
        self.assertIn("tick_poll_metrics.csv", self.source)
        self.assertIn("if(copy_error!=0)", body)
        self.assertIn("PARTIAL_API_ERROR_PAUSED", body)

    def test_bar_history_failure_remains_retryable_without_candle_transition(self) -> None:
        body = self.source.split("void CollectBars(", 1)[1].split("void CheckSpecificationChanges(", 1)[0]
        self.assertIn("!g_bars[i].history_ready", body)
        self.assertIn("InpBarRetrySeconds*1000", body)
        self.assertIn("g_bars[i].history_ready=WriteCompletedBars(i);", body)
        writer = self.source.split("bool WriteCompletedBars(", 1)[1].split("void WriteFormingBarSnapshots(", 1)[0]
        self.assertIn("SERIES_SYNCHRONIZED", writer)
        self.assertIn("return false;", writer)


if __name__ == "__main__":
    unittest.main()
