from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import publish_snapshots as publisher


FINGERPRINT = "a" * 64
SNAPSHOT_ID = "XAUUSD_20261116_1200_12345"


def time_point(value: str, clock: str = "broker_server", quality: str = "observed") -> dict:
    return {
        "value": value,
        "clock": clock,
        "quality": quality,
        "source": "test fixture",
    }


def make_bar(index: int) -> dict:
    bar_time = datetime(2026, 11, 16, 10, 0) + timedelta(minutes=index)
    return {
        "bar_open_server_time": bar_time.strftime("%Y-%m-%dT%H:%M:%S"),
        "open": 4000.0,
        "high": 4001.0,
        "low": 3999.0,
        "close": 4000.5,
        "tick_volume": 100 + index,
        "real_volume": 0,
        "spread_points": 10,
    }


def make_packet(snapshot_id: str = SNAPSHOT_ID) -> dict:
    captured = time_point("2026-11-16T12:00:00")
    forming = {
        "bar_open_server_time": "2026-11-16T12:00:00+03:00",
        "open": 4000.0,
        "high": 4001.0,
        "low": 3999.0,
        "close": 4000.5,
        "tick_volume": 10,
        "real_volume": 0,
        "spread_points": 10,
    }
    series = {
        "status": "complete",
        "completed_bars": [make_bar(i) for i in range(64)],
        "forming_bar": forming,
        "raw_chunk_refs": [],
    }
    return {
        "schema_version": publisher.SCHEMA_VERSION,
        "snapshot_id": snapshot_id,
        "captured_at": captured,
        "decision_scope": {
            "kind": "entry",
            "symbol": "XAUUSD",
            "horizon": "M15",
            "position_ref": None,
        },
        "instrument": {
            "broker_company": "HFM Investments Ltd",
            "server": publisher.EXPECTED_SERVER,
            "account_mode": "real",
            "account_currency": "KES",
            "symbol": publisher.EXPECTED_SYMBOL,
            "instrument_class": "unknown",
            "quote_currency": "USD",
            "profit_currency": "USD",
            "margin_currency": "USD",
            "contract_fingerprint": FINGERPRINT,
            "trade_mode": "SYMBOL_TRADE_MODE_FULL",
            "execution_mode": "SYMBOL_TRADE_EXECUTION_MARKET",
            "contract_size": 100.0,
            "tick_size": 0.01,
            "volume_min": 0.01,
            "volume_max": 100.0,
            "volume_step": 0.01,
            "spec_observed_at": captured,
        },
        "clock": {
            "server_time": captured,
            "utc_estimate": time_point("2026-11-16T09:00:00Z", "utc", "estimated"),
            "server_minus_gmt_seconds": 10800,
            "offset_quality": "estimated",
            "offset_observed_at": captured,
        },
        "quote": {
            "bid": 4000.0,
            "ask": 4000.1,
            "mid": 4000.05,
            "spread_price": 0.1,
            "spread_points": 10.0,
            "tick_time_server": "2026-11-16T12:00:00",
            "tick_time_msc_server": 1794826800000,
            "tick_time_utc_estimate": "2026-11-16T09:00:00Z",
            "received_at": captured,
            "age_ms": 1000,
            "status": "fresh",
        },
        "bars": {name: series for name in ("M1", "M5", "M15", "H1", "H4")},
        "ticks": {
            "from_server": "2026-11-16T11:59:58",
            "to_server": "2026-11-16T12:00:00",
            "count": 64,
            "last_sequence": None,
            "batch_cap_hit": True,
            "cursor_status": "incomplete",
            "summary": {
                "median_intertick_ms": 30.0,
                "p95_intertick_ms": 90.0,
                "p99_intertick_ms": 100.0,
                "median_spread_price": 0.1,
                "p95_spread_price": 0.2,
                "p99_spread_price": 0.2,
                "quote_update_rate_per_minute": 1800.0,
            },
            "raw_chunk_refs": [],
        },
        "measurements": [],
        "sessions": {
            "quote_schedule_ref": None,
            "trade_schedule_ref": None,
            "empirical_state": "not_measured",
            "session_label": None,
        },
        "external_context": {"macro": [], "events": [], "news": []},
        "data_quality": {
            "status": "degraded",
            "issues": [{
                "code": "EXTERNAL_CONTEXT_NOT_CONFIGURED",
                "severity": "warning",
                "field": "external_context",
                "observed_at": captured,
                "detail": "Test fixture has no external feeds.",
            }],
        },
        "provenance": {
            "collector_build": "not_applicable_independent_exporter",
            "source_refs": ["MT5_DIRECT_API"],
            "calculation_versions": ["snapshot-exporter-v1.0.0"],
            "model_input_hash": None,
        },
    }


class SnapshotPublisherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.handoff = self.root / "handoff"
        self.published = self.root / "published"
        self.handoff.mkdir()
        self.published.mkdir()
        self.validator = publisher.load_schema_validator(publisher.DEFAULT_SCHEMA_PATH)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_handoff(
        self,
        packet: dict | None = None,
        snapshot_id: str = SNAPSHOT_ID,
        raw_override: bytes | None = None,
        manifest_override: dict | None = None,
    ) -> tuple[Path, Path, bytes]:
        packet = packet or make_packet(snapshot_id)
        raw = raw_override if raw_override is not None else json.dumps(
            packet, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")

        payload_name = f"{snapshot_id}.pending.json"
        payload_path = self.handoff / payload_name
        payload_path.write_bytes(raw)

        manifest = {
            "protocol_version": publisher.PROTOCOL_VERSION,
            "status": "READY",
            "snapshot_id": snapshot_id,
            "payload_file": payload_name,
            "payload_bytes": len(raw),
            "schema_version": publisher.SCHEMA_VERSION,
            "exporter_version": "1.0.0",
            "account_environment": "LIVE",
            "server": publisher.EXPECTED_SERVER,
            "symbol": publisher.EXPECTED_SYMBOL,
            "contract_fingerprint": FINGERPRINT,
            "payload_sha256": publisher.sha256_bytes(raw),
            "created_at": "2026-11-16T12:00:00",
        }
        if manifest_override:
            manifest.update(manifest_override)
        ready_path = self.handoff / f"{snapshot_id}.ready.json"
        ready_path.write_text(json.dumps(manifest), encoding="utf-8")
        return ready_path, payload_path, raw

    def test_valid_snapshot_is_published_with_exact_bytes_and_hash(self) -> None:
        ready, payload, raw = self.write_handoff()
        original_payload = payload.read_bytes()
        original_ready = ready.read_bytes()

        results, errors = publisher.publish_once(
            self.handoff, self.published, publisher.DEFAULT_SCHEMA_PATH
        )

        self.assertEqual(errors, [])
        self.assertEqual(len(results), 1)
        result = results[0]
        target = self.published / f"{SNAPSHOT_ID}.json"
        self.assertEqual(result.status, "published")
        self.assertEqual(target.read_bytes(), raw)
        self.assertEqual(result.sha256, publisher.sha256_bytes(raw))
        self.assertEqual(result.payload_bytes, len(raw))
        self.assertEqual(payload.read_bytes(), original_payload)
        self.assertEqual(ready.read_bytes(), original_ready)

    def test_same_id_and_same_hash_is_idempotent(self) -> None:
        self.write_handoff()
        first, first_errors = publisher.publish_once(self.handoff, self.published)
        second, second_errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(first_errors, [])
        self.assertEqual(second_errors, [])
        self.assertEqual(first[0].status, "published")
        self.assertEqual(second[0].status, "already_published")

    def test_same_id_with_different_bytes_is_a_hard_conflict(self) -> None:
        self.write_handoff()
        publisher.publish_once(self.handoff, self.published)
        changed = make_packet()
        changed["quote"]["bid"] = 4000.01
        self.write_handoff(packet=changed)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("different SHA-256" in error for error in errors))

    def test_hf_markets_company_label_is_normalized_to_hfm(self) -> None:
        packet = make_packet()
        packet["instrument"]["broker_company"] = "HF Markets (SV) Ltd."
        self.write_handoff(packet=packet)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(errors, [])
        self.assertEqual(results[0].status, "published")

    def test_wrong_server_is_rejected(self) -> None:
        packet = make_packet()
        packet["instrument"]["server"] = "Other-Server"
        self.write_handoff(packet=packet)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("server mismatch" in error for error in errors))

    def test_demo_environment_is_separate_and_requires_explicit_selection(self) -> None:
        packet = make_packet()
        packet["instrument"]["account_mode"] = "demo"
        packet["instrument"]["server"] = "HFMarketsKE-Demo2"
        manifest_override = {
            "account_environment": "DEMO",
            "server": "HFMarketsKE-Demo2",
        }
        self.write_handoff(packet=packet, manifest_override=manifest_override)
        demo_published = self.root / "published-demo"

        default_results, default_errors = publisher.publish_once(
            self.handoff, self.published
        )
        demo_results, demo_errors = publisher.publish_once(
            self.handoff, demo_published, expected_environment="DEMO"
        )

        self.assertEqual(default_results, [])
        self.assertTrue(any("wrong account environment" in error for error in default_errors))
        self.assertEqual(demo_errors, [])
        self.assertEqual(demo_results[0].status, "published")
        self.assertTrue((demo_published / f"{SNAPSHOT_ID}.json").is_file())

    def test_payload_capture_time_must_match_ready_manifest(self) -> None:
        ready, _, _ = self.write_handoff()
        packet = make_packet()
        packet["captured_at"]["value"] = "2026-11-16T12:00:01"
        raw = json.dumps(packet, separators=(",", ":")).encode("utf-8")
        payload_path = self.handoff / f"{SNAPSHOT_ID}.pending.json"
        payload_path.write_bytes(raw)
        manifest = json.loads(ready.read_text(encoding="utf-8"))
        manifest["payload_bytes"] = len(raw)
        manifest["payload_sha256"] = publisher.sha256_bytes(raw)
        ready.write_text(json.dumps(manifest), encoding="utf-8")

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("capture time does not match" in error for error in errors))

    def test_stale_quote_is_rejected_even_when_schema_valid(self) -> None:
        packet = make_packet()
        packet["quote"]["age_ms"] = 30001
        self.write_handoff(packet=packet)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("quote age" in error for error in errors))

    def test_wrong_bar_count_is_rejected(self) -> None:
        packet = make_packet()
        packet["bars"]["M1"]["completed_bars"].pop()
        self.write_handoff(packet=packet)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("exactly 64" in error for error in errors))

    def test_schema_additional_property_is_rejected(self) -> None:
        packet = make_packet()
        packet["broker_command"] = {"action": "BUY"}
        self.write_handoff(packet=packet)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("additional properties" in error.casefold() for error in errors))

    def test_invalid_rfc3339_forming_bar_timestamp_is_rejected(self) -> None:
        packet = make_packet()
        packet["bars"]["M15"]["forming_bar"]["bar_open_server_time"] = "2026-11-16T12:00:00"
        self.write_handoff(packet=packet)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("date-time" in error for error in errors))

    def test_payload_digest_mismatch_is_rejected(self) -> None:
        ready, payload, _ = self.write_handoff()
        packet = make_packet()
        packet["quote"]["bid"] = 4000.02
        changed = json.dumps(packet, separators=(",", ":")).encode("utf-8")
        payload.write_bytes(changed)
        manifest = json.loads(ready.read_text(encoding="utf-8"))
        manifest["payload_bytes"] = len(changed)
        ready.write_text(json.dumps(manifest), encoding="utf-8")

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("SHA-256 does not match" in error for error in errors))

    def test_payload_size_mismatch_is_rejected(self) -> None:
        ready, _, _ = self.write_handoff()
        manifest = json.loads(ready.read_text(encoding="utf-8"))
        manifest["payload_bytes"] += 1
        ready.write_text(json.dumps(manifest), encoding="utf-8")

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("size does not match" in error for error in errors))

    def test_path_traversal_payload_name_is_rejected(self) -> None:
        ready, _, _ = self.write_handoff()
        manifest = json.loads(ready.read_text(encoding="utf-8"))
        manifest["payload_file"] = "../outside.pending.json"
        ready.write_text(json.dumps(manifest), encoding="utf-8")

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("exact pending basename" in error for error in errors))

    def test_nonstandard_json_nan_and_infinity_are_rejected(self) -> None:
        for raw in (b'{"value":NaN}', b'{"value":Infinity}', b'{"value":-Infinity}'):
            with self.subTest(raw=raw):
                with self.assertRaises(publisher.HandoffError):
                    publisher._decode_json(raw, "snapshot payload")

    def test_published_destination_directory_is_rejected(self) -> None:
        destination = self.published / f"{SNAPSHOT_ID}.json"
        destination.mkdir()

        with self.assertRaises(publisher.HandoffError):
            publisher._atomic_publish(b"{}", publisher.sha256_bytes(b"{}"), destination)

    def test_duplicate_json_keys_are_rejected(self) -> None:
        raw = b'{"schema_version":"xauusd.market-state.v1","schema_version":"other"}'
        self.write_handoff(raw_override=raw)

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertTrue(any("duplicate JSON object key" in error for error in errors))

    def test_no_ready_manifest_means_no_snapshot_is_published(self) -> None:
        packet = make_packet()
        payload = self.handoff / f"{SNAPSHOT_ID}.pending.json"
        payload.write_text(json.dumps(packet), encoding="utf-8")

        results, errors = publisher.publish_once(self.handoff, self.published)

        self.assertEqual(results, [])
        self.assertEqual(errors, [])
        self.assertEqual(list(self.published.glob("*.json")), [])


if __name__ == "__main__":
    unittest.main()
