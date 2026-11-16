# Jolla AI Trading System — Product Requirements Document

**Status:** Proposed product baseline. The first engineering deliverable is a read-only Gold Market Research Workbench; automated trading remains blocked by separate authorization and execution gates.  
**Version:** 0.3  
**Repository:** jolla3/jolla-trading-system  
**Product type:** Local-first, AI-driven MT5 trading and research system  
**Initial execution mode:** Shadow decisions first; demo-only execution after explicit gates  
**Last updated:** 2026-11-16


## 1. Product definition

Build a local-first AI trading system for MetaTrader 5 (MT5) that observes market and event information, forms its own trading thesis, makes discretionary entry and position-management decisions, and produces an auditable record.

The product is **one account-scoped, portfolio-aware AI trader**. One pinned model release and one discretionary decision authority evaluate multiple explicitly allow-listed instruments using shared portfolio context. This is not a collection of independent per-symbol traders with separate risk budgets, a capital allocator, a portfolio optimizer or an agent swarm.

The AI receives two distinct decision contracts:

- **Entry evaluation**, scoped to an account reference and symbol. Its only actions are NO_NEW_EXPOSURE, PROPOSE_LONG and PROPOSE_SHORT. A proposal is not an order and grants no execution authority.
- **Position management**, scoped to an account reference and one identified AI-managed position. Its only actions are HOLD, REDUCE and EXIT. Each request applies to exactly one position lifecycle.

Entry abstention does not imply a position-management decision. HOLD on one position does not prevent EXIT on another. The two request types have independent snapshots, dependencies, deadlines, scheduling and result lifecycles. The same model release may serve both; they are separate logical requests, not separate AI agents.

Account safety is **not a third AI decision type**. A deterministic account supervisor owns account eligibility, aggregate exposure, risk reservations, margin, broker constraints, trading permissions and operational safety. It may approve or reject a proposal, but it does not select market direction or invent a replacement trade.

The AI may originate a trade idea directly from validated market-state evidence. A deterministic indicator strategy is **not** required to fire first and supply a candidate. Trend pullbacks, liquidity-sweep reversals, breakout/retests, range mean reversion and other playbooks are reference patterns, not mandatory signal gates. The model may propose another explicit thesis or abstain.

The AI has no direct MT5 order API, shell, arbitrary code or unrestricted account authority. The trusted execution boundary validates every proposal against current broker and account state. It must not silently reverse direction, add to exposure, widen the AI thesis or manufacture a different trade.

This is a research and engineering product. No strategy, model or architecture is assumed profitable. The first implementation deliverable is a read-only Gold Market Research Workbench that makes raw HFM MT5 observations traceable, validated, queryable and suitable for descriptive research before any AI decision or order-execution capability is built.

## 2. Product and intended operator

### Product

A standalone local-first MT5 research and trading system, independent of the general-purpose JARVIS/Mission Control runtime. Its first usable subsystem is the Gold Market Research Workbench: read-only capture validation, raw-data preservation, normalized research storage and descriptive reporting. The eventual AI trading service adds model release identity, decision schemas, policy configuration, decision journals, replay datasets and evaluation records on top of that evidence foundation. The workbench does not itself issue trade recommendations or broker commands.

### Intended operator

A solo developer who wants an AI to make evidence-grounded trading decisions using price action, multi-timeframe context, volatility, liquidity, market sessions, economic events, news, current positions and account state.

The first release is for the operator's controlled research and MT5 demo environment. It is not a commercial signal service or a multi-client trading platform.

### Known environment constraints

- Development host: Ubuntu on an HP EliteBook 840 G5, Intel i5-8350U, 16 GB RAM, integrated graphics.
- MT5 currently runs in the existing Wine-based environment. The exact supported bridge and process boundary must be verified before choosing an integration.
- Local Ollama is available. A Qwen 4B Instruct model is the current model candidate from prior planning, but its exact installed ID, digest, quantization, context configuration and performance must be verified before pinning a trading release.
- Prefer local inference and zero-cost development paths. Do not make a paid inference service a required dependency.
- Preserve the existing V29 source and journal evidence. Do not rewrite or modify the legacy project as part of initial repository setup.

## 3. Product principles

