# Jolla AI Trading System — Architecture

**Status:** Proposed target architecture; not implementation-ready until Gate 0 and the architecture challenge are accepted.  
**Version:** 0.1  
**Repository:** jolla3/jolla-trading-system  
**Related documents:** PRD.md, architecture-short.md  
**Last updated:** 2026-11-13

## 1. Core architecture decision

The AI is the actual discretionary market decision-maker. It receives validated market, event, position and account context and independently chooses whether to wait, enter long, enter short, hold, reduce or exit. It may originate a thesis without any fixed rule-based setup candidate being generated first.

The system is deliberately divided into two authorities:

1. **Discretionary trading authority:** the AI owns the market thesis, directional decision and proposed trade/management plan.
2. **Mechanical safety authority:** deterministic policy owns account eligibility, data freshness, broker validity, stop and volume checks, position/exposure limits, loss controls, idempotency and execution reconciliation.

The deterministic layer can approve or reject an AI plan. It must not covertly turn BUY into SELL, choose a different strategy to get around a rejection, or silently manufacture a new entry. An invalid plan is rejected and logged; a fresh plan may be requested from a new snapshot if the decision horizon permits it.

The market-state pipeline is factual infrastructure, not a disguised deterministic strategy. It may calculate structure, volatility, liquidity and event context, but those observations do not automatically dictate trade direction.

## 2. Product architecture at a glance

The target flow is:

1. MT5 adapter collects quotes, bars, positions, account state and broker specifications.
2. Market-state builder validates and time-aligns the observations.
3. News/event adapters contribute scheduled economic events and separately sourced breaking-news context.
4. Snapshot assembler creates an immutable, versioned decision packet.
5. AI orchestrator reasons asynchronously and returns a structured decision.
6. Plan validator checks schema, evidence references, snapshot identity, expiry and price/level grounding.
7. Deterministic risk and broker policy approves or rejects the plan.
8. Intent ledger persists an idempotent order intent.
9. MT5 execution adapter submits the approved request and reconciles the broker response.
10. Research store records the decision, policy result, execution, costs and later outcomes for replay.

Conceptual authority flow:

- Market and news data describe what is observed.
- AI decides what the observations mean and what discretionary action to take.
- Risk policy decides whether the proposed action is mechanically and financially permitted.
- MT5 executor performs only the approved operation and reports what the broker actually did.
- Research evaluates decisions against subsequent data; it does not rewrite the historical decision.

## 3. Component responsibilities

### 3.1 MT5 adapter and terminal boundary

Responsibilities:

- Read quote/tick updates, completed and incomplete bars, symbol properties, account state, open positions, orders and deal history.
- Preserve both broker/server timestamps and normalized UTC timestamps.
- Publish compact state changes to the local trading service.
- Receive only validated, approved, expiring execution intents.
- Report request IDs, broker retcodes, actual deals, position identifiers, partial fills, rejections and ambiguous outcomes.
- Support startup reconciliation after a terminal or service restart.

The exact transport is an open decision. Options include a narrow local IPC/API bridge or a small, reviewed EA adapter. Do not assume the MetaTrader5 Python wheel is a supported native Ubuntu integration. Verify the existing Wine terminal boundary before selecting the bridge.

The terminal must not wait for model inference. A slow callback may delay event processing and cause newer ticks to be coalesced. No LLM call, network wait or unbounded file write is permitted inside OnTick().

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

- Snapshot ID and schema version.
- Instrument and timeframe context.
- Broker/server timestamp and UTC timestamp.
- Input data source IDs and freshness.
- Market-state fields and data-quality warnings.
- Current position/account context, with secrets excluded.
- Scheduled-event and breaking-news records with provenance.
- Decision trigger and deadline.
- Content hash/fingerprint.

The snapshot assembler rejects contradictory identity or timestamp information. It marks missing fields as unknown rather than replacing them with defaults that look like facts.

A snapshot may be valid for one decision horizon and stale for another. The policy must define freshness by field and use case, not one universal timeout.

### 3.5 AI decision orchestrator

One primary model orchestrator is sufficient for the initial product. A swarm of agents is not justified until measured performance shows a need.

The orchestrator:

- Sends compact, structured snapshots to a version-pinned local model.
- Runs outside the MT5 event handler.
- Coalesces superseded pending snapshots instead of building an unbounded queue.
- Associates every response with the exact snapshot ID and model/prompt/schema versions.
- Enforces generation timeout, output limits and strict structured parsing.
- Rejects malformed, contradictory, unsupported or expired decisions.
- Records model latency and failure state.
- Does not provide shell, arbitrary file, browser or direct order tools to the model.

