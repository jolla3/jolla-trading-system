# V20 Architecture (Phase 0 Forensic Baseline)

**Authority order:** Runtime logs → Source → Config → README → Proposed design → Hypothesis  
**Code baseline:** `/home/workdir/artifacts/V20` (aligned with V20.25 management + V20.24 HTF thesis)  
**This document does not authorize code changes.**

---

## 1. System overview

V20 is an MQL5 EA orchestrated by `V20.mq5`. Strategy logic lives in modules under `Market/`, `Signals/`, `Risk/`, `Trading/`, `Filters/`, `Diagnostics/`, with shared types in `Core/` and inputs in `Config/V20Config.mqh`.

**Orchestration model:**

- **Every tick:** position sync, Quick Loss, optional target check, trailing management  
- **New closed bar (execution TF):** structure, HTF update, BOS/Sweep/SMC detect, post-entry structure eval, flip/thesis checks, entry attempt if flat  

Single open position per symbol/magic (invariant checked).

---

## 2. Module map

| Layer | Path | Responsibility |
|-------|------|----------------|
| Orchestration | `V20.mq5` | OnInit/OnTick/OnTradeTransaction/OnDeinit |
| Config | `Config/V20Config.mqh` | All `input` parameters |
| Core | `Core/V20Types.mqh`, `V20Enums.mqh`, `V20Constants.mqh`, `V20SMCTypes.mqh` | Structs, enums, defaults |
| Market data | `Market/MarketData.mqh` | Symbol economics, ATR, Bid/Ask, stops/freeze |
| Candles | `Market/CandleEngine.mqh`, `CandleQuality.mqh` | OHLC access, new-bar, quality metrics |
| Structure | `Market/StructureEngine.mqh` | Swings, market state |
| HTF | `Market/HTFContextEngine.mqh` | Previous D1 H/L/50%, bias, equilibrium |
| Liquidity | `Market/LiquidityLevels.mqh`, `SessionLiquidity.mqh` | Swing liquidity, session ranges |
| Regime | `Market/VolRegime.mqh` | Volatility regime helpers |
| BOS | `Signals/BOSEngine.mqh` | Break of structure detection |
| Sweep | `Signals/SweepEngine.mqh` | Liquidity sweep setups |
| Normal / Momentum | `Signals/NormalSignalEngine.mqh`, `MomentumEngine.mqh` | Non-event candidates |
| FVG | `Signals/FVGEngine.mqh` | Three-candle imbalance zones |
| OB | `Signals/OrderBlockEngine.mqh` | Last opposing candle before break |
| SD / Breakout | `SupplyDemandEngine.mqh`, `BreakoutEngine.mqh` | Additional SMC zones |
| Confluence | `Signals/SMCConfluence.mqh` | Score **bonuses** from zones |
| Quality | `Signals/QualityEngine.mqh` | Candidate scoring + selection |
| Entry | `Signals/EntryEngine.mqh` | Gates, SL assembly, size, submit |
| Risk | `Risk/RiskEngine.mqh` | Initial SL helpers, ValidateSL, lots, entry safety floor |
| AP | `Risk/AccountProtection.mqh` | Daily/DD/streak/cooldown + session identity |
| Governor | `Risk/AccountRiskGovernor.mqh` | Aggregate/same-symbol risk reservation |
| Execution | `Trading/ExecutionEngine.mqh` | OrderSend, geometry telemetry, adverse slip classify |
| Position | `Trading/PositionManager.mqh` | `g_position`, persistence, recovery |
| Trail | `Trading/TrailingEngine.mqh` | Post-entry confirm, structural/hybrid trail, BE |
| Exit | `Trading/ExitEngine.mqh` | QL, flip, thesis exit, optional target |
| Flip | `Trading/FlipEngine.mqh` | Market structure flip detection |
| Filters | `Filters/*` | Session, spread, volatility |
| Diagnostics | `Diagnostics/*` | Journal, funnel, logger, visuals |

---

## 3. Dependency map (simplified)

