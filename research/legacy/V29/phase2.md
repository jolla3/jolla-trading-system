# V20 Phase 2 — Multi-Timeframe Trade Lifecycle Measurement

**Status:** Measurement only  
**Historical dataset:** `artifacts/V20.0trail logs .txt`  
*(Requested name `V20.0trail logs (20260922-004124).txt` was not present in artifacts; this file is the HISTORICAL BASELINE used in Phase 1 and here.)*  
**Live funded account:** not merged (LIVE BASELINE remains separate)  
**Code/config:** not modified

Evidence labels: **OBSERVED** | **DIRECTLY CALCULATED** | **INFERRED** | **UNKNOWN** | **FUTURE HYPOTHESIS**

---

## 1. Executive Summary

On the historical XAUUSD sample (12 closed trades, chart tag **M1**):

1. Every entry is a **SWEEP BUY** under **D1 HTF bias LONG** with targets at daily MID50 / PDH (**OBSERVED**).
2. Trade lifetimes are **~1s–~108s** (**DIRECTLY CALCULATED**).
3. **0/12** post-entry confirms; **0** structural trail modifications (**OBSERVED**).
4. During each trade window, log events for that symbol are **only M1** — no concurrent M5/M15/H1 structure progression is logged (**OBSERVED**).
5. Thesis invalidation in the EA is the **entry structural SL** (often equal to logged `invalidation=`). **QL exits leave that level unhit** while still stopping the trade (**DIRECTLY CALCULATED**).
6. Classification under the Phase 2 research definition: **10× B**, **1× A**, **1× C**. All **4 QL** trades are **QL-B** (HTF D1 directional context not shown invalid; entry invalidation price not crossed in last logged market).

**Central answer (evidence-bound):**  
For this sample, M1 management often **ends the position while the D1 directional thesis and the trade’s own invalidation price are still intact**. That is **not** proof that a longer hold would have been profitable (**UNKNOWN** / not claimed). It is proof of a **timeframe / management-layer disconnect** relative to the D1 targets written at open (**INFERRED** from OBSERVED distances to target_1).

---

## 2. Dataset

| Item | Value |
|------|--------|
| Log | HISTORICAL BASELINE `V20.0trail logs .txt` |
| XAUUSD closes | 12 |
| Execution TF tag on closes | M1 |
| D1 context in log | `[HTF] D1_CONTEXT` PDH/PDL/MID50/bias |
| Live account | excluded |

**Limitation:** No independent M15/H1 OHLC reconstruction in the log. Higher-TF “structure state” beyond D1 bias/levels is largely **UNKNOWN**.

---

## 3. XAUUSD Trade Reconstruction

All 12 trades (**OBSERVED**):

| Ticket | Entry t | Exit t | Dur s | Dir | Strat | Score | Entry | Inv/SL | Exit reason | Final R | Net |
|--------|---------|--------|------:|-----|-------|------:|------:|-------:|-------------|--------:|----:|
| 131212268 | 15:39:00 | 15:40:09 | 69.2 | BUY | SWEEP | 83 | 4354.27 | 4350.21 | EXIT_SL | +0.65 | +13574 |
| 131219966 | 16:04:01 | 16:04:30 | 29.4 | BUY | SWEEP | 85 | 4357.61 | 4354.14 | EXIT_QUICK_LOSS | −0.29 | −5898 |
| 131228568 | 16:31:00 | 16:31:24 | 23.9 | BUY | SWEEP | 72 | 4361.00 | 4359.09 | EXIT_SL | +0.68 | +15872 |
| 131232148 | 16:37:00 | 16:37:51 | 50.4 | BUY | SWEEP | 86 | 4355.81 | 4352.11 | EXIT_QUICK_LOSS | −0.21 | −4445 |
| 131261162 | 17:44:00 | 17:44:30 | 30.5 | BUY | SWEEP | 81 | 4335.22 | 4333.05 | EXIT_QUICK_LOSS | −0.46 | −10130 |
| 131271269 | 18:16:00 | 18:16:11 | 11.3 | BUY | SWEEP | 75 | 4349.23 | 4348.07 | EXIT_SL | +0.20 | +2443 |
| 131272060 | 18:19:00 | 18:20:49 | 108.1 | BUY | SWEEP | 68 | 4350.69 | 4346.87 | EXIT_QUICK_LOSS | −0.22 | −4624 |
| 131280525 | 18:44:00 | 18:44:25 | 24.9 | BUY | SWEEP | 84 | 4348.60 | 4347.37 | EXIT_SL | +0.40 | +8822 |
| 131283030 | 18:54:00 | 18:54:13 | 13.2 | BUY | SWEEP | 63 | 4348.02 | 4346.87 | EXIT_SL | +0.43 | +20309 |
| 131283628 | 18:56:00 | 18:57:01 | 60.8 | BUY | SWEEP | 85 | 4349.06 | 4346.86 | EXIT_MARKET_FLIP | +0.15 | +3150 |
| 131319166 | 21:29:00 | 21:29:23 | 23.1 | BUY | SWEEP | 86 | 4350.57 | 4349.25 | EXIT_SL | +0.18 | +3761 |
| 131324268 | 21:57:00 | 21:57:01 | 1.1 | BUY | SWEEP | 84 | 4348.39 | 4347.76 | EXIT_SL | −1.00 | −17706 |

