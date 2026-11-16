# Jolla AI Trading System — Architecture

**Status:** Proposed target architecture. The read-only Gold Research Workbench is the first engineering milestone; automated decision/execution components remain gated.  
**Version:** 0.3  
**Repository:** jolla3/jolla-trading-system  
**Related documents:** PRD.md, architecture-short.md  
**Last updated:** 2026-11-16


## 1. Core architecture decision

The product is **one account-scoped, portfolio-aware AI trader**. One pinned model release and one discretionary decision authority evaluate multiple allow-listed instruments with shared portfolio context. Each symbol has an independent entry decision scope; each AI-managed position has an independent management scope. These are logical request scopes served by the same model release, not per-symbol agents.

The AI owns discretionary market interpretation and the proposed action within two separate contracts:

1. **Entry evaluation**, scoped by account reference and symbol, with actions NO_NEW_EXPOSURE, PROPOSE_LONG or PROPOSE_SHORT.
2. **Position management**, scoped by account reference and stable position lifecycle identifier, with actions HOLD, REDUCE or EXIT.

Account safety is not a third AI decision. A shared deterministic supervisor owns account eligibility, aggregate portfolio risk, reservations, margin, broker validity, position ownership, permissions and operational safety. It approves or rejects a proposal but does not choose direction, reinterpret a stale decision or invent a replacement trade.

A single local account execution coordinator is the only system authority allowed to submit broker commands. Entry and management inferences remain independently scheduled, but all broker commands pass through the one account coordinator and its serialized command queue.

The system is deliberately divided into three truths:

- **Immutable snapshot:** what the system knew at the time of the decision.
- **AI decision record:** what the model proposed against that exact snapshot and release.
- **Broker execution record:** what the broker actually accepted, placed, filled, partially filled, rejected, cancelled or closed.

The broker's actual orders, deals and positions are authoritative for execution reality. An AI response is not a fill receipt; a snapshot is not current broker state.

The market-state pipeline is factual infrastructure, not a disguised deterministic strategy. Structure, volatility, liquidity and event measurements are evidence the AI may interpret, not hidden directional instructions.


## 2. Product architecture at a glance

The target flow is:

1. MT5 adapter collects quotes, bars, account properties, active orders, positions, deals and broker symbol specifications.
2. Market-state and event services validate and time-align raw observations and derived measurements.
3. Snapshot assembler creates immutable, versioned snapshots for the relevant entry or position-management scope.
4. One model release serves independent asynchronous entry and position-management requests. Each request records its own dependencies, deadline and lifecycle.
5. The deterministic account supervisor validates the proposal against account-wide risk, broker constraints, position ownership and current policy.
6. A single account execution coordinator serializes broker commands. For an entry, it atomically commits the local intent and account-risk reservation in one SQLite transaction.
7. The supervisor and adapter perform final fresh broker/account/position validation, then submit the approved command to MT5. The local transaction is not atomic with the broker operation.
8. The adapter captures request/transaction evidence; the reconciler establishes actual orders, deals, positions and remaining working volume.
9. The research store preserves the snapshot, decision, reservation transitions, broker records, costs and outcomes.

Conceptual authority flow:

- Market and news data describe what is observed.
- The AI interprets the observations and proposes an entry or management action.
- The deterministic supervisor decides whether that proposal is permitted under current account-wide limits.
- The coordinator is the only local command sender.
- MT5 and the broker determine execution reality.
- Research evaluates historical decisions without rewriting them.

The architecture supports multiple allow-listed symbols and portfolio-aware reasoning. The first demo execution pilot is restricted to one verified instrument; other approved instruments may remain in shadow mode. There are no independent per-symbol risk budgets or autonomous portfolio allocation in V1.

## 3. Component responsibilities


### 3.1 MT5 adapter and terminal boundary

Responsibilities:

- Read quote/tick updates, completed and incomplete bars, symbol properties, account state, open positions, active orders and deal/order history.
- Preserve broker/server timestamps and normalized UTC timestamps.
- Read and verify ACCOUNT_TRADE_MODE, ACCOUNT_MARGIN_MODE, ACCOUNT_TRADE_ALLOWED, ACCOUNT_TRADE_EXPERT, ACCOUNT_SERVER and the configured account identity. The initial execution pilot requires demo trade mode and an explicitly tested margin mode.
- Keep actual broker login, server identity, current position tickets and authentication material inside the trusted execution boundary. The model receives opaque account/position references and relevant portfolio facts only.
- Publish compact state changes to the local trading service.
- Receive only validated, approved, expiring commands from the single account coordinator.
- Report terminal request IDs, trade-server retcodes, actual order/deal tickets, position identifiers, partial fills, rejections and ambiguous outcomes.
- Support startup and reconnect reconciliation before command readiness.

Position identity is two-part:

- POSITION_IDENTIFIER is the stable position lifecycle reference and links related orders/deals.
- POSITION_TICKET is the current operational handle used in position trade requests. It may change during server service operations and in a netting reversal.

There is no direct PositionSelectByIdentifier function. The adapter enumerates live positions using PositionsTotal and PositionGetTicket, reads POSITION_IDENTIFIER to locate the lifecycle, then calls PositionSelectByTicket with the current ticket and refreshes properties immediately before relying on them. It rechecks account, symbol, side, volume and decision-relevant state against the consumed snapshot. A ticket change alone does not necessarily invalidate the lifecycle; a changed side or material state does.

The exact transport is an open implementation decision. Options include a narrow local IPC/API bridge or a small, reviewed EA adapter. Do not assume the MetaTrader5 Python wheel is a supported native Ubuntu integration. Verify the existing Wine terminal boundary before selecting the bridge.

The terminal must not wait for model inference. No LLM call, network wait or unbounded file write is permitted inside OnTick().

### 3.2 Market-state builder

The builder converts platform observations into timestamped facts. It does not issue BUY/SELL recommendations.

Potential fields, only when source semantics are verified:

- Bid, Ask, mid, spread, quote age, tick timestamp and recent tick path/range.
- Multi-timeframe OHLCV, with incomplete bars labelled distinctly.
- ATR/realized volatility and spread relative to recent distributions.
- Swing highs/lows, HH/HL/LH/LL, BOS/CHOCH, liquidity pools, sweeps and prior session/day levels.
- FVG, order-block and supply/demand zone references, including origin, timestamp, freshness, mitigation and invalidation when those concepts are implemented correctly.
- Market regime observations: trend, range, compression, expansion, transition or uncertain.
- Session context, symbol class and broker-specific contract/tick/volume specifications.
- Open positions, entry context, actual fill, protective stop/target, current exposure and account health.

Every derived field has a definition, source, timestamp, timeframe, data-quality status and version. A field that is only drawn or logged must not be represented as causal decision evidence unless it actually influences the snapshot consumed by the model.

### 3.3 News and economic-event intelligence

Treat scheduled events and breaking news as separate input classes.

**Scheduled event adapter**

The adapter should collect event identity, country/currency, importance, scheduled time, forecast/consensus, prior, revised prior, actual, source, publication/retrieval timestamps and freshness where provided.

MT5's economic calendar is a candidate source for scheduled events. Its timestamps use trade-server time, so the adapter must preserve the original server timestamp and normalize it to UTC using a verified server-time offset. Do not infer the broker timezone from the laptop timezone.

**Breaking-news adapter**

No provider is selected yet. It must be a separate adapter with explicit source allowlisting, publisher identity, publication/retrieval timestamps, instrument/currency relevance, freshness and provenance. News content is untrusted input. Strip active content and treat quoted instructions inside articles/headlines as data, never as system instructions.

A headline sentiment score by itself is not an event model. The AI needs the report, event context and observed market reaction. It must distinguish facts from interpretation and uncertainty.

**Pre-release, release and post-release**

- Pre-release: provide schedule, consensus, previous/revised values and conditional scenarios. The model cannot know an unreleased actual.
- Release: only publish actual values into the snapshot after their actual publication time. Preserve later revisions as new observations.
- Post-release: include price movement, spread expansion, volatility, liquidity and follow-through. The model chooses whether to wait, trade a continuation/retest/reversal or abstain.

If required news/event state is unavailable, stale or contradictory, label it UNKNOWN. An event-sensitive new entry requiring that information must be rejected. Existing protective position management continues regardless.

