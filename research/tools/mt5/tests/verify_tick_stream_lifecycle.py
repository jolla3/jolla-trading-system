#!/usr/bin/env python3
"""Static checks for explicit per-symbol tick-stream lifecycle reporting."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit(f"TICK_STREAM_LIFECYCLE=FAIL {message}")


def extract_function(source: str, name: str) -> str:
    match = re.search(
        r"(?m)^[^\n;{}]*\b" + re.escape(name) + r"\s*\([^;{}]*\)\s*\n\s*\{",
        source,
    )
    if match is None:
        fail(f"function_missing={name}")
    opening = source.find("{", match.start())
    depth = 0
    in_string = False
    escaped = False
    for index in range(opening, len(source)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[match.start():index + 1]
    fail(f"function_unclosed={name}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("repository_root", type=Path)
    args = parser.parse_args()
    root = args.repository_root.expanduser().resolve(strict=True)
    path = root / "research/tools/mt5/JollaGoldReadOnlyCollector.mq5"
    source = path.read_text(encoding="utf-8")

    if '#property version   "1.06"' not in source:
        fail("collector_version_not_bumped")
    if 'AppendManifest("collector_version","1.06");' not in source:
        fail("manifest_version_not_bumped")
    if "string tick_stream_status;" not in source or "int    tick_stream_status_sequence;" not in source:
        fail("per_symbol_state_fields_missing")

    setter = extract_function(source, "SetTickStreamStatus")
    for token in [
        'AppendManifest(state_key,status)',
        'AppendEvent("TICK_STREAM_STATUS",symbol,detail)',
        "tick_stream_status_sequence++",
    ]:
        if token not in setter:
            fail(f"state_transition_contract_missing={token}")

    statuses = [
        "INITIALIZING", "ACTIVE", "RETRYING_SYMBOL_INFO_ERROR",
        "RETRYING_COPY_ERROR", "STALLED_PERSISTENCE",
        "STALLED_COPY_ERROR", "STALLED_UNVERIFIED",
        "STALLED_CAP_NO_PROGRESS",
    ]
    missing = [status for status in statuses if f'"{status}"' not in source]
    if missing:
        fail(f"state_values_missing={missing}")

    collect = extract_function(source, "CollectTicks")
    if "if(g_symbols[index].cursor_stalled)return;" not in re.sub(r"\s+", "", collect):
        fail("stalled_cursor_is_not_a_terminal_guard")
    if 'SetTickStreamStatus(index,"ACTIVE"' not in collect:
        fail("verified_active_transition_missing")

    timer = extract_function(source, "OnTimer")
    if "COLLECTOR_SYMBOL_HEARTBEAT" not in timer or "tick_stream_status" not in timer:
        fail("per_symbol_heartbeat_missing")

    deinit = extract_function(source, "OnDeinit")
    if "tick_stream_final_status_" not in deinit or "tick_stream_final_cursor_stalled_" not in deinit:
        fail("final_status_manifest_missing")

    print("TICK_STREAM_LIFECYCLE=PASS statuses=8")
    print("TICK_STREAM_TRANSITIONS=PASS unique_manifest_history=true event_history=true")
    print("TICK_STREAM_VISIBILITY=PASS per_symbol_heartbeat=true final_manifest_state=true")
    print("TICK_STREAM_SAFETY=PASS stalled_cursor_not_automatically_restarted=true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