```text
V20.mq5
  ├── EntryEngine
  │     ├── BOSEngine, SweepEngine, Normal, Momentum, Quality, SMC
  │     ├── HTFContextEngine, MarketData, Candle*
  │     ├── RiskEngine, AccountProtection, AccountRiskGovernor
  │     ├── ExecutionEngine, PositionManager, TradeJournal
  │     └── Filters
  ├── TrailingEngine → PositionManager, StructureEngine, RiskEngine
  ├── ExitEngine → PositionManager, FlipEngine
  └── AccountProtection / Governor lifecycle
```

**Tight coupling:** EntryEngine is a hub (many includes). QualityEngine depends on candidate producers. Trailing depends on StructureEngine swing API and `g_position` thesis fields.

**Should stay independent:** AP identity/persistence, Governor reservation ledger, ExecutionEngine slip classification, RiskEngine ValidateSL / Final-SL-first path.

---

## 4. Event / tick lifecycle

```text
OnTick
  1. PositionManager sync / invariant
  2. If position open:
       - Quick Loss (tick)
       - Optional target_1 (tick)
       - TrailingEngine_Manage (tick)  // includes EvaluatePostEntryStructure
  3. If NOT new closed bar → return
  4. StructureEngine_OnNewBar
  5. HTFContextEngine_Update
  6. EntryEngine_DetectSetupsThisBar (BOS/Sweep/SMC update)
  7. If position open:
       - EvaluatePostEntryStructure
       - RefreshAnchor
       - CheckFlip / CheckThesis
  8. If flat → EntryEngine_TryEnter
```

**FACT:** Structure and entry decisions are gated on `CandleEngine_IsNewBar()` (closed bar). Trailing and QL run intra-bar.

---

## 5. Data flows

### 5.1 Market context

- Execution TF = chart period (`g_exec_tf`)
- HTF daily: `CopyHigh/Low/Close` PERIOD_D1 shifts 0/1 → PDH, PDL, MID50, bias, equilibrium band (`InpDailyEquilibriumPct`)
- Optional Model B breakout bias (`InpUseDailyBreakoutBias`, default false)

### 5.2 Structure flow

- Swings confirmed with left/right bars (defaults 3/3) on **closed** series
- Market state BULLISH/BEARISH/NEUTRAL/TRANSITION from swing classification
- BOS: break of level + body/buffer rules on closed candle
- Sweep: penetration of liquidity level within age window

### 5.3 Signal / candidate flow

```text
Detect BOS/Sweep events (unconditional on new bar)
→ Score BOS / Sweep / Normal / Momentum independently
→ SelectBest
→ Path-aware quality floor
→ HTF equilibrium / bias match
→ Optional require Sweep/BOS (block pure Normal/Momentum)
→ Opportunity / location gates
→ SL construction → Final-SL-first → size → Governor → execute
```

### 5.4 Risk flow

```text
strategy SL
→ RiskEngine_ValidateSLForEntrySizing (broker min × InpEntrySLSafetyMinMult)
→ lots from OrderCalcProfit vs equity×risk%×mults
→ Governor Reserve(risk_money)
→ OrderSend with validated SL
→ post-fill adverse slip classification (FIX 2A)
→ conditional EXIT_SLIPPAGE vs keep if within budget (FIX 2B-1)
```

### 5.5 Position management flow

```text
fill = R origin
initial_risk_distance = |fill − initial SL|
post_entry_confirmed starts false
EvaluatePostEntryStructure: HL/LH with time > open_time
Structural trail: confirmed + non-ENTRY_EST + profit≥0 → anchor ± StructTrailATRMult×ATR
Hybrid/ATR: R ≥ InpTrailActivationR → candidate → improve → OrderModify
QL: age + R ≤ −threshold → market close
```

### 5.6 Exit flow

Reasons: `EXIT_SL`, `EXIT_QUICK_LOSS`, `EXIT_MARKET_FLIP`, `EXIT_SLIPPAGE`, `EXIT_TARGET`, AP-related paths as configured.  
`OnTradeTransaction` is source of truth for realized net and journal close.

---

## 6. Component deep dives (source-backed)

### 6.1 Order Block (`OrderBlockEngine.mqh`)

**CURRENT (FACT from source):**

