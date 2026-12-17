# Jolla AI Trading System — Product Requirements Document

**Status:** Long-term product destination retained. The current HFM LIVE-only / HFMarketsKE-Live2 / XAUUSD data-foundation status and remaining acceptance gates are recorded in §§17.20–17.87. The only authorized market-data input is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No other instrument or environment dataset is authorized, including any 247-labelled instrument, for engineering, testing with market data, analysis, comparison or baseline coverage; synthetic fixtures are permitted only for deterministic software tests and failure injection. Historical references to other instruments elsewhere in this document are retained as audit context, not approval. The 271-object raw archive and ten published LIVE snapshots passed integrity/catalogue verification; all 271 header fingerprints were backfilled from verified immutable archives and independently recomputed. On earlier baseline commit `e1c113ce0a6ba34669bb25925b93f605e4864ea9`, the pinned host passed all 264 research tests in 20.931 seconds with DuckDB 2.0.0. The exact closed eight-file HFM LIVE fixture remains accepted at 183,273 source rows and 183,272 eligible benchmark-prefix rows. The DuckDB native CSV ordinality path is NO-GO: blank records shift identity, serial malformed-quote handling is inconsistent, and the native reader accepted a corrupted gzip CRC. The canonical strict Python logical-CSV reader remains the source-identity authority, with full-stream gzip EOF/CRC, decompressed-size and SHA-256 verification required separately. The pinned-host synthetic cost medians and limitations are recorded in §17.21. Strict Python parsing plus bounded DuckDB Appender remains the correctness-first path, but production-normalizer throughput is not yet accepted. The reviewed transactional tick-writer design is recorded in §17.23. The typed XAUUSD v1 schema/converter, verified archive descriptor, transactional callback contract and streaming archive writer now pass the complete 303-test research unit suite on the pinned host for implementation commit `c606e26fe18e15d6890719dc879581ca26e69372` (13.134 seconds, 2026-11-18). The persistent-file crash cases, Linux writer-lock host tests and clean process-restart/reconciliation matrix have now passed on the pinned host; P1 measurement and restore/rebuild protocol is defined in §17.31. Optional writer metrics passed pinned-host validation at `4ef890d` (12/12 focused tests; 321/321 complete research suite). The manifest-bound P1 profiler passed its six focused tests, synthetic end-to-end gate and real-source three-repetition baseline profile on the pinned host. The reviewed HFM LIVE / HFMarketsKE-Live2 / XAUUSD population (14 paths, 285,797 complete logical records; manifest SHA-256 06cabedc3acdb9dbda13288faeabe4954c4d7ace092d77f0559c2cf9e9ccc0b9) completed writer lifecycle and DuckDB export/import plus independent rebuild equivalence. The profile is NOT_YET_SLO_ACCEPTED: throughput SLO and a separate confirmatory run remain open. No production normalized fact store or accepted descriptive toolkit/report exists. The four-run STOPPED ingestion has since completed in an isolated scratch profile; its results and the downstream interval contract are recorded in §17.87. The pure seven-measurement analysis library has passed 23/23 focused tests and the complete research suite passed 372/372 on the pinned Ubuntu host at branch HEAD 3c41492 (26.832 seconds). This is operator-run host evidence, not CI. The initial synthetic analysis profiler and eight focused tests are committed at `ce67405`/`a37c9e7`. The operator subsequently ran the focused profiler tests (8/8) and the three-repeat 10k/100k synthetic profile; deterministic digests were stable. A subsequent warning-visible full-suite run exposed unclosed SQLite test-fixture connections and a `VmRSS`/`ru_maxrss` measurement mismatch (379/380 passed). The first post-repair full-suite run passed all 381 test assertions in 486.799 seconds under tracemalloc, but its warning-visible output exposed one additional unclosed SQLite connection in test_archive_catalogue.py; that fixture leak is fixed at a3c852d7f8a87f34c9b7089593f21aa59990bad8. The post-repair 10k/100k synthetic profile completed for all seven measurements, three fresh-process repetitions each, with stable digests and the measured results in §17.45. The final warning-visible rerun is now accepted: the focused archive module passed 49/49 and the complete research suite passed 381/381 in 22.747 seconds, with no ResourceWarnings. The verified results and the expected malformed-manifest negative-path diagnostic are recorded in §17.46. The seven pure analysis entry points have completed three-repeat 1m synthetic profiles with stable digests; the reproducible results are in §17.48. The poll-metrics and collector-events adapters pass pinned-host synthetic regression gates (17 focused adapter tests, 31 catalogue-snapshot tests and 399 complete research tests; 2026-11-19). The quote-snapshot adapter subsequently passed 14 focused tests, the four-family dispatcher passed 6/6 tests, and the complete warning-visible research suite passed 419/419 in 23.003 seconds at branch HEAD `4d7c1513789746cb79807a935571305a820285e3` (2026-11-19). The ordered manifest-history adapter was implemented and registered as the fifth source family at code head `d24705e90f03df6663a780325cc91e40b45b7b4a`, then passed pinned-host validation after pulling branch HEAD `d0c8e2e0fa69a02dbc096bb7ebeaaa693e4393e4`: 24/24 manifest tests, 6/6 dispatcher tests, and the complete warning-visible suite 443/443 in 23.809 seconds (2026-11-19; §17.60). No ResourceWarning appeared. The clock-sample adapter was implemented at `842b2732440d33c561f23de450aeef86436d24ce`, then fixed for DuckDB unfinished-result exhaustion at `ad0054dafbdaa0c47c0822518380f20005dda938`; the pinned host passed clock tests 15/15 (1.604 s), the six-family dispatcher 6/6 (0.769 s), and the complete warning-visible research suite 458/458 (27.697 s) on 2026-11-19 (§17.63). These are operator-run synthetic software acceptance results, not CI or HFM LIVE clock ingestion; no ResourceWarning appeared. End-to-end source-object/logical-record lineage beyond the tested paths, JSON snapshot lineage integration into the serialized production worker, HFM LIVE ingestion and coverage, a normalized production research store, a descriptive LIVE report, ingestion-scale acceptance and throughput/freshness SLOs remain open. The session and symbol-specification adapters subsequently passed pinned-host synthetic acceptance at 18/18 focused, 6/6 ten-family dispatcher and 492/492 complete research tests (§17.68); this does not imply LIVE ingestion or production readiness. The broader portfolio-aware AI trading product and its separate authorization stages remain the destination. The persistent-file subprocess crash harness at test commit `2296b1510c9b39339e2f32940f472214a9df3527` passed both crash windows on the pinned host: 2/2 focused tests in 0.671 seconds and 305/305 full research tests in 13.442 seconds on 2026-11-18 (run at branch HEAD `0d1cffc`). These operator-run host results are not CI; production ingestion-worker integration, the cadence-derived throughput SLO and confirmatory profile remain open; raw archive/catalogue disaster recovery and production fact-store authorization remain separate gates. The cadence-audit implementation passed 22/22 focused tests and the 349/349 full research suite at branch HEAD 4d06101 on the pinned host; the first read-only archive review found one RUNNING_PARTIAL run and one blocked malformed-events run, recorded in §17.38.
**Version:** 0.9  
**Repository:** jolla3/jolla-trading-system  
**Product type:** Local-first, AI-driven MT5 trading and research system  
**Initial execution mode:** Shadow decisions first; demo-only execution after explicit gates  
**Last updated:** 2026-12-16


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

This is a research and engineering product. No strategy, model or architecture is assumed profitable.

## 2. Product and intended operator

### Product

A standalone trading service integrated with MT5. It has its own model release identity, decision schema, market/event data, policy configuration, trade journal, replay datasets and evaluation records. It is independent of the general-purpose JARVIS/Mission Control runtime.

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
- The current research/data product is restricted to exact HFM LIVE / HFMarketsKE-Live2 / XAUUSD. Historical journal and broker inventories may contain other instrument names, but they are not approved data inputs or future allowlist candidates under this milestone.
- A factual market-state pipeline: timestamped quotes, bars, spread, volatility, structure, liquidity, session, instrument specifications, active positions and account state.
- Raw broker evidence is append-only, schema-versioned and validated at ingestion; malformed or headerless records are explicit data-quality failures and are never silently reinterpreted.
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
- No live-account trading in the initial product.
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

## 13. Initial legacy evidence — provisional, not a performance baseline

The local inventory identified V29-related source and MT5 journals, but the journal records have not yet been reliably attributed to one exact EA build, input set, account session and symbol contract.

The current exploratory parsing found:
- XAUUSD: 500 data rows in the journal, with 329 records matching the 44-field schema and 171 older 30-field rows excluded from that calculation.
- XAUUSD247: 160 records matching the 44-field schema.
- US100.F: 67 records matching the 44-field schema.
- EURUSD: header only, no closed records.

These counts are evidence leads only. The reported monetary P&L and win/loss statistics are not accepted as a validated V29 baseline because build attribution, account currency, journal schema history, active input values and broker-side deal reconciliation have not been established. Do not combine these records into a profitability claim or use them as clean AI training labels yet.


## 14. References and technical leads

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



## 15. Gold-first market collection, schema and Qwen benchmark baseline

The first market-specific research phase is HFM gold, not a generic FX feed with its symbol changed. The exact connected broker symbol and its current contract fingerprint control execution economics. External futures, benchmarks, macro data and news remain contextual evidence and never replace the broker's executable Bid/Ask.

### Broker evidence captured

A read-only Live inventory was captured from HFM Investments Ltd on server `HFMarketsKE-Live2`. The account reported KES deposit currency, 1:400 leverage and retail hedging. Account trade and expert permissions were true, while terminal-wide trade permission was false during capture. No permission was enabled, and no order or position operation was sent.

The initial Live candidates were `XAUUSD` and `XAUUSD247`, both 100 troy ounces per lot, 0.01 minimum volume and full trade mode at capture. They are separate CFDs with different margin calculations: at 0.01 lots the recorded OrderCalcMargin result was KSh 1,262.30 for `XAUUSD` and KSh 252.25 for `XAUUSD247`. A 1.00 USD adverse move at 0.01 lots returned approximately -KSh 129.99 for either instrument. These are point-in-time account/symbol calculations, not constants or a risk policy.

The standard symbol had a 0.63 quoted spread at its last Friday quote; `XAUUSD247` had a 0.87 quoted spread on a later Saturday quote. They were not synchronized observations and must not be used to rank their normal costs. `XAUUSDpro.D` had history but no current tick and was disabled; `XAUUSD.FIX` was disabled with a stale quote; `XAUEUR` produced zero-valued hypothetical calculations despite successful API return codes and is not in the initial USD-gold allowlist. Demo2 exposed a different symbol catalogue, including `XAUUSDb`; Demo evidence does not prove Live symbol availability.

Commission has not yet been established. Static margin fields of zero are not accepted as proof of zero margin; the actual hypothetical OrderCalcMargin results are recorded. A successful OrderCalcProfit/OrderCalcMargin return with a zero or implausible result is invalid economics for risk use.

### Research collector boundary

A research-only collector may be built as a read-only MQL5 EA plus a local Python ingestor. An earlier collector draft proposed a broader symbol allowlist. That proposal was superseded; the approved collector and research scope is exact `XAUUSD` only. It uses timer-driven incremental CopyTicks polling and completed-bar collection for M1, M5, M15, H1 and H4. It must not treat OnTick as a lossless tick callback, deduplicate ticks by timestamp alone, silently accept capped batches, or merge the two symbol histories.

Raw files are append-only, partitioned by symbol/run and written under unique account-mode/server/run directories in MT5 Common Files. The ingestor validates schema/sequence, hashes and compresses closed chunks, and indexes manifests/quality events in SQLite. Login, account name, password, balance, equity, positions and order history are excluded. Server time is stored as broker time; UTC is derived only from contemporaneous verified offset observations. The collector records quote age, poll lag, copy errors, cursor-boundary mismatches, cap hits, gaps, session state and symbol-specification changes. It does not alter Market Watch selection: configured symbols must already be selected. TimeCurrent (last quote time) is distinct from TimeTradeServer (a terminal-calculated server-clock estimate); UTC remains unknown unless offset provenance is defensible.

This tooling is Research authorization only. It does not grant Shadow, Demo execution or Live order authority, does not change terminal trade permissions, and does not bypass Gate 0 or the separate execution gates.


#### Tick quality and recovery contract (collector v1.05)

The raw CSV contract is append-only and backwards-compatible:

- Existing tick columns remain unchanged. Collector v1.05 appends `boundary_status`, `copy_error`, `batch_returned_count`, `batch_fresh_count`, and `batch_capped` to each tick row. Values are repeated consistently for every row belonging to a `batch_sequence), including when that batch crosses an hourly file boundary.
- `boundary_status` is one of `INITIAL_WINDOW`, `VERIFIED`, or `UNVERIFIED`. `INITIAL_WINDOW` means there was no earlier cursor to compare; `VERIFIED` means the previous millisecond/occurrence/signature boundary matched; `UNVERIFIED` means the boundary or returned ordering could not be established. It is not a claim that every historical row before the boundary was independently proven.
- `copy_error` preserves the immediate `GetLastError()` result for the call. A non-zero value makes the batch incomplete even if some rows were returned and persisted. Such a batch is persisted as raw evidence, then its symbol cursor is paused without advancing.
- `batch_returned_count` is the count returned by `CopyTicks()`; `batch_fresh_count` is the number of post-overlap observations selected for persistence; `batch_capped` is true when the returned count reaches the configured request cap. A cap is a pagination condition, not by itself proof of data loss: the next inclusive poll must resume from the persisted millisecond and occurrence count. A cap with no cursor progress pauses the symbol.
- Collector v1.04 tick files without these appended columns remain readable. Their boundary quality is **legacy/unclassified**, not retroactively asserted to be verified.

The existing `events.csv` columns remain and collector v1.05 appends `run_id`, `batch_sequence`, `interval_start_msc`, and `interval_end_msc`. Batch-specific events populate these fields; unrelated events leave them empty/zero. This makes an event linkable to the raw batch without relying on a prose-only detail string.

Every `CopyTicks()` invocation, including empty and error returns, produces one row in `tick_poll_metrics.csv`. Its columns are: `run_id`, `poll_sequence`, `symbol`, `batch_sequence`, `requested_from_msc`, `requested_count`, `cursor_initialized_before`, `cursor_msc_before`, `cursor_occurrences_before`, `call_started_server_time_calculated`, `call_finished_server_time_calculated`, `call_started_gmt_time`, `call_finished_gmt_time`, `started_monotonic_us`, `finished_monotonic_us`, `duration_us`, `returned_count`, `copy_error`, `api_status`, `boundary_status`, `batch_capped`, `cursor_msc_after`, `cursor_occurrences_after`, `rows_persisted`, and `outcome`. Monotonic values measure the call duration; wall-clock fields retain their existing calculated/server/GMT semantics and are not UTC proof.

Python run-level validation groups all tick chunks by run and symbol, in chronological filename/row order, and checks sequence continuity across hourly boundaries. It also checks that repeated batch metadata is consistent and that a batch marked `UNVERIFIED` or with a non-zero copy error is not promoted to valid market input. Run-level findings are persisted in SQLite separately from per-file findings. While any tick file in a run is still changing, cross-file continuity is pending rather than prematurely declared complete.

Bar history recovery is retryable independently of candle transitions. A failed/empty/unsynchronized initial `CopyRates()` attempt remains pending and is retried after a five-second backoff. A partial response while `SERIES_SYNCHRONIZED` is false is recorded as a quality event and is not promoted as completed-bar history. Once synchronized, fewer than the requested 500 bars is recorded as the available-history limit rather than retried forever.

These fields are raw-ingestion provenance. The market-state schema remains `xauusd.market-state.v1`: its `data_quality` and tick-summary quality must prevent unverified/partial observations from being represented as fully valid. No snapshot builder or Qwen input may silently ignore run-level quality issues.

### Market-state schema

The first versioned schema is `xauusd.market-state.v1`, defined in `schemas/xauusd-market-state-v1.schema.json`. It keeps instrument/contract identity, raw clock observations, broker quote, completed and forming bars, tick summaries/raw references, measurements, quote/trade sessions, macro observations, events/news, data-quality issues and source provenance separate. Every derived measurement includes units, formula/version, observation time and input references. Unknown values remain null with a quality reason; zero is not a substitute for unknown.

Tick volume is explicitly broker-provided quote/tick activity unless a source proves actual trade-volume semantics. USD and KES values remain separately currency-labelled. Standard XAUUSD and XAUUSD247 are never joined into one continuous price series.

### Qwen benchmark

The initial case matrix is `research/benchmarks/xauusd-challenge-set-v1.yaml`. It covers sustained trends, deep pullbacks, ranges, sweeps/reclaims, false breakouts, volatility expansion, rollover spread widening, scheduled macro releases, conflicting USD/yield evidence, missing/stale data, weekend gaps and conflicting timeframes. Entry and position-management contracts are evaluated separately. Deterministic supervisor tests cover stale position state, invalid reductions and broker-economics failures.

The current local candidate remains `qwen3:4b-instruct`, but the exact installed digest, quantization, context, runtime and latency must be verified before any benchmark run. Structured output must be schema-constrained and strictly validated; malformed output has no free-text fallback. Score factual grounding, decision quality and economic outcomes separately. Compare Qwen with always-abstain and one transparent baseline. Synthetic cases test reasoning mechanics only and do not count as economic evidence. Use independent blinded annotations and an untouched chronological holdout.

The detailed collector design, risk review and acceptance checks are in `research/xauusd-market-data-collector-and-qwen-benchmark.md`. Completion of this research work does not authorize order submission or claim profitability.


## 16. Gold Research Workbench and early Qwen shadow programme

### 16.1 Product decision

The four-week LIVE XAUUSD collection is a data-coverage programme, not a waiting period before all AI work can begin. The project may develop and evaluate a read-only, one-symbol Qwen shadow path in parallel, provided that the shadow path uses validated snapshots and cannot issue broker commands.

The initial workbench and shadow scope is:
- Environment: LIVE as a read-only data source, with DEMO fixture data retained separately for engineering tests.
- Broker/server: HFM Investments Ltd / HFMarketsKE-Live2 for the current LIVE capture.
- Instrument: exact broker symbol `XAUUSD` only.
- Model candidate: local Ollama 4B Qwen family candidate already recorded in the research design as `qwen3:4b-instruct`; exact local model name/digest/quantization/runtime must be verified before any benchmark. Do not pull, replace or retag a model to make the local inventory match the document.
- Initial model task: entry-shadow assessment only. No position management, order construction, lot sizing, broker command or execution authority.
- Output actions: `NO_NEW_EXPOSURE`, `PROPOSE_LONG`, `PROPOSE_SHORT`. Proposals are research records, not trading signals approved for execution.
- Scheduling: one inference at a time, initially on eligible completed M15 snapshots with a bounded reassessment cadence. Newer eligible snapshots coalesce behind the active request; stale queued snapshots are not replayed.
- Model availability, schema validity, factual grounding and inference latency are measured independently. A syntactically valid proposal is not evidence of decision quality or economic edge.

### 16.2 One-symbol isolation

Every snapshot and model request must bind to the exact tuple: broker/company, account environment, server, exact broker symbol and time-valid contract fingerprint. The initial runner rejects anything except the configured `LIVE / HFMarketsKE-Live2 / XAUUSD` tuple. It does not infer symbol identity from a chart title, display name, partial match or asset category.

No other instrument, alternate symbol, index, commodity or DEMO market-data dataset is part of the product or an input to Qwen. Synthetic fixtures are software tests only. The older V29 multi-symbol error must be reproduced and traced to its exact source path before any decision is made to modify V29; single-symbol isolation in the new path is a containment measure, not proof that the legacy defect is fixed.

### 16.3 Snapshot source and non-interference

The shadow runner must not read the collector's actively appended CSV files. The four-week collector is not paused, restarted, reconfigured or used as an inference feed.

The production shadow source is a separate, read-only MT5 exporter running in its own EA/chart context, pinned to HFM LIVE/real, server `HFMarketsKE-Live2` and exact symbol `XAUUSD`. The same source supports only one additional tuple for engineering validation: HFM DEMO, server `HFMarketsKE-Demo2`, exact symbol `XAUUSD`. DEMO output uses a separate source path and published directory and is never accepted by the default LIVE publisher mode. The exporter verifies that XAUUSD is already selected in Market Watch and fails closed if not; it must not call `SymbolSelect`, infer the symbol from the chart, enumerate other instruments or change terminal permissions. It revalidates company, server, account mode and symbol selection on every timer event, stopping on identity drift.

The exporter observes only direct MT5 market APIs. It has no order, position or deal API. It samples on a new completed M15 boundary, checked by a low-frequency timer, rather than on every tick. It requests a fixed bounded number of completed bars for M1/M5/M15/H1/H4 plus one separate forming bar, and verifies series synchronization and exact requested counts. Partial/unsynchronized history is not presented as complete.

The optional bounded recent tick sample is disabled by default (`InpTickSampleCount=0`) to minimize initial history synchronization and shared-terminal load. Enable at most 64 ticks only during controlled DEMO measurement after the baseline is established. This is not a replacement for the existing collector's tick archive and never claims continuous tick coverage. The first `CopyTicks` request can trigger history synchronization and wait for up to 45 seconds in an EA; its duration is measured, the request count is capped to one attempt per eligible M15 snapshot, and the exporter abandons the snapshot if the operation makes the quote stale or the resource impact is unacceptable. The existing collector remains the authority for raw tick capture.

The exporter writes a unique payload under its own namespace, separate from `JollaResearch/HFM/<mode>/<server>/<run-id>/`. It closes the payload before creating a small readiness manifest containing the snapshot ID, payload filename, byte length, exporter/schema versions and the exact environment/server/symbol identity. The publisher consumes only a valid readiness manifest and matching closed payload. It checks path containment, byte length, SHA-256, JSON structure, schema version and exact identity before accepting the snapshot.

Do not rely on MQL5 `FileMove` as an atomic publication guarantee. The Python publisher writes verified bytes to a temporary file in the final local published directory, flushes and fsyncs it, verifies the digest, checks that the temporary and destination paths are on the same filesystem, and then uses POSIX `os.replace` to expose the final immutable filename. Only that final directory is visible to a future Qwen runner. If the local filesystem does not support the required same-filesystem atomic replace, publication fails closed.

The exporter must not write into the collector's run tree, alter Market Watch selection, change terminal permissions, share mutable cursors/state, read collector files or access the execution ledger. It may add bounded history requests to the same terminal; this is not zero interference. CPU, memory, history-sync duration and collector timer-lag/poll metrics must be compared before increasing the cadence. Startup, identity, quote, bar, write, validation or publication failures never pause/stop/reconfigure the collector.

The snapshot's input hash is recorded in the readiness manifest and the publisher's journal, not embedded in the bytes being hashed. This avoids a self-referential hash field. A snapshot with unavailable event/news/session enrichment must say so through explicit quality issues; empty arrays must not be represented as verified coverage.

### 16.4 Research journal and authorization

Every shadow inference retains:
- exact immutable snapshot bytes and SHA-256;
- source/exporter build, schema version, timestamp and instrument fingerprint;
- exact model tag and digest, Ollama version and runtime parameters;
- system/user prompt hashes and output-schema hash;
- raw model response, strictly parsed output and validation findings;
- queue/start/end times, cold/warm status, prompt/output token counts where supported, duration, timeout and memory observations;
- factual evidence references, missing/conflicting data, action, abstention reason and operator review annotation.

The journal is a research record, not the future execution ledger. It cannot contain broker command, reservation or order states. The runner has no MT5 command channel, shell tool or network capability other than the explicitly configured loopback Ollama inference endpoint.

### 16.5 Four-week collection and model evaluation

The initial LIVE collection review target remains approximately four weeks from 2026-11-16. This is not an automatic research-sufficiency threshold. Evaluate verified scheduled-session coverage, unexplained gaps, data quality, sample sizes and question-specific representativeness. Continue collecting if coverage is inadequate.

Qwen development may begin before four weeks using:
1. synthetic schema/contract tests, clearly marked synthetic;
2. deterministic synthetic fixtures for software pipeline engineering only; no alternate-instrument or DEMO market-data corpus is authorized;
3. finalized, validated LIVE XAUUSD snapshots as they become available, without reading active collector files.

Prompt/model/schema iteration consumes development data. Later decision-quality and economic tests require frozen chronological validation/test sets. No profitability or live-trading claim can be made from early shadow outputs.

### 16.6 Delivery sequence

1. **Repository reconciliation completed:** the integration history preserves all 56 implementation commits and the Gold-specific source/specification. The integrated audit branch is 61 commits ahead of `main`, zero behind; see the architecture branch record. The old documentation branch remains intact and is not merged wholesale.
2. **V29 source audit completed, runtime root cause pending:** the source-level forensic report is committed. The historical multi-commodity failure still requires its exact error, runtime configuration and logs; no V29 patch is authorized by the source audit alone.
3. **Current implementation task:** build and test the isolated read-only single-symbol MT5 snapshot exporter and the closed-file readiness/atomic-publication handoff.
4. Add a strict, versioned Qwen entry-shadow output schema and local runner with one-inference-at-a-time scheduling.
5. Verify and pin the locally installed 4B Qwen model, digest, quantization, Modelfile/parameters, Ollama version, context and memory/latency behaviour.
6. Begin one-symbol XAUUSD shadow observations and journal every input/output. No order, deal, position-modification or close authority.

### 16.7 Acceptance conditions

- The new integration branch retains the complete implementation branch history and all existing collector, ingestor, schema, benchmark and detailed Gold-specification files.
- The integrated product/architecture docs preserve the existing Gold research contract; the older documentation branch is not merged wholesale.
- The V29 multi-symbol failure has an evidence-backed runtime root-cause report before any legacy edit. The source-only audit is not described as a reproduced runtime fix.
- The exporter accepts only the exact HFM LIVE / HFMarketsKE-Live2 / XAUUSD production tuple or the explicit HFM DEMO / HFMarketsKE-Demo2 / XAUUSD engineering tuple. Production shadow publication defaults to LIVE; DEMO requires explicit publisher selection and a separate destination. XAUUSD must already be in Market Watch. The EA never changes selection or terminal permissions and stops on runtime account/server/mode/symbol identity drift.
- The exporter is read-only by static source audit: no trade request, CTrade, OrderSend, OrderSendAsync, OrderCheck, order/position/deal mutation or execution-ledger access.
- The exporter uses its own EA/chart context and output namespace, never reads or writes the active collector's files, and samples only on eligible completed M15 boundaries.
- Each snapshot contains exact broker/environment/server/symbol/contract identity, current quote and time provenance, synchronized completed bars and a distinct forming bar. The bar request is bounded and a partial series is rejected.
- Tick sampling is bounded and described as a recent sample, not lossless history. Its duration and failure status are captured. A stale quote or failed critical read prevents publication.
- A payload is closed before its readiness manifest is created. The publisher verifies manifest identity, safe filename, payload length, SHA-256, JSON structure and the existing input-schema version.
- The publisher exposes a final immutable file only after writing/fsyncing a temporary file in the destination directory and completing same-filesystem `os.replace`. No atomicity claim is made for MQL5 `FileMove`.
- The hash is external to the snapshot payload, preventing self-reference. Missing external context is explicitly marked unknown/degraded, never represented as verified.
- Collector timer/poll impact is measured before any increase in export cadence. A failed exporter cannot stop, restart or reconfigure the LIVE collector.
- Qwen output is strictly schema-validated; malformed, stale, missing-critical-data or wrong-symbol inputs are rejected or result in explicit abstention.
- Model digest, prompts, schemas, Ollama/runtime configuration and latency/memory are pinned per run.
- One inference is active at a time; queue coalescing prevents stale backlog.
- All outputs are journalled with exact snapshot provenance. No output is sent to an MT5 execution path.


## 17. Milestone record — XAUUSD research data foundation (2026-11-16)

This section records the current delivery position. It does **not** replace the product destination, decision contracts, portfolio architecture, authorization model or later roadmap defined above. Sections 1–14 continue to describe the intended complete product. Section 15 remains the original gold research requirements and broker evidence; Section 16 remains the planned Gold Research Workbench and Qwen shadow programme. Where older planning text describes work as future or pending, this dated record is the authoritative status snapshot for this milestone.

### 17.1 Product destination versus current milestone

The destination remains the account-scoped, portfolio-aware AI trading system described in Sections 1–14: one discretionary AI decision authority across an explicitly allow-listed portfolio, independent entry and per-position management contracts, deterministic account supervision, one execution coordinator, auditable learning and separately gated Research, Shadow, Demo and Live authorization.

The current milestone is narrower: establish a trustworthy, reproducible, single-instrument HFM LIVE XAUUSD research data path. It is a foundation for later shadow reasoning, replay and evaluation, not a replacement product and not an authorization to trade.

### 17.2 Current milestone scope

- Exact production observation tuple: HFM Investments Ltd / LIVE / HFMarketsKE-Live2 / broker symbol XAUUSD.
- Existing continuous collector remains the source of raw tick history. The active run inspected on 2026-11-16 reported `configured_symbols=XAUUSD`, `run_status=RUNNING`, collector v1.05, and only XAUUSD tick files. Although the collector source input default contains `XAUUSD,XAUUSD247`, that is not the configuration recorded by this run. Runtime manifest and symbol inventory take precedence over source defaults when describing a particular run.
- A separate read-only snapshot exporter runs in its own EA/chart context and output namespace. It captures M1/M5/M15/H1/H4 completed and forming bars plus a point-in-time quote at completed M15 boundaries. It does not read or write the collector run tree and does not use the collector's tick files.
- The exporter is pinned to exact XAUUSD and the approved LIVE/DEMO identity tuples. DEMO is an engineering fixture path only; it is not a substitute for LIVE market observations.
- The Python publisher accepts only closed payloads with readiness manifests and validates identity, schema, byte count and SHA-256 before immutable local publication.
- The current snapshot packet is intentionally marked degraded where tick samples, external context, session schedule or instrument classification are not established. Unknown is not converted to zero, midpoint, empty verified coverage or a trading recommendation.

### 17.3 Evidence recorded at this milestone

The following evidence was observed on 2026-11-16 and must not be generalized beyond its stated scope:

| Area | Evidence | What it establishes | What it does not establish |
|---|---|---|---|
| Repository | Feature branch is clean locally; remote branch was inspected | The milestone work is tracked on the named branch | It does not prove every local working copy is synchronized unless commit SHAs are compared |
| Collector runtime | Active manifest: LIVE, HFMarketsKE-Live2, XAUUSD only, v1.05, RUNNING | The inspected collector run was configured for one symbol | It does not change the source file's two-symbol default or prove all historical runs were single-symbol |
| Exporter build | MetaEditor reported 0 errors and 0 warnings; EX5 was installed | The captured source compiled in that MetaEditor environment | It is not a substitute for runtime correctness or a reproducible clean build on another host |
| Automated tests | 64 Python tests passed | Covered Python publisher/ingestion and static source-contract checks passed | Static tests do not prove MT5 runtime behaviour |
| Snapshot publication | Ten XAUUSD LIVE snapshots from M15 opens 15:45 through 18:00 broker time were published. All ten source/published payloads were byte-identical; manifest SHA-256 and byte counts matched; nine adjacent M15 intervals were exactly 15 minutes. | All ten passed publisher validation and independent archive checks. | This does not establish continuous tick completeness, long-duration reliability or model-decision readiness. |
| Bar consistency | M1-to-M5 and M1/M5-to-M15 OHLC aggregation differences were zero for the validated captures | The sampled timeframe bars were internally consistent for those windows | It does not prove all historical bars or future captures are correct |
| Coexistence | During one 60-second observation, collector polls and files continued progressing; sampled CPU averaged 9.60% of one core and peaked at 17%; RSS was about 152–154 MiB; latest inspected poll records were error 0 / OK / VERIFIED / uncapped / write OK | No sign of collector degradation appeared in that observed sample | It does not prove zero interference, establish a before/after resource baseline, or rule out rare timer lag |
| Data quality | Tick sample disabled; external context and session schedule not materialized; instrument class unknown | These gaps are explicitly surfaced | The packet is not yet suitable as an unqualified AI trading input |

Broker-server bar timestamps are broker wall time. In the observed environment the server clock was UTC+2 and EAT was UTC+3; consumers must preserve the time basis and must not silently treat naive completed-bar timestamps as UTC.

### 17.4 Current implementation boundary

Implemented and evidenced for this milestone:
1. Read-only MQL5 snapshot exporter source, compiled and installed.
2. Separate pending-payload/readiness-manifest handoff.
3. Python schema/identity/hash/size validation and atomic local publication.
4. Automated Python and static source-contract test suite (64 passing tests).
5. Ten validated LIVE XAUUSD snapshots with five timeframe series: 3,200 completed bars and 50 forming bars passed OHLC/field checks; all ten quotes passed consistency checks. Across complete overlapping windows, M1→M5 (120), M5→M15 (210) and M1→M15 (40) parent candles had zero OHLC mismatches.
6. A bounded coexistence observation while the existing collector continued running.
7. Repository collector source default narrowed to `XAUUSD` only and guarded by a new static source-contract test; execution of the updated full test suite and a clean MetaEditor compile of a future build remain pending. The active terminal collector was not modified.

Not yet implemented or not yet evidenced:
- A normalized, queryable research database for tick, quote, bar, clock, session and instrument-specification observations.
- A complete analytical feature pipeline for quote frequency, spread distributions, gaps, volatility, sessions, regimes and price-action measurements.
- A durable dataset/version registry and reproducible research-query layer.
- A strict Qwen entry-shadow output schema and runner, inference scheduler and append-only shadow journal.
- Verification and pinning of the exact local model digest, quantization, runtime and parameters.
- Four-week coverage review and any claim that the collected sample is representative.
- V29 historical multi-symbol runtime root cause; the source audit is complete, runtime reproduction remains pending.

### Selected research-storage architecture (host benchmark reviewed; implementation pending)

The current XAUUSD research path uses four deliberately separate layers:

1. **Raw evidence:** immutable, content-hashed gzip copies of the original collector CSV and published snapshot JSON bytes. This remains the evidence source of truth.
2. **Archive catalogue:** retain the existing SQLite `index.sqlite3` for run identity, raw chunk hashes and paths, validation findings, symbol specifications and ingestion state. It is not the normalized market-data database.
3. **Normalized research database:** use one persistent, local DuckDB database (`research.duckdb`) for typed, queryable ticks, quotes, clock samples, poll metrics, completed/forming bar observations, events, sessions and time-valid instrument specifications.
4. **Research exports:** write Parquet only when freezing a reproducible analytical or model dataset. Do not maintain a second always-on Parquet mirror of the normalized facts.

The current normalized database scope is strictly HFM / HFMarketsKE-Live2 / LIVE / XAUUSD. XAUUSD247 is excluded. DEMO execution fixtures and other symbols are not silently admitted to this research database. The long-term execution coordinator and decision/risk ledger remain a separate SQLite responsibility; DuckDB is not an execution ledger and cannot grant broker authority.

The normalizer must read only immutable archived source bytes, never actively appended MT5 Common Files. Collector files are append-only snapshots: maintain a per-source-path row checkpoint and prefix fingerprint, ingest only the newly appended row range, and commit normalized rows plus the checkpoint in one DuckDB transaction. If a previously archived prefix changes, quarantine the changed source version for investigation rather than overwriting normalized history. Every normalized observation retains run identity, source-relative path, source SHA-256 and source row number.

Identity and time rules are explicit: ticks use the validated `(run_id, symbol, tick_sequence)` identity; same-millisecond ticks remain separate and timestamps or `batch_sequence` are not tick keys. Poll metrics use run/symbol/poll sequence; quote snapshots use run/symbol/poll sequence; clock samples use run/poll sequence. Completed bars retain a canonical symbol/timeframe/server-open-time identity plus their run/source observations; repeated bars inside overlapping snapshots are sightings, not additional market bars. Forming bars remain time-stamped observations. Event occurrences use source hash plus row number so identical-looking occurrences are not silently collapsed. Preserve broker-server wall times and raw millisecond values; derive UTC only when contemporaneous clock evidence supports it.

DuckDB is an embedded analytical store, not a service. The MVP permits one owning writer process; ingestion and analysis access must be serialized with a process lock rather than allowing a second process to open a concurrent writer. Begin with two threads and a 4 GiB memory cap on the 16 GiB host, then accept or adjust it using a benchmark against archived copies on the verified local filesystem. This is a resource cap, not a reserved-memory allocation. The three-path host benchmark completed on 2026-11-16 and supports DuckDB for the tested analytical workload; it does not mean normalization, production-scale behavior or the append/replay implementation has been completed.

**Python runtime and dependency contract:** the host's Python 3.14.4 was verified with DuckDB Python 2.0.0. DuckDB 2.0.0 is the stable client selected for this milestone and requires Python 3.11 or newer. Pin it exactly as `duckdb==2.0.0` in `research/tools/xauusd_market_data/requirements-research.txt`; do not use an unbounded latest-version requirement. Use one persistent environment at `$HOME/.venvs/jolla-xauusd-research`, outside Git worktrees, so branch changes do not create duplicate environments or repeat the 24.4 MB wheel download. Create and install this environment once, then reuse its interpreter for publisher, database and benchmark commands. Never install DuckDB into system Python. The existing publisher-only requirements file remains available for minimal publisher-only installations; the combined research requirements file is the standard environment for the complete XAUUSD research toolchain.

**Preliminary storage diagnostic (not benchmark acceptance):** on 2026-11-16, the selected LIVE run supplied a validated complete-batch prefix of 183,272 XAUUSD ticks (sequence 1–183,272; batch 50850 excluded because it crossed into the active hour-19 file). A preliminary SQLite/DuckDB load reported 4.968 s and 6.178 s respectively, but this single measurement includes Python CSV parsing/validation and is not a controlled engine-throughput conclusion. Both stores returned the same count and timestamp bounds. The average-spread results differed by approximately 1.65e-14, consistent with floating-point aggregation order. The first query-equivalence gate nevertheless aborted and its comparator failure remains unresolved. No query timings or engine-performance acceptance may be claimed from this attempt.


#### Read-only source and schema audit (2026-11-16)

A second-pass audit inspected all eight closed HFM LIVE / HFMarketsKE-Live2 / XAUUSD tick chunks from hours 11 through 18 in run `20261116_125554_93567973`. The original eight CSV files remained unchanged; their SHA-256 digests were checked before/after inspection and are recorded in the operator's terminal evidence. The files contain 183,273 physical rows with a continuous sequence 1–183,273. The benchmark fixture is the conservative prefix 1–183,272. Sequence 183,273 is the only row from batch 50850 in the closed prefix; the batch reports three returned rows and two fresh rows and crosses into the next hourly file. That final partial batch row is excluded from the benchmark fixture, not deleted or rewritten.

All 25 CSV columns were checked across all 183,273 rows. The observed rows had no blank fields, invalid integer/decimal values, non-finite numeric values, malformed broker-time strings, unexpected symbol/run identity, sequence discontinuity, nonpositive bid or crossed quote. `copy_error` was zero throughout; `batch_capped` was false throughout. The observed clock-quality distribution was 178,386 `fresh_quote_crosscheck` and 4,887 `calculated_only`; boundary status was 178,649 `VERIFIED` and 4,624 `INITIAL_WINDOW`. `last`, `volume` and `volume_real` were zero throughout this sample and remain literal observed values, not null/missing values. This audit establishes properties of this run/prefix only; it does not prove collector completeness or generalize to future runs.

The host-side combined environment check passed with Python 3.14.4, DuckDB 2.0.0 and JSON Schema 4.26.0. `pip check` and a DuckDB Appender write/read smoke test passed. The existing publisher/ingestion/source-contract test suite passed 64 tests. Those tests do not implement or validate the normalized DuckDB research store.

#### Benchmark protocol and plan challenge (host fixture completed; scaling and implementation pending)

The first benchmark's generic `full_summary` comparator failure is unresolved. It must not be dismissed as floating-point noise merely because one reported average-spread difference was approximately 1.65e-14. The replacement comparator must identify the exact row/column/type mismatch, compare integer and text/provenance fields exactly, treat booleans explicitly rather than as integers, and use declared absolute/relative tolerances only for floating-point results. A small comparator self-test must prove that a known tiny float difference passes while a materially different value, key, null, type or row count fails.

The host comparison will measure three end-to-end paths against the same frozen 183,272-row input:
1. SQLite `executemany` using the common Python CSV/type-conversion path.
2. DuckDB Python Appender using that same Python CSV/type-conversion path.
3. DuckDB native `read_csv` / `INSERT ... SELECT` using an explicit column schema, with no schema sniffing.

The three figures are source-to-committed-store timings for those ingestion paths, not a claim of isolated database-engine CPU time. Repeat each path three times in a rotated order using fresh temporary databases. Report load/commit, uniqueness-index construction and checkpoint separately, plus the combined durable completion time and final file footprint. Use SQLite WAL with `synchronous=FULL`; use DuckDB with two threads and a 4 GiB memory cap. Run all temporary stores on the verified local ext4 home filesystem. OS page-cache effects cannot be assumed cleared and must be recorded as a limitation.

DuckDB's explicit CSV `columns` mapping disables schema inference. Its compound unique index is an integrity check, not a guaranteed acceleration for the composite-key lookup: ART index scans are limited to eligible single-column indexes. Inspect query plans and benchmark a separate sequence index only as an optional, measured variant. SQLite's WAL/`synchronous=FULL` profile is intentional; do not weaken durability settings to manufacture faster load numbers.
Every path must use the same typed fields and carry `source_relative_path`, the full source-file SHA-256 and physical CSV row number alongside each tick. The source timestamp strings remain broker/server-time text; `tick_time_msc_server` remains an integer. No blanket UTC conversion is allowed. The candidate identity is `(run_id, symbol, tick_sequence)`; uniqueness is checked exactly and any unique index is built after bulk load, with index-build time measured separately. Do not add a permanent DuckDB table or production archive as part of the benchmark.

Correctness is a prerequisite to timing acceptance. Compare row count, min/max sequence, exact ordered identity/provenance, all non-floating fields and representative source-derived reference results. Floating-point comparisons use documented field-specific absolute/relative tolerances and print the actual mismatch on failure. The query mix must include a full-run summary, category/boundary aggregation, time-window spread/frequency aggregation and selective sequence lookups. Warm query latency is repeated and reported by median and spread; it is not to be confused with a cold-disk benchmark. A Python reference pass provides an independent check for core counts, bounds and spread aggregates.

The harness implementation exists at `research/tools/xauusd_market_data/benchmark_storage.py`, with focused tests in `research/tools/xauusd_market_data/tests/test_benchmark_storage.py`. The DuckDB 2.0.0 self-test passed 16 checks, and the complete Python suite passed 75 tests. The three-repeat host result and its limitations are recorded below.

#### Three-path host benchmark results (2026-11-16; fixture-scoped acceptance)

The replacement benchmark completed successfully on the audited 183,272-row LIVE XAUUSD prefix. It ran three fresh-database repetitions per path in rotated order on ext4, with Python 3.14.4, SQLite 3.46.1, DuckDB 2.0.0, DuckDB configured for two threads and a 4 GiB memory cap, and SQLite WAL plus synchronous=FULL. Each warm query was repeated five times per trial (15 observations per query).

| Ingestion path | Median durable total | Median final database |
|---|---:|---:|
| SQLite executemany | 3.838 s | 67.54 MiB |
| DuckDB Python Appender | 4.644 s | 6.26 MiB |
| DuckDB native CSV | 0.887 s | 6.26 MiB |

DuckDB native CSV was about 4.3 times faster end-to-end than SQLite on this fixture and produced a database about 10.8 times smaller. The native path includes DuckDB CSV parsing, so this is an end-to-end ingestion result, not a pure database-engine speed comparison. The shared-Python-parser Appender path was slower than SQLite (4.644 s versus 3.838 s).

Warm analytical query medians also favored DuckDB: full summary was 99.10 ms in SQLite versus 2.76–2.79 ms in DuckDB; quality aggregation was 189.90 ms versus 5.74–6.94 ms; and the four time-window queries were about 40–47 ms versus 1.74–2.42 ms.

The trade-off is selective point lookup. SQLite returned the tested points in roughly 0.018–0.030 ms median, while DuckDB took about 2.1–5.7 ms. EXPLAIN showed sequential scans for DuckDB lookups despite the compound unique index. The compound index therefore establishes key integrity but does not provide the expected composite lookup acceleration. Do not describe it as a lookup-performance index; a single-column tick_sequence index remains an optional measured follow-up, not an accepted schema change.

All three stores passed full ordered-row and provenance equivalence for 183,272 rows on every repetition. Independent Python aggregate references and five source-derived point lookups passed for every store; cross-store query equivalence passed; source hashes before/after passed. Temporary databases were removed. The production research.duckdb was not created, the raw sources were not changed, and the active MT5 collector was not modified.

Architecture decision: retain SQLite for the raw-archive catalogue and the separate future decision/risk/execution ledger; use DuckDB as the selected normalized analytical store, with native CSV ingestion as the first candidate bulk-load path. This is acceptance for the tested analytical workload and host fixture only. It does not implement the normalized store or accept a production ingestor, append/replay protocol, multi-run growth profile, cold-cache performance, or long-duration workload. The earlier one-shot comparator abort remains unexplained as a historical incident; the replacement harness passed its independent comparator and all three repeated equivalence checks.

Do not overfit this one 183k-row sample, infer production performance from one run, or declare DuckDB accepted merely because its native CSV parser beats Python parsing. The native path and Appender path answer different operational questions. A materially faster load that creates disproportionate storage, memory use or poor analytical query latency is not a win. The benchmark may challenge the selected storage choice; it must not silently convert that choice into an assumed result. Raw CSV evidence and the active collector remain untouched.

Plan challenge:
- **What can break:** different CSV parsing/conversion work between native and Python paths; optimizer/type semantics; floating-point aggregation order; key/index build cost; checkpoint/durability differences; warm filesystem cache; and accidentally admitting the terminal cross-hour batch.
- **What is overkill:** a streaming cluster, parallel ingestion workers, permanent Parquet mirror, multi-process DuckDB writers, broad multi-symbol ingestion, or a dashboard before the query model is accepted.
- **What was missing:** exact result diagnostics, physical source row lineage, a three-path load comparison, durability/checkpoint accounting, repeated measurements and an explicit boundary-prefix rule.

### 17.5 Next milestone sequence

1. **Close exporter/collector coexistence acceptance.** The existing 60-second coexistence sample is useful preliminary evidence, not a complete acceptance. Compare collector poll duration, timer-lag/quality events, API errors, persistence outcomes and host resource observations over a recorded baseline and exporter-enabled window covering multiple M15 publication boundaries. Do not stop, restart, reconfigure or change the active collector. Report the observed limits; do not claim zero interference.
2. **Verify the collector source-default correction.** The repository source now defaults to `XAUUSD` only (source patch commit `51af6d130e05bbc2e48752adba3ba0d4fdf8338a`), with a static source-contract test added. Run the full host test suite and perform a clean MetaEditor compile before deploying a future build. This repository change does not alter the already-running terminal instance. Historical broker-inventory notes remain audit context only; no alternate-symbol files or observations are admitted to this product.
3. **Repair the archive-catalogue contract before normalization.** The current SQLite catalogue stores immutable chunk versions but does not record every observation of a source path/version, so a previously seen hash reappearing can be invisible to downstream revision logic. Add append-only source-version observations and an explicit per-path head/revision record. Preserve repeated identical quality-event rows by logical source path plus source record number rather than deduplicating only by row content. Keep the immutable source-object SHA-256 as provenance, not as the stable occurrence identity across appended file versions. Verify archived gzip objects when consumed. Published JSON snapshots are currently atomically published but are not included in the CSV archive catalogue; add a content-addressed archive/catalogue path before normalizing snapshot facts.
4. **Finalize the normalized-store design.** Specify the typed fact model, source-object identities, prefix fingerprints, per-path checkpoints, row-level quality and eligibility, repeated bar sightings, forming-bar observations, versioned batch assessments, and multi-run behavior. DuckDB alone owns the normalized checkpoint. SQLite remains a read-only archive catalogue during normalization; do not claim atomic commit across the two database files.
5. **Challenge and document recovery before implementation.** Define behavior for source append, same-hash replay, reversion to an old hash, truncation, changed prefix, missing/corrupt archive object, malformed CSV, duplicate identity, incomplete batch, process crash before/during/after commit, and schema migration. Update PRD, full architecture, architecture short and the detailed research specification before writing the normalizer.
6. **Implement in narrow slices.** Start with archived LIVE XAUUSD tick observations and transactional source checkpoints. Then add poll metrics, clock/quote observations, bars, sessions, instrument-specification observations and archived snapshot JSON. Add failure-injection and multi-run tests before production-store creation.
7. Build reproducible analytical datasets (frequency, spread, quote gaps, volatility, sessions, regimes and price action) with formula/version, units and source lineage.
8. Implement the strict one-symbol Qwen entry-shadow contract and runner using only validated immutable snapshots and normalized point-in-time evidence. Verify and pin the installed local model; benchmark factual grounding, decision quality, latency and abstention against baselines.
9. Continue the four-week collection coverage review as a coverage target, not an automatic sufficiency threshold.
10. Advance to historical replay, restricted Demo execution and any Live consideration only through the separate authorization gates already defined in this PRD and architecture.

The normalized ingestor is **not implementation-ready** until items 1–5 are closed or explicitly waived with recorded evidence. The benchmark selects DuckDB for the tested analytical workload; it does not validate the current archive-catalogue revision semantics or cross-database recovery.

### 17.6 Change-control rule

Every milestone update must preserve three things: (a) the enduring product destination and its rationale, (b) the dated milestone scope and evidence, and (c) the remaining transition path. Do not replace future requirements with current progress, and do not present planned architecture as implemented. Historical broker observations, instrument records and prior decisions remain available with their provenance even when an instrument is excluded from the current active scope.

## 17.7 Follow-up review — SQLite archive catalogue status and normalized-ingestor gates (2026-11-17)

This update supersedes the current-status wording in §17.5 item 3 and clarifies the archive-catalogue implementation state. It does not replace the product destination, the Research/Shadow/Demo/Live authorization gates, or the earlier dated evidence. The November 16 archive review remains historical evidence of the defects that motivated the implementation.

### 17.7.1 Published implementation

The SQLite archive-catalogue hardening is implemented and published on branch work/xauusd-snapshot-exporter-20261116. The implementation is in research/tools/xauusd_market_data/archive_catalogue.py and its ingester/publisher integrations. The published hardening commits are c88f74bb6b5b61882113e25769cf49512b9a2550 and 1bcc3553f374cc513149ce7cfaddf46322d32739.

The additive migration 0002_archive_catalogue_hardening preserves legacy tables and adds source-object inventory, source-path observation history and heads, occurrence-safe quality-event records, reconstruction conflicts/gaps, versioned assessments, snapshot objects and archive-integrity findings. It records observed A→B→A transitions without fabricating chronology during legacy bootstrap. Archive handling rejects path traversal and symlink components, publishes immutable gzip objects without replacement, verifies content hashes and sizes, propagates directory-fsync failures, discovers orphan objects and provides an explicit repair operation for missing objects when the exact original bytes are available.

The implementation was applied to the local feature branch and published to GitHub. The complete host test suite passed 113 tests after the hardening patch. That result establishes the tested cases, not the additional failure cases recorded below. No production research.duckdb was created, no normalizer was implemented, and the active MT5 collector was not changed.

### 17.7.2 Follow-up defects reproduced on 2026-11-17

Two isolated probes against disposable SQLite catalogues reproduced defects not covered by the 113-test acceptance run.

1. **Snapshot idempotency does not verify an existing archive object.** archive_published_snapshot returns the existing snapshot_object_id immediately when snapshot_id and payload SHA-256 match. The probe deliberately corrupted the corresponding gzip file; a retry returned the same ID while verify_archived_gzip still reported GZIP_CORRUPT. The retry therefore reports idempotent identity without proving archive integrity. The implementation preserved the corrupt object, which is correct; silently overwriting it would destroy evidence. The missing-object repair helper is separate and is not automatically invoked by this idempotent return path. A corrupt object must remain preserved, be recorded as an integrity finding and fail closed. A missing object may be rebuilt only from bytes whose expected hash and size match the catalogue.
2. **Assessment identity does not distinguish A→B→A source history.** source_set_fingerprint currently hashes the sorted current path-to-head-digest pairs. record_run_assessments derives its ID from that fingerprint, ruleset and findings. The probe recorded A, then B, then A with identical findings: the final A returned the original assessment ID and only two assessments remained. The append-only observation table still contains the transition evidence, but the assessment layer aliases the reverted state to the original A assessment. Assessment identity must include the relevant source-path observation/head-transition identity or monotonic revision generation, while unchanged scans must remain no-ops.
3. **Observed source heads are not accepted normalization checkpoints.** process_run records the relationship but commits the new source_path_heads value for every changed source hash, including REVERSION, SHRUNK, PREFIX_CHANGED and PREFIX_UNKNOWN. A CSV may also receive chunks.validation_status='valid' when its syntactic and tick checks pass, even if its relationship to the prior source head is not append-compatible. This is raw evidence preservation, not proof of revision eligibility. The normalizer must not treat source_path_heads or chunks.validation_status as an accepted checkpoint or admission decision.

### 17.7.3 Normative source-admission contract for the future normalizer

SQLite source_path_heads is the latest observed archive head. It does not authorize normalized progression. DuckDB alone owns the accepted source checkpoint, and it must reference the exact accepted source object, committed data-record count, schema/header fingerprint and exact committed raw-byte prefix hash.

- FIRST_SEEN may be admitted after full source-object verification, exact LIVE/server/symbol validation and schema validation.
- APPEND_ONLY may be admitted only when the new immutable object is verified and its prefix is byte-identical to the already accepted DuckDB checkpoint. Only the uncommitted suffix may create new source occurrences.
- UNCHANGED is an idempotent no-op only when the observed object matches the accepted checkpoint.
- REVERSION, SHRUNK, PREFIX_CHANGED and PREFIX_UNKNOWN are quarantined. MIGRATION_BOOTSTRAP requires explicit historical reconciliation because legacy transition chronology is unknown.
- Quarantine persists. A later append-compatible observation must not automatically clear an earlier reversion or prefix-integrity quarantine. Clearing it requires an explicit, auditable reconciliation decision and a new accepted baseline.
- The normalizer must verify archive containment, symlink policy, gzip integrity, decompressed byte count and full source SHA-256 before parsing. It reads immutable catalogued objects only, never live Common Files.
- Legacy SQLite event-occurrence identity is (run_id, source_relative_path, source_record_number), with header-inclusive numbering (the first data record is 2). Future normalized DuckDB fact identity is (source_epoch_id, data_record_ordinal), with the first data record numbered 1. Market tick identity (run_id, symbol, tick_sequence) remains non-unique. Preserve duplicate evidence and make conflicted market keys ineligible in validated views.
- Facts, DuckDB source-object metadata, quality state and accepted checkpoint commit in one DuckDB transaction. SQLite is a read-only upstream inventory during normalization. No cross-database atomicity is claimed.

CSV validity and revision eligibility are separate dimensions. The existing chunks.validation_status field is historical archive/validation metadata and is not sufficient to admit a source revision into DuckDB.

### 17.7.4 Snapshot archival and recovery contract

Snapshot JSON is eligible for normalization only when its exact published bytes are represented by a verified snapshot_objects catalogue record and a valid immutable gzip archive object. The publisher's --archive-root option is optional today; consequently, catalogue coverage is not guaranteed merely because a JSON file exists in the published directory.

Publication, gzip archival and SQLite registration are separate durability steps. The publisher first publishes the final JSON, then optionally writes the archive object and catalogue row. A crash or error between these steps can leave published JSON without a catalogue row or a complete gzip orphan. The orphan scanner currently records findings; it does not automatically infer snapshot identity and register an orphan. Retrying the original ready manifest with --archive-root can complete registration when the payload and archive path remain valid, but this is not a general published-directory reconciliation process.

The required follow-up must make idempotent retry verify existing gzip content before success; distinguish missing from corrupt objects; recover a missing object only from exact hash/size-verified bytes; preserve corrupt objects without overwriting them; and provide an explicit reconciliation path for published JSON missing a catalogue record. LIVE snapshot publication intended for normalized research must use --archive-root and must have an auditable coverage check.

### 17.7.5 Gzip suffix-ingestion design question

The DuckDB 2.0.0 native gzip CSV `WITH ORDINALITY` path was tested and rejected as source identity; see §17.21. Blank logical records are skipped and malformed-quote rejection differs by reader mode. Keep the canonical strict Python logical-record parser as the identity authority, with full gzip EOF/CRC, decompressed-size and SHA-256 verification performed separately before admission. The host benchmark measured strict Python parsing plus bounded Appender at 3.592350 seconds for the synthetic 183,273-row fixture. That is a cost baseline, not production-normalizer throughput acceptance. Do not split compressed CSV by physical newline or infer suffix-only I/O from an ordinal filter.

### 17.7.6 Remaining gates

1. Correct snapshot idempotency verification and define recoverable published-snapshot/catalogue reconciliation.
2. Make assessment fingerprints distinguish source revision transitions, including A→B→A, without generating new assessments for unchanged scans.
3. Define and test observed-head versus accepted-checkpoint separation, persistent quarantine and explicit reconciliation.
4. Add failure tests for missing/corrupt snapshot archives, retry after publication/catalogue interruption, A→B→A assessments, non-append source relationships and quarantine persistence.
5. Verify snapshot archive coverage for every packet intended for normalized research; the optional CLI flag alone is not proof of coverage.
6. Complete the exporter/collector coexistence acceptance and verify the XAUUSD-only collector source change with the full host suite and a clean MetaEditor compile. Do not modify the active terminal collector.
7. **Completed in §17.21:** pinned DuckDB 2.0.0 logical-record parity and synthetic gzip/ordinality cost experiment. Native ordinality is NO-GO; strict Python logical-record identity remains mandatory.
8. Only then implement the normalizer in narrow slices, beginning with archived LIVE XAUUSD ticks and the DuckDB-owned transactional checkpoint.

The next milestone remains the DuckDB normalized research ingestor. It is not implementation-ready until the recovery, eligibility and acceptance gates above are closed or explicitly waived with recorded evidence. XAUUSD247 remains preserved historical evidence and is excluded from the active LIVE XAUUSD research path.


## 17.8 Assessment revision identity correction — implemented and host-verified (2026-11-17)

This completed SQLite-catalogue correction changes assessment identity and supersession ordering only. It does not authorize normalized ingestion or alter collector, exporter, trading or execution behavior.

### Implemented

- `source_set_fingerprint` hashes the sorted per-path tuple `(relative_path, head_sha256, head_source_object_id, observation_count)`.
- `observation_count` advances only when a changed source observation advances the path head. An unchanged observation remains a no-op.
- Assessment predecessor lookup orders by `created_utc DESC, rowid DESC`. The rowid tie-breaker makes append-only supersession deterministic when multiple assessments share the same second-resolution timestamp.
- No catalogue migration, timestamp precision change, global sequence or service was added. Existing assessment rows remain immutable historical evidence.

### Host acceptance

Implementation: commit `e05052232b5e5a584da39e90b570cc1d989a5c0e` on `work/xauusd-snapshot-exporter-20261116`.

On 2026-11-17, the host pulled the branch through that commit and reported:

- Focused archive-catalogue suite: **41/41 passed**.
- Full research suite: **117/117 passed**.
- Working tree clean and local branch equal to the remote branch at `e050522`.

The test run emitted non-failing `ResourceWarning` diagnostics from existing test fixtures/connection handling. They do not change the result and remain cleanup work, not hidden test failures. No production `research.duckdb` was created, and the active MT5 collector was not modified.

### Regression covered

The test `test_assessment_identity_tracks_a_b_a_and_unchanged_is_noop` verifies A1 → B → A2, including the supersession chain, equal-second ordering, and unchanged scans before and after reversion. Returning to content A after observing B creates a new assessment identity instead of aliasing the original A assessment.

### Plan challenge

- **What could break:** advancing the generation on unchanged scans would create assessment churn; using timestamps alone would select the wrong predecessor for same-second assessments; rewriting old assessment IDs would destroy history.
- **What was overkill:** a schema migration, global sequence table, timestamp precision change or separate assessment service. The existing per-path generation was sufficient.
- **What was missing:** explicit same-second ordering and a no-op assertion after the A→B→A reversion. Both are now covered.

This closes the assessment-identity defect only. It does not convert SQLite observed heads into accepted DuckDB checkpoints, release quarantine, or authorize the normalizer.


## 17.9 Persistent source admission and quarantine — design plus isolated prototype (2026-11-17)

This section authorizes only an isolated DuckDB state-machine prototype and disposable tests. It does not authorize a SQLite adapter, normalized fact loader, production normalizer or production database.

### Observed facts from the current implementation

`ingest.process_run` computes a relationship for each changed CSV revision and calls `commit_source_observation`. That method appends the transition and advances `source_path_heads` for every changed hash, including `REVERSION`, `SHRUNK`, `PREFIX_CHANGED` and `PREFIX_UNKNOWN`. A later return to a previously seen hash is still recorded as a new observation. Unchanged hashes do not advance the head generation.

The chunk's `validation_status` is calculated from structural/collector validation issues. A syntactically valid file can therefore be stored as `valid` while its source revision is not append-compatible. This is appropriate for preserving raw evidence; neither the observed head nor chunk status is an admission decision.

### Ownership boundary

- Immutable gzip objects are the raw evidence.
- SQLite `index.sqlite3` records observed object inventory and append-only source transition history. The normalizer opens a bounded, read-only catalogue snapshot and does not write admission state back to SQLite.
- DuckDB alone owns accepted normalized checkpoints, active source quarantine, source epochs and admission decisions. There is no cross-database transaction.
- The logical source key is `(source_namespace, run_id, source_relative_path)`. The active research allowlist remains LIVE / HFMarketsKE-Live2 / XAUUSD; XAUUSD247 remains excluded.

### DuckDB state model

1. `source_path_control`: one row per logical source key, naming the active `source_epoch_id`, its state (`ACTIVE` or `QUARANTINED`), active quarantine event, and last observed catalogue cursor.
2. `source_path_epochs` and `source_path_checkpoints`: an epoch identifies one continuous source lineage. Its checkpoint records the accepted immutable source-object ID/hash, accepted data-record count, header/schema fingerprint, exact raw-byte prefix SHA-256, and last accepted SQLite source-observation ID/generation. Closed epochs and their checkpoints remain queryable.
3. `source_admission_events`: append-only decisions containing logical source key, epoch, catalogue observation/object identity, observed relationship, decision, reason code, ruleset version, timestamp and reconciliation reference.

These are DuckDB-owned tables. They do not belong in the SQLite raw catalogue. Do not add a quarantine flag to `chunks`, overwrite `source_path_heads`, or reinterpret `validation_status`.

### Admission protocol

1. Read the current observed head and all `source_file_observations` for the logical path, in observation order, from one bounded SQLite read snapshot. With an accepted checkpoint, begin after its accepted observation cursor. Persist both the accepted observation ID and path generation so a missing cursor, generation regression or inconsistent history fails closed.
2. Verify each candidate immutable archive object against its catalogue hash and original byte size. Validate exact account mode, broker/server, symbol, source schema/header and record-count semantics. Never open a live Common Files file as normalizer input.
3. With no accepted epoch, `FIRST_SEEN` can establish an initial baseline only if the complete observation history contains no unsafe transition and the current immutable object passes full verification. `MIGRATION_BOOTSTRAP` is not a trustworthy chronology and always requires explicit reconciliation.
4. With an accepted checkpoint, inspect the entire transition history since its accepted observation cursor. Any `REVERSION`, `SHRUNK`, `PREFIX_CHANGED`, `PREFIX_UNKNOWN`, `MIGRATION_BOOTSTRAP`, missing/corrupt archive object, missing cursor or inconsistent history quarantines the path. Do not inspect only the latest relationship: a later append-compatible observation must not hide an earlier unsafe transition.
5. `APPEND_ONLY` is only a candidate signal. Compare the current immutable source byte-for-byte against the exact raw-byte prefix represented by the accepted checkpoint, then verify header/schema and source-record mapping. Insert only source occurrences after the accepted record count. If the byte suffix has no additional complete data records, return `DEFER` without advancing the checkpoint or quarantining; re-evaluate the full unaccepted history on the next scan. `UNCHANGED` is a no-op only when the observed object and prefix agree with the accepted checkpoint.
6. Structural validity, revision compatibility and analytical eligibility remain separate. A structurally valid but revision-quarantined file is archived and remains unavailable to normalized ingestion. Quality findings may exclude individual occurrences from analytical views without deleting their source rows.

When quarantine is detected, one DuckDB transaction appends the admission/quarantine event and changes `source_path_control` to `QUARANTINED`; it does not advance the accepted checkpoint or insert candidate facts. Later scans may continue to add raw SQLite archive evidence, but cannot clear the DuckDB quarantine. Regular ingestion must refuse the path while that state is active, even if a newer observed relationship is `APPEND_ONLY`. Baseline, append and reconciliation commits require a fact-writer callback in that same DuckDB transaction; a checkpoint cannot advance by itself.

### Explicit reconciliation and source epochs

Quarantine release is an explicit operator decision, never a side effect of a later scan. Reconciliation requires a unique decision ID, operator identity, timestamp, reason, evidence references, the prior quarantine event, and the selected **current observed head** from a bounded catalogue snapshot, identified by immutable object ID/hash/size/schema/record count. That object must be archive-verified and satisfy the exact LIVE / HFMarketsKE-Live2 / XAUUSD identity.

A successful rebase creates a **new source epoch** and a new baseline from the selected immutable object. It closes the prior epoch without deleting or rewriting its facts/checkpoint. The new epoch's full baseline facts, quality state, checkpoint, reconciliation record and active-control transition commit in one DuckDB transaction. A failed transaction leaves the quarantine active and the previous epoch untouched.

Normalized source occurrence identity becomes `(source_epoch_id, data_record_ordinal)`; the epoch retains its logical run/path identity. Ordinary append revisions remain in the same epoch and do not duplicate committed prefix occurrences. A reconciled rebase can therefore preserve a repeated record number or previously seen object as a distinct source occurrence without colliding with the closed epoch. Default analytical views must not silently stitch facts across epochs; any cross-epoch dataset must record an explicit reconciliation-aware policy and source-epoch set.

No SQL edit or ad hoc checkpoint reset is an accepted reconciliation. If no verifiable current baseline can be selected, the path remains quarantined.

### Transaction and failure rules

Facts, source-object metadata, occurrence quality, admission event and accepted checkpoint update commit together in one DuckDB transaction. A transaction error requires explicit rollback. A crash before commit leaves no new facts/checkpoint; a crash after commit leaves both. A quarantine-only transaction persists the stop decision without admitting facts. SQLite is never updated as part of either transaction.

### Required tests before implementation is considered complete

- FIRST_SEEN with only safe history establishes exactly one verified baseline; unchanged rescan is a no-op.
- Multiple APPEND_ONLY observations after the last accepted cursor can be coalesced only after exact prefix comparison against the accepted checkpoint.
- Each unsafe relationship quarantines, including before a first baseline; a later APPEND_ONLY observation does not clear it.
- An unsafe intermediate observation followed by a seemingly safe current head is still quarantined.
- A `chunks.validation_status='valid'` row cannot bypass the gate.
- Missing/corrupt archive objects, missing observation cursors, generation regressions and incomplete transition history fail closed.
- Quarantine survives restart and repeated scans.
- Reconciliation is audited, idempotent by decision ID, starts a new epoch from the current observed head, preserves the old epoch/facts, and cannot clear quarantine on archive/schema failure.
- Duplicate source record numbers across epochs remain distinct; default analytical views do not silently combine epochs.
- Crash injection proves facts, admission events, checkpoint and control state are atomic.

### Plan challenge

- **What could break:** checking only the latest head can miss an unsafe intermediate revision; a transient quarantine held only in memory disappears on restart; clearing quarantine by toggling a flag can silently resume from the wrong prefix; rebasing in place can overwrite or collide with previously normalized occurrences.
- **What is overkill:** a second SQLite quarantine ledger, a distributed lock/service, a cross-database transaction or a general workflow engine. DuckDB is the one normalized-state authority and the existing SQLite event history is the observed-evidence input.
- **What was missing:** an observation-history cursor, an explicit source-epoch boundary for rebases, and a defined default against silently joining facts across epochs.

`research/tools/xauusd_market_data/source_admission.py` and `tests/test_source_admission.py` provide an isolated DuckDB state-machine prototype. The pure evaluator consumes a bounded observation snapshot plus caller-supplied archive/prefix verification results; the DuckDB store persists epochs, checkpoints, control state and admission events. Host acceptance on 2026-11-17 at commit `f136fa09d54e5472e96861d382d31d01b8e7ff03`: **25/25** isolated admission tests and **142/142** full research tests passed; command exit code was 0 and the worktree was clean. Two non-failing `ResourceWarning`s from existing gzip test fixtures remain cleanup work. These tests exercise synthetic, pre-verified observations and the DuckDB state machine only. The prototype requires a fact-writer callback for baseline/append/reconciliation so facts and checkpoints share one DuckDB transaction. It does not open SQLite, read archives, parse CSV, normalize ticks or touch MT5 files. It is not wired into `ingest.py`.

Host acceptance validates only the isolated state-machine contract against synthetic snapshots; it is not implementation evidence for the normalized fact loader. The SQLite catalogue snapshot adapter, 271-object archive verification and ten-snapshot catalogue reconciliation were separately accepted. The DuckDB gzip/ordinality and logical-record identity gate is now closed by §17.21: native ordinality is NO-GO and the strict Python parser remains authoritative. Exporter/collector coexistence, clean MetaEditor compile, typed source-family adapters and the transactional fact writer remain separate work. Production `research.duckdb` must not be created until the approved implementation and its recovery/acceptance gates pass.


## 17.10 Read-only SQLite catalogue snapshot adapter — implemented and host-accepted (2026-11-17)

This slice implements the read-only adapter and its disposable regression fixtures. It validates the boundary between immutable SQLite/archive evidence and the DuckDB admission state machine. It does not authorize normalized tick facts, a production normalizer, a production DuckDB database, or changes to the active MT5 collector/runtime.

### Audited catalogue facts that constrain the adapter

- **Observation IDs are global, generations are per path.** The primary key on source_file_observations is AUTOINCREMENT across the whole catalogue. IDs for one run/path can therefore have gaps because other paths consume IDs. source_path_heads.observation_count is the count/generation for that one run/path. Order by observation ID, require strict increase, and compare the path-specific row count with observation_count. Never require consecutive IDs or infer a generation from MAX(id).
- **The observed head must agree with its final observation.** The head hash, source-object ID and size must match the last observation for the same run/path. No observations with a head, observations without a head, or a count/head disagreement are catalogue-integrity failures. Do not repair or synthesize a head in the adapter.
- **Source objects are content-addressed.** source_objects is unique by run_id, relative_path and SHA-256; source_object_id is deterministically derived from those values. Every observation must resolve to the matching source-object row and immutable archive path. Validate the object's run/path/hash/size identity before opening its archive.
- **Header metadata is incomplete in the current writer.** source_objects.header_fingerprint is nullable, and the current ingest.process_run calls to commit_source_observation pass record_count but omit header_fp. Derive the header fingerprint from archived CSV headers. If a stored fingerprint or record count is present, compare it with the derived value and fail closed on disagreement. source_objects.record_count and chunks.row_count are metadata checks, not proof of admission.
- **Chunk status is not an admission signal.** chunks.validation_status remains structural/collector metadata only. A value of valid must never override a source-revision relationship, missing archive, scope mismatch or observation-history defect.
- **Scope has two representations.** SQLite runs stores account_mode and server. Its run_id is mode|server|source_run_id; the tick CSV rows use the unqualified source_run_id. For this slice, only ticks_XAUUSD_*.csv under LIVE / HFMarketsKE-Live2 is eligible, and every parsed row must identify symbol XAUUSD and the matching source_run_id. XAUUSD247 is excluded.

### Read transaction and snapshot boundary

Implemented and host-accepted in research/tools/xauusd_market_data/catalogue_snapshot.py as a read-only provider for the existing source_admission.PathSnapshot contract. Acceptance evidence and remaining limits are recorded below.

1. Open the existing index.sqlite3 using a SQLite URI with mode=ro. Set query_only, use an explicit short read transaction, and validate the required table/column schema. Do not call connect_catalogue: that function creates directories, applies migrations and configures a writer connection.
2. In that one SQLite snapshot, read the runs identity, source_path_heads row, ordered source_file_observations for the one logical path, matching source_objects and chunks metadata, and the accepted source-object metadata needed for prefix comparison. Use path-scoped queries; do not scan every run or materialize unrelated rows.
3. The observation IDs must be strictly increasing, but gaps are valid. Validate the path generation against the exact count of observations. With an accepted checkpoint, prove that its observation ID exists for this path, that the number of path observations through that ID equals accepted_observation_count, and that the row identity agrees with the checkpoint's accepted source object and hash. Return only the suffix after that cursor to the admission evaluator. The suffix count plus accepted generation must equal the observed head generation.
4. With no accepted checkpoint, return the complete path history so the evaluator can prove a FIRST_SEEN origin and every intermediate transition. Reconciliation also needs the complete ordered history/cursor evidence, but only the selected current head must be fully archive-verified for a deliberate new-epoch rebase; old epoch facts remain in DuckDB.
5. Materialize the finite path metadata and close/rollback the SQLite read transaction before any gzip decompression or CSV scan. The catalogue is configured for DELETE journal mode. Holding a read transaction through archive verification would unnecessarily hold a reader lock and can block the ingestor's writer commit.
6. A writer may append a later observation after the metadata snapshot is released. The captured snapshot remains a valid view of the append-only catalogue at its read point because archive objects are immutable and content-addressed. It is safe to admit that exact captured head; the next scan consumes any later observation. Do not reopen the catalogue and silently combine fields from a newer head with older observations.

### Immutable archive and source verification

- Resolve every archive path beneath the supplied archive root with the existing no-symlink/path-traversal policy. Never consult live Common Files.
- Verify gzip objects in constant memory by streaming decompressed bytes to EOF while computing SHA-256 and uncompressed byte count. Reading to EOF also exercises gzip trailer/CRC validation. The existing verify_archived_gzip helper currently reads the entire decompressed file into memory; do not use that helper for potentially large tick files.
- Stream-parse the verified CSV with UTF-8 BOM handling. Reject duplicate/missing required tick headers and malformed record shape. Derive the ordered header fingerprint using the catalogue's existing header_fingerprint algorithm. Count data records using the same CSV logical-record semantics as the existing ingestor.
- Verify every row's symbol is exactly XAUUSD and its CSV run_id equals the source_run_id component of the fully qualified catalogue run_id. Check stored source_objects.record_count, source_objects.header_fingerprint and chunks.row_count when non-null. Keep collector quality findings and chunks.validation_status separate from revision admission; sequence gaps and analytical quality are handled by their own quality contract.
- Cache verification within one snapshot by source_object_id so repeated observations of the same immutable object do not cause duplicate decompression. For a first baseline, verify every historical revision. For an accepted checkpoint, verify each unaccepted transition object and current head. For explicit reconciliation, verify the selected current head and complete catalogue chronology; historical archive files need not be resurrected merely to create a new epoch.
- For APPEND, compare the current head's decompressed bytes against the accepted checkpoint object's decompressed bytes for exactly the accepted object's original byte length. Require byte equality and confirm the digest of that prefix equals checkpoint.prefix_sha256. A different prefix is a quarantine, not an invitation to resume from a guessed offset. For a new baseline or accepted append, the new checkpoint's accepted-prefix digest is the complete current head object's SHA-256. The prior checkpoint digest is used only to prove the old prefix remains byte-identical.

### Failure handling and API adjustment

- Permanent evidence inconsistencies (missing accepted cursor, wrong generation, broken observation/head identity, missing/mismatched source-object metadata, missing/corrupt archive, invalid CSV source identity) must become durable DuckDB quarantine decisions. They must not be reduced to a log message followed by a later baseline.
- Some integrity failures have no trustworthy current head at all. Add a dedicated source-admission operation, tentatively apply_catalogue_failure, which records a quarantine event from the SourcePathKey and an explicit reason without inventing an ObservedHead, object ID or observation cursor. It must preserve any accepted checkpoint and active epoch. Reconciliation can later use a newly verified current head.
- Transient catalogue availability failures (busy/locked, permission, temporary I/O or database unavailable) abort the current scan without changing DuckDB state. They are not evidence that the source history itself is corrupt.
- Distinguish a permanent snapshot-integrity issue from an operational read error in typed results. Do not catch all exceptions and convert them indiscriminately into quarantine.
- The read-only adapter must never write, migrate, repair, vacuum or change journal mode on SQLite. The DuckDB transaction starts only after the SQLite snapshot is closed and archive evidence is verified. No cross-database transaction is claimed.

### Required adapter tests

Use temporary SQLite catalogues, immutable gzip fixtures and disposable file-backed DuckDB state. Cover: read-only open and unchanged SQLite bytes; global observation-ID gaps; path-generation count and head/last-row mismatch; missing head, missing accepted cursor and mismatched accepted cursor identity; valid FIRST_SEEN history; one or multiple APPEND_ONLY transitions after an accepted cursor; A→B→A and unsafe intermediate transitions; missing source object/chunk; deterministic object-ID mismatch; nullable and incorrect stored header/record metadata; missing/corrupt/truncated gzip and CRC failure; archive path traversal and symlinks; wrong symbol/run_id and malformed/duplicate headers; exact-prefix match/mismatch and missing accepted archive; no extra complete records returning DEFER; reconciliation with complete chronology and a verified current head; and transient SQLite lock failure leaving DuckDB untouched.

Tests must prove the SQLite read transaction is closed before slow archive verification, and that a concurrent catalogue append cannot produce a mixed snapshot. Keep test output in the terminal, suppress bytecode/cache artifacts, use temporary directories, and remove every fixture/database at test exit. Do not create a production research.duckdb or touch MT5 files.

### Plan challenge

- **What could break:** assuming observation IDs are consecutive confuses a global primary key with per-path generation; trusting header_fingerprint would accept incomplete metadata; holding a DELETE-journal read transaction during decompression blocks the writer; combining catalogue fields across separate read transactions can create a head/history pair that never existed; converting a temporary SQLite lock into permanent quarantine corrupts state.
- **What is overkill:** changing SQLite to WAL, adding a second catalogue, copying index.sqlite3 before every scan, adding a service/daemon, or introducing a cross-database lock/transaction. A short read-only transaction over one path is enough.
- **What was missing:** explicit per-path generation validation, the accepted-cursor row identity proof, a no-fabrication quarantine path when the head is absent, streamed verification for large gzip files, and a clear boundary between persistent evidence faults and transient I/O faults.

The adapter implementation, isolated catalogue fixtures and minimal apply_catalogue_failure state-machine API are committed on work/xauusd-snapshot-exporter-20261116. The synthetic state-machine prototype was accepted first; the combined adapter/state regression suites have now also passed on the host. This slice still does not implement normalized tick facts or a production normalizer.


### Host acceptance evidence

Host acceptance on 2026-11-17 at commit `8006f6fb2753aa86693cc2802b900f12f5ee2cc7`:

- Host environment: Python 3.14.4 and DuckDB 2.0.0.
- Catalogue adapter suite: **27/27 passed**.
- Source-admission suite: **28/28 passed**.
- Full research suite: **172/172 passed**.
- Command exit code: **0**; final worktree was clean at the exact branch head.
- Two non-failing `ResourceWarning` diagnostics came from existing archive-catalogue test-fixture writers in `test_archive_catalogue.py`. The tests passed; fixture cleanup remains follow-up work.

This accepts the adapter and admission state contract against disposable SQLite/archive/DuckDB fixtures. It does not prove coverage/reconciliation of every real LIVE snapshot, implement or validate normalized fact loading, create production `research.duckdb`, or authorize changes to the active MT5 collector/runtime.

### Reproducible host test commands

Run from the repository root after syncing to the adapter commit:

```bash
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_catalogue_snapshot.py' -v

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_source_admission.py' -v

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_*.py' -v
```

The committed test modules contain 27 catalogue-adapter tests and 28 admission-state tests. The full research suite contains 172 tests at the accepted commit. Preserve terminal-only test output, disable bytecode/cache artifacts, and verify the worktree remains clean.


## 17.11 Snapshot catalogue coverage and identity-aware reconciliation — implemented and host-accepted (2026-11-17)

The read-only SQLite/archive adapter and admission state contract are host-accepted (§17.10). The separate `snapshot_reconciliation.py` audit/apply tool is implemented and host-accepted against disposable fixtures. The remaining blocker is proving that every actual published LIVE snapshot intended for research has a catalogue identity and verified immutable gzip object. The publisher's `--archive-root` remains optional, and JSON publication, gzip publication, catalogue insertion and SQLite commit remain separate durability steps.

### Product requirement

Provide an explicit, deterministic audit of a supplied published-snapshot directory against an existing archive catalogue. The audit must reveal missing catalogue rows, missing/corrupt gzip objects, identity conflicts and valid recoverable orphans. Default audit does not mutate SQLite or archive payload bytes; it uses the publisher's `.snapshot-publisher.lock` coordination file, which may be created in the published directory if absent. Repair requires explicit `--apply` and may register only snapshot identities proven from exact validated bytes.

### Identity and recovery rules

- A published JSON file is eligible only when its bytes are stable, strict JSON (no duplicate keys or non-finite numbers), schema-valid, within the publisher's 2 MB limit, named exactly `<snapshot_id>.json`, and self-consistent for LIVE / HFM / HFMarketsKE-Live2 / XAUUSD.
- A canonical archive at `snapshots/real/HFMarketsKE-Live2/<sha256>.json.gz` is not trusted from its path alone. It becomes recoverable only after streaming gzip CRC/hash/size validation, strict JSON/schema validation and matching embedded snapshot identity/environment/server/symbol.
- Existing `snapshot_objects` rows must match the exact snapshot ID, SHA-256, byte size, account mode, server and schema, and their gzip objects must verify. Multiple/conflicting rows or a same-ID/different-hash condition block recovery.
- Exact validated JSON bytes may rebuild a missing gzip object or complete a missing row through the existing idempotent archive API. A corrupt existing object is preserved and never overwritten. Unidentifiable/corrupt gzip orphans remain findings.
- Do not fabricate `run_id`; the exporter currently does not supply one to the snapshot catalogue and its nullable field remains NULL.

### Operational boundary

The implementation draft uses a short read-only SQLite snapshot, closes it before archive verification, shares the publisher lock file, and writes a terminal-only report. The lock file may be created if absent; audit leaves SQLite database bytes, archive objects and published JSON payloads unchanged. It requires an existing archive database and schema. It must not call the migration-capable `connect_catalogue` path, create a database, migrate schema, change journal mode, read active MT5 Common Files, modify the collector/exporter, or create production `research.duckdb`. Apply opens the existing database with SQLite `mode=rw`, rechecks published JSON bytes before mutation, uses the existing snapshot archive API, and commits one identity per transaction. It remains separate from `ingest.py`.

### Required tests and plan challenge

Tests must cover missing rows, matching rows, missing/corrupt archives, crash windows, idempotent retry, recoverable and unidentifiable gzip orphans, duplicate/conflicting IDs, strict JSON/schema/scope/filename identity, symlinks and path traversal, stable-file checks, read-only audit immutability, missing database/schema without auto-creation, publisher lock contention and per-item transaction isolation.

- **What can break:** trusting a path/name without checking embedded bytes; treating publisher success as catalogue coverage; overwriting corrupt evidence; turning an audit into an implicit migration; or treating all gzip files as snapshots.
- **What is overkill:** a second registry, background service, schema migration, distributed lock or cross-database transaction. Existing `snapshot_objects` and `archive_published_snapshot` remain authoritative.
- **What was missing:** coverage reporting and a proof-based distinction between recoverable canonical snapshot archives and anonymous/corrupt gzip orphans.

`research/tools/xauusd_market_data/snapshot_reconciliation.py` is implemented and host-accepted against disposable fixtures. The full acceptance evidence is recorded below. This closes the tool-implementation gate only; the real-data coverage audit is still pending. The normalized fact loader, production database and active MT5 runtime remain outside scope.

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



## 17.12 LIVE-only raw archive bootstrap and ingestor scope hardening — implementation draft (host acceptance pending, 2026-11-17)

### Observed host state

The documented archive destination `$HOME/jolla-market-research/archive` and its `index.sqlite3` do not exist. Searches under the home directory, mounted storage and the research directory found no existing `index.sqlite3`. Do not create an empty catalogue merely to unblock snapshot reconciliation: the raw source inventory must be established first.

The original MT5 Common Files source exists at `$HOME/.mt5-wine10/drive_c/users/jolla/AppData/Roaming/MetaQuotes/Terminal/Common/Files/JollaResearch/HFM`. The exact LIVE server directory is `LIVE/HFMarketsKE-Live2`. Its two manifest-backed runs were inspected without reading CSV contents or changing files:

| Run | Manifest status | Files / CSVs | XAUUSD tick CSVs | XAUUSD bar CSVs | Approx. total CSV size |
|---|---|---:|---:|---:|---:|
| `20261116_125446_93500228` | STOPPED | 126 / 126 | 1 | 117 | 1.39 MiB |
| `20261116_125554_93567973` | RUNNING | 143 / 143 | 13 | 122 | 102.50 MiB |

Both manifests identify LIVE / HFMarketsKE-Live2 / XAUUSD, HFM Investments Ltd, KES, collector v1.05. No symlinks were found under either run. The RUNNING run's newest file mtime was 2026-11-17 11:52:05 +03:00 at inventory time. It must be treated as concurrently changing input, not as a frozen run.

The home filesystem had 16.79 GiB free at inventory time, and the source and proposed archive destination resolve to the same filesystem device. Filesystem type and free space must be rechecked immediately before any archive write. The figures above are inventory observations, not a promise that capacity is unchanged.

A prior unfiltered dry run also discovered two DEMO manifest errors (one invalid UTF-8 manifest and one malformed CSV row) and returned exit code 0 because dry-run mode unconditionally returned success. Those DEMO findings are outside the LIVE research input, but the false-success exit behavior must be corrected. That dry run counted stable files; it did not validate every CSV schema or row.

### Required CLI and selection contract

Before creating the raw archive, harden `ingest.py` as follows:

- Add an explicit paired selection `--account-mode LIVE --server HFMarketsKE-Live2`. Supplying only one selector is an argument error. Existing unfiltered behavior remains backward compatible, but the production research archive command must always specify both selectors.
- Apply the selector from the expected three-level source layout (mode/server/run) before parsing any run manifest. This excludes DEMO runs, including malformed DEMO manifests, without reading them.
- For every selected run, independently require the manifest's `account_mode` and `server` to match the selected directory scope. A path/manifest disagreement is an error and the run is not processed.
- A selected scope that discovers no runs is a non-zero failure; it must not silently report a successful empty archive bootstrap.
- Make dry-run accounting explicit: selected run count, stable CSV count, unstable CSV count and selected-run errors. A selected-run parse or identity failure must produce a non-zero exit code. The dry run does not inspect CSV schemas, hash/copy bytes, create the archive directory or create SQLite.
- Keep the dry-run guarantee precise. It tests manifest decoding/identity and the configured stability check only; full CSV/schema/tick validation occurs in actual ingestion.
- Preserve the per-file stability check, full-source SHA-256, immutable no-replace gzip publication, and source re-observation behavior. For the RUNNING run, unstable tick sets remain deferred; a source file that changes during the hash/copy window must not be admitted as a complete immutable object. Later scans may observe a later source revision. The raw archive preserves revisions; it does not declare them normalized/admissible facts.

### Plan challenge

- **What can break:** filtering after manifest parsing (DEMO errors still leak into LIVE operation); trusting directory names without checking manifest identity; treating a dry-run exit code of zero as full CSV validation; treating the RUNNING run as a static snapshot; selecting no LIVE runs and accidentally creating an empty catalogue; or writing to a filesystem whose free space/mount changed since inventory.
- **What is overkill:** a second LIVE-only archive, a separate catalogue database, copying Common Files to another staging tree, stopping/restarting the active collector, or changing the SQLite schema for this scope filter.
- **What was missing:** explicit account/server selection at the CLI boundary, path/manifest cross-checking, non-zero dry-run failure semantics and truthful reporting of what dry-run does and does not validate.

### Delivery sequence

1. Update and test the CLI scope filter and dry-run result semantics using disposable source trees. Preserve unfiltered backward compatibility.
2. Host-accept focused ingestor tests and the complete research suite with terminal-only output and a clean worktree.
3. Repeat the LIVE-only dry run; it must list exactly the two expected LIVE runs and must not parse/report DEMO runs. Review selected-run errors and unstable-file counts.
4. Immediately before actual archival, recheck filesystem type, free capacity and source scope. Archive only to the documented local Linux destination, with explicit LIVE / HFMarketsKE-Live2 selectors. This creates the raw SQLite catalogue and immutable source gzip objects; it does not create normalized facts.
5. Run the snapshot catalogue reconciler in default read-only mode against the now-existing catalogue and the ten published LIVE snapshots. Review the complete report before any separately authorized `--apply`.

### 17.13 First LIVE archive-write failure and recovery design (2026-11-17)

The scoped host checks were accepted before the first archive write:

- Exact checkout: `c152ec1e7faa25fbcee46036cda5b820b8cafc8b`; clean worktree.
- Selected scope: exactly two runs under `LIVE/HFMarketsKE-Live2`; both manifests independently matched the path.
- Scoped dry-run: 266 stable CSV files, 3 unstable CSV files, 0 selected-scope errors; archive path remained absent during dry-run.
- Destination: ext4, mounted read-write, approximately 17 GiB available, ample free inodes.
- First actual ingest created `$HOME/jolla-market-research/archive/index.sqlite3` and then aborted while indexing `events.csv`. `csv.DictReader` represents surplus row columns under a `None` dictionary key; `json.dumps(row, sort_keys=True)` then raised `TypeError: '<' not supported between instances of 'NoneType' and 'str'`.
- SQLite returned `PRAGMA integrity_check=ok` and zero foreign-key violations. The aborted run transaction left 0 rows in `runs`, `chunks`, `source_objects`, `source_file_observations`, `source_path_heads`, and the inspected issue tables. This does not prove that no gzip objects were written: immutable gzip publication precedes the SQLite transaction commit, so the archive may contain unreferenced objects from the failed attempt.

Do not delete/recreate the archive, remove gzip files, run a broad cleanup, or retry ingestion until the partial archive has been inventoried read-only and the fix below is host-tested. The source Common Files tree and active collector/runtime remain out of scope for mutation.

#### Required correction before retry

1. Add one canonical CSV-row JSON/fingerprint helper used by every ingestion and event-occurrence fingerprint path. Rows without surplus columns must retain their existing JSON representation and fingerprints byte-for-byte. A `DictReader` overflow list under key `None` must be represented deterministically under a collision-safe named field; no source field/value is discarded.
2. Keep malformed-row validation visible. An over-wide CSV record remains a validation issue/degraded source observation, but must not make raw archival or occurrence indexing crash after its immutable bytes have been published.
3. Validate optional integer event fields during CSV inspection and parse them defensively during index insertion. Invalid optional values must become explicit validation issues, not an uncaught exception.
4. Run unreferenced-gzip recovery after the selected runs have had a chance to register matching, hash-verified objects. This lets a retry adopt objects published before a previous SQLite rollback before classifying any remaining objects as true orphans.
5. Add regression tests for well-formed fingerprint compatibility, over-wide event rows in both legacy event indexing and stable occurrence indexing, invalid optional event integers, and retry adoption of a pre-existing matching gzip object without a false orphan finding.
6. Host-accept focused tests and the complete research suite with Python 3.14.4 / DuckDB 2.0.0, terminal-only output, and a clean worktree. Then perform a read-only archive inventory and inspect the existing LIVE source `events.csv` rows that triggered the defect. Only after reviewing those results may the corrected LIVE-only ingestion be retried.

#### Implementation status

The canonical-row/retry correction was host-tested at `1c99aa1f86d01a2e1c36863565e23b27fcddfc39`: archive catalogue tests 43/43 and the full research suite 216/216 passed with Python 3.14.4 / DuckDB 2.0.0, exit code 0 and a clean worktree. A retry at that commit exposed a second defect: Python `int()` accepts underscores in strings, so the run ID `20261116_125446_93500228` was accepted as an integer in the `batch_sequence` column and overflowed SQLite INTEGER. The follow-up strict-decimal / signed-int64 fix and regression tests are now pushed at `f00a1e4cb6aee8dfa74e45fdd7be6343e00f7095`; this latest change is **not yet host-tested**.

### 17.14 Second LIVE archive retry failure: underscored run ID parsed as integer (2026-11-17)

The host accepted the canonical DictReader-row serialization and retry-recovery implementation at `1c99aa1f86d01a2e1c36863565e23b27fcddfc39` with 43/43 archive catalogue tests and 216/216 full research tests. The next LIVE-only retry passed the earlier mixed-key fingerprinting point but failed in `insert_quality_events_from_bytes` with `OverflowError: Python int too large to convert to SQLite INTEGER`. The per-run SQLite transaction again rolled back; SQLite remained structurally sound with zero run/chunk/source-object/observation/head rows.

The follow-up read-only audit established:
- The partial archive contains 119 gzip objects. All 119 decompressed successfully; no corrupt gzip, temporary files or symlinks were found.
- The archive's SQLite database passed `PRAGMA integrity_check` and had zero foreign-key violations. It still contained zero catalogue rows.
- All 119 gzip objects were therefore unregistered; none were missing from a catalogue because no catalogue source objects had committed.
- The STOPPED LIVE run's `events.csv` has a 15-column header and 20 data records. Record 4 has 16 columns; its mapped `batch_sequence` value is `20261116_125446_93500228`.
- The RUNNING LIVE run's `events.csv` has 15 columns and 104 data records, all with the expected row width.

Python accepts underscores between digits in `int()`. The run ID was therefore interpreted as a very large integer rather than rejected as an identifier; SQLite's signed 64-bit binding then raised `OverflowError`. The malformed row was already detected by the CSV inspector, but the event integer validation used the same permissive conversion and ran after the malformed-row early-continue.

#### Required correction and current status

1. `optional_csv_int` accepts only strict ASCII decimal integer text (optional sign) and values within SQLite's signed 64-bit range. Identifiers with underscores, non-decimal strings and positive/negative overflow return SQL `NULL`; no truncation, clamping or zero substitution.
2. `inspect_csv` uses the shared parser for event integer validation before its malformed-row early-continue, so a malformed row can report both its width defect and invalid mapped optional integer.
3. The immutable source CSV and canonical row fingerprint retain the original identifier and any surplus cells. If an event row is structurally malformed (surplus or missing cells), all three optional numeric projections (`batch_sequence`, `interval_start_msc`, `interval_end_msc`) are `NULL`; do not interpret apparently numeric cells from a misaligned row. Explicit `ingest_issues` retain the row-width and invalid-field findings.
4. Regression coverage tests underscore identifiers, positive/negative overflow, both signed-int64 boundaries, and an over-wide event row with a run ID mapped into `batch_sequence`. Legacy well-formed-row fingerprints remain unchanged.

The strict parser and regression tests were committed at `f00a1e4cb6aee8dfa74e45fdd7be6343e00f7095`. A final semantic hardening at `a35db1aca6afbee8ea788341a27e6135e4916af6` now suppresses all three optional integer projections whenever an event row has surplus or missing cells; regression assertions cover both legacy event rows and stable occurrences. Host acceptance of this latest hardening is pending. Do not retry ingestion until the focused catalogue/ingestor tests and full research suite pass on the pinned host. Preserve the existing 119 gzip objects and the existing SQLite database. After host acceptance, retry the same scoped LIVE ingestion, then verify catalogue coverage and source gzip identity before read-only snapshot reconciliation.

#### Scope remains unchanged

This repair is limited to the raw CSV archive and SQLite catalogue. It does not normalize tick facts, create `research.duckdb`, alter source CSVs, stop/reconfigure the MT5 collector, or enable any trading/execution behavior. The longer-term Gold-first research and portfolio-aware AI trading destination remains the product goal; this incident does not replace or narrow that destination.



### 17.14 LIVE archive progress and normalized-research gate — 2026-11-17

This section supersedes the earlier statements in §§17.12–17.13 that the SQLite catalogue was empty and that 119 gzip objects were unregistered. Those statements remain accurate historical incident records, not the current archive state.

**Current implementation identity:** branch `work/xauusd-snapshot-exporter-20261116`, commit `b50a9e943642a9ff0272dc4852da3de6989e3aec`. The latest code includes strict ASCII-decimal/int64 parsing and fail-closed event projection: when an event row has surplus or missing cells, `batch_sequence`, `interval_start_msc` and `interval_end_msc` are all SQL NULL while the original CSV bytes and row fingerprint remain preserved. Host acceptance of this exact HEAD has not yet been evidenced in the conversation; do not label its tests accepted until the pinned-host result is recorded.

**Latest scoped LIVE ingestion evidence supplied by the operator:** exact selectors LIVE / HFMarketsKE-Live2; two runs selected. The ingestor reported `archived=5`, `skipped_or_unstable=264`, `validation_issues=12`, exit code 1. The five newly archived objects are append-only revisions of H1/H4/M15/M1/M5 bar files in the running run. The skipped count includes already-catalogued unchanged files as well as unstable files; it must not be read as 264 unstable files. The source was changing during inspection, so observed M1 sizes differed between successive read-only checks.

After that attempt, read-only SQLite checks reported `PRAGMA integrity_check=ok`, zero foreign-key violations, 2 run rows, 271 source_objects, 271 source_file_observations, 266 source_path_heads, 12 ingest_issues, 5 run_quality_issues and zero archive_integrity_findings. This confirms a populated, structurally healthy catalogue, not full gzip-object verification or complete source coverage. The 12 ingest issue rows include duplicate representations of underlying event/poll/batch findings; they are not 12 independent market-data failures. The distinct source findings include one malformed over-wide STOPPED-run events row, CopyTicks API error 4403 with a degraded/paused poll, and an UNVERIFIED batch/poll paused in the RUNNING run.

A separate read-only revision classification found 261 catalogued source files unchanged and five APPEND_ONLY bar-file revisions. It also found three previously uncatalogued files: `quote_snapshots.csv` was stable during that check (3,895,640 bytes); `clock_samples.csv` and `forming_bars.csv` were changing during the settle window. This classification was point-in-time only. It does not make the three files admitted or prove later stability.

**What this evidence establishes:** the previous all-or-nothing rollback state is superseded; the catalogue now contains two run identities and 271 immutable source-object records. SQLite integrity and foreign-key checks passed. The latest five bar revisions were observed as append-only in the read-only classification.

**What it does not establish:** host acceptance of the exact latest code; complete SHA-256/decompressed-size/CRC verification of every referenced gzip; complete source-path coverage; snapshot JSON catalogue coverage; admission of any source path into DuckDB; a normalized fact table; or a production `research.duckdb`. No normalized facts have been accepted.

**Next gates, in order:**
1. Run the focused archive-catalogue tests, focused ingestor tests and full research suite on the pinned host at the exact branch HEAD. Record actual counts, exit code, interpreter/dependency versions and clean-worktree status. Do not infer acceptance from an earlier commit.
2. Perform one read-only full audit of all 271 referenced gzip objects against catalogue SHA-256 and original byte size, streaming to EOF and checking gzip CRC. Reconcile every failure; preserve all objects. Do not rerun ingestion merely to make counters look tidy.
3. Reconcile the three uncatalogued source paths against fresh stable observations. Do not archive a changing file. Preserve the current observed facts and record later observations as new evidence.
4. Run the snapshot reconciliation tool in default read-only mode against the exact published LIVE directory and existing catalogue. Review all findings before any explicit apply.
5. Complete exporter/collector coexistence acceptance before authorizing normalized fact loading. The logical CSV identity and DuckDB gzip/ordinality decision is now closed in §17.21; it does not authorize fact loading by itself.
6. Only then update the typed normalized-store design and implement a disposable-fixture normalizer. Production database creation remains a separate approval gate.

The HFM LIVE / HFMarketsKE-Live2 / XAUUSD tuple is the only authorized market-data input for this product. No alternate instrument or environment dataset is permitted for engineering, testing with market data, comparison, ingestion, analysis or baseline coverage. The earlier proposal for a separate 247-labelled engineering dataset and comparisons is rejected and superseded. Synthetic fixtures are permitted only for deterministic software tests and failure injection. The active MT5 collector/runtime must not be stopped, restarted, reconfigured or patched as part of these gates.

## 17.15 XAUUSD research toolkit and data-quality engine design (2026-11-17)

**Status:** Historical design section; the earlier alternate-instrument engineering proposal in its original draft is rejected and superseded by §17.39. No alternate-instrument run or dataset may be used for engineering, testing with market data, ingestion, comparison, analysis or report generation. The only authorized market-data input is **HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD**. Synthetic fixtures are permitted only for deterministic edge-case tests and failure injection.

### Product objective

Build a reproducible, read-only market-data research toolkit that turns admitted raw XAUUSD evidence into validated observations, descriptive measurements and frozen research datasets. It must expose what the feed actually shows, what is missing, and which calculations are safe to use. It must not generate trade direction, silently repair raw evidence, or turn a data-quality score into a trading signal.

The first toolkit deliverables are:
- tick and quote update frequency, with MqlTick flag semantics preserved;
- spread distributions in USD/oz price units and broker points;
- quote-update intervals, stale-quote age and collector/poll gaps as separate measurements;
- volatility and range/return distributions over explicitly defined windows;
- session/time-bucket summaries only where clock and session evidence support them;
- completed-bar integrity, duplicate/conflict and expected-interval checks;
- server-clock observations, offset stability and UTC-mapping confidence;
- a versioned data-quality report that states which metrics/windows are eligible, degraded, invalid or unknown.

These are descriptive measurements, not mandatory AI votes or directional filters.

### Source and storage authority

1. Original collector CSV bytes and published snapshot JSON bytes remain immutable evidence. The content-addressed gzip archive is the raw preservation layer.
2. SQLite index.sqlite3 remains the raw archive catalogue and source-observation history. It is not the normalized fact store.
3. One local DuckDB research.duckdb remains the selected normalized analytical store, but it is **not created or authorized yet**. DuckDB owns normalized facts, source epochs, quality assessments and accepted checkpoints in one transaction.
4. Parquet is an on-demand export for frozen datasets, not a second permanent mirror.
5. The future decision/risk/execution ledger remains separate SQLite and is outside this milestone.

The normalizer must read only fully verified immutable archive objects and verified published-snapshot archive objects. It must never read actively appended MT5 Common Files as its fact source. SQLite is a read-only upstream catalogue during normalization; no cross-database transaction is claimed.

### Canonical observation and provenance contract

- Keep source run, account mode, exact server, exact symbol, source-relative path, schema/header fingerprint, immutable source-object ID/hash, source epoch and source record identity on every normalized observation.
- Normalized occurrence identity is (source_epoch_id, data_record_ordinal). Market identities such as (run_id, symbol, tick_sequence) are non-unique diagnostic/grouping keys, never a reason to discard an occurrence.
- `data_record_ordinal` is the one-based logical CSV data-record ordinal after the header; blank logical records advance it even though they do not become facts. Physical line start/end remain separate diagnostics. The shared parser also exposes `csv_record_number = data_record_ordinal + 1` for compatibility with legacy SQLite event tables, whose header-inclusive first data-record number is 2. Preserve those existing SQLite values and `minimum_new_record_number` semantics; never use the legacy number as the normalized fact ordinal. Before production loading, prove the parser contract for UTF-8 BOM, LF, CRLF, blank records, quoted delimiters, quoted multiline fields, malformed widths and terminal-newline/no-terminal-newline cases. If the parser cannot map a record unambiguously, quarantine/defer the source; do not guess.
- Preserve exact raw server-time strings and millisecond values. UTC is nullable and is populated only from a defensible time mapping with its source observations, interval, method/version and quality. A single current offset must never be applied to an entire historical run.
- Preserve completed bars, forming-bar sightings, quote observations, tick rows, CopyTicks poll calls, clock samples, sessions, symbol specifications, collector events and published snapshots as distinct fact families. A snapshot is not a substitute for its raw source records.
- Repeated source occurrences remain present. Identical bar sightings may be grouped in a derived canonical view; conflicting sightings remain visible and flagged. Forming bars never overwrite completed bars.

### Quality model: separate gates, not one green check

Quality is evaluated at five levels:
1. **Archive integrity:** safe path, immutable object identity, decompressed size/hash, gzip CRC, schema and encoding.
2. **Revision admission:** complete observation history, append-prefix proof, accepted source epoch/checkpoint and persistent quarantine rules.
3. **Record semantics:** field width/types, finite numeric values, valid quote ordering, tick sequence/time behaviour, bar OHLC constraints and explicit collector boundary/error metadata.
4. **Window continuity:** verified tick/poll boundaries, missing sequence ranges, clock coverage, quote-age intervals, expected market-open intervals and source-set identity.
5. **Metric-specific eligibility:** each calculation declares which source families, record states, continuity guarantees and minimum coverage it requires.

A file may be structurally readable while its observations are not eligible for a continuity-sensitive metric. An UNVERIFIED batch, non-zero CopyTicks error, capped/stalled cursor, sequence gap or backwards timestamp must remain in raw evidence and be reflected in quality findings. Such rows are not silently promoted to a verified continuous tick stream. The observed CopyTicks API error 4403 and UNVERIFIED_PAUSED batch in the current LIVE archive are explicit degraded intervals, not values to interpolate across.

Missing observations must not be synthesized. A quiet market, a closed session, a stale quote, a collector outage and an unverified poll are different states. Session API rows are retained verbatim; zero/zero intervals are not assigned guessed open/closed semantics. Missing bar intervals count as gaps only after the expected trading interval is established from validated schedule and observed market behaviour.

### Metric semantics and acceptance

- **Tick frequency:** count eligible quote/tick occurrences per measured elapsed interval. Report the included flags, interval boundaries, excluded/degraded duration and coverage denominator. Never call every MqlTick a trade.
- **Spread:** calculate only from finite, positive, non-crossed Bid/Ask observations. Report price units and points separately, plus distribution/percentiles and sample count. Do not use one snapshot to set universal thresholds.
- **Quote gaps:** report inter-observation intervals, stale age and poll-call gaps separately. Do not label a long interval as missing market data without session/collector evidence.
- **Volatility:** version the return/range formula, sampling frequency, window, units and eligible input set. Tick-derived and bar-derived estimates remain distinct; do not splice them into one series without a documented method.
- **Sessions:** retain raw broker schedule and observed quote activity. Convert to local/UTC buckets only with verified clock mapping; otherwise report broker-server-time buckets and mark timezone uncertainty.
- **Bar integrity:** validate finite OHLC values, low <= min(open, close), high >= max(open, close), low <= high, completion state, timeframe alignment, duplicate sightings and conflicting values. Missing intervals are assessed against verified expected trading windows, not a continuous 24-hour assumption.
- **Clock consistency:** compare raw calculated-server, last-quote, GMT and local observations; report offset distribution, drift, discontinuity and confidence. The earlier observed UTC+2 offset is a point-in-time observation, not a permanent conversion rule.

Every metric/report row must carry its formula ID/version, units, window, source-set fingerprint, source occurrence references, capture/calculation time, coverage denominator and quality status. Unknown/ineligible results are explicit null/status records, never plausible zeros.

### Existing implementation audit and blockers

The repository currently contains raw archive/catalogue, ingestion, snapshot publication/reconciliation, source-admission and catalogue-snapshot modules, a benchmark harness, MQL5 collector/exporter sources, one market-state JSON schema and tests for those boundaries. It does **not** yet contain a normalized DuckDB fact loader or the analytical toolkit listed above.

The current catalogue_snapshot.py adapter is specifically tick-source-oriented (ticks_XAUUSD_*.csv, tick headers and the hfm-mt5-ticks-v1 namespace). It is not yet a complete admission/verification adapter for bars, quote snapshots, poll metrics, clock samples, sessions, symbol specifications, events or published JSON snapshots. Extend with explicit typed source-family contracts; do not disguise this as one permissive generic CSV loader.

Latest host evidence recorded for the actual scoped LIVE archive:
- two runs under LIVE / HFMarketsKE-Live2;
- 271 immutable gzip objects, 266 source-path heads and 271 source-file observations;
- 12 ingestion issues and five run-quality issues;
- SQLite integrity_check=ok, zero foreign-key violations and zero recorded archive-integrity findings;
- five changed bar-file revisions classified APPEND_ONLY in the read-only source comparison;
- CopyTicks API error 4403 / PARTIAL_API_ERROR_PAUSED, plus an UNVERIFIED_PAUSED batch;
- the latest ingestion command exited non-zero after partial per-run commits.

This does not establish that every gzip object has now passed a full hash/size verification against the catalogue, that the ten published snapshots are fully reconciled, or that the normalized store is ready. The latest malformed-row fail-closed code is committed but still awaits pinned-host tests: 45 archive-catalogue tests, 25 ingestor tests and 218 total research tests are expected. Preserve the current archive and database; do not delete/recreate them or perform another ingestion retry before that acceptance.

### Architecture challenge

- **What breaks:** using the current observed head as admission; treating structural CSV validity as analytical continuity; assuming timestamps uniquely identify ticks; collapsing repeated observations; mapping server time with a fixed offset; counting closed-session quiet as missing data; trusting the latest forming bar; and letting malformed records shift columns into plausible numeric facts.
- **What is overkill:** a streaming cluster, Kafka, Redis, a second catalogue, a permanent Parquet mirror, a vector database, dashboards, paid market/news services or LLM inference over every tick.
- **What was missing:** typed admission for every source family, a proved logical-record identity contract, metric-specific coverage/eligibility, separate poll-versus-market gap semantics, and a reproducible quality report tied to exact source revisions.

### Delivery order

1. Complete the pending host test acceptance for the malformed-row projection hardening. Do not retry ingestion before it passes.
2. Run one bounded read-only archive verification/reconciliation against the existing 271 objects and SQLite catalogue; report exact verified, missing, corrupt and unregistered counts. Separately audit the ten published LIVE snapshots against the existing catalogue. No --apply unless a complete report is reviewed.
3. **Completed in §17.21:** close the CSV logical-record/source-occurrence contract with BOM, line endings, blank records, quoting, malformed widths and final-newline fixtures. Native DuckDB ordinality is NO-GO; use the strict Python logical-record parser.
4. Specify and test typed source-family adapters for ticks, poll metrics, quotes, clocks, bars, forming bars, sessions, symbols, events and published snapshots.
5. Finalize the DuckDB typed schema, fact-writer transaction, source epoch/checkpoint and crash-recovery contract. Only then create research.duckdb.
6. Build pure, deterministic quality and measurement functions with synthetic fixtures, then connect them to admitted normalized views. No LIVE result is published until its exact input window passes the relevant quality gate.
7. Produce reproducible descriptive reports and frozen datasets. Only after sufficient validated observations exist should market-regime/predictive research begin.

No code, collector/runtime change, trading capability, strategy, ML training or AI decision runner is authorized by this design section.


## 17.16. LIVE raw archive verification and catalogue metadata gap (2026-11-17)

This section supersedes the earlier statements in §17.14 that full archive verification and real snapshot catalogue reconciliation were still open.

### Operator-verified evidence

At repository HEAD `2d3885267b69a2b485c69abc539db3180c9f67e8`, the operator ran a read-only inventory against the existing archive and SQLite catalogue:

- 2 scoped runs: LIVE / HFMarketsKE-Live2.
- 271 catalogued source objects; all 271 gzip objects were read to EOF and their decompressed byte counts and SHA-256 hashes matched the catalogue.
- All 271 objects parsed as UTF-8-SIG CSV; all catalogue record counts matched parsed logical data-record counts.
- 379,521 logical data records in total: 285,797 tick rows, 85,777 poll-metric rows, 7,656 bar rows and 291 supporting records (events, manifests, sessions, symbol specifications, clocks, forming bars and quote snapshots).
- No empty CSV records, one width-anomalous row, and no archive or CSV parse failures.
- SQLite `integrity_check=ok`; zero foreign-key violations.
- The single width anomaly is the previously identified STOPPED-run `events.csv` record 4: 16 fields against a 15-field header. Raw bytes and occurrence evidence remain preserved.
- A separate read-only snapshot reconciliation on the same archive/catalogue state reported all 10 published LIVE JSON snapshots as CATALOGUED_AND_VERIFIED, with zero missing catalogue rows, missing archives, recoverable gzip orphans or unidentifiable gzip orphans.

The archive-object integrity gate and the ten-snapshot catalogue reconciliation are therefore closed for the observed state. This does not establish that every parsed market record is semantically valid or eligible for a continuous market-data metric.

### Header-fingerprint result is a metadata omission, not 271 schema failures

The inventory reported 271 header-fingerprint comparisons as false. Source inspection explains this result: `archive_catalogue.py` defines `header_fingerprint()` and `commit_source_observation()` accepts `header_fp`, but neither source-object registration call in `ingest.py::process_run()` supplies that argument. The inventory therefore compared a correctly computed CSV-header hash with an unpopulated catalogue field. This is not evidence of 271 malformed or mismatched CSV headers.

The operator's read-only SQL count confirmed `source_objects.header_fingerprint`: **271 NULL, 0 non-NULL**. This is a persisted metadata omission, not evidence of 271 header/schema mismatches. The repair must handle both new observations and already-catalogued UNCHANGED objects: `commit_source_observation()` currently returns early for UNCHANGED, so merely adding `header_fp` to the two existing call sites will not backfill existing rows. Backfill only missing metadata derived from the exact hash-verified immutable object; do not overwrite a non-NULL conflicting value silently and do not rewrite gzip bytes.

### Quality and admission boundary

The earlier 12 `ingest_issues` and five `run_quality_issues` remain quality findings, not 17 independent defects. The distinct issues include the malformed event occurrence, CopyTicks error 4403 with a degraded/paused poll in the STOPPED run, and an UNVERIFIED batch/poll pause in the RUNNING run. Preserve all source records. Affected intervals must remain distinguishable from verified continuous coverage.

The inventory verifies gzip integrity, CSV readability, row counts and broad field shapes. It does not run every family-specific semantic validator, prove source-record ordinals against all CSV edge cases, close the collector/exporter coexistence gate, or admit records into DuckDB. The observed tick and bar rows are not yet normalized research facts.

### Next work order

1. Record and test the confirmed 271-NULL/0-populated header-fingerprint metadata defect; implement safe NULL-only backfill from verified immutable objects.
2. Complete the shared MQL5 CSV serializer design and isolated round-trip acceptance harness before any collector integration.
3. Obtain exact-HEAD pinned-host acceptance of the final malformed-row fail-closed changes.
4. Build the source-family admission matrix from concise summaries and preserve the two exact degraded tick windows; do not repeat the 271-object verbose inventory.
5. Prove logical CSV record numbering and DuckDB gzip/ordinality cost before selecting the append strategy.
6. Only after those gates, implement typed source-family adapters and the transactional DuckDB fact writer. Production `research.duckdb` remains uncreated.

The active research source is exclusively HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No other instrument or environment dataset may be used for engineering, testing, analysis, comparison or baseline coverage in this workstream. Synthetic fixtures are software tests only. Historical symbol references elsewhere in this document are retained as audit context and do not grant source eligibility. Do not modify or restart the active MT5 collector/runtime, and do not add a trading command path.

## 17.17 LIVE tick-quality findings and collector CSV serialization defect (2026-11-17)

This section supersedes the generic quality summary in §17.16 with the operator's focused, read-only investigation. It does not authorize collector modification or normalized fact loading.

#### Tick-source admission preflight

Against host code checkout `2d3885267b69a2b485c69abc539db3180c9f67e8`, the read-only tick-path preflight evaluated 14 current LIVE XAUUSD tick-file heads:

- 14/14 immutable source objects verified; 14/14 path decisions were `BASELINE`.
- 285,797 complete tick records were structurally parsed across those paths.
- There were zero preflight exceptions.
- Each path had one `FIRST_SEEN` observation in the current source history.

These are path-level structural baseline candidates only. The command did not call `apply_snapshot()`, write facts, create a DuckDB checkpoint or admit any market observations into a normalized research store. The 14 paths are separate source files; passing each path does not establish cross-file market coverage by itself.

A separate read-only sequence audit found:
- STOPPED run `20261116_125446_93500228`: 4,438 rows, sequence 1–4,438, no missing or duplicate sequence values.
- RUNNING run `20261116_125554_93567973`: 281,359 rows, sequence 1–281,359, no missing or duplicate sequence values.

Contiguous persisted sequence numbers prove only that the archived sequence labels have no internal gaps or duplicates. They do not prove that CopyTicks returned every market tick.

#### Exact degraded tick windows

**STOPPED run — initial batch 1**

- The poll requested 20,000 ticks and returned/persisted 4,438; `batch_fresh_count=4438`, `batch_returned_count=4438`, `batch_capped=false`.
- `copy_error=4403`, mapped by the MQL5 reference to `ERR_HISTORY_TIMEOUT` (exceeded history request timeout). The poll outcome was `PARTIAL_API_ERROR_PAUSED`.
- The collector wrote `COPY_TICKS_PARTIAL_ERROR` and `TICK_CURSOR_PAUSED_COPY_ERROR`, retaining the rows but refusing to advance the cursor.
- The returned timestamps span 2026-11-13 23:45:00 through 23:59:59 in broker-server time, while the poll was recorded on 2026-11-16. This is an initial historical window, not proof of a complete 16 November live stream.
- All 4,438 returned rows are preserved. Their count matching the batch's reported fresh count does not establish completeness because the API also reported the history timeout.

**RUNNING run — batch 85775 / poll 85776**

- The prior verified cursor was `time_msc=1794873072838`, with one occurrence expected at that millisecond.
- Polls 85765–85774 repeatedly returned that one overlap occurrence and persisted zero new rows. Poll 85775 returned zero ticks without an API error.
- Poll 85776 requested from the same cursor and returned two later ticks, at `1794873076698` and `1794873077802`, without returning the expected prior occurrence.
- The collector recorded `CURSOR_OVERLAP_MISMATCH: expected_old_occurrences=1 observed=0`, followed by `TICK_INTERVAL_QUALITY_DEGRADED` and `TICK_CURSOR_PAUSED_UNVERIFIED`.
- Both later rows were persisted: 2 returned, 2 fresh, 2 persisted; sequences 281358–281359. Their batch remains `UNVERIFIED`.

The second incident proves a cursor-boundary response inconsistency in the captured history. Current evidence does not distinguish a transient terminal/history response from a collector cursor/overlap logic defect. The collector's pause was the correct fail-closed action. Neither incident justifies deleting its run or raw rows; both intervals must remain ineligible for metrics requiring verified continuous tick coverage.

#### Confirmed collector CSV serialization defect

The only width-anomalous row in the 271-object archive is STOPPED-run `events.csv` record 4. The header has 15 fields; this record has 16. Raw-record inspection and source inspection identify the exact cause:

- `OpenAppendCsv()` opens `FILE_CSV` with comma delimiter.
- `AppendEventRow()` passes the free-text `detail` directly to `FileWrite()`.
- The detail `Rows were preserved, but CopyTicks reported an error; continuity is unproven so cursor will not advance` contains a comma.
- The resulting CSV row does not quote/escape that comma. It splits the detail into two cells and shifts the subsequent run ID, batch sequence and interval values one column to the right.

The MQL5 `FileWrite` reference documents automatic delimiter insertion and a line terminator, but exposes no field-quoting/escaping parameter. The archived 16-cell row is direct evidence of the current writer's behaviour. `FileWriteString()` is not a byte-exact alternative for multiline values because its text-mode contract inserts CR before a bare LF. This is a serialization defect, not a malformed batch identifier or an archive-gzip corruption. The ingestion hardening correctly treats the over-wide row as malformed and projects all optional event numeric fields as SQL NULL; its original bytes remain immutable.

The source audit must cover every `FileWrite()` call that accepts dynamic strings, not only `events.csv`. Known review targets include `AppendEventRow()`, `AppendManifest()` and `WriteSymbolSpecification()` (reason, description and path fields). Static enums/timestamps and numeric-only fields still need schema/field-count regression coverage.

#### Approved serializer design before collector integration

Use one small shared MQL5 CSV writer, not one-off comma replacement at individual call sites:

1. Convert each typed field to its existing canonical text representation before encoding. Preserve current integer, boolean, timestamp, price precision, empty-value and UTF-8 semantics.
2. Encode a field using comma-delimited CSV rules: quote fields containing a comma, double quote, CR or LF; double each embedded quote inside a quoted field. Preserve the field's actual content after parsing.
3. Join encoded fields with commas and terminate each record with explicit CRLF.
4. Convert the complete serialized record to a UTF-8 `uchar[]` using `StringToCharArray(..., CP_UTF8)`, excluding only the terminating NUL, then write those bytes through a `FILE_BIN` handle using `FileWriteArray()`. This avoids implicit delimiters and text-mode newline normalization. Do not use `FileWriteString()` for this contract: MQL5 adds CR before bare LF in text mode, which would mutate embedded field content.
5. Centralize header and data-row writes so every CSV file uses the same escaping and record-termination contract. Preserve append-only output; never rewrite an existing source file to repair old rows.

#### Offline acceptance gate

Before wiring the shared writer into the active collector:

- Add a test-only MQL5 Service harness (`#property service`) that calls the exact shared serializer used by production code and writes only to disposable local terminal files.
- Run it in an isolated portable MT5 terminal with no account, chart, collector or live Common Files requirement. Start the test instance from Navigator → Services; do not restore broker configuration or depend on a saved chart profile.
- Include empty/plain fields, commas, quotes, CR, LF, CRLF, UTF-8 non-ASCII, numeric-looking strings with leading zeros, and mixed special characters. Test header and data rows, exact field counts and multiple records.
- Parse the produced bytes with Python's standard-library `csv.reader` using UTF-8 and `newline=""`; assert every field round-trips exactly, every logical row has the expected width, and no extra records or shifted columns appear.
- Audit every collector CSV writer call site and add representative dynamic-string round trips for each affected schema.
- Compile the actual MQL5 harness and capture its terminal output. A Python reimplementation of the encoder alone is not acceptance of the MQL5 implementation.
- Compare 20,000 tick-shaped rows written through the binary serializer with the same values written through the existing `FileWrite()` path. Record elapsed microseconds and output bytes; review measured overhead rather than inventing a performance threshold before the host measurement.

The historical malformed event object remains immutable and quarantined. No in-place archive rewrite, source re-ingestion, collector recompilation, terminal restart or live-path mutation is part of this gate.

#### Plan challenge and order

- **What breaks:** fixing only this one detail string; replacing commas with semicolons (lossy); encoding quotes but not line breaks; changing numeric/timestamp rendering accidentally; retaining `FILE_CSV` automatic delimiters while also joining fields manually; or using the live collector as the test harness.
- **What is overkill:** a third-party CSV library, a separate ingestion/production service, a second archive, or redesigning all source storage. The test-only MQL5 Service is only a chart-independent harness runner; it adds no production service architecture.
- **What was missing:** a single tested CSV writer contract shared by every collector output file, plus independent verification by the actual downstream CSV parser.

The shared helper, script harness, chart-independent Service harness and Python verifier are present under `research/tools/mt5/`. Both MQL5 programs compiled with 0 errors and 0 warnings. The Service ran in the isolated portable terminal and the Python verifier passed the actual output: 10/10 fixture records, 20,001/20,001 records for each benchmark output, all 25 benchmark columns, exact parsed values, UTF-8/CRLF and no NUL. Binary and legacy outputs were each 4,809,281 bytes. Two runs measured the binary helper at 78,000/78,734 μs and legacy `FileWrite()` at 40,029/40,834 μs, about 1.94× slower (37.9 ms extra per 20,000 rows on average). See the actual runtime acceptance record below for limits and operator notes. The tests remain test-only and are not integrated into `JollaGoldReadOnlyCollector.mq5`. The production writer audit is recorded below, and the separate ten-schema FILE_COMMON append regression has since passed. The tests remain test-only and are not integrated into `JollaGoldReadOnlyCollector.mq5`. Production collector migration remains pending; the active collector/runtime remains untouched and production `research.duckdb` remains uncreated.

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

#### Collector CSV binary migration: engineering gates accepted; collector runtime deliberately not run (2026-11-17)

The repository migration on `work/xauusd-snapshot-exporter-20261116` converts all 21 former `FileWrite()` callsites (10 headers and 11 data rows across ten CSV families) in `JollaGoldReadOnlyCollector.mq5` to the shared `JollaCsvWriter.mqh`. Append handles use binary `FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ`; EOF seek failure closes and rejects the handle. `JollaCsvLongText()` and `JollaCsvBoolText()` preserve signed decimal integers and lowercase boolean spellings. Existing server-time, price/volume, time-of-day and enum formatting remains unchanged. Tick chunk transitions, batch flush/close, forming-bar handle lifetime, completed-bar flush/close and the `BAR_UPDATE` diagnostic are preserved.

**Accepted evidence (2026-11-17):**
- Typed schema acceptance: the corrected test Service reached `CSV_TYPED_STATUS=WRITE_PASS`; the independent verifier passed the exact 26-file inventory, all ten byte-identical legacy/binary schema pairs, three special-field fixtures, empty/BOM-only/legacy-prefix append cases and NUL rejection. Result: `CSV_TYPED_VERIFY=PASS schemas=10 parity_pairs=10 special_files=3 logical_records=55 bytes=10331`; exact cleanup passed for all 26 files and the empty test directory.
- Static production contract: ten exact headers, eleven complete data-row assignment sets, 21 shared-writer calls, zero legacy `FileWrite()` calls, binary/common/shared-read append flags, checked EOF seek and tick/forming-bar lifecycle checks all passed.
- Isolated MetaEditor compile: `Result: 0 errors, 0 warnings`; fresh EX5 generated and installed only at `~/.cache/mt5-csv-serializer-test-20261117/terminal/MQL5/Experts/JollaCsvMigrationAcceptance/JollaGoldReadOnlyCollector.ex5`. SHA-256: `fc81a8d85ed66e36471a69e0bacf1a45a0ffd1cfd538246ca29d27ce9d673e82`. Wine returned exit code 1, but the explicit MetaEditor result and matching source/destination artifact hashes establish compile and copy success.

**Runtime boundary:** the production collector was not attached or launched. Its `OpenAppendCsv()` uses `FILE_COMMON`, which MetaQuotes defines as the Common\Files directory shared by all client terminals on the computer ([MQL5 file flags](https://www.mql5.com/en/docs/constants/io_constants/fileflags)). The isolated terminal therefore isolates the EX5 installation, not its Common Files output. The collector's current root is `JollaResearch\HFM\<account-mode>\<server>\<run-id>`; attaching it to an HFM LIVE session could create another LIVE run in the shared data area. Do not treat the test terminal as a private output sandbox.

The CSV writer, typed conversion, production static-contract and collector compile gates are accepted. End-to-end collector runtime behavior is **not** claimed as tested. Any later runtime test must be explicitly scoped to an engineering-only HFM DEMO run or use a separately verified output-isolation design. No active collector attachment, restart, configuration change or LIVE output write was made for this migration.

## 17.18 Source-object header fingerprint repair (2026-11-17)

The LIVE archive catalogue contains 271 source objects whose header_fingerprint values were left NULL because both process_run() calls to commit_source_observation() omitted its existing header_fp parameter. The ingestor's UNCHANGED path also skips registration, and commit_source_observation() previously returned before any metadata reconciliation for UNCHANGED objects. The column and canonical header_fingerprint(headers) function already exist; no schema migration is needed.

**Required repair:** derive each fingerprint from the exact immutable gzip object after safe-path resolution, full gzip read/CRC validation, decompressed size verification and SHA-256 verification. Decode CSV bytes as strict UTF-8 with optional UTF-8 BOM and parse the first logical CSV record as the header. Never derive a historical repair from the mutable Common Files source tree. Populate only NULL values with a conditional update; equal non-NULL values are no-ops; any conflicting non-NULL value is a hard failure and must never be overwritten.

The ingestion path must persist header fingerprints for new source objects, append-only revisions and pre-existing chunk recovery. For unchanged observations, it must verify the referenced archive and perform NULL-only metadata reconciliation without inserting a new source observation or advancing the path-head generation. INSERT OR IGNORE must not be mistaken for metadata update semantics.

A dedicated CLI, research/tools/xauusd_market_data/backfill_header_fingerprints.py, operates on an existing catalogue and archive. It requires explicit account-mode/server scope; default mode is read-only dry-run. --apply first validates every selected object, then opens one immediate SQLite transaction, rechecks object identity/metadata and conditionally fills NULLs. Any missing/corrupt/path-escaping gzip, size/hash mismatch, unsupported content type, invalid UTF-8/header or pre-existing fingerprint conflict blocks the whole apply transaction. It must not create a database, rewrite archive bytes, update source observations/heads, or alter snapshots. A verification-only mode recomputes every scoped fingerprint and requires all stored values to match.

**Tests:** new/append/recovery/unchanged ingestion; NULL-only update; equal-value idempotence; conflict refusal; missing/corrupt/path-escape/size/hash/encoding/header failures; exact scope; dry-run no-write; atomic rollback; concurrent metadata change; repeated apply and independent verify.

**Challenge:** updating only the two ingestion callsites would leave all existing NULL objects unchanged; updating the rows from current Common Files would not prove those headers describe the immutable archived bytes; a blanket UPDATE would erase conflicting evidence; opening the catalogue through migration-capable connect_catalogue() could create or mutate a database during dry-run. The repair therefore uses a separate read-only preflight and explicit transactional apply against the existing catalogue. No new table, schema migration, source rewrite or archive rebuild is justified.

**Acceptance:** pinned-host focused and full research suites pass; dry-run enumerates the exact HFM LIVE / HFMarketsKE-Live2 scope and reports candidate/conflict counts without catalogue changes; explicit apply updates only verified NULLs; independent verification recomputes every scoped fingerprint and confirms no NULL or mismatch. The current MT5 collector/runtime and source Common Files remain untouched. Production research.duckdb and normalized facts remain blocked by their separate admission gates.

#### Implementation staged for host acceptance (2026-11-17)

Implemented in the feature branch: verified immutable-archive header extraction; source-object identity checks; NULL-only fingerprint persistence including unchanged observations; ingestion wiring for new objects, append-only revisions and existing-chunk recovery; and the scoped backfill CLI. The CLI defaults to read-only dry-run, supports explicit --apply and --verify-only, validates the full selected scope before a transactional apply, revalidates inside the transaction, and performs a fresh post-apply read-only recomputation. New tests cover these paths and failure cases. **Code review complete; pinned-host focused and full research test execution pending.** No real catalogue write has been run.


## 17.19 Header-fingerprint repair applied and independently verified (2026-11-17)

This update supersedes the pending-acceptance and pending-repair wording in §17.18. It does not replace the long-term product requirements or authorize normalized fact loading, Qwen inference, collector runtime changes or broker execution.

### Exact code and host acceptance

The implementation code was tested at feature-branch commit `83104134d4494dddd2afd34b0a06c6fa2190c260` on the pinned host (Python 3.14.4 / DuckDB 2.0.0). The operator reported:

- Collector source-contract tests: **6/6 passed**.
- Header-fingerprint backfill tests: **13/13 passed**.
- Complete research test suite: **237/237 passed**.
- Final Git worktree: clean.

The run emitted non-failing `ResourceWarning` diagnostics from existing test fixtures/database cleanup. They did not change the test exit result. The full suite's expected malformed-UTF-8 fixture logged its deliberate error case; the test itself passed.

### Real LIVE catalogue repair

The exact scope was LIVE / HFMarketsKE-Live2. The final read-only preflight reported:

```text
HEADER_FP_INVENTORY=objects=271 verified=271 errors=0 missing=271 matching=0
HEADER_FP_DRY_RUN=PASS would_update=271 catalogue_unchanged=true
```

A SQLite online backup was created before applying the change:

`$HOME/jolla-market-research/backups/index.sqlite3.before-header-fingerprint-backfill-20261117T165047Z.sqlite3`

The backup passed `PRAGMA integrity_check` and its source-object count/null-fingerprint count matched the live catalogue: 271 / 271.

The explicit transaction updated only NULL `source_objects.header_fingerprint` values:

```text
HEADER_FP_APPLY=PASS updated=271 already_correct=0
HEADER_FP_POST_VERIFY=PASS objects=271 all_fingerprints_recomputed=true
HEADER_FP_VERIFY=PASS objects=271 all_fingerprints_recomputed=true
```

The separate read-only verification independently decompressed and recomputed all 271 headers. Final state: 271/271 populated and correct; zero missing; zero conflicts; zero archive-verification errors. The host worktree remained clean.

### Scope and safety boundary

Only the missing header-fingerprint metadata in the existing SQLite raw-archive catalogue was repaired. The utility did not rewrite original CSV files or gzip objects, modify source observations/path heads/chunks, touch published snapshots or MT5 Common Files, or launch/reconfigure the active collector. No production `research.duckdb`, normalized facts, Qwen runner or broker-command path was created.

The existing quality exceptions remain part of the evidence: the STOPPED-run CopyTicks error 4403 interval and the RUNNING-run UNVERIFIED cursor-boundary interval are not continuous verified coverage. The malformed historical event row remains preserved and structurally classified; this metadata repair did not rewrite it.

### Next engineering gate

The strict canonical Python logical-CSV reader and the exact eight-file pinned source fixture audit are accepted. The DuckDB 2.0.0 native gzip `read_csv ... WITH ORDINALITY` gate is now closed by §17.21: native ordinality is NO-GO because blank records shift identity and serial malformed-quote handling is not reliably strict. The pinned-host synthetic benchmark gives a 3.592350-second strict Python plus bounded Appender baseline; it does not qualify production-normalizer throughput.

Next, complete explicit typed validators/adapters for each source family and the reviewed transactional tick fact writer, including failure, replay and recovery tests. Production `research.duckdb` remains uncreated until those gates pass. The active source is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only. No alternate-instrument engineering/test role is authorized. No active collector/runtime mutation, strategy change, AI decision runner or trading authority is authorized by this update.


## 17.20 HFM LIVE XAUUSD market-data engineering and research roadmap (2026-11-18)

This milestone preserves the long-term local-first AI-trader product while defining the evidence pipeline that must precede market intelligence. Collection, archive/data engineering, descriptive analysis and later model research are separate responsibilities. This workstream uses only **HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD**.

### 17.20.1 Product purpose and source boundary

Build a reproducible, read-only research pipeline that answers what the HFM LIVE XAUUSD collector recorded, whether those observations are trustworthy and sufficiently complete for a particular measurement, and what descriptive statistics can be derived without inventing missing market activity.

No other instrument or environment dataset is authorized for this workstream. Do not use another symbol as a development dataset, testing corpus, analysis baseline, comparison series or substitute for missing HFM LIVE history. Synthetic fixtures are allowed only for deterministic software tests and failure injection. They are not market observations and never enter research coverage denominators.

### 17.20.2 Accepted HFM LIVE evidence and limits

The archive evidence recorded in §§17.15–17.19 includes:

- A read-only inventory of 271 catalogue-referenced gzip source objects from two HFM LIVE runs. All 271 objects were read through EOF/CRC, matched catalogue decompressed byte counts and SHA-256 values, parsed as UTF-8-SIG CSV, and matched catalogue logical data-record counts.
- 379,521 logical records in the inspected archive snapshot: 285,797 ticks, 85,777 poll-metric rows, 7,656 bar rows and 291 supporting records.
- Ten of ten published LIVE JSON snapshots independently reconciled as CATALOGUED_AND_VERIFIED, with no missing catalogue rows, missing archives or gzip orphans in that observed state.
- All 271 previously missing `source_objects.header_fingerprint` values backfilled from exact verified immutable archive objects and independently recomputed. The metadata-only repair did not rewrite source CSV/gzip bytes or modify the active collector.
- A pre-update SQLite catalogue backup passed integrity and source-object count checks.
- A read-only tick-path preflight evaluated 14 current LIVE XAUUSD tick-file heads: 14/14 immutable source objects verified, 14/14 path-level decisions were BASELINE, 285,797 tick records structurally parsed and zero preflight exceptions. BASELINE is a path-level structural decision, not normalized fact admission.
- The pinned eight-file HFM LIVE fixture audit matched all source hashes and retained 183,273 source records, with 183,272 eligible in that benchmark prefix. The excluded boundary record remains preserved in the raw source.

These are bounded observations of the archived state inspected on 2026-11-17 and the exact pinned fixtures. They do not establish that every later collector output has been re-audited, that all fields are semantically valid, that upstream CopyTicks returned every market tick, or that normalized LIVE facts exist.

### 17.20.3 Initial read-only analysis toolkit

The first tools are:

| Tool | Purpose |
|---|---|
| Tick-frequency analyser | Counts/rates over explicit windows with verified elapsed-time and coverage denominators |
| Spread analyser | Bid/ask validity, spread units, distributions and quantiles |
| Quote-gap analyser | Quote inter-arrival, stale-age, poll gaps and feed-availability coverage |
| Volatility analyser | Versioned price-change, return and range measurements |
| Session analyser | Activity and distributions over verified session boundaries |
| Bar-integrity analyser | Ordering, duplicates, missing expected intervals and OHLC consistency |
| Clock analyser | Raw server/GMT/UTC/Africa-Nairobi observations, offsets, drift and uncertainty |

Every calculation must record formula/version, units, time basis, exact HFM LIVE source revisions, valid/excluded sample counts, degraded intervals and coverage denominator. Example values in older planning material are placeholders, not measurements.

### 17.20.4 Historical data-quality engine

Build quality validation alongside the analysis tools. It must cover strict source parsing and logical record identity; tick ordering, bid/ask validity and duplicate identity; quote/poll cadence and cursor boundaries; candle timestamps, duplicates, closure-aware missing intervals and OHLC consistency; broker-server/UTC/Africa-Nairobi clock evidence; raw-record preservation; archive hashes/CRC; and repeat-ingestion idempotency.

A quality finding remains first-class evidence. Do not synthesize ticks/bars, coerce invalid values to zero, silently normalize uncertain timestamps or remove degraded intervals from downstream coverage denominators. The two identified degraded tick windows and malformed historical event row remain preserved and ineligible for metrics whose contracts require verified continuity or structurally valid fields.

### 17.20.5 Persistence and admission responsibilities

Keep three layers:

1. **Immutable raw archive:** original HFM LIVE collector CSVs and published snapshot JSON, byte-preserved and traceable to fully qualified run/source-object identity.
2. **Normalized research database:** typed HFM LIVE observations, source epochs, occurrence-quality findings, durable quarantine and accepted checkpoints. SQLite `index.sqlite3` remains the raw-source catalogue; DuckDB `research.duckdb` is the selected normalized analytical store but has not been created.
3. **Research datasets:** versioned, reproducible measurements/features derived only from admitted HFM LIVE observations, with source revisions, formulas, units, quality state and coverage denominators.

The existing DuckDB source-admission state machine and tick-specific catalogue snapshot adapter are foundations, not a production fact loader. Facts, occurrence-quality state, admission events and accepted checkpoints must commit in one DuckDB transaction. Production database creation remains blocked until typed source contracts, transactional writer, replay/recovery and multi-run acceptance pass.

### 17.20.6 Collector and operational guardrails

Treat the current HFM LIVE collector as a working upstream component. Do not patch, detach, restart, reconfigure or redeploy it for opportunistic optimization. Investigate slow CopyTicks operations only from HFM LIVE poll-duration, batch-size and cursor evidence belonging to the exact HFM LIVE source. Do not import polling/tick counts or findings from another instrument/environment.

Trace `terminal_trade_allowed=true` to the exact exporter/manifest source and API meaning. Compare it independently with terminal Algo Trading state and account permissions. Do not infer trade permission from a field name. Any future collector source change requires a separately reviewed change and isolated acceptance path.

### 17.20.7 Delivery sequence

| Window (2026) | Deliverable |
|---|---|
| Nov 18–20 | Reconcile product/architecture docs; re-audit the current HFM LIVE archive and provenance read-only; define incomplete-file recovery; continue collection unchanged. |
| Nov 23–27 | If source admission, data quality, time mapping and coverage support it, produce the first HFM LIVE XAUUSD descriptive report. |
| Nov 30–Dec 4 | Add price-action/range measurements, volatility features and transparent regime descriptions with frozen, traceable inputs. |
| Dec 7–11 | Review coverage and stability, validate derived datasets, document uncertainty and identify additional data requirements. |

These are planning targets, not claims that a fixed collection duration guarantees representativeness. Tool development does not wait for four weeks, but a LIVE report remains blocked until its source records meet the relevant admission and metric-quality contracts.

### 17.20.8 Challenge and immediate sequence

The main risks are confusing an archived file with eligible market observations, silently mixing source identities, using physical lines instead of logical CSV records, counting overlapping snapshots twice, treating scheduled closures as feed gaps, applying one fixed UTC offset, holding millions of rows in memory, and collapsing legitimate same-timestamp ticks under a market-field deduplication key.

Keep the design local-first: stream verified source objects, parse strictly, use bounded batches and one serialized DuckDB writer. Do not add a distributed queue or permanent duplicate data lake without measured need.

The immediate sequence is: re-audit the latest HFM LIVE archive read-only; verify run/path/object/row provenance; complete an archive/catalogue restore and immutability drill; specify incomplete-file recovery; complete typed HFM LIVE source-family contracts; implement the reviewed tick-only transactional writer in §17.23 against disposable databases and its acceptance tests; then implement pure analysis functions behind their admission gates. Do not create production `research.duckdb`, change the active collector, train a model or add broker-command authority as part of these steps.

## 17.21 DuckDB gzip/ordinality experiment: native parser NO-GO (2026-11-18)

This is an interim parser decision, not completion of normalized ingestion. The long-term local-first, portfolio-aware AI-trader product and the source/data-quality gates in earlier sections remain unchanged.

### Experiment environment and scope

The isolated harness is research/tools/xauusd_market_data/duckdb_csv_ordinality.py, with regression coverage in tests/test_duckdb_csv_ordinality.py. It compares pinned DuckDB 2.0.0 gzip read_csv WITH ORDINALITY output with the accepted csv_records.read_csv_records logical-record parser. It uses explicit VARCHAR columns, disabled schema autodetection, explicit empty-field handling, and serial and parallel CSV reader modes.

The exact harness and tests were exercised in an isolated scratch runner with DuckDB 2.0.0. Seven focused experiment tests passed there. This was not the user's pinned Ubuntu host and was not the full research suite. No actual HFM LIVE archive object, SQLite catalogue, active collector or production research.duckdb was accessed or modified.

### Semantic findings

The matrix ran 12 fixture classes under both parallel=false and parallel=true (24 cases):

- BOM, LF, CRLF, quoted delimiters, quoted multiline fields, empty fields, terminal newline and no terminal newline matched the canonical parser.
- Short and surplus field-width records were rejected in both modes.
- A physically blank logical record was omitted by DuckDB in both modes. The following row received ordinal 2 instead of canonical ordinal 3. This shifts source identity and is a NO-GO.
- An unterminated quoted field was silently returned as an empty result by parallel=false, without a parser exception. parallel=true rejected it. This mode-dependent behaviour is a NO-GO.
- Additional disposable probes with null_padding=true and store_rejects=true still omitted the blank record.

Result: ORDINALITY_CASES=24, ORDINALITY_NO_GO_CASES=3, DUCKDB_ORDINALITY_PARITY=NO_GO.

### Gzip integrity finding

A disposable gzip fixture had one CRC32 trailer byte changed. Python's gzip reader rejected it when read through EOF. DuckDB 2.0.0's native CSV read returned rows without rejecting the corrupted trailer. Therefore DuckDB's native gzip CSV reader must not replace the existing immutable archive verifier. Full-stream decompression, CRC, decompressed-size and SHA-256 verification remain mandatory before source admission.

### Historical scratch-runner cost comparison

A synthetic 25-column gzip fixture with 183,273 data records and an accepted prefix of 164,945 records was run three times in the scratch runner. The 18,328-row suffix comparisons produced these medians:

| Path | Median seconds |
|---|---:|
| DuckDB native full gzip scan | 0.131610 |
| DuckDB native gzip scan with ordinal filter (scan only) | 0.110109 |
| DuckDB native ordinal filter plus suffix table/checkpoint | 0.261583 |
| Canonical Python strict parser plus bounded DuckDB Appender/store | 1.653053 |

The filtered scan was 0.837 of the full-scan time despite returning only 10% of records. These are historical scratch-runner measurements on different hardware and are superseded for host-cost discussion by the pinned-host results below. They remain a harness sanity check, not a production throughput estimate.

The initial SQL smoke check found matching suffix counts and source-record numbers for the two disposable storage paths. That did not override the semantic NO-GO findings.

### Pinned-host acceptance and cost results (2026-11-18)

The operator ran the experiment on the pinned research host at exact branch HEAD `e1c113ce0a6ba34669bb25925b93f605e4864ea9` with DuckDB `2.0.0`:

- Complete research suite: **264 tests passed** in **20.931 seconds**, exit status 0.
- Ordinality matrix: **24 cases**, **3 documented NO-GO cases**, exit status 3 as expected. Blank logical records were skipped in serial and parallel modes; unterminated-quote handling failed closed only in parallel mode.
- CRC probe: Python gzip rejected the corrupted trailer; DuckDB native CSV read did not.
- Three-repeat synthetic benchmark: exit status 0; 183,273 rows, 164,945-row prefix, 18,328-row suffix, 25 columns and 1,083,634 compressed bytes.

| Path | Pinned-host median |
|---|---:|
| DuckDB native full scan | 0.327590 s |
| DuckDB native ordinal-filter scan | 0.303520 s |
| DuckDB native ordinal-filter plus suffix store | 0.652322 s |
| Strict Python parser plus bounded DuckDB Appender/store | 3.592350 s |

The native filter/full-scan ratio was `0.927`, only about a 7.3% scan-time reduction despite retaining about 10% of rows. The strict Python plus Appender path took about 5.5 times as long as the native filtered-store path on this synthetic fixture. That is a real optimization target, but the native path is semantically invalid and cannot be treated as a valid faster alternative. No performance threshold has yet been established for the complete typed normalizer.

This remains a synthetic 25-column parser-path comparison, not a measurement of the actual HFM LIVE gzip objects or the production normalizer. The experiment used disposable fixtures and temporary databases; it did not read or modify the real HFM LIVE archive, SQLite catalogue, active collector or production `research.duckdb`.

### Interim architecture decision

1. Do not use DuckDB native CSV ordinality as source occurrence identity. The observed blank-record omission makes ordinals diverge from the canonical parser, and parser strictness differed by parallel mode.
2. Keep `csv_records.py` as the source of logical CSV identity. Preserve blank records and malformed rows as explicit outcomes. Normalized facts use the parser's one-based `data_record_ordinal`; legacy SQLite event indexes continue using the header-inclusive `csv_record_number = data_record_ordinal + 1` projection.
3. Keep archive verification separate from parsing/loading. The archive verifier must read gzip through EOF and independently verify CRC, decompressed size and SHA-256 before any normalized facts are eligible.
4. Use strict Python logical-record parsing to assign source identity, then pass verified valid rows to DuckDB through bounded Appender batches. The pinned-host synthetic benchmark measured this path at 3.592350 seconds for 183,273 rows. This establishes a cost baseline, not production throughput acceptance; optimize only while preserving the canonical parser and archive-integrity contract. Do not split compressed CSV by physical newline or invent byte offsets from row ordinality.
5. This is not a rejection of DuckDB as the storage engine. DuckDB remains the selected target for typed facts, transactions, queries and reproducible derived datasets; only the native gzip CSV parser/ordinality shortcut is rejected as the source identity authority.
6. No production database or tick fact writer is authorized by this result. The parser decision and pinned-host synthetic cost measurement are complete. The next gate is a documented and adversarially reviewed tick-only transactional fact-writer design; implementation follows only after its schema, transaction, rollback, replay and recovery contracts are settled.

### Reproduction commands (pinned-host acceptance completed 2026-11-18)

The following commands reproduce the already completed host acceptance. Run the parity command and benchmark as separate commands because the expected NO-GO parity result exits with status 3:

    REPO="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"
    PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
    cd "$REPO"

    PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover \
      -s research/tools/xauusd_market_data/tests -p 'test_*.py' -v

    PYTHONDONTWRITEBYTECODE=1 "$PY" -B \
      research/tools/xauusd_market_data/duckdb_csv_ordinality.py --self-test
    # Exit status 3 is expected while the documented native-reader NO-GO cases reproduce.

    PYTHONDONTWRITEBYTECODE=1 "$PY" -B \
      research/tools/xauusd_market_data/duckdb_csv_ordinality.py \
      --benchmark --benchmark-rows 183273 --prefix-rows 164945 --repetitions 3

The self-test and benchmark create all fixtures, database files and spill paths under temporary directories and remove them at exit. Do not point either command at the HFM LIVE run directory. Do not create research.duckdb.


## 17.22 HFM LIVE raw-data foundation: accepted progress and remaining gates (2026-11-18)

This is the current six-point acceptance ledger. It supersedes earlier roadmap wording that described a separate instrument engineering-data lane. The only permitted market-data source remains HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. Synthetic fixtures are limited to deterministic software tests and failure injection.

### 17.22.1 Complete archive/provenance audit

**Status: Complete for the observed 271-object archive snapshot; current rolling archive re-audit remains required.**

The read-only inventory covered two HFM LIVE runs, 271 catalogue source objects, 271 source-file observations and 266 source-path heads. All 271 catalogued gzip objects were verified, and the separate snapshot reconciliation verified 10/10 published LIVE JSON snapshots. This is a time-bounded audit, not an assertion that every later collector output has been audited. Re-run the inventory against the latest catalogue/archive state before calling the current rolling archive fully reconciled.

### 17.22.2 Hash, size, compression and record-count verification

**Status: Complete for the observed 271-object snapshot.**

Every gzip object was read through EOF so gzip CRC/trailer validation was exercised. Decompressed byte counts and SHA-256 digests matched SQLite metadata; all 271 CSV objects parsed and catalogue logical data-record counts matched. SQLite reported integrity_check=ok and zero foreign-key violations. The separate header-fingerprint repair populated 271/271 previously NULL values and independently recomputed them from the verified archived headers.

This closes byte-integrity and structural record-count verification for that observed set. It does not prove that every field is semantically valid or every tick interval is continuous.

### 17.22.3 Collector-run and source-file traceability

**Status: Partial.**

At file/object level, the catalogue links the inspected source objects and observations to two fully qualified LIVE runs and source-relative paths; each object has archive identity/hash and header metadata. The tick preflight linked 14 exact tick paths to verified objects and path-level BASELINE decisions.

The end-to-end normalized row-lineage contract is designed around source object/hash plus logical `data_record_ordinal`, with `(source_epoch_id, data_record_ordinal)` as the future normalized occurrence key. It has not been exercised through production normalized facts because the fact writer and normalized store do not exist. Before marking traceability complete, prove every admitted row can be followed to its exact run, relative source path, immutable object/hash, schema/header and logical row ordinal, including retained malformed/degraded occurrences.

### 17.22.4 Raw-data immutability and recoverability

**Status: Immutability demonstrated for inspected operations; full recovery not yet proven.**

The archive is designed as immutable content-addressed source data. The header-fingerprint repair changed SQLite metadata only; its acceptance confirms that source CSV/gzip objects, source observations, path heads, chunks and published snapshots were not rewritten. The malformed historical event row and degraded tick evidence remain preserved. A pre-update SQLite catalogue backup passed its integrity/count checks.

That is not a full disaster-recovery test. The docs do not record a restore drill that reconstructs the catalogue and verifies the raw archive in a fresh location from backup. Still required: verify archive objects are never modified in place; back up the catalogue with a consistent manifest; restore catalogue and raw objects into an isolated destination; re-run full hashes/CRC/counts and orphan reconciliation; and prove restored sources can be re-read without the original Common Files directory.

### 17.22.5 Source catalogue and admission workflow

**Status: Partial.**

The SQLite source/run/revision/quality catalogue is populated and the 271-object archive inventory is reconciled for the observed snapshot. The DuckDB source-admission state machine provides path revision, source epoch, quarantine and checkpoint decisions. The current `catalogue_snapshot.py` adapter is tick-specific; the 14 tick-path BASELINE decisions were structural path decisions only. They did not create accepted facts or checkpoints.

Typed source-family contracts/adapters for bars, poll metrics, quote snapshots, clocks, forming bars, sessions/specifications, events/manifests and published JSON snapshots remain incomplete. There is no production `research.duckdb` and no transactional fact writer. Do not call the entire admission workflow complete until each family has strict identity/schema/parser/quality rules and accepted facts, quality occurrences, admission events and checkpoints commit atomically.

### 17.22.6 Recovery after an incomplete collector file/run

**Status: Open; end-to-end recovery acceptance is missing.**

The ingestion history records unstable/skipped source observations, append-only revisions and existing-chunk metadata recovery. That is not proof that a collector run interrupted during a write can be safely finalized and recovered without truncation, duplication or premature admission. The docs do not contain an end-to-end interrupted-file recovery acceptance.

Define and test a fail-closed lifecycle: detect active/unstable files; defer them without publishing a final immutable object or advancing a checkpoint; wait for a verifiable stable state; archive exact bytes and verify EOF/CRC/size/hash; classify append, unchanged, shrink or prefix reversion; retry idempotently; and preserve incomplete tails for later reconciliation. Inject interruption before/after file close, archive publication, catalogue commit and future DuckDB transaction commit. A restarted scan must neither duplicate rows nor skip the final completed suffix.

### Remaining acceptance order

1. Re-run a read-only inventory against the latest HFM LIVE catalogue/archive and reconcile every run, path head, object, snapshot, orphan and unregistered stable source.
2. Prove object-to-run and row-to-object/logical-ordinal provenance, including malformed and degraded records without treating them as valid market facts.
3. Complete an isolated archive/catalogue backup-and-restore drill; verify raw immutability and restored hashes/CRC/counts.
4. Specify and failure-test incomplete/unstable file finalization, retry and recovery.
5. Finish the typed source-family admission matrix and adapters.
6. Adversarially review and implement the narrow tick-only transactional fact writer; only then consider production normalized-store creation.

The known malformed 16-field event occurrence, STOPPED-run CopyTicks error 4403 interval and RUNNING-run UNVERIFIED cursor-boundary interval stay preserved and explicitly degraded. Do not present them as verified continuous market coverage. No collector/runtime modification, active Common Files mutation, production normalized database creation, model training or broker execution is authorized by this documentation update.


## 17.23 Reviewed HFM LIVE tick-only transactional writer design (2026-11-18)

**Status: Design reviewed; implementation and acceptance tests not started.** This section defines the next narrow data-foundation component. It does not change the long-term product definition or authorize any other data source.

### 17.23.1 Scope and authority

The writer handles only HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD tick CSV source paths. It reads only immutable archived gzip objects. It does not read active MT5 Common Files, modify the collector, normalize other source families, create a production database, generate market reports, train a model or issue broker commands.

SQLite index.sqlite3 remains the raw archive catalogue and source-observation authority. DuckDB research.duckdb is the intended normalized analytical and admission store. They are separate database engines and do not share an atomic transaction. SQLite supplies a read-only, consistent source snapshot and immutable-object metadata. DuckDB owns the atomic commit of normalized facts, row-occurrence quality, admission events, source epochs and accepted checkpoints.

The existing source-admission apply_snapshot() transaction and its write_facts callback are retained and strengthened. The callback must receive the resolved source epoch and exact expected ordinal range, and must return a verified write result. A successful callback that writes zero or too few rows must not permit checkpoint advancement.

### 17.23.2 Canonical source identity and accepted-prefix semantics

The normalized occurrence key is exactly (source_epoch_id, data_record_ordinal). The ordinal is one-based and counts logical CSV data records after the header. Physical line start/end remains diagnostic metadata. The legacy csv_record_number equals data_record_ordinal + 1 and is not a normalized key.

A source epoch belongs to one source namespace, fully qualified collector run ID and source-relative tick path. Different hourly paths and different runs have separate epochs. A source reversion or unsafe historical rewrite is quarantined; only explicit reconciliation may select a verified current head as a new epoch. Existing epoch facts remain immutable and queryable.

A checkpoint's record_count is the number of complete logical data records accounted for in the occurrence-quality ledger. Its source hash and original_size identify the entire decompressed immutable CSV object, including a possible incomplete final append tail. These values must never be conflated. The next append starts at the prior complete record_count + 1. If a partial tail later becomes complete, it receives that next ordinal exactly once.

Neither timestamp, price fields, nor tick_sequence is a uniqueness key. Identical-looking ticks and same-millisecond ticks remain separate source occurrences.

### 17.23.3 Tick schema and conversion contract

The v1 input header is the exact ordered 25-column collector contract already emitted by JollaGoldReadOnlyCollector.mq5 and audited by the benchmark. Header additions, removals or reorderings require a separately versioned schema contract; the writer does not guess or silently map a changed header.

| Source fields | Normalized DuckDB type |
|---|---|
| symbol, run_id, clock_quality, boundary_status | VARCHAR |
| tick_time_server, receive_server_time_calculated, last_quote_server_time, receive_gmt_time, receive_local_time | VARCHAR, retained as original clock text |
| batch_sequence, tick_sequence, tick_time_msc_server, calculated_server_minus_gmt_seconds, last_quote_lag_ms, tick_age_calculated_server_ms, flags, volume, copy_error, batch_returned_count, batch_fresh_count | BIGINT |
| bid, ask, last | DECIMAL(18,10), candidate v1 exact price representation |
| volume_real | DECIMAL(18,8), matching the collector's eight-place serialization |
| batch_capped | BOOLEAN |

Python Decimal values are bound to explicitly declared DuckDB DECIMAL columns. The implementation must reject values outside the declared width/scale; it must never round or silently coerce them. Before schema freeze, a read-only audit must prove the actual HFM LIVE values fit those bounds. If they do not, revise the schema before implementation. The benchmark's DOUBLE mapping remains benchmark evidence, not a requirement to use approximate storage in the normalized facts.

All 25 v1 fields are required and non-empty for a complete source row. Zero last, volume and volume_real values are valid observations, not NULL. Integer parsing is exact; numeric values must be finite; booleans accept only the collector's true/false representation. Price invariants include bid > 0 and ask >= bid. last may be zero. Volume values may not be negative. Source timestamp strings are syntax-validated but are not assigned a timezone or converted to UTC. tick_time_msc_server remains the exact integer millisecond field. Any UTC mapping is a later, separately versioned derivation backed by contemporaneous clock evidence.

### 17.23.4 Fact and occurrence-quality accounting

The normalized design has two related tables:

- tick_occurrence_quality: one row for every complete logical source occurrence in the committed range. Its primary key is (source_epoch_id, data_record_ordinal). It stores source_object_id, the full decompressed source SHA-256, quality_status and deterministic issue codes. The source epoch resolves the fully qualified run and source-relative path.
- tick_facts: one typed market observation for every ACCEPTED or DEGRADED occurrence. It uses the same composite primary key and references the corresponding occurrence-quality row. There is no unique market-key constraint on tick_sequence or timestamp.

Quality status is ACCEPTED when the typed row passes the v1 semantic checks and its source boundary metadata is verified. DEGRADED means the tick values are usable but source evidence is degraded, for example an INITIAL_WINDOW or UNVERIFIED boundary, nonzero CopyTicks error, or capped batch. REJECTED means a complete logical CSV occurrence exists but its typed values or hard semantic checks make it unusable as a market fact. A REJECTED occurrence is still accounted for in tick_occurrence_quality, with no tick_facts row. Quality codes explain the decision. Downstream coverage must distinguish accepted, degraded and rejected occurrences.

Malformed gzip, bad CRC, invalid UTF-8, header/schema mismatch, malformed CSV quoting, blank logical records and short/surplus row shapes are source/path integrity failures. They do not advance the checkpoint. An incomplete final append tail is deferred and is not an occurrence until it becomes a complete logical record. The raw immutable source remains the evidence in every case.

### 17.23.5 Atomic callback and transaction boundary

The strengthened writer callback receives a FactWriteContext containing the source path key, admission action, source_epoch_id, current source-object ID/hash/size/header fingerprint, verified archive locator, prior accepted complete-record count, and expected inclusive ordinal range. BASELINE and reconciliation start at ordinal 1. APPEND starts at prior checkpoint record_count + 1.

It returns a FactWriteResult containing the same epoch/object identity, decompressed byte count and SHA-256 observed during the writing pass, header fingerprint, complete-record count, committed-range bounds, and counts for quality occurrences and ACCEPTED/DEGRADED/REJECTED outcomes. The callback must prove a contiguous, gap-free ordinal range. The caller validates the result against the context and snapshot. A zero-row, short, duplicate, out-of-range or mismatched result aborts admission.

For one source-path admission, the single DuckDB transaction contains all tick_facts rows, tick_occurrence_quality rows, the source_admission_events record, source_path_checkpoints update/insert, source_path_control update and any epoch transition. A failed parse, conversion, Appender flush, count check, provenance check or transaction statement rolls the whole transaction back. SQLite is not part of that transaction.

The writer reopens the immutable archive object through the safe archive-path resolver and verifies the same stream it parses: strict Python logical CSV identity, exact schema, full decompressed byte count, full decompressed SHA-256 and gzip EOF/CRC. This second verification protects the writing pass against a changed or replaced archive after the earlier catalogue snapshot. Any mismatch aborts the DuckDB transaction.

### 17.23.6 Bounded Appender and serialized writer

Use the strict csv_records.py reader; native DuckDB CSV parsing and WITH ORDINALITY remain NO-GO for identity and integrity. Scan the current full object so ordinals and the complete source digest are verified. For APPEND, re-parse the accepted prefix to preserve ordinal positions, but write only ordinals after the accepted complete-record checkpoint.

Use DuckDB Python Appender on the same connection and transaction for tick_occurrence_quality and tick_facts. Flush at most 4,096 logical occurrences per batch initially; keep only the current batch in memory. A flush writes buffered rows into the connection's transaction. It does not commit the transaction. Close/flush both Appenders and validate the final digest and accounting before COMMIT. The 4,096 cap is an initial bounded setting, not a production throughput claim.

The MVP uses one serialized writer worker and one process-level lock for the local DuckDB file. Same-process analysis may use read-only connections; external read-only processes may open the database only after the read-write writer process closes it. Do not assume native cross-process readers can coexist with a separate read-write process. Do not add concurrent writer processes, Quack, distributed queues or a second analytical database for this workload. DuckDB 2.0 supports concurrent writer threads within one process and provides Quack for multi-process access, but those capabilities are not required by this single-local-writer design. See the official DuckDB [Appender](https://duckdb.org/docs/current/data/appender), [transaction](https://duckdb.org/docs/current/sql/statements/transactions), [concurrency](https://duckdb.org/docs/current/connect/concurrency) and [Python conversion](https://duckdb.org/docs/current/clients/python/conversion) documentation.

### 17.23.7 Replay, crash and revision behavior

- Baseline: account for complete ordinals 1..N in a new epoch.
- Append: require exact byte-for-byte equality with the accepted source-object prefix; account only for prior_complete_count+1..N.
- Unchanged replay: exact source identity and prefix verification returns NOOP without invoking the writer.
- Incomplete tail: no complete new occurrence means DEFER and no checkpoint movement. If complete new rows precede an incomplete tail, only those complete rows are accounted for; the checkpoint retains the full current object hash/size and complete-record count.
- Callback or process failure before COMMIT: facts, quality rows, admission event and checkpoint remain uncommitted and must disappear after restart recovery.
- Commit succeeds but the process dies before acknowledging: the retry sees the already accepted head and returns NOOP; it must not duplicate rows.
- Prefix change, shrink, A→B→A reversion or missing history: quarantine; no fact overwrite. Explicit operator reconciliation creates a new epoch and retains old-epoch facts.
- Two paths with the same tick_sequence, or two records with the same timestamp and market values, remain separate because their source occurrence keys differ.

### 17.23.8 Required acceptance before production consideration

The disposable DuckDB acceptance suite must prove:

1. Exact 25-column header/order, required fields, Decimal bounds/scale, zero preservation, time-string preservation, and rejection of NaN/Infinity, invalid booleans and invalid integer/price values.
2. Baseline and APPEND fact/quality counts exactly cover their expected ordinal ranges, including duplicate-looking ticks and repeated timestamps.
3. The callback cannot advance a checkpoint after zero, short, duplicate, gapped or mismatched occurrence writes.
4. An injected failure after one or more Appender flushes rolls back facts, quality rows, admission event, epoch/control state and checkpoint.
5. A child process killed after flush but before COMMIT leaves no partial accepted state; a restart can replay the source once.
6. A child process killed immediately after COMMIT but before acknowledgement retries as NOOP without duplicates.
7. Partial-tail defer and completion preserve the same logical ordinal; append, unchanged replay, prefix change, shrink, A→B→A reversion and explicit new-epoch reconciliation behave correctly.
8. Two runs and multiple hourly paths remain isolated. Competing writer attempts are serialized or rejected by the process lock before opening the database for writing.
9. The writer verifies the same full archive stream it parses, including EOF/CRC, decompressed size, SHA-256 and header fingerprint.
10. Maximum Appender batch size, peak memory, elapsed time and temporary storage remain measured on the pinned 16 GB host.

### 17.23.9 Gate and non-goals

This is a reviewed design, not implementation or host acceptance. No code, schema migration or database was created by this review. Implementation must first use disposable DuckDB files and deterministic synthetic fixtures. All real-market inputs and any later descriptive report remain HFM LIVE / HFMarketsKE-Live2 / exact XAUUSD only. No production research.duckdb, collector/runtime change, model training, Qwen decision authority or broker execution is authorized until the separately documented gates pass.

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

## 17.24 Pinned-host validation of the typed HFM LIVE tick writer (2026-11-18)

### Recorded result

The operator fast-forward-pulled implementation commit `c606e26fe18e15d6890719dc879581ca26e69372` on branch `work/xauusd-snapshot-exporter-20261116`. The worktree was clean before the test run. Both previously failing focused tests passed (2/2 in 0.205 seconds). The complete command

```bash
PYTHONDONTWRITEBYTECODE=1 \
"$HOME/.venvs/jolla-xauusd-research/bin/python" -B \
-m unittest discover \
-s research/tools/xauusd_market_data/tests \
-v
```

completed with **303 tests passed in 13.134 seconds; result: OK** on 2026-11-18. This is the first pinned-host full-suite result that includes the verified archive descriptor, callback/result validation and streaming archive writer. It supersedes the earlier 289-test baseline and the pre-validation status recorded above. This was an operator-run host test, not a CI result.

### What this establishes

- The current research unit-test suite is green on the pinned host at implementation commit `c606e26fe18e15d6890719dc879581ca26e69372`.
- The focused append-tail completion case and the failure-after-Appender-flush rollback case both pass.
- The 11 focused archive-writer tests are included in the 303-test full suite.
- Existing unit coverage exercises typed Decimal conversion, full-stream archive verification, ordinal identity, baseline/append behavior, bounded Appender batches, occurrence quality accounting, prefix validation, partial-tail completion and transaction rollback after a flush.

### What this does not establish

A passing unit suite is not end-to-end process-crash or production-ingestion acceptance. It does not prove persistent-file recovery, commit acknowledgement recovery, process-lock correctness under real contention, full-archive throughput, peak memory, disk/WAL growth, restore/rebuild or market-data quality/coverage. No production `research.duckdb` was created or authorized by this result. The active collector, raw archive and SQLite catalogue remain outside the writer's mutation boundary.

### Next acceptance work, in order

1. **P0: crash before COMMIT.** Use a persistent disposable DuckDB file and a child process with a deterministic failpoint after one or more Appender batches have flushed but before COMMIT. Terminate the child without graceful cleanup. Reopen from a separate process and prove that facts, occurrence-quality rows, admission events, epoch/control state and checkpoint have no partially committed state. Replay the same source and prove the complete range is admitted exactly once.
2. **P0: commit succeeded, acknowledgement lost.** Terminate the child immediately after the DuckDB transaction commits but before the caller receives success. Restart and retry the identical snapshot. It must return an idempotent no-op and must not duplicate facts, quality rows, events or checkpoint movement.
3. **P0: persistent restart and writer ownership.** Exercise baseline, append, unchanged replay, partial-tail completion and explicit reconciliation across connection/process restarts. Verify a competing writer is rejected or serialized by the process lock, and that a crashed writer does not leave a false permanent lock.
4. **P1: resource and throughput envelope.** On the pinned host, measure elapsed time, rows/second, peak RSS, Appender batch count, DuckDB file/WAL growth and restart cost using disposable databases. Begin with deterministic fixtures; then use only verified HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD archive objects for representative real-source profiling.
5. Re-review all failure evidence and the complete acceptance matrix before considering a production database. A disposable-database pass is not automatic production authorization.

Until these gates pass, do not create production `research.duckdb`, change the active MT5 collector/runtime, mutate the raw archive or SQLite catalogue, add another market-data family, publish a LIVE market report, train/authorize Qwen, or enable broker execution. The long-term product remains the single account-scoped, portfolio-aware AI trader; this data foundation is only one prerequisite.

## 17.25 Persistent DuckDB process-crash harness added (2026-11-18)

A dedicated test module, research/tools/xauusd_market_data/tests/test_tick_archive_crash_recovery.py, has been added. It uses a persistent disposable DuckDB file, a deterministic synthetic XAUUSD v1 archive fixture, separate child Python processes and the real source-admission plus streaming archive-writer implementation. The fixture is test input only; it is not market data, a coverage denominator or a benchmark dataset.

### Crash window A: Appender flush completed, COMMIT not reached

- The child opens the persistent disposable database and calls the real apply_snapshot() state machine with the real write_tick_archive_facts() writer.
- The writer is configured with batch_size=1 over three logical XAUUSD occurrences, forcing multiple bounded quality/fact Appender flushes.
- A test-only callback wrapper pauses only after the real writer has returned, which means all three batches have been flushed and its transaction-visible quality/fact checks completed, while the outer admission transaction remains open.
- The parent sends SIGKILL. It does not ask the child to raise an exception, roll back or close the DuckDB connection.
- A fresh connection reopens the same persistent file. The test requires zero rows in source epochs, checkpoints, path control, admission events, occurrence quality and tick facts. It then replays the same baseline through the real writer, requires BASELINE, and repeats the unchanged snapshot to require NOOP with no duplicate rows or events.

### Crash window B: COMMIT completed, acknowledgement not returned

- The child runs the real apply_snapshot() and real archive writer.
- A test-only wrapper delegates to the original transaction context manager without changing its BEGIN/COMMIT/ROLLBACK behavior. It pauses only after the original context manager has successfully returned from COMMIT and before apply_snapshot() can return its result.
- The parent sends SIGKILL at that point, so the process dies after durable transaction completion but before the caller receives the success acknowledgement.
- A fresh process reopens the same persistent database and requires the complete baseline state: one epoch, checkpoint, control row and admission event, plus exactly three occurrence-quality rows and three tick facts.
- The identical unchanged snapshot is then retried and must return NOOP without changing any table count.

Both tests assert that the child was actually terminated with SIGKILL. All files, including the disposable database, WAL/recovery artifacts, archive fixture and synchronization marker, live only inside a TemporaryDirectory and are removed by test teardown.

### Validation status and command


### Recorded pinned-host result

The operator ran the two focused crash tests on branch HEAD `0d1cffc` with the pinned research interpreter. Both passed: **2/2 in 0.671 seconds**. The complete research suite then passed **305/305 in 13.442 seconds (OK)**. The worktree was clean after the preceding fast-forward pull. This is local operator evidence, not a CI result.

- Pre-COMMIT SIGKILL after the real archive writer flushed all three one-row Appender batches: after reopening the persistent disposable DB, all six admission/fact tables were empty; replay produced BASELINE and then NOOP without duplicates.
- Post-COMMIT SIGKILL before the caller received the result: after reopening, the complete baseline state and all three quality/fact rows survived; retry returned NOOP without changing row counts.

The 305-test result includes the two process-crash tests and supersedes the 303-test result for the expanded test suite. It does not establish writer-lock contention/release, baseline/append/reconciliation over a broader restart matrix, restore/rebuild or the P1 resource envelope.

## 17.26 P0 writer-process ownership contract and adversarial review (2026-11-18)

### Decision

Use one Linux `flock(LOCK_EX | LOCK_NB)` sidecar lock per normalized DuckDB database. Derive the stable sidecar path from the canonical database path and place it beside the database. Acquire this lock **before** opening DuckDB read-write; retain the lock for the owning writer process lifetime, and close the DuckDB connection before releasing it.

The lock file is a stable inode, not an ownership lease. Do not unlink it when the process exits or crashes: unlink/recreate can split cooperating processes across different inodes and defeat mutual exclusion. Its continued existence on disk does not mean the database is locked. Kernel lock ownership is determined by the open file description and is released when the owning descriptors are closed, including after process death. Do not use PID text or stale-file deletion as lock authority.

### Threat model and boundaries

- This is a single-host Ubuntu/Linux MVP using Python's Unix `fcntl.flock`; no Windows or network-filesystem portability claim is made.
- The lock is advisory and protects cooperating application writer entry points only. It cannot stop an unrelated process that ignores the sidecar lock and opens the DuckDB file directly. DuckDB's own native file locking remains an independent guard; do not bypass it or claim the sidecar makes arbitrary multi-process writes supported.
- A second cooperating writer must fail closed immediately with a clear `WriterLockUnavailable` error. No silent wait queue, stale-PID takeover, force-unlock or automatic lock-file deletion.
- Require the database parent directory to exist. Resolve/canonicalize the parent and reject a symlinked database target or sidecar. Open the sidecar with no-follow and close-on-exec flags; verify it is a regular file owned by the current user. Use restrictive permissions for a newly created sidecar.
- Keep one lock descriptor alive while the read-write DuckDB connection is open. Close the DuckDB connection first. Never acquire the sidecar after opening DuckDB.
- Do not unlink the sidecar after release. Do not persist a PID as authoritative state. A crash may leave an empty sidecar file, but it must not leave an active kernel lock once all process-held descriptors are gone.
- File locks are tied to open file descriptions. A raw fork can inherit the descriptor and extend lock lifetime; the owning writer must not fork with the lock held. Executed child processes must not inherit the descriptor.
- Same-process read-only analysis must use explicitly managed connections in the owning process. External read-only consumers wait until the writer closes the database, consistent with the one-owner MVP. A lock does not authorize simultaneous external readers alongside a native read-write owner.

### Adversarial plan review

What breaks if the sidecar is unlinked? A waiter may already hold the old inode while a later process creates and locks a new inode; both can believe they own the database. Therefore the file is permanent and the kernel lock is temporary.

What breaks if DuckDB is opened first? A competing process may already have acquired a database handle before application ownership is established. Therefore acquire the sidecar before `duckdb.connect()`.

What breaks after SIGKILL? The file remains, but the kernel releases the lock when its final open descriptor is closed. Test lock reacquisition in a separate process; never infer lock state from the file's existence.

What breaks with uncooperative tools? An external process may ignore the sidecar. Keep DuckDB's own locking, restrict the app's supported writer entry points and document the advisory boundary. Do not advertise this as multi-process DuckDB write support.

What is overkill? PID leases, heartbeat files, stale-lock timeout takeover, a distributed lock service, Quack, DuckLake/PostgreSQL and a job queue are not justified for this single local writer. A nonblocking OS lock and one owner process are sufficient for the MVP.

### Required lock tests before acceptance

1. First process acquires the lock before opening DuckDB; a second process targeting the same canonical DB path fails before it opens a read-write connection.
2. Lock remains unavailable while the owner connection is open.
3. Normal owner shutdown closes DuckDB before releasing the lock; a subsequent process can acquire it.
4. SIGKILL the owner while it holds the lock and an open DuckDB connection; a fresh process can acquire the same persistent sidecar lock without deleting/recreating the file.
5. The sidecar remains the same inode across release/reacquisition.
6. Symlinked DB target, symlinked sidecar and non-regular sidecar fail closed without following the link.
7. A missing parent directory is not silently created. A failed DuckDB open releases the already acquired sidecar lock.
8. Child-process execution does not inherit the lock descriptor; the API documents that raw fork while owning the lock is unsupported.

Only after these tests pass should the application expose the locked writer-connection entry point to a future ingestion worker. This lock milestone still does not authorize production `research.duckdb`, real-source ingestion, collector changes, other source families, market reports, Qwen authority/training or broker execution.

Research basis: [DuckDB concurrency model](https://duckdb.org/docs/current/connect/concurrency), [Python 3.14 fcntl.flock](https://docs.python.org/3.14/library/fcntl.html), [Linux flock(2)](https://man7.org/linux/man-pages/man2/flock.2.html).

## 17.27 Linux DuckDB writer-lock implementation added (2026-11-18)

Implementation: `research/tools/xauusd_market_data/duckdb_writer_lock.py`. Tests: `research/tools/xauusd_market_data/tests/test_duckdb_writer_lock.py`.

The module provides `DuckDBWriterLock` and `locked_duckdb_connection()`. The helper acquires the per-database sidecar before calling `duckdb.connect(..., read_only=False)`; it closes the DuckDB connection before releasing the lock. The lock is nonblocking and fails closed when another cooperating process owns the sidecar.

The sidecar path is canonicalized beside the database. The module requires the parent directory to exist, rejects symlinked database targets and unsafe sidecars, checks that a sidecar is a regular file owned by the current user with one hard link, opens with `O_NOFOLLOW`, `O_CLOEXEC` and nonblocking flags, and restricts the sidecar to mode 0600. The sidecar file is deliberately never unlinked. Its existence is not lock ownership; the live kernel `flock` is. The descriptor is non-inheritable across exec. Raw fork while holding the lock remains unsupported because flock ownership is associated with the inherited open file description.

The focused module has **11 test methods** covering: second-process rejection before DuckDB connect; normal close/release and same-inode reacquisition; SIGKILL release and reacquisition without deleting/replacing the sidecar; close-on-exec and file permissions; symlinked database target; hardlinked database target; symlinked sidecar; non-regular sidecar; hardlinked sidecar; missing parent directory; DuckDB-open failure cleanup; and double acquisition refusal. Contention and normal release are covered together in one test method.

**Validation status: implementation and tests committed; pinned-host execution pending.** No passing result is claimed for this lock module. Run the focused tests first:

```bash
cd "$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"

PYTHONDONTWRITEBYTECODE=1 \
"$HOME/.venvs/jolla-xauusd-research/bin/python" -B \
-m unittest discover \
-s research/tools/xauusd_market_data/tests \
-p test_duckdb_writer_lock.py \
-v
```

If the focused lock tests pass, rerun the full research suite. The preceding 305/305 result predates this module; expect eleven additional test methods (316 total) unless other tests change, and record the actual discovery count.

The API is not yet wired into an ingestion worker; the normalized ingestion service does not exist. This commit does not open, create or authorize production `research.duckdb`. The lock is advisory and coordinates cooperating application processes only. DuckDB's native file lock is an independent guard; no arbitrary multi-process write support is claimed.


## 17.28 Linux DuckDB writer-lock host validation PASS (2026-11-18)

The operator fast-forward-pulled branch commit `6d4fcb5` and confirmed the worktree was clean before testing. Using the pinned research interpreter and DuckDB environment:

- Focused writer-lock module: **11/11 tests passed in 1.448 seconds**.
- Complete research suite: **316/316 tests passed in 14.796 seconds (OK)**.

The focused tests exercised second-process contention and rejection before `duckdb.connect()`, normal lock/connection release, same-inode reacquisition, SIGKILL lock release without unlinking/replacing the sidecar, close-on-exec/non-inheritable descriptor behavior and mode 0600, symlink/hard-link/non-regular path rejection, missing-parent refusal, failed DuckDB-open cleanup and double-acquisition refusal.

This is operator-run pinned-host evidence, not a CI result. It supersedes the pending-host-validation status in §17.27 and the earlier 305-test count for the current branch state. The 316-test result includes the 11 writer-lock test methods.

**Accepted by this result:** the standalone Linux writer-lock helper and its focused behavior on the pinned Ubuntu host.

**Still not established:** integration into an ingestion worker (no normalized ingestion worker currently exists); the broader persistent restart/reconciliation matrix for baseline, append, unchanged replay, partial-tail completion and explicit reconciliation; production-normalizer throughput; peak RSS; Appender/transaction timing at representative scale; DB/WAL growth; external-reader lifecycle; and full restore/rebuild. The lock is advisory and coordinates cooperating application entry points only. DuckDB's native file lock remains independent.

The broader persistent-file process-restart/reconciliation matrix is now authored and awaits pinned-host validation; after it passes, measure the P1 operational envelope. Continue using synthetic rows only for deterministic failure injection and exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD objects for any real-source profiling after the safety matrix passes. Production `research.duckdb` remains prohibited until all P0/P1 gates and a separate review are complete. No active collector/runtime, raw archive or SQLite catalogue mutation; no other instrument/environment dataset, LIVE report, Qwen authority/training or broker execution is authorized.


## 17.29 Persistent process-restart and reconciliation matrix added (2026-11-18)

A new process-level test module has been added at `research/tools/xauusd_market_data/tests/test_tick_archive_process_restarts.py`. It uses one persistent disposable DuckDB file, immutable gzip fixtures under a temporary archive root, and a fresh subprocess/connection for each state transition. Each worker acquires the real `locked_duckdb_connection()` sidecar lock before opening DuckDB and releases it only after closing the connection. The parent inspects state only after the worker exits.

The four test methods cover:

1. **Baseline → append → unchanged replay:** each operation runs in a separate process; the checkpoint and exact fact ordinals are verified after each reopen; unchanged replay must return NOOP without changing table counts.
2. **Partial-tail restart:** a short final row is observed and DEFERred without checkpoint/fact/event changes; a later complete append is admitted from the old accepted prefix and assigns the completed row its same next logical ordinal.
3. **Quarantine → blocked retry → explicit reconciliation:** quarantine persists across process exit; a later safe append remains BLOCKED; full observation history and a verified current archive are explicitly rebased into a new epoch; old epoch facts/provenance/values remain intact; a post-commit reconciliation retry returns NOOP.
4. **Path/run isolation:** two hourly paths within one run and the same hourly path in another run produce independent controls, epochs, checkpoints and fact identities.

The fixtures contain deterministic synthetic tick rows carrying exact LIVE / HFMarketsKE-Live2 / XAUUSD identity solely for software test and failure injection. Temporary database, writer sidecar, manifests and gzip objects are removed with the test's TemporaryDirectory. No live archive, SQLite catalogue, collector or production database is read or mutated.

**Pinned-host validation PASS (2026-11-18):** the operator pulled and tested commit `c0945eb` with a clean worktree before testing and the pinned interpreter `$HOME/.venvs/jolla-xauusd-research/bin/python` (DuckDB 2.0.0). The focused module passed **4/4 in 4.393 seconds**. The complete research suite passed **320/320 in 18.219 seconds (OK)**. The full-suite count includes the four new methods. This is operator-run local evidence, not CI. It supersedes the pending validation status in this section. This clean process-restart matrix complements, and does not replace, the separate pre-COMMIT and lost-acknowledgement SIGKILL tests.

**Adversarial boundaries:** a passing matrix will establish the tested lifecycle transitions only. It will not establish a production ingestion worker (none exists), prove the writer-lock helper is wired into such a worker, demonstrate simultaneous external-reader support, cover every possible process-kill instruction boundary, measure the resource envelope, or prove archive restore/rebuild. Production `research.duckdb` remains prohibited until the P0 restart/crash matrix and P1 performance/resource gates pass and receive a separate review.

## 17.30 Persistent process-restart/reconciliation matrix pinned-host PASS (2026-11-18)

The operator fast-forward-pulled test commit `c0945eb`; the checkout was clean before testing. The focused command using the pinned research interpreter passed **4/4 tests in 4.393 seconds**. The complete research suite then passed **320/320 tests in 18.219 seconds (OK)**. The run was local operator evidence, not CI.

The four process-level cases exercised:
- a baseline admitted by one process, an append admitted by a later process, and a subsequent unchanged replay returning NOOP without changing persisted table counts;
- a partial final row DEFERred without checkpoint/event/fact movement, followed by completion in another process with the same next logical ordinal admitted;
- prefix-change quarantine persisting after process exit, a subsequent safe append remaining BLOCKED, explicit full-history reconciliation into a new epoch, preservation of old-epoch fact values and source-object provenance, and idempotent reconciliation retry from another process;
- independent state for two hourly paths in one LIVE run and the same path name in a second LIVE run.

Each worker acquired the actual Linux sidecar lock before opening the same persistent disposable DuckDB file and released it after closing its connection. The parent inspected state only after worker exit. All gzip objects, synthetic rows, manifest files, database, WAL and sidecar were temporary test fixtures. No production store, raw archive, SQLite catalogue or collector was read or mutated.

**P0 clean-restart matrix accepted at tested transition level.** The existing two SIGKILL tests remain separate evidence for interruption after Appender flush before COMMIT and after COMMIT before acknowledgement. These test results do not prove crashes at every possible instruction boundary, worker integration (no production ingestion worker exists), simultaneous external-reader support, throughput, peak RSS, Appender/transaction timing at representative scale, DB/WAL growth, restart cost or full restore/rebuild.

**Next gate: P1 operational envelope and restore/rebuild review.** Use disposable databases first. Start with deterministic synthetic software fixtures, then use only representative immutable HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD archive objects after review. Measure rows/second, elapsed phases, peak RSS, Appender batch counts, transaction duration, database/WAL growth and restart/recovery cost. Verify restore/rebuild into a fresh disposable database with exact row/provenance equivalence. Production `research.duckdb` remains prohibited until P1 limits and restore/rebuild are accepted and a separate review authorizes the store.


## 17.31 P1 operational profile and restore/rebuild protocol (2026-11-18)

**Status: protocol defined; implementation, pinned-host measurements and restore/rebuild acceptance remain pending.** This section defines how the existing HFM LIVE XAUUSD tick writer will be measured. It does not authorize production storage, an ingestion service, collector changes, additional source families or trading capability. The long-term product remains the single account-scoped, portfolio-aware AI trader defined in Sections 1–12.

### 17.31.1 Scope and safety boundary

P1 is an operational acceptance exercise for the existing typed tick writer, not a market-quality report or a general benchmark of DuckDB. All write targets are disposable DuckDB databases created under an operator-specified temporary scratch root. The script must never create, open or infer a path for production `research.duckdb`.

The permitted real-source tuple remains exact: **HFM / LIVE / HFMarketsKE-Live2 / XAUUSD**. Real-source input is limited to immutable gzip objects already catalogued for that tuple. The SQLite archive catalogue is opened read-only; archived gzip objects are read-only. The active MT5 Common Files directory, collector process/runtime, source CSVs, archive objects and SQLite catalogue must not be changed. Do not copy, reserialize, truncate, recompress, rename or "repair" source material as part of the profile.

The first phase uses deterministic synthetic source-shaped CSV/gzip fixtures solely to validate measurement code, writer integration, output accounting, rollback, temporary-file cleanup and guardrails. Synthetic rows are not observations, never contribute to archive coverage or market statistics, and are not a substitute for the real-source profile.

### 17.31.2 Source-set selection and explicit real-data gate

A read-only dry run enumerates source-path heads by joining catalogue run metadata to path-head metadata, filtering the exact LIVE account mode, HFMarketsKE-Live2 server and safe `ticks_XAUUSD_*.csv` relative paths. The selection is sorted by fully qualified run ID and relative path. For every path, the tool verifies the complete source history using the existing read-only catalogue snapshot adapter and records the current immutable head identity.

The dry-run manifest must include, per selected path, the fully qualified run ID, relative path, head observation ID, source-object ID, decompressed SHA-256, compressed and decompressed sizes where available, complete and observed logical-record counts, header fingerprint and final-line state. A deterministic SHA-256 of the sorted manifest binds the measured run to the exact reviewed source set.

A real-source run requires both an explicit `--allow-real-hfm-live-xauusd` opt-in and an operator-supplied expected manifest SHA-256 equal to the dry-run manifest. A source-set change, scope mismatch, unverified object, incomplete tail, unexpected admission decision, changed file identity or failed hash/CRC/count check aborts the run. Do not silently drop a bad path and report a smaller successful denominator.

The prior read-only audit found 14 immutable LIVE XAUUSD tick objects/source paths and 285,797 complete logical records with no deferred tails. These values are a historical audit reference, not hardcoded benchmark inputs or acceptance assumptions. Re-audit the current catalogue/archive at profile time; report any count or identity changes and stop for review before profiling if the selected population is not fully reconciled.

### 17.31.3 Measurement protocol

1. Run synthetic instrumentation and cleanup tests first. They must use only temporary fixture archives and disposable databases.
2. Run a read-only dry run and inspect the exact source manifest before enabling real-source profiling.
3. Execute three repetitions. Each repetition starts with a fresh, empty disposable database and a new temporary export/scratch directory. Process paths in deterministic sorted order. Do not reuse a previous repetition's database.
4. Pin DuckDB to 2.0.0, configure two threads and the existing 4 GiB DuckDB memory limit, and use the supported local ext4 filesystem. Keep the writer within one process, acquire the existing lock before opening the database read-write, and close DuckDB before releasing the lock.
5. Do not attempt to flush or drop the operating-system page cache. Report repetition order and acknowledge that later repetitions may benefit from warm filesystem cache; these results are not a cold-disk benchmark.
6. Keep all database, WAL, lock sidecar, temporary spill, export/import and fixture files under a temporary directory. Print results to stdout; do not leave benchmark logs, databases, caches or result JSON files in the repository or scratch root.

### 17.31.4 Required measurements

Report both per-path measurements and repetition totals. Distinguish source preflight from the writer's second verification-and-load pass.

- Catalogue snapshot and archive preflight elapsed time, including the read-only SQLite snapshot and verification of the source observation history.
- Writer stream elapsed time for gzip decompression, strict logical CSV parsing, exact typed conversion and full/prefix hashing. The current implementation performs these in one streaming pass; do not claim independent decompression, parser or conversion timings unless the implementation can measure them without changing semantics.
- Quality-table and fact-table Appender flush elapsed time, number of flushes, rows per flush, maximum batch size and total rows appended for each table. These are nested sub-phases of the streaming pass and must not be added again to the stream total.
- Persisted occurrence/fact-range verification query elapsed time and verified ACCEPTED, DEGRADED, REJECTED and fact row counts.
- Full `apply_snapshot()` transaction elapsed time from call entry through successful return after COMMIT. It includes the callback, state writes and commit; do not label it as commit-only latency.
- Compressed archive bytes, decompressed bytes, complete and observed logical records, appended occurrences and persisted typed facts. Report source rows/second, admitted occurrence rows/second and usable facts/second with their exact timing denominators.
- Process peak RSS from Linux process high-water measurement, explicitly identified as process RSS rather than host-wide memory. Enforce a hard 8 GiB process-RSS abort guard on the 16 GiB host. This is a safety ceiling, not a production SLA.
- DuckDB database and WAL sizes after each committed path, after explicit `CHECKPOINT`, and at final close. Report pre-checkpoint database/WAL footprint, post-checkpoint footprint, final database size and temporary spill/export footprint separately. A checkpoint synchronizes WAL contents into the database file; do not report pre-checkpoint WAL bytes as permanent database growth.
- Total run elapsed time, setup/schema time, each path transaction, checkpoint time, close/reopen time and process-restart verification time.
- Restart cost from a new process that imports the pinned runtime, acquires the writer lock, opens the same closed disposable database, verifies schema/checkpoint/table invariants, then closes it. Report this as process-start plus reopen-and-verify elapsed time.
- External read-only lifecycle: only after the writer process has closed, launch a separate read-only process, verify counts and provenance, close it, then reacquire the writer lock in a fresh process. Do not test or claim simultaneous external readers while a read-write process is open.

Appender flushes write inside the active transaction when an explicit transaction is open; they are not transaction commits. The writer's flush timings overlap its streaming elapsed time. DuckDB's documented in-process concurrency model permits one read-write process or multiple read-only processes when no process is writing; the protocol therefore tests sequential handoff only. See the official DuckDB [Appender](https://duckdb.org/docs/2.0/clients/python/appender), [concurrency](https://duckdb.org/docs/current/connect/concurrency) and [CHECKPOINT](https://duckdb.org/docs/2.0/sql/statements/checkpoint) documentation.

### 17.31.5 Restore and independent rebuild equivalence

For each accepted profile population:

1. Complete the ingestion into a disposable database, issue `CHECKPOINT`, close the writer and measure the resulting database/WAL footprint.
2. Use DuckDB 2.0.0 `EXPORT DATABASE ... (FORMAT parquet)` to export the database to a temporary directory. Import that export into a new, empty disposable database using `IMPORT DATABASE`.
3. Independently rebuild a second new disposable database by replaying the same frozen source manifest and immutable archive objects through the canonical read-only snapshot and writer path.
4. Compare the original, imported and rebuilt databases. Require exact ordered values and counts for all tick fact columns, all occurrence-quality columns, source epochs, current controls, accepted checkpoints and admission-event semantic fields. Include source run, relative path, source-object ID/hash, header fingerprint and logical ordinal in the equivalence proof. Compare exact Decimal values, not floats.
5. Any generated event surrogate IDs and wall-clock metadata must be mapped or excluded only by an explicit field-level rule; all event semantics, source identities, epoch/checkpoint values and row counts remain exact. Preserve and verify the imported schema, primary/foreign keys and CHECK constraints with targeted negative probes.
6. Measure export, import, independent rebuild and validation durations separately. Retain no exported archive or database after the run.

DuckDB's export/import commands support Parquet table export and import into a fresh database; the exact 2.0.0 behavior must be exercised by the acceptance harness, not assumed from command success alone. See [EXPORT and IMPORT DATABASE](https://duckdb.org/docs/2.0/sql/statements/export).

### 17.31.6 Acceptance decision and adversarial review

P1 profiling may be marked operationally accepted only when all three fresh-database repetitions complete with exact row/provenance accounting, the writer never exceeds the 8 GiB process-RSS safety ceiling, all temporary resources are cleaned, restart and sequential read-only handoff succeed, and export/import plus independent rebuild prove the equivalence contract. Any failed source, missing path, bad hash, unaccounted row, WAL/checkpoint inconsistency, resource-guard breach or leftover temporary artifact is a failed run, not a partial pass.

**No numeric rows/second pass threshold is assigned yet.** The earlier 183,273-row parser/Appender experiment did not measure this typed two-table writer, persisted-row verification and source-admission transaction. First collect the reproducible end-to-end baseline. Then define a recovery/catch-up service objective from actual collection cadence, backlog size and available maintenance window, record the threshold before a confirmatory run, and do not tune against a sealed acceptance run. Throughput and restart duration remain reported measurements until that workload requirement is specified.

Adversarial checks:
- A parser-only stopwatch omits Appender, persisted verification and COMMIT. The protocol reports both nested writer phases and the full transaction.
- Appender flush is not COMMIT. The protocol times the whole transaction and measures the WAL before and after CHECKPOINT.
- A warm OS cache can make later runs faster. Cache state is not manipulated; repetitions and cache limitations are reported.
- A single process's VmHWM is not host-wide memory. RSS is labelled correctly and bounded independently from DuckDB's 4 GiB internal memory limit.
- A fresh DuckDB database does not prove a recoverable archive/catalogue. Export/import and independent rebuild are both required.
- Successful external reader access while the writer is closed does not prove simultaneous reader/writer support. Only sequential handoff is accepted.
- A benchmark which silently omits one failing path can inflate throughput and hide a coverage gap. The manifest is frozen and any path failure aborts the run.

This protocol does not authorize a production ingestion worker, production `research.duckdb`, active collector or raw archive mutation, SQLite catalogue writes, another instrument/environment, other source family, LIVE descriptive reporting, Qwen training/authority or broker execution.

## 17.32 P1 writer metrics pinned-host validation PASS (2026-11-18)

The operator pulled implementation commit `4ef890d` with a clean worktree. Using the pinned interpreter `$HOME/.venvs/jolla-xauusd-research/bin/python`, bytecode generation disabled and DuckDB 2.0.0:

- Focused `test_tick_archive_writer.py`: **12/12 passed in 1.938 seconds**.
- Complete `research/tools/xauusd_market_data/tests` suite: **321/321 passed in 45.601 seconds (OK)**.
- The worktree was clean after both runs.

The new test checks five deterministic synthetic rows at a two-row Appender batch size, verifies compressed/decompressed byte counts, logical record/occurrence counts, per-table batch shapes `[2, 2, 1]`, maximum batch sizes, persisted ACCEPTED/DEGRADED/REJECTED/fact counts and nonzero timings. It independently replays the same fixture into a second disposable DuckDB database without instrumentation and compares persisted occurrence-quality rows, typed facts and stable checkpoint fields exactly.

**Accepted:** optional in-memory writer instrumentation at the tested writer callback level. It does not change the persisted fact, quality or checkpoint values in this test. The complete 321-test suite remains operator-run local evidence, not CI.

**Still open:** process-level profiler and source-manifest implementation, synthetic end-to-end harness, read-only current LIVE source manifest and operator approval, three-repetition real-source resource/throughput baseline, 8 GiB RSS guard under profiler, WAL/CHECKPOINT measurements, restart/sequential-reader handoff, export/import and independent restore/rebuild equivalence. No numeric rows/second SLO is set until collection cadence, backlog and recovery window are measured. Production `research.duckdb` remains prohibited.


## 17.33 Manifest-bound P1 profiler and synthetic acceptance harness implemented (2026-11-18)

**Status: implementation committed; pinned-host synthetic validation pending.** The isolated tool is `research/tools/xauusd_market_data/profile_tick_archive_writer.py`; focused tests are in `tests/test_profile_tick_archive_writer.py`.

The CLI provides:
- `--self-test`: a deterministic synthetic-only end-to-end run that creates a temporary source catalogue/archive, verifies the writer, checks process writer/read-only/writer handoff, exports/imports DuckDB, independently rebuilds a fresh DB, compares exact persisted state/lineage and checks cleanup.
- `--dry-run --catalogue ... --archive-root ...`: read-only discovery/verification of exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD tick heads, complete observation history and immutable object identity, returning a canonical SHA-256 manifest digest without creating a database.
- `--profile ... --allow-real-hfm-live-xauusd --expected-manifest-sha256 ...`: explicit real-source authorization bound to the operator-reviewed dry-run digest. It performs three fresh disposable database repetitions.

The profiler measures preflight, full writer stream, nested quality/fact Appender flushes and batch counts, persisted accounting, full admission transaction, source/occurrence/fact throughput denominators, database/WAL before and after CHECKPOINT, process RSS in parent and child processes, process reopen, sequential read-only handoff, export/import, independent source rebuild and exact comparison. All writable artifacts use an isolated temporary directory; stdout is the only report destination.

Real-source guardrails: read-only SQLite catalogue, immutable gzip reads only, every source head and historical observation verified, partial-tail heads rejected, exact expected manifest digest required, all-or-fail source population, local ext4 scratch only, and scratch path forbidden inside the catalogue directory, raw archive or Git working tree. The real `--profile` mode automatically executes the complete synthetic end-to-end gate before it starts any real-source repetition, rechecks the tick head set before and after every repetition and fully revalidates the source manifest at the end. The source family is exact tick CSV only; other XAUUSD families are excluded.

The restore harness compares exact row values and schemas, full DuckDB constraint definitions, and negative probes for quality primary key/CHECK and fact foreign key/CHECK. Probe transactions are rolled back. Synthetic fixtures are explicitly labelled as software tests and are never observations.

**Not yet accepted:** six focused profiler tests, CLI self-test, real-source dry-run review, three-repetition source profile, resource/performance envelope and full restore/rebuild acceptance. No numeric throughput SLO has been established. Production `research.duckdb` remains prohibited.


## 17.34 Real-source P1 profile completed; throughput acceptance remains open (2026-11-18)

Before the real-source command, the operator ran the six-method focused profiler test module: **6/6 passed in 3.806 seconds**. The standalone `--self-test` returned `SYNTHETIC_END_TO_END_SELF_TEST_PASS` with 31 synthetic complete records, `synthetic_only=true`, zero market observations and its temporary root removed. The complete research test directory passed **327/327 tests in 50.457 seconds (OK)**. The checkout was clean after these runs. These are local pinned-host operator results, not CI.

**Operator result: `P1_PROFILE_COMPLETED_NOT_YET_SLO_ACCEPTED`.** The operator ran the manifest-bound profiler locally at implementation/profile baseline `22be159623c9f1288ea32283890e823a004414de`, with a clean worktree before and after the run. The command completed all three fresh-disposable-database repetitions and returned the completion status. This is pinned-host operator evidence, not CI.

**Frozen and revalidated input:** HFM / LIVE / HFMarketsKE-Live2 / XAUUSD, manifest SHA-256 `06cabedc3acdb9dbda13288faeabe4954c4d7ace092d77f0559c2cf9e9ccc0b9`, 14 source paths and 285,797 complete logical records. The complete verified manifest was recomputed after all repetitions and matched the approved digest. Each repetition persisted 285,797 rows in both `tick_facts` and `tick_occurrence_quality`, with 14 rows each in source admission events, path checkpoints, path controls and source epochs. The source head set remained unchanged around each repetition.

**Quality is not the same as volume.** Summing the per-path disposition counters gives 276,733 ACCEPTED, 9,064 DEGRADED and zero REJECTED source occurrences. All 285,797 complete occurrences remain represented in the typed-fact and quality tables; degraded occurrences must not be relabelled as clean market evidence or silently discarded. The 14-path manifest is also not continuous multi-day market coverage: it contains one 2026-11-13 23:00 path plus 13 hourly paths for 2026-11-16 11:00–23:00. The total row count is a measured archive population, not proof of continuous coverage.

**Host and guardrails:** Python 3.14.4, DuckDB 2.0.0, Linux x86_64 kernel 7.0.0-43-generic, eight logical CPUs, two DuckDB threads, 4 GiB DuckDB memory limit, 8 GiB process-RSS abort ceiling, and ext4 scratch storage (reported mount point `/`). The profiler reported process peak RSS of 682,151,936 bytes, below the configured ceiling. The OS page cache was not cleared; later repetitions may be warm-cache runs, so this is not a cold-disk benchmark. The synthetic end-to-end gate passed in the same invocation with `synthetic_only=true`, zero market observations and its temporary root removed.

**Lifecycle and restore evidence:** Each repetition completed writer close/reopen, a separate read-only process after writer close, and writer reacquisition after the reader exited. DuckDB 2.0.0 export to six Parquet files, import into a fresh database, and an independent rebuild from the same frozen source manifest completed. Ordered values and counts compared exactly for 285,797 `tick_facts`, 285,797 `tick_occurrence_quality`, and 14 rows in each of `source_admission_events`, `source_path_checkpoints`, `source_path_control` and `source_path_epochs`. Decimal values were compared as DuckDB Decimal values. The comparison explicitly excluded only the volatile timestamp fields `source_admission_events.occurred_at`, `source_path_checkpoints.updated_at`, `source_path_control.updated_at`, and `source_path_epochs.opened_at/closed_at`; source identity, checkpoint, epoch and admission semantics remained part of the comparison. Imported constraint definitions matched, and negative probes for fact CHECK/FK and quality CHECK/primary-key constraints were rejected and rolled back.

The profile used per-repetition temporary directories for databases, WALs, sidecars, spill and export/import/rebuild artifacts. A successful return means each temporary-directory context completed; the real-profile summary does not emit a separate per-repetition `temporary_root_removed` boolean (that explicit flag is emitted for the synthetic gate). The live SQLite catalogue, immutable archive objects, collector files and active MT5 runtime were read-only/untouched. `production_research_duckdb_created=false`.

**Decision:** the real-source baseline profile, source-set stability checks, process lifecycle checks and profiled DuckDB export/import plus independent rebuild equivalence completed successfully for this exact tick-only population. Do not promote this to a numeric throughput SLO or production-store approval. The output deliberately reports `throughput_slo: NOT_SET`. Derive a target from measured collector/source-path cadence, the expected worst-case backlog and an acceptable recovery window; include explicit headroom, freeze the threshold, then run a separate confirmatory profile against a newly reviewed manifest. The profile does not validate raw SQLite catalogue/archive disaster recovery, a production ingestion worker, other source families, continuous history coverage, descriptive market research, Qwen shadow decisions or broker execution. Production `research.duckdb` remains prohibited pending the cadence-derived confirmatory gate and separate architecture/operational review.


## 17.35 Collector cadence and recovery-SLO audit — design only (2026-11-18)

**Status: audit design only; no new measurements or SLO target are claimed.** The next gate is to inspect already archived HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD collector evidence. This is a read-only evidence audit, not a collector change, new collection run, archive ingestion or normalized-database creation.

### Three separate operational cadences

1. **MT5 collection cadence.** The repository's JollaGoldReadOnlyCollector.mq5 v1.05 defaults to a 500 ms millisecond timer, a 15-minute first-run CopyTicks lookback and a 20,000-row maximum per CopyTicks call. The timer is configurable from 100 to 10,000 ms. Each OnTimer increments a poll sequence and calls CollectTicks once per active symbol before its bar work. The default and the manifest's recorded runtime inputs must both be reported; the configured period is not proof of actual callback frequency.
2. **Raw archive cadence.** ingest.py is currently an operator-invoked CLI with a default three-second source settle check. It archives stable file snapshots into immutable gzip objects and records source revisions in SQLite. There is no scheduled archive watcher/worker in this repository. Tick files are appendable hourly event-time partitions, not guaranteed one-shot files written exactly on the hour. The hour in ticks_XAUUSD_YYYYMMDD_HH.csv is derived from tick event time; it is not an archive job schedule.
3. **Normalized writer cadence.** The P1 baseline measured a disposable DuckDB writer replaying immutable archived tick objects at roughly 2.7–2.9k occurrence rows per transaction second on the tested host. That is writer capacity for the profiled batch; it is not live collector throughput, archive frequency, end-to-end freshness or a recovery SLO. No production ingestion worker or production research.duckdb exists.

### What the existing evidence can measure

The collector writes tick_poll_metrics.csv for CopyTicks attempts. Its 25 columns include poll sequence, symbol, batch sequence, requested cursor/count, cursor state, calculated server/GMT timestamps, monotonic start/end microseconds, CopyTicks duration, returned count, API error/status, boundary status, batch-cap state, cursor after, rows persisted and outcome. rows_persisted is the fresh raw-row count written by that poll; returned_count can include the old inclusive cursor overlap. Do not substitute returned_count for new rows. duration_us measures the CopyTicks call only; it excludes the rest of OnTimer, CSV processing/flush and later archive/normalizer work.

The metrics logger is not a complete timer trace: CollectTicks can return before recording a metric when the cursor is already stalled or SymbolInfoTick fails, and a metric file write can fail. A terminal pause outcome can therefore be followed by further poll_sequence increments with no metric rows. Compare metric sequence gaps and, for a STOPPED run, the manifest's final poll_count against the last metric sequence. Do not silently treat missing metrics as zero-duration polls.

The first successful call can include the configured 15-minute historical lookback and terminal history synchronization. Separate cursor_initialized_before=false startup work from steady-state measurements. A 20,000-row cap is not automatically data loss: the collector continues a capped batch from its verified millisecond/occurrence cursor when it makes progress. A cap with no progress, nonzero API error, unverified overlap or persistence failure pauses the symbol and is a quality/continuity finding.

Tick event-time counts must be measured separately from poll records. Use verified tick_time_msc_server values from archived ticks_XAUUSD_*.csv objects to calculate observed 1-second/1-minute/5-minute/15-minute/60-minute burst volumes. Label them observed maxima over the exact available source windows, not a guaranteed market-wide upper bound. The current profiled set of 14 paths (one file on 2026-11-13 and 13 hourly files on 2026-11-16) is not continuous multi-day coverage.

### Read-only audit contract

The planned audit_collector_cadence.py must:
- open the existing SQLite catalogue in read-only/query-only mode and never migrate, journal-switch, write, repair or backfill it;
- select only catalogue runs whose metadata and archived manifest both prove HFM / LIVE / HFMarketsKE-Live2 and exactly XAUUSD;
- verify the complete observation history, deterministic source-object identity, immutable gzip EOF/CRC, decompressed byte count, SHA-256 and header fingerprint for each selected manifest, poll-metrics and tick source object; accept only a provable FIRST_SEEN/APPEND_ONLY chain and fail closed on reversion, shrink, prefix change, unknown history or missing objects;
- parse the exact archived bytes with the canonical strict logical-CSV reader, validate poll fields/run/symbol identity and compare the sum of recorded rows_persisted with tick rows when the run is a complete STOPPED capture;
- report actual monotonic poll start-to-start intervals only for adjacent recorded poll sequences, sequence gaps, final poll_count mismatch, CopyTicks call durations, rows persisted per poll, startup/backfill, cap hits, errors, paused outcomes, run status, per-path row counts and event-time burst windows;
- keep RUNNING captures explicitly partial; report when a terminal pause or missing metrics makes the poll history incomplete; never convert missing rows or missing time into quiet-market evidence;
- print one terminal-only JSON report and create no file, DuckDB database, result cache, symlink, or temporary archive copy.

### Plan challenge

- **What breaks:** inferring a real 500 ms callback rate from the input setting; treating timer events as queued while OnTimer is busy; using CopyTicks duration as full handler duration; counting inclusive returned rows as fresh persisted rows; including the first 15-minute history backfill in steady-state rate; interpreting capped-but-progressing batches as loss; extrapolating after a cursor pause; treating a RUNNING archive snapshot as a complete run; or assuming hourly file names prove continuous coverage.
- **What is overkill:** changing the collector timer, attaching a new EA to the LIVE terminal, running a new data-collection experiment, adding a service/daemon or scheduler before a cadence requirement exists, or creating production DuckDB to measure input rates.
- **What is missing:** actual call inter-arrival distributions, tick event-time burst distributions, capture completeness, per-run startup/terminal conditions, archive snapshot cadence, and a declared outage/recovery scenario.

### Recovery-capacity formula and acceptance boundary

After the audit, let λ be the conservative observed sustained input rate (ticks/second) selected from verified event-time windows; D the declared maximum time that normalization may be unavailable; R the allowed time to drain the accumulated backlog while new data continues arriving; and H a separately chosen safety-headroom multiplier. The minimum throughput target is μ >= H × λ × (1 + D/R). This follows from clearing the outage backlog λD plus the new arrivals λR during the recovery window. Do not assign D, R, H or a numeric λ from convenience. They must be explicit product/operations requirements supported by the audit and archive/normalizer schedule.

This formula sizes normalized processing only. A separate archive capture/scan cadence and freshness objective must be defined because the archive CLI is not scheduled. A benchmark SLO is not accepted until the input windows are adequately covered, the outage/recovery scenario is chosen, the target is frozen before a distinct confirmatory profile, and the production worker/archive schedule is separately designed. This gate does not authorize other source families, LIVE reporting, Qwen shadow authority, trading or production database creation.


## 17.36 Read-only collector cadence audit host-validated; first archive review recorded (2026-11-19)

**Status: implementation, focused regression tests and first read-only archive review are complete at the tested scope. This is not a numeric SLO acceptance.** Tool: research/tools/xauusd_market_data/audit_collector_cadence.py. Tests: research/tools/xauusd_market_data/tests/test_audit_collector_cadence.py.

The audit is scoped to the v1.05 JollaGoldReadOnlyCollector contract for HFM / LIVE / HFMarketsKE-Live2 / exactly XAUUSD. Older collector versions and other symbol sets are explicitly excluded. A supported run requires archived manifest.csv, events.csv, tick_poll_metrics.csv and all XAUUSD event-time tick chunks. Missing required files, ambiguous source history or corrupt objects block that run.

For every observation revision of those files, the audit verifies deterministic source-object identity, FIRST_SEEN/APPEND_ONLY transitions, exact byte-prefix extension, gzip EOF/CRC, decompressed size, SHA-256, stored header fingerprint and stored logical-record count. All those catalogue metadata fields must be present. The poll-metrics, tick and event CSV files must match their exact ordered v1.05 header contracts. The manifest must have the exact STARTING → RUNNING lifecycle, or STARTING → RUNNING → STOPPED when stopped, and its terminal state must agree with the SQLite run metadata.

The report measures actual monotonic poll start intervals, records missing sequence prefixes/interior gaps and STOPPED tail callbacks, separates initial lookback from steady-state persisted rows, and reports CopyTicks API duration, cap/error/pause outcomes, per-path counts and event-time burst windows. It reconciles rows_persisted with tick rows overall and by batch_sequence, checks tick-sequence continuity, and reports event-code counts. A STOPPED run must contain exactly one COLLECTOR_STOPPED event whose poll_sequence equals manifest poll_count. TIMER_LAG events are counted separately and do not alone prove lost ticks; tick API/cursor/boundary/persistence failure events disqualify the run from the clean SLO sample even when the remaining row counts reconcile.

A RUNNING run is explicitly partial. A STOPPED run is SLO-evidence eligible only when poll sequence starts at 1 and is contiguous through poll_count, the first poll shows an uninitialized cursor, tick sequence starts at 1 and remains contiguous, row reconciliation matches overall and per batch, all final poll work is resolved, no tick pause/degraded row/quality event exists, and every selected source history verifies.

The command opens SQLite using mode=ro plus PRAGMA query_only=ON, completes the bounded catalogue read before archive verification, and reads only immutable gzip objects. It does not access active MT5 Common Files, alter the collector/exporter/runtime files, write catalogue/archive objects, create DuckDB, or persist reports/logs/caches.

**Pinned-host validation PASS (2026-11-19):** at branch HEAD `4d06101`, the focused cadence-audit suite passed **22/22**, and the complete research suite passed **349/349 (OK)** using the pinned research interpreter. These are operator-run host results, not CI. The first read-only archive CLI run was completed and reviewed; its exact scope and limitations are recorded in §17.38. The throughput SLO remains unset because no candidate run is both complete and SLO-eligible. Maximum outage, recovery window and safety headroom remain explicit requirements, not values to guess. Production `research.duckdb` remains prohibited.

## 17.37 November 16 collector interruptions and cursor-boundary investigation

**Operator context:** during the November 16–17 HFM LIVE XAUUSD capture, the operator experienced intermittent internet loss and power blackouts. This is consistent with the 44 archived terminal disconnect/reconnect pairs. The log alone cannot map each pair to a specific internet outage versus blackout, so those events are classified as operator-confirmed environmental interruption context, not attributed to an MT5 software defect.

The recorded pairs have no unmatched transitions; their timestamp-derived gaps are 1–55 seconds, median 4 seconds. Times are recorded to whole seconds and are terminal connection-state observations, not an independent measurement of network or power duration.

Three long CopyTicks calls are confirmed as the preceding operation for three TIMER_LAG events:
- poll 1: 12.697239 s CopyTicks; next timer interval 13.055 s;
- poll 43088: 8.931539 s CopyTicks; next timer interval 8.933 s;
- poll 60748: 16.401280 s CopyTicks; next timer interval 16.412 s.

Two later slow calls followed terminal reconnect events (polls 43087→43088 and 60747→60748). This is a correlation in this capture, not proof that reconnection caused history synchronization. CopyTicks can trigger tick-database synchronization and return partial data after a synchronization timeout. A configured 500 ms timer is not a hard callback guarantee because MQL5 coalesces Timer events while one is queued or executing.

The final recorded poll sequence is 85773/85774 verified inclusive reads of the existing cursor, 85775 empty/no-error, and 85776 returning two new ticks without the prior cursor occurrence. The collector retained those two rows as UNVERIFIED, recorded CURSOR_OVERLAP_MISMATCH and TICK_CURSOR_PAUSED_UNVERIFIED, and did not advance the verified cursor. The last verified cursor row remains sequence 281357; sequences 281358–281359 are raw but untrusted. The tick archive and poll metric totals reconcile at 281,359 rows, with no archived sequence gap in the observed files. This does not turn the final interval into verified continuous coverage.

The other candidate run's malformed events.csv record is a genuine historical CSV serialization defect: a comma in the CopyTicks pause detail was not quoted, shifting later fields. The archive's gzip, SHA-256 and byte-size checks passed; the archive accurately preserves the malformed source. The shared binary CSV serializer was introduced after this November 16 capture. Do not edit or repair the immutable historical object.

### Required implementation

- An independent MQL5 Script queries the same historical cursor through both CopyTicks and a bounded CopyTicksRange interval. It records account/connection state, each API return count and error, elapsed time, first/last timestamps, exact tick signatures, and occurrences of the previously persisted cursor signature. It writes no file, does not select symbols, does not change the collector cursor and uses no trading API. Its queries may still trigger terminal history synchronization.
- Collector v1.06 exposes per-symbol tick-stream state independently of run/process state. It distinguishes initialization, active verified polling, retryable API/symbol-info errors and terminal persistence/API/overlap/cap stalls. State transitions appear in events and uniquely keyed manifest history; periodic symbol heartbeats and final manifest fields expose the current/final state. A terminally stalled stream is not auto-restarted or silently labelled active merely because bars and quote snapshots continue.
- The read-only cadence audit supports both v1.05 historical archives and v1.06 lifecycle evidence without changing the exact existing CSV column schemas. Legacy v1.05 terminal pause events are labelled as event-derived status; v1.06 explicit state events and manifest history must reconcile.

### Acceptance boundary

The November 16–17 capture remains RUNNING_PARTIAL and SLO-ineligible because the last tick cursor boundary is unverified. The 44 connection interruptions are interpreted with the operator's outage/blackout context, but they remain explicit gaps in environmental availability. No numeric input-rate, archive-freshness, recovery or production throughput SLO is set. Do not infer a network root cause for every individual transition, do not fill missing ticks, and do not advance the old cursor based on the two unverified rows. The next boundary diagnostic is observational only; any recovery design requires separate evidence and a separate authorization.

**Validation status as of 2026-11-19:** the cadence-audit Python implementation and its 22 focused tests pass on the pinned Ubuntu host, as does the 349-test full research suite at branch HEAD `4d06101`. The independent MQL5 boundary Script and collector v1.06 remain uncompiled in MetaEditor and unexecuted in MT5. Repository changes do not alter an already-attached terminal instance or historical archive. Keep the historical capture SLO-ineligible and the throughput SLO unset; the first read-only archive result is recorded in §17.38.

## 17.38 First host-validated collector cadence audit: blocked and partial evidence (2026-11-19)

The operator ran `audit_collector_cadence.py` read-only against the existing archive at `$HOME/jolla-market-research/archive`. The report scope was exactly **HFM / LIVE / HFMarketsKE-Live2 / XAUUSD**. Its top-level status was `READ_ONLY_CADENCE_AUDIT_BLOCKED`: two candidate runs were found, one was audited, one was blocked, and none was excluded. The audit's SQLite `mode=ro` and `query_only` guarantees held; it did not read active MT5 Common Files, modify archive objects, create output files or create production `research.duckdb`.

### Candidate disposition

- Audited run: `LIVE|HFMarketsKE-Live2|20261116_125554_93567973`. It is `RUNNING_PARTIAL`, collector v1.05, configured for XAUUSD with a 500 ms timer, 15-minute initial lookback and 20,000-row CopyTicks cap. It is **not** SLO-evidence eligible.
- Blocked run: `LIVE|HFMarketsKE-Live2|20261116_125446_93500228`. The archived `events.csv` contains a malformed logical record 3. The archive is immutable source evidence; do not repair, rewrite or reserialize this historical object. Its other integrity metadata does not make the malformed event row parseable or safe to reinterpret.

### Audited partial run

The run contains **85,776** poll metric records, sequences 1–85,776 with no missing poll sequence numbers, over **42,924.400 seconds** from first poll start to final poll finish. The configured timer was 500 ms. Measured start-to-start intervals were p50 **500.002 ms**, p90 **501.052 ms**, p95 **501.440 ms**, p99 **502.529 ms**, and maximum **16,411.892 ms**. The counter `intervals_above_configured_period_count=42,945` means only that an interval was strictly greater than 500 ms; the median exceeds 500 ms by 0.002 ms, so this counter is not a count of severe delays or lost ticks.

CopyTicks API duration was p50 **0.004 ms**, p99 **0.013 ms**, maximum **16,401.280 ms**. Three `TIMER_LAG` events followed long calls: 12.697239 s at poll 1, 8.931539 s at poll 43088, and 16.401280 s at poll 60748. Their following timer intervals were 13.055 s, 8.933 s and 16.412 s respectively. This is temporal association, not proof that CopyTicks or reconnection alone caused every delay. The run had zero API-error polls and zero cap-hit polls.

The 13 hourly tick paths contain **281,359** archived rows. Poll-metric and tick-row totals reconcile exactly, with no per-batch mismatches. Tick sequences have no observed gaps and no initial missing sequence. However, boundary statuses are **4,624 INITIAL_WINDOW**, **276,733 VERIFIED** and **2 UNVERIFIED**. The two unverified rows remain untrusted; the terminal state is `STALLED_UNVERIFIED`, derived from v1.05 legacy pause events. The audit reports row reconciliation as `PARTIAL_NOT_ASSERTED`, not a complete stopped-run assertion. The event-time window maxima were 21 ticks/second over 1 s, 963 ticks/60 s (**16.05 ticks/s**), 4,452/300 s (**14.84 ticks/s**), 12,413/900 s (**13.7922 ticks/s**) and 42,898/3,600 s (**11.9161 ticks/s**). These are observations from this partial, degraded run, not an accepted sustained input-rate envelope or a numeric `lambda`.

The capture also records 44 matched terminal disconnect/reconnect event pairs and three tick-quality events: cursor overlap mismatch, degraded interval quality and cursor paused unverified. The run has no verified collector-stopped event, no final poll count and no v1.06 per-symbol transition history.

### Decision and next gate

No numeric throughput SLO is selected. There is no fully stopped, complete, clean run in this audit population. Do not derive `lambda`, maximum outage `D`, recovery window `R`, headroom `H`, or target throughput `mu` from this partial/degraded observation. The separate raw-archive scan/freshness schedule also remains unspecified because the archive CLI is operator-invoked.

Historical next gate recorded at the time of the first archive audit; superseded by §17.39. The operator subsequently compiled v1.06 and observed it actively collecting exact HFM LIVE XAUUSD in run `20261119_114955_50180016`. Do not start a separate DEMO market-data corpus or interrupt the current LIVE collection for this research milestone. The independent boundary diagnostic remains separate and must not be run during a sensitive collection window because its history reads may trigger synchronization. Preserve the malformed historical archive and existing MT5 runtime.

## 17.39 Product-owner scope correction and implementation-plan challenge (2026-11-19)

**Authority.** This section is the current product-owner decision and supersedes any older proposal in this document or another branch that suggests an alternate-instrument engineering lane.

- The only authorized real market-data source is HFM / LIVE / HFMarketsKE-Live2 / exact `XAUUSD`.
- No 247-labelled instrument or dataset is approved. It must not be collected, imported, archived for this product, normalized, used as a parser corpus, used to test market calculations, compared with XAUUSD, used in a report, or used as a substitute for missing HFM history.
- No other instrument or environment market-data dataset is approved for this workstream.
- Deterministic synthetic fixtures are permitted only for software tests, algorithm edge cases and failure injection. They are not market observations, must be labelled synthetic, and must never contribute to market coverage or research denominators.
- Older broker inventories and historical design notes are retained only to explain prior investigations. They do not authorize data admission, product scope or future allowlist expansion.

### Current collection evidence

The operator compiled collector v1.06 successfully and ran it against the approved HFM LIVE server. The observed run is `20261119_114955_50180016`. The operator's latest inspection showed `run_status=RUNNING`, a tick-stream transition from `INITIALIZING` to `ACTIVE`, and recent batch logs with `boundary=VERIFIED`, `error=0` and `write_ok=true`. The manifest has no final stop fields because the run remains active. Five `BAR_RECOVERY_LIMIT_REACHED` events show that the configured 500-bar recovery buffer filled for M1, M5, M15, H1 and H4; they do not by themselves indicate tick-stream failure, and older missing bars may remain. This run has not been finalized or accepted by the archived cadence audit. The active collector is an upstream data source and must continue running; do not detach, restart, reconfigure or opportunistically patch it.

### Plan challenge and decisions

1. **Do not block pure analytical development on production database completion.** Build calculation functions now against explicitly synthetic fixtures. This validates formulas, edge cases and streaming behavior without claiming anything about HFM market behavior. Real HFM measurements remain blocked until source objects and rows pass their relevant admission and quality contracts.
2. **Do not build seven unrelated one-off scripts.** Implement one small, testable analysis library with explicit input contracts and versioned calculations. Add thin command-line/report interfaces only after the core functions and output schemas are stable.
3. **Build quality eligibility alongside the calculations.** Each metric must distinguish valid observations, excluded observations, degraded intervals, unknown coverage and expected market closures. A quality failure must not silently disappear from a denominator.
4. **Keep time semantics explicit.** Preserve broker-server timestamps and capture/receive timestamps separately. Derive UTC only where contemporaneous clock observations justify it; derive Africa/Nairobi display time from a defensible mapping. Never apply one assumed offset to an entire historical run.
5. **Design for millions of records without premature infrastructure.** Stream one immutable source object at a time, use bounded batches and incremental statistics where mathematically appropriate, and measure memory/disk/query costs before adding indexes, parallel workers, queues or permanent Parquet mirrors.
6. **Do not conflate different kinds of absence.** A market closure, quiet market, absent quote, stale quote, poll delay, CopyTicks error, unverified cursor boundary and collector outage are different observations and must remain distinguishable.
7. **Keep collection, raw archival and normalized ingestion as separate cadences.** The collector is currently active; the raw archiver is operator-invoked; the production normalized worker and its schedule do not yet exist. Do not invent a throughput or freshness SLO before measuring the actual HFM LIVE workload and agreeing outage, recovery and headroom requirements.
8. **Keep research descriptive.** The seven initial tools describe ticks, spreads, quote gaps, volatility, sessions, bars and clocks. They do not generate BUY/SELL signals, trading recommendations or predictive claims.

### Updated implementation order

1. Keep the current HFM LIVE collector unchanged and continue collecting.
2. Reconcile this PRD and both architecture documents, then synchronize the research-tool README and detailed research specification.
3. Implement the pure analytical library and deterministic synthetic tests in parallel with collection. Begin with shared time/window/quality primitives, then tick frequency, spread, quote-gap, volatility, session, bar-integrity and clock calculations.
4. Independently close raw archive/catalogue backup-and-restore, immutability and interrupted-file recovery gates using stable archived objects and disposable destinations. Never read or modify active files as though they were immutable.
5. Complete typed source-family adapters and integrate source snapshot, strict parser, source admission and transactional writer into a production ingestion worker. Production `research.duckdb` remains blocked until the documented P0/P1 and restore/rebuild acceptance gates pass.
6. Run the analytical library against admitted HFM LIVE XAUUSD observations only; publish a descriptive report only when each metric's coverage and quality requirements are met.
7. Proceed to price-action/regime features and later Qwen shadow evaluation only after the descriptive and provenance layers are reproducible.

This correction changes documentation and research authorization only. It does not change collector code, terminal state, source files, archive contents, database contents or broker permissions.

## 17.40 Initial pure market-analysis library committed; host validation pending (2026-11-19)

**Implementation:** `research/tools/xauusd_market_data/market_analysis.py` now contains the first pure calculation layer for all seven descriptive areas: tick frequency, spread distribution, quote inter-arrival gaps, realized log volatility, explicit-window session summaries, bar integrity and raw clock consistency. It imports no MT5, filesystem, SQLite or DuckDB runtime. Inputs are typed observations supplied by a future verified adapter or deterministic synthetic tests.

**Regression tests:** `research/tools/xauusd_market_data/tests/test_market_analysis.py` covers sample denominators, quote-update flags, spread units/quantiles, verified-interval union and gap isolation, volatility not bridging unverified intervals, session boundaries, completed/forming bars, missing/duplicate/conflicting bars, raw clock offsets, run identity, crossed-quote exclusion and quality-state counts. All fixtures are synthetic and must never be presented as market measurements.

**Provenance and quality contracts:** every input observation, verified interval, session window and expected-bar slot requires an explicit collector `run_id`; defaults must not disguise missing provenance. Spread and quote-gap samples are restricted to caller-supplied verified intervals, with accepted observations outside coverage counted separately. Quote-gap v1 covers valid quote-update inter-arrival only; stale-quote-age and poll-cadence-gap outputs remain open. Volatility v1 is tick-update unannualized log-return volatility; horizon-resampled volatility/range metrics remain open. Bar integrity distinguishes absent completed bars from observed-but-unusable expected slots. Every result includes the source-set SHA-256, exact collector `run_id`, formula version and time basis. A calculation rejects mixed runs. Results include input/eligible/excluded and separate degraded/rejected counts. Complete contributing source-object/logical-record occurrence references are not yet emitted by the library; row-level lineage binding remains an integration gate for the future normalized adapter/report layer. Broker-server event timestamps remain explicitly non-UTC; the clock analyser reports terminal-derived estimates and does not assign a timezone. Session windows and expected completed-bar slots are caller-supplied and must be derived from verified schedule/time evidence. Volatility and quote-gap measurements do not bridge separate verified intervals.

**Acceptance status:** the first pinned-host focused run executed 23 tests: 21 passed, one error and one assertion failure. Both were traced to test-expectation defects and are corrected in the test-only commit; the corrected focused rerun and full suite remain pending. No full-suite pass is claimed. No CLI, scheduled report, normalized fact adapter for all source families, production fact-ingestion worker, production `research.duckdb`, or accepted descriptive LIVE report exists. The initial calculation API materializes each call's input observations; million-record memory/throughput acceptance remains open and must be measured before any production-scale claim.

**Next gate:** run the focused `test_market_analysis.py` module and then the complete research suite using the pinned interpreter without bytecode/cache artifacts. Fix any failures before adding CSV adapters or report orchestration. Keep the active HFM LIVE collector untouched and running; do not read its changing files as immutable analytical input. Only stable, archived, admitted HFM LIVE XAUUSD sources may later feed LIVE calculations. No other instrument/environment dataset is authorized; deterministic synthetic fixtures remain the only test data.


## 17.41 First focused host execution: test-contract corrections (2026-11-19)

The operator ran the focused synthetic `test_market_analysis.py` module on the pinned Ubuntu host. Result: **23 tests executed, 21 passed, one error and one assertion failure**. Inspection against the current DTO and clock-analysis implementation identifies both as test defects, not evidence of incorrect metric calculations:

1. `test_aware_clock_datetime_is_rejected` constructs a `ClockObservation` with timezone-aware datetimes before entering `assertRaises`. The DTO correctly rejects the value immediately in `__post_init__`, so the assertion must surround construction rather than the later analyzer call.
2. The clock fixture supplies `local_time=13:00` and `gmt_time=10:00`, a three-hour difference. The existing `3,600,000 ms` expectation contradicts those inputs; expected local-minus-GMT median is `10,800,000 ms`.

The correction is limited to the two synthetic tests. Do not weaken the constructor contract or change the clock calculation to satisfy inconsistent test expectations. Rerun the focused module, then the full research suite. No LIVE market data was read or used, no production calculation has been accepted, and scale/lineage/adapter gates remain open.


## 17.42 Analysis tests accepted; scalability profiling is next (2026-11-19)

**Pinned-host test evidence:** after fast-forwarding the test-only correction, the operator reran test_market_analysis.py: **23/23 passed in 0.004 seconds**. The complete research suite then passed **372/372 in 26.832 seconds**. The tested branch HEAD was 3c41492 (docs: align analysis validation status). The full-suite count includes the focused analysis tests; do not add 23 to 372. These are operator-run local results, not CI results. The commands disabled bytecode output and ran with -B; the output showed no failures or errors.

**What this accepts:** the current pure analysis module's synthetic regression suite and the existing research regression suite pass together on the operator's pinned Ubuntu environment. This does not establish production scale, market-data correctness, ingestion integration, or an accepted HFM LIVE report. No LIVE source data was used by these tests, and the active collector, archive, catalogue and production database were not involved.

**Plan challenge before the next implementation:** do not immediately write a streaming adapter or refactor calculations because the full suite is green. First establish measured memory/runtime baselines for the existing API using deterministic synthetic inputs. The code review confirms that _validate_ticks materializes its input; interval normalization sorts; spread/quote-gap distributions retain value arrays and sort for exact quantiles; quote-gap and volatility create per-interval groups; sessions scan all rows per supplied window; bar integrity retains row, expected-slot, grouping and identity structures. These are candidate memory/CPU pressure points, not yet measured bottlenecks. The distribution helper also sorts its values before its nearest-rank percentile calls sort them again, a clear redundant-work candidate to quantify before changing it.

**Profiling protocol:**
1. Profile each of the seven public analysis entry points separately in a fresh process. Do not run all seven at once and confuse their peak working sets.
2. Use deterministic synthetic observations only, explicitly marked with a synthetic run ID and source fingerprint. Exercise realistic structural variation: quote/last flags, accepted/degraded/rejected quality, contiguous and disjoint verified intervals, sparse/dense updates, several non-overlapping sessions, and bar duplicates/conflicts/missing slots. These are software workload shapes, not price-distribution claims.
3. Start with 10k and 100k observations, then 1m only after the smaller runs establish safe memory use. Increase beyond 1m only after reviewing measured peak RSS and available host memory. Do not make OOM the stopping condition.
4. Prepare the input before starting the function timer. Record input-preparation/base RSS separately from function wall time and peak process RSS during the call. Use repeated fresh-process runs (three repetitions per case) so allocator high-water state from one metric does not contaminate another. Record exact sample size, scenario, runtime and peak memory in terminal output only; do not leave logs, caches, benchmark databases or generated fixtures behind.
5. Check output equality against small exact reference cases and the existing unit contracts. Performance work must not change formula versions, nearest-rank quantiles, denominators, quality accounting, run identity or interval-boundary semantics without an explicit reviewed version change.

**Next sequence:** run the profiler's eight focused synthetic tests on the pinned host. If they pass, run the default 10k/100k profiles, inspect per-function RSS and runtime, then advance selected functions to 1m only when memory headroom is adequate. Do not optimize or add source adapters until measured results justify a change. Keep the current HFM LIVE collector untouched. Do not use any other instrument/environment data. Do not create production research.duckdb, a production worker, parallel queues or permanent Parquet mirrors as part of profiling. Throughput/freshness SLOs remain unset until real HFM LIVE cadence, outage, recovery and headroom requirements are empirically established.


## 17.43 Synthetic market-analysis profiler implemented; host validation pending (2026-11-19)

The initial standard-library-only harness is committed as research/tools/xauusd_market_data/profile_market_analysis.py. Eight deterministic tests are in tests/test_profile_market_analysis.py. It constructs synthetic DTO workloads for all seven public analysis functions and executes each repetition in a fresh child process. The default workload sizes are 10k and 100k, with three repetitions. One million is opt-in by specifying the count after reviewing smaller-run memory; sizes above one million require an additional explicit flag. The workload mixes quote/last flags, accepted/degraded/rejected rows, four disjoint verified intervals, four non-overlapping session windows, and missing/forming/duplicate/conflicting/invalid bar cases.

The harness reports function wall time after input preparation, current RSS before analysis, process peak RSS and process high-water growth during analysis. Peak RSS is process-wide and includes prepared synthetic input; it is not claimed to be a pure analyzer-only allocation measurement. It emits terminal output only, uses no extra packages, and creates no log, cache, benchmark database or fixture file. Repeated result digests must match.

**Host validation is pending.** Run the focused profiler tests first. Only after they pass should the operator run the default 10k/100k profile and review each function's RSS before opting into 1m. The profile must not access HFM files, the MT5 terminal, the archive, SQLite or DuckDB. No performance numbers, optimization decision, bounded streaming acceptance or SLO are claimed yet.


## 17.44 Synthetic profiler host findings and resource-accounting repair (2026-11-19)

The operator's first host run passed the focused synthetic profiler module (**8/8**) and completed the seven-function profile at 10,000 and 100,000 observations, with three fresh-process repetitions and stable result digests. This is a synthetic software benchmark, not HFM market-data evidence. The reported pre-repair RSS values are provisional and are not the accepted post-fix baseline.

A subsequent warning-visible full-suite run exposed two independent defects:

1. **SQLite fixture lifecycle:** 22 test helpers used `with sqlite3.connect(...)` as though the connection context manager also closed the connection. It commits or rolls back the transaction but does not close the connection. The tracebacks identify 16 sites in `test_catalogue_snapshot.py`, five in `test_header_fingerprint_backfill.py`, and one in `test_profile_tick_archive_writer.py`.
2. **RSS measurement contract:** the profiler compared a current Linux `VmRSS` sample with `ru_maxrss` as though their accounting were guaranteed to be identical. The observed test failure was input RSS 212,624 KiB versus reported peak RSS 211,916 KiB. The assertion was not weakened.

The code correction at `b0ffda3298ad36441b664c0561fffba62681bd5c` closes all 22 SQLite fixture connections while preserving transaction behavior, normalizes the profiler's baseline and ending peak across current-RSS and process-high-water readings, and adds a deterministic regression test for the observed mismatch.

**Acceptance status: pending post-fix pinned-host verification.** The warning-visible focused modules, complete research suite and 10k/100k synthetic profile must be rerun. Do not call the suite clean until there are zero ResourceWarnings, zero test failures and stable output digests. Do not proceed to 1m profiling until post-fix RSS and host memory headroom are reviewed. No LIVE collector, active Common Files, raw archive, SQLite production catalogue, production DuckDB or broker operation was touched by this repair.


## 17.45 Post-repair profiler run and final fixture leak (2026-11-19)

The operator ran the complete research suite with Python 3.14, -X tracemalloc=25, -B and -W always::ResourceWarning. Result: **381 tests ran and all assertions passed (OK) in 486.799 seconds**. The run was not warning-clean. Tracemalloc attributed an unclosed SQLite connection warning, surfaced during gc.collect() in profile_market_analysis.py, to test_archive_catalogue.py:849, allocated by archive_catalogue.connect_catalogue() at line 326.

The exact owner was ArchiveCatalogueTests.test_interrupted_publication_before_rename: it opened a catalogue connection inline as the db argument to archive_published_snapshot(). The injected CatalogueCrash occurs before archive rename and propagates to the test; the inline connection therefore had no close path. The second connection used for recovery in the same test was already explicitly closed. The test now assigns the first connection and closes it in finally, committed at a3c852d7f8a87f34c9b7089593f21aa59990bad8. This is a test-fixture ownership correction; production connection ownership and the crash behaviour are unchanged. The full suite must be rerun with ResourceWarnings visible before claiming warning-clean acceptance.

The post-repair synthetic profiler also completed at 10,000 and 100,000 records, with three fresh-process repetitions for each of the seven measurements. All repeated result digests matched. The measurements are:

The 100,000-record results (median of three fresh-process repetitions; maximum process peak RSS observed across those repetitions) were:

| Measurement | Median wall time | Maximum process peak RSS |
|---|---:|---:|
| tick frequency | 0.083766 s | 88,676 KiB |
| spread distribution | 0.180846 s | 100,780 KiB |
| quote gaps | 0.238963 s | 101,652 KiB |
| volatility | 1.182953 s | 123,052 KiB |
| sessions | 0.200847 s | 94,208 KiB |
| bar integrity | 0.324050 s | 163,992 KiB |
| clock consistency | 0.558070 s | 85,720 KiB |

All three repetitions for every function/count produced the same result digest. At 10,000 records, the maximum observed process peak was 38,100 KiB. Peak RSS includes the already-prepared synthetic input; it is not analyzer-only allocation. The run created no persistent benchmark artifacts and read no broker data, MT5 files, archive, SQLite or DuckDB.

These are synthetic software measurements only. They do not characterize HFM price data, source parsing, archive ingestion, database persistence, live collector cadence or an SLO. The current API still materializes the analysis DTO inputs; bounded streaming/source-row lineage and million-record acceptance remain open. Do not alter formulas based on these measurements alone.

**Historical next gate at the time of this entry:** rerun the focused archive module and complete suite with ResourceWarnings visible. This gate was subsequently completed and accepted in §17.46. The separate next step is to inspect current host memory headroom before selected 1m synthetic profiles; no production adapter or optimization is accepted by the 10k/100k benchmark.

## 17.46 Final warning-visible host acceptance (2026-11-19)

The operator fast-forwarded the clean local branch to remote HEAD `ca770ef156f918937060119962dce6d4568c8ecb`, then reran the affected archive module and the complete research suite on the pinned Ubuntu/Python 3.14 host with `PYTHONDONTWRITEBYTECODE=1`, `-B` and `-W always::ResourceWarning`.

- `test_archive_catalogue.py`: **49/49 passed in 0.371 seconds**.
- Complete `test_*.py` research suite: **381/381 passed in 22.747 seconds**.
- No ResourceWarning was emitted in either run.
- The previously traced connection in `test_interrupted_publication_before_rename` is now closed in `finally`; its crash-injection and recovery assertions pass.

The full-suite output includes an `ERROR run=...` diagnostic for the intentionally malformed `broken-live-run/manifest.csv` negative-path fixture. This is expected: `test_selected_dry_run_manifest_error_returns_nonzero` writes invalid UTF-8 bytes, asserts that dry-run returns status 1 and reports the error, and verifies that no archive is created. It is not an unittest failure. The final unittest summary is `Ran 381 tests ... OK`.

**Accepted at this tested scope:** the research unit suite is functionally passing and no longer reports SQLite ResourceWarnings under the warning-visible run. This is operator-run host evidence, not CI. It does not accept million-record scale, bounded source adapters, exact source-object/logical-record lineage, production worker/normalized DuckDB integration, a descriptive HFM LIVE report, or a throughput/freshness SLO. The 10k/100k synthetic profiler measurements in §17.45 remain the accepted baseline; inspect current available memory before selecting any 1m profiles. No collector, mutable Common Files, raw archive, production catalogue or active MT5 process was touched by this test run.


## 17.47 First one-million-slot synthetic profile: bar integrity (2026-11-19)

The operator ran the bar-integrity profiler alone at `--counts 1000000 --functions bar_integrity --repeats 3`. Each repetition ran in its own fresh child process. All three completed, produced the same result digest (`faa86fc78bc635353aa064e66659077f5a2331b47b326be6d6c568f3a4f1c0d9`), and reported:

| Metric | Observed result |
|---|---:|
| Requested / expected slots | 1,000,000 |
| Actual bar DTO rows | 998,002 |
| Median wall time | 3.496088 s |
| Input RSS (maximum across repetitions) | 947,588 KiB |
| Peak process RSS (maximum) | 1,320,540 KiB |
| Peak increment (maximum) | 372,968 KiB |

The actual row count is not a missing-bar count: the deterministic fixture injects missing expected slots as well as duplicate/conflicting/invalid bars, so the DTO-row versus expected-slot difference is a net result of those cases. The profiler's output includes the same expected-slot population on each run.

The peak was about 1.26 GiB process RSS, including the prepared input; the measured increment above the baseline was about 364 MiB. The operator's pre-run `free -h` showed 7.6 GiB available and only 1 MiB of 4 GiB swap used. The three isolated workers completed without OOM or swap pressure indicated in their output. This justifies proceeding with the remaining six 1m functions sequentially, with a fresh `MemAvailable` guard before the batch. It does not justify parallel runs.

This is synthetic software characterization only. It is not a real HFM market-data sample, parser/archive/DuckDB ingest benchmark, production throughput estimate, or accepted SLO. It does not yet establish one-million-record acceptance for the full seven-function suite.


## 17.48 Seven-function one-million-record synthetic profile completed (2026-11-19)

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

 
## 17.49 Volatility and bar-integrity allocation review: host acceptance PASS (2026-11-19)

**Status: accepted at the pure in-memory analysis and synthetic 1m profiling scope.** The operator pulled documentation HEAD `968d67caee1d5a998a3c2074089d735acea822ae`, ran the focused analysis tests, complete research suite and all seven one-million-record profiles.

### Host test evidence

- Focused `test_market_analysis.py`: **24/24 passed**.
- Complete research suite: **382/382 passed in 22.759 seconds**.
- Both commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted.
- The printed invalid-UTF-8 `ERROR run=...` line is expected output from the dry-run negative test; the test suite ended `OK`.
- Initial host snapshot: 7.0 GiB available RAM and approximately 1.1 MiB swap used. All seven profiling cases ran sequentially, each in three fresh child processes.

### Before/after 1m measurements

| Function | Rows | Previous median | New median | Previous maximum peak RSS | New maximum peak RSS | Previous maximum increment | New maximum increment |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tick frequency | 1,000,000 | 0.905193 s | 0.917141 s | 654,412 KiB | 654,452 KiB | 23,360 KiB | 23,368 KiB |
| Spread distribution | 1,000,000 | 1.900715 s | 1.990663 s | 774,884 KiB | 774,920 KiB | 143,820 KiB | 143,868 KiB |
| Quote gaps | 1,000,000 | 2.484198 s | 2.609296 s | 790,744 KiB | 790,792 KiB | 159,764 KiB | 159,760 KiB |
| Volatility | 1,000,000 | 11.675421 s | 11.674689 s | 1,006,268 KiB | 762,520 KiB | 375,204 KiB | 131,392 KiB |
| Sessions | 1,000,000 | 2.098914 s | 2.300134 s | 707,492 KiB | 707,436 KiB | 76,448 KiB | 76,336 KiB |
| Bar integrity | 998,002 DTOs / 1m expected slots | 3.496088 s | 2.804172 s | 1,320,540 KiB | 1,162,604 KiB | 372,968 KiB | 215,080 KiB |
| Clock consistency | 1,000,000 | 6.964909 s | 6.330848 s | 630,956 KiB | 631,252 KiB | 236,388 KiB | 236,612 KiB |

All seven new per-function SHA-256 digests exactly match the prior accepted v1. The bar-integrity synthetic fixture still contains 998,002 observation DTOs against 1,000,000 expected slots; its injected missing/duplicate/conflict/invalid cases mean the difference is not a missing-bar count.

### Decision

- **Volatility memory:** peak increment fell from 375,204 to 131,392 KiB, a **65.0% reduction**. Process peak fell by 243,748 KiB (about 24.2%). Runtime was effectively unchanged at about 11.675 seconds; Decimal logarithms remain the dominant measured work. Do not claim a speedup.
- **Bar integrity:** peak increment fell from 372,968 to 215,080 KiB, a **42.3% reduction**. Process peak fell by 157,936 KiB (about 12.0%), and median runtime improved by **19.8%**.
- Unmodified functions showed small timing/RSS movement in either direction. No functional output changed.

Implementation is commit `8c5e3364f63ddd4d7a2d57e141351b8801ffc4f7`; regression tests are commit `bc1a50931c14192fcf228c70ecaf233c5ae7fb0e`. The seven-function pure-analysis synthetic 1m gate is accepted with exact digest parity. This does **not** accept bounded source adapters, CSV/gzip/DuckDB ingestion throughput, production normalized data, a LIVE report, concurrency, or any SLO. Input DTOs are still materialized.


## 17.50 Family-specific bounded source-adapter design review (2026-11-19)

**Status: design review only. No additional adapter, normalized source table or production worker is implemented by this section.** The design is grounded in the committed HFM v1.06 collector and xauusd.market-state.v1 snapshot-exporter contracts. Only HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD is an admissible real-data scope. The active collector and its Common Files remain untouched.

### Existing foundation: do not rebuild it

The repository already has the canonical strict logical CSV reader (csv_records.py), the tick-specific read-only SQLite/archive snapshot adapter (catalogue_snapshot.py), the DuckDB source-admission state machine (source_admission.py), exact v1 tick conversion (tick_fact_storage.py) and the bounded transaction callback (tick_archive_writer.py). The latter streams one immutable tick gzip object, hashes the same decompressed stream consumed by the CSV parser, validates the accepted byte prefix, converts records, flushes sequential Appenders in batches no larger than 4,096 and verifies transaction-visible rows before returning. source_admission.apply_snapshot() owns the transaction and validates the callback result.

These are a proven tick-only path and reusable design evidence, not a production orchestration worker. ingest.py still performs raw archive/catalogue work; the tick callback is not wired as an end-to-end production normalized-ingestion service. Do not replace or widen the exact tick contracts merely to make the other families fit.

### Source-family inventory and identity rules

| Family | Current source contract | Occurrence/semantic identity and special handling |
|---|---|---|
| Tick observations | ticks_XAUUSD_YYYYMMDD_HH.csv; exact ordered 25-column v1 schema | Existing source occurrence key (source_epoch_id, data_record_ordinal). Keep same-millisecond and identical-looking rows as separate occurrences. Existing tick writer/converter is authoritative. |
| Poll metrics | tick_poll_metrics.csv; exact ordered 25-column collector schema | CSV ordinal is the stored occurrence key. Retain poll_sequence and batch_sequence as domain fields/checks, not replacement primary keys. returned_count is not rows_persisted; preserve cursor/boundary/error/cap/outcome fields. |
| Quote snapshots | quote_snapshots.csv; exact ordered 20-column schema | CSV ordinal is the occurrence key; retain symbol and poll sequence. Empty quote values are nullable only when the explicit status permits them; never coerce missing prices to zero. |
| Clock samples | clock_samples.csv; exact ordered 10-column schema | CSV ordinal plus observed poll sequence. Keep calculated server, last-quote, GMT and local clocks separate. Calculated server time is not independent UTC proof; terminal permission flags are observations, not trade authority. |
| Completed bars | Per-timeframe/date bars_*.csv; exact ordered 12-column schema | CSV ordinal is the source sighting. Canonical bar identity is symbol/timeframe/server open time, but every source appearance remains a sighting. Preserve historical-seed and completion flags. |
| Forming-bar samples | forming_bars.csv; exact ordered 13-column schema | Each CSV row is a sampled observation with its own sample time. It is not a completed candle and cannot satisfy an expected completed-bar slot. Never merge it into completed-bar facts. |
| Session schedule | sessions.csv; exact ordered 8-column schema | Each row is a run-scoped weekly schedule observation identified by CSV ordinal, with symbol/session type/day/index as domain fields. It is not evidence that the market actually traded throughout the interval. |
| Symbol specifications | symbols.csv; exact ordered 35-column schema | Each row is a time-stamped specification observation. Preserve reason and spec_fingerprint; do not retrospectively apply today's tick size, contract size or trading rules to older observations. |
| Collector events | events.csv; exact ordered 15-column schema | CSV ordinal is occurrence identity. Keep event code/detail, clocks, poll/batch and interval references. A parseable over-wide historical row can be retained as a rejected occurrence with its exact archive/ordinal provenance; do not repair or reserialize the source. |
| Manifest history | manifest.csv; ordered field,value rows | Treat it as an append-only ordered log, not a dictionary. Repeated run_status and tick-stream transition keys are history. Preserve every row ordinal and validate key-specific repeat rules before deriving a current projection; no silent last-write-wins. |
| Exporter snapshots | Immutable JSON xauusd.market-state.v1 objects, separately published and catalogued | A snapshot is a whole immutable object bound by snapshot ID, SHA-256, byte length, schema version and broker identity. Reject duplicate JSON keys and non-finite values. Nested arrays use parent snapshot identity plus stable JSON Pointer/array position; CSV logical ordinals do not apply. |

The exact ordered header definitions remain authoritative in the collector source, schema contracts and tests. Filename patterns alone are not admission proof. Run identity, LIVE environment, HFM server, exact XAUUSD scope, object hash/history and the family header/schema must all agree. Files without an in-row symbol inherit symbol scope only from a verified run manifest, never from a guessed filename.

### Common adapter envelope, family-specific conversion

A CSV adapter should consume CsvRecord values lazily from read_csv_records() and emit a common provenance envelope plus one family-specific typed observation. The envelope records source namespace/family contract version, fully qualified run ID, source-relative path, source epoch, source object ID and SHA-256, header fingerprint, one-based data_record_ordinal, and optional physical line span for diagnostics. The row ordinal is the stable occurrence identity for append-aware files; physical line numbers are not.

Each family owns its exact ordered headers, field types, nullable-field rules, timestamp basis, domain identity checks, quality rules and output model. Do not build a generic permissive dictionary-to-fact converter. Keep raw broker/server timestamp strings and explicit time-basis labels; use Decimal for prices/volumes requiring decimal semantics; parse integers and booleans strictly; never default an absent value to zero.

Use the following failure boundary consistently, with per-family exceptions explicitly declared:
- Wrong run/environment/symbol, unsafe path, wrong ordered header, duplicate header, invalid UTF-8, malformed CSV quoting, gzip CRC/hash/size mismatch, or source-history/prefix contradiction blocks or quarantines the source object. No facts or checkpoint advance.
- A complete, unambiguously delimited logical row with valid width but invalid typed/domain values is a REJECTED occurrence with issue codes and no usable fact.
- A row with missing/surplus cells may be retained as a REJECTED occurrence only when the strict parser has assigned an unambiguous logical ordinal and the family contract defines how the malformed payload is represented. It must never become a partially populated plausible fact.
- A malformed quoted stream whose logical record boundary cannot be established blocks the object; do not guess later ordinals.
- A non-terminated incomplete final append tail may be deferred under an explicit family contract, with observed and complete counts kept separate. It is not a quality occurrence or fact until completed.
- Known but degraded source evidence remains visible as DEGRADED; it must not be silently dropped or relabelled ACCEPTED.

The existing csv_records.py already counts blank and multiline logical records and exposes missing/surplus fields. Keep its data_record_ordinal authority. DuckDB native CSV ordinality remains prohibited as an identity source.

### Bounded streaming and transaction contract

The family adapter boundary must not materialize a source file's rows. Read one immutable source object at a time, parse/convert one logical row at a time, retain at most one configured batch (initial ceiling 4,096 occurrences), and flush family-specific Appenders sequentially on the same DuckDB connection. Use one owning writer process and the existing database sidecar-lock lifecycle. Facts, source-occurrence quality, admission events and accepted source checkpoints must commit in one transaction. A parser, conversion, CRC, provenance, Appender or result-verification failure rolls back all family rows and admission/checkpoint state. Persisted-row re-query must prove exact ordinal coverage, source object/hash provenance and accepted/degraded/rejected-to-fact relationships before commit.

For append-aware files, preserve the path epoch and exact raw-byte prefix verification. Only the exact newly appended logical ordinals are inserted; previously accepted ordinals are validated but never replayed as new occurrences. Reversion, shrink, prefix change/unknown history and new epochs follow the existing source-admission quarantine/reconciliation state machine. Do not split gzip CSV on physical newlines or assume an ordinal filter makes compressed suffix I/O cheap.

For JSON snapshot objects, use a separate object-level verifier and schema-bound adapter. Do not force JSON objects into CSV source-path epochs or invent CSV ordinals for nested values. Store each extracted nested observation with its parent snapshot object/hash and deterministic JSON Pointer/array index. JSON schema validation does not replace byte/hash/size verification or HFM LIVE scope checks.

### Plan challenge and delivery order

**What breaks:** treating poll sequence as source identity; deduplicating equal timestamps; treating empty quote values as zero; interpreting TimeTradeServer as UTC; using current symbol specifications historically; allowing a forming bar to satisfy a completed-bar slot; converting manifest history to a last-value dictionary; fixing malformed events in place; conflating broker inactivity with missing collection; or advancing an append checkpoint before every row occurrence and fact is transactionally verified.

**What is overkill:** a plugin framework, event bus, multiple DuckDB writers, Kafka, persistent Parquet mirrors or a new archive service. The local single-writer/immutable-archive design already fits the measured need.

**What is not yet proven:** normalized table models and constraints for each non-tick family; the generic source-object/context/result interface; family-specific row quality/nullability rules; source-epoch semantics for JSON snapshots; and cross-family join/coverage invariants. Do not code the adapters until these contracts are reviewed and their failure matrices are written.

Recommended sequence:
1. **Completed in §17.49:** the volatility/bar-integrity allocation changes passed focused and full host tests plus all seven 1m three-repeat profiles with exact digest parity. Keep those formulas and formula versions unchanged while using the freed memory headroom for subsequent adapter work.
2. Freeze exact v1.06 CSV header/schema constants and family-specific test fixtures from the exporter/collector contract. Start with poll metrics and events because they directly qualify tick collection and explain known source-quality exceptions.
3. Define a small shared source-occurrence envelope and a generic verified-object/write context only after comparing it against the tick callback. Preserve compatibility with the current tick tests; avoid a broad table migration.
4. Implement and test one family at a time, including logical ordinals, malformed rows, nullability, timestamp basis, prefix append/replay, rejected/degraded counts, transaction rollback and SIGKILL restart.
5. Add completed bars, forming samples, quote snapshots, clocks, sessions, symbol specifications and ordered manifest history as separate contracts. Add JSON snapshots last with parent-object/JSON-Pointer lineage.
6. Only after all needed families pass, integrate a serialized production orchestration worker. Production research.duckdb creation, a LIVE descriptive report and any throughput/freshness SLO remain separate approval gates.

**I/O review note:** catalogue_snapshot._verify_object() currently performs a full gzip hash/size pass and a separate CSV-parse pass; the transactional tick writer then reopens and verifies/parses the object while loading it. This is defensible preflight plus transaction-time revalidation, but the preflight's two passes are avoidable duplication. A future shared scanner should hash and parse the same preflight stream in one pass, then retain the writer's independent transaction-time revalidation. Measure this change and preserve CRC/EOF, exact counts, prefix checks and file-identity/TOCTOU protections. Do not remove the transaction-time verification to save a read.

No production database, active collector/runtime, Common Files source object, alternative instrument/environment, model-training or broker-execution permission is granted by this design review.

## 17.51 Analysis formula audit and versioning decision (2026-11-19)

**Decision: retain all seven descriptive v1 formulas. Do not change the outputs or formula-version identifiers without a separately specified and tested metric version.** The current formula set is a first measurement layer, not a complete volatility model, signal set or trading strategy.

### Current v1 definitions and boundaries

| Measurement | Current v1 definition | Correct interpretation / boundary |
|---|---|---|
| Tick frequency | Accepted tick events divided by the union of verified coverage seconds; quote-update events are also counted separately | Event activity rate on verified coverage, not a rate inferred from first/last tick wall-clock span. |
| Spread distribution | (s_i=ask_i-bid_i) on accepted valid Bid/Ask update observations; nearest-rank distribution quantiles; spread points = price spread / supplied time-valid tick size | Describes observed quoted spread; tick size must come from the correct time-valid symbol specification. |
| Quote gaps | (g_i=t_i-t_{i-1}) between accepted valid quote updates within the same verified interval | Inter-arrival distribution only. It excludes the left/right censored quiet time at interval boundaries and must not be labelled total market inactivity. |
| Realized log volatility | (r_i=ln(P_i/P_{i-1})), (RV=sum_i r_i^2), (sigma=sqrt{RV}), with price samples grouped by verified interval | Unannualized event-time realized volatility over eligible quote/last updates. Default midquote is (bid+ask)/2. It is not a fixed-horizon or annualized estimate. |
| Session summary | Accepted ticks / verified covered session seconds, plus quote-update counts and nearest-rank spread statistics | Uses caller-supplied broker-time windows; it does not infer London/New York session names or fabricate timezone conversion. |
| Bar integrity | Expected completed-slot comparison with OHLC validity, source-order, duplicate and conflict classification | A source-quality measurement, not a volatility/price-action estimator. Expected slots require an independently verified closure-aware calendar. |
| Clock consistency | Descriptive server-minus-GMT, local-minus-GMT and calculated-server-minus-last-quote offsets; endpoint change / elapsed GMT hours for the current drift estimate | Raw naive clock comparisons only. The endpoint slope is sensitive to outliers and is an estimate, not UTC proof or a calibrated clock-drift model. |

The current volatility formula is the standard realized-variance construction for a sequence of observed log returns. The implementation calculates it on explicit eligible quote updates and does not annualize it. Keep the existing identifier `realized-log-volatility-v1`. Its interpretation must include sample count, coverage duration, price basis and quality exclusions.

### Why tick-by-tick volatility is not enough

High-frequency observed prices can contain market-microstructure noise. Ordinary realized variance can be sensitive to very frequent sampling; midquotes reduce direct transaction bid/ask bounce but do not eliminate quote revisions, discreteness or other quote noise. The realized-kernel literature develops estimators designed to handle market frictions and serially dependent noise; see Barndorff-Nielsen, Hansen, Lunde and Shephard (2008), DOI 10.3982/ECTA6495, and the practical trades/quotes treatment (2009), DOI 10.1111/j.1368-423X.2008.00275.x. The foundational realized-volatility framework is Andersen, Bollerslev, Diebold and Ebens (2001), DOI 10.1016/S0304-405X(01)00055-1.

### Recommended complementary estimator, not a replacement

After the non-tick source adapters are implemented and an admitted HFM LIVE sample has sufficient verified quote coverage, define a separate fixed-time sampled midquote estimator:

1. For each verified interval, define a broker-server-time grid with explicit spacing (Delta) (candidate sensitivity sweep: 1 s, 5 s, 15 s and 60 s).
2. At each grid time (	au_k), select the latest accepted valid midquote observed at or before (	au_k), only if its age is within an explicit caller-supplied maximum quote age.
3. If a quote is stale, invalid, absent or crosses a verified-coverage boundary, mark the sample unavailable and break the return chain. Do not interpolate through the gap or carry a stale quote indefinitely.
4. For consecutive valid grid samples, calculate (r_k=ln(P_k/P_{k-1})), (RV_Delta=sum_k r_k^2), and (sigma_Delta=sqrt{RV_Delta}). Retain the actual eligible grid count and covered duration. Do not annualize until the horizon and annualization convention are explicit.
5. Compare the fixed-grid estimates across (Delta), with the existing event-time v1 and, if the data quality/sample size justify it, a realized-kernel or other noise-robust benchmark. Freeze the method, parameters and formula version before comparing future observations.

This is an additional measure with a different sampling contract. It must not overwrite v1. A robust clock-drift estimator (for example, a Theil-Sen slope of server-minus-GMT offset against elapsed GMT time) is another future v2 candidate, but requires sufficient clock observations and an outlier/quality policy before implementation.

### Immediate conclusion

No formula change is approved in this step. Preserve v1 and its digests, collect and admit real HFM LIVE XAUUSD observations, then assess sampling sensitivity and noise on the actual quote stream. A more sophisticated estimator is useful only if it answers a defined question and can be validated against source quality and coverage.


## 17.52 Phase-1 typed collector CSV adapters: poll metrics and events (2026-11-19)

**Decision:** the first non-tick archive adapters are the v1.06 collector's tick_poll_metrics.csv and events.csv. These are operational evidence, not market-price observations. Poll rows qualify whether a CopyTicks request returned data, hit its cap, failed, paused or persisted its result. Event rows explain collector state changes and quality exceptions. Neither family is a substitute for the tick stream.

### Exact source contracts

Admission is scoped to LIVE|HFMarketsKE-Live2|<source_run_id> and the exact XAUUSD research run. Each family has its own source namespace and path allow-list. tick_poll_metrics.csv and events.csv may be nested under the run directory, but no other filename or environment is admitted. The ordered CSV header must match the collector's v1.06 contract exactly. A header reorder is a source-contract change, not a harmless CSV variation.

tick_poll_metrics.csv has these 25 ordered columns:

run_id, poll_sequence, symbol, batch_sequence, requested_from_msc, requested_count, cursor_initialized_before, cursor_msc_before, cursor_occurrences_before, call_started_server_time_calculated, call_finished_server_time_calculated, call_started_gmt_time, call_finished_gmt_time, started_monotonic_us, finished_monotonic_us, duration_us, returned_count, copy_error, api_status, boundary_status, batch_capped, cursor_msc_after, cursor_occurrences_after, rows_persisted, outcome.

events.csv has these 15 ordered columns:

capture_server_time_calculated, last_quote_server_time, capture_gmt_time, capture_local_time, calculated_server_minus_gmt_seconds, last_quote_lag_ms, clock_quality, poll_sequence, code, symbol, detail, run_id, batch_sequence, interval_start_msc, interval_end_msc.

run_id is required on both families and must match the catalogue run identity. Poll metrics also require symbol=XAUUSD. Event symbol is descriptive and may be empty or contain a collector key such as a symbol/timeframe label; do not incorrectly force it to equal XAUUSD. Event detail and symbol preserve empty values. Event codes are not restricted to a frozen enumeration so newly introduced collector events remain observable.

### Occurrence identity and raw meaning

The canonical row identity remains (source_epoch_id, data_record_ordinal), together with source object ID and SHA-256 provenance. poll_sequence, batch_sequence, event code, interval milliseconds and symbol are domain attributes only. They must never become primary keys, upsert keys or deduplication keys. The same poll can legitimately emit more than one event, and distinct source records must remain distinct even when all domain fields match.

Server-calculated, last-quote, GMT and local clock columns are retained as their original naive broker/host timestamp strings. Monotonic microseconds and reported duration remain source integers. Do not silently convert server time to UTC, infer a local timezone, or recompute source duration and replace the reported value. The event interval endpoints are retained independently; zero and asymmetric endpoints can describe an invalid or partially known event boundary.

### Typed facts and quality policy

The two families use separate typed fact tables and separate occurrence-quality ledgers. Both ledgers use source_epoch_id, positive data_record_ordinal, source_object_id, source_sha256, quality_status (ACCEPTED, DEGRADED, REJECTED) and deterministic issue_codes_json. Fact tables contain only complete rows whose conversion is accepted or degraded. A rejected complete row stays represented in its quality ledger and immutable raw source but has no typed fact row.

Poll metrics use exact booleans (true/false), strict base-10 integers and exact YYYY.MM.DD HH:MM:SS timestamp text. requested_count must be positive; returned_count is -1 only for an API error and otherwise lies in [0, requested_count]; counts, cursor values, errors and persisted-row counts cannot be negative; persisted rows cannot exceed returned rows; monotonic finish cannot precede start; and duration_us must equal the monotonic difference. Empty/error API outcomes, partial API errors, capped batches, unverified cursor boundaries, persistence failures and unknown status labels remain visible and are classified as degraded when their typed values are coherent. Contradictory combinations or unrepresentable values are rejected rather than silently normalized.

Events require four syntactically valid source timestamp strings, signed clock offsets, non-negative poll/batch/interval counters, a non-empty event code and exact run_id. Unknown clock_quality labels are retained as degraded evidence; event codes and descriptive text are not dropped merely because they are new. Invalid typed values are rejected when occurrence identity remains unambiguous. The family-specific converters must not turn empty fields into zero or unknown labels into fabricated known values.

### Append, partial-tail and transaction rules

The adapters reuse the canonical logical CSV ordinal parser. Every complete logical record, including duplicate-looking records, receives the next ordinal. A single incomplete terminal record is not a fact; it remains represented in the immutable object digest/observed-row count and may become complete in a later append revision. An incomplete non-terminal row, blank logical row, surplus fields, invalid UTF-8, malformed non-terminal quoting, wrong header, wrong source identity, gzip CRC/EOF failure or unsafe archive history quarantines the source path. A malformed but complete-width row with invalid typed values can be REJECTED without losing its ordinal.

For each baseline, append or quarantine reconciliation, the writer must parse and hash the complete current decompressed object, independently verify the accepted raw-byte prefix, verify archive file identity before/after open, check gzip EOF/CRC, exact row/header counts and typed persisted rows, and append only the unaccepted ordinal suffix. Do not trust the preflight prefix result as a replacement for transaction-time verification.

Writes remain inside the caller-owned source-admission transaction. The writer owns no commit or checkpoint movement. Use one writer process, one source object at a time, one row conversion at a time, a maximum of 4,096 pending occurrence/fact rows, and sequential Appenders on each DuckDB connection. Persist source facts, quality ledgers, admission events and the accepted checkpoint atomically. A crash must not leave a checkpoint ahead of its facts.

### Implementation boundary and challenge

Reuse the existing csv_records.py ordinal authority, SQLite read-only catalogue snapshot and source_admission.py state machine. Generalize only the verified-source descriptor and catalogue verifier seams required for these two contracts; preserve the existing tick writer's public function, tick tables and current behavior. Add explicit poll and event converters, typed DDL, bounded archive writers, and tests for baseline, no-op, append, exact-prefix verification, duplicate domain values, rejected rows, degraded rows, partial tails, malformed source structure, transaction rollback and persisted-row verification.

Do not build a plugin registry or a generic event bus. Do not merge the two fact families into one nullable mega-table. Do not infer tick continuity from poll metrics. Do not count empty CopyTicks polls as market ticks. Do not change the MT5 collector/exporter, active terminal or Common Files. This phase does not integrate a production worker, create research.duckdb, claim a live report or authorize a strategy/model.


## 17.53 Poll-metrics and collector-events adapter implementation (2026-11-19)

**Code status:** the first two auxiliary collector CSV adapters are now implemented on this branch. **Validation status: PASS on the pinned host (2026-11-19; see §17.54).** Do not mark them accepted until the focused and full research test commands below pass with ResourceWarnings visible.

### Added implementation

- research/tools/xauusd_market_data/collector_csv_contracts.py defines the existing tick family plus distinct poll-metrics and collector-events namespaces, exact path suffixes and the exact ordered v1.06 headers (25 and 15 fields).
- collector_csv_common.py supplies canonical int64 decimal parsing, exact lowercase booleans, strict source timestamp syntax, run identity validation and stable issue-code serialization. Time text remains naive source text; no timezone conversion occurs.
- catalogue_snapshot.py now selects the explicit family contract for source-path admission and archive preflight. The tick path retains its prior default header behavior and its public writer has not been replaced. The two new families require exact ordered headers; event symbol is payload and may be empty or timeframe-qualified.
- tick_poll_metrics_storage.py defines tick_poll_metrics and tick_poll_metric_occurrence_quality, with source-order facts and the collector's count/cursor/timing/status invariants.
- collector_events_storage.py defines collector_events and collector_event_occurrence_quality. Event codes stay open-ended; empty symbol/detail are preserved; unknown clock-quality labels and incoherent clock cross-check labels remain DEGRADED evidence.
- auxiliary_csv_writer.py is intentionally limited to those two contracts. It streams one gzip object, assigns logical ordinals, rechecks the complete SHA-256/size/EOF/CRC and accepted byte prefix, checks file identity before/after open, buffers at most 4,096 occurrences, uses sequential Appenders, and verifies persisted quality/fact ranges. It does not commit or move a checkpoint; source_admission.py owns that transaction.
- tests/test_auxiliary_collector_csv_adapters.py adds 17 tests for the contracts, preflight, converters, source outcomes, baseline/no-op, duplicates, append, changed-prefix rollback, terminal partial tails, UTF-8 and gzip corruption rollback, malformed short/surplus rows, run mismatch and rejected complete rows.

### Deliberate boundaries

The poll metrics are one row per collector CopyTicks attempt, not market ticks. Empty polls are retained as operational observations and never counted as tick observations. Neither poll metrics nor events may establish tick continuity, fill tick gaps or create prices. Event code, poll sequence, batch sequence, timestamps and interval values are domain attributes, never occurrence keys. Occurrence identity remains (source_epoch_id, data_record_ordinal) with object/hash provenance.

Only complete, typed ACCEPTED/DEGRADED rows create facts. A complete but semantically invalid row retains its occurrence and becomes REJECTED without a fact. Structural ambiguity, wrong run identity, wrong header/order, malformed encoding/quoting, gzip/CRC failure, unsafe path or changed accepted prefix blocks/quarantines the source path. A single unterminated terminal append tail is deferred and does not create a fact.

### Pinned-host validation gate

Use the pinned research virtual environment. Commands are terminal-only; bytecode writes are disabled and temporary database fixtures self-clean:

~~~bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_auxiliary_collector_csv_adapters.py' -v

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_catalogue_snapshot.py' -q

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_tick_archive_writer.py' -q

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_source_admission.py' -q

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_*.py' -q
~~~

The focused adapter module passed 17/17; after the catalogue verifier mock was updated for the optional family-contract argument, catalogue snapshot passed 31/31 and the complete research suite passed 399/399. Exact host evidence is recorded in §17.54. A test pass on synthetic fixtures would prove software behavior only, not HFM LIVE ingestion, archive discovery/cadence, production DuckDB operation or a report. These adapters are not yet wired into a production worker. The MT5 collector/exporter, terminal, Common Files, tick formulas and market-analysis outputs were not changed. No research database or live data file was created.

## 17.54 Poll-metrics and collector-events adapters: pinned-host acceptance (2026-11-19)

The first two auxiliary collector CSV adapters have passed their synthetic software regression gate on the pinned HFM research host.

- Adapter-specific tests: **17/17 passed** in **0.671 seconds**.
- Catalogue snapshot regression: **31/31 passed** in **0.170 seconds** after commit `e8de9ff11ec2e5694bbeef97d0cd5495ae6f4e2f` updated the test verifier callback to forward the optional source-family contract.
- Complete research suite: **399/399 passed** in **22.916 seconds** at the same branch state.
- The catalogue and full-suite commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted.

The printed malformed-UTF-8 `ERROR run=...` line is expected negative-path output from the dry-run error test. It confirms invalid UTF-8 input is rejected; the unittest process ended with `OK`. It is not a test failure.

This is operator-run host evidence, not CI. It validates the focused adapter contracts and their regression compatibility with the existing catalogue, tick writer, source admission and analysis tests. It does **not** demonstrate HFM LIVE ingestion, complete collector coverage, source freshness/cadence, production worker dispatch, a populated production `research.duckdb`, a descriptive LIVE report, or an ingestion/freshness SLO. No collector source, running MT5 terminal, Common Files object, raw archive, LIVE dataset or production research database was changed by this test run.

The subsequent implementation and pinned-host acceptance gate was the narrow source-family callback dispatcher. Its plan challenge, implemented code and passing operator-run host evidence are recorded in §17.55. The dispatcher remains restricted to the legacy tick writer plus the two validated auxiliary families.

## 17.55 Source-family writer dispatch: design review and plan challenge (2026-11-19)

**Status: implementation and pinned-host validation PASS.** The callback selector and integration tests are in `research/tools/xauusd_market_data/source_family_dispatch.py` and `tests/test_source_family_dispatch.py`. This remains a callback building block, not a production worker. The poll-metrics and collector-events adapters have passed their synthetic host regression gate (§17.54). This slice connects their existing callbacks to the already-transactional source-admission seam. It does not start LIVE ingestion.

### Narrow implementation contract

The committed `source_family_dispatch.py` is a deliberately small callback selector:

1. Resolve `FactWriter` from the exact `SourcePathKey.source_namespace`, never from filename suffix, row payload, symbol text or a guessed family.
2. Keep exactly three supported writer routes: the existing `hfm-mt5-ticks-v1` route to `write_tick_archive_facts`; `hfm-mt5-poll-metrics-v1` to `write_tick_poll_metrics_archive_facts`; and `hfm-mt5-collector-events-v1` to `write_collector_events_archive_facts`.
3. Export one callback with the existing `FactWriter(db, context) -> FactWriteResult` signature so callers can pass it unchanged to `source_admission.apply_snapshot()` and `reconcile_quarantine()`.
4. Expose one idempotent schema initializer that calls `initialize_state(db)` first, then the existing tick, poll-metrics and collector-events fact-schema initializers. Do not make a production database or open a connection inside this module.
5. An unknown or missing namespace raises a specific error. There is no tick fallback, permissive suffix match, dynamic plugin loading or implicit schema creation during a write.

### Plan challenge

**What breaks:** routing by filename instead of the namespace already validated by `catalogue_snapshot`; mapping an events source to the poll converter/table; using a generic converter with the wrong column order; treating an auxiliary path as ticks; advancing the checkpoint before the callback result is validated; or catching a writer error and returning a fake successful result. Every route must return its real `FactWriteResult` to `apply_snapshot`, which remains responsible for identity/count/range validation and atomic commit/rollback.

**What is overkill:** a plugin registry, entry-point discovery, dependency injection framework, class hierarchy, event bus, separate database transaction, second checkpoint manager, or a new abstraction around the already-compatible `FactWriter` callback. The three-way explicit mapping is enough.

**What is missing / still not authorized:** there is no serialized consumer that combines `build_path_snapshot()`, checkpoint lookup and `apply_snapshot()` into a production worker. The raw `ingest.py` is still archive/catalogue ingestion and must not be modified to pretend it is the normalized loader. The dispatcher is a tested callback building block, not proof that any file is being loaded. A future worker needs its own design, writer-lock lifecycle, recovery, dry-run/observability and LIVE operator gate.

### Host validation required before accepting dispatch

The new dispatch module defines six tests in `test_source_family_dispatch.py`: exact route identity, unknown namespace rejection, idempotent schema initialization, poll baseline/append through `apply_snapshot`, events baseline/append through `apply_snapshot`, and full baseline rollback after a gzip CRC failure occurring after a 4,096-row Appender flush.

Run from the repository root on the pinned host:

~~~bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_source_family_dispatch.py' -v

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_*.py' -q
~~~

Pinned-host operator validation passed on 2026-11-19: `test_source_family_dispatch.py` passed **6/6 in 0.848 seconds**, and the complete warning-visible research suite passed **405/405 in 23.275 seconds**. Both runs used `-B -W always::ResourceWarning`; no ResourceWarning was emitted. The printed malformed-UTF-8 `ERROR run=...broken-live-run` line is expected negative-path output from the dry-run invalid-input test; the suite completed with `OK`. This is synthetic software regression evidence, not CI and not market-data acceptance. It does not authorize a production worker or HFM LIVE ingestion.

No quote, clock, completed/forming bar, session, symbol specification, manifest or JSON snapshot family is added to this dispatcher. No active collector, MT5 terminal, Common Files, raw archive, production research database, formulas or market-analysis outputs are changed by this implementation.


## 17.56 Quote-snapshot adapter: design decision and acceptance boundary (2026-11-19)

**Decision: implement the quote-snapshot CSV family as the next bounded adapter. Defer clock-sample ingestion until ordered manifest history has been validated.** This is a design decision, not an implementation or data-ingestion acceptance claim.

### Exact source contract

The source is the v1.06 collector's run-local `quote_snapshots.csv`, namespace `hfm-mt5-quote-snapshots-v1`, with exactly these 20 ordered columns:

```text
poll_sequence
symbol
capture_server_time_calculated
last_quote_server_time
capture_gmt_time
capture_local_time
calculated_server_minus_gmt_seconds
last_quote_lag_ms
clock_quality
tick_time_server
tick_time_msc_server
quote_age_calculated_ms
bid
ask
spread_price
last
volume
volume_real
tick_flags
status
```

The in-row `symbol` must be exactly `XAUUSD`. This family has no in-row `run_id`; source-run identity is bound by the verified `SourcePathKey`, SQLite catalogue run row, safe run-relative path, immutable source object and source-path epoch. The adapter must not fabricate a CSV run_id column or weaken run identity for existing families. Make the contract's absent row-level run-id explicit and make the catalogue parser enforce row identity only where the family contract declares an in-row field.

The namespace, exact filename, ordered header, LIVE / HFMarketsKE-Live2 run metadata, XAUUSD row symbol, object hash/size/CRC, logical record count, header fingerprint and accepted raw-byte prefix must all agree. The path or filename alone is not authorization.

### Quote and clock semantics

The collector samples `SymbolInfoTick` and records four distinct naive wall clocks: calculated server time (`TimeTradeServer`), last-quote server time (`TimeCurrent`), GMT and local time. Preserve their original strings and explicit names. The calculated server-minus-GMT value is an observed estimate, not proof that server time is UTC; do not relabel or convert any of these values to UTC.

For `status=missing`, accept only the collector's exact no-tick sentinel: empty tick time and price fields, zero tick-time milliseconds, age -1, zero integer volume/flags, and empty real volume. Normalize unavailable tick fields to SQL NULL, not fabricated zero prices or a zero spread. A `missing` status with contradictory populated/invalid tick fields is REJECTED.

For `status=quote_observed` or `status=future_tick`, require a complete typed quote. Parse price/volume decimals without float conversion or rounding; require positive bid, ask not below bid, spread equal to ask minus bid, non-negative last/volume/flags and internally consistent timestamp/age fields. `quote_observed` requires non-negative calculated quote age. `future_tick` preserves the observed future timestamp and is DEGRADED, never silently clamped to zero or dropped. Unknown status or impossible/incomplete quote payload is REJECTED. Known clock-quality/lag contradictions are retained as DEGRADED with issue codes, not rewritten.

Occurrence identity is `(source_epoch_id, data_record_ordinal)` plus source object/hash provenance. `poll_sequence` and symbol are domain fields, not deduplication keys. Repeated or equal-looking quote observations remain separate source occurrences.

### Reuse, transaction and test boundary

Reuse `csv_records.py`, the generic verified CSV source writer, `source_admission.py` and the exact namespace dispatcher. Add a dedicated typed quote fact table and quote occurrence-quality table. Do not add a generic mega-table or new writer framework. The writer must stream one immutable object, convert one logical record at a time, retain no more than 4,096 pending occurrences, flush sequential Appenders and return a `FactWriteResult` to the existing caller-owned transaction. It must never commit, change checkpoints or update the SQLite catalogue. Full gzip EOF/CRC, SHA-256/size, exact header and old-prefix verification and persisted occurrence/fact lineage checks remain mandatory. Any parse, source-identity, converter, Appender or persisted-range failure must roll back quote facts, quality rows and admission/checkpoint state together.

Focused tests must cover exact ordered header parity with the v1.06 MQL5 writer, namespace/path/run scope, no in-row run-id handling, exact XAUUSD row identity, quote-observed, exact missing sentinel to NULL, future-tick degradation, clock-label contradictions, invalid/mixed missing payload rejection, baseline/no-op/append ordinals, duplicate poll-sequence preservation, prefix mismatch, malformed UTF-8/CSV and gzip CRC rollback including a failure after an Appender flush. The existing tick, poll and event writer behavior and tests must remain unchanged.

### Why clock samples are deferred

The v1.06 `clock_samples.csv` has ten columns but neither `symbol` nor `run_id`. Its scope is inherited from the collector run's `manifest.csv`, specifically the ordered `configured_symbols` value. Current catalogue run metadata verifies LIVE mode and server but does not independently expose or validate the configured symbol list. Accepting clock rows before manifest history is parsed and verified could attach a multi-symbol run's unscoped clock observations to XAUUSD by assumption.

Therefore do not register or ingest `clock_samples.csv` in this slice. First implement ordered manifest-history verification, including exact run identity, collector version, LIVE account mode, exact server and an unambiguous configured-symbol list containing only `XAUUSD`. Then the clock adapter may consume that verified run-level scope. This is a correctness dependency, not an arbitrary sequencing preference.

### Explicit non-acceptance

This design does not authorize edits to the active MT5 collector, a running terminal, Common Files, the raw archive or production research database. Synthetic adapter tests are software evidence only. No production ingestion worker, LIVE ingestion, normalized production store, descriptive LIVE report, throughput/freshness SLO, strategy research or broker execution is accepted by this slice.


### Quote adapter implementation staging (2026-11-19)

The v1.06 quote contract, path-bound run-id handling, catalogue preflight support, typed fact/quality schema, bounded writer wrapper, exact namespace route and focused regression tests are committed at `8015aed75ebe8f76bf63361fbda4beac8cbf06a4`. The fact table remains an exact 20-column projection of the CSV; run identity is retained by its source-epoch foreign key to the complete source-path key, not by inventing a 21st CSV-derived value.

**Pinned-host software validation: PASS (2026-11-19; see §17.57).** The 405/405 result predates this adapter and is not quote-adapter evidence. The operator subsequently pulled the dispatcher-import fix at `4d7c1513789746cb79807a935571305a820285e3`; quote-focused, dispatcher-focused and full warning-visible gates all passed. This remains synthetic software acceptance, not ingestion of HFM LIVE quote snapshots.


## 17.57 Quote-snapshot adapter: pinned-host validation PASS (2026-11-19)

The operator pulled branch `work/xauusd-snapshot-exporter-20261116` through commit `4d7c1513789746cb79807a935571305a820285e3`, which fixes the missing quote-namespace import in `source_family_dispatch.py`. The first attempt at the preceding implementation head failed at module import before any quote test executed; no test result was counted from that attempt. The corrected branch state passed all requested gates on the pinned Ubuntu research host using the project's pinned Python environment.

| Test gate | Result | Time |
|---|---:|---:|
| `test_quote_snapshot_adapter.py` | **14/14 passed** | 1.348 s |
| `test_source_family_dispatch.py` | **6/6 passed** | 0.700 s |
| Complete `test_*.py` research suite | **419/419 passed** | 23.003 s |

All commands used `-B -W always::ResourceWarning`. No ResourceWarning was emitted. The printed malformed-UTF-8 `ERROR run=.../broken-live-run` line and the corresponding one-error dry-run summary are expected output from the negative-path test; the complete unittest run ended `OK`.

**Accepted by this gate:** the exact 20-column quote-snapshot contract; path-bound run identity without inventing an in-row `run_id`; strict symbol/Decimal/timestamp/nullability and missing-sentinel behavior; degraded future-tick handling; ordinal-based append identity; transactional rollback after CRC failure; and registration of the quote writer in the exact four-family dispatcher. The complete regression suite also confirms compatibility with the existing tests.

**Not accepted:** HFM LIVE quote ingestion, production source scanning/orchestration, a production DuckDB database, live quote coverage, the clock-sample family, other remaining source families, a descriptive LIVE report, or any throughput/freshness SLO. This is operator-run software regression evidence, not CI. The active collector, MT5 terminal, Common Files, raw archive and production research database were not modified.

Clock samples remain blocked until ordered manifest history proves the exact configured symbol set for each source run. The design is recorded in §17.58 and the staged implementation in §17.59; pinned-host validation remains pending, and the clock namespace is still unregistered.


## 17.58 Ordered collector-manifest adapter: design decision and failure review (2026-11-19)

**Next implementation slice: preserve and validate the v1.06 run-local `manifest.csv` history.** This is the prerequisite for clock-sample admission because clock rows contain neither symbol nor run_id. The active collector's `AppendManifest` writes an exact two-column `field,value` header and appends each occurrence. It is not a conventional mutable key/value document.

### Exact source and occurrence contract

- Namespace: `hfm-mt5-manifest-history-v1`; exact path: the run-local `manifest.csv`; exact ordered header: `field,value`.
- Neither column is a row-level run ID or symbol. Bind the source to the existing `LIVE|HFMarketsKE-Live2|<run_id>` source key and verify the manifest's single `run_id` value against that path identity.
- Preserve every logical data-record occurrence using `(source_epoch_id, data_record_ordinal)`, exact source object/hash and source path. Do not collapse rows into a last-write-wins dictionary.
- Use the existing strict CSV ordinal authority, verified immutable-object and prefix checks, bounded 4,096-row Appenders, one connection and the caller-owned source-admission transaction. The adapter must not commit or move checkpoints.
- Store exact raw `field,value` entries and an occurrence-quality ledger. Derive a separate run-scope projection only after the full accepted ordered history has been checked; the projection must retain its source epoch so downstream readers can prove it belongs to the currently active manifest epoch.

### v1.06 history semantics

The committed collector writes these startup identity/configuration values once: `collector_name`, `collector_version`, `run_id`, `account_mode`, `broker_company`, `server`, account/terminal observations, `configured_symbols`, polling/bar settings and the initial `run_status=STARTING`. The relevant collector implementation is `AppendManifest`, `OnInit` and `OnDeinit` in `JollaGoldReadOnlyCollector.mq5`.

- Critical identity fields must agree with the source path/catalogue and collector contract: collector name `JollaGoldReadOnlyCollector`, version `1.06`, run ID, account mode `LIVE` and server `HFMarketsKE-Live2`. An absent run ID, a mismatching run ID, or a contradictory account/server identity must never prove scope.
- Parse `configured_symbols` as a comma-separated list, trim surrounding whitespace, reject empty/duplicate tokens, and prove the exact configured set is only `XAUUSD`. The raw original value remains stored. A multi-symbol or other-symbol configuration is OUT_OF_SCOPE, not a partial XAUUSD proof.
- `run_status` is an ordered lifecycle, not a singleton: valid prefixes are `STARTING`, `STARTING → RUNNING`, and `STARTING → RUNNING → STOPPED`; initialization failures may end as `STARTING → FAILED_NO_SYMBOLS` or `STARTING → FAILED_TIMER`. Invalid order, unknown status or repeated transition is contradictory history. Clock scope requires that `RUNNING` was observed; a `STARTING`-only snapshot remains pending.
- Tick-stream transitions use unique keys `tick_stream_state_<SafeName(symbol)>_<positive transition>`; preserve every row, validate the transition numbering and known v1.06 status labels, and never treat the value as a market tick. Final status and cursor-stalled fields are paired per symbol and are only expected after a stopped run.
- Start/stop clock strings are raw naive collector strings. Preserve them exactly; do not convert to UTC. Account/terminal trade-allowed fields are observations only and grant no trade authority.
- Preserve unknown future manifest keys as DEGRADED raw occurrences. Never use unknown fields to establish run identity or symbol scope. A duplicate/contradictory critical field makes the projection unverified; it must not be resolved by choosing the last row.

The run-scope projection needs explicit states such as PENDING (required fields or RUNNING lifecycle not yet observed), VERIFIED_XAUUSD (all identity/configuration checks pass and RUNNING is present), OUT_OF_SCOPE (configured symbols are not exactly XAUUSD), and CONTRADICTORY (identity or lifecycle history conflicts). Raw manifest occurrences remain auditable independently of this derived status.

### Cross-family gate for future clock samples

A clock writer must prove that the same run has an accepted manifest projection for exact XAUUSD scope and that the projection's `source_epoch_id` is still the `active_source_epoch_id` for the manifest path with `source_path_control.state='ACTIVE'`. If the manifest path is quarantined, the gate fails closed even if an older projection row remains. A new reconciled epoch must rebuild the projection from its newly verified complete history. Do not infer scope from the directory, current operator inputs or another CSV.

### Plan challenge

- **What breaks:** last-write-wins flattening; accepting a duplicate `configured_symbols`; trusting the path without checking the manifest's run_id; accepting a DEMO or other-server manifest; admitting clocks before `RUNNING`; treating `TimeTradeServer` or other naive fields as UTC; losing repeated tick-state transitions; allowing a quarantined manifest's stale projection to authorize clocks.
- **What is overkill:** a generic event-sourcing framework, a registry/plugin layer, a second checkpoint manager, an event bus, multiple DuckDB writers or a new archive service. The existing source epoch, admission transaction and bounded auxiliary writer remain the owners.
- **What was missed:** manifest rows are append-only state transitions; the run-level XAUUSD proof must be persisted separately from raw entries and linked to the currently active manifest source epoch. A family-level path check alone cannot authorize another path's symbol-less records.

### Required synthetic gates before implementation acceptance

Test exact MQL5 header parity; path-bound run ID; critical identity mismatch; configured-symbol parsing (XAUUSD, whitespace, empty, duplicate and multi-symbol cases); valid and invalid run-status prefixes; repeated and out-of-order tick-stream transition keys; final-field pairing; unknown-key preservation as DEGRADED; partial manifest snapshots; baseline/no-op/append ordinal preservation; source prefix/hash/CRC failure rollback; and the clock-scope helper's refusal when the manifest epoch is absent, stale or quarantined. Tests remain synthetic-only. No collector, Common Files, raw archive or production database access is part of this slice.

Do not register `clock_samples.csv` until these contracts and cross-family scope gate pass on the pinned host. No production worker, `research.duckdb`, HFM LIVE ingestion/report or SLO is authorized by this design.


## 17.59 Ordered collector-manifest adapter: pinned-host validation PASS (2026-11-19)

Implementation is committed on `work/xauusd-snapshot-exporter-20261116` through code head `d24705e90f03df6663a780325cc91e40b45b7b4a`. The operator pulled branch HEAD `d0c8e2e0fa69a02dbc096bb7ebeaaa693e4393e4` and passed the pinned-host gates listed below. The earlier 419/419 result predates this adapter and is not its acceptance evidence.

### Implemented boundary

- Namespace `hfm-mt5-manifest-history-v1`; exact ordered header `field,value`; no in-row run_id or symbol.
- Exact MQL5 run-local path `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/manifest.csv`. The source key's run suffix must equal the directory name, and the manifest's `run_id` occurrence must independently equal that suffix.
- Five explicitly registered source families now route through `source_family_dispatch.py`; the manifest uses the existing bounded auxiliary CSV writer, sequential Appenders and the caller-owned source-admission transaction.
- Raw parseable field/value occurrences are stored in `collector_manifest_entries` by source epoch and logical record ordinal. Every occurrence has `collector_manifest_occurrence_quality`; malformed but readable optional values stay in the raw fact as DEGRADED, while structurally unusable rows remain in the quality ledger and force the run projection to CONTRADICTORY.
- `collector_manifest_run_scope` stores a derived projection, not a replacement for ordered history. It distinguishes PENDING, VERIFIED_XAUUSD, OUT_OF_SCOPE and CONTRADICTORY. Singleton keys cannot repeat; `run_status` preserves its allowed append-only lifecycle; numbered per-symbol transition keys retain their ordinal and must have consecutive transition numbers and known statuses; final status/cursor fields must be paired and consistent.
- Scope requires the exact collector name/version, run ID, LIVE mode, HFM server, and parsed `configured_symbols` equal to the single-item list `["XAUUSD"]`, with a valid lifecycle that reached RUNNING. Unknown future keys and malformed optional observations remain preserved as DEGRADED evidence; they cannot change identity or symbol scope.
- `has_verified_xauusd_manifest_scope()` fails closed unless there is exactly one exact run-local manifest path, its path-control state is ACTIVE, its quarantine marker is clear, and the scope projection's epoch, object ID, SHA-256 and record count match the current source checkpoint. A stale/superseded/quarantined projection cannot authorize clock records.

### Added but not yet executed gates

`test_manifest_history_adapter.py` adds 24 focused synthetic tests for MQL header parity, exact path/run binding, partial-to-running append, duplicate singleton rejection, configured-symbol edge cases, malformed-value preservation, lifecycle ordering, transition/final-field consistency, active-checkpoint matching, stale/quarantined refusal and gzip CRC rollback. The dispatcher test now asserts the fifth exact writer and manifest schema initialization.

**Pinned-host validation: PASS.** The operator ran all three gates on 2026-11-19 using the pinned research Python environment and `-B -W always::ResourceWarning`: manifest adapter 24/24 in 1.666 s; five-family dispatcher 6/6 in 0.713 s; complete `test_*.py` suite 443/443 in 23.809 s. No ResourceWarning appeared. The malformed UTF-8 dry-run diagnostic for `broken-live-run` is expected negative-path output; the full unittest suite completed `OK`.

**Not implemented or accepted:** the clock-sample adapter and its cross-family caller; any bar/forming-bar/session/specification adapter; production worker integration; HFM LIVE ingestion/coverage; production research database or descriptive report; and throughput/freshness SLO. The manifest adapter and clock source remain synthetic-only at this stage. No MT5 collector, terminal, Common Files, raw archive or production research database was modified.


## 17.60 Ordered collector-manifest adapter: pinned-host validation PASS (2026-11-19)

The operator pulled `work/xauusd-snapshot-exporter-20261116` through branch HEAD `d0c8e2e0fa69a02dbc096bb7ebeaaa693e4393e4` and ran the manifest, dispatcher and complete research tests on the pinned Ubuntu host.

| Gate | Result | Time |
|---|---:|---:|
| `test_manifest_history_adapter.py` | **24/24 passed** | 1.666 s |
| `test_source_family_dispatch.py` | **6/6 passed** | 0.713 s |
| Complete `test_*.py` research suite | **443/443 passed** | 23.809 s |

All commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The printed malformed-UTF-8 `ERROR run=.../broken-live-run` and one-error dry-run summary are expected negative-path fixture output. The final unittest result was `OK`.

This accepts the ordered manifest contract, exact run/path binding, raw occurrence and quality persistence, configured-symbol parsing, lifecycle/repeat-key and per-symbol transition checks, PENDING-to-VERIFIED_XAUUSD append projection, current active-checkpoint/epoch scope helper, fifth dispatcher registration and gzip-CRC transaction rollback as tested synthetic software behavior.

**Still not accepted:** clock-sample ingestion; any bar, forming-bar, session or symbol-specification adapter; integrated production worker; actual HFM LIVE quote/clock ingestion or coverage; production normalized DuckDB store; descriptive LIVE report; or throughput/freshness SLO. The manifest scope helper is a prerequisite for clock admission, not evidence that clock records have been read. No collector, MT5 terminal, Common Files, raw archive or production research database was modified.


## 17.61 Clock-sample adapter: design decision, manifest gate and challenge (2026-11-19)

**Next bounded adapter: v1.06 clock_samples.csv only.** The manifest-history adapter is pinned-host accepted (§17.60). Clock rows have neither symbol nor run_id, so every clock write must be authorized by the same HFM LIVE / HFMarketsKE-Live2 / exact-XAUUSD run's currently active, non-quarantined, VERIFIED_XAUUSD manifest projection. Merely putting clock_samples.csv below an XAUUSD-looking directory is not proof.

### Exact collector contract

Source: JollaGoldReadOnlyCollector.mq5::WriteClockSample, exact 10 ordered columns:
poll_sequence, server_time_calculated, last_quote_server_time, gmt_time, local_time, calculated_server_minus_gmt_seconds, last_quote_lag_ms, clock_quality, terminal_connected, terminal_trade_allowed.

- Namespace: hfm-mt5-clock-samples-v1; exact run-local path JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/clock_samples.csv; no row-level run_id or symbol.
- Preserve source occurrence identity as (clock_source_epoch_id, data_record_ordinal), alongside object/hash and source path. poll_sequence is an increasing source observation attribute, not the occurrence key or a primary key. It must strictly increase among persisted non-rejected facts; gaps are normal because samples are periodic rather than per-timer.
- The source writes timestamps at datetime second resolution in the collector's YYYY.MM.DD HH:MM:SS format. Preserve all four strings exactly as naive clocks. Do not relabel them UTC, convert them to Nairobi time, or infer timezone from their numeric differences.
- Enforce the exact arithmetic emitted by MQL5: calculated_server_minus_gmt_seconds = server_time_calculated - gmt_time in whole seconds, and last_quote_lag_ms = (server_time_calculated - last_quote_server_time) × 1000. The second equation should yield whole-second multiples of 1,000 because the source fields have second resolution. No fixed broker offset or fixed local/GMT offset is assumed.
- clock_quality is fresh_quote_crosscheck iff abs(last_quote_lag_ms) <= 5000, otherwise calculated_only. Unknown labels and label/lag contradictions are retained as DEGRADED observations, not rewritten. A disconnected terminal is DEGRADED evidence; terminal_trade_allowed is simply a recorded boolean and never grants trading permission.
- A negative last-quote lag is not automatically invalid: the source is an estimate compared with the last known quote clock. Preserve it; assess the named quality rule only.

Official MQL5 documentation confirms why the clocks must remain distinct: in an OnTimer handler, TimeCurrent() returns the last quote time from any instrument in Market Watch, not necessarily XAUUSD; TimeTradeServer() is client-calculated estimated server time; and TimeGMT() is calculated using the terminal computer's local time/DST settings. The clock row is therefore a run-level operational clock observation, not an XAUUSD quote observation. These sources do not justify relabelling the row as a UTC timestamp or assuming the workstation clock is an independent truth source. References: [TimeCurrent](https://www.mql5.com/en/docs/dateandtime/timecurrent), [TimeTradeServer](https://www.mql5.com/en/docs/dateandtime/timetradeserver), [TimeGMT](https://www.mql5.com/en/docs/dateandtime/timegmt), and [MQL5 local/server time explanation](https://www.mql5.com/en/book/common/timing/timing_local_server).

### Required cross-family authorization and lineage

1. Inside the clock family's FactWriter callback, which already runs inside source_admission.apply_snapshot()'s transaction, call a manifest-scope lookup for the exact LIVE|HFMarketsKE-Live2|<source_run_id>.
2. The lookup must prove exactly one root-level manifest path, path-control ACTIVE with no quarantine, projection status VERIFIED_XAUUSD, and exact equality between projection and current checkpoint for manifest epoch, object ID, SHA-256 and logical record count.
3. Persist an immutable clock_source_manifest_bindings row per clock source epoch: run ID, the manifest source epoch that authorized it, and the initial manifest object/hash/record-count descriptor observed when the clock epoch was created. Every clock baseline/append must revalidate the manifest's current projection against its current checkpoint inside the clock admission transaction, then require that the current manifest source epoch still equals the immutable bound epoch. The manifest object's hash and record count are expected to evolve as manifest rows append within the same source epoch; do not compare them to the initial bound snapshot. A manifest epoch change/reconciliation, quarantine, current projection/checkpoint mismatch or missing VERIFIED_XAUUSD proof blocks the clock write and rolls back its source facts/checkpoint. Require explicit clock-path reconciliation/new epoch rather than silently mixing clock rows authorized by different manifest epochs.
4. Downstream research must retain this binding and must not interpret a clock source as XAUUSD-scoped merely from its own path or column shape.

### Storage and transaction shape

Add a dedicated typed clock_samples table with exactly the 10 source values plus source epoch and logical ordinal, and clock_sample_occurrence_quality. Add the source-epoch-level manifest binding table. Use the existing strict logical CSV verifier, 4,096-row sequential Appenders, exact object/prefix/hash/CRC verification, one DuckDB connection and the caller-owned admission transaction. The clock writer does not create its own transaction, open another database, update the manifest projection or advance checkpoints independently.

### Plan challenge

- **What breaks:** registering clocks before manifest proof; checking manifest scope outside the transaction; trusting stale scope from a quarantined or superseded manifest; appending a clock epoch after its manifest authorization changes; adding a fake row-level run ID or symbol; converting any naive clock to UTC/Nairobi; treating TimeCurrent as a continuously advancing clock; treating terminal_trade_allowed=true as permission; deduplicating by poll_sequence; or assuming all four clocks share a timezone.
- **Overkill:** a generic temporal framework, UTC backfill engine, NTP service, new checkpoint manager, multiple writers, or modifying the collector to add fields. Preserve the source and its limitations.
- **Still missing after the clock adapter:** completed bars, forming-bar samples, sessions, symbol specifications, JSON snapshot lineage, integrated serialized production worker, LIVE ingestion/coverage and separate production store/report/SLO acceptance.

### Synthetic acceptance gates

Test exact MQL header parity; exact root-level run/path identity; catalogue verification without row-level run_id/symbol; all four timestamps and both exact arithmetic checks; second-resolution lag; both clock-quality branches, unknown/contradictory labels, both booleans and disconnected-terminal degradation; no timezone conversion; source ordinal with increasing non-contiguous poll sequences; baseline/append/no-op; duplicate or decreasing persisted poll sequence rollback; refusal without an accepted manifest; refusal after manifest quarantine/stale epoch/checkpoint mismatch; immutable manifest binding across append; and Appender-flush plus gzip CRC rollback including the binding row. Run focused clock tests, dispatcher tests and the complete warning-visible suite on the pinned host before acceptance.

The clock contract, manifest-epoch binding, sixth writer route and 15 focused synthetic tests are now committed at code head `842b2732440d33c561f23de450aeef86436d24ce`. **Pinned-host validation is pending.** The route is registered in code but must not be treated as accepted until the focused clock, dispatcher and complete warning-visible suite pass. No clock data has been ingested from HFM LIVE; this is synthetic software work only, with no live collector, Common Files, raw archive or production research database access.


## 17.62 Clock-sample adapter: implementation staged, pinned-host validation pending (2026-11-19)

The v1.06 clock-sample adapter is committed on branch work/xauusd-snapshot-exporter-20261116 through code head 842b2732440d33c561f23de450aeef86436d24ce. It is registered as the sixth exact family; this is not host acceptance. The prior 443/443 suite predates this adapter.

### Implemented

- Exact ten-column WriteClockSample contract, root-level run-bound clock_samples.csv path, no fabricated row-level run_id or symbol.
- Typed clock_samples facts and clock_sample_occurrence_quality, retaining all four raw naive timestamp strings, integer offsets/lags, clock-quality label and terminal booleans.
- Strict arithmetic validation of server-minus-GMT and server-minus-last-quote × 1,000; exact 5,000 ms label classification; unknown/contradictory labels and disconnected-terminal observations are DEGRADED. Negative lag remains valid.
- Manifest lookup now returns the current verified manifest descriptor. Clock baseline and append call it inside the existing source-admission transaction before fact writes.
- clock_source_manifest_bindings stores the manifest source epoch plus the initial manifest object/hash/record-count provenance for each clock source epoch. The binding references stable source_path_epochs, not the replaceable manifest scope projection. On each clock append, the current manifest projection must still match its current checkpoint and remain VERIFIED_XAUUSD; hash/count may evolve within the same append-only manifest epoch. A new manifest epoch, quarantine or lost scope blocks the append.
- Persisted poll_sequence values must strictly increase in source-record order; gaps are allowed. The value remains a domain attribute, never a primary key.
- The exact dispatcher route and schema initializer are registered as family six. The collector and its files are unchanged.

### Tests added but not yet executed

test_clock_samples_adapter.py adds 15 focused synthetic tests: MQL header parity; exact path/run identity; catalogue preflight with no row identity columns; raw naive timestamp preservation and negative lag; arithmetic rejection; threshold and quality labels; terminal boolean semantics; refusal without manifest; same-epoch manifest append compatibility; quarantine refusal; new-manifest-epoch refusal; refusal to recreate a missing binding on append; corrupted manifest-path binding refusal; monotonic poll-sequence rollback; and gzip CRC rollback including the binding row. The dispatcher test now checks six routes and all six schemas.

**Pinned-host validation pending.** Run the focused clock test, dispatcher test and complete warning-visible research suite on the pinned Ubuntu host. The 443/443 manifest acceptance predates the clock adapter and cannot be reused as evidence. No HFM LIVE clock records, production worker/database, descriptive report or throughput/freshness SLO is accepted.


## 17.63 Clock-sample adapter: pinned-host acceptance (2026-11-19)

**Status: PINNED-HOST SYNTHETIC SOFTWARE ACCEPTANCE PASS.** The operator pulled branch `work/xauusd-snapshot-exporter-20261116` through `ad0054dafbdaa0c47c0822518380f20005dda938` and ran all three gates in the pinned Ubuntu research environment.

### Regression found and corrected

The first pinned-host attempt ran all 15 clock tests but failed the same-manifest-epoch append case with DuckDB `ResourceInUseException`. The existing-binding lookup in `clock_samples_storage._bind_manifest_epoch()` called `fetchone()` and then entered the shared auxiliary writer, whose DuckDB Appender attempted to use the same connection while the SELECT result remained unfinished.

The correction at `ad0054dafbdaa0c47c0822518380f20005dda938` drains the binding query with `fetchall()`, rejects an impossible duplicate-binding result, and fully consumes the monotonic-sequence query result before returning. It preserves the caller-owned source-admission transaction, immutable manifest-epoch binding, and rollback behavior. The operator pulled this commit before the accepted run.

### Pinned-host results

| Gate | Result | Runtime |
|---|---:|---:|
| `test_clock_samples_adapter.py` | **15/15 passed** | 1.604 s |
| `test_source_family_dispatch.py` | **6/6 passed** | 0.769 s |
| Complete `test_*.py` research suite | **458/458 passed** | 27.697 s |

All commands used `-B -W always::ResourceWarning`. No ResourceWarning appeared. The full suite printed the malformed-UTF-8 `ERROR` diagnostic from its intentional negative-path fixture, then completed with `OK`. The enclosing command exited **0**.

### What this accepts

The result accepts the clock adapter's tested synthetic software behavior, including exact ten-column contract handling, run/path identity, raw naive clock preservation, recorded offset and lag arithmetic, quality classification, manifest authorization, append within the same manifest source epoch despite manifest hash/count evolution, refusal after quarantine or manifest-epoch replacement, strictly increasing persisted poll sequence with gaps allowed, and transactional rollback on CRC or sequence failure. It also accepts the sixth dispatcher route under the tested synthetic baseline/append and rollback paths.

This is operator-run pinned-host evidence, not GitHub CI evidence. It does **not** establish HFM LIVE clock-record ingestion, XAUUSD quote freshness, a production worker, production `research.duckdb`, a normalized LIVE research store, a descriptive LIVE report, ingestion-scale acceptance or a throughput/freshness SLO. The MQL5 `TimeCurrent()` value sampled from `OnTimer` may refer to the last quote from any Market Watch instrument; clock rows remain run-level operational evidence, not XAUUSD quote-freshness proof. No live collector, MT5 terminal, Common Files, raw archive or production database was modified by this adapter acceptance.

### Remaining data-foundation work

The clock family is now the sixth accepted synthetic source family. Completed-bar and forming-bar observations, sessions, symbol specifications, JSON snapshot lineage, an integrated serialized production worker, admitted HFM LIVE ingestion/coverage, normalized production-store integration, the first admitted LIVE descriptive report, and separate scale/SLO gates remain open. Synthetic test acceptance must not be promoted into a claim of real-market evidence.


## 17.64 Completed-bar and forming-bar adapters: design decision and challenge (2026-11-19)

**Decision: implement two independent v1.06 source families, not one generic candle table.** The accepted collector source is `research/tools/mt5/JollaGoldReadOnlyCollector.mq5`; it remains unchanged. Exact MQL writer headers and behavior are the source of truth. The two families will reuse the exact source-contract registry, strict logical CSV reader, catalogue snapshot verifier, source-admission transaction, bounded auxiliary writer and six-family dispatcher. The first implementation gate covers only completed bars and forming-bar samples; it does not include sessions, symbol specifications, a worker or LIVE ingestion.

### 1. Completed bars: `bars_*.csv`

- Exact namespace: `hfm-mt5-completed-bars-v1`.
- Exact v1.06 ordered header (12 columns): `symbol,timeframe,bar_open_server_time,open,high,low,close,tick_volume,real_volume,spread_points,is_completed,is_historical_seed`.
- Exact path: `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/bars_XAUUSD_<timeframe>_<YYYYMMDD>.csv`.
- Supported timeframe tokens are exactly `PERIOD_M1`, `PERIOD_M5`, `PERIOD_M15`, `PERIOD_H1` and `PERIOD_H4`, matching the collector's fixed timeframe array. The filename's timeframe and server-date suffix must match every row's `timeframe` and `bar_open_server_time` date.
- The path's run-folder component is part of source identity and must equal the `source_run_id` from the exact `LIVE|HFMarketsKE-Live2|<source_run_id>` key. The CSV has no row-level `run_id`; it does carry `symbol`, which must be exactly `XAUUSD`.
- `WriteCompletedBars` uses `CopyRates(symbol,timeframe,1,...)`, first checks `SERIES_SYNCHRONIZED`, and writes `is_completed=true`. Its copied rates are emitted in oldest-first physical order. Each per-timeframe/date file must therefore have strictly increasing bar-open times within its logical record order.
- The source occurrence key is `(source_epoch_id,data_record_ordinal)`. The semantic bar key is `(symbol,timeframe,bar_open_server_time)`, but it is not a uniqueness constraint: every verified appearance across runs/source paths remains a separate sighting. Never deduplicate equal OHLC rows or overwrite a prior run's bar.
- Preserve `is_historical_seed` exactly. It marks the collector's initial recovery write for a timeframe, not a synthetic row, a quality grade, or proof that the requested historical range is complete. A short available-history event and a recovery-limit event can indicate limited seed coverage; absence of older bars must not be interpreted as a complete history.
- Keep `bar_open_server_time` as the collector's raw naive server-time string. No UTC or Nairobi conversion and no implied timezone offset.

### 2. Forming-bar samples: `forming_bars.csv`

- Exact namespace: `hfm-mt5-forming-bar-samples-v1`.
- Exact v1.06 ordered header (13 columns): `symbol,timeframe,bar_open_server_time,sampled_server_time_calculated,last_quote_server_time,open,high,low,close,tick_volume,real_volume,spread_points,status`.
- Exact path: `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/forming_bars.csv`. The path binds the run; there is no row-level `run_id`. Each row must independently identify exact `symbol=XAUUSD` and one of the five supported timeframe tokens.
- `WriteFormingBarSnapshots` calls `CopyRates(...,0,1,...)`; these rows represent the current uncompleted bar. `status` must equal `forming_sample`. These facts are not completed candles and never satisfy a completed-bar time slot.
- The source occurrence key is `(source_epoch_id,data_record_ordinal)`. The same `bar_open_server_time` is expected to recur as the current bar changes. Store every source occurrence; do not impose uniqueness on bar-open time, OHLC values, timeframe/time pairs or timestamps.
- This is **change-triggered sparse observation output**, not a fixed-interval sample stream: the collector compares a signature containing bar-open time, OHLC, tick volume, real volume and spread, and skips a row when that signature is unchanged. The signature excludes both sample clocks. Consequently, a missing row does not mean a timer poll happened, that the bar was unchanged for a known duration, or that the market was inactive; row spacing is not a sampling cadence. A new row is a collector-observed changed state, not a guaranteed snapshot of every timer callback.
- Preserve `sampled_server_time_calculated` and `last_quote_server_time` as separate raw naive source strings. The former is from `TimeTradeServer()`; the latter is `TimeCurrent()`, which can be the last quote from any Market Watch instrument. It is not proof of XAUUSD quote freshness. Do not infer UTC, calculate a freshness SLO from this pair, or compare these clocks as though they were one authoritative clock.

### 3. Shared typed and quality rules

- Keep both families in separate fact and occurrence-quality tables. Use exact `Decimal` parsing for OHLC fields and preserve the MQL decimal text without float coercion; use signed 64-bit integer parsing for tick volume, real volume and spread points; zero real volume is valid. Reject non-finite/scientific-notation coercions, negative volume/spread, non-positive prices, and impossible OHLC envelopes (`low <= min(open,close) <= max(open,close) <= high`).
- For completed bars, `is_completed` must be the literal `true`; preserve the boolean `is_historical_seed` in the fact.
- For forming observations, `status` must be the exact `forming_sample` token. Do not add a poll sequence, capture sequence, regular-cadence interpolation or synthetic timestamp.
- Raw source identity failures (wrong symbol, unsupported/mismatched timeframe, wrong run folder, malformed or invalid date filename, completed-bar filename date mismatch, wrong ordered header, unsafe path, broken CSV quoting, invalid UTF-8, archive hash/size/CRC failure) block or quarantine the object and roll back all writes. Complete, delimited rows with bad numeric/domain values become REJECTED occurrences with no fact. Known MQL states that are valid, including zero real volume and repeated forming-bar open times, remain accepted.
- Completed-bar chronology is checked only inside each one-timeframe/one-date source path, where the collector writes chronological bars. Forming samples interleave five timeframes in one file; their bar-open times can move backward as timeframe changes, so do not impose global bar-time ordering. Do not impose strict sample-clock ordering or deduplicate equal snapshots.
- Keep the common source writer's 4,096-row cap, sequential single-connection Appenders, full decompressed hash/size/CRC verification, exact accepted-prefix check, transaction-visible occurrence/fact lineage and caller-owned admission transaction. Never mutate the active collector, terminal, Common Files, raw archive or production database.

### Plan challenge: what breaks, what is overkill, what is missing

- **Breaks correctness:** merge forming and completed observations; treat shift-0 rows as final candles; use bar-open time as occurrence identity; deduplicate identical bars across runs; discard the historical-seed flag; treat the recovery seed as complete historical coverage; infer regular forming cadence from CSV gaps; globally sort the interleaved forming file by bar-open time; convert naive server times to UTC; trust the filename without checking row symbol/timeframe/date; accept non-XAUUSD rows; or advance checkpoints before the facts and quality ledger are verified.
- **Overkill:** changing MQL5 to add row IDs, poll counters, UTC offsets or a new snapshot timestamp; one generalized candle framework; a new transaction manager; event bus, multiple writers, permanent Parquet mirror or bar-repair/backfill service. The current collector's explicit contracts are sufficient for this ingestion slice.
- **Still missing after these adapters:** session and symbol-specification adapters, JSON snapshot child lineage, an integrated serialized ingestion worker, source-wide lineage/coverage reconciliation, first admitted HFM LIVE descriptive output, production-store authorization, scale acceptance and cadence-derived throughput/freshness SLOs.

### Synthetic acceptance gates

Test exact MQL header parity; exact root/run path binding; completed filename timeframe/date parsing; catalogue preflight for exact XAUUSD symbol; row/file symbol, timeframe and date agreement; all five allowed timeframes and unsupported timeframe refusal; raw naive timestamp preservation; strict decimal/int/bool conversion; OHLC envelope and nonnegative volume/spread; completed-only flag; historical-seed preservation; completed chronological append and rollback on regression; sparse forming observations with repeated bar-open times and duplicate values retained by ordinal; no false time-order/cadence assumptions; baseline/append/no-op; wrong header/identity; invalid UTF-8, malformed rows, prefix/hash/CRC failures after an Appender batch; and full dispatcher compatibility with eight exact routes. Run the two focused adapter modules, dispatcher tests and complete `-B -W always::ResourceWarning` research suite on the pinned host. Synthetic acceptance is not LIVE data acceptance.


## 17.65 Completed-bar and forming-bar adapter implementation status (2026-11-19)

Implementation has been added to `work/xauusd-snapshot-exporter-20261116` after the §17.64 contract review:

- `collector_csv_contracts.py`: two exact namespaces, ordered headers, XAUUSD row scope, supported timeframe and run-folder/filename validation.
- `catalogue_snapshot.py`: catalogue-side source key validation now applies the same run-folder binding.
- `auxiliary_csv_writer.py`: both explicit contracts are admitted through the existing bounded gzip/CSV/Appender path.
- `completed_bars_storage.py`: dedicated typed fact/quality tables, exact Decimal/integer/boolean conversion, path date/timeframe agreement, source-wide chronology and persisted-order verification.
- `forming_bar_samples_storage.py`: separate typed fact/quality tables, exact conversion, no false cadence or global time-order constraint.
- `source_family_dispatch.py`: eight exact source-family routes and idempotent schema initialization.
- `tests/test_bar_source_adapters.py` and updates to `tests/test_source_family_dispatch.py`: source header parity, path/run/date rules, five timeframe paths, scalar/OHLC validation, seed retention, interleaving, repeated occurrence identity, append chronology and CRC rollback after a flushed batch.

**Status: PINNED-HOST SYNTHETIC SOFTWARE ACCEPTANCE PASS (2026-11-19).** After correcting the integer-range test expectations in commit `ae95b9c69bca26cb925329f3b4cc40198fc2de35`, the operator pulled the branch and ran all three gates in the pinned Ubuntu / Python / DuckDB environment.

| Gate | Result | Runtime |
|---|---:|---:|
| `test_bar_source_adapters.py` | **16/16 passed** | 1.186 s |
| `test_source_family_dispatch.py` | **6/6 passed** | 0.912 s |
| Complete `test_*.py` research suite | **474/474 passed** | 30.472 s |

All commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The full suite printed its expected malformed-UTF-8 negative-path diagnostic, then ended `OK`. The enclosing command exited **0**.

This accepts synthetic software behavior for the completed/forming family contracts, run/path/header and row identity, typed conversion, completed chronology rollback, seed-flag preservation, sparse/interleaved forming occurrences, append lineage, CRC rollback and the eight-family dispatcher. This is operator-run pinned-host evidence, not GitHub CI. It does not establish HFM LIVE bar ingestion, market-data coverage, a production worker, production `research.duckdb`, a normalized LIVE store/report or any throughput/freshness SLO. No live collector, MT5 terminal, Common Files, raw archive or production database was modified.



## 17.66 Sessions and symbol-specification adapters: design decision and challenge (2026-11-19)

**Decision: implement two separate v1.06 source families, `sessions.csv` and `symbols.csv`.** They share the existing verified-source, source-admission and bounded auxiliary-writer envelope, but their observation semantics and quality rules are different. The exact collector implementation remains the source of truth; do not change or compile the active MQL5 collector for this adapter slice.

### 1. Session schedule: `sessions.csv`

- Namespace: `hfm-mt5-sessions-v1`.
- Exact ordered eight-column header: `symbol,session_type,day,session_index,from_seconds_after_midnight,to_seconds_after_midnight,from_hhmm,to_hhmm`.
- Exact path: `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/sessions.csv`. The path's run-folder component must equal the source-run suffix in the verified `LIVE|HFMarketsKE-Live2|<source_run_id>` key. Each row must have exact `symbol=XAUUSD`; there is no row-level `run_id`.
- `session_type` is exactly `QUOTE` or `TRADE`. `day` is the MQL5 `EnumToString(ENUM_DAY_OF_WEEK)` token (`SUNDAY` through `SATURDAY`). `session_index` is zero-based; the collector probes indices 0 through 15 and stops at the first false API return for each day/type.
- The collector iterates days in enum order; for each day it emits quote-session rows by index, then trade-session rows by index. Keep the original row order and every source ordinal. Do not use (symbol, type, day, index) as a replacement primary key or silently deduplicate repeated occurrences.
The MQL5 Reference defines both returned `datetime` values as session times in seconds from 00:00 and says their date should be ignored. Its documented example includes a session ending at `00:00`; it does not define a separate next-day flag or document `to >= 86,400` as an overnight encoding. The collector stores the full returned integers and separately emits `TimeToString(..., TIME_MINUTES)` display strings. Preserve both source representations verbatim. Do not convert a raw `00:00` end to `86,400`, infer a date/day offset from it, or derive elapsed duration solely from the display strings; define any cross-midnight interpretation later as an explicit schedule-analysis rule.
- `WriteSessions` runs at collector startup, once per configured symbol. Rows contain no observation timestamp or reason. Treat the file as a run-scoped weekly schedule observation, not a continuously sampled schedule and not proof of actual quote delivery, trades, or market activity. Quote availability and trading permission are distinct schedule concepts; keep them separate.
- The collector stops each session-index loop on the first false API return and caps the search at 16. The API documents false as failure to receive data for that requested session; the CSV does not record a session count or a separate termination/error status. A header-only file or missing day/type rows therefore cannot prove that a market is closed, has no sessions, or was queried successfully. Preserve absence as unknown; do not manufacture a closed-session fact. Session-row write failure is printed by the collector rather than recorded as a dedicated `events.csv` event, so partial schedule output must not be promoted into a completeness assertion.
- Preserve `from_hhmm` and `to_hhmm` as the collector's exact display fields. They are not sufficient to reconstruct overnight boundaries. Keep schedule times in broker-server schedule semantics; do not convert them to UTC or Nairobi local time without a separately verified time mapping.

### 2. Symbol specification observations: `symbols.csv`

- Namespace: `hfm-mt5-symbol-specifications-v1`.
- Exact ordered 35-column header: `observed_server_time_calculated,last_quote_server_time,reason,symbol,description,path,base_currency,profit_currency,margin_currency,digits,point,contract_size,tick_size,tick_value,tick_value_profit,tick_value_loss,volume_min,volume_max,volume_step,volume_limit,trade_calc_mode,trade_mode,execution_mode,filling_mode_flags,order_mode_flags,stops_level_points,freeze_level_points,swap_mode,swap_long,swap_short,bid,ask,quote_time_server,has_tick,spec_fingerprint`.
- Exact path: `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/symbols.csv`. The path binds the run and each row must identify exact `symbol=XAUUSD`; no row-level `run_id` is present.
- Collector reasons are exactly `RUN_START` and `SPECIFICATION_CHANGED`. A RUN_START observation is written during `OnInit`; subsequent observations are written only when the collector's `BuildSpecFingerprint` changes during timer polling. This is event/change-triggered observation output, not fixed-cadence sampling. Preserve every row by source epoch and logical ordinal; do not deduplicate on fingerprint or timestamp.
- Preserve both raw clock fields: `observed_server_time_calculated` comes from `TimeTradeServer()`; `last_quote_server_time` comes from `TimeCurrent()` and can reflect the last quote from any Market Watch instrument. The separate `quote_time_server` is the `MqlTick.time` returned by `SymbolInfoTick(symbol,tick)` for this symbol when `has_tick=true`. Do not merge these clocks, infer UTC, or treat `TimeCurrent()` as proof of XAUUSD quote freshness.
- If `has_tick=false`, the collector writes empty strings for `bid`, `ask` and `quote_time_server`; when true it writes the symbol tick's Bid, Ask and time. Keep these three fields nullable only under the explicit has_tick contract. Never turn an empty value into zero. A true has_tick row must have parseable tick values/time; a false row must preserve the source's empty sentinels.
- Parse decimal text without binary-float coercion. Preserve the source's output precision: ten decimal places for point/contract/tick-size/tick-value fields, eight for volume bounds and swap values, and the symbol-digits-formatted bid/ask text. Preserve integer flags/levels and enum strings as written; do not map unknown future enum tokens to guessed meanings.
- `spec_fingerprint` is the collector's uppercase SHA-256 of a selected internal property string. It is an opaque source-reported change token, not the archive SHA, not a hash of the visible 35 CSV columns, and not an independently recomputable row digest. `BuildSpecFingerprint` includes values absent from the CSV (including expiration modes, swap rollover day and initial/maintenance/hedged margin), while the CSV includes tick-value fields and bid/ask/quote/has_tick values excluded from that fingerprint. Validate its exact 64-character hexadecimal form and preserve it; do not reconstruct, normalize or compare it against a hash of the CSV row.
- The recorded tick-value and quote fields are opportunistic values included in a startup/spec-change row, not independent periodic histories. Changes to fields excluded from the fingerprint do not themselves trigger a new row. Do not use this family as a tick/quote stream or assume that every dynamic tick value is continuously refreshed.
- Symbol properties are broker- and time-dependent. Keep each observation bound to its own run, epoch, source object/hash and ordinal. Derived calculations must select a specification observation valid for the time being analyzed, with an explicit selection rule and quality; never apply today's tick size, point, contract size, volume rules, swap or execution modes retrospectively to old prices or decisions.

### 3. Shared storage and failure boundary

- Register exact fixed run-root paths, ordered headers, and XAUUSD row binding in `collector_csv_contracts.py` and catalogue preflight. Use two separate typed fact tables and two separate occurrence-quality tables, with primary key `(source_epoch_id,data_record_ordinal)`. Session slot fields and symbol fingerprints are domain attributes, not occurrence identities.
- Both files carry a row-level symbol, so exact XAUUSD validation comes from the row plus the exact HFM LIVE run/path key. Do not invent a row-level run ID or add an unrelated manifest binding requirement.
- Session values are stored as raw broker schedule integers plus display HH:MM strings. Symbol timestamps stay raw naive server strings. No time zone conversion, DST correction, current-offset backfill or Nairobi conversion is in this adapter.
- Complete, delimited rows with invalid numeric/boolean/identity fields follow explicit family conversion policy. Structural wrong symbol, wrong exact path/run folder, wrong ordered header, invalid UTF-8, malformed CSV boundaries, or archive SHA/size/CRC/prefix contradictions block or quarantine the object and roll back the full source-admission transaction. A valid header-only session file is retained as a source file with zero schedule rows and unknown schedule completeness.
- Reuse the existing bounded auxiliary writer, sequential Appenders, 4,096-row ceiling, source-path epoch + ordinal identity, immutable archive verification and caller-owned transaction. The family writer must not open/commit/close a connection or advance checkpoints independently. Add exact row/quality/checkpoint verification and CRC-after-flush rollback tests.

### Challenge: what breaks, what is overkill, what is missing

- **Breaks session correctness:** treating QUOTE as TRADE; assuming one session per day; replacing the numeric session values with display HH:MM; changing a source `00:00` end into `86,400`; inventing a next-day flag; inferring elapsed duration without a declared wrap rule; assuming header-only means closed; treating scheduled windows as observed liquidity/trading; inferring a UTC or Kenya timezone; or claiming completeness from the collector's false-return loop without a recorded count/status.
- **Breaks specification history:** treating the newest row as timeless; applying current rules to old observations; deduplicating same-fingerprint rows; recomputing the fingerprint from the CSV; mistaking the fingerprint for the archive SHA; assuming tick-value changes trigger rows; merging TimeCurrent with symbol tick time; or converting empty has_tick fields to numeric zero.
- **Overkill:** changing the collector to add timestamps/IDs/counts, building a generalized schedule engine, storing duplicate Parquet mirrors, adding an event bus, creating another transaction manager, or introducing a multi-writer service.
- **Still missing after these adapters:** JSON snapshot lineage, integrated serialized ingestion worker, source-wide lineage/coverage reconciliation, admitted HFM LIVE ingestion and descriptive reporting, production-store authorization, and separate scale/throughput/freshness SLO acceptance.

### Required synthetic acceptance gates

Test static exact-header parity against both MQL writer methods; exact direct run-folder path binding and wrong-run rejection; exact XAUUSD-only row scope; all seven weekday tokens, both session types and zero-based indices; midnight-ending session rows where `from_seconds_after_midnight > to_seconds_after_midnight` and the raw `to` remains `0`; preservation of source HH:MM display text without false duration/order inference; repeated semantic session rows retained by ordinal; header-only session source accepted without claiming closed-market semantics; symbol reason tokens; all 35 columns and exact source order; raw timestamp and enum preservation; strict Decimal/integer/boolean handling; `has_tick` empty/null versus populated values; 64-character uppercase fingerprint validation without row-hash recomputation; repeated fingerprints and observations retained; baseline/append/no-op; malformed identity/header/UTF-8 and CRC/prefix/hash rollback after a flushed batch; and dispatcher/schema initialization for ten exact source families. Run both focused modules, the ten-family dispatcher module and the complete warning-visible research suite on the pinned host. This design does not authorize LIVE ingestion, production worker execution, production `research.duckdb`, descriptive reports or SLO acceptance.

**Primary MQL5 references:** [SymbolInfoSessionQuote](https://www.mql5.com/en/docs/marketinformation/symbolinfosessionquote) and [SymbolInfoSessionTrade](https://www.mql5.com/en/docs/marketinformation/symbolinfosessiontrade) define the session query and zero-based index; the [MQL5 AlgoBook session chapter](https://www.mql5.com/en/book/automation/symbols/symbols_sessions) documents separate quote/trade sessions, multiple intervals and broker-server schedule semantics; [TimeToString](https://www.mql5.com/en/docs/convert/timetostring) defines the display-only `TIME_MINUTES` representation; [symbol properties](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants) define tick-size/value and volume property semantics.



## 17.67 Sessions and symbol-specification adapters: implementation staged, pinned-host validation pending (2026-11-19)

The v1.06 session schedule and symbol-specification source families are implemented and registered on `work/xauusd-snapshot-exporter-20261116`:

- `collector_csv_contracts.py`: exact eight-/35-column ordered headers, namespaces, XAUUSD row scope and direct run-root filename/run binding.
- `auxiliary_csv_writer.py`: exact session/specification contracts added to the bounded writer allow-list.
- `sessions_storage.py`: separate `session_schedules` and `session_schedule_occurrence_quality` tables; preserves both MQL seconds values and `HH:MM` display fields as distinct source values.
- `symbol_specifications_storage.py`: separate `symbol_specifications` and `symbol_specification_occurrence_quality` tables; typed decimals/integers/booleans, conditional NULLs for empty tick payload, raw enum strings and opaque uppercase spec fingerprint.
- `source_family_dispatch.py`: ten exact source-family routes and schema initialization.
- `test_session_symbol_specification_adapters.py`: exact MQL header parity, row/path scope, session weekday/type/index and midnight boundaries, all specification fields, Decimal and nullable tick behavior, opaque fingerprint preservation, duplicate occurrence append, no-op replay and CRC rollback after an Appender flush. The dispatcher tests now assert all ten writers and tables.

The session contract was corrected against the official MQL5 Reference: `from`/`to` are seconds from midnight and the returned date should be ignored; the documented example contains a `00:00` end. The source value is retained as-is. No unsupported next-day `86,400+` interpretation is assigned by the adapter. See the MQL5 citations in §17.66.

**Validation status: implementation committed; pinned-host validation pending.** No Python/DuckDB test was executed in the remote repository edit. Do not accept this milestone until the focused session/specification module, the ten-family dispatcher module and the complete `-B -W always::ResourceWarning` research suite all pass on the pinned Ubuntu host. The previous 474/474 result predates these two adapters and does not validate them. No LIVE rows have been admitted, and no collector, terminal, Common Files, raw archive, production DuckDB or production ingestion worker has been changed or authorized.


## 17.68 Sessions and symbol-specification adapters: pinned-host synthetic acceptance (2026-11-19)

The operator pulled and tested branch code head `2c1396f85f97ed4b177af0dab658d897890c6ff7` on the pinned Ubuntu research host. All three required gates passed:

| Gate | Result | Runtime |
|---|---:|---:|
| `test_session_symbol_specification_adapters.py` | **18/18 in 1.877 s** | |
| `test_source_family_dispatch.py` (ten-family dispatcher) | **6/6 in 0.912 s** | |
| Complete `test_*.py` research suite | **492/492 in 31.654 s** | |

The focused adapter run completed in 1.877 s, the dispatcher run in 0.912 s, and the complete suite in 31.654 s. All commands used `-B -W always::ResourceWarning`. No ResourceWarning appeared. The complete suite printed the expected malformed-UTF-8 negative-path diagnostic, then ended `OK`; the enclosing command exited **0**.

This accepts the two new source-family adapters at the tested synthetic software scope: exact MQL v1.06 headers and run/path/XAUUSD identity, session schedule preservation including raw midnight end, typed specification conversion and opaque fingerprint semantics, append/no-op occurrence behavior, CRC rollback after Appender flush, and ten-family dispatcher initialization. The complete research suite also passed at 492/492 on this tested branch state.

This is operator-run pinned-host evidence, not GitHub CI. The tests use temporary synthetic archive objects and disposable DuckDB state. It does **not** establish HFM LIVE session/specification ingestion, market-data coverage or schedule completeness, a production worker, production `research.duckdb`, a descriptive LIVE report, or any throughput/freshness SLO. No LIVE rows were admitted; the active MQL5 collector, MT5 terminal, Common Files, raw archive and production database were not modified. See design/failure contract §17.66 and implementation record §17.67.

## 17.69 JSON snapshot lineage: design decision and plan challenge (2026-11-19)

**Decision: implement a separate immutable JSON snapshot-object adapter.** This is not an eleventh CSV family and does not route through the source-path epoch/CSV-ordinal admission model. The target is the existing exporter output `xauusd.market-state.v1` and its published archive objects.

### 1. Exact source and identity boundary

- Source producer: `research/tools/mt5/JollaXauusdSnapshotExporter.mq5`. It writes a closed `.pending.json` payload, then a `.ready.json` handoff manifest. The Python publisher validates the manifest and payload, verifies the payload SHA-256 and schema, and atomically publishes the exact payload bytes.
- The payload schema is `schemas/xauusd-market-state-v1.schema.json`, schema version `xauusd.market-state.v1`. The exact instrument scope is HFM / account mode `real` / server `HFMarketsKE-Live2` / symbol `XAUUSD`, with the existing publisher semantic checks also requiring an HFM company identity, entry decision scope, a fresh quote no older than 30 seconds, five complete timeframe series with 64 completed bars each, and a tick cursor status that does not claim continuous coverage.
- `snapshot_id` is generated from the completed M15 bar timestamp and an exporter-process run token. It is an opaque per-snapshot identity, not a parent pointer, sequence number or trustworthy standalone run identity. Do not parse a suffix into a collector `run_id`, compare it to `manifest.csv`, or infer a parent/previous-snapshot relationship.
- The payload does not carry a usable self-hash: `snapshot_hash_sha256` must be absent, null or empty. The handoff manifest carries `payload_sha256`; after publication the SQLite `snapshot_objects` catalogue stores the SHA-256 of the exact uncompressed JSON payload, original byte size, schema version, account/server metadata, archive path, publication time and deterministic object ID.
- Existing object identity is `SHA256("snapshot\\0" + snapshot_id + "\\0" + payload_sha256)`. The content-addressed archive path is `snapshots/real/HFMarketsKE-Live2/<payload_sha256>.json.gz`; the filename digest is the hash of the uncompressed JSON payload, not a hash of the gzip container. Different snapshot IDs with identical payload bytes may share the same gzip object but have distinct catalogue object IDs.
- The current publisher intentionally calls `archive_published_snapshot(..., run_id=None)`. Preserve that null. The exporter uses its own `JollaResearch/QwenShadow` namespace and is not a row-level continuation of the collector's `JollaResearch/HFM` CSV tree. Do not invent a run ID or a source-path epoch for JSON.
- The parent of every extracted observation is the immutable catalogue `snapshot_object_id` plus its verified uncompressed `sha256`. It is not another snapshot. The payload contains no parent snapshot reference.

### 2. Admission and byte-verification contract

Only an already registered, canonical LIVE snapshot object is eligible for this adapter. A published JSON file or gzip orphan that has not been explicitly registered through the existing publisher/reconciliation process is not silently admitted by the normalizer.

For each selected SQLite catalogue row, read the catalogue through a read-only connection and validate all metadata before extraction:

- `run_id IS NULL`; `account_mode='real'`; `server='HFMarketsKE-Live2'`; `schema_version='xauusd.market-state.v1'`.
- `snapshot_id` is non-empty; `snapshot_object_id` exactly matches the deterministic formula above; `sha256` is 64 lowercase hexadecimal characters; `original_size` is 1..2,000,000; and `archive_path` is exactly the canonical content-addressed path for that digest.
- Resolve the archive path safely beneath the configured archive root. Reject symlinks, path traversal, non-regular files and file identity changes while reading.
- Stream gzip through EOF so CRC/trailer verification occurs; hash the decompressed bytes and verify exact SHA-256 and original size against the catalogue row. Enforce the existing 2,000,000-byte payload ceiling before JSON expansion.
- Decode strict UTF-8 JSON while rejecting duplicate object keys and non-standard NaN/Infinity constants. First run the existing publisher decoder, JSON Schema and `validate_published_snapshot_contract` unchanged; its current semantic quote checks intentionally accept Python `int`/`float`, not `Decimal`. Only after that validation succeeds, parse the same hash-verified bytes again with `parse_float=Decimal` for lossless child serialization. Apply the same duplicate-key/non-finite rejection in both passes. This preserves publisher acceptance while avoiding binary-float storage.
- Cross-check embedded `snapshot_id`, schema version, HFM/real/HFMarketsKE-Live2/XAUUSD identity, broker-server capture time and instrument contract fingerprint against the validated parent/catalogue metadata. Do not derive an archive identity from the JSON filename alone.

The read-only SQLite catalogue and immutable gzip archive remain the source inventory/evidence. SQLite and DuckDB are separate databases: no cross-database atomicity is claimed, and the normalizer never edits the catalogue or repairs an archive. Archive repair and orphan registration remain the existing explicit reconciliation workflow.

### 3. Parent and child lineage schema

Use two DuckDB tables, separate from all CSV fact tables:

- `snapshot_object_facts`: one immutable parent row per `snapshot_object_id`, containing `snapshot_id`, uncompressed `snapshot_sha256`, `original_size`, canonical `archive_path`, `schema_version`, account mode, server, exact symbol, raw broker-server `captured_at`, decision-scope kind/horizon, contract fingerprint, data-quality status, catalogue publication timestamp and extracted child count. Enforce the deterministic object identity and reject a conflicting second digest for the same `snapshot_id`.
- `snapshot_json_occurrences`: one row for each extracted JSON array element and each explicitly selected singleton forming-bar object. Every row stores `parent_snapshot_object_id`, repeated `parent_snapshot_sha256`, `json_pointer`, `collection_pointer` (null for a singleton), nullable zero-based `array_index`, a constrained `child_family`, `value_kind` and compact `value_json`. The primary key is `(parent_snapshot_object_id,json_pointer)`; a composite foreign key binds both parent object ID and hash.

The occurrence extractor traverses every array defined by the v1 schema, recursively, preserving all positions rather than deduplicating by bar time, measurement name, event ID, reference string or payload content. The known paths include:

- Completed bars: `/bars/{M1|M5|M15|H1|H4}/completed_bars/{index}` (320 current exporter rows per snapshot).
- Forming bars: `/bars/{timeframe}/forming_bar` (one object per timeframe; it is a singleton, so `array_index` and `collection_pointer` are null).
- Measurements and their nested input references: `/measurements/{index}` and `/measurements/{index}/input_refs/{index}`.
- Data-quality issues: `/data_quality/issues/{index}`.
- Schema-defined external context arrays: `/external_context/macro/{index}`, `events` and `news`. The current standalone exporter emits these arrays empty; the adapter still preserves any valid schema-conforming entries. The event record's `consensus`, `previous`, `revised_previous` and `actual` values are open-shaped objects, so nested arrays beneath them use the explicit `external_context_nested_value` family for nested arrays anywhere below `/external_context`, retaining the full pointer rather than guessing field semantics.
- Provenance and raw-reference arrays: `/provenance/source_refs/{index}`, `/provenance/calculation_versions/{index}`, each timeframe's `raw_chunk_refs`, and `/ticks/raw_chunk_refs/{index}`.

Use RFC 6901 JSON Pointer escaping for every object-key token (`~` → `~0`, then `/` → `~1`). Array indices are canonical zero-based decimal tokens with no leading zeroes and are also stored as BIGINT. `collection_pointer` identifies the containing array; `json_pointer` identifies the exact element. A pointer and array index are stable only within that immutable parent object. The same bar/time or measurement in another snapshot remains a separate occurrence because its parent object ID/hash differs.

`value_json` is a deterministic compact serialization of the parsed child value. Decimal tokens must remain exact during parse and serialization. This is a lineage projection, not a replacement for original bytes: the full original payload remains recoverable from the hash-verified gzip archive. Do not add one table per JSON field at this stage; typed analytical projections can be added only when a concrete query requires them.

### 4. Transaction, replay and failure behavior

- Insert the parent row and all child occurrences in one caller-owned DuckDB transaction. The adapter must not open/close the DuckDB connection, begin/commit independently, touch SQLite catalogue state or start a worker.
- Before commit, verify the parent ID/hash, exact extracted child count, unique pointers, each array pointer/index resolving to the parsed source value, and every child foreign key/hash matching its parent.
- Same parent object ID/hash and identical metadata/child set is an idempotent no-op. Same `snapshot_id` with another hash, same object ID with changed metadata, pointer collision, child/hash mismatch or archive bytes changed after verification is a hard failure. Never overwrite an existing occurrence or silently repair a conflict.
- Any decode, schema, path, gzip, hash, size, conversion, serialization, SQL, pointer or persisted-count failure rolls back the complete parent and child write. Do not persist a partial snapshot.
- No CSV source epoch, checkpoint, logical CSV ordinal, family dispatcher route or second transaction manager is introduced. The future serialized writer will own the one DuckDB transaction and exclusive writer lock.

### Challenge: what breaks, what is overkill, what is missing

- **Breaks lineage:** hashing reserialized JSON instead of original payload bytes; using the gzip container hash as the payload hash; trusting a filename or catalogue row without reading archive bytes; using `snapshot_id` or M15 time as the child key; parsing exporter run suffix into collector `run_id`; assuming each snapshot has a previous parent; dropping repeated bars/events/references; omitting nested `input_refs`; using one global array index across different arrays; or forgetting RFC 6901 escaping.
- **Breaks source semantics:** promoting the bounded tick summary to individual tick facts (the exporter does not publish a raw tick array); claiming continuous tick coverage; converting raw broker-server time to UTC/Nairobi; changing the source packet to inject its own hash; or interpreting empty external-context arrays as proven absence of external events.
- **Overkill:** one table per JSON field, a universal document database, embedding full duplicate payloads in every child row, a new source-path/checkpoint model, CSV dispatcher integration, automatic orphan repair, a parent-to-parent snapshot chain, or an external service/event bus.
- **Still missing after this adapter:** the serialized ingestion worker, cross-family joins to collector CSV observations, admitted LIVE ingestion/coverage, production `research.duckdb`, descriptive LIVE reporting, restore/rebuild acceptance for the normalized store, and separate scale/throughput/freshness SLO gates.

### Required synthetic acceptance gates

Test the exact catalogue object-ID formula and canonical archive path; null run ID; HFM LIVE/XAUUSD/schema/snapshot identity; duplicate-key and non-finite JSON rejection; schema and publisher semantic rejection; symlink/path-traversal and non-regular-file refusal; gzip EOF/CRC, size and decompressed SHA mismatch; archive replacement during read; 2 MB boundary; Decimal exactness; RFC 6901 escaping; all five timeframes and 64 bar positions; forming-bar singleton pointers; empty and populated measurement/issue/external/reference arrays; nested measurement input references; repeated equal child values retained at distinct pointers; distinct parent IDs for repeated values across snapshots; same-object replay no-op; same snapshot ID/different hash conflict; parent/child hash and pointer verification; and transaction rollback after an injected child-write failure. Run the focused JSON-lineage module and complete warning-visible research suite on the pinned host. This design does not authorize LIVE ingestion, a production worker/database, a LIVE report or an SLO.

The existing publisher and archive-reconciliation tests remain mandatory regression coverage. This design changes neither `JollaXauusdSnapshotExporter.mq5` nor `JollaGoldReadOnlyCollector.mq5`; it does not read or mutate MT5 Common Files, the published LIVE directory, the raw archive or a production database.

## 17.70 JSON snapshot lineage adapter: implementation and pinned-host acceptance (2026-11-19 / 2026-11-20)

The separate JSON adapter is implemented in `research/tools/xauusd_market_data/json_snapshot_storage.py`; it is not registered in `source_family_dispatch.py` and does not create a CSV source epoch or ordinal.

- `read_catalogued_snapshot_rows()` reads the existing SQLite `snapshot_objects` catalogue through a read-only connection, filters exact `real` / `HFMarketsKE-Live2` / `xauusd.market-state.v1` rows, and preserves the publisher's `run_id=NULL` contract.
- `validate_catalogue_row()` checks the exact deterministic `snapshot_object_id`, lowercase uncompressed-payload SHA-256, exact 1..2,000,000 byte size bound, schema/account/server identity and canonical content-addressed gzip path.
- `read_verified_snapshot_payload()` rejects symlinks and unsafe paths, opens a regular archive with no-follow semantics, checks file identity around the read, streams gzip through EOF/CRC, and verifies exact decompressed byte count and payload SHA-256. It does not repair an archive or mutate the SQLite catalogue.
- `build_snapshot_projection()` reuses the existing strict duplicate-key/non-finite decoder, JSON Schema and publisher semantic validator. It validates the publisher's existing Python int/float contract first, rejects float overflow, then parses the same verified bytes with `Decimal` for exact child serialization.
- `extract_snapshot_occurrences()` preserves every nested array element recursively and the five forming-bar singleton objects. It stores RFC 6901 pointer, containing-array pointer, canonical zero-based array index, constrained family, JSON value kind and deterministic compact `value_json`. Nested event/news/macro values remain opaque and pointer-addressed.
- `verify_snapshot_occurrence_pointers()` resolves every extracted pointer and array position back into the parsed packet before projection creation. Extraction is bounded to 128 JSON levels, 100,000 children and 8 MB aggregate serialized child values after the original 2 MB payload cap.
- `initialize_json_snapshot_schema()` creates separate `snapshot_object_facts` and `snapshot_json_occurrences` tables. `write_snapshot_projection()` checks that two fully consumed `txid_current()` reads remain in one explicit caller-owned DuckDB transaction before writing parent or children, rejecting autocommit usage. It verifies persisted values/counts and allows only exact no-op replay. It does not own or commit a connection.

The new `tests/test_json_snapshot_storage.py` contains **25 focused synthetic tests** for parent/hash/path identity, source archive verification, strict parsing and publisher semantics, Decimal preservation, RFC 6901 and nested array lineage, all v1 array families, forming-bar singleton identity, append/replay, conflicts, bounded nesting, transaction ownership and rollback after an injected child-write failure.

**Status: pinned-host synthetic acceptance PASS; see §17.72 for exact test counts and limits.** The tests were operator-run on the pinned host, not in the remote repository editor. No snapshot rows were normalized; no LIVE archive/catalogue, published directory, Common Files, MT5 terminal, exporter/collector source or production DuckDB was touched. This is synthetic adapter implementation only, not a production ingestion worker, LIVE descriptive report, restore/rebuild acceptance or SLO. See design/challenge §17.69.


## 17.71 JSON snapshot occurrence serializer boundary fix: pinned-host acceptance recorded (2026-11-20)

The operator's first pinned-host run at base code head `4aec963d18bef0452e6416ca44d564b7d41d9a84` reached the focused module but exposed one error: **23/24 passed, one errored** in `test_forming_bar_is_singleton_pointer_without_array_index`. The complete research suite did not run because the focused command failed under `set -e`.

The root cause was a boundary mismatch in the lower-level `extract_snapshot_occurrences()` API. Its input is a decoded JSON mapping and the forming-bar fixture uses ordinary Python floats, but `_canonical_json()` and `_value_kind()` handled `Decimal` and integer values only. This did not expose a failure in the verified archive/build path, which reparses the same payload with `Decimal`, but it left the standalone extractor inconsistent with ordinary decoded JSON values.

The fix accepts **finite Python floats** in the lower-level extractor, serializes them with compact standard JSON formatting and classifies them as `NUMBER`; non-finite float values are rejected. The production `build_snapshot_projection()` path remains unchanged: it validates the publisher's normal numeric contract, reparses the original verified bytes with `Decimal`, and preserves exact decimal tokens. A new focused regression test covers finite-float serialization and non-finite rejection. The focused module now contains **25 synthetic tests**.

**Status: code and regression test committed; pinned-host synthetic acceptance PASS is recorded in §17.72.** This remains synthetic software validation only; no LIVE snapshot was normalized and no worker, production database, archive, catalogue, exporter or collector was used or changed.


## 17.72 JSON snapshot lineage adapter: pinned-host synthetic acceptance (2026-11-20)

At tested branch code head `d530e192c1a0a38f3e729479252f6e2be47fea40`, the operator pulled the serializer fix and ran both required warning-visible gates on the pinned Ubuntu host:

- Focused JSON snapshot lineage module: **25/25 passed** in **5.480 seconds**.
- Complete research test suite: **517/517 passed** in **36.127 seconds**.
- Both commands used `-B -W always::ResourceWarning`. No `ResourceWarning` appeared. The malformed UTF-8 `ERROR` diagnostic in the full-suite output is expected negative-path fixture output; the complete suite ended `OK`.
- Final shell exit code: **0**.

This accepts the JSON snapshot adapter's synthetic software behavior at the tested scope, including the finite-float extractor regression and the unchanged Decimal-based production projection path. It is operator-run pinned-host evidence, not GitHub CI. It does **not** establish HFM LIVE snapshot ingestion or coverage, production-worker operation, a production `research.duckdb`, a descriptive LIVE report, restore/rebuild acceptance, or a throughput/freshness SLO. No LIVE snapshots were normalized and no exporter/collector, MT5 terminal, Common Files, raw archive/catalogue, published LIVE directory or production database was modified. The next distinct stage is the serialized ingestion-worker design and authorization; this test result does not authorize that work or LIVE ingestion.

**Repeat host verification after documentation-only pull (2026-11-20):** The operator then pulled branch HEAD `e25acbaaa0bbf86f99ad10047dd96c3c6b759c8f` and reran both gates. The implementation and test file blob hashes were unchanged from tested code head `d530e192c1a0a38f3e729479252f6e2be47fea40`. The focused module again passed **25/25** in **5.711 seconds**; the complete research suite again passed **517/517** in **37.276 seconds**. Both commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared, the malformed-UTF-8 diagnostic remained expected negative-path output, both suites ended `OK`, and exit code was **0**. This is a repeat of the same code-level synthetic acceptance after a docs-only update, not a new code change or LIVE/production validation.



## 17.73 M11.1 serialized normalized-ingestion worker: design audit and challenge (2026-11-20)

**Status: design-only. No worker, scheduler, inventory API, new state table or LIVE ingestion code is implemented by this section.** The accepted building blocks are audited below. M11.1 defines the orchestration boundary and lists gaps that must be fixed before an implementation is allowed.

### Product boundary and existing building blocks

The normalized worker is a consumer of the immutable archive and SQLite catalogue. It is not the raw archiver, collector, JSON publisher, reporting CLI or broker execution process.

The current components have deliberately separate responsibilities:

- `ingest.py` is the raw archive producer. It scans MT5 Common Files, writes gzip objects and mutates SQLite archive/catalogue state. It is not the normalized loader and must not be repurposed as one. The normalized worker must not read Common Files or call the raw ingestor.
- `catalogue_snapshot.build_path_snapshot()` validates one explicit `SourcePathKey`, opens a read-only SQLite metadata transaction, materializes that path's observations, closes SQLite, and then verifies the immutable gzip/CSV objects. It handles baseline, append-prefix and reconciliation snapshot shapes. It does not enumerate all source paths.
- `source_admission.apply_snapshot()` owns the CSV admission transaction. It evaluates source state, calls the supplied fact writer inside that same transaction, validates the returned `FactWriteResult`, and commits facts, quality, admission events and accepted checkpoint atomically. It already implements BASELINE, APPEND, NOOP, DEFER, QUARANTINE, BLOCKED and scope rejection. The worker must not wrap this call in a second `BEGIN`.
- `source_family_dispatch.py` is an explicit ten-family CSV callback registry, not a worker. It requires parity between the ten `SOURCE_CONTRACTS` and ten fact writers. `write_source_family_facts()` selects one callback and owns no transaction.
- The ten CSV adapters use the shared bounded/sequential writer pattern. The tick writer verifies the complete immutable source object and its accepted raw-byte prefix, writes at most 4,096 pending occurrence/fact rows per batch, closes each Appender before opening another, and verifies the persisted ordinal range. Other accepted family writers use the same caller-owned admission contract.
- `duckdb_writer_lock.py` provides a Linux process-lifetime `flock` sidecar lock. `locked_duckdb_connection()` acquires the lock before opening DuckDB and closes the connection before releasing the lock. Lock acquisition is non-blocking; raw fork while held is unsupported; the sidecar inode must not be unlinked.
- The persistent-process and SIGKILL tests exercise the real lock/admission/writer primitives in fresh child processes. They cover baseline/append/NOOP, partial-tail DEFER and later completion, quarantine/reconciliation, pre-COMMIT loss and post-COMMIT lost acknowledgement. Their `_worker_main` functions live in test files and accept prebuilt fixture snapshots. They are not a production inventory scanner or an integrated worker.
- `json_snapshot_storage.py` separately verifies catalogue rows and gzip payloads, builds one parent/child projection, and writes it only inside a caller-owned DuckDB transaction. The parent `snapshot_object_id` and full child set form the durable accepted-object/replay record. This adapter is not in the CSV dispatcher and has no CSV source epoch/checkpoint.
- `snapshot_reconciliation.py` is a separate archive/catalogue integrity tool. Reconciliation and repair remain explicit operator actions, never automatic worker behavior.

### Proposed M11 worker contract

The first worker should be a **finite, one-shot process**, not a daemon or long-running service. Each invocation performs one deterministic scan and exits with a structured terminal summary. External scheduling is a later deployment decision and is not part of M11.1.

The worker has one process, one read-write DuckDB connection, one exclusive process lock and one active source object at a time. It does not use threads, child workers, multiple DuckDB writers, Redis, Kafka, a distributed queue or a second checkpoint manager. The existing CSV source control/checkpoint and immutable JSON parent rows are the durable progress authorities.

#### Startup and ownership

1. Require explicit catalogue, archive-root and DuckDB paths. Resolve and validate them before opening any database.
2. Require the catalogue and archive roots to exist. Read the SQLite catalogue with `mode=ro`, `query_only=ON`, short consistent read transactions, and no migration or write connection.
3. Require an already-existing regular, non-symlink DuckDB file with the complete pre-initialized accepted schema. Do not let the worker silently create a database: `locked_duckdb_connection()` uses `duckdb.connect()`, which can create a missing file. Schema initialization belongs to a separate explicit disposable-database/setup operation, not worker startup.
4. Acquire `DuckDBWriterLock` before opening the read-write connection and retain it for the complete finite run. A busy lock fails immediately without opening DuckDB. Close DuckDB before releasing the lock. Never remove the sidecar.
5. Verify schema/version and exact configuration; fail closed on a missing table, unexpected schema, unsafe path or wrong market scope. The worker does not create production `research.duckdb` and is not authorized to use it in this milestone.

#### CSV source discovery and dispatch

A missing component is a bounded read-only inventory API. The existing catalogue has `runs` and `source_path_heads`, but `catalogue_snapshot.py` accepts one caller-supplied key and does not enumerate candidate paths. M11 implementation must add a read-only inventory reader that joins current path heads to run metadata, selects only exact `LIVE` / `HFMarketsKE-Live2` runs, and returns bounded pages of candidate keys. It must not call `ingest.py`, touch Common Files or alter SQLite.

For each candidate path, map the relative path against the exact ten registered `SOURCE_CONTRACTS`. Require exactly one contract match, then call `validate_source_key()` so mode, server, run ID and path contract are rechecked. Unsupported paths are not sent to a generic parser; ambiguous or malformed matches fail closed and are surfaced. No filename heuristic may authorize a market-data input outside the exact XAUUSD scope.

Before calling `build_path_snapshot()`, the worker needs the current admission control/checkpoint for that exact key. A second gap is that the useful checkpoint/control loaders are private to `source_admission.py`. Add a public read-only progress API that returns a consistent control/quarantine/checkpoint view and reports missing/inconsistent state; do not duplicate private SQL in the worker or auto-bootstrap prior history. A path with legacy `MIGRATION_BOOTSTRAP` history must follow the existing quarantine/reconciliation policy, not be silently baselined.

For a valid path, the worker builds the path snapshot outside the DuckDB write transaction, then calls `apply_snapshot()` with a fresh decision ID, the verified source descriptor and `write_source_family_facts` as the fact callback. `apply_snapshot()` owns the transaction and the callback is responsible only for bounded fact/quality writes. The worker records the returned action and does not advance any checkpoint itself.

The manifest/clock dependency is explicit: a run's verified manifest must establish the exact one-symbol `{"XAUUSD"}` scope before `clock_samples.csv` is admitted. Process each run's manifest candidate before its clock candidate. Missing, incomplete, quarantined or conflicting manifest scope blocks the clock candidate; the worker must not reinterpret a missing manifest as permission. Other source families retain their own exact path, row-identity and manifest-binding contracts.

The existing `apply_catalogue_failure()` currently hard-codes only the tick namespace and tick filename. This is not sufficient for the ten-family worker. Before worker implementation, generalize catalogue-integrity failure recording to all validated CSV source keys without fabricating a `PathSnapshot`; preserve existing accepted checkpoints/epochs, distinguish transient SQLite/archive I/O unavailability from integrity contradictions, and quarantine only the latter. Transient failures must remain retryable and must not poison admission state.

#### JSON snapshot discovery and write

The JSON path remains separate from CSV source discovery and dispatch. It selects only registered `snapshot_objects` for exact `real` / `HFMarketsKE-Live2` / `xauusd.market-state.v1`, requires the exporter contract's null `run_id`, and validates embedded XAUUSD identity from the original payload.

The current `read_catalogued_snapshot_rows()` returns a materialized tuple and caps a scan at 500,000 rows; it is not a bounded paging API. Add keyset-paged, read-only catalogue selection ordered by stable catalogue identity. Do not make `snapshot_id`, its opaque suffix, publication time or M15 time into a progress cursor. The worker can repeat bounded full/overlapping scans: `snapshot_object_facts` is the durable accepted-object set, and an exact parent/child replay is a NOOP. This avoids a lossy watermark or another queue/checkpoint table.

For each JSON row, verify and build the complete projection before starting its short DuckDB write transaction. The worker then owns `BEGIN` / `COMMIT` / `ROLLBACK` around one `write_snapshot_projection()` call. The adapter itself never commits. One snapshot parent and all its child occurrences are one atomic unit; do not combine multiple snapshots into one transaction or mix them with a CSV path transaction.

The JSON adapter has no durable quarantine/event API. On a bad row or archive, the first worker version should report the candidate identity and typed failure to stderr/terminal output, count it as failed and continue only with independent candidates. It must never create partial parent/children or silently classify a failed object as processed. A durable JSON failure ledger is a separate design decision, not an implicit work queue.

#### Ordering, progress, backpressure and acknowledgement

- CSV progress is the existing `source_path_control` + active source epoch + accepted checkpoint. A checkpoint advances only with the callback's facts and quality rows in the same `apply_snapshot()` transaction.
- JSON progress is the exact immutable parent object and full child projection. There is no parent-to-parent chain and no collector run ID.
- Candidate scans are deterministic and bounded. The initial worker does not keep a persistent inventory watermark; it rescans the catalogue on each invocation and relies on durable per-path checkpoints / parent identities. Keyset paging is an in-memory scan boundary, not a claim that the last key is a durable completeness watermark. A new observation that arrives behind the current page cursor is picked up by the next full scan.
- Process one CSV source path or one JSON snapshot at a time. Do not parallelize gzip decompression, source parsing, appenders or writes. Preserve each adapter's row/object and transaction boundaries.
- Emit terminal-only structured summaries: inventory counts, eligible/unsupported candidates, BASELINE/APPEND/NOOP/DEFER/QUARANTINE/BLOCKED results, JSON insert/NOOP counts, per-candidate failures, rows/occurrences, elapsed time and final exit status. Do not create logs, cache files or unrequested report artifacts.
- A clean run exits zero only when the complete candidate scan succeeded without unresolved candidate failures or schema/lock/transaction errors. Any integrity quarantine, blocked JSON object or transient failure is visible and produces a non-zero result; a subsequent invocation may retry retryable failures. A database write/commit/disk failure stops the run immediately because later outcomes are no longer trustworthy.

#### Crash and failure semantics

| Failure point | Required durable result | Restart behavior |
|---|---|---|
| Before lock / before DuckDB open | No normalized writes | Retry a fresh invocation |
| SQLite inventory read or page failure | No admission/checkpoint change | Rescan inventory next invocation |
| CSV failure before COMMIT, including after Appender flush | Whole CSV facts, quality, admission event and checkpoint transaction rolls back | Rebuild source snapshot and retry |
| CSV COMMIT succeeds, process dies before reporting | Facts and checkpoint are durable together | Next scan observes NOOP/current checkpoint |
| JSON failure before COMMIT, including after child inserts | Parent and all children roll back together | Reverify archive and retry |
| JSON COMMIT succeeds, process dies before reporting | Complete parent and child set is durable | Next scan exact-replays as NOOP |
| Catalogue/archive integrity contradiction | No new facts/checkpoint; CSV quarantine or JSON candidate failure is visible | Stop automatic retries from mutating evidence; operator review/reconciliation |
| Transient I/O or SQLite busy/unavailable | No false quarantine or accepted checkpoint | Retry on a later invocation |
| DuckDB disk/full/write/commit failure | Active object transaction rolls back; worker exits non-zero | Reopen under a fresh lock and verify durable state before retry |

The prior SIGKILL tests prove the CSV primitive's tested pre-/post-COMMIT cases, not the future worker's complete inventory/dispatch lifecycle. M11 implementation must inject failures through the real orchestrator, not only call `apply_snapshot()` from a test-only subprocess harness. JSON needs equivalent real-worker crash tests at pre-COMMIT and post-COMMIT acknowledgement boundaries.

### Challenge: rejected approaches and remaining gaps

**Rejected as overkill:** Redis/Kafka, a distributed queue, multiple writer processes, parallel Appenders, async fan-out, a generic event-sourcing layer, a second checkpoint manager, a service daemon, autonomous archive repair, CSV/JSON identity unification, or an always-on scheduler in the first worker. None is justified by the current local single-writer architecture.

**Rejected as unsafe:** letting the worker create or initialize its own database; bypassing the process lock; holding SQLite read transactions while decompressing large objects; running the raw archiver from the normalized worker; using one transaction for many source paths/snapshots; advancing progress before fact persistence; inferring JSON order from timestamps/IDs; auto-reconciling quarantined paths; swallowing failures and returning success; or treating the test-only subprocess helpers as an existing production worker.

**Blocking implementation prerequisites:**
1. Add bounded read-only CSV path inventory and JSON snapshot keyset paging.
2. Add a public consistent admission-progress reader; generalize integrity quarantine from tick-only to all ten registered CSV families, with transient/unavailable errors kept retryable.
3. Define explicit schema-version/preflight checks for an existing database and a separate schema-init command/path covering both the ten CSV families and JSON tables.
4. Specify terminal result/exit semantics and the exact per-run manifest-before-clock dependency.
5. Add integrated worker tests for discovery/dispatch, per-object transaction ownership, repeated scans, partial tails, quarantine, JSON replay and process kills before COMMIT / after COMMIT before acknowledgement.

**M11.1 recommendation:** implement none of the worker yet. First close the discovery, state-reader and failure-classification API gaps in a small design-approved prerequisite slice. Then implement the finite one-shot worker against a disposable file-backed DuckDB database. Only after synthetic orchestration, crash/restart, bounded-resource and restore/rebuild tests pass may LIVE-ingestion authorization be reviewed. This design does not authorize LIVE ingestion, a production database, scheduling, reporting, trading or edits to the active collector/raw archive.


## 17.74 M11.2 serialized-ingestion prerequisites: bounded inventory, admission state and schema preflight (2026-11-20)

**Implementation and pinned-host synthetic validation accepted (2026-11-20; code head `f03ea2d`).** M11.2 closes the prerequisite API gaps before worker orchestration. It does not implement the worker loop.

### Bounded CSV source-path inventory

catalogue_snapshot.read_source_path_inventory_page() reads runs joined to source_path_heads through a read-only SQLite transaction. It returns a keyset page of at most 512 paths (default 128), restricted to LIVE / HFMarketsKE-Live2 and the ten registered XAUUSD CSV contracts. The stable cursor orders by run ID, then manifest, clock, remaining family priority, and relative path. This guarantees that each run's manifest.csv candidate precedes its clock_samples.csv candidate, including across page boundaries.

The inventory validates the catalogue's source-path-head composite primary key and rejects unknown paths within otherwise eligible runs. It does not verify archives, mutate SQLite or create source identities. An invalid/unavailable SQLite catalogue is a discovery failure, not permission to widen scope.

### Keyset-paged JSON inventory

json_snapshot_storage.read_catalogued_snapshot_page() reads no more than 256 catalogue rows per page (default 128), using (snapshot_id, snapshot_object_id) as its keyset cursor and fetchmany(limit + 1) for bounded selection. It validates exact exporter LIVE scope and catches duplicate snapshot_id identity even when duplicate rows straddle page boundaries. The older full-selection reader remains available for explicit audit/reconciliation; the worker must use the page API and must not materialize the whole catalogue.
**Corruption-fixture rule:** `archive_published_snapshot()` correctly rejects one `snapshot_id` registered with a different SHA-256. The cross-page duplicate regression must therefore model an already-corrupted catalogue by directly inserting a second otherwise-valid row into its disposable SQLite fixture. It must not ask the supported publisher to create that forbidden state or weaken the publisher's conflict guard.


### Public admission progress and typed integrity quarantine

source_admission.read_source_path_state() provides a consistent UNSEEN, ACTIVE or QUARANTINED state view, including active epoch, quarantine event, last observed cursor and accepted checkpoint. It validates control/epoch/checkpoint/event consistency and performs no initialization, repair, checkpoint advancement or quarantine clearing.

catalogue_snapshot.apply_catalogue_integrity_failure() accepts a CatalogueIntegrityError object, validates its exact source key through the registered ten-family contracts, and delegates the durable quarantine event to source admission. It deliberately rejects CatalogueUnavailableError and other transient failures by type. Locks, busy databases, missing files, permissions and transient I/O must remain retryable; they must never be turned into permanent source quarantine.

### Versioned normalized-store initialization and preflight

normalized_store_schema.initialize_normalized_store() is a separate setup action for a pristine DuckDB database. It initializes all ten CSV fact/quality families, admission state and JSON parent/child tables in one transaction and writes schema marker version 1. It refuses to adopt an unversioned non-empty database.

preflight_normalized_store() is non-mutating. It requires the schema marker, version, complete required table set and a deterministic fingerprint of required table/column definitions. The fingerprint covers table/column names, data types, ordinal positions and nullability; it is a structural preflight, not a substitute for a separately reviewed schema migration or full constraint audit. require_existing_database_file() rejects missing, empty, symlink and non-regular paths before a worker attempts a DuckDB connection. Worker code must invoke the file guard and preflight, never the initializer.

### Synthetic test coverage and validation status

The new test_m11_prerequisites.py module contains 14 synthetic tests for CSV inventory paging and manifest-before-clock ordering, exact scope and unknown paths, public state reads, non-tick-family integrity quarantine, transient-error rejection, and schema initialization/preflight/file guards. test_json_snapshot_storage.py adds three keyset-page regressions, including duplicate snapshot identity across a page boundary.

**Pinned-host result (operator-run, synthetic software tests):** at code head `f03ea2d`, the operator ran the 14-test M11 prerequisite module (**14/14**, 0.718 s), the JSON storage module (**28/28**, 6.707 s), and the complete research suite (**534/534**, 44.161 s). All commands used the pinned Python environment with `-B -W always::ResourceWarning`; no ResourceWarning was emitted. The full suite printed its expected malformed-UTF-8 and dry-run error-path fixture diagnostics, then ended `OK`; the enclosing command reached `M11.2 VALIDATION COMPLETE` (exit code 0). The focused counts are subsets of the 534-test complete suite, not additional unique tests.

The cross-page duplicate regression deliberately inserts a second otherwise-valid row into its disposable SQLite catalogue to model pre-existing corruption. The supported `archive_published_snapshot()` writer correctly refuses the same `snapshot_id` with a different SHA-256; that conflict protection remains unchanged.

This accepts the M11.2 prerequisite slice at its tested synthetic software scope. It is not CI, LIVE ingestion, production-database acceptance, or integrated-worker acceptance.

The existing transaction contracts are unchanged: apply_snapshot() still owns one CSV path's facts/quality/admission/checkpoint transaction; JSON remains separate and requires a worker-owned transaction around one write_snapshot_projection() call. This milestone does not implement worker dispatch, result/exit semantics, crash recovery through the orchestrator, restore/rebuild, resource profiling or an SLO. It does not authorize LIVE ingestion, a production normalized database, MT5/Common Files access, scheduling, reporting or trading.


## 17.75 M11.3 serialized normalized-ingestion worker: implementation plan and self-challenge (2026-11-20)

**Status: M11.3 schema and JSON failure-class prerequisites are implemented on this branch; pinned-host validation is pending. The worker module, CLI, scheduler and LIVE ingestion remain unimplemented.** M11.2 was accepted at its tested synthetic scope: pinned-host operator results at code head `f03ea2d` were 14/14 M11 prerequisite tests, 28/28 JSON storage tests and 534/534 complete research tests. The current schema/error-class changes are not included in those earlier test counts.

### Objective and non-negotiable boundary

Implement one finite, operator-invoked process that consumes only the existing immutable archive and SQLite catalogue and writes only to an explicitly supplied, already initialized, disposable file-backed DuckDB database. It must reuse the current ten-family CSV contracts/dispatch, CSV admission transactions, JSON parent/child writer and single-writer lock.

The only admitted market-data scope remains exact LIVE / HFMarketsKE-Live2 / XAUUSD. No 247-labelled data, other instruments, demo/tester accounts, MT5 Common Files or alternative servers are worker inputs. Synthetic fixtures are permitted only for deterministic software tests and failure injection.

The worker is not a collector, raw archiver, publisher, reconciliation tool, reporting CLI, scheduler, service daemon or trading component. It must not:
- invoke `ingest.py`, scan Common Files or write/migrate the SQLite catalogue;
- create, initialize, migrate, repair or select a production DuckDB database;
- reconcile or clear quarantine, repair archive objects, or invent a JSON failure ledger;
- introduce a second checkpoint, queue, cache, persistent cursor, Redis/Kafka, async fan-out or parallel writer;
- combine independent CSV paths or JSON snapshots in one transaction;
- hide failed candidates behind a successful process exit.

### Pre-worker compatibility requirements and implementation status

The challenge review found two API boundaries that had to be fixed before orchestration. They are small integrity prerequisites, not reasons to add another storage subsystem. Both code changes are now committed at `f7d14fe0c1c9435ebfb5d8996735c8f212b624fa` (follow-up to `33299b7d259b1957eef8b1853ae916a001cf385d`); pinned-host execution remains pending.

**1. Make normalized-store preflight constraint-aware.**

M11.2's `preflight_normalized_store()` fingerprints required table/column names, types, ordinal positions and nullability. It intentionally does not prove that the original primary keys, unique constraints, foreign keys or CHECK constraints still exist. Matching columns are therefore not sufficient proof of the schema that the fact writers expect.

Before the worker opens the database for ingestion:
- extend the schema fingerprint to include the actual constraint metadata for every required main-schema table: constraint type, name/text or expression, ordered constrained columns, referenced table/columns, NOT NULL constraints and the deferral property where exposed;
- inspect DuckDB 2.0.0's `duckdb_constraints()` metadata rather than parsing `CREATE TABLE` strings; include the schema/table identity in the canonical fingerprint and sort deterministically;
- verify the live constraint metadata against a checked-in, independently reviewed expected fingerprint for schema version 2, and require both the live fingerprint and stored marker to equal that constant. The initializer must fail if its generated DDL drifts from the constant; the constant changes only with a reviewed schema-version change;
- bump `SCHEMA_VERSION` from 1 to 2 because the persisted fingerprint contract has changed. Version 1 databases must fail closed and require explicit disposable-database reinitialization or a separately designed migration. Do not silently rewrite the marker or auto-upgrade a database;
- add negative tests where one required key/foreign/check constraint is absent or altered while all table/column metadata remains identical.

The research toolchain pins `duckdb==2.0.0` in `requirements-research.txt`; the worker must reject an unexpected runtime version rather than silently fingerprinting a different engine's metadata representation. DuckDB documents `duckdb_constraints()` and its constraint fields in the [2.0 metadata reference](https://duckdb.org/docs/2.0/sql/meta/duckdb_table_functions), and documents the semantics of primary, unique, foreign-key, CHECK and NOT NULL constraints in its [2.0 constraints reference](https://duckdb.org/docs/2.0/sql/constraints).

**2. Preserve retryable JSON I/O as a different failure class from archive/catalogue integrity.**

The CSV path already distinguishes `CatalogueUnavailableError` from `CatalogueIntegrityError`. The JSON page reader and archive reader currently wrap broad SQLite/OSError failures in `SnapshotLineageError`. That loses the distinction between a busy/unavailable catalogue or temporary filesystem I/O and a corrupt/missing immutable object.

Add typed subclasses of `SnapshotLineageError` for JSON catalogue unavailability and JSON archive unavailability. Classify only known transient cases as retryable, such as SQLite BUSY/LOCKED/IOERR/CANTOPEN and filesystem permission/EIO/timeout failures. Keep missing catalogued archives, unsafe paths/symlinks, schema mismatch, invalid gzip/CRC, wrong size/hash, invalid JSON and invalid embedded scope as lineage/integrity failures. Preserve the base-class relationship so existing callers catching `SnapshotLineageError` remain compatible. Test both classes; never turn a transient read failure into a permanent integrity classification.

No generic exception-text parsing is allowed. Exception classification must use typed exceptions, SQLite result codes and filesystem errno values.

#### Measured schema baseline and staged implementation

The operator ran the schema probe against an in-memory DuckDB database using the pinned host environment. It confirmed DuckDB **2.0.0**, exactly **29** main tables (28 projection/control tables plus `normalized_store_schema`), **342** columns and **514** constraints: 306 NOT NULL, 152 CHECK, 29 PRIMARY KEY, 24 FOREIGN KEY and 3 UNIQUE. The installed `duckdb_constraints()` metadata did **not** expose `is_deferred`; the implementation therefore fingerprints the fields actually returned by this pinned runtime and fails closed if that metadata shape changes. The measured canonical fingerprint is:

```text
094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208
```

The committed schema-v2 implementation pins DuckDB 2.0.0, includes the schema marker table in the fingerprint, requires the exact 29-table set, and compares both the live metadata and persisted marker with the checked-in constant. Initialization also compares its generated DDL with that constant before writing the marker. Version 1 is rejected; no automatic migration or marker rewrite exists.

The JSON adapter now exposes `SnapshotCatalogueUnavailableError` and `SnapshotArchiveUnavailableError`, both subclasses of `SnapshotLineageError`. It uses SQLite primary result codes and filesystem errno values, preserves missing catalogued archives and gzip/CRC/hash/schema contradictions as integrity errors, and avoids masking read failures when a read-transaction rollback also fails. Regression tests cover removed primary key with unchanged column metadata, SQLite BUSY versus CORRUPT, archive permission/EIO and missing-archive classification. **These new tests have not yet been run on the pinned host.** The earlier 534/534 result predates these code changes.

**Pinned-host acceptance PASS (2026-11-20, operator-run).** After pulling branch head `95bbf158db37800e071c6839d91e395f613a0454`, the pinned interpreter confirmed DuckDB **2.0.0**; M11 prerequisite tests passed **15/15** (0.935 s), JSON snapshot storage passed **32/32** (7.728 s), and the complete warning-visible research suite passed **539/539** (40.595 s). All suites ended `OK`, the shell reached `M11.3 PREREQUISITE VALIDATION COMPLETE` and exited 0. No ResourceWarning appeared. The malformed-UTF-8 diagnostic was the expected negative-path fixture. Focused counts are subsets of the complete count. This closes the schema-v2 and typed JSON I/O prerequisite gates at this exact branch state; it does not accept any worker implementation or authorize LIVE/production ingestion.

### Worker process and CLI contract

Create one module under `research/tools/xauusd_market_data/`, named `normalized_ingestion_worker.py`. It exposes a small testable `run_worker(config)` core and a `main(argv)` CLI wrapper. It is a finite one-shot process.

The CLI requires three explicit paths:
- `--catalogue`: existing regular SQLite archive catalogue;
- `--archive-root`: existing non-symlink immutable archive directory;
- `--database`: existing non-empty regular normalized DuckDB file.

There are no default paths and no CLI overrides for account mode, server, symbol, source namespaces or catalogue page maxima. Those are fixed by the existing contracts. The database must be file-backed; `:memory:` is not supported. The caller prepares a disposable database through the separate explicit initializer before invoking the worker. The worker never calls `initialize_normalized_store()`.

Startup order:
1. Parse and validate all explicit paths. Require a regular, non-symlink SQLite catalogue and a non-symlink archive directory. Call `require_existing_database_file()` before any DuckDB connection so a missing path can never be created accidentally.
2. Verify the imported DuckDB runtime is exactly the repository-pinned 2.0.0.
3. Enter `locked_duckdb_connection()`. Its non-blocking Linux `flock` must be acquired before opening the sole read-write DuckDB connection. Retain the lock and connection for the entire finite sweep. The worker then calls the strengthened `preflight_normalized_store()`.
4. If path validation, lock acquisition, database open or schema preflight fails, perform no source ingestion and exit non-zero. Never initialize or repair the store.
5. Close DuckDB before releasing the lock. The sidecar lock file is persistent and must never be unlinked.

The CLI has no scheduler or daemon mode. A future scheduler may invoke this finite command after a separate deployment decision.

### Deterministic bounded processing sequence

The worker uses one DuckDB connection, one lock, one candidate at a time and the existing bounded page APIs. It does not materialize a complete CSV or JSON inventory.

**CSV pass**

1. Start at the first page from `catalogue_snapshot.read_source_path_inventory_page()`. Carry its cursor in memory only. Use the API's default bounded page size; do not call the legacy catalogue-wide or unbounded selection path.
2. The inventory API has already filtered exact LIVE / HFMarketsKE-Live2 and validated each of the ten registered source-path contracts. The worker still passes each key to the public admission-state reader. It must not infer or widen the allow-list.
3. For each key, call `source_admission.read_source_path_state()` outside another DuckDB transaction:
   - `UNSEEN`: build a complete baseline snapshot with no checkpoint;
   - `ACTIVE`: build against the exact returned accepted checkpoint;
   - `QUARANTINED`: count as blocked and do not build, reconcile or clear it;
   - inconsistent/missing state history: record a candidate failure without inventing a checkpoint or repairing state.
4. Call `catalogue_snapshot.build_path_snapshot()` outside a DuckDB write transaction. On `CatalogueIntegrityError`, call `catalogue_snapshot.apply_catalogue_integrity_failure(db, key, error, decision_id)` using a fresh UUID decision ID. Only this typed integrity exception may reach the quarantine API. On `CatalogueUnavailableError`, record a retryable failure and do not quarantine. Continue with independent source paths when the database and inventory cursor remain trustworthy.
5. For a verified `SnapshotBundle`, call `source_admission.apply_snapshot()` with its exact snapshot/prefix/source descriptor and `write_source_family_facts`. Do not open an outer transaction: `apply_snapshot()` owns the complete per-path facts, quality, event and checkpoint transaction. It owns baseline/append/no-op/defer/quarantine decisions; the worker does not advance checkpoints.
6. Process candidates in inventory order. The API's stable order puts each run's paths contiguously and its manifest before its clock samples, including when they are on separate pages. Keep only one current-run context (`current_run_id` plus one manifest-gate state), reset it when the sorted run ID advances, and carry it across page boundaries. Assert monotonic run ordering. Do not keep a dictionary for every run or accumulate candidate keys.

**Manifest-to-clock gate**

Sorting alone is not authorization. For a run's manifest candidate, mark the gate open only when:
- admission returned BASELINE, APPEND or NOOP; and
- `manifest_history_storage.get_verified_xauusd_manifest_scope(db, run_id)` returns the current active, non-quarantined VERIFIED_XAUUSD scope whose projection still matches its accepted checkpoint.

A manifest DEFER, QUARANTINE, BLOCKED, failed read, missing candidate or non-verified scope leaves the gate closed. A previous verified manifest checkpoint must not authorize clock ingestion when the current manifest head is deferred or failed. When a clock candidate appears, skip it and count a dependency block unless the manifest gate for that exact run was opened earlier in this sweep. The clock writer's existing `_bind_manifest_epoch()` check remains the final in-transaction authority. After `apply_snapshot()` rolls back, classify `ClockManifestScopeError` as retryable dependency-blocked (exit 2); classify `ClockManifestEpochChangedError` and `ClockSampleSequenceError` as integrity/policy failures (exit 1) requiring operator review. Do not auto-reconcile either condition. Any other unrecognized writer exception is fatal (exit 3), not a generic continue.

The gate state must survive page boundaries but only for the current invocation. Runs do not share manifest state. Other source families continue to enforce their own current path, row-identity and source-specific contracts.

**JSON pass**

1. After the CSV sweep (or after a CSV inventory-stream failure has been recorded), scan `json_snapshot_storage.read_catalogued_snapshot_page()` from its first page using its stable (snapshot_id, snapshot_object_id) cursor and bounded page size. Never call `read_catalogued_snapshot_rows()` from the worker.
2. Build and fully verify each `SnapshotProjection` with `build_snapshot_projection()` before opening the DuckDB write transaction.
3. For one projection only: `BEGIN TRANSACTION`, call `write_snapshot_projection()`, then `COMMIT`. On a pre-commit failure, `ROLLBACK`. The adapter must remain transaction-neutral.
4. A successful result is INSERTED or exact-replay NOOP. A `SnapshotLineageError` for one candidate is reported as an integrity failure, leaves no partial parent/child rows, and does not stop independent JSON candidates. A typed transient JSON catalogue/archive availability error is reported as retryable, with no partial writes. There is no durable JSON failure/quarantine ledger in this milestone.
5. A DuckDB write/commit failure, failed rollback or unknown transaction outcome is fatal: stop the entire worker immediately. Do not continue under an uncertain writer state.

A page-level inventory error is different from a candidate-level archive error. If either page API rejects a page, it has not returned a trustworthy complete page/cursor. Stop that source stream; do not skip the bad page or guess a cursor. An inventory-level integrity error without one validated source key must not be converted into a per-path quarantine. The other independent stream may still run if DuckDB remains healthy.

### Moving catalogue semantics

SQLite catalogue pages are short independent read transactions. The worker does not hold one SQLite read transaction while decompressing archives or writing DuckDB. Therefore the whole invocation is not a point-in-time catalogue snapshot.

A candidate inserted behind the current in-memory keyset cursor may be missed by this sweep. This is intentional: every invocation starts again from the first page, and durable per-path checkpoints/JSON parent identities make a repeated scan safe. The terminal summary must call this a bounded keyset sweep, not a globally consistent snapshot or a permanent completeness watermark. No persisted cursor is added.

### Result accounting and process exit contract

Write no logs, caches, result files or reports. Emit one machine-readable JSON summary line to stdout at normal shutdown, with per-candidate failure diagnostics on stderr. Include:
- exact fixed scope and database schema version;
- CSV and JSON pages/candidates seen, normal actions, inserted/no-op counts and inventory-stream completion state;
- CSV DEFER, quarantine, existing-quarantine/state-block and manifest-dependency-block counts;
- candidate-level retryable and integrity failure counts;
- elapsed milliseconds and final exit code/status;
- an explicit indication that the catalogue scan is page-consistent but not one global SQLite snapshot.

Use these exit codes:
- **0 — COMPLETE:** both inventory streams exhausted; every discovered candidate was admitted/replayed or exactly inserted/replayed; no DEFER, dependency block, quarantine, candidate failure or page failure.
- **1 — DATA/POLICY INCOMPLETE:** catalogue/archive integrity failure, quarantine, existing quarantine, invalid scope, source-state inconsistency, clock/manifest binding conflict or JSON lineage conflict. Continue independent candidates/stream where safe, but never report success.
- **2 — RETRYABLE/DEFERRED:** transient catalogue/archive I/O, SQLite busy/unavailable, CSV DEFER, unverified manifest dependency or another explicitly retryable condition. Continue independent candidates/stream where safe. DEFER is not a completed ingestion and must not be counted as BASELINE/APPEND.
- **3 — FATAL:** invalid startup configuration/path, runtime-version mismatch, writer-lock failure, schema/preflight failure, DuckDB write/commit/rollback failure or unexpected internal exception. Stop the process immediately.

If multiple non-fatal categories occur, exit 1 takes precedence over 2. Fatal exit 3 takes precedence over both. The summary retains all category counts so an exit code does not hide concurrent failure types.

### Implementation phases

1. **Prerequisite hardening:** constraint-aware schema fingerprint/version 2, runtime-version guard and typed JSON transient/integrity error taxonomy. Add focused tests first.
2. **Worker core:** explicit config/result dataclasses, path validation, lock/preflight startup, sequential CSV paging/admission, manifest gate, sequential JSON paging/transactions and terminal summary.
3. **Failure classification:** typed per-candidate handling, stream-level page failure handling, exit-code precedence and fail-fast database semantics. No broad catch-and-continue around database writes.
4. **Integrated subprocess harness:** real worker discovery against disposable SQLite catalogue and immutable gzip fixtures, plus disposable file-backed DuckDB initialized through the explicit setup API. The harness must execute the actual worker core/CLI path, not pass prebuilt snapshots directly to `apply_snapshot()`.
5. **Pinned-host verification:** run focused worker/schema/JSON taxonomy tests and the complete warning-visible research suite using the pinned Python environment. Terminal output only; no persistent test logs or cache artifacts.

### Required integrated acceptance matrix

- Missing/empty/symlink database path, wrong runtime version, schema version mismatch, dropped/mutated key/foreign/check constraint, missing table and lock contention all fail before any source write. The worker never creates a missing database.
- CSV inventory pages are bounded, keyset-complete for the observed sweep, exact-scope and manifest-before-clock across page boundaries. A page error stops that stream without inventing a cursor; the independent JSON stream is still attempted if DuckDB is healthy.
- All ten registered source namespaces reach only their existing registered writers. No generic parser or fallback family is allowed.
- Per-path baseline, append, unchanged NOOP, partial-tail DEFER, repeated sweep, active quarantine, typed integrity quarantine and transient-unavailable retry preserve the existing admission/checkpoint invariants.
- A manifest split from its clock candidate by a page boundary still gates clock correctly. Missing/DEFER/quarantined/unverified manifest blocks clock, even where a previously accepted manifest projection exists. A verified manifest permits clock, while the clock writer rechecks and binds its actual manifest epoch.
- JSON page selection is bounded. Exact replay is NOOP. Duplicate snapshot IDs across a page boundary stop the JSON stream. Corrupt/missing/unsafe archives create no parent/children; retryable I/O is not misclassified as immutable corruption.
- A candidate-level source/archive failure does not corrupt or silently skip independent candidates. Page-level failure does not permit processing later pages with a guessed cursor.
- CSV process death after fact writes but before `apply_snapshot()` commits leaves neither facts nor checkpoint accepted; death after the call commits but before the worker summary is acknowledged is recovered as NOOP on the next full sweep.
- JSON process death after child writes but before COMMIT leaves neither parent nor children; death after COMMIT but before acknowledgement is recovered as exact NOOP.
- Lock ownership is released by process death/exit after DuckDB close semantics; the sidecar is not unlinked. No two worker processes write concurrently.
- A new catalogue head inserted behind the current page cursor is found by the next invocation from page one; no durable cursor is trusted.
- All test processes and databases are disposable and synthetic. No LIVE archive ingestion, production database access, Common Files access, scheduler or trading occurs.

Test-only crash hooks may be injected by the subprocess harness through an internal Python observer/callback that is not exposed as a CLI option or environment-controlled production failpoint. The CLI must not ship a user-accessible fault-injection switch.

### Self-challenge: what can still break, what is overkill, what was missed

**What can still break**
- The catalogue can change between pages; the worker cannot claim a global point-in-time sweep. A later full scan is the recovery path.
- Manifest and clock can straddle a page boundary. A simple sorted list is not enough; the per-run outcome gate and current verified-scope helper are mandatory.
- A deferred manifest may leave an older verified projection in DuckDB. That old projection must not authorize the clock for a newer deferred head in the same sweep.
- A page-level exception gives no safe page cursor. Continuing with a guessed cursor could permanently skip a malformed candidate; the affected stream must stop.
- A commit acknowledgement can be lost after durable commit. Restart must rely on exact CSV checkpoint or JSON parent/child replay, never on an in-memory success flag.
- A schema with the right columns but missing constraints can accept duplicated or orphaned facts. Constraint-aware preflight must compare against a checked-in expected fingerprint, not merely compare the live schema with a marker generated from that same live schema.
- Current JSON errors collapse some temporary I/O into `SnapshotLineageError`. Until typed subclasses exist, a worker cannot honestly distinguish retryable I/O from permanent integrity contradiction.

**What is deliberately not added**
- No broker/MT5 communication, AI inference, strategy logic, scheduler, web service, async runtime, distributed queue, generic workflow engine, persistent inventory watermark, new progress ledger or automatic reconciliation.
- No separate worker transaction wrapper around CSV admission; doing so would violate `apply_snapshot()` transaction ownership.
- No JSON transaction hidden inside `write_snapshot_projection()`; the worker owns exactly one parent/children transaction.
- No persistent JSON error table; the full rescan and immutable parent identity are sufficient for this finite first worker.

**Missed or deferred acceptance gates**
- M11.3 synthetic worker success is not independent rebuild equivalence, a scale/resource profile, a throughput/freshness SLO or disaster-recovery acceptance.
- A later milestone must compare a worker-populated disposable store with an independent rebuild from the same immutable archive, profile bounded memory/runtime against the real collector cadence, and test restore/reopen. Those remain prerequisites to any LIVE-ingestion authorization review.
- The CLI's zero exit means the observed bounded sweep completed cleanly; it does not prove no new catalogue object appeared behind a cursor during the sweep.
- A per-run manifest dictionary would grow with catalogue size. The ordered inventory makes it unnecessary; one current-run gate keeps this state bounded.

**Decision:** implement the two pre-worker API fixes, then the one-shot worker and real orchestration tests in the order above. Do not start implementation until this plan and its challenge are reviewed in the three project architecture documents. No LIVE ingestion, production normalized database, scheduling, reporting or trading is authorized by M11.3.

## 17.76 M11.3 one-shot normalized-ingestion worker implementation staged (2026-11-20)

**Implementation committed; pinned-host worker acceptance pending.** The schema-v2 and typed JSON I/O prerequisites from §17.75 passed pinned-host validation at branch head `95bbf158db37800e071c6839d91e395f613a0454` (DuckDB 2.0.0, M11 15/15, JSON 32/32, complete suite 539/539). The worker implementation and its test module are now committed at branch head `0181d129475cdc13c866827a3a08aac85c4a2d87`; these newer files have not yet been run on the pinned host.

### Implemented process boundary

New `research/tools/xauusd_market_data/normalized_ingestion_worker.py` exposes `run_worker(config)` and a narrow CLI requiring exactly the explicit `--catalogue`, `--archive-root` and `--database` paths. It validates the existing database before opening DuckDB, then uses the existing writer lock, schema-v2 preflight and one connection. No automatic initialization, migration, path defaults, scope overrides, page-size overrides, environment-controlled failpoints or background service mode were added.

The worker runs bounded CSV pages before bounded JSON pages. CSV state reads and archive verification occur outside the admission write transaction; `apply_snapshot()` retains ownership of its facts/checkpoint transaction and receives the existing ten-family `write_source_family_facts()` dispatcher. A typed `CatalogueIntegrityError` alone can invoke quarantine; transient catalogue unavailability remains retryable. A single current-run manifest gate persists across page boundaries and resets when the run ID advances. It opens only after manifest BASELINE/APPEND/NOOP plus a current verified scope tied to the admitted epoch. A pre-existing quarantined clock path is reported as quarantined before manifest dependency gating. The clock writer's in-transaction manifest binding remains authoritative.

JSON uses only bounded keyset pages, verifies one complete projection before BEGIN, then writes parent and children in one worker-owned transaction. Exact replay is NOOP. Known transient JSON catalogue/archive failures are retryable; missing archives and lineage contradictions remain integrity failures. Unknown transaction/write/commit/rollback failures stop the worker. The terminal JSON summary carries per-stream completion, action counts, failures, elapsed time and `not_global_snapshot=true`; diagnostics go to stderr. No persistent logs, test outputs or cursor state are created.

### Worker-specific regression coverage added

New `tests/test_normalized_ingestion_worker.py` currently contains **14 tests**:
- real disposable SQLite/gzip/file-backed-DuckDB CSV tick baseline and exact replay;
- JSON parent/child insert and exact replay;
- missing archive versus retryable catalogue classification;
- schema-v1 refusal and proof that a missing database is not created;
- real CLI argument requirement and execution;
- manifest gate retained across a page boundary and reset when the run ID advances;
- real subprocess SIGKILL before and after COMMIT for CSV and JSON, followed by restart/replay checks.

The existing dispatcher suite remains responsible for its ten-family route parity. **Integrated worker execution for all ten CSV families is not yet covered by the new worker-specific subprocess suite**; the current end-to-end worker fixture exercises the tick route. Worker-specific DEFER/quarantine/error-precedence and page-failure acceptance also need explicit coverage. Do not describe these as passing until tests exist and run.

### Current status and remaining acceptance

The implementation is code-staged, not accepted. Next pinned-host gate: run the focused 14-test worker module and the entire warning-visible research suite with the pinned interpreter. Fix any failing test or implementation path remotely, then rerun both gates. Record exact results and code head.

After that, still required before this worker can be considered a complete M11.3 acceptance: integrated coverage for all ten CSV families; explicit worker-level DEFER, quarantine, typed archive transient and page-level failure/exit precedence tests; all exit codes and fatal transaction handling; independent rebuild equivalence; restore/reopen verification; and resource/runtime profiling. A successful synthetic worker run remains separate from LIVE-ingestion authorization.

**Boundary unchanged:** fixtures only for tests. No HFM LIVE catalogue/archive has been normalized by this worker; no Common Files or terminal process is accessed. No production DuckDB database, scheduler, reporting service or trading use is authorized.


## 17.77 M11.3 worker acceptance hardening plan (2026-11-20)

The first pinned-host worker gate is now accepted at branch head `90d3a9dab2bc52a3f6617b68dc69dbe52a330e79`: focused worker subprocess tests **14/14** (8.989 s) and complete warning-visible research suite **553/553** (53.899 s), using the pinned DuckDB 2.0.0 interpreter and `-B -W always::ResourceWarning`. No ResourceWarning appeared. Expected negative-path diagnostics were emitted. CSV and JSON SIGKILL-before/after-COMMIT restart/replay cases all passed. This evidence is operator-run on the pinned host, not GitHub CI, and accepts only the current worker test scope.

### Remaining worker orchestration coverage

The 14-test worker module currently drives real end-to-end CSV ingestion for the tick family only. The ten-family dispatch map and individual adapters have separate tests, but they do not prove the real worker inventories, verifies, admits and persists every source family. The next implementation slice must add:

1. One disposable end-to-end worker fixture with all ten exact registered CSV families in one LIVE / HFMarketsKE-Live2 / XAUUSD source run. Use the existing adapter fixture row builders and canonical ordered headers; publish immutable gzip objects and catalogue observations through the real SQLite catalogue APIs. Include manifest and clock in the same run so the verified-manifest-before-clock gate is exercised by the real inventory order. Assert ten BASELINE admissions, one persisted source-path control/checkpoint per family, and typed facts/quality rows in each family table. JSON remains empty in this test so the CSV route is independently auditable.
2. Worker-level DEFER handling with exit 2 and no false completion/success accounting. Prefer a real partial-tail source transition if the existing catalogue fixture API permits it; otherwise isolate the worker classification boundary explicitly and retain the existing source-admission transition tests as separate evidence.
3. A readable-but-corrupt immutable CSV archive that produces typed `CatalogueIntegrityError`, persists quarantine through the existing quarantine API, and leaves the source path QUARANTINED on restart. Also prove known transient catalogue/archive errors remain retryable and never quarantine.
4. CSV and JSON page-level failure coverage: typed retryable/integrity page errors stop only the affected stream when the database remains healthy; unexpected page exceptions stop the worker fatally and do not start subsequent streams. Candidate-level errors must not be confused with page-level failures.
5. A direct exit-precedence matrix for COMPLETE (0), integrity/policy incomplete (1), retryable/deferred (2), and fatal (3), including mixed conditions. Fatal outranks integrity, which outranks retryable/deferred.

All fixtures remain disposable synthetic software inputs. No 247-labelled data, other symbols, DEMO data, LIVE catalogue/archive, MT5 Common Files, terminal process or production normalized database may be used. Do not weaken source validators to make a test fixture pass.

### Self-challenge and design limits

- Reusing existing adapter row builders avoids cloning schemas or inventing accepted values, but tests must still assert that serialized headers exactly equal the registered ordered contract and that run/path binding is exact.
- A single combined all-family run exercises the true dispatcher and ordering but can obscure failures; retain per-family table/count assertions and the existing isolated adapter suites.
- The manifest gate is stateful across pages and run IDs. The all-family integration case is intentionally one run; the existing cross-page/reset tests remain separate and mandatory.
- Do not treat a mocked DEFER result as proof that source-admission correctly detects an incomplete append. A real partial-tail transition is preferred; if not feasible, label the test as worker classification coverage and do not overclaim transaction semantics.
- Quarantine is permitted only for typed catalogue integrity. A generic exception, filesystem unavailability or SQLite BUSY/LOCKED must never be persisted as source corruption.
- Page errors lack a trustworthy next cursor. Stop that stream instead of skipping ahead or guessing a cursor. A fatal worker/page/transaction error must stop the entire process; a typed candidate failure may continue only after its transaction has safely rolled back or never began.
- These tests are synthetic software acceptance only. Independent rebuild equivalence, restore/reopen and representative resource profiling remain later acceptance gates. No LIVE admission or production database is approved.

**Decision:** complete these worker-specific gaps, rerun the focused worker module, the ten-family dispatcher suite, and the full warning-visible research suite on the pinned host, then update the three architecture records with exact code head and results. No LIVE-ingestion authorization is implied.



## 17.78 M11.3 worker coverage — pinned-host synthetic acceptance (2026-11-20)

The expanded worker acceptance tests contain **26 worker-specific tests**, up from 14. The test-only partial-tail fixture correction is commit `0eeeaf97deaa556511b9f1583032f38129a0a020`. Pinned-host synthetic acceptance **PASSED** at branch HEAD `682f03e4243b32c0e2f257f4eba051074e5955fa` on 2026-11-20 using DuckDB 2.0.0; detailed operator results are recorded below.

New real-fixture coverage includes:
- all ten exact CSV families through the worker in one disposable SQLite/gzip/DuckDB run, with canonical adapter headers/row builders, ten BASELINE admissions, per-family fact tables, controls/checkpoints, and an actual VERIFIED_XAUUSD manifest scope plus clock-to-manifest binding;
- a real tick partial-tail APPEND_ONLY observation that is DEFERred with exit 2 and leaves the accepted checkpoint observation ID, count and source hash unchanged;
- a corrupted immutable tick archive producing typed CatalogueIntegrityError and persistent QUARANTINED state;
- a transient CSV candidate read error that remains UNSEEN and is never quarantined;
- CSV/JSON page-level typed failures, unexpected page failures, JSON typed archive-unavailability, fatal admission failure and explicit exit-code precedence.

The tests still use synthetic software fixtures only. The exact production validators and worker remain unchanged; the previous nine-column fixture mistake is not repeated. The earlier 14/14 worker and 553/553 complete-suite result at `90d3a9d` is retained as historical baseline only; it does not validate the 12 added tests. Those added tests later passed the expanded pinned-host gates below.

### First pinned-host run: fixture metadata defect found

At code/document head fbd6620623714d99284f172e14c1c2780bf177d3, DuckDB 2.0.0 was verified and the 26-test worker module ran: **25 passed, 1 failed**. The only failure was the real partial-tail test. The candidate archive contains the previously complete tick row plus one unterminated incomplete final row, so the strict catalogue verifier derives **2 observed logical rows** and **1 complete fact row**. The test helper incorrectly registered both source_objects.record_count and chunks.row_count as 1. The verifier correctly rejected the metadata mismatch (derived observed count 2 versus stored count 1) as integrity before the worker could reach the DEFER decision. This is a fixture metadata defect; it is not evidence of a worker/admission failure.

**Test-only correction committed and subsequently validated:** commit `0eeeaf97deaa556511b9f1583032f38129a0a020` sets the appended synthetic observation's source_objects.record_count and chunks.row_count to 2, retains the single complete tick fact, and asserts both observed metadata values. The actual worker DEFER/checkpoint assertions remain in the test. No production verifier, worker or admission code was changed. The corrected isolated regression and all requested pinned-host gates passed, as recorded below.

### Plan challenge

- **What breaks if the wrong fix is used:** weakening the catalogue count check would permit archive/catalogue disagreement; setting metadata to complete rows would erase the verifier's deliberate observed-versus-complete distinction; changing production DEFER logic would hide a fixture error.
- **What the corrected fixture must prove:** two observed logical rows, one complete row, an actual worker DEFER/exit 2, unchanged accepted checkpoint ID/count/hash, unchanged ACTIVE state and exactly one persisted tick fact.
- **Scope boundary:** only the deterministic synthetic test fixture is changed. No LIVE catalogue/archive or production database is an input.

### Pinned-host synthetic acceptance — PASS (2026-11-20)

The operator pulled branch HEAD `682f03e4243b32c0e2f257f4eba051074e5955fa`, verified DuckDB **2.0.0**, and ran these commands with `-B -W always::ResourceWarning`:

| Gate | Result | Elapsed |
|---|---:|---:|
| Isolated real partial-tail DEFER regression | **1/1 PASS** | 0.370 s |
| Expanded worker module | **26/26 PASS** | 14.633 s |
| Ten-family source dispatcher | **6/6 PASS** | 1.154 s |
| Complete research suite | **565/565 PASS** | 64.599 s |

The complete suite ended `OK` and the command exited successfully. No ResourceWarning appeared. The malformed-UTF-8 and worker negative-path messages are expected diagnostics from tests that intentionally exercise error handling; they are not failures. The focused worker and dispatcher counts are included in the 565-test complete suite; the isolated DEFER regression was also run separately before the module.

The corrected DEFER case emits the typed retryable `APPEND_SUFFIX_NOT_COMPLETE_YET` decision and preserves accepted observation ID/count/source hash, ACTIVE control state and the single complete tick fact. The ten-family worker integration verifies all ten family fact tables, admissions/checkpoints, manifest scope and clock binding. SIGKILL-before/after-COMMIT CSV and JSON cases, replay/no-op, persistent quarantine, non-quarantine transient handling, page isolation and fatal-stop behavior all passed at this synthetic fixture scope.

This is **operator-run pinned-host synthetic software acceptance**, not GitHub CI or LIVE ingestion. It does not authorize a production normalized database, MT5/Common Files access, scheduled ingestion, reporting or trading. Do not use real LIVE catalogue/archive inputs for these tests.

**Still later:** independent rebuild equivalence, restore/reopen verification and representative resource/runtime profiling remain required before a separate LIVE-ingestion review. No LIVE ingestion, production normalized database, scheduling, reporting or trading is authorized.


## 17.79 M11.4 combined normalized-store rebuild and recovery design (2026-11-20)

M11.3 worker orchestration and all-ten-family CSV dispatch are now pinned-host accepted for synthetic fixtures (§17.78). Before adding another runtime feature, the next gate is proof that the **complete schema-v2 store** can be exported/imported, closed/reopened, and rebuilt from immutable source inputs without relying on the original DuckDB database's checkpoints or facts.

### Existing implementation audit

The existing `profile_tick_archive_writer.py` must not be treated as a complete M11.4 harness:

- Its catalogue selector accepts only `ticks_XAUUSD_*.csv` paths and assigns the tick namespace.
- Its rebuild initializer creates admission state plus tick fact tables and writes only through `write_tick_archive_facts()`.
- Its exact comparator includes tick quality/facts and shared admission state, but not the other nine family fact/quality tables or JSON parent/child lineage.
- Its DuckDB EXPORT/IMPORT and source-rebuild flow is useful precedent, but its existing acceptance is tick-scope only.

By contrast, schema v2 requires all ten CSV families plus `snapshot_object_facts` and `snapshot_json_occurrences`; the one-shot normalized worker routes all ten CSV families and the separate JSON stream. Therefore no tick-only P1 profile result may be relabelled as full worker recovery/equivalence evidence.

### Required M11.4 proof sequence

1. **Table/identity inventory before implementation.** Enumerate every schema-v2 table, ordered columns/types/constraints, primary and foreign-key semantics, natural keys, generated IDs and timestamp fields. Define explicit stable projections. Do not blanket-ignore columns or assume UUIDs/timestamps are harmless. For CSV admission state, canonicalize generated epoch/decision identifiers through their source-path and event relationships while comparing all semantic fields. Keep JSON parent object IDs, source hashes, pointers, array indices and child values exact.
2. **Complete synthetic source fixture.** Use a disposable read-only SQLite catalogue, immutable gzip archives and valid synthetic JSON snapshot objects. Cover all ten registered CSV families and JSON parent/child lineage, exact LIVE / HFMarketsKE-Live2 / XAUUSD scope, manifest-before-clock dependency and representative nullable/Decimal/duplicate-occurrence cases. No real market archive is a software fixture.
3. **Source-built baseline.** Initialize a fresh schema-v2 database explicitly, run the one-shot worker against that fixture and require a complete result. Capture a canonical digest for each table and family, not just aggregate row totals.
4. **Export/import restore.** Close the source-built writer, EXPORT DATABASE into disposable Parquet/SQL files, IMPORT DATABASE into a different empty path, close it, then open it in a separate process and run strict schema-v2 preflight. Compare schema columns/constraints and exact canonical table contents. Probe malformed/incomplete export input and ensure it cannot be mistaken for a restored database.
5. **Clean-source rebuild.** Build a third empty database from the same immutable SQLite/gzip/JSON inputs with no copy of the original DuckDB file, fact tables, admission rows or checkpoints. Require all source objects to be re-admitted from an empty schema-v2 state. Compare it with the source-built and imported stores across all CSV family facts/quality, admission semantics, manifest/clock binding and JSON parent/child occurrences. This proves source reproducibility from the archive, not an independent parser implementation; say so explicitly.
6. **Restart and replay.** In separate processes, close/reopen the restored and rebuilt stores, rerun schema preflight, run the worker again and prove exact replay/no-op without fact, quality, event or checkpoint duplication. Verify writer lock release/reacquisition and read-only handoff.
7. **Failure and cleanup.** Inject failure during export/import and before/after worker commits using disposable files. A failed restore must remain unaccepted and must not replace a valid source. All temporary databases, Parquet files and spill directories must be removed. Terminal output only; no persistent result logs unless specifically approved.

### Plan challenge and boundaries

- **False independence:** building a fresh DB with the same worker proves clean-source reproducibility and absence of dependency on old checkpoints; it does not prove a second parser implementation. Do not call it independent implementation validation.
- **False equality:** equal row counts are insufficient. Compare ordered values, Decimal values, source hash/object provenance, ordinals, quality disposition, JSON pointers/indices, schema constraints and state relationships. Generated identifiers may be normalized only through an explicit stable mapping; all excluded volatile fields must be listed per table.
- **Restore semantics:** an imported DB may preserve rows while losing or changing constraints/metadata. Validate the schema-v2 fingerprint and actual constraint definitions after import, not merely that IMPORT returned successfully.
- **Scope creep:** do not add a daemon, scheduler, backup service, second writer, queue, production path or generalized restore framework. Keep the first acceptance harness finite, explicit, disposable and operator-invoked.
- **Safety boundary:** synthetic acceptance first. Any later real-source profile must be separately reviewed against a fixed HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD source manifest and use scratch space outside the catalogue, immutable archive and Git worktree. No LIVE ingestion, production DB, Common Files access, reporting or trading is authorized by this design.

Implementation starts only after this table/identity matrix and comparison protocol have been reviewed in PRD, architecture and architecture-short. The first code slice should be the synthetic complete-store recovery/equivalence test harness, not a new production worker mode.### M11.4 per-table identity and canonical comparison matrix

The schema-v2 contract is **29 main tables**: four admission tables, twenty ten-family CSV fact/quality tables, two cross-family dependency tables, two JSON lineage tables, and the schema marker. The implementation must assert this exact table set via `REQUIRED_TABLES | {SCHEMA_TABLE}`; it must not maintain a drifting parallel table allow-list.

| Table(s) | Primary/natural identity | Source rebuild comparison rule |
|---|---|---|
| `source_path_epochs` | Generated `source_epoch_id`; natural path identity `(source_namespace, run_id, source_relative_path, epoch ordinal)` | Map epoch ID to natural path identity; map opening/closing decision IDs to normalized admission events; normalize only `opened_at` / `closed_at` |
| `source_path_checkpoints` | `source_epoch_id` | Map epoch ID; normalize only `updated_at`; preserve source object/hash, size, complete record count, header/prefix hashes and accepted observation cursor exactly |
| `source_path_control` | `(source_namespace, run_id, source_relative_path)` | Map active epoch and quarantine event IDs; normalize only `updated_at`; preserve state and last-observed cursor |
| `source_admission_events` | Generated `decision_id`; semantic identity includes namespace/run/path, event type, observation, object, relationship and reason | Map decision ID by that complete semantic event identity and map source epoch; normalize only `occurred_at`; preserve detail, evidence JSON and ruleset version |
| Ten CSV quality tables: `tick_occurrence_quality`, `tick_poll_metric_occurrence_quality`, `collector_event_occurrence_quality`, `quote_snapshot_occurrence_quality`, `collector_manifest_occurrence_quality`, `clock_sample_occurrence_quality`, `completed_bar_occurrence_quality`, `forming_bar_sample_occurrence_quality`, `session_schedule_occurrence_quality`, `symbol_specification_occurrence_quality` | `(source_epoch_id, data_record_ordinal)` | Map only source epoch ID; compare source object/hash, quality disposition, issue codes and ordinal exactly |
| Ten corresponding CSV fact tables: `tick_facts`, `tick_poll_metrics`, `collector_events`, `quote_snapshots`, `collector_manifest_entries`, `clock_samples`, `completed_bars`, `forming_bar_samples`, `session_schedules`, `symbol_specifications` | `(source_epoch_id, data_record_ordinal)` | Map only source epoch ID; preserve every remaining field exactly, including broker-clock strings, nullability, numeric values and Decimals |
| `collector_manifest_run_scope` | `source_epoch_id` | Map source epoch ID; compare scope status, run identity, manifest object/hash, configured symbols, run history, issue codes and record count exactly |
| `clock_source_manifest_bindings` | `clock_source_epoch_id` | Map clock and manifest epoch IDs; normalize only `bound_at`; preserve the exact run and manifest object/hash/count binding |
| `snapshot_object_facts` | `snapshot_object_id` (also unique snapshot ID) | Exact equality; parent identity derives from immutable snapshot ID and uncompressed payload SHA-256 |
| `snapshot_json_occurrences` | `(parent_snapshot_object_id, json_pointer)` | Exact equality; preserve parent SHA-256, collection pointer, array index, child family, value kind and serialized value |
| `normalized_store_schema` | `schema_name` | Exact marker name/version/fingerprint; normalize only `initialized_at` for a fresh source rebuild |

The full fact-table set is fixed by the schema-v2 DDL; every table is introspected for ordered columns and primary-key positions. The schema-v2 fingerprint and DuckDB constraint metadata must pass preflight in source, imported and rebuilt databases. The matrix above is the only permitted canonicalization list. Any unlisted column, identifier or timestamp remains byte/value-exact. In particular, do **not** normalize raw market timestamps, source `published_utc`, source CSV values, JSON numeric values or any source hash.

Two comparison modes are mandatory:
- **Source DB versus IMPORT DB:** exact ordered rows and exact schema/constraint metadata, including system timestamps and generated IDs. Export/import must preserve the database, not merely its logical values.
- **Source DB versus clean-source rebuild:** exact ordered rows after only the explicit generated epoch/event-ID mapping and six system timestamp-field normalizations above. Epoch mapping is keyed by source namespace/run/path; the first acceptance fixture contains exactly one baseline epoch per path. Admission-event mapping uses the full semantic identity and rejects ambiguous duplicate keys rather than guessing.

### M11.4 implementation plan and plan challenge

The first implementation slice is a test-only module `tests/test_normalized_store_recovery.py` plus a narrow synthetic fixture helper. The fixture registers all ten CSV families and one rich, valid JSON snapshot into one disposable SQLite catalogue and immutable gzip archive. A fresh schema-v2 source DB is populated only through the actual one-shot worker. A second empty DuckDB path receives EXPORT/IMPORT. A third independently initialized empty DB is populated from the same read-only source fixture by a fresh worker run, with no original DuckDB rows/checkpoints copied.

The harness must:
1. Assert all 29 tables and require non-empty evidence for all ten CSV quality/fact pairs, manifest scope, clock binding, JSON parent and JSON children.
2. EXPORT the closed source DB; IMPORT into a distinct empty path; close/reopen in a child process and require `preflight_normalized_store()` plus exact row/constraint equivalence.
3. Build the third DB from only the immutable source catalogue/archive and require baseline admissions/JSON inserts, then compare all 29 tables using the matrix.
4. Run writer → read-only reader → writer child-process handoff for the restored/rebuilt files, requiring strict schema preflight and state counts to remain stable.
5. Replay the same one-shot worker against source, imported and rebuilt DBs. Require CSV NOOP for all ten paths, JSON NOOP, no fact/quality/event/child duplication and no checkpoint movement.
6. Measure phase elapsed time, process peak RSS, DuckDB/WAL sizes, export bytes, import/rebuild durations and comparison cost for the small synthetic fixture. These are observations, not capacity SLO claims.
7. Verify source catalogue and archive hashes are unchanged and all scratch files are removed on both pass and failure.

Comparator self-tests must deliberately change a fact value, source provenance/quality field, and JSON child value in disposable copies and prove each mismatch is detected. A missing/incorrect schema constraint must fail preflight. A damaged/incomplete export must not be accepted as restored. Existing SIGKILL tests remain the independent CSV/JSON commit-boundary proof.

**Plan challenge / things not to fake:**
- Row counts or matching aggregate digests alone are insufficient. Retain table-specific mismatch diagnostics and exact ordered row comparison for the fixture.
- An epoch ID is not a source identity; a decision ID is not a stable business key. Map them by their relationships and fail on ambiguous mappings.
- A fresh rebuild by the same worker proves reproducibility from immutable evidence and independence from the original DuckDB file; it does not prove a second parser implementation is correct.
- Exact import and canonical rebuild are different contracts. Normalizing volatile fields during import would conceal a damaged restore.
- Synthetic resource measurements cannot establish real arrival rates, freshness, backlog drain or operational capacity.
- Derive the eventual cadence SLO only from a separately reviewed real HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD source population: observed poll intervals, batch/record arrival distribution, completed archive publication cadence, JSON snapshot cadence, and actual processing/resource measurements. State the required backlog-drain/freshness calculation and repeat/confirm it on a separately pinned manifest. **No numeric SLO is assigned from synthetic fixtures or guessed from the nominal timer interval.**
- Do not add a scheduler, daemon, second writer, backup service, generic storage abstraction or production restore command in this test milestone.

After implementation, operator-run gates will execute the isolated recovery module and the complete warning-visible research suite under DuckDB 2.0.0. Synthetic acceptance does not authorize LIVE ingestion or a production normalized database.

### M11.4 full-store recovery harness — implementation staged, pinned-host validation pending (2026-11-20)

A dedicated test-only integration module is now committed at `research/tools/xauusd_market_data/tests/test_normalized_store_recovery.py`. It contains one end-to-end acceptance test and disposable fixture/helper functions. It has **not** been executed on the pinned host; no M11.4 PASS is claimed.

Current harness behavior:
- Registers all ten CSV families and one rich JSON snapshot in a disposable SQLite catalogue and immutable gzip archive, with synthetic LIVE / HFMarketsKE-Live2 / XAUUSD identity only. The fixture includes two same-millisecond/same-price tick occurrences with distinct ordinals, two poll/quote sequences, a missing-quote row with nullable fact fields, Decimal price/specification values and a high-precision JSON number.
- Explicitly initializes schema v2, populates DB1 using the real worker, exports DB1, imports DB2, and rebuilds DB3 from only the original immutable source inputs using a separate fresh worker invocation.
- Requires all 29 schema-v2 tables and populated CSV fact/quality pairs, admission state, VERIFIED_XAUUSD manifest scope, clock binding, JSON parent and child lineage.
- Compares DB1→DB2 exactly across table rows, ordered columns and actual DuckDB constraints; compares DB1/DB2→DB3 using the §17.79 canonical mapping. It normalizes only declared generated epoch/decision IDs and system timestamps. The canonical map explicitly includes `active_source_epoch_id` and both quarantine-event reference columns; duplicate/ambiguous event identities fail closed.
- Probes deliberate fact-value, source-provenance, quality-issue and JSON-child drift; probes a malformed export and removal of the `tick_facts.bid` NOT NULL constraint, which must fail schema-v2 preflight.
- Reopens each store in separate writer/read-only/writer processes, compares per-table row hashes across handoff, then replays the worker against all three stores and requires ten CSV NOOPs plus one JSON NOOP without data/state drift.
- Hashes the SQLite catalogue and every immutable archive file before/after and removes the full scratch root, including source, DuckDB, export, Parquet and spill artifacts.
- Prints phase timings, process RSS observations, SQLite/archive/DB/WAL/export sizes and a note that no cadence SLO is assigned from synthetic input.

### M11.4 pinned-host validation command

Use the pinned DuckDB 2.0.0 virtual environment and terminal output only. The isolated recovery module runs first; the complete warning-visible research suite then provides regression coverage. The full suite includes the new recovery module, so its one integration test is not an additional hidden count.

```bash
(
set -Eeuo pipefail

REPO="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
BRANCH="work/xauusd-snapshot-exporter-20261116"
TESTS="$REPO/research/tools/xauusd_market_data/tests"

cd "$REPO"
git pull --ff-only origin "$BRANCH"
echo
echo "=== CODE HEAD ==="
git log -1 --format='%H %s'

export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$REPO/research/tools/xauusd_market_data:$TESTS${PYTHONPATH:+:$PYTHONPATH}"

echo
echo "=== VERIFY PINNED DUCKDB ==="
"$PY" -B -c 'import duckdb; print("DuckDB:", duckdb.__version__); assert duckdb.__version__ == "2.0.0"'

echo
echo "=== M11.4 FULL-STORE RECOVERY / REBUILD ==="
"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_normalized_store_recovery.py' -v

echo
echo "=== COMPLETE WARNING-VISIBLE RESEARCH SUITE ==="
"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_*.py' -q

echo
echo "=== M11.4 SYNTHETIC RECOVERY GATES COMPLETE ==="
)
```

**Validation status:** staged only. The operator must run the focused recovery test and full suite. Fix every failure and repeat the gates before accepting M11.4. Tests use disposable synthetic files only; never point them at real LIVE catalogue/archive paths or a production database.

**Scope and SLO boundary:** synthetic elapsed time/RSS/file sizes are diagnostics, not market-capacity acceptance. A numeric cadence SLO remains deliberately unassigned until actual poll/batch arrivals, completed archive publication cadence, JSON snapshot cadence and backlog-drain/resource measurements are gathered from a separately reviewed, fixed exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD manifest and a confirmatory profile. No LIVE ingestion, production DB, Common Files access, scheduling, reporting or trading is authorized by this harness.

## M11.4 pinned-host recovery run — schema fingerprint failure (2026-11-20)

The first operator-run M11.4 attempt used the intended branch code head `78c5c88fe85e236887775ef86e76bbed6c42e686` and DuckDB `2.0.0`. The focused recovery module started, built DB1 through the production worker against disposable synthetic inputs, exported DB1, and imported the export into a fresh DB2. DB1 passed complete-store preflight. DB2 failed `preflight_normalized_store()` in `_assert_complete_store()` because its live schema fingerprint differed from the pinned v2 fingerprint.

The run did not reach exact row comparison, DB3 clean-source rebuild, negative data/provenance probes, writer/read-only/writer process handoff, replay, or resource profile. Because the shell used `set -e`, the complete research suite did not run. This is a real M11.4 failure, not a pass. It does not establish row loss or corruption; no table-row comparison was reached. The actual structural versus catalog-metadata cause remains unproven.

**Diagnostic now staged:** commit `be577e55a9a04b4d94ad8d2938a923af37d0bcfa` adds `_schema_fingerprint_difference()` to the focused harness. When restored DB2 fails schema preflight, it now captures the fingerprint inputs from DB1 and DB2, reports both fingerprints, and prints per-table added/removed constraint records plus column metadata deltas before temporary cleanup. This changes diagnostics only; it does not alter schema preflight, the expected fingerprint, stored marker, or the acceptance contract. The diagnostic has not yet been exercised on the pinned host. Next run the focused module and use its exact metadata diff to decide the corrective change. Do not relax the schema fingerprint or ignore constraint differences.

M11.4 remains **implementation staged / host validation failed pending diagnosis**. No LIVE data, MT5 Common Files, production catalogue/archive, production DuckDB database, or trading system was accessed or modified.



### M11.4 restore fingerprint diagnosis and corrective design (2026-11-20)

The pinned-host diagnostic at code head `9a898c3e10f6241f30856c61336b58d89de50c46` reports no column differences between DB1 and imported DB2, but raw `duckdb_constraints()` records differ across many tables. Constraint counts are equal in the reported examples; the raw record comparison includes `constraint_index`, which DuckDB documents as a constraint's position in its table definition. That position is catalog-order metadata, not the semantic identity of a constraint.

**Correction design:** preserve the pinned schema-v2 DDL fingerprint and every semantic constraint check. Build a pristine in-memory reference schema from the checked-in ten-family and JSON DDL, verify that its original ordered fingerprint still equals the independently pinned v2 fingerprint, then compare the live database's columns and constraint multiset against that reference. Exclude only `constraint_index` from semantic matching; retain constraint type, text/expression, affected column indexes/names, constraint name, referenced table/columns and deferred status when available. This lets export/import reconstruction reorder catalog positions without weakening NOT NULL, CHECK, PRIMARY KEY, UNIQUE or FOREIGN KEY validation. The DB1/DB2 row comparator must use the same semantic constraint representation.

Add direct negative tests proving that changing only a constraint position preserves semantic equality while changing a constraint definition, name, affected column or FK target does not. Keep the deliberate `tick_facts.bid NOT NULL` removal probe fail-closed. No schema version or marker rewrite is authorized by this metadata correction.

M11.4 remains **failed / corrective implementation and pinned-host revalidation pending** until the focused recovery test reaches exact row comparison, DB3 rebuild, negative probes, process handoff, replay and resource report, and the full warning-visible research suite passes. This is synthetic-only validation; it does not authorize LIVE ingestion or a production normalized database.


### M11.4 semantic constraint fingerprint correction — implementation staged (2026-11-20)

Corrective code is committed at `cc13ae047b0803140122d4cf3cc95a80014721fb`, with the raw-diagnostic follow-up at `aea3645dd421e5c4ed61e5244477833f4eedca0f`.

`normalized_store_schema.py` now constructs a cached pristine in-memory reference using the same checked-in ten-family and JSON schema initializers plus the v2 marker table. The reference's original, order-sensitive DDL fingerprint must still equal the existing pinned value `094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`. Live columns/nullability are compared exactly; constraint metadata is compared as a multiset excluding only `constraint_index`. Type, SQL text, CHECK expression, affected column indexes/names, constraint name, FK target and deferred status where available remain checked. No schema version, stored marker or pinned fingerprint was changed.

The M11.4 recovery comparator now uses the same semantic constraint representation. Its failure diagnostic reports raw positional differences and semantic differences separately, including when preflight rejects the restored database. A direct test proves position-only changes compare equal while mutation of every other constraint field and duplicate multiplicity remain visible. The deliberate `tick_facts.bid NOT NULL` drift probe remains part of the full recovery harness.

**Validation is pending:** no pinned-host result is claimed for these commits. Run the focused M11.4 recovery module and complete warning-visible research suite under DuckDB 2.0.0. Do not treat the implementation commit as M11.4 acceptance. Synthetic-only; no LIVE ingestion or production DB authorization.


## M11.4 pinned-host synthetic recovery acceptance — PASS (2026-11-20)

Operator-run validation on the pinned Ubuntu host pulled code HEAD `0e7deedf862d77033d47bce76e5030d740bd7cae` and verified DuckDB `2.0.0`. Results:

- M11 schema prerequisites: **16/16** in 1.478 s.
- Full schema-v2 recovery test: **1/1** in 23.465 s.
- Complete warning-visible research suite: **567/567** in 79.112 s; final status `OK`.
- No `ResourceWarning` appeared. Expected malformed-input, retryable/fatal worker, quarantine and damaged-export diagnostics were produced by deliberate negative-path fixtures.

The recovery profile reports `M11_4_SYNTHETIC_FULL_STORE_RECOVERY_EQUIVALENCE_PASS`, schema version 2, 29 tables and zero market observations. Exact DB1→DB2 comparison passed for all 29 tables and 464 rows without identity/timestamp canonicalization. Independent clean-source DB3 comparison passed for DB1→DB3 and DB2→DB3 across all 29 tables and 464 rows using only the explicitly approved generated-ID/system-timestamp normalization.

Further gates passed:
- Constraint-position differences are tolerated, while semantic constraint drift remains rejected; the deliberate missing `tick_facts.bid NOT NULL` probe passed.
- Damaged export rejected.
- Fact value, source provenance, quality issue and JSON child drift all detected.
- Writer→reader→writer process handoff passed for source DB1, imported DB2 and rebuilt DB3.
- Replay on each database returned exactly ten CSV NOOPs plus one JSON NOOP, with persisted state unchanged.
- Source catalogue/archive hashes remained unchanged and temporary recovery artifacts were cleaned.

This closes M11.4 **synthetic software recovery/equivalence acceptance** at the tested scope. The clean rebuild uses the same worker/adapter implementation as DB1; it proves source reproducibility and independence from DB1's stored rows/checkpoints, not independent parser correctness.

The cadence SLO remains deliberately unassigned. The test profile is synthetic and cannot establish real arrival cadence, freshness, backlog-drain capacity or an operational SLO. No LIVE ingestion, production normalized database, MT5/Common Files access, scheduling, reporting, demo execution or trading authorization is granted by this pass. The earlier fingerprint failure and corrective implementation notes remain in this PRD as historical audit evidence; this section supersedes their pending-validation status.

## 17.80 Six-run HFM LIVE raw-archive reconciliation and admission plan (2026-12-05)

**Status: source discovery and read-only audit complete; bounded raw-archive implementation pending. No new archive write is authorized by this section alone.**

Exact scope: HFM / LIVE / HFMarketsKE-Live2 / configured_symbols exactly XAUUSD.

Six source runs were inspected in the original MT5 Common Files tree:

- 20261116_125446_93500228
- 20261116_125554_93567973
- 20261118_215514_99190
- 20261118_215906_331088
- 20261119_114955_50180016
- 20261119_184903_179736

The read-only row audit covered 737 CSV files, 415,008,041 source bytes and 2,056,753 logical data records. All six runs remained unchanged during the final metadata stability checks. The 20261127_203034_38833531 run is explicitly excluded because clock_samples.csv and quote_snapshots.csv changed during earlier settle checks. The LIVE archive command must select exactly the six listed run IDs. Other discovered directories remain excluded; their presence alone must not invalidate the selected batch.

Catalogue comparison found:

- 20261116_125446_93500228: 126 source paths and 126 catalogue heads, with no size differences.
- 20261116_125554_93567973: 148 source paths and 140 catalogue heads; eight source paths were not catalogued and seven existing paths had changed sizes.
- Four later runs were entirely absent from the catalogue: 20261118_215514_99190 (33 paths), 20261118_215906_331088 (142), 20261119_114955_50180016 (130), and 20261119_184903_179736 (158).

This yields 471 uncatalogued paths and seven revision candidates. Path/size comparison is not content identity. Same-size files still require SHA-256 comparison. Changed files must pass the existing verified prefix/revision classifier before being described as APPEND_ONLY. No revision relationship may be inferred from size alone.

The row-level audit identified one malformed over-wide events.csv logical record in the 20261116_125446_93500228 run and five NUL-filled, short logical records in the 20261116_125554_93567973 run: one each in M1 bars, M5 bars, forming_bars.csv, clock_samples.csv and quote_snapshots.csv. Preserve all original bytes. These are quality findings, not repair instructions.

The 51 generic event-symbol flags were false positives: the collector intentionally records bar events with symbol values XAUUSD_PERIOD_M1, M5, M15, H1 and H4. Do not classify these timeframe identifiers as foreign instruments. The two v1.06 runs retain STALLED_UNVERIFIED tick-stream lifecycle evidence; their raw rows are not a clean continuous tick-history claim.

Before any new raw archive write, implement and synthetically test:
- explicit repeated run-ID selection, required for LIVE writes;
- refusal of duplicate arguments, missing requested directories, IDs outside the six-run allowlist, ambiguous directory resolution and path/manifest-mismatched run IDs;
- strict singleton checks for run_id, account_mode, server, configured_symbols and collector_version;
- exact LIVE / HFMarketsKE-Live2 / XAUUSD scope enforcement;
- explicit NUL-character and malformed logical-record quality findings;
- hash verification and existing prefix-based revision classification;
- fail-closed preflight before the archive catalogue or archive root is created when requested-run identity is invalid.

The one permitted future operation, after code acceptance and an explicit operator decision, is a manually invoked raw CSV archival pass over only the six listed run IDs. The 20261127 run and all other runs remain excluded.

This is raw evidence archival only. It does not normalize facts, create or modify research.duckdb, start a worker or scheduler, produce market reports, establish a cadence/freshness SLO, authorize model decisions or grant broker execution authority. No Common Files source is edited or deleted. RUNNING manifests remain partial regardless of file stability. Malformed files remain immutable and degraded.

Plan challenge: do not assume matching sizes mean unchanged bytes; do not infer APPEND_ONLY without prefix verification; do not treat a stable RUNNING manifest as STOPPED; do not interpret timeframe event labels as market symbols; do not repair or omit malformed source records; do not select all runs merely because the account/server matches. Keep the 27 November changing source excluded.

Disk state observed during the audit: 8.2 GB free on a 99 GB filesystem at 92% use. Recheck capacity immediately before any archive write; no arbitrary compression ratio or free-space estimate is accepted as a measurement.

## 17.81 Nine-run XAUUSD raw archival milestone — completed (2026-12-10)

This supersedes the original six-run batch for this milestone. The fixed IDs
are `20261116_125446_93500228`, `20261116_125554_93567973`,
`20261118_215514_99190`, `20261118_215906_331088`,
`20261119_114955_50180016`, `20261119_184903_179736`,
`20261127_203034_38833531`, `20261207_222820_108564573`,
`20261210_195054_10760995`.

The existing ingestor ran once with strict repeated `--run-id` selection.
Preflight resolved 9 runs, 1,142 stable CSVs and 566,370,934 bytes; zero
files were deferred and zero conflicts remained. Free space was
4,033,011,712 bytes versus 1,103,241,846 required. The process returned 1
because 64 quality findings were recorded, not because of archive-integrity
failure. It published 883 NEW objects and skipped 259 existing paths.

Post-audit verified 1,154 source objects and 10 snapshot objects, with zero
missing/corrupt objects, integrity failures or true orphans. Relationships
are 1,138 UNCHANGED and 4 verified APPEND_ONLY. Five December 10 paths
changed while the collector continued writing, so no global source-tree
snapshot is claimed. RUNNING remains RUNNING_PARTIAL; STOPPED was never
manufactured. One malformed events record at logical ordinal 3 and five NUL
records at logical ordinals 1190, 238, 39732, 177216 and 39732 remain
preserved, separately from analytical eligibility.

Validation used Python 3.14.4, SQLite 3.46.1, DuckDB 2.0.0 and jsonschema
4.26.0. `py_compile` exited 0; focused tests passed 39/39, 10/10 and 7/7;
the complete warning-visible suite passed 589/589 in 73.917 seconds, exit 0,
with no ResourceWarning. SQLite integrity was `ok` and foreign-key check was
 empty. No `research.duckdb`, normalized facts, report or SLO was created.

## 17.82 Archive delta and normalized-ingestion gate — 2026-12-11

The nine-run allowlist was preserved. The supported dry-run selected all nine
runs and reported 1,140 stable CSV files, 2 unstable files and zero errors.
Two supported replays each added three immutable objects; both returned exit
code 1 for preserved quality findings, not archive-integrity failure. No raw
object was rewritten or deleted.

Final verification measured 1,160 source objects and 10 snapshot objects,
1,138 UNCHANGED relationships, zero archive integrity failures, zero missing
objects and zero true orphans. SQLite integrity was `ok`; foreign-key check
was empty; free space was approximately 3.8 GiB.

The current APPEND_ONLY candidates are all in run
`20261210_195054_10760995`: M1 bars
(`42f1dd8bb40c1bc69324323fbc3e3d774d238a6e94f3907732089e2b585f9848`),
`clock_samples.csv`
(`7548a954c506d21a7fd1eabe4a2274cb8d57c53101c92e4fe8b3a68a4fc97b97`),
`forming_bars.csv`
(`f12be0982af36ba35f10886a4d12f27d5fb0d1b8dc6844b8b1c863876119d26d`) and
`quote_snapshots.csv`
(`6bbe4b2170c66d4dee07999ea281a5c681b6d211f5f74677bb20b772609c3b5b`).
Forming bars and quotes changed during a bounded five-second check; previous
immutable revisions remain preserved. RUNNING remains RUNNING_PARTIAL.

The worker covers all ten CSV families plus JSON. Exact accepted byte-prefix
validation and suffix-only `(source_epoch_id, data_record_ordinal)` writes
prevent cumulative replay duplication in the tested contract; quality
occurrences retain degraded and malformed evidence. Focused tests passed
39/39, 10/10 and 26/26; `py_compile` passed; the complete suite passed
589/589 without ResourceWarning.

No production DuckDB file exists. The docs name `research.duckdb` but do not
specify a canonical filesystem path. The worker refuses missing databases and
has no initialization or dry-run CLI. Real normalized ingestion was therefore
not executed or accepted. The next gate is explicit path/database
authorization, schema-v2 initialization, disk recheck and worker acceptance.

### 17.81 Canonical normalized-store preflight — 2026-12-11

Canonical target: `$HOME/jolla-market-research/research.duckdb`; it was
absent and was not created. Read-only preflight measured 1,160 CSV source
objects, 10 JSON snapshot objects, 567,130,369 uncompressed CSV bytes,
43,874,661 compressed CSV bytes, and 2,938,549 CSV logical records. SQLite
integrity and foreign-key checks passed, and all catalogue-referenced gzip
objects passed streamed hash, size and EOF/CRC verification.

The two previously unstable paths were
`.../20261210_195054_10760995/forming_bars.csv` and
`.../20261210_195054_10760995/quote_snapshots.csv`. Only immutable archived
revisions were inspected; RUNNING/STOPPED lifecycle values were unchanged.

The capacity gate failed closed before database creation. The ext4 root
filesystem had 3.8 GiB available. The synthetic profile measured 22.8 MiB for
464 rows, but that fixed-overhead fixture cannot defensibly project the real
2,938,549-row quality/lineage workload plus temporary/spill space. The
required 1 GiB completion reserve therefore cannot be demonstrated; the exact
shortfall is intentionally undetermined rather than guessed. Schema v2,
real ingestion, normalized acceptance, and idempotent replay did not execute.
Next: measured scale/storage profiling or additional capacity, then canonical
initialization and worker acceptance.

## 17.83 Canonical schema initialization — 2026-12-11

The authorized canonical target is
`/mnt/storage/AI/jolla-market-research/research.duckdb`. The target and
checked sidecars were absent before initialization. Its parent storage
resolves to `/mnt/storage`, backed by `/dev/nvme0n1p6` with filesystem type
`ntfs3`.

The pinned research interpreter reported DuckDB 2.0.0. The disposable
DuckDB filesystem test passed all required checks: transactional
create/insert/commit, separate-process exact-value reopen, update/delete
durability, CHECKPOINT durability, second-writer rejection while the first
writer held a transaction, post-lock reopen, and removal after all
connections closed. It completed in 1.222 seconds. Free space was
42,509,611,008 bytes before and after disposable cleanup.

Using `initialize_normalized_store()` (not hand-written DDL), the canonical
database was initialized and verified. It is 798,720 bytes. Repository
preflight reports schema version 2, fingerprint
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`, all 29
required tables and their exact schema-v2 constraints, zero rows in every
normalized fact/lineage table, successful close/reopen, CHECKPOINT and
post-checkpoint reopen. Free space after initialization is
42,508,812,288 bytes.

Verification tests passed: the complete `test_m11_prerequisites.py` module
passed 16/16, and
`py_compile` passed for `normalized_store_schema.py` and
`normalized_ingestion_worker.py`. Normalized ingestion, archive ingestion,
analysis, reporting, benchmarking, workers, schedulers and model training
were not run. Remaining gates include the separately authorized real worker
acceptance/replay run and downstream analytical/reporting acceptance.

## 17.84 Versioned v1.05 normalized-admission decision — 2026-12-16

A read-only compatibility probe examined representative source files: one
sample for each of the ten registered CSV families in each of these three
exact STOPPED runs, all catalogued as LIVE / HFMarketsKE-Live2 / XAUUSD /
collector 1.05. The 301 current path-head totals are known from the catalogue,
but the comprehensive all-path sweep has not yet been run:

- `20261116_125446_93500228` — 126 paths;
- `20261118_215514_99190` — 33 paths;
- `20261118_215906_331088` — 142 paths.

The probe verified catalogue identity, archive hash/size, gzip decompression,
UTF-8-SIG decoding, CSV parsing and header/row shape for those representative
samples. Sampled family headers matched the current adapters, and no NULs were
found in the sampled files. The complete `events.csv` in the first run was
examined separately and contains 20 records; exactly one structural anomaly
was found there: logical data-record ordinal 3 has 16 fields against the
15-field event contract. The other 19 event records have the expected width.

The comprehensive read-only sweep of all 301 current path heads remains
pending. Therefore, no claim is made yet that all 301 objects pass archive
integrity, CSV parsing, NUL checks, row-width checks or family contracts.
Before creating or resolving the v1.05 selection manifest, rerun the
comprehensive sweep over all 301 current path heads and disposition every
anomaly. Exactly one structural anomaly is confirmed in the examined event file:
  `20261116_125446_93500228`, logical data-record ordinal 3, has 16 fields
  against the 15-field event contract. The other 19 records in that file have
  the expected width.

The malformed record remains part of the immutable archived object. It is not
repaired, truncated, shifted, reserialized or converted into an event fact.

All three v1.05 `manifest.csv` objects passed catalogue integrity and manifest
identity checks. Each contains 30 field/value records and 28 unique field names;
`run_status` occurs three times with the exact history
`STARTING`, `RUNNING`, `STOPPED`. The singleton identity values are
`JollaGoldReadOnlyCollector`, collector version `1.05`, the exact catalogue run
ID, `LIVE`, `HFMarketsKE-Live2`, and configured symbol `XAUUSD`. The v1.05 field
set does not contain the later per-symbol tick-stream transition/final-state
telemetry. Its absence is a versioned schema fact, not permission to synthesize
those values.

### Decision

Support both collector versions `1.05` and `1.06` in normalized CSV admission,
with the version obtained from the SQLite catalogue `runs.collector_version`
field and carried by the verified source descriptor. The manifest's singleton
`collector_version` must exactly equal that catalogued value. Unsupported
versions, missing/invalid catalogue versions, and catalogue/manifest
mismatches fail closed. The selection JSON does not override or supply this
identity.

The sampled v1.05 files show matching family headers against the current
adapters; the remaining 301-path sweep must confirm this across every object.
Manifest projection remains version-aware:
existing v1.06 tick-stream transition/final-state validation remains intact;
v1.05 does not gain fabricated v1.06 telemetry or inferred final tick states.
The run's collector version and all original manifest field/value occurrences
remain preserved.

The one known malformed event row receives a narrowly scoped occurrence-level
rejection, not a source-file bypass. Only this combination is eligible for the
special handling: run `LIVE|HFMarketsKE-Live2|20261116_125446_93500228`, path
`events.csv`, logical data-record ordinal 3, exactly one surplus field. The
normal event converter still checks the row's run identity against the
catalogued run. The writer records a `REJECTED` event-quality occurrence with a
surplus-field issue and no matching `collector_events` fact. The source epoch,
source object ID/hash and ordinal preserve its provenance. The other 19 rows
are converted under the ordinary event contract. Any other surplus row, any
short/blank row, identity failure, invalid CSV quoting/encoding, or archive
integrity failure retains the existing fail-closed behavior and transaction
rollback.

This uses the existing schema-v2 `REJECTED` occurrence state and its invariant
that rejected occurrences have no fact row. No schema migration or relaxed
source-wide parser is authorized by this decision.

### Selection and remaining boundaries

The planned candidate batch is the four STOPPED runs only: the three v1.05
runs above plus STOPPED v1.06 run `20261207_222820_108564573`, for 426 current
CSV path heads. The three-hundred-and-one v1.05 paths are not cleared for
admission until the pending full sweep passes and all anomalies are explicitly
dispositioned. No v1.05 selection manifest should be resolved or ingested
before that gate. The five RUNNING runs remain outside this batch. Their
immutable observations and revisions stay archived, but a separate reviewed
partial-snapshot policy is required before normalized admission; no RUNNING
status is promoted or inferred as STOPPED.

This decision authorizes implementation and isolated scratch-profile
validation only. It does not authorize ingestion into or replacement of the
canonical `research.duckdb`, changes to the raw archive, live MT5 collection,
trading, model training, or downstream analytical claims. Existing v1.06
scratch evidence and the canonical database remain separate and unchanged until
a distinct promotion decision.

### Plan challenge

- Do not merely replace the v1.06 constant with an allowed-version set. Bind
  catalogue `runs.collector_version` to every verified source and require the
  manifest value to match it exactly.
- Do not infer the four v1.06-only tick-stream telemetry fields for v1.05.
- Do not silently drop the entire 20-row event file or reinterpret its
  over-wide row. Persist one rejected occurrence and no fact, under the exact
  run/path/ordinal/width allowlist above.
- Do not generalize the exception to other event files or source families.
- Do not call a structural sweep normalized acceptance. Acceptance still
  requires focused version/rejection/replay tests, selection resolution,
  plan-only validation, real converters in a new isolated scratch database,
  provenance/quality checks and exact preservation of all pre-existing
  canonical rows. RUNNING policy and canonical promotion remain separate gates.

## 17.85 v1.05 adapter implementation verification — 2026-12-16

Implementation is committed as `3ad3523f668ba875147e83b6135351d468339686`
(`feat: support version-bound v1.05 normalized archives`). The implementation
binds catalogue `runs.collector_version` to the immutable verified source
descriptor, requires manifest/version equality, supports v1.05 scope projection
without synthesizing v1.06 tick-stream telemetry, and records only the exact
known v1.05 over-wide event occurrence as `REJECTED` with no event fact.

Focused regression validation ran against a clean clone of this commit using
Python 3.13.18 and DuckDB 2.0.0. Seven suites passed, 160/160 tests:

- catalogue snapshot: 36;
- manifest-history adapter: 26;
- auxiliary collector CSV adapters: 19;
- normalized ingestion worker: 26;
- source admission: 31;
- source-family dispatch: 6;
- M11 prerequisites: 16.

These tests used temporary test databases and archives. They did not ingest the
user's archive, modify raw archive objects, create a v1.05 selection manifest,
or write to the canonical `research.duckdb`.

The 301-path v1.05 full archive sweep remains the next gate. Do not build or
resolve the v1.05 selection manifest, or start normalized batch ingestion,
until that sweep output has been reviewed and every anomaly dispositioned.

## 17.86 Quality-preserving STOPPED-run normalized-ingestion decision — 2026-12-16

This decision supersedes the run-wide completeness exclusion in §§17.84–17.85.
It does not relax immutable archive verification, exact source selection,
source-path admission, manifest identity, or row-level converter validation.
A STOPPED run with an absent or degraded source family does not invalidate
otherwise verifiable source paths from that run.

The corrected read-only sweep revision
`20261216-r3-exact-malformed-event-row-remap` scanned **301/301** current
v1.05 path heads. Catalogue integrity was `ok`, unexpected structural
findings were zero, and the only structural anomaly was the exact
SHA-256-bound 16/15-field record at ordinal 3 of
`20261116_125446_93500228/events.csv`
(`c97e99acba49bb1f0e8074f887f08ee8df82bd3b31cbd150e7fa60a52ad3d86a)).
The existing adapter retains that one occurrence as `REJECTED` with no fact;
the other 19 event records are processed normally. Raw archive bytes remain
unchanged.

### Per-run capture evidence

- `20261116_125446_93500228`: 126 heads, one tick file and 4,438 tick
  records. Its single poll was `PARTIAL_API_ERROR_PAUSED`, copy error 4403,
  boundary `INITIAL_WINDOW`; events explicitly say partial copy and paused
  cursor, so continuity is unproven. Retain the ticks and all quality evidence.
- `20261118_215514_99190`: 33 heads, no tick file, one `API_ERROR` poll
  (4022), returned -1 and persisted 0. Retain all 33 available paths and their
  facts/occurrences. No tick fact is expected or synthesized.
- `20261118_215906_331088`: 142 heads, 14 tick files and 280,037 tick rows.
  Its 97,319 poll sequences are unique and contiguous; all outcomes/API
  statuses are `OK`, copy errors are zero, and boundaries are 97,318
  `VERIFIED` plus one `INITIAL_WINDOW`. Returned total 377,358 and
  persisted total 280,037 reconcile per poll: returned-minus-persisted
  differences (0:1, 1:97,315, 2:3) exactly match cursor occurrence counts
  before each call, consistent with cursor-overlap deduplication. Preserve
  the disconnect/reconnect events and 46,677 ms timer lag.

The STOPPED v1.06 run `20261207_222820_108564573` contributes 125 heads.
The bounded set is therefore **four STOPPED runs / 426 current CSV heads**.
The five RUNNING runs remain excluded under the separate partial-snapshot
policy.

### Admission and scratch-profile policy

Select all current CSV heads from those four STOPPED runs. Missing families
are coverage metadata, not a run-wide rejection rule; they create no
placeholder facts. For every selected source path, still require exact
catalogue-head identity, immutable archive SHA/size/gzip EOF+CRC, strict CSV
and header validation, complete observation/prefix history, and normal
source-admission approval.

Resolve the exact operator-reviewed selection and run worker `--plan-only`
against a new isolated schema-v2 scratch database. Any `QUARANTINE`,
`BLOCKED` or `REJECTED_SCOPE` path remains a blocker and must be reviewed,
never bypassed or silently omitted. Only after plan-only passes, run ordinary
converters: keep valid facts as `ACCEPTED` or `DEGRADED`; keep invalid
occurrences as `REJECTED` with issue codes and source-object/ordinal lineage,
without a fact. Preserve raw archive bytes and all poll, cursor, boundary,
timer-lag and missing-family evidence.

Build a new combined scratch profile. Preserve the existing v1.06 scratch
profile and canonical `research.duckdb` unchanged. Audit fact totals,
quality/issue distributions, source lineage, the exact rejected event, the
zero-tick run, tick/poll reconciliation and idempotent replay. This authorizes
scratch validation only, not RUNNING ingestion, canonical promotion, trading,
model training, SLO acceptance or complete-history claims.

## 17.87 Four-run STOPPED ingestion result and descriptive-analysis contract (2026-12-16)

### Isolated ingestion result

The exact operator-reviewed selection contains the current CSV heads from four STOPPED runs only:

- `20261116_125446_93500228` — collector v1.05.
- `20261118_215514_99190` — collector v1.05.
- `20261118_215906_331088` — collector v1.05.
- `20261207_222820_108564573` — collector v1.06.

Selection manifest: `/mnt/storage/AI/jolla-market-research/selections/xauusd-stopped-426-20261216.json`, SHA-256 `9b4b5a6c4532a85338a8beb09174b7341acca98b72f0d3c218583037286c382c`.

The worker's plan-only gate and actual ingestion both completed successfully. The isolated output is `/mnt/storage/AI/jolla-market-research/research-preflight-xauusd-stopped-426-20261216.duckdb`, schema v2, 29 tables, SHA-256 `eef0e65954671ae99d3d4728fe6ea115dfad1ca0db04ae34c05464df96e21011`. Worker accounting: **426/426 BASELINE admissions**, zero blocked, fatal, integrity-failure, quarantined, deferred or retryable paths. No raw archive bytes were rewritten. The existing v1.06 scratch profile and canonical `/mnt/storage/AI/jolla-market-research/research.duckdb` were not modified.

This is an accepted isolated ingestion result, not canonical promotion, a production-store designation, an ingestion-scale SLO, a complete-history claim, a descriptive LIVE report or trading authorization.

### Persisted population

| Normalized table | Rows |
|---|---:|
| `tick_facts` / tick quality occurrences | 289,101 / 289,101 |
| `tick_poll_metrics` / poll quality occurrences | 97,678 / 97,678 |
| `completed_bars` / quality occurrences | 9,977 / 9,977 |
| `forming_bar_samples` / quality occurrences | 45,173 / 45,173 |
| `quote_snapshots` / quality occurrences | 9,782 / 9,782 |
| `clock_samples` / quality occurrences | 9,782 / 9,782 |
| `collector_manifest_entries` / quality occurrences | 124 / 124 |
| `collector_events` facts / quality occurrences | 49 / 50 |
| `session_schedules` / quality occurrences | 56 / 56 |
| `symbol_specifications` / quality occurrences | 4 / 4 |

Each of the four source-admission state/lineage tables contains 426 rows. The two JSON snapshot fact/occurrence tables contain zero rows; no JSON facts were fabricated.

### Quality disposition and per-run facts

Tick quality is **275,522 ACCEPTED** and **13,579 DEGRADED**. Of the degraded ticks, 9,141 carry `BOUNDARY_INITIAL_WINDOW`; the remaining 4,438 carry both `BOUNDARY_INITIAL_WINDOW` and `COPY_TICKS_ERROR`. No rejected tick fact was created. Poll quality has 97,676 accepted and two degraded occurrences. Collector-event quality has 49 accepted facts and one rejected occurrence with no event fact. Clock quality has 9,780 accepted and two terminal-disconnect degraded occurrences. Symbol-specification quality has three accepted and one degraded occurrence due to zero tick-value fields. Other populated quality ledgers are accepted.

The four runs remain separate populations:

- `20261116_125446_93500228`: 126 source heads and 4,438 tick facts. Every tick is degraded because the only poll was an `INITIAL_WINDOW` batch with CopyTicks error 4403 and outcome `PARTIAL_API_ERROR_PAUSED`. Cursor continuity is unproven.
- `20261118_215514_99190`: 33 source heads and no tick facts. Its only poll returned -1 with API error 4022; zero persisted rows are expected. No tick data is synthesized.
- `20261118_215906_331088`: 142 source heads and 280,037 tick facts: 274,635 accepted and 5,402 degraded initial-window ticks. Its 97,319 poll sequences are unique and contiguous: one `INITIAL_WINDOW` and 97,318 successful `VERIFIED` polls. Preserve disconnect/reconnect events and the 46,677 ms timer-lag observation.
- `20261207_222820_108564573`: 125 source heads and 4,626 tick facts: 887 accepted and 3,739 degraded initial-window ticks. Its 357 poll sequences comprise one `INITIAL_WINDOW` and 356 successful `VERIFIED` polls. Its symbol specification remains degraded for zero tick-value fields even though positive tick-size/point fields are present.

The initial-window population is not automatically corrupt. It is the collector's initial cursor-seeding window, not a previously verified cursor boundary. Retain it as degraded evidence and exclude it from continuity-sensitive metrics.

### Tick and poll integrity reconciliation

The corrected read-only reconciliation grouped both sides by `(run_id, batch_sequence)`, not by source-path epoch. All 97,678 poll batches have one poll record. Of these, **74,546 fact-bearing batches reconcile exactly** with their tick facts and poll metadata. The other **23,132 batches correctly have no tick facts** because `rows_persisted=0`; unexpected categories: **zero**.

The 23,132 zero-persisted polls comprise 23,131 successful verified no-op polls and one API-error poll. Each successful no-op returned one existing cursor-boundary row, persisted no fresh fact and left the cursor pair unchanged. These polls validate a repeated boundary observation; they do not create a new event-time interval by themselves.

Across all 289,101 tick facts, each tick-containing run has unique contiguous run-wide `tick_sequence` values beginning at 1, and no backwards event timestamps. The verified cursor-chain check found zero invalid verified transitions. Among positive-persisted verified polls, 74,543 transitions advanced the millisecond cursor; all had complete before/after cursor pairs. The observed set has zero same-millisecond-only advances, unchanged positive-persisted transitions, regressions or incomplete pairs.

### Verified-interval projection contract

The pure analysis library's `VerifiedInterval` is a run-scoped, half-open millisecond interval `[start_msc, end_msc)`. The adapter must preserve the collector's full cursor identity as `(cursor_msc, cursor_occurrences)` while validating continuity, even though the current interval type stores milliseconds only.

For each poll, admission to continuity coverage requires all of the following: `boundary_status='VERIFIED'`, `outcome='OK'`, `api_status='OK'`, `copy_error=0`, `batch_capped=false`, and complete before/after cursor pairs. Validate that the before-pair equals the preceding verified after-pair. Successful zero-persisted polls with an unchanged pair remain in the chain validation but add no interval segment. The first successful verified transition is anchored at the prior initial-window cursor; the initial-window observations themselves remain degraded.

For an advancing transition where `cursor_msc_after > cursor_msc_before`, project the discrete event-time millisecond buckets as `[cursor_msc_before, cursor_msc_after + 1)`. The added 1 ms makes the terminal event timestamp part of the half-open interval. Merge overlapping or adjacent intervals only within the same run. The current scratch population has no occurrence-only cursor advances. If a future source advances the occurrence count while the millisecond stays equal, the current `VerifiedInterval` cannot represent that zero-duration transition: preserve the source facts, but fail closed for continuity analysis until the model/adapter can represent it. Do not invent duration.

Any partial CopyTicks error, API error, unverified boundary, capped batch, persistence failure, cursor regression, missing cursor component or broken cursor chain stops interval admission across that boundary. No first-to-last-tick wall-clock interpolation is allowed. A no-op poll does not extend event-time coverage to its call timestamp; a later verified cursor advance can cover the intervening event-time span. The terminal period after the final verified event cursor is not covered without further event-time evidence.

### Analysis execution and interpretation

The database adapter is a separate read-only I/O boundary. It must load and analyze one `run_id` at a time, construct typed inputs, verify the cursor chain, build the source-set fingerprint from deterministically ordered source identities/hashes, and call the existing pure functions in `research/tools/xauusd_market_data/market_analysis.py`. Do not weaken the library's mixed-run rejection.

- Tick frequency uses accepted ticks inside the union of verified intervals; the denominator is verified covered duration, not the wall-clock span between first and last tick.
- Spread distribution uses valid accepted Bid/Ask update ticks. Report price units first; point conversion requires a positive, explicitly identified tick size and retains the symbol-specification quality caveat.
- Quote inter-arrival gaps use valid accepted Bid/Ask updates and are never calculated across separate verified intervals.
- Realized log volatility uses accepted explicit price updates and never bridges separate intervals. State price basis, formula version, sample and return counts, units and coverage.
- Session summaries require caller-supplied non-overlapping broker-time windows. Do not label Asia/London/New York or map server time to UTC/Africa/Nairobi without independently verified broker timezone and schedule evidence.
- Completed-bar integrity uses explicit expected slots. Forming-bar samples are not completed bars and cannot fill missing completed slots.
- Clock diagnostics retain raw server/GMT observations and do not assign a timezone merely from a field name.

The first downstream report is descriptive and per-run. It must show source coverage, quality exclusions, verified duration, denominator, formula version, time basis and provenance. It must distinguish quiet event time from unobserved terminal tails, missing source families, initial-window data and API-error intervals. It must not produce BUY/SELL signals, strategy profitability claims, model training labels or execution permission.

### Self-challenge and next gate

- Do not pool four separate collector runs into one return, quote-gap, volatility or session series.
- Do not use the 13,579 degraded ticks to claim verified continuity or silently discard their quality records.
- Do not treat the 23,132 zero-persisted polls as 23,132 data failures; they are expected no-fresh-row outcomes, except for the separately degraded API-error poll.
- Do not treat a clean batch reconciliation as proof of complete broker history, complete market coverage or a cadence/freshness SLO.
- Do not turn the degraded Dec 7 symbol specification into an accepted contract specification. Price-unit metrics and any point conversion must retain the field-level caveat.
- Completed for this slice on 2026-12-17: the read-only per-run DuckDB adapter/verified-interval analysis and a preliminary quality-labelled four-run scratch report were exercised against this contract. This closes the first descriptive-report implementation gate only. Metric-specific eligibility and sufficiency policies, canonical promotion, RUNNING-run admission, independent history completeness, SLO acceptance, strategy evaluation and trading authorization remain separate decisions.


## 17.88 Preliminary four-run descriptive report and metric-eligibility boundary (2026-12-17)

### Reported result and immutable input

The first four-run descriptive report was generated from the isolated schema-v2 scratch database `research-preflight-xauusd-stopped-426-20261216.duckdb`, whose recorded SHA-256 is `eef0e65954671ae99d3d4728fe6ea115dfad1ca0db04ae34c05464df96e21011`. The generated artifacts are `research/xauusd-four-run-research-report-20261217.md` and its companion JSON. The report builder uses a read-only DuckDB connection and verifies the database SHA-256 before and after analysis; the operator run reported `DATABASE UNCHANGED: True`. The canonical `research.duckdb`, raw archive, SQLite catalogue and collector/runtime are outside this report operation.

The four run outcomes are deliberately distinct:

- `20261116_125446_93500228`: `LOADED_NO_ACCEPTED_TICKS` — 4,438 tick facts, all degraded; no verified coverage. The initial-window CopyTicks error 4403 and paused cursor remain quality evidence.
- `20261118_215514_99190`: `NO_TICK_FACTS` — no normalized tick facts; its degraded API-error poll does not create or imply tick observations.
- `20261118_215906_331088`: `ANALYZED` — 274,635 accepted and 5,402 degraded tick facts, with 48,706,546 ms (13.5296 h) verified coverage.
- `20261207_222820_108564573`: `ANALYZED` — 887 accepted and 3,739 degraded tick facts, with 227,748 ms (about 3.80 min) verified coverage.

### Meaning of the run outcome versus metric eligibility

`ANALYZED` is the current coarse run-level execution outcome: tick facts exist, an analysis result was produced without an analysis error, accepted tick observations exist, and verified coverage is positive. It is **not** evidence that every metric passed its own eligibility or sample-sufficiency policy. In particular, the current classifier does not define minimum coverage, minimum sample/return counts, acceptable degraded fractions, or confidence/sensitivity requirements for each metric. Do not use the word `ANALYZED` as a green light for strategy research, cross-run pooling or a claim of representative market coverage.

Retain the existing metric contracts: frequency uses accepted observations within verified intervals and verified duration as denominator; spread uses accepted valid Bid/Ask updates; quote gaps are calculated only within verified intervals; realized log volatility uses accepted explicit price updates and never bridges intervals. Keep price units and point-conversion assumptions explicit. The 7 December run's 3.80-minute verified interval and 20.12% coverage fraction are a short descriptive sample and must not be compared with the 13.53-hour November run as equivalent evidence. No minimum coverage threshold is established by this report.

### Clock-window reconciliation for the main-run gap

The report records the largest adjacent accepted-tick gap as 3,600,588 ms. Its associated poll range is sequence 21,706 through 28,907; the report's clock-sample count of 720 is scoped to that range. A separate earlier diagnostic counted 721 clock samples using sequence bounds 21,702 through 28,902. These are different query windows, not competing counts for an identical predicate and not evidence of a missing ingestion row. Future references must state their sequence bounds alongside any clock count.

The recorded XAUUSD quote schedule places the gap across the midnight-to-01:00 broker-server-time break. Polls continued and the associated poll evidence shows no non-OK API result. This supports the interpretation that the gap coincides with the captured scheduled quote-session break; it is not proof that every quiet interval is scheduled or that broker history is complete. The collector's `TimeCurrent()` OnTimer observation can reflect the latest quote from any Market Watch instrument, not necessarily XAUUSD. A `fresh_quote_crosscheck` label, terminal connection or terminal trade-permission state is therefore not proof of a fresh XAUUSD quote or an open XAUUSD session. Broker-server timestamps remain unconverted absent independent clock mapping.

### Symbol-specification limitation

The 7 December symbol-specification occurrence is `DEGRADED`: `tick_size=0.01`, while `tick_value`, `tick_value_loss` and `tick_value_profit` are zero and carry `ZERO_TICK_VALUE*` issue codes. Price-space spread and log-return calculations do not require monetary tick value. A point conversion may use the separately recorded positive tick size only while retaining the degraded specification caveat. Monetary tick-value conversion, contract valuation and tick-value-derived P&L are unavailable from this specification and must not be inferred or fabricated.

### Acceptance and next gate

On the pinned local environment (Python 3.14.4), the focused adapter, report-builder and pure-analysis suites passed 19/19, 7/7 and 24/24 tests respectively (50/50 total). The generated report and JSON are preliminary descriptive artifacts tied to the exact scratch-database hash above; they do not establish full historical coverage, canonical-store readiness, SLO acceptance or a trading edge.

Next, specify and test **metric-specific eligibility policies** before expanding the report's analytical claims. For each metric define required source families, accepted/degraded/rejected dispositions, continuity conditions, minimum verified duration, minimum observation/return counts, relevant symbol-specification fields and explicit not-eligible reasons. Keep execution outcome separate from eligibility. Do not invent thresholds from these four runs; choose and justify them independently, then add boundary and insufficiency fixtures. Canonical promotion, RUNNING-run admission, model training, strategy evaluation, order paths and broker execution remain out of scope.