1. **AI owns the thesis and discretionary action.** Market-state calculations describe evidence. They do not covertly force trade direction.
2. **NO_NEW_EXPOSURE is a valid entry decision.** The system must not trade merely to prove that it is active.
3. **Evidence must be grounded.** Every price, level, event and account fact used in a plan must resolve to the decision snapshot or a cited source record. Unknown data stays unknown.
4. **Safety remains deterministic.** The model cannot choose unrestricted volume, increase risk caps, disable protective requirements, switch account mode or bypass broker checks.
5. **Two operating speeds.** MT5's fast event path handles observations and existing-position protection. AI reasoning runs asynchronously on meaningful snapshots and never blocks OnTick().
6. **News is first-class market information.** Scheduled events and unscheduled breaking news are distinct inputs with source, timestamp, freshness and affected-instrument/currency context.
7. **No forced indicator recipe.** BOS, sweeps, FVG, order blocks, moving averages, volume, ATR, session and other measurements are possible evidence, not universal mandatory votes.
8. **Version every outcome-changing dependency.** Model weights, prompt, schema, data source, EA build, risk policy and evaluation set must be identifiable.
9. **Learning must be measurable.** The system records decisions and outcomes, evaluates them offline and promotes changes only after validation. A winning streak or persuasive LLM explanation is not proof of an edge.
10. **Preserve working assets until evidence says otherwise.** V29 is a legacy system to audit, not a disposable prototype.

## 4. User goals

The operator needs to:

- See what the AI observed, what it concluded, what evidence supports the thesis and why it chose to trade, wait, manage or abstain.
- Allow the AI to originate opportunities without a hardcoded indicator strategy having to generate a candidate first.
- Evaluate multiple market playbooks without locking the account to one strategy.
- Account for scheduled economic releases, actual-versus-consensus surprises, revisions and market reaction, plus breaking news where a trustworthy feed exists.
- Prevent stale, unsupported, malformed or economically invalid plans from reaching the broker.
- Keep existing broker-side protection working during an AI timeout, service crash, terminal restart or data-provider failure.
- Replay historical decisions using only information that was available at each historical timestamp.
- Learn from losing trades, rejected opportunities, missed opportunities and winning trades without changing live rules recklessly.
- Run the initial development and validation path without requiring paid model inference.


## 5. Scope

### 5.1 Initial product scope

- One local-first account-scoped AI trader with shared portfolio awareness across multiple explicitly allow-listed instruments.
- Shadow evaluation may cover multiple approved symbols. The first demo execution pilot is restricted to one verified instrument on one dedicated MT5 demo account; other allow-listed symbols may remain in shadow mode.
- A narrow instrument allowlist selected only after broker symbol specifications and V29 evidence are audited. Existing journal names include XAUUSD, XAUUSD247 and US100.F; current broker availability and equivalence are not assumed.
- A factual market-state pipeline: timestamped quotes, bars, spread, volatility, structure, liquidity, session, instrument specifications, active positions and account state.
- A news/event pipeline that distinguishes scheduled economic calendar events from unscheduled breaking news.
- One version-pinned local model release serving separate entry and position-management decision contracts.
- A deterministic portfolio/account supervisor and one controlled account execution coordinator.
- Atomic local persistence of each admitted entry intent and its account-risk reservation, followed by separate broker submission and reconciliation.
- Append-only decision, reservation and broker-execution evidence sufficient for replay and audit.
- Shadow decisions before any order authority.
- Historical replay/backtesting and restricted demo forward testing before any consideration of live execution.

### 5.2 Later scope, only when justified

- Expansion of the instrument allowlist and demo execution coverage after each symbol's market-data, contract, risk and execution behaviour is validated.
- Additional asset classes after separate instrument and broker validation.
- Additional trusted news providers and broader macro/cross-asset data.
- Historical similarity retrieval from the system's own point-in-time decision/outcome archive after the structured journal is reliable and retrieval adds measured value.
- Separate numerical prediction or classification models only if they demonstrate incremental value over the AI baseline.
- Optional additional AI roles only when a measured need justifies the latency, compute and complexity.
- A separately reviewed live-account capability. It is not part of the initial release and must not be exposed as a hidden switch.


### 5.3 First deliverable — Gold Market Research Workbench

**Purpose:** turn broker-provided gold observations into a traceable local research dataset and reproducible descriptive reports. This is the first implementation milestone, not a trading strategy or a model-training milestone.

**Intended operator:** the solo project operator developing and validating the Jolla AI Trading System. The workbench is local-first, single-user and operated from the existing Ubuntu/MT5 environment.

**Initial instruments and data boundaries:**

- Start with the exact HFM symbols XAUUSD and XAUUSD247. Treat them as separate broker instruments and separate datasets; the 24/7 label does not establish economic equivalence with standard XAUUSD.
- Keep LIVE and DEMO data separate. Dataset identity includes broker/company, account environment, server, exact symbol and the observed contract-specification version. Do not merge LIVE with DEMO, or XAUUSD with XAUUSD247, during ingestion or analysis.
- Preserve the broker/server timestamps and the original source fields. UTC normalization is additional metadata, not a replacement for the source time.
- The existing read-only MQL5 collector is the observation producer. Its configured symbol allowlist, not the chart symbol, determines which instruments it collects.
- Collect only the streams actually emitted by the collector and validated against its schema: tick records, quote snapshots, historical and forming bars for M1/M5/M15/H1/H4, poll metrics, clock samples, session observations, symbol specifications, manifest metadata and collector events. Do not promise fields that the source schema does not provide.

