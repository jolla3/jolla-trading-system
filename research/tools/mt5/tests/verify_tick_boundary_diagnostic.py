#!/usr/bin/env python3
"""Static safety/contract checks for the read-only MT5 tick-boundary script."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


def fail(message: str) -> None:
    raise SystemExit(f"TICK_BOUNDARY_DIAGNOSTIC=FAIL {message}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("repository_root", type=Path)
    args = parser.parse_args()
    root = args.repository_root.expanduser().resolve(strict=True)
    path = root / "research/tools/mt5/diagnostics/JollaTickBoundaryDiagnostic.mq5"
    if not path.is_file():
        fail("diagnostic_source_missing")
    source = path.read_text(encoding="utf-8")

    required = [
        "#property script_show_inputs", "int tail_copied=CopyTicks(",
        "int range_copied=CopyTicksRange(", "InpCursorTimeMsc",
        "InpExpectedCursorSignature", "ResetLastError();", "GetLastError();",
        "TerminalInfoInteger(TERMINAL_CONNECTED)", "TickSignature(ticks[i])",
        "BOUNDARY_DIAGNOSTIC_TICK", "BOUNDARY_DIAGNOSTIC_RESULT",
        "InpExpectedServer", "SYMBOL_SELECT",
        'StringReplace(company_upper," ","");',
    ]
    missing = [item for item in required if item not in source]
    if missing:
        fail(f"required_contract_missing={missing}")

    forbidden = [
        r"\bFileOpen\s*\(", r"\bFileWrite(?:Array|Struct)?\s*\(",
        r"\bFileDelete\s*\(", r"\bFileMove\s*\(", r"\bSymbolSelect\s*\(",
        r"\bEventSet(?:Millisecond)?Timer\s*\(", r"\bOrderSend(?:Async)?\s*\(",
        r"\bPosition(?:Close|Modify|Open)\s*\(",
        r"\bGlobalVariable(?:Set|Del|Temp)\s*\(",
    ]
    for pattern in forbidden:
        if re.search(pattern, source):
            fail(f"forbidden_side_effect_api={pattern}")

    if not re.search(r"CopyTicks\([^;]*InpCursorTimeMsc", source, re.S):
        fail("CopyTicks_not_bound_to_archived_cursor")
    if not re.search(r"CopyTicksRange\([^;]*range_from[^;]*range_to", source, re.S):
        fail("CopyTicksRange_not_bound_to_bounded_cursor_window")
    if "InpRangeBeforeMilliseconds>30000" not in source or "InpRangeAfterMilliseconds>30000" not in source:
        fail("range_window_not_bounded")
    if "files_written=0 collector_cursor_mutated=false trading_api_used=false" not in source:
        fail("read_only_completion_contract_missing")

    print("TICK_BOUNDARY_DIAGNOSTIC=PASS script=true")
    print("TICK_BOUNDARY_QUERIES=PASS CopyTicks=true CopyTicksRange=true bounded=true")
    print("TICK_BOUNDARY_EVIDENCE=PASS connection=true return_count=true last_error=true timestamps=true exact_signatures=true")
    print("TICK_BOUNDARY_SIDE_EFFECTS=PASS file_writes=0 market_watch_mutation=0 trading_apis=0 collector_cursor_shared=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