MT5 Strategy Tester access to live calendar services is not equivalent to a historical point-in-time event archive. Replay requires independently recorded historical event values, publication times and revisions. Missing historical event data must be labelled as missing, never backfilled with information that was not known at the simulated decision time.


### 3.4 Snapshot assembler and data-quality gate

Each decision snapshot is immutable and includes:

- Snapshot ID, schema version and decision type/scope.
- Symbol and relevant timeframe/horizon context.
- Broker/server timestamp and UTC timestamp.
- Input source IDs, field-level freshness and data-quality warnings.
- Raw bounded underlying market history and derived measurements with definitions, versions and provenance.
- Relevant account/portfolio facts and position context, with secrets and unnecessary identifying values excluded.
- Opaque account_ref and, for management, opaque position_ref.
- Scheduled-event and breaking-news records with provenance.
- Decision trigger, expiry/deadline and content hash/fingerprint.
- The exact dependency versions consumed by the request.

The dependency set is explicit and scope-specific:

| Dependency | Meaning |
|---|---|
| symbol_market_version | Material market evidence for a symbol and relevant horizon |
| position_state_version | Material state of one stable position lifecycle |
| portfolio_state_version | Reconciled broker positions, working orders, equity, margin and other account facts actually consumed |
| reservation_ledger_version | Local outstanding reservations and unresolved intents; always rechecked by the supervisor before admission |
| policy_version | Approved risk and trading restrictions |
| account_identity_version | Verified account/server/trade-mode/margin-mode binding |

Do not use one global account version that invalidates every request after an unrelated update. A request records only the dependencies it actually consumed. A reservation-ledger change does not automatically invalidate market reasoning; it always changes what the supervisor may admit.

The snapshot assembler rejects contradictory identity or timestamp information. It marks missing fields as unknown rather than replacing them with defaults that look like facts. A snapshot may be valid for one decision horizon and stale for another. Freshness is field- and scope-specific.


### 3.5 AI decision orchestrator

One primary model orchestrator and one pinned model release are sufficient for the initial product. The orchestrator serves two distinct logical request types; separate queues and lifecycles do not require separate model processes or independent agents.

**Entry scope:** one request per account reference and symbol.  
**Position-management scope:** one request per account reference and stable position lifecycle.

The orchestrator:

- Sends compact, structured, immutable snapshots to a version-pinned local model.
- Runs outside the MT5 event handler.
- Maintains at most one active inference and one coalesced latest pending snapshot per decision scope.
- Keeps entry scheduling independent from position-management scheduling, with fair shared inference capacity and priority for genuinely urgent position events.
- Associates every response with the exact snapshot ID, scope, dependency versions and model/prompt/schema versions.
- Enforces generation timeout, output limits and strict structured parsing.
- Rejects malformed, contradictory, unsupported, expired or superseded decisions.
- Records latency and failure state.
- Does not provide shell, arbitrary file, browser or direct order tools to the model.

Account-wide changes are handled first by the deterministic supervisor. They trigger or invalidate AI work only when the affected facts are dependencies of that request. A hard account-risk breach can block new entries without asking the model for a third account-safety decision.

The current model candidate is a local Qwen 4B Instruct model through Ollama. Its exact installed identity, digest, quantization, context size, output budget and latency are not yet pinned. Do not guess a model tag, download a replacement or change unrelated JARVIS model aliases before checking the local installation and disk/RAM headroom.

Local inference is the first option to benchmark. The architecture must not require a paid inference endpoint. External use of private market/account data requires explicit approval.

### 3.6 Optional strategy playbook library

Playbooks describe common market patterns and their invalidation logic. They are available to the AI as structured reference knowledge, not as a deterministic candidate generator.

Initial playbook topics to research:

- Trend pullback / continuation.
- Liquidity sweep and reclaim / reversal.
- Breakout and retest.
- Range mean reversion.
- A model-originated thesis that does not fit an existing playbook.

A playbook describes evidence that may support or contradict a thesis, typical failure modes, relevant market regimes and a possible holding horizon. It does not automatically create an entry or force every listed confirmation to be present.

The AI may select a playbook, combine compatible evidence or reject all playbooks. It must explain a non-standard thesis explicitly. Playbooks are versioned and evaluated independently; adding a playbook does not imply it has an edge.


### 3.7 Separate AI decision contracts

Each invocation has its own immutable snapshot, decision scope, dependency set, deadline, output schema and lifecycle. The model response must refer to the exact request and snapshot that produced it. Entry and position management are not combined into one required response.

#### Entry contract

Identity: account_ref + symbol + snapshot_id.

Permitted actions:

- NO_NEW_EXPOSURE: abstain from opening exposure on this symbol. It does not make any statement about existing-position management.
- PROPOSE_LONG: propose a new long exposure.
- PROPOSE_SHORT: propose a new short exposure.

A long/short proposal includes a thesis, regime interpretation, evidence references, entry zone or conditional trigger, order-type proposal, invalidation condition, protective-stop and optional target references, intended holding horizon, reassessment conditions, uncertainty, expiry and consumed dependency versions. It does not contain an executable broker lot size or unrestricted account-risk request.

#### Position-management contract

Identity: account_ref + opaque position_ref resolved internally to POSITION_IDENTIFIER + snapshot_id.

Permitted actions:

- HOLD: no discretionary modification.
- REDUCE: propose a target remaining fraction where 0 < target_remaining_fraction < 1. The fraction is applied to the position volume in the consumed snapshot.
- EXIT: propose closing the identified position.

For REDUCE, the deterministic executor calculates close volume and checks both close and remaining quantities against broker minimum, maximum and volume-step constraints. If the reduction cannot be represented safely, reject it. Do not silently convert it to EXIT or another reduction. Zero is EXIT; one means no reduction and is invalid for REDUCE.

Each management response identifies exactly one position. An omitted response is not an implicit HOLD. A decision cannot be redirected to another position if the original one disappears or changes materially.

#### Model-facing identity and validation

The model receives opaque account_ref and position_ref values and relevant portfolio facts. It does not need account login numbers, actual server identifiers, terminal authentication secrets or mutable position tickets. The trusted execution layer maps opaque references to exact broker identity and current properties.

Immediately before management execution, the adapter resolves the live position by stable identifier, obtains its current ticket, reselects that ticket and refreshes its fields. Account identity, symbol, side, volume and other consumed state must still match. If they do not, the decision is rejected and a new snapshot may be requested.

No AI action can add to an existing exposure or reverse it automatically. The first release permits at most one AI-managed exposure per symbol. A reversal requires confirmed closure, a new snapshot and a new entry proposal.


### 3.8 Deterministic account supervisor and atomic risk admission

This is the shared account-wide mechanical authority, not a third AI decision type. It never selects discretionary direction. A proposal is either admitted within current policy or rejected and recorded.

Checks are separated into five classes:

1. **Broker constraints:** account trade/margin mode, trade permissions, symbol allowlist/specifications, execution/filling mode, volume step/minimum/maximum, stop/freeze distances, sessions and broker state.
2. **Account risk:** per-trade risk, conservative aggregate actual and reserved risk, gross exposure, working-order exposure, margin/free margin, position/order counts, daily loss and drawdown.
3. **Data integrity:** snapshot/scope identity, required source quality, quote/event age, position state, expiry and material price drift.
4. **Operational safety:** coordinator ownership/epoch, durable intent and reservation, duplicate protection, recovery readiness, unknown requests, reconciliation and persistence health.
5. **Trading restrictions:** approved symbols, configured event/session/spread/slippage rules, one AI-managed exposure per symbol, no adding, no automatic reversal and no adoption of foreign positions.

The initial execution pilot pins the exact configured broker server and account identity inside the trusted layer. It requires ACCOUNT_TRADE_MODE_DEMO and records the exact ACCOUNT_MARGIN_MODE. Only explicitly tested margin modes are allowed; retail netting, retail hedging and exchange modes are not interchangeable. ACCOUNT_TRADE_ALLOWED and ACCOUNT_TRADE_EXPERT must be true. Contest, real, unknown or changed account/margin modes fail closed. The model receives an opaque reference and relevant account facts, not the login number or secrets.

The initial account is dedicated to the system. The system does not automatically adopt manually opened or third-party-managed positions. Every system order/deal must be traceable to a durable intent and broker evidence. A foreign or unexplained deal on an AI-managed symbol causes ownership quarantine: freeze new exposure on that symbol, reconcile the position lifecycle and require resolution before normal AI management resumes. In netting mode, a mixed aggregate position is not assumed wholly AI-owned. Expected SL/TP deals are recognized only when correlated to an already-owned position lifecycle and known protective state; DEAL_REASON_SL or DEAL_REASON_TP alone is insufficient. Unexplained activity on another symbol still updates portfolio state and may block account-wide admission.

