# V20 Phase 4 — Historical Market Intelligence + Unified Strategy Architecture

**Status:** Research / architecture only — **no source or parameter changes**  
**Log analyzed:** `artifacts/V20.0trail logs .txt` (updated ~2026-09-23; stands in for requested `V20.0trail logs (20260923-204240).txt`)  
**Principle:** Historical **market OHLC** = strategy truth. V20 **logs** = implementation truth only.

---

## A. Live Log Forensics

### Session separation (do not merge)

| Segment | Identity (log) | Notes |
|---------|----------------|-------|
| **DEMO** | `login=57512222` / `HFMarketsKE-Demo2` | Large peak samples (~8.4M class) in same file |
| **LIVE** | `login=55033503` / `HFMarketsKE-Live2` | `peak=1500.00`, `daily_start=1500.00` |
| **LIVE reset** | `ACCOUNT_STATE_RESET_BEGIN/COMPLETE` on 55033503 | Explicit AP reset; new peak 1500 |
| **POST-RESET LIVE** | Same login; `ACCOUNT_PROTECTION_READY`; `V20.25 READY` | risk shown as 0.5% on INIT line; RISK CHECK lines show **0.25%** path |

**OBSERVED:** Live equity baseline **KSh 1,500**. Multi-symbol attach includes XAUUSD M15, US100.F M15, M1 noise, XAUUSD247.

### STRUCT_DIAG (implementation evidence)

From Phase 3B instrumentation in this log (**DIRECTLY CALCULATED** counts):

| Signal | Count (approx) |
|--------|----------------|
| STRUCT_DIAG lines | 2280 |
| BOS_detected=Y / N | 59 / 961 |
| Top BOS_reason | NO_BREAK_LOW, BODY_EXPANSION, NO_CONFIRMED_SWING, ALREADY_FIRED_* |
| SWEEP buy/sell active | 653 / 600 |
| Select winners | SWEEP 484, MOMENTUM 395, NORMAL 68, BOS 1 |
| gate_result=NO_LTF_STRUCTURAL_TRIGGER | 86 |
| NO_LTF reject lines | 172 |

**Interpretation (implementation only):** On M15, sweeps **do** become candidates often; NORMAL/MOMENTUM still win selection sometimes and then hit the structural-type gate. BOS rarely detects on the bar.

### Account-size / lot-size forensics (live 1500)

**OBSERVED** `RISK CHECK` pattern:

```text
equity=1500.00
risk_percent=0.25
allowed_risk_money=3.75
loss_per_lot=<OrderCalcProfit path, often thousands–tens of thousands>
broker_min_lot=0.01
minimum_lot_risk=<loss_per_lot * 0.01>   // e.g. 88 … 1145
(minimum_lot_risk / equity) = 5% … 76%
result=REJECT
```

| Question | Answer from log |
|----------|-----------------|
| A. Calculate 0.00 lots? | **Not the primary story** — checks compare budget vs **min-lot risk** |
| B. Volume below broker minimum? | **Yes in effect** — risk budget cannot fund 0.01 |
| C. Normalize up to 0.01? | **No** — `result=REJECT` (correct fail-closed behavior) |
| D. Reject before OrderSend? | **Yes** — risk reject path; OrderSend not the dominant failure |
| E. SL geometry vs 1500 account? | **Yes** — SL distance × contract economics → min lot risks **>>** allowed 3.75 |

**INFERRED:** For many XAU setups, **TRADE ECONOMICALLY UNEXECUTABLE** at configured risk on this account size.  

**Do not** force 0.01: that would risk ~6–76% equity per trade in sampled lines — not “0.25% risk.”

Also **OBSERVED:** `SYMBOL ECONOMICS INVALID` / `tick_value=0` / OrderCalcProfit probe failed on some XAUUSD/XAUUSD247 inits (trading disabled for that attach) — separate from risk reject.

**RISK CHECK PASS** also appears (154) vs REJECT (143) — some geometries/instruments clear the min-lot test; still separate demo vs live economics.

