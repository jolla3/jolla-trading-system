# Jolla AI Trading System — Architecture Short

**Status:** Proposed; first engineering milestone is the read-only Gold Market Research Workbench. AI decisions and trading remain behind separate gates.  
**Version:** 0.3  
**Last updated:** 2026-11-16  
**Full design:** architecture.md  
**Product requirements:** PRD.md

## Product in one sentence

One local-first, account-scoped and portfolio-aware AI trader for MT5. One pinned model release makes discretionary decisions across allow-listed symbols through separate entry and per-position management requests; a shared deterministic supervisor controls account risk and one execution coordinator controls broker commands.

## Product authority and decision contracts

- **One AI decision authority:** one model release and one discretionary market authority across the account. This is not a swarm or a set of independent per-symbol traders.
- **Entry evaluation:** one request per account reference + symbol. Actions: NO_NEW_EXPOSURE, PROPOSE_LONG, PROPOSE_SHORT. A proposal is not an order.
- **Position management:** one request per account reference + stable position lifecycle. Actions: HOLD, REDUCE, EXIT. REDUCE requires a target_remaining_fraction strictly between zero and one, measured against the consumed snapshot volume.
- **Independent lifecycles:** entry and management requests have separate snapshots, dependencies, deadlines, triggers, supersession and scheduling. A symbol/position event does not globally cancel unrelated work.
- **Opaque model identity:** the model receives account_ref/position_ref and relevant portfolio facts, not account login, terminal secrets or mutable position tickets.
- **Market-state and event services:** provide timestamped, source-grounded facts and measurements. They do not covertly choose direction.
- **Shared deterministic account supervisor:** owns broker constraints, account risk, data integrity, operational safety and trading restrictions. Account safety is not a third AI decision.
- **One account execution coordinator:** serializes all broker commands. No other EA/service/script may bypass it as a second sender.

## Portfolio and initial execution scope

The architecture supports multiple allow-listed instruments with shared portfolio context. Each symbol has an independent entry scope; each AI-managed position has an independent management scope. The first demo execution pilot is restricted to one verified instrument on one dedicated demo account. Other approved instruments may remain in shadow mode.

V1 permits at most one AI-managed exposure per symbol. No adding, simultaneous opposite AI-managed exposure or automatic reversal. Manual/foreign activity on an AI-managed symbol triggers ownership quarantine; the system never automatically adopts a foreign or mixed netting position. There are no independent per-symbol risk budgets or autonomous capital allocation.

## Target flow

MT5 observations, account properties, orders, deals and positions  
→ factual market/event builder  
→ immutable scope-specific snapshot + dependency versions  
→ independent entry or position-management inference  
→ strict schema, evidence, expiry and supersession validation  
→ shared deterministic account supervisor  
→ atomic local intent + account-risk reservation transaction  
→ final fresh broker/account/position validation  
→ single coordinator command queue  
→ MT5 submission and broker reconciliation  
→ separate snapshot, AI decision and broker execution records

The local transaction does not include MT5. No exactly-once broker execution guarantee is claimed.

## Account admission and reservations

- Risk is aggregated conservatively across actual positions, working orders and unresolved reservations. Do not assume opposite/correlated positions offset.
- SQLite BEGIN IMMEDIATE checks the current local risk ledger and commits intent + reservation together. A bounded SQLITE_BUSY or storage failure fails closed.
- Do not hold a DB transaction open across an MT5/IPC call.
- Convert confirmed fills into actual exposure. Retain a reservation for the unfilled remainder only while the broker confirms a live working order, based on actual FOK/IOC/RETURN behaviour and order state.
- A requested REDUCE/EXIT does not reduce actual exposure until confirmed deals and refreshed position state.
- Unknown submissions retain reservations and are never blindly retried.
- Final broker revalidation is mandatory. External broker activity can still race after validation; dedicated-account controls and ownership quarantine reduce/detect but cannot make the broker atomic with SQLite.

## Coordinator ownership and recovery