**First research outputs:**

1. A run-integrity report covering identity, status, file hashes, encodings, headers, row validation, tick continuity and poll-metric-to-persisted-row reconciliation.
2. A separate coverage report showing observed periods, scheduled-session coverage, no-quote intervals, missing bars and collection interruptions. A structurally valid file is not proof of complete market coverage.
3. A descriptive market report covering tick frequency/inter-arrival, quote freshness, bid/ask spread, mid-price changes, volatility/range summaries, timeframe bar coverage and session comparisons.
4. Versioned derived datasets and reproducible report manifests that identify their input run/file hashes and calculation version.

**Initial collection target:** approximately four calendar weeks of LIVE XAUUSD observations beginning 2026-11-16, reviewed at the end of the period. Four weeks is a review point, not a guarantee of adequate sample size or market-regime coverage. Scheduled closures, missing sessions and data-quality failures must be accounted for explicitly. Continue collection beyond the review point if coverage is inadequate.

**Authorization boundary:**

- Research authorization permits read-only LIVE or DEMO market-data collection when the collector has no broker order/position-modification path and terminal automated trading is disabled.
- A LIVE account being the data source does not grant LIVE execution authority. The account may report that broker trading is allowed; that is distinct from the application's research authorization.
- The collector must never submit, modify or close orders or positions. No OrderSend/CTrade execution path, trade coordinator or account-risk reservation system is part of this workbench.
- The operator reports that MT5 Algo Trading is OFF during the current LIVE capture. The run manifest nevertheless records terminal_trade_allowed=true. This telemetry disagreement must be explained by source/property audit before the permission field can be trusted. Keep Algo Trading disabled; do not treat the manifest value as proof of the current UI state.

**Out of scope for this first deliverable:** AI trade decisions, execution, profitability claims, predictive signals, model training, online learning, multi-agent orchestration, cloud services, SaaS, multi-user access and a dashboard. Start with CLI validation and machine-readable/Markdown reports. Add charts after metric definitions and data-quality semantics are stable.

**Acceptance boundary:** the workbench may establish that a run is structurally valid and that recorded persistence reconciles. It must separately report coverage and representativeness; it must not promote a run to “research-ready” solely because CSV validation passed.


## 6. AI decision responsibilities

The model receives a bounded, immutable and timestamp-aligned snapshot with an explicit decision scope. Account login, broker credentials and operational position tickets remain inside the trusted execution boundary. The model receives opaque account and position references plus only the portfolio facts needed for the decision.

### Entry evaluation

One entry request is scoped to an account reference and one symbol. The model may return exactly one of:

- NO_NEW_EXPOSURE: abstain from opening new exposure on that symbol. This says nothing about the management of existing positions.
- PROPOSE_LONG: propose a new long exposure with a thesis, evidence, conditional entry, invalidation and protective-stop/target references.
- PROPOSE_SHORT: propose a new short exposure with the same required supporting information.

A proposal is not an executable order. The model does not choose final lots, leverage, account-risk capacity or broker filling policy. A proposal must include exact snapshot identity, consumed dependency versions, evidence references, intended holding horizon, expiry and uncertainty/missing-data details.

### Position-management evaluation

One management request is scoped to one opaque position reference that resolves internally to an account and stable position lifecycle identifier. The model may return exactly one of:

- HOLD: make no discretionary modification to that position.
- REDUCE: propose a target_remaining_fraction strictly between zero and one, measured against the position volume in the consumed snapshot.
- EXIT: propose closing the identified position.

For REDUCE, the deterministic executor calculates the close volume and validates both the requested close and resulting remaining volume against broker volume step/minimum/maximum rules. An unrepresentable reduction is rejected; it is not silently converted into an exit or a different reduction. Zero is EXIT; one is no reduction and is not a valid REDUCE value.

A missing position decision is not an implicit HOLD and grants no permission to modify the position. A decision for one position cannot be applied to another. Entry and management requests are not combined into one required model response.

### Shared restrictions

The model may:

- Interpret regime and market context, form and explain a thesis, and choose or reject optional playbooks.
- Identify conflicting evidence, uncertainty, missing data and reasons to abstain.
- Propose an entry zone/trigger, order type, thesis invalidation, protective-stop and target references, expected holding horizon and reassessment conditions for an entry proposal.
- Reassess an identified position at defined asynchronous checkpoints.

The model must not:

- Invent prices, candles, levels, news, forecasts, actual values, account facts or position state.
- Treat its confidence score as a calibrated probability or risk budget.
- Choose unrestricted lots, leverage, maximum exposure or a broker filling policy.
- Call MT5 order APIs, execute shell commands, run arbitrary code or modify its own runtime.
- Change live strategy/risk/model rules after a trade outcome without a separately reviewed and validated release.
- Add to an existing exposure or reverse it automatically.

