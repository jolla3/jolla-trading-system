# V20 Phase 5A — Historical Research Engine Report

**Version:** 20.25 codebase + Phase 5/5A research modules  
**Live trading / risk / execution:** not modified for strategy  
**Compilation:** **NOT VERIFIED** in this environment  

---

## A. Current V20 research architecture

```text
Live path (unchanged):
  Structure/BOS/Sweep/FVG/OB → Quality → Entry → Risk → Execution → Trail

Research path (optional, default OFF):
  HistoricalEventAssembler (shift-based, ≤ T)
       → HistoricalMarketEvent
       → HistoricalOutcomeAnalyzer (> T only)
       → HIST_* logs + optional V20HIST_ drawings
```

Inputs (default **false**): `InpHistoricalResearchScan`, `InpShowHistoricalResearch`.

---

## B. What the historical engine currently knows

From source + prior scan log lines:

- Exec-TF swing liquidity (confirmed L/R bars) and PDH/PDL sweeps  
- Pierce + close reclaim sweep  
- Displacement via body/ATR + **bucket labels**  
- D1 HTF bias / MID premium-discount proxy  
- Session tag (server-hour approximation)  
- Tick volume at T if `iVolume` available  
- Hypothetical entry = close(T), invalidation = sweep extreme  
- Forward MFE/MAE/R, time to 0.5/1/2R, path labels  
- Structured logs: `HIST_STATE`, `HIST_SWEEP`, `HIST_DISPLACEMENT`, `HIST_ENTRY`, `HIST_OUTCOME`  

---

## C. What it cannot currently know

- Full FVG lifecycle (return/reject/confirm) as research objects  
- Full OB lifecycle + OB↔FVG confluence stats  
- Structural Fibonacci with reproducible anchors  
- True Volume Profile (POC/VAH/VAL)  
- Equal H/L book as first-class objects  
- Multi-TF stack beyond D1 context + exec TF event  
- Live↔hist detector equivalence proof  
- Strategy edge (not claimed)  

---

## D–N. Gold statistics (from existing trail HIST_* lines)

**Source:** prior `InpHistoricalResearchScan` run embedded in trail log — **implementation sample**, not OOS proof.

| Metric | Value |
|--------|------:|
| HIST_EVENT lines | 107 |
| HIST_OUTCOME lines | 85 |
| Status OK / UNCONFIRMED | 85 / 22 |
| Sweep BUY / SELL | 67 / 40 |
| Tags SWING_LOW / SWING_HIGH / PDL | 42 / 40 / 25 |
| Path CONTINUATION | 27 |
| Path REVERSAL_OR_FAIL | 41 |
| Path MIXED | 17 |
| mfe_R mean / median (n=85) | 1.83 / 1.02 |

**FVG / OB / Fib / Rejection / confluence stats:** **N/A — not implemented in hist engine yet.**

**Interpretation limit:** Sample is small, single scan window, detector ≠ live SweepEngine/BOSEngine. Paths can show large MAE even when labeled CONTINUATION (see id=1 mfe_R=1.98 mae_R=6.42) — path taxonomy improved in 5A for future scans.

---

## O. Multi-timeframe findings

- Research events use **chart Period()** as event TF.  
- Context uses **D1** PDH/PDL/MID only.  
- H4/H1/M5 relationships **not measured**.  

---

## P. Visualization status

- `V20HIST_*`: level HLINE, invalidation HLINE, arrow at event  
- Not drawn: FVG boxes, OB, Fib, session boxes, MFE path  
- Drawing consumes event state only  

---

## Q. Trend-line source determination

**OBSERVED:** No `OBJ_TREND` / trend-line creation in V20 source tree.  
Visible chart trend lines are **external/manual/other indicator**, not V20.

---

## R. Lookahead / repainting audit

| Component | Rule |
|-----------|------|
| Hist swings | Confirmed only if right-side bars ≤ T (pivot confirm index ≥ event shift) |
| Outcomes | Only shifts younger than event |
| Live StructureEngine | Uses closed bar Confirm — separate implementation |
| Risk | Future bars must never set `status` / sweep flags |

**STOP** if any future classification depends on T+k for event existence.

---

## S. Historical vs live detector differences

| Aspect | Live | Historical research |
|--------|------|---------------------|
| Sweep | LiquidityLevels state machine + age/consume | Stateless pierce+reclaim at shift s |
| BOS | BOSEngine_Detect on bar 1 | Not primary in first slice |
| Swings | StructureEngine history | Independent Hist_IsSwing* |
| Entry | Quality + gates + risk | Hyp entry only; **no OrderSend** |

**Contract:** Option B for now — separate detectors; do not claim equivalence without cross-check suite (Phase 6).

---

## T. Gold current-trading forensic explanation

Live XAUUSD “not trading” is often **software/economics**, not absence of sweeps:

1. `NO_LTF_STRUCTURAL_TRIGGER` when NORMAL/MOMENTUM win SelectBest4  
2. `RISK CHECK REJECT` on ~1500 account: min lot risk >> allowed risk money  
3. Spread / quality / HTF equilibrium gates  
4. Hist engine can show sweeps existed while live still rejects — **market event ≠ live permission**

---

## U. What remains unproven

- Any expectancy of SWEEP+DISPLACE as a trade  
- Value of FVG/OB/Fib confluence  
- Best displacement bucket  
- Session edge  
- M1 execution after M15 setup  

---

## V. Recommended Phase 6 architecture

1. Shared pure functions for swing/sweep geometry used by both live and hist (Option A path).  
2. FVG + OB **historical lifecycle** modules (research only).  
3. Analytics aggregator with sample-size guards + dev/val/OOS splits.  
4. Only then: thesis pipeline design — still no risk weakening.

---

## Phase 5A implementation this turn

| Item | Status |
|------|--------|
| 5A.1 Audit | Done |
| Enrich event state (session, volume, PD, buckets, hyp entry) | Done |
| Richer outcome paths | Done |
| Structured HIST_* logs | Done |
| FVG/OB/Fib/VP/Rejection full | **Not implemented** (next slices) |
| Live risk/entry | **Unchanged** |

```text
FILES MODIFIED:
  Research/HistoricalEventTypes.mqh
  Research/HistoricalOutcomeAnalyzer.mqh
  Research/HistoricalEventAssembler.mqh
  phase5a.md (created)

RISK CHANGED: NO
ENTRY LOGIC CHANGED: NO
EXECUTION CHANGED: NO
COMPILATION NOT VERIFIED
```

**Operator:** Recompile; optional `InpHistoricalResearchScan=true` on XAUUSD M15 to regenerate HIST_* with new fields. Compare drawings to levels. Do not enable on funded account for “more trades” — research still places **zero** orders.