**Trade closed / Order accepted:** 4 each in this file — sparse live execution sample; **not** strategy proof.

---

## B. What the Logs Can and Cannot Tell Us

| Logs **can** (implementation evidence) | Logs **cannot** (market-strategy evidence) |
|----------------------------------------|--------------------------------------------|
| What V20 detected, scored, rejected | Whether Sweep+FVG “works” in the market |
| STRUCT_DIAG A/B/C/D classification | True expectancy of a methodology |
| Risk/volume/broker interaction | Optimal TF stack |
| AP/Governor identity behavior | Forward edge after overfitting |
| Bugs vs intended gates | Proof from “trade won therefore concept valid” |

**Mandatory chain for research:**

```text
HISTORICAL MARKET DATA → event detection → features ≤ T → outcomes > T → statistics
RESEARCH MODEL → V20 implementation → logs → verification only
```

---

## C. Trading Methodology Research

Sources of disagreement exist across SMC/ICT-style education, classical technical analysis, and academic microstructure. Below: **methodology claim** vs **testable event**. Social media is **not** empirical proof.

### 1. Market structure
- **Definition:** Classification of swing highs/lows into HH/HL/LH/LL and trend state.  
- **Observable:** Confirmed swings with left/right bars on closed candles.  
- **Role:** Context + invalidation framework.  
- **Failure:** Choppy ranges; delayed confirmation (right bars).  
- **TF:** H1–D1 for bias; LTF for local structure.  
- **Lookahead:** Using unconfirmed swings.  
- **V20:** StructureEngine — **yes**, exec TF.  
- **Architecture role:** Shared structure state provider.

### 2. BOS
- **Definition:** Close beyond a key swing high/low suggesting continuation of structure.  
- **Observable:** Close vs level + optional buffer/body.  
- **Role:** Structural event / trigger candidate.  
- **Failure:** Whipsaw breaks; BOS before swing state updates (V20 already notes this lag).  
- **V20:** BOSEngine — **yes**, strict body/buffer/min-distance/re-fire.  
- **Role:** Evidence module → thesis, not sole strategy.

### 3. CHoCH / MSS
- **Definition:** Break suggesting **change** of character / shift vs prior trend.  
- **Observable:** Break against prior structural series.  
- **V20:** **Not distinct** from BOS family.  
- **Role:** Optional structural-shift flag on shared structure state.

### 4–5. Liquidity pools / sweeps
- **Definition:** Equal highs/lows, session extremes, PDH/PDL as stop clusters; sweep = take-out then reclaim.  
- **Observable:** Level touch beyond extreme + close back.  
- **Role:** Location + event trigger.  
- **Failure:** “Sweep” every wick; no displacement follow-through.  
- **V20:** LiquidityLevels + SweepEngine — **yes**, exec TF.  
- **Role:** Liquidity event evidence.

### 6. Displacement
- **Definition:** Impulsive directional move (range/body vs ATR) leaving imbalance.  
- **Observable:** Body/ATR, consecutive closes, range expansion.  
- **V20:** Partial (BOS body, score displacement) — **not** a first-class event object.  
- **Role:** Required support after sweep/BOS in unified thesis.

### 7. FVG
- **Definition:** 3-candle imbalance gap.  
- **Claim vs test:** “FVG predicts continuation” = claim; testable: form after displacement → return → reaction → outcome stats.  
- **V20:** FVGEngine — detect/store/mitigate + **score bonus only**; **no** return→rejection→entry pipeline.  
- **Role:** Zone evidence after displacement.

### 8. Order block
- **Definition:** Last opposing candle before impulsive break (geometry only).  
- **Not:** Hidden institutional orders.  
- **V20:** OrderBlockEngine — create/mitigate + bonus + optional SL anchor; **no** full retest/rejection thesis.  
- **Role:** Reaction zone evidence.

