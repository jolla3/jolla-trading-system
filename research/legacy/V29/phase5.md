# V20 Phase 5 — Historical Market Event Engine (First Vertical Slice)

**Status:** Research foundation + optional scan (default **OFF**)  
**Live entry/risk/execution:** unchanged  
**Compilation:** **NOT VERIFIED** in this environment (MetaEditor required)

---

## A. Source / Architecture Audit

| Area | CURRENT IMPLEMENTATION | DATA | LIMITATIONS | REUSE | REQUIRED CHANGE |
|------|------------------------|------|-------------|-------|-----------------|
| MarketData | Bid/Ask, ATR handle, stops, spread | OHLC via CandleEngine | No historical multi-TF helper | High | Research uses `i*`/`Copy*` |
| Structure | Swing L/R=3, market state | Exec TF closed | Chart-TF only | Partial | Shift-based hist swings |
| BOS | Close[1] body/buffer/min-dist | Exec TF | Not shift-parameterized | Low for hist | Separate hist detector |
| Sweep | LiquidityLevels + pending age | Exec TF | Live state machine | Low for hist | Hist pierce+reclaim |
| FVG | 3-candle create/mitigate/prune | Exec TF | Score bonus only; no return/reject | Medium later | Lifecycle later |
| OB | Opposing candle + break | Exec TF | Score/SL anchor; weak retest thesis | Medium later | Lifecycle later |
| Fib | **None** | — | Missing | — | Later, structure-anchored |
| Volume | No VP/POC | tick_volume possible via iVolume | Not VP | — | RESEARCH-READY only |
| Premium/Discount | D1 MID only | D1 | Not structural-range PD | Partial | Later |
| Visual | Entry arrow + SL HLINE | Chart objects | No structure/zone draw | Extend | HIST_ prefix objects |
| Entry/Risk/Trail/AP/Gov | Full live stack | — | Do not touch | Preserve | **No change** |

---

## B. Historical Data Audit

| Data | Available in MT5 generally | Used in Phase 5 slice |
|------|----------------------------|------------------------|
| OHLC | Yes | Yes (`iOpen/High/Low/Close/Time`) |
| Tick volume | Often yes (`iVolume`) | **Not required** for first slice |
| Real volume | Broker-dependent | **VOLUME_UNAVAILABLE** unless verified |
| Spread history | Limited | Not used |
| ATR | Yes | Yes (temp iATR handle) |
| D1 PDH/PDL | Yes CopyHigh/Low | Yes |

**Volume Profile / POC / VAH / VAL:** **NOT production-validated**. Requires price-binned volume over range — not implemented; do not fake with average volume.

---

## C. Event Model (minimum)

`HistoricalMarketEvent` — features at T only.  
`HistoricalOutcome` — MFE/MAE/R after T only.  

Family tag: `SWEEP_DISPLACE`.

---

## D. First Vertical Slice

```text
D1 context (PDH/PDL/MID bias)
  + confirmed swing or PDH/PDL liquidity
  + sweep (pierce + close reclaim) on exec TF at shift s
  + displacement (body/ATR >= InpExpansionBodyATR)
  → HIST_EVENT log + optional draw
  → HIST_OUTCOME forward R metrics
```

**Not included yet:** FVG return, OB retest, Fib, VP, TradeThesis, OrderSend.

---

## E. Module Boundaries

| File | Responsibility |
|------|----------------|
| `Research/HistoricalEventTypes.mqh` | Structs/enums |
| `Research/HistoricalEventAssembler.mqh` | Detect at shift + scan |
| `Research/HistoricalOutcomeAnalyzer.mqh` | Forward MFE/MAE |
| `Research/HistoricalEventVisual.mqh` | Draw from event state |
| `Config/V20Config.mqh` | Research inputs default **false** |
| `V20.mq5` | Optional OnInit scan if enabled |

---

## F. Anti-Lookahead Design

- Event at shift `s` uses only pivots whose **confirmation bar index ≥ s** (right-side bars already closed relative to T).  
- Outcome uses only shifts **&lt; s** (bars after T).  
- D1 levels from completed D1 history; bias from price at T vs MID.  
- **STOP** if any detector requires future bars to classify event at T.

---

## G. Outcome Measurement

Separate `HistoricalOutcome_Measure`: MFE/MAE in price and R (vs invalidation distance), time to 0.5R/1R, time to invalidation, path label. Never fed to EntryEngine.

---

## H. Visualization Architecture

```text
EVENT STATE → HistoricalEventVisual_DrawEvent
```
Prefix `V20HIST_`. Optional via `InpShowHistoricalResearch`. Does not affect decisions.

---

## I. Testing Matrix

| Test | Plan |
|------|------|
| Unit | Swing confirm at shift; no confirm if right bars missing |
| Edge | Insufficient bars → INSUFFICIENT_DATA |
| Historical | Enable scan on XAUUSD M15/H1; inspect HIST_EVENT/OUTCOME |
| Visual | Markers align with logged level/time |
| Lookahead | Confirmation requires p−right ≥ s |
| Regression | Default inputs: no scan; TryEnter/risk untouched |

---

## J. Implementation Plan (executed this phase)

1. Audit (done)  
2. Types + outcome + assembler + visual  
3. Config flags default OFF  
4. OnInit scan only if `InpHistoricalResearchScan=true`  
5. User compiles in MetaEditor  
6. Visual/log check  
7. **STOP** before FVG/OB/Fib slice until validated  

---

## K. Risks / Failure Modes

- ATR handle create/release cost on scan  
- Swing definition differs slightly from live StructureEngine (documented)  
- Over-drawing if max events high  
- User enables scan on live by mistake → logs/draw only, still **no trades** from research path  

---

## L. Required Additional Logs

Optional after compile: one XAUUSD M15 session with `InpHistoricalResearchScan=true` and `InpShowHistoricalResearch=true` for visual QA.

---

## M. STOP Conditions

Stop expansion if: lookahead found; entry path changed; risk changed; drawing drives logic; monolithic merge; compilation assumed without MetaEditor.

---

## Change control (this phase)

```text
FILES CREATED:
  Research/HistoricalEventTypes.mqh
  Research/HistoricalEventAssembler.mqh
  Research/HistoricalOutcomeAnalyzer.mqh
  Research/HistoricalEventVisual.mqh
  phase5.md

FILES MODIFIED:
  Config/V20Config.mqh  (research inputs, defaults false)
  V20.mq5               (includes + optional OnInit scan)

FILES DELETED: none
PARAMETERS CHANGED: new research inputs only (default OFF)
RISK CHANGED: NO
ENTRY LOGIC CHANGED: NO
EXECUTION LOGIC CHANGED: NO
SAFETY CONTROLS CHANGED: NO
```

### Operator compile / test

1. MetaEditor compile V20.mq5 → report errors/warnings.  
2. Defaults: behavior should match pre-Phase-5 trading path.  
3. Research test: `InpHistoricalResearchScan=true` on XAUUSD M15 → expect `[HIST_EVENT]` / `[HIST_OUTCOME]` only.

```text
COMPILATION NOT VERIFIED
```
