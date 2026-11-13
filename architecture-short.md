# Jolla AI Trading System — Architecture Short

**Status:** Proposed; no implementation authorized before the V29 audit and review gates.  
**Version:** 0.1  
**Full design:** architecture.md  
**Product requirements:** PRD.md

## Product in one sentence

A local-first MT5 system in which an AI independently interprets validated market and news context, forms a trading thesis, chooses an action, and submits its plan to a separate deterministic safety and execution boundary.

## Non-negotiable authority split

- **AI decision engine:** primary discretionary decision-maker. It may originate a thesis and choose NO_TRADE, BUY, SELL, HOLD, REDUCE or EXIT from the market-state packet. No deterministic setup candidate is required first.
- **Market-state and event services:** provide timestamped, source-grounded facts and data-quality warnings. They describe the market; they do not secretly choose direction.
- **Strategy playbooks:** trend pullback, liquidity reversal, breakout/retest, range mean reversion and other documented approaches are optional reasoning references, not mandatory candidate gates.
- **Risk/policy supervisor:** deterministic authority over demo identity, broker constraints, stop validity, volume calculation, exposure, daily loss, drawdown, stale plans and duplicate prevention. It may approve or reject; it must not silently reverse the AI's direction.
- **MT5 execution adapter:** sends validated intents, reconciles broker receipts, partial fills, positions and unknown outcomes.
- **Research and experience store:** preserves snapshots, decisions, source provenance, execution and outcomes for point-in-time replay and offline learning.

## Target flow

MT5 ticks/bars/positions  
→ validated market-state snapshot  
+ scheduled economic events  
+ verified breaking-news context  
→ asynchronous AI decision  
→ strict schema and evidence validation  
→ deterministic risk/broker gate  
→ idempotent MT5 intent and execution  
→ receipt, position and cost reconciliation  
→ append-only research record and replay

## Two operating speeds

1. **Fast path:** MT5 quote ingestion, position synchronization and already-verified broker-side protection. No model call, network wait or large blocking write inside OnTick().
2. **Reasoning path:** coalesced immutable snapshots at meaningful bar, market-state, event and position checkpoints. The decision has a short validity window and is rechecked against current state before any order.

If inference and execution latency do not fit the intended holding horizon, that model/horizon combination is rejected.

## News is not optional context

- Scheduled events: source, event identity, affected currency, schedule, forecast/consensus, previous/revised previous, actual, publication time and freshness.
- Breaking news: separate provider adapter; provider not selected yet. Preserve publisher, publication/retrieval times, affected instruments and uncertainty.
- No invented headlines, no sentiment-only trade trigger and no look-ahead to unreleased values.
- Missing/stale required event data means UNKNOWN and blocks event-sensitive new entries. Existing protection continues.
- Historical replay needs point-in-time event archives; live calendar access alone is not a historical news dataset.

## Learning boundary

Record every decision, including NO_TRADE and rejected opportunities. Learn through immutable replay datasets, walk-forward/out-of-sample evaluation, shadow decisions and demo evidence. Historical similarity retrieval may inform the AI only with provenance and point-in-time controls. No online self-modification after each win/loss.

## Current delivery gates

| Gate | Required result |
|---|---|
| 0. V29 preservation/audit | Exact source, includes, inputs, build and journal/log provenance; reuse map; no code changes |
| 1. AI shadow benchmark | Exact local model pinned; grounded schema, NO_TRADE, latency, expiry and failure tests pass |
| 2. Historical replay | Point-in-time prices/events, realistic costs and execution assumptions, chronological holdout and walk-forward |
| 3. Demo pilot | Narrow symbol allowlist, demo-only, deterministic risk gate, idempotency and restart/failure reconciliation |

## Legacy facts and cautions

- Legacy workspace: ~/Projects/GROK/V20(29)/V20
- Main artifact: V20.mq5; the V29 label is a project tracking label, not the MQL5 filename.
- Captured V29 main-source SHA-256: 38cfa8d9e7964f038e6779705ea4bdd7a8b194336d37be858082e4339bfb5e21
- Installed source matched this main file and most includes; installed Core/V20Constants.mqh intentionally differed in session defaults (00–24 instead of 07–18) for the demo run. Preserve this as a recorded environment override, not an assumed source defect.
- Journal files contain mixed schemas/build provenance. Exploratory totals are not a validated V29 performance baseline.

## Read before any implementation task

Read PRD.md, architecture.md and this file. Challenge assumptions against source and data. Do not modify V29 in place, do not assume an old module is correct because it exists, and do not begin implementation while Gate 0 or the architecture decisions remain unresolved.