### 9–11. Fibonacci / premium–discount
- **Definition:** Retracement/extension of a **defined** swing; premium/discount = location vs range midpoint.  
- **Lookahead:** Bad anchors from future swings.  
- **V20:** **No** Fib engine; daily MID50 is **partial** premium/discount analog on D1 only.  
- **Role:** Location filter tied to measured move from structure event — never arbitrary anchors.

### 12. Rejection
- **Definition:** Enter zone → wick → close away; measurable body/wick/ATR/close location.  
- **V20:** Candle quality fragments only — **no** zone-relative rejection event.  
- **Role:** Confirmation before entry.

### 13. Multi-timeframe
- **Principle:** HTF context/location; LTF confirm/execute.  
- **V20:** D1 HTF + H4 soft + **all structure on chart TF** — incomplete vs ideal stack.

### 14. Volume Profile / POC / VA
- **V20:** **Not implemented.** Research-only future; feature-flagged if ever added.

### 15–16. Session liquidity / PDH–PDL
- **V20:** SessionLiquidity + HTFContextEngine D1 — **yes** partial.

### 17–18. Equal H/L, internal vs external liquidity
- **V20:** Not explicit equal-level engine; external often proxied by PDH/PDL/session.

---

## D. Historical Candle Research Model

```text
For event time T on series S:
  Features := f(OHLC[S] with time ≤ T only)
  Outcomes := g(OHLC[S] with time > T)   // research dataset ONLY

Never feed outcomes into live EntryEngine.
Never train on “V20 trade won/lost.”
```

Implementation later: offline scanner or MT5 script reading rates — separate from live EA path.

---

## E. Historical Event Schema (conceptual — do not implement yet)

```text
HistoricalMarketEvent
  time, timeframe, direction
  liquidity_sweep, bos, choch, displacement
  fvg_present, ob_present, fib_confluence, premium_discount
  entry_ref, invalidation_ref, atr
  // research-only:
  mfe, mae, bars_to_mfe/mae
  outcome_r_1/3/5/10
```

---

## F. Multi-Timeframe Architecture (recommended research default)

Not assumed correct until validated:

| TF | Responsibility | Justify |
|----|----------------|---------|
| **D1** | PDH/PDL/MID, macro bias | Already partially in V20; stable labels |
| **H1** | Major swings, external liquidity | Bridges daily to intraday without M15 noise |
| **M15** | Setup environment: sweep/BOS/displacement zones | Matches current research attach; bar time allows structure confirm |
| **M5** | Zone refine / rejection form | Optional |
| **M1** | Execution precision only | Not whole-market brain |

**H4:** soft filter only unless research shows unique value beyond H1/D1.

**Principle:** HTF does not emit market orders; M1 does not redefine D1 bias.

---

## G. Unified Strategy Thesis

```text
HTF CONTEXT → LIQUIDITY LOCATION → LIQUIDITY EVENT → STRUCTURAL EVENT
→ DISPLACEMENT → (OB ∧ FVG zones) → FIB / PREMIUM-DISCOUNT
→ PRICE RETURN → REJECTION → CLOSED CONFIRM → ENTRY
```

| Stage | Required / optional | Invalidates |
|-------|---------------------|-------------|
| HTF bias | Required (when enabled) | Equilibrium / opposite bias |
| Liquidity event | Required for “sweep thesis” path | No sweep/BOS family if policy requires structure |
| Displacement | Required support | Weak body/range |
| Zone OB/FVG | Optional→required once validated | Mitigated zone |
| Fib/PD | Supporting location | Premium longs / discount shorts against policy |
| Rejection + close confirm | Required for entry | Close back through zone |

**Modules emit evidence; one thesis object decides.** Not twenty competing EAs.

---

## H. Fibonacci Architecture

- **Job:** Location vs **structure-anchored** swing (BOS/sweep impulse).  
- **Levels:** Research 0.5 / 0.62 / 0.71 as **hypotheses**, not truths.  
- **Invalidation:** Beyond anchor extreme against thesis.  
- **Forbidden:** Random zigzag anchors; Fib as standalone entry.