The current model candidate is a local Qwen 4B Instruct model through Ollama. Its exact installed identity, digest, quantization, context size, output budget and latency are not yet pinned. Do not guess a model tag, download a replacement or change unrelated JARVIS model aliases before checking the local installation and disk/RAM headroom.

Local inference is the first option to benchmark. The architecture must not require a paid inference endpoint. A provider adapter may be designed for future comparison, but no external endpoint is required for MVP and external use of private market/account data requires explicit approval.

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

### 3.7 Structured decision contract

Every response must refer to the exact snapshot that produced it.

Required semantic fields:

- Decision identity: snapshot ID, schema version, model release ID and decision timestamp.
- Action: NO_TRADE, BUY, SELL, HOLD, REDUCE or EXIT.
- Symbol and intended holding horizon.
- Thesis, market-regime interpretation and optional playbook family.
- Evidence references that resolve to fields/records in the snapshot.
- Entry zone or conditional trigger and order type when proposing a new entry.
- Invalidation condition and proposed protective stop/target references.
- Management intent for an existing position when action is HOLD, REDUCE or EXIT.
- Valid-until deadline.
- Uncertainty, missing-data and conflicting-evidence flags.
- Confidence as an experimental model output only. It is not a calibrated probability until empirical calibration tests support that interpretation.

The AI may suggest levels, but the numeric values must be checked against real snapshot values, symbol precision, market side and broker constraints. Unsupported or invented levels cause rejection. The AI does not set final lot size or bypass the risk calculator.

### 3.8 Deterministic risk and broker-policy supervisor

This component owns non-negotiable boundaries. The model cannot change its rules or configuration.

Checks include:

1. Expected terminal, account, server and demo-mode identity.
2. Instrument allowlist and verified symbol/contract properties.
3. Snapshot and decision identity, order, freshness and price drift.
4. Market/news data quality required for the proposed horizon.
5. Trading kill switch, daily-loss and drawdown state.
6. Per-trade, same-symbol, aggregate open/reserved risk and margin capacity.
7. Stop direction, stop distance, broker minimum/freeze distance and required protective-order availability.
8. Position volume calculated from the accepted entry/stop geometry and broker monetary economics.
9. Spread, slippage, permitted session and execution mode at submission time.
10. Duplicate intent protection and an explicit expiry.
11. Safe rejection and audit of every check.

Risk parameters from V29 are historical inputs, not automatically accepted defaults. The prior 0.50% risk setting, daily limits and other legacy values must be reviewed against the broker's actual account/symbol economics before any new policy is approved.

A rejected plan remains rejected. The supervisor must not silently change its direction, widen its thesis or create a different strategy. It may request a new AI plan from a new snapshot after a material state change.

### 3.9 Intent, execution and reconciliation

Use an explicit order state machine:

- SNAPSHOT_CREATED
- DATA_VALIDATED
- MODEL_QUEUED
- DECISION_RETURNED
- PLAN_VALIDATED
- RISK_APPROVED or BLOCKED
- INTENT_PERSISTED
- SUBMITTED
- FILLED, PARTIAL, REJECTED or UNKNOWN
- RECONCILED
- CLOSED

NO_TRADE, EXPIRED, CANCELLED and BLOCKED are terminal no-entry states.

A broker timeout or ambiguous response becomes UNKNOWN. Query orders, positions and deal history and reconcile the intent before retrying. Never issue a blind second order after an uncertain submit or close.

Explicitly test partial entry fills and partial close fills. Distinguish order ticket, position ticket, stable position identifier and deal ticket. The journal, risk reservations and account-protection state must be reconciled to broker-confirmed deals, not inferred from a function's boolean return alone.

Existing broker-side stops and already-audited emergency protection must continue when the model or local service is unavailable. The AI may recommend a discretionary exit at a decision checkpoint, but it never replaces immediate protective execution.

### 3.10 Persistence and research record

SQLite is a candidate for structured local metadata and decision history, with bounded raw tick/bar/event archives where necessary. Final storage path, schema, retention and write strategy must be selected after disk-space and data-volume checks on the actual workstation.

Minimum logical record groups:

- Source manifests: EA build, include-tree fingerprint, runtime inputs, broker/symbol metadata and terminal session.
- Market data: quotes/tick archive index, bars, feature snapshots and data-quality flags.
- Event data: scheduled and breaking-news records, sources, publication/retrieval time and revisions.
- Model releases: model digest, quantization, runtime version, prompt/schema/config hashes and benchmark results.
- Decisions: snapshot ID/hash, model output, evidence references, action, validity, latency and validation outcome.
- Risk/execution: policy checks, reservations, intent IDs, request/response, orders, deals, positions, fees, slippage and reconciliation status.
- Research: replay datasets, manifests, split definitions, experiments, evaluation metrics and promotion decisions.

Use append-only application semantics for decisions and broker receipts. Corrections should be represented as new records or explicit amendments with provenance. Do not store passwords, API keys, account secrets or raw authentication tokens in the database or repository.

## 4. Two-speed runtime design

### Fast MT5 path

- Process available ticks and platform events.
- Maintain position synchronization and verified protective controls.
- Capture/update compact quote and market state.
- Publish/coalesce state to the local service without blocking on LLM inference.
- Do bounded writes only; heavy compression/archive operations run outside the tick callback.

### Asynchronous reasoning path

Reasoning triggers are moments when new information can materially affect the thesis, not deterministic direction gates:

- A new completed bar on a selected timeframe.
- A meaningful market structure/liquidity/regime change.
- A material spread/volatility/quote condition.
- A scheduled event pre-release or release/post-release checkpoint.
- A breaking-news event with verified source and relevance.
- A position transition or planned management checkpoint.
- A bounded periodic reassessment if the thesis horizon requires it.

A pending snapshot is superseded when newer material information arrives. Avoid concurrent duplicate reasoning for the same symbol/position unless a later design proves it is necessary.

### Freshness and horizon compatibility

Measure the full path: snapshot construction, queue delay, model time-to-first-token, total response, schema/evidence validation, policy check and broker execution. A trade plan expires at its declared deadline and must also pass current quote/spread/position/event revalidation.

If the required reaction time is shorter than measured inference plus validation and execution, the local model is not suitable for that setup horizon. This is an explicit product limitation, not a reason to execute stale plans.

## 5. Security and failure handling

| Failure | Required behavior |
|---|---|
| Model timeout or Ollama restart | No new AI-originated entry; existing broker-side protection continues; record service failure |
| Malformed or contradictory model output | Reject; preserve output and validation reason |
| Unsupported price or news claim | Reject or require a new grounded snapshot; never fill in missing facts |
| Stale quote, event or position state | Expire decision; do not execute |
| Required event feed unknown | Block event-sensitive new entries; keep existing protection active |
| Spread or slippage outside policy | Reject or expire; do not override the policy |
| Broker partial fill | Reconcile actual filled volume and remaining quantity; update risk/position state |
| Unknown order/close result | Reconcile before retry; block duplicate intent |
| Terminal/service restart | Verify account/server and reconcile broker state before any new entry |
| Disk space or research-store failure | Stop new entries if required audit/persistence cannot be guaranteed; preserve broker-side protection |
| Model/prompt/schema mismatch | Readiness fails; no execution |
| News/article prompt injection | Treat content as untrusted evidence; do not expose tools or follow embedded instructions |
| Live or unknown account detected in initial release | Hard reject all new entry intents |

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

## 7. Historical replay and validation architecture

### Data requirements

A valid replay needs point-in-time market and event data, not merely a closed-trade CSV. Verify availability of historical bid/ask ticks, bar construction, spread, commissions, swaps/financing, contract properties, event publication times/revisions and decision snapshots.

The V29 journals are useful outcome evidence but are not assumed to contain every quote or every NO_TRADE/rejected opportunity. A journal of accepted trades cannot reconstruct all counterfactual opportunities or the exact information available at each decision time.

### Evaluation design

- Freeze model, prompt, schema, policy, decision triggers, instrument settings and data-source versions for each experiment.
- Use chronological development, validation and untouched test windows.
- Use walk-forward slices to measure sensitivity to market regimes.
- Include realistic spread, commissions, swaps, latency, slippage, gaps, order rejection, partial fills and ambiguous execution where data supports it.
- Compare AI-originated decisions separately against V29 and simple baselines, including NO_TRADE.
- Report trade count, net expectancy, average/median R, profit factor, drawdown, MAE/MFE, duration, cost drag, slippage, rejected/expired plans, exposure, results by regime/session/event, decision latency and data coverage.
- Track the number of trials and parameter/prompt changes. Do not repeatedly tune against the final holdout.
- Negative results and insufficient sample sizes are valid outputs.

