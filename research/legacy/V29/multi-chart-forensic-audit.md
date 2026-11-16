# V29 Multi-Chart / Multi-Commodity Forensic Audit

**Audit date:** 2026-11-16  
**Audited branch:** `research/v29-source-audit-20261116`  
**Source import commit:** `76dbf7bb5334a844ca0c35687cd80eff750bd4c0`  
**Main source identity:** `V20.mq5` SHA-256 `38cfa8d9e7964f038e6779705ea4bdd7a8b194336d37be858082e4339bfb5e21`  
**Scope:** static source audit of multi-chart orchestration, account-wide protection, risk reservations, order/position reconciliation, and trade-close lifecycle.

This report is a source-level audit only. It does not claim compilation, Strategy Tester execution, demo/live runtime verification, or proof of the historical failure's exact runtime trigger. The imported V29 source files have not been modified.

---

## 1. Executive verdict

V29 is **one symbol per EA instance**, not one EA instance scanning multiple commodities.

- `V20.mq5::OnInit()` initializes market data with `Symbol()` and `Period()` (V20.mq5:35-40).
- The resulting global `g_symbol` is used by the market, signal, sizing, execution, position, and journal modules.
- No symbol-list input, Market Watch enumeration, or multi-symbol orchestration loop exists in the main EA path.
- The legacy README explicitly says the delivered build applies to a single-symbol EA and that multi-symbol operation was deferred (README.md:18-22).

MetaTrader's `OnTick()` is driven by new ticks for the chart symbol to which the EA is attached. Separate charts/EA instances are therefore the expected way to operate separate instruments. See the [MQL5 event-handler reference](https://www.mql5.com/en/docs/event_handlers).

V29 does contain **portfolio-level risk coordination**: the Account Risk Governor scans open positions across symbols that share the same account, server, and magic number. The PRD phrase “multi-symbol infrastructure remains” (PRD.md:23) describes this portfolio ledger, not a multi-symbol strategy engine. The README and PRD should be read together rather than treating that phrase as evidence of a multi-symbol signal engine.

**Operational conclusion:** one chart instance per distinct symbol is architecturally plausible, using the same magic number if the shared portfolio governor is intended to aggregate those charts. However, the current account-protection and reservation implementations are not sufficiently reliable to treat their account-wide limits as hard safety guarantees under concurrent chart activity.

If the historical failure was caused by expecting a single instance to trade multiple commodities, the source establishes an architectural mismatch. If the historical setup used one EA instance per instrument, the source identifies serious multi-chart weaknesses, but the original Experts/Journal error is still needed to identify the exact historical trigger.

## 2. Severity summary

| ID | Severity | Finding |
|---|---|---|
| V29-AUD-001 | P1 | Account Protection state is cached independently in each chart; cross-symbol loss streak/cooldown is stale |
| V29-AUD-002 | P1 | Account Protection and Governor file locks are check-then-create locks, not guaranteed atomic mutexes |
| V29-AUD-003 | P1 | Governor can approve an entry after reservation persistence fails; confirm/release persistence results are not enforced |
| V29-AUD-004 | P1 | Ambiguous OrderSend result returns the same failure sentinel as a rejected order; caller does not perform the promised adoption |
| V29-AUD-005 | P1 | Trade-close handler treats OUT and INOUT deals as full closure without checking the remaining broker position |
| V29-AUD-006 | P1 | No single-owner fence prevents duplicate EA instances on the same symbol/magic from managing and accounting for the same position |
| V29-AUD-007 | P2 | Reservation recovery associates positions using symbol/magic/time heuristics rather than an exact order/deal/position identity |
| V29-AUD-008 | P2 | Governor position capacity can silently truncate exposure; ticket identifiers are narrowed to 32-bit integers in persistence |
| V29-AUD-009 | P2 | Position state and trade journal filenames are symbol-only, not account/server/magic scoped |
| V29-AUD-010 | P1 | Account Protection load failure does not block entry checks; unknown historical protection state can fail open |
| V29-AUD-011 | P2 | Exposure calculation can count a position as zero risk when SL/economics are unavailable and no stored initial risk is present |
| V29-AUD-012 | P2 | Close accounting uses gross deal profit for streak logic even though net profit is calculated separately |

