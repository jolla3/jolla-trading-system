# V20 — Professional Structure-Driven Scalping EA

Implementation of `V20_MASTER_SPECIFICATION.md` + `V20_STRATEGY_RULEBOOK.md`.
Platform: MetaTrader 5 / MQL5. Version 20.0 — Engineering Baseline.

## How to install

1. Copy the entire `V20` folder into your MetaTrader 5 `MQL5/Experts/` directory
   (so you end up with `MQL5/Experts/V20/V20.mq5` plus its subfolders).
2. Open `V20.mq5` in MetaEditor and compile (F7).
3. Attach to a chart. **The EA operates on the chart's timeframe** — this is
   the ExecutionTimeframe/StructureTimeframe per Rulebook Sec 4. Pick the
   timeframe you want V20 to trade before attaching it.
4. Review inputs — defaults match the locked V20.0 baseline (Rulebook Sec 102)
   exactly. Do not change them for production use without going through the
   controlled-research process the Rulebook describes (Sec 92-96).

## What this delivers

All 20 build-sequence items from Master Spec Sec 96 that apply to a
single-symbol EA (multi-symbol was explicitly deferred by the Rulebook,
Sec 4):

| # | Module | File |
|---|---|---|
| 1 | Core Types | `Core/V20Types.mqh` |
| — | Core Enums | `Core/V20Enums.mqh` |
| — | Locked baseline constants | `Core/V20Constants.mqh` |
| 2 | Configuration | `Config/V20Config.mqh` |
| 3 | Market Data | `Market/MarketData.mqh` |
| 4 | Candle Engine | `Market/CandleEngine.mqh` |
| 5 | Swing Engine | `Market/StructureEngine.mqh` (swings) |
| 6 | Structure Engine | `Market/StructureEngine.mqh` (HH/HL/LH/LL, market state) |
| 7 | BOS Engine | `Signals/BOSEngine.mqh` |
| 8 | Sweep Engine | `Signals/SweepEngine.mqh` |
| 9 | Confirmation Engine | folded into `Signals/EntryEngine.mqh` (see note below) |
| 10 | Entry Engine | `Signals/EntryEngine.mqh` |
| 11 | Risk Engine | `Risk/RiskEngine.mqh` |
| 12 | Execution Engine | `Trading/ExecutionEngine.mqh` |
| 13 | Position Manager | `Trading/PositionManager.mqh` |
| 14 | Structural Trailing | `Trading/TrailingEngine.mqh` |
| 15 | Flip Engine | `Trading/FlipEngine.mqh` |
| 16 | Exit Engine | `Trading/ExitEngine.mqh` |
| 17 | Account Protection | `Risk/AccountProtection.mqh` |
| 18 | Diagnostics | `Diagnostics/Logger.mqh`, `TradeJournal.mqh`, `VisualManager.mqh` |
| — | Filters | `Filters/SpreadFilter.mqh`, `SessionFilter.mqh`, `VolatilityFilter.mqh` |
| — | Orchestration | `V20.mq5` |

Item 19 (Experimental Features) is deliberately **not implemented** — the
Rulebook removes EMA/MACD/RSI/AI-score/H4-override/percentage-trail from
core (Sec 74-75, 101), and the corresponding experimental input flags
(`InpUseEMAFilter` etc.) exist only as placeholders that must stay `false`.
Item 20 (Full Test Suite) is **not implemented** — see "What's not done"
below.

## Compilation status

**I could not run an actual MQL5 compiler** — this sandbox has no
MetaTrader/MetaEditor installation, and the network allowlist doesn't
include a source of one. What I did instead, in lieu of a real compile:

1. Flattened all `#include` directives exactly the way the MQL5 preprocessor
   would, respecting the `#ifndef` header guards, to reconstruct the actual
   single-file translation unit the compiler will see.
2. Ran a static analysis pass over that flattened unit checking that every
   function call and every global/`input` variable reference resolves to a
   definition/declaration that is actually reachable through that file's own
   include chain (not just "happens to be included somewhere else first") —
   this caught and fixed several real missing-include bugs during development
   (see commit-equivalent notes in the code comments where `// Defensive
   include` appears).
