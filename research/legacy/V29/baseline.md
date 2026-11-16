# V20 Behavioral Baseline

**Phase:** 1 — measurement only  
**Source of truth:** supplied trail log `V20.0trail logs .txt`  
**Code baseline (not modified):** V20 tree as of Phase 0/1 docs (V24 HTF + V25 management observability)  
**Live funded account:** treated as a **separate** observation stream (not merged into this baseline)

Evidence tags used below: **OBSERVED** | **DIRECTLY CALCULATED** | **INFERRED** | **UNKNOWN** | **FUTURE HYPOTHESIS**

---

## Dataset

| Item | Value |
|------|--------|
| Log file | `artifacts/V20.0trail logs .txt` |
| Parsed lines / events | 33,241 / ~33,240 |
| Time span (log clock) | ~14:00 → ~23:58 (same log day, clock times only) |
| Chart tags in log | Mostly **M1**; some M5/M15/M30/H1 reject/noise events |
| `TRADE_LIFECYCLE_OPEN` (all symbols) | 27 |
| `Trade closed` (all symbols) | 27 |

**Sample limitations (OBSERVED / structural):**

- Single continuous log file; not a multi-day statistical universe.
- No guaranteed bar-by-bar R series—R progression uses logged lifecycle/SL-not-modified/ATR events where present.
- Clock times lack explicit calendar date in the line body (duration uses same-day second arithmetic).
- `XAUUSD` and `XAUUSD247` are **separate** symbols in the log.
- Live account activity is **not** included here.

---

## Symbols

| Symbol | Events (approx) | Closed trades |
|--------|-----------------|---------------|
| XAUUSD | 9,976 | **12** |
| XAUUSD247 | 7,577 | **7** |
| US100.F | 15,687 | **8** |

Primary analysis subject: **XAUUSD**.

---

## XAUUSD Trade Table

Twelve closed XAUUSD trades were reconstructable at ticket level (entry/exit/reason/R/net + management counters). Direction **BUY**, strategy **SWEEP** for all twelve in this sample (**OBSERVED**).

| Ticket | Entry t | Exit t | Dur (s) | Exit reason | Final R | Net | Max R logged | Hybrid SL mods* | Struct mods | Post-entry confirm | Wait-post logs |
|--------|---------|--------|---------|-------------|---------|-----|--------------|-----------------|-------------|-------------------|----------------|
| 131212268 | 15:39:00 | 15:40:09 | 69.2 | EXIT_SL | +0.65 | +13573.55 | 0.91 | yes | 0 | N | many |
| 131219966 | 16:04:01 | 16:04:30 | 29.4 | EXIT_QUICK_LOSS | −0.29 | −5898.28 | −0.06 | 0 | 0 | N | 0 |
| 131228568 | 16:31:00 | 16:31:24 | 23.9 | EXIT_SL | +0.68 | +15872.50 | 0.96 | yes | 0 | 0 | N | some |
| 131232148 | 16:37:00 | 16:37:51 | 50.4 | EXIT_QUICK_LOSS | −0.21 | −4445.08 | **0.29** | 0 | 0 | N | many |
| 131261162 | 17:44:00 | 17:44:30 | 30.5 | EXIT_QUICK_LOSS | −0.46 | −10129.65 | −0.07 | 0 | 0 | N | 0 |
| 131271269 | 18:16:00 | 18:16:11 | 11.3 | EXIT_SL | +0.20 | +2442.72 | 0.17 | yes | 0 | N | few |
| 131272060 | 18:19:00 | 18:20:49 | 108.1 | EXIT_QUICK_LOSS | −0.22 | −4623.81 | **0.20** | 0 | 0 | N | many |
| 131280525 | 18:44:00 | 18:44:25 | 24.9 | EXIT_SL | +0.40 | +8821.51 | 0.56 | yes | 0 | N | some |
| 131283030 | 18:54:00 | 18:54:13 | 13.2 | EXIT_SL | +0.43 | +20308.51 | 0.61 | yes | 0 | N | some |
| 131283628 | 18:56:00 | 18:57:01 | 60.8 | EXIT_MARKET_FLIP | +0.15 | +3149.89 | 0.35 | 0 | 0 | N | many |
| 131319166 | 21:29:00 | 21:29:23 | 23.1 | EXIT_SL | +0.18 | +3761.22 | 0.33 | yes | 0 | N | few |
| 131324268 | 21:57:00 | 21:57:01 | 1.1 | EXIT_SL | −1.00 | −17706.48 | −0.52 | 0 | 0 | N | 0 |

\*Hybrid modification presence inferred from ticket-scoped `TRAIL_MODIFIED` / `ATR_TRAIL_MODIFIED` activity (**DIRECTLY CALCULATED** at ticket filter level; exact unique modify count can double-count related log lines).

