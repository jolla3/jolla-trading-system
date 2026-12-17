# Jolla AI Trading System — Architecture

**Status:** The long-term account-scoped AI trader architecture remains the target; implementation and authorization are staged behind research/data gates. The current HFM LIVE-only / HFMarketsKE-Live2 / XAUUSD foundation status is recorded in §§16.8.18–16.8.94. The only authorized real market-data input is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No other instrument or environment dataset is permitted, including any 247-labelled instrument; synthetic fixtures are software tests only. Historical references elsewhere are audit context, not product authorization. The 271-object LIVE archive and ten published LIVE snapshots passed integrity/catalogue verification; all 271 header fingerprints were repaired and independently recomputed. On earlier baseline commit `e1c113ce0a6ba34669bb25925b93f605e4864ea9`, the pinned host passed the complete 264-test research suite in 20.931 seconds with DuckDB 2.0.0. The exact closed eight-file HFM LIVE fixture remains accepted at 183,273 source rows and 183,272 eligible benchmark rows. Native DuckDB CSV ordinality is NO-GO as source identity; the strict Python logical-CSV reader remains authoritative, and full gzip EOF/CRC, decompressed-size and SHA-256 verification remain mandatory. Pinned-host synthetic parser-path medians are recorded in §16.8.19; they quantify a performance concern without establishing production-normalizer throughput. The reviewed transactional tick-writer contract is recorded in §16.8.21. The typed XAUUSD v1 schema/converter, verified archive descriptor, transactional callback contract and streaming archive writer passed the complete 303-test research unit suite on the pinned host for implementation commit `c606e26fe18e15d6890719dc879581ca26e69372` (13.134 seconds, 2026-11-18). Persistent-process crash/restart, lost-commit-ack replay and writer-lock behavior are accepted at their tested scope. Optional writer metrics passed pinned-host validation at `4ef890d` (12/12 focused; 321/321 full suite). The manifest-bound P1 profiler passed its focused tests and synthetic gate; the real-source HFM LIVE / HFMarketsKE-Live2 / XAUUSD baseline completed all three disposable-database repetitions and exact profiled-database export/import plus independent rebuild comparisons (14 paths; 285,797 complete records; manifest SHA-256 06cabedc3acdb9dbda13288faeabe4954c4d7ace092d77f0559c2cf9e9ccc0b9). The result is P1_PROFILE_COMPLETED_NOT_YET_SLO_ACCEPTED; the cadence-derived throughput SLO and confirmatory run remain open. No production normalized fact store or accepted descriptive toolkit/report exists. The four-run STOPPED dataset is now validated in an isolated schema-v2 scratch profile; see §16.8.94. Canonical promotion and descriptive reporting remain open. The pure seven-measurement library passed 23/23 focused synthetic tests and the complete research suite passed 372/372 in 26.832 seconds at branch HEAD 3c41492 (operator-run, not CI). A standard-library-only synthetic profiler and eight focused tests are committed. The operator's first run passed the focused profiler tests 8/8 and completed three-repeat synthetic profiles at 10k and 100k. A warning-visible full-suite rerun then exposed test-fixture SQLite connection leaks and an RSS-accounting mismatch; the first post-repair full-suite run passed 381/381 assertions under tracemalloc but exposed one additional leaked test connection in test_archive_catalogue.py, fixed at a3c852d7f8a87f34c9b7089593f21aa59990bad8. The post-repair 10k/100k profiles completed with stable three-repeat digests; the final warning-visible rerun passed 49/49 archive tests and 381/381 complete research tests in 22.747 seconds with no ResourceWarnings (§16.8.44). Row-occurrence lineage integration and scale acceptance remain open. The persistent-file subprocess crash harness at test commit `2296b1510c9b39339e2f32940f472214a9df3527` passed both crash windows on the pinned host: 2/2 focused cases in 0.671 seconds and 305/305 full research tests in 13.442 seconds on 2026-11-18 (run at branch HEAD `0d1cffc`). The Linux writer-lock module and persistent process-restart/reconciliation matrix passed pinned-host validation at their tested scope. The real-source baseline profile completed with the 8 GiB RSS guard unbreached; production-worker integration and the cadence-derived throughput SLO/confirmatory run remain open. The collector cadence-audit implementation passed 22/22 focused tests and 349/349 full research tests at branch HEAD `4d06101`; its first archive review found one RUNNING_PARTIAL run and one blocked malformed-events run (§16.8.36).
**Version:** 0.7  
**Repository:** jolla3/jolla-trading-system  
**Related documents:** PRD.md, architecture-short.md  
**Last updated:** 2026-12-16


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



## 14. Research-only HFM gold collector, schema and benchmark

This section defines a separate research instrument path. It does not alter the single account coordinator or authorize a broker command. The product remains read-only at Research authorization.

### 14.1 Evidence baseline and instrument identity

The HFM Live inventory on `HFMarketsKE-Live2` reported HFM Investments Ltd, KES account currency, REAL mode, 1:400 leverage and retail hedging. The terminal-global trade permission was false during collection. The account/expert permission fields were true. No permission change or trade request occurred.

Historical broker-inventory finding only; it did not establish an approved product allowlist. The prior candidate list included XAUUSD and another separately quoted CFD, with different point-in-time margin calculations. That candidate was not accepted. The current product input is exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD only. No alternate-instrument dataset or comparison is authorized.

Historical broker-inventory caveat only: the candidate quotes were not synchronized and could not support a cost ranking. Commission was unverified. Other inventory matches were disabled/stale or returned invalid hypothetical economics. None of those alternate-instrument observations is authorized as a product input or comparison dataset.

### 14.2 Collection topology

The EA requires the configured symbols to already be selected in Market Watch. It does not call SymbolSelect and therefore does not alter Market Watch state. Missing/unselected symbols are recorded and skipped; the operator may select them manually before restarting the collector.

The intended research flow is:

MT5 read-only EA  
→ append-only broker/server-time CSV chunks in Common Files  
→ Ubuntu Python ingestor and schema validator  
→ immutable, hashed/compressed raw archive + SQLite manifest/index  
→ deterministic measurements and versioned market-state snapshots  
→ offline Qwen challenge/replay harness

The EA is attached to a chart but observes the explicit symbol allowlist independently of the chart symbol. It has no CTrade instance and no order, deal, pending-order, position-close or position-modification calls. It does not read or export login, account name, credentials, balance, equity, positions or order history. It may record broker/server, account mode/currency, margin mode, leverage and trade-permission booleans for provenance. A false terminal-wide trade permission is preserved; the collector must never turn it on.

### 14.3 Tick acquisition and completeness

Use a 500 ms initial OnTimer interval and per-symbol CopyTicks with COPY_TICKS_ALL, an inclusive timestamp cursor and a bounded batch. OnTick is not a lossless tick stream: MetaQuotes documents that a NewTick event is not added if one is queued or being processed. Timer events can also be coalesced. Therefore callbacks are poll opportunities; CopyTicks is the event-history source.

CopyTicks may synchronize local tick history and wait. Record call duration, returned count, GetLastError, poll start/end, timer lag and synchronization status. A batch equal to the configured maximum is potentially incomplete. Warm-up/synchronization is a distinct state and is excluded from clean measurement windows.

MqlTick.time_msc is not a unique identifier. Persist the last exported millisecond, occurrence count and full-field signature of the final previously emitted occurrence at that millisecond. Query inclusively from that millisecond, skip only the already-emitted occurrence count and compare that final occurrence as a cursor-boundary check. This is not a cryptographic verification of every earlier overlap row. Do not deduplicate by timestamp or identical Bid/Ask. If the boundary is missing/mismatched, the cursor stalls, or a same-millisecond batch cannot be paged past its cap, emit a quality event and mark the interval incomplete. If a same-millisecond cap is unrecoverable, pause that symbol for the remainder of the run rather than repeatedly writing duplicates.

### 14.4 Bars and time alignment

Collect M1/M5/M15/H1/H4. Keep completed bars and the current forming bar separate. Preserve OHLC, tick_volume, real_volume, spread and raw bar-open server time. A bounded recovery query after restart can backfill available completed bars; any remaining gap is explicit.

Store TimeCurrent (last known Market Watch quote time), TimeTradeServer (terminal-calculated server-clock estimate), TimeGMT and local time. TimeTradeServer depends on local machine clock settings; TimeGMT depends on local timezone configuration. Preserve both raw values, the calculated TimeTradeServer-TimeGMT offset estimate, and the lag between the calculated server clock and TimeCurrent. Label the offset calculated_only unless a recent quote provides a close cross-check; that cross-check is not proof of the offset for historical data. Do not convert old bars/ticks with one current offset. Each UTC estimate references a contemporaneous defensible offset observation; when historical offset/DST mapping is unavailable, UTC is null and broker/server time remains authoritative.

Quote age is evaluated in the context of quote sessions. A closed market with no new tick is not automatically stale. Preserve raw SymbolInfoSessionQuote/Trade results, including zero/zero rows, and empirically reconcile them against observed quotes. Do not infer a symbol's trading schedule from a marketing label or symbol name.

### 14.5 Storage, run isolation and recovery

Use unique paths under Common Files, partitioned by account mode, server and run ID. Live and Demo cannot share a fixed output directory. Each run has an immutable manifest with collector build, configured symbols/timeframes, clock samples, source/sequence counts, batch caps, gaps, file hashes and clean/unclean stop state. Chunk rotation bounds memory and disk usage. A restart creates a new run and a visible capture gap; no guessed cursor resume is allowed.

Every collector CSV is UTF-8 with an explicit schema header row; the MQL5 writer must select `FILE_ANSI` with `CP_UTF8` rather than relying on the default UTF-16 mode. Header detection must account for an empty-file BOM if a Unicode mode is ever used again. The Ubuntu ingestor validates headers/schema, record sequence, time ordering, contract fingerprint and file integrity before archiving. Preserve the raw source and create compressed copies. Headerless files are degraded/invalid artifacts; the ingestor must not mistake the first data row for a header and silently shift every column. SQLite is used for run/chunk/spec/quality metadata and measurement manifests; raw high-volume ticks remain in partitioned files. The final archive destination is selected only after checking the actual filesystem/mount and free space.

### 14.6 Versioned market-state packet

The schema is `xauusd.market-state.v1` in `schemas/xauusd-market-state-v1.schema.json`. The snapshot includes exact instrument/contract fingerprint, quote Bid/Ask/spread/age, raw clocks and UTC quality, completed/forming M1/M5/M15/H1/H4 bars, bounded tick summaries and raw references, measurements with units/formula versions, sessions, macro/event/news source records, data-quality issues and provenance hashes.

Tick volume is not called consolidated traded volume. Every value retains its currency and unit. Unknown/missing values are null plus a quality reason. Measurements do not become hidden BUY/SELL gates. The exact canonical model-input hash must match the immutable stored snapshot.

### 14.7 Qwen benchmark

The frozen initial case index is `research/benchmarks/xauusd-challenge-set-v1.yaml`; full design and challenge rules are in `research/xauusd-market-data-collector-and-qwen-benchmark.md`. Benchmark entry and position-management contracts separately. Do not force a single expected BUY/SELL label on interpretive cases. Use independent blinded reviewers for decision quality and retain disagreement. Hard data-integrity failures have deterministic no-new-exposure/rejection expectations.

Pin the exact local Ollama model digest, quantization, context configuration, prompt, schema and runtime. Use schema-constrained JSON with strict parsing and no free-text fallback. Run with bounded context and one inference at a time on the current 4-core/16-GB machine; record cold/warm latency, tokens, memory and timeouts. Compare factual grounding, decision quality and cost-aware economic outcomes separately against always-abstain and one transparent baseline. Synthetic challenge cases are not profitability evidence. The final chronological holdout is sealed before prompt/model/policy iteration ends.

### 14.8 Architecture challenge and non-goals

Key failure cases are timer/NewTick coalescing, CopyTicks synchronization stalls, same-millisecond tick collisions, max-sized batches, server DST/offset changes, ambiguous session rows, Common Files writer collisions, disk exhaustion, stale symbol specifications, zero-valued calculation outputs and non-synchronous spread comparisons. The implementation must surface these as quality events; it must not silently repair them with assumptions.

Kafka, Redis, Postgres, vector databases, cloud feeds, dashboards, multi-agent debate, tick-level LLM inference, collecting every matching symbol and paid data providers are overkill until a measured gap exists. No live execution, account permission changes, strategy direction rules, risk limits or changes to V29 are part of this collector.

### 14.10 Collector raw-data quality contract

Collector v1.05 keeps the v1.04 tick columns and appends `boundary_status`, `copy_error`, `batch_returned_count`, `batch_fresh_count` and `batch_capped`. Boundary status is `INITIAL_WINDOW`, `VERIFIED` or `UNVERIFIED`; nonzero CopyTicks errors are separately retained and make the batch incomplete. Unverified/partial batches are preserved as raw observations but the per-symbol cursor is paused without advancing. A batch cap is pagination, not automatic proof of loss; the inclusive cursor and same-millisecond occurrence count must resume the next request. Legacy v1.04 files remain ingestible as legacy/unclassified.

Every CopyTicks call writes one `tick_poll_metrics.csv` row with request/cursor context, calculated server and GMT call boundaries, monotonic duration, return count, error, boundary/API status, cap flag, cursor before/after and persistence outcome. Batch-related `events.csv` rows append run ID, batch sequence and affected interval timestamps so they can be joined to raw ticks and metrics.

The Python ingestor waits until all tick files in the run are stable before cross-file validation. It validates strict run/symbol tick-sequence continuity across chronological hourly chunks, monotonic timestamps and consistent metadata when one batch spans multiple files. Unverified batches, CopyTicks errors and run-level sequence defects are stored in SQLite quality records; all archived tick chunks for an affected symbol are degraded. No affected data may be admitted as fully valid model input.

Completed-bar recovery has independent pending state and a five-second retry backoff. CopyRates partial data while the timeseries is not synchronized is not promoted as completed bars; it creates an explicit quality event and is retried. A synchronized response shorter than the configured recovery count is recorded as the available-history limit.

The JSON market-state schema remains v1. The ingestion contract is deliberately more detailed than the model packet: raw provenance and run-level findings must be resolved into explicit data-quality state before any snapshot is built. Collector compile success remains separate from runtime completeness and Demo acceptance.

### 14.9 Research implementation boundary

A research-only MQL5 EA, local Python ingestor, schema validator and offline benchmark harness may be implemented under the research tree. Their code must be source-reviewed, compiled by the user's Wine 10 MetaEditor and tested for restart/gap/batch/overlap behaviour. Compilation alone is not proof of completeness. This work does not advance Demo execution or Live authorization gates and cannot submit, modify or close a trade.


## 15. Read-only Gold Workbench and Qwen shadow architecture

### 15.1 Scope and trust boundaries

This section extends the existing Gold collection design in section 14. It does not replace its v1.05 tick contract, the `xauusd.market-state.v1` packet, the benchmark case matrix or the repository's AI decision/execution architecture.

The workbench is a local research subsystem. The initial Qwen experiment is one-symbol, entry-shadow only:
- Account environment: LIVE data source; LIVE is not execution authorization.
- Server: `HFMarketsKE-Live2`.
- Symbol: exact `XAUUSD` only.
- Model: installed local 4B Qwen candidate, exact runtime identity pending local inventory.
- Decisions: `NO_NEW_EXPOSURE`, `PROPOSE_LONG`, `PROPOSE_SHORT`.
- No position management, order sizing, trade commands, order/deal/position modification, close or broker submission.
- One model inference at a time. No concurrent Qwen calls on the current 4-core/16-GB host until measured evidence supports a change.

Keep four processes/authority domains distinct:

1. Existing MQL5 collector: owns the ongoing tick/bar capture and its run files.
2. Snapshot exporter: reads a narrow, configured MT5 market view and publishes a self-contained immutable snapshot in a separate namespace.
3. Python shadow runner: validates snapshots, schedules inference, calls the explicitly configured local Ollama endpoint and journals results.
4. Future execution system: not connected to any of the above during Research/Shadow. No broker command channel or shared execution ledger exists in this milestone.

### 15.2 Repository and branch reconciliation

The canonical repository is `jolla3/jolla-trading-system`. The implementation branch `work/xauusd-market-pipeline-20261114` contains 56 commits from `main` and is zero commits behind. It is the source of truth for the collector, Python ingestor, tests, market-state schema, frozen Qwen challenge set and detailed Gold specification.

The documentation integration was completed on `research/v29-source-audit-20261116`, based on the implementation branch. At the time of integration it compared as 61 commits ahead of `main`, zero behind:
- the original 56 implementation commits remain in its ancestry;
- three documentation commits integrate the Gold Workbench and one-symbol shadow plan into the existing PRD and architecture;
- two commits import the immutable V29 source snapshot and add its forensic report.

The older `research/gold-workbench-establishment` remains a separate three-commit documentation branch from the earlier `main` and diverges from the implementation history. It was not merged wholesale, deleted or rewritten. Its content was reviewed selectively; the canonical Gold implementation/specification was retained.

The current exporter branch, `work/xauusd-snapshot-exporter-20261116`, was created directly from audit commit `df41f5da485a4576e76287da21d1932aef832308`. It is a new feature branch; `main`, the implementation branch, the audit branch and the older documentation branch are not modified by exporter work.

The integrated documentation preserves `research/xauusd-market-data-collector-and-qwen-benchmark.md`, `schemas/xauusd-market-state-v1.schema.json`, `research/benchmarks/xauusd-challenge-set-v1.yaml`, the v1.05 collector, Python ingestor and tests. Do not replace or rewrite those source-of-truth artifacts as part of exporter implementation.

For later branch review, verify commit ancestry and file-level changes rather than relying on branch names or commit counts alone. Do not force-push, rewrite history or delete either historical source branch as part of this integration.

### 15.3 Legacy multi-symbol failure audit

The old V29 multi-symbol/commodity issue is an investigation item, not a pre-approved edit. The exact error text, source path, compiler/build identity, input values, selected symbols, symbol-specific metadata, journal and Experts/Journal logs must be captured.

Audit from the observed failure backward:
1. Identify the exact error string/code and the function that emits it.
2. Trace the call path from symbol discovery/selection through rates/ticks/indicator/market-state acquisition to the failing array/index/handle or filter.
3. Determine whether symbol universe, chart symbol, configured allowlist, Market Watch selection or broker suffix/alias handling is being mixed.
4. Check assumptions that all instruments have the same fields, history availability, digits, point/tick size, sessions, quote currencies, contract sizes or calculation modes.
5. Verify per-symbol isolation of arrays, indicator handles, caches, timestamps, history-ready flags and state.
6. Reproduce with the exact failing multi-commodity configuration; compare with a one-symbol XAUUSD run. Log symbol identity at every boundary.
7. Classify root cause and regression test before deciding whether to patch V29.

Do not solve the problem by truncating the old EA's instrument list, renaming symbols or changing a commodity filter without finding the failing code path. The new research shadow path is explicitly single-symbol XAUUSD as containment, not evidence that the V29 defect is resolved. No V29 source modification is authorized by this plan.

### 15.4 Snapshot exporter

The exporter is a separate read-only MQL5 EA attached to its own chart/context. It is a new observation producer; it does not reuse, fork or modify the running collector. It must never read a CSV or other file that the collector is actively appending.

**Identity and startup fence**

- Source defaults pin production shadow to HFM LIVE/real, server `HFMarketsKE-Live2` and exact symbol `XAUUSD`. The only additional accepted tuple is explicit engineering DEMO, server `HFMarketsKE-Demo2`, account mode `demo`, same exact symbol. No other broker/server/account/symbol tuple is accepted.
- Startup checks terminal connection, normalized HFM company identity, server/account mode, and exact symbol properties. It checks `SYMBOL_SELECT` and refuses to run if XAUUSD is not already in Market Watch. It does not call `SymbolSelect`, infer a symbol from the attached chart, enumerate other instruments or change terminal settings. The company, server, mode and symbol-selection tuple is revalidated every five-second timer; identity drift stops the exporter and removes only its incomplete staging files.
- The default publisher accepts LIVE only. DEMO requires explicit `--environment DEMO` and a separate output directory. No account login, balance, equity, positions, orders or credentials are read into the packet.

**Trigger and bounded market reads**

- Use a low-frequency millisecond timer (initial target 5 seconds) only to detect a new M15 bar. Produce at most one snapshot per newly completed M15 interval. Do not build a tick-triggered or 500 ms exporter.
- Read exactly 64 completed bars for M1/M5/M15/H1/H4 plus one separate forming bar per timeframe. Use `CopyRates` with fixed bounds, check `SERIES_SYNCHRONIZED`, and require the exact count. If any required series is partial/unsynchronized, retry only within a small bounded attempt window; otherwise record a skipped snapshot and wait for the next eligible M15 boundary. Never label partial history complete. Record the combined duration and request count of the ten CopyRates calls.
- Read the current quote with `SymbolInfoTick` after the history requests and validate quote age against the configured maximum. A stale quote prevents publication.
- The recent `CopyTicks` sample is disabled by default (`InpTickSampleCount=0`) to minimize initial history synchronization and shared-terminal load. It may be enabled with a hard cap of 64 only during a controlled DEMO measurement after the CopyRates/collector baseline. MQL5 documents that the first call may wait up to 45 seconds while tick history synchronizes. If enabled, request it at most once per eligible M15 snapshot, preserve count, cap status, sample interval, cursor quality and call duration, and always mark the cursor `incomplete`; it is not a replacement for collector tick evidence. A stale quote after the call rejects the snapshot.
- Record the exact instrument contract fingerprint using the same field set and SHA-256 construction as the collector's `BuildSpecFingerprint`. Preserve original broker-server times. A calculated UTC estimate and its offset quality are labelled as estimates, not broker-observed UTC.

**Snapshot envelope**

Emit the existing `xauusd.market-state.v1` schema, not a new input schema. Required envelope fields include `schema_version`, unique `snapshot_id`, `captured_at`, research `decision_scope`, exact `instrument`, `clock`, `quote`, M1/M5/M15/H1/H4 `bars`, bounded `ticks`, `measurements`, `sessions`, `external_context`, `data_quality` and `provenance`.

The existing v1 schema intentionally has no top-level `last` or tick-flags quote field; include those observed tick values as typed `measurements`, without adding unapproved properties to the input contract. Its session envelope contains schedule references rather than the full session timetable; report unmeasured schedules as unknown/not measured. Macro/event/news arrays may be empty only with explicit data-quality issues stating that these feeds are not connected. Unknown values are null or marked unknown; they are never calculated from guesses.

The payload hash cannot be embedded in the payload bytes it hashes. Keep `payload_sha256`, payload byte length and snapshot identity in the separate readiness manifest / publisher record. The optional input-schema hash field is null or omitted for this protocol.

**Closed-file handoff and atomic publication**

The exporter writes a uniquely named payload such as `<snapshot_id>.pending.json` in its own MT5 Common Files namespace:
`JollaResearch/QwenShadow/<LIVE-or-DEMO>/<matching-HFM-server>/XAUUSD/<exporter_run_id>/pending/`.

It flushes and closes the payload before writing a separate `<snapshot_id>.ready.json` manifest. The manifest contains protocol version, exact payload basename, byte length, snapshot ID, exporter/schema version, account environment/server/symbol, contract fingerprint, payload SHA-256 and capture timestamp. The publisher ignores missing/invalid manifests, missing payloads, unsafe paths, size mismatches, malformed JSON, schema failures, hash mismatch or identity mismatch. It never reads a `.pending` file without its valid readiness manifest.

Do not treat MQL5 `FileMove` as atomic: the MQL5 API documents a move/rename operation but does not promise atomic visibility. The Python publisher reads and verifies the closed Common Files payload, writes its exact bytes to an exclusive temporary file in the final Linux published directory, flushes and fsyncs, verifies the digest, checks filesystem identity, and performs same-filesystem POSIX `os.replace`. Only immutable final `.json` files in that published directory are eligible for the future Qwen runner. Existing final files are never overwritten; same ID/same hash is an idempotent repeat, and same ID/different hash is a hard conflict.

The payload and readiness marker are exporter-owned evidence. The publisher does not rotate, truncate, rename or delete any collector file. Do not remove the handoff source until a separate retention policy is designed.

**Read-only and non-interference proof**

Static source review must confirm no `CTrade`, `OrderSend`, `OrderSendAsync`, `OrderCheck`, position/order/deal enumeration or mutation API, terminal permission change, shell/HTTP/Ollama call or execution-ledger access. The code must not write anywhere beneath `JollaResearch/HFM/`. Tests assert the exact single-symbol identity and absence of forbidden APIs.

Separate chart context does not mean zero shared resource impact. The exporter shares terminal CPU, history synchronization, filesystem and Market Watch state with the collector. Measure exporter CopyRates/CopyTicks duration, memory/CPU where measurable and collector `TIMER_LAG` / poll-duration changes during a short controlled test. Start with the lowest cadence; stop exporter testing, not the collector, if measurable adverse impact appears.

**Plan challenge and mitigations**

- A 500 ms timer / OnTick loop would duplicate work and contend with the collector. Use a 5-second timer solely to detect M15 completion.
- The first `CopyTicks` call can wait during history synchronization (up to 45 seconds). Keep it disabled by default; enable no more than 64 ticks only in controlled DEMO after measuring baseline shared-terminal impact.
- Assuming `CopyRates` returns the requested history is unsafe. Require synchronization and exact counts, bound retries and reject partial packets.
- A same-name temp file or MQL5 `FileMove` is not proof of atomic publication. The closed-payload/readiness-manifest protocol prevents readers from consuming the writer's active file; Python `os.replace` publishes the final immutable file atomically on the same filesystem.
- Empty session/news arrays can be misread as “no events.” Add explicit quality issues and unknown/not-connected status.
- A separate chart still shares terminal and history resources. Measure timer lag and polling duration before increasing cadence.
- A hash stored inside the object being hashed is self-referential. Store the payload digest in the external readiness/publisher record.

### 15.5 Qwen entry-shadow output contract

The current `xauusd.market-state.v1` is the model-input schema; it is not an output schema. Add a separate strict versioned output schema, provisionally `xauusd.entry-shadow-decision.v1`.

The first contract is entry-only:
- `decision`: `NO_NEW_EXPOSURE`, `PROPOSE_LONG` or `PROPOSE_SHORT`;
- exact `snapshot_id`, `snapshot_hash_sha256`, schema version, symbol and instrument fingerprint consumed;
- thesis summary and intended horizon;
- supporting evidence references that resolve to the input packet;
- contradictory evidence references and how they affect the thesis;
- conditional entry idea only as a research description, not an executable order;
- thesis invalidation conditions/levels with exact source evidence;
- uncertainty, unknowns and explicit abstention reason;
- generated timestamp, model release identity, prompt/schema version and expiry.

Do not include lots, leverage, risk percentages, SL/TP order instructions, filling policy, trade ticket, order request or broker command fields. A proposal with unresolved evidence references, stale/mismatched snapshot identity or unavailable required market data is rejected or converted to a deterministic no-exposure result by the harness; the model cannot overrule data-quality gates. No free-text fallback when structured output fails.

### 15.6 Local Qwen runner and inference scheduler

The runner:
1. discovers only finalized immutable snapshot files from the dedicated exporter output directory;
2. validates SHA-256, JSON Schema, account environment, server, exact symbol and contract fingerprint;
3. rejects wrong-symbol, stale, malformed, unsupported-schema, incomplete-critical-field and permission/identity-mismatch snapshots before model invocation;
4. prepares a bounded prompt from one snapshot. Do not concatenate other symbols or entire raw tick histories;
5. calls only the configured loopback Ollama endpoint and never exposes tools, shell, filesystem or network browsing to the model;
6. enforces one active inference. While busy, retain at most the latest eligible snapshot per symbol/scope and record superseded IDs; do not build a stale FIFO backlog;
7. uses strict JSON Schema-constrained output where supported by the pinned Ollama version, then independently parses and validates the returned bytes against the output schema;
8. writes an append-only shadow journal record with exact input/output hashes, model/prompt/schema/runtime identity, timestamps, queue wait, inference duration, token counts when available, timeout/error, validation and operator annotation.

No outbound inference API is required. No automatic model pull, alias mutation or tag replacement is permitted during pinning. The model process is not given an MT5 connection or command adapter.

### 15.7 Model pinning and benchmark protocol

Before the first decision experiment, capture:
- `ollama --version`;
- `ollama list` exact model name, model ID/digest and size;
- `ollama show <model> --modelfile` and parameters/template where supported;
- model format/quantization/context settings;
- host RAM/CPU and competing MT5/Ollama processes;
- prompt and output schema hashes;
- temperature/top_p/seed/context/output-token limits and stop settings;
- cold-start/load duration, warm inference duration, tokens/sec, timeout/error rate and peak process memory where measurable.

Do not infer an installed model's identity from a tag alone. Do not download or replace the model during the audit. Use one request at a time and a small fixed benchmark set first. Measure prompt length and response size so the model context budget is not exceeded. Pin the exact runtime and model digest per shadow journal record.

Run the existing frozen challenge cases as reasoning-mechanics tests, but label synthetic cases synthetic. Start with schema/grounding cases, then finalized DEMO engineering fixtures, then finalized LIVE XAUUSD snapshots. No alternate-instrument or DEMO market-data run is approved as an engineering corpus. Parser, validation and scheduler mechanics must use deterministic synthetic fixtures only. Develop prompts on a development set and retain a chronological unseen validation/test set for later claims.

### 15.8 Shadow journal and no-execution invariant

A shadow record contains:
- shadow_id, created_at and terminal/source timestamps;
- exact account environment/server/symbol/contract fingerprint;
- snapshot file path/reference, SHA-256, schema version and source-run IDs;
- model name/digest, quantization, Ollama/runtime version, prompt/schema hashes and generation parameters;
- request start/finish, queue time, inference duration, cold/warm state, token counts where supported and resource metrics;
- raw response bytes/hash, parsed response, schema-validation findings, factual evidence-reference findings, action, uncertainty and abstention;
- operator review state and notes, recorded as a separate annotation rather than editing the model output.

The journal is append-only. A correction is a new annotation/event referencing the original record. The shadow process has no broker credentials, no trade API, no execution database access and no mechanism to call an MT5 command sender. Network access is restricted to the loopback Ollama inference service. Algo Trading remains OFF during the current LIVE research run, but this is defence-in-depth: source and binary read-only audit is still required.

### 15.9 Delivery gates

1. Repository/provenance reconciliation: complete; 56 implementation commits, three docs integration commits and two V29 audit/import commits are preserved on the integrated lineage.
2. Legacy failure audit: source-level V29 audit complete; exact historical runtime failure and reproducible root cause remain pending. No V29 patch until evidence supports one.
3. Snapshot exporter: exact one-symbol identity, read-only API boundary, bounded reads, complete v1 packet, closed-file readiness handoff, schema/hash/identity validation, final same-filesystem atomic publication and measured collector impact.
4. Output schema/runner: strict versioned decision schema, one-active inference/coalescing, append-only shadow journal and fault tests.
5. Model pin: local exact digest/runtime/parameters captured; reproducible cold/warm benchmark and memory/latency report.
6. Shadow observation: XAUUSD-only input and journal verified; zero broker commands; rejected/abstained/stale/invalid cases covered.

### 15.10 Open implementation decisions

- Exact file-by-file ancestry/merge strategy for the prior documentation branch; this new branch must preserve the complete 56-commit implementation branch.
- Exact legacy V29 error, source path, runtime configuration and root cause.
- Whether the separate exporter can prove same-volume atomic publication in MT5 Common Files; if not, select a verified IPC/staging handoff.
- Export cadence and its measured effect on collector polling/timer lag.
- Final output schema fields and maximum prompt/context budget.
- Exact local model tag/digest/quantization/runtime and available memory under MT5+Ollama load.
- Shadow journal format and location, separate from source code, raw archive and future execution ledger.
- Root-cause and property mapping for the `terminal_trade_allowed=true` manifest discrepancy.


## 16. Milestone overlay — XAUUSD research data foundation (2026-11-16)

This dated overlay records implementation reality without superseding the target architecture in Sections 1–13 or the longer-term Gold Workbench/Qwen shadow design in Section 15. The full destination remains the portfolio-aware AI trading system: one account-level decision authority, separate entry and per-position management requests, deterministic account supervision, durable reservations, one execution coordinator, reconciliation and staged authorization. The current milestone implements only the research data foundation needed by those later components.

### 16.1 Current runtime topology

The observed LIVE topology is:

- Existing collector: read-only MQL5 EA, collector v1.05, run `20261116_125554_93567973`, HFM LIVE / HFMarketsKE-Live2, runtime manifest `configured_symbols=XAUUSD`, `run_status=RUNNING`. Its symbol inventory and tick files contained XAUUSD only.
- At the time of the initial 2026-11-16 audit, the collector source default was `InpSymbols="XAUUSD,XAUUSD247"`; this did not prove the active run's configuration. The runtime manifest recorded XAUUSD only. A subsequent repository-only patch narrowed the source default to XAUUSD; see the current milestone update. The running terminal instance was not changed.
- Snapshot exporter: separate EA/chart, exact XAUUSD, separate `JollaResearch/QwenShadow` handoff namespace. It samples at completed M15 boundaries and captures M1/M5/M15/H1/H4 completed plus forming bars and a quote.
- Publisher: consumes readiness manifests and closed payloads, validates identity/schema/size/digest, and publishes immutable snapshots through a same-filesystem temporary file and `os.replace`.
- The exporter does not read or write the collector namespace. Both EAs still share terminal, broker connection, CPU, memory and history resources; non-interference is therefore measured, never assumed.

### 16.2 Observed evidence and limits

- MetaEditor compile log: 0 errors, 0 warnings; EX5 installed. This is compile evidence, not full runtime proof.
- Python tests: 64 passed, covering publisher/ingestion and static source contracts. They do not exercise the EA inside MT5.
- Ten LIVE XAUUSD M15 snapshots (opens 15:45 through 18:00 broker time) were published and independently audited. All ten source/published payloads were byte-identical; readiness-manifest SHA-256 and byte counts matched; nine adjacent M15 intervals were exactly 15 minutes. Each snapshot contained 64 sorted unique completed bars per timeframe and one forming bar per timeframe. Across the ten snapshots, 3,200 completed bars and 50 forming bars passed OHLC and nonnegative volume/spread-field checks; all ten quotes passed Bid/Ask/mid/spread consistency checks. Complete overlapping OHLC aggregation had zero mismatches across 120 M1→M5, 210 M5→M15 and 40 M1→M15 parent candles.
- One 60-second coexistence sample showed collector poll/file progression and no sign of degradation in the observed records. Sampled process CPU averaged 9.60% of one core, peaked at 17%, and RSS was approximately 152–154 MiB. This is not a before/after baseline, proof of zero impact or a guarantee against rare timer lag.
- The current packet is degraded by design: tick sampling is disabled; external context and session schedule are not materialized; instrument class is unknown. It is not approved as an unqualified AI decision input.
- Completed-bar timestamps are naive broker-server wall time. The observed server clock was UTC+2 and EAT UTC+3. Do not silently convert those values to UTC.

### 16.3 Data architecture gap

The present raw CSV ingestion/archive and JSON snapshot publication paths do not yet constitute a normalized analytical research database. Keep these responsibilities distinct:

1. **Immutable raw archive:** preserve original bytes, source/run identity, hashes, timestamps and provenance.
2. **Validation/index metadata:** schema/version checks, sequence and boundary findings, quality events, stable-file state and publication journal.
3. **Normalized research store:** queryable canonical ticks, quotes, bars, clocks, sessions and time-valid instrument specifications, each linked to raw source records.
4. **Derived analytical datasets:** reproducible frequency, spread, quote-gap, volatility, session, regime and price-action measurements with formula/version, units, input lineage and observation time.
5. **Consumers:** replay, benchmark and eventually the Qwen shadow path. Consumers read validated immutable or normalized data, never actively appended collector files.

#### Selected storage decision (host benchmark-supported; normalized store not yet implemented)

Use the existing SQLite `index.sqlite3` as the raw-archive catalogue and add one persistent local DuckDB `research.duckdb` as the normalized analytical store. Keep the immutable gzip CSV/JSON archive as the evidence source of truth. Export Parquet only for frozen, reproducible research datasets; do not maintain a permanent Parquet mirror. This avoids duplicating the normalized facts across an additional file dataset while retaining a portable export format. The separate future account decision/risk/execution ledger remains SQLite; the research DuckDB database has no broker-command authority.

The normalized research database is scoped to HFM / HFMarketsKE-Live2 / LIVE / XAUUSD. It must reject XAUUSD247 and DEMO data from this active research path. The normalizer reads only stable archived bytes, never actively appended MT5 Common Files. It tracks a per-source-path row checkpoint and prefix fingerprint, processes only appended rows, and commits data plus checkpoint atomically in DuckDB. A changed historical prefix is quarantined as a source-integrity issue, not silently rewritten.

#### Identity, provenance and time contract

- **Ticks:** candidate fact identity `(run_id, symbol, tick_sequence)`, accepted only after run-level sequence validation. Multiple ticks may share one millisecond; timestamp-only deduplication is forbidden. `batch_sequence` groups a CopyTicks batch and is not an individual-tick key. Preserve every source occurrence and attach source-relative path, SHA-256 and row number.
- **Poll metrics:** `(run_id, symbol, poll_sequence)`. **Quote snapshots:** `(run_id, symbol, poll_sequence)`. **Clock samples:** `(run_id, poll_sequence)`.
- **Completed bars:** canonical market-bar identity is symbol/timeframe/broker-server open time, with separate run/source observations. A bar repeated across overlapping snapshots is not a new market bar. **Forming bars** are observations, not final bars.
- **Events:** source SHA-256 plus source row number preserves distinct occurrences, including identical-looking rows.
- **Snapshots:** snapshot ID and payload SHA-256 identify the immutable packet; repeated contained bars remain capture sightings and must not inflate market-bar counts.
- **Time:** retain original broker-server wall time and raw millisecond values. Do not infer UTC from the numeric shape of a timestamp or apply one present-day offset to history. UTC derivation requires contemporaneous clock evidence with defensible provenance.

DuckDB is embedded and its MVP access model is single-writer-process. Serialize ingestion and analysis access under a process lock; do not run a second process as a concurrent writer. The host benchmark used two threads and a 4 GiB memory cap on ext4 and supports those as initial MVP settings, not immutable production limits. This is a cap, not memory reserved from the host. DuckDB supports persistent storage and larger-than-memory spill, but larger multi-run datasets, cold-cache behavior and future query changes still require measurement. Keep temporary storage on a verified local filesystem.

#### Python runtime and dependency lifecycle

The verified host runtime is Python 3.14.4. Pin the DuckDB Python dependency to `duckdb==2.0.0` in `research/tools/xauusd_market_data/requirements-research.txt`; the 2.0.0 Python client requires Python 3.11 or newer. The project environment is one persistent virtual environment at `$HOME/.venvs/jolla-xauusd-research`, deliberately outside the repository and all worktrees. It is shared across branches and reused by research ingestion, the snapshot publisher and benchmark tools. The combined research requirements include the publisher's existing JSON Schema requirement plus the pinned DuckDB client. The publisher-only requirements file remains a minimal option for users who only run publication. Install the combined environment once; do not create/delete a venv per benchmark, reinstall DuckDB on each run, or install packages into system Python. Environment setup and reuse are operational prerequisites, not part of the DuckDB database schema.

#### Preliminary host diagnostic — not acceptance evidence

A validated HFM LIVE / HFMarketsKE-Live2 / XAUUSD complete-batch prefix of 183,272 rows (tick sequences 1–183,272) was prepared from eight closed hourly CSV chunks. The final cross-hour batch 50850 was reconciled against active hour 19 and excluded from the benchmark fixture. The repository validator reported zero per-file and cross-chunk issues for the resulting prefix, and all eight source hashes were rechecked unchanged.

One Python-batched load diagnostic reported SQLite at 4.968 seconds and DuckDB Appender at 6.178 seconds. It is a single sample, includes Python parsing and validation, and does not establish engine throughput or justify a storage change. The aggregate counts and timestamp bounds matched; average spread differed by approximately 1.65e-14 because floating-point aggregation is not bit-identical. The first one-shot benchmark's comparator abort remains unexplained as a historical incident. It is superseded for the storage decision by the replacement three-path harness: its comparator self-tests and all three repeated row/provenance and query-equivalence checks passed. The old failure must not be retroactively attributed to floating-point noise.


#### Tick fact benchmark schema and source provenance (provisional; implementation pending)

The first host benchmark uses the audited collector v1.05 tick contract and preserves all 25 source columns:
- `symbol`, `run_id`, `clock_quality`, `boundary_status`, and the five raw broker/calculated time strings are text.
- `batch_sequence`, `tick_sequence`, `tick_time_msc_server`, `calculated_server_minus_gmt_seconds`, `last_quote_lag_ms`, `tick_age_calculated_server_ms`, `flags`, `volume`, `copy_error`, `batch_returned_count` and `batch_fresh_count` are integer values.
- `bid`, `ask`, `last` and `volume_real` are floating-point values; `batch_capped` is boolean.
- Add `source_relative_path`, `source_sha256` and `source_row_number` to every normalized benchmark row. The row number is the physical CSV line number, including the header as line 1. The hash is the SHA-256 of the complete immutable source file, including any terminal row excluded from the current benchmark prefix.

For this host fixture, the eight closed hourly chunks (hours 11–18) contain 183,273 physical rows, continuous sequences 1–183,273, all with the exact run ID and symbol. The benchmark includes sequence 1–183,272 only. Sequence 183,273 is the single closed-file row of batch 50850; its metadata says three rows were returned and two fresh rows persisted, and the batch crosses into the next hourly file. Exclude that incomplete terminal batch from the fixture, not from the raw source. The independent full-row audit found no blank fields, malformed timestamps, invalid/non-finite numerics, nonpositive bids, crossed quotes, unexpected identity or sequence discontinuity. The sample has only `VERIFIED` and `INITIAL_WINDOW` boundaries, zero CopyTicks errors and no capped batches. These are sample-specific observations, not universal nullability or collector-completeness guarantees.

Keep all raw time strings as broker/calculated clock text and `tick_time_msc_server` as its original integer. Do not parse naive server time as UTC or synthesize a timezone. Zero-valued `last`, `volume` and `volume_real` remain zero observations, not NULL. The benchmark schema is provisional; any later normalization version must explicitly handle legacy v1.04 fields, missing optional values and quality status rather than assuming this sample's complete v1.05 rows define every future input.

The candidate tick identity is `(run_id, symbol, tick_sequence)`. Store all repeated-millisecond ticks independently. Build/validate uniqueness only after loading in the benchmark and report index construction separately. Each row retains source path, full-file hash and physical source row so any derived value can be traced back to immutable bytes.

DuckDB 2.0's native CSV `columns` option supplies an explicit source schema and disables type autodetection. The filename virtual column can identify the source file, but the benchmark must still attach the precomputed complete-file SHA-256 and deterministic physical CSV row number. Do not rely on inferred types or a path-only lineage record.

For the disposable benchmark fixture, a compound unique index can verify that the audited sample has no duplicate `(run_id, symbol, tick_sequence)` market keys. This is a fixture check, not the production fact-table key: production must preserve duplicate source occurrences and cannot enforce uniqueness on this market key. In DuckDB, compound ART indexes are not eligible for ART index scans; index scans are limited to eligible single-column indexes. Treat the benchmark index as a measured fixture integrity check, not a production lookup accelerator. Capture `EXPLAIN` plans for selective sequence queries and measure a separate single-column `tick_sequence` index only as an explicit optional variant. Its build time, database footprint and memory cost must be visible. Do not add it by default merely to make a benchmark query look faster.

DuckDB Appender buffers rows and flushes on explicit `flush()` or successful context-manager exit. The benchmark must make the transaction boundary explicit and roll back on conversion/append failure; a partially flushed Appender batch must never be mistaken for a successfully committed complete dataset. The SQLite comparison explicitly sets WAL plus `synchronous=FULL`; this is not interchangeable with the faster but less durable WAL/NORMAL profile.

#### Host benchmark protocol, completed fixture result and plan challenge (2026-11-16)

The failed preliminary `full_summary` result comparator remains unexplained. The 1.65e-14 spread-average difference is not, by itself, proof that the comparator failure was harmless. The replacement must report the exact query, column, row, Python types and values for every mismatch. Integers, text, booleans, NULLs, row counts and ordered identity/provenance compare exactly. Floating-point outputs use declared per-field absolute and relative tolerances. Unit tests must show that a tiny rounding difference passes and an actual value/key/NULL/type/shape mismatch fails.

Run three ingestion paths against the same frozen source prefix:
1. SQLite `executemany` through Python CSV parsing and type conversion.
2. DuckDB Python Appender through the same Python parsing/conversion path.
3. DuckDB native `read_csv` / `INSERT ... SELECT` with an explicit schema and no automatic type sniffing.

These report end-to-end source-to-committed-store time, not pure database CPU time. Rotate the order across three repeats, use a fresh temporary database per run and preserve the source hashes before/after. Measure source-to-load/commit, unique-index construction and checkpoint separately; report both total durable completion and database footprint. The SQLite baseline uses WAL with `synchronous=FULL`. DuckDB uses two threads and a 4 GiB memory cap. All benchmark files live temporarily on the verified local ext4 home filesystem. Do not claim a cold-disk result when the OS page cache has not been cleared.

Correctness gates precede query timing: exact row count and sequence bounds; uniqueness of the candidate key; exact ordered tick identity and provenance; exact non-floating fields; and independent source-derived checks for spread/frequency aggregates. The representative query mix is full-run summary, boundary/clock-quality aggregation, time-window spread/frequency aggregation and selective sequence lookup. Warm queries are repeated and reported with median and dispersion; the first query after reopen may be reported separately but not labelled cold storage. Float tolerance and comparator outcomes are recorded per field.

The benchmark is a decision challenge, not a ceremony to justify the previously selected engine. Native CSV parsing may reduce the source-to-store time because it changes where parsing occurs; it must not be presented as an isolated DuckDB storage-engine advantage over Python executemany. Appender versus SQLite executemany is the closer shared-parser comparison. Include index and checkpoint cost, storage footprint, and target analytical query performance before accepting the architecture. A faster bulk load that loses key/provenance correctness or produces materially worse query/storage behaviour fails.

The harness implementation is committed at `research/tools/xauusd_market_data/benchmark_storage.py`; focused tests are in `research/tools/xauusd_market_data/tests/test_benchmark_storage.py`. The DuckDB 2.0.0 self-test passed 16 checks, the complete Python suite passed 75 tests, and the three-repeat host benchmark completed with full correctness/provenance and query-reference passes.

#### Three-repeat host results and scoped decision (2026-11-16)

The replacement host benchmark ran three fresh-database repetitions per ingestion path in rotated order on ext4. Runtime: Python 3.14.4, SQLite 3.46.1, DuckDB 2.0.0; DuckDB two threads and 4 GiB memory cap; SQLite WAL with synchronous=FULL. Each warm query has 15 observations (five repeats in each of three trials).

| Path | Median load/commit | Median index build | Median checkpoint | Median durable total | Final DB size |
|---|---:|---:|---:|---:|---:|
| SQLite executemany | 3.461 s | 0.243 s | 0.127 s | 3.838 s | 67.54 MiB |
| DuckDB Appender | 4.574 s | 0.066 s | 0.005 s | 4.644 s | 6.26 MiB |
| DuckDB native CSV | 0.832 s | 0.047 s | 0.005 s | 0.887 s | 6.26 MiB |

DuckDB native CSV was about 4.3× faster end-to-end than SQLite and the final database was about 10.8× smaller. That native path includes CSV parsing inside DuckDB and is not a pure engine-throughput comparison. With the same Python parsing/conversion path, DuckDB Appender was slower than SQLite.

Warm analytical medians: full summary 99.10 ms in SQLite versus 2.76–2.79 ms in DuckDB; quality aggregation 189.90 ms versus 5.74–6.94 ms; four time-window queries 40–47 ms versus 1.74–2.42 ms. SQLite point lookups were about 0.018–0.030 ms median; DuckDB point lookups were about 2.1–5.7 ms. DuckDB EXPLAIN plans showed sequential scans for those point lookups despite the compound unique index. The index is therefore a key-integrity constraint, not a composite point-lookup accelerator. A single-column tick_sequence index remains optional and unmeasured.

Every repeat passed exact ordered identity/provenance and non-floating field comparison, declared floating-point tolerances, independent Python aggregate references and five source point lookups. All three stores were query-equivalent; source hashes before/after were unchanged. Temporary databases were removed; no production research.duckdb was created; the live MT5 collector and raw source files were untouched.

Decision: use DuckDB for the normalized analytical research store on this tested host/workload, with native CSV ingestion as the initial bulk-load candidate. Retain SQLite for the raw archive catalogue and the independent account decision/risk/execution ledger. This is fixture-scoped host benchmark acceptance, not production-scale acceptance. Normalized schema implementation, immutable-source checkpoint/replay, rollback/recovery and multi-run tests remain required. The earlier preliminary comparator abort is still unexplained historically; the replacement comparator and repeated benchmark all passed.

**Plan critique:** the main risks are parser-work asymmetry, numeric coercion, the prior under-diagnosed comparator, hidden terminal-batch inclusion, index build cost, commit/checkpoint durability, and warm-cache bias. Do not add a permanent Parquet mirror, streaming infrastructure, parallel writers, a second DuckDB process, or broad multi-symbol ingestion to solve this benchmark. The missing controls are now explicit: full-file source provenance, physical row numbers, three ingestion paths, repeated rotated trials, independent aggregate references, and an explicit terminal-prefix rule.

The normalized store is not implemented by this milestone. The existing SQLite run/chunk/spec/quality tables remain archive/index metadata, not analytical fact tables. Before normalizer code, finish the typed table schema, append checkpoint/replay protocol, malformed/duplicate/late-record policy, quality propagation and recovery behavior. The host benchmark is complete for the audited fixture, but it does not validate the ingestion implementation or larger-scale behavior. Do not silently drop source occurrences or create a second authority for broker facts.

### 16.4 Instrument scope and historical preservation

The current LIVE collection and first Qwen shadow scope are exact broker symbol XAUUSD on HFMarketsKE-Live2. Historical broker-inventory references to other instruments explain earlier research decisions only. They are not approved product inputs, separate engineering datasets or candidates for future allowlist expansion under this product decision.

At the time of the initial audit, the collector source default listed XAUUSD and XAUUSD247 while the observed run manifest recorded XAUUSD only. The repository default has since been narrowed to XAUUSD only; verify the static guard and future-build compile, and do not alter the currently running collector.

### 16.5 Current implementation state

**Implemented and evidenced:** exporter source/build, separate readiness handoff, publisher validation/atomic publication, 64 passing Python/static tests, ten independently validated LIVE snapshots (3,200 completed bars, 50 forming bars and zero mismatches across 370 complete M1/M5/M15 aggregation comparisons), and one bounded coexistence observation.

**Pending:** longer exporter/collector coexistence observation and acceptance; host verification of the repository-only XAUUSD default patch (static test and clean MetaEditor compile); archive-catalogue revision/event-occurrence/JSON snapshot fixes; final normalized DuckDB schema and source-checkpoint/replay implementation; research-store implementation; analytical dataset pipeline; Qwen output schema/runner/journal; exact local model pin and benchmark; four-week coverage assessment; V29 runtime root-cause reproduction. The host benchmark supports DuckDB for the tested analytical workload but is not production-scale acceptance.

The V29 source-level audit is complete but the historical multi-symbol runtime failure has not been reproduced. No V29 patch is authorized by the source audit alone.

### 16.6 Transition to the target system

The milestone sequence is: preserve the working collector/exporter runtime → complete read-only archive/provenance and recovery gates → implement the normalized ingestion worker after transactional and restore/rebuild acceptance → build and validate the pure descriptive analysis library in parallel using synthetic fixtures → run it against admitted HFM LIVE XAUUSD only → establish reproducible research datasets → later build the one-symbol XAUUSD Qwen shadow schema/runner and benchmark the pinned local model → consider execution only after the existing account, risk, coordinator, recovery and authorization gates pass.

This sequence does not remove or weaken the target architecture. It makes the dependency path explicit: the future AI trader depends on trustworthy market/event data, reproducible evidence and independent evaluation before it can be considered for any broker authority.

### 16.7 Historical normalized-store design review — archive and recovery prerequisites (2026-11-16; status superseded by §16.8)

Historical review note: when this section was written on 2026-11-16, the archive-catalogue revision and occurrence prerequisites had not yet been implemented. The original defect analysis and proposed design are retained below as historical rationale. The hardening implementation and the additional defects found during follow-up verification are recorded in §16.8.

#### Existing-tool audit

- `research/tools/xauusd_market_data/ingest.py` is the raw CSV archiver/cataloguer. It checks file stability, hashes original bytes, creates deterministic gzip copies and records run/chunk/specification/quality metadata in SQLite. It is not the normalized DuckDB ingestor.
- The SQLite `chunks` table can retain multiple content hashes for one `(run_id, relative_path)`, but the archiver does not record every observation of a path. If a previously catalogued hash reappears after a newer version, `INSERT OR IGNORE` skips it and the normalizer has no observation proving that the path regressed. Add an append-only source-version head-transition ledger and an explicit per-path head/revision state before relying on append-only checkpoint semantics. Record first-seen and actual digest/head transitions (for example A → B → A), but do not create a new catalogue event for every unchanged scan of the same current digest.
- The legacy SQLite `quality_events` uniqueness rule is `UNIQUE(run_id, row_fingerprint)`. Identical event contents at two source rows are therefore collapsed. Preserve the SQLite occurrence key `(run_id, source_relative_path, source_record_number)` without renumbering it; `source_record_number` is header-inclusive, so the first data row is 2. Future normalized DuckDB facts use `(source_epoch_id, data_record_ordinal)` instead. Attach the immutable source-object ID/hash as version provenance and keep the row fingerprint as a non-unique comparison aid. A full-file hash changes on append and must not turn every prior row into a new occurrence.
- Existing source-chunk validation status and run-issue rows are not a versioned assessment history. A later source version may change the assessment of an earlier cross-file batch, while old issue rows remain. Add versioned run/symbol/batch assessments tied to the fingerprint of the current source-version set. Never erase an earlier assessment; a new assessment supersedes it for current eligibility.
- The CSV archiver scans collector CSV files. The snapshot publisher writes immutable final JSON files through a separate path and does not add them to the SQLite raw archive catalogue. Before JSON snapshot facts are normalized, archive those published payloads as content-addressed gzip objects and catalogue their ID, hash, size, schema, capture time and path. Do not silently treat an unindexed published directory as the same raw-archive contract.
- On consumption, independently verify that the catalogued archive object exists, resolves inside the configured archive root, decompresses successfully, has the catalogued original byte count and hashes to the catalogued full-source SHA-256. Do not assume a catalogue row proves that its gzip object still exists or is intact.

#### Normalized source and transaction boundary

The normalizer reads only immutable archive objects referenced by a read-only SQLite catalogue snapshot. It does not scan Common Files, read actively appended MT5 files, modify the archive, or write back into `index.sqlite3`. SQLite and DuckDB are separate database files and cannot be treated as one atomic transaction. Do not attach SQLite and DuckDB and imply cross-database atomicity: DuckDB documents that transactions are atomic per database file and a transaction can write to only one attached database at a time. The normalized checkpoint and normalized facts must commit together in DuckDB; the SQLite catalogue is an upstream inventory, not a second checkpoint authority.

DuckDB's embedded MVP is one owning process with a process-lifetime exclusive lock, two threads and the measured 4 GiB memory cap. No concurrent writer process or Quack service is introduced in this milestone. Check the exact pinned DuckDB version and schema version before opening the store.

#### Source-object and checkpoint model

Use two distinct identities:

1. **Immutable source object:** a deterministic key derived from `run_id`, source-relative path and full decompressed source SHA-256. Store source type, archive-relative path, byte size, schema/header fingerprint, record count, source run identity and catalogue observation reference once in a `source_objects` table.
2. **Logical source path:** `(run_id, source_relative_path)`, whose observed revisions are recorded in append-only order. A `source_path_checkpoint` row records the current accepted source-object key, committed data-record count, header/schema fingerprint and SHA-256 of the exact raw-byte prefix through the last committed record.

For each newly observed source revision:
1. Verify archive path containment, decompression, byte count and full SHA-256 against SQLite catalogue metadata.
2. Validate the exact source header/schema and expected HFM LIVE / HFMarketsKE-Live2 / XAUUSD identity. Do not infer types or allow DEMO/XAUUSD247 rows into the active database.
3. Compare the saved prefix fingerprint against the same byte prefix of the new immutable version. A byte-identical extension is eligible for suffix ingestion. A shorter file, changed header, changed committed prefix or reappearance of an older version is quarantined; it never rewrites normalized history.
4. Parse archived source bytes with the canonical strict Python logical-CSV reader in `csv_records.py`; it assigns the one-based `data_record_ordinal` and preserves blank/malformed logical records as explicit outcomes. Blank records advance the ordinal but do not become facts. The parser's `csv_record_number = data_record_ordinal + 1` is a header-inclusive compatibility projection for legacy SQLite event indexes only; preserve its existing values and `minimum_new_record_number` semantics. Future normalized DuckDB facts use `(source_epoch_id, data_record_ordinal)`. Do not use DuckDB `read_csv ... WITH ORDINALITY` for source identity: the pinned DuckDB 2.0.0 matrix skipped blank records and did not consistently reject malformed quoting. Pass verified typed rows to DuckDB through bounded Appender batches. Do not derive source row numbers by sorting on tick sequence.
5. Insert the new suffix observations, immutable source-object metadata, current quality assessment and updated source-path checkpoint in one explicit DuckDB transaction.
6. On any exception, roll back the entire transaction and stop that source revision. DuckDB 2.0 invalidates an explicit transaction after statement errors; the implementation must explicitly roll back before attempting another transaction.

The source path head in SQLite and the normalized checkpoint in DuckDB are not a distributed transaction. Recovery reconciles them by immutable source-object identity. A catalogue object absent from DuckDB is pending work. An object already committed with the same source hash and accepted prefix is an idempotent no-op. A newer append-only object can add only its uncommitted suffix. A head regression, missing object, prefix mismatch or inconsistent checkpoint halts that source path for investigation; never guess whether rows were committed.

#### Logical table map and production identity rules

The detailed v1 logical table map, keys and migration requirements are maintained in `research/xauusd-market-data-collector-and-qwen-benchmark.md`, Section 11.6. Production facts are unique by normalized source occurrence `(source_epoch_id, data_record_ordinal)`, while the market tick identity `(run_id, symbol, tick_sequence)` is intentionally non-unique so duplicate source observations can be preserved and assessed. The benchmark's unique tick-key index applies only to its clean 183,272-row fixture.

#### Fact groups and identity

- **Tick observations:** preserve all v1.04/v1.05 raw tick fields and source occurrence lineage. Stable normalized source-occurrence identity is `(source_epoch_id, data_record_ordinal)`; retain the exact `source_object_id`/full hash as the immutable byte-version provenance for that occurrence. The market identity `(run_id, symbol, tick_sequence)` is a non-unique grouping key for sequence/gap/conflict assessment, not a production uniqueness constraint. Preserve every duplicate/conflicting source occurrence and mark all occurrences sharing a conflicted market identity ineligible in validated analytical views.
- **Poll metrics:** preserve every CopyTicks call, including empty/error calls. Candidate identity is `(run_id, symbol, poll_sequence)`; durations remain monotonic microseconds, not wall-clock durations.
- **Quote observations and clock samples:** preserve capture/poll identity, raw server/calculated/GMT clock strings, millisecond values, clock quality and source lineage. Do not create UTC from a current offset applied to historical rows.
- **Completed bars:** maintain source sightings separately from the canonical market bar identity `(broker/server/instrument, timeframe, broker-server open time)`. Repeated equal OHLCV bars are additional sightings, not new market bars. A conflicting observation for the same canonical key is retained and raises a conflict; it must not overwrite the earlier value silently.
- **Forming bars:** every capture is an observation keyed by source occurrence and capture time. Never collapse forming observations into the completed-bar table.
- **Sessions and instrument specifications:** store timestamped observations with source lineage and contract fingerprint. Do not assume a schedule or specification remains valid indefinitely merely because no later observation exists.
- **Collector quality events:** preserve source occurrence identity, including identical-looking events. Keep external macro/news events in distinct future tables; collector diagnostics are not economic-calendar events.
- **Published market-state snapshots:** retain the immutable snapshot ID, exact payload SHA-256, schema version, environment/server/symbol, capture time and archive-object lineage. Preserve the canonical model-input bytes; extracted quote/bar values are derived observations, not replacements for the packet.

#### Quality and eligibility

Raw evidence is never deleted because it is degraded. Separate structural admission from analytical eligibility:

- Missing/corrupt archive object, hash/size mismatch, path escape, malformed header, unknown schema or CSV parse failure: quarantine the complete immutable source object; do not advance its checkpoint or insert a partial typed load.
- Parseable rows carrying `UNVERIFIED`, CopyTicks errors, caps, batch-count mismatch, duplicate sequence, backwards time or run-level gap: retain typed observations where safe, attach explicit quality state and exclude affected observations from validated analytical views. Never synthesize missing ticks.
- `INITIAL_WINDOW` is limited initial coverage, not the same as an error. `VERIFIED` is accepted only with cross-file batch consistency.
- A batch assessment is versioned against the exact current source-version set. If a later archived file completes a cross-hour batch, append a newer assessment that supersedes the earlier incomplete assessment for current eligibility while preserving the historical assessment.
- Quality events are facts with occurrence identity. Do not use a content fingerprint as the unique key for repeated events.

#### Index and query policy

The earlier benchmark's native CSV path is not an eligible production source-row loader after the pinned parser matrix. Use strict Python logical-record parsing plus bounded DuckDB Appender batches. Do not carry the fixture's unique `(run_id, symbol, tick_sequence)` index into production: it would reject duplicate market-key observations that must be preserved. Enforce uniqueness on the normalized source-occurrence key `(source_epoch_id, data_record_ordinal)` instead; detect market-key collisions with non-unique grouping/indexing and versioned quality assessment. Do not add a single-column `tick_sequence` index until a representative normalized multi-run workload demonstrates that its build/storage/write cost is worthwhile. Keep DuckDB's analytical scans and time-window queries as the first-class workload; retain SQLite for the raw archive catalogue and the separate future account decision/risk/execution ledger.

#### Required failure and acceptance tests before production-store creation

- First ingestion, same-hash rerun and restart after a committed transaction are idempotent.
- Valid append with unchanged prefix ingests only the suffix; changed prefix, header, truncation and old-hash reversion quarantine.
- Missing gzip, corrupted gzip, archive path traversal/symlink, hash mismatch and byte-count mismatch fail closed.
- Crash before BEGIN, during row load, before COMMIT and immediately after COMMIT leaves either no facts/checkpoint or both; restart proves which state exists.
- Duplicate and identical-looking quality-event rows retain separate source occurrences.
- Same tick identity with identical or conflicting payloads, tick gaps, repeated milliseconds, partial batches and cross-hour batches receive deterministic outcomes.
- Repeated completed bars become sightings; differing OHLCV for one canonical key is a conflict; forming bars remain independent observations.
- v1.04 and v1.05 tick schemas are handled explicitly. Unknown schema versions are quarantined.
- Multiple archived runs are isolated by exact LIVE/server/symbol identity. DEMO and XAUUSD247 never enter the active store.
- Snapshot JSON is catalogued as immutable source before its facts are normalized.
- Run the current 183,272-row fixture first, then an incremental append fixture and a multi-run fixture. Re-run the three-path benchmark only if the implementation materially changes the native load path.

#### Archive catalogue hardening status (implemented)

`research/tools/xauusd_market_data/archive_catalogue.py` implements the prerequisites:

- Additive tables: `source_objects`, `source_file_observations`, `source_path_heads`, `quality_event_occurrences`, `quality_event_recovery_gaps`, `quality_assessments`, `snapshot_objects`, `archive_integrity_findings`, `catalogue_schema_migrations`.
- Append-only head transitions including A→B→A (REVERSION). Unchanged repeated scans are no-ops.
- Bootstrap from legacy `chunks` creates only `MIGRATION_BOOTSTRAP` observations; multi-hash path ordering is not reconstructed (uncertainty preserved in notes).
- Legacy SQLite event-occurrence identity `(run_id, source_relative_path, source_record_number)`, using header-inclusive numbering (first data row = 2), with reconstruction and recovery gaps.
- Content-addressed gzip publication with crash-safe rename, path/symlink rejection, integrity findings and repair.
- Versioned assessments keyed by source-set fingerprint + ruleset; `supersedes` retained.
- Snapshot publisher accepts optional `--archive-root` (not required for default publish path).
- Legacy tables preserved. Migration `0002_archive_catalogue_hardening` is idempotent; rollback unsupported.

#### Gates recorded on 2026-11-16 (historical)

The single 60-second coexistence observation does not close exporter/collector coexistence acceptance. The repository collector source default is now XAUUSD-only (commit 51af6d130e05bbc2e48752adba3ba0d4fdf8338a) and guarded by a static test; the full host test suite and clean MetaEditor compile still require verification. The active runtime was not changed. Archive-catalogue hardening is implemented and tested in-repo; the DuckDB normalizer remains deferred until independent review of this milestone.

### 16.8 Follow-up implementation review — SQLite catalogue and DuckDB admission boundary (2026-11-17)

This section is the current status overlay for the archive/normalizer boundary. It supersedes the implementation-status statements in §16.7, while preserving that section's dated defect analysis and design rationale. It does not change the account-scoped product architecture in §§1–13 or any execution authorization gate.

#### 16.8.1 Published SQLite hardening

The SQLite archive-catalogue hardening is implemented in research/tools/xauusd_market_data/archive_catalogue.py and integrated with ingest.py and publish_snapshots.py. It is published on work/xauusd-snapshot-exporter-20261116 in commits c88f74bb6b5b61882113e25769cf49512b9a2550 and 1bcc3553f374cc513149ce7cfaddf46322d32739.

Migration 0002_archive_catalogue_hardening is additive and preserves legacy tables. It introduces source_objects, source_file_observations, source_path_heads, quality_event_occurrences, quality_event_occurrence_conflicts, quality_event_recovery_gaps, quality_assessments, snapshot_objects, archive_integrity_findings and catalogue_schema_migrations. It records observed source-path transitions including A→B→A; unchanged scans are no-ops. Legacy bootstrap is explicitly MIGRATION_BOOTSTRAP and does not claim to reconstruct unknown multi-hash transition chronology. It reconstructs event occurrences from verified immutable archive objects, records conflicts and recovery gaps, rejects path traversal and all symlink components, publishes gzip objects with atomic no-replace semantics, propagates fsync failures, and includes orphan discovery and explicit repair support.

The implementation passed the 113-test host acceptance suite after the final hardening commits. This suite predates the two follow-up probes below; it must not be represented as covering those newly discovered cases. No production research.duckdb or DuckDB normalizer exists. The active MT5 collector was not modified.

#### 16.8.2 Reproduced follow-up defects

Two isolated diagnostics against disposable catalogues on 2026-11-17 identified defects:

- **Snapshot idempotency bypasses archive integrity verification.** archive_published_snapshot returns an existing ID when snapshot_id and payload SHA-256 match, before checking the stored gzip object. A deliberately corrupted gzip object remained GZIP_CORRUPT after a retry that returned the same snapshot ID. This is not a safe integrity-confirming success. Preserve corrupt bytes, record a finding and fail closed. A missing object can be rebuilt only from exact bytes matching the catalogue's expected hash and size; the existing explicit repair helper is not automatically called by the idempotent path.
- **Assessment fingerprint aliases reverted source history.** source_set_fingerprint hashes only sorted path/current-head-digest pairs. With identical findings, A→B→A returned the original A assessment ID and persisted only two assessments. Source transition observations retain the A→B→A evidence, but the assessment identity fails to represent the reversion. The assessment fingerprint needs the relevant source observation identity or monotonic head revision generation, while repeated unchanged scans must remain idempotent.

#### 16.8.3 Observed archive head versus accepted normalized checkpoint

source_path_heads is an observed archive state, not the accepted state of the normalized research store. ingest.process_run records a revision relationship but commits a changed observed head even when the relationship is REVERSION, SHRUNK, PREFIX_CHANGED or PREFIX_UNKNOWN. A syntactically valid CSV may also receive chunks.validation_status='valid' even when the revision is not append-compatible. This is acceptable only as preservation of observed raw evidence; neither field authorizes normalized ingestion.

The normalizer must maintain its own accepted source-path checkpoint in DuckDB. The accepted checkpoint identifies the exact source object, source record count, schema/header fingerprint and SHA-256 of the committed raw-byte prefix. SQLite remains the read-only upstream inventory during normalization; it does not participate in a cross-database transaction.

Admission rules:

- FIRST_SEEN is a candidate after full archive verification, exact environment/server/symbol validation and schema validation.
- APPEND_ONLY is a candidate only after comparing the new immutable source against the exact prefix recorded by the accepted DuckDB checkpoint. Insert only source occurrences beyond that checkpoint.
- UNCHANGED is a no-op only when the observed object agrees with the accepted checkpoint.
- REVERSION, SHRUNK, PREFIX_CHANGED and PREFIX_UNKNOWN must quarantine the source path. MIGRATION_BOOTSTRAP requires explicit reconciliation because legacy chronology is unknown.
- Quarantine is durable and cannot be cleared merely because a later observation appears append-compatible. An explicit, auditable reconciliation decision must establish a new accepted baseline.
- Evaluate the complete `source_file_observations` history after the last accepted catalogue-observation cursor, not only the latest `source_path_heads` relationship. A later `APPEND_ONLY` event cannot hide an earlier unsafe transition. Persist the accepted observation cursor and source-path generation in the DuckDB checkpoint; a missing cursor or inconsistent history fails closed. The detailed protocol is specified in §16.8.8.
- Never use chunks.validation_status alone as an admission gate. Structural validity, source-revision compatibility and analytical eligibility are separate dimensions.

Facts, source-object metadata, versioned quality state and checkpoint position must commit together in one DuckDB transaction. If the transaction fails, explicitly roll back. A crash before commit leaves neither facts nor checkpoint; a crash after commit leaves both. A restart must determine state from the DuckDB transaction, not guess from SQLite scan status.

#### 16.8.4 Snapshot publication, archival and reconciliation

Snapshot archival is implemented as an optional publisher integration through --archive-root. It is not automatic for every published JSON packet. Snapshot facts may be normalized only after the exact published payload has a verified snapshot_objects row and immutable gzip object.

The publisher's durability order is: publish final JSON, publish gzip archive, insert snapshot catalogue row, commit SQLite. These steps are not one atomic transaction. A failure can leave a published JSON file without a catalogue row or a gzip orphan. A retrying process can use the original ready manifest with archive integration enabled to attempt registration again. The generic recover_unreferenced_archive_objects scanner records orphan findings and does not register snapshot identities. A gzip path alone is not identity; a snapshot-specific reconciler may recover only after validating the decompressed hash, JSON/schema and embedded snapshot identity. See §16.8.10.

The snapshot retry correction is implemented in commit 01585c4216987cb57dc7a065486e5a21c4ad47b4. On an existing snapshot ID and identical payload hash, the publisher verifies the existing gzip object before idempotent success. A missing object may be repaired only from exact hash/size-verified payload bytes; a corrupt object is preserved and causes failure rather than being overwritten. The remaining reconciliation gap is broader: published JSON without a catalogue row and orphan gzip objects still require identity-aware reconciliation; orphan scanning records findings but does not infer/register a snapshot identity. LIVE snapshots intended for normalization must be published with --archive-root and subjected to an explicit catalogue-coverage audit.

#### 16.8.5 Native gzip CSV and suffix-ingestion decision

The native DuckDB gzip CSV `WITH ORDINALITY` path is NO-GO as source identity under pinned DuckDB 2.0.0; the complete matrix and host measurements are recorded in §16.8.19. Blank logical rows are skipped and serial malformed-quote handling is not reliably strict. Keep `csv_records.py` as the logical-record identity authority and perform full gzip EOF/CRC, decompressed-size and SHA-256 verification independently before admission.

The strict Python parser plus bounded DuckDB Appender path measured 3.592350 seconds on the synthetic 183,273-row benchmark fixture. This is a cost baseline, not a complete typed-normalizer throughput result. It must be profiled and safely optimized without weakening source identity, archive verification or bounded-memory behavior. Never split compressed CSV by physical newline or claim that ordinal filtering provides physical suffix-only I/O.

#### 16.8.6 Remaining gates and delivery sequence

The following gates remain before the normalized ingestor is implementation-ready:

1. **Snapshot catalogue coverage/reconciliation:** implement and host-accept the read-only audit plus explicit identity-aware apply protocol in §16.8.10. Published JSON is a primary identity anchor; a canonical gzip orphan is recoverable only after validating its decompressed hash, JSON/schema and embedded LIVE snapshot identity. Unidentifiable gzip files remain findings.
2. **Exporter/collector coexistence:** complete a recorded baseline and exporter-enabled observation window across multiple M15 publication boundaries. Do not stop, restart, reconfigure or alter the active collector.
3. **Exporter build verification:** verify the repository's XAUUSD-only source patch with a clean MetaEditor compile without installing over or modifying the active collector/runtime.
4. **Completed in §16.8.19:** the pinned DuckDB 2.0.0 parser matrix and synthetic cost benchmark. Native ordinality is NO-GO; strict Python logical-record identity and separate full-stream gzip verification are mandatory.
5. **Normalized facts:** only after the above, implement the narrow archived LIVE / HFMarketsKE-Live2 / XAUUSD tick fact loader and DuckDB-owned transactional checkpoint, with failure-injection and multi-run tests. Add other fact groups later.

The raw evidence source remains the immutable archive. SQLite records observed archive inventory/history. DuckDB owns accepted normalized facts, checkpoints, quarantine and source epochs. The active research scope remains LIVE / HFMarketsKE / XAUUSD; XAUUSD247 remains excluded and separately preserved. No production database, Qwen decision authority or broker-command path is authorized by this section.


#### 16.8.7 Assessment revision identity — implemented and host-verified (2026-11-17)

The A→B→A assessment identity defect is fixed in commit `e05052232b5e5a584da39e90b570cc1d989a5c0e` on `work/xauusd-snapshot-exporter-20261116`.

`source_set_fingerprint` hashes the sorted per-path tuple `(relative_path, head_sha256, head_source_object_id, observation_count)`. A changed source observation advances the path generation; an unchanged scan does not. This distinguishes a later return to previously seen content without changing immutable source-object identity or adding a schema migration.

Assessment supersession uses `ORDER BY created_utc DESC, rowid DESC`. The second-resolution timestamp is retained; rowid is the deterministic insertion-order tie-breaker. Historical assessments remain immutable.

Host acceptance on 2026-11-17: **41/41** focused archive-catalogue tests and **117/117** complete research tests passed. The local branch matched the remote commit and the working tree was clean. Non-failing ResourceWarnings from existing test fixtures/connection handling remain cleanup work. The regression test proves A1 → B → A2, correct supersession, and unchanged-rescan idempotency after reversion.

This correction affects assessment identity only. It does not change normalized admission or quarantine semantics.


#### 16.8.8 Persistent source admission, quarantine and source epochs — design plus isolated prototype (2026-11-17)

The current raw ingestor intentionally records every changed observed source head, including unsafe relationships. `commit_source_observation` updates `source_path_heads` for `REVERSION`, `SHRUNK`, `PREFIX_CHANGED` and `PREFIX_UNKNOWN`; it does not act as an accepted-checkpoint gate. `chunks.validation_status` describes structural/collector validation and may be `valid` for a non-append revision. This separation preserves raw evidence and must remain unchanged.

**Authority and key.** SQLite `index.sqlite3` is read-only upstream inventory during normalization. DuckDB alone owns normalized admission, accepted checkpoints, quarantine and source epochs. The logical source key is `(source_namespace, run_id, source_relative_path)`. The active research allowlist remains LIVE / HFMarketsKE-Live2 / XAUUSD.

**DuckDB state model.**

- `source_path_control`: one current row per logical source key, pointing to the active epoch and its `ACTIVE` or `QUARANTINED` state, active quarantine event and last observed catalogue cursor.
- `source_path_epochs`: one lineage identity per continuous source history, with opening/closing decision references and lifecycle state.
- `source_path_checkpoints`: one accepted checkpoint per epoch, containing accepted source-object ID/hash, accepted data-record count, header/schema fingerprint, exact raw-byte prefix SHA-256, last accepted SQLite `source_file_observations.id` and accepted `source_path_heads.observation_count`.
- `source_admission_events`: append-only candidate, acceptance, no-op, quarantine and reconciliation decisions with source identity, observed relationship, reason, ruleset, timestamp and decision reference.

These are normalized DuckDB state tables, not SQLite catalogue additions. The accepted checkpoint advances only in the same DuckDB transaction as its new facts.

**Admission sequence.**

1. Read all source transition rows for the logical path in one bounded SQLite read snapshot. With an accepted epoch, begin after its accepted observation cursor. Persist the cursor and path generation; missing cursor, generation regression or inconsistent history fails closed.
2. Verify each candidate immutable gzip object's catalogue identity, decompressed SHA-256 and byte size. Validate exact LIVE / HFMarketsKE-Live2 / XAUUSD identity, source schema/header and row-count semantics. Never use the live Common Files tree as normalizer input.
3. Without an accepted epoch, `FIRST_SEEN` can establish a baseline only if the complete observation history contains no unsafe transition and the current object passes full verification. `MIGRATION_BOOTSTRAP` always requires explicit reconciliation because legacy chronology is unknown.
4. With an accepted checkpoint, inspect every observed transition since its accepted cursor. Any `REVERSION`, `SHRUNK`, `PREFIX_CHANGED`, `PREFIX_UNKNOWN`, `MIGRATION_BOOTSTRAP`, missing/corrupt archive object, missing cursor or inconsistent history quarantines the path. Inspecting only the current/latest relationship is insufficient.
5. `APPEND_ONLY` is a candidate signal, not admission proof. Compare the current immutable source byte-for-byte against the checkpoint's exact accepted raw-byte prefix; verify schema and source-record mapping; then insert only records after the accepted data-record count. `UNCHANGED` is a no-op only when object identity and accepted prefix match.
6. Keep structural validity, revision compatibility and analytical eligibility separate. Never use `chunks.validation_status` as the sole admission gate.
7. An append-compatible byte suffix that adds no complete data records returns `DEFER`: do not advance the accepted checkpoint, write facts or quarantine. Re-evaluate the full unaccepted observation chain on the next scan; a later complete suffix may then be admitted.
8. Baseline, append and reconciliation transitions must include their normalized fact writes through a required callback in the same DuckDB transaction. It is invalid to commit a checkpoint without the corresponding facts.

On detection, a DuckDB transaction appends the quarantine event and changes the control row to `QUARANTINED`; it inserts no candidate facts and advances no accepted checkpoint. Later raw observations may continue in SQLite, but ordinary normalization refuses the path even when a newer event looks append-compatible. Quarantine survives restart.

**Explicit reconciliation.** Only an auditable operator action can release quarantine. Require a unique decision ID, operator, timestamp, reason, evidence references, prior quarantine event, and selected **current observed head** from the bounded catalogue snapshot, identified by immutable object ID/hash/size/schema/record count. Verify archive integrity and exact environment/server/symbol identity. A successful rebase creates a new source epoch and a full baseline from that object. The prior epoch and its checkpoint/facts are closed but never deleted or rewritten. New-epoch facts, quality state, checkpoint, reconciliation event and control transition commit in one DuckDB transaction. Failure leaves the old epoch and active quarantine intact.

Normalized occurrence identity is `(source_epoch_id, data_record_ordinal)`; the epoch retains its logical source key. Ordinary appends stay within one epoch and do not duplicate accepted prefixes. A rebase can retain the same record number or previously seen content as a distinct occurrence without colliding with the closed epoch. Default analytical views do not silently stitch across epochs; a cross-epoch dataset must name its epoch set and reconciliation-aware policy. A manual SQL checkpoint reset is not reconciliation.

**Acceptance tests required.** Test FIRST_SEEN baseline and unchanged no-op; safe append history before initial baseline; multiple append observations after one accepted cursor; every unsafe relationship before and after baseline; unsafe intermediate event followed by a safe-looking head; `chunks.validation_status='valid'` bypass refusal; missing/corrupt archives and observation cursors; generation regression; quarantine persistence across restart; audited/idempotent rebase into a new epoch; old-fact preservation; duplicate record numbers across epochs; default view isolation; and crash atomicity for facts, quality, admission events, checkpoint and control state.

**Plan challenge.** Latest-head-only checks can miss an unsafe intermediate revision. In-memory quarantine is lost on restart. Clearing a flag or rebasing a checkpoint in place can silently corrupt lineage. A second SQLite quarantine ledger, distributed lock/service or cross-database transaction would be overkill: DuckDB is the normalized-state authority and SQLite already records observed history. The missing pieces were a persistent observation cursor, durable quarantine and an explicit source-epoch boundary for rebase.

`source_admission.py` and `tests/test_source_admission.py` encode this state contract as an isolated DuckDB prototype. The test module uses disposable database files and synthetic observation snapshots. Host acceptance on 2026-11-17 at commit `f136fa09d54e5472e96861d382d31d01b8e7ff03` passed **25/25** focused admission tests and **142/142** full research tests; the checkout matched the remote branch and the worktree was clean. Two non-failing `ResourceWarning`s from existing gzip test fixtures remain cleanup work. No SQLite catalogue adapter, archive verifier, CSV parser, tick fact loader or integration with `ingest.py` exists in this slice. The tests do not establish that real catalogue snapshots are assembled correctly or that archive/prefix verification is correct.

The 271-object archive and ten published LIVE snapshots have passed read-only integrity/catalogue verification, and the parser/ordinality gate is complete in §16.8.19. Exporter/collector coexistence and a clean MetaEditor compile remain separate gates. The production fact writer and typed source-family adapters are still missing; do not create production `research.duckdb` yet.


## 16.8.9 Read-only SQLite catalogue snapshot adapter — audited implementation and host acceptance (2026-11-17)

This completed code slice implements a read-only SQLite snapshot provider, archive verification and disposable tests, plus the minimal DuckDB API needed to persist a catalogue-integrity quarantine when no trustworthy head can be constructed. It does not authorize a fact loader, production normalizer, production research.duckdb, or any active MT5 collector/runtime change.

### 1. Source audit and implications

The current catalogue schema and writer paths establish these facts:

- source_file_observations.id is a global INTEGER PRIMARY KEY AUTOINCREMENT. IDs are ordered globally, not allocated independently per path. A particular path's IDs can have gaps. source_path_heads.observation_count is the path-specific generation and advances only when a changed source hash creates a new observation. Validate strict ID ordering and count equality; never require contiguous IDs.
- source_path_heads is a projection of the final observed transition, not an independent event source. Its head_sha256, head_source_object_id and head_size must agree with the last source_file_observations row for the same (run_id, relative_path). The path row count must equal observation_count. A mismatch is an integrity fault, not a repair opportunity.
- source_objects has a unique key on (run_id, relative_path, sha256). source_object_id is deterministic from those three values. Each observation's source_object_id must resolve to a matching source_objects row with matching run/path/hash/original_size and a safe archive_path.
- source_objects.record_count is populated by the present ingest call sites. source_objects.header_fingerprint is nullable and is currently not passed by ingest.process_run to commit_source_observation. The adapter must derive the fingerprint from the archive header. A non-null stored value is checked against the derived fingerprint; a null value is not accepted as proof.
- chunks.row_count is another optional count to cross-check. chunks.validation_status is deliberately non-authoritative for admission and must never bypass revision quarantine or be treated as a source-quality verdict.
- runs contains account_mode and server. The catalogued run ID is mode|server|source_run_id; tick rows carry only source_run_id. The exact eligible path shape is a ticks_XAUUSD_*.csv source path with all rows identifying symbol XAUUSD and that source_run_id. Only LIVE / HFMarketsKE-Live2 / XAUUSD is in scope; XAUUSD247 remains outside this input.

The adapter's stable source namespace is hfm-mt5-ticks-v1. Its logical key remains (source_namespace, fully-qualified run_id, POSIX source_relative_path). The path must be relative, traversal-free, and in the exact XAUUSD tick-file family. The catalogue run metadata and archived CSV contents must independently agree with the key.

### 2. SQLite snapshot protocol

Implement research/tools/xauusd_market_data/catalogue_snapshot.py as a separate read-only layer. It must not be imported into ingest.py or called from the MT5 source tree.

- Open index.sqlite3 through a SQLite URI with mode=ro. Set PRAGMA query_only=ON. Begin an explicit read transaction and verify required tables/columns without running migrations. Do not call connect_catalogue, which creates directories, applies migrations and configures a writer connection.
- In the same SQLite read view, query runs identity, the one source_path_heads row, the source_file_observations for that run/path ordered by id, matching source_objects and chunks metadata, and accepted-object metadata required for prefix verification. Never combine a head from one transaction with observations or object rows from another.
- Scope queries to one source path. Use cursor iteration/fetchmany rather than selecting the entire catalogue. For an accepted checkpoint, query and prove the accepted cursor row and the number of path observations through that cursor, then fetch the suffix after it. Return suffix events only to evaluate_source_path. For a first baseline or explicit reconciliation, provide complete path history. Preserve the full ordered IDs in the reconciliation snapshot.
- IDs must be strictly increasing but need not be consecutive. Verify COUNT(*) for the path equals source_path_heads.observation_count and that the latest ID/observation fields equal the head. Verify that the accepted observation cursor belongs to this exact path, that COUNT(id <= accepted_id) equals accepted_observation_count, and that the cursor row's object ID/hash agree with the DuckDB checkpoint. The observed head generation must equal accepted_observation_count plus the number of suffix events.
- Materialize the bounded path metadata, then end the SQLite transaction and close the connection before opening gzip archives or parsing CSV. The catalogue writer sets journal_mode=DELETE. A reader transaction held over file hashing/decompression can delay the writer's commit. This short metadata snapshot is the only intended reader lock.
- The catalogue may advance after the read transaction closes. Do not treat this as a torn or invalid snapshot. The returned rows/head represent one internally consistent historical view. Because objects are immutable and addressed by content, the captured view can be verified and admitted; the next scan consumes any later observation ID.

Read errors are classified. SQLITE_BUSY/locked, permission, temporary filesystem and database-availability failures abort the scan without writing DuckDB state. A successful read that reveals missing/corrupt path history, an accepted cursor that cannot be found, an incorrect path generation, or a head/history mismatch is permanent evidence-integrity failure and must persist quarantine. If no trustworthy head exists, the state machine needs a separate apply_catalogue_failure operation: it inserts a quarantine event with nullable observed object/cursor fields and updates source_path_control without fabricating an observation. It retains the active epoch/checkpoint. Existing quarantine remains sticky. The adapter must never repair the SQLite catalogue.

### 3. Archive verification and tick-source metadata

Do not use archive_catalogue.verify_archived_gzip for high-volume tick source objects: that helper currently calls stream.read() and materializes the entire decompressed object. The adapter needs a streaming verifier:

1. Resolve the archive path with archive_catalogue.safe_join. Reject absolute paths, traversal and every symlink component.
2. Stream the gzip member to EOF in fixed-size blocks, computing decompressed SHA-256 and byte count. Reaching EOF validates the gzip trailer/CRC. Compare both values with source_objects.sha256/original_size and the observation's identity. Do not modify or replace missing/corrupt evidence.
3. Reopen the verified immutable object for a streaming CSV pass using UTF-8-sig and newline-preserving CSV semantics. Require unique headers and the required tick columns; derive the ordered header fingerprint using archive_catalogue.header_fingerprint. Count logical data records and verify row shape, symbol=XAUUSD and CSV run_id=the source_run_id component. Compare against source_objects.record_count, source_objects.header_fingerprint and chunks.row_count when those catalogue values are non-null.
4. Verify source_object_id against the catalogue's deterministic run/path/hash identity. Cache successful verification per source_object_id for the life of one snapshot only. Do not treat chunks.validation_status as a substitute for this inspection.

The state machine's archive_verified flag is true only after archive integrity and the source CSV identity/schema checks have passed. Collector sequence/quality findings remain an independent analytical eligibility concern; do not silently discard a correctly preserved occurrence because of a quality warning.

For a first baseline, verify every historical observation object because the evaluator admits the complete FIRST_SEEN/APPEND_ONLY chain. For an accepted checkpoint, verify every unaccepted transition object plus the current head. The previously accepted object must also be resolved and verified for exact-prefix comparison. For explicit reconciliation, provide complete ordered observation/cursor metadata but only the selected current head has to pass full archive/CSV verification; the new epoch intentionally starts from that verified head while old epoch facts remain preserved. Older missing archive files do not need to be reconstructed to establish a new epoch.

For APPEND, stream-compare the current head's decompressed bytes against the accepted checkpoint object's decompressed bytes for exactly checkpoint.original_size. Require byte-for-byte equality and independently confirm the computed prior-prefix digest equals checkpoint.prefix_sha256. The accepted_prefix_sha256 passed to apply_snapshot is the full current head digest for both BASELINE and APPEND, because the checkpoint being written advances to the entire newly accepted source object. The prior checkpoint digest is used only as the comparison target. A mismatch, missing accepted object or I/O uncertainty is not a safe append.

### 4. API integration and transaction boundaries

The adapter returns a fully checked PathSnapshot, exact-prefix result and accepted-prefix digest for the existing source_admission API. The only state-machine additions in this slice are:
- a typed way to distinguish a permanent catalogue integrity issue from a transient read/availability error;
- apply_catalogue_failure (name may change) to persist a quarantine event when an invalid/missing head cannot be represented honestly by PathSnapshot;
- optional historical record/header metadata on ObservedRevision for reconciliation snapshots. Ordinary BASELINE/APPEND evaluation still requires complete, verified metadata for every relevant revision; reconciliation validates complete ordered IDs and a verified current head without pretending historical archives are present.

The orchestration order is: open/read one SQLite metadata snapshot; close it; verify immutable archives and CSV identity; compute prefix comparison; begin one DuckDB transaction through apply_snapshot/apply_catalogue_failure; commit facts/checkpoint/event together later when a real fact writer exists. No SQLite transaction remains open during a DuckDB transaction. There is no cross-database atomicity claim.

A later SQLite append after snapshot close is harmless: the admitted checkpoint records the exact observation ID/generation captured; the next scan sees and evaluates the new suffix. Never refresh only one part of the snapshot after verification.

### 5. Acceptance matrix for this slice

- Read-only URI and query_only enforcement; database bytes/schema remain unchanged.
- One coherent read snapshot across run/head/history/object/chunk metadata; test that a writer append after release cannot produce a mixed snapshot.
- Global ID gaps are accepted; duplicate/out-of-order IDs are rejected.
- Per-path generation mismatch, head/last-observation mismatch, missing head/history, missing source object, deterministic source-object-ID mismatch and metadata disagreement are detected.
- Accepted cursor must exist on the exact path and match source_object_id/hash; path count through cursor must equal checkpoint generation; suffix count must reconcile with current head generation.
- First baseline receives complete history. Append receives only the suffix while still proving the accepted cursor against the full path count. A→B→A and an unsafe intermediate transition remain visible.
- Gzip integrity, decompressed size/hash, CRC/truncation, safe path, symlink, duplicate/missing CSV headers, row shape, wrong symbol/run ID, record-count/header-fingerprint mismatch and nullable legacy header metadata.
- Exact prefix matches and mismatches, accepted archive missing/corrupt, same object referenced by multiple observations, and append bytes without a complete extra data record.
- Reconciliation includes full ordered IDs and verified current head, but can succeed when an older archive is unavailable; no history row or epoch fact is fabricated or deleted.
- A permanent integrity error persists quarantine, including a missing-head case with no synthetic object identity. A transient SQLite lock/availability error leaves DuckDB untouched.
- No Common Files access, no production database, no test logs/caches/bytecode, and clean repository after tests.

### 6. Plan challenge

- **What could break:** global observation IDs mistaken for per-path generations; incomplete nullable header metadata treated as valid; long DELETE-journal read transactions block ingest commits; separate SELECT transactions combine different catalogue versions; temporary locks converted into permanent quarantine; a missing head forced into a fake PathSnapshot; or a rebase incorrectly requiring all old archives to survive.
- **What is overkill:** WAL conversion, a second catalogue database, a full database copy, a distributed lock/service, schema migrations merely to store derived header metadata, or a cross-database transaction.
- **What was missing:** a path-generation proof independent of global IDs, accepted-cursor identity/count proof, release of the read transaction before archive I/O, streamed gzip verification, explicit transient-versus-integrity failures, and a no-fabrication quarantine operation.

Implemented in `research/tools/xauusd_market_data/catalogue_snapshot.py`; isolated tests are in `tests/test_catalogue_snapshot.py`. `source_admission.apply_catalogue_failure` adds the no-fabrication quarantine seam for permanent catalogue-integrity failures without a trustworthy head. The adapter uses a short SQLite `mode=ro` snapshot, closes it before streaming archive verification, checks gzip hash/size/CRC and CSV identity, handles incomplete unterminated tail rows as observed-but-not-complete, and proves accepted byte prefixes. It is deliberately not imported by `ingest.py`. Host acceptance is recorded below. No normalized facts, production normalizer or `research.duckdb` are implemented or authorized.

### 7. Host acceptance

Host acceptance on 2026-11-17 at commit `8006f6fb2753aa86693cc2802b900f12f5ee2cc7`:

- Host environment: Python 3.14.4 and DuckDB 2.0.0.
- Catalogue adapter suite: **27/27 passed**.
- Source-admission suite: **28/28 passed**.
- Full research suite: **172/172 passed**.
- Command exit code: **0**; final worktree was clean at the exact branch head.
- Two non-failing `ResourceWarning` diagnostics came from existing archive-catalogue test-fixture writers in `test_archive_catalogue.py`. The tests passed; fixture cleanup remains follow-up work.

This accepts the adapter and admission state contract against disposable SQLite/archive/DuckDB fixtures. It does not prove coverage/reconciliation of every real LIVE snapshot, implement or validate normalized fact loading, create production `research.duckdb`, or authorize changes to the active MT5 collector/runtime.


## 16.8.10 Snapshot catalogue coverage and identity-aware reconciliation — implemented and host-accepted (2026-11-17)

### Problem and authority

`publish_snapshots.publish_once` archives a snapshot only when `--archive-root` is supplied. Without it, the final JSON can be published while `snapshot_objects` remains empty. With it, the durability order is still separate: final JSON publication, gzip publication, catalogue-row insertion and SQLite commit. A process failure can therefore leave a published JSON without a row, or a complete gzip object without a row.

The normalized research path may consume a snapshot only when its exact bytes have a verified `snapshot_objects` identity and immutable gzip object. Do not infer coverage from a successful publisher exit alone, from the presence of a JSON filename, or from an archive scan that merely lists gzip files.

### Required recovery evidence

There are two valid identity anchors:

1. A final published `<snapshot_id>.json` file. Its bytes must be read stably, strict-decoded (duplicate keys and non-finite JSON values rejected), validated against the pinned snapshot schema and LIVE / HFM / HFMarketsKE-Live2 / XAUUSD packet contract, and its embedded `snapshot_id` must match the exact filename. Its raw-byte SHA-256 and size become the expected archive identity.
2. A canonical gzip object at `snapshots/real/HFMarketsKE-Live2/<sha256>.json.gz`. The path alone is not identity. Stream it to EOF, validate gzip CRC, decompressed size and digest against the 64-hex filename, then strict-decode and validate the embedded snapshot JSON and its LIVE identity. Only this content-verified path can recover a row when the published JSON file is no longer present.

A gzip under an unexpected path, with a hash/path mismatch, invalid JSON/schema, wrong account/server/symbol, unsafe path or invalid embedded ID remains an unregistered orphan. Never infer a snapshot ID from the filename or register a generic `.gz` object. A valid anonymous object is not a reason to guess.

The current publisher does not supply a collector `run_id` to `archive_published_snapshot`; keep `snapshot_objects.run_id` NULL for these exporter packets. Do not synthesize a collector run identity.

### Audit and explicit apply protocol

The separate `research/tools/xauusd_market_data/snapshot_reconciliation.py` audit/apply tool keeps recovery out of normal publishing. It has 34 uniquely named regression tests, all host-accepted against disposable fixtures:

- Default operation is read-only audit. It requires an existing `published_dir` and existing `archive_root/index.sqlite3`; it must not create directories, databases, migrations, or reports. It shares the publisher's `.snapshot-publisher.lock` file, which may be created in the published directory if absent. No SQLite database bytes, archive objects or published JSON payload bytes are modified by audit.
- Use a bounded published-file scan and a single short SQLite `mode=ro` / `query_only` metadata snapshot. Materialize the relevant `snapshot_objects` rows and close the read transaction before gzip verification. Do not call `connect_catalogue` for audit: it creates schema, applies migrations and changes journal settings.
- Use the same per-published-directory publisher lock so the scan cannot race a publisher. Reject symlinked roots/files and path escapes. Bound snapshot JSON payloads to the publisher's 2 MB contract and verify stable file identity while reading.
- Compare each validated payload against all catalogue rows for its `snapshot_id`. Zero rows means registration is missing; one row must match digest, size, environment, server and schema; multiple or conflicting rows are integrity failures. Verify the referenced gzip object rather than trusting a row.
- Match canonical gzip orphans by their decompressed content hash and embedded identity. A valid orphan with a validated identity is recoverable; an unidentifiable or corrupt orphan remains a finding and is never auto-registered.
- Default audit prints a deterministic machine-readable report to stdout and changes no SQLite or archive payload bytes. It must not call the generic `recover_unreferenced_archive_objects`, which scans all archive kinds and records generic findings. Published JSON files are re-read immediately before apply; gzip paths are opened without following symlinks and checked for stable file identity.
- Mutations require an explicit `--apply`. Apply only validated identities using `archive_published_snapshot` and its exact-byte idempotency/repair rules. Existing matching rows are no-ops; missing gzip may be restored from exact payload bytes; corrupt or conflicting existing objects are preserved and block the item. Never overwrite a corrupt object or create a second identity for the same snapshot ID with different bytes.
- The apply path must require the existing catalogue schema and migration version. It must not call `connect_catalogue`, auto-migrate, create a missing database, or change journal mode. Apply one snapshot identity per transaction so one failed object cannot partially commit another. A crash after gzip publication but before row commit must be safely retryable from the same validated bytes.
- The tool stays separate from `ingest.py`, does not read active MT5 Common Files, does not alter the running exporter/collector, and does not create `research.duckdb`. Keep output terminal-only; create no persistent logs/cache files.

### Report states

At minimum distinguish: `CATALOGUED_AND_VERIFIED`, `CATALOGUE_ROW_MISSING`, `ARCHIVE_MISSING_REPAIRABLE`, `ARCHIVE_CORRUPT_BLOCKED`, `CATALOGUE_IDENTITY_CONFLICT`, `INVALID_PUBLISHED_JSON`, `RECOVERABLE_GZIP_ORPHAN`, and `UNIDENTIFIABLE_GZIP_ORPHAN`. Report snapshot ID, source path, digest, byte count, archive path and reason where known. A clean audit is not the same as a populated dataset: report the number of published files, verified rows and the covered time range without inventing missing periods.

### Acceptance tests

Use disposable published directories, archive roots and temporary SQLite catalogues. Test: valid JSON without a row; row with valid archive; row with missing archive and exact-byte repair; corrupt archive preservation; crash after gzip rename and before row insertion; retry idempotency; valid canonical gzip orphan recovery from embedded identity; gzip hash/path mismatch; invalid/duplicate-key/non-finite JSON; invalid schema; wrong filename/embedded ID; wrong environment/server/symbol; malformed snapshot ID; multiple/conflicting catalogue rows; archive traversal/symlink; published-file symlink and mutation while read; read-only audit leaves SQLite bytes, schema and archive files unchanged; missing database/schema fails without creation/migration; publisher-lock conflict; repeated audits and applies are idempotent; and one failed item does not partially commit another.

### Plan challenge

- **What can break:** treating every gzip orphan as recoverable; trusting its path rather than the decompressed hash and embedded JSON identity; confusing a valid JSON file with catalogue coverage; accepting a conflicting snapshot ID; holding a DELETE-journal read transaction through decompression; or allowing the audit command to create/migrate a database.
- **What is overkill:** a second registry, background service, new schema migration, cross-database transaction, or a general workflow engine. The existing `snapshot_objects` table and `archive_published_snapshot` API remain the identity and repair authority.
- **What was missing:** a deterministic coverage report, an explicit distinction between canonical content-identifiable snapshot orphans and anonymous gzip files, and a separate opt-in apply boundary.

`snapshot_reconciliation.py` and its 34-test fixture suite are implemented and host-accepted. The exact host results and acceptance boundary are recorded below. The next action is a separately reviewed read-only audit of the actual published directory and existing archive catalogue. Do not use `--apply` until the complete audit report has been reviewed and the specific repairs justified. This acceptance does not authorize normalized fact loading or production database creation.

### Host acceptance evidence

Host acceptance on 2026-11-17 at commit `444cbf1241fb33eae35d05227eb36d21c205885f` on `work/xauusd-snapshot-exporter-20261116`:

- Host environment: Python 3.14.4 and DuckDB 2.0.0.
- Snapshot reconciliation: **34/34 passed**.
- Snapshot publisher regression: **18/18 passed**.
- Full research suite: **206/206 passed**.
- Command exit code: **0**; local HEAD matched the remote branch head and the final worktree was clean.
- The run emitted two non-failing `ResourceWarning` diagnostics from existing gzip fixture writers in `test_archive_catalogue.py`. Both affected tests passed; fixture file-handle cleanup remains separate follow-up work.
- The 34 reconciliation test methods have unique names and all 34 were discovered and executed. A duplicate method name had previously shadowed one test; it was renamed before this accepted run.

This accepts the reconciliation implementation against disposable fixtures, including read-only audit behavior, strict packet identity, archive verification/recovery, explicit apply safeguards and per-item failure isolation. It does **not** establish coverage of the actual published LIVE directory, authorize applying repairs to the real catalogue, implement normalized tick facts, or authorize production `research.duckdb`. The active MT5 collector/runtime was not changed.



## 16.8.11 LIVE-only raw archive bootstrap and ingestor scope hardening — CLI host-accepted; archive write blocked by CSV-row fingerprint defect

### Initial host inventory (historical pre-write state)

At the initial inventory, the intended archive path `$HOME/jolla-market-research/archive` was absent and no `index.sqlite3` was found under the searched home or mounted-storage roots. This is historical: the first scoped archive-write attempt later created the archive directory and catalogue file, then failed before any run metadata committed. The current partial archive and recovery gate are recorded in §16.8.12. The source remains in the MT5 Common Files tree at `JollaResearch/HFM/LIVE/HFMarketsKE-Live2`; it must not be moved or modified.

Two LIVE / HFMarketsKE-Live2 / XAUUSD collector runs were observed:

- `20261116_125446_93500228`: manifest says STOPPED; 126 CSV files; one XAUUSD tick file; 117 XAUUSD bar files; approximately 1.39 MiB total.
- `20261116_125554_93567973`: manifest says RUNNING; 143 CSV files; 13 XAUUSD tick files; 122 XAUUSD bar files; approximately 102.50 MiB total. Its newest file mtime was 2026-11-17 11:52:05 +03:00 at inventory time.

Both manifests identify HFM Investments Ltd, KES, collector v1.05 and configured_symbols=XAUUSD. No symlinks were found in either run. The home filesystem reported 16.79 GiB free and the source and proposed destination shared a filesystem device; recheck mount type and free space immediately before writing.

The preceding unfiltered dry run discovered malformed DEMO manifests (invalid UTF-8 in one run and malformed CSV structure in another) but returned exit code 0. The reason is explicit in `ingest.py`: its dry-run branch returns success unconditionally after per-run errors. Dry-run only parses run manifests and counts CSV files passing `stable_stat`; it does not execute `inspect_csv`, hash files, verify tick batches or prove full data validity.

### CLI boundary (implemented and host-accepted)

Add paired `--account-mode` and `--server` selectors. When supplied, filter candidates using the source tree's exact mode/server/run path before parsing manifests. Then require each selected manifest's account mode and server to match the selected tuple. Reject half-specified selectors and selected scopes with no matching runs. Preserve the existing unfiltered default for compatibility, but every LIVE research archive command must select LIVE / HFMarketsKE-Live2 explicitly.

Dry-run must print selected run count, per-run stable and unstable CSV counts, aggregate counts and error count. Manifest decode/identity failures in the selected scope must return non-zero. A malformed non-selected DEMO manifest must never be parsed or reported by a LIVE-only run. State clearly that dry-run does not validate CSV row/schema contents.

The actual ingestor must preserve its source stability checks, immutable SHA-256 gzip objects and append/revision observation history. The RUNNING collector tree is concurrent input: do not treat its whole directory as an atomic snapshot. Stable per-file objects may be preserved; unstable tick sets are deferred; a source changed during copy is not accepted under the previously measured digest. Repeated scans can observe later revisions. Admission remains a separate downstream authority.

### Plan challenge

- **Failure modes:** scope filter applied after manifest parse; manifest identity differing from path; unfiltered DEMO contamination; dry-run error hidden behind exit code zero; empty filtered selection silently succeeding; confusing stable-file inventory with CSV validation; or assuming the running run is frozen.
- **Overkill:** separate LIVE catalogue, extra staging copy, new migration, stopping the collector, or a background service. Existing path layout and immutable catalogue mechanisms are sufficient.
- **Missing proof:** CLI scope selection, independent manifest cross-check, dry-run exit semantics, and host tests proving that malformed excluded DEMO manifests remain excluded.

### Required acceptance and order

First implement disposable tests for paired selectors, pre-manifest exclusion, path/manifest mismatch, empty-scope failure, selected-run dry-run errors and no archive/database creation. Preserve unfiltered compatibility. Host-accept focused ingestor tests and the full suite. Then re-run the scoped dry-run, inspect the report, recheck destination mount/free space, and perform explicit LIVE-only raw archive ingestion. Only after the SQLite archive exists should the ten published LIVE snapshots be audited with `snapshot_reconciliation.py` in default read-only mode. No `--apply` until the complete report has been reviewed.

This gate creates only immutable raw archives and the SQLite raw catalogue. It does not create normalized market facts or production `research.duckdb`, and it does not authorize changes to the active MT5 collector/runtime.


## 16.8.12 LIVE raw archive first-write failure — root cause and retry design (2026-11-17)

### Confirmed host evidence

The CLI scope implementation and its tests were accepted before the archive write:

- Host checkout matched `c152ec1e7faa25fbcee46036cda5b820b8cafc8b` with a clean worktree.
- The LIVE-only dry run selected exactly two `HFMarketsKE-Live2` runs and reported 266 stable CSVs, 3 unstable CSVs and zero errors. No archive was created by the dry run.
- The destination was `ext4`, read-write, with approximately 17 GiB available and more than five million free inodes.
- The host revalidated the exact two LIVE run directories and both manifest identities immediately before ingestion.
- The actual scoped ingestor created `archive/index.sqlite3` but failed in `insert_quality_events_from_bytes` at `json.dumps(row, sort_keys=True)`. Python's `csv.DictReader` uses the key `None` for surplus fields; sorting a dictionary containing both `None` and string keys raises `TypeError`.
- The SQLite connection remained structurally sound (`integrity_check=ok`; zero foreign-key violations), but the failed per-run transaction rolled back all inspected catalogue rows: 0 runs, chunks, source objects, source observations and heads. Gzip objects may nevertheless exist because immutable gzip publication occurs before the transaction commits. Their count and hashes have not yet been inventoried.

The previous "archive path absent" pre-write state is historical. The path now exists and must be treated as a partial archive, not removed and recreated.

### Root cause and failure boundary

CSV schema inspection deliberately records a malformed over-wide row as a quality issue, but the post-copy metadata indexers were not robust to the same `DictReader` representation. The legacy `quality_events` fingerprint path failed first. The stable occurrence path uses the same mixed-key JSON serialization and would also fail when reached. Symbol-spec row fingerprints use the same unsafe pattern.

The transaction behavior is important: SQLite metadata for a run is committed as a unit, while immutable gzip objects are published before that SQLite commit. On an exception, the database rolls back but already-published gzip bytes remain. This is an expected crash-recovery boundary, not permission to delete or overwrite those bytes.

### First correction host-accepted; second retry defect identified

The canonical DictReader-row serialization and retry-recovery correction was host-accepted at `1c99aa1f86d01a2e1c36863565e23b27fcddfc39`: archive catalogue tests 43/43 and full research suite 216/216 passed on Python 3.14.4 / DuckDB 2.0.0, with exit code 0 and a clean worktree.

The subsequent LIVE-only retry passed the mixed-key fingerprinting path but raised `OverflowError: Python int too large to convert to SQLite INTEGER` while indexing a historical `events.csv` row. The next section records the exact cause and follow-up fix.

### Recovery and acceptance sequence

1. Inventory the current archive read-only: paths, sizes, gzip readability, decompressed SHA-256 and file count. Inspect SQLite read-only and preserve the existing database.
2. Inspect the LIVE event CSV schema/row widths without changing or copying the source. Confirm the source condition that triggered the mixed-key representation.
3. Update this architecture, PRD, short architecture, operator README and detailed collector design before coding.
4. Implement the serializer, defensive event-field handling, post-ingestion orphan scan and regression tests.
5. Host-accept focused ingestor/catalogue tests and the complete research suite. Do not report host acceptance until the user supplies the pinned-host output.
6. Re-run the scoped LIVE-only ingestion against the existing archive. Matching valid gzip objects must be adopted and registered; changed source files are separately observed as new immutable revisions.
7. Verify SQLite integrity, LIVE-only run scope, source object/gzip hashes and quality findings. Only then run `snapshot_reconciliation.py` in default read-only mode against the ten published LIVE snapshots.

## 16.8.13 Second LIVE archive retry failure — strict event integer parsing (2026-11-17)

### Confirmed host evidence

The retry on the host-accepted canonical-row correction failed in `insert_quality_events_from_bytes` with `OverflowError: Python int too large to convert to SQLite INTEGER`. The per-run SQLite transaction rolled back with zero catalogue rows; `PRAGMA integrity_check` remained `ok`, with zero foreign-key violations.

Read-only audit of the partial archive and LIVE source found:
- 119 gzip objects, all decompressible; zero corrupt objects, temporary files or symlinks.
- SQLite catalogue tables still had zero runs, chunks, source objects, observations, heads or issue rows. Thus all 119 gzip objects were unregistered.
- STOPPED run `20261116_125446_93500228`: `events.csv` header width 15, 20 data records, one over-wide record at CSV record/physical line 4 with 16 columns.
- That over-wide record maps `20261116_125446_93500228` into the `batch_sequence` column. The RUNNING run had 104 records, all matching its 15-column header.

### Root cause

Python's `int()` parser accepts underscores between digit groups. It therefore interprets the run ID `20261116_125446_93500228` as a large integer. Binding that value to a SQLite INTEGER raises `OverflowError` because SQLite INTEGER is signed 64-bit. The CSV inspector used `int(value)` too, and its malformed-row early-continue prevented the malformed record from also receiving an invalid-integer issue.

### Follow-up correction pushed; host acceptance pending

The strict parser and regression tests were committed at `f00a1e4cb6aee8dfa74e45fdd7be6343e00f7095`. A final semantic hardening at `a35db1aca6afbee8ea788341a27e6135e4916af6` ensures no optional integer fields are projected from any malformed event row. The latest implementation diff is:
- `optional_csv_int` now accepts strict ASCII decimal strings with an optional sign and enforces the SQLite signed 64-bit range. Underscored identifiers and overflow return `None`; no fabricated zero, clamping or truncation.
- `inspect_csv` uses the same parser before the malformed-row early-continue. It records both the row-width defect and invalid optional integer.
- Raw CSV bytes and canonical row fingerprints retain the original run ID and overflow cells. A malformed event row has all three optional numeric projections set to SQL `NULL`; apparently numeric values from a misaligned row must not be reinterpreted. Explicit issue rows preserve the width and invalid-field findings.
- Regression tests cover run-ID-like underscore strings, positive/negative overflow, exact signed-int64 bounds and event ingestion of the malformed pattern.

The previous canonical-row correction is host-accepted; this strict integer follow-up is not yet host-tested. Do not retry ingestion until its focused and full test suites pass on the pinned host.

### Recovery and acceptance sequence

1. Sync `f00a1e4` and run focused archive catalogue and ingestor tests plus the full research suite.
2. Retry the exact LIVE / HFMarketsKE-Live2 ingestion against the existing partial archive. Never delete/recreate it.
3. Verify both expected runs, SQLite integrity, issue records, catalogue/source-object counts, and every referenced gzip hash/size. Any unregistered objects remaining must be explained; do not delete them.
4. Only after the raw archive is reconciled, run snapshot reconciliation in default read-only mode against the ten published LIVE snapshots.

No normalized fact loader or production `research.duckdb` is authorized by this recovery gate. The active MT5 collector/runtime, the Common Files source data and the broader product destination remain unchanged.



### 16.8.14 Current LIVE archive state and next admission gate (2026-11-17)

This subsection supersedes earlier statements in §§16.8.12–16.8.13 that the catalogue remained empty with 119 unregistered gzip objects. Those are retained as historical failure records only.

At branch `work/xauusd-snapshot-exporter-20261116`, HEAD `b50a9e943642a9ff0272dc4852da3de6989e3aec`, the latest implementation contains strict ASCII-decimal/int64 event integer parsing and fail-closed suppression of all three optional numeric projections for structurally malformed event rows. Host acceptance of this exact HEAD is still unverified and must be recorded from the pinned host before further write operations.

The operator's latest exact-scope LIVE / HFMarketsKE-Live2 ingestion reported two runs selected, five newly archived objects, 264 skipped-or-unstable files, 12 validation issues and exit code 1. The five new objects were append-only bar revisions (H1/H4/M15/M1/M5) from the RUNNING run. The skip counter includes unchanged already-catalogued files and is not an unstable-file count. The live source changed between successive observations, including the M1 file size; no multi-file atomic snapshot is implied.

Read-only SQLite diagnostics after ingestion:
- `integrity_check=ok`; foreign-key violations: 0.
- Runs: 2; source_objects: 271; source_file_observations: 271; source_path_heads: 266.
- ingest_issues: 12; run_quality_issues: 5; archive_integrity_findings: 0.
- The 12 issue rows include repeated representations of the same underlying poll/batch/event findings. Distinct findings include an over-wide event row in the STOPPED run, CopyTicks error 4403 and degraded/paused poll, and an UNVERIFIED batch/poll paused in the RUNNING run.

A separate read-only revision classification reported 261 unchanged catalogued files and five APPEND_ONLY bar revisions. Three paths were not yet catalogued: `quote_snapshots.csv` was stable in that observation (3,895,640 bytes), while `clock_samples.csv` and `forming_bars.csv` were unstable during the settle interval. These are observations, not admission decisions; refresh only when needed and never treat the live tree as atomic.

The catalogue's zero `archive_integrity_findings` count is not a substitute for a full verification pass. Before normalizer work, stream every referenced gzip object to EOF, verify CRC, decompressed byte count and SHA-256 against the corresponding source_objects row, and reconcile missing/extra objects without deleting or overwriting evidence. Then run the snapshot reconciliation audit in read-only mode against the real published LIVE directory.

The latest ingestion exit code 1 and 12 validation issues are not an all-successful archive run. The SQLite database is structurally healthy and populated, but the source set is not yet fully reconciled. Do not equate structural CSV validation with normalized eligibility, and do not admit any facts based only on `chunks.validation_status`, the latest source head or an APPEND_ONLY label.

**Required next order:** (1) host-test exact HEAD: focused archive tests, focused ingestor tests, full suite, clean worktree; (2) full streaming gzip integrity audit; (3) reconcile the three uncatalogued source paths from stable immutable observations; (4) read-only snapshot coverage reconciliation; (5) close exporter/collector coexistence and physical source-record numbering/gzip suffix semantics; (6) revise and challenge the normalized schema/checkpoint/recovery contract; (7) only then implement the fact writer against disposable fixtures. Do not create production `research.duckdb` during these gates.

Scope remains HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only. No alternate-instrument or DEMO market-data corpus is authorized. Use deterministic synthetic fixtures only for software tests and failure injection. Do not modify the active MT5 collector/runtime or introduce any trading authority.

## 16.8.14 XAUUSD analytical toolkit and typed data-quality architecture (2026-11-17)

**Status:** Design only. The normalized fact loader, production DuckDB database and analytical toolkit are not implemented. This section is the implementation contract for the next research foundation slice. Product authority and later AI/execution architecture in Sections 1–12 remain unchanged.

### Active data boundary

The only identity admitted to the standard LIVE XAUUSD research store and baseline is HFM / LIVE / HFMarketsKE-Live2 / exact symbol XAUUSD. That store rejects any different account mode, server or symbol. No other instrument or environment dataset is part of this HFM LIVE XAUUSD research workstream. Do not use another symbol as an engineering dataset, parser corpus, analysis baseline or comparison source. Synthetic fixtures are permitted only for deterministic software tests and failure injection; they are never market observations and never enter market coverage denominators.

### Existing modules and actual gap

The current tracked research tool package contains:
- archive_catalogue.py and ingest.py: immutable raw gzip publication and SQLite source/run/revision/quality catalogue;
- source_admission.py: DuckDB-owned admission, checkpoint, quarantine and source-epoch state;
- catalogue_snapshot.py: read-only SQLite snapshot and archive/prefix verification for tick sources;
- snapshot_reconciliation.py and publish_snapshots.py: immutable JSON publication and archive/catalogue reconciliation;
- benchmark_storage.py: disposable SQLite/DuckDB fixture benchmark;
- MQL5 collector and snapshot exporter sources, one JSON market-state schema and tests for these components.

There is no production fact writer, no normalized research.duckdb, and no implemented tick-frequency/spread/gap/volatility/session/bar/clock analysis library. The existing adapter's fixed hfm-mt5-ticks-v1 namespace and tick-header contract do not admit every CSV/JSON source family. Treat the adapter as a proven tick boundary, not as a generic source-family loader.

### Layered data flow

HFM LIVE XAUUSD collector / immutable published snapshots
        |
        v
raw content-addressed gzip archive + SQLite observed-source catalogue
        |
        v
typed source-family snapshot + archive/hash/schema/prefix verification
        |
        v
DuckDB admission / quarantine / source epoch / checkpoint
        |
        v
typed normalized observations + occurrence-level quality findings
        |
        v
feature-specific eligible analytical views
        |
        v
versioned measurements, quality reports and frozen datasets

The SQLite catalogue is read-only input during normalization. The DuckDB transaction commits facts, quality state, admission event and checkpoint together. There is no cross-database transaction. The raw archive is never rewritten by normalization. Parquet remains an on-demand frozen-dataset export.

### Typed fact families and identity

Preserve separate normalized fact families for:
- tick occurrences and their MqlTick flags;
- every CopyTicks poll call, including empty/error/capped calls;
- quote snapshots and quote-age observations;
- raw clock samples and calculated offset evidence;
- completed-bar sightings and forming-bar sightings;
- raw session schedule observations;
- instrument specification/contract fingerprint observations;
- collector event occurrences;
- immutable published market-state snapshots.

Each row carries the exact source run, mode/server/symbol, source path, source object/hash, schema version, source epoch and logical source-record ordinal. (source_epoch_id, data_record_ordinal) is the normalized occurrence identity. Physical line positions are retained separately for diagnostics and must not be substituted for logical CSV record identity when quoted multiline records are possible. Market keys such as tick sequence and bar open time are non-unique observation attributes; preserve collisions and surface them as findings.

Completed-bar canonical views may group identical sightings by exact server/instrument/timeframe/bar-open identity. Conflicting sightings are never overwritten. Forming bars remain time-stamped samples and do not replace completed bars.

### Source-family admission

Keep source-family contracts explicit and versioned. A family contract defines accepted relative-path pattern, exact LIVE/server/symbol identity, exact required/optional headers or JSON schema, encoding, parser rules, identity columns, record-count semantics, archive verification and the quality rules relevant to that family.

The current tick-only adapter must not be stretched to accept bars or quote files by relaxing its header requirements. Implement typed adapters or a small shared verification core with separate family validators. Every path still uses the same observed-history, prefix, epoch, quarantine and checkpoint invariants. A family with no complete verification contract remains raw-only and is not normalized.

Before fact loading, prove logical CSV record numbering for BOM, LF/CRLF, blank records, quoted delimiters, quoted multiline fields, malformed widths and terminal-newline variants. The normalized key is the one-based `data_record_ordinal`; preserve the header-inclusive `csv_record_number = data_record_ordinal + 1` only for legacy SQLite compatibility. Keep physical line start/end as auxiliary diagnostics. A parser ambiguity blocks the affected source path.

### Quality and analytical eligibility

Quality has distinct archive, revision, record, interval/window and metric-eligibility layers. A source can be archived and structurally valid while still failing append admission or continuity requirements. A source can contain retained raw observations that are ineligible for a particular metric.

The analytical layer must distinguish:
- market quiet from collector/poll outage;
- closed/unknown session from an expected-open missing interval;
- a stale quote from a missing tick record;
- an unverified/partial CopyTicks batch from a verified interval;
- an identical duplicate sighting from a conflicting observation;
- broker-server wall time from a defensible UTC mapping.

No missing tick, bar or quote is synthesized. No invalid field is coerced to zero. A malformed row cannot contribute numeric projections from potentially shifted columns. Feature views must declare their minimum coverage and excluded quality states.

### First analysis library

Pure deterministic functions, independent of MT5 and DuckDB I/O, should expose:
1. tick/quote frequency over verified elapsed intervals;
2. spread in price units and points, with sample counts and empirical distributions;
3. quote inter-arrival, stale-age and poll-gap measurements as separate outputs;
4. realized volatility/returns/ranges with formula ID, sampling method and window;
5. session/time-bucket summaries using raw schedule evidence and qualified time mapping;
6. bar integrity, duplicate/conflict and expected-open-interval checks;
7. clock offset/drift/consistency diagnostics.

Every output includes formula version, units, window, source-set fingerprint, input occurrence references, coverage denominator, computation timestamp and a quality state. No measurement function emits BUY/SELL or an execution recommendation. No fixed universal spread/volatility threshold is inferred from the small current sample.

### Failure and acceptance contract

Tests must prove:
- source-family identity mismatch is rejected before facts/checkpoints are written;
- unsafe intermediate source revisions quarantine even when the latest head looks append-only;
- archive hash/size/CRC and source-prefix mismatch do not advance checkpoints;
- a crash cannot commit facts without the corresponding quality/admission/checkpoint state;
- repeated scans are idempotent and repeated source occurrences are not collapsed;
- malformed CSV/JSON never becomes plausible numeric data;
- logical source record ordinals survive BOM, newline, quoting and malformed-row cases;
- tick gaps, duplicate sequences, same-millisecond occurrences, unverified batches and CopyTicks errors remain visible;
- closed-session intervals are not mislabeled as collector gaps;
- clock mapping remains null when offset evidence is insufficient;
- each metric excludes only the states its own contract forbids and reports its denominator.

### Plan challenge

- **What breaks:** one global VALID flag; a single parser for all source families; unique market keys that delete duplicate occurrences; fixed UTC offsets; 24-hour gap assumptions; trusting forming bars; or deriving continuity from file stability.
- **What is overkill:** Kafka/streaming infrastructure, a second raw catalogue, multiple analytical databases, permanent Parquet duplication, vector search, dashboards or paid data providers before coverage is measured.
- **What was missing:** family-specific source adapters, logical CSV record identity, a metric-level eligibility contract and explicit separation of market inactivity from collector failure.

### Implementation gates

1. Host-accept the latest malformed-event projection hardening (45 archive tests, 25 ingestor tests and the 218-test full suite expected).
2. Verify the current partial LIVE archive and the ten published LIVE snapshots read-only; do not repair automatically.
3. **Completed in §16.8.19:** prove logical CSV record numbering and record the DuckDB native-ordinality NO-GO.
4. Implement typed adapters and the DuckDB fact writer with transactional checkpoint/recovery tests.
5. Implement pure quality/measurement functions and fixture tests.
6. Connect the functions to admitted LIVE normalized views and publish the first descriptive report only for windows that pass their metric-specific gates.

No production database, active collector/runtime change, order path, strategy or model-training work is part of this slice.


## 16.8.15 LIVE raw archive verification and catalogue header metadata (2026-11-17)

### Verified raw evidence

The operator's read-only inventory at repository HEAD `2d3885267b69a2b485c69abc539db3180c9f67e8` verified all 271 catalogued gzip objects against their decompressed SHA-256 and original byte count. All 271 parsed as UTF-8-SIG CSV, all catalogue record counts matched logical parsed data-record counts, and no object or CSV parse failures occurred. Total parsed volume was 379,521 data records: 285,797 ticks, 85,777 poll metrics, 7,656 bars and 291 supporting records. There were no empty records and one width anomaly, the known 16-cell STOPPED-run `events.csv` record 4. SQLite integrity was `ok`, with zero foreign-key violations.

The separate read-only snapshot reconciliation reported 10/10 published LIVE JSON snapshots as CATALOGUED_AND_VERIFIED, zero missing catalogue rows/archives and zero identifiable or unidentifiable gzip orphans. These checks close the observed archive-object integrity and published-snapshot catalogue coverage gates. They do not close semantic admission or source-record identity.

### Header fingerprint metadata defect

The 271 false header-fingerprint comparisons are not evidence of 271 source schema mismatches. `archive_catalogue.header_fingerprint()` computes the hash and `commit_source_observation()` accepts `header_fp`, but both calls from `ingest.process_run()` omit `header_fp`. The operator's read-only SQL count confirmed **271 NULL, 0 non-NULL** values in `source_objects.header_fingerprint`. This is a persisted metadata omission; the tick catalogue adapter currently derives fingerprints from the immutable archived CSV headers.

The fix must:
- compute the fingerprint from the exact raw header sequence using the shared helper;
- store it for newly registered source objects;
- safely fill only NULL metadata for existing UNCHANGED objects from their exact hash/size-verified immutable archive bytes;
- reject or record a finding for any existing non-NULL fingerprint that disagrees with the verified object's header;
- preserve source gzip objects, SHA-256, row occurrences and source-history identity.

Because `commit_source_observation()` returns early for UNCHANGED, changing only its callers is insufficient. Add an explicit metadata reconciliation path with tests proving idempotence, NULL-only backfill and conflict fail-closed behaviour.

### What is and is not admitted

The raw archive is verified and retained. The single malformed event row remains quarantined at occurrence level. CopyTicks error 4403 / PARTIAL_API_ERROR_PAUSED and the RUNNING-run UNVERIFIED batch/poll remain degraded evidence; they must not be represented as verified continuous tick coverage. The 12 ingestion issue rows and five run-quality rows contain repeated representations of the underlying events.

The inventory performed structural CSV parsing and record-count comparison; it did not validate every semantic field, prove the complete CSV ordinal contract, or admit the source set into DuckDB. No typed adapter exists for every family, and no production fact writer or `research.duckdb` exists.

### Required order

1. Confirm persisted fingerprint NULL/non-NULL counts with a compact read-only SQL query.
2. Fix and test fingerprint persistence and safe backfill.
3. Obtain exact-HEAD pinned-host focused and full-suite acceptance, including the malformed-row fail-closed tests.
4. Produce a concise per-family/source-revision admission matrix, retaining batch and interval quality boundaries.
5. **Completed in §16.8.19:** canonical logical-record identity is assigned by the strict Python parser; DuckDB native ordinality is rejected.
6. Only then implement typed family adapters and the transactional DuckDB fact writer.

No source archive replay, destructive repair, collector/runtime modification, excluded-instrument ingestion or trading authority is authorized by this verification.

## 16.8.16 LIVE tick quality and MQL5 CSV serialization contract (2026-11-17)

### Evidence and admission boundary

The following operator evidence was collected read-only against host code checkout `2d3885267b69a2b485c69abc539db3180c9f67e8`. The docs branch has advanced independently; these measurements describe the archived state inspected by the operator.

- The tick-source catalogue preflight verified 14/14 current LIVE XAUUSD tick source objects and returned 14 path-level `BASELINE` decisions, with 285,797 complete tick records and zero exceptions. No DuckDB facts/checkpoints were written. `BASELINE` is a pure path-level admission decision, not a committed source epoch or normalized-fact admission.
- The 271-object archive verification and 10/10 published snapshot reconciliation are complete for that observed state. The separate read-only query confirmed `source_objects.header_fingerprint` has 271 NULL and zero populated values. The tick adapter derives the fingerprint from archived CSV headers, so the NULL field is a catalogue metadata omission rather than 271 header mismatches.
- Archived sequence labels are contiguous within both inspected runs: STOPPED 4,438 rows, 1–4,438; RUNNING 281,359 rows, 1–281,359. There are no sequence gaps or duplicate sequence labels in those rows. This does not prove completeness of the upstream CopyTicks response.

### Collector-quality findings

**STOPPED run `20261116_125446_93500228`, batch 1:** CopyTicks was asked for 20,000 ticks and returned/persisted 4,438. The batch reported 4,438 returned and fresh rows, was not capped, and carried `copy_error=4403`. The official MQL5 runtime error table names 4403 `ERR_HISTORY_TIMEOUT`, described as an exceeded history request timeout. Poll 1 ended `PARTIAL_API_ERROR_PAUSED`; the collector preserved rows and left its cursor unadvanced. The row timestamps span 2026-11-13 23:45:00–23:59:59 broker-server time, despite the poll being recorded on 2026-11-16. The batch is an initial historical window with uncertain completeness; its count equality cannot clear the API error.

**RUNNING run `20261116_125554_93567973`, batch 85775 / poll 85776:** the prior cursor was `1794873072838` with one occurrence expected. Polls 85765–85774 each returned the one prior overlap tick and persisted zero new rows. Poll 85775 returned zero ticks. Poll 85776 then returned two later ticks (`1794873076698`, `1794873077802`) without returning the expected prior occurrence. The collector emitted `CURSOR_OVERLAP_MISMATCH` (`expected_old_occurrences=1 observed=0`), `TICK_INTERVAL_QUALITY_DEGRADED` and `TICK_CURSOR_PAUSED_UNVERIFIED`. Two rows were preserved; 2/2 returned/fresh/persisted does not verify the boundary. Current evidence cannot distinguish a transient terminal history response from a collector overlap/cursor defect.

The collector's pause behaviour is appropriate for both cases. Retain the raw observations and their source-occurrence identities. Neither run is to be dropped wholesale, and neither affected interval is eligible for metrics requiring verified continuous coverage. Do not synthesize missing ticks.

### Confirmed CSV writer defect

The STOPPED-run `events.csv` record 4 has 16 cells against a 15-field header. It is the `TICK_CURSOR_PAUSED_COPY_ERROR` event. `OpenAppendCsv()` opens a comma-delimited `FILE_CSV` handle, and `AppendEventRow()` passes its free-text `detail` directly to `FileWrite()`. The detail contains a comma:

`Rows were preserved, but CopyTicks reported an error; continuity is unproven so cursor will not advance`

The emitted row does not quote/escape this comma. It splits the detail into two cells and shifts the following values: the run ID appears under `batch_sequence`, numeric values shift to the wrong columns, and one extra cell remains. This is a writer serialization fault, not an invalid batch ID and not archive corruption. The ingestion fail-closed path correctly marks the row malformed and projects all optional event numeric fields to SQL NULL; the immutable source bytes are retained.

MQL5 references:
- [FileWrite](https://www.mql5.com/en/docs/files/filewrite) documents automatic delimiter insertion and record line termination, but no CSV field-quoting parameter.
- [FileOpen](https://www.mql5.com/en/docs/files/fileopen) distinguishes `FILE_CSV` (automatic separators) from `FILE_TXT` (no separator handling).
- [FileWriteString](https://www.mql5.com/en/docs/files/filewritestring) inserts CR before bare LF in CSV/TXT mode, so it cannot preserve an embedded bare LF byte-for-byte.
- [FileWriteArray](https://www.mql5.com/en/docs/files/filewritearray) writes byte arrays to binary files.
- [StringToCharArray](https://www.mql5.com/en/docs/convert/stringtochararray) converts a string to `uchar[]`; use `CP_UTF8` and exclude the terminal NUL returned by whole-string conversion.
- [CopyTicks](https://www.mql5.com/en/docs/series/copyticks) and [runtime error codes](https://www.mql5.com/en/docs/constants/errorswarnings/errorcodes) define the API request and code 4403.

### Shared serializer design

Implement one small shared MQL5 row serializer and use it for every collector CSV file:

1. Convert typed values to the current canonical field text first. Preserve integer, bool, datetime, price precision, empty values and UTF-8 semantics.
2. Use one field encoder: quote a field when it contains the comma delimiter, a quote, CR or LF; double every embedded quote within a quoted field. Preserve the underlying value exactly after CSV parsing.
3. Join encoded fields with commas and append explicit CRLF.
4. Convert the complete serialized row to UTF-8 bytes with `StringToCharArray(record, bytes, 0, WHOLE_ARRAY, CP_UTF8)`. Whole-string conversion includes a terminal NUL; exclude that final byte. Write the remaining `uchar[]` through a `FILE_BIN` handle with `FileWriteArray()` and require the returned element count to equal the payload length. Do not use `FileWrite()` or text-mode `FileWriteString()` for the serialized record.
5. Centralize header and data-row writes. Audit all existing `FileWrite()` call sites for dynamic strings, especially event details, manifest values, symbol descriptions, symbol paths and specification reasons.
6. Keep existing source files append-only. Do not repair the historical malformed row in place or change the archive ingestion parser to accept over-wide records.

The CSV contract is comma delimiter, double-quote quote character, doubled embedded quote, CRLF record terminator and UTF-8 encoding. Quoted embedded line breaks are supported as one logical CSV record; physical line positions remain separate diagnostics. Binary byte emission is intentional: text-mode `FileWriteString()` inserts CR before bare LF and would otherwise silently change the original field value.

### Offline acceptance design

Before collector integration, add a shared MQL5 helper and a test-only MQL5 Service harness (`#property service`) that calls that exact helper and writes only to disposable local files in an isolated portable MT5 terminal. Launch the service instance from Navigator → Services. This avoids requiring a chart profile, broker configuration or account, and must not use the live collector or active Common Files run directory.

The harness must cover empty and ordinary fields; commas; quotes; CR, LF and CRLF; UTF-8 non-ASCII; numeric-looking strings with leading zeros; and combinations of special characters. It must exercise headers and data rows, multiple records and each schema's expected field count. Python's standard-library `csv.reader`, using UTF-8 and `newline=""`, must parse the actual MQL5-produced bytes and assert exact field-value round-trip, row widths and record counts. It must also write 20,000 tick-shaped rows through both the binary serializer and the existing `FileWrite()` path, compare parsed values, and record elapsed microseconds and output size. Do not invent a performance threshold before measuring on the target host. A Python-only clone of the encoder does not prove the MQL5 writer.

The change is not accepted until the MQL5 harness compiles and executes, the Python oracle passes against its output, all dynamic-string writer call sites are audited, and the focused/full research tests remain clean. The active collector is not recompiled/restarted as part of offline acceptance.

### Plan challenge

- **What breaks:** patching only the known event detail; lossy comma substitution; failure to escape quotes or line breaks; changed numeric rendering; a manual serializer combined with automatic `FILE_CSV` delimiters; and tests that exercise a Python clone rather than the MQL5 helper.
- **What is overkill:** an external CSV dependency, another archive, a separate ingestion/production service or a storage redesign. The test-only MQL5 Service is only a chart-independent execution wrapper; a small shared helper plus an isolated real-runtime round-trip harness is enough.
- **What was missing:** a project-wide collector CSV serialization contract and proof that the exact emitted bytes round-trip through the project's Python parser.

### Required order

1. The docs contract and plan challenge are recorded. Draft artifacts are present at `research/tools/mt5/JollaCsvWriter.mqh`, `research/tools/mt5/tests/CsvSerializerAcceptance.mq5` and `research/tools/mt5/tests/verify_csv_serializer_output.py`; they are not wired into the collector. The script harness compiled with 0 errors and 0 warnings but did not execute because the isolated terminal has no chart.
2. Add and compile a test-only `#property service` variant, stage it under the isolated terminal's `MQL5/Services`, start it from Navigator → Services, and verify all three output files with the Python verifier. Record the 20,000-row binary-versus-legacy timing and size comparison.
3. Audit and test every collector CSV writer call site; then review any production integration separately.
5. Keep the two tick-quality windows degraded and finish the separate header-fingerprint metadata repair/test gate.
6. Continue with typed source-family admission and transactional DuckDB facts only after those gates.

#### Actual isolated MQL5 Service acceptance (2026-11-17)

The script harness and chart-independent Service variant compiled through the installed MetaEditor with **0 errors and 0 warnings**. The portable test terminal was a separate 147 MB runtime copy with no broker Bases, saved Config, Profiles, Tester data or live Common Files path. The test-only Service was run twice at approximately 16:01:53 and 16:02:40 local time, and each instance started and stopped normally without a chart.

The Service wrote only to the isolated terminal's local `MQL5/Files` directory. The second run's outputs were verified using the repository's Python standard-library `csv.reader` oracle:

- Fixtures: PASS, 10 logical records and 5 columns; 394 bytes.
- Binary serializer: PASS, 20,001 logical records (header + 20,000 data rows), 25 columns.
- Legacy `FileWrite()` baseline: PASS, 20,001 logical records, 25 columns.
- Parsed benchmark rows matched exactly between binary and legacy output; the verifier also checked every expected field value, row width, UTF-8 decoding, CRLF termination and absence of NUL bytes.
- Binary and legacy files were both 4,809,281 bytes.
- Final verifier result: `CSV_SERIALIZER_ROUNDTRIP=PASS`.

Two measured runs produced:

| Writer | Run 1 | Run 2 | Mean |
|---|---:|---:|---:|
| Binary shared serializer | 78,000 μs | 78,734 μs | 78,367 μs |
| Legacy `FileWrite()` | 40,029 μs | 40,834 μs | 40,431.5 μs |

The binary serializer took about **1.94×** as long in this 20,000-row test, an average additional 37.9 ms per 20,000 rows (about 1.90 μs per row). Output size and parsed values were equal. This is measurable overhead, not a correctness failure; do not claim it is free. There is no arbitrary performance threshold yet. Review this cost against actual collector batch sizes and polling cadence before production integration.

The isolated terminal's Experts log also reported `automated trading is enabled`. The test Service contains no order/trade calls and this log is not evidence that any order was placed. Disable Algo Trading in the isolated test terminal before leaving or reusing it; do not alter the original live terminal's setting.

Acceptance proves the helper and its test harness round-trip for the specified vectors and benchmark schema only. It does **not** prove the production collector has been migrated, that every production schema has a test, or that the current active collector is safe to recompile. The live collector source and runtime remain unchanged.

### Production collector CSV writer audit (2026-11-17)

The complete `JollaGoldReadOnlyCollector.mq5` source was inspected. It contains **21 `FileWrite()` invocations**: 10 fixed header writes and 11 data-row writes. The data rows span 10 output families, with `sessions.csv` having separate quote-session and trade-session row writes.

All CSV call sites use the shared `OpenAppendCsv()`, which currently opens `FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ`, with comma delimiter and `CP_UTF8`, then seeks to end. A production migration must preserve the Common Files location, shared-read behavior, append semantics and existing bytes while changing serialization to explicit binary UTF-8. It must not truncate, rewrite or re-ingest old files.

| Output family | Dynamic string fields in data rows | Main exposure |
|---|---|---|
| `events.csv` | `code`, `symbol`, `detail`, `g_run_id`, `clock_quality` | Arbitrary event detail; the observed comma defect |
| `tick_poll_metrics.csv` | `g_run_id`, `symbol`, `api_status`, `boundary_status`, `outcome` | Status fields and run/symbol identifiers |
| `manifest.csv` | `key`, `value` | Generic metadata values |
| `clock_samples.csv` | `clock_quality` | Controlled quality label |
| `symbols.csv` | `reason`, `symbol`, broker description/path/currencies, enum strings | Broker-provided metadata may contain CSV-special characters |
| `sessions.csv` | `symbol`, day enum string | Symbol and enum text |
| `quote_snapshots.csv` | `symbol`, `clock_quality`, status/time strings | Symbol and status text |
| `ticks_*.csv` | `symbol`, `g_run_id`, `clock_quality`, `boundary_status` (`copy_error` is numeric) | Per-tick row; highest-volume path |
| `bars_*.csv` | `symbol`, timeframe string | Dynamic instrument/timeframe identifiers |
| `forming_bars.csv` | `symbol`, timeframe string, status | Dynamic identifiers and status |

Even controlled labels should be passed through the same encoder. All fixed headers should also use the shared row writer so every file has one explicit UTF-8/CRLF contract.

#### Per-schema and Common Files append regression gate

The production schema headers were counted directly from the collector source. The test-only follow-up shall cover all ten CSV families with the exact current header field order and width:

| CSV family | Header/data width |
|---|---:|
| `events.csv` | 15 |
| `tick_poll_metrics.csv` | 25 |
| `manifest.csv` | 2 |
| `clock_samples.csv` | 10 |
| `symbols.csv` | 35 |
| `sessions.csv` | 8 |
| `quote_snapshots.csv` | 20 |
| `ticks_*.csv` | 25 |
| `bars_*.csv` | 12 |
| `forming_bars.csv` | 13 |

Add a separate test-only MQL5 Service and Python verifier. For every schema file, the Service must:
1. Use the actual production-equivalent binary append flags `FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ`.
2. Call `FileSeek(handle,0,SEEK_END)` after each open.
3. Write the exact current header plus the first expected data row, flush and close the file.
4. Reopen the same file using the same flags, confirm the pre-append file size is unchanged, seek to end, write a second row, flush, and close.
5. Emit the Common Data path and each file's before/after byte counts in its log.

The test directory must be a unique, dedicated subfolder below the shared Common Files root (for example, `jolla_csv_serializer_schema_acceptance_20261117`). It must not be inside the collector's actual run directory. The test may delete only the exact named files it owns. Do not call `FolderClean()` or delete any parent/shared directory. Use `FILE_COMMON` so the real shared-folder behavior is tested, while the unique subfolder prevents collision with live collector output. The Python verifier must read those exact files from the host filesystem and check exact headers, field counts, both rows, values, UTF-8, CRLF, no BOM and no NUL.

Add one compatibility fixture created with the current legacy `FILE_CSV|FILE_ANSI|FILE_COMMON` writer using only plain fields. Close it, reopen it with the new binary append flags, seek to end and append a row containing comma, quote and newline data. The Python verifier must prove that the legacy prefix is byte-for-byte unchanged and that both the old row and new quoted row parse as expected. This does not authorize rewriting existing production files.

The schema fixture values should put special characters in the production fields that can genuinely carry variable text, notably event detail, manifest value, and symbol description/path/reason. Keep numeric and boolean fields as the canonical strings emitted by current collector code. For controlled status/enum fields, retain realistic current labels and verify their exact spelling. The generic serializer fixture continues to carry the complete CR/LF/CRLF/Unicode/leading-zero matrix.

The initial 20,000-row per-row binary run measured approximately 1.94× the legacy writer time. Subsequent three-trial comparisons tested both 100-row string concatenation and bounded 64 KiB/256 KiB byte buffers. Both candidates preserve exact output for the tick-shaped fixture, but neither is selected: string concatenation regressed at large sizes, while byte-buffer gains over per-row binary were small and inconsistent. The completed results, limitations and decision are recorded below. Do not trade away the established CSV escaping contract for the legacy writer's synthetic speed advantage.

Acceptance from this gate means test evidence for schema serialization and append mechanics only. It is still not production integration. All ten collector schemas remain unchanged until a separate, reviewed migration converts every header and row callsite, preserves canonical value rendering, and is tested on an isolated copy.

#### Per-schema FILE_COMMON append acceptance (2026-11-17)

The new chart-independent Service compiled with 0 errors and 0 warnings, was installed in the isolated portable terminal and ran with Algo Trading disabled. It wrote the ten schema fixtures into the unique Common Files subfolder `jolla_csv_serializer_schema_acceptance_20261117`, never into the collector's run directory.

The host resolved the exact path using Wine's `winepath`, then ran the independent Python verifier against the actual Common Files bytes. Results:

- Exact file inventory: 11/11 expected files, no missing or unexpected files.
- All ten production schemas: PASS; 30 logical records total (one header plus two data rows each).
- Header/data widths: 15, 25, 2, 10, 35, 8, 20, 25, 12 and 13 columns, all exact.
- Special characters in event detail, manifest value and symbol description/path round-tripped exactly.
- Each schema preserved its prefix across close/reopen and appended the second row.
- Legacy `FILE_CSV|FILE_ANSI|FILE_COMMON` prefix remained byte-for-byte unchanged (46 bytes); the binary serializer appended a new quoted/multiline UTF-8 row and the Python parser verified all three logical records.
- Total schema/compatibility bytes: 6,194.
- Final: `CSV_SCHEMA_APPEND_ROUNDTRIP=PASS schemas=10 records=30` and `CSV_LEGACY_PREFIX_PRESERVED=PASS`.

This proves all ten schema fixtures under the test's explicit binary/FILE_COMMON append sequence. It does not prove a live collector migration. The production source has not been changed, compiled, attached or restarted.

#### Per-schema FILE_COMMON append acceptance (2026-11-17)

The new chart-independent Service compiled with 0 errors and 0 warnings, was installed in the isolated portable terminal and ran with Algo Trading disabled. It wrote the ten schema fixtures into the unique Common Files subfolder `jolla_csv_serializer_schema_acceptance_20261117`, never into the collector's run directory.

The host resolved the exact path using Wine's `winepath`, then ran the independent Python verifier against the actual Common Files bytes. Results:

- Exact file inventory: 11/11 expected files, no missing or unexpected files.
- All ten production schemas: PASS; 30 logical records total (one header plus two data rows each).
- Header/data widths: 15, 25, 2, 10, 35, 8, 20, 25, 12 and 13 columns, all exact.
- Special characters in event detail, manifest value and symbol description/path round-tripped exactly.
- Each schema preserved its prefix across close/reopen and appended the second row.
- Legacy `FILE_CSV|FILE_ANSI|FILE_COMMON` prefix remained byte-for-byte unchanged (46 bytes); the binary serializer appended a new quoted/multiline UTF-8 row and the Python parser verified all three logical records.
- Total schema/compatibility bytes: 6,194.
- Final: `CSV_SCHEMA_APPEND_ROUNDTRIP=PASS schemas=10 records=30` and `CSV_LEGACY_PREFIX_PRESERVED=PASS`.

This proves all ten schema fixtures under the test's explicit binary/FILE_COMMON append sequence. It does not prove a live collector migration. The production source has not been changed, compiled, attached or restarted.

#### Snapshot-exporter boundary

The separate `JollaXauusdSnapshotExporter.mq5` writes a JSON payload with `FileWriteString()`; it is not a CSV writer and is outside this migration. Its JSON escaping is a separate contract. The read-only collector itself has no `FileWriteString()` or `FileWriteArray()` call today.

#### Writer-overhead benchmark: first buffered candidate rejected (2026-11-17)

The chart-independent `CsvWriterBufferBenchmarkService.mq5` compiled with 0 errors and 0 warnings, ran in the isolated portable terminal, and wrote only its reserved local `MQL5/Files` outputs. `verify_csv_writer_buffer_benchmark.py` checked all 18 files across six row counts and three writer methods. It verified every expected 25-column value, strict UTF-8 decoding, CRLF termination, no BOM/NUL, and byte-for-byte parity between the writers at each size.

Final verifier output: `CSV_PERF_VERIFY=PASS sizes=6 writers=3 byte_parity_checks=12 records=78351 bytes=18788802`. The repository worktree was clean after the host-side verification.

| Data rows | Per-row binary | 100-row string-chunked binary | Legacy `FileWrite()` |
|---:|---:|---:|---:|
| 1 | 10 μs | 5 μs | 2 μs |
| 10 | 36 μs | 41 μs | 17 μs |
| 100 | 328 μs | 510 μs | 156 μs |
| 1,000 | 6,670 μs | 4,390 μs | 1,623 μs |
| 5,000 | 19,776 μs | 22,563 μs | 9,036 μs |
| 20,000 | 77,284 μs | 99,718 μs | 49,534 μs |

These are single observed timings from this run, not stable latency guarantees. The timed region ends before the shared final `FileFlush()` and `FileClose()` calls; these numbers compare serializer and write-API overhead, not durable flush latency. At 20,000 rows, the string-chunked candidate was about 29% slower than per-row binary and about 2.01× the legacy baseline. At 5,000 rows it was about 14% slower than per-row binary. It was faster than per-row binary at 1,000 rows, but still substantially slower than the legacy baseline. The 1–100 row timings are too small to support meaningful performance conclusions.

**Decision:** reject the current 100-row string-concatenation candidate as a production optimization. It reduces the number of `FileWriteArray()` calls, but repeatedly appending serialized records to one MQL5 string costs more than the saved writes at the larger tested sizes. Its output correctness is accepted for this fixture; its performance is not.

The legacy writer remains the fastest path in this simple tick-shaped fixture, but that does not solve the CSV correctness defect: the fixture contains no arbitrary comma/quote/newline text. The separate serializer and ten-schema append tests establish the escaping contract. Do not trade that correctness requirement away based on this benchmark.

#### Bounded byte-buffer benchmark: correctness accepted, optimization not selected (2026-11-17)

The chart-independent `CsvWriterByteBufferBenchmarkService.mq5` compiled with **0 errors and 0 warnings** and ran in the isolated portable terminal. The host confirmed the installed source and shared helper matched the repository versions and that the compiled `.ex5` was present. The Service wrote only to its reserved local `MQL5/Files` outputs.

The independent Python verifier accepted all 24 expected files across six row counts and four writers. It checked exact expected values and 25-column widths, strict UTF-8 decoding, CRLF termination, no BOM/NUL, and byte-for-byte equality against the legacy output for every row count.

Final result: `CSV_BYTEBUF_VERIFY=PASS sizes=6 writers=4 byte_parity_checks=18 records=104468 bytes=25051736`.

Three timing trials were run per row count, with the leading writer rotated between trials. The following are the measured medians in microseconds from this isolated Wine/MT5 run:

| Data rows | Per-row binary | 64 KiB byte buffer | 256 KiB byte buffer | Legacy `FileWrite()` |
|---:|---:|---:|---:|---:|
| 1 | 5 | 6 | 5 | 2 |
| 10 | 36 | 34 | 33 | 28 |
| 100 | 339 | 336 | 324 | 156 |
| 1,000 | 3,385 | 3,210 | 3,561 | 1,597 |
| 5,000 | 17,869 | 21,809 | 17,034 | 8,784 |
| 20,000 | 77,618 | 73,920 | 74,275 | 41,751 |

These values are not stable latency guarantees. The timed interval starts after file open and header write and ends before the final terminal-level `FileFlush()` and `FileClose()`. It includes per-row serialization and write calls, including the final byte-buffer remainder write, but does not measure flush/close latency or full production append lifecycle.

At 20,000 rows, the 64 KiB and 256 KiB buffers improve on per-row binary by only about 4.8% and 4.3%, respectively. At 5,000 rows, the 64 KiB buffer is about 22% slower; the 256 KiB buffer is about 4.7% faster. Results at 1,000 rows also split, with 64 KiB slightly faster and 256 KiB slightly slower. The legacy writer is about 1.86× faster than per-row binary at 20,000 rows in this fixture.

**Decision:** do not adopt either byte-buffer size as a production optimization. The small, inconsistent improvement at the largest synthetic batch does not justify another writer path, fixed memory allocation and buffer-flush failure handling. The earlier 100-row string-concatenation candidate remains rejected as slower at 5,000 and 20,000 rows.

The legacy writer's speed does not make it a safe replacement: the benchmark's tick-shaped fixture does not contain arbitrary comma/quote/newline values, while the archived malformed `events.csv` row proves that the current collector's legacy CSV path can shift columns when dynamic text contains a comma. Preserve the escaping correctness requirement; do not revert to legacy `FileWrite()` merely for this synthetic speed result.

The benchmark uses local `MQL5/Files`, one open handle per output file, and excludes final flush/close from its timed interval. The production collector uses `FILE_COMMON|FILE_SHARE_READ`; its tick writer keeps an append handle through a batch and flushes/closes at chunk transitions or batch completion, while several lower-volume writers open, flush and close for each call. These lifecycle differences mean this experiment is a controlled serializer/write-call comparison, not a production end-to-end throughput measurement.

The actual archived LIVE batch-size profile, strict poll/tick reconciliation and production-lifecycle `FILE_COMMON` writer benchmark are recorded below. Workload measurement and the writer-performance gate are complete. The remaining work is an isolated collector-source migration, regression review and isolated collector validation. Do not use the active collector directory or modify/restart the active collector.

#### Required production migration and remaining gates

1. Preserve `FILE_COMMON`, `FILE_SHARE_READ`, read/write access and seek-to-end append behavior while changing the shared CSV open helper to binary mode. Prevent callers from combining manual serialization with `FILE_CSV`.
2. Convert all 10 headers and all 11 data-row call sites. Preserve existing canonical integer, boolean, empty-value, timestamp, price-precision and enum rendering.
3. Keep the exact ten-schema header/row and special-field regression tests, including the highest-volume tick family.
4. Preserve existing file bytes. The verified close/reopen test used a disposable unique Common Files subdirectory; never run integration against the active collector's Common Files directory.
5. Compile and exercise an isolated collector copy before a separate production migration review. The current work has not changed, compiled, attached or restarted the live collector.

The original serializer benchmark's two-run average (78,367 μs binary versus 40,431.5 μs legacy), the first writer-comparison run (77,284 μs versus 49,534 μs) and the later three-trial byte-buffer run are separate experiments; do not combine their samples. The archived LIVE batch-size distribution and the accepted production-lifecycle `FILE_COMMON` comparison are separate evidence sets. Use the lifecycle medians recorded below for the workload-aligned comparison; do not merge samples across experiments.

No active collector/runtime change, terminal restart, source rewrite, trading path or production `research.duckdb` is authorized here.

### Archived LIVE tick-batch profile and strict poll/tick reconciliation (2026-11-17)

The profile was computed read-only from the verified archived source-path heads for exactly two HFM LIVE / HFMarketsKE-Live2 / XAUUSD runs. The gzip objects were verified before parsing. This is an archived observation of these runs, not a claim about every collector run or the collector's current state.

**STOPPED run — `20261116_125446_93500228`:** one tick file, one persisted batch and 4,438 tick rows. The matching poll returned 4,438 rows but carried CopyTicks error 4403 and outcome `PARTIAL_API_ERROR_PAUSED`; its measured CopyTicks duration was 572,762 μs. This is a degraded API-error sample, not a healthy throughput baseline.

**RUNNING run — `20261116_125554_93567973`:** 13 tick files, 281,359 persisted tick rows, 73,512 persisted batches and 85,776 poll records. Persisted rows per batch had median 3, p95 8, p99 10 and maximum 4,624. The complete bucket counts were:

| Persisted rows per batch | Batches |
|---:|---:|
| 1 | 12,729 |
| 2–10 | 60,288 |
| 11–100 | 493 |
| 101–1,000 | 1 |
| 1,001–5,000 | 1 |
| 5,001+ | 0 |

There were 9 cross-file batches, no capped batches and one unverified batch. Poll accounting was 85,775 positive returns, one empty poll, zero negative returns and zero API-error polls. The maximum observed CopyTicks call duration was 16,401,280 μs. This is the CopyTicks/API call duration, not CSV serialization or file-write time; it cannot be used as a writer benchmark.

**Strict bidirectional reconciliation:** all 73,512 persisted tick batches matched their positive poll records, with persisted row counts and batch metadata consistent in both directions. Of the 85,775 positive-return polls, 12,263 returned exactly one row and persisted zero fresh rows. All 12,263 passed the targeted check: CopyTicks error 0, API status `OK`, boundary status `VERIFIED`, uncapped, outcome `OK`, initialized cursor, and unchanged millisecond and occurrence cursor values. These are confirmed inclusive-cursor overlap-only polls, not missing tick-file writes. The collector's fresh-row filter leaves the cursor unchanged and `WriteTickBatch` returns without opening a tick file when the fresh count is zero. They represent 14.3% of positive-return polls. Final results: `POLL_TICK_RECONCILIATION=PASS` and `ZERO_FRESH_CHECK=PASS`.

The single unverified batch remains an explicit quality exception; it is not reclassified as verified coverage. The STOPPED 4,438-row API-error batch is kept separate from the RUNNING distribution. No missing persisted batch or unexplained persisted-row mismatch was found in this two-run reconciliation.

**Decision:** the production-lifecycle performance gate is complete. The archived workload's median/p95/p99 batches (3/8/10 rows) and observed 4,624-row maximum were all exercised under the production-equivalent `FILE_COMMON` append lifecycle. The binary helper is selected as the correctness-preserving migration candidate: full-lifecycle medians are comparable for the common tick batches, with small absolute differences. The benchmark does not justify claiming a speedup, and its plain tick-shaped fixtures do not replace the separate special-character schema tests. Do not optimize for synthetic 20,000-row loads or infer writer cost from CopyTicks duration. Isolated source migration and review remain open; make no active collector changes.

The archived batch profile and production-lifecycle `FILE_COMMON` timing gate are complete. Isolated collector migration, all-callsite regression review and isolated collector validation remain open.

#### Production-lifecycle Common Files benchmark accepted (2026-11-17)

The test-only `CsvWriterLifecycleBenchmarkService.mq5` and `verify_csv_writer_lifecycle_benchmark.py` completed in the isolated portable MT5 terminal. The Service used a dedicated subfolder under the terminal's shared Common Files root, with production-equivalent `FILE_COMMON`, `FILE_SHARE_READ`, read/write, seek-to-end and header-check behavior. Tick-batch append cycles and poll-metric append cycles each included `FileFlush()` and `FileClose()`; the separate first-file case included header creation.

MetaEditor reported `Result: 0 errors, 0 warnings`, generated a fresh `.ex5`, and the Service emitted `CSV_LIFECYCLE_STATUS=WRITE_PASS`. The Wine launcher returned exit code 1 despite the successful MetaEditor result and generated output; compile acceptance is based on the explicit compiler log plus the fresh `.ex5`, not the launcher return code.

The three-trial median timings below are microseconds. Tick-batch write-only and full-lifecycle figures are medians of three trial averages, with five append cycles per trial. Poll-metric figures are medians of three trial averages, with 500 separate one-row append cycles per trial. The first-file figures are medians of three individual first-file/header writes.

| Workload | Binary write-only | Legacy write-only | Binary open-to-close | Legacy open-to-close |
|---|---:|---:|---:|---:|
| 1 tick row | 8 | 9 | 123 | 114 |
| 3 tick rows (observed median) | 19 | 20 | 128 | 132 |
| 8 tick rows (observed p95) | 45 | 76 | 160 | 179 |
| 10 tick rows (observed p99) | 64 | 70 | 177 | 185 |
| 100 tick rows | 611 | 628 | 773 | 825 |
| 4,624 tick rows (observed maximum) | 28,893 | 28,488 | 29,150 | 28,725 |
| One-row poll-metric append | 6 | 7 | 115 | 100 |
| First file: header plus one row | 23 | 28 | 278 | 250 |

For the common 3–100 row tick batches, the binary writer's full-lifecycle median was 4–52 μs lower in this run. At 4,624 rows it was 425 μs (about 1.5%) higher. A single-row poll-metric append was 15 μs higher and first-file creation was 28 μs higher. These are small-sample observations from one Wine/MT5 host, not stable latency guarantees or evidence of a statistically significant speed advantage. The lifecycle figures include the MQL5 open/seek/write/flush/close calls but do not claim power-loss durability or a forced physical-media sync.

The independent host verifier accepted all 48 expected files: 36 tick-batch files, 6 poll-metric files and 6 first-file files. It checked row counts, exact field values and widths, strict UTF-8, CRLF, no BOM/NUL, and 24 exact binary-versus-legacy byte-parity pairs. Result: `CSV_LIFECYCLE_INVENTORY=PASS files=48`, `CSV_LIFECYCLE_PARITY=PASS byte_identical_pairs=24`, and `CSV_LIFECYCLE_VERIFY=PASS tick_batch_files=36 poll_append_files=6 first_file_files=6 logical_records=145434 bytes=35168874`. The verifier then removed only its 48 named files and its now-empty test subfolder: `CSV_LIFECYCLE_CLEANUP=PASS`.

The lifecycle fixture contains plain tick-shaped fields; its byte parity is not special-character coverage. The separate ten-schema Common Files append acceptance remains the evidence for dynamic event/manifest/symbol strings, commas, quotes and multiline UTF-8 values. This benchmark closes the writer-performance gate and supports proceeding with the per-row binary helper as the correctness-preserving migration candidate, not as a performance optimization. The production collector source remains unchanged, uncompiled, unattached and unrestarted.


#### Collector CSV migration plan challenge (2026-11-17)

The performance gate is closed, but the migration is not a mechanical replacement of `FileWrite()` with `JollaCsvWriteRow()`. The shared serializer accepts `string[]`; the production collector currently supplies a mixture of strings, signed integer values and booleans. MQL5 `FileWrite()` performs type conversion and returns a byte count. Its documented conversions include boolean text `true`/`false`, datetime text in `YYYY.MM.DD HH:MI:SS` form, and double output with 16 digits after the decimal point; the collector already explicitly pre-renders its price/volume floating-point values with `DoubleToString()` and most timestamps with its own server-time formatter. The migration must preserve those current explicit renderings and explicitly convert direct integer/boolean arguments rather than routing them through a generic or lossy formatter. Use `IntegerToString(long)` for signed integer representations and a dedicated boolean conversion that emits exactly `true` or `false`. References: [MQL5 FileWrite](https://www.mql5.com/en/docs/files/filewrite), [IntegerToString](https://www.mql5.com/en/docs/convert/IntegerToString).

The production helper also needs to preserve failure semantics deliberately:

- `FileWrite()` returns the number of bytes written; `JollaCsvWriteRow()` returns a boolean. Every existing header/row result check must be converted to a boolean check, and currently unchecked write sites must not silently treat a rejected/NUL-containing row as successful.
- `OpenAppendCsv()` currently ignores the return from `FileSeek(handle,0,SEEK_END)`. The binary migration should close and reject the handle if seek-to-end fails. MQL5 documents that `FileSeek()` returns a boolean and that a position beyond the file end can leave undefined data between the old end and the next write. Reference: [MQL5 FileSeek](https://www.mql5.com/en/docs/files/fileseek).
- Keep the current `IsNewFile()` threshold and existing bytes. New binary output has no BOM, but an empty or encoding-marker-only historical file must not be truncated or have its prefix rewritten.
- Do not report a row failure by recursively calling `AppendEvent()` from the event writer itself. Error reporting for the failing writer must be non-recursive.
- Preserve the tick writer's one-open-per-hour-chunk/batch lifecycle, flush/close on chunk transitions and batch completion, and the existing one-open/flush/close poll-metric pattern. Do not reopen a file for every tick or change timer, cursor, batch, timestamp, schema or recovery logic as part of this migration.

The existing serializer and ten-schema Common Files tests prove UTF-8/CRLF escaping and special dynamic text; the new lifecycle test proves append-cycle parity for plain tick-shaped values. Neither alone proves source-callsite type conversion. Before changing the collector, add a migration-specific acceptance fixture that compares legacy `FileWrite()` output with the new explicit string arrays for representative values from every schema (including large signed timestamps/counters, integers, booleans, preformatted prices/volumes, empty optional values and existing enum/status strings). Keep the special-character expectations separate: the binary writer must parse as the exact schema width when event detail or broker-provided text contains comma, quote, CR/LF or Unicode, where the old writer is known not to escape correctly. Also cover empty-file creation, the existing legacy-prefix append case, and the encoding-marker-only case accepted by `IsNewFile()`.

**What would break:** accidental numeric-format drift, changed boolean spelling, a silently ignored serializer failure, a failed seek followed by overwrite/gap bytes, recursive failure logging, or changing tick handle lifetime. Any of those can invalidate existing archive readers or batch/cursor accounting even if the CSV parser accepts the file.

**What is overkill:** another string/byte-buffer optimization, reopening on every tick, changing flush cadence, changing any collector state machine, revising schemas, rewriting old files, or testing synthetic 20,000-row batches again. The observed workload and the lifecycle timing do not justify those changes.

**Implementation sequence:** (1) add and test narrow signed-integer/boolean conversion helpers; (2) change only the shared append opener to `FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ` and fail closed on a failed seek; (3) convert the ten headers and eleven data-row callsites while retaining explicit source formatting; (4) reuse the now-accepted typed all-schema parity fixture as a regression gate and complete the static source-contract checks; (5) compile the isolated collector copy and run collector-migration acceptance tests that exercise the converted production callsites; (6) review the complete diff and evidence before any separate decision about production deployment. No active collector file, terminal attachment, restart or live path is part of this sequence.


#### Typed schema conversion acceptance (2026-11-17)

Two test-only files have been added: `research/tools/mt5/tests/CsvTypedSchemaParityAcceptanceService.mq5` and `research/tools/mt5/tests/verify_csv_typed_schema_parity_acceptance.py`. The Service creates a dedicated Common Files test directory named `jolla_csv_typed_schema_parity_20261117`; it does not open the collector output path and performs no cleanup or delete operation itself.

The fixture covers all ten collector CSV families. For each family it writes one legacy `FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ` file using native typed `FileWrite()` arguments, and one `FILE_BIN|FILE_COMMON|FILE_SHARE_READ` file using explicit string fields through `JollaCsvWriteRow()`. The header is written by the respective writer. Values represent the collector's actual argument types and existing preformatted string fields: signed 64-bit integers (including positive and negative values beyond JavaScript's exact-integer range), int values, both boolean values, explicit price/volume formatting, status/enum strings and empty optional quote/specification fields. In particular, datetime-like collector columns are already converted by `ServerDateTime()` before either writer receives them; the test does not introduce a new datetime formatter.

Three separate binary-only files cover event detail, manifest value, and symbol reason/description/path containing commas, quotes, CR/LF and Unicode. Separate edge fixtures cover an initially empty file created and appended after reopen, a three-byte UTF-8 BOM-only prefix followed by binary header/row append, and a legacy CSV prefix followed by a binary-serialized quoted/multiline row. The Service also verifies that the shared serializer rejects a field containing NUL.

The verifier requires an exact 26-file inventory, exact ten headers and 11 expected data rows across the ten typed schemas, including both QUOTE and TRADE row branches for sessions.csv, exact field counts and values, strict UTF-8/CSV parsing, CRLF, no NUL, and equality of the legacy and binary file payload bytes after stripping only an optional legacy UTF-8 BOM. It independently validates the three special-field files, preserves the BOM-only prefix and legacy prefix byte-for-byte, and removes only its 26 named files plus the now-empty dedicated test directory after every check passes. On failure it preserves the output.

**Status (accepted 2026-11-17):** the corrected test-only Service compiled in MetaEditor with 0 errors and 0 warnings and ran in the isolated portable MT5 terminal. Its output confirmed matching legacy/binary byte counts for all ten schema families, including the corrected symbols row (35 columns; 914/914 bytes), plus empty-file creation, BOM-only append, legacy-prefix append and NUL rejection. The independent host verifier passed the exact 26-file inventory, all ten schema/payload parity pairs, all three special-field files, and the append edge cases: `CSV_TYPED_VERIFY=PASS schemas=10 parity_pairs=10 special_files=3 logical_records=55 bytes=10331`. The verifier then removed exactly the 26 expected files and the now-empty dedicated directory: `CSV_TYPED_CLEANUP=PASS removed_files=26 removed_empty_directory=true`. This closes the typed schema-conversion acceptance gate for the shared CSV writer. The production collector source remains unchanged; no active collector path, terminal attachment or restart was involved.


**First typed acceptance execution and fixture correction (2026-11-17):** the first Service execution exposed a test-fixture defect: `typed_symbols_legacy.csv` contained 36 fields against the 35-column schema because the legacy fixture passed one excess empty argument after `swap_long`/`swap_short`. The expected optional fields are exactly `bid`, `ask` and `quote_time_server` before `has_tick`. The extra argument was removed from the test-only Service. This was not a production-source defect. The first failed output set was removed using an exact 26-file inventory before the corrected Service was compiled and rerun; no append-contaminated files were reused.

**Corrected typed acceptance (2026-11-17):** the corrected run passed all ten typed schema pairs byte-for-byte after stripping only an optional legacy UTF-8 BOM. The symbols fixture now reports 35 columns and matching 914-byte outputs. The three special-field fixtures preserved commas, quotes, CR/LF and Unicode at exact schema widths. Empty-file creation, three-byte BOM-only prefix append, 46-byte legacy-prefix preservation, and NUL rejection passed. Independent Python verification reported 26/26 files, 10/10 parity pairs, 3/3 special files, 55 logical records and 10,331 bytes, then cleaned all 26 files and the empty test directory. Typed conversion acceptance is closed; production collector migration remains a separate next step.

#### Collector CSV binary migration: engineering gates accepted; runtime deliberately deferred (2026-11-17)

The repository migration converts all 21 previous `FileWrite()` calls (10 headers and 11 data rows across ten schemas) to `JollaCsvWriteRow()`. The collector uses binary `FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ` append handles and rejects a failed EOF seek. Signed-long and boolean text helpers preserve decimal integer and lowercase boolean representations. Existing server-time, decimal-price/volume, time-of-day and enum formatting expressions remain unchanged. Tick chunk transitions, batch flush/close, forming-bar handle lifetime and the completed-bar diagnostic are preserved.

**Accepted evidence:** the updated typed Common Files Service compiled and reached `CSV_TYPED_STATUS=WRITE_PASS`. Its independent verifier passed the exact 26-file inventory, all ten byte-identical legacy/binary schema pairs, three special-field fixtures, empty/BOM-only/legacy-prefix append cases and NUL rejection (`55` logical records; `10,331` bytes); exact cleanup passed. The static production contract passed ten exact headers, eleven complete row assignments, 21 shared-writer calls, zero legacy calls, binary/common/shared-read flags, checked EOF seek and tick/forming-bar lifecycle invariants. MetaEditor compiled a temporary copy of the migrated collector with `0 errors, 0 warnings`. The generated EX5 was copied only into the isolated terminal and verified at SHA-256 `fc81a8d85ed66e36471a69e0bacf1a45a0ffd1cfd538246ca29d27ce9d673e82`.

**Runtime deliberately deferred:** `FILE_COMMON` points to the Common\Files directory shared by all MT5 client terminals on the computer ([MQL5 file flags](https://www.mql5.com/en/docs/constants/io_constants/fileflags)). A separate terminal directory therefore does not isolate the collector's output. The collector was not attached or launched. Its current root is `JollaResearch\HFM\<account-mode>\<server>\<run-id>`, so attaching it to an HFM LIVE session could create another LIVE run in the shared Common Files tree. End-to-end broker-runtime acceptance is not claimed. Any later run must be explicitly scoped to engineering-only HFM DEMO or use a separately verified output-isolation design; the active collector and LIVE output remain untouched.

## 16.8.16 Source-object header-fingerprint repair (2026-11-17)

The source_objects.header_fingerprint column already exists in the additive catalogue schema. The current 271 NULL values are caused by two omitted header_fp arguments in ingest.py::process_run(); the UNCHANGED short-circuit in that function and the early return in commit_source_observation() also prevent metadata-only reconciliation. Do not add a migration or alter source-observation/head generation semantics.

The fingerprint must be derived from the exact archived CSV header. The shared archive helper reads the gzip object through EOF, verifies decompressed size and SHA-256, decodes strict UTF-8 with optional BOM, parses one logical CSV header record and applies the existing header_fingerprint(headers) function. It resolves the archive path with safe_join(); missing files, symlinks, path escapes, corrupt gzip, mismatch, invalid encoding and empty/malformed headers fail closed.

Ingestion passes this verified header fingerprint for FIRST_SEEN, APPEND_ONLY/REVERSION and existing-chunk recovery. The UNCHANGED path loads the exact source object, verifies its immutable archive against its registered identity, then performs a NULL-only conditional metadata update. No new source observation is inserted and no source_path_heads.observation_count increment occurs for an unchanged content observation. Existing non-NULL values are compared: an equal fingerprint is idempotent; a mismatch raises ArchiveObjectConflict. This rule also applies after INSERT OR IGNORE, which cannot itself fill an existing NULL column.

The dedicated backfill_header_fingerprints.py utility requires an existing catalogue/archive and explicit account-mode/server scope. Its default is read-only dry-run; --verify-only performs a read-only full recomputation; --apply validates all selected objects before opening a single BEGIN IMMEDIATE transaction, re-reads each row to detect concurrent metadata changes, updates only rows still NULL, leaves matching values untouched and rolls back on any conflict. It uses direct SQLite connections and may not call migration-capable connect_catalogue(). It does not mutate gzip files, chunks, observations, path heads, snapshots or the source tree. No selected objects is an error, not a successful no-op.

Failure cases explicitly covered: missing or corrupt gzip/CRC, hash/size mismatch, symlink/path escape, invalid UTF-8, missing/empty header, unsupported content type, conflicting non-NULL value, changed/deleted catalogue row between preflight and apply, duplicate/repeated apply, wrong/empty scope and dry-run catalogue immutability. The actual LIVE catalogue is not modified until host tests pass and the complete dry-run has been reviewed. The repair does not authorize DuckDB fact loading.

#### Implementation staged for host acceptance

The verified archive reader and identity-safe NULL-only metadata setter are implemented. process_run() now supplies the header fingerprint for new objects and revisions, fills legacy NULL metadata on unchanged observations only after archive verification, and supports existing-chunk recovery. Populated unchanged objects avoid repeat gzip decompression; their stored fingerprint is compared with the parsed header from the same observed SHA-256 content. The standalone backfill CLI is read-only by default, exact-scope, atomic under BEGIN IMMEDIATE, conflict-sensitive, and independently verifies after apply. Tests cover the ingestion transitions, dry-run, apply/idempotence, corrupt/missing/mismatched archives, path escapes, scope mismatch and transaction rollback. **Pinned-host focused and full suite acceptance remains pending. No production catalogue has been modified.**


## 16.8.17 Header-fingerprint metadata repair accepted (2026-11-17)

This section supersedes the pending host-acceptance and pending real-catalogue repair statements in §16.8.16. It closes one SQLite metadata defect only; it does not change the normalized-store architecture or authorization boundaries.

### Implementation and pinned-host acceptance

The code under test was feature-branch commit `83104134d4494dddd2afd34b0a06c6fa2190c260`. On the pinned host (Python 3.14.4 / DuckDB 2.0.0), the operator reported 6/6 collector source-contract tests, 13/13 header-backfill tests and **237/237 tests in the complete research suite**. The final code worktree was clean. Non-failing ResourceWarnings from existing test fixture/database cleanup were emitted and remain separate cleanup work.

### Catalogue repair evidence

The LIVE / HFMarketsKE-Live2 read-only preflight independently verified every selected gzip object and derived its ordered CSV header fingerprint:

- 271 source objects; 271 archive objects verified to EOF/CRC and matched on decompressed size and SHA-256.
- 271 fingerprints missing; zero existing matching values; zero conflicts or verification errors.
- Dry-run confirmed `catalogue_unchanged=true`.

Before mutation, SQLite's online backup was written to:

`$HOME/jolla-market-research/backups/index.sqlite3.before-header-fingerprint-backfill-20261117T165047Z.sqlite3`

The backup integrity check passed, and its source-object/null-fingerprint counts were 271/271.

The explicit `BEGIN IMMEDIATE` apply updated only NULL metadata fields. The command reported `updated=271 already_correct=0`. A fresh post-apply scan and a separate `--verify-only` invocation each independently recomputed all 271 fingerprints and passed. Final result: zero missing, zero mismatches and zero verification errors.

### Invariants preserved

- Immutable archive bytes remain the source of truth; original CSV and gzip objects were not rewritten.
- No source-path observation, path-head, chunk, run assessment or snapshot identity was changed by the repair.
- The scope was exactly LIVE / HFMarketsKE-Live2.
- The active MT5 collector, Common Files and terminal configuration were not touched.
- No production `research.duckdb`, normalized facts, Qwen runner or broker command path was created.
- Existing malformed-event and degraded tick-window findings remain visible and are not converted into verified continuity.

### Parser and source-record gate — completed in §16.8.19

The pinned DuckDB 2.0.0 matrix rejected native gzip `read_csv ... WITH ORDINALITY` as source identity. The strict Python logical-record parser remains authoritative; full gzip EOF/CRC, decompressed-size and SHA-256 verification remain mandatory. Pinned-host synthetic cost results and their limits are recorded in §16.8.19.

The remaining implementation work is typed source-family adapters and a reviewed tick-only fact-writer design. Facts, occurrence quality, admission events and accepted checkpoints must share one DuckDB transaction. Production database creation remains a separate approval gate after transaction, recovery and multi-run tests pass. HFM LIVE / HFMarketsKE-Live2 / XAUUSD remains the only active research input; XAUUSD247/Gold247 stays excluded. Collector runtime and broker execution authority remain unchanged.


## 16.8.18 Parallel market-data engineering, integrity and analysis roadmap (2026-11-18)

This section updates the next implementation sequence while preserving the long-term account-scoped AI-trader architecture in Sections 1–12 and the earlier design/history in §16.8.14–§16.8.17. The research toolkit is an evidence layer for the eventual product, not a trading authority or a substitute product.

### 16.8.18.1 System responsibilities and data boundaries

The architecture has three independent responsibilities:

1. **Collection:** the existing MT5 v1.05 collector records source observations; the read-only snapshot exporter records completed-bar and quote/clock state. Collection continues while research tooling is developed.
2. **Data engineering and analysis:** immutable archive, catalogue, source validation/admission, normalized storage, integrity engine and descriptive tools.
3. **Market intelligence:** later research into microstructure, volatility, sessions, price action, regimes and separately labelled instrument comparisons; predictive features and AI decision evaluation come only after adequate validated evidence.

The standard-XAUUSD LIVE source tuple remains HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. Its archive admission, normalized facts, coverage reports and behavioural baseline must remain restricted to this tuple.

No alternate symbol or environment data lane exists for this project. HFM LIVE XAUUSD is the sole real market-data source for development and research. Synthetic fixtures may be used only for deterministic parser/algorithm tests and failure injection. Do not create a comparison series or substitute another instrument's history for missing HFM LIVE coverage.

DEMO runs and generated synthetic fixtures remain separate engineering inputs. A fixture's source identity and admission class must be explicit at every layer; filename conventions alone are not a security boundary.

### 16.8.18.2 Three-layer persistence architecture

**Raw archive:** immutable original collector CSVs and published snapshot JSON payloads, stored outside MT5 Common Files. Every object retains content hash, byte/decompressed size, source schema/header identity and fully qualified run identity. A parser or feature bug is corrected in code and the normalized/derived outputs are rebuilt; archived bytes are not edited.

**Archive catalogue:** SQLite `index.sqlite3` remains the inventory and source-history ledger: runs, paths, immutable object identities, revisions, quality findings, source transitions and snapshots. Source path heads describe the latest observed source; they are not accepted normalized checkpoints. The current metadata catalogue does not itself prove that a source is semantically eligible for analysis.

**Normalized research database:** DuckDB owns typed admitted HFM LIVE XAUUSD observations, source epochs, accepted checkpoints, durable quarantine and occurrence-quality state. No alternate instrument/environment facts are admitted. Facts, quality occurrences, admission events and accepted checkpoints must be committed together in one DuckDB transaction through the required fact-writer callback.

**Derived research datasets:** versioned output tables/Parquet exports and reports are built from an explicit source revision set and formula version. Record units, parameters, time/session rules, eligibility/quality status and sample/coverage denominators. Derived datasets are reproducible from immutable source observations.

### 16.8.18.3 Source families and typed observation contracts

The source families include ticks, quote snapshots, poll metrics, clock samples, completed bars, forming-bar sightings, schedule/session records, instrument specifications, collector events/manifests and snapshot JSON. Each family needs a versioned typed adapter with strict headers/types, raw-row provenance, its own quality rules, identity semantics and timestamp interpretation. The existing `catalogue_snapshot.py` adapter is tick-specific; it is not a generic parser for all families.

Retain broker-server raw timestamps and original strings/numeric fields. Derive UTC only when contemporaneous clock observations establish the mapping and uncertainty. Convert to Africa/Nairobi local display time after that mapping, not by applying one fixed offset to every historical row. Instrument specifications and session schedules are time-valid observations; do not apply today's tick size, contract size or schedule retrospectively without evidence.

Identity is occurrence-based. For append-aware normalized records, use `(source_epoch_id, data_record_ordinal)` as source occurrence identity. Tick market events must not be deduplicated by timestamp alone: multiple valid ticks can share a millisecond. Preserve separate source occurrences even when market fields look equal. Quote/poll/clock observations use their source sequence identities; completed candles use canonical instrument/timeframe/server-open-time identity with each source appearance retained as a sighting; forming candles are timestamped observations, not completed facts. Event occurrences retain object hash and logical record number.

### 16.8.18.4 Quality engine and analytical toolkit

Quality validation is a prerequisite of, and runs alongside, analysis. It covers:
- exact source identity, schema, strict UTF-8/CSV parsing, logical record ordinal and raw-row provenance;
- tick sequence/time ordering, bid/ask validity, spread sanity and duplicate/overlap classification;
- poll and quote cadence, repeated inclusive-cursor observations, batch/file boundaries and verified gaps;
- bar chronology, duplicate candle identity, OHLC consistency, expected interval gaps and known scheduled closures;
- broker-server/UTC/GMT/local clock consistency and uncertain timestamp handling;
- immutable archive byte/hash/CRC integrity, replay idempotency and source revision transitions.

An interval with CopyTicks error 4403, an UNVERIFIED cursor boundary or any unresolved source-integrity issue remains explicitly degraded. No missing ticks/candles are manufactured, invalid values do not become zero, and expected market closures are not called feed gaps.

The initial read-only analysis suite contains:
- tick frequency/rates with window size, active-time denominator and coverage;
- bid/ask spread distributions with units, quantiles, validity filters and session groupings;
- quote-gap/inter-arrival distributions, tail gaps and availability;
- volatility and price/range changes at named horizons with versioned formulas;
- session-level activity/spread/volatility summaries using verified time mapping;
- bar integrity reports for missing/duplicate/invalid/overlapping candles;
- clock offset/drift/uncertainty reports based on observed clock pairs.

Every output carries formula version, source hash/revision set, observation counts, excluded/degraded counts, units, time basis and denominator. Illustrative numbers in planning examples are placeholders, never seed values. Initial development is descriptive; no neural network, trading strategy or order signal is required to validate these tools.

### 16.8.18.5 Efficient local execution and million-record behaviour

Do not build a distributed system before the local workload proves it is needed. The design should scale from thousands to millions of records through:
- streaming/decompressing one immutable source object at a time;
- strict parser iteration and bounded batches, not loading entire CSV history into Python objects;
- precomputed source hashes/header fingerprints and exact logical record ordinals;
- safe append-only suffix selection only after exact prefix verification;
- stable source occurrence keys and indexes chosen for measured workloads;
- one serialized DuckDB writer process with explicit lock/transaction boundaries;
- the current initial two-thread / 4 GiB host resource cap, revisited only through measured benchmarks;
- idempotent replay, durable quarantine, crash recovery and multi-run tests;
- on-demand Parquet for frozen research datasets, not a second always-on mirror.

The pinned DuckDB 2.0.0 `WITH ORDINALITY` experiment is complete and native CSV ordinality is NO-GO as source identity. `csv_records.py` assigns logical data-record identity; full-stream gzip integrity checks remain mandatory. The measured strict Python plus bounded Appender synthetic baseline is 3.592350 seconds for 183,273 rows. Keep that as the correctness-first candidate and optimize only within the verified identity/integrity contract. Do not split gzip CSV by physical newline or infer suffix-only I/O from ordinal filtering.

The existing source-admission state machine already expresses FIRST_SEEN, UNCHANGED, APPEND_ONLY, unsafe revision quarantine and explicit reconciliation/new epochs. The production fact writer is still missing. Do not enable production LIVE database creation until the writer commits facts, occurrence quality, admission event and checkpoint atomically, and its reversion, prefix-change, shrink, crash, duplicate/replay and multiple-run cases pass.

### 16.8.18.6 Operational monitoring without disturbing collection

The HFM LIVE collector is a working upstream component and must not receive opportunistic patches. Do not import polling counts, tick counts or slow-call findings from another instrument/environment into this project. Investigate any reported slow HFM LIVE operation from its own poll-duration, batch-size and cursor evidence. Do not change timer intervals, batch limits, cursor logic, flush cadence or source schemas without a separately measured HFM LIVE defect and isolated acceptance.

Audit `terminal_trade_allowed=true` in the exporter/manifest source. Determine whether it represents terminal permission, account permission, symbol trade mode or another specific API value. Compare it independently with the terminal's Algo Trading switch and account permissions. Never infer that the terminal was allowed to execute trades merely from the manifest field, nor infer that a disabled Algo Trading switch means the API field must be false.

The active collector's Common Files output is shared across MT5 terminals. A second terminal installation does not create a private Common Files sandbox. Any runtime acceptance needs a verified output-isolation strategy or an explicitly scoped engineering-only DEMO run; no such acceptance is implied by static source tests or EX5 compilation.

### 16.8.18.7 Parallel delivery schedule

| Dates | Engineering/research outcome |
|---|---|
| **2026-11-16 to 2026-11-20 — Foundation** | Reconcile product and architecture docs; re-audit the current HFM LIVE archive and provenance; define incomplete-file recovery; implement the first tick-frequency and spread tools; keep the HFM LIVE collector running unchanged. |
| **2026-11-23 to 2026-11-27 — Market research** | Produce the first HFM LIVE XAUUSD descriptive report only if archive admission, source-family validation, coverage and time mapping support it; analyse session activity, spread, volatility and unexplained missing intervals. |
| **2026-11-30 to 2026-12-04 — Research features** | Add price-action/range measurements, volatility features and transparent regime classifications; validate against frozen source revisions and edge-case fixtures. |
| **2026-12-07 to 2026-12-11 — Initial baseline** | Review coverage since the collection start (approximately four weeks is a review horizon, not a sufficiency guarantee); compare sessions/weeks; freeze reproducible datasets; document findings and uncertainty. |

Development does not wait for four weeks of LIVE collection. Pure calculations can be developed against deterministic synthetic fixtures while the HFM LIVE archive supplies the only real market observations. A LIVE descriptive report still requires admitted HFM LIVE data and honest coverage/quality denominators.

### 16.8.18.8 Challenge and immediate sequence

The critical failure modes are source mixing, false record ordinals, duplicate sightings, misclassified session closures, fabricated UTC mappings, unbounded memory, replay duplication and overinterpreting tiny/biased samples. The overengineering risks are Kafka, distributed workers, an API service, permanent Parquet duplication and multiple DuckDB writers before a measured need exists. Keep the first system local, batch-bounded, single-writer and auditable.

Next implementation gate for the current branch:
1. **Completed:** the DuckDB 2.0.0 gzip/ordinality experiment ran on the pinned host. Native CSV ordinality is NO-GO and the host cost measurements are recorded in §16.8.19.
2. **Completed in §16.8.21:** reviewed the tick-only transactional writer contract against the existing source-admission state machine, including typed fields, occurrence-quality accounting, exact source identity, transaction contents, replay/reversion and crash semantics.
3. **Next:** implement the reviewed design against disposable databases, with the P0/P1 acceptance matrix in §16.8.21. Do not create production research.duckdb until the tests and pinned-host limits pass.
5. Complete typed HFM LIVE source-family adapters only after the tick identity/transaction boundary is proven. No alternate instrument dataset is an approved substitute or engineering input. LIVE reports remain blocked until exact HFM LIVE admission and coverage review.

This order does not authorize active collector changes, production LIVE runtime tests, model training, Qwen decision authority, Demo execution, broker commands or creation of production `research.duckdb`.


### 16.8.19 DuckDB 2.0.0 gzip/ordinality experiment: pinned-host decision (2026-11-18)

The scratch-runner results below were provisional. The exact harness was subsequently run on the pinned host at branch HEAD `e1c113ce0a6ba34669bb25925b93f605e4864ea9` with DuckDB `2.0.0`.

**Native CSV source ordinality is NO-GO.** The 24-case matrix matched the canonical strict Python reader for BOM, LF/CRLF, quoted delimiters, quoted multiline fields, empty fields and terminal-newline variants. Short and surplus rows were rejected in both modes. Three cases failed:

- Blank logical rows were skipped in both serial and parallel modes; subsequent source ordinality shifted (canonical data ordinal 3 became DuckDB ordinal 2).
- An unterminated quoted record was silently accepted as an empty result in serial mode; parallel mode rejected it.
- A deliberately corrupted gzip CRC trailer was accepted by DuckDB's CSV read. Python gzip rejected the same fixture after reading through EOF.

The additional `null_padding=true` and `store_rejects=true` probes did not restore blank-record identity. Native DuckDB CSV parsing therefore cannot define source occurrence identity or replace archive integrity verification.

**Pinned-host test acceptance:** the complete research suite passed **264/264 tests** in **20.931 seconds** (exit 0). The ordinality matrix reported **24 cases / 3 NO-GO cases** and exited with status **3**, the expected harness result while those documented failures reproduce. DuckDB `2.0.0` was explicitly confirmed by the pinned interpreter.

**Pinned-host synthetic cost benchmark:** 25 VARCHAR columns, 183,273 records, 164,945-row accepted-prefix equivalent, 18,328 suffix rows, 1,083,634 compressed bytes, three repetitions:

| Path | Median |
|---|---:|
| Native full gzip scan | 0.327590 s |
| Native ordinal-filter scan | 0.303520 s |
| Native ordinal-filter plus suffix table/checkpoint | 0.652322 s |
| Strict Python logical parser plus bounded DuckDB Appender/store | 3.592350 s |

The native ordinal-filter/full-scan ratio was `0.927`, only about 7.3% faster than scanning the full fixture. The strict Python plus Appender path took about 5.5× as long as the native filtered-store path on this synthetic comparison. That is a real cost baseline and an optimization target, but the native path is semantically invalid and is not a viable performance alternative. The safe path's performance has not been accepted against the eventual typed normalizer or actual HFM LIVE archive workload; no production throughput target has yet been defined.

The benchmark is synthetic, not a measurement of the eight real LIVE gzip files. The experiment used disposable fixtures and temporary databases; it did not read or modify the real HFM LIVE archive, SQLite catalogue, active collector or production `research.duckdb`.

**Architecture decision:** keep `csv_records.py` as the sole logical-record identity authority. Preserve blank records and malformed rows as explicit parser outcomes. For normalized facts, use `data_record_ordinal` directly. The parser's separate `csv_record_number = data_record_ordinal + 1` remains the header-inclusive compatibility value for legacy SQLite event indexing only. Keep full-stream gzip EOF/CRC, decompressed-size and SHA-256 verification mandatory before admission. The correctness-first ingestion candidate is strict Python parsing followed by bounded DuckDB Appender batches. Do not split compressed CSV by physical newline or manufacture offsets from DuckDB ordinality. DuckDB remains the selected normalized analytical store; only its native gzip CSV parser as a source-identity authority is rejected.

**Next gate:** produce and challenge the narrow tick-only transactional fact-writer design before code. It must define typed conversions, source occurrence and checkpoint identity, bounded batches, atomic facts/quality/admission/checkpoint commits, transaction-error rollback, crash recovery, idempotent replay, reversion/quarantine and multi-run isolation. No production `research.duckdb`, LIVE report, active collector change, Qwen authority/training or broker execution is authorized.



## 16.8.20 HFM LIVE raw-data foundation: status and remaining acceptance (2026-11-18)

This is the authoritative current status for the raw-data foundation and supersedes older roadmap references to a separate instrument engineering lane. The only permitted market-data identity is **HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD**. Synthetic fixtures are allowed only for deterministic software tests and failure injection.

### Accepted archive evidence

The operator's read-only audit covered two LIVE runs, 271 catalogue source objects, 271 source-file observations and 266 source-path heads. All 271 gzip objects were read through EOF/CRC and matched their registered decompressed byte count and SHA-256. All objects parsed as UTF-8-SIG CSV and their catalogue logical data-record counts matched. The observed total was 379,521 logical data records: 285,797 ticks, 85,777 poll-metric rows, 7,656 bars and 291 supporting records. SQLite integrity_check was `ok`, with zero foreign-key violations.

A separate read-only reconciliation verified 10/10 published LIVE JSON snapshots as CATALOGUED_AND_VERIFIED, with no missing catalogue rows, missing archives or gzip orphans in that observed state. The 271 missing header fingerprints were subsequently backfilled from the exact verified archive headers; post-apply and independent read-only verification both reported 271/271 correct. The catalogue backup created before the metadata update passed its integrity/count checks.

The read-only tick-path preflight separately evaluated 14 current LIVE XAUUSD tick-file heads: 14/14 source objects verified, 14/14 path-level BASELINE decisions, 285,797 structurally parsed tick rows and zero preflight exceptions. These are path-level structural candidates, not accepted normalized facts. The pinned eight-file fixture audit also matched all eight hashes and retained 183,273 source rows, with 183,272 rows in the specific accepted benchmark prefix.

### Six foundation requirements

| Requirement | Current status | Evidence boundary / remaining work |
|---|---|---|
| Complete archive and provenance audit | **Complete for the observed 271-object snapshot** | Two runs, source objects/observations/path heads, hashes and snapshot reconciliation are recorded. Re-audit the latest rolling archive before claiming the current archive is fully reconciled. |
| Hash, size, compression and record-count verification | **Complete for the observed snapshot** | All 271 gzip streams read to EOF/CRC; decompressed size, SHA-256 and logical CSV record counts matched. Header fingerprints are now 271/271 correct. This is structural integrity, not full semantic eligibility. |
| Run and original-file traceability | **Partial** | File/object/run/path provenance exists. End-to-end normalized row lineage through source hash plus logical data-record ordinal has not been proven because normalized facts do not exist. |
| Raw-data immutability and recoverability | **Partial** | The metadata-only repair preserved source bytes, chunks, observations and snapshots; the SQLite catalogue backup passed integrity checks. No full raw-archive plus catalogue restore/rebuild drill is recorded. |
| Source catalogue and admission | **Partial** | SQLite catalogue, DuckDB admission state and tick-only adapter exist. Fourteen tick paths received path-level BASELINE decisions. Non-tick typed family adapters and the transactional fact writer remain incomplete; no normalized facts were admitted. |
| Recovery after incomplete collector files/runs | **Open** | Unstable/skipped observations and append/revision handling exist, but no end-to-end interruption/finalization/retry acceptance proves safe recovery without truncation, duplication or premature checkpoint advancement. |

### Preserved quality exceptions

The archive is byte-integrity verified, but it is not uniformly market-quality verified. Preserve the malformed STOPPED-run `events.csv` occurrence (16 cells against a 15-cell header), the STOPPED-run CopyTicks error 4403 / PARTIAL_API_ERROR_PAUSED interval, and the RUNNING-run UNVERIFIED cursor-boundary interval. They are evidence and remain degraded. Sequence continuity in archived rows does not prove the upstream CopyTicks response was complete.

### Required acceptance sequence

1. Re-run the complete read-only inventory against the latest HFM LIVE catalogue/archive, including all runs, objects, source-path heads, revisions, published snapshots, missing objects, unregistered stable files and gzip orphans.
2. Prove file-level and row-level lineage from fully qualified run identity through source-relative path, object/hash, header/schema and logical data-record ordinal. Include malformed and degraded rows in the lineage audit without treating them as valid market facts.
3. Perform an isolated raw-archive and SQLite-catalogue backup/restore drill. Re-verify every restored object through EOF/CRC, decompressed size, SHA-256 and logical row counts; reconcile the restored object inventory with the restored catalogue.
4. Specify and failure-test incomplete/unstable file lifecycle: defer active files, establish stable close/finalization, verify exact archived bytes, resume append-only revisions safely, classify shrink/prefix reversion, and retry idempotently. Inject interruption before and after file close, archive publication, catalogue commit and normalized transaction commit.
5. Complete versioned typed adapters and quality rules for every HFM LIVE source family. The current tick-specific adapter must not be widened by relaxing its identity/header checks.
6. Adversarially review and implement the narrow tick-only transactional writer. Facts, quality occurrences, admission events and accepted checkpoints must commit atomically. Keep production `research.duckdb` blocked until append, replay, reversion/quarantine, rollback, crash recovery and multi-run tests pass.

No change to the active MT5 collector/runtime, Common Files source data, strategy, model authority or broker execution is authorized by this status update.


## 16.8.21 Reviewed transactional HFM LIVE tick-writer design (2026-11-18)

**Status: Design reviewed; code and host acceptance not started.** This section is the normative implementation contract for the first normalized source family. It supersedes the provisional production identity and provenance proposals in the earlier benchmark design. The benchmark's (run_id, symbol, tick_sequence) and header-inclusive source_row_number are not production fact identity.

### 1. Scope and system boundary

The first writer accepts only a tick source path whose fully qualified scope is LIVE / HFMarketsKE-Live2 / exact XAUUSD and whose source namespace is the existing HFM collector CSV namespace. It reads immutable gzip archive objects only. It does not read an actively appended MT5 Common Files path and does not mutate the collector, archive catalogue, source archive or published snapshots.

Database ownership is deliberately asymmetric:

| Store | Authority |
|---|---|
| Immutable gzip CSV/JSON archive | Original source evidence |
| SQLite index.sqlite3 | Runs, source objects, source-file observations, path heads, archive locations, catalogue quality and revision history |
| DuckDB research.duckdb | Normalized tick facts, per-occurrence quality, source epochs, admission events, accepted checkpoints and later analytical state |

The SQLite catalogue snapshot is read-only. Its transaction is closed before archive verification, as already implemented by catalogue_snapshot.py. There is no cross-database atomic transaction. The only atomic admission boundary is one DuckDB transaction. The source catalogue supplies immutable evidence and the current observed revision; it is not mutated by the normalized fact writer.

### 2. Existing implementation to retain

Reuse and extend these components rather than creating a parallel state machine:

- source_admission.py: path scope, FIRST_SEEN/APPEND_ONLY/UNCHANGED transitions, checkpoint checks, quarantine and explicit reconciliation/new epochs.
- catalogue_snapshot.py: read-only SQLite snapshot, object/path checks, full gzip EOF/CRC/hash/size verification, strict tick shape checks and accepted-prefix byte comparison.
- csv_records.py: canonical strict logical data-record ordinal, one-based and separate from physical line positions.
- benchmark_storage.py: reusable typed-conversion and bounded Appender patterns only; its fixed fixture paths, fixture run ID, sequence ceiling and benchmark row count are not production rules.

The current write_facts callback is the correct integration seam because it executes inside apply_snapshot()'s DuckDB transaction. It is not yet a sufficient contract: it returns no result and apply_snapshot() cannot establish that a successful callback wrote every expected occurrence. Strengthen this seam; do not add a second transaction coordinator.

### 3. Normative identity and revision model

The fact and occurrence-quality primary key is (source_epoch_id, data_record_ordinal).

- data_record_ordinal starts at 1 after the CSV header and increments for every logical data record, not physical line.
- csv_record_number remains an explicitly legacy compatibility value equal to data_record_ordinal + 1. Never use it as a normalized identity.
- physical_line_start and physical_line_end are diagnostic positions only.
- Each source epoch represents one source namespace + fully qualified collector run + source-relative tick path. Different hourly paths and different runs have distinct epochs.
- A source_object_id identifies the immutable object through its run/path/source SHA identity. The row provenance chain is fact → occurrence-quality row → source epoch/path/run and immutable source_object_id/hash.
- tick_sequence, tick_time_msc_server, timestamps and price values are source attributes, not unique keys. Do not deduplicate by market values or timestamp. Same-millisecond and identical-looking source occurrences remain distinct.

The checkpoint contains two different concepts which must stay separate:

1. complete_record_count: the number of complete logical data records represented by committed occurrence-quality rows;
2. source_sha256 and original_size: the identity and decompressed byte size of the entire immutable CSV source object.

An incomplete final append tail may contribute to source_sha256/original_size while not contributing to complete_record_count. This is intentional. When it is later completed, its data_record_ordinal is prior_complete_record_count + 1. The full prior object bytes, including the incomplete tail bytes, must be the exact prefix of the new revision.

### 4. Exact v1 source schema and typed mapping

The v1 writer requires the exact ordered header emitted by JollaGoldReadOnlyCollector.mq5. The existing 25 source columns are:

1. symbol
2. run_id
3. batch_sequence
4. tick_sequence
5. tick_time_server
6. tick_time_msc_server
7. receive_server_time_calculated
8. last_quote_server_time
9. receive_gmt_time
10. receive_local_time
11. calculated_server_minus_gmt_seconds
12. last_quote_lag_ms
13. clock_quality
14. tick_age_calculated_server_ms
15. flags
16. bid
17. ask
18. last
19. volume
20. volume_real
21. boundary_status
22. copy_error
23. batch_returned_count
24. batch_fresh_count
25. batch_capped

The proposed DuckDB types are:

| Column group | Type and rules |
|---|---|
| symbol, run_id, clock_quality, boundary_status | VARCHAR; preserve exact source tokens |
| tick_time_server, receive_server_time_calculated, last_quote_server_time, receive_gmt_time, receive_local_time | VARCHAR; preserve raw clock text, validate syntax, do not assign timezone or convert to UTC |
| batch_sequence, tick_sequence, tick_time_msc_server, calculated_server_minus_gmt_seconds, last_quote_lag_ms, tick_age_calculated_server_ms, flags, volume, copy_error, batch_returned_count, batch_fresh_count | BIGINT; exact integer parse |
| bid, ask, last | DECIMAL(18,10); Python Decimal parse; no rounding |
| volume_real | DECIMAL(18,8); Python Decimal parse; matches collector's eight-place serializer |
| batch_capped | BOOLEAN; strict true/false only |

DuckDB DECIMAL width 10–18 uses an INT64 representation; a wider precision incurs INT128 storage/compute cost. DECIMAL(18,10) and DECIMAL(18,8) are therefore proposed exact representations for this v1 tick source, not silently accepted facts. Before freeze, scan every available HFM LIVE tick object read-only and prove the observed values fit the integer range and declared decimal scales. Reject any value that requires rounding or exceeds the range. If the audit disproves the proposed bounds, revise the schema before code. Official references: DuckDB [numeric types](https://duckdb.org/docs/current/sql/data_types/numeric) and [Python conversion](https://duckdb.org/docs/current/clients/python/conversion).

All 25 v1 fields are required and non-empty in a complete row. Empty does not mean zero. Existing zero last, volume and volume_real values remain zero. Integers are parsed exactly; decimal values must be finite; price checks require bid > 0 and ask >= bid; last may be zero; volume and volume_real may not be negative. All five datetime text columns are syntax-validated against the collector representation but retained as VARCHAR because they represent different broker/calculated/GMT/local clocks without embedded offsets. tick_time_msc_server remains the exact source integer. A UTC estimate is a later derivation using contemporaneous clock evidence, not an ingestion cast.

The exact v1 ordered header is bound to an explicit schema version and header fingerprint. Unknown/changed headers stop admission; no auto-detection, column guessing or silent migration.

### 5. Facts and occurrence-quality ledger

Create two DuckDB tables in the same database and transaction:

**tick_occurrence_quality**
- source_epoch_id VARCHAR NOT NULL
- data_record_ordinal BIGINT NOT NULL CHECK > 0
- source_object_id VARCHAR NOT NULL
- source_sha256 VARCHAR NOT NULL
- quality_status VARCHAR NOT NULL: ACCEPTED, DEGRADED or REJECTED
- issue_codes_json VARCHAR NOT NULL: deterministic JSON array, sorted and stable
- PRIMARY KEY (source_epoch_id, data_record_ordinal)

The path/run/namespace are resolved through the immutable source_path_epochs record. The object ID/hash and ordinal identify the exact archived logical occurrence.

**tick_facts**
- PRIMARY KEY (source_epoch_id, data_record_ordinal)
- FOREIGN KEY to tick_occurrence_quality on the same composite key
- The exact 25 typed source columns from Section 4; no extra market-key uniqueness constraint.

For ACCEPTED and DEGRADED occurrences, exactly one tick_facts row exists. For REJECTED occurrences, exactly zero tick_facts rows exist and the source occurrence is still present in tick_occurrence_quality. This ledger means checkpoint advancement asserts ingestion/accounting completeness, not that every source row is fit for every downstream market metric.

Quality rules:
- ACCEPTED: typed fields and hard semantic checks pass, and source boundary evidence is verified.
- DEGRADED: values are usable as a tick fact but evidence is degraded, e.g. INITIAL_WINDOW or UNVERIFIED boundary, non-zero CopyTicks error, capped batch, or an identified batch/poll quality issue. Preserve the fact and its original quality fields.
- REJECTED: a complete logical row exists but one or more typed values or hard semantic checks make it unusable as a normalized market fact. Preserve the occurrence and issue code, but do not insert a tick_facts row.
- Structural source failures (bad gzip/CRC, hash/size mismatch, invalid UTF-8, changed header, malformed quoting, blank logical row, short/surplus row or source run/symbol mismatch) fail the whole path admission. The checkpoint does not move. If the final append row is demonstrably incomplete and unterminated, defer it; do not create an occurrence until it becomes a complete logical row.

Unknown boundary/status tokens are preserved but marked DEGRADED, never silently promoted to verified. A run-level quality issue such as a cross-file sequence gap remains a separate source-quality finding and must be joined into later row/coverage quality, not hidden by an otherwise structurally valid row.

### 6. Verified archive descriptor and writer pass

Extend SnapshotBundle with an explicit current VerifiedTickSource descriptor: safe archive-relative path, source_object_id, decompressed source SHA-256, decompressed original_size, complete record_count, observed logical row count, header fingerprint and terminal-newline/incomplete-tail state. The resolved filesystem path is not persisted in DuckDB.

The writer must resolve the descriptor using the existing archive safe_join policy and read the immutable gzip object, not the live source path. It must verify the full decompressed stream it actually parses: Python gzip EOF/CRC, decompressed byte count, SHA-256, UTF-8-SIG decoding, exact header fingerprint and strict logical CSV parsing. This extra writer-pass verification closes the gap between the earlier catalogue snapshot and the subsequent file read. If any verification fails, throw before DuckDB COMMIT so every pending fact/quality/admission/checkpoint write rolls back.

For APPEND, scan from the beginning of the current immutable object to preserve exact logical ordinals and recompute its full digest, but type/store only ordinals above the previously accepted complete_record_count. The catalogue snapshot has already proved exact byte-for-byte equality with the accepted object prefix and verified the old checkpoint object. Never use native DuckDB CSV parsing or ordinality for this pass.

### 7. Callback contract and write-result validation

Replace the no-result callback shape with a typed contract equivalent to:

- FactWriteContext: source path key; action BASELINE/APPEND/reconciliation; source_epoch_id; source object descriptor; prior accepted complete_record_count; expected inclusive first and last data_record_ordinal; expected schema version/header fingerprint.
- FactWriteResult: epoch/object identity; verified decompressed byte count and SHA-256; header fingerprint; full complete_record_count; accounted first/last ordinal; total occurrence-quality rows; ACCEPTED/DEGRADED/REJECTED counts; tick_facts row count.

Ordinal ranges:
- BASELINE and reconciliation: 1..N.
- APPEND: prior checkpoint complete_record_count + 1..N.
- NOOP and DEFER do not call the writer.

Before returning success, the writer verifies within the open transaction that the quality ledger contains exactly one row for every ordinal in the expected inclusive range, with no gap or duplicate; tick_facts count equals ACCEPTED + DEGRADED; REJECTED rows have no fact; every fact has one quality parent; and all source identity/hash/schema fields match the context. apply_snapshot validates the FactWriteResult against the expected range and snapshot before it may commit its admission event and checkpoint. A callback returning None, zero rows, a short range, wrong hash, wrong epoch, wrong header, inconsistent counts or incomplete ordinal coverage is a hard transaction failure. No INSERT OR IGNORE or silent row skipping is allowed in normalized admission.

### 8. Transaction and bounded Appender rules

One baseline/append/reconciliation for one source path is one DuckDB transaction. The transaction includes:
- tick_occurrence_quality rows;
- tick_facts rows;
- source_admission_events;
- source_path_epochs creation/closure when applicable;
- source_path_control state;
- source_path_checkpoints insert/update.

Use two Appenders on the same DuckDB connection: one per table. Start/enter the Appenders within the transaction, stream strict Python logical records, and flush both after no more than 4,096 source occurrences per batch. Keep only the current batch in memory. Close/flush both Appenders, validate the final byte digest and occurrence/fact counts, then COMMIT. An Appender flush writes buffered data into its connection's transaction; it is not a transaction commit. Any later parser, Appender, SQL or result-validation error rolls back earlier flushed batches and admission state. Official reference: DuckDB [Appender](https://duckdb.org/docs/current/data/appender) and [transactions](https://duckdb.org/docs/current/sql/statements/transactions).

The initial 4,096-row batch cap is a bounded correctness-first setting taken from the existing benchmark harness, not a production throughput promise. Measure peak memory, batch flush time, total transaction time and disk/WAL growth on the pinned 16 GB host before changing the cap.

### 9. Replay, interruption, concurrency and revision matrix

| Scenario | Required behavior |
|---|---|
| First baseline | Write quality/facts for complete ordinals 1..N; commit checkpoint only after result validation |
| Unchanged replay | Verify exact prefix; return NOOP; no new quality/fact/event/checkpoint rows |
| Append-only revision | Exact old-byte prefix; write only old_complete_count+1..N |
| Partial final record with no complete new row | DEFER; keep prior checkpoint |
| Complete suffix followed by partial tail | Admit only complete suffix; hash/size describe entire current object; later completion gets the next ordinal |
| Callback/flush/parser failure before commit | Roll back facts, quality, epoch/control, admission event and checkpoint |
| Process killed after flush but before commit | Reopen DB; no partial admission; retry once |
| Commit succeeds but acknowledgement is lost | Retry sees already accepted head and returns NOOP |
| Prefix changed/shrunk or A→B→A reversion | Quarantine; preserve old facts and checkpoint; require explicit reconciliation into a new epoch |
| Duplicate timestamp/price or repeated tick_sequence in different source paths | Preserve every occurrence under its own epoch/ordinal |
| Two runs or hourly paths | Independent controls/checkpoints/epochs; no cross-run or cross-path joins by filename alone |
| Competing writer process | Acquire one process-level lock before opening DuckDB read-write; a second writer fails closed or waits. Same-process readers may use read-only connections; external read-only processes wait until the writer closes the database |

Run one serialized writer worker in the MVP. The writer worker owns one DuckDB read-write connection and processes admission jobs sequentially. Same-process analysis may use read-only connections. An external process may open the database read-only only after the read-write writer process closes it; do not assume native cross-process read-only access can coexist with a separate read-write process. A process-level OS lock protects the database file from a second native writer process; a process crash releases the lock. Do not build a distributed queue, parallel writer processes, Quack client/server or DuckLake for this single-local-database workload. DuckDB 2.0's concurrency model permits writer threads within one process and offers Quack for multi-process access, but those features do not remove the need for the application's checkpoint/source-path ordering policy. See the official [concurrency documentation](https://duckdb.org/docs/current/connect/concurrency).

A process interrupted after a successful commit but before returning must be safe to retry: the catalogue snapshot and checkpoint state resolve to the same accepted head, causing NOOP. A failure before commit must leave no accepted partial facts. Never split one path's admission into multiple committed per-batch transactions; that would make the admission checkpoint and partial path visibility ambiguous.

### 10. Required disposable-DB acceptance before production consideration

P0 correctness tests:
1. Exact v1 header/order and header fingerprint; schema mismatch is refused.
2. Decimal parse and Decimal→DECIMAL Appender roundtrip at minimum/maximum supported scale/range; out-of-range and excess scale fail without rounding.
3. All 25 fields, empty values, finite values, strict booleans, zero preservation, timestamp syntax and no timezone conversion.
4. Baseline/append occurrence-quality ranges exactly cover expected contiguous logical ordinals; facts equal ACCEPTED+DEGRADED; REJECTED occurrences have no fact.
5. Deliberate zero-row, short, duplicate, gap, wrong epoch/object/hash/header and inconsistent callback result all roll back and leave checkpoint unchanged.
6. Inject failure after one or more flushed Appender batches; prove facts, quality, admission events, checkpoint and epoch/control state all roll back.
7. Child-process hard termination after flush/before commit; restart and retry once with no partial rows or lost suffix.
8. Child-process termination immediately after commit/before acknowledgement; restart returns NOOP and does not duplicate.
9. Partial-tail defer and completion; exact next ordinal and byte-prefix proof.
10. Prefix change, shrink, A→B→A reversion, explicit reconciliation and old-epoch fact preservation.
11. Duplicate-looking and same-millisecond observations are retained.
12. Archive path replacement/corruption/CRC failure/hash/size mismatch between snapshot and writer pass cannot commit facts or checkpoint.
13. Two runs/multiple hourly paths stay isolated; writer process lock prevents competing write ownership.

P1 operational tests:
- maximum batch rows and peak RSS under the pinned host limit;
- long source files, large logical rows and malformed field-size limits;
- Appender flush and full transaction timing, WAL/disk growth and restart/checkpoint behavior;
- same-process read-only analysis connections alongside serialized ingestion; external read-only access after the writer closes the database;
- verify DuckDB read/write and lock behavior on the actual local filesystem.

No production research.duckdb creation is allowed until P0 tests pass on disposable files and the P1 limits are acceptable. No real market dataset other than HFM LIVE / HFMarketsKE-Live2 / exact XAUUSD may enter this workstream; deterministic synthetic fixtures are software tests only.

### 11. Explicit non-goals

This design does not implement bars, poll metrics, quote snapshots, clock samples, events, sessions, specifications or JSON snapshot facts. It does not create a permanent Parquet mirror, distributed ingestion service, multiple concurrent writers, market reports, Qwen shadow decisions, model training, Demo/Live authority or broker command path. The original portfolio-aware AI trader and its staged authorization requirements remain unchanged.

### 2026-11-18 archive-backed Decimal range audit and schema decision

The operator ran `audit_tick_decimal_ranges.py` against the actual local `jolla-market-research/archive/index.sqlite3` catalogue and immutable archive on 2026-11-18. The read-only audit succeeded:

- Scope: LIVE / HFMarketsKE-Live2 / exact XAUUSD.
- Immutable tick objects/source paths scanned: 14.
- Complete logical tick records scanned: 285,797.
- Deferred incomplete-tail objects: 0.
- All 285,797 tokens were profiled independently for each of bid, ask, last and volume_real. Gzip EOF/CRC, decompressed SHA-256/size, exact ordered 25-column header, run identity and symbol identity checks passed for the scanned objects.
- bid: 3,841.19 to 3,889.25; four integer digits and two fractional places.
- ask: 3,841.55 to 3,889.61; four integer digits and two fractional places.
- last: literal 0.00 in all 285,797 rows.
- volume_real: literal 0E-8 (zero at eight decimal places) in all 285,797 rows.

The audit used Python `Decimal` directly on the source tokens; no binary floating-point conversion, rounding, catalogue update or archive mutation occurred. Its independent lossless minimums were DECIMAL(6,2) for the shared bid/ask/last group and DECIMAL(9,8) for volume_real.

**Numeric schema decision:** retain the reviewed headroom types: `DECIMAL(18,10)` for bid, ask and last; `DECIMAL(18,8)` for volume_real. The complete scanned historical set fits these types without rounding, and the added integer/scale headroom avoids tying storage to the narrow observed price range. Every future token must still be parsed exactly and checked against the declared width/scale; overflow or excess scale is a hard admission failure, never rounding, clipping, float coercion or a fabricated zero. A later legitimate source precision/range change requires an explicit schema review/migration.

This clears only the historical numeric-representability gate for freezing the v1 Decimal columns. It is not proof of market-data quality, complete market coverage, future range bounds, valid quote semantics, run-wide sequence continuity or correctness of the forthcoming normalized writer. Those remain separate validations and acceptance gates. The audit result is evidence from the operator's local archive, not a committed copy of market data.

The full research test suite was also run by the operator on commit `f1119aaea402bc8a7a05c1309fc77bb2e7cec698`: **272 tests passed in 31.054 seconds** using the pinned research environment. This validates the code/test state at that commit; it does not test the forthcoming writer.

### Implementation progress after the 2026-11-18 Decimal audit

#### Verified archive evidence and numeric schema

The operator's read-only audit against `/home/jolla/jolla-market-research/archive/index.sqlite3` and its immutable archive passed on 2026-11-18:

- Exact scope: LIVE / HFMarketsKE-Live2 / XAUUSD.
- 14 immutable tick objects/source paths scanned; 285,797 complete logical tick records.
- Zero objects with deferred incomplete tails.
- Gzip EOF/CRC, decompressed SHA-256/size, exact ordered 25-column v1 header, run identity and symbol identity checks passed for the scanned objects.
- bid range: 3,841.19–3,889.25; ask range: 3,841.55–3,889.61. Both had four integer digits and two decimal places.
- last was literal 0.00 in all 285,797 rows; volume_real was literal zero at eight decimal places in all rows.

The read-only scanner used Python Decimal directly on source tokens and did not mutate SQLite or archive files. The observed lossless minimums were DECIMAL(6,2) for bid/ask/last and DECIMAL(9,8) for volume_real. V1 therefore retains headroom with `DECIMAL(18,10)` for bid/ask/last and `DECIMAL(18,8)` for volume_real. All later values must fit exactly; excess scale or integer width is rejected without rounding, clipping or binary-float conversion. This clears the historical numeric-representability gate only, not data-quality, coverage or future-range gates.

#### Typed schema and source conversion

`research/tools/xauusd_market_data/tick_fact_storage.py` defines `tick_occurrence_quality` and `tick_facts` using one-based logical `data_record_ordinal` identity. The composite key is `(source_epoch_id, data_record_ordinal)`; facts reference their quality occurrence. The converter enforces the exact ordered 25-column header, catalogued run and XAUUSD identity, strict signed-BIGINT integers, exact Decimal scale/width, collector timestamp syntax, exact lowercase boolean spelling and non-empty fields. Zero last/volume values remain zero.

Complete but semantically invalid rows become REJECTED quality occurrences and produce no fact. Verified rows are ACCEPTED. Usable rows with degraded boundary/copy/batch/unknown clock evidence are DEGRADED and retain a fact. Structural CSV or source-identity failures block the source path.

#### Verified archive descriptor and transactional callback contract

`catalogue_snapshot.SnapshotBundle` now exposes `verified_tick_source`: archive root and safe relative archive path, source object ID, decompressed SHA-256/size, complete and observed logical record counts, header fingerprint and final-line-terminator state.

`source_admission.apply_snapshot()` and `reconcile_quarantine()` pass a `FactWriteContext` to the callback. It contains the exact epoch/object identity, action, prior accepted record count/size/prefix digest and expected inclusive logical ordinal range. The callback must return `FactWriteResult` with matching provenance, committed range, occurrence counts by ACCEPTED/DEGRADED/REJECTED and usable fact count. The state machine rejects zero/short results, inconsistent quality/fact accounting, wrong provenance and invalid result types inside the same DuckDB transaction. A failed validation rolls back the event, epoch/control/checkpoint changes and callback writes together.

#### Streaming archive writer

`research/tools/xauusd_market_data/tick_archive_writer.py` implements `write_tick_archive_facts()` for that callback seam:

- Re-resolves the immutable object under the archive root with the existing no-symlink safe path resolver, checks the opened file identity and streams the decompressed gzip through the strict Python logical CSV reader.
- Hashes the same decompressed stream the parser consumes; checks EOF/CRC, full SHA-256/size, exact v1 header fingerprint, terminal-line state and catalogue complete/observed row counts.
- Independently hashes the previously accepted raw-byte prefix for APPEND and refuses any prefix mismatch even if the caller's preflight flag claims it matched.
- Parses and validates all complete rows, validates old accepted ordinals without reinserting them, and writes only the new expected suffix.
- Uses two DuckDB Appenders sequentially per bounded batch on the caller's single transaction: open/flush/close occurrence quality first, then open/flush/close facts. This avoids overlapping Appender objects on one Python connection and ensures parent quality rows are flushed before child facts. Flush does not commit.
- Re-queries the transaction's persisted quality/fact tables before returning. Every expected ordinal must exist exactly once with matching source object/hash; ACCEPTED/DEGRADED must have one fact, REJECTED must have none. It returns counts derived from those persisted rows, not merely in-memory counters.
- A final incomplete append tail is included in the full raw-byte digest/checkpoint but not counted as a complete occurrence. When later completed, it receives the same one-based logical ordinal.

The writer never opens or changes the live MT5 source, collector, raw archive or SQLite catalogue, and never creates or commits a production `research.duckdb` itself.

#### Tests and acceptance state

The operator's full suite passed **289/289 tests in 23.141 seconds** on commit `14c1446353f6328bcc722971576e5138ca2c010b`, before the callback contract and streaming writer were added. New tests now cover the verified descriptor, zero/short/wrong-provenance callback rollback, typed Decimal conversion, Appender batch boundaries, baseline/append prefix handling, rejected/degraded occurrences, partial-tail completion, gzip CRC rollback, failure after a successful Appender flush, and duplicate-looking tick occurrences. The writer test module contains 11 focused tests.

**The new callback/writer implementation has not yet been run on the pinned host.** The 289/289 result is only the immediately preceding baseline, not acceptance evidence for the current branch. The next required gate is the entire research unit suite on the pinned host, followed by review of every failure before any production database is considered. Production `research.duckdb`, active collector/runtime changes, other data families, reports, model training/authority and broker execution remain unauthorized.

### 16.8.22 Pinned-host unit validation and remaining process gates (2026-11-18)

The operator ran the full research unit suite on the pinned host after fast-forward-pulling implementation commit `c606e26fe18e15d6890719dc879581ca26e69372`. The worktree was clean before testing. The two previously failing focused cases passed (2/2 in 0.205 seconds), followed by **303/303 full-suite tests in 13.134 seconds (OK)** using:

```bash
PYTHONDONTWRITEBYTECODE=1 \
"$HOME/.venvs/jolla-xauusd-research/bin/python" -B \
-m unittest discover \
-s research/tools/xauusd_market_data/tests \
-v
```

This is the first pinned-host full-suite result that includes the typed tick schema/converter, verified archive descriptor, callback context/result validation and streaming archive writer. It supersedes the prior 289-test baseline for the current implementation commit. It is a local operator-run test, not a CI check.

**Accepted at unit-test level:** the 303-test research suite, including the 11 focused writer tests, passes on the actual pinned host. Coverage includes exact Decimal conversion, typed fact/quality relationships, archive hash/size/EOF/CRC checks, source-prefix verification, logical ordinal accounting, baseline/append and partial-tail handling, bounded Appender batches, persisted-row accounting, and rollback after an Appender batch flush.

**Still open before production consideration:**

- **P0 crash before COMMIT:** use a persistent disposable DuckDB file and a child process terminated after one or more Appender flushes but before COMMIT. Reopen in a fresh process and prove that facts, quality rows, admission events, epoch/control state and checkpoint are all rolled back; then replay and prove exact-once admission.
- **P0 lost acknowledgement after COMMIT:** terminate after successful transaction commit but before the caller receives success. Retry after restart and prove an idempotent NOOP with no duplicate fact, quality, event or checkpoint changes.
- **P0 persistent restart and ownership:** baseline, append, unchanged replay, partial-tail completion and explicit reconciliation across process/connection restarts; competing writer rejection/serialization and safe lock release after process death.
- **P1 operational envelope:** measure elapsed time, throughput, peak RSS, batch count, DB/WAL growth and restart cost on the pinned 16 GB host using disposable DuckDB files. Start with deterministic fixtures, then profile representative real archive objects from HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only.
- **P0/P1 review:** reconcile each failure-injection result against the acceptance matrix and review recovery/restore behavior before any production-store decision.

The unit-suite result does **not** establish end-to-end process-crash recovery, commit-acknowledgement recovery, writer-lock safety under contention, production-normalizer throughput, market-data quality/coverage, or full archive restore/rebuild. It does not authorize creation of production `research.duckdb`.

The next engineering milestone is the persistent-file subprocess crash/restart harness, not the production database. The raw archive, SQLite source catalogue and active collector/runtime remain immutable/out of scope; no additional data family, LIVE report, Qwen training/authority or broker execution is authorized.

### 16.8.23 Persistent-file crash/restart harness (2026-11-18)

A new test module, research/tools/xauusd_market_data/tests/test_tick_archive_crash_recovery.py, exercises the real source_admission.apply_snapshot() and tick_archive_writer.write_tick_archive_facts() against a persistent disposable DuckDB database. It uses only a deterministic synthetic exact-XAUUSD v1 fixture for test/failure injection.

The pre-COMMIT case configures the real writer with one-row Appender batches for three occurrences. A callback wrapper pauses after the writer has flushed every quality/fact batch and verified transaction-visible rows, but while the real admission transaction is still open. The parent sends SIGKILL. A new process reopens the same database and asserts that epochs, checkpoints, control, admission events, occurrence quality and facts are all absent. The test then replays the baseline through the real writer, requires BASELINE, and confirms an unchanged replay is NOOP with no duplicates.

The lost-acknowledgement case wraps the original transaction context manager without replacing its behavior. It blocks only after the original COMMIT has returned and before apply_snapshot() can return its result. The parent sends SIGKILL, a new connection reopens the file and verifies the full committed state (one epoch/checkpoint/control/event and three quality/fact rows), then retries the unchanged snapshot and requires NOOP with unchanged counts.

The tests use a child process, a marker file and SIGKILL rather than a Python exception or graceful rollback. Database, archive fixture, synchronization marker and any WAL/recovery artefacts are scoped to a TemporaryDirectory. The test module is committed at 2296b1510c9b39339e2f32940f472214a9df3527.

**Pinned-host result: PASS.** At branch HEAD `0d1cffc`, both focused subprocess crash cases passed in 0.671 seconds, followed by the complete **305/305 research test suite in 13.442 seconds (OK)**. See PRD.md §17.25 for the detailed outcome. The 303-test result remains the earlier pre-crash-harness baseline.

**Pinned-host result: PASS.** At branch HEAD `0d1cffc`, both focused subprocess crash cases passed in 0.671 seconds, followed by the complete **305/305 research test suite in 13.442 seconds (OK)**. The run used the pinned research environment and persistent disposable DuckDB files. It is operator-run local evidence, not CI.

The pre-COMMIT SIGKILL case proved that three flushed one-row Appender batches leave no admission/fact state after reopen, and that replay admits exactly once. The post-COMMIT lost-acknowledgement case proved that the complete committed state survives and an identical retry returns NOOP without duplicates.

### 16.8.24 Writer-process ownership: reviewed lock contract (2026-11-18)

The application must run one owning writer process for the native DuckDB file. The reviewed implementation choice is a stable per-database sidecar using Linux `fcntl.flock(LOCK_EX | LOCK_NB)`.

**Lifecycle invariant:** resolve the database path; acquire the sidecar lock before opening DuckDB read-write; open and use one owning DuckDB connection; close DuckDB first; then release/close the lock descriptor. The lock is held for the owning writer-process lifetime, not just around an individual transaction.

**Sidecar invariant:** derive a canonical sidecar path beside the database. Require an existing parent directory; reject a symlinked database target, symlinked lock target and non-regular lock file. Open with no-follow and close-on-exec flags and verify regular-file ownership. Create with restrictive permissions. Never unlink the sidecar after release. Its existence is not ownership: only the live kernel flock is ownership authority. Do not store authoritative PID/heartbeat text and do not implement stale-file takeover.

**Failure/lifecycle behavior:**

- Second cooperating writer fails immediately before opening DuckDB read-write. No silent queue, wait or force-unlock.
- The lock must be released by normal owner close and by process death once all descriptors are closed. A fresh process must be able to reacquire the same sidecar inode after SIGKILL.
- The lock is advisory. It cannot prevent unrelated programs from ignoring the sidecar and opening DuckDB directly; DuckDB's own database file locking remains a separate protection. This does not make native multi-process write access supported.
- Python `flock` is Unix-specific. This implementation targets the current Ubuntu/Linux host and local filesystem. Network filesystem semantics are outside the supported contract pending separate validation.
- The owning process must not raw-fork while holding the lock because open-file-description locks can be inherited. Executed child processes must not inherit the descriptor.

**Rejected complexity:** PID leases, heartbeat/stale-file recovery, distributed lock services, job queues, Quack and DuckLake/PostgreSQL are outside the single-local-writer MVP. A permanent sidecar inode plus kernel-managed nonblocking exclusive lock is the smallest mechanism that satisfies the current ownership requirement.

**Required tests:** acquisition precedes DuckDB open; a second process is rejected; normal close releases; SIGKILL releases without sidecar deletion/recreation; the sidecar inode stays stable; symlink/non-regular paths fail closed; absent parent is not created; DuckDB-open failure releases the lock; and exec'd children do not inherit the descriptor.

This is a reviewed design, not implementation or acceptance. The new lock module and subprocess tests must be completed before the application is treated as safely serialized. Production `research.duckdb` remains prohibited.

Research references: [DuckDB concurrency](https://duckdb.org/docs/current/connect/concurrency), [Python 3.14 fcntl](https://docs.python.org/3.14/library/fcntl.html), [Linux flock(2)](https://man7.org/linux/man-pages/man2/flock.2.html).

### 16.8.25 Linux writer-lock implementation and pending host validation (2026-11-18)

Files:
- `research/tools/xauusd_market_data/duckdb_writer_lock.py`
- `research/tools/xauusd_market_data/tests/test_duckdb_writer_lock.py`

`DuckDBWriterLock` uses a stable sidecar at `<canonical-database-path>.writer.lock`. `locked_duckdb_connection()` acquires a nonblocking exclusive Linux `fcntl.flock` before opening the database read-write and closes the connection before releasing the lock. A competing cooperating writer receives `WriterLockUnavailable` before it reaches `duckdb.connect()`.

The implementation rejects an absent parent directory, a symlinked database target, a symlinked/non-regular/foreign-owned/hardlinked sidecar, and a sidecar whose path inode differs from the opened descriptor. It opens with no-follow, close-on-exec and nonblocking flags, sets mode 0600 after acquiring ownership, and never unlinks the sidecar. An empty sidecar remaining on disk after shutdown is expected; kernel lock state, not path existence or stale PID text, determines ownership.

The descriptor is non-inheritable across exec. Raw fork while the owner holds the lock remains unsupported because Linux flock locks can be inherited with the open file description. The lock is advisory and only coordinates cooperating application processes; DuckDB's own file lock remains an independent guard. The design intentionally does not add leases, heartbeat/PID takeover, distributed locks, Quack or DuckLake.

The focused module contains 11 test methods for lock-before-connect contention, normal release, SIGKILL release/reacquisition and inode stability, close-on-exec, symlink and hard-link database aliases, symlink/non-regular/hardlinked sidecars, missing-parent behavior, failed DuckDB-open cleanup and repeat-acquisition refusal.

**Status: code and focused tests are committed; pinned-host validation is pending.** Run:

```bash
PYTHONDONTWRITEBYTECODE=1 \
"$HOME/.venvs/jolla-xauusd-research/bin/python" -B \
-m unittest discover \
-s research/tools/xauusd_market_data/tests \
-p test_duckdb_writer_lock.py \
-v
```

Then rerun the full suite. The 305/305 result predates this module; the expected total is 316 if the prior 305-test baseline is unchanged, assuming no concurrent changes. Do not claim process-lock acceptance until the actual pinned host confirms the subprocess tests. The helper is not yet used by an ingestion worker; production `research.duckdb` remains unauthorized.


### 16.8.26 Linux writer-lock pinned-host validation (2026-11-18)

The operator fast-forward-pulled branch commit `6d4fcb5`; the worktree was clean before testing. On the pinned research interpreter/runtime:

- `test_duckdb_writer_lock.py`: **11/11 passed in 1.448 seconds**.
- Complete `research/tools/xauusd_market_data/tests` suite: **316/316 passed in 14.796 seconds (OK)**.

The focused result covers lock contention before the read-write DuckDB open, normal connection/lock release, reacquisition of the same sidecar inode, kernel lock release after SIGKILL without deleting/replacing the sidecar, close-on-exec behavior, restrictive file mode and unsafe path rejection/cleanup cases. This is local operator evidence, not CI. It supersedes the pending implementation-validation status in §16.8.25.

**Lock helper accepted at focused host-test level.** The lock lifecycle is still not integrated into an ingestion worker because that worker does not yet exist. The lock is advisory, applies to cooperating writers only and does not replace DuckDB's native file lock. Do not claim arbitrary multi-process write safety.

The 316-test run does not close the broader P0 restart matrix: baseline, append, unchanged replay, partial-tail completion and explicit reconciliation must still be exercised across fresh processes/connections with persistent disposable DuckDB files. P1 throughput, peak RSS, Appender/transaction timing, database/WAL growth, restart cost, external-reader lifecycle and restore/rebuild remain unmeasured or unaccepted. Production `research.duckdb` remains prohibited.

**Next:** complete the broader persistent-file restart/reconciliation matrix on disposable databases, then measure the P1 operational envelope. Preserve the exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD real-source restriction. Synthetic fixtures remain software failure-injection inputs only; do not mutate the live collector, raw archive or SQLite catalogue.


### 16.8.27 Persistent process-restart/reconciliation matrix added; host run pending (2026-11-18)

New test: `research/tools/xauusd_market_data/tests/test_tick_archive_process_restarts.py` (four test methods). The harness launches a fresh Python subprocess for each operation against one persistent disposable DuckDB file. Each worker uses `locked_duckdb_connection()`, so the actual Linux sidecar is acquired before DuckDB opens and remains owned until the connection closes. The parent reconnects read-only only after each worker exits.

The matrix covers:

- first baseline, append of only the new suffix, process exit/reopen and unchanged-head NOOP with exact row-count/checkpoint comparison;
- incomplete final record DEFER with unchanged accepted checkpoint, followed by a later complete source append that admits the same pending logical ordinal;
- a persisted prefix-change quarantine, a safe later append still BLOCKED after restart, explicit reconciliation from the full observed history, old-epoch fact/provenance/value preservation, and idempotent reconciliation retry from a new process;
- isolation of two hourly source paths within one LIVE run and the same relative path in a second LIVE run.

All market-shaped rows are deterministic synthetic fixtures and are restricted to exact LIVE / HFMarketsKE-Live2 / XAUUSD identity. They are failure-injection data only. Every database, sidecar, manifest and archive object is scoped to a TemporaryDirectory.

**Pinned-host validation PASS (2026-11-18):** at test commit `c0945eb`, with a clean worktree before testing and the pinned research interpreter, the focused module passed **4/4 in 4.393 seconds** and the complete research suite passed **320/320 in 18.219 seconds (OK)**. This is operator-run local evidence, not CI. It supersedes the pending statement above. The clean-restart matrix complements rather than replaces the two SIGKILL crash cases.

**Review boundaries:** these tests exercise the admission/writer APIs under the lock context, not a production ingestion worker. They do not prove crash recovery at every instruction boundary, external reader concurrency, throughput, peak RSS, DB/WAL growth, restore/rebuild or production readiness. Do not create production `research.duckdb`.

### 16.8.28 Persistent process-restart/reconciliation matrix pinned-host PASS (2026-11-18)

At test commit `c0945eb`, the operator's pinned-host focused module passed **4/4 in 4.393 seconds**, followed by **320/320 full research tests in 18.219 seconds (OK)**. The checkout was clean before testing. This is local operator evidence, not CI.

The four test methods cover baseline → append → unchanged NOOP across separate processes; partial-tail DEFER and later completion at the same logical ordinal; quarantine → blocked later append → explicit full-history reconciliation into a new epoch with old facts/provenance retained and retry idempotence; and independent checkpoints/facts for multiple paths and runs. Each writer subprocess uses the real lock-before-connect context against the same persistent disposable database. Inspection occurs after the worker connection closes.

**P0 clean process-restart transitions accepted at the tested scope.** Existing SIGKILL-before-COMMIT and SIGKILL-after-COMMIT tests remain independent crash-window evidence. Neither this matrix nor the SIGKILL tests cover every possible crash point. There is still no production ingestion worker to integrate with the lock.

**Remaining P1 / operational acceptance:** measure phase timing and throughput, peak RSS, batch counts, transaction duration, DB/WAL growth and restart cost on disposable databases; exercise fresh-database restore/rebuild and prove exact fact/quality/checkpoint/provenance equivalence. External read-only reader lifecycle and actual-filesystem behavior also remain to be accepted. Production `research.duckdb` remains prohibited until those gates pass and receive separate review.


### 16.8.29 P1 operational profile instrumentation and restore/rebuild design (2026-11-18)

**Status: protocol reviewed; optional writer metrics are host-accepted (12/12 focused writer tests; 321/321 full suite). The manifest-bound profiler and synthetic harness are committed; pinned-host validation is pending. Real-source operational profile and restore/rebuild acceptance remain open.** The profiler remains an isolated research tool. All database writes target fresh disposable DuckDB files under an operator-selected temporary scratch directory. Production `research.duckdb` remains prohibited.

#### Source selection and two-stage authorization

The real-source profile must first produce a read-only source manifest from the SQLite catalogue, filtering exact `LIVE`, `HFMarketsKE-Live2` and safe `ticks_XAUUSD_*.csv` paths. Each source path is resolved through the current catalogue snapshot adapter, which reads SQLite with query-only access, closes the catalogue transaction, then verifies the immutable archive objects. The active collector and MT5 Common Files are outside the tool's dependency graph.

The dry-run manifest binds every sorted path to run ID, relative path, current head observation/object ID, decompressed SHA-256 and size, complete/observed record count, header fingerprint and line-terminator state. Its canonical digest is printed. Real profiling requires an explicit scope opt-in and the same expected manifest digest; a changed or unverified source set fails closed. The historical 14-object / 285,797-record audit is a comparison point only. Current values are discovered, reverified and reported, never hardcoded.

Synthetic fixture profiling must run first. It exercises the profiler and the same writer callback with disposable gzip fixtures and databases, but synthetic rows are never market data or coverage. Real data is profiled only after the operator has reviewed the source manifest. Three real repetitions each use a fresh database and temporary directory, with deterministic path order and no reuse between runs.

#### Writer instrumentation contract

The optional, default-disabled `TickArchiveWriteStats` collector is implemented in `tick_archive_writer.py`; no stats object means the normal writer behavior and result contract are unchanged. Stats are in-memory diagnostics only and are not persisted into source facts or admission tables. The implementation uses monotonic nanosecond timers. Its focused host test passed 12/12 in 1.938 seconds and the complete research suite passed 321/321 in 45.601 seconds (OK) at implementation commit `4ef890d`. The new metrics case verified compressed/decompressed bytes, logical counts, quality/fact batches `[2, 2, 1]`, maximum batch sizes, persisted quality/fact totals and exact persisted equivalence with an uninstrumented replay. This is operator-run local evidence, not CI.

The per-source stats object should expose:
- compressed archive size from the safely opened file descriptor;
- decompressed byte count and full logical observed/complete record counts from the existing hashing stream;
- writer streaming elapsed nanoseconds, covering decompression, strict logical CSV parsing, exact conversion, full/prefix hashing and in-loop Appender calls;
- quality Appender flush count, rows and maximum rows per batch, plus total flush elapsed nanoseconds;
- fact Appender flush count, rows and maximum rows per batch, plus total flush elapsed nanoseconds;
- persisted quality/fact range verification elapsed nanoseconds and verified ACCEPTED, DEGRADED, REJECTED and fact counts.

The two Appender timers are nested within the streaming elapsed timer, not independent additive phases. Do not claim parser-only or decompressor-only time from the current fused stream. The instrumentation must not alter batch boundaries, object-read order, transaction scope, quality classification, exact values or rollback behavior. It is opt-in so existing callers/tests can exercise the unchanged default path.

The profiler wrapper separately measures:
- `build_path_snapshot()` archive/catalogue preflight per path;
- full `apply_snapshot()` call/transaction through successful return after COMMIT;
- connection/schema setup, explicit CHECKPOINT, close, subprocess restart/reopen/verify, external sequential read-only handoff, export/import, independent rebuild and exact comparison.
The transaction timer includes the callback and COMMIT. It is not a COMMIT-only timer. Capture file sizes before checkpoint, after checkpoint and after close to distinguish database growth from WAL bytes and transient scratch/spill.

#### Host and repeat controls

- DuckDB client pinned to `2.0.0`; two worker threads; DuckDB `memory_limit='4GB'`; Appender maximum remains 4,096 occurrences.
- Enforce an 8 GiB Linux process peak-RSS abort ceiling. This is a resource guard with 16 GiB host headroom, not a product SLA or a claim about total system memory.
- Use the verified local ext4 home filesystem; report filesystem and mount. Do not use a network filesystem or the NTFS-backed workspace for this acceptance run.
- Use one writer process per database and the existing lock-before-connect helper. Keep external read-only work in a separate process only after writer close; no concurrent external reader/writer claim.
- Run three deterministic repetitions against distinct fresh database paths. Do not clear the kernel page cache; report run order and state that later repetitions may be warm-cache measurements.
- All databases, WALs, sidecars, spills, gzip fixtures, export trees and import/rebuild databases must live under temporary directories and be removed on success and failure. Results go to stdout only.

#### Storage, restart and restore/rebuild proof

After each path commit, capture database and WAL bytes. Run explicit CHECKPOINT, record both sizes again, close the owner process, and measure a fresh process's startup + lock + open + schema/state validation + close time. Then test a separate read-only process after writer exit; close it before reacquiring write ownership in another process.

For each full data set, export with DuckDB 2.0.0 `EXPORT DATABASE ... (FORMAT parquet)`, import into a new empty database, and independently rebuild a second empty database from the frozen source manifest through the same canonical source snapshot and transaction path. Compare exact ordered fact/quality data and all stable source lineage, epoch, control, checkpoint and admission-event semantics. Decimal values are compared exactly. Any volatile timestamp/surrogate identifier exception is explicitly field-listed; no other field may be omitted. Verify imported table schema and constraints with negative probes. Record export/import/rebuild/equivalence time independently.

#### Acceptance and known limits

The first P1 run establishes the typed writer's operational baseline; it does not inherit thresholds from the older 183,273-row parser experiment. No numerical throughput SLO is set until observed collection cadence, maximum acceptable backlog and recovery window are specified. Once those are documented, freeze a throughput/catch-up threshold before a separate confirmatory run.

P1 passes only if three fresh DB repetitions preserve exact source/ordinal and fact/quality accounting, satisfy the RSS guard, close/reopen cleanly, support sequential read-only handoff, clean every temporary artifact and pass both export/import and independent rebuild equivalence. A source-set or object verification failure aborts the whole profile.

Official behavior references: [DuckDB 2.0 Python Appender](https://duckdb.org/docs/2.0/clients/python/appender), [DuckDB concurrency](https://duckdb.org/docs/current/connect/concurrency), [DuckDB 2.0 CHECKPOINT](https://duckdb.org/docs/2.0/sql/statements/checkpoint), and [DuckDB 2.0 EXPORT/IMPORT](https://duckdb.org/docs/2.0/sql/statements/export). Appender flushes participate in the caller's explicit transaction; they do not commit it. DuckDB's supported process model is one read-write process or multiple read-only processes with no writer active.

### 16.8.30 P1 writer metrics pinned-host validation PASS (2026-11-18)

At commit `4ef890d`, the operator's pinned host passed `test_tick_archive_writer.py` **12/12 in 1.938 seconds**, then the complete research test directory **321/321 in 45.601 seconds (OK)**. The worktree was clean before and after the commands. The new metrics case checks exact compressed/decompressed bytes, five logical/complete/appended occurrences, two-row Appender batches `[2, 2, 1]` for both quality and facts, row totals/maxima, persisted ACCEPTED/DEGRADED/REJECTED/fact totals and timing fields. A second database receives an identical uninstrumented replay; occurrence-quality rows, typed fact rows and stable checkpoint fields compare exactly.

This accepts optional writer statistics at the tested callback level. It is local operator evidence, not CI, and does not measure catalogue preflight, full transaction throughput, process RSS, WAL/checkpoint growth, source-manifest completeness, process restart, external reader handoff or restore/rebuild. Those remain P1 open. Production `research.duckdb` remains prohibited.


### 16.8.31 Manifest-bound P1 operational profiler implemented; synthetic host validation pending (2026-11-18)

The new tool is `research/tools/xauusd_market_data/profile_tick_archive_writer.py`, with six focused tests in `tests/test_profile_tick_archive_writer.py`. It has separate synthetic self-test, read-only manifest dry-run and explicitly authorized real-source profile modes.

The synthetic self-test creates its own catalogue/archive fixtures in a temporary directory. It exercises the canonical source snapshot adapter, admission state machine, typed writer, writer close/reopen, a separate read-only process after writer close, writer reacquisition after reader exit, DuckDB Parquet export/import, independent source-driven rebuild and exact ordered database equivalence. It also hashes the synthetic SQLite catalogue and gzip source before/after and verifies both remain unchanged and every temporary artifact is removed.

Real-source dry-run enumerates only exact LIVE / HFMarketsKE-Live2 tick path heads and verifies their complete observation history and immutable archive objects. A canonical manifest SHA-256 is emitted. Real writes require explicit `--allow-real-hfm-live-xauusd` and a separately reviewed matching `--expected-manifest-sha256`. The tool requires an existing local ext4 scratch root and rejects paths inside the raw archive, SQLite catalogue directory or repository. Incomplete-tail heads fail closed. Other source families, including XAUUSD bars, are ignored rather than pulled into this tick-only profile. The source-head set is checked before and after each repetition, and the complete verified manifest is recalculated after the final repetition; any digest change aborts the run.

The profiler creates three distinct fresh disposable databases, uses the pinned DuckDB 2.0.0 runtime with two threads and 4 GiB memory limit, checks an 8 GiB process RSS ceiling in parent and subprocesses, reports separate writer-stream/transaction/preflight denominators, Appender batch metrics, DB/WAL before/after CHECKPOINT and process restart. It performs no page-cache manipulation and reports warm-cache limitations.

Restore validation compares schemas, full constraint metadata, every ordered fact/quality row and stable epoch/control/checkpoint/admission semantics across original, imported and independently rebuilt databases. It compares Decimal values as exact DuckDB values and tests quality PK/CHECK plus fact FK/CHECK constraints using rolled-back negative probes. DuckDB 2.0 export/import is version-pinned and imports into a new empty database.

**Status: code committed, not host-accepted.** The real `--profile` mode itself runs and requires the full synthetic end-to-end gate before any real-source DB repetition. The profiler rechecks the complete catalogue tick-head set before/after each repetition and performs a full final archive/catalogue manifest revalidation. Run the six-method focused module and standalone CLI self-test, then inspect a real-source dry-run manifest. The actual source profile, recovery SLO and P1 operational acceptance remain open. Production `research.duckdb` remains prohibited.


### 16.8.32 Real-source P1 baseline profile completed; SLO remains open (2026-11-18)

The pre-profile host checks also passed: six focused profiler tests **6/6 in 3.806 seconds**; standalone synthetic `--self-test` with 31 synthetic complete records, zero market observations and temporary-root removal; and the complete research suite **327/327 in 50.457 seconds (OK)**. The worktree was clean after testing. Operator-run local evidence, not CI.

The operator ran `profile_tick_archive_writer.py --profile` at base commit `22be159623c9f1288ea32283890e823a004414de` using the reviewed manifest digest `06cabedc3acdb9dbda13288faeabe4954c4d7ace092d77f0559c2cf9e9ccc0b9`. The command returned `P1_PROFILE_COMPLETED_NOT_YET_SLO_ACCEPTED` after all three fresh disposable-database repetitions. This is local pinned-host evidence, not CI.

- **Exact input:** HFM / LIVE / HFMarketsKE-Live2 / XAUUSD; 14 verified source paths; 285,797 complete logical records. The full catalogue/archive manifest was recomputed after the repetitions and matched the approved digest.
- **Persisted accounting per repetition:** 285,797 `tick_facts` and 285,797 `tick_occurrence_quality`; 14 source admission events, path checkpoints, path controls and source epochs. The source-head set was checked before and after every repetition.
- **Quality dispositions:** 276,733 ACCEPTED, 9,064 DEGRADED and zero REJECTED occurrences, summed from per-path counters. Degraded occurrences remain represented and flagged; total typed-fact rows must not be described as all clean/accepted observations.
- **Coverage limitation:** the selected paths comprise one 2026-11-13 23:00 file and 13 hourly files for 2026-11-16 11:00–23:00. This is not continuous market history across the missing interval.
- **Host:** Python 3.14.4; DuckDB 2.0.0; Linux x86_64 kernel 7.0.0-43-generic; eight logical CPUs; two DuckDB threads; 4 GiB DuckDB memory limit; ext4 scratch (reported mount point `/`). Reported process peak RSS was 682,151,936 bytes against an 8 GiB abort ceiling. Page cache was not cleared; do not describe the run as cold-cache.
- **Synthetic gate:** passed inside the real-profile invocation; synthetic-only, zero market observations, temporary fixture root removed.
- **Lifecycle/restore:** writer reopen, a separate read-only process after writer close and writer reacquisition all completed. DuckDB export (six Parquet files), fresh import and independent source-driven rebuild completed. Exact ordered data/count comparison covered both 285,797-row fact/quality tables and all four 14-row source state tables. Decimal values were compared exactly. Only the named volatile timestamp fields were excluded; imported constraint definitions matched and all four targeted negative constraint probes were rejected/rolled back.
- **Safety:** catalogue and archive were read-only; the active collector/runtime was untouched; all writable databases and exports were temporary; no production `research.duckdb` was created. Temporary-directory contexts completed successfully. The real-profile summary exposes a pre-cleanup scratch byte count but no separate cleanup boolean per repetition.

**Interpretation:** the exact-source baseline and its tested process/restore lifecycle completed; the result is intentionally not SLO-accepted. The OS page cache was left alone, so later repetitions may be warm. There is no numeric throughput threshold in the profile result. Establish actual source-path collection cadence, worst-case backlog and recovery-window requirements; calculate and freeze a target with headroom; then perform a distinct confirmatory profile on a reviewed manifest. This does not validate raw catalogue/archive disaster recovery, a production ingestion worker or any source family other than immutable XAUUSD ticks. Production `research.duckdb` remains blocked pending that gate and separate review.


### 16.8.33 Collector cadence and recovery-capacity audit design (2026-11-18)

**Design only; operator-run measurements pending.** The next read-only audit uses existing immutable HFM / LIVE / HFMarketsKE-Live2 / XAUUSD source objects. It must not attach or alter an EA, touch active MT5 Common Files, mutate the SQLite catalogue/archive, create normalized research.duckdb or invent a throughput SLO.

Three operational cadences must remain separate:
- MT5 collection: v1.05 defaults to a 500 ms EventSetMillisecondTimer, first-run 15-minute CopyTicks lookback and 20,000 requested ticks per poll (100–10,000 ms and 100–100,000 rows are accepted input bounds). Actual intervals come from monotonic poll start times, not the configured timer value.
- Raw archiving: ingest.py is an operator-invoked CLI, with a three-second default settle check. It snapshots stable appendable files as immutable gzip revisions; no automated watcher/scheduler exists in the repository. Hourly tick filenames partition by broker-server event time, not a timed archive job.
- Normalized writing: P1's ~2.7–2.9k rows/s transaction baseline measures disposable replay throughput, not live input cadence or data freshness. No production ingestion worker or fact store exists.

The collector's tick_poll_metrics.csv captures each recorded CopyTicks attempt, monotonic start/end, API-call duration, return count, requested count, fresh rows_persisted, cursor boundary/cap state and outcome. Returned count can include inclusive cursor overlap; only rows_persisted is new persisted volume. duration_us is not full OnTimer duration. Metric rows can be absent after cursor_stalled, on early SymbolInfoTick failure, or on a metrics file write error. The audit therefore reports poll-sequence gaps and, for STOPPED runs, compares manifest.poll_count with the final recorded metric sequence. It separates startup cursor_initialized_before=false lookback from steady-state polling and identifies cap-continuation separately from cap-no-progress pause.

The planned audit verifies source histories and immutable gzip identities read-only, cross-checks archived manifest tuple/settings and exact single-symbol identity, strictly parses metrics and tick CSV logical records, compares poll rows_persisted to tick rows for complete STOPPED captures, and reports per-run poll interval/duration distributions, missing metric ranges, outcomes, batch caps, event-time burst volumes over 1s/1m/5m/15m/60m windows, path coverage and exact partial/complete status. RUNNING sources remain partial. Output is stdout-only JSON; no artifacts are created.

**Adversarial review:** configured timer is not actual cadence; MQL5 timer events are not queued while an event is pending/being processed; CopyTicks duration is not full handler duration; returned rows are not persisted rows; startup lookback is not steady-state; a progressing cap is not loss; a terminal pause invalidates later cadence inference; and a RUNNING snapshot or missing hourly path is not continuity. Do not change the collector, add a scheduler, create a service or make a new LIVE capture just to manufacture a throughput number.

For a declared backlog outage D, conservative sustained input rate λ, recovery window R and explicit headroom multiplier H, the writer-capacity floor is μ >= H × λ × (1 + D/R). This sizes backlog recovery while accounting for continuing arrivals. Do not select any of those values until the audit coverage and the system's intended archive/normalizer schedule are known. The current archive CLI is manual, so define archive freshness separately from normalized writer capacity. Production research.duckdb remains prohibited.


### 16.8.34 Read-only collector cadence audit host validation PASS (2026-11-19)

Tool: research/tools/xauusd_market_data/audit_collector_cadence.py; seventeen focused tests: tests/test_audit_collector_cadence.py. It targets HFM / LIVE / HFMarketsKE-Live2 / configured_symbols=XAUUSD runs using the supported v1.05 and v1.06 contracts. Other symbol scopes are excluded. Missing, corrupt or ambiguous source evidence for a matching run blocks that run.

The audit requires manifest.csv, events.csv, tick_poll_metrics.csv and all ticks_XAUUSD_YYYYMMDD_HH.csv paths. It verifies every observation revision, deterministic source-object IDs, FIRST_SEEN/APPEND_ONLY byte-prefix history, gzip EOF/CRC, decompressed size, SHA-256, mandatory stored header fingerprint and logical record count. The poll-metrics, tick and event files must match exact ordered v1.05 schemas. The manifest status history and SQLite run_status must agree: STARTING → RUNNING, then STOPPED for a stopped run. A stopped run must also have exactly one COLLECTOR_STOPPED event at final manifest.poll_count.

It measures monotonic poll intervals, identifies missing poll-sequence prefixes/interior gaps and STOPPED tail callbacks, separates initial cursor lookback, reports CopyTicks duration, cap/error/pause outcomes, and derives event-time bursts. It reconciles rows_persisted with tick rows both globally and per batch_sequence and checks tick sequence continuity. TIMER_LAG events are reported separately, not assumed to be tick loss. Tick API/cursor/boundary/persistence quality events make a run ineligible for the clean SLO sample.

RUNNING captures are partial. A STOPPED run is SLO-eligible only with exact v1.05 headers, correct manifest/catalogue lifecycle, initial uninitialized cursor, contiguous poll and tick sequences from 1, resolved terminal poll outcome, a matching COLLECTOR_STOPPED event, exact total/per-batch row reconciliation, no tick quality events or degraded rows, and fully verified source histories.

All reads are SQLite mode=ro/query-only and immutable archive reads. The tool emits JSON to stdout only; it does not touch MT5/Common Files, mutate catalogue/archive objects, create a database or persist output. At branch HEAD `4d06101`, the focused suite passed 22/22 and the full research suite passed 349/349 (OK) on the pinned host. These are operator-run results, not CI. The first archive review is recorded in §16.8.36; no numeric SLO is accepted.

### 16.8.35 Tick-boundary diagnostic and collector v1.06 lifecycle

The independent Script `research/tools/mt5/diagnostics/JollaTickBoundaryDiagnostic.mq5` performs two bounded reads at an operator-supplied, millisecond cursor: a capped `CopyTicks()` sample starting at that cursor and an inclusive `CopyTicksRange()` request around it. The expected cursor tick signature is supplied from the immutable archived tick row, and signature generation matches the collector's exact ordered fields and decimal formatting. Each call logs connection state before/after, return count, array size, last error, elapsed monotonic microseconds, first/last millisecond timestamps and all returned signatures. The Script is terminal-log-only and has no collector-state, file, Market Watch or trading APIs. The MT5 terminal may still synchronize/download history as a consequence of the read; it is not a zero-cost observation.

Collector 1.06 adds per-symbol `tick_stream_status` and a transition sequence to SymbolState. Values are `INITIALIZING`, `ACTIVE`, retryable `RETRYING_*`, and terminal `STALLED_*` states. Terminal stall causes are persistence failure, non-zero CopyTicks error with returned rows, unverifiable boundary/order, or a capped batch with no cursor progress. The existing `cursor_stalled` guard remains terminal for that run; the new state reporting is not an automatic recovery policy. A one-time status transition emits `TICK_STREAM_STATUS`, appends a unique `tick_stream_state_<symbol>_<n>` manifest entry, and appears in per-symbol heartbeat output. On deinitialization, per-symbol final status and the cursor-stalled flag are appended. Process/run status remains separate from per-symbol tick-stream status, so a RUNNING EA can accurately report a STALLED XAUUSD stream while other scheduled work continues.

The read-only cadence audit accepts v1.05 and v1.06, with unchanged metrics, tick and events CSV header contracts. For v1.05, the audit labels tick state as derived from legacy terminal pause events. For v1.06, transition events must start at INITIALIZING, form a continuous state chain and match the uniquely sequenced manifest history; STOPPED runs also require final status and cursor-stalled fields to agree. A status-transition event alone is not a tick-quality failure; the paired terminal pause/error/persistence event remains the quality evidence and SLO disqualifier.

**Operator interruption interpretation:** the November 16–17 run contains 44 matched TERMINAL_DISCONNECTED/TERMINAL_RECONNECTED pairs (1–55 s by whole-second event timestamps; median 4 s). The operator reports intermittent internet loss and power blackouts during the capture. This is corroborating environmental context, not a per-event attribution. The same capture's three long CopyTicks calls immediately precede TIMER_LAG measurements of 13.055 s, 8.933 s and 16.412 s; the API calls lasted 12.697 s, 8.932 s and 16.401 s respectively. Two of those later calls followed reconnect events. Keep temporal association distinct from causality.

The final overlap mismatch retains two rows as UNVERIFIED and keeps the last verified cursor at 1794873072838 ms. The historical RUNNING snapshot remains incomplete and SLO-ineligible despite exact 281,359-row aggregate/per-batch reconciliation. The first malformed events.csv run remains immutable; the binary CSV serializer migration is later than that capture. No throughput SLO or automatic cursor repair is authorized.

**Validation status as of 2026-11-19:** the implementation and regression tests are committed, but this new change set has not yet been run on the pinned Ubuntu host. The new MQL5 Script and collector v1.06 have not been compiled in MetaEditor or executed in MT5. The repository change does not alter the already-attached terminal instance or historical archive. Do not treat the source-contract checks as compile/runtime evidence; keep the current historical capture SLO-ineligible and the throughput SLO unset.

### 16.8.36 First host-validated cadence audit: blocked and partial archive evidence (2026-11-19)

The pinned-host Python validation at branch HEAD `4d06101` passed **22/22** cadence-audit tests and **349/349** full research tests. The operator then ran the read-only audit against the existing archive for exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD. It found two candidates: one audited and one blocked; no candidates were excluded. Top-level status is `READ_ONLY_CADENCE_AUDIT_BLOCKED`.

The audited candidate `LIVE|HFMarketsKE-Live2|20261116_125554_93567973` is a v1.05 `RUNNING_PARTIAL` capture. It contains 85,776 contiguous poll metric records over 42,924.400 seconds, with no poll-sequence gaps. The 500 ms timer's measured interval quantiles are p50 500.002 ms, p90 501.052 ms, p95 501.440 ms, p99 502.529 ms and max 16,411.892 ms. The strict-greater-than-500-ms count is 42,945; because the median is only 0.002 ms above the configured period, that count is not a count of meaningful delays. CopyTicks duration max is 16,401.280 ms; three long calls align with TIMER_LAG events. There were zero API-error and cap-hit polls.

Thirteen tick paths contain 281,359 rows and reconcile exactly to poll-metric totals with no per-batch mismatch. Tick sequences show no gaps. Boundary counts are 4,624 INITIAL_WINDOW, 276,733 VERIFIED and 2 UNVERIFIED. The last two rows remain untrusted; the final state is STALLED_UNVERIFIED. The manifest has no verified stop event/final poll count, and row reconciliation is PARTIAL_NOT_ASSERTED. The run is not SLO-evidence eligible. Observed event-time window maxima range from 21 ticks in 1 s to 42,898 ticks in 60 min (11.9161 ticks/s over that window); the 15-minute maximum is 13.7922 ticks/s. These observations are not a clean sustained-arrival envelope.

The other candidate `LIVE|HFMarketsKE-Live2|20261116_125446_93500228` is blocked because `events.csv` logical record 3 is malformed. Preserve the immutable archive object; do not repair or reserialize it. The top-level BLOCKED status means the candidate population is not fully auditable, even though one candidate yielded useful partial measurements.

No numeric `lambda`, outage `D`, recovery window `R`, headroom `H` or normalized throughput target `mu` is selected. Raw-archive scan/freshness remains separate because the archive CLI is operator-invoked. **Historical next gate, superseded by §16.8.37:** at the time of this first audit, v1.06 MetaEditor/runtime validation was still pending. The operator has since compiled v1.06 and observed it actively collecting HFM LIVE XAUUSD. Do not start a separate DEMO market-data corpus or interrupt the current LIVE collection for this research milestone. The independent boundary diagnostic remains a separate optional read and must only be considered in a quiet LIVE window because its queries may trigger history synchronization. Do not alter the active collector or historical archive. Production `research.duckdb` remains prohibited.

### 16.8.37 Product-owner scope correction and architecture challenge (2026-11-19)

**Current source authority:** HFM / LIVE / HFMarketsKE-Live2 / exact `XAUUSD` only. No other instrument or environment market-data dataset is authorized. In particular, no 247-labelled instrument may be collected, archived as product research input, normalized, used as an engineering corpus, used to validate analysis calculations, compared with XAUUSD or included in any report. Synthetic fixtures are the sole non-market input allowed for deterministic software tests and failure injection. Historical broker-inventory text elsewhere in this document is preserved as audit history only; it does not authorize an additional data lane.

#### Product responsibilities

1. **Collection plane:** the existing read-only MT5 collector and snapshot exporter produce observations. The current HFM LIVE collector remains running and is not to be detached, restarted, reconfigured or patched for opportunistic work.
2. **Raw evidence plane:** immutable source bytes and a SQLite catalogue preserve source/run/path/revision identity and quality findings. Active files are not treated as closed immutable inputs.
3. **Normalization plane:** a future serialized worker verifies stable archived objects, strict logical records and source-family contracts, then atomically commits facts, occurrence quality, admission events and checkpoints to DuckDB. Existing tick-writer/admission components are building blocks, not this integrated worker.
4. **Analysis plane:** a pure deterministic library computes versioned descriptive measurements. It must be testable independently of MT5, archive access and DuckDB I/O.
5. **Research-output plane:** reports and frozen datasets identify exact source revisions, formula versions, units, time basis, valid/excluded counts, degraded intervals and coverage denominators.
6. **Market-intelligence plane:** price-action/regime research and Qwen shadow evaluation come after trustworthy descriptive measurements. Neither has broker-command authority.

#### Architecture challenge

- Do not require a production DuckDB database before the mathematical analysis functions can be developed. Synthetic fixtures can verify formulas and failure behavior, but cannot support market conclusions.
- Avoid seven duplicated pipelines. Share source-quality, time-window, session and reporting primitives; keep each metric's formula and eligibility contract explicit.
- Keep event time, broker-server time, poll receive time, local capture time and any derived UTC mapping separate. Store uncertainty rather than inventing a clock correction.
- Distinguish a market closure or quiet interval from missing quotes, stale quotes, poll gaps, CopyTicks errors, cursor uncertainty and collector outages.
- Preserve observation identity. Do not collapse same-millisecond ticks or identical-looking source occurrences; do not use physical CSV line numbers as logical record identity.
- Scale through streaming decompression, strict parsing, bounded batches, incremental algorithms and one serialized writer. Add parallelism, indexes, queues or permanent columnar mirrors only when measured workloads justify them.
- Keep collection cadence, raw archive freshness and normalized-ingestion recovery capacity as separate service objectives. Do not assign numeric SLOs until HFM LIVE measurements and explicit outage/recovery/headroom requirements exist.
- Treat data quality as metric-specific eligibility, not a single global valid/invalid flag. A retained raw row can be ineligible for one calculation while remaining important evidence for another.

#### Implementation sequence

Pure analysis functions and synthetic regression fixtures may be developed immediately, in parallel with the unchanged LIVE collection and the separate archive/recovery work. Production fact ingestion and LIVE reports remain gated by source-family contracts, source provenance, recovery acceptance and metric-specific coverage. The production database is not created merely to make the project look further along.

### 16.8.38 Initial pure analysis layer committed; validation and scale gates remain open (2026-11-19)

The initial pure module is `research/tools/xauusd_market_data/market_analysis.py`; its deterministic regression suite is `tests/test_market_analysis.py`. Seven calculation entry points exist for tick frequency, spread distributions, quote inter-arrival gaps, realized log volatility, caller-defined session windows, bar integrity and clock consistency. The module has no MT5, filesystem, SQLite or DuckDB I/O and is separated from archive parsing and normalized ingestion.

Every input observation, verified interval, session window and expected-bar slot requires an explicit collector `run_id`; no implicit synthetic identity is permitted. Spread and quote-gap samples are restricted to verified intervals, with outside-coverage observations counted separately. Quote-gap v1 measures quote-update inter-arrival only; stale-age and poll-cadence-gap metrics remain open. Volatility v1 is unannualized tick-update log-return volatility, not a horizon-resampled range suite. Bar integrity distinguishes absent completed slots from observed-but-unusable slots. Every result carries a formula version, source-set fingerprint, collector run ID, time basis, input/eligible/excluded counts and separate degraded/rejected counts. Mixed collector runs are rejected. The source-object plus logical-record occurrence references for each contributing observation are not yet emitted; the future source adapter/report layer must bind results to exact admitted row lineage. Verified intervals define time coverage and are never crossed for gap/volatility calculations. MQL5 Bid/Ask/Last update flags define quote/last samples. Bar expected slots are supplied by a separately verified calendar; forming bars do not satisfy completed slots. Clock values remain raw naive source clocks and server-minus-GMT is labelled an estimate, not UTC proof.

The module currently materializes observations for source-order validation and exact distribution calculation. It is an initial calculation implementation, not a demonstrated million-record production engine. The first focused pinned-host run executed 23 synthetic analysis tests: 21 passed and two test-harness expectation defects were identified. The corrected focused rerun and full suite passed: 23/23 and 372/372, respectively, on the pinned host (operator-run, not CI). Memory/throughput profiling, CLI/report interfaces, complete source-family adapters, production worker integration and the production DuckDB remain open. Do not create a production store or report LIVE market conclusions from synthetic tests.

Next: run the focused and full pinned-host test suites; correct failures; benchmark memory/runtime with deterministic synthetic fixtures only; then design a bounded streaming/normalized-input adapter for admitted HFM LIVE XAUUSD sources. Collection remains independent and the running LIVE collector must not be interrupted.


### 16.8.39 First focused analysis-test run (2026-11-19)

The operator's first pinned-host run executed 23 synthetic analysis tests: 21 passed, one errored and one failed. Both findings are test-contract errors rather than calculation defects. The aware-datetime test creates its invalid DTO outside the `assertRaises` block even though `ClockObservation.__post_init__` correctly rejects timezone-aware values immediately. The local-clock fixture uses 13:00 local and 10:00 GMT, so its local-minus-GMT median is 10,800,000 ms; the 3,600,000 ms expectation is inconsistent with the fixture. Correct the two tests only. Keep production analysis logic unchanged, rerun the focused suite and then the complete research suite. No LIVE observations, archive objects, database or collector runtime are involved in this test correction.


### 16.8.40 Analysis test gate passed; scalability baseline required next (2026-11-19)

At branch HEAD 3c41492, the operator's corrected focused suite passed **23/23** and the complete research suite passed **372/372 in 26.832 seconds**. The full count includes the focused module. This is host-run regression evidence, not CI. All new market-analysis tests use deterministic synthetic fixtures; no HFM observations were used and no LIVE collector, raw archive, SQLite catalogue or DuckDB database was read or changed by these test runs.

The initial disposable synthetic scale profiler is now committed; the next task is to run its focused tests and then establish host baselines, not source ingestion. The existing API is in-memory and code inspection shows multiple full-input and working-set structures: validation materializes ticks/bars/clocks; intervals are sorted/merged; exact distributions retain samples and perform sorting; quote gaps and volatility group observations by verified interval; session analysis rescans all ticks for each non-overlapping window; bar integrity holds expected-slot and grouped identity structures. The repeated sort inside exact nearest-rank distribution calculation is a candidate optimization. These observations identify profiling targets only; do not presume which dominates runtime or memory.

The profiling design must isolate each of the seven entry points in a fresh process; use synthetic inputs at 10k and 100k before 1m; record input/base memory, function wall time and peak RSS; repeat each case in three fresh processes; and keep artifacts out of the repository. Use workload mixes that exercise quality flags, verified-interval patterns, quote density, session count and bar anomaly classes. Verify exact result parity against reference cases. Any optimization must preserve formula version, source/run fingerprint, source run identity, time basis, interval clipping, denominator and degraded/rejected accounting. Exact median/nearest-rank percentile behavior must not be silently replaced by approximate sketches.

After the baseline, select only demonstrated bottlenecks and design a bounded adapter that preserves source-object/logical-record occurrence lineage. Do not create production research.duckdb or a production ingestion worker until source-family, transaction/replay, recovery and restore/rebuild gates are independently accepted. Do not touch the active collector or use any other instrument/environment dataset. No numeric throughput or freshness SLO is accepted by this test result.


### 16.8.41 Synthetic analysis profiler implemented; validation pending (2026-11-19)

The initial harness is research/tools/xauusd_market_data/profile_market_analysis.py; its eight synthetic regression tests are tests/test_profile_market_analysis.py. It prepares one metric workload per fresh child process, keeps input preparation outside the measured function timer, and reports input RSS, process peak RSS, incremental process high-water growth, runtime and deterministic result digest. Process peak RSS includes the prepared input, so it is an upper-envelope process measurement, not a pure measurement of analyzer allocation. No third-party dependency or persistent output artifact is required. Default sizes are 10k and 100k; the 1m run is a deliberate next step after inspecting memory headroom; larger runs require explicit authorization on the command line.

First run the focused profiler test file. Only after that passes, execute the default three-repeat 10k/100k baseline. Inspect each function separately, compare output digests and review memory before increasing counts. The workload includes quote flag/quality variation, disjoint verified intervals, multiple session windows and multiple bar-integrity anomaly types. Host tests and profiling have not yet been executed; there are no accepted profiler numbers. This remains synthetic software characterization, not a broker input benchmark or SLO. Keep the active HFM LIVE collector untouched and do not create production research.duckdb.


### 16.8.42 Synthetic profiler host findings and resource-accounting repair (2026-11-19)

The operator's first host run passed the focused synthetic profiler module (**8/8**) and completed three-repeat 10k/100k profiles for all seven pure analysis functions with stable result digests. This did not use broker data and is not a market-performance result. The pre-repair RSS figures are provisional.

A warning-visible full-suite rerun exposed **22 unclosed SQLite test-fixture connections**: 16 context-manager sites in `test_catalogue_snapshot.py`, five in `test_header_fingerprint_backfill.py`, and one in `test_profile_tick_archive_writer.py`. Python's SQLite connection context manager handles transaction commit/rollback but does not close the connection. The warning's apparent location in `profile_market_analysis.py` was unrelated to the connection allocation.

The same run exposed an independent mismatch between a sampled Linux `VmRSS` and `ru_maxrss`: input RSS was 212,624 KiB while the reported peak was 211,916 KiB. The correction uses a consistent maximum of the initial current-RSS and process-high-water measurements as the baseline, then takes the maximum of the baseline, ending high-water and ending current-RSS samples as peak. The original invariant remains; a synthetic regression test covers the lagging high-water case.

The repair is committed at `b0ffda3298ad36441b664c0561fffba62681bd5c`. It changes only the analysis profiler's RSS accounting and test-fixture connection lifetimes. **Post-fix pinned-host acceptance remains pending:** rerun the four focused modules with ResourceWarnings promoted to errors, then the full research suite, then the 10k/100k synthetic profile. Do not accept the profiler or increase to 1m until those results pass and memory headroom is reviewed. No collector, raw archive, production catalogue, production DuckDB or market observations were read or modified by this repair.


### 16.8.43 Post-repair synthetic profile and final SQLite fixture correction (2026-11-19)

The operator's post-repair full research suite ran **381 tests and passed all assertions** in 486.799 seconds with Python 3.14, -B, -W always::ResourceWarning and -X tracemalloc=25. It was not warning-clean: allocation tracing identified one remaining unclosed connection in test_archive_catalogue.py, opened by connect_catalogue() in test_interrupted_publication_before_rename. The test passed an inline connection into archive_published_snapshot() and did not close it when the deliberately injected CatalogueCrash propagated. The recovery connection later in the test was already closed.

The fixture now retains the first connection in a local variable and closes it in finally. The correction is committed at a3c852d7f8a87f34c9b7089593f21aa59990bad8. No production connection ownership, archive transaction, crash point, immutable object or collector behaviour changed. The warning-visible rerun subsequently passed 49/49 archive tests and 381/381 complete research tests in 22.747 seconds with no ResourceWarnings (§16.8.44).

The post-repair profiler completed all seven functions at 10k and 100k observations, three fresh-process repetitions per case, with stable digests. At 100k, median wall times and maximum observed process peak RSS were:

| Function | Median wall time | Maximum peak RSS |
|---|---:|---:|
| tick frequency | 0.083766 s | 88,676 KiB |
| spread distribution | 0.180846 s | 100,780 KiB |
| quote gaps | 0.238963 s | 101,652 KiB |
| volatility | 1.182953 s | 123,052 KiB |
| sessions | 0.200847 s | 94,208 KiB |
| bar integrity | 0.324050 s | 163,992 KiB |
| clock consistency | 0.558070 s | 85,720 KiB |

The maximum observed peak at 10k was 38,100 KiB. Process peak includes the prepared DTO inputs. These runs are synthetic-only; they are not archive/CSV/DuckDB ingestion benchmarks, HFM market measurements, or evidence for a throughput SLO. The analysis API still materializes its inputs, exact row-occurrence lineage is not yet integrated into the public report path, and real-source ingestion/streaming scale remains unaccepted; the in-memory API's seven-function 1m synthetic profile is now recorded in §16.8.46. After warning-free test confirmation, review current available memory before selected 1m profiles. Do not optimize formulas or add a production adapter from these measurements alone.

### 16.8.44 Final warning-visible host acceptance (2026-11-19)

The operator fast-forwarded to remote branch HEAD `ca770ef156f918937060119962dce6d4568c8ecb` and reran the repaired test module and full suite on the pinned Ubuntu/Python 3.14 host with bytecode disabled and `-W always::ResourceWarning`.

The archive catalogue test module passed **49/49 in 0.371 seconds**. The complete `test_*.py` research suite passed **381/381 in 22.747 seconds**. Neither command emitted a ResourceWarning. The test that previously leaked its first connection now passes with the connection explicitly closed in `finally`.

The suite also prints an `ERROR run=...` diagnostic for the intentionally malformed `broken-live-run/manifest.csv` fixture. This is expected negative-path output: `test_selected_dry_run_manifest_error_returns_nonzero` supplies invalid UTF-8 bytes, asserts a nonzero dry-run result and verifies that no archive is created. It is not an unittest error; the suite concludes with `OK`.

This establishes a warning-clean research unit suite at the tested scope on the operator host; it is not CI evidence. It does not accept one-million-record scale, streaming source adapters, source-object/logical-record lineage, production worker/normalized DuckDB integration, a descriptive HFM LIVE report or a throughput/freshness SLO. The 10k/100k profile remains synthetic-only and includes prepared input in process RSS. Review available host memory before selected 1m profiles. No active collector, MT5 process, mutable Common Files, raw archive or production catalogue was touched.


### 16.8.45 First one-million-slot synthetic bar-integrity profile (2026-11-19)

The operator profiled `bar_integrity` with one million expected M1 slots, three repetitions in separate child processes. All repetitions completed and returned the same digest (`faa86fc78bc635353aa064e66659077f5a2331b47b326be6d6c568f3a4f1c0d9`). Each processed 998,002 synthetic bar DTO rows; the fixture injects missing expected slots and duplicate/conflicting/invalid observations, so the net row-count difference must not be described as the count of missing bars.

Median wall time was **3.496088 s**. Maximum observed input RSS was **947,588 KiB**; maximum process peak RSS was **1,320,540 KiB (~1.26 GiB)**; maximum peak increment was **372,968 KiB (~364 MiB)**. The operator's pre-run host snapshot showed 7.6 GiB available RAM and 1 MiB used swap out of 4 GiB. The three child workers were sequential and all completed successfully.

This establishes the one-million-slot synthetic bar-integrity case only. The other six functions subsequently completed their 1m runs; see §16.8.46. All seven runs were sequential. Inputs are materialized DTOs and process RSS includes their preparation. This is not a source-parser/archive/database ingest benchmark, live HFM market statistic, production throughput measurement or SLO. Full seven-function 1m acceptance, streaming source adapters, exact source-object/logical-row lineage and production integration remain open.


### 16.8.46 Seven-function one-million-record synthetic profile completed (2026-11-19)

All seven pure analysis entry points completed at the 1m workload size, each in three separate fresh child processes: **21/21 workers completed**. Every function's three result SHA-256 digests matched. The 1m runs were sequential, not concurrent. Each child independently constructed deterministic synthetic DTOs before timing the analysis call.

| Function | Actual input rows | Median wall time | Maximum input RSS | Maximum peak RSS | Maximum peak increment | Stable result SHA-256 |
|---|---:|---:|---:|---:|---:|---|
| tick frequency | 1,000,000 | 0.905193 s | 631,052 KiB | 654,412 KiB | 23,360 KiB | `c96582f0733727a9ed63eb9cce2302eae77996b3f794f29830109323a30b3d26` |
| spread distribution | 1,000,000 | 1.900715 s | 631,068 KiB | 774,884 KiB | 143,820 KiB | `6c9ef4d847c6c6b344b2c2b03c27084ae2dfd869030b87b204ccf015ec3fc7c9` |
| quote gaps | 1,000,000 | 2.484198 s | 631,056 KiB | 790,744 KiB | 159,764 KiB | `5c61b06d3023702eaeea144f133d0c41ac3d38a0b219d1478760dff0d2f6dfc4` |
| volatility | 1,000,000 | 11.675421 s | 631,084 KiB | 1,006,268 KiB | 375,204 KiB | `501968f0cfd4ba1cd43ff984799705dff4fef0cec696273612589c99fae12616` |
| sessions | 1,000,000 | 2.098914 s | 631,092 KiB | 707,492 KiB | 76,448 KiB | `2abd5668103829c136bbc39ac0c8fdabd8e71fa7fd61a5bbf02ccaa58cec401e` |
| bar integrity | 998,002 bar DTO rows / 1,000,000 expected slots | 3.496088 s | 947,588 KiB | 1,320,540 KiB | 372,968 KiB | `faa86fc78bc635353aa064e66659077f5a2331b47b326be6d6c568f3a4f1c0d9` |
| clock consistency | 1,000,000 | 6.964909 s | 394,584 KiB | 630,956 KiB | 236,388 KiB | `13213998fa37f98799abb2bc1825825b61b460f76372371f55ca9573515101ca` |

All seven actual input populations are 1,000,000 rows except bar integrity, which processes 998,002 bar DTO observations against 1,000,000 expected M1 slots. That fixture intentionally omits expected slots and inserts duplicate/conflicting/invalid observations; the net 1,998 difference is not a missing-bar count.

Across all seven functions, bar integrity had the highest process peak (1,320,540 KiB, about 1.26 GiB), while volatility had the highest peak increment (375,204 KiB, about 366 MiB) and longest median runtime (11.675421 s). Clock consistency was next slowest at 6.964909 s. Tick frequency had the smallest measured increment (23,360 KiB). Process peak RSS includes prepared input DTOs; peak increment is relative to each worker's pre-analysis process baseline.

The operator's pre-run memory checks before the two 1m batches each showed 7.6 GiB available RAM and 1 MiB used swap out of 4 GiB. All sequential workers completed without an OOM or timeout. No post-run free-memory snapshot was supplied, so these measurements do not claim a post-run host headroom figure.

**Accepted:** the current in-memory pure-analysis API has reproducible synthetic 1m workload profiles for all seven functions on the pinned host. **Not accepted:** production-scale ingestion, streaming/bounded-memory behavior, parsing/archive/DuckDB throughput, exact source-object/logical-record lineage, a descriptive HFM LIVE report, or throughput/freshness SLOs. This profile does not read or describe actual broker market data.

 
### 16.8.47 Volatility and bar-integrity allocation review: pinned-host acceptance PASS (2026-11-19)

**Accepted scope:** pure in-memory analysis correctness and three-repeat synthetic 1m profiles on the operator's pinned Ubuntu host. This does not establish source-adapter, archive parser, DuckDB ingestion or production streaming performance.

Implementation: `8c5e3364f63ddd4d7a2d57e141351b8801ffc4f7`. Regression tests: `bc1a50931c14192fcf228c70ecaf233c5ae7fb0e`.

The operator pulled docs HEAD `968d67caee1d5a998a3c2074089d735acea822ae`. Focused analysis tests passed **24/24**. The full research suite passed **382/382 in 22.759 seconds** under `-B -W always::ResourceWarning`, with no ResourceWarnings. The malformed-UTF-8 ERROR line is expected output from a negative-path test, not a test failure.

All seven 1m functions completed three sequential fresh-process repetitions. Their SHA-256 result digests exactly match the previous accepted v1 outputs:

| Function | Rows | Median wall time | Maximum input RSS | Maximum peak RSS | Maximum peak increment | Result SHA-256 |
|---|---:|---:|---:|---:|---:|---|
| tick frequency | 1,000,000 | 0.917141 s | 631,096 KiB | 654,452 KiB | 23,368 KiB | `c96582f0733727a9ed63eb9cce2302eae77996b3f794f29830109323a30b3d26` |
| spread distribution | 1,000,000 | 1.990663 s | 631,056 KiB | 774,920 KiB | 143,868 KiB | `6c9ef4d847c6c6b344b2c2b03c27084ae2dfd869030b87b204ccf015ec3fc7c9` |
| quote gaps | 1,000,000 | 2.609296 s | 631,060 KiB | 790,792 KiB | 159,760 KiB | `5c61b06d3023702eaeea144f133d0c41ac3d38a0b219d1478760dff0d2f6dfc4` |
| volatility | 1,000,000 | 11.674689 s | 631,128 KiB | 762,520 KiB | 131,392 KiB | `501968f0cfd4ba1cd43ff984799705dff4fef0cec696273612589c99fae12616` |
| sessions | 1,000,000 | 2.300134 s | 631,108 KiB | 707,436 KiB | 76,336 KiB | `2abd5668103829c136bbc39ac0c8fdabd8e71fa7fd61a5bbf02ccaa58cec401e` |
| bar integrity | 998,002 DTO rows / 1,000,000 expected slots | 2.804172 s | 947,544 KiB | 1,162,604 KiB | 215,080 KiB | `faa86fc78bc635353aa064e66659077f5a2331b47b326be6d6c568f3a4f1c0d9` |
| clock consistency | 1,000,000 | 6.330848 s | 394,640 KiB | 631,252 KiB | 236,612 KiB | `13213998fa37f98799abb2bc1825825b61b460f76372371f55ca9573515101ca` |

Compared with the prior accepted baseline, volatility's maximum analysis increment fell from 375,204 to 131,392 KiB (**65.0% reduction**) and process peak fell from 1,006,268 to 762,520 KiB; its runtime stayed effectively unchanged. Bar integrity's maximum increment fell from 372,968 to 215,080 KiB (**42.3% reduction**), process peak fell from 1,320,540 to 1,162,604 KiB, and median runtime improved from 3.496088 to 2.804172 seconds (**19.8% faster**). Small changes to unmodified functions are recorded rather than attributed to the code change.

The initial host memory snapshot showed 7.0 GiB available and about 1.1 MiB swap used. Workers ran sequentially. Process peak includes each prepared DTO input. The bar fixture has 998,002 DTO observations against 1,000,000 expected slots by design; the net difference is not a missing-bar count.

This closes the seven-function pure-analysis synthetic 1m optimization gate with exact output parity. It does not change the formulas or formula versions. The API still materializes observations; bounded CSV source adapters, exact end-to-end source-row lineage, production worker integration, actual HFM LIVE reporting, restore/rebuild and throughput/freshness SLO gates remain open.


### 16.8.48 Family-specific bounded source-adapter design review (2026-11-19)

**Status: design review only.** No additional non-tick source adapter, generalized production writer or orchestration worker is implemented by this section.

#### Existing tick boundary

The current repository already has five distinct tick-path components:
- csv_records.py: strict, lazy logical CSV records with one-based data_record_ordinal, physical line-span diagnostics, and explicit blank/missing/surplus flags.
- catalogue_snapshot.py: read-only SQLite source-history snapshot and immutable gzip/source verification, restricted to the exact XAUUSD tick namespace.
- source_admission.py: source-path epochs, exact revision decisions, durable quarantine and a caller-transaction write callback.
- tick_fact_storage.py: exact ordered 25-column v1 conversion and typed occurrence/fact schema.
- tick_archive_writer.py: transaction callback that hashes the same decompressed stream consumed by the CSV parser, verifies the old raw-byte prefix, converts/validates all complete logical rows, writes only the new ordinal suffix in sequential bounded Appender batches and independently queries persisted transaction rows.

This is not an end-to-end production ingestion worker. ingest.py archives and catalogues raw sources; the tick callback remains a separately invoked building block. Do not reimplement this path or broaden its accepted source namespace.

#### Exact v1.06 source-family contracts

The ordered headers are grounded in JollaGoldReadOnlyCollector.mq5 v1.06 and its tests. Header constants must be copied into versioned family contracts only from those exact sources, with byte/hash-bound tests:

| Family / path | Ordered header count | Identity and semantic rules |
|---|---:|---|
| Ticks / ticks_XAUUSD_*.csv | 25 | Existing exact v1 tick adapter. Source occurrence is path epoch plus logical data ordinal; retain same-ms/equal-value sightings. |
| Poll metrics / tick_poll_metrics.csv | 25 | Occurrence by logical ordinal; keep poll and batch sequences as domain fields. Distinguish returned from newly persisted rows; preserve boundary, errors, cap and outcome. |
| Quote snapshots / quote_snapshots.csv | 20 | Occurrence by logical ordinal; quote can be missing only under explicit status/nullability rules. Keep capture, last-quote and event clocks distinct. |
| Clock samples / clock_samples.csv | 10 | Occurrence by logical ordinal; server/GMT/local are separate naive source clocks. Calculated server offset is an estimate, not UTC proof. |
| Completed bars / bars_*.csv | 12 | Occurrence by logical ordinal; canonical semantic key is symbol/timeframe/server open time. Every appearance remains a sighting; seed/completion flags stay explicit. |
| Forming bars / forming_bars.csv | 13 | Each row is a sampled observation; never satisfies or mutates completed-bar facts. |
| Sessions / sessions.csv | 8 | Run-scoped schedule observation; session_type, weekday and session index are domain attributes, not market-activity evidence. |
| Symbol specifications / symbols.csv | 35 | Time-stamped spec observation; preserve reason and fingerprint. Do not apply later specs retrospectively. |
| Events / events.csv | 15 | Append-only event occurrence; preserve detail/code and all clock/poll/batch/interval references. A parseable over-wide row may be a rejected occurrence with ordinal provenance, not rewritten. |
| Manifest / manifest.csv | 2 (field,value) | Ordered append-only history. Repeated run_status and tick-stream transitions are intentional; preserve ordinal and validate repeat rules before projecting state. |
| Exporter snapshots / xauusd.market-state.v1 JSON | JSON Schema | Whole-object identity by snapshot/object ID, hash, bytes and version. Nested observations use parent identity plus JSON Pointer/array position; not CSV ordinals. |

The family table is an inventory, not permission to infer scope from filenames. Every source must match its verified run manifest, HFM/LIVE/HFMarketsKE-Live2 context, exact XAUUSD configuration, safe relative path, object history and exact family contract. Files with no symbol column inherit symbol scope only from the separately verified run manifest.

#### Common envelope, family-specific schema

The proposed common source-occurrence envelope for append-aware CSV consists of:
- family namespace and explicit schema/contract version;
- fully qualified run ID, safe source-relative path and source-path epoch;
- source object ID, full decompressed SHA-256 and byte size;
- ordered header fingerprint;
- one-based logical data_record_ordinal;
- optional physical line start/end for diagnostics only;
- parse/quality disposition and issue codes.

A family adapter is responsible for exact ordered headers, typed field conversion, explicit nullable values, domain invariants, raw timestamp basis and ACCEPTED/DEGRADED/REJECTED issue rules. Do not use a generic permissive dict-to-row converter. Use strict Decimal, signed integer and boolean parsing. Empty values stay NULL only where the family contract explicitly permits them; they never become numeric zero. Keep time values as raw broker/terminal clocks plus named basis; no UTC inference from TimeTradeServer.

A complete and unambiguously delimited logical row with semantic/type failures can be a REJECTED occurrence and creates no usable fact. Missing/surplus cell handling is family-specific and only retainable as a rejected occurrence when the parser gives an unambiguous ordinal and the adapter can preserve its malformed shape without fabricating fields. Invalid UTF-8, broken CSV quoting that prevents reliable record boundaries, wrong ordered headers, unsafe path, identity mismatch, gzip CRC/EOF failure, byte/hash/count mismatch or contradictory source history blocks/quarantines the source object and rolls back the transaction. An incomplete non-terminated append tail may be deferred under an explicit family contract; it is not an occurrence until complete.

CSV ordinal identity remains data_record_ordinal from csv_records.py. Physical line numbers are not logical record IDs. DuckDB native CSV ordinality is rejected. Domain keys remain additional fields: poll/batch sequence, bar identity, quote poll, clock poll or spec fingerprint never replace the source occurrence key. Events must not be silently fixed. Manifest must not be flattened into a last-write-wins dictionary. Forming-bar samples are not completed bars.

For JSON exporter snapshots, use the existing duplicate-key/non-finite rejection and xauusd.market-state.v1 JSON Schema contract. Verify exact bytes, hash, size, HFM LIVE scope, publisher object metadata and schema version. Represent extracted nested rows with the immutable parent snapshot object/hash plus deterministic JSON Pointer and array index. Keep this as a separate adapter; do not invent a CSV source epoch/ordinal for JSON children.

#### Bounded writer and transaction rules

The shared execution shape is one verified immutable source object at a time, one logical record parsed/converted at a time, no whole-file row materialization, and at most 4,096 pending source occurrences per batch initially. Flush each family Appender sequentially on the one DuckDB connection. Retain one writer process under the canonical sidecar lock. Facts, occurrence quality, admission events and accepted checkpoint must share one transaction. After Appender flush, query the transaction-visible tables to prove exact ordinal coverage, matching object/hash provenance and quality-to-fact cardinality. Any parser, gzip, hash, prefix, conversion, batch, SQL or verification failure rolls back all family writes and checkpoint/admission changes. Persistently test pre-COMMIT SIGKILL, lost acknowledgement after COMMIT, replay/no-op, append, reversion, partial-tail completion and writer reacquisition for every new family.

Do not prematurely rename or migrate the existing tick_occurrence_quality/tick_facts schema. First define compatibility-preserving shared source context/result contracts against the existing FactWriteContext and FactWriteResult; then add one family at a time with its own typed table and quality policy. A broad generic framework or family-wide table migration before one second family is proven is overkill.

#### Plan challenge and sequence

- **What can break:** poll sequence used as a PK; same-ms ticks deduplicated; missing quote fields coerced to zero; calculated server time relabelled UTC; current symbol spec applied to old bars/ticks; forming bars satisfy completed slots; repeated manifest keys overwritten; malformed events repaired; empty poll rows treated as missing market ticks; source object or checkpoint advanced before all records are verified.
- **Overengineering to avoid:** plugin registries, event buses, multiple writers, Kafka, services or permanent Parquet mirrors. Keep a local single-writer and immutable source objects.
- **Still open:** normalized tables/constraints for non-tick families, shared source descriptor/context, exact per-family malformed/nullable policies, cross-family semantic joins, JSON child lineage and integrated orchestration. No adapter should be coded until each contract and failure matrix is reviewed.

Recommended first new adapters are tick_poll_metrics.csv and events.csv: they directly qualify collection completeness and explain source-quality exceptions. Then add quote/clock observations, completed/forming bars, sessions, symbol specifications and ordered manifest state. JSON snapshots remain a separate final adapter.

#### I/O efficiency observation

catalogue_snapshot._verify_object() currently decompresses the full object once for SHA-256/size/CRC and again to parse its CSV rows. tick_archive_writer.write_tick_archive_facts() later independently reopens, hashes and parses within the transaction. The two preflight passes can likely be combined into a single hash-and-parse scan; the transaction-time recheck must remain to protect the commit boundary against replacement/TOCTOU. Measure and test this separately. Do not remove CRC/EOF, full digest/size, row-count, prefix or opened-file identity checks.

This review does not authorize changing the v1.06 collector/exporter, touching Common Files, creating production research.duckdb, producing a LIVE descriptive report, accepting an SLO, training/authorizing a model or issuing broker commands.

### 16.8.49 Analysis formula audit and versioning decision (2026-11-19)

**Decision: retain all seven current v1 formulas and identifiers. No formula is changed by the allocation optimization.** Their role is descriptive measurement over explicitly supplied, quality-qualified inputs.

| Metric | v1 definition | Boundary |
|---|---|---|
| Tick frequency | Accepted event count / union of verified coverage duration; separate Bid/Ask update count | Event-time activity rate, not full wall-clock span rate. |
| Spread | (s_i=ask_i-bid_i) for accepted valid quote updates; nearest-rank quantiles; points = price spread / supplied time-valid tick size | Observed quote spread; requires historically correct instrument specification. |
| Quote gaps | (g_i=t_i-t_{i-1}) between accepted valid quote updates in the same verified interval | Inter-arrival only. Does not include the interval's left/right censored quiet time. |
| Realized volatility | (r_i=ln(P_i/P_{i-1})), (RV=sum_i r_i^2), (sigma=sqrt{RV}) | Unannualized event-time realized volatility on eligible updates, with midquote default; not fixed-horizon volatility. |
| Sessions | Accepted tick count / verified covered session duration, plus quote update and spread summaries | Caller supplies broker-time windows; no automatic session/timezone inference. |
| Bar integrity | OHLC and source-order checks plus expected-slot, duplicate and conflict accounting | Requires an independently verified closure-aware expected-bar calendar. |
| Clock consistency | Raw server/GMT/local/last-quote offsets, medians/ranges and endpoint drift per elapsed GMT hour | Naive clock observations only; endpoint drift is outlier-sensitive and not UTC proof. |

#### Volatility decision

The existing `realized-log-volatility-v1` computes realized variance from eligible log returns over explicit quote updates. The default price is midquote ((bid+ask)/2); selected samples are separated by verified-interval boundaries. The result is not annualized. Preserve its formula ID and exact digest behavior.

This is a valid v1 descriptive estimator, but very high-frequency prices can contain market-microstructure noise. Midquotes reduce direct transaction bid/ask bounce but do not eliminate quote revisions, discreteness or serially dependent noise. The literature treats this as a material issue: Andersen, Bollerslev, Diebold and Ebens (2001), DOI 10.1016/S0304-405X(01)00055-1; Barndorff-Nielsen, Hansen, Lunde and Shephard (2008), DOI 10.3982/ECTA6495; and the practical trades/quotes discussion (2009), DOI 10.1111/j.1368-423X.2008.00275.x.

#### Complementary v2 candidate

After typed source adapters and an admitted HFM LIVE quote sample exist, implement a separately versioned fixed-time midquote estimator. For each verified interval and grid spacing (Delta), sample the latest accepted valid midquote at or before grid time (	au_k), subject to an explicit maximum quote age. Stale/invalid/missing samples break the chain; there is no interpolation through a verified-coverage gap. For consecutive valid grid samples calculate (r_k=ln(P_k/P_{k-1})), (RV_Delta=sum r_k^2), and (sigma_Delta=sqrt{RV_Delta}). Compare a predeclared spacing sweep (candidate 1 s, 5 s, 15 s, 60 s) and a realized-kernel/noise-robust benchmark only where coverage and sample size warrant it. Retain actual grid count and covered duration. Do not annualize without a declared horizon/convention.

A robust clock-drift slope (e.g. Theil-Sen over server-minus-GMT against elapsed GMT time) is also a future candidate because endpoint drift is outlier-sensitive. It needs adequate sample density and a declared outlier policy before implementation.

No formula improvement is approved by changing v1 in place. Build new formula versions only after actual HFM LIVE data admission, source-quality review, sensitivity testing and independent regression fixtures.


### 16.8.50 Poll-metrics and collector-event adapter architecture (2026-11-19)

#### Boundary and source identity

The first second-family ingestion work is deliberately limited to two v1.06 append-only collector CSV paths: tick_poll_metrics.csv (25 exact ordered columns) and events.csv (15 exact ordered columns). They are operational side channels to the tick archive. They may qualify the interpretation of tick coverage and collector health, but they never create ticks, repair tick gaps or advance a tick cursor.

Each family receives a distinct source namespace and exact path allow-list. Both remain bound to LIVE / HFMarketsKE-Live2 / XAUUSD run identity. The path contract allows only the expected file name, optionally below the run root. The run_id cell must equal the catalogue run suffix for every complete row. Poll metrics additionally require symbol=XAUUSD. Event symbol is payload, not source identity: the collector may write an empty symbol or keys such as XAUUSD_M1, so the event adapter validates run_id but preserves symbol verbatim.

The source object, hash, observed logical row count, completed logical row count, ordered header fingerprint and append history remain the catalogue's authority. The canonical CSV parser assigns logical data_record_ordinal. The stable occurrence identity is source_epoch_id + data_record_ordinal; source object ID and SHA-256 identify the exact revision that first contributed the occurrence. No poll number, batch number, event code, timestamp or domain-key uniqueness constraint may deduplicate rows.

#### Family schemas

tick_poll_metrics has typed source columns in collector order: run_id VARCHAR; poll_sequence BIGINT; symbol VARCHAR; batch_sequence BIGINT; requested_from_msc BIGINT; requested_count BIGINT; cursor_initialized_before BOOLEAN; cursor_msc_before BIGINT; cursor_occurrences_before BIGINT; call_started_server_time_calculated VARCHAR; call_finished_server_time_calculated VARCHAR; call_started_gmt_time VARCHAR; call_finished_gmt_time VARCHAR; started_monotonic_us BIGINT; finished_monotonic_us BIGINT; duration_us BIGINT; returned_count BIGINT; copy_error BIGINT; api_status VARCHAR; boundary_status VARCHAR; batch_capped BOOLEAN; cursor_msc_after BIGINT; cursor_occurrences_after BIGINT; rows_persisted BIGINT; outcome VARCHAR.

collector_events has typed source columns in collector order: capture_server_time_calculated VARCHAR; last_quote_server_time VARCHAR; capture_gmt_time VARCHAR; capture_local_time VARCHAR; calculated_server_minus_gmt_seconds BIGINT; last_quote_lag_ms BIGINT; clock_quality VARCHAR; poll_sequence BIGINT; code VARCHAR; symbol VARCHAR; detail VARCHAR; run_id VARCHAR; batch_sequence BIGINT; interval_start_msc BIGINT; interval_end_msc BIGINT.

Each family has a distinct occurrence-quality table with source_epoch_id, data_record_ordinal, source_object_id, source_sha256, quality_status and issue_codes_json, plus its own fact table keyed by the same occurrence identity. The existing tick_occurrence_quality and tick_facts are not renamed or migrated. Fact tables carry only ACCEPTED and DEGRADED observations; REJECTED complete records remain in the quality ledger and raw archive, without a fact row.

#### Conversion and quality invariants

CSV structure and source identity are separate from field semantics. Exact header order, UTF-8-SIG decoding, strict quoting, logical ordinals, no blank/surplus rows and exact source run identity are source-integrity gates. An incomplete final append tail may be deferred only when it is terminal and the raw source has no line terminator. A complete row with invalid typed values can be REJECTED only after its ordinal and source identity are unambiguous. Malformed quoting, encoding, identity, header, gzip CRC/EOF, unsafe path or invalid history quarantines the source path.

Poll conversion uses exact lowercase booleans, base-10 integer tokens within the storage range, non-negative counters, requested_count > 0, returned_count in {-1, 0..requested_count}, non-negative copy_error and rows_persisted <= max(returned_count, 0). It requires finished_monotonic_us >= started_monotonic_us and duration_us equal to their difference. The collector's API status/count/error combinations are checked; contradictory combinations are REJECTED. Coherent API errors, partial errors, batch caps, unverified boundaries, persistence pauses and unknown status labels are DEGRADED. Values are never repaired to fit the expected combination.

Event conversion keeps signed offsets and the four timestamp bases as source text. It validates timestamp syntax without assigning a timezone. Poll, batch and interval counters are non-negative. A non-empty code is required. Event symbol and detail may be empty; event codes remain open-ended for forward compatibility. An unknown clock_quality token is DEGRADED, not silently renamed. Both adapters serialize issue codes deterministically.

#### Shared writer seam, not a general framework

Generalize the existing verified archive descriptor and catalogue snapshot parser so a caller can supply one of the three explicit source-family contracts: tick, poll metrics or collector events. The tick contract remains the default and keeps its existing function and schema behavior. Snapshot verification validates the exact family header and the family-specific source identity fields, while reusing the same immutable-object/history checks.

A narrowly scoped bounded CSV-family writer may share the streaming mechanics for these two new families: safe no-follow open, before/after file identity checks, one gzip decompression stream, full SHA-256/size/CRC/EOF verification, accepted raw-byte prefix digest, logical CSV parser, one-row converter, sequential quality/fact Appenders, no more than 4,096 pending rows and in-transaction range/provenance verification. It must not be presented as a plug-in system for future families. Its accepted contract set is explicitly poll metrics and collector events.

The writer receives the existing FactWriteContext and returns FactWriteResult. It neither commits nor changes source_path_checkpoints. Fact ledger, family fact table, admission event and checkpoint are committed or rolled back together by source_admission. Persisted verification checks exact ordinal range, source object/hash, quality counts, fact count and absence of rejected-row facts before success is returned.

#### Challenge and failure handling

- Do not use poll_sequence as a primary key: the collector polls multiple configured symbols and rows can be repeated after retries or source revisions.
- Do not use event code, timestamp or interval range as event identity: identical events at separate ordinals remain separate evidence.
- Do not assume event.symbol is exactly XAUUSD; timeframe-specific collector keys are payload labels.
- Do not infer UTC from calculated-server, last-quote, GMT or local text. Keep each time basis distinct.
- Do not interpret returned_count=0 as market inactivity or tick frequency zero without verified tick coverage; it is only a CopyTicks poll outcome.
- Do not convert an API error or cursor-unverified poll into successful tick continuity.
- Do not collapse all non-OK statuses into a rejected source row. Coherent failure outcomes are operationally valuable degraded evidence.
- Do not turn malformed source structure into a degraded fact. Structural ambiguity blocks/quarantines the path.
- Do not share one writer transaction across independent family paths or allow multiple Appenders to remain open at once.

Tests must cover both schemas and every API outcome shape observed in collector v1.06, duplicate domain values with distinct ordinals, exact identity mismatch, malformed rows, UTF-8/quoting/gzip failures, unterminated terminal tails, no-op and append revisions, raw prefix mismatch, bounded batch flush, persisted-range verification and rollback. A synthetic test pass remains software validation only; it does not prove HFM LIVE source ingestion or production operation.

This step does not modify the collector/exporter, raw SQLite ingestor, active terminal/Common Files, tick formula definitions or market-analysis outputs. It does not wire a production polling worker or authorize a LIVE report.


### 16.8.51 Implemented poll/event adapter code and validation gate (2026-11-19)

#### Code boundary

The first two non-tick source families now have code, still behind the existing source-admission transaction:

| Family | Namespace | Fact table | Occurrence quality table |
|---|---|---|---|
| CopyTicks poll metrics | hfm-mt5-poll-metrics-v1 | tick_poll_metrics | tick_poll_metric_occurrence_quality |
| Collector operational events | hfm-mt5-collector-events-v1 | collector_events | collector_event_occurrence_quality |

collector_csv_contracts.py is an explicit allow-list, not an open plugin registry. catalogue_snapshot.py selects its path/header/run-identity contract by namespace. Tick contract is the legacy default; its public writer and fact schema remain separate. New auxiliary tables are versioned by explicit module and source namespace. New family headers are exact order, not merely sets.

Converters retain all declared columns. Poll integer tokens are canonical base-10 int64, booleans are exact lowercase true/false, and four clock columns retain exact YYYY.MM.DD HH:MM:SS source text. Poll count/status/outcome and cursor invariants are checked against collector v1.06. Coherent API errors, partial results, unverified boundaries, capped requests and persistence failures are DEGRADED, not dropped. A contradictory or unrepresentable complete row is REJECTED in the occurrence ledger. Run identity mismatch is structural and blocks the path.

Events validate the exact run identity, four timestamp strings, signed offsets/lags and non-negative counters. code is open-ended. symbol and detail are payload values and may be empty; symbol labels such as XAUUSD_M1 are retained. Unknown clock-quality labels, quality/lag disagreement and partial/reversed interval endpoints are retained as DEGRADED facts. No server/GMT/local string is converted to UTC.

#### Writer and transaction

auxiliary_csv_writer.py serves exactly these two contracts. It uses csv_records.py logical ordinals, one decompression stream per object, a full decompressed digest and accepted-prefix digest, safe no-follow open, before/after inode/size/mtime checks, gzip EOF/CRC completion, one-row conversion and sequential Appenders. Pending occurrence rows are capped at 4,096. Complete rows in the accepted prefix are reconverted for structural validation but not reinserted. Only the new ordinal suffix is written. Source facts and occurrence quality are checked for exact ordinal bounds, object/hash provenance and one-to-one ACCEPTED/DEGRADED fact-parent correspondence. REJECTED rows must have no fact.

The writer neither commits nor advances source_path_checkpoints. It returns FactWriteResult to the caller; source facts, quality rows, admission events and checkpoint remain in the existing single source-admission transaction. A prefix mismatch discovered after an Appender flush must still cause the caller transaction to roll back. Tests explicitly exercise this.

#### Validation status and next gate

The new test file currently defines 17 tests. They cover path/header contracts, catalogue preflight, empty/error/positive/capped/unverified poll cases, event payload/new labels, duplicate occurrences, baseline/no-op, append, changed-prefix rollback, terminal partial tail, malformed UTF-8 rollback, gzip CRC rollback, short/surplus-width row rollback, wrong run identity and a complete REJECTED row. **Pinned-host validation PASS:** the adapter module passed 17/17 tests in 0.671 seconds; after the verifier-mock compatibility fix at `e8de9ff11ec2e5694bbeef97d0cd5495ae6f4e2f`, catalogue snapshot passed 31/31 in 0.170 seconds and the complete research suite passed 399/399 in 22.916 seconds. Catalogue and full-suite commands used `-B -W always::ResourceWarning` with no ResourceWarning. Operator-run evidence, not CI; see §16.8.52.

The focused adapter module, catalogue snapshot regression and complete `test_*.py` suite have passed as recorded in §16.8.52. Do not infer production throughput from synthetic test results. This code is not wired to a production worker and has not ingested HFM LIVE objects. The active collector/exporter, MT5 terminal/Common Files, raw SQLite ingestor, existing tick writer, formulas and analysis reports remain unchanged.

### 16.8.52 Poll-metrics and collector-events adapters: pinned-host validation PASS (2026-11-19)

Operator-run validation on the pinned research host:

| Gate | Result | Time |
|---|---:|---:|
| `test_auxiliary_collector_csv_adapters.py` | 17/17 passed | 0.671 s |
| `test_catalogue_snapshot.py` | 31/31 passed | 0.170 s |
| Complete `test_*.py` research suite | 399/399 passed | 22.916 s |

The catalogue and complete-suite commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted. The expected malformed-UTF-8 diagnostic from the negative-path dry-run test appeared, while the unittest suite ended with `OK`.

The verifier-mock fix at `e8de9ff11ec2e5694bbeef97d0cd5495ae6f4e2f` forwards the optional family-contract argument supplied by the snapshot verifier. It changes test compatibility only; production adapter behavior was not changed by that fix.

Acceptance is limited to synthetic software regression for poll metrics and collector events, plus compatibility with the current research test suite. It is not evidence of a production worker, actual HFM LIVE source ingestion, collector completeness/cadence, normalized DuckDB operation, a LIVE analysis report or a performance SLO. The active collector/exporter, MT5 terminal, Common Files, raw archive and production database were not touched.

The subsequent bounded slice is the callback dispatcher described in §16.8.53. It is implemented and has passed its pinned-host software validation. The mapping remains limited to the existing tick writer and the two validated auxiliary families; it does not own transactions or checkpoints. Remaining collector families and JSON snapshots require separate contracts and acceptance.

### 16.8.53 Source-family writer dispatch: design review and challenge (2026-11-19)

**Status: implementation and pinned-host validation PASS.** The callback selector and six integration tests are committed in `source_family_dispatch.py` and `tests/test_source_family_dispatch.py`. This is not a production ingestion worker.

#### Contract and routing

`source_family_dispatch.py` implements an explicit mapping from:
- `hfm-mt5-ticks-v1` → the unchanged `tick_archive_writer.write_tick_archive_facts`;
- `hfm-mt5-poll-metrics-v1` → `tick_poll_metrics_storage.write_tick_poll_metrics_archive_facts`;
- `hfm-mt5-collector-events-v1` → `collector_events_storage.write_collector_events_archive_facts`.

Resolution is by the exact `context.key.source_namespace`. `catalogue_snapshot` remains responsible for safe path, filename, run identity, header and immutable archive preflight. The dispatcher does not re-parse or reinterpret those values. No route may infer family from source-relative path, CSV headers, event code, symbol or payload.

Expose `write_source_family_facts(db, context)` with the exact existing `FactWriter` callable contract. Callers pass it to `apply_snapshot` or `reconcile_quarantine`. It returns the selected writer's result unchanged. Unsupported namespaces raise; there is no fallback route.

Expose `initialize_source_family_storage(db)` for setup only. It first invokes `source_admission.initialize_state(db)`, then initializes the existing tick fact schema and the poll/event fact plus quality schemas. The order is required by their foreign keys. The helper is idempotent, opens no database, creates no connection and does not begin/commit a data-ingestion transaction.

#### Transaction owner and failure semantics

The dispatcher owns no transaction and no checkpoint state. `apply_snapshot` and `reconcile_quarantine` remain the transaction owners. They create the source epoch/checkpoint state, call the selected writer on the same DuckDB connection, validate the returned source identity, count accounting and exact ordinal range, and commit only after all checks succeed. Exceptions must propagate so the caller transaction rolls back. Do not catch, downgrade or translate writer failures into an `AdmissionResult` that could be mistaken for acceptance.

The tick route must retain the exact existing writer function and public behavior. Poll and event routes use their existing typed wrappers, which pin the family contract, converter and table names. Do not duplicate those settings in a second table of schema metadata.

#### Challenge: what breaks, what is overkill, what remains missing

- **Breakage risks:** namespace/fact-table mismatch; fallback to ticks for an unknown family; dispatch based on untrusted filenames or payload; schema setup before parent admission tables; a hidden second transaction; a swallowed parser/Appender exception; or checkpoint advancement without the existing `FactWriteResult` validation.
- **Overkill:** plugin/entry-point registries, dynamic imports, class factories, event bus, a generic table abstraction, multiple writers or a second checkpoint service. An explicit three-entry mapping and a single callback are sufficient.
- **Missing but deliberately out of scope:** no production caller currently loops over SQLite catalogue paths, loads the accepted checkpoint, builds a verified snapshot and applies it under a serialized writer lifecycle. `ingest.py` remains the raw archive/catalogue ingestor. This callback selector does not create that orchestration or establish that files are being consumed.

#### Implemented code and pending acceptance sequence

The code now implements the exact three-route resolver, `FactWriter` callback and ordered idempotent schema initializer. Six tests cover exact route identity, unsupported namespaces, repeated initialization, poll/events baseline+append through actual `apply_snapshot`, checkpoint/ordinal persistence, and a gzip CRC failure after a 4,096-row flush proving full transaction rollback.

Pinned-host operator validation passed on 2026-11-19: `test_source_family_dispatch.py` passed **6/6 in 0.848 seconds** and the complete warning-visible `test_*.py` suite passed **405/405 in 23.275 seconds**. Both used `-B -W always::ResourceWarning`; no ResourceWarning was emitted. The malformed-UTF-8 `ERROR run=...broken-live-run` diagnostic is expected negative-path output from the dry-run test, and the suite completed `OK`. This is synthetic software regression acceptance only, not CI or evidence of HFM LIVE ingestion.

This accepts only family callback dispatch. It does not authorize a normalized production database, worker, HFM LIVE run, descriptive report, throughput/freshness SLO or any other collector family. JSON snapshots remain a separate object-lineage adapter.


### 16.8.54 Quote-snapshot adapter: design, contract and challenge (2026-11-19)

**Decision: quote snapshots are the next bounded CSV family. Clock samples remain blocked on verified manifest scope.** This section defines the implementation boundary; it does not claim the adapter is already implemented.

#### Source identity and contract

Add the exact v1.06 contract:
- namespace: `hfm-mt5-quote-snapshots-v1`;
- filename: `quote_snapshots.csv`;
- exact ordered 20-column header, copied and tested against `JollaGoldReadOnlyCollector.mq5::WriteQuoteSnapshot`;
- row symbol field: `symbol`, exact value `XAUUSD`;
- no in-row `run_id`.

The source run is still fully bound by `SourcePathKey.run_id`, which must be `LIVE|HFMarketsKE-Live2|<source_run_id>`, the read-only SQLite `runs` metadata (LIVE / HFMarketsKE-Live2), source-relative path contract, immutable object identity/hash and source-path epoch. A nullable contract-level `run_id_field` is permitted only to mean that the row does not repeat the already-verified run identity. The catalogue parser must conditionally validate that field; all current tick, poll and event contracts continue to require and validate their in-row run_id as before. Do not weaken any existing contract or let a missing symbol inherit scope from a filename.

The 20 headers, in exact order, are:

```text
poll_sequence, symbol, capture_server_time_calculated, last_quote_server_time,
capture_gmt_time, capture_local_time, calculated_server_minus_gmt_seconds,
last_quote_lag_ms, clock_quality, tick_time_server, tick_time_msc_server,
quote_age_calculated_ms, bid, ask, spread_price, last, volume, volume_real,
tick_flags, status
```

Header order and fingerprint are source facts. The contract must require all 20 columns, reject duplicate/reordered/missing headers and require the exact run-local filename. Source occurrence is `(source_epoch_id, data_record_ordinal)`; quote poll sequence is a domain attribute and must not become a PK or deduplication key.

#### Typed conversion and quality policy

Use a dedicated quote converter, fact table and occurrence-quality table. Keep the common source envelope fields in the quality ledger: epoch, logical ordinal, source object ID, source SHA-256, quality status and deterministic issue-code JSON. The fact row retains the verified source-run suffix, poll sequence, XAUUSD symbol, all four raw clock strings, calculated offset and quote lag, clock-quality label, quote timestamp/millisecond timestamp, calculated age, bid/ask/spread/last, volume/real volume, tick flags and source status. Use strict signed integer parsing and exact `Decimal` conversion matching the repository's no-float/no-rounding policy. Appropriate decimal storage shapes are `DECIMAL(18,10)` for prices and `DECIMAL(18,8)` for real volume. Empty fields are never parsed as zero.

The source writer initializes a no-tick row with `status=missing`, empty tick time/price/real-volume fields, `tick_time_msc_server=0`, `quote_age_calculated_ms=-1`, `volume=0` and `tick_flags=0`. Treat that exact combination as an unavailable quote: preserve status and store all unavailable tick attributes as SQL NULL, including the zero-valued MqlTick defaults. A partially populated or contradictory missing row is REJECTED.

For `quote_observed` and `future_tick`, require all tick fields. Enforce bid > 0, ask >= bid, spread = ask - bid, last >= 0, volume >= 0, volume_real >= 0 and flags >= 0. Validate that the broker-server second timestamp and millisecond timestamp agree to the available second precision, and that calculated quote age agrees with the difference between `capture_server_time_calculated` and `tick_time_server`. An observed quote has age >= 0; a future tick has age < 0 and remains a DEGRADED observation. Do not clamp it, relabel it as current or lose its source provenance.

For the four clock strings, preserve naive values without timezone attachment. Validate the collector's integer offset/lag arithmetic against the source fields. `fresh_quote_crosscheck` and `calculated_only` are known labels; unknown labels or a label/lag contradiction are DEGRADED with issue codes. Calculated server time is an estimate, not UTC proof. A malformed timestamp, impossible numeric field, unknown quote status or missing required quote field is REJECTED; source run/symbol identity or unparseable CSV structure is a structural source failure and quarantines the object.

#### Writer integration

Reuse `auxiliary_csv_writer.write_auxiliary_csv_archive_facts` for the streaming/hash/prefix/CRC/Appender/persisted-lineage mechanism, but expand its explicit allow-list to include the quote contract. Add a dedicated wrapper that pins the quote contract, converter and quote table names. Add the quote route and schema initializer to `source_family_dispatch.py`, preserving exact namespace routing and schema-FK initialization order. Unknown namespaces still fail closed. No filename- or payload-based dispatch, generic plugin registry, second transaction or separate checkpoint manager.

Reuse the existing `FactWriteContext` and `FactWriteResult`. The quote writer must not open connections, commit, mutate catalogue state or advance checkpoints. The caller's `apply_snapshot` transaction owns source epoch, quality/fact persistence, admission events and checkpoint atomically. Keep the initial 4,096-occurrence cap and sequential Appenders. Persisted-range verification must prove continuous ordinal coverage, exact object/hash provenance and ACCEPTED/DEGRADED/REJECTED-to-fact cardinality. Old-prefix verification, complete decompressed SHA-256/size and gzip EOF/CRC validation remain independent requirements.

#### Validation matrix

At minimum:
1. Exact 20-column contract parity with the MQL5 source, exact path/run/server and XAUUSD row identity.
2. In-row run_id absent by contract; verified path/catalogue run identity remains mandatory.
3. Valid quote observed, valid future tick (DEGRADED), exact missing sentinel (nullable tick fields, DEGRADED), contradictory missing sentinel, crossed/negative spread, malformed decimals, timestamp/age mismatch, unknown status and clock-quality contradiction.
4. Baseline, unchanged/no-op and append through actual `apply_snapshot`, with ordinal/provenance/checkpoint verification and identical poll sequence retained at distinct ordinals.
5. Prefix mismatch and source-identity failure; invalid UTF-8, malformed quoting and gzip CRC failure; rollback after a 4,096-row Appender flush.
6. Existing tick, poll and event behavior remains unchanged; the dispatcher stays fail-closed for every unregistered namespace.

#### Clock adapter dependency

Do not add `clock_samples.csv` to `SOURCE_CONTRACTS`, the dispatcher or normalized tables in this slice. Its v1.06 ten-column rows carry neither symbol nor run_id. The catalogue run row presently verifies account mode and server but does not prove `configured_symbols`. Before clock ingestion, implement and validate ordered `manifest.csv` history, including run_id, collector name/version, account mode, exact server and an exact parsed configured-symbol set of only XAUUSD. Do not infer symbol scope from the directory, current operator settings or another CSV.

#### What breaks / overkill / still missing

- **Breaks correctness:** changing the existing three families' in-row run checks; treating a quote poll number as occurrence identity; converting missing bid/ask/spread to 0; accepting an incoherent missing sentinel; coercing decimal fields through float; treating future ticks as current; attaching UTC to naive server fields; accepting an unscoped clock sample without manifest proof; or moving checkpoint state outside the transaction.
- **Overkill:** a new plugin abstraction, event bus, generic mega-table, multiple DuckDB writers, Parquet mirror, collector modifications or an independent transaction/checkpoint service.
- **Still missing after quote acceptance:** clock samples (blocked on manifest), completed/forming bars, sessions, symbol specifications, ordered manifest projection, JSON snapshot lineage, the serialized production worker, LIVE ingestion/coverage and separate production-store/report/SLO gates.

The only authorized real-data scope remains HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. Synthetic tests do not create market evidence. This implementation does not touch the live collector, terminal, Common Files, raw archive or production research database.


### 16.8.55 Quote adapter implementation staging (2026-11-19)

The quote-snapshot contract, optional row-level run-id contract seam, conditional catalogue parser enforcement, dedicated typed storage, bounded auxiliary-writer wrapper, exact dispatcher route and focused tests are committed at `8015aed75ebe8f76bf63361fbda4beac8cbf06a4`.

The fact projection has exactly the 20 ordered CSV fields. It does not duplicate a run_id absent from the source row; its `source_epoch_id` foreign key resolves to `source_path_epochs`, which retains the complete validated namespace/run/path identity. The generic writer's one-value-per-source-column invariant remains intact.

**Pinned-host software validation: PASS (2026-11-19; see §16.8.56).** The prior 405/405 suite predates this code and is not quote-adapter evidence. After the dispatcher import fix at `4d7c1513789746cb79807a935571305a820285e3`, quote-focused tests passed 14/14, dispatcher tests 6/6, and the full warning-visible research suite 419/419 in 23.003 seconds. This is synthetic regression acceptance only, not HFM LIVE ingestion. Clock samples remain unregistered until manifest history proves exact XAUUSD-only scope.


### 16.8.56 Quote-snapshot adapter: pinned-host validation PASS (2026-11-19)

The operator pulled `work/xauusd-snapshot-exporter-20261116` through corrected branch HEAD `4d7c1513789746cb79807a935571305a820285e3`. The first run at the preceding code head failed during import because the quote namespace was referenced by the dispatcher but omitted from its import list; that run executed no quote tests. The import was fixed and the gates were rerun successfully.

| Gate | Result | Time |
|---|---:|---:|
| `test_quote_snapshot_adapter.py` | 14/14 | 1.348 s |
| `test_source_family_dispatch.py` | 6/6 | 0.700 s |
| Complete `test_*.py` research suite | 419/419 | 23.003 s |

The commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 `ERROR run=.../broken-live-run` diagnostic is expected negative-path test output. The full suite completed with `OK`.

This accepts the quote adapter's synthetic contract, conversion, occurrence identity, append/replay and transactional failure behavior, plus its exact route through the four-family dispatcher. It does not establish HFM LIVE source ingestion, live coverage, production worker operation, production DuckDB, a LIVE report or an SLO. No MT5 collector/runtime, Common Files, raw archive or production database was changed.

**Next prerequisite for clock samples:** implement an ordered manifest-history validator/projection that proves, per source run, collector identity/version, LIVE account mode, exact HFM server, run identity and the exact configured-symbol set containing only XAUUSD. The two-column manifest is an ordered event history, not a last-value dictionary; duplicate/repeated keys need explicit per-key semantics. Do not register or ingest `clock_samples.csv` until that proof is available and tested.


### 16.8.57 Ordered collector-manifest adapter: design and challenge (2026-11-19)

**Decision:** implement the v1.06 run-local `manifest.csv` history as the next source family, before clock samples. The collector's `AppendManifest` writes exactly `field,value` and appends rows; repeated `run_status` and uniquely numbered tick-stream transition keys are intentional. A normal dictionary conversion would destroy evidence.

#### Source identity and storage

- Exact namespace `hfm-mt5-manifest-history-v1`, exact run-local filename `manifest.csv`, exact ordered headers `("field", "value")`.
- No row-level `run_id` or symbol column. The verified `SourcePathKey` binds the path to LIVE / HFMarketsKE-Live2 / run ID. The row whose field is `run_id` must independently match the run ID encoded in that key.
- Persist every field/value occurrence by `(source_epoch_id, data_record_ordinal)`, retaining raw values, object/hash provenance and a separate quality record. Do not deduplicate by field name.
- Add a derived run-scope projection keyed to its manifest `source_epoch_id`. Projection writes happen inside the same `source_admission.apply_snapshot()` transaction as raw occurrences, quality and checkpoint. The projection is not a replacement for the ordered raw history.
- Unknown keys remain visible as DEGRADED raw occurrences and never participate in scope proof. Critical identity or lifecycle contradictions produce an unverified/contradictory projection; they are never repaired by last-write-wins.

#### Exact v1.06 validation

The collector emits `collector_name=JollaGoldReadOnlyCollector`, `collector_version=1.06`, `run_id`, `account_mode`, `server`, `broker_company`, `configured_symbols`, account/terminal observations and collection settings. Startup writes `run_status=STARTING`; successful initialization appends `RUNNING`; normal deinitialization appends `STOPPED`. Early failure can append `FAILED_NO_SYMBOLS` or `FAILED_TIMER`. Valid observed lifecycle prefixes are therefore STARTING; STARTING→RUNNING; STARTING→RUNNING→STOPPED; or STARTING→FAILED_NO_SYMBOLS/FAILED_TIMER. A partial STARTING prefix is stored but cannot authorize clocks.

The scope projection is VERIFIED_XAUUSD only when collector/version, run ID, LIVE mode and exact server agree with the source key/catalogue, `configured_symbols` parses to the one-element set `{"XAUUSD"}`, and RUNNING is present in a valid lifecycle. Multi-symbol/other-symbol configuration is OUT_OF_SCOPE. Missing required fields or an incomplete lifecycle is PENDING. Contradictory critical identity/history is CONTRADICTORY. Parse the comma-separated configuration with explicit trimming and reject empty or duplicate tokens; retain the raw source value.

Tick-stream history is written with keys `tick_stream_state_<SafeName(symbol)>_<positive transition>`, carrying known v1.06 statuses. Keep each transition and validate numbering/status; preserve final-status and final-cursor-stalled rows as a pair per symbol. These are collector lifecycle observations, not market records. Preserve start/stop/deinit clock strings as raw naive text. Trade-allowed values are observations, never permission.

#### Cross-family authorization boundary

A future clock writer must query the run-scope projection and prove that it belongs to the manifest path's current active epoch: join the projection's `source_epoch_id` to `source_path_control.active_source_epoch_id`, require the manifest path state ACTIVE, and require VERIFIED_XAUUSD. This makes a quarantined manifest fail closed even if an older projection row remains. Reconciliation must build a fresh projection for the new epoch. Never infer clock scope from path names or the four clock columns themselves.

#### Challenge / failure matrix

- Reject/quarantine a path/run identity mismatch; never trust the manifest's `run_id` row without comparing it to the path key.
- Do not permit repeated critical configuration fields to overwrite earlier values. Preserve their occurrences but make the projection contradictory/unusable.
- Preserve legal `run_status` lifecycle order and numbered per-symbol transitions; do not deduplicate.
- Keep unknown extension keys as DEGRADED for forward auditability, but exclude them from the scope projection.
- Preserve a valid partial manifest prefix as PENDING; do not mark it out of scope merely because RUNNING has not yet been appended.
- Ensure a quarantined or superseded manifest epoch cannot authorize a clock source.
- Avoid event-sourcing infrastructure, a second source checkpoint service, additional writers or a plugin framework.

The implementation should reuse the strict logical CSV reader, exact source contract, bounded auxiliary writer and source-admission callback. One writer, one transaction, sequential Appenders and the existing 4,096-occurrence ceiling remain. Synthetic tests must cover header/path identity, repeated-key semantics, configured-symbol parsing, lifecycle transitions, partial prefixes, append/CRC rollback and active-epoch clock-scope refusal.

No clock route, production worker, production database, HFM LIVE ingestion or report is approved by this design. See PRD §17.58.


### 16.8.58 Ordered collector-manifest adapter: pinned-host validation PASS (2026-11-19)

Code is committed through `d24705e90f03df6663a780325cc91e40b45b7b4a`. The operator pulled branch HEAD `d0c8e2e0fa69a02dbc096bb7ebeaaa693e4393e4`; pinned-host acceptance passed: 24/24 manifest tests (1.666 s), 6/6 dispatcher tests (0.713 s), and 443/443 complete research tests (23.809 s). The earlier 419/419 suite predates this adapter and is not its acceptance evidence.

#### Implemented

- `hfm-mt5-manifest-history-v1`, exact `field,value` header and exact MQL5 path `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/manifest.csv`. `validate_source_key()` binds the run-folder component to the source-key suffix; the `run_id` manifest occurrence must also match.
- Registered fifth exact writer through `source_family_dispatch.py`; existing auxiliary writer remains allowlisted and is the single bounded parser/Appender path.
- Raw parseable ordered occurrences in `collector_manifest_entries`, occurrence quality in `collector_manifest_occurrence_quality`, and epoch-linked derived scope in `collector_manifest_run_scope`. Repeated `run_status` and numbered tick-stream transition keys are preserved by ordinal; other singleton keys cannot repeat.
- The projection verifies exact collector/version, run ID, LIVE account mode, server, and the one-item configured-symbol list XAUUSD, plus a valid lifecycle that reached RUNNING. Partial STARTING and failed runs remain PENDING; multi-symbol/other-symbol configurations are OUT_OF_SCOPE; identity, lifecycle, transition or occurrence contradictions are unusable. Unknown future keys and readable malformed optional values remain DEGRADED raw evidence.
- The cross-family helper checks exactly one root-level manifest path; current `source_path_control` state ACTIVE and no quarantine; and equality of active epoch, object ID, SHA-256 and logical record count with the current checkpoint. Stale or quarantined epochs cannot authorize a future clock adapter.

#### Validation still required

The new `test_manifest_history_adapter.py` contains 24 focused synthetic tests, including append promotion from PENDING to VERIFIED_XAUUSD, repeat-key semantics, configured-symbol edge cases, transition/final-state integrity, raw DEGRADED evidence, current-checkpoint gating and CRC rollback. The dispatcher test covers five routes and manifest schema initialization. **Pinned-host validation PASS:** 24/24 focused manifest tests, 6/6 dispatcher tests and 443/443 complete research tests. Commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 dry-run diagnostic is expected negative-path fixture output.

Clock samples remain unregistered. No bar/forming-bar/session/specification adapters, production worker, production database, HFM LIVE ingestion/report or SLO are included in this implementation.


### 16.8.59 Manifest-history adapter: pinned-host acceptance boundary

The 443/443 complete suite and the focused 24/24 + 6/6 results accept the manifest adapter's synthetic software behavior only. Clock samples remain unregistered and no live clock records have been ingested. The next adapter must call the manifest scope helper inside the same caller-owned source-admission transaction before any clock fact is committed. This preserves manifest-to-clock scope against a prior or current quarantine/checkpoint change. No production worker/database, HFM LIVE ingestion or SLO is accepted.


### 16.8.60 Clock-sample adapter: design, implementation staging and failure matrix (2026-11-19)

**Implementation staged; pinned-host validation pending.** The v1.06 clock_samples.csv adapter is now committed and registered as family six through code head `842b2732440d33c561f23de450aeef86436d24ce`. Its rows have no symbol or run_id. It cannot inherit XAUUSD scope from the path alone. The manifest-history adapter is accepted (§16.8.58); the clock writer re-checks its current projection inside the existing source-admission callback transaction. The previous 443/443 full suite predates this adapter.

#### Exact source contract

- Namespace hfm-mt5-clock-samples-v1; exact filename clock_samples.csv; exact path JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/clock_samples.csv.
- Exact ten ordered headers from WriteClockSample: poll_sequence, server_time_calculated, last_quote_server_time, gmt_time, local_time, calculated_server_minus_gmt_seconds, last_quote_lag_ms, clock_quality, terminal_connected, terminal_trade_allowed.
- No row run_id and no row symbol. The clock adapter's run identity comes only from the exact root-level SourcePathKey plus the admitted manifest authorization.
- Identity remains source epoch + logical CSV record ordinal + source object/hash. poll_sequence is a domain attribute; require strict increase across persisted valid facts, but do not use it as a primary key. Gaps are expected because the clock logger samples periodically.
- Preserve the four timestamp strings as naive second-resolution collector values. Do not convert UTC/local time or apply an offset to history. Validate only the collector's exact recorded arithmetic relationships: calculated-server minus GMT in seconds, and calculated-server minus last-quote multiplied by 1,000. No fixed timezone assumption.
- Clock quality follows MQL5's exact 5,000 ms absolute-lag threshold. TimeCurrent() in this OnTimer code is the last quote time from any instrument in Market Watch, not guaranteed to be an XAUUSD quote; this is a generic run-level clock cross-check, not XAUUSD quote freshness. Unknown or contradictory labels are DEGRADED. A disconnected terminal is DEGRADED evidence. Terminal trade-allowed remains a boolean observation, never authorization.

#### Manifest binding required for each clock source epoch

Extend manifest lookup to return the verified active manifest descriptor, not only a boolean. It must validate exactly one path, ACTIVE state, no quarantine, VERIFIED_XAUUSD projection and equality with the current checkpoint for manifest epoch/object/hash/record count.

Add clock_source_manifest_bindings keyed by clock source epoch, recording run ID, the manifest source epoch and the initial manifest object/SHA/record count observed when this clock epoch was first authorized. The manifest-epoch foreign key must reference stable source_path_epochs, not the replaceable scope-projection row, because manifest append recomputes that projection in-place. Store this immutable binding in the same apply_snapshot() transaction as the clock baseline. On every append, re-run manifest validation inside the same transaction: the current manifest projection must still match its current checkpoint and remain VERIFIED_XAUUSD, and its source epoch must equal the clock epoch's immutable bound manifest epoch. Do not require the current manifest hash/count to equal the initial descriptor; ordinary append-only manifest events change those values without changing the manifest epoch. A new/reconciled manifest epoch, stale/quarantined manifest or lost scope blocks the clock append and rolls back. A clock source must not silently combine rows authorized by different manifest epochs.

#### Validation and challenge

Reuse the existing auxiliary writer, exact dispatcher, source admission transaction and 4,096-row sequential Appenders. No new transaction owner or collector change. The writer must check scope before any fact write, verify monotonic persisted poll sequence before callback return, and preserve the binding row under the same rollback semantics.

Reject/rollback a missing or stale manifest authorization; exact path/run mismatch; invalid numeric/timestamp syntax; inconsistent offset/lag arithmetic; malformed row shape; non-increasing persisted poll sequence; and gzip/prefix/hash/CRC failure. Preserve unknown clock quality or label/lag contradiction as DEGRADED. Do not infer that all clock strings share a timezone. Do not turn a positive terminal trade-allowed flag into execution permission.

Avoid new NTP synchronization, clock correction, UTC conversion, event-sourcing, worker services, multiple writers or generic temporal abstractions. The next adapter is a raw evidence-ingestion component, not a clock repair system.

Synthetic tests now cover header/path/identity, catalogue preflight without row identity, strict values and arithmetic, quality labels, terminal state, raw naive string preservation, same-epoch manifest append compatibility, missing-binding and binding-path-drift refusal, new-epoch/quarantine refusal, sequence rollback and full CRC rollback. The 15 focused clock tests and sixth dispatcher route are committed but have not run on the pinned host. The route is registered in code, not accepted software behavior. See PRD §§17.61–17.62.


### 16.8.61 Clock-sample adapter implementation staged

Code head 842b2732440d33c561f23de450aeef86436d24ce adds clock_samples_storage.py, the clock contract, sixth dispatcher registration, manifest descriptor lookup and immutable per-clock-epoch manifest binding. The manifest scope projection may be replaced during ordinary append, so the binding references the stable manifest source epoch row; the current projection/checkpoint pair is revalidated on each clock append. Hash/count evolution within the same manifest epoch is allowed; a changed epoch is not.

The new test_clock_samples_adapter.py contains 15 focused synthetic tests. These plus the six dispatcher tests and complete warning-visible research suite are **pending pinned-host execution**. The previous 443/443 run predates this adapter. No live clock ingestion, production worker/database, report or SLO is accepted.


### 16.8.62 Clock-sample adapter: pinned-host acceptance (2026-11-19)

**Status: PINNED-HOST SYNTHETIC SOFTWARE ACCEPTANCE PASS.** Branch `work/xauusd-snapshot-exporter-20261116` was pulled through fix commit `ad0054dafbdaa0c47c0822518380f20005dda938`. The first pinned-host run exposed a DuckDB connection-lifecycle defect in the same-manifest-epoch append test: `_bind_manifest_epoch()` used `fetchone()` on the existing binding query and then the auxiliary writer attempted to open an Appender on the same connection while that result was unfinished. The fix fully drains the binding and monotonic-sequence query results, and explicitly refuses multiple binding rows. It does not change transaction ownership, source identity, manifest authorization or the source contract.

Pinned-host operator results:

| Gate | Result | Runtime |
|---|---:|---:|
| Clock adapter tests | **15/15 passed** | 1.604 s |
| Six-family dispatcher tests | **6/6 passed** | 0.769 s |
| Complete warning-visible research suite | **458/458 passed** | 27.697 s |

The commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 `ERROR` line is expected output from a negative-path fixture. The complete suite ended with `OK`, and the operator command exited 0.

This acceptance covers synthetic clock source contracts, conversion and arithmetic, raw naive-clock preservation, manifest-to-clock epoch authorization, same-epoch manifest append compatibility, quarantine/epoch-change refusal, monotonic poll ordering and transactional rollback, plus the six-family dispatcher path. It is pinned-host operator evidence, not CI. It does not establish HFM LIVE clock ingestion, XAUUSD quote freshness, production-worker operation, a production normalized store, a LIVE descriptive report or a throughput/freshness SLO. `TimeCurrent()` sampled from the collector's `OnTimer` path may be the last quote from any Market Watch instrument, so these records remain run-level clock evidence. No live collector, MT5 terminal, Common Files, raw archive or production research database was modified.

The next bounded source-family work is completed-bar and forming-bar evidence, followed by the remaining session, symbol-specification and JSON snapshot lineage contracts. These remain separate synthetic adapter gates. A serialized production worker, admitted HFM LIVE ingestion/coverage, production research-store integration, descriptive LIVE reporting and scale/SLO acceptance remain later gates.


### 16.8.63 Completed bars and forming-bar samples: source contract and plan challenge (2026-11-19)

**Decision:** implement completed bars and forming-bar samples as two separate v1.06 CSV source families. Do not create a unified OHLC table or alter `JollaGoldReadOnlyCollector.mq5`. Exact headers and emission semantics are derived from `WriteCompletedBars`, `WriteFormingBarSnapshots`, `CollectBars` and the fixed `g_timeframes[5]` array in collector v1.06.

#### Completed bars

- Namespace `hfm-mt5-completed-bars-v1`; exact ordered 12-column header: `symbol,timeframe,bar_open_server_time,open,high,low,close,tick_volume,real_volume,spread_points,is_completed,is_historical_seed`.
- Exact run-local chunk path: `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/bars_XAUUSD_PERIOD_<TF>_YYYYMMDD.csv`; supported `<TF>` values are exactly M1, M5, M15, H1 and H4. The source path's run-folder ID must equal the source-run suffix in the key. The file's symbol/timeframe/date must match every source row's symbol/timeframe/bar-open server date.
- `CopyRates(...,1,...)` plus `SERIES_SYNCHRONIZED=true` is the collector's completed-bar admission condition. The MQL writer emits chronological bars, literal `is_completed=true`, and `is_historical_seed` as a separate provenance flag. The per-path post-write verifier must require strictly increasing `bar_open_server_time` in logical ordinal order.
- Preserve both identities: source sighting `(source_epoch_id,data_record_ordinal)`; domain key `(symbol,timeframe,bar_open_server_time)`. Do not add a uniqueness constraint on the domain key. Repeated bar sightings across independent runs or source paths are meaningful provenance, not duplicates to overwrite.
- Use DECIMAL for OHLC prices and signed 64-bit integers for MQL `long` volume values and spread points. Enforce positive OHLC, `low <= open/close <= high`, nonnegative tick/real volume and spread, and `is_completed=true`. Zero `real_volume` is permitted. Preserve seed status without turning it into a quality flag. Seed/recovery events do not prove complete historical coverage.
- Preserve naive server-time text; do not convert it to UTC.

#### Forming-bar samples

- Namespace `hfm-mt5-forming-bar-samples-v1`; exact ordered 13-column header: `symbol,timeframe,bar_open_server_time,sampled_server_time_calculated,last_quote_server_time,open,high,low,close,tick_volume,real_volume,spread_points,status`.
- Exact path `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/forming_bars.csv`; row symbol must be exact XAUUSD, timeframe one of the five supported values, and status literal `forming_sample`.
- `CopyRates(...,0,1,...)` obtains the current unfinished bar. This family is a sampled state of a forming candle, not a closed-bar record. Keep it in its own fact table with its own quality table; it cannot satisfy or update completed-bar coverage.
- Identity is source epoch plus logical ordinal. Repeated bar-open time is normal. Do not use bar open, OHLC, timestamp or any invented sample sequence as a unique key.
- Collector-specific behavior is important: it writes a row only when a signature over bar-open time, OHLC, tick volume, real volume and spread changes. The signature excludes the sample clocks. Therefore this file is sparse/change-triggered, not a fixed-cadence poll log. Missing rows and time gaps do not provide a reliable no-change interval, sampling cadence or market inactivity measurement.
- Preserve `sampled_server_time_calculated` (`TimeTradeServer`) and `last_quote_server_time` (`TimeCurrent`) as separate raw naive strings. `TimeCurrent` may be the last quote from any Market Watch instrument; it is not an XAUUSD freshness assertion. Do not impose global timestamp/bar-open ordering on the file: five timeframes are interleaved, and each timeframe has a different current bar-open time.

#### Shared implementation boundary

Extend `collector_csv_contracts.py` with two exact namespace, header, symbol and path contracts, and validate that the run-folder component equals the path-bound source-run ID. The completed-bar filename parser must validate the exact timeframe and a real calendar date; pass the parsed date into row conversion so every bar-open date is checked against the path. The forming path is the exact run-root filename. Catalogue preflight must apply the same path/run-key validation (not only the regex) and exact row-symbol validation.

Add separate `completed_bars_storage.py` and `forming_bar_samples_storage.py` typed fact/quality schemas and source-family callbacks. Both use the shared bounded auxiliary writer and caller-owned `apply_snapshot()` transaction. The completed writer additionally checks source-path-local chronological order after Appender flush but before callback return. The forming writer preserves all occurrences and performs no false monotonicity/dedup check. Each callback returns the unchanged common `FactWriteResult` contract after exact persisted lineage verification.

For both families, a parseable but invalid OHLC/numeric/domain row is REJECTED with no fact; a structural identity contradiction (wrong symbol, filename/row timeframe mismatch, filename/row date mismatch, invalid path/run binding) fails the source object closed. Preserve source ordinals and raw timestamp strings. No timezone correction, bar synthesis, interpolation, backfill or collector changes.

#### Challenge

- **What breaks:** unified completed/forming facts; shift-0 samples promoted as completed; source ordinals replaced by semantic bar keys; rows deduplicated across runs; historical seed interpreted as full coverage; forming sample gaps converted into cadence or stale-market evidence; global ordering imposed on timeframe-interleaved rows; current Market Watch TimeCurrent treated as XAUUSD quote freshness; a file date/timeframe accepted when its rows disagree; or the source checkpoint committed before per-family facts and quality pass verification.
- **Overkill:** new collector fields, a generic candle engine, bar-revision service, event bus, new transaction manager, multiple writers or a Parquet mirror.
- **Remaining work after acceptance:** sessions, symbol specifications, JSON snapshot lineage, integrated serialized worker, admitted LIVE data coverage/report, scale profile and separate throughput/freshness SLO.

#### Required tests

Static exact-header parity against the MQL5 writer; path/run/timeframe/calendar-date checks; XAUUSD-only symbol; all five timeframe cases; valid and invalid OHLC/decimal/integer/boolean data; completed chronology within one source path and rollback on regression; historical-seed preservation; forming interleaving/repeated bar-open/duplicate-state occurrences retained by ordinal; no cadence or global timestamp-order assumptions; baseline, append and no-op; wrong header, malformed UTF-8, CRC/prefix/hash failure and rollback after a flushed batch; and eight-family dispatcher/schema initialization. Operator acceptance requires both focused modules, dispatcher and full warning-visible suite on the pinned host. This design does not authorize LIVE ingestion or production-worker execution.


### 16.8.64 Completed-bar and forming-bar adapter implementation status (2026-11-19)

The two adapters now exist in the active branch and are registered through the explicit eight-family dispatcher. Files added: `completed_bars_storage.py`, `forming_bar_samples_storage.py`, and `tests/test_bar_source_adapters.py`. The family contracts and exact run-folder validation are in `collector_csv_contracts.py`; catalogue key validation was aligned in `catalogue_snapshot.py`; the existing bounded auxiliary writer allow-list and family dispatcher were extended without changing transaction ownership.

Completed-bar source conversion validates the filename date/timeframe against each row and checks strictly increasing times across all source occurrences, including rows that are otherwise REJECTED. The post-write typed-fact chronology query remains a second invariant check. Forming-bar source conversion preserves all occurrence ordinals and imposes no global ordering or cadence assumption. The existing MQL5 source remains unchanged.

**Pinned-host synthetic software acceptance PASS (2026-11-19).** After the integer-range test correction at `ae95b9c69bca26cb925329f3b4cc40198fc2de35`, the pinned Ubuntu host passed `test_bar_source_adapters.py` **16/16** (1.186 s), the eight-family dispatcher **6/6** (0.912 s), and the complete warning-visible research suite **474/474** (30.472 s). The commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The expected malformed-UTF-8 negative-path diagnostic was printed; the full suite ended `OK` and the enclosing command exited 0. This is operator-run host evidence, not GitHub CI. It accepts synthetic adapter behavior only and does not prove HFM LIVE bar ingestion, coverage, a production worker/database/report or any throughput/freshness SLO. No live collector, terminal, Common Files, raw archive or production database was modified.



### 16.8.65 Sessions and symbol-specification adapters: design decision and challenge (2026-11-19)

**Decision:** implement `sessions.csv` and `symbols.csv` as two distinct v1.06 source families. Their exact MQL5 headers and write methods are authoritative. Preserve the collector unchanged.

#### Sessions: eight columns, run-scoped weekly schedule

- Namespace `hfm-mt5-sessions-v1`; exact ordered header `symbol,session_type,day,session_index,from_seconds_after_midnight,to_seconds_after_midnight,from_hhmm,to_hhmm`; exact direct run-root path `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/sessions.csv`.
- Rows must carry exact `symbol=XAUUSD`. `session_type` is `QUOTE` or `TRADE`; `day` is the MQL enum name `SUNDAY` through `SATURDAY`; session index begins at zero. The writer scans at most 16 indices per day/type and stops at the first false return.
- The MQL5 Reference defines `from` and `to` as seconds from midnight and explicitly says their date should be ignored. Its example shows a session ending at `00:00`; it does not document a separate next-day flag or `to >= 86,400` as an overnight encoding. Preserve both returned integer values as BIGINT and both `TIME_MINUTES` strings verbatim. Do not rewrite a raw `00:00` to `86,400`, invent a next-day component or infer elapsed duration from HH:MM alone; a later schedule-analysis layer must declare its cross-midnight rule.
- `WriteSessions` runs at startup, once per configured symbol. There is no row timestamp or reason, so the source is a run-scoped schedule observation, not a recurring time series. Quote availability and trading permission are separate schedules. A schedule is not evidence that quotes arrived or trades occurred.
- The MQL5 API's false result means requested session data was not received; the file contains no explicit session count or per-day/type completion/error marker. A header-only or sparse file is therefore not proof of a closed market or a complete empty schedule. Preserve absence as unknown. Session write failures are printed, not emitted as a dedicated collector event; do not claim schedule completeness from row count.
- Keep source occurrence identity as epoch plus logical record ordinal. Do not deduplicate by semantic slot or impose a false unique key. Preserve exact row order.

#### Symbol specifications: 35 columns, time-stamped change observations

- Namespace `hfm-mt5-symbol-specifications-v1`; exact 35-column header from `WriteSymbolSpecification`; exact direct run-root path `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/symbols.csv`. Every row must carry exact XAUUSD.
- Reasons are `RUN_START` and `SPECIFICATION_CHANGED`. The collector writes once at startup, then only when its selected `BuildSpecFingerprint` property set changes. It is event-triggered, not fixed cadence; preserve each source occurrence and never deduplicate equal fingerprints.
- Keep `observed_server_time_calculated` (TimeTradeServer), `last_quote_server_time` (TimeCurrent) and `quote_time_server` (the symbol's MqlTick.time when `has_tick=true`) as distinct raw fields. TimeCurrent can reflect any Market Watch symbol. It is not XAUUSD quote-freshness proof. Do not infer UTC or combine these clocks.
- `has_tick=false` is represented by empty `bid`, `ask` and `quote_time_server` strings; these become NULL only under that explicit flag. With `has_tick=true`, parse the three fields. Empty never means numeric zero. Preserve raw description/path/currency strings and enum-name strings; parse integer flags/levels and exact decimal strings without float conversion.
- `spec_fingerprint` is an opaque uppercase SHA-256 change token over a selected internal property string, not the archive hash or a hash of the visible row. The fingerprint input includes properties absent from the CSV, while several visible dynamic fields are excluded. Validate its 64-hex syntax and preserve it; do not recalculate it from the 35 columns.
- Tick-value, Bid/Ask and quote-time fields are observed only when startup or another selected fingerprint field triggers a row. A change in one of those excluded fields alone does not cause a new observation. This CSV is not a tick-value history or quote feed. Specifications are time-bound; do not apply a later row retrospectively.

#### Storage and challenge

Add two exact contracts with XAUUSD row scope, fixed filenames and run-folder binding; two typed fact/quality table pairs; two callbacks through the existing bounded auxiliary writer; and two explicit dispatcher routes. No row-level `run_id` or manifest binding is to be invented because both files already carry symbol identity and their verified key supplies run identity. Facts use `(source_epoch_id,data_record_ordinal)`; session slot and fingerprint are domain fields only. A header-only session file is a valid zero-row source with unknown schedule completeness.

**Failure modes:** truncating overnight session seconds; interpreting `00:00` as zero duration; conflating QUOTE and TRADE; treating a schedule as observed liquidity; treating API termination as a proven empty schedule; applying today's contract to old observations; recomputing the fingerprint from visible CSV columns; mistaking it for an archive digest; merging TimeCurrent and symbol tick time; or coercing has_tick empty sentinels to zero.

**Overkill:** collector changes to add IDs, extra timestamps or session counts; a generalized calendar framework; a new transaction manager; a second writer; event bus; permanent Parquet mirror.

Synthetic acceptance must cover exact MQL header parity, exact path/run binding, XAUUSD-only rows, all seven days and both session types, zero-based indices, midnight-ending rows with `from > to` and raw `to=0`, display strings, empty-file uncertainty, repeated occurrences, all 35 specification fields, reason and fingerprint rules, nullable tick payload, raw clocks/enums, Decimal/integer/boolean validation, append/no-op, malformed source rollback and ten-family dispatcher initialization. This does not authorize LIVE ingestion, production worker/database/report or SLO acceptance. See PRD §17.66.

Primary MQL5 references: [SymbolInfoSessionQuote](https://www.mql5.com/en/docs/marketinformation/symbolinfosessionquote), [SymbolInfoSessionTrade](https://www.mql5.com/en/docs/marketinformation/symbolinfosessiontrade), [AlgoBook session schedules](https://www.mql5.com/en/book/automation/symbols/symbols_sessions), [TimeToString](https://www.mql5.com/en/docs/convert/timetostring), and [symbol properties](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants). The API reference says session dates should be ignored and provides a `00:00` end example; the adapter preserves that value without inventing a next-day marker.



### 16.8.67 Sessions and symbol-specification adapters: implementation staged, pinned-host validation pending (2026-11-19)

The two v1.06 families are implemented in `sessions_storage.py` and `symbol_specifications_storage.py`, registered under the exact ten-family dispatcher. The shared registry/path contract and writer allow-list are updated. Each family has its own typed fact and occurrence-quality table, with source occurrence identity `(source_epoch_id,data_record_ordinal)` and no semantic-key deduplication.

The focused test module checks MQL header parity, exact run-root path binding, row-level XAUUSD scope, all weekday/session types and index bounds, a raw midnight end (`from > to`, `to=0)), specification decimal/enum/nullable tick semantics, opaque fingerprint preservation, duplicate append, no-op replay and CRC rollback after an Appender flush.

The session rules were corrected against the official MQL5 Reference: returned values are seconds from midnight and their date should be ignored; the documented example includes an end at `00:00`. The adapter preserves the numeric and display fields independently and assigns no unsupported next-day marker. Citations are in PRD §17.66.

**Pinned-host validation pending.** The preceding 474/474 host result predates these families. Run the new focused module, ten-family dispatcher tests and complete warning-visible research suite on the pinned host. No LIVE ingestion, production worker/database/report or SLO is authorized. The active MQL5 collector and Common Files are unchanged. See PRD §17.67.


### 16.8.68 Sessions and symbol-specification adapters: pinned-host synthetic acceptance (2026-11-19)

The operator pulled tested code head `2c1396f85f97ed4b177af0dab658d897890c6ff7` and passed the pinned-host gates:

- Session/specification adapter module: **18/18** in **1.877 s**.
- Ten-family source dispatcher: **6/6** in **0.912 s**.
- Complete warning-visible research suite: **492/492** in **31.654 s**.

The commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The full suite emitted its expected malformed-UTF-8 negative-path diagnostic, completed with `OK`, and exited **0**. This supersedes the pending validation status in §16.8.67.

Accepted synthetic scope covers the exact v1.06 source headers and source-path/run/XAUUSD binding; session weekday/type/index validation and preservation of raw seconds plus display strings, including `to=0`; all 35 symbol-specification fields, exact Decimal/nullability handling and opaque uppercase fingerprint; baseline/append/no-op occurrence behavior; CRC rollback after a flushed Appender batch; and registration/initialization of all ten exact source-family writers.

This is operator-run pinned-host software regression evidence, not GitHub CI. The fixtures use temporary synthetic archives and disposable DuckDB databases. It does not accept or imply LIVE ingestion, schedule completeness, live quote freshness, production worker/database/report operation or a throughput/freshness SLO. No LIVE rows were admitted, and the active MQL5 collector, MT5 terminal, Common Files, raw archive and production research database were not modified.

### 16.8.69 JSON snapshot object and child lineage: design decision and challenge (2026-11-19)

**Decision:** normalize the existing `xauusd.market-state.v1` publisher archive as one immutable JSON parent object plus pointer-addressed child occurrences. This is a distinct JSON adapter, not a CSV namespace or an eleventh source-family dispatcher route.

#### Source identity and verification

The exporter is `JollaXauusdSnapshotExporter.mq5`; the publisher validates the closed READY handoff, exact bytes, payload digest, schema and semantic safety contract before atomic publication. The SQLite `snapshot_objects` table is the immutable object inventory. Its identity is:

`snapshot_object_id = SHA256("snapshot\\0" + snapshot_id + "\\0" + uncompressed_payload_sha256)`

The archive path is `snapshots/real/HFMarketsKE-Live2/<uncompressed_payload_sha256>.json.gz`. The digest in the path is the SHA-256 of the original JSON payload bytes; it is not the gzip-container digest. The catalogue row records payload size, account mode, server, schema version, publication time and archive path.

The exporter manifest has `payload_sha256`, while the packet's optional `snapshot_hash_sha256` is required to be absent/null/empty. The normalized parent hash therefore comes from the independently verified catalogue/archive bytes. The publisher explicitly supplies `run_id=None`; the exporter run suffix embedded in `snapshot_id` is opaque and must not be parsed into the collector's run namespace. No parent/previous-snapshot ID exists in the packet, so each snapshot is an independent parent of its JSON children. The publisher's current semantic validator checks quote numbers using Python `int`/`float`; do not pass it a `Decimal` parse tree. First validate the original bytes with the existing decoder/schema/semantic validator; after success, parse the same verified bytes a second time with `parse_float=Decimal` for lossless child serialization, applying duplicate-key and non-finite rejection in both passes.

For each selected catalogue row, the adapter must require null run ID, `real` account mode, exact `HFMarketsKE-Live2`, schema version `xauusd.market-state.v1`, valid object-ID formula, lowercase 64-hex payload hash, byte count 1..2,000,000 and the exact canonical archive path. Resolve beneath the configured archive root with no symlink/path traversal; verify regular-file identity before/during/after read; stream gzip through EOF/CRC; check uncompressed size and SHA-256; reject duplicate JSON keys and non-standard numeric constants; parse decimal tokens with `Decimal`; and apply both JSON Schema and the publisher's existing semantic validator. Cross-check the embedded HFM, real, server, XAUUSD, snapshot ID, schema, capture clock and contract fingerprint. The adapter reads only already catalogued objects; orphan registration/repair remains explicit reconciliation work.

#### DuckDB lineage model

Use two family-specific tables:

1. `snapshot_object_facts`: one parent row keyed by `snapshot_object_id`, with a unique `snapshot_id`, exact payload SHA-256/size, canonical archive path, schema, account/server/symbol, raw broker-server capture time, decision-scope fields, contract fingerprint, data-quality status, catalogue publication timestamp and extracted child count. A second hash for an existing snapshot ID is a conflict.
2. `snapshot_json_occurrences`: one row for every schema-defined array element, recursively, plus the five timeframe `forming_bar` singleton objects. Columns: parent object ID, repeated parent payload SHA-256, exact RFC 6901 JSON Pointer, containing-array pointer, nullable zero-based array index, constrained child family, value kind and deterministic compact JSON value. PK is `(parent_snapshot_object_id,json_pointer)`; the parent object ID/hash are jointly foreign-keyed.

Extract every list element in the exact v1 JSON tree. This includes five timeframe completed-bar arrays (currently 5 × 64), measurements, nested measurement input references, quality issues, external macro/event/news entries, provenance source/calculation references, timeframe raw-chunk references and tick raw-chunk references. The schema leaves the event record's `consensus`, `previous`, `revised_previous` and `actual` object contents open-shaped; recursively preserve arrays below those objects as `external_context_nested_value`, without guessing their internal domain schema. Add each forming bar at `/bars/{timeframe}/forming_bar` with null array index/collection pointer. Empty arrays create no child rows and do not imply the underlying external activity or raw data is absent.

Use RFC 6901 key escaping and canonical zero-based array-index tokens. Pointer/index identity is local to one immutable parent; repeated bars, measurement names, event IDs or references across different snapshots are distinct. The exact parent hash is repeated on every child so a child cannot be detached from the bytes it describes. `value_json` is an extracted compact representation with exact Decimal tokens; the content-addressed gzip archive remains the original-byte source of truth.

This stage intentionally uses one lineage-occurrence table rather than one physical table per JSON field. The JSON schema and original child object remain preserved; typed analytical projections are a later query-driven decision. Do not add source epochs, CSV ordinals, checkpoint rows or a JSON route to `source_family_dispatch.py`.

#### Transaction and replay

The parent and all children are written within one caller-owned DuckDB transaction; this adapter never opens/commits a connection or modifies the SQLite catalogue. Persisted verification proves parent object/hash identity, exact child count, unique JSON pointers, index/pointer-to-source-value agreement and parent hash foreign-key agreement before the caller can commit. Replaying the exact same object is a no-op. Conflicting snapshot ID/hash, changed metadata, duplicated pointer, changed source bytes or any child-write error fails the whole object transaction. No partial parent or child rows survive.

#### Plan challenge

- **Failure risks:** hash the reserialized JSON instead of the original bytes; trust the gzip path/name without validating contents; confuse compressed and decompressed hashes; invent a collector run ID from the opaque snapshot ID; treat snapshots as a parent chain; collapse array items by semantic fields; omit nested references; conflate pointer and array index; forget JSON Pointer escaping; or accept a catalogued object whose archive has changed.
- **Overkill:** per-field tables, generic document-database infrastructure, duplicate full payloads on each child, source-path epochs/checkpoints, CSV dispatcher routing, autonomous orphan repair, parent-chain inference, services or event buses.
- **Still open:** this is not the serialized ingestion worker, a cross-family join, LIVE admission/coverage, production DuckDB, a descriptive LIVE report, restore/rebuild or an SLO.

#### Synthetic validation matrix

Cover catalogue and object ID identity, exact archive path, null run ID, HFM LIVE/XAUUSD scope, schema and publisher semantic checks, duplicate/non-finite JSON, safe file opening and replacement detection, gzip EOF/CRC and exact digest/size, maximum payload boundary, Decimal roundtrip, RFC 6901 escaping, all array families and nested arrays, five timeframe/forming-bar lineage, repeated value preservation, idempotent replay, snapshot ID/hash conflict, persisted parent/child hash and count checks, and rollback after an injected child failure. Run focused JSON-lineage tests and the complete warning-visible research suite on the pinned host.

No exporter or collector source is changed. No Common Files, published folder, raw archive or production database is read or modified by the synthetic unit tests.

### 16.8.70 JSON snapshot lineage adapter: implementation and host acceptance (2026-11-19 / 2026-11-20)

`json_snapshot_storage.py` implements the §16.8.69 design as a separate immutable-object adapter, not a CSV dispatcher route.

It reads exact LIVE/schema rows from SQLite with `mode=ro`, requires the exporter catalogue's null `run_id`, verifies deterministic parent identity and the exact canonical path, opens the gzip without following symlinks, checks file identity before/during/after read, streams through EOF/CRC and verifies decompressed byte count plus SHA-256. The catalogue and archive are never modified.

The JSON is decoded first with the publisher's existing duplicate-key/non-finite decoder and validated against the exact v1 JSON Schema and semantic contract. Because that validator expects Python `int`/`float`, the same verified bytes are then parsed a second time with `Decimal`; float overflow is rejected before schema traversal. The production projection reparses the verified bytes with `Decimal` for exact serialization. The lower-level extractor also accepts finite Python floats from already-decoded JSON mappings, serializes them with compact standard JSON formatting and rejects non-finite floats; this does not change the production Decimal path.

The extractor traverses all arrays recursively, including nested arrays inside open-shaped external event/news values, and separately records each of the five `forming_bar` singleton objects. It stores parent object ID/hash, RFC 6901 JSON Pointer, collection pointer, zero-based array index, child family, JSON kind and compact value JSON. Pointer/index resolution is checked against the parsed payload. Bounds are 128 JSON levels, 100,000 child occurrences and 8 MB aggregate projected child JSON, after the 2 MB original-payload cap.

`snapshot_object_facts` and `snapshot_json_occurrences` are separate DuckDB tables with parent/hash composite foreign-key lineage and pointer uniqueness. `write_snapshot_projection()` checks two fully consumed `txid_current()` reads to require an explicit caller-owned transaction before it writes parent/children, proves exact persisted parent/child equality and accepts only identical replay as NOOP. It never commits, advances CSV checkpoints or mutates SQLite. Twenty-five focused synthetic tests are present after the finite-float regression case was added in `tests/test_json_snapshot_storage.py`.

**Pinned-host synthetic acceptance PASS; exact results are recorded in §16.8.72.** The test evidence is operator-run, not from the remote edit session. No archive, catalogue, published JSON, Common Files, MT5 terminal, exporter/collector source or production DuckDB was touched. This is not LIVE normalization or production worker acceptance.


### 16.8.71 JSON snapshot occurrence serializer boundary fix: host acceptance recorded (2026-11-20)

The first pinned-host run at base head `4aec963d18bef0452e6416ca44d564b7d41d9a84` produced 23/24 focused cases passing and one error in the forming-bar singleton test. The fixture passes a decoded packet containing Python floats directly to `extract_snapshot_occurrences()`; the canonical serializer and value-kind classifier previously supported only `Decimal` and integers. The focused command stopped the shell before the complete research suite, so no full-suite result exists for that run.

The extractor now serializes finite Python floats as compact JSON numbers and labels them `NUMBER`, rejecting non-finite floats. The production archive projection still validates using the publisher's existing decoder and reparses the original verified bytes with `Decimal`; exact production decimal preservation is unchanged. One regression case covers finite float serialization and non-finite rejection. The focused module now contains 25 tests.

**Pinned-host synthetic acceptance PASS is recorded in §16.8.72.** This change is not LIVE ingestion or production-worker acceptance.


### 16.8.72 JSON snapshot lineage adapter: pinned-host synthetic acceptance (2026-11-20)

At tested code head `d530e192c1a0a38f3e729479252f6e2be47fea40`, the pinned Ubuntu host passed the focused JSON snapshot lineage module **25/25** (5.480 s) and the complete warning-visible research suite **517/517** (36.127 s). Both invocations used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 ERROR line is expected negative-path fixture output. Both test commands completed successfully and the shell exited **0**.

This accepts synthetic adapter behavior, including finite-float support for direct extractor inputs and exact Decimal preservation in the verified production projection path. It is operator-run host evidence, not GitHub CI. It does not prove HFM LIVE ingestion/coverage, a serialized production worker, production `research.duckdb`, LIVE reporting, restore/rebuild, or an SLO. No LIVE snapshot, exporter/collector, terminal, Common Files, raw archive/catalogue, published LIVE directory or production database was modified. Worker design/authorization and LIVE admission remain separate gates.

**Repeat host verification after documentation-only pull (2026-11-20):** The operator then pulled branch HEAD `e25acbaaa0bbf86f99ad10047dd96c3c6b759c8f` and reran both gates. The implementation and test file blob hashes were unchanged from tested code head `d530e192c1a0a38f3e729479252f6e2be47fea40`. The focused module again passed **25/25** in **5.711 seconds**; the complete research suite again passed **517/517** in **37.276 seconds**. Both commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared, the malformed-UTF-8 diagnostic remained expected negative-path output, both suites ended `OK`, and exit code was **0**. This is a repeat of the same code-level synthetic acceptance after a docs-only update, not a new code change or LIVE/production validation.



### 16.8.73 M11.1 serialized normalized-ingestion worker: architecture audit and challenge (2026-11-20)

**Design-only. No worker code exists or is added by this section.** This audit establishes orchestration responsibilities from the concrete modules already present.

#### Existing components and exact ownership

| Component | Existing responsibility | Worker boundary |
|---|---|---|
| `ingest.py` | Reads MT5 Common Files and writes raw gzip/SQLite catalogue | Separate raw-archive producer. Never invoke or modify from normalized worker |
| `catalogue_snapshot.build_path_snapshot()` | Read-only single-path SQLite metadata snapshot; closes SQLite before immutable archive verification; baseline/append/reconciliation inputs | Worker supplies one validated key and accepted checkpoint |
| `source_admission.apply_snapshot()` | Owns CSV transaction; validates state, invokes fact callback, checks write counts, commits events/control/checkpoint atomically | Worker calls once per CSV path; must not open an outer transaction |
| `source_family_dispatch.py` | Explicit ten-namespace callback selection and schema setup | Worker supplies `write_source_family_facts`; dispatch owns no transaction |
| Ten CSV family writers | Bounded parsing, validation, sequential Appenders and typed occurrence/fact writes | One source path per call; adapter never commits |
| `duckdb_writer_lock.py` | Non-blocking process-lifetime Linux flock and locked connection context manager | One worker process holds it for the full run; connection closes before release |
| Existing process restart/SIGKILL tests | Primitive-level restart, reconciliation and transaction crash behavior | Reuse as regressions, but add true orchestration tests |
| `json_snapshot_storage.py` | Separate immutable JSON parent/child projection and exact replay | Worker owns one explicit transaction per JSON snapshot; JSON is not a CSV route |
| `snapshot_reconciliation.py` | Separate read-only audit and explicit archive/catalogue reconciliation | Operator workflow only; never auto-run from worker |

#### Worker lifecycle

Use one finite invocation with this order:

1. Validate explicit paths and exact `LIVE` / `HFMarketsKE-Live2` configuration. Require an existing regular DuckDB file, initialized schema and archive/catalogue roots. The lock helper can create a missing DuckDB file through `duckdb.connect()`; worker preflight must prevent accidental database creation. Schema creation belongs to a separate setup command.
2. Acquire the process lock before opening the sole read-write DuckDB connection. Retain both for the finite run. No raw fork, parallel writers or concurrent external read-write connections.
3. Read a bounded page of source path heads joined to run metadata via a read-only SQLite inventory API. Map every candidate against exactly one of the ten `SOURCE_CONTRACTS`, then re-run `validate_source_key()`. Do not scan Common Files or invoke the raw ingestor.
4. Load one consistent control/checkpoint view through a public admission-progress API. Existing `_load_control()` / `_load_checkpoint()` are private; the worker must not duplicate their SQL or infer missing state. Quarantined/inconsistent paths remain blocked.
5. Build and verify one path snapshot. Call `apply_snapshot()` with `write_source_family_facts`; the admission function starts and commits its own transaction around the callback and checkpoint.
6. Process each run's manifest before its clock samples. The current clock writer depends on the exact current VERIFIED_XAUUSD manifest projection inside its admission transaction. Missing/lost manifest scope blocks clock ingestion.
7. Read bounded pages of exact JSON snapshot rows from the read-only SQLite catalogue. The current JSON reader materializes up to 500,000 rows; keyset paging is required before orchestration. Verify/build one projection outside the DuckDB transaction; then `BEGIN`, call `write_snapshot_projection()`, and `COMMIT` or `ROLLBACK` that one parent/child object.
8. Emit terminal-only structured counts and exit status, close DuckDB, then release the process lock.

The first worker is not a daemon. A future scheduler may invoke the finite process, but scheduling/cadence and deployment are distinct decisions.

#### Durable progress and transaction map

- **CSV:** `source_path_control`, active source epoch, `source_path_checkpoints` and `source_admission_events`. The adapter's `FactWriteResult` must account for all expected occurrence ordinals and quality classifications. No worker-managed cursor or queue is added.
- **JSON:** `snapshot_object_facts` plus the complete `snapshot_json_occurrences` set. The immutable object identity and full exact replay check are the done-set; no snapshot timestamp watermark, opaque snapshot-ID ordering or parent chain is invented.
- **Transaction:** one CSV path per `apply_snapshot()` transaction; one JSON snapshot per explicit caller-owned transaction. No transaction spans multiple independent paths/snapshots. Catalogue reads and archive decompression happen before their DuckDB write transactions where the existing APIs allow it.
- **Scanning:** deterministic bounded keyset pages, but no persisted last-key watermark. Each one-shot run starts a new full/overlapping catalogue scan. A head inserted behind an in-memory page cursor is picked up by the next full scan; durable per-path/object identity makes repetition safe.
- **Backpressure:** one immutable source object at a time; existing writer batch cap remains 4,096; no in-memory unbounded row queue. Catalogue candidate page sizes are capped and measured.

#### Required API gaps before worker code

1. A read-only bounded CSV inventory API over `runs` + `source_path_heads` does not exist. `build_path_snapshot()` requires a caller-supplied path key.
2. A read-only bounded/keyset JSON catalogue reader does not exist. `read_catalogued_snapshot_rows()` returns all selected rows up to 500,000 in one tuple.
3. The public admission state read API does not exist. Current control/checkpoint loaders are private functions.
4. `apply_catalogue_failure()` explicitly permits only the tick namespace and tick filename, while the dispatch registry supports ten CSV source families. Generalized integrity quarantine and transient-I/O classification are required.
5. The CSV storage initializer and JSON storage initializer are separate. A versioned schema preflight/explicit setup path must verify and initialize both before any worker run; the worker itself must not mutate schema.
6. JSON archive errors have no dedicated durable quarantine ledger. Initial behavior should report candidate failures, return non-zero and retry on a later scan without partial persistence. Do not invent a queue as a shortcut.
7. Test-only `_worker_main` helpers are not integrated worker code. Integrated crash and retry tests must execute the real inventory/dispatch lifecycle.

#### Crash/acknowledgement matrix

| Boundary | CSV path | JSON snapshot |
|---|---|---|
| Before object transaction | No facts/checkpoint change | No parent/child change |
| After Appender/child flush, before COMMIT | DuckDB rolls back complete path transaction | DuckDB rolls back parent and all children |
| COMMIT before worker output/ack | Accepted checkpoint and facts are durable together; next scan is NOOP | Parent and complete children are durable; next scan is exact NOOP replay |
| Corrupt/unsafe archive | Persist integrity quarantine without changing accepted checkpoint; transient availability errors remain retryable | Reject candidate; no parent/children, visible non-zero result |
| DB/disk/commit error | Stop process; do not continue with uncertain writer state | Stop process; do not continue with uncertain writer state |

The prior SIGKILL tests cover primitive-level CSV crash boundaries. They do not yet prove these outcomes through the production worker inventory and dispatch loop. JSON needs the equivalent worker-level pre-COMMIT and post-COMMIT-before-ack kill tests.

#### Challenge result

Do not add Redis/Kafka, distributed queues, async fan-out, multiple DuckDB writers, a generic event bus, second checkpoints, a daemon, automatic reconciliation or automatic repair. Do not combine CSV and JSON identity models. Do not let the worker create databases, initialize schema, touch Common Files, mutate SQLite, or swallow errors and return success.

**M11.1 decision:** close the bounded discovery, public state-reader, generalized quarantine and schema-preflight prerequisites first. Then build a finite one-shot worker against a disposable file-backed DuckDB database. Synthetic integrated replay/crash tests, bounded resource profile and independent restore/rebuild are mandatory before a separate LIVE-ingestion authorization review. No production `research.duckdb`, LIVE ingestion, scheduling, reporting or trading is authorized by this design.


### 16.8.74 M11.2 serialized-ingestion prerequisites (2026-11-20)

**Implementation and pinned-host synthetic validation accepted (operator-run, 2026-11-20; code head `f03ea2d`).** The prerequisites now provide:

- A read-only CSV source-path inventory with a 512-item page maximum, exact ten-family HFM LIVE/XAUUSD scope and keyset order that places a run's manifest before its clock samples.
- A separate read-only JSON catalogue pager with a 256-item maximum, deterministic (snapshot_id, snapshot_object_id) cursor and duplicate-snapshot detection across page boundaries. The worker must not call the legacy bulk selection API.
- A public consistent admission-state reader for UNSEEN, ACTIVE and QUARANTINED, including control/epoch/checkpoint/event integrity checks.
- A typed catalogue-integrity failure wrapper that accepts only CatalogueIntegrityError; transient catalogue-unavailable and filesystem failures remain retryable and cannot be persisted as quarantine through the worker API.
- An explicit pristine-database schema initializer for all ten CSV families plus JSON, a non-mutating schema-version/table/column fingerprint preflight, and an existing-file guard. An unversioned non-empty database is refused, not silently adopted.

The inventory and state APIs are read-only. SQLite is not modified. The CSV transaction remains owned by apply_snapshot(); the JSON transaction remains caller-owned around one parent/child write.

**Pinned-host result (operator-run, synthetic software tests):** at code head `f03ea2d`, the operator ran the 14-test M11 prerequisite module (**14/14**, 0.718 s), the JSON storage module (**28/28**, 6.707 s), and the complete research suite (**534/534**, 44.161 s). All commands used the pinned Python environment with `-B -W always::ResourceWarning`; no ResourceWarning was emitted. The full suite printed its expected malformed-UTF-8 and dry-run error-path fixture diagnostics, then ended `OK`; the enclosing command reached `M11.2 VALIDATION COMPLETE` (exit code 0). The focused counts are subsets of the 534-test complete suite, not additional unique tests.

The cross-page duplicate regression deliberately inserts a second otherwise-valid row into its disposable SQLite catalogue to model pre-existing corruption. The supported `archive_published_snapshot()` writer correctly refuses the same `snapshot_id` with a different SHA-256; that conflict protection remains unchanged.

This accepts the M11.2 prerequisite slice at its tested synthetic software scope. It is not CI, LIVE ingestion, production-database acceptance, or integrated-worker acceptance.

The worker loop, process-kill worker matrix, independent rebuild and SLO remain future work. No LIVE ingestion or production database is authorized.


### 16.8.75 M11.3 serialized normalized-ingestion worker: implementation plan and challenge (2026-11-20)

**Worker design only; prerequisite code is committed, but its new tests still need pinned-host execution.** M11.2's bounded inventory, admission-state reader, typed CSV integrity quarantine and JSON keyset pager passed pinned-host synthetic validation at tested code head `f03ea2d`: 14/14 prerequisite tests, 28/28 JSON storage tests and 534/534 complete research tests. The schema/error-class commits are newer and are not covered by those counts.

#### Scope and ownership

Add one finite CLI module, `normalized_ingestion_worker.py`, under `research/tools/xauusd_market_data/`. It requires explicit `--catalogue`, `--archive-root` and `--database` paths. Scope is not configurable: exact LIVE / HFMarketsKE-Live2 / XAUUSD and the current ten CSV source contracts plus registered JSON snapshots only.

The worker:
- consumes only immutable gzip archives and read-only SQLite catalogue APIs;
- owns one process-lifetime `DuckDBWriterLock`, one read-write DuckDB connection and one active object;
- calls `read_source_path_inventory_page()`, `read_source_path_state()`, `build_path_snapshot()`, `apply_snapshot()` and `write_source_family_facts()` for CSV;
- calls `read_catalogued_snapshot_page()`, `build_snapshot_projection()` and `write_snapshot_projection()` for JSON;
- emits one terminal JSON summary and per-candidate stderr diagnostics, without persistent logs/files.

It never reads Common Files, invokes the raw archiver, writes SQLite, initializes or migrates DuckDB, reconciles quarantine, repairs archives, parallelizes writes or adds another checkpoint. The caller explicitly initializes a disposable database before running the worker. There is no default DB path and no production DB authorization.

#### Prerequisite implementation and measured schema baseline

The two compatibility fixes are committed at code head `f7d14fe0c1c9435ebfb5d8996735c8f212b624fa` (initial implementation `33299b7d259b1957eef8b1853ae916a001cf385d`). Pinned-host validation is pending.

The memory-only probe confirmed the pinned DuckDB runtime is **2.0.0**. The exact expected main-table set contains 29 tables including `normalized_store_schema`; the combined metadata contains **342 columns** and **514 constraints** (306 NOT NULL, 152 CHECK, 29 PRIMARY KEY, 24 FOREIGN KEY and 3 UNIQUE). The actual `duckdb_constraints()` result did not expose `is_deferred`. The canonical measured fingerprint is `094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`.

Schema v2 pins that runtime and fingerprint, requires the exact table set, and verifies both live metadata and the stored marker against the constant. The initializer refuses DDL drift before inserting the marker; version 1 is rejected without migration. JSON reads now distinguish `SnapshotCatalogueUnavailableError` and `SnapshotArchiveUnavailableError` (both retain `SnapshotLineageError` ancestry), classified by SQLite result code/filesystem errno. Missing archives and malformed or contradictory immutable objects remain integrity failures. Tests now cover same-columns/removed-PK, BUSY versus CORRUPT, archive permission/EIO and missing-archive behavior, but these new tests have not yet run on the pinned host.

DuckDB 2.0's [constraint metadata function](https://duckdb.org/docs/2.0/sql/meta/duckdb_table_functions) exposes the definitions and constrained columns; its [constraint semantics](https://duckdb.org/docs/2.0/sql/constraints) explain why these constraints are part of the writer contract.

**Pinned-host acceptance PASS (operator-run, 2026-11-20):** at branch head `95bbf158db37800e071c6839d91e395f613a0454`, DuckDB runtime assertion passed at 2.0.0; M11 prerequisites **15/15** (0.935 s), JSON snapshot storage **32/32** (7.728 s), complete warning-visible research suite **539/539** (40.595 s). All suites ended `OK` and exit code was 0. No ResourceWarning appeared. The malformed-UTF-8 diagnostic was expected negative-path output. Focused counts are subsets of the full suite. This validates the schema-v2 and typed JSON error prerequisites only; it does not validate or authorize a worker, LIVE ingestion or production database.

#### Worker flow

**Startup:** validate explicit existing paths; call `require_existing_database_file()` before any DuckDB open; require exact pinned DuckDB 2.0.0; enter `locked_duckdb_connection()` so the non-blocking flock is acquired before the sole RW connection; run constraint-aware `preflight_normalized_store()` while holding the lock. No fallback initialization or migration. On exit, close the connection before release; never unlink the sidecar.

**CSV sweep:** iterate bounded keyset pages from page one. Per key, read public source state: UNSEEN means baseline; ACTIVE supplies its exact checkpoint; QUARANTINED is reported and skipped; inconsistent history is a candidate failure without repair. Build/verify outside a DuckDB write transaction. Only `CatalogueIntegrityError` may call `apply_catalogue_integrity_failure()`; `CatalogueUnavailableError` remains retryable and never quarantines. Pass a verified `SnapshotBundle` to `apply_snapshot()` with a fresh UUID and `write_source_family_facts`; do not wrap the CSV call in another transaction.

**Manifest gate:** inventory order places manifest before clock but does not itself prove scope. Keep one current-run context because sorted run IDs group all paths contiguously; reset when the run ID advances and preserve it across pages. Assert run-ID monotonicity. Open one current-run in-memory gate only after the manifest admission action is BASELINE/APPEND/NOOP and `get_verified_xauusd_manifest_scope(db, run_id)` returns a current active, non-quarantined VERIFIED_XAUUSD projection matching its accepted checkpoint. DEFER, failed, missing, quarantined or unverified manifest means clock is blocked, even if an older verified projection exists. The clock writer's existing in-transaction binding check remains authoritative. After rollback, classify `ClockManifestScopeError` as retryable dependency-blocked (exit 2); classify `ClockManifestEpochChangedError` and `ClockSampleSequenceError` as integrity/policy failures (exit 1) requiring operator review. Never auto-reconcile them; any unrecognized writer exception is fatal (exit 3).

**JSON sweep:** use only bounded `read_catalogued_snapshot_page()` calls. Build and verify one complete projection before `BEGIN`; then one explicit worker-owned transaction around `write_snapshot_projection()`. Exact existing projection is NOOP. Candidate lineage/archive errors are visible and leave no partial parent/children; retryable I/O is classified separately. No JSON quarantine/ledger is added.

**Page and candidate errors:** a page-level error means no trustworthy next cursor. Stop that inventory stream without guessing a cursor or quarantining an unidentifiable key; the independent stream may still run if DuckDB is healthy. A candidate-level error can be reported while continuing independent candidates. A DuckDB write/commit/rollback error or unknown transaction outcome stops the entire process immediately.

**Moving catalogue:** page reads are short independent SQLite transactions, not one global snapshot. A new candidate inserted behind the current in-memory cursor may be missed until the next full invocation. Each new invocation starts at page one and relies on durable CSV checkpoints and JSON parent/child identities. Do not persist a last-key watermark.

#### Exit and summary contract

Emit one JSON summary line to stdout and candidate diagnostics to stderr only. Include scope, schema version, page/candidate counts, CSV action counts, JSON INSERTED/NOOP counts, DEFER/quarantine/blocked/dependency counts, retryable/integrity failures, per-stream completion, elapsed milliseconds, exit status and an explicit `not_global_snapshot` indicator.

| Exit | Meaning |
|---|---|
| 0 | Both streams exhausted; all discovered candidates admitted or exactly replayed; no defer, dependency block or failure |
| 1 | Integrity/policy incomplete: quarantine, existing quarantine, scope/state conflict, archive/catalogue contradiction or JSON lineage conflict |
| 2 | Retryable/deferred: transient I/O/busy, CSV DEFER or unverified manifest dependency |
| 3 | Fatal: invalid path/config, version/preflight/lock failure, DuckDB write/commit/rollback failure or unexpected internal error |

Exit 3 takes precedence; otherwise exit 1 takes precedence over 2. Preserve every category in the summary. DEFER is never counted as successful ingestion. Fatal writer errors stop immediately; integrity/retryable candidate failures may continue on independent candidates only after the owning API has returned/rolled back safely.

#### Test and delivery plan

1. Extend schema tests for required PK/UNIQUE/FK/CHECK/NOT NULL metadata and v1 rejection; add JSON transient-vs-integrity classification tests.
2. Implement a testable worker core and a narrow CLI. Do not expose scope or page-size overrides.
3. Build integration fixtures using an actual temporary SQLite catalogue, immutable gzip files and a temporary file-backed DuckDB database initialized with the explicit setup API. The subprocess harness must execute the real worker, not pass prebuilt PathSnapshots directly to `apply_snapshot()`.
4. Verify exact scope, all ten writer routes, bounded paging, repeated full scans, page-level stop behavior, candidate-level continuation, manifest gate across page boundaries, DEFER, quarantine, transient retry, JSON insert/replay and all exit codes.
5. Kill real worker subprocesses at CSV/JSON pre-COMMIT and post-COMMIT-before-summary boundaries. CSV pre-COMMIT injection belongs inside the in-transaction fact callback; CSV post-COMMIT injection occurs after `apply_snapshot()` returns. JSON hooks surround its worker-owned COMMIT. Hooks are internal test injection only, never CLI flags or environment-controlled production failpoints.
6. Re-run focused gates and the complete `test_*.py` research suite under the pinned interpreter with `-B -W always::ResourceWarning`. No persisted test output/log/cache artifacts.

#### Self-challenge and rejected complexity

- Sorting manifest before clock is insufficient; require a per-run gate tied to the current accepted manifest projection and make DEFER close that gate.
- A page error cannot be skipped safely because no trustworthy cursor is returned. Stop that stream; do not infer a path from error text.
- The scan is not a point-in-time snapshot. Report that limitation; the next page-one sweep is the recovery mechanism for arrivals behind the cursor.
- Matching columns alone does not prove uniqueness/referential constraints. The live constraint fingerprint must match a checked-in expected schema-version fingerprint, not merely a marker produced from the same live DDL.
- Broadly catching adapter/DuckDB exceptions and continuing could hide an uncertain transaction. Only typed, already-rolled-back candidate errors may continue; unknown writer/database errors are fatal.
- A permanent JSON error table, Redis/Kafka, queues, a daemon, async fan-out, extra checkpoints, auto-reconciliation or automatic archive repair add no justified correctness property and are rejected.
- An unbounded per-run manifest map would undermine the bounded-memory goal. Inventory order groups every run contiguously, so one current-run state is sufficient and bounded.
- M11.3 synthetic worker success does not prove independent rebuild, restore, production-scale resource bounds or cadence-derived SLO. Those remain a later acceptance gate before any separate LIVE-ingestion review.

**Decision:** close schema/error-taxonomy blockers first, then implement one serial one-shot worker and its real subprocess acceptance tests. This section authorizes no LIVE ingestion, production normalized database, scheduler, reporting or trading.

### 16.8.76 M11.3 worker implementation staged; acceptance pending (2026-11-20)

The schema-v2 and typed JSON I/O prerequisites are pinned-host accepted as recorded in §16.8.75. The worker and worker-specific tests have since been committed at `0181d129475cdc13c866827a3a08aac85c4a2d87`; **no pinned-host results exist yet for this newer code**.

`normalized_ingestion_worker.py` is a finite explicit-path CLI plus testable `run_worker(config)`. It validates the existing database before any DuckDB open, acquires the existing nonblocking process lock before its one RW connection, and runs schema-v2 preflight under that lock. It performs bounded CSV then JSON sweeps only. CSV retains `apply_snapshot()` transaction ownership; JSON gets one worker-owned parent/child transaction. It preserves typed retryable-vs-integrity classification, a one-run manifest gate across pages, the clock writer's final in-transaction epoch guard, exact replay, and terminal-only summary. No persistent cursor, new checkpoint, queue, daemon, parallel writer or production failpoint was added.

Fourteen worker-specific tests are staged. They include real tick-CSV baseline/replay, real JSON insert/replay, explicit CLI and missing-DB refusal, schema-v1 refusal, manifest gate page/run boundaries, and SIGKILL before/after CSV and JSON COMMIT followed by restart. The ten-family dispatcher has separate route tests, but **the new worker subprocess tests currently exercise only the tick route end-to-end**. Worker-level DEFER/quarantine/page-error and all exit-precedence cases also remain explicit coverage gaps. Do not treat the worker as accepted until these gaps are covered and the pinned-host focused plus full-suite runs pass.

No real LIVE data, Common Files or terminal was touched. This implementation does not authorize LIVE admission, production DB use, scheduling, reporting or trading. Independent rebuild equivalence, restore/reopen and resource profiling remain later gates before any separate LIVE-ingestion review.


### 16.8.77 M11.3 worker acceptance hardening plan (2026-11-20)

At branch head `90d3a9dab2bc52a3f6617b68dc69dbe52a330e79`, pinned-host synthetic acceptance passed: worker module **14/14** (8.989 s), complete research suite **553/553** (53.899 s), DuckDB 2.0.0, no ResourceWarning. CSV and JSON pre-/post-COMMIT SIGKILL recovery passed. This is operator-run evidence, not CI, and does not close the currently documented orchestration-coverage gaps.

The worker's real end-to-end CSV path currently exercises only ticks. The adapter/dispatcher suite establishes separate writer behavior and route registration, not worker inventory-to-persistence integration for all ten families. Add one real disposable catalogue/archive/schema-v2 database fixture covering all ten exact registered paths in one LIVE / HFMarketsKE-Live2 / XAUUSD run. Reuse adapter-owned valid row builders and exact ordered headers. Include a current VERIFIED_XAUUSD manifest before clock_samples.csv and assert the real inventory gate authorizes clock only after the manifest admission. Verify each family receives BASELINE and persists source control/checkpoint plus at least one typed fact/quality occurrence; assert the exact source namespaces and per-family counts.

Add worker-level tests for:
- DEFER counted as retryable/incomplete (exit 2), with no checkpoint advancement; prefer a real incomplete-tail append fixture rather than a mocked action.
- typed catalogue-integrity candidate failure persisting quarantine, and read-back of QUARANTINED state; transient errors must never quarantine.
- typed CSV and JSON page-level retryable/integrity failures stopping only their stream while the independent stream continues; unexpected page errors must produce fatal exit 3 and stop later streams.
- JSON typed archive transient handling at the worker boundary.
- exit precedence matrix: 3 fatal > 1 integrity/policy > 2 retryable/deferred > 0 complete.

Keep candidate failures distinct from page failures. A page failure has no trustworthy next keyset cursor, so never skip or manufacture a cursor. Continue after a candidate integrity error only when there is no untrusted open transaction; unknown DuckDB writer/commit/rollback outcomes remain fatal. Quarantine only after a typed CatalogueIntegrityError. Keep the test fixture contract exact rather than relaxing validators.

**Challenge:** the all-ten integration case shares one manifest gate and source run, which proves order but can make diagnosis harder; per-table assertions and isolated adapter suites are therefore retained. Reusing existing row builders reduces schema drift but does not replace ordered-header assertions. A mocked DEFER result proves worker counter/exit classification only, not partial-tail admission; prefer a real incomplete-tail append fixture. Synthetic acceptance still does not establish independent rebuild equivalence, restore/reopen, production-scale resource bounds or cadence SLO.

After implementation, run focused worker tests, ten-family dispatcher tests and the complete pinned-host warning-visible suite. Update PRD §17.77, architecture-short §77 and this section with exact results and code head. No LIVE ingestion, production normalized DB, scheduler, reporting or trading is authorized.



### 16.8.78 M11.3 expanded worker coverage — pinned-host synthetic acceptance (2026-11-20)

Expanded worker coverage contains **26 worker-specific tests**. The partial-tail fixture metadata correction is test-only commit `0eeeaf97deaa556511b9f1583032f38129a0a020`. Pinned-host synthetic acceptance **PASSED** at branch HEAD `682f03e4243b32c0e2f257f4eba051074e5955fa` on 2026-11-20 with DuckDB 2.0.0. The earlier 14/14 worker and 553/553 full-suite result at `90d3a9d` remains historical evidence for the preceding 14-test implementation only.

The validated real-fixture coverage proves at this synthetic scope:
- all ten source families through actual inventory, immutable archive verification, admission and family fact writers, including manifest-first and the actual VERIFIED_XAUUSD clock binding;
- a real partial-tail append returning DEFER/exit 2 without advancing the accepted checkpoint cursor/hash;
- typed catalogue-integrity quarantine persisted and read back as QUARANTINED;
- transient CSV candidate I/O does not create quarantine;
- CSV and JSON typed page failures stop only their stream while the independent stream completes;
- JSON archive I/O transient classification, unexpected CSV/JSON page fatal stops, unknown admission writer failure, and exit precedence 3 > 1 > 2 > 0.

The ten-family test asserts every family namespace, active control, checkpoint, baseline admission event and non-empty fact table, plus the manifest scope and clock binding. DEFER is tested with a real appended incomplete final CSV record rather than a mocked action. All fixtures are disposable synthetic data. No production worker code has been loosened to make the fixtures pass.

**Pinned-host synthetic acceptance — PASS (2026-11-20):** operator verified DuckDB 2.0.0 at branch HEAD `682f03e4243b32c0e2f257f4eba051074e5955fa`. Isolated partial-tail DEFER regression **1/1** (0.370 s); worker module **26/26** (14.633 s); ten-family dispatcher **6/6** (1.154 s); complete warning-visible research suite **565/565** (64.599 s). All commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared and the full suite ended `OK`. The expected malformed-UTF-8 and typed worker failure diagnostics were emitted by negative-path tests. The worker and dispatcher focused counts are included in the full-suite count. This is operator-run synthetic acceptance, not CI or LIVE/production evidence.

#### First pinned-host run: partial-tail fixture mismatch and correction plan

At code/document head fbd6620623714d99284f172e14c1c2780bf177d3, DuckDB 2.0.0 was verified. The 26 worker tests produced **25 passed and 1 failed**. Failure: test_real_partial_tail_append_is_deferred_without_checkpoint_advance expected exit 2 but received integrity exit 1 with SOURCE_OBJECT_RECORD_COUNT_MISMATCH (derived 2, catalogue metadata 1). Inspection confirmed the test helper writes a full replacement CSV containing the prior complete row plus a second unterminated/incomplete logical row, but records both source_objects.record_count and chunks.row_count as 1.

The verifier is correct: those catalogue fields describe observed logical rows (2, including the incomplete tail); the verified descriptor separately reports complete records (1), which is the count available to the fact writer. The worker classified the inconsistent catalogue/archive pair as integrity before reaching source admission's DEFER path. This is a synthetic fixture defect, not a production-worker defect. Because the shell uses set -e, the dispatcher and full-suite commands were not reached.

**Test-only repair and verified behavior:** commit `0eeeaf97deaa556511b9f1583032f38129a0a020` sets the appended observation's source-object and chunk observed-row metadata to 2 and asserts both values. The archive derives one complete record and one incomplete tail. The corrected test passed: worker returns DEFER without moving the accepted checkpoint, changing ACTIVE control or adding a fact. Only the synthetic helper changed; production catalogue verification, worker orchestration, source_admission.py and count validation are untouched.

### Remaining acceptance gates after worker synthetic PASS

1. **Independent rebuild equivalence:** define a clean-room path that rebuilds normalized state from the immutable, allowlisted source population without reusing the worker's persisted checkpoint/admission state; compare facts, family occurrences/quality, source provenance, manifest scope, JSON parents/children and relevant control/checkpoint semantics. The comparison must detect omissions, duplicates, ordinal drift and provenance drift, not just equal row counts.
2. **Restore/reopen:** prove backup/export and fresh-database restore on disposable files, reopen in a separate process, rerun schema preflight, and compare deterministic content/state digests. Include interruption/retry and ensure no production path is touched.
3. **Resource/runtime profile:** first complete synthetic end-to-end gates, then measure bounded memory/RSS, throughput, page sizes, transaction duration, lock duration, DB/WAL growth, reopen cost and failure/retry cost on the pinned host. Any real-source profile must use only verified HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD archives with the previously reviewed manifest/population constraints.
4. **Cadence-derived SLO and review:** derive target freshness/throughput from actual collector cadence and verified source volume; run a separate confirmatory profile. Only then conduct a separate LIVE-ingestion authorization review.

**Self-challenge for the next stage:** do not count a worker replay/no-op test as independent rebuild; do not rebuild from facts already written by the worker; do not compare only aggregate counts; do not let test restore overwrite the source archive/catalogue; and do not infer production capacity from small synthetic fixtures. No LIVE ingestion, production DB, MT5/Common Files access, scheduling, reporting or trading is authorized by the worker test PASS.


### 16.8.79 M11.4 combined schema-v2 recovery and rebuild-equivalence design (2026-11-20)

M11.3 worker synthetic acceptance is complete (§16.8.78). The next engineering gate is complete-store recovery/equivalence, not LIVE ingestion or profiling against production paths.

#### Existing code audit: the P1 harness is tick-only

`profile_tick_archive_writer.py` is useful precedent, but it is not a whole-store harness:
- `_read_catalogue_heads()` filters to `ticks_XAUUSD_*.csv` and constructs only the tick namespace.
- `_ingest_database()` initializes admission state plus tick fact schema and invokes only `write_tick_archive_facts()`.
- `STABLE_TABLE_QUERIES` compares tick quality/facts and shared admission state; it omits the nine other CSV families and JSON parent/child tables.
- `_export_import_and_rebuild()` does DuckDB EXPORT/IMPORT plus a source rebuild, but only for that tick-only population.

Schema v2 instead contains all ten CSV families and JSON snapshot parent/child lineage. The one-shot worker routes all ten CSV writers and then JSON. Do not extend old P1 PASS claims to the combined worker without new complete-table assertions.

#### M11.4 acceptance sequence

1. **Schema and identity inventory:** enumerate all schema-v2 tables, ordered columns/types/constraints, keys, generated identifiers and volatile timestamps. Specify canonical comparison projections table by table. Map generated CSV epoch/decision IDs through source-path and event semantics; compare semantic event identity and all nonvolatile fields. Preserve exact JSON object IDs/hashes, RFC 6901 pointers, array indices, child values and parent lineage.
2. **Synthetic source fixture:** create disposable catalogue/archive/JSON inputs for all ten CSV families and JSON parent/children. Enforce exact LIVE / HFMarketsKE-Live2 / XAUUSD scope, manifest-before-clock and varied family values/nullability/Decimals. No real HFM data is used in this software fixture.
3. **Source-built DB:** explicitly initialize empty schema v2 and run the finite worker. Require all streams complete and record per-table canonical digests/counts.
4. **Export/import restore:** close DB, EXPORT DATABASE to disposable SQL/Parquet, IMPORT into a different empty DB, close and reopen in another process. Require schema preflight, exact column/constraint checks and canonical row equivalence. Corrupt/incomplete exports must fail closed.
5. **Clean-source rebuild:** initialize a third empty schema-v2 DB and rebuild from the immutable catalogue/archive/JSON inputs, without copying original DuckDB state. Compare full CSV facts and quality, admission/event semantics, manifest/clock binding, JSON parents/children and source provenance. This is source reproducibility from immutable evidence, not proof of an independent parser implementation.
6. **Restart/replay:** separate-process reopen/read-only verification, writer lock reacquisition, schema preflight and a second worker run. Require exact NOOP and no duplicate facts, quality, events, JSON children or checkpoint movement.
7. **Failure/cleanup:** cover export/import interruption and worker commit boundaries using only disposable files. Do not accept partially restored stores. Delete all scratch DB, Parquet, export, import and spill artifacts; report to terminal only.

#### Plan challenge

- Do not mistake tick-only `profile_tick_archive_writer.py` coverage for combined schema-v2 evidence.
- Do not equate row counts with equivalence; compare exact ordered values/provenance/ordinals/quality/JSON lineage and schema constraints.
- A source rebuild using the same worker demonstrates recoverability from immutable sources and independence from the prior DuckDB file, but not independent parser correctness. Keep that claim precise.
- Random epoch/decision identifiers and timestamps require explicit per-table canonicalization; never blanket-drop volatile columns or compare generated IDs literally across fresh builds.
- DuckDB import success does not prove constraints/fingerprint survived; run schema-v2 preflight and constraint comparison after reopening.
- Avoid a generic backup framework, scheduler, background service, queue or second production writer.

**Design-first transition:** the per-table identity projection matrix and synthetic acceptance protocol above were written before the first code. A dedicated test-only recovery harness is now staged below. It is not yet host-validated. After synthetic recovery/equivalence passes, review real-source profile selection separately. No LIVE ingestion, production DB, MT5/Common Files access, scheduling, reporting or trading is authorized.#### M11.4 identity matrix and canonicalization contract

Schema-v2 contains exactly 29 main tables: four admission tables, twenty CSV fact/quality tables, two cross-family dependency tables, two JSON lineage tables and the schema marker. Use `normalized_store_schema.REQUIRED_TABLES` plus `SCHEMA_TABLE` as the only table allow-list; assert the count is 29.

| Tables | Key | Canonical rebuild fields |
|---|---|---|
| `source_path_epochs` | generated `source_epoch_id`; natural key namespace/run/path plus epoch ordinal | map epoch ID by natural path; map opening/closing decision IDs; normalize `opened_at, closed_at` |
| `source_path_checkpoints` | `source_epoch_id` | map epoch; normalize `updated_at`; all checkpoint provenance/cursor values exact |
| `source_path_control` | namespace/run/path | map active epoch and quarantine event; normalize `updated_at`; state/cursor exact |
| `source_admission_events` | generated `decision_id`; semantic key namespace/run/path/event type/observation/object/relationship/reason | map decision and epoch; normalize `occurred_at`; detail/evidence/ruleset exact |
| Ten CSV quality tables | epoch + data-record ordinal | map epoch only; source object/hash, disposition and issue JSON exact |
| Ten CSV fact tables | epoch + data-record ordinal | map epoch only; all other fields exact, including Decimal and source clock strings |
| `collector_manifest_run_scope` | source epoch | map epoch only; verified scope and manifest provenance exact |
| `clock_source_manifest_bindings` | clock source epoch | map both clock/manifest epochs; normalize `bound_at`; binding provenance exact |
| `snapshot_object_facts` | immutable snapshot object ID | exact equality |
| `snapshot_json_occurrences` | parent object ID + JSON pointer | exact equality, including parent hash, collection pointer, array index, family, kind and value JSON |
| `normalized_store_schema` | schema name | exact version/fingerprint; normalize only `initialized_at` for rebuild |

The ten quality tables are tick, poll metrics, collector events, quote snapshots, manifest entries, clock samples, completed bars, forming-bar samples, sessions and symbol specifications. Their paired fact tables use the corresponding names in schema v2. The two dependency tables are manifest run scope and clock/manifest binding. Each table's primary-key positions, ordered columns/types/nullability and actual DuckDB constraints are introspected. Only the generated identifiers/system timestamps listed above can be canonicalized. Raw source times, CSV facts, object hashes, JSON payload-derived identities and child values are never normalized.

Two modes are distinct: source→IMPORT requires exact values in every column and exact constraint/schema equality; source→fresh rebuild applies only the explicit epoch/event mapping and volatile timestamp normalization above. The acceptance fixture has exactly one baseline epoch per CSV path and one baseline event per path; ambiguous mappings fail closed. No columns are silently dropped.

#### M11.4 implementation, challenge and measurement protocol

Implement the first proof as a test-only disposable integration harness. Register all ten canonical CSV family fixtures and one rich valid JSON snapshot in a single SQLite catalogue + immutable archive. Explicitly initialize a source DB, populate it using the actual worker, EXPORT the closed DB, IMPORT into a different empty DB, and build a third empty DB from the same read-only source inputs. Do not copy facts, checkpoints or admission state from DB1 into DB3.

Require:
- all 29 tables; populated ten quality/fact pairs, manifest scope, clock binding, JSON parent and child lineage;
- post-import schema-v2 preflight and exact schema/constraint/ordered-row comparison;
- complete 29-table comparison to the clean-source rebuild using the matrix;
- deliberate negative comparator probes for a fact value, provenance/quality value and JSON child value, each rejected;
- failure for incomplete export and missing/changed constraints;
- writer→reader→writer child-process reopen/lock handoff, followed by worker replay against all DBs with CSV NOOP x10 and JSON NOOP, with no row/event/child/checkpoint duplication;
- source catalogue/archive SHA-256 unchanged and automatic cleanup of every database, export, Parquet and spill artifact.

Measure phase time, RSS, database/WAL bytes, export size, import/rebuild and comparison cost. Synthetic numbers are diagnostic only. Existing tick P1 profiler results are not whole-store acceptance.

**Challenge:** equal row counts do not prove equivalence; generated epoch/decision IDs cannot be compared literally; duplicated semantic event keys must cause failure; import fidelity and fresh-rebuild logical equivalence are different contracts; a rebuild with the same worker demonstrates source reproducibility, not independent parser correctness. Do not add a generic backup framework, scheduler, service, queue or a second writer.

A real cadence-derived SLO is a separate, later evidence gate. Derive it from a reviewed exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD population: poll intervals and batch/record arrival, completed archive cadence, JSON snapshot cadence, backlog drain and measured end-to-end resource profile. Calculate freshness/drain targets from those observations and confirm against a separately pinned manifest. Do not assign a numeric SLO from a synthetic fixture or infer it from a nominal collector timer. No LIVE ingestion or production DB is authorized.

#### M11.4 complete schema-v2 recovery harness staged (2026-11-20) — host validation pending

New test module: `research/tools/xauusd_market_data/tests/test_normalized_store_recovery.py`. It has one full disposable integration test. **No test result is claimed yet.**

The harness registers the ten canonical CSV families and one rich JSON fixture into one SQLite catalogue plus immutable gzip archive. The fixture includes two same-millisecond/same-price tick occurrences at distinct ordinals, two matching poll/quote sequences, a missing-quote row whose optional fact values must persist as SQL NULL, source/quality values, Decimal fields and a high-precision JSON decimal token. It explicitly initializes DB1 and populates it via the actual one-shot worker; exports/imports into DB2; explicitly initializes empty DB3 and repopulates it via a second worker run against the same read-only source inputs. No normalized rows, admission history or checkpoints are copied from DB1 to DB3.

Checks include:
- Exact schema-v2 preflight, all 29 tables, ordered columns/nullability/actual constraints, and non-empty fact/quality, manifest/clock and JSON lineage tables.
- DB1→DB2 exact ordered row and schema/constraint comparison, with no timestamp/ID normalization.
- DB1/DB2→DB3 canonical comparison using the table matrix above. Generated epoch IDs map by natural namespace/run/path; decision IDs map by semantic event identity; the mapping includes `active_source_epoch_id`, opening/closing decision IDs and quarantine-event references. Ambiguous event mappings stop the comparison.
- Exact hashes, ordinals, Decimal values, CSV fact/quality/provenance, manifest scope/binding and JSON parent hashes/pointers/indices/child values remain unchanged. Only six declared system timestamps are normalized during clean-source rebuild comparison.
- Negative probes for fact, source hash, quality issue JSON and JSON child value drift; malformed export rejection; and removal of `tick_facts.bid` NOT NULL, which must fail schema-v2 preflight.
- Writer→read-only reader→writer child-process handoff with strict preflight, row counts and per-table row hashes; replay against DB1/DB2/DB3 requires ten CSV NOOPs and one JSON NOOP, with complete exact per-table state unchanged.
- Source catalogue/archive SHA-256 unchanged and full temporary root cleaned. The terminal report includes phase timings, process RSS, DB/WAL and export sizes.

**Known claim limit:** DB3 is an independent build from immutable source files and an empty normalized database, but it uses the same production worker/adapter implementation as DB1. This proves source reproducibility and removal of dependency on DB1 checkpoints/facts; it does not validate an independent parser implementation.

**Pinned-host status:** pending. Run the recovery module followed by the complete `-B -W always::ResourceWarning` research suite under DuckDB 2.0.0. The new module prints one `M11_4_RECOVERY_PROFILE` JSON line to terminal on success and leaves no result file. A failure must be fixed and all gates rerun. Do not use real HFM LIVE catalogue/archive objects or the production database.

Synthetic profiling is not a cadence SLO. A numeric SLO remains deferred until separately reviewed exact-scope real arrival/cadence and confirmatory performance evidence exists. No LIVE ingestion, production DB, collector/Common Files access, scheduler, reporting or trading is authorized.

## 16.8.80 M11.4 first pinned-host result — DB2 schema fingerprint mismatch (2026-11-20)

Operator validation confirmed branch code head `78c5c88fe85e236887775ef86e76bbed6c42e686` and DuckDB `2.0.0`. DB1 initialized, processed the disposable ten-family CSV + JSON fixture, and passed schema-v2 complete-store preflight. DuckDB `EXPORT DATABASE ... (FORMAT parquet)` completed; `IMPORT DATABASE` returned successfully into a fresh DB2. DB2 then failed live column/constraint fingerprint preflight from `_assert_complete_store()`.

The harness stopped before DB1/DB2 ordered rows, clean-source DB3 rebuild, negative drift probes, process handoff, replay, and profile. The command's `set -e` prevented the full research suite from running. Therefore the run is a failed focused gate and provides no row-equivalence result.

Do not assume that the import changed data, or that the mismatch is harmless generated metadata. `_required_schema_fingerprint()` currently hashes ordered information-schema columns plus selected `duckdb_constraints()` fields, including constraint index/name/text/expression and column/reference metadata. Commit `be577e55a9a04b4d94ad8d2938a923af37d0bcfa` adds a focused-harness diagnostic that captures the same ordered column metadata and `duckdb_constraints()` fields used by the fingerprint, then reports fingerprint hashes and per-table additions/removals at the DB1→DB2 failure boundary. It is diagnostic-only and has not yet been run on the pinned host. The next operator run must establish the exact delta before any correction is selected. Only then choose whether the defect is export/import schema loss, unstable non-semantic catalog metadata in the fingerprint, or a faulty comparison contract. Preserve fail-closed detection of NOT NULL, primary/unique/foreign-key, and CHECK constraint drift. No fingerprint relaxation or schema marker rewrite is approved by this failure alone.

M11.4 status is **host validation failed pending diagnosis**. The earlier M11.3 acceptance remains unchanged and does not cover this recovery path.


#### M11.4 stable semantic constraint contract (2026-11-20)

The DB1→DB2 diagnostic now shows identical column metadata but many raw constraint-record differences. DuckDB's `constraint_index` is the constraint's position in the table definition and may change when EXPORT/IMPORT reconstructs DDL. Do not treat that position as semantic schema identity.

Corrective implementation contract:

1. Construct a pristine in-memory reference schema using the exact checked-in initializers for all ten CSV families, JSON lineage tables and the schema marker.
2. Recompute the existing ordered fingerprint from that reference DDL and require it to equal the pinned v2 fingerprint. This keeps the checked-in schema contract independently pinned; DDL changes still fail until reviewed and explicitly re-pinned.
3. Compare live table columns/nullability exactly against the reference. Compare constraint multisets using every semantic metadata field except only `constraint_index`: schema/table, type, text, CHECK expression, affected column indexes/names, constraint name, referenced table/columns and `is_deferred` when exposed.
4. Canonicalize the recovery harness's DB1/DB2 schema comparison with the same semantic constraint representation. A changed or missing constraint must still fail preflight; only a different catalog position is ignored.
5. Keep the existing schema-v2 marker and fingerprint unchanged. Add direct unit tests for position-only equality and semantic-drift inequality, and retain the NOT NULL removal negative probe.

This reference-template comparison avoids pinning a new hash before the focused host run and remains backward-compatible with already initialized v2 stores. No migration, auto-repair, or weakening of NOT NULL/CHECK/PK/UNIQUE/FK constraints is part of this fix.

**Status:** design recorded; implementation and pinned-host verification pending. The existing failed M11.4 attempt remains failed until the whole recovery and warning-visible suite gates pass.


#### M11.4 semantic constraint fingerprint correction implemented (2026-11-20)

Implementation commit: `cc13ae047b0803140122d4cf3cc95a80014721fb`. Diagnostic follow-up: `aea3645dd421e5c4ed61e5244477833f4eedca0f`.

The schema validator now builds a cached pristine in-memory reference from the checked-in ten-family/JSON initializers and marker table. It first requires the raw reference DDL metadata to reproduce the original pinned v2 fingerprint. It then compares live columns exactly and constraint rows as a multiset excluding only `constraint_index`. All other available constraint metadata remains exact. The existing schema-v2 marker and pinned fingerprint are unchanged.

The recovery comparator now compares semantic constraints using the same helper. Its error diagnostic exposes raw catalog-position changes separately from semantic changes, even when semantic preflight fails. The new unit test verifies that changing only position is accepted, while changes to type, text, expression, affected columns, name, referenced table/columns or deferred status remain unequal; duplicate records remain significant.

**Host validation pending:** this code has not yet been run on the pinned DuckDB 2.0.0 host. M11.4 remains unaccepted until the complete recovery gate and full warning-visible research suite pass.


## 16.8.85 M11.4 pinned-host synthetic recovery acceptance — PASS (2026-11-20)

**Code under test:** `0e7deedf862d77033d47bce76e5030d740bd7cae`  
**Pinned runtime:** DuckDB `2.0.0`  
**Operator-run host results:** prerequisites **16/16** (1.478 s); recovery test **1/1** (23.465 s); full warning-visible research suite **567/567** (79.112 s, `OK`). No ResourceWarning appeared.

The full-store recovery profile returned `M11_4_SYNTHETIC_FULL_STORE_RECOVERY_EQUIVALENCE_PASS` with schema version 2, 29 tables and zero market observations.

Acceptance evidence:
- Exact DB1→DB2 comparison: **29 tables / 464 rows**, without canonical identity or timestamp rewriting.
- Canonical DB1→DB3 and DB2→DB3 comparisons: **29 tables / 464 rows each**, using only the declared generated epoch/decision identity mapping and six approved system timestamp normalizations.
- Source DB1, imported DB2 and rebuilt DB3 each passed writer→read-only reader→writer child-process handoff.
- Each database replayed ten CSV NOOPs and one JSON NOOP; before/after persisted row reports were identical.
- Four deliberate data/provenance/quality/JSON-child tamper probes were detected and restored; damaged export rejected; deliberate schema constraint drift rejected, including removal of `tick_facts.bid NOT NULL`.
- Source catalogue/archive hashes remained unchanged and the fixture scratch tree was cleaned.
- No numerical cadence SLO was assigned from synthetic timings/resource observations.

The original schema-v2 fingerprint and marker were preserved. The reference DDL continued to reproduce the pinned hash; live constraints were checked semantically while excluding only DuckDB's positional `constraint_index`. All other available constraint metadata remained part of the comparison.

**Claim limit:** this proves synthetic restore/rebuild/reopen/replay correctness at the harness's tested scope. DB3 uses the same production worker/adapter code as DB1, so it is not an independent parser implementation. This result is not LIVE ingestion, data-quality/coverage acceptance, throughput/freshness SLO acceptance, production DB authorization or trading authorization. The earlier failure/diagnosis entries are historical; this section records the later successful rerun.

## 16.8.86 Bounded six-run raw archive admission design (2026-12-05)

**Status: design and source audit complete; implementation and synthetic validation pending.**

Raw evidence path only:

MT5 Common Files source
-> exact run-ID selection
-> stable-file check
-> strict manifest scope validation
-> strict logical CSV inspection
-> content SHA-256 and prefix/revision classification
-> immutable gzip object publication
-> SQLite archive catalogue and quality assessment

No normalized DuckDB writer, production worker, service, schedule or broker-command path is involved.

The explicit batch is:
20261116_125446_93500228,
20261116_125554_93567973,
20261118_215514_99190,
20261118_215906_331088,
20261119_114955_50180016,
20261119_184903_179736.

The LIVE archive command must require the six fixed run IDs above as repeated exact arguments. The supplied ID set must equal the six-ID allowlist. Reject duplicate arguments, missing requested directories, any requested ID outside the allowlist, ambiguous directory resolution, path/manifest disagreement, duplicate singleton identity fields and any scope other than LIVE / HFMarketsKE-Live2 / configured_symbols=XAUUSD. Directory discovery may encounter other run directories, including the explicitly excluded 20261127 run. These must remain excluded and must never be selected or admitted; their presence alone must not invalidate the six-run batch. All six requested manifests must pass before connect_database creates or opens the write catalogue.

The generic source scan's 51 events.csv timeframe labels are valid collector event context, not foreign instruments. Event validation must allow XAUUSD and the five exact XAUUSD_PERIOD timeframe identifiers in events.csv only. Other symbol-bearing market families remain exact XAUUSD or explicit missing-data states as defined by their family contract.

NUL bytes in field values and short/over-wide logical records must become explicit quality findings. Do not normalize NULs, infer missing values, shift columns or rewrite source files. Archive the original bytes and mark affected source files degraded. Existing malformed events.csv occurrences remain source occurrences; all optional numeric event projections remain NULL when row alignment is unsafe.

The seven size-changed paths in the partially catalogued November 16 run are revision candidates only. The existing source observation planner must compare hashes and verify the prior archived prefix before classifying APPEND_ONLY. Same-size content changes must also be detected by SHA-256. Unchanged hashes should remain no-op observations. New paths are FIRST_SEEN. Unsafe or unverifiable revisions must retain the existing fail-closed relationship classification.

Source files may have a RUNNING manifest while being file-stable. Archive stable file snapshots as raw evidence only; never rewrite their run lifecycle to STOPPED or claim terminal completeness. STALLED_UNVERIFIED tick rows remain degraded evidence. The November 27 run is excluded because two files changed during settle checks.

Synthetic tests must prove exact allowlist enforcement, account/server/symbol identity, manifest singleton checks, invalid scope rejection before database creation, event timeframe symbol handling, NUL/CSV structural findings, same-size hash changes, append-only prefix acceptance, prefix-change rejection, idempotent replay, and no source mutation.

The source audit observed 415,008,041 bytes across 737 files, with 8.2 GB free at the time of inspection. Capacity must be checked again immediately before the write. Do not infer compression space requirements from source size.

No LIVE source write occurs as part of implementation tests. After pinned-host tests pass, any raw archive operation remains a separately invoked and explicitly selected operator action. This design does not authorize normalized LIVE fact ingestion, a production research.duckdb, a worker/service/scheduler, reporting, SLO acceptance, model training or trading.

## 16.8.87 Nine-run raw archive publication (2026-12-10)

The six-run admission plan is superseded by the exact nine IDs:
`20261116_125446_93500228`, `20261116_125554_93567973`,
`20261118_215514_99190`, `20261118_215906_331088`,
`20261119_114955_50180016`, `20261119_184903_179736`,
`20261127_203034_38833531`, `20261207_222820_108564573`,
`20261210_195054_10760995`.

The existing raw ingestor ran once. Preflight found 1,142 stable CSVs,
566,370,934 bytes, zero deferred files and zero conflicts. It published 883
NEW immutable objects and skipped 259 paths; exit code 1 represented 64
quality findings. Post-audit verified 1,154 source objects and 10 snapshot
objects, 1,138 UNCHANGED and 4 verified APPEND_ONLY relationships, zero
integrity failures and zero true orphans.

Five December 10 paths changed while the collector continued writing; the
audit is not a global source snapshot. RUNNING manifests remain
RUNNING_PARTIAL, while stable files were archived without manufacturing
STOPPED. Malformed and NUL evidence remains byte-preserved and analytically
separate. No source or existing archive object was modified.

Pinned validation used Python 3.14.4, SQLite 3.46.1, DuckDB 2.0.0 and
jsonschema 4.26.0. `py_compile` exit 0; focused tests 39/39, 10/10 and 7/7;
complete warning-visible suite 589/589 in 73.917 seconds, exit 0, no
ResourceWarning. SQLite integrity passed and foreign-key check was empty.
Normalization and analytical-quality gates remain open.

## 16.8.88 Archive delta and normalized-store gate — 2026-12-11

The nine-run allowlist was unchanged. The supported dry-run measured 1,140
stable and 2 unstable CSV files with zero errors. Two supported replays each
added three immutable objects; no raw object was replaced or deleted.

Final checks measured 1,160 source objects and 10 snapshot objects, 1,138
UNCHANGED relationships, zero archive integrity failures, zero missing
objects and zero true orphans. SQLite integrity was `ok`, foreign-key check
was empty, and free space was approximately 3.8 GiB.

The current four APPEND_ONLY heads are in
`20261210_195054_10760995`: M1 bars (`42f1dd8b...`),
`clock_samples.csv` (`7548a954...`), `forming_bars.csv` (`f12be098...`)
and `quote_snapshots.csv` (`6bbe4b21...`). The forming and quote files
changed during a five-second check; previous immutable revisions remain
authoritative. No RUNNING manifest was promoted.

Schema-v2 worker inspection confirmed all ten CSV-family writers and JSON
lineage. Exact-prefix admission and suffix-only
`(source_epoch_id, data_record_ordinal)` writes prevent cumulative replay
duplication; quality occurrences retain malformed/degraded metadata. Focused
tests passed 39/39, 10/10 and 26/26; `py_compile` passed; the full suite
passed 589/589 without ResourceWarning.

No production DuckDB exists. The docs specify only the logical name and the
worker refuses a missing database without an initialization or dry-run CLI.
Real ingestion remains blocked pending explicit canonical-path/database
authorization, schema-v2 initialization, disk recheck and worker acceptance.

### 16.8.89 Canonical normalized-store capacity gate — 2026-12-11

The canonical target is `$HOME/jolla-market-research/research.duckdb` and
was absent throughout preflight. Read-only measurements were 1,160 CSV source
objects, 10 JSON snapshot objects, 567,130,369 uncompressed CSV bytes,
43,874,661 compressed CSV bytes, and 2,938,549 CSV logical records. SQLite
integrity, foreign-key checks, and streamed catalogue-referenced gzip
hash/size/EOF/CRC checks passed. No source or snapshot object changed.

The two historical unstable paths were the December 10
`.../20261210_195054_10760995/forming_bars.csv` and
`.../20261210_195054_10760995/quote_snapshots.csv` paths; no Common Files
reads were used. The capacity gate stopped before initialization: only
3.8 GiB was free on ext4. The existing synthetic 22.8 MiB/464-row profile is
not a defensible scale model for the real quality/lineage workload and
temporary/spill overhead, so the mandatory 1 GiB completion reserve cannot be
proven. No speculative size or partial ingestion was attempted. Schema v2,
real ingestion, and replay acceptance remain unexecuted.

### 16.8.90 Canonical normalized schema initialization (2026-12-11)

The canonical normalized DuckDB path is
`/mnt/storage/AI/jolla-market-research/research.duckdb`. Before creation, the
path and checked sidecars were absent. The parent resolves to `/mnt/storage`
on `/dev/nvme0n1p6`, filesystem `ntfs3`.

The pinned DuckDB 2.0.0 disposable storage test passed in 1.222 seconds:
commit/reopen exact values, update/delete commit and reopen, CHECKPOINT and
reopen, exclusive second-writer rejection, rollback/reopen, and cleanup
after all connections closed. Free space remained 42,509,611,008 bytes
through disposable cleanup.

The repository's `initialize_normalized_store()` initialized the canonical
file; no DDL was duplicated. Exact repository preflight then verified schema
version 2, fingerprint
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`, all 29
required tables and constraints, and zero normalized fact or source-lineage
rows. Close/reopen, CHECKPOINT and post-checkpoint reopen all passed. The
file size is 798,720 bytes and remaining free space is 42,508,812,288 bytes.

The complete `test_m11_prerequisites.py` module passed 16/16; `py_compile` passed for both
affected normalized-store modules. This is schema/storage initialization
only. No normalized ingestion or other worker, archive, analysis, reporting,
benchmarking, scheduler or model-training operation was run. Real worker
acceptance, replay and downstream analytical gates remain open.

## 16.8.91 Version-bound v1.05 normalized admission and malformed-event policy — 2026-12-16

### Evidence and scope

A read-only compatibility probe examined one representative file for each of
the ten registered CSV families in each of the three STOPPED v1.05 runs
`20261116_125446_93500228` (126 paths), `20261118_215514_99190` (33), and
`20261118_215906_331088` (142). The sampled catalogue identities, hashes/sizes,
gzip payloads, UTF-8-SIG decoding and CSV parsing passed; sampled headers
matched the current family adapters, and no NULs were found in sampled files.
The complete `events.csv` in run `20261116_125446_93500228` was examined: it
has 20 records, with logical ordinal 3 containing 16 fields rather than 15;
the other 19 records have the expected width.

The comprehensive sweep of all 301 current v1.05 path heads has NOT yet been
run. Its archive integrity, all-row shape, NUL, CSV parse and family-contract
results are unknown. This full sweep is a hard gate before resolving a v1.05
selection manifest or admitting its data. Do not infer all-path cleanliness
from representative samples.

The three manifests each have 30 field/value records, 28 unique fields and a
three-entry `STARTING` → `RUNNING` → `STOPPED` history. Their identity is
`JollaGoldReadOnlyCollector` / `1.05` / exact run ID / LIVE /
HFMarketsKE-Live2 / XAUUSD. v1.05 has no v1.06 per-symbol tick-stream
transition/final-state fields.

### Version binding

The normalized catalogue snapshot must read `runs.collector_version` inside
the same read-only SQLite metadata snapshot as run scope and source-object
metadata. Only explicitly supported normalized versions `1.05` and `1.06` are
accepted. Carry the catalogued version on `VerifiedTickSource`; do not trust a
version supplied by the operator's selection JSON or infer it from filenames.

The manifest row converter must require its singleton `collector_version` to
equal the verified catalogue version, in addition to the existing collector
name, run ID, account mode and server checks. The run-scope projection must
reconfirm the same equality. A missing/unsupported catalogue value or any
manifest mismatch is structural/integrity failure, not a DEGRADED scope.

Keep the common ten-family CSV contracts provisionally supported by the
representative v1.05 header probe, subject to the pending all-path sweep. The
manifest schema remains an append-only two-column `field,value` history.
For v1.05, missing v1.06-specific tick telemetry is expected and no tick state
or final cursor value may be synthesized. For v1.06, retain the current
transition sequencing, symbol binding, final status/cursor pairing and
consistency checks. Preserve all original manifest occurrences and unknown
extension-field quality behavior.

### Occurrence-level malformed event handling

Schema v2 already represents `ACCEPTED`, `DEGRADED` and `REJECTED` occurrence
quality, and the writer's persisted-range verifier requires a rejected
occurrence to have no fact. Use this existing contract without a schema
migration.

Add an explicit, event-family-only policy for exactly one surplus field at
logical ordinal 3, and activate it only for run
`LIVE|HFMarketsKE-Live2|20261116_125446_93500228` / `events.csv`. The row is
passed through the event converter so catalogue run identity is still checked;
its result is then recorded as `REJECTED` with a deterministic surplus-field
issue and `fact_values=None`. Do not emit a `collector_events` row for ordinal
3. Count the rejected row in the complete occurrence ledger and continue with
later valid rows. Require the allowlisted ordinal to be observed with exactly
one surplus field; do not silently consume the exception if it is absent.

Every other surplus row, multiple surplus fields, any missing/blank row,
structural identity failure, CSV syntax error, invalid UTF-8, gzip CRC/hash/size
mismatch or checkpoint-prefix mismatch must retain the current fail-closed
behavior. The exception is not a generic permissive CSV mode. Raw bytes are
never changed; the occurrence links back to the exact immutable source object
and ordinal.

### Admission boundary and plan challenge

The planned candidate batch is the four STOPPED runs only: 301 v1.05 path
heads plus 125 v1.06 path heads, 426 total. The v1.05 portion is not cleared
for admission until the pending 301-path sweep and anomaly disposition pass.
The five RUNNING runs, including all revision observations, remain outside
normalized admission until a separately reviewed partial-snapshot contract
exists. Existing quality statuses such as
DEGRADED are retained as evidence and must not be confused with automatic
ineligibility or data deletion.

Challenge the implementation against four failure modes: a manifest claiming
1.05 while the catalogue says 1.06; a manifest claiming an unsupported version;
a future malformed event row outside the exact allowlist; and an allowlisted
ordinal that is no longer over-wide. Each must fail closed. Tests must also
prove v1.05 scope verification without invented telemetry, v1.06 behavior
unchanged, one rejected event occurrence/no fact, 19 valid event facts, exact
source provenance, rollback, and NOOP replay without duplication.

Implement and validate only in a new isolated scratch profile. Do not modify
raw archive objects, the active collector or the canonical DuckDB. Canonical
promotion and RUNNING snapshot admission are independent, unapproved gates.

## 16.8.92 v1.05 adapter implementation and regression result — 2026-12-16

Commit `3ad3523f668ba875147e83b6135351d468339686` implements catalogue-bound
collector-version metadata, exact manifest/version matching, version-aware
manifest projection, and one run/path/ordinal-locked `REJECTED` event occurrence
with no fact row. No DuckDB schema migration was required.

Regression tests ran on a clean clone with Python 3.13.18 and DuckDB 2.0.0:

| Suite | Passed |
|---|---:|
| `test_catalogue_snapshot.py` | 36 |
| `test_manifest_history_adapter.py` | 26 |
| `test_auxiliary_collector_csv_adapters.py` | 19 |
| `test_normalized_ingestion_worker.py` | 26 |
| `test_source_admission.py` | 31 |
| `test_source_family_dispatch.py` | 6 |
| `test_m11_prerequisites.py` | 16 |
| **Total** | **160/160** |

All tests used temporary fixtures. No user archive object, canonical DuckDB or
selection manifest was read or modified during this validation.

The comprehensive 301-path v1.05 archive sweep is still pending. Passing unit
and regression suites does not establish the contents or eligibility of all
301 archived source objects. Hold v1.05 selection resolution and all normalized
batch ingestion until the full sweep and anomaly review pass.

## 16.8.93 Quality-preserving STOPPED-run normalized-ingestion policy — 2026-12-16

This decision supersedes the run-wide completeness exclusion in §§16.8.91–.92
only insofar as it blocked otherwise verifiable source paths from STOPPED
runs. The corrected v1.05 sweep passed **301/301** current path heads with
catalogue integrity `ok`, zero unexpected structural findings and one
SHA-bound 16/15-field `events.csv` occurrence at ordinal 3 of
`20261116_125446_93500228`. Its existing adapter retains one `REJECTED`
occurrence/no fact; raw bytes are unchanged.

The three STOPPED v1.05 runs are retained as separate quality populations:
(1) 126 heads, 4,438 tick rows and a partial API error 4403 with
`INITIAL_WINDOW`/cursor-pause evidence; (2) 33 heads, no tick CSV and one
API error 4022 with zero persisted ticks; (3) 142 heads, 14 tick files,
280,037 ticks and 97,319 contiguous successful poll metrics, with 97,318
verified boundaries plus one initial boundary. The third run's 97,321
returned/persisted difference exactly matches per-poll cursor overlap counts.
Its disconnect/reconnect and 46,677 ms timer lag remain recorded evidence.

Include all current heads from the four exact STOPPED runs: 301 v1.05 plus
125 v1.06 (`20261207_222820_108564573`) = **426 CSV heads**. The five
RUNNING runs remain excluded. Missing families are coverage facts, not a
run-wide rejection rule; never synthesize missing facts.

For each selected path, retain exact current-head/catalogue identity, archive
hash/size/gzip integrity, strict logical CSV/header checks, observation history,
checkpoint-prefix validation and normal source admission. Resolve an exact
operator-reviewed manifest and pass worker `--plan-only` against a new
isolated schema-v2 scratch DB. A path returning `QUARANTINE`, `BLOCKED` or
`REJECTED_SCOPE` must be reviewed; no bypass or silent omission.

Then use normal converters: facts remain `ACCEPTED` or `DEGRADED` according
to evidence; rejected occurrences remain `REJECTED` with issue codes and
source-object/ordinal lineage and no fact. Keep raw bytes unchanged. Audit
fact/quality counts, provenance, missing tick coverage, tick/poll
reconciliation, rejected event handling and NOOP replay. Preserve the existing
v1.06 scratch and canonical database; the new combined profile is scratch
validation only. RUNNING admission, canonical promotion and complete-history
claims remain separate decisions.

## 16.8.94 Four-run STOPPED scratch ingestion and verified-interval adapter contract (2026-12-16)

### Data path and acceptance boundary

The exact four-STOPPED-run selection now has a successful isolated normalized-ingestion result. The selection manifest is `/mnt/storage/AI/jolla-market-research/selections/xauusd-stopped-426-20261216.json` (SHA-256 `9b4b5a6c4532a85338a8beb09174b7341acca98b72f0d3c218583037286c382c`). The combined schema-v2 scratch database is `/mnt/storage/AI/jolla-market-research/research-preflight-xauusd-stopped-426-20261216.duckdb` (SHA-256 `eef0e65954671ae99d3d4728fe6ea115dfad1ca0db04ae34c05464df96e21011`).

The worker's plan-only and actual-ingestion commands completed successfully: 426 BASELINE source admissions, zero blocked/fatal/integrity/quarantined/deferred/retryable paths. The database contains the expected 29 schema-v2 tables. Existing v1.06 scratch data, immutable archive bytes and canonical `research.duckdb` were not modified. The profile is scratch-only; it does not establish canonical readiness, production acceptance, throughput/freshness SLO, full historical coverage or trading authorization.

### Normalized data and quality state

Core row counts: 289,101 tick facts and matching quality occurrences; 97,678 poll metrics and matching quality occurrences; 9,977 completed bars; 45,173 forming-bar samples; 9,782 quote snapshots; 9,782 clock samples; 124 collector-manifest entries; 49 collector-event facts with 50 quality occurrences; 56 session schedules; and four symbol specifications. Each source-admission event/checkpoint/control/epoch table contains 426 rows.

Tick facts: 275,522 ACCEPTED and 13,579 DEGRADED. The degraded set comprises 9,141 initial-window-only records and 4,438 records marked both initial-window and CopyTicks-error. Poll quality has 97,676 ACCEPTED and two DEGRADED occurrences. One malformed event occurrence is REJECTED with source lineage and no event fact. Two terminal-disconnect clock samples are DEGRADED. The Dec 7 symbol specification is DEGRADED because its tick-value profit/loss fields are zero; positive tick-size and point fields do not erase that status.

Per-run:
- Nov 16 `20261116_125446_93500228`: 126 heads; 4,438 ticks, all degraded by initial-window plus CopyTicks error 4403; one partial-error poll paused the cursor.
- Nov 18 21:55 `20261118_215514_99190`: 33 heads; no tick CSV/facts; one API error 4022 returned -1 and persisted zero rows.
- Nov 18 21:59 `20261118_215906_331088`: 142 heads; 280,037 ticks (274,635 accepted, 5,402 initial-window degraded); 97,319 polls with one initial window and 97,318 successful verified polls.
- Dec 7 `20261207_222820_108564573`: 125 heads; 4,626 ticks (887 accepted, 3,739 initial-window degraded); 357 polls with one initial window and 356 successful verified polls.

### Independent reconciliation evidence

Poll-to-fact reconciliation groups on `(run_id, batch_sequence)`; source-path `source_epoch_id` is not a valid join key across different source files. All 97,678 poll batches have a unique poll record. The 74,546 batches with persisted facts match fact counts and repeated batch metadata exactly. The other 23,132 polls have `rows_persisted=0` and correctly have no fact rows. There are zero unexpected reconciliation categories.

Run-wide tick sequences are unique and contiguous from 1 for every tick-containing run; event timestamps never move backwards. The cursor-chain validation reports zero invalid verified transitions. Of positive-persisted, successful verified polls, 74,543 advanced the cursor millisecond and have complete before/after `(millisecond, occurrence-count)` pairs. No same-millisecond-only cursor advances, positive-persisted unchanged transitions, regressions or incomplete pairs were observed. The 23,131 successful verified zero-persisted polls each returned the existing boundary row and left the cursor pair unchanged; they do not create new interval segments. One further zero-persisted poll is the Nov 18 21:55 API-error case and is not a verified no-op.

### Read-only adapter and verified interval rules

Keep the analytical library pure and I/O-free. Add a separate read-only DuckDB adapter that:
1. selects exactly one `run_id` and its source/quality/poll rows at a time;
2. verifies source occurrence-to-fact lineage and accepted/degraded/rejected counts;
3. validates the full poll chain in collector order using both cursor millisecond and occurrence count;
4. emits only qualifying verified interval segments and typed analysis observations;
5. computes a deterministic source-set fingerprint from ordered source identities and hashes; and
6. calls the existing functions without widening their eligibility or quality rules.

A poll may contribute continuity only when its boundary is VERIFIED, outcome and API status are OK, copy error is zero, the batch is not capped, cursor fields are complete and the before-pair matches the preceding after-pair. A successful zero-persisted poll with one returned boundary row and an unchanged pair validates the chain but adds no time segment. INITIAL_WINDOW is only the initial cursor seed; it is never itself a verified interval. Its observations remain degraded.

For each verified advancing transition with `cursor_msc_after > cursor_msc_before`, project integer-millisecond event-time buckets into the current half-open interval model as `[cursor_msc_before, cursor_msc_after + 1)`. This explicitly includes the terminal event timestamp. Merge overlapping/adjacent segments only within a single run. The current data has no occurrence-only cursor advances. If a future poll advances occurrences without advancing milliseconds, the present interval type cannot encode it; preserve raw facts and fail closed for continuity calculations until the type/adapter is extended. Never fabricate a positive duration for an equal-millisecond transition.

CopyTicks/API errors, capped batches, unverified boundaries, persistence failures, missing cursor values, regressions or chain discontinuities block interval construction across that boundary. Do not infer coverage from first/last tick timestamps or poll-call wall-clock times. No-op polls do not independently extend event-time coverage; a later verified cursor advance can span the intervening event-time period, while the terminal tail after the last event cursor remains uncovered.

### Metric semantics and reporting boundary

- Frequency counts ACCEPTED ticks and quote updates only inside the verified interval union; covered event-time duration is the denominator.
- Spread uses valid ACCEPTED Bid/Ask updates; retain raw price units and only convert to points using a positive identified tick size with specification-quality caveats.
- Quote gaps use valid ACCEPTED Bid/Ask updates and are calculated only within each verified interval.
- Realized volatility uses accepted explicit price updates and never bridges intervals.
- Sessions are caller-supplied broker-time windows; no automatic market-session naming or timezone conversion.
- Completed-bar integrity requires independently derived expected slots; forming samples never satisfy completed-bar slots.
- Clock output is diagnostic and preserves raw server/GMT bases without assuming UTC or Africa/Nairobi.

The first report is descriptive, quality-labelled and per-run. Each output carries formula version, source-set fingerprint, run ID, time basis, units, input/eligible/excluded/degraded/rejected counts, verified coverage and denominator. No metric produces a trade proposal, profitability claim, model-training label or order permission.

### Self-challenge

The tempting shortcut is to join polls and ticks by source epoch; this is wrong because each CSV path has its own epoch. The correct poll/fact key is run plus batch sequence. Do not interpret the 23,132 expected zero-row polls as missing facts. Do not pool run IDs, include initial-window or copy-error ticks in continuity metrics, bridge gaps across invalid cursor transitions, or map broker server timestamps to a timezone by assumption. A valid scratch ingestion is not proof of complete history. The read-only per-run adapter and preliminary quality-labelled four-run report have now been implemented and exercised in the isolated scratch profile. The remaining analytical gate is explicit metric-specific eligibility and sample-sufficiency policy; canonical promotion, RUNNING-run handling, history completeness, SLOs, strategy evaluation and trading remain independently gated.


## 16.8.95 Read-only four-run descriptive reporting and eligibility limits (2026-12-17)

### Reporting component and data boundary

The first reporting implementation is a local, per-run layer over the existing normalized DuckDB adapter and pure analysis functions. The builder is `research/tools/xauusd_market_data/build_research_report.py`; it emits Markdown and JSON artifacts at `research/xauusd-four-run-research-report-20261217.md` and `.json`. It opens the selected DuckDB in read-only mode, captures a pre-analysis SHA-256, performs analysis, captures the post-analysis SHA-256 and refuses to report success if the database changed. Rebuild requires explicit `--force` when output files already exist. The accepted input for this report is the isolated schema-v2 scratch profile with SHA-256 `eef0e65954671ae99d3d4728fe6ea115dfad1ca0db04ae34c05464df96e21011`; this is not canonical-store promotion.

The reporting adapter preserves the fully qualified collector run identity for lineage while normalizing only the fact-table run key where the persisted schema stores the source-run suffix. It selects one run at a time, retains occurrence-quality ledgers including rejected orphans, validates source identity and poll cursor transitions, projects only verified intervals, and derives source-set fingerprints from ordered source identities/hashes. The DuckDB is an input, not a report-output store. No facts, checkpoints, source objects or catalogue entries are written.

### Outcome classification is not an eligibility policy

The current run classifier returns `NO_TICK_FACTS`, `LOADED_NO_ACCEPTED_TICKS`, `LOADED_NO_VERIFIED_COVERAGE`, `NOT_ANALYZABLE` or `ANALYZED` from coarse run-level facts (raw fact presence, analysis error, accepted count and positive verified coverage). `ANALYZED` means the run yielded computable descriptive output under the current adapter. It does not evaluate metric-specific minimum coverage, minimum sample size, precision, degraded-share tolerances, statistical uncertainty or all source-family requirements. A report outcome must never be reused as a global quality flag or a claim that all emitted metrics meet research sufficiency.

The first four-run output classified 16 November as `LOADED_NO_ACCEPTED_TICKS`, 18 November 21:55 as `NO_TICK_FACTS`, and the 18 November 21:59 and 7 December runs as `ANALYZED`. The December 7 sample has 887 accepted and 3,739 degraded ticks, 227,748 ms of verified coverage (about 3.80 minutes) and a 20.12% coverage fraction. These values are descriptive of a short observed interval; they are not a peer-sized comparison with the 13.5296-hour main November run. No numeric eligibility threshold was inferred from these observations.

Metric semantics remain separate: frequency uses accepted observations over verified covered duration; spread uses accepted valid Bid/Ask updates and reports price units before optional point conversion; quote inter-arrival gaps are computed within each verified interval only; realized log volatility uses accepted explicit price updates and never bridges intervals. A later eligibility layer must define the source/quality/continuity/coverage/sample requirements separately for each metric and produce explicit not-eligible reasons. Until that layer is accepted, `ANALYZED` remains only a run-level computation status.

### Clock-gap evidence and query-boundary reconciliation

The main run's largest adjacent accepted-tick gap is 3,600,588 ms. The associated poll sequence range used by the report is 21,706–28,907 and contains 720 clock samples under that report query. An earlier diagnostic returned 721 samples with a different range, 21,702–28,902. The two counts are not produced by an identical sequence predicate; this is a query-window difference, not an established ingestion discrepancy. Record both exact boundaries whenever quoting these counts.

The captured XAUUSD schedule is 01:00–00:00 on the relevant Wednesday/Thursday server-time sessions, and the observed gap overlaps the midnight-to-01:00 scheduled break. Continued polling with no non-OK API result supports, but does not conclusively prove, a schedule-related absence of XAUUSD quotes. The collector's OnTimer `TimeCurrent()` value can refer to the latest quote from any Market Watch symbol. Consequently `fresh_quote_crosscheck` does not independently prove a fresh XAUUSD quote; neither terminal-connected nor terminal-trade-allowed state proves the instrument was open or quoting. Do not use these clock labels to fill or bridge market-data gaps.

### Degraded 7 December symbol specification

The 7 December specification is degraded because tick-value profit/loss fields are zero (`ZERO_TICK_VALUE`, `ZERO_TICK_VALUE_LOSS`, `ZERO_TICK_VALUE_PROFIT`) even though recorded tick size is positive at 0.01. Price-space statistics do not depend on monetary tick value. Conversion to points may use the positive tick-size field only with the specification-quality caveat. Monetary tick-value conversion, contract valuation and P&L calculations are unavailable for this run from the recorded specification. Do not substitute the November run's tick value or a current broker specification retrospectively.

### Host verification and next engineering gate

The operator reported 50/50 focused tests on Python 3.14.4: 19 DuckDB adapter tests, 7 report-builder tests and 24 pure-analysis tests. The report generation command completed and reported `DATABASE UNCHANGED: True`. These tests validate the exercised code paths and fixtures; they do not independently validate complete broker history or statistical sufficiency.

Next engineering work is to formalize metric-specific eligibility and sufficiency policy, encode it separately from run outcome classification, add tests for missing/degraded source families and insufficient coverage/sample counts, and expose metric-level status/reasons in both Markdown and JSON. Do not add guessed thresholds or pool runs to make sample sizes appear sufficient. Canonical promotion, RUNNING-run data, timezone mapping, SLO acceptance, strategy/model work and broker authority remain separate gates.