For the first release, permit at most one AI-managed exposure per symbol. No adding, simultaneous opposite AI-managed exposure on the same symbol or automatic reversal is allowed. A reversal requires confirmed closure, a new snapshot and a fresh entry decision. Positions opened manually or by another system are not automatically adopted.

Protective SL execution, emergency exits, margin safeguards and account loss controls must not wait for an LLM response. AI position-management decisions operate at measured asynchronous checkpoints; they are not tick-level emergency controls.

## 7. Market and news intelligence requirements

### Market information

Where valid and available, the state packet includes:

- Symbol, broker/server time, UTC time, quote age, Bid, Ask, spread, tick size/value and relevant contract properties.
- Multi-timeframe OHLCV bars with completed bars distinguished from incomplete bars.
- Recent tick/quote summaries and data completeness flags.
- Swing structure, prior highs/lows, liquidity levels, sweeps, BOS/CHOCH, FVG/OB/zones, session levels and HTF context only when their semantics have been verified.
- Volatility and regime measurements, relative spread, session state and volume/tick-volume limitations.
- Open positions, actual fill, stops/targets, unrealized exposure, recent trade context and account-level risk state.

### Scheduled economic events

The system should capture, where a reliable source provides them:

- Event identity, country/currency, importance and affected instruments.
- Scheduled release time, original source timezone, broker-server time and normalized UTC time.
- Forecast/consensus, previous value, revised previous value and actual value.
- Source identity, retrieval/publication time, freshness and completeness.
- Pre-release conditions and post-release price, spread, volatility and liquidity reaction.

### Unscheduled breaking news

Breaking news requires a separate source adapter. No provider is selected by this PRD. The system must preserve publisher/source identity, publication and retrieval timestamps, affected instruments/currencies, source freshness and uncertainty. Headlines and article text are untrusted input; the AI must not treat a single headline or generic sentiment label as a trade signal.

If required event/news data is missing, stale, contradictory or unavailable, the system must mark the state as unknown. Event-sensitive new entries must abstain when required context cannot be verified. Existing protective management must continue.

### News decision stages

- Before release: assess event proximity, consensus, previous values/revisions, known risks and conditional scenarios. Never claim to know an unreleased actual value.
- At release: use actual figures only after their publication timestamp and preserve revisions.
- After release: reason from observed price reaction, spread, volatility, liquidity and follow-through. Continuation, retest, reversal or NO_NEW_EXPOSURE for entry evaluation are alternatives, not hardcoded actions.


## 8. Safety, execution and operational constraints

A deterministic account supervisor is shared across every symbol and position. It does not make discretionary market decisions. Its checks are separated into five policy classes:

1. **Broker constraints:** trade mode, supported margin mode, symbol permissions, execution/filling mode, volume steps, stop/freeze distances, market state and broker contract specifications.
2. **Account risk:** per-trade risk, conservative aggregate open and reserved risk, gross exposure, free/used margin, position/order counts, daily loss and drawdown.
3. **Data integrity:** snapshot identity, quote and event freshness, source provenance, contradictory data, position-state freshness and decision expiry.
4. **Operational safety:** coordinator ownership, durable intent/reservation persistence, duplicate prevention, restart recovery, unknown outcomes, disk health and reconciliation.
5. **Trading restrictions:** approved symbol list, configured session/event/spread/slippage restrictions and the explicit no-add/no-reversal/one-exposure-per-symbol policy.

The initial execution pilot must verify and pin the exact broker server and account identity in the trusted execution layer. It must require ACCOUNT_TRADE_MODE_DEMO, record the exact ACCOUNT_MARGIN_MODE, allow only margin modes that have been explicitly tested, and verify ACCOUNT_TRADE_ALLOWED and ACCOUNT_TRADE_EXPERT. Contest, real, unknown or unexpected account/margin modes fail closed. Actual login numbers and broker identifiers are not unnecessarily exposed to the model.

Every position decision resolves its opaque position reference to POSITION_IDENTIFIER, enumerates live positions to locate the matching lifecycle, obtains the current POSITION_TICKET, reselects that ticket and refreshes properties immediately before an operation. The executor rejects a decision if account identity, symbol, side, volume or other decision-relevant state no longer matches the consumed snapshot. A ticket change alone is not necessarily a lifecycle change; a changed side or material position state invalidates the decision.