Fields often **UNKNOWN** at bar resolution: exact first timestamp of R≥0.20/0.35/0.50/1.00; BE execution; exit price always available via DEAL_OUT when ticket matched.

**Initial SL / risk distance:** present on `TRADE_LIFECYCLE_OPEN` for these tickets (**OBSERVED** pattern: Sweep + HTF bias + targets logged at open in V25-style lifecycle lines).

---

## Trade Lifecycle Findings

Typical observed path on XAUUSD M1:

```text
ENTRY (SWEEP, often HTF-aligned)
  → INITIAL PROTECTION (fixed initial SL)
  → MANAGEMENT LOOP every tick:
        ADVERSE → TRADE_SL_NOT_MODIFIED reason=ADVERSE_NO_STRUCTURAL
        or mild progress + no post-entry → WAITING_POST_ENTRY_STRUCTURE
        or R≥0.35 → ATR/Hybrid candidate → possible HYBRID TRAIL_MODIFIED
  → EXIT via EXIT_SL | EXIT_QUICK_LOSS | EXIT_MARKET_FLIP
```

**OBSERVED:** No XAUUSD (or any symbol in this log) `POST_ENTRY_CONFIRM` events.  
**OBSERVED:** No `TRAIL_MODIFIED` with `STRUCTURAL` on XAUUSD.  
**INFERRED:** Structural trail never became the decision-maker for exits in this sample.

---

## R Progression

Using max logged R per XAUUSD trade (lifecycle / not-modified / trail lines) plus final R:

| Bucket (max observed R) | Count (of 12) | Notes |
|-------------------------|---------------|--------|
| R < 0 | 3 | Immediate adverse / full SL |
| 0 ≤ R < 0.20 | 2 | |
| 0.20 ≤ R < 0.35 | 3 | Includes some later QL |
| 0.35 ≤ R < 0.50 | 1 | |
| 0.50 ≤ R < 1.00 | 3 | Winners with hybrid activity |
| R ≥ 1.00 | 0 | **OBSERVED** none in sample |

**Meaningful positive excursion then loss (ticket-level):**

| Threshold | Losers that showed max R ≥ threshold before exit | Tickets (examples) |
|-----------|--------------------------------------------------|--------------------|
| ≥ 0.20R | **2 / 5** losers | 131232148 (max~0.29→QL), 131272060 (max~0.20→QL) |
| ≥ 0.35R | **0 / 5** losers | — |
| ≥ 0.50R | **0 / 5** losers | — |
| ≥ 1.00R | **0 / 5** losers | — |

**DIRECTLY CALCULATED.**  
**INFERRED:** In this sample, most XAUUSD pain is **failure to develop past ~0.35R**, not large giveback after ≥0.50R.

---

## Quick Loss

| Metric | XAUUSD value | Class |
|--------|--------------|-------|
| QL exits | **4 / 12** (33%) | DIRECTLY CALCULATED |
| QL total net | **−25,096.82** | DIRECTLY CALCULATED |
| Non-QL exits | 8 / 12 | DIRECTLY CALCULATED |
| QL mean duration | ~54.6 s (n=4) | DIRECTLY CALCULATED |
| QL median duration | ~40.4 s | DIRECTLY CALCULATED |
| QL final R | −0.21 to −0.46 (and sample avg ~−0.30) | OBSERVED |
| Post-entry before QL | **0 / 4** | OBSERVED |
| Hybrid opportunity before QL | **0** hybrid mods on those 4 tickets | OBSERVED |
| Ever max R ≥ 0.20 before QL | **2 / 4** | DIRECTLY CALCULATED |
| Ever max R ≥ 0.35 before QL | **0 / 4** | DIRECTLY CALCULATED |

**Functional role in this sample (INFERRED from counts, not moral judgment):**

- **By number (XAUUSD):** not majority of exits (EXIT_SL is more frequent).  
- **By loss magnitude:** **dominant driver of negative PnL** among exit reasons.  
- **By timing:** fires on ~30–110s horizon; often before hybrid activation R and always before post-entry confirm in this log.  
- Classification vs architecture intent: behaves as **fast adverse terminator**; on M1 it can act as **de facto primary manager of losers**, which is stronger than “rare emergency only” (**INFERRED**).

---

## ATR / Hybrid

### XAUUSD symbol-level counters (**DIRECTLY CALCULATED**)

| Event | Count |
|-------|------:|
| ATR_TRAIL_BLOCKED | 2,371 |
| ATR_TRAIL_CANDIDATE | 254 |
| ATR_TRAIL_NO_IMPROVEMENT | 218 |
| ATR_TRAIL_MODIFIED | 31 |
| TRAIL_MODIFIED (HYBRID reason) | 62 |
| TRAIL_MODIFIED (STRUCTURAL) | 0 |
| TRADE_SL_MODIFIED | 31 |