P1 means the defect can undermine a portfolio/risk/position safety invariant in a multi-chart deployment. P2 means conditional data integrity, recovery, or capacity risk that still needs correction before claiming robust multi-chart operation.

---

## 3. Detailed findings

### V29-AUD-001 — Account Protection is not a live shared account state

**Evidence**

- Each EA instance initializes its own module globals and calls `AccountProtection_Init()` (V20.mq5:62).
- The state file is shared through `FILE_COMMON` and keyed by login, server, and magic (AccountProtection.mqh:71-92).
- A close event is filtered by the current chart's `g_symbol` and `InpMagicNumber` (V20.mq5:211-215), then calls `AccountProtection_RegisterTradeClosed(profit)` only in that instance (V20.mq5:289).
- Entry checks read local module state through `AccountProtection_CheckDailyLimits()` and `AccountProtection_InCooldown()` (EntryEngine.mqh:124-130).
- `AccountProtection_Save()` writes the caller's in-memory state to the shared file; it does not first reload and merge the latest persisted state (AccountProtection.mqh:205-310).

**Failure mode**

Suppose the XAUUSD chart closes a losing trade. That chart increments its local streak and saves it. A US100 chart does not process that XAUUSD deal because its transaction handler filters for US100. Its local streak and cooldown remain unchanged. It can therefore pass its next entry check using stale state.

The reverse can also happen: a chart with stale memory later saves its own old counters and overwrites the newer values in the shared file. A shared filename does not make ordinary EA globals shared.

**Impact:** account-level daily/streak/cooldown protection is not reliably account-wide across symbols. A loss or cooldown on one instrument is not guaranteed to gate the next instrument's entry.

**Required correction:** make the persisted account state authoritative. Every protection decision/mutation must obtain a fresh, synchronized state snapshot, and updates must be merged/committed under a real account-scoped transaction. The protection check and risk reservation should be one coordinated entry gate, not separate stale reads followed by a later reservation.

### V29-AUD-002 — The two file-lock implementations are not guaranteed mutual exclusion

**Evidence**

- Account Protection: AccountProtection.mqh:152-200.
- Risk Governor: AccountRiskGovernor.mqh:130-172.

Both implementations do this pattern:

1. Check `FileIsExist(lock_name)`.
2. If absent, call `FileOpen(lock_name, FILE_WRITE...)`.
3. Write a chart/timestamp marker.
4. Close the file and return “lock acquired”.
5. On release, delete the path without verifying that the caller still owns that lock.

The stale-lock path also deletes the lock by filename after 10 seconds (Account Protection) or 12 seconds (Governor), without an ownership token or generation check.

