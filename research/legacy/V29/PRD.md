# V20 Product Requirements Document (Phase 0)

**Status:** Forensic baseline (no implementation changes in this phase)  
**Code baseline reflected:** V20 tree matching V20 (25) management repair + V20 (24) HTF thesis layer  
**Evidence hierarchy:** Runtime logs > source implementation > config > README > proposed architecture > trading hypothesis

---

## 1. Product

V20 is a MetaTrader 5 Expert Advisor that attempts **structure- and liquidity-aware discretionary-style entries** with **risk-constrained execution** and **post-entry protection**.

It is **not** a single-indicator scalper. It is a modular system combining:

- Chart-timeframe structure (swings, BOS, sweeps)
- Optional higher-timeframe daily context (previous day high / low / 50%)
- Candidate competition (BOS / Sweep / Normal / Momentum)
- Quality scoring and soft floors
- SMC confluence scoring (FVG, Order Block, Supply/Demand as **bonuses**, not formal setups)
- Risk-percent sizing, Final-SL-first, Governor reservation, Account Protection
- Post-entry management (Quick Loss, BE, Hybrid/ATR trail, structural trail after post-entry confirmation)

**Canonical research instrument (engineering choice, not a profitability claim):** **XAUUSD**. Multi-symbol infrastructure remains; XAUUSD is the preferred market for deep behavioral study because runtime shows material differences vs index CFDs.

---

## 2. User

- Trader / developer iterating a structure-driven EA on MT5
- Needs **explainable** decisions: why entered, why stopped, why SL did or did not move
- Accepts lower trade frequency in exchange for coherent thesis → invalidation → management
- Operates demo or live with account-level drawdown/streak controls

---

## 3. Market

V20 models markets as sequences of:

- **Liquidity** events (sweeps of levels / swings)
- **Structure** breaks (BOS) and swing classification (HH/HL/LH/LL)
- **Displacement** (partially via BOS body / OB impulse metrics)
- **Imbalance zones** (three-candle FVG) and **order blocks** (last opposing candle before structural break)
- **Daily range context** (previous D1 H/L/mid)

It does **not** model hidden institutional order flow. Zones are **price-geometry constructs**, not observed pending orders.

---

## 4. Problem the product tries to solve

**Intended problem:** Encode a human-like conditional thesis:

```text
context → location → structural event → confirmation → entry
→ invalidation → progress → protection → completion/failure
```

**Actual problem the code mostly solves today:**

```text
chart-TF candidate score competition
→ HTF direction/equilibrium gates (when enabled)
→ ATR/structure-derived SL + risk sizing
→ execute
→ emergency / hybrid management until exit
```

The gap between those two is the core product problem Phase 0 documents.

---

## 5. Core workflow (desired thesis progression)

```text
HTF / daily context
    → directional bias + meaningful levels
LTF liquidity / structure event
    → confirmation (closed candle)
    → thesis (invalidation, expected leg, targets)
    → entry at actual fill (R origin)
    → initial SL = thesis invalidation (broker-normalized)
    → post-entry structural confirmation
    → protective advancement (structural ± ATR, then hybrid if R allows)
    → target / invalidation / safety exits
```

---

## 6. Current behavior (what V20 actually does)

### Entry

1. On each **closed** execution-TF bar: update structure, HTF daily context, BOS/Sweep/SMC zones.
2. Build candidates: BOS, Sweep, Normal, Momentum (independently scored).
3. Soft/hard quality floors; HTF equilibrium / bias mismatch rejection; optionally reject Normal/Momentum without Sweep/BOS.
4. Strategy SL from setup (sweep/BOS/swing/ATR/SMC anchor) → **Final-SL-first** broker normalize → lot size from equity × risk% × quality mult × AP mult → Governor reserve → OrderSend.
5. Thesis fields populated (bias, targets from PDH/PDL/MID when enabled, expected_next_leg strings).

### Management