---

## I. FVG Architecture

**Current gap:** detect → score proximity ≠ return → interact → reject → enter.  

**Target job:** Post-displacement imbalance zone that remains valid until mitigated; entry only after measured interaction + rejection policy.

---

## J. Order Block Architecture

**Current gap:** create + bonus ≠ full retest thesis.  

**Target job:** Last opposing candle before displacement/BOS; validity until close through; retest + rejection as confirmation — pure geometry.

---

## K. Rejection Architecture

Objective skeleton:

```text
touch/enter zone → wick beyond mid or into zone → close outside in thesis direction
→ body/ATR bounds → closed bar only
```

No “smart money” language in code.

---

## L. Reversal / Entry Model

Not “next candle known.”  
Conditional frequencies:

```text
P(continuation | sweep+displace+zone+reject+HTF)
P(hit +1R before −1R | …)
distribution of MFE/MAE / time-to-invalidation
```

M1 executes only after higher-TF conditioned setup is armed.

---

## M. Statistical Validation Plan

| Item | Rule |
|------|------|
| Sample | Minimum event counts per setup class (hundreds preferred; report CI) |
| Metrics | MFE, MAE, R at fixed horizons, time to 0.5/1/2R, time to invalidation |
| Aggregate | Expectancy, PF, win rate **with sample size** |
| Split | Dev / validation / out-of-sample **by time** |
| Anti-overfit | Freeze rules before OOS; no endless M1 gold tuning on one week |

---

## N. V20 Module Responsibility Map

| Module | Now | Future role |
|--------|-----|-------------|
| HTFContextEngine | D1 bias/levels | Context provider |
| LiquidityLevels / SweepEngine | Events + candidates | Liquidity evidence |
| StructureEngine / BOSEngine | Swings / BOS candidates | Structure evidence |
| FVG / OB / SD | Zones + score bonus | Zone evidence (upgrade interaction) |
| Normal / Momentum | Competing strategies | Demote to optional confirm or research-only |
| QualityEngine | Score competition | Evidence aggregator → thesis score |
| EntryEngine | Hub + gates | Thesis consumer + execution handoff |
| Risk / AP / Governor / Execution | Safety | **Unchanged responsibility** |
| Trailing / Exit | Management | Thesis-aware later; preserve safety |
| VisualManager | Partial | Debug draw layer only |

**Keep modular files.** Avoid monolith. Avoid disconnected mini-strategies as equal entry paths.

---

## O. Architectural Gaps

1. No single TradeThesis object driving entry.  
2. Score competition ≠ unified pipeline.  
3. FVG/OB lack return/rejection stages.  
4. No Fib; weak premium/discount beyond D1 MID.  
5. No objective rejection event.  
6. Structure/sweep/FVG/OB locked to **chart TF**.  
7. No independent historical event research harness.  
8. Live 1500 account often **economically unexecutable** at true risk% — not a strategy edge problem.  
9. Logs ≠ methodology validation.

---

## P. Proposed Phase 5 (smallest next)

**Phase 5A — Research harness design only (still no live strategy change):**  
Specify offline historical event scanner contract (rates → features ≤ T → outcomes > T) for **one** setup class: e.g. `D1 bias + M15 sweep + displacement`.

**Phase 5B — Instrumentation / thesis fields only if needed:**  
Do not enable Normal-without-sweep; do not force 0.01 lots.

**Phase 5C — Economic policy explicit:**  
`UNEXECUTABLE` when `min_lot_risk > allowed_risk_money` (already effectively REJECT — document as product behavior).

**Not Phase 5:** Full Fib/OB/FVG rewrite, VP, live funded “make it trade” hacks.

---

## Explicit constraints respected

```text
Source code modified:        NO
Configuration modified:      NO
Trading logic modified:      NO
Risk weakened:               NO
0.01 forced:                 NO
V20 renamed:                 NO
```

---

*Phase 4 ends at architecture + research. Implementation only after historical validation design is accepted.*