Do not call an event replay point-in-time if it uses revised macro data, later headlines or future prices that were unavailable at the decision timestamp.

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
| A local 4B model may hallucinate or contradict itself | Structured JSON does not prove its thesis is correct | Snapshot-grounded evidence references, deterministic schema/price validation, fixed challenge suite, shadow benchmark and abstention tests |
| Model inference may be too slow for the desired horizon | A valid thesis can become stale before execution | Benchmark real end-to-end latency on the actual laptop; select a viable holding horizon from evidence; expire stale plans |
| The news plan may overstate source coverage | A calendar is not a breaking-news feed, and a live feed is not historical event data | Separate adapters, source provenance, freshness, point-in-time archive and explicit UNKNOWN state; provider remains unresolved |
| V29 journal data may not support replay | Closed records omit many ticks, rejected opportunities and event snapshots | Data completeness audit; obtain/reconstruct broker tick and event history; exclude incomplete samples from claims |
| The product scope spans many instruments and strategies | Instrument economics and market behaviour differ; broad scope multiplies tests | Start with a narrow demo allowlist chosen after Gate 0; validate each symbol and strategy family separately |
| Reusing V29 may preserve defects | Existing risk/position code has not passed the new audit | Reuse only modules classified KEEP after source/runtime tests; repair or replace with narrow boundaries and reconciliation |
| Rebuilding V29 wholesale may duplicate correct work | New EA/bridge could introduce divergent state and protection logic | Map capabilities and authority first; one source of truth for positions, risk reservations and broker receipts |
| AI exit decisions can arrive late | LLM is not an emergency risk-control loop | Keep hard SL, emergency and broker-side protections independent; use AI only at measured management checkpoints |
| Historical similarity can leak future information | Retrieved outcomes may contaminate the past decision | Enforce timestamp cutoffs, dataset split isolation, provenance and retrieval audits |
| An account/session mismatch can invalidate risk math | The installed session override and historic inputs may differ | Bind every snapshot and order to terminal, account/server identity, symbol specification and exact configuration |
| Storage or host failure can corrupt state | The workstation is a single local failure domain | Bounded storage, disk guard, startup reconciliation and broker-side protection; no new entries when state cannot be trusted |
| AI confidence can be mistaken for probability | LLM confidence is not calibrated by its wording | Label it uncalibrated until a fixed calibration study supports probabilistic interpretation |

## 10. What is deliberately overkill for the first release?

Do not build these until a measured requirement exists:

- A swarm of AI agents debating every market update.
- A vector database or chat-memory system before the structured decision journal is reliable.
- A web dashboard, SaaS backend, cloud deployment or multi-user tenancy.
- A general-purpose autonomous browser/news-scraping agent.
- Fine-tuning, reinforcement learning or self-modifying live policies before data completeness and baseline behaviour are known.
- A new indicator/strategy framework that duplicates audited V29 components.
- Multi-symbol portfolio optimisation before single-symbol instrument and execution contracts are verified.

## 11. Open decisions that must be resolved before implementation

1. Exact local AI model identity, digest, quantization, context size and measured latency.
2. First broker demo account, server identity, account mode, available symbols and contract specifications.
3. Initial instrument allowlist and intended decision/holding horizons.
4. Source-tree and compiled-build identity for the V29 baseline and exact input/configuration used for each journal period.
5. Whether the MT5 bridge should be a narrow EA adapter, local IPC service or another verified approach.
6. Which scheduled calendar source is authoritative for the target broker and how server time maps to UTC.
7. Which breaking-news source, if any, has sufficient freshness, history, licensing and cost for the initial scope.
8. Historical bid/ask tick coverage, spread/cost metadata and point-in-time event archive availability.
9. Persistence location, SQLite schema, retention, compression and disk budget.
10. Final risk limits and emergency policies after broker-specific review. V29 defaults are not inherited automatically.

No implementation is authorized by leaving an open decision implicit. Record the decision and its evidence in these documents before coding the affected component.

## 12. Implementation gates

- **Gate 0 — V29 forensic audit:** read-only source/config/build/log reconciliation and reuse map. No code edits.
- **Gate 1 — Market-state and AI shadow:** validated packet, exact local model benchmark, strict output contract, evidence grounding, stale rejection and no order permissions.
- **Gate 2 — Historical replay:** point-in-time data, news history where available, cost-aware replay, chronological holdout and walk-forward analysis.
- **Gate 3 — Demo execution:** narrow allowlist, demo identity, deterministic risk gate, idempotency, partial-fill/unknown-outcome handling, restart tests and independent protection.
- **Any live-account phase:** separate PRD, security/risk/compliance review and explicit approval. Not part of the initial release.

Until these gates pass, the repository is a documentation and research baseline, not an executable trading product.
