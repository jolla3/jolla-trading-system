# Candidate Repository Review

**Status:** Preliminary technical research; no dependency approved  
**Review snapshot:** 2026-11-14  
**Project:** Jolla AI Trading System  
**Companion documents:** `../PRD.md`, `../architecture.md`, `../architecture-short.md`

## 1. Purpose and decision boundary

This document records third-party repositories inspected as possible sources of reusable infrastructure or design patterns for the Jolla AI Trading System.

The target product remains a local-first MT5 system in which the AI is the primary discretionary market decision-maker. A fixed indicator strategy must not be required to generate a candidate before the AI can form a thesis. Deterministic services own data validation, risk limits, broker constraints, idempotency and execution safety; they do not secretly decide market direction.

These repositories are **research references only**. None is approved as the system foundation, and none has demonstrated a profitable trading edge for this project.

## 2. Evaluation summary

| Repository | Evidence inspected | Useful direction | Current verdict |
|---|---|---|---|
| [Claudiodong/AI-trading-MT5](https://github.com/Claudiodong/AI-trading-MT5) | Python bridge source including `run.py`, `orchestrator.py`, `risk_manager.py` and `subagents/fx_agent.py` | Snapshot polling, local bridge, intent/receipt separation | **RESEARCH ONLY**; FX strategy is a hardcoded safe stub, not our AI trader |
| [Chukie99/xau-bot](https://github.com/Chukie99/xau-bot) | `brain/brain.py`, `brain/llm_client.py`, `brain/news_filter.py` and MT5 polling design | Narrow example of an LLM-originated trade proposal and separate terminal polling | **RESEARCH ONLY**; XAUUSD-specific, strategy-constrained and has unsafe event-unknown behaviour |
| [07anishu12/TradingAgent](https://github.com/07anishu12/TradingAgent) | README/product documentation describing local Ollama/Qwen and multi-agent financial research | Possible reference for structured research roles and model orchestration | **RESEARCH ONLY**; mainly stock/fundamentals-oriented, not a broker-native MT5 Forex system |
| [dizengoff/releat](https://github.com/dizengoff/releat) | README/framework description of MT5 tick-derived features and reinforcement-learning workflow | Possible later reference for numeric ML and historical market-data pipelines | **RESEARCH ONLY**; not an LLM discretionary decision system and appears materially heavier than the first milestone |
| [EA31337/EA31337](https://github.com/EA31337/EA31337) | Repository-level description and earlier review notes | Potential reference for isolated rule-based EA components | **RESEARCH ONLY**; a rule-based EA framework, not the target AI decision architecture |

## 3. Source-level findings

### 3.1 Claudiodong/AI-trading-MT5

Inspected paths:

- `mt5_bridge/brain/run.py`
- `mt5_bridge/brain/orchestrator.py`
- `mt5_bridge/brain/risk_manager.py`
- `mt5_bridge/brain/subagents/fx_agent.py`

Observed design:

- The brain process wires a file bridge, orchestrator, risk manager and market subagents.
- The orchestrator polls snapshots at a configurable interval; the inspected default is two seconds.
- The FX subagent explicitly presents itself as a safe stub. Its default path uses fixed EURUSD/GBPUSD micro-mean-reversion parameters rather than independently originating a general market thesis.
- A separate optional `TradingAgentsSource` can supply cached external opinions.
- The inspected risk manager uses defaults including a 0.55 conviction threshold, a five-position cap, a 5% daily-loss limit and fixed default FX/crypto volumes (0.10/0.01 lots). These are project defaults, not safe universal values.

Assessment:

The bridge/orchestrator separation may be worth studying. The FX strategy and risk defaults must not be copied into this system. In particular, polling every two seconds is not proof that the local model can reason and execute safely at that cadence.

**Potential extraction:** study the snapshot, intent and broker-receipt boundaries. Reuse code only after separate license, dependency, security and failure-path review.

### 3.2 Chukie99/xau-bot

Inspected paths:

- `brain/brain.py`
- `brain/llm_client.py`
- `brain/news_filter.py`
- MT5 EA signal polling path described by the project

Observed design:

- The Python brain is described as making decisions on a roughly 15-minute cycle; the MT5 EA polls for a signal on a shorter interval (roughly ten seconds).
- The LLM can return BUY/SELL/SKIP and a proposed entry, stop and target.
- Its prompt also prescribes a directional trend-alignment method based on moving averages and a fixed ATR-based stop/target convention. This constrains the discretionary reasoning.
- The inspected risk defaults include a 0.01 fixed lot, 1% daily-loss limit, 5% drawdown limit and three trades per day.
- The calendar filter blocks around selected high-impact events. Its inspected unknown-calendar path is fail-open, meaning missing calendar information does not reliably stop an event-sensitive trade.
- The project is XAUUSD-focused and its documented strategy edge is not established.

Assessment:

This is a useful example of a model proposing a trade plan that is then consumed by a separate EA, but its prompt still hardcodes important strategy choices. Its event-unknown behaviour is not acceptable as-is. Do not inherit its fixed lot, account assumptions, news window or strategy prompt.

**Potential extraction:** study the proposal handoff and polling concept only. Rebuild event freshness and unknown-state handling as fail-closed for event-sensitive new entries.

### 3.3 07anishu12/TradingAgent

Evidence level: README/product-documentation review; the full implementation and all provider paths have not been source-audited for this project.

Observed description:

- Advertises local Ollama/Qwen support, including a Qwen 4B Instruct option.
- Organizes financial research through multiple analyst/researcher/trader/portfolio roles.
- Its emphasis is financial research and stock/fundamental analysis, not broker-native MT5 Forex execution.

Assessment:

It may offer useful role separation or structured analysis ideas. A multi-agent pattern would multiply inference latency and memory pressure on the current CPU-oriented laptop, so it is not justified for the initial milestone.

**Potential extraction:** inspect individual prompts and schemas later if a measured need for a second role appears. Do not adopt the full multi-agent stack by default.

### 3.4 dizengoff/releat

Evidence level: repository documentation/framework description; a complete line-by-line source and runtime audit has not been completed.

Observed description:

- A numeric machine-learning/reinforcement-learning framework built around MT5 market data and tick-derived features.
- Describes training and deployment workflows for medium-frequency trading, with a horizon broader than tick-level HFT.
- Lists macroeconomic event features as work in progress.
- Its documented workflow includes multiple supporting services and a heavier training/deployment environment than the first local inference milestone requires.

Assessment:

This is not an LLM-based discretionary trader. It may become relevant if a clean dataset later justifies training a separate numeric model and the measured result adds value beyond the Qwen baseline.

**Potential extraction:** retain as a future research reference for numeric features, replay and RL evaluation. Do not install its full stack now.

### 3.5 EA31337

Evidence level: repository-level review only; no individual component has been approved or fully audited.

Assessment:

It is a rule-based Expert Advisor framework, not evidence of autonomous LLM decision-making or profitable default settings. Only an isolated component should be considered, and only after source, dependency and license review demonstrates a concrete benefit over the existing V29 modules.

## 4. Reuse policy

A repository may be useful without its complete trading system being suitable. Prefer a small, isolated, testable adapter or utility over adopting a whole framework.

Before any code is copied or added as a dependency, record:

1. Exact upstream commit SHA and branch/tag.
2. License file and whether the intended use and redistribution comply.
3. Runtime language, framework and dependency versions.
4. Actual source files and call paths being reused.
5. Security implications, network destinations and secret handling.
6. Data provenance, timestamp semantics and failure behaviour.
7. Tests that demonstrate the component's behaviour in our environment.
8. A pinned local dependency or vendored-source provenance record.

The inspected candidate notes do not yet include a complete pinned-commit and license audit for every repository. That is an explicit gap, not permission to assume permissive licensing or current maintenance.

## 5. Architecture compatibility checks

Any proposed component must satisfy all of the following:

- It must not force a deterministic strategy to generate the only candidate the AI may consider.
- It must not expose unrestricted order placement, shell access or account-risk configuration to the language model.
- It must preserve immutable snapshot identity, input timestamps and source provenance.
- It must reject stale decisions and recheck the current quote and broker state before execution.
- Unknown or stale required news data must remain UNKNOWN; it must not silently become permission to trade.
- It must handle duplicate intents, partial fills, rejected requests and unknown broker outcomes without blind retries.
- Its risk defaults must not be treated as the project's approved risk policy.
- It must be testable on the actual Ubuntu/Wine/MT5 environment and measured laptop hardware.
- It must have a verified license and a reproducible dependency footprint.

## 6. Current conclusion

No candidate is a turnkey implementation of the required product.

The most relevant infrastructure lead is the MT5 snapshot/bridge separation in `AI-trading-MT5`. The most relevant model-originated proposal example is `xau-bot`, but its strategy constraints and fail-open news behaviour are important limitations. `TradingAgent` is a possible research-role reference, while `releat` is a separate numeric ML/RL avenue for later evaluation. `EA31337` is a conventional rule-based EA reference.

The first engineering priority remains the read-only V29 forensic audit and the local Qwen benchmark. No third-party code should be installed or integrated until a concrete gap is proven and the candidate's commit, license, dependencies and relevant source path are verified.

## 7. Related project documents

- [Product requirements](../PRD.md)
- [Detailed architecture](../architecture.md)
- [Architecture short reference](../architecture-short.md)
