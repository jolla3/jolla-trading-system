# V20 Phase 5E + 5F Completion Report

**Version identity:** V20 20.25  
**COMPILATION NOT VERIFIED**

---

## A. SOURCE AUDIT (what already existed)

| Component | Status |
|-----------|--------|
| TradeThesis struct | Present (5C) — extended 5E |
| ThesisCoordinator | Present — vehicle vs contributor |
| STALE_SETUP_GEOMETRY | Present 5D — wired to ThesisCoordinator_ValidateGeometry |
| Continuous research | HistoricalResearchLive + OnTick |
| ATR TR-SMA + DATA_UNAVAILABLE | Present 5C |
| Trail class / position stage | Present 5C |
| UNEXECUTABLE risk path | Present — renamed UNEXECUTABLE_RISK_SIZE |
| RejectionEngine | Present (used by coordinator) |

## B. PHASE 5E CHANGES

| File | Why |
|------|-----|
| `Core/V20Types.mqh` | progression_state, geometry_valid, ready_for_gates, geometry_reason, setup age |
| `Signals/ThesisCoordinator.mqh` | Progression labels from evidence; `ThesisCoordinator_ValidateGeometry` |
| `Signals/EntryEngine.mqh` | Geometry via coordinator; LIVE_ENTRY; UNEXECUTABLE_RISK_SIZE |

## C. PHASE 5F CHANGES

| File | Why |
|------|-----|
| `Research/HistoricalResearchLive.mqh` | HIST_SETUP, HIST_OUTCOME transitions, combination counters, sample-size note |

## D. TRADE THESIS MODEL

```text
TradeThesis {
  strategy, direction, event_id, entry_reason
  liquidity_source/level, htf_context, structure_event
  displacement, fvg, ob, rejection, zone
  expected_leg, targets, invalidation, initial_R
  why_market/direction/level/now, what_invalidates
  completeness, vehicle_structural
  progression_state, geometry_valid, ready_for_gates
  geometry_reason, setup_created_time, setup_age_bars
}
```

Progression labels (descriptive, from evidence):
`LIQUIDITY_EVENT → STRUCTURE_CONFIRMED → DISPLACEMENT_CONFIRMED → ZONE_FORMED → REJECTION_DETECTED → GEOMETRY_VALIDATED | REJECTED`

## E. MODULE RESPONSIBILITIES

| Module | Job |
|--------|-----|
| HTFContext | Directional environment |
| Liquidity / Sweep | Observable raid/reclaim — **vehicle**, not auto-entry |
| BOS / Structure | Structural break — **vehicle** |
| FVG / OB | Zone evidence — **contributors** |
| Rejection | Zone reaction evidence |
| Momentum / Normal | Contributors only when structural vehicle required |
| ThesisCoordinator | Assemble evidence; geometry validate |
| EntryEngine | Gates + risk + execution path |
| ResearchLive | Event/setup/outcome — **no orders** |

## F. ENTRY FLOW

```text
Closed bar → Structure/HTF/Detect → ThesisCoordinator_Assemble
→ Quality/HTF/structural gates → SL from vehicle anchor
→ ThesisCoordinator_ValidateGeometry (current price)
→ RiskEngine SL distance → CalculateLots
→ Governor / AP → ExecutionEngine → LIVE_ENTRY
```

## G. STALE SETUP

Wrong-side SL → `STALE_SETUP_GEOMETRY` / progression `REJECTED`. **No SL repair.**

## H. RISK EXECUTABILITY

Min lot > budget → `UNEXECUTABLE_RISK_SIZE`. Never force 0.01.

## I. POSITION LIFECYCLE

Existing `ENUM_POSITION_STAGE` + `ENUM_TRAIL_CLASS` retained. Trail params **not** changed.

## J. CONTINUOUS RESEARCH

`OnTick` after `IsNewBar` → `HistoricalResearchLive_OnClosedBar` (cursor by bar_time).

## K. HISTORICAL ANALYTICS

```text
HIST_LIVE / HIST_SETUP / HIST_OUTCOME / HIST_LIVE_ANALYTICS
SWEEP, SWEEP+FVG, SWEEP+OB, SWEEP+FVG+OB, SWEEP+REJ
avg MFE_R/MAE_R, path counts, INSUFFICIENT_SAMPLE if n<10
EVENT_R ≠ TRADE_R
```

## L. ANTI-LOOKAHEAD

Setup/event ≤ T; outcomes use bars after T only; live path never reads MFE/MAE.

## M. LIVE/RESEARCH PARITY

Shared: symbol, TF, closed bar, ATR period, D1 50% concept.  
Separate: live SweepEngine vs Hist DetectAtShift (documented).

## N. COMPILATION

```text
COMPILATION NOT VERIFIED
```

## O. REMAINING GAPS

1. Full rejection-required entry still optional (rejection is evidence, not hard gate)
2. Live/hist detector bit-equality unproven
3. BOS combination analytics in hist path still sweep-family oriented
4. Fib interaction stats thin
5. Operator must recompile

## P. NEXT STEP

Measure continuous logs: stale rate, executable rate, combination MFE with n≥30 before any gate/parameter change.

## Cases A–E (forensic)

| Case | Expected in source |
|------|---------------------|
| A ATR recovery | TR-SMA + ATR_STATE present |
| B BUY SL ≥ price | STALE_SETUP_GEOMETRY |
| C Sweep+HTF+quality but stale anchor | Invalidate, no repair |
| D Valid thesis, size fail | UNEXECUTABLE_RISK_SIZE |
| E Valid executable | Full risk/gov/AP/Final-SL-first path |