Shared thesis fields (**OBSERVED** on lifecycle open):  
`htf_bias=LONG`, `trigger=SWEEP_PDL_OR_LTF_LOW`, `target_1=4366.83` (MID50), `target_2=4399.31` (PDH), expected leg toward daily 50 then PDH.

---

## 4. Entry Context

| Field | Result | Label |
|-------|--------|-------|
| Execution TF | M1 (chart tag) | OBSERVED |
| Strategy | SWEEP 12/12 | OBSERVED |
| HTF bias at open | LONG 12/12 | OBSERVED |
| HTF reason | BELOW_DAILY_50PCT (where logged) | OBSERVED |
| D1 levels | PDH 4399.31, PDL 4334.34, MID 4366.83 (session context) | OBSERVED |
| Invalidation | = initial SL (sweep extreme / signal structure) | OBSERVED |
| Distance entry→target_1 | typically ~9–32 points | DIRECTLY CALCULATED |
| Initial risk distance | 0.63–4.06 points | OBSERVED |
| FVG at entry | not required; no FVG CREATED lines in XAU sample | OBSERVED |
| OB at entry | OB CREATED exists in log (21 XAU); not entry gate | OBSERVED |
| Quality score | 63–86 | OBSERVED |
| ATR at entry | in lifecycle state lines (e.g. ATR≈2.89 early sample) | OBSERVED where present |
| ContextTF (InpContextTimeframe=H4) | soft filter in config; not the D1 engine | SOURCE + OBSERVED |

---

## 5. M1 State

**OBSERVED:** Sweep trigger, M1 lifecycle states, Hybrid trail when R≥0.35, QL, flip, WAITING_POST_ENTRY_STRUCTURE.  
**OBSERVED:** post_entry_confirmed=N throughout.  
**UNKNOWN:** full M1 swing map beyond what StructureEngine would compute (not fully dumped per bar).

---

## 6. M5 State

**OBSERVED:** Some reject/HTF lines on M5 charts exist in the log file overall.  
**OBSERVED:** **Zero** concurrent M5 events inside any of the 12 XAUUSD open→close windows for symbol XAUUSD.  
**Conclusion for trade windows:** M5 structural progression during the trade = **UNKNOWN** (not logged for the open position’s lifetime).

---

## 7. M15 State

Same as M5 for trade windows: **no concurrent M15 events** during the 12 trades (**OBSERVED**).  
M15 thesis at exit = **UNKNOWN** as an independent structural series.  
Only **D1-derived** thesis fields are continuous across the sample.

---

## 8. H1 State

**UNKNOWN** for trade windows (no H1 event stream during open trades).  
`InpContextTimeframe=PERIOD_H4` is a **secondary soft context**, not H1 structure ownership (**SOURCE**).

---

## 9. Daily Context

| Item | Value | Label |
|------|-------|-------|
| Engine | HTFContextEngine PERIOD_D1 | SOURCE |
| Sample bias | LONG (price vs MID50) | OBSERVED |
| Targets on every open | MID50 / PDH | OBSERVED |
| Equilibrium | N in sampled D1_CONTEXT lines | OBSERVED |
| Change during ~1–108s trades | D1 levels static; bias not re-logged every second | INFERRED / mostly UNKNOWN for intra-trade bias flips |

**Measurement definition note:** D1 directional context is the only robust higher-TF thesis layer in both source and log.

---

## 10. Thesis Survival (research classification only)