- Chart/execution TF candles only
- Detects structural break context; finds last opposing candle (down for bullish OB, up for bearish)
- Zone = full high–low of that candle; min size max(point×30, ATR×0.05)
- Stores break_level, impulse body %, strength
- Mitigated/invalidated/pruned over time; SL anchor helper via `GetSLAnchor`
- Logs `[V20][OB] CREATED`

**NOT:** proof of hidden institutional orders; not multi-TF zone builder; not a required entry condition by itself.

**Role today:** SMC confluence **bonus** (+8 in `SMC_Evaluate`) and optional structural SL anchor preference.

### 6.2 Fair Value Gap (`FVGEngine.mqh`)

**CURRENT:**

- Three-candle imbalance on execution TF: bullish `high[i-2] < low[i]`; bearish mirror
- Min gap size vs points/ATR
- Zones stored; mitigated when price trades through gap edge; time prune (~50 bars)
- Explicit comment: **confluence only — never FVG exists = BUY/SELL**

**Role today:** SMC bonus (+6). No breakaway/normal/inverted taxonomy.

### 6.3 OB + FVG relationship

**CURRENT:** Independent zone engines; both can contribute **score_bonus** (capped). Not a formal “must have OB∩FVG zone return + rejection” setup.

**MISSING for future formal setup:** displacement definition as gate, zone relationship geometry, return-to-zone, rejection candle, closed confirmation chain.

### 6.4 Rejection candle

**CURRENT:** No dedicated rejection-candle module. Closest fragments: candle quality metrics, sweep rejection implied by sweep logic, generic body/wick in scoring.

**GAP:** Need deterministic future contract (penetration, wick/body, close vs zone, ATR normalize, closed bar only).

### 6.5 Thesis lifecycle

**Enums exist:** FORMING, ARMED, CONFIRMED, VALID, INVALIDATED, COMPLETED.

**CURRENT practice:**

- On fill: `thesis_lifecycle = THESIS_VALID` with HTF levels, targets, expected_next_leg string
- Post-entry: `post_entry_confirmed` boolean (management), not full state machine drive
- Exit paths rarely set COMPLETED/INVALIDATED except optional target path

**Discrepancy:** Documented/intended multi-stage machine vs **mostly VALID-at-open + parallel management flags**.

### 6.6 Trailing (source + log)

| Mechanism | Gate | Runtime sample |
|-----------|------|----------------|
| Structural | post_entry + not ENTRY_EST + profit≥0 | **0** STRUCTURAL modifications in sample |
| Hybrid/ATR | R ≥ 0.35 | **53** HYBRID modifies; many BLOCKED |
| BE | trigger R | Not dominant in sample summary |
| QL | age + R ≤ −0.20 | **Major loss exit path** |

**FACT:** Hybrid trail R samples in log cluster around ≥0.35 when modified.  
**FACT:** `WAITING_POST_ENTRY_STRUCTURE` and `ADVERSE_NO_STRUCTURAL` dominate `TRADE_SL_NOT_MODIFIED`.  
**FACT:** `POST_ENTRY_CONFIRM` count 0 in this log file → structural path never armed in sample.

### 6.7 Volume Profile / POC

**CURRENT:** **Not implemented.** No VP/POC/VAH/VAL engine. Generic tick volume fields (if any elsewhere) are not Volume Profile.

**Classification:** future experimental only; must be feature-flagged and inert to live entries until validated.

---

## 7. Multi-timeframe architecture

| Role (research target) | Current V20 |
|------------------------|-------------|
| D1 context | **Partial:** previous day H/L/50% bias engine |
| H1 structure/zones | **Not dedicated:** no H1-series OB/FVG pipeline |
| M15 setup | **Only if chart is M15** |
| M5 rejection | **Missing** as role |
| M1 execution | **Common in logs** (all closes M1 in sample) |

**FACT:** Almost all structure/FVG/OB/sweep/BOS use `g_exec_tf` / chart candles.  
**INFERENCE:** Attaching on M1 forces M1 structure and M1 swing confirmation latency relative to 30s QL.  
**HYPOTHESIS:** M15/H1 chart attachment would change structural confirmation timing vs QL; not proven in this sample beyond TF tag on closes.

---