Activation gate text ties blocks to **R below `InpTrailActivationR` (0.35)** (**OBSERVED** in message reasons).

| Metric | Value |
|--------|--------|
| R at candidate (n=254) | min 0.356, median 0.522, mean ~0.568 |
| R at HYBRID TRAIL_MODIFIED (n=62) | min 0.356, median 0.569, mean ~0.578 |

**Interpretation (INFERRED + OBSERVED):**

- ATR/Hybrid **does calculate and does modify** SL when R≥~0.35 and candidate improves.  
- Failure to modify is **primarily**:
  - **A. activation not ready** (R&lt;0.35) — dominant block count  
  - **A2. candidate no improvement** once active (218 NO_IMPROVEMENT)  
- **Not** primarily broker rejection in the aggregate counters above (broker invalid would appear as distinct TRAIL_BROKER_INVALID; not dominant in this XAUUSD tally).  
- **Not** structural gating of Hybrid (Hybrid is independent of post-entry in source; blocks are R-gate).  
- Structural policy **separately** blocks structural trail while waiting for post-entry.

---

## Post-Entry Structure

| Metric | XAUUSD | Class |
|--------|--------|-------|
| POST_ENTRY_CONFIRM events | **0** | OBSERVED |
| WAITING_POST_ENTRY_STRUCTURE logs | **1,075** | DIRECTLY CALCULATED |
| Trades with post-entry before exit | **0 / 12** | DIRECTLY CALCULATED |
| Time entry→confirm | **N/A** (no confirms) | OBSERVED |

**OBSERVED:** Profitable trades can accumulate **WAITING_POST_ENTRY_STRUCTURE** while Hybrid still trails (e.g. winners with hybrid mods and wait-post counts &gt; 0).  
**INFERRED:** Post-entry structural confirmation is **stricter / slower than trade lifetime on M1** in this sample.

---

## Structural Trailing

| Stage | XAUUSD count |
|-------|-------------:|
| STRUCTURAL TRAIL MODIFIED | **0** |
| STRUCTURAL in TRAIL_MODIFIED | **0** |
| EVALUATED / CANDIDATE (explicit structural candidate logs) | Not separately counted as distinct production tags beyond not-modified reasons |
| BLOCKED via WAITING_POST_ENTRY_STRUCTURE | 1,075 not-modified lines |
| BLOCKED via ADVERSE_NO_STRUCTURAL | 1,514 not-modified lines |
| ENTRY_EST as successful structural modifier | **Not observed** |

**OBSERVED:** Structural trailing **did not protect profits** and **did not contribute to exits** in this XAUUSD sample.

---

## Exit Reasons (XAUUSD)

| Reason | Count | % of 12 | Total net | Avg final R |
|--------|------:|--------:|----------:|------------:|
| EXIT_SL | 7 | 58.3% | +47,073.53 | +0.220 |
| EXIT_QUICK_LOSS | 4 | 33.3% | −25,096.82 | −0.295 |
| EXIT_MARKET_FLIP | 1 | 8.3% | +3,149.89 | +0.150 |

**OBSERVED / DIRECTLY CALCULATED.**  
No BE-as-exit-reason category appeared in close reasons. Target exits not observed.

---

## Candidate Funnel (XAUUSD)

Approximate funnel from log tags (**DIRECTLY CALCULATED** counts are event counts, not unique bars):

```text
COMPETITION_WINNER (SWEEP only): 21
TRADE_LIFECYCLE_OPEN / Trade closed:     12
```

**Top rejection reasons (XAUUSD event counts):**

| Reason | Count |
|--------|------:|
| QUALITY_FLOOR | 217 |
| COOLDOWN | 117 |
| HTF_BIAS_MISMATCH | 104 |
| SPREAD | 70 |
| INVALID_SL | 33 |
| NO_LTF_STRUCTURAL_TRIGGER | 33 |
| (many other gates at 25 each in funnel summary style) | 25 |

**OBSERVED:** Winners that reach competition are **SWEEP-only** in this XAUUSD slice.  
No recommendation to lower filters (Phase 1 is descriptive only).

---

## XAUUSD vs XAUUSD247

| Aspect | XAUUSD | XAUUSD247 |
|--------|--------|-----------|
| Closed trades | 12 | 7 |
| POST_ENTRY_CONFIRM | 0 | 0 |
| WAITING_POST_ENTRY logs | 1,075 | 526 |
| TRAIL_MODIFIED lines | 62 | 30 |
| Competition winners | SWEEP 21 | SWEEP 18 |
| Top rejects | QUALITY, COOLDOWN, HTF | COOLDOWN, QUALITY, HTF |