**Definition used (measurement, not product code):**

```text
THESIS potentially survives after entry when:
  (1) D1 directional bias fields written at open are not contradicted by logged HTF invalidation, AND
  (2) price has not violated the trade invalidation level (initial SL / logged invalidation), AND
  (3) no explicit logged thesis INVALIDATED lifecycle
```

If M15/H1 structure cannot be seen → do **not** invent survival; rely only on (1)–(3).

| Ticket | Inv violated (last market vs inv) | D1 bias at open | Thesis survival | Class |
|--------|-----------------------------------|-----------------|-----------------|-------|
| 131212268 | N | LONG | SURVIVES (profit exit) | B |
| 131219966 | N | LONG | SURVIVES at QL | B / QL-B |
| 131228568 | N | LONG | SURVIVES (profit exit) | B |
| 131232148 | N | LONG | SURVIVES at QL | B / QL-B |
| 131261162 | N | LONG | SURVIVES at QL | B / QL-B |
| 131271269 | N | LONG | SURVIVES (profit exit) | B |
| 131272060 | N | LONG | SURVIVES at QL | B / QL-B |
| 131280525 | N | LONG | SURVIVES (profit exit) | B |
| 131283030 | N | LONG | SURVIVES (profit exit) | B |
| 131283628 | N | LONG | UNKNOWN (flip; D1 not revalidated) | C |
| 131319166 | N | LONG | SURVIVES (profit exit) | B |
| 131324268 | A path: EXIT_SL R=−1.0 | LONG | FAIL (initial SL path) | A |

**DIRECTLY CALCULATED:** 10 B, 1 A, 1 C.

---

## 11. QL Analysis

| Ticket | Dur s | Final R | Max R | Inv hit? | ≥0.20R | ≥0.35R | Hybrid | Post-entry | QL class |
|--------|------:|--------:|------:|----------|--------|--------|--------|------------|----------|
| 131219966 | 29.4 | −0.29 | −0.13 | N | N | N | 0 | N | **QL-B** |
| 131232148 | 50.4 | −0.21 | 0.16 | N | N* | N | 0 | N | **QL-B** |
| 131261162 | 30.5 | −0.46 | −0.17 | N | N | N | 0 | N | **QL-B** |
| 131272060 | 108.1 | −0.22 | 0.17 | N | N* | N | 0 | N | **QL-B** |

\*Phase 1 ticket-scoped max R sometimes ≥0.20; Phase 2 lifecycle-state max may differ slightly by which lines parse — both show **no ≥0.35R** before these QL exits (**OBSERVED/DIRECTLY CALCULATED**).

**QL-B for all four:** higher-TF **D1 bias LONG** at entry; **invalidation price not crossed** on last lifecycle market; exit is **management (QL)**, not initial-SL thesis death.

Do **not** conclude QL should be removed (**constraint**).

---

## 12. Structural Progression

Why POST_ENTRY_CONFIRM = 0 and structural mods = 0?

| Hypothesis | Support |
|------------|---------|
| 1. No post-entry HL/LH satisfied confirmation conditions before exit | **INFERRED** (exits often &lt; 2 min on M1; swing right-bars need closed bars) |
| 2. Event occurred but not logged | **UNKNOWN** (no positive confirm lines exist at all) |
| 3. Confirmation impossible because exit too early | **STRONGLY SUPPORTED / INFERRED** from durations vs M1 swing confirmation lag |
| 4. Candidate existed but no SL improve | Not evidenced for STRUCTURAL (no structural candidates logged as modified) |
| 5. Other | ENTRY_EST path blocked by design when require post-entry | SOURCE |

**OBSERVED:** Wait-post logs can be large on winners **and** some QL trades without ever flipping post_entry_confirmed.

---

## 13. ATR / Hybrid

Phase 1 XAUUSD counts remain valid:

- Blocked mostly for R &lt; 0.35  
- Candidates and HYBRID modifications when R ≥ ~0.35  
- **Not** broken; structural layer is the under-observed one  

**No contradiction** of Phase 1 (**OBSERVED**).

---

## 14. M1 vs Higher-TF Comparison

| Layer | During trade | At exit |
|-------|--------------|---------|
| M1 management | Active (QL, Hybrid, flip, SL) | Decides exit |
| D1 thesis levels | Static targets ~10–30 pts away | Usually not reached |
| M15/H1 structure stream | **Absent in log windows** | UNKNOWN |
| Entry invalidation | Tight (0.6–4.0 pts) | Hit only on A-class −1R |