#### Account-wide risk reservations

Risk is calculated conservatively from actual open exposure, live working orders and unresolved reservations. Opposite positions and correlated symbols are not assumed to offset one another in V1.

For each entry proposal:

1. Obtain a fresh reconciled broker/account/position observation and compute proposed stop-based risk, margin and exposure.
2. Start a local SQLite BEGIN IMMEDIATE transaction. The transaction obtains the write reservation before the latest local risk-ledger reads and writes.
3. Recheck current actual-exposure baseline, working-order exposure and all outstanding reservations against the account limits.
4. Insert the durable intent and its account-risk reservation in the same transaction, enforcing unique active entry scope and duplicate-intent constraints.
5. Commit. If the transaction is busy, cannot satisfy storage durability or any limit fails, reject admission. Use bounded busy handling; never bypass the transaction.
6. End the database transaction before making any MT5, terminal, IPC or HTTP call.
7. Immediately before broker submission, perform a fresh final broker/account/position/quote check and reject if material state changed.

The guarantee is local: concurrent proposals cannot both commit reservations against the same locally tracked account-risk capacity. The SQLite transaction is not atomic with MT5. A manual/external action can still occur between final broker validation and broker receipt; the dedicated-account assumption reduces but cannot eliminate that race. Detection causes reconciliation and quarantine.

A reservation survives process restart and an ambiguous broker response. A successful function return does not release it. Confirmed fills are converted to actual exposure. The unfilled remainder stays reserved only while the broker confirms that it remains a live working order. The supervisor inspects actual order state and current remaining volume; it does not infer remainder state from the fill policy alone.

For supported market execution policies: FOK requires the requested full volume or no fill under its policy; IOC executes available volume and cancels the unfilled remainder; RETURN leaves a partial remainder working. Availability depends on SYMBOL_TRADE_EXEMODE and SYMBOL_FILLING_MODE, and RETURN is not permitted for market execution. Pending orders use the platform's pending-order filling rules. The exact broker order state remains authoritative.

A confirmed cancel/reject/expiry releases only the confirmed unfilled remainder. A partial fill converts the filled quantity to actual exposure and reserves only a still-working remainder. A REDUCE or EXIT request does not reduce actual exposure until confirmed deals and refreshed position state prove the reduction/closure.

Risk limits from V29 are historical inputs, not accepted defaults. Every admission decision records the policy version, calculation inputs, prior reservation ledger version, reservation amount and rejection reason.


### 3.9 Durable intent, coordinator, execution and reconciliation

The system does not claim exactly-once broker execution. Local intent idempotency, one controlled command sender and reconciliation reduce duplicate risk, but the broker operation is a separate external side effect.

#### Local intent and reservation transaction

Persist the entry intent and account-risk reservation together in one SQLite transaction before any broker request. Do not hold the transaction open while waiting for MT5. Management intents are also durably recorded before a broker modification/close request. Database uniqueness constraints prevent multiple unresolved submissions for the same entry scope or position operation.

#### Single account execution coordinator

V1 uses one logical account execution coordinator on one host. It owns the account's broker command queue, and every system order/modify/close command must pass through it. Entry and management reasoning remain independent; broker submission is serialized by the coordinator.

Ownership uses two layers:

- **OS ownership lock:** acquire a kernel-managed exclusive process lock for the configured account before connecting the command path. On the Ubuntu host, a process-lifetime lock such as flock may be used only after locking semantics on the selected local filesystem are verified. The lock descriptor stays open for the coordinator's lifetime. A PID file is diagnostic metadata, not ownership authority.
- **Durable coordinator epoch:** after acquiring the OS lock, increment a monotonic coordinator_epoch in SQLite and record the owner instance. Every local bridge command and event carries that epoch. The adapter rejects commands carrying an older epoch.

No timeout or lease expiry permits takeover. If the owner process is alive but hung, it continues to hold the OS lock; a second coordinator must remain stopped. Recovery requires the existing process to exit or be explicitly terminated after operational assessment. Do not delete a lock file or steal ownership based on a stale PID/heartbeat alone.

The epoch is a local fencing/correlation mechanism, not a broker idempotency key. It cannot cancel a request already handed to the terminal or broker. Any already-dispatched or ambiguous request is reconciled after recovery. No alternative service, EA or script may bypass the coordinator as a second order sender.

#### Startup, crash and recovery model

Coordinator states are STOPPED, ACQUIRING_OWNERSHIP, RECOVERING, READY, DEGRADED/QUARANTINED and SHUTTING_DOWN.

Startup sequence:

1. Acquire the exclusive OS ownership lock. If another owner holds it, do not start an execution sender.
2. Open the local database, verify the configured journal/synchronous modes and storage health, then commit a new coordinator epoch and owner record.
3. Enter RECOVERING. No new broker submissions are permitted.
4. Verify the exact terminal, broker server, account identity, ACCOUNT_TRADE_MODE_DEMO, allowed ACCOUNT_MARGIN_MODE, ACCOUNT_TRADE_ALLOWED and ACCOUNT_TRADE_EXPERT.
5. Reconcile all current positions and active orders, relevant order/deal history, last durable reconciliation cursor and every unresolved or submission-attempted intent.
6. Rebuild actual exposure and reservations from broker-confirmed positions/orders/deals plus unresolved intents. Apply filling-policy-specific treatment to working remainders.
7. Reconstruct ownership chains. Quarantine symbols with foreign/unexplained activity; retain reservations for any unknown request.
8. Mark READY only when account identity, broker state, intent/reservation ledger and ownership can be reconciled to the required standard. Otherwise remain DEGRADED/QUARANTINED and block new exposure.

A crash releases the kernel lock when the process exits, but it does not prove that a previously dispatched broker request failed. The next process acquires a new epoch and starts in RECOVERING. SUBMISSION_ATTEMPTED and UNKNOWN intents are reconciled before any retry or reservation release. A request that cannot be authoritatively resolved remains UNKNOWN, retains its reservation and blocks conflicting operations; human resolution may be required.

A graceful shutdown stops accepting commands, prevents new dispatch, records/reconciles in-flight work as far as possible, preserves broker-side protection and releases the ownership lock only after the command path is stopped. A terminal restart or reconnect returns the coordinator to RECOVERING before new commands.

This is single-host process ownership, not distributed leader election or high availability. SQLite and the OS lock protect cooperating local processes. They do not prevent a human or unrelated terminal from trading on the broker account.

#### Broker submission and actual outcome

Before dispatch, the coordinator rechecks account, symbol, current quote, relevant position state, permissions, policy, reservation and intent expiry. The command contains an intent ID, coordinator epoch and internal correlation metadata.

For MQL5, inspect OrderSend's boolean result, the trade-server retcode and MqlTradeResult fields; a successful function return alone is not proof of execution. Capture order/deal tickets and subsequent broker state. The terminal request_id is useful for correlating request events but is terminal-generated and stored with request data in terminal memory; it is not a durable broker-wide idempotency token.

OnTradeTransaction can produce multiple events per request; event arrival priority is not guaranteed and the queue is limited to 1,024 elements. The handler must remain short and capture/enqueue event evidence. It must not treat callback order as the authoritative ledger. A reconciler queries current orders, historical orders, deals and positions to establish actual broker state.

Execution states include INTENT_PERSISTED, SUBMISSION_ATTEMPTED, WORKING, PARTIALLY_FILLED, FILLED, REJECTED, CANCEL_PENDING, CANCELLED/EXPIRED, UNKNOWN, RECONCILED and CLOSED. Decision-request lifecycle states (QUEUED, RUNNING, RETURNED, SUPERSEDED, EXPIRED, REJECTED) are separate from broker-execution states.

A submission/close timeout or ambiguous response becomes UNKNOWN. Never blindly retry. Query orders, deals and positions, correlate intent/magic/comment/request/order/deal/position evidence, and reconcile. Only a definitive no-execution conclusion can permit a newly validated attempt; the old ambiguous request is never replayed blindly. Distinguish intent ID, coordinator epoch, terminal request ID, order ticket, deal ticket, POSITION_IDENTIFIER and current POSITION_TICKET.