**OBSERVED:** Same qualitative management skeleton (no post-entry confirm; hybrid-capable; waiting-post present).  
**Not ranked** for quality or expectancy.

---

## XAUUSD vs US100.F

| Aspect | XAUUSD | US100.F |
|--------|--------|---------|
| Closed trades | 12 | 8 |
| POST_ENTRY_CONFIRM | 0 | 0 |
| WAITING_POST_ENTRY | 1,075 | 3,509 |
| TRAIL_MODIFIED | 62 | 14 |
| QL prominent in overall log | yes | yes (symbol-wide QL lines present) |

**INFERRED:** Absence of post-entry confirmation and reliance on hybrid R-gate / QL is **architecture-level**, not gold-only.  
**OBSERVED:** Absolute money and R path differ by instrument economics; do not interpret as superiority.

---

## Critical Findings

### Q1 — Does management often exit before post-entry structure can confirm?

**Answer: YES for this dataset.**  
**OBSERVED:** 0 post-entry confirms on 12/12 XAUUSD trades; exits in seconds–~2 minutes; 1,075 waiting-post logs without confirm.  
**INFERRED:** On **M1**, trade lifetime is frequently shorter than swing confirmation needed for post-entry HL/LH.

### Q2 — When ATR/Hybrid evaluates, why no SL modify?

**Primary causes (XAUUSD counts):**

| Code | Cause | Support |
|------|--------|---------|
| **A** | Activation not ready (R&lt;0.35) | 2,371 ATR_TRAIL_BLOCKED |
| **A** | No improvement once candidate exists | 218 ATR_TRAIL_NO_IMPROVEMENT |
| B | Structural/post-entry gating | Applies to **structural** path, not Hybrid |
| C | Broker rejection | Not dominant in XAUUSD aggregates |
| D | Invalid candidate | Not dominant labeled class |

When it **does** modify, R is typically **≥0.35** (median ~0.57) (**DIRECTLY CALCULATED**).

### Q3 — Is Quick Loss dominant on losing XAUUSD trades?

| Sense | Answer |
|-------|--------|
| By number of **all** XAUUSD exits | **No** (4/12); EXIT_SL more common |
| By number of **losing** XAUUSD exits | **Yes** (4/5 losers are QL; 1 full −1R SL) |
| By loss **magnitude** | **Yes** (QL −25.1k vs one −17.7k SL hit; QL is largest exit-class loss sum among pure loss reasons when grouping) |
| By **timing** | **Yes** on losers—sub-minute to ~2 minutes, before hybrid/post-entry |

### Q4 — Meaningful positive excursion before eventual loss?

Among 5 XAUUSD losers: **2** showed max R ≥ 0.20; **0** showed ≥ 0.35 before loss (**DIRECTLY CALCULATED**).  
**INFERRED:** Future management work should prioritize **getting quality directional progress** and **not only locking ≥0.5R runners**—giveback after deep profit is not the main pattern in this small sample.

---

## Unknowns

- Whether post-entry confirm rates rise on **M15/H1** charts (this log’s closes are M1-tagged).  
- Exact unique SL modify counts vs duplicate log lines.  
- Live funded account behavior vs this historical file.  
- Expectancy impact of any future rule change (**UNKNOWN** / not claimed).  
- Whether Sweep anchors could progress protection without new HL under a different contract (**FUTURE HYPOTHESIS** only).

---

## Future Hypotheses (not authorized changes)

1. A faster or TF-aware post-entry structural contract might allow structural trail to appear before QL on gold M1.  
2. Formal OB+FVG+rejection might change the entry set quality (untested).  
3. Chart TF choice may dominate management outcomes more than symbol choice.

---

## What Must NOT Be Changed Yet

- Risk %, Governor, Account Protection policy  
- Final-SL-first, adverse slip, fill-based R  
- Blind lowering of quality / HTF gates  
- Removing Quick Loss  
- Lowering `InpTrailActivationR` without a measured contract  
- Implementing OB+FVG, rejection, or VP/POC in this phase  
- Treating this baseline as proof of live expectancy  

---

## Sufficiency for first implementation

**Baseline is sufficient to choose a first implementation focus**, not sufficient to claim profitability effects.

**Recommended first implementation component (design order only):**  
**Log-only or measurement-stable post-entry / zone-interaction observability on the research TF**, or a **spec for rejection/zone-touch**—only after agreeing the research chart TF—because the measured gap is **management never reaches structural confirmation on M1**, not “ATR math missing.”

Alternatively, if implementation must touch behavior first: **do not start with entry-bonus changes**; start with **making post-entry structural progression achievable on the chosen TF**, with acceptance tests tied to `POST_ENTRY_CONFIRM` rate and exit mix—still requires a later explicit Phase 2 authorization.

---

*Phase 1 baseline document. No source or parameter changes.*
