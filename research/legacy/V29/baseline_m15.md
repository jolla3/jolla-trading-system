# V20 HISTORICAL BASELINE_M15

**Phase:** 3 — Controlled M15 behavioral baseline  
**Status:** **BLOCKED — M15 runtime dataset not available in this environment**  
**Code/config:** not modified  
**Live funded account:** not touched  

Evidence labels: **OBSERVED** | **DIRECTLY CALCULATED** | **INFERRED** | **UNKNOWN** | **FUTURE HYPOTHESIS**

---

## 1. Dataset

| Item | Status |
|------|--------|
| Required symbol | XAUUSD |
| Required chart TF | **M15** |
| Required build | Unchanged V20 (same as HISTORICAL BASELINE_M1) |
| Required log | Full Experts trail with lifecycle / trail / funnel lines |
| Present in artifacts | **NO** dedicated M15 trail file |
| Extracted from existing `V20.0trail logs .txt` | **0** XAUUSD `TRADE_LIFECYCLE_OPEN` on M15 (**OBSERVED**) |
| Existing log opens by TF (XAUUSD) | M1 = 12, M15 = 0 (**DIRECTLY CALCULATED**) |

**This environment cannot attach V20 to MetaTrader 5 or capture a live/demo M15 Experts log.**  
Phase 3 measurement therefore **cannot proceed** until the operator supplies an M15 trail (suggested name):

```text
HISTORICAL_BASELINE_M15 — V20.0trail logs (XAUUSD-M15-YYYYMMDD).txt
```

Do **not** merge any future M15 file into HISTORICAL BASELINE_M1.

---

## 2. Configuration (target for the M15 run — do not change values “to get more trades”)

Use the **same inputs** as the M1 baseline run wherever possible:

| Area | Instruction |
|------|-------------|
| EA build | Same compiled V20 as M1 baseline |
| Symbol | XAUUSD |
| Chart period | **M15** |
| Magic / risk / QL / trail / HTF / quality | Unchanged from M1 baseline session |
| Account Protection reset | Leave **false** unless documenting a one-shot reset for a separate test |
| Live funded instance | **Do not** retarget; use demo or a dedicated research chart |

If any input differs from M1, record it in a **Configuration delta** table when the log is delivered. Until then: **UNKNOWN** whether M1 and M15 runs share identical inputs beyond build identity.

---

## 3. Candidate funnel

| Metric | HISTORICAL BASELINE_M15 |
|--------|-------------------------|
| MOMENTUM / SWEEP / NORMAL / BOS candidates | **UNKNOWN — no M15 log** |
| Quality / HTF / cooldown / spread / structural / invalid SL / governor rejects | **UNKNOWN — no M15 log** |

---

## 4. Trade reconstruction

| Metric | Value |
|--------|-------|
| Closed XAUUSD M15 trades reconstructable | **0** |
| Tickets / lifecycle fields | **N/A** |

---

## 5. R progression

All buckets (**&lt;0, 0–0.20, …, ≥1.00**): **UNKNOWN — no M15 trades**.

---

## 6. QL analysis

QL count, timing, MFE before QL, relation to BE/ATR/structure/invalidation: **UNKNOWN — no M15 log**.

---

## 7. Post-entry confirmation

| Metric | Value |
|--------|-------|
| POST_ENTRY_CONFIRM count | **UNKNOWN** |
| % trades confirmed | **UNKNOWN** |

**Cannot** choose among “never occurred / not logged / failed conditions / exited too early / unreachable / unknown” for M15 without data.

---

## 8. Structural trailing

Evaluations / candidates / modifications / anchors: **UNKNOWN — no M15 log**.

---

## 9. ATR/Hybrid

Evaluations / candidates / blocks / modifications: **UNKNOWN — no M15 log**.

---

## 10. Invalidation geometry