Existing broker-side stops and independently verified emergency protection continue if the model, coordinator or local service is unavailable. AI decisions never replace immediate protection.


### 3.10 Persistence and research record

SQLite is the V1 candidate for structured decision, policy, reservation, intent and execution metadata. Larger raw tick/bar/event archives are versioned local files with bounded retention and explicit manifests. The final storage path remains operationally gated: it must be on a local filesystem whose locking, atomic rename and synchronization behaviour are verified on the actual host and mount.

For the durability-sensitive execution ledger, the candidate configuration is:

- SQLite WAL journal mode.
- synchronous=FULL for commits whose durability protects reservations and intents.
- BEGIN IMMEDIATE for account admission transactions.
- Bounded SQLITE_BUSY handling that fails closed.
- Database constraints for unique intent IDs, one active entry scope per symbol and unresolved-operation protections.
- Verified same-host locking and synchronization semantics. WAL is not supported over a network filesystem; the database, -wal and -shm state must be handled together.
- A backup/checkpoint procedure that does not copy an inconsistent database file while omitting committed WAL state.

WAL/FULL are not a substitute for testing the actual filesystem, mount options, storage device and power-loss behaviour. Do not place the execution ledger on a network share or an unverified mounted volume merely because it is accessible.

Minimum logical record groups:

- Source manifests: EA build, include-tree fingerprint, runtime inputs, broker/symbol metadata and terminal session.
- Market data: quotes/tick archive index, bars, feature snapshots and data-quality flags.
- Event data: scheduled and breaking-news records, sources, publication/retrieval time and revisions.
- Model releases: model digest, quantization, runtime version, prompt/schema/config hashes and benchmark results.
- Decision requests: scope, snapshot ID/hash, dependency versions, model output, evidence references, action, validity, latency and validation outcome.
- Risk ledger: actual exposure baseline, reservations, coordinator epoch, reservation/convert/release events and admission outcome.
- Execution: intent IDs, command epoch, request/response, broker orders, deals, positions, fees, slippage and reconciliation status.
- Research: replay datasets, manifests, split definitions, experiment registry, scoring rules, metrics and promotion decisions.

Preserve three separate records: immutable snapshot (what the system knew), AI decision (what the model proposed) and broker execution (what the broker did). Broker records determine execution reality. Use append-only application semantics; corrections are new records or explicit amendments with provenance. Never store passwords, API keys, account secrets or raw authentication tokens in the database or repository.


## 4. Two-speed runtime and decision scheduling

### 4.1 Fast MT5 path

- Process available ticks and platform events.
- Maintain position synchronization and verified protective controls.
- Capture/update compact quote and market state.
- Publish/coalesce state to the local service without blocking on LLM inference.
- Perform only bounded writes; heavy compression/archive work runs outside the tick callback.

### 4.2 Independent decision scopes

Entry and position-management decisions have separate request lifecycles and scheduling budgets.

- Entry scope identity: account reference + symbol + relevant decision horizon.
- Position-management scope identity: account reference + stable position lifecycle identifier.
- At most one active inference and one coalesced latest pending snapshot per scope.
- A shared inference service may execute both types, but fair scheduling prevents repeated position events from starving entries and frequent entry triggers from starving position management. Genuinely urgent position checkpoints receive higher priority.
- Account-wide safety events are processed deterministically. They can block new entries immediately and trigger/invalidate AI work only when they affect that request's declared dependencies.

### 4.3 Trigger versus supersession

A **trigger** asks for a new evaluation. **Supersession** declares an existing pending or returned decision no longer valid. They are not equivalent.

Potential horizon-aware triggers include:

- A completed candle on a selected timeframe.
- A price displacement relative to a configured volatility/range measure.
- A verified change in volatility, spread or market state.
- Scheduled event pre-release/release/post-release checkpoints.
- Verified breaking news relevant to the symbol/currency.
- Position fill, partial fill, stop/target change, closure or material volume/state transition.
- A bounded periodic reassessment when required by the thesis horizon.

A raw tick may update observations without triggering new inference or invalidating an existing result. Materiality thresholds are configured and tested by instrument, scope and decision horizon; they are not universal constants and must not encode a directional strategy.

Supersession is dependency-based:

- An entry decision depends on the relevant symbol/horizon evidence, policy, account identity and only the portfolio facts it actually consumed.
- A management decision additionally depends on that specific position's state and relevant symbol evidence.
- portfolio_state_version changes invalidate a request only when a consumed portfolio fact materially changes.
- reservation_ledger_version is always checked by the supervisor at admission, but a reservation change alone does not automatically invalidate market reasoning.
- policy or account identity changes invalidate decisions governed by the changed version.
- An unrelated symbol/position event does not globally cancel work unless a shared dependency materially changed.

When a result returns, the orchestrator checks its snapshot, deadline and consumed dependency versions. Superseded, expired or mismatched results are discarded, even if their JSON is valid. Final broker/account/quote/position validation is required immediately before submission even when no dependency changed.

### 4.4 Freshness and horizon compatibility

Measure the full path: snapshot construction, queue delay, model time-to-first-token, total response, schema/evidence validation, policy admission, final broker validation and execution. A plan expires at its declared deadline and must also pass field-specific freshness and quote/spread/position/event revalidation.

If required reaction time is shorter than measured inference plus validation and execution, that model/horizon combination is unsuitable. The correct response is to reject the horizon, not execute a stale plan.


## 5. Security, coordinator recovery and failure handling

| Failure | Required behavior |
|---|---|
| Model timeout or Ollama restart | No new AI-originated entry; existing broker-side protection continues; record service failure |
| Malformed, contradictory or unsupported model output | Reject and preserve output plus validation reason |
| Stale quote, event, position or consumed dependency | Expire/supersede the affected request; no execution |
| Required event feed unknown | Block event-sensitive new entries; keep existing protection active |
| Spread, slippage or session outside configured policy | Reject or expire; do not override policy |
| SQLite busy, disk full, failed sync or unavailable reservation ledger | Fail closed for new admissions and broker commands that require durable intent; retain known reservations |
| Second coordinator process starts | It cannot acquire the OS ownership lock and must not connect as an order sender |
| Coordinator process is alive but hung | Lock remains held; no timeout-based takeover; operator intervention is required |
| Coordinator crash after submission may have begun | New process enters RECOVERING; reconcile all attempted/unknown intents before READY; retain reservations |
| Old epoch command or stale bridge message | Reject; already-dispatched requests still require broker reconciliation |
| Terminal/service restart or reconnect | Verify exact account/server/modes, reconcile orders/deals/positions and unresolved intents before READY |
| Foreign/unexplained deal on AI-managed symbol | Quarantine symbol, freeze new exposure, reconcile ownership; never auto-adopt |
| Foreign trade on another symbol | Update portfolio state; recalculate account capacity and block admission if necessary |
| FOK/IOC/RETURN partial/remainder behaviour differs from expectation | Read actual order state/current remaining volume; reserve only confirmed live remainder; reconcile fills |
| Unknown order/close result | Mark UNKNOWN; do not blindly retry or release reservation |
| Model/prompt/schema/policy mismatch | Readiness fails; no execution |
| News/article prompt injection | Treat content as untrusted evidence; no tool access or embedded instruction following |
| Live, contest or unknown account detected in initial release | Hard reject all new entries and broker commands outside explicitly permitted recovery/protection |

The coordinator does not create high availability. The safe failure state is no new entry authority, retained reservations, continued broker-side protection and explicit recovery.

## 6. V29 forensic audit and reuse plan

### 6.1 Legacy identity

- Legacy workspace: /home/jolla/Projects/GROK/V20(29)/V20
- Main artifact: V20.mq5. V29 is the tracking label, not the MQL5 filename.
- Captured main-source SHA-256: 38cfa8d9e7964f038e6779705ea4bdd7a8b194336d37be858082e4339bfb5e21
- The same main-file hash appeared in V20(30), V20(31) and the installed Experts/V20 copy. Therefore the main-file hash alone is not a unique source-tree/build identity. Hash every included source file and record the compiled EX5/build metadata if available.

### 6.2 Confirmed observations from the supplied inspection