- One local coordinator owns the exact account command path.
- Acquire a kernel-managed exclusive process lock and hold it for the process lifetime. On Ubuntu, a verified local-filesystem lock such as flock is a candidate. A PID file or heartbeat is diagnostic, not the ownership authority.
- Increment a durable coordinator_epoch after lock acquisition. Bridge commands carry the epoch; stale epochs are rejected. The epoch is not a broker idempotency key.
- No timeout/lease-based takeover. A live but hung owner keeps the lock; do not start a second sender.
- Startup enters RECOVERING with submissions disabled. Verify account/server/trade mode/margin mode/permissions, reconcile positions, orders, deals and all attempted/unknown intents, rebuild reservations and audit ownership.
- Become READY only when the account state is trustworthy. Unknowns remain reserved and block conflicting operations. Process crash releases the OS lock but does not prove a dispatched request failed.
- This is single-host ownership, not distributed failover. Manual/external trading remains outside the lock and is prohibited on AI-managed symbols.

## Account identity and position identity

- Initial demo requires ACCOUNT_TRADE_MODE_DEMO, pinned server/account identity and an explicitly tested ACCOUNT_MARGIN_MODE. Also verify ACCOUNT_TRADE_ALLOWED and ACCOUNT_TRADE_EXPERT.
- The trusted execution layer retains actual login, server identity and tickets. The model receives opaque references.
- POSITION_IDENTIFIER is the stable lifecycle reference; POSITION_TICKET is the current broker operation handle.
- Enumerate positions, match POSITION_IDENTIFIER, reselect current ticket with PositionSelectByTicket and refresh properties before an operation. Reject account/symbol/side/volume or material-state mismatch.
- Every order/deal must be attributable to an intent or a verified broker-generated protective event. Unexplained deals quarantine the affected symbol.

## Reasoning and freshness

- Trigger and supersession are separate. A raw tick may update observations without triggering inference or invalidating a pending result.
- Triggers are horizon-aware: relevant completed bars, measured price displacement, volatility/spread changes, verified events/news, position lifecycle changes and bounded reassessment.
- Dependency versions include symbol market, specific position, consumed portfolio state, reservation ledger, policy and account identity. An unrelated update does not globally invalidate all work.
- One active and one coalesced pending inference per scope; fair shared inference scheduling keeps entries and management from starving each other.
- Every surviving result is revalidated against current broker/account/quote/position state immediately before submission.

## Evaluation and authorization

Three independent scorecards:

1. **Factual grounding:** claims resolve to exact supplied evidence; no invented values or lookahead.
2. **Decision quality:** thesis/evidence consistency, invalidation, horizon fit, uncertainty and abstention, with multiple independent annotations and ambiguous cases retained.
3. **Economic outcome:** chronological results after realistic costs, measured latency, partial fills, rejections and risk constraints.

Compare always-abstain, a simple transparent strategy and Qwen. Track every experiment/prompt revision. Freeze model/prompt/schema/policy/data/scoring rules before the final chronological holdout. Qwen may be worse than abstaining.

| Authorization | Permitted | Not permitted |
|---|---|---|
| Research | Read-only MT5 inspection, data collection, benchmark and replay | Order authority |
| Shadow | Live/replay observations and logged AI decisions | Order submission or position modification |
| Demo execution | Restricted orders on verified dedicated demo account and one-symbol pilot | Live/contest, unapproved symbols, adding or automatic reversal |
| Live | Separately authorized deployment with explicit limits | Anything outside that approval |

Profitability is not required before testing demo execution safety. Demo authority does require verified factual grounding, basic decision quality/abstention, account/position integrity, coordinator recovery, durable risk reservations and fault handling. Live authorization separately requires credible out-of-sample economic evidence after costs, adequate sample size, predeclared thresholds, robustness and explicit human approval.

## Engineering delivery gates

| Gate | Required result |
|---|---|
| 0. V29 preservation/audit | Exact source, includes, inputs, build and journal/log provenance; reuse map; no code changes |
| 1. AI shadow benchmark | Two decision contracts, pinned model, grounded decisions, dependency-aware expiry/supersession, no order authority |
| 2. Historical replay | Point-in-time data/events, three scorecards, always-abstain/simple baselines, realistic costs, chronological holdout |
| 3. Demo pilot | One verified instrument, dedicated demo, risk reservations, coordinator lock/epoch/recovery, ownership and execution reconciliation |

