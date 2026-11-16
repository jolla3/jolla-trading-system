# V20 Phase 5D — Continuous Research + Live Entry Integrity

**Version:** V20 20.25 (identity unchanged)  
**COMPILATION NOT VERIFIED** — compile in MetaEditor

---

## A. Source changes

| File | Action |
|------|--------|
| `Research/HistoricalResearchLive.mqh` | **Created** — continuous closed-bar research |
| `Config/V20Config.mqh` | `InpHistoricalResearchContinuous` (default **true**) |
| `V20.mq5` | Cursor reset on init; `HistoricalResearchLive_OnClosedBar` on each new closed bar |
| `Signals/EntryEngine.mqh` | `STALE_SETUP_GEOMETRY` vs `INVALID_SL`; `UNEXECUTABLE_RISK`; `LIVE_ENTRY` log |
| `Diagnostics/FunnelStats.mqh` | `g_stat_rej_stale_setup` |

## B. Continuous research architecture

```text
OnInit
  optional InpHistoricalResearchScan backfill
  HistLive_ResetCursor()

OnTick (after CandleEngine_IsNewBar)
  structure / HTF / detect / TryEnter
  HistoricalResearchLive_OnClosedBar(Symbol, Period)
      cursor = iTime(shift=1)  — process once per bar
      HistLive_UpdateOutcomes (bars AFTER event T only)
      DetectAtShift(1) → Setup (FVG/OB/Fib/rejection ≤ T)
      ring-buffer track (max 32)
      HIST_LIVE + periodic HIST_LIVE_ANALYTICS
```

- Full `HistoricalEventAssembler_Scan` = **backfill only**
- Research **never** calls OrderSend

## C. Live-entry geometry

**Root cause:** Structural SL from sweep/BOS anchor; price already past invalidation → BUY SL ≥ Bid (or SELL SL ≤ Ask).

**Handling:**
1. Side check **before** broker distance validation  
2. Wrong side → `STALE_SETUP_GEOMETRY` (STRATEGY) — **no SL repair**  
3. Side OK but fails distance/floor → `INVALID_SL` (BROKER_OR_DISTANCE)

```text
[LIVE_SETUP_INVALIDATED] reason=STALE_SETUP_GEOMETRY | anchor=... | candidate_sl=... | trigger_price=...
REJECTED: STALE_SETUP_GEOMETRY
```

## D. Risk / execution preserved

Unchanged: risk %, AP, Governor, QL, trail activation, BE, HTF/structural/quality gates, Final-SL-first, FIX 1/2A/2B-1, ATR 5C contract.  
Min-lot over budget → `UNEXECUTABLE_RISK` (not forced 0.01).

## E. Research / live parity

| Shared | Separate |
|--------|----------|
| Symbol, TF, closed-bar | Live SweepEngine vs Hist DetectAtShift |
| ATR period | Live score/thesis path |
| D1 50% concept | Outcome MFE/MAE (research only) |

## F. Compilation

```text
COMPILATION NOT VERIFIED
```

## G. Operator test matrix

| Test | Expected |
|------|----------|
| Attach, wait 2+ closed bars | `HIST_LIVE` or silent cursor advance **without** reattach |
| Stale BUY SL | `STALE_SETUP_GEOMETRY` |
| Valid SL + risk | can reach `LIVE_ENTRY` / OrderSend path |
| Research continuous | no research-origin orders |
| ATR fail | `DATA_UNAVAILABLE` not VOLATILITY |

## H. Remaining blockers

1. Live↔hist detector full equivalence unproven  
2. Full return→rejection→entry thesis pipeline still incomplete  
3. Small equity economics (`UNEXECUTABLE_RISK`) expected on ~1500 accounts with wide SL  
4. Must **recompile and reattach** for Phase 5D code to run  

## I. Phase 5E recommendation

Measure `STALE_SETUP` rate vs fresh executable rate from continuous logs; optional **sweep age / geometry freshness** gate (invalidate early, still no SL flip).

## Inputs

```text
InpHistoricalResearchScan         = false  // init backfill
InpHistoricalResearchContinuous   = true   // each closed bar
InpShowHistoricalResearch         = false/true  // optional drawings
```