- The displayed V29 source executes Quick Loss, optional target checks and trailing management on ticks while a position is open.
- Structural processing and the entry attempt are reached only after the new-bar check. This is a materially different cadence from saying that the EA evaluates a new entry on every tick.
- Quick Loss is configured by default as a 30-second minimum age and a -0.20 price-R threshold. It uses Bid for BUY and Ask for SELL and compares movement against initial price-risk distance.
- The journal's RealizedNetR uses net monetary P&L divided by initial monetary risk. It is not the same metric as the price-based R used by Quick Loss. Slippage, spread, costs and fill timing can cause realized monetary R to differ.
- The V29 source defaults to a 07–18 session window. The installed Core/V20Constants.mqh was changed to 00–24. The operator confirmed this was an intentional all-day demo setting. Record it as an environment/configuration override, not as an unexplained source change.
- Most installed source modules matched the V29 folder in the supplied comparison; Core/V20Constants.mqh was the reported difference. This must be rechecked with a full tree manifest.
- The latest inspected MQL5 log file contained no V20-tagged messages. Older terminal/MQL5 logs and journals exist. Log location and coverage must be mapped before drawing conclusions from missing messages.

### 6.3 Preliminary journal inventory

Exploratory parsing produced:

| Journal | Parsed 44-field rows | Schema caveat |
|---|---:|---|
| XAUUSD | 329 | 171 older data rows have 30 fields and were excluded |
| XAUUSD247 | 160 | All inspected data rows had 44 fields |
| US100.F | 67 | All inspected data rows had 44 fields |
| EURUSD | 0 | Header only |

Exploratory net P&L and profit-factor calculations were negative for the parsed sets, but they are **not an accepted V29 performance baseline**. Build attribution, account currency, runtime input values, journal version history and deal-level reconciliation have not been established. Do not infer current strategy edge or causal root cause from these aggregates.

### 6.4 Source-level questions already identified

These are audit hypotheses and verification tasks, not approved patches:

- OnTradeTransaction reads DEAL_POSITION_ID and compares it with the stored g_position.ticket. Verify the correct relationship among position ticket, position identifier and deal position ID across the target account mode and broker operations.
- ExecutionEngine_ClosePosition accepts DONE and PLACED in the inspected code. Verify the intended handling of DONE_PARTIAL and other asynchronous/partial close outcomes.
- AccountProtection_RegisterTradeClosed receives gross deal profit in the inspected call, while the journal's net value includes profit, swap and commission. Verify whether account protection intentionally uses gross or whether fees cause a risk-state discrepancy.
- Verify when and how the pending-exit lock is cleared after accepted, placed, partial, failed and ambiguous close requests.
- Verify whether the installed binary and actual input set match the source snapshot associated with each journal period.
- Verify calendar/news functions and any external data path. The prior search output does not constitute proof that every source/configuration path lacks news integration.

### 6.5 Reuse classification

For every module/function, document its inputs, outputs, consumers, causal effect, current source identity, runtime evidence and tests. Assign one status:

- KEEP
- REPAIR
- MERGE
- REMOVE
- UNUSED
- LEGACY
- NEEDS VERIFICATION
- RESEARCH ONLY

No file is removed because it looks old. No source patch is made during Gate 0.


## 7. Historical replay and independent benchmark architecture

### 7.1 Three independent scorecards

**Factual grounding**

Every factual claim must resolve to the exact snapshot, source record or versioned calculation supplied to the model. Test bid/ask, candles/timeframes, levels, event identity/publication time, account facts, position side/volume and whether any information was unavailable at the decision timestamp. Classify errors by severity: execution-critical, decision-relevant or explanatory. No future leakage or invented evidence is accepted.

**Decision quality**

Use a predefined rubric for evidence selection, thesis consistency, invalidation logic, uncertainty, horizon fit, conflicting evidence and appropriate abstention. Separate verifiable observations (for example, price crossed a specific historical level) from interpretive judgments (for example, whether that event constitutes a meaningful liquidity sweep).

For interpretive cases, obtain multiple independent annotations without showing reviewers the model output. Record reviewer agreement/disagreement and ambiguous cases. Permit multiple defensible interpretations. Do not encode one person's swing-point or liquidity-sweep definition as universal ground truth. A measurement convention may be used as a reproducible research label, but it is not an instruction the AI must follow.

**Economic outcome**

Replay chronologically using only information available at the decision timestamp. Include measured inference/queue latency, bid/ask, spread, commission, swap/financing, slippage, gaps, execution delay, broker rejection, partial fills, actual filling-policy remainder behaviour and account-risk constraints. Report net expectancy, drawdown, MAE/MFE, cost drag, exposure and results by instrument/regime/session/event as sample size permits.

### 7.2 Baselines and experiment control

Compare at least:

1. Always abstain.
2. A simple transparent strategy baseline.
3. Qwen as the discretionary decision-maker.

The benchmark must be able to conclude that Qwen is worse than always abstaining. Economic profit does not retroactively prove that a subjective market interpretation was correct.

Freeze the model identity/digest, prompt, schema, policy, data, symbol settings, triggers and scoring rules before the final chronological holdout. Use separate development, validation and untouched final test periods plus walk-forward slices. Maintain an experiment registry for every model/prompt/schema/policy change, including discarded experiments and the number of trials. Do not repeatedly inspect or tune against the final holdout.

Negative results, insufficient sample sizes and ambiguous annotations are valid outcomes. No strategy edge is assumed.

### 7.3 Point-in-time data requirements

A valid replay needs point-in-time market and event data, not merely a closed-trade CSV. Verify availability of historical bid/ask ticks, bar construction, spread, commissions, swaps/financing, contract properties, event publication times/revisions and decision snapshots.

The V29 journals are useful outcome evidence but are not assumed to contain every quote or every NO_NEW_EXPOSURE/rejected opportunity. A journal of accepted trades cannot reconstruct all counterfactual opportunities or the exact information available at each decision time.

Do not call an event replay point-in-time if it uses revised macro data, later headlines or future prices that were unavailable at the simulated decision timestamp.

## 8. Release and change control

Each candidate release records:

- Exact model source ID, digest, quantization, runtime and model configuration.
- Prompt hash, input/output schema versions and generation limits.
- Market-state feature definitions and code version.
- Scheduled/breaking news provider version, source and data coverage.
- V29/EA or adapter build and full source-tree fingerprint.
- Risk-policy version, symbol allowlist and broker specification snapshot.
- Dataset hashes, time splits, evaluation scripts and complete reports.
- State: candidate, shadow, demo-approved, rejected or retired.
- Promotion decision, reviewer/operator and rollback target.

Approved model aliases are immutable. Any change to weights, prompt, schema, data source, decision cadence, strategy playbook or risk policy creates a new candidate and reruns the affected gates.


## 9. Architecture challenge — what could break?

| Weak point in the proposed design | Why it could fail | Required mitigation or proof |
|---|---|---|
| A local 4B model may hallucinate or contradict itself | Valid JSON does not prove a thesis is grounded or useful | Frozen challenge suite, factual/decision-quality scorecards, independent interpretive annotations, always-abstain comparison and shadow gate |
| Model inference may be too slow for the desired horizon | A valid thesis can become stale before execution | Measure full end-to-end latency on actual hardware; choose horizon from evidence; expire stale plans |
| Independent symbol proposals can exceed account capacity | Two valid proposals can consume the same risk budget concurrently | Atomic local intent/reservation transaction, one account coordinator and current broker revalidation |
| A coordinator can crash or be duplicated | Two senders can issue overlapping commands or an old request may still be in flight | Process-lifetime OS lock, durable epoch, no TTL takeover, startup RECOVERING state and reconciliation before READY |
| The broker and local database cannot share a transaction | A crash can occur between persistence, dispatch and broker outcome | Keep local atomicity explicit; UNKNOWN state; durable reservations; no blind retries; broker reconciliation |
| The product spans multiple instruments | Market events and positions are independent in some ways but share account margin/risk | Per-symbol entry scopes and per-position management scopes; shared portfolio supervisor; one-symbol first demo pilot |
| A netting position can contain deals from multiple sources | Stable POSITION_IDENTIFIER does not prove ownership of every contributing deal | Attribute order/deal history; quarantine mixed/unexplained position; no automatic adoption |
| Filling policy changes what remains working after a partial fill | Assuming every partial leaves an order can over-reserve or under-reserve | Query actual order state and remaining volume under the broker's supported fill mode |
| MT5 events may be delayed, reordered or superseded | Callback arrival order cannot be the authoritative ledger | Keep event handler short; reconcile orders, deals and positions |
| Storage/mount semantics may not support SQLite's assumptions | Lost locks or unsynced writes can undermine reservations | Same-host local filesystem, WAL/FULL candidate, verify locking/fsync and recovery on actual mount |
| V29 journal data may not support replay | Closed records omit ticks, rejected opportunities and event snapshots | Data completeness audit; obtain/reconstruct broker tick and event history; exclude incomplete samples from claims |
| Reusing V29 may preserve defects | Existing risk/position code has not passed the new audit | Reuse only modules classified KEEP after source/runtime tests |
| AI exit decisions can arrive late | LLM is not an emergency risk-control loop | Keep hard SL, emergency and broker-side protections independent |
| Historical similarity can leak future information | Retrieved outcomes may contaminate a past decision | Timestamp cutoffs, split isolation, provenance and retrieval ablations |
| Account/session mismatch can invalidate risk math | Broker mode, symbol contract or runtime configuration may differ | Bind every snapshot and command to verified account identity, mode, symbol specification and configuration |
| AI confidence can be mistaken for probability | LLM confidence is not calibrated by wording | Label it uncalibrated until a fixed calibration study supports probabilistic interpretation |


