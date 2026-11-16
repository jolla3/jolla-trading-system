from __future__ import annotations

import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[4]
SOURCE_PATH = REPO_ROOT / "research" / "tools" / "mt5" / "JollaXauusdSnapshotExporter.mq5"
COLLECTOR_PATH = REPO_ROOT / "research" / "tools" / "mt5" / "JollaGoldReadOnlyCollector.mq5"


class SnapshotExporterSourceContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = SOURCE_PATH.read_text(encoding="utf-8")
        cls.code = re.sub(r"//[^\n]*|/\*.*?\*/", "", cls.source, flags=re.DOTALL)

    def test_source_file_exists_and_is_nonempty(self) -> None:
        self.assertTrue(SOURCE_PATH.is_file())
        self.assertGreater(len(self.source), 1000)

    def test_no_tick_or_trade_event_handlers(self) -> None:
        self.assertNotRegex(self.code, r"\bOnTick\s*\(")
        self.assertNotRegex(self.code, r"\bOnTradeTransaction\s*\(")

    def test_no_trade_or_position_api_surface(self) -> None:
        forbidden = (
            r"\bCTrade\b",
            r"\bOrderSend(?:Async)?\s*\(",
            r"\bOrderCheck\s*\(",
            r"\bPosition(?:Select|SelectByTicket|Get|Close)\w*\s*\(",
            r"\bPositionsTotal\s*\(",
            r"\bOrdersTotal\s*\(",
            r"\bHistory(?:Deal|Order)\w*\s*\(",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(self.code, pattern)

    def test_never_changes_market_watch_selection(self) -> None:
        self.assertIn("SymbolInfoInteger(InpSymbol,SYMBOL_SELECT)", self.code)
        self.assertNotRegex(self.code, r"\bSymbolSelect\s*\(")

    def test_account_server_mode_and_symbol_are_revalidated_each_timer(self) -> None:
        self.assertIn("bool RuntimeIdentityMatches()", self.code)
        self.assertIn("RuntimeIdentityMatches()", self.code)
        self.assertIn("ACCOUNT_SERVER", self.code)
        self.assertIn("ACCOUNT_CURRENCY", self.code)
        self.assertIn("ACCOUNT_TRADE_MODE", self.code)
        self.assertIn("SYMBOL_SELECT", self.code)
        self.assertIn("EXPORTER_STOP reason=ACCOUNT_SERVER_MODE_OR_SYMBOL_SELECTION_CHANGED", self.code)

    def test_hfm_company_label_is_normalized_in_source(self) -> None:
        self.assertIn('StringReplace(company_upper," ","")', self.code)
        self.assertIn('StringFind(company_upper,"HFM")!=0', self.code)

    def test_only_supported_environment_symbol_tuples_are_accepted(self) -> None:
        self.assertIn('InpExpectedServer=="HFMarketsKE-Live2"', self.code)
        self.assertIn('InpExpectedServer=="HFMarketsKE-Demo2"', self.code)
        self.assertIn('InpSymbol!="XAUUSD"', self.code)

    def test_low_frequency_timer_and_fixed_read_bounds(self) -> None:
        self.assertIn("InpTimerSeconds!=5", self.code)
        self.assertIn("InpBarsPerTimeframe!=64", self.code)
        self.assertIn("InpTickSampleCount>64", self.code)
        self.assertIn("InpTickSampleCount      = 0", self.code)
        self.assertIn("g_copyrates_duration_us+=GetMicrosecondCount()-started_us", self.code)
        self.assertIn("EventSetTimer(InpTimerSeconds)", self.code)
        self.assertIn("CopyRates(InpSymbol,timeframe,1,InpBarsPerTimeframe,completed)", self.code)
        self.assertIn("CopyTicks(InpSymbol,g_cached_sample_ticks,COPY_TICKS_ALL,0,", self.code)

    def test_handoff_writes_closed_payload_before_ready_manifest(self) -> None:
        payload_write = self.code.index("WriteClosedUtf8File(payload_path,payload,actual_payload_bytes)")
        manifest_write = self.code.index("WriteClosedUtf8File(ready_path,manifest,manifest_bytes)")
        self.assertLess(payload_write, manifest_write)
        self.assertIn(".pending.json", self.source)
        self.assertIn(".ready.json", self.source)
        self.assertNotRegex(self.code, r"\bFileMove\s*\(")

    def test_exporter_never_uses_collector_namespace(self) -> None:
        self.assertNotIn(r"JollaResearch\\HFM", self.source)
        self.assertIn(r"JollaResearch\\QwenShadow", self.source)

    def test_incomplete_owned_handoffs_are_cleaned_on_abandon_and_shutdown(self) -> None:
        self.assertIn("DeletePendingSnapshotFiles(g_cached_snapshot_id)", self.code)
        self.assertIn("SNAPSHOT_INCOMPLETE_HANDOFF_CLEANED", self.code)
        self.assertIn("SNAPSHOT_PENDING_HANDOFF_ABANDONED", self.code)

    def test_copyticks_sampling_is_refused_on_live(self) -> None:
        self.assertIn('InpExpectedAccountMode=="LIVE" && InpTickSampleCount>0', self.code)
        self.assertIn("CopyTicks sampling is DEMO-only", self.code)

    def test_tick_provenance_reports_disabled_default(self) -> None:
        self.assertIn("ticks-disabled-v1", self.code)
        self.assertIn("recent-ticks-64-v1", self.code)

    def test_forming_bar_keeps_explicit_timezone_offset(self) -> None:
        self.assertIn("forming?IsoTimeWithOffset(bar.time,offset_seconds):IsoTime(bar.time)", self.code)
        self.assertIn("BarJson(current,true,offset_seconds)", self.code)
        self.assertIn("BarJson(bar,false,offset_seconds)", self.code)

    def test_snapshot_digest_is_bound_to_readiness_manifest(self) -> None:
        self.assertIn("Sha256Text(payload)", self.code)
        self.assertIn(r'manifest+=",\"payload_sha256\":"+JQ(payload_digest);', self.code)
        self.assertIn(r'manifest+=",\"created_at\":"+JQ(IsoTime(server_now));', self.code)

    def test_completed_m15_uses_actual_previous_bar_and_rollover_fence(self) -> None:
        self.assertIn("iTime(InpSymbol,PERIOD_M15,1)", self.code)
        self.assertIn("M15_BOUNDARY_CHANGED_BEFORE_BUILD", self.code)
        self.assertIn("M15_BOUNDARY_CHANGED_DURING_BUILD", self.code)
        self.assertNotIn("g_pending_m15_open-PeriodSeconds", self.code)

    def test_handoff_retry_precedes_any_market_read(self) -> None:
        build = self.code.index("bool BuildSnapshot(const datetime completed_m15_open)")
        retry = self.code.index("retry=handoff_only", build)
        preflight = self.code.index("MqlTick preflight_tick", build)
        self.assertLess(retry, preflight)

    def test_quote_builder_receives_capture_server_time(self) -> None:
        self.assertIn("const MqlTick &tick,const datetime server_now,const long age_ms", self.code)
        self.assertIn("BuildQuoteJson(quote_tick,server_now,quote_age_ms", self.code)

    def test_final_publication_rechecks_bar_quote_contract_and_identity(self) -> None:
        self.assertIn("FINAL_M15_PUBLICATION_FENCE", self.code)
        self.assertIn("FINAL_QUOTE_AGE_FENCE", self.code)
        self.assertIn("FINAL_SERVER_GMT_OFFSET_FENCE", self.code)
        self.assertIn("FINAL_CONTRACT_FINGERPRINT_CHANGED", self.code)
        self.assertIn("FINAL_ACCOUNT_IDENTITY_CHANGED", self.code)

    def test_quote_update_rate_counts_only_bid_ask_flag_changes(self) -> None:
        self.assertIn("TICK_FLAG_BID|TICK_FLAG_ASK", self.code)
        self.assertIn("(double)quote_update_count", self.code)

    def test_failed_optional_tick_sample_is_not_marked_valid(self) -> None:
        self.assertIn('(sample_failed?"invalid":"valid")', self.code)
        self.assertIn("tick_measurement_quality", self.code)

    def test_handoff_retry_rewrites_the_pending_payload(self) -> None:
        handoff = self.code.index("bool WriteSnapshotHandoff")
        delete_payload = self.code.index("FileDelete(payload_path,FILE_COMMON)", handoff)
        rewrite_payload = self.code.index("WriteClosedUtf8File(payload_path,payload,actual_payload_bytes)", handoff)
        self.assertLess(delete_payload, rewrite_payload)

    def test_contract_fingerprint_algorithm_matches_existing_collector(self) -> None:
        collector = COLLECTOR_PATH.read_text(encoding="utf-8")

        def fingerprint_segment(source: str, end_marker: str) -> str:
            start = source.index("string Sha256Text(const string value)")
            end = source.index(end_marker, start)
            return re.sub(r"\s+", " ", source[start:end]).strip()

        collector_segment = fingerprint_segment(
            collector, "void WriteSymbolSpecification"
        )
        exporter_segment = fingerprint_segment(
            self.source, "string BuildInstrumentJson"
        )
        self.assertEqual(exporter_segment, collector_segment)

    def test_no_network_or_shell_execution(self) -> None:
        for pattern in (r"\bWebRequest\s*\(", r"\bShellExecute\s*\(", r"\bWinExec\s*\("):
            with self.subTest(pattern=pattern):
                self.assertNotRegex(self.code, pattern)


if __name__ == "__main__":
    unittest.main()