Entry–SL distance (price and ATR): **UNKNOWN — no M15 log**.  
M1 reference (from Phase 1/2, not M15): initial risk distance roughly **0.63–4.06** price units on the 12 M1 trades (**OBSERVED** on M1 only).

---

## 11. Trade duration

Min / max / mean / median: **UNKNOWN — no M15 log**.

---

## 12. M1 vs M15 comparison

Behavioral comparison table — M15 column cannot be filled:

| Metric | HISTORICAL BASELINE_M1 | HISTORICAL BASELINE_M15 |
|--------|------------------------|-------------------------|
| Candidates | Partial funnel in M1 log | **UNKNOWN** |
| Closed trades | 12 | **0 / UNKNOWN** |
| QL exits | 4 | **UNKNOWN** |
| EXIT_SL | 7 | **UNKNOWN** |
| MARKET_FLIP | 1 | **UNKNOWN** |
| Other exits | 0 | **UNKNOWN** |
| Median duration | ~25–40s class (M1 sample) | **UNKNOWN** |
| Mean duration | ~ minutes fraction (M1) | **UNKNOWN** |
| ≥0.20R / ≥0.35R / ≥0.50R / ≥1.00R | See baseline.md | **UNKNOWN** |
| POST_ENTRY_CONFIRM | **0/12** | **UNKNOWN** |
| Structural modifications | **0** | **UNKNOWN** |
| ATR/Hybrid modifications | Present when R≥0.35 | **UNKNOWN** |

| Management behavior | M1 | M15 | Evidence |
|---------------------|----|-----|----------|
| QL timing | ~29–108s (n=4) | **UNKNOWN** | M1 log only |
| Structural confirmation | 0/12 | **UNKNOWN** | M1 log only |
| Structural trail | 0 mods | **UNKNOWN** | M1 log only |
| ATR/Hybrid | Active above 0.35R | **UNKNOWN** | M1 log only |
| Initial-SL exits | Present | **UNKNOWN** | M1 log only |
| Flip exits | 1 | **UNKNOWN** | M1 log only |

**No profitability ranking.** No claim that M15 is better, worse, or “correct.”

---

## 13. What M15 resolves

**Nothing yet** — dataset missing (**OBSERVED** limitation of this environment).

---

## 14. What M15 does not resolve (even after a future log)

Even after an M15 log arrives, the following will still need care:

- Expectancy / “should have held” claims  
- Live vs research divergence  
- Whether D1 targets are appropriate profit objectives  
- Formal OB+FVG/rejection product questions (out of scope for Phase 3)

---

## 15. Limitations

1. **Cannot run MT5 from this sandbox** — no Experts log capture possible here.  
2. Existing trail contains **only M1** XAUUSD lifecycle opens.  
3. Parallel M5/M15 *chart* reject noise in the M1 log is **not** an M15 execution baseline.

---

## 16. Future hypotheses (not validated; not authorized)

- M15 may lengthen trade duration relative to M1 for the same build.  
- M15 may raise `POST_ENTRY_CONFIRM` rates because swing right-bars span more clock time per bar.  
- M15 may change invalidation distance distribution.  

All remain **FUTURE HYPOTHESIS** until HISTORICAL BASELINE_M15 exists.

---

## 17. Operator collection checklist (required to unblock Phase 3)

1. Attach **unchanged** V20 to **XAUUSD M15** (demo/research account preferred).  
2. Leave parameters aligned with M1 baseline.  
3. Run long enough to accumulate closed trades (do not tune for frequency).  
4. Export Experts log → place under `artifacts/` with a clear M15 name.  
5. Re-request Phase 3 analysis; do **not** mix with M1 file.

---

## 18. Explicit no-modification statement

```text
Source code modified:        NO
Configuration modified:      NO
Trading logic modified:      NO
PRD.md modified:             NO
Live V20 modified:           NO
ZIP created:                 NO
M15 trades invented:         NO
```

---

*Phase 3 document records a blocked measurement, not a completed M15 behavioral baseline.*