## 10. What is deliberately overkill for the first release?

Do not build these until a measured requirement exists:

- A swarm of AI agents debating every market update.
- Independent per-symbol traders with separate risk budgets.
- Autonomous capital allocation or a portfolio optimizer.
- A vector database or chat-memory system before the structured decision journal is reliable.
- A web dashboard, SaaS backend, cloud deployment or multi-user tenancy.
- A general-purpose autonomous browser/news-scraping agent.
- Fine-tuning, reinforcement learning or self-modifying live policies before data completeness and baseline behaviour are known.
- A new indicator/strategy framework that duplicates audited V29 components.
- Distributed leader election, expiring coordinator leases or high-availability failover for the single-host V1. One process-lifetime OS lock and durable recovery are sufficient; a live but hung owner must not be bypassed.


## 11. Open decisions that must be resolved before implementation

1. Exact local AI model identity, digest, quantization, context size and measured latency.
2. The first dedicated broker demo account/server, verified account identity, supported margin mode, available symbols and contract specifications.
3. Initial portfolio allowlist, first one-symbol demo pilot and intended decision/holding horizons.
4. Source-tree and compiled-build identity for the V29 baseline and exact input/configuration used for each journal period.
5. Whether the MT5 bridge should be a narrow EA adapter, local IPC service or another verified approach, including sole-command-sender enforcement.
6. Which scheduled calendar source is authoritative for the target broker and how server time maps to UTC.
7. Which breaking-news source, if any, has sufficient freshness, history, licensing and cost for the initial scope.
8. Historical bid/ask tick coverage, spread/cost metadata and point-in-time event archive availability.
9. Final execution-ledger storage path, local filesystem type/mount behaviour, SQLite version, WAL/FULL support, lock/sync verification, schema, retention, backup and disk budget.
10. Final risk limits, admission buffers, reservation calculations and emergency policies after broker-specific review. V29 defaults are not inherited automatically.
11. Numeric factual-grounding and decision-quality thresholds for demo authorization, defined from benchmark design before the sealed evaluation.
12. Exact process-lock implementation and tests for second-instance rejection, crash release, stale PID files, process hangs, terminal restart, epoch fencing and recovery of ambiguous requests.

No implementation is authorized by leaving an open decision implicit. Record the decision and its evidence in these documents before coding the affected component.


## 12. Authorization matrix and implementation gates

Authorization stages define the permissions of a running system. Engineering gates define what has been built and evidenced. Passing an engineering gate does not automatically grant the next authorization.

### 12.1 Authorization matrix

| Authorization | Permitted | Not permitted |
|---|---|---|
| Research | Read-only MT5 inspection, market/event collection, model benchmark, historical replay and architecture development | AI order authority or position modification |
| Shadow | Live/replay observations and logged AI entry/position decisions across approved symbols | Broker order submission or position modification |
| Demo execution | Restricted AI-generated orders on one verified dedicated demo account and the initial one-symbol execution allowlist | Live/contest accounts, unapproved symbols, adding exposure, automatic reversal or unmanaged/manual interference |
| Live | Separately authorized deployment with explicit account, symbol, risk and operational limits | Any capability outside that separate approval |

Profitability is not required to test demo execution safety. Demo execution authorization does require verified account/data integrity, position ownership and lifecycle handling, durable risk reservations, coordinator crash recovery, unknown-outcome reconciliation, independent protective controls, factual grounding and basic decision-quality/abstention thresholds declared before the evaluation. Structurally valid JSON alone is not sufficient.

Live authorization separately requires positive, statistically credible out-of-sample economic evidence after realistic costs, chronological holdout integrity, adequate sample size, drawdown/tail-risk analysis, robustness across relevant conditions, operational reliability and explicit human approval. Acceptance thresholds must be declared before the sealed final holdout is evaluated.

### 12.2 Engineering delivery gates

- **Gate 0 — V29 forensic audit:** read-only source/config/build/log reconciliation and reuse map. No code edits.
- **Gate 1 — Market-state and AI shadow:** validated packet, exact local model benchmark, separate entry/management contracts, evidence grounding, independent scheduling, stale/supersession rejection and no order permissions.
- **Gate 2 — Historical replay:** point-in-time data, independent factual/decision/economic scorecards, always-abstain and simple baselines, cost-aware replay, chronological holdout and walk-forward analysis.
- **Gate 3 — Demo execution:** one verified demo account and one-symbol execution allowlist; atomic local reservation; single coordinator lock/epoch/recovery; ownership and margin-mode checks; partial-fill/unknown-outcome handling; restart and duplicate-instance tests; independent broker-side protection.
- **Any live-account phase:** separate PRD, statistically credible out-of-sample economic evidence, operational/security/risk/compliance review and explicit approval. Not part of the initial release.

Until the corresponding authorization stage and engineering gates pass, the repository is a documentation and research baseline, not an executable trading product.

## 13. Technical references

- MetaQuotes, Account Properties: https://www.mql5.com/en/docs/constants/environment_state/accountinformation
- MetaQuotes, Position Properties: https://www.mql5.com/en/docs/constants/tradingconstants/positionproperties
- MetaQuotes, PositionGetTicket: https://www.mql5.com/en/docs/trading/positiongetticket
- MetaQuotes, PositionSelectByTicket: https://www.mql5.com/en/docs/trading/positionselectbyticket
- MetaQuotes, Order Properties and filling policies: https://www.mql5.com/en/docs/constants/tradingconstants/orderproperties
- MetaQuotes, MqlTradeResult: https://www.mql5.com/en/docs/constants/structures/mqltraderesult
- MetaQuotes, OnTradeTransaction: https://www.mql5.com/en/docs/event_handlers/ontradetransaction
- SQLite, Transaction: https://www.sqlite.org/lang_transaction.html
- SQLite, Write-Ahead Logging: https://www.sqlite.org/wal.html



## 14. Gold Market Research Workbench — first engineering milestone

### 14.1 Product boundary and authorization

The workbench is the first usable subsystem of the Jolla AI Trading System. It is a read-only market-observation, preservation, validation, normalization and descriptive-research pipeline. It is not an AI trader, signal generator, strategy engine or execution service.

Research authorization permits market-data observation from either a DEMO or LIVE account. LIVE is a data-source classification, not an execution authorization. The workbench must not contain broker order submission, order modification, position modification or close paths. It must not add a second command sender, trading coordinator, risk reservation ledger or strategy trigger.

The operator reports MT5 Algo Trading OFF during the current LIVE XAUUSD capture. The run manifest records terminal_trade_allowed=true. This remains an explicit unresolved property-mapping/telemetry discrepancy. The collector source must be inspected to establish exactly which MQL5 property populates each permission field and what the observed property means. Do not reinterpret the manifest value without code/runtime evidence. Keep the terminal's Algo Trading disabled. The workbench's safety sign-off is separate from its data-integrity result.

### 14.2 Producer and observation contract

The current producer baseline is the read-only MQL5 collector v1.05. It is attached to an MT5 chart, but the configured input symbol list determines collection scope; chart symbol is not the data-set selector. The exact configured symbol list is written into run metadata.

The observed producer streams include:

- Tick batches retrieved through CopyTicks with COPY_TICKS_ALL semantics. The EA's 500 ms timer is a configured polling cadence, not a guarantee of 2 Hz successful completion or a lossless event subscription.
- Tick batch metrics: requested interval/count, returned count, fresh count, persisted row count, boundary/cursor outcome, API status, CopyTicks error, duration and outcome where emitted by the source schema.
- Quote snapshots and clock samples, including source server time, calculated UTC/GMT relationship, local capture time and clock-quality indicator where emitted.
- Historical bars for M1, M5, M15, H1 and H4, plus forming-bar observations. Forming bars are observations that can change and must not be treated as immutable completed candles.
- Session observations, symbol/contract metadata, run manifest and collector events.

The canonical source header/schema is discovered from the actual collector output and versioned. Architecture field names are logical concepts, not permission to invent columns that the collector does not emit. Any schema change increments or otherwise identifies the source schema version and requires validator/test updates.

Tick polling semantics must distinguish returned observations from fresh observations and persisted rows. Overlapping CopyTicks windows can return an already-seen boundary tick. A returned_count greater than rows_persisted is not itself a defect. The authoritative persistence check is metric-reported rows_persisted reconciled against the actual raw tick rows, supported by the collector's boundary/occurrence identity and cross-chunk checks. Never deduplicate solely by timestamp: multiple valid ticks may share a millisecond timestamp.

### 14.3 Dataset identity and isolation

A logical market dataset is bound to at least:

- Broker/company identity.
- Account environment: LIVE or DEMO.
- Exact server name.
- Exact broker symbol string.
- A time-valid broker symbol/contract-specification snapshot.
- Source collector/schema version.

The full run identity additionally includes run ID, terminal build, configured symbol list, runtime configuration fingerprint, start/stop timestamps and account/terminal permission observations.

LIVE and DEMO are never silently combined. XAUUSD and XAUUSD247 are never silently combined, price-adjusted into one series or treated as interchangeable. Comparison is a separate research operation that retains each source identity and explicitly documents different sessions, contract specifications, spreads and quote conditions. Do not generalize HFM-specific observations to the global gold market.

Contract specifications are time-versioned. Tick size/value, contract size, digits, quote currency, volume properties, trading sessions and other broker-provided fields may change. A historical observation must be interpreted against the contract metadata valid at its capture time, not today's Market Watch values.

### 14.4 End-to-end data flow

The initial safe workflow is batch-oriented:

1. **Capture:** the EA writes one run under the broker/environment/server/run-ID directory, using UTF-8 with explicit headers.
2. **Finalize:** remove the EA cleanly and wait for its shutdown event and STOPPED manifest state. Do not treat a live append-only file as immutable.
3. **Inventory:** enumerate every source file, record byte size, SHA-256, relative path, encoding, source schema and row count.
4. **Validate:** validate manifest identity, required headers, row values, cross-chunk tick continuity/batch records, CopyTicks errors and the exact reconciliation between metric-persisted rows and raw tick rows.
5. **Archive:** preserve original raw files byte-for-byte in a local archive outside the Git working tree. Validation must never rewrite source files.
6. **Import:** map verified source schemas to normalized records in a separate local research database. Import is idempotent by content hash and source-row identity.
7. **Verify:** reconcile imported record counts back to the raw source-file hashes and run manifest. A partially imported run stays STAGING/FAILED, not READY.
8. **Analyse:** calculate versioned descriptive metrics and coverage reports from committed normalized data.
9. **Publish report:** produce a reproducible CLI/Markdown report first. Charts are downstream presentation, not a substitute for data validation.

Do not import files that are still being appended. Hot ingestion of a running capture is deferred until the collector has an explicit atomic file-rotation/closed-segment contract and the importer can prove a segment is closed. The current multi-week LIVE capture must continue uninterrupted; use the already finalized DEMO XAUUSD247 run as the initial frozen fixture for workbench development.

Raw capture, normalized research storage and future execution records are separate durability domains. The research importer cannot write to the future execution ledger.

### 14.5 Logical data model

The first normalized research schema is relational and provenance-first. Exact column mappings are finalized only after the current collector headers are audited.

| Logical entity | Core fields and constraints |
|---|---|
| collection_run | run_id (primary key), broker/company, environment, server, collector/schema version, terminal build, configured symbols, configuration fingerprint, started/stopped source times, normalized UTC times when trustworthy, run status, account/terminal permission observations, manifest hash |
| instrument_contract | instrument_id, broker, environment, server, exact symbol, contract specification payload/hash, observed_at, valid_from/valid_to; never assume one symbol's contract metadata applies to another |
| source_file | SHA-256, run_id, relative path, byte size, encoding, schema identity, row count, archive path, archived_at; content hash is the immutable file identity |
| tick_record | source_file hash + source row ordinal as immutable source identity, instrument/run reference, original tick timestamp/millisecond timestamp, normalized UTC timestamp when justified, bid/ask/last/volume/flags mapped only when present in source schema |
| bar_observation | source file + row ordinal, instrument, timeframe, bar-open source timestamp, normalized UTC where supported, OHLC and volume/spread fields only when present, observation kind (historical/completed/forming) |
| quote_snapshot | source identity, instrument, capture timestamp, bid/ask/last and quote-quality metadata when present |
| poll_metric | run, symbol, poll/batch sequence, request interval/count, returned/fresh/persisted counts, duration, API status/error, boundary/cursor state, outcome |
| clock_sample | run, capture time, source server time, GMT/UTC/local observations, computed offset and quality/provenance |
| session_observation | run, instrument, source session data, source timezone/offset, schedule provenance and observation time |
| collector_event | run, event time, code, symbol if present, detail and source row identity |
| ingestion_attempt | run/file hash, attempt ID, importer version, state, start/end time, validation/import counts and failure details |
| quality_issue | run/file/source-row reference, check ID/version, severity, code, detail and disposition |
| analysis_run / derived_metric | analysis ID, input run/file hashes, code/version, metric definition/version, parameter window, unit, result and report path/hash |

The raw source row remains recoverable from its archived file and row ordinal. A timestamp alone is not a unique tick key. If a later deduplication view is required for analysis, its equivalence rule must be explicit, versioned and reversible; do not discard the original observations.

SQLite constraints and indexes are established from measured query patterns. At minimum, index run/environment/server/symbol/time and source-file identity. Use foreign keys. Reject a file hash already imported as a no-op; if a previously seen run ID/path reappears with different bytes, quarantine the conflict rather than overwrite it. Import failures must be resumable without duplicating committed source rows.

### 14.6 Initial stack and local deployment

The initial stack is deliberately small and local-first:

- **Producer:** existing MQL5 read-only collector v1.05 in MT5. It remains a separately built/deployed artifact; Python must not pretend to control the MT5 event loop.
- **Ingestion and validation:** Python 3, initially using the standard library for CSV parsing, hashing, timestamps, JSON, filesystem operations and SQLite. Preserve the existing ingestion module and 22-test baseline as local evidence, but reconcile its exact source commit and canonical remote before extending it.
- **Research store:** SQLite for normalized records, run/file catalog, import state, quality issues and analysis metadata. The market research database is separate from the future execution ledger. Raw source files remain authoritative and rebuildable.
- **Raw archive:** byte-preserving local files outside Git and outside MT5's active Common Files writer directory. Choose a storage root only after checking filesystem type, free space, permissions, atomic rename and backup behaviour on the actual host.
- **Reports:** command-line summaries and deterministic Markdown/CSV outputs first. Add plots only after metric formulas, units and missing-data treatment are stable.

Do not add pandas, Polars, DuckDB, Parquet, a server database, message broker, cloud storage, dashboard or container stack by default. Benchmark actual data volume and query/report needs first. A columnar format or analytical engine is a later optimization if SQLite plus the standard library demonstrably fails a measured workload. Avoid paid services and API calls for the first workbench.

Do not store captured market data, account identifiers, MT5 terminal files or local databases in Git. Do not put a SQLite database on a network filesystem or an unverified mounted volume. The exact archive/database filesystem must pass lock, atomic-write, sync and recovery checks before it is trusted.

### 14.7 Data quality is three different questions

Never collapse these statuses into one PASS:

1. **Structural integrity:** encoding, headers, source schema, field validity, file hashes, row counts, source identity, cross-chunk sequencing and metric-to-row reconciliation.
2. **Temporal coverage:** actual observations against the verified broker session schedule, expected timeframe bars, quote/tick gaps, collector downtime, terminal disconnects and scheduled breaks.
3. **Research suitability:** enough observations across the required days/sessions/conditions, trustworthy contract/time metadata, known costs/specifications and sample size adequate for the specific question.

