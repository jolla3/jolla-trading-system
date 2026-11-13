# Jolla AI Trading System — Product Requirements Document

**Status:** Proposed product baseline; implementation is blocked on the V29 forensic audit and architecture review.  
**Version:** 0.1  
**Repository:** jolla3/jolla-trading-system  
**Product type:** Local-first, AI-driven MT5 trading and research system  
**Initial execution mode:** Shadow decisions first; demo-only execution after explicit gates  
**Last updated:** 2026-11-13

## 1. Product definition

Build a local-first AI trading system for MetaTrader 5 (MT5) that observes market and event information, forms its own trading thesis, chooses what action to take, and produces an auditable decision.

The AI is the **primary discretionary market decision-maker**. It may independently decide:

- NO_TRADE
- BUY
- SELL
- HOLD
- REDUCE
- EXIT

It may originate a trade idea directly from the validated market-state packet. A deterministic indicator strategy is **not** required to fire first and supply a candidate. The model can use known trading playbooks such as trend pullbacks, liquidity-sweep reversals, breakout/retests and range mean reversion, but these are reference patterns, not mandatory signal gates. It may propose another explicit thesis or abstain.

The AI does not have unrestricted terminal or account authority. A separate deterministic policy and execution boundary checks data freshness, account mode, broker constraints, position sizing, exposure, protective stops, loss limits, idempotency and execution state. Those checks may approve or reject the AI's plan. They must not silently reverse its direction or invent a different trade.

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
2. **NO_TRADE is a valid decision.** The system must not trade merely to prove that it is active.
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

- A single operator, local-first deployment and one MT5 demo environment.
- A narrow instrument allowlist selected only after the broker's symbol specifications and V29 evidence are audited. Existing journal names include XAUUSD, XAUUSD247 and US100.F; their current broker availability and equivalence are not assumed.
- A factual market-state pipeline: timestamped quotes, bars, spread, volatility, structure, liquidity, session, instrument specifications, active positions and account state.
- A news/event pipeline that distinguishes scheduled economic calendar events from unscheduled breaking news.
- One primary AI decision orchestrator using a version-pinned local model candidate.
- A strict structured decision contract with explicit expiry, uncertainty and evidence references.
- Deterministic risk, account-mode, broker-validity and execution controls.
- Append-only decision and execution evidence sufficient for replay and audit.
- Shadow decisions before any order authority.
- Historical replay/backtesting and demo forward testing before any consideration of live execution.

### 5.2 Later scope, only when justified

- Additional instruments and asset classes after symbol-specific validation.
- Additional trusted news providers and broader macro/cross-asset data.
- Historical similarity retrieval from the system's own point-in-time decision/outcome archive.
- Separate numerical prediction or classification models if they demonstrate incremental value over the AI baseline.
- Optional additional AI roles only when a measured need justifies the latency, compute and complexity.
- A separately reviewed live-account capability. It is not part of the initial release and must not be exposed as a hidden switch.

## 6. AI decision responsibilities

The model receives a bounded, immutable and timestamp-aligned market-state packet. It may:

- Interpret regime and market context.
- Form and explain a trading thesis.
- Choose a playbook or describe another explicit thesis.
- Decide whether to wait, enter long, enter short, hold, reduce or exit.
- Propose an entry zone/trigger, order type, thesis invalidation, protective-stop and target references, expected holding horizon and reassessment conditions.
- Identify conflicting evidence, uncertainty, missing data and reasons to abstain.
- Reassess an existing position at defined decision checkpoints.

The model must not:

- Invent prices, candles, levels, news, forecasts, actual values or account data.
- Treat its own confidence score as a calibrated probability or risk budget.
- Choose unrestricted lots, leverage or maximum account exposure.
- Call MT5 order APIs, execute shell commands, run arbitrary code or modify its own runtime.
- Alter live strategy/risk/model rules after a trade outcome without a separately reviewed and validated release.

Protective SL execution, emergency exits, margin safeguards and account loss controls must not wait for an LLM response. AI position-management decisions operate at measured, asynchronous checkpoints; they are not tick-level emergency controls.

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
- After release: reason from observed price reaction, spread, volatility, liquidity and follow-through. Continuation, retest, reversal or NO_TRADE are alternatives, not hardcoded actions.

## 8. Safety, execution and operational constraints

The deterministic boundary must independently enforce:

- Demo account and expected terminal/server identity for the initial execution pilot.
- Symbol allowlist and broker-derived instrument/contract specifications.
- Fresh market, event, account and position state; decision expiry and quote-drift checks.
- Position sizing from accepted stop geometry and broker monetary economics, never free-form model lots.
- Per-trade, aggregate, same-symbol, margin, position-count, daily-loss and drawdown limits as approved in the risk policy.
- A protective-stop policy and valid broker stop/freeze distances.
- Spread, slippage, session and execution-mode constraints.
- One intent identity per proposed trade, deduplication and reconciliation before retry.
- Explicit handling of rejected, partial, delayed and unknown order/close outcomes.
- Broker-side protection and safe startup/reconciliation if the local process restarts.