## 8. Lookahead / repainting audit

| Component | Candle usage | Risk |
|-----------|--------------|------|
| Swings | Confirmed with right bars on closed series | Low if only confirmed swings used |
| BOS/Sweep | New-bar closed detection | Low |
| FVG/OB | Update on new bar; uses shifts 1..n | Low if no shift-0 decisions for entry |
| HTF D1 | Uses D1 bar 0 close for break flags | **Watch:** forming daily bar can change bias intra-day |
| Entry | Gated on new bar | Low for signal bar |
| ATR trail | Uses ATR shift 1 preferred | Low |
| Post-entry HL/LH | Confirmed swings only | Low if confirmation_time/candle_time consistent |
| Trailing on tick | Uses live Bid/Ask | Expected for management, not signal repaint |

**Documented risk:** Daily bias from forming D1 close (`close[0]`) can flip during the day without a closed daily candle boundary event.

---

## 9. Risk & execution (protected)

| System | Role | Phase 0 stance |
|--------|------|----------------|
| Account Protection | Daily loss, max DD, streak, cooldown; session identity bind | **Preserve** |
| Governor | Aggregate + same-symbol caps, reservation TTL | **Preserve** |
| RiskEngine | SL validate, safety floor, lots via OCP | **Preserve** |
| Final-SL-first | Size only after broker-normalized SL | **Preserve** |
| Adverse slip (2A) | Direction-aware excess | **Preserve** |
| Risk-budget slip (2B-1) | Keep vs EXIT_SLIPPAGE by OCP budget | **Preserve** |
| Quick Loss | Emergency R floor | **Preserve** (not primary manager) |
| BE / Hybrid activation R | Existing contracts | **Preserve** unless defect proven |

Do not weaken these to increase frequency. Do not replace structural invalidation with arbitrary fixed ATR stops as strategy definition.

---

## 10. Configuration (selected)

- `InpUseDailyHTFContext=true`, equilibrium band, require structural trigger options  
- `InpRiskPercent=0.50` (default path), quality scale bands  
- `InpTrailActivationR=0.35`, `InpStructTrailATRMult=0.30`  
- `InpQuickLossTimeSeconds` / threshold defaults (30s / 0.20R class)  
- `InpAccountProtectionResetState=false` in baseline config  
- Experimental filters default false  

---

## 11. Logging / forensics

Present: funnel rejects, thesis open, lifecycle open/state (V25), ATR trail blocked/candidate/modified, TRADE_SL_NOT_MODIFIED reasons, ENTRY_REQUEST_GEOMETRY, Governor reserve, AP load/save.

Future research categories (not implemented): `XAU_CONTEXT`, `XAU_OB_CREATED`, `XAU_FVG_CREATED`, `XAU_REJECTION_*`, `XAU_THESIS_*`, etc.

---

## 12. Current technical limitations

1. Execution TF couples structure, zones, and entry timing.  
2. Thesis lifecycle enums underused vs management booleans.  
3. OB/FVG are score additives, not formal setups.  
4. No rejection-candle contract.  
5. Structural trail depends on post-entry swings that may not appear before QL on M1.  
6. Hybrid trail needs 0.35R; many trades never reach it.  
7. Forming D1 close can affect bias.  
8. README may overstate “structure-driven” completeness vs score competition reality.

---

## 13. Known architectural risks

- Changing TF roles without isolating series handles → lookahead or mixed TF bugs  
- Dual sources of truth for “structure” (entry anchor vs trail anchor vs thesis invalidation)  
- Confirming post-entry too loosely → reintroduce ENTRY_EST-like early tight stops  
- Raising frequency via softer floors without zone quality → more QL exits  
- Touching AP/Governor persistence without identity guards → cross-account contamination (historical defect class)

---

## 14. Proposed future architecture (research target)

```text
D1 CONTEXT → H1 STRUCTURE/DISPLACEMENT → M15 LIQUIDITY + OB/FVG
→ zone relationship → price return → M5 rejection → M1 confirm
→ entry → structural invalidation → thesis progress → protection → complete/fail
```

### Change template (for later phases)

**Example: Formal OB+FVG setup gate**