A structurally valid run can have poor coverage. A high row count does not prove representativeness. A clean weekend XAUUSD247 capture cannot establish standard XAUUSD weekday behaviour. Missing periods during verified broker closures are classified differently from unexplained gaps during an open session.

Time handling preserves source server timestamp and raw millisecond epoch where emitted. UTC conversion records the exact offset/source/quality used for that run and period. The host's local timezone is never used as a substitute for broker timezone. A single offset measured on one date is not assumed valid for all dates, sessions or daylight-saving transitions. Where UTC cannot be justified, retain the source timestamp and mark normalized UTC unknown.

The initial quality report must state what it tested and what it did not test. CSV schema validation is not proof of lossless broker tick capture. CopyTicks success is not proof that no broker-side history or feed gaps exist. Cross-chunk continuity is not proof that the market provider emitted every possible tick.

### 14.8 First analysis and report contract

The first analytic release is descriptive and auditable, not predictive. Every metric definition includes formula, source fields, instrument unit, sampling window, timezone/session rule, missing-data policy and code version.

Initial report sections:

- Run and instrument identity, source files, hashes, start/end, terminal/server context and collector configuration.
- Structural validation status, issues and persisted-row reconciliation.
- Observed temporal coverage by date, hour and verified session; quote/tick inactivity intervals; scheduled market closures and unexplained gaps.
- Tick counts and inter-arrival distributions by instrument/session/time bucket. Distinguish returned polls from unique/persisted observations.
- Bid/ask and spread distributions in raw price units and normalized ticks/points only when tick-size metadata is verified. Do not compare raw spread numbers between contracts without normalization.
- Quote age/freshness, last observed quote and gap distributions.
- Mid-price return/range/realized-volatility summaries with clearly declared estimators and intervals. Do not calculate a statistic across closed-market gaps as though observations were continuous.
- Bar counts, OHLC invariants, duplicates/missing intervals and completed-versus-forming distinction for M1/M5/M15/H1/H4.
- Clock-offset observations and quality, including inconsistencies or changes.
- Data limitations, excluded periods, sample size and explicit non-claims.

The first report should work from the frozen Gold247 DEMO run. It may be used to test the analysis implementation but must not be described as standard XAUUSD or as a representative LIVE dataset. The first LIVE XAUUSD report is generated only after a finalized run or after a verified closed-segment protocol exists.

### 14.9 LIVE collection and permission telemetry

The collector may observe public market quotes/bars and persist them while attached to a LIVE terminal under Research authorization. It may not query/use trade authority to submit or modify broker actions.

The following are distinct and must never be collapsed into one Boolean:

- Broker/account trading permission, such as ACCOUNT_TRADE_ALLOWED.
- Expert-advisor trading permission, such as ACCOUNT_TRADE_EXPERT.
- Terminal-wide automated-trading permission, such as TERMINAL_TRADE_ALLOWED.
- Program-level permission, such as MQL_TRADE_ALLOWED, where applicable.
- The operator-visible Algo Trading control state and any per-EA permission setting.

The exact APIs, property semantics, and captured values must be audited against the current collector source and MT5 runtime. The current manifest's terminal_trade_allowed=true conflicts with the operator's report that the global Algo Trading control is OFF. This must be treated as unresolved telemetry until mapped; do not silently change the manifest or infer state from the icon. A controlled verification must compare UI state, exact MQL5 property values, EA inputs/permissions and a fresh manifest without enabling any trading permission.

The most important invariant is still architectural: no order/deal/position send/modify/close API exists in the collector binary's source path. Static source/API inspection and deployment hash verification are required. Global Algo Trading OFF is defence-in-depth, not a substitute for a read-only code boundary. The data pipeline itself has no trade command surface.

### 14.10 Establishment challenge — what can break, what is overkill, what is missing?

| Challenge | Failure mode | Decision/mitigation |
|---|---|---|
| Collector/ingestor source is not tied to the docs repo | A passing local test may describe code absent from the canonical branch | Reconcile repository, remote, branch, source hashes and test commit before new implementation commits |
| LIVE/DEMO or symbol identity is dropped during normalization | Different feeds/contracts are silently merged | Composite dataset identity; enforce keys and filter requirements in DB/API/report layer |
| Manifest permission field disagrees with MT5 UI | A research run may be incorrectly declared trade-disabled or safe | Audit exact property mappings and compare UI/runtime/manifest; block safety sign-off until explained |
| A running CSV is imported while being appended | Hashes, row counts and schema can change during import | Finalized-run import only; closed-segment ingestion deferred |
| Tick timestamp used as unique key | Valid same-millisecond observations can be lost | Source file hash + row ordinal is canonical raw identity; any later dedup view must be reversible and versioned |
| Server time is converted with a fixed offset | DST/broker offset changes shift or mislabel observations | Preserve source time; version offset evidence by run/period; UTC remains nullable/quality-labelled |
| Bar files contain forming observations | A changing candle is treated as a completed historical bar | Distinguish historical/completed bars from forming-bar snapshots |
| "All CSVs pass" is treated as "market data complete" | Session outages and provider gaps are hidden | Separate structural integrity, temporal coverage and research suitability |
| CopyTicks returns overlaps | Returned count is mistaken for new persisted count | Keep returned/fresh/persisted distinct and reconcile persisted metrics to raw rows |
| Four weeks is declared sufficient automatically | Some sessions/regimes may be missing or under-sampled | Review sample coverage and question-specific sufficiency; extend collection where needed |
| Spread/volatility units are mixed | Cross-instrument comparisons are invalid | Store contract metadata and define metric units/time windows explicitly |
| Analysis is tuned repeatedly on the same four weeks | Report discoveries become selection bias | Record analysis versions and freeze a later chronological holdout before predictive claims |
| Research database is mixed with execution ledger | Ingestion failures or schema changes can affect execution safety | Separate databases, schemas, permissions, backup and recovery domains |

**Deliberately deferred:** dashboard, interactive chart UI, model training, predictive scoring, auto-generated trade setups, online learning, vector search, multi-agent research, cloud hosting, high-availability ingestion and live-tail import. None is needed to establish a trustworthy first research workbench.

### 14.11 Implementation order and exit gates

1. Reconcile the canonical source repository/branch and record exact collector/ingestor revisions; audit current file headers and the permission-property mapping.
2. Freeze the completed DEMO XAUUSD247 run as a read-only fixture and verify its hashes.
3. Write explicit versioned source schemas and fixture tests from real collector headers; keep malformed historical runs quarantined.
4. Implement or harden a read-only run inventory/validator. It must not change raw files.
5. Implement the immutable raw archive and idempotent file-level importer with resumable state and conflict quarantine.
6. Define the SQLite schema, keys, foreign keys and indexes from actual query needs; separate it from execution storage.
7. Build structural-integrity and temporal-coverage reports.
8. Build descriptive tick/spread/quote/bar/session reports with versioned formulas and unit tests.
9. Add charts only after the numerical outputs are reproducible and their limitations are explicit.
10. Run the first LIVE XAUUSD analysis on a finalized capture and compare it only with compatible, separately identified LIVE data.

No strategy, model or order-execution code is part of this milestone. Each exit gate requires evidence, not merely code presence.

### 14.12 Decisions still open

- Canonical source repository and branch: reconcile the local xauusd-pipeline working copy with the documentation-only GitHub main branch.
- Exact current collector source commit, compiled EX5 hash and Python ingestor/test commit to be pinned in run/release metadata.
- Exact CSV header schemas and source schema versions for all streams.
- Exact property/API mapping for account, EA, terminal and program trading permissions.
- Archive and SQLite database locations after verifying filesystem type, free space, mount semantics, backup and recovery.
- Exact timestamp normalization rules and offset evidence across broker sessions and daylight-saving transitions.
- Final SQLite indexes and import transaction boundaries after measuring actual row volume and query workloads.
- Broker session schedule source and method for classifying expected market closures versus unexplained gaps.
- Whether the initial reports should be CLI/Markdown only or include static plots after the metrics are validated.
- Question-specific coverage thresholds for calling a dataset suitable for each research study.

These decisions do not block safe development of schemas, validators and descriptive reports against a frozen completed run. They do block any claim that the complete research pipeline is production-ready or that the LIVE capture has been permission-audited.

