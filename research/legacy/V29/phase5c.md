# V20 Phase 5C — Production Integrity, ATR, Lifecycle, Thesis

**Version:** 20.25 (phase name ≠ version bump)  
**COMPILATION NOT VERIFIED** in this environment (MetaEditor required)

---

## A. Source / report synchronization

| Claim (Phase 5B) | Actual source (verified) |
|------------------|--------------------------|
| TR-SMA fallback in MarketData | **Present** — `MarketData_ATRFromRatesEx` + `GetATR` path |
| Handle recovery | **Present** — `MarketData_EnsureATRHandle` with recreate throttle |
| ATR_DIAG state machine | **Present** — `ATR_ST_OK/FALLBACK/INVALID` + throttled diag |
| Invalid ATR = VOLATILITY | **Fixed in source** — Entry uses `REJECTED: DATA_UNAVAILABLE` |
| Funnel DATA_UNAVAILABLE | **Present** in FunnelStats |
| Trail spam throttle | **Present** — `TRAIL_STATE` / class change only |
| TradeThesis fields | **Present** on PositionState / TradeThesis |
| Position lifecycle stages | **Present** — `ENUM_POSITION_STAGE` + lifecycle logs |

**Discrepancy root:** If the terminal still prints `Invalid ATR (<=0) - rejecting as abnormal broker data`, the **running .ex5 was built from older source**. That exact string is **gone** from current VolatilityFilter.mqh.

---

## B. ATR forensic diagnosis

**Symptom:** Live path returned 0 → gate rejected every bar; hist research used temporary `iATR` and showed ATR≈2.8–3.5.

**Root causes (combined):**
1. `CopyBuffer(g_atr_handle)` failed or returned EMPTY/0 while hist path still worked.
2. Failure was classified as **VOLATILITY** (strategy) instead of **DATA** (infrastructure).
3. Possible handle not ready (`BarsCalculated` low) after attach/TF change on XAUUSD247.

**Not the cause:** “Gold has no volatility” — research and live trade 132172734 both show ATR≈2.86–2.89.

---

## C. ATR recovery implementation

```text
GetATR(shift)
  → EnsureHandle (recreate if BarsCalculated weak; throttled)
  → CopyBuffer shifts {requested, 0/1, 2}; accept finite > 0
  → else TR-SMA from CopyRates (same symbol, same exec TF, closed bars)
  → else 0 + ATR_STATE INVALID (throttled)
```

- Never fabricates ATR.
- Never substitutes another timeframe.
- Fallback uses TR = max(H-L, |H-Pc|, |L-Pc|) averaged over `g_atr_period`.

---

## D. ATR diagnostic state machine

| State | Meaning |
|-------|---------|
| OK | iATR buffer valid |
| FALLBACK | TR-SMA in use |
| INVALID | Both failed |

Logs: `[ATR_DIAG]`, `[ATR_STATE] RECOVERED|FALLBACK|INVALID` — **state-change / 60s throttle**, not every tick.

---

## E. Live vs historical ATR

| Path | Method |
|------|--------|
| Live | `g_atr_handle` → CopyBuffer → TR-SMA fallback |
| Hist research | Local `iATR` / rates in assembler |

Values need not match bit-for-bit (Wilder vs SMA). Both must be **> 0** when history exists. Cross-check helper: `MarketData` diagnostics on init.

---

## F. Gold live rejection analysis (latest log era)

| Rejection | Class | Notes |
|-----------|-------|-------|
| DATA_UNAVAILABLE (after fix) | DATA_ERROR | Missing ATR |
| Old VOLATILITY on ATR=0 | Misclassified | Fixed in source |
| NO_LTF_STRUCTURAL_TRIGGER | STRATEGY | MOMENTUM/NORMAL win without BOS/SWEEP |
| QUALITY_FLOOR | STRATEGY | Soft floor policy |
| HTF_BIAS_MISMATCH | STRATEGY | Direction vs D1 bias |
| Min-lot risk | RISK | 1500 account economics |

Do **not** loosen structural / quality / HTF gates.

---

## G. Position lifecycle — ticket 132172734 (XAUUSD M1 ~17:35)

| Field | Value |
|-------|-------|
| Strategy | SWEEP BUY score 73, event_id 38 |
| Fill | 4261.68, SL 4259.53, risk_dist ≈ 2.15 |
| ATR | 2.86–2.89 (**valid**) |
| Gate | structural_trigger=Y, HTF LONG match |
| Max R observed | **≈ 0.316** (< 0.35 activation) |
| Min R | ≈ -0.80 |
| post_entry_confirmed | **N** throughout |
| Trail | `TRAIL_NOT_ELIGIBLE` / R_BELOW_InpTrailActivationR |
| Exit | **EXIT_QUICK_LOSS** |

**Sequence (evidence):**
```text
ENTRY → never reached +0.35R → no ATR trail eligibility
→ no post-entry structure confirm → adverse → Quick Loss
```
**Not** “ATR trail too slow.” Trail was **correctly ineligible**.