**INFERRED architectural mismatch:** D1 **targets** imply multi-hour potential; M1 **risk box + QL** operate on sub-2-minute horizon.

---

## 15. Architecture Timeframe Table

| Component | Current timeframe | Evidence | Confidence |
|-----------|-------------------|----------|------------|
| Entry signal | **Execution TF** (chart; sample M1) | EntryEngine + CandleEngine `g_exec_tf` | High |
| HTF context (bias/levels) | **D1** | HTFContextEngine Copy* PERIOD_D1 | High |
| Soft context filter | **H4** (`InpContextTimeframe`) | V20Config / MarketData_Init | High |
| Structure swings | **Execution TF** | StructureEngine on exec bars | High |
| Liquidity / Sweep | **Execution TF** | SweepEngine / LiquidityLevels | High |
| FVG | **Execution TF** | FVGEngine + PeriodSeconds(g_exec_tf) | High |
| OB | **Execution TF** | OrderBlockEngine | High |
| Post-entry structure | **Execution TF** swings after open_time | TrailingEngine_EvaluatePostEntryStructure | High |
| ATR/Hybrid | Tick + ATR on exec series | TrailingEngine_Manage | High |
| Exit (QL/flip/SL) | Tick / exec | ExitEngine + broker SL | High |

---

## 16. Architectural Gap

**Precise break in the intended chain:**

```text
D1 CONTEXT (bias + targets)     ← present at open
        ↓
EXEC-TF SWEEP ENTRY + tight invalidation
        ↓
POST-ENTRY STRUCTURAL PROGRESSION ON EXEC TF
        ✕  breaks here (0 confirms; trade often already closed)
        ↓
STRUCTURAL PROTECTION
        ✕  never arms
        ↓
THESIS COMPLETION (target_1 / target_2)
        ✕  not driving exits in sample
```

Hybrid can still trail on R without post-entry. QL can exit **without** invalidation breach.

**Question A candidates with evidence:**

| Candidate | Evidence |
|-----------|----------|
| Entry quality | Mixed scores 63–86; all Sweep; not isolated as sole cause |
| Management timing | **Strong** — sub-minute to ~2 min exits |
| Timeframe mismatch | **Strong** — D1 targets vs M1 risk/QL horizon |
| Missing post-entry state | **Strong** — 0 confirms |
| Missing zone rejection measurement | Source: no formal rejection; **log gap** |
| Insufficient logging | **Strong** for M5/M15/H1 during trades |
| Combination | **Best description** of the gap |
| Unknown | Expectancy impact of fixing any single item |

**Question B:** Clear HTF→entry→post-entry→protection→exit relationship? **No.** D1 is a **gate + label**; management is **exec-TF + R/QL**.

**Question C — smallest next measurement:**  
Instrument (log-only) **exec-TF swing confirm age vs trade age** and/or **explicit D1 bias re-snapshot at exit** — still measurement, still no strategy change.  
Even better: run the **same build on M15 chart** as a separate HISTORICAL BASELINE_M15 to measure post-entry confirm rate (no code change).

---

## 17. Unknowns

- True M15/H1 structure validity at each exit  
- Whether holding past QL would reach target_1  
- Live vs historical divergence  
- Whether H4 soft filter affected these 12 opens  

---

## 18. Future Hypotheses (not validated)

- Aligning management TF with setup TF would raise post-entry confirm rates.  
- Formal rejection/zone stages would change entry set.  
- QL may be correct risk control even when D1 bias remains LONG.

---

## 19. Recommended Next Measurement

**Smallest uncertainty reducer (no code required first):**

1. Capture a **new HISTORICAL BASELINE** with V20 attached on **XAUUSD M15** (same build, same parameters) and re-run Phase 1/2 tables.  
2. If code measurement is later authorized: **log-only** `D1_CONTEXT` + swing-age snapshot **at exit** (no behavior change).

Do **not** implement OB+FVG, rejection, or QL changes in that step.

---

## 20. Modification Statement

```text
Source code modified:        NO
Configuration modified:      NO
Trading logic modified:      NO
PRD.md modified:             NO
architecture.md updated:     YES (PHASE 2 section)
phase2.md created:           YES
Live V20 modified:           NO
ZIP created:                 NO
```