The initial account is dedicated to the system. Manual or third-party orders must not alter AI-managed symbols. Every system order/deal must be attributable to a durable intent and broker records. A foreign or unexplained deal on an AI-managed symbol triggers ownership quarantine: freeze new exposure on that symbol, reconcile orders/deals/positions and never automatically adopt the resulting position. In netting mode, a mixed aggregate position is not assumed wholly AI-owned. Expected broker-generated SL/TP deals are recognized only when their order/deal/position chain matches a known owned lifecycle; a deal reason alone is insufficient proof. An external trade on another symbol still updates portfolio risk and can block new admissions.

### Atomic local admission and reservations

Before a new entry is submitted, the supervisor calculates permitted risk and margin, then atomically checks the current local risk ledger and reserves capacity across the account. Existing actual exposure, working orders and unresolved reservations are counted conservatively. Opposite positions and correlated symbols are not assumed to offset one another.

The intent record and its risk reservation must commit in the same local SQLite transaction. SQLite BEGIN IMMEDIATE is the candidate admission transaction: it acquires the write transaction before reading the reservation ledger and writing the intent/reservation. Uniqueness constraints prevent duplicate active entry scopes. A bounded SQLITE_BUSY or persistence failure fails closed; it never bypasses admission.

The database transaction ends before any MT5/bridge call. Local database atomicity does not extend to the broker. A broker timeout or process crash after dispatch begins remains ambiguous until reconciliation. Reservations survive restart and are not released merely because an HTTP call, EA function or OrderSend call returned.

Confirmed fills become actual exposure. A reservation remains for an unfilled remainder only while the broker confirms that quantity is still a live working order. FOK, IOC and RETURN behaviours differ and are available according to symbol execution/filling settings; the executor inspects actual order state and remaining volume instead of assuming every partial fill leaves an order working. A cancelled, rejected or expired remainder is released only after broker confirmation. A requested REDUCE or EXIT does not reduce recorded exposure until confirmed deals and refreshed position state prove the change.

The V1 account execution coordinator is the only local authority permitted to send broker commands. It serializes broker submissions for the account. Before submission, the supervisor performs a final fresh broker/account/position check. A manual or external broker action can still occur between that check and broker receipt; the dedicated-account assumption reduces this race but cannot make the local database and MT5 one atomic system. Detected external activity causes reconciliation and quarantine.

No exactly-once broker execution guarantee is claimed. Local intent idempotency and one unresolved submission per scope reduce duplicates, but an ambiguous broker request is UNKNOWN and is never blindly resent. The bridge reconciles orders, deals and positions before any further action. Account reservations are retained until the actual state is sufficiently established.

The kill switch blocks new entries. It must not remove an existing protective stop or disable required position protection. No martingale, grid recovery, loss doubling, unbounded averaging down or loss-recovery mode is permitted.


## 9. Learning and experience

The learning loop is an evidence pipeline, not an automatic live self-modification loop.

Preserve three distinct records:

1. **Immutable decision snapshot:** what the system knew, with source timestamps, schema, dependency versions and content hash.
2. **AI decision record:** what the model proposed for that snapshot, with decision type/scope, model release, prompt/schema versions, output, evidence references, expiry and validation result.
3. **Broker execution record:** what the broker actually accepted, placed, filled, partially filled, rejected, cancelled or closed, with order/deal/position identifiers, costs and reconciliation evidence.

Broker orders, deals and current positions are authoritative for execution reality. A model response is not evidence of a fill, and a snapshot is not a substitute for the broker's current state.

The initial structured journal uses SQLite for decision, policy, reservation and execution metadata. Versioned local market/event files hold larger tick, bar and source archives. Do not add a vector database merely to journal decisions.

Benchmark the model with three independent scorecards:

- **Factual grounding:** every factual claim resolves to the exact supplied snapshot, calculation or source record; no future information or fabricated market/event/position facts.
- **Decision quality:** thesis/evidence consistency, invalidation logic, horizon fit, uncertainty and appropriate abstention under a predefined rubric. Use multiple independent annotations for interpretive cases, record reviewer disagreement and retain ambiguous cases rather than forcing a universal label.
- **Economic outcome:** chronological replay/forward results after realistic spread, commissions, swaps, slippage, latency, gaps, rejects, partial fills and account-risk constraints.

Compare Qwen with an always-abstain baseline and a simple transparent strategy baseline. Record every experiment, model/prompt/schema/policy revision and the number of trials. Freeze benchmark inputs and scoring rules before the final chronological holdout; do not tune against that holdout. The benchmark must be allowed to conclude that Qwen is worse than always abstaining.

Similarity retrieval may be considered later only when the journal is reliable and a point-in-time ablation shows incremental value. Model/prompt/playbook/risk changes remain separately versioned candidates. No change is promoted solely because it follows one win or loss.

## 10. Non-goals and explicit constraints