1. **Quick Loss** every tick after age threshold if live R ≤ −threshold (fill-based R).
2. **TrailingEngine_Manage** every tick: evaluate post-entry HL/LH; structural trail only if post-entry confirmed and anchor ≠ ENTRY_EST; Hybrid/ATR if R ≥ `InpTrailActivationR` (0.35).
3. Optional target_1 exit (default off).
4. Flip / thesis exit on closed bars when enabled.

### Runtime evidence (supplied trail; treat as one sample, not universal law)

| Observation | Evidence class |
|-------------|----------------|
| Competition winners in sample dominated by **SWEEP** | FACT (log) |
| Top reject reasons: QUALITY_FLOOR, COOLDOWN, HTF_BIAS_MISMATCH, SPREAD | FACT |
| Exit mix heavy **EXIT_QUICK_LOSS**; wins often **EXIT_SL** (trail-stop hits) | FACT |
| `TRAIL_MODIFIED` reasons observed: **HYBRID only** (no STRUCTURAL in sample) | FACT |
| `POST_ENTRY_CONFIRM` count **0** in this log sample | FACT |
| `TRADE_SL_NOT_MODIFIED` dominated by ADVERSE_NO_STRUCTURAL and WAITING_POST_ENTRY_STRUCTURE | FACT |
| ATR trail often **blocked** (R below activation); candidates appear; some HYBRID modifies | FACT |
| All recorded closes in sample on **M1** | FACT |
| Symbols include XAUUSD, XAUUSD247, US100.F | FACT |

**Inference:** On M1, Quick Loss and Hybrid (when R ≥ 0.35) dominate outcomes; structural post-entry confirmation and structural trail did not meaningfully participate in this sample.

---

## 7. Desired behavior (future capability, not Phase 0 build)

- Explicit multi-role timeframe pipeline (D1 context → H1 structure/zones → M15 setup → M5 rejection → M1 execution) **if** architecture supports closed-bar isolation
- OB + FVG as **formal confluence setup** (not only score bonus), with deterministic rejection rules
- Thesis lifecycle that is **referenced by management**, not only logged at open
- Protection that advances after **evidence of thesis progress**, without ENTRY_EST-as-structure
- XAUUSD-focused forensic event schema for research (future, flagged)

---

## 8. Constraints

| Domain | Constraint |
|--------|------------|
| Risk | Preserve AP, Governor, risk %, OCP, Final-SL-first, adverse slippage handling |
| Execution | Broker stops/freeze, no silent post-size SL change |
| Data | Prefer closed candles for structure/signals; document any shift-0 usage |
| Scope | Do not rename EA; do not delete multi-symbol paths; do not raise gold risk arbitrarily |
| Process | Incremental: one component → compile → runtime → forensic → docs |

---

## 9. Non-goals (this phase and near-term)

- Profitability guarantees
- Volume Profile / POC implementation
- Fibonacci golden-zone strategy
- Full three-type FVG taxonomy productization
- Parameter optimization campaigns
- Rewriting the EA under a new name
- Weakening AP/Governor to force more trades
- Arbitrary fixed “2 ATR” universal stops as strategy replacement

---

## 10. Success criteria (for future changes)

A change is successful only if:

1. **Source** implements the stated contract.
2. **Logs** show the new stage events with deterministic fields.
3. **Invariants** (risk, Final-SL-first, adverse slip, AP identity) remain true.
4. **Before/after** behavior is comparable on the same symbol/TF sample.
5. No change is accepted on README claim alone.

For XAUUSD research specifically: success is **behavioral clarity** on gold (explainable accepts/rejects/manages), not a claim that gold is “better.”

---

## 11. XAUUSD as canonical research market

| Is | Is not |
|----|--------|
| Preferred instrument for deep engineering study | Proof of superior expectancy |
| Environment where V20 behavior differs from indices | Reason to delete US100 paths |
| Focus for future stage logging (`XAU_*` events) | License to increase risk% |
| Single coherent problem surface | A renamed product |

---

*Phase 0 — PRD only. No source modifications authorized by this document.*