Engineering gates do not automatically grant authorization.

## Learning and source of truth

Keep three distinct records:

1. Immutable snapshot: what the system knew.
2. AI decision: what it proposed and which model/prompt/schema produced it.
3. Broker execution: what the broker actually did.

Broker orders, deals and positions are authoritative for execution reality. Record NO_NEW_EXPOSURE, rejected, expired, superseded and missing-data outcomes. Use SQLite for structured metadata and versioned local files for larger market/event archives. No vector database or online self-modification in V1.

## Legacy facts and cautions

- Legacy workspace: ~/Projects/GROK/V20(29)/V20
- Main artifact: V20.mq5; the V29 label is a project tracking label, not the MQL5 filename.
- Captured V29 main-source SHA-256: 38cfa8d9e7964f038e6779705ea4bdd7a8b194336d37be858082e4339bfb5e21
- Installed source matched this main file and most includes; installed Core/V20Constants.mqh intentionally differed in session defaults (00–24 instead of 07–18) for the demo run. Preserve this as a recorded environment override, not an assumed source defect.
- Journal files contain mixed schemas/build provenance. Exploratory totals are not a validated V29 performance baseline.

## Gold Market Research Workbench — first implementation milestone

The workbench is the first usable subsystem: read-only MT5 observation, byte-preserved raw capture, validation, normalized local research storage and descriptive reporting. LIVE is permitted as a read-only data source under Research authorization; it does not grant LIVE execution authority.

### Data flow

MQL5 collector v1.05  
→ UTF-8 CSV capture with explicit headers and unique run identity  
→ cleanly finalized run  
→ byte-preserved local archive + SHA-256 inventory  
→ schema/row/tick-continuity/metrics reconciliation  
→ idempotent normalized SQLite research store  
→ coverage + descriptive reports  
→ charts only after metric definitions are stable

Do not ingest files while the collector is appending. Active-run tailing requires a future explicit closed-segment/rotation contract. Raw captures remain immutable and outside Git. Research storage is separate from the future execution ledger.

### Dataset identity and data model

Always preserve the composite identity: broker/company + LIVE/DEMO + server + exact broker symbol + time-valid contract specification + source schema version.

Logical tables: collection_run, instrument_contract, source_file, tick_record, bar_observation, quote_snapshot, poll_metric, clock_sample, session_observation, collector_event, ingestion_attempt, quality_issue, analysis_run and derived_metric.

Canonical raw row identity is source-file SHA-256 + row ordinal, not timestamp alone. Never merge LIVE with DEMO or XAUUSD with XAUUSD247. Preserve source server time; normalize to UTC only with recorded offset evidence. Separate structural integrity, temporal coverage and research suitability.

### Initial stack

MQL5 collector; Python 3 standard library for CSV, hashing, time, CLI and validation; SQLite for normalized research records/import state; immutable raw files on a verified local filesystem; deterministic Markdown/CSV reports. No paid API, cloud database, dashboard, vector store, pandas/Polars/DuckDB or Parquet unless a measured requirement justifies it. Research database and execution ledger remain separate.

### Current evidence and open safety issue

The DEMO XAUUSD247 run 20261114_172117_554086070 is STOPPED and passed its final validator: 29,371 poll metrics, 4,510 actual ticks, 129 CSV files, 48,373 rows, zero reported validation issues and exact persisted-row reconciliation. This is an engineering fixture, not representative LIVE XAUUSD evidence.

The LIVE XAUUSD run 20261116_125554_93567973 was observed RUNNING on HFMarketsKE-Live2 with XAUUSD only. The operator reports Algo Trading OFF, but the manifest records terminal_trade_allowed=true. Audit the exact source/property mapping and compare it with runtime/UI state; do not treat the manifest value as settled.

The GitHub main branch currently contains documentation only. Reconcile the local xauusd-pipeline source/test branch and canonical remote before adding implementation files.

## Read before any implementation task

Read PRD.md, architecture.md and this file. Challenge assumptions against source and data. Preserve V29. Do not begin implementation until the applicable data-source, permission, schema and storage decisions are evidenced. No AI order authority or execution code belongs in this first milestone.