| Field | Content |
|-------|---------|
| CURRENT | OB/FVG bonus points only |
| PROBLEM | Logs show Sweep winners; zone confluence not required; no rejection stage |
| PROPOSED | Explicit armed zone when OB∩FVG geometry rules met; entry only after closed rejection |
| RATIONALE | Align machine with human zone narrative; reduce pure score entries |
| VALIDATION | Stage logs + reject codes; no entry without zone_armed; forensic replay |

**Example: TF role split**

| CURRENT | Single `g_exec_tf` for almost everything |
| PROBLEM | M1 sample: structure too slow vs QL; daily only partial HTF |
| PROPOSED | Independent series for D1/H1/M15/M5/M1 roles |
| RATIONALE | Match research pipeline |
| VALIDATION | Closed-bar only per role; no shift-0 signal; log TF per event |

---

## 15. ARCHITECTURE REVIEW (self-critique)

1. **What is currently wrong?**  
   Thesis is written at open but management often does not progress it; QL dominates losses; structural trail inactive in sample; OB/FVG not formal setups.

2. **What is currently working?**  
   Modular pipeline, HTF daily gates, Sweep path, Final-SL-first, Governor/AP, adverse slip, hybrid trail when R≥0.35, extensive reject funnel, lifecycle logging.

3. **Source claims logs do not support?**  
   “Structure-driven scalping” as primary live path is weak if Sweep+score+QL dominate and STRUCTURAL trail count is 0 in sample.

4. **Logs show docs do not explain?**  
   Mass `WAITING_POST_ENTRY_STRUCTURE` / `ADVERSE_NO_STRUCTURAL`; hybrid-only trail modifies; all sample closes M1.

5. **Tightly coupled?**  
   EntryEngine hub; `g_position` global; Quality+SMC+entry.

6. **Should stay independent?**  
   AP, Governor, Execution slip, Risk ValidateSL.

7. **Duplicated responsibilities?**  
   LiquidityLevels vs SweepEngine; multiple SL anchor sources (BOS/Sweep/SMC/ATR).

8. **Conflicting responsibilities?**  
   Thesis targets vs no default target exit; structural invalidation vs QL time stop; HTF bias vs chart momentum scores.

9. **What breaks on XAUUSD?**  
   Larger absolute money swings per R; tight ATR stops → large lots; same R logic as indices but different tick value/path; M1 noise vs daily MID targets far away.

10. **Unsupported assumptions?**  
    That post-entry HL appears before emergency exits on M1; that score≈thesis quality; that FVG/OB bonuses equal zone trading.

11. **Missing behavior?**  
    Rejection candle; multi-TF zones; formal OB+FVG setup; thesis-driven exits; VP/POC.

12. **Overengineered?**  
    Many experimental filters/SMC bonus paths relative to actual winner type (Sweep) in sample.

13. **Dangerous to change?**  
    AP/Governor persistence, Final-SL-first, slip direction, risk% scaling, identity binding.

14. **Preserve exactly?**  
    Risk/execution safety stack; fill-based R; closed-bar entry gate; adverse-only excess slip; session-bound AP/Gov.

15. **Eventually redesign?**  
    TF role architecture; formal setup state machine; rejection; thesis-coupled management.

16. **Investigate before implementation?**  
    Post-entry confirm rate on M15 vs M1; whether Sweep anchors can progress without new swing; D1 forming-bar bias flicker; XAU-only subset metrics.

17. **NOT implement yet?**  
    VP/POC; Fib; full FVG taxonomy product; renaming EA; risk increase; disabling HTF to force trades; giant one-shot rewrite.

18. **Smallest first implementation step?**  
    **Define and log a closed-bar “zone interaction / rejection evaluation” contract on execution TF only** (no new entries yet)—or, if still pre-code: **freeze Phase 0 metrics dashboard from logs** for XAUUSD-only subset. Prefer: document + measure post-entry confirm rate by TF before changing gates.

19. **Evidence of success for that step?**  
    New deterministic log events on zone touch/reject eval with zero change to OrderSend count; or XAU-only forensic table of WAITING_POST_ENTRY duration vs QL.