- No promise or target claim of guaranteed profit, a specific win rate or recovery of previous losses.
- No live-account trading in the initial product. Read-only LIVE market-data collection is permitted under Research authorization, but it grants no order or position-modification authority.
- No requirement for paid inference or cloud AI to operate the initial system.
- No LLM call on every tick and no LLM inference inside MT5 OnTick().
- No mandatory deterministic setup candidate before the AI may form a thesis.
- No requirement that all indicators agree or that every listed playbook must always be active.
- No multi-agent swarm, vector database, dashboard, SaaS, Docker migration or third-party trading bot adoption in the first milestone without a measured requirement.
- No online reinforcement learning or automatic rule/model mutation after each trade.
- No automatic code generation/execution or unrestricted browser, shell or terminal access.
- No martingale, grid, loss doubling or unbounded averaging down.
- No claim that an existing journal alone is sufficient for full historical market replay.


## 11. Authorization stages and delivery phases

Authorization stages define what the running system is permitted to do. Engineering delivery phases define what has been built and evidenced. They are separate controls; completing an engineering phase does not silently grant a higher authorization.

### Authorization matrix

| Authorization | Permitted | Not permitted |
|---|---|---|
| Research | Read-only MT5 inspection, market/event data collection, model benchmark, historical replay and architecture development | AI order authority or position modification |
| Shadow | Live/replay observations and logged AI entry/position decisions across approved symbols | Broker order submission or position modification |
| Demo execution | Restricted AI-generated orders on one verified dedicated demo account and initial one-symbol execution allowlist | Live/contest accounts, unapproved symbols, adding exposure, automatic reversal or unmanaged/manual interference |
| Live | Separately authorized deployment with explicit account, symbol, risk and operational limits | Any capability outside that separate approval |

Profitability is not required to test the demo execution pipeline. Demo execution authority does require verified account/data integrity, position ownership and lifecycle handling, durable reservations, coordinator crash recovery, unknown-outcome reconciliation, protective controls, factual grounding and basic decision-quality/abstention thresholds set before the evaluation. Structurally valid JSON alone is not sufficient.

Live authorization is separate. It requires positive, statistically credible out-of-sample economic evidence after realistic costs, chronological holdout integrity, adequate sample size, drawdown/tail-risk analysis, robustness across relevant conditions, operational reliability and explicit human approval. Acceptance thresholds are declared before evaluating the sealed final holdout.

### Engineering delivery phases

#### Phase 0A — Gold Market Research Workbench (read-only)

Establish the gold data contract, reconcile the collector and ingestor source provenance, preserve completed raw runs, validate schemas and tick continuity, implement idempotent local ingestion, and produce coverage/descriptive reports. Use the completed DEMO XAUUSD247 capture as the first frozen engineering fixture. The LIVE XAUUSD capture may continue independently; do not restart or modify it to develop the workbench.

**Exit condition:** a frozen run can be validated, archived without mutation, imported idempotently, queried by environment/server/symbol/time range, and reported with separate structural-integrity and temporal-coverage results. The source/permission telemetry discrepancy is documented and resolved before the collector's LIVE safety status is signed off. No trade execution capability is present.

#### Phase 0 — Preserve and audit V29 (read-only)

Confirm the exact source tree, include graph, EA property version, installed copy, compiled artifact if available, runtime inputs, session override, broker/account type, symbol specifications and log/journal provenance. Trace actual tick handling, new-bar entry evaluation, news/calendar support, every decision-affecting field, risk sizing, execution receipts, exit/partial-close handling, position identity and journal writes.

Classify relevant artifacts as KEEP, REPAIR, MERGE, REMOVE, UNUSED, LEGACY, NEEDS VERIFICATION or RESEARCH ONLY.

**Exit condition:** a source-to-runtime evidence map and reuse decision exists. No source changes during this phase.

#### Phase 1 — Market-state and AI benchmark (research/shadow)

Build/validate the structured market-state inputs and the two decision contracts. Pin the exact local model identity. Measure end-to-end latency, context fit, factual grounding, interpretive decision quality, abstention, schema reliability and consistency across multiple market conditions. Log multiple symbols in shadow mode without order permission.

**Exit condition:** reproducible frozen benchmark results and shadow decisions; inference does not block MT5 or protective management; stale and malformed results are rejected.

#### Phase 2 — Historical replay and research

Determine what history is complete enough to reconstruct point-in-time states. Include only information available at each decision timestamp. Model realistic spread, commissions, swaps/financing, slippage, gaps, execution delay, rejects, filling behaviour and partial fills where data supports them.

Compare always-abstain, a simple transparent baseline and Qwen. Use chronological development/validation/untouched-test periods and walk-forward evaluation. Record all trials and prompt/model/policy revisions.

**Exit condition:** reports include all three scorecards, realistic costs, data gaps, sample size and negative results. No profitability assertion is made from in-sample results.

#### Phase 3 — Restricted MT5 demo execution pilot