MQL5 documents that `FILE_WRITE` creates a file or opens an existing file with its contents cleared. The existence check and open are separate operations, so the check-then-open sequence is not an atomic exclusive-create operation. The lock marker file is also closed immediately, leaving no open handle to enforce exclusive ownership. See [MQL5 File Opening Flags](https://www.mql5.com/en/docs/constants/io_constants/fileflags) and [FileOpen](https://www.mql5.com/en/docs/files/fileopen).

**Failure mode**

Two chart instances can both observe “no lock” before either has completed lock creation. The second open can succeed on the already-created file after the first closes it, truncating/replacing the marker. Both callers may then believe they own the lock. Separately, an old caller can delete a newer caller's lock when releasing by path after a stale-lock takeover.

**Impact:** simultaneous reservation or account-state writes can interleave despite the apparent lock.

**Required correction:** replace this with a genuinely atomic synchronization primitive and owner-token release. MQL5 provides `GlobalVariableSetOnCondition()`, documented as atomic and specifically suitable for mutex-style synchronization between EAs in one client terminal ([reference](https://www.mql5.com/en/docs/globals/globalvariablesetoncondition)). If coordination must span multiple terminal installations, a per-terminal global variable alone is insufficient; use a cross-terminal lock/store with defined atomic semantics.

### V29-AUD-003 — Governor reservation persistence failure does not stop entry

**Evidence**

- Governor reserve creates a `RESERVED` record and calls `AccountRiskGovernor_SaveUnlocked()` (AccountRiskGovernor.mqh:692-702).
- The function returns a reservation ID after that call without checking the save result.
- EntryEngine proceeds to `ExecutionEngine_SubmitEntry()` when the returned ID is positive (EntryEngine.mqh:885-899).
- `AccountRiskGovernor_Confirm()`, `Release()`, and `OnPositionClosed()` also call load/save routines without consistently enforcing their return values (AccountRiskGovernor.mqh:720-825).
- EntryEngine ignores the boolean result from `AccountRiskGovernor_Confirm()` (EntryEngine.mqh:989).
- Save replaces the persisted ledger by deleting the previous file and copying the temp file into the final path (AccountRiskGovernor.mqh:352-423). This is a best-effort replacement, not a transactional commit.

**Failure mode**

If writing or replacing the reservation ledger fails, `Reserve()` can still return a positive ID. The chart may submit an order even though its reservation is not durable. Another chart can then load the previous ledger and calculate available capacity without that reservation.

If confirmation fails after the broker has filled, EntryEngine still proceeds to initialize the local position. If release/close persistence fails, the shared ledger can remain stale or lose association with the real position.

**Impact:** the 1.0% aggregate and 0.5% same-symbol limits are not hard guarantees during persistence failures or concurrency.

**Required correction:** a reservation is successful only after its durable commit is verified. Confirmation must be mandatory or transition the entry into an explicit “filled but reconciliation pending / new entries blocked” state. Load/save failures must never be silently ignored by the reservation state machine.

### V29-AUD-004 — Ambiguous execution is returned as ordinary failure, and the caller does not adopt the position

**Evidence**

- ExecutionEngine handles TIMEOUT, PRICE_OFF, and REQUOTE by scanning positions for the same symbol/magic (ExecutionEngine.mqh:325-349).
- If a matching position exists, it logs “adopting - no retry” and returns `0` (ExecutionEngine.mqh:343-346).
- The function comment says the caller will use position discovery.
- In fact, EntryEngine treats `exec_result == 0` as failure, releases the reservation, clears `g_entry_in_flight`, and returns (EntryEngine.mqh:962-966).
- `PositionManager_WaitForNewPosition()` is called only after a nonzero execution result (EntryEngine.mqh:977).

**Failure mode**

If the server accepted the order but the terminal receives an ambiguous result, ExecutionEngine can find the position and return zero. EntryEngine then releases the reservation and exits without adopting the position into `g_position`. The live broker position can remain unmanaged by this EA instance. Because the local state still says flat, a later bar can enter the strategy path again.

If no position appears during the 200 ms check after a timeout, the code can proceed to retry without an order/deal-identity reconciliation. A delayed first fill and a retry fill can create duplicate exposure.

**Impact:** an accepted order can be mistaken for a rejected order; reservation state, local position state, and broker state can diverge.

**Required correction:** use distinct execution outcomes such as REJECTED, ACCEPTED, and UNKNOWN/RECONCILIATION_REQUIRED. UNKNOWN must never release risk or allow another entry. Reconcile using the originating order/deal and `DEAL_POSITION_ID` / position identifier, not only “any position with this symbol and magic”.

### V29-AUD-005 — Trade-close logic assumes every OUT/INOUT deal fully closes the position

**Evidence**

- OnTradeTransaction handles `DEAL_ENTRY_OUT` and `DEAL_ENTRY_INOUT` (V20.mq5:214-217).
- It then journals the close, registers Account Protection, removes the Governor position, and calls `PositionManager_MarkClosed()` unconditionally (V20.mq5:289-292).
- It does not verify that the broker position has no remaining volume.
- `PositionManager_ReconcileBrokerSL()` reads `broker_vol` but does not reconcile local lifecycle state against remaining volume (PositionManager.mqh:373-414).

MQL5 defines `DEAL_ENTRY_OUT` as an exit deal and `DEAL_ENTRY_INOUT` as a reversal; those values do not by themselves prove that no position remains. `DEAL_ENTRY_OUT_BY` is another close type and is not handled by this condition. See [MQL5 Deal Properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties).

**Failure mode**

A partial exit can produce an OUT deal while a residual position remains. The handler can clear local state, delete the per-symbol state file, and release Governor exposure even though broker exposure remains. An INOUT reversal can leave an opposite-direction position, yet the handler treats it as fully closed.

V29's own partial-close input is disabled by default, but manual/external partial closes and other account-side position changes remain possible.

**Impact:** residual or reversed broker exposure can become unmanaged and disappear from the portfolio ledger until some later reconciliation.

**Required correction:** reconcile the actual broker position by stable position identity and remaining volume after every close deal. Only mark fully closed when the broker confirms no residual position. Treat partial exits as lifecycle/volume updates, reversals as close-plus-new-direction transitions, and close-by deals explicitly. Process each deal idempotently by deal ticket.

### V29-AUD-006 — No ownership fence prevents duplicate same-symbol chart instances

**Evidence**

- Position ownership is defined by `POSITION_MAGIC == InpMagicNumber` and `POSITION_SYMBOL == g_symbol` (PositionManager.mqh:33-48).
- The invariant blocks only when more than one matching position exists (PositionManager.mqh:64-79).
- If there is one position, every chart instance attached to the same symbol and using the same magic sees exactly one match.
- Each instance recovers and manages that same position during its own OnInit (V20.mq5:67).
- Each same-symbol/same-magic instance also passes the same OnTradeTransaction filter (V20.mq5:211-215).

**Failure mode**

Two charts running V20 on the same symbol with the same magic can both consider the same broker position theirs. They can issue competing trailing/exit modifications and both process the same close deal, potentially writing duplicate journal records and incrementing account-protection streaks twice.

Different chart timeframes make the conflict worse: each instance has its own execution timeframe and structural state, but both can manage the same ticket.

**Impact:** one-position-per-symbol is enforced as a broker-position count, not as a single EA-instance ownership rule.

**Required correction:** either explicitly enforce one active EA owner per account/server/symbol/magic, or introduce a single symbol-level manager/lease with idempotent trade-event processing. A same-symbol chart must not be able to attach and silently share lifecycle ownership.

### V29-AUD-007 — Reservation recovery uses an ambiguous symbol/time heuristic

**Evidence**

- An expired reservation scans all broker positions for matching magic and symbol (AccountRiskGovernor.mqh:221-259).
- It accepts the first position whose `POSITION_TIME >= reservation.created - 2`.
- The stored `chart_id` is not used to prove order ownership in this matching path.
- No exact `DEAL_ORDER`, originating order ticket, or stable `POSITION_IDENTIFIER` is used to pair the reservation to the resulting position.

**Failure mode**

Two same-symbol chart instances entering close together can have multiple reservations and positions in the same time window. More than one reservation can be associated with the same first matching position. This can attach the wrong initial-risk amount to a ticket or later release more than one reservation when one position closes.

**Required correction:** persist the originating order/request correlation ID and reconcile that exact order to its deal and position identifier. Time proximity must not be the primary ownership key.

### V29-AUD-008 — Governor has hard capacity limits and identifier narrowing

**Evidence**

- `V20_GOV_MAX_RES=16` and `V20_GOV_MAX_POS=32` (AccountRiskGovernor.mqh:13-14).
- The live broker scan stops at 32 matching positions (AccountRiskGovernor.mqh:282-305) without a fail-closed overflow state.
- Reservation table full rejects new entries (AccountRiskGovernor.mqh:680-684).
- Persistent RES/POS lines cast IDs and position tickets to `int` before formatting (AccountRiskGovernor.mqh:384-400).

**Impact**

More than 32 matching open positions can be silently omitted from aggregate exposure. The 16-reservation limit rejects new entries once full. The `int` casts can truncate 64-bit ticket/identifier values; MQL5 exposes deal and position identifiers as 64-bit values, and position-ticket/identifier properties are distinct ([deal properties](https://www.mql5.com/en/docs/constants/tradingconstants/dealproperties), [position properties](https://www.mql5.com/en/docs/constants/tradingconstants/positionproperties)).

**Required correction:** overflow must block new entries and emit an explicit fatal risk-ledger state. Serialize tickets and identifiers as full-width 64-bit values with matching parse/format contracts.

### V29-AUD-009 — Position state and journals are not account-scoped

**Evidence**

- Position state uses `V20_State_<symbol>.txt` (PositionManager.mqh:116-119).
- The trade journal uses `V20_TradeJournal_<symbol>.csv` (TradeJournal.mqh:21).
- Neither filename includes account login, server, or magic. These files use the terminal-local Files sandbox rather than the shared account-scoped Governor/AP filenames.

**Impact**

Switching accounts or servers within the same terminal can reuse the same symbol state/journal files. A stale state file is deleted when no matching position is found on the current account (PositionManager.mqh:282-287). A coincidentally matching ticket can also make a prior account's state file appear relevant. Journals from separate accounts can be mixed into one CSV.

**Required correction:** namespace state and journal files by account login, server, magic, and symbol; validate that identity in the file contents before loading or deleting.

### V29-AUD-010 — Account Protection load failure is not an entry-blocking condition

**Evidence**

- On load failure, `AccountProtection_Init()` sets `g_ap_state_valid=false` and seeds memory from current equity/balance (AccountProtection.mqh:614-624).
- The entry path calls `AccountProtection_CheckDailyLimits()` but does not check `g_ap_state_valid` or require successful state restoration (EntryEngine.mqh:124).
- `AccountProtection_CheckDailyLimits()` evaluates the in-memory counters; it does not reject an invalid/unrestored state (AccountProtection.mqh:653 onward).
- First-ever bootstrap calls `AccountProtection_Save()` but ignores its return value (AccountProtection.mqh:342-360).

**Failure mode**

If the account-state file is corrupt, unreadable, or fails identity/schema validation, the EA can continue using current equity/balance and reset in-memory streak/stop flags. It does not know whether a prior daily stop, drawdown stop, or loss cooldown should still be active.

**Impact:** Account Protection can fail open precisely when its durable state is unavailable.

**Required correction:** invalid, missing-after-previous-existence, unreadable, or unpersisted protection state must reject new entries until a deliberate safe recovery or audited reset occurs. A first-ever bootstrap may be allowed only after its durable save succeeds.

### V29-AUD-011 — Unknown open-position risk can be counted as zero

**Evidence**

- `AccountRiskGovernor_PositionCountedRisk()` returns zero immediately when volume or SL is nonpositive (AccountRiskGovernor.mqh:175-188).
- Failed `OrderCalcProfit()` calls leave the calculated loss at zero (AccountRiskGovernor.mqh:194-216).
- `CalcExposure()` falls back to stored initial risk only when a positive stored value exists (AccountRiskGovernor.mqh:328-340).

**Impact**

If a broker position has no SL, or the ledger has lost the stored initial risk and both risk calculations fail, the Governor can count that position as zero monetary risk. Unknown exposure should not be treated as zero exposure.

**Required correction:** mark risk as UNKNOWN and fail closed (block new entries) until the position's risk is reconciled.

### V29-AUD-012 — Loss-streak logic receives gross deal profit, not net P&L

**Evidence**

- OnTradeTransaction calculates `net = profit + swap + commission` (V20.mq5:223-227).
- It passes `profit`, not `net`, to `AccountProtection_RegisterTradeClosed()` (V20.mq5:289).
- AccountProtection increments the loss streak only when its argument is below zero (AccountProtection.mqh:778-794).

**Impact**

A trade can have positive DEAL_PROFIT but negative net P&L after commission/swap; the current logic resets the loss streak instead of registering a net loss.

**Required correction:** define the account-protection outcome metric explicitly and pass the same verified net value used by the journal, including any deal fees that belong in the trade result.

---

## 4. Correct multi-chart operating model (after remediation)

The source's intended topology appears to be:

1. One V20 instance per distinct symbol.
2. All those instances use the same account, server, and magic number if they are meant to share the same Governor/AP namespace.
3. No duplicate V20 instance on the same symbol unless a symbol-level owner/lease is introduced.
4. Account Protection and Governor operate as genuinely shared, transactional account services.
5. Each instance owns only its own symbol's strategy/position lifecycle; the account ledger owns cross-symbol exposure.

This topology is **not yet certified safe by the present source** because findings AUD-001 through AUD-006 directly affect the shared safety/lifecycle model.

## 5. Remediation order

Do not start with strategy tuning or signal changes. The order should be:

1. **Safety gate and ownership:** enforce one owner per account/server/symbol/magic; make Account Protection state authoritative and fail closed on invalid state.
2. **Atomic account coordination:** replace both file locks; make Governor reserve/confirm/release durable, checked, idempotent state transitions.
3. **Order reconciliation:** distinguish rejected from ambiguous execution and correlate order → deal → position identifier.
4. **Position lifecycle:** process partial close, reversal, close-by, full close, and restart using actual remaining broker position state.
5. **Risk reconciliation:** unknown SL/economics, ticket-width, and capacity overflow must block entries rather than silently lower counted exposure.
6. **Persistence namespaces:** account/server/magic-aware position state and journals.
7. **Runtime evidence:** compile, unit/integration tests, then controlled demo tests with separate symbols and same magic. Keep LIVE trading disabled for these tests.

## 6. Minimum controlled test matrix

| Test | Setup | Required assertion |
|---|---|---|
| MCH-01 | Two distinct-symbol charts, same account/server/magic | Both reservations persist; aggregate cap never exceeded |
| MCH-02 | Two distinct-symbol charts, concurrent reservation attempt at cap boundary | Exactly one wins if only one reservation fits |
| MCH-03 | Close a loss on symbol A while symbol B is eligible | B sees the updated account-wide loss/cooldown/stop before it can reserve |
| MCH-04 | Force Governor temp-file open/write/replace failure | No order is submitted without a durable reservation |
| MCH-05 | Simulate OrderSend timeout where broker filled but result is ambiguous | Position is adopted; reservation retained; no retry/new entry |
| MCH-06 | Partial-close a position externally | Residual volume remains managed and risk remains counted |
| MCH-07 | Reverse a netting position | Old lifecycle closes and opposite residual position is adopted correctly |
| MCH-08 | Attach a second instance to the same symbol/magic | Second instance is rejected or demonstrably coordinated |
| MCH-09 | Start with invalid/unreadable AP state | New entries remain blocked |
| MCH-10 | Reconcile more positions than configured capacity | Explicit fail-closed overflow; no silent truncation |
| MCH-11 | Switch account/server in one terminal | State and journals are isolated; no cross-account recovery |

These tests must run in Strategy Tester or a dedicated demo account, not on the active LIVE account.

## 7. What remains unproven

This audit establishes source-level design and failure modes. It does **not** prove which defect caused the original historical multi-commodity run to fail. To attribute that event, correlate the original Experts/Journal logs with the V29 version actually compiled and attached at the time.

The imported phase notes also state `COMPILATION NOT VERIFIED`. The source snapshot must be compiled and tested before treating any current runtime behavior as evidence.

**Audit conclusion:** V29 has a single-symbol strategy engine with an intended cross-symbol account-risk layer. The multi-chart architecture exists in outline, but shared protection, locking, order reconciliation, and close lifecycle defects mean its account-wide risk guarantees are not yet trustworthy under concurrent operation.