20. **Dependencies before first code step?**  
    Agree TF for research (recommend M15 chart for structure latency vs QL); keep AP reset false; baseline log capture without AP reset spam; no parallel strategy rewrites.

### Skeptical challenge prompts (answered)

| Question | Answer |
|----------|--------|
| Does source support formal OB+FVG setup? | **No** — bonus only |
| Do logs support structural management working? | **No** in this sample |
| Is multi-TF necessary now? | **Unknown** necessity; **known** limitation of single TF |
| Second source of truth risk? | **Yes** if new zone engine duplicates Sweep/BOS without single thesis object |
| Conflict with risk controls? | Soft floors / more entries could stress QL path without changing risk% |
| Lookahead risk? | Forming D1; any shift-0 zone use |
| State desync? | Restart recovery must not invent post_entry (currently guarded) |
| Frequency without quality? | Soft floor + Normal path if allowed |
| Backtest vs live? | Closed-bar discipline must hold; tick trail differs from bar tester |
| Objectively loggable? | Yes if stage schema fixed first |

---

## 16. Proposed implementation order (post Phase 0 only)

1. **Measure** XAUUSD-only: time-to-QL vs time-to-post-entry-confirm by chart TF (log study; no code).  
2. **Contract** rejection + zone-touch evaluation (spec only).  
3. **Implement** rejection evaluator **log-only** (no entry change).  
4. **Implement** formal OB∩FVG arming flag (still no entry change).  
5. **Gate entry** on armed zone + rejection (single switch).  
6. Only then consider TF series split for H1 zones.  
7. VP/POC last, flagged experimental.

---

## 17. Documentation status

| File | Status |
|------|--------|
| `PRD.md` | Phase 0 |
| `architecture.md` | Phase 0 + Phase 1 baseline section |
| `architecture-short.md` | Phase 0 |
| `baseline.md` | Phase 1 created |

---

## PHASE 1 BEHAVIORAL BASELINE

**Dataset:** `V20.0trail logs .txt` (~33k events). **Primary symbol:** XAUUSD (12 closed trades). Comparison: XAUUSD247 (7), US100.F (8). Live funded account **not** merged into this sample.

### Lifecycle findings

- All 12 XAUUSD closes reconstructable at ticket level; strategy **SWEEP**, direction **BUY** in this sample.
- Path: entry → initial SL → tick management (`ADVERSE_NO_STRUCTURAL` / `WAITING_POST_ENTRY_STRUCTURE` / Hybrid if R≥0.35) → exit.
- **0** `POST_ENTRY_CONFIRM` on XAUUSD (and 0 on all symbols in this file).
- **0** structural `TRAIL_MODIFIED` on XAUUSD.

### Management findings

| Mechanism | XAUUSD result |
|-----------|----------------|
| Quick Loss | 4/12 exits; large loss-class PnL (−25.1k); mean duration ~55s |
| EXIT_SL | 7/12 exits; net positive for this class in-sample |
| Hybrid/ATR | Active when R≥~0.35; 254 candidates; 31 ATR_TRAIL_MODIFIED; blocks mostly R-gate |
| Structural trail | Not observed modifying SL |
| BE as exit reason | Not observed |

### Candidate funnel (XAUUSD)

- Competition winners: **SWEEP only** (21 winner events).
- Opens/closes: 12.
- Top rejects: QUALITY_FLOOR, COOLDOWN, HTF_BIAS_MISMATCH, SPREAD.

### R progression (XAUUSD)

- No trade with max logged R ≥ 1.0.
- Among 5 losers, only 2 ever showed max R ≥ 0.20; none ≥ 0.35 before loss.

### Comparisons

- XAUUSD247 / US100.F: same **zero post-entry confirm** pattern → architecture/TF effect, not gold-only.
- Absolute money paths differ by instrument; no superiority ranking.

### Critical answers (data-bound)

1. Management **does** frequently exit before post-entry structure confirms (**yes** in this M1 sample).
2. ATR/Hybrid non-modify primarily **R activation gate** then **no improvement**—not “ATR missing.”
3. QL dominant on **losing** XAUUSD trades by count and by loss magnitude; not majority of all exits.
4. Giveback after ≥0.50R is **not** the main loss pattern here.