Enable order authority only after the demo account identity, exact supported margin mode, initial one-symbol allowlist, bridge, coordinator ownership/recovery, ownership attribution, risk reservations, broker reconciliation, fault handling and independent protective controls pass review. Other approved instruments may remain shadow-only.

Test process crash/restart, second-instance launch, stale coordinator messages, terminal restart, AI timeout, stale plans, manual/foreign deal detection, FOK/IOC/RETURN outcomes, partial fills, unknown execution outcomes and kill-switch behaviour.

**Exit condition:** all commands are attributable, locally deduplicated, risk-reserved, revalidated and demo-only; every unresolved request remains reserved and is reconciled; existing protective management survives AI/service failure. Profitability is not a prerequisite for this execution-safety test.

#### Later — Broader research and deployment decision

Expand symbol execution coverage, event sources, strategy playbooks, models or account modes only through separately versioned and reviewed changes. Live-account capability requires the separate authorization above and is not part of the initial release.


## 12. Acceptance criteria

The product is not accepted based on profitability claims or number of trades.

It must demonstrate:

- One account-scoped AI decision authority with independent entry and per-position management contracts.
- A traceable AI-originated thesis that does not depend on a mandatory hardcoded candidate signal.
- Correct independent abstention and position handling: NO_NEW_EXPOSURE does not suppress management; each management decision identifies exactly one owned position.
- Correct handling of incomplete data, contradictory evidence, unknown events, expiry and dependency-based supersession.
- Reproducible snapshots, model outputs, reservation transitions and broker receipts tied to exact versions.
- Verified account identity, trade mode, margin mode, permissions and symbol contract.
- Atomic local intent/reservation admission under concurrent proposals; no claim of atomicity with MT5.
- Single-coordinator ownership, crash recovery, no timeout-based takeover and no readiness before reconciliation.
- Conservative account-wide risk accounting across actual exposure, working orders and unresolved reservations.
- Correct FOK/IOC/RETURN remainder accounting based on actual broker order state.
- Position lifecycle resolution by stable identifier plus refreshed current ticket/state.
- No stale, malformed, unsupported, foreign-owned or duplicate operation reaching the broker.
- Correct handling of ambiguous submission/close outcomes without blind retry or premature reservation release.
- Broker-side protection and safe failure behaviour.
- A frozen benchmark with factual, decision-quality and economic scorecards, always-abstain and simple baselines, independent annotations for interpretive cases and an untouched chronological holdout.
- Demo-only execution during the initial automated trading pilot; first demo execution restricted to one verified symbol.
- Evidence and negative results retained so the system can be disproved, audited and improved.

A valid response schema is necessary but not sufficient for demo authorization. Positive economic performance is not required for the demo execution-safety test; it is required, with predeclared statistical and risk criteria, before live authorization is considered.

### 12.1 Gold Market Research Workbench acceptance criteria

The first workbench milestone is accepted only when all of the following are evidenced:

- A run is identified by a unique run ID, account environment, broker/company, server, exact configured symbols, collector version, terminal build, configuration identity and start/stop state.
- Raw capture files are preserved byte-for-byte outside Git. Each archived file has a SHA-256 digest, byte size, encoding, schema identity and row count.
- UTF-8 and explicit headers are required. Encoding is not guessed from row contents, and a data row is never silently treated as a header.
- A final run import requires a stopped/finalized run. Active-file ingestion is not supported until the collector implements an explicit safe file-rotation/closed-segment contract.
- CSV schema and row validation, tick continuity/batch validation, poll-error review and persisted-row reconciliation are reproducible.
- Re-importing the same source-file hash is idempotent. A changed file at an already-seen run/path is detected as a conflict; it is not silently overwritten or double-counted.
- LIVE/DEMO, server and exact symbol identities remain isolated in all storage keys, queries and reports.
- Time conversion preserves original broker time and records the offset/quality evidence used for UTC normalization. A fixed UTC offset is not assumed across all dates or daylight-saving changes.
- Structural integrity, temporal coverage and research suitability are reported separately. Missing observations during broker closures are not automatically called data loss; unexplained gaps during a confirmed open session are surfaced.
- Descriptive metrics have explicit definitions, units, time windows and calculation versions. Spread is reported in price units and, where contract metadata is verified, in points/ticks; these units are not conflated.
- Every derived dataset/report identifies its source run/file hashes and analysis version. Raw data is never rewritten by validation, ingestion or analysis.
- Research storage is separate from the future execution ledger. Importing or analysing market data cannot create broker commands, reservations or trade decisions.
- The workbench runs locally without a required paid API, hosted database or cloud dependency.



## 13. Initial legacy evidence — provisional, not a performance baseline

The local inventory identified V29-related source and MT5 journals, but the journal records have not yet been reliably attributed to one exact EA build, input set, account session and symbol contract.