The kill switch blocks new entries. It must not remove an existing protective stop or disable required position protection.

No martingale, grid recovery, loss doubling, unbounded averaging down or loss-recovery mode is permitted.

## 9. Learning and experience

The system's learning loop is an evidence pipeline, not an automatic live self-modification loop.

For each decision, record the exact market/event snapshot, source timestamps, model release, prompt/schema versions, AI output, policy checks, order intent, broker receipt, costs, position management and final outcome.

The research layer may compare similar historical market conditions, strategy playbooks, model decisions and outcomes. Similarity retrieval must respect point-in-time availability, instrument differences, regime differences, sample size and data quality. It must not expose future information to a historical decision.

Model/prompt/playbook/risk changes become versioned candidates. They are tested offline and in shadow/demo before promotion. No change is promoted solely because it follows one win or loss.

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

## 11. Delivery phases and gates

### Phase 0 — Preserve and audit V29 (read-only)

Confirm the exact source tree, include graph, EA property version, installed copy, compiled artifact if available, runtime inputs, session override, broker/account type, symbol specifications and log/journal provenance. Trace actual tick handling, new-bar entry evaluation, news/calendar support, every decision-affecting field, risk sizing, execution receipts, exit/partial-close handling, position identity and journal writes.

Classify relevant artifacts as KEEP, REPAIR, MERGE, REMOVE, UNUSED, LEGACY, NEEDS VERIFICATION or RESEARCH ONLY.

**Exit condition:** a source-to-runtime evidence map and reuse decision exists. No source changes during this phase.

### Phase 1 — Market-state and AI benchmark (shadow only)

Build/validate the structured market-state input and decision schema. Pin the exact local model identity and measure inference latency, context fit, schema reliability, grounding, consistency, uncertainty and NO_TRADE discipline. Record model decisions without any order permission.

**Exit condition:** reproducible shadow decisions; inference does not block MT5 or protective management; stale and malformed results are rejected.

### Phase 2 — Historical replay and research

Determine what history is complete enough to reconstruct point-in-time states. Build replay datasets only from information available at each decision time. Include variable spread, commissions, swaps/financing, slippage, gaps, execution delay, rejects and partial fills where the data supports them. Add point-in-time scheduled event data and breaking-news archives only when source history is available.

Use chronological development/validation/untouched-test periods and walk-forward evaluation. Compare the AI with the legacy EA and simple baselines as separate variants, not as required candidate generators.

**Exit condition:** evaluation reports include negative results, data gaps and realistic costs. No profitability assertion is made from an in-sample result.

### Phase 3 — Restricted MT5 demo pilot

Enable a narrowly scoped demo execution path only after the model, data, policy, bridge, fault handling and replay gates pass review. Verify demo identity independently. Test restarts, AI timeouts, stale plans, provider failures, partial fills, unknown execution outcomes and kill-switch behaviour.

**Exit condition:** every order is traceable, idempotent, policy-approved, fresh and demo-only; existing protective management survives AI/service failure.

### Later — Broader research and deployment decision

Expand symbols, event sources, strategy playbooks, models or account modes only through separately versioned and reviewed changes. Live-account capability requires a separate product decision and risk/compliance/security review.

## 12. Acceptance criteria

The product is not accepted based on profitability claims or number of trades.

It must demonstrate:

- A traceable AI-originated thesis that does not depend on a mandatory hardcoded candidate signal.
- Correct handling of NO_TRADE, incomplete data, contradictory evidence and news uncertainty.
- Reproducible inputs and outputs tied to exact model/prompt/schema/data versions.
- Measured decision latency compatible with the tested holding horizon.
- No model access to unrestricted order execution or account-risk settings.
- No stale, malformed, unsupported or duplicate plan reaching the broker.
- Correct broker-side protection and safe failure behaviour.
- Point-in-time replay with documented data completeness and cost assumptions.
- Demo-only execution during the initial automated trading pilot.
- Evidence and negative results retained so the system can be disproved, audited and improved.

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
- New York Fed, economic news and FX markets: https://www.newyorkfed.org/newsevents/news/research/2008/rp080908
- CFTC, AI trading-bots advisory: https://www.cftc.gov/LearnAndProtect/AdvisoriesAndArticles/AITradingBots.html
- Deflated Sharpe Ratio: https://doi.org/10.3905/jpm.2014.40.5.094
- Probability of Backtest Overfitting: https://escholarship.org/uc/item/4w1110bb