### Unresolved questions

- Post-entry rates on M15/H1 charts.
- Live vs historical baseline divergence.
- Whether any future structural contract would change expectancy (**unknown**).

### Evidence limitations

Single log day-clock sample; M1-tagged closes; R series incomplete vs full tick path; small N (12 XAUUSD trades).

### What Phase 1 does not authorize

Code changes, parameter changes, OB+FVG, rejection, VP/POC, risk/trail policy edits.

Full tables: **`baseline.md`**.

---

## PHASE 2 — MULTI-TIMEFRAME LIFECYCLE MEASUREMENT

**Dataset:** HISTORICAL BASELINE `V20.0trail logs .txt` (requested dated filename not in artifacts; same Phase 1 file). Live account excluded.

### Methodology

- Reconstruct 12 XAUUSD lifecycle opens with D1 thesis fields (bias, invalidation, target_1/2).
- Research-only thesis survival: D1 bias intact + invalidation price not violated + no logged INVALIDATED state.
- Classify exits A (true invalidation), B (management exit while measurable thesis intact), C (unknown).
- Map component ownership from **source** timeframes; use logs for concurrent M5/M15/H1 events during trade windows.

### Timeframe observations

| Component | Owns | Confidence |
|-----------|------|------------|
| Entry / structure / FVG / OB / sweep / post-entry | Execution TF (sample M1) | High |
| Directional bias + daily targets | D1 HTFContextEngine | High |
| Soft secondary filter | H4 InpContextTimeframe | High |
| Concurrent M5/M15/H1 logs during open trades | **None observed** | High |

### Thesis survival / classification (XAUUSD n=12)

- **10 × B**, **1 × A** (EXIT_SL R=−1), **1 × C** (market flip).
- **4/4 QL = QL-B** (invalidation not hit; D1 bias LONG at open).

### QL / structure / ATR

- QL still major on **losing** trades; fires while inv intact.
- Structural progression still **unobserved** (0 confirms).
- ATR/Hybrid conclusion unchanged: functions under R gate; not the missing layer.

### Architectural gap

```text
D1 bias + targets written at open
  → exec-TF sweep entry + tight invalidation
  → post-entry structural progression on exec TF  ← BREAK (0 confirms / early exit)
  → structural protection / D1 target completion  ← does not drive sample exits
```

Management (QL / Hybrid / SL) runs on **M1 horizon**; thesis labels point at **D1 distances**.

### Unknowns / limitations

No independent M15/H1 OHLC validity at exit; expectancy of longer holds **UNKNOWN**; small N; M1-only trade windows in log.

### Future hypotheses (not authorized)

Align management TF with setup TF; formal rejection stages; QL policy changes — all unvalidated.

### Recommended next measurement

New HISTORICAL BASELINE on **XAUUSD M15** same build/parameters, re-measure post-entry confirm rate — **no code change**. Optional later: log-only D1 + swing-age snapshot at exit.

Full report: **`phase2.md`**.

---

## PHASE 3 — M15 BEHAVIORAL BASELINE

**Status:** **BLOCKED — no HISTORICAL BASELINE_M15 log available**

| Check | Result |
|-------|--------|
| Unchanged V20 run on XAUUSD M15 | Not executable from this environment |
| Dedicated M15 trail in artifacts | **Absent** |
| XAUUSD `TRADE_LIFECYCLE_OPEN` on M15 in existing trail | **0** (only M1 opens in HISTORICAL BASELINE_M1) |

### What was not done

- No parameter changes to force M15 trades  
- No synthetic M15 trade table  
- No claim that M15 is better or resolves Phase 2 uncertainty  

### Document

`baseline_m15.md` records the collection protocol, empty metric tables, and operator checklist to unblock Phase 3.

### Next step (operator)

1. Attach same V20 build to **XAUUSD M15** (research/demo).  
2. Same config as M1 baseline.  
3. Deliver Experts trail → re-run Phase 3 metrics.  

Until then, Phase 2 uncertainty (M15 post-entry / duration / invalidation geometry) remains **open**.

---

*Phases 0–3 documentation only. No EA source files modified in Phase 3.*