3. Verified brace and parenthesis balance in every file.
4. Manually re-read every module for logic correctness against the Rulebook,
   which caught and fixed two real bugs: an `ExitEngine`-side stop validation
   whose result was silently discarded (Trailing Engine sent unvalidated
   stops), and validation using the wrong bid/ask side for BUY vs SELL.

This is a strong signal the code is structurally sound, but it is **not a
substitute for actually compiling in MetaEditor**, which will catch anything
this analysis can't (type-conversion warnings, MQL5-version-specific API
signatures, etc.). **Please compile in MetaEditor before running on a live
or demo account, and paste me the compiler output if you see any errors —
I'll fix them.**

## What's not done (Rulebook Sec 100-139 gates not yet met)

- **No unit tests, scenario tests, or acceptance tests are implemented as
  code** (Master Spec Part V, Rulebook Sec 122-138). The Rulebook's
  acceptance-test scenarios (Sec 122-138) describe expected behavior in
  prose; turning them into automated MQL5 test harnesses is a distinct,
  substantial task I have not started. I'd recommend this as the immediate
  next step before any live/demo deployment.
- **No backtest, out-of-sample, or walk-forward results** (Rulebook Sec 96-99,
  139). I have not run the Strategy Tester against this code at all.
- **No ablation testing** (Rulebook Sec 92) comparing Structure+BOS vs.
  Structure+Sweep vs. combined, etc.
- `InpMaxLotSize` and `InpMaxSlippagePoints` are **not values the Rulebook
  locked** — I documented this explicitly in `Config/V20Config.mqh` at the
  point they're declared, used conservative legacy-consistent defaults, and
  flagged them for your review rather than silently treating them as settled.

## Implementation notes worth your attention

A few places where the Rulebook's prose left a genuine implementation
decision (not a locked numeric parameter) open. Each is documented at the
point of implementation in the code; summarized here for convenience:

1. **Market state derivation** (`StructureEngine.mqh`): BULLISH requires the
   *most recently confirmed* swing high classified HH **and** the most
   recently confirmed swing low classified HL; BEARISH is the mirror;
   TRANSITION applies when a previously-established directional state no
   longer holds but the opposite hasn't fully confirmed yet. This is one
   reasonable reading of Rulebook Sec 10-11's descriptive language, not the
   only possible one — worth a look if live behavior doesn't match your
   mental model of "market state."
2. **BOS minimum-distance tracking** (`BOSEngine.mqh`): tracks a single
   last-BOS-level regardless of direction (matching legacy v18/v19 exactly),
   since Rulebook Sec 16 says "the relevant previously recorded BOS level"
   without specifying per-direction vs. global tracking.
3. **Sweep/signal lifecycle**: rather than persisting BOS/Sweep/Signal state
   across multiple ticks or bars, V20.0 detects and (if valid) acts on a
   setup within the same bar-close cycle it's confirmed in. Given
   `SweepMaximumSetupAge` and `EntryAgeLimit` both default to "1 closed
   candle" (Rulebook Sec 21, 29), this is behaviorally equivalent to a
   persisted-state model but much simpler and eliminates a whole category of
   stale-state bugs. If you ever want either window widened beyond 1 candle,
   this part of `EntryEngine.mqh`/`SweepEngine.mqh` would need reworking to
   carry signal state across bars.
4. **BOS vs. Sweep priority when both fire the same bar in the same
   direction**: BOS wins (documented choice in `EntryEngine.mqh`, not
   specified by the Rulebook).
5. **Restart recovery** (`PositionManager.mqh`): the structural anchor (which
   exact HL/LH is protecting an existing trade) cannot be reconstructed from
   broker data alone after a terminal restart. It's re-seeded as "unknown"
   and picked up fresh on the next confirmed swing — this never loosens
   protection, but means a restarted EA won't structurally trail an
   in-flight trade until a new HL/LH forms. This is disclosed in code
   comments and in the trade journal (signal_id=0 marks a recovered trade).

## Files

See the tree above. `V20.mq5` is the only file MetaEditor compiles directly;
everything else is pulled in via `#include`.