---

## H. Profit-lock / trailing classification

| Class | This ticket |
|-------|-------------|
| TRAIL_NOT_ELIGIBLE | **Yes** (R max 0.316 < 0.35) |
| TRAIL_ELIGIBLE_BUT_BLOCKED | No |
| TRAIL_CANDIDATE_NOT_IMPROVING | No |
| TRAIL_MODIFICATION_FAILED | No |

Spam of `ATR_TRAIL_BLOCKED` / `TRADE_SL_NOT_MODIFIED` is **noise**; source now prefers state-transition logs.

---

## I. Quick Loss analysis

- Exit at adverse R while trail never armed is **consistent** with QL protecting a failed early move.
- **No parameter change** in Phase 5C.
- Future change requires distribution of MAE / time-to-0.5R on larger sample — not this single ticket.

---

## J. Trade Thesis architecture (target)

```text
HTF CONTEXT → LIQUIDITY → SWEEP/BOS → DISPLACEMENT
→ OB/FVG location → RETURN → REJECTION → CONFIRM → ENTRY
→ POSITION THESIS → PROTECTION → COMPLETION/INVALIDATION → EXIT
```

Live PositionState carries strategy, HTF, trigger, expected_leg, invalidation, targets, trail_class, lifecycle stage.

---

## K. Strategy responsibility map

| Module | Contributes |
|--------|-------------|
| HTFContext | Bias, PDH/PDL/MID — **context** |
| Sweep | Liquidity event — **trigger evidence** |
| BOS | Structure break — **trigger evidence** |
| FVG/OB | Zones — **location** (not score-only endgame) |
| Quality | Ranking among candidates |
| Normal/Momentum | Optional path; still gated by structural policy when HTF on |
| Risk/AP/Gov/Exec | Safety — **unchanged** |
| Research | Offline features — **no outcome leakage to live** |

---

## L. Historical → strategy bridge

Research may expose: sweep, displacement, fvg, ob, rejection **features at T**.  
Must **never** expose future_mfe / path into EntryEngine.

---

## M. Error taxonomy

| Class | Example |
|-------|---------|
| DATA_ERROR | ATR invalid / DATA_UNAVAILABLE |
| CONFIG_ERROR | bad point/tick economics at init |
| BROKER_ERROR | OrderSend retcode, SL modify fail |
| EXECUTION_ERROR | fill/slippage path |
| STRATEGY_REJECTION | NO_LTF_STRUCTURAL, QUALITY, HTF mismatch |
| RISK_REJECTION | min lot vs budget, governor |
| POSITION_MGMT_STATE | TRAIL_NOT_ELIGIBLE, QL exit |

---

## N. Log-noise reduction

- ATR: state transitions + ATR_DIAG throttle  
- Trail: class/stage change only  
- Keep OPEN/EXIT/THESIS/GOVERNOR forensic lines  

---

## O. Compilation

```text
COMPILATION NOT VERIFIED
```

Operator must compile in MetaEditor and reattach.

---

## P. Remaining blockers

1. **Deploy current source** — if old .ex5 still runs, old ATR spam continues.  
2. Coherent **return+rejection** live entry still incomplete (architecture only).  
3. Live vs hist detector parity unproven.  
4. Account size / min-lot economics for small funded accounts.  
5. QL / activation thresholds need evidence study before change.

---

## Q. Phase 5D recommendation

1. Confirm ATR_STATE OK/FALLBACK on XAUUSD + XAUUSD247 after recompile.  
2. Lifecycle metrics dataset (MAE, max R, time-to-0.35R) for QL study.  
3. Thesis coordinator that **requires** sweep/BOS + zone interaction without loosening gates.  
4. Keep research offline.

---

## Change control (Phase 5C production integrity)

```text
PRIMARY FILES:
  Market/MarketData.mqh          ATR contract + TR-SMA + diag
  Filters/VolatilityFilter.mqh   DATA ≠ VOLATILITY
  Signals/EntryEngine.mqh        REJECTED: DATA_UNAVAILABLE
  Diagnostics/FunnelStats.mqh    DATA_UNAVAILABLE counter
  Trading/TrailingEngine.mqh     trail class / lifecycle throttle
  Core/V20Enums.mqh              ATR_ST / TRAIL_CLASS / POS stages
  Core/V20Types.mqh              thesis fields

RISK % / QL / TrailActivationR / structural gates: UNCHANGED
LIVE FORCED TRADES: NO
```

## Operator checklist

1. MetaEditor compile V20.mq5  
2. Remove EA → reattach on XAUUSD M15 and XAUUSD247 M1  
3. Expect: no `Invalid ATR (<=0) - rejecting as abnormal broker data`  
4. Expect: either silent OK ATR, or rare `ATR_STATE FALLBACK` / `ATR_DIAG`  
5. If ATR still 0 after fallback: `DATA_UNAVAILABLE` (data class), not VOLATILITY  
6. Set `InpHistoricalResearchScan=false` for production runs  