The current exploratory parsing found:
- XAUUSD: 500 data rows in the journal, with 329 records matching the 44-field schema and 171 older 30-field rows excluded from that calculation.
- XAUUSD247: 160 records matching the 44-field schema.
- US100.F: 67 records matching the 44-field schema.
- EURUSD: header only, no closed records.

These counts are evidence leads only. The reported monetary P&L and win/loss statistics are not accepted as a validated V29 baseline because build attribution, account currency, journal schema history, active input values and broker-side deal reconciliation have not been established. Do not combine these records into a profitability claim or use them as clean AI training labels yet.


## 14. Initial Gold research evidence and unresolved issues

The following facts are the establishment baseline as of 2026-11-16. They are evidence about the current engineering state, not claims about market representativeness or strategy performance.

**Completed DEMO XAUUSD247 engineering capture**

- Run: 20261114_172117_554086070
- Broker/server: HFM Investments Ltd / HFMarketsKE-Demo2
- Environment and configured symbol: DEMO / XAUUSD247
- Collector: v1.05; terminal build 6230
- Final state: STOPPED; 29,371 poll records
- Final validator: 129 CSV files, 48,373 data rows, zero file issues, cross-chunk tick validation passed, zero CopyTicks errors, and 4,510 metric-reported persisted ticks matching 4,510 actual tick rows.
- This is a successful engineering smoke/stability capture. Its weekend timing and finite sample do not make it a representative standard-XAUUSD or full-market dataset.

**LIVE XAUUSD capture observed on 2026-11-16**

- Run: 20261116_125554_93567973
- Broker/server: HFM Investments Ltd / HFMarketsKE-Live2
- Environment and configured symbol: LIVE / XAUUSD only
- Collector: v1.05; run was observed in RUNNING state during the first Monday-session log review.
- The user states MT5 Algo Trading is OFF. The run manifest reports account_trade_allowed=true and terminal_trade_allowed=true. The first field is the broker account's permission; the second field's exact MQL5 property/source mapping and its disagreement with the reported UI state remain unresolved. This is a source/runtime telemetry audit item, not something to explain away.
- Do not stop, restart or change the ongoing capture merely to update documentation. Keep Algo Trading OFF and verify the mapping in a separate controlled review.

**Repository/source provenance**

At this establishment review, GitHub repository jolla3/jolla-trading-system on main contains the three product/architecture documents and research/candidate-repository-review.md, but no collector or Python ingestion source. The working collector/ingestor prototype has been exercised from the operator's local xauusd-pipeline checkout. Before additional implementation commits, reconcile the canonical code repository, remote and branch, and connect its exact source/test commit to this documentation baseline. Do not imply code is present on main when it is not.

## 15. References and technical leads

- MetaQuotes, MT5 OnTick: https://www.mql5.com/en/docs/event_handlers/ontick
- MetaQuotes, MT5 economic calendar: https://www.mql5.com/en/docs/calendar
- MetaQuotes, MT5 Strategy Tester: https://www.metatrader5.com/en/terminal/help/algotrading/testing
- MetaQuotes, MT5 Linux installation: https://www.metatrader5.com/en/terminal/help/start_advanced/install_linux
- MetaTrader5 Python package platforms: https://pypi.org/project/metatrader5/
- MetaQuotes, account properties and trade/margin modes: https://www.mql5.com/en/docs/constants/environment_state/accountinformation
- MetaQuotes, position properties and identifiers: https://www.mql5.com/en/docs/constants/tradingconstants/positionproperties
- MetaQuotes, position enumeration and fresh selection: https://www.mql5.com/en/docs/trading/positiongetticket and https://www.mql5.com/en/docs/trading/positionselectbyticket
- MetaQuotes, order execution/filling policies: https://www.mql5.com/en/docs/constants/tradingconstants/orderproperties
- MetaQuotes, MqlTradeResult and request_id: https://www.mql5.com/en/docs/constants/structures/mqltraderesult
- MetaQuotes, OnTradeTransaction ordering/queue: https://www.mql5.com/en/docs/event_handlers/ontradetransaction
- SQLite, transactions and BEGIN IMMEDIATE: https://www.sqlite.org/lang_transaction.html
- SQLite, WAL, synchronous FULL and same-host requirement: https://www.sqlite.org/wal.html
- New York Fed, economic news and FX markets: https://www.newyorkfed.org/newsevents/news/research/2008/rp080908
- CFTC, AI trading-bots advisory: https://www.cftc.gov/LearnAndProtect/AdvisoriesAndArticles/AITradingBots.html
- Deflated Sharpe Ratio: https://doi.org/10.3905/jpm.2014.40.5.094
- Probability of Backtest Overfitting: https://escholarship.org/uc/item/4w1110bb

