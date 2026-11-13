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
| [Claudiodong/AI-trading-MT5](https://github.com/Claudiodong/AI-trading-MT5) | Pinned Python and MQL5 bridge paths; runtime wiring, batch parser, schemas and risk code inspected | Atomic file handoff pattern only; snapshot/receipt separation as a concept | **RESEARCH ONLY**; no root licence found; active hardcoded FX rules, late duplicate check and symbol-only position operations |
| [Chukie99/xau-bot](https://github.com/Chukie99/xau-bot) | Pinned Python brain, LLM client, memory/trade sync and MQL5 execution bridge inspected | Proposal-file handoff, temp/replace writes and position-ID deal aggregation as research patterns | **RESEARCH ONLY**; no root licence found; local no-key claim conflicts with key guard, news UNKNOWN is fail-open, signal replay and retcode handling are unsafe |
| [07anishu12/TradingAgent](https://github.com/07anishu12/TradingAgent) | Pinned Apache-2.0 source, Pydantic decision schemas, Ollama Qwen Modelfile and project dependencies inspected | Historical Qwen3 4B Instruct configuration and structured-output schema examples | **RESEARCH ONLY**; separate repository from canonical upstream; BUY/HOLD/SELL schema and multi-agent investment-plan flow do not match our contracts |
| [dizengoff/releat](https://github.com/dizengoff/releat) | Pinned MIT source for RL model, feature config, MT5 connector, trader, Flask API and Docker/dependency setup inspected | Numeric tick-feature/RL research only; no implementation selected | **RESEARCH ONLY**; stale, heavyweight stack, unauthenticated network-facing trade API and position-ticket/retry defects |
| [EA31337/EA31337](https://github.com/EA31337/EA31337) | Pinned main MQL5 entry point, GPL-3.0 licence, gitlinks and selected submodule licences inspected | No specific component selected | **RESEARCH ONLY**; conventional multi-strategy EA; root/submodule licence obligations and one submodule licence gap remain |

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
- The FX subagent's module docstring calls it a safe stub, but the inspected `analyze()` implementation contains executable EURUSD/GBPUSD mean-reversion rules. `run.py` enables `fx` by default when `enabled_subagents` is absent, and the example config does not disable it. The shipped run path therefore can emit hardcoded directional signals; the docstring is not an accurate description of the executable path.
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
- The inspected risk defaults include a 0.01 fixed lot, 1% daily-loss limit, 5% drawdown limit and three trades per day. `llm_client.py` returns SKIP before creating the client when `LLM_API_KEY` is absent, even though its comments say a keyless local Ollama endpoint is supported; a local endpoint therefore still needs a non-empty configured key under this code path.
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


## 8. Pinned source audit addendum — 2026-11-14

This addendum upgrades the preliminary notes above with source-level findings from exact commit snapshots. Repository paths below are inspected at the named commit; blob hashes are recorded for the highest-value files. This was a read-only source review. No candidate repository was cloned, installed, executed or copied into this project. Runtime behaviour on the local Ubuntu/Wine/MT5 host remains untested unless explicitly stated.

### 8.1 Commit and licence evidence

| Repository | Inspected commit | Licence present at that revision | Reuse position |
|---|---|---|---|
| [Claudiodong/AI-trading-MT5](https://github.com/Claudiodong/AI-trading-MT5/commit/2571568784f453c3ec538e672c146ce785b6914f) | `2571568784f453c3ec538e672c146ce785b6914f` | No root `LICENSE`, `COPYING` or equivalent was present in the recursive tree; GitHub repository metadata returned no detected licence | Do not copy or vendor code without explicit permission or a subsequently verified licence |
| [Chukie99/xau-bot](https://github.com/Chukie99/xau-bot/commit/c49e1ef833e8c46c73e8382cf221e80f764f3932) | `c49e1ef833e8c46c73e8382cf221e80f764f3932` | No root `LICENSE`, `COPYING` or equivalent was present in the recursive tree; GitHub repository metadata returned no detected licence | Do not copy or vendor code without explicit permission or a subsequently verified licence |
| [07anishu12/TradingAgent](https://github.com/07anishu12/TradingAgent/commit/9b514b4e06e3d9305bb66ae7b528c5621757fd84) | `9b514b4e06e3d9305bb66ae7b528c5621757fd84` | Apache-2.0 `LICENSE` present | Reuse is legally possible subject to Apache-2.0 conditions and separate dependency review; no code is selected |
| [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents/commit/9fa1196fffbcfd9de5146d2dd2869df84ab99838) | `9fa1196fffbcfd9de5146d2dd2869df84ab99838` | Apache-2.0 `LICENSE` present | Reuse is legally possible subject to Apache-2.0 conditions and separate dependency review; prefer studying this canonical upstream over the separate 07anishu12 repository |
| [dizengoff/releat](https://github.com/dizengoff/releat/commit/1ce89febaeb897a65bb3516b297f455fd73a7cb5) | `1ce89febaeb897a65bb3516b297f455fd73a7cb5` | MIT `LICENSE` present | Reuse is legally possible subject to MIT notice retention and separate dependency review; no code is selected |
| [EA31337/EA31337](https://github.com/EA31337/EA31337/commit/9b9bd38c4e49dd6916f4fe3936e50e97fca7a692) | `9b9bd38c4e49dd6916f4fe3936e50e97fca7a692` | GPL-3.0 `LICENSE` present | Do not incorporate into this project without an explicit copyleft/distribution decision and a full dependency/submodule licence review |

Licence findings apply to the repository snapshots above, not automatically to every dependency, model weight, data source or submodule. The EA31337 parent commit pins submodules independently: `EA31337-classes` at `35a2814b2543987e3dc33b6ede70e864160df3c1`, `EA31337-strategies` at `3da76f4bd8d5e8a53a348c525486fd1430de82f2`, and `EA31337-strategies-meta` at `3ddd3ea23c652679349c3264bedd18bc19670747`; each inspected submodule has a GPL-3.0 licence. `EA31337-indicators` is pinned at `f707f99f2b29a23d90a62b646fb5de67adbb3121`, but no root `LICENSE` was found there at that gitlink. That submodule's terms remain unresolved. Do not infer its licence from the parent repository.

A public GitHub repository without a licence is not treated as permission to copy. A permissive root licence is also not proof that all transitive dependencies and data are permissively licensed.

### 8.2 Claudiodong/AI-trading-MT5 — bridge patterns mixed with execution defects

Pinned sources:

- [`run.py`](https://github.com/Claudiodong/AI-trading-MT5/blob/2571568784f453c3ec538e672c146ce785b6914f/mt5_bridge/brain/run.py), blob `da74a07cb1879b4f9c0fb2519998d13aa501b65c`
- [`orchestrator.py`](https://github.com/Claudiodong/AI-trading-MT5/blob/2571568784f453c3ec538e672c146ce785b6914f/mt5_bridge/brain/orchestrator.py), blob `a0fcb708f01b2ba2e5b9685422ea7a5e9693c783`
- [`risk_manager.py`](https://github.com/Claudiodong/AI-trading-MT5/blob/2571568784f453c3ec538e672c146ce785b6914f/mt5_bridge/brain/risk_manager.py), blob `062090103d94ef217a5f034766ceb6c49297e85c`
- [`fx_agent.py`](https://github.com/Claudiodong/AI-trading-MT5/blob/2571568784f453c3ec538e672c146ce785b6914f/mt5_bridge/brain/subagents/fx_agent.py), blob `87410bd2cbed11141758ea612ac675fec235e375`
- [`schema.py`](https://github.com/Claudiodong/AI-trading-MT5/blob/2571568784f453c3ec538e672c146ce785b6914f/mt5_bridge/brain/schema.py), blob `ab81c0e1576f2460ee17a7ac18b1b58582e8c7b3`
- [`bridge.py`](https://github.com/Claudiodong/AI-trading-MT5/blob/2571568784f453c3ec538e672c146ce785b6914f/mt5_bridge/brain/bridge.py), blob `f690cddca64174e6925cc1265f7db74cec1bbe06`
- [`Codex_Bridge_EA.mq5`](https://github.com/Claudiodong/AI-trading-MT5/blob/2571568784f453c3ec538e672c146ce785b6914f/mt5_bridge/mql5/Codex_Bridge_EA.mq5), blob `cbbbe8fad08aa14d1a2381321cd0848c4e536c93`

Confirmed observations:

1. **The FX stub description is misleading.** `run.py` defaults `enabled_subagents` to `["fx", "crypto"]` and creates `FxSubagent`. In the pinned `fx_agent.py`, `analyze()` first reads optional source signals and then executes built-in EURUSD/GBPUSD return/spread rules. Those rules can emit long/short signals with fixed conviction 0.80, fixed basis-point entry/stop/target thresholds and fixed short holding-time exits. The example configuration disables the optional TradingAgents cache source by default; it does not disable the built-in FX rules. This is a conventional directional strategy path, not an LLM-originated discretionary thesis.

2. **The duplicate-batch check occurs after side effects.** In `ProcessOrders()`, the EA parses each row and calls `ExecuteRow()` inside the file-reading loop. It deletes the batch file and only then checks `batch_seq <= g_last_batch`. A stale or duplicate batch can therefore have its rows submitted before the guard rejects the batch. `g_last_batch` is process memory and resets when the EA restarts. The sequence check must precede all order/position side effects and be backed by durable intent state; this implementation does neither.

3. **Symbol-based position operations violate position ownership in hedging mode.** The EA exports only positions whose `POSITION_MAGIC` matches its configured magic, but `ExecuteRow("CLOSE")` calls `g_trade.PositionClose(symbol)` and `MODIFY` calls `g_trade.PositionModify(symbol,...)`. MetaQuotes documents that, when multiple hedging positions exist for a symbol, these symbol overloads operate on the position with the lowest ticket. That may not be the AI-owned position exported in the snapshot. The executor must resolve and use the intended current ticket. See [PositionClose](https://www.mql5.com/en/docs/standardlibrary/tradeclasses/ctrade/ctradepositionclose) and [PositionModify](https://www.mql5.com/en/docs/standardlibrary/tradeclasses/ctrade/ctradepositionmodify).

4. **The acknowledgement is not a reconciled execution ledger.** The EA writes return codes, order/deal tickets, volume and price. Python's `Fill.ok` treats both 10008 and 10009 as `ok`, while MetaQuotes defines them as PLACED and DONE respectively; 10008 is not proof of a completed fill. The orchestrator logs acknowledgements but does not reconstruct the intent against authoritative active orders, deal history and positions. See [trade-server return codes](https://www.mql5.com/en/docs/constants/errorswarnings/enum_trade_return_codes).

5. **The snapshot identity is weaker than our contract.** The pinned `Snapshot` schema exposes the raw account login and position ticket, but not the stable `POSITION_IDENTIFIER`, broker server, trade mode or margin mode. It has no opaque model-facing account/position references or consumed dependency versions. The raw login belongs in the trusted execution boundary, not a model prompt.

6. **A useful but limited bridge pattern exists.** Python `FileBridge._atomic_write()` writes a temporary file, flushes and calls `fsync()`, then uses `os.replace()`. This is a useful atomic file-publication pattern for non-authoritative snapshots or research exchange. It does not supply durable idempotency, a transactional risk ledger, broker reconciliation or a coordinator lock/epoch. The candidate's source licence is unresolved, so this remains a design observation, not code to copy.

**Verdict:** RESEARCH ONLY. No code reuse. The file-bridge concept is not sufficient for our intent/reservation/coordinator architecture, and the no-licence plus execution defects make this a poor foundation.

### 8.3 Chukie99/xau-bot — useful idea fragments, unsafe assumptions

Pinned sources:

- [`brain.py`](https://github.com/Chukie99/xau-bot/blob/c49e1ef833e8c46c73e8382cf221e80f764f3932/brain/brain.py), blob `67c9129cc449531d78c670fec098faa678a68597`
- [`llm_client.py`](https://github.com/Chukie99/xau-bot/blob/c49e1ef833e8c46c73e8382cf221e80f764f3932/brain/llm_client.py), blob `ed6ca7a2ed8e08c237a5a2c87377e9ecd1814dc0`
- [`xau_bridge.mq5`](https://github.com/Chukie99/xau-bot/blob/c49e1ef833e8c46c73e8382cf221e80f764f3932/brain/mql5/xau_bridge.mq5), blob `4f120634b07ae674b08b5411375d90b821b8cf49`
- [`memory_manager.py`](https://github.com/Chukie99/xau-bot/blob/c49e1ef833e8c46c73e8382cf221e80f764f3932/brain/memory_manager.py), blob `d84c2a88c4d2dd29f4f837f5670eb627df790528`
- [`trade_sync.py`](https://github.com/Chukie99/xau-bot/blob/c49e1ef833e8c46c73e8382cf221e80f764f3932/brain/trade_sync.py), blob `b5f591ec0d5f2845f3d38a88ec13d63bceb04b00`

Confirmed observations:

1. **Local Ollama without a key does not work through the shown default path.** The source comment says an Ollama-compatible endpoint can run without a key, but `analyze_xau()` returns SKIP immediately when `LLM_API_KEY` is empty, before constructing the client or calling the configured `LLM_BASE_URL`. A non-empty placeholder key would be needed to get past that guard. The prompt itself hardcodes XAUUSD, fixed 0.01 lot, EMA trend-alignment rules, ATR stop/target rules and one-position assumptions. This is not a general discretionary decision contract.

2. **Unknown news is recorded but does not block.** `risk_check()` treats a `NEWS UNKNOWN` result as a note, returns pass, and sends that note to the model. Event-sensitive entries are therefore still possible with an unreadable/unknown calendar. This is fail-open, even though the uncertainty is disclosed to the LLM.

3. **Missing risk-state files produce permissive fallback values.** If `trade_result.json` cannot be read, daily loss and trade count remain zero; balance defaults to 1000 and equity estimation falls back to 1000. The risk check can therefore proceed with synthetic state instead of failing closed when its account-risk input is unavailable.

4. **The EA's signal deduplication is volatile and has no age test.** `g_lastTimestamp` is in memory; the EA records the timestamp before handling the signal. It does not enforce an independent maximum signal age. After an EA restart, the same still-present `signal.json` can be processed again because the in-memory timestamp is reset.

5. **OrderSend's boolean is treated as placement/fill evidence.** `PlaceOrder()` logs ORDER PLACED and increments the daily trade count when `OrderSend(req,res)` returns true, without checking `res.retcode`. MetaQuotes explicitly says a true return means the basic request checks passed, not necessarily that the trade completed; inspect retcode and reconcile subsequent trade events. See [OrderSend](https://www.mql5.com/en/docs/trading/ordersend).

6. **Ownership and position count depend on a comment string.** The EA intentionally leaves magic at zero and uses a fixed comment as its ownership marker. Comments are not a sufficient durable intent-to-order-to-deal ownership chain for the account model specified in our architecture.

7. **The trade-history synchronizer contains a partial-close accounting defect.** `collect_round_turns()` treats any position group containing at least one DEAL_ENTRY_OUT as a completed round turn, even if part of the position remains open. `memory_manager.add_trade()` then permanently drops later records with the same `position_id`. A first partial close can therefore be recorded as if the position were complete, and the later final close will not update it. The collector also only classifies DEAL_ENTRY_IN and DEAL_ENTRY_OUT; other entry semantics need explicit handling before it could be used as a reference implementation.

8. **One pattern is worth studying, not copying.** Grouping deal history by stable position identifier and summing realised profit, swap and commission across closing deals is directionally useful. It must be combined with an actual zero-volume/closed-position check, all relevant deal-entry types, restart-safe incremental cursors and an updateable position lifecycle record. The JSON memory writer uses temporary-file replacement but does not perform the same flush/fsync durability sequence as the other bridge.

**Verdict:** RESEARCH ONLY. No code reuse because no licence was found and the signal, news, risk-state and execution paths conflict with our fail-closed, position-scoped architecture.

### 8.4 TradingAgents — keep the small schema/provider ideas, reject the graph

Pinned sources:

- [Canonical upstream `schemas.py`](https://github.com/TauricResearch/TradingAgents/blob/9fa1196fffbcfd9de5146d2dd2869df84ab99838/tradingagents/agents/schemas.py), blob `be561f2c467ab2e414f8b2c9bf206fbb2653efbc`
- [Canonical `trader.py`](https://github.com/TauricResearch/TradingAgents/blob/9fa1196fffbcfd9de5146d2dd2869df84ab99838/tradingagents/agents/trader/trader.py), blob `8993095ec368e548d1aeb1014ebb0020a009904f`
- [Canonical `structured.py`](https://github.com/TauricResearch/TradingAgents/blob/9fa1196fffbcfd9de5146d2dd2869df84ab99838/tradingagents/agents/structured.py), blob `8992e535167be65451cc39ec04a58fc19cf6bdda`
- [Canonical `model_catalog.py`](https://github.com/TauricResearch/TradingAgents/blob/9fa1196fffbcfd9de5146d2dd2869df84ab99838/tradingagents/llm_clients/model_catalog.py), blob `52bceb86e5f55424185c4e90e4de7aa3b3de7d1c`
- [07 copy's Qwen Modelfile](https://github.com/07anishu12/TradingAgent/blob/9b514b4e06e3d9305bb66ae7b528c5621757fd84/examples/ollama/Qwen3.Modelfile), blob `d5f797a89ec2c6d19673fb91c00376b0872bba21`
- [07 copy's `pyproject.toml`](https://github.com/07anishu12/TradingAgent/blob/9b514b4e06e3d9305bb66ae7b528c5621757fd84/pyproject.toml), blob `231aae65208fd8da784830e0587b9d58ae899d22`

The 07anishu12 repository is a separate repository, not the canonical TauricResearch upstream. Its own pinned revision has its own Apache-2.0 licence. Its Qwen Modelfile uses `qwen3:4b-instruct` with `num_ctx 32768`, `num_predict 1536`, temperature 0.7, top-p 0.8 and top-k 20. This is a historical configuration example only; it is not evidence that those settings are optimal for our market packet or current laptop latency.

Canonical upstream findings:

1. The Trader's `TraderProposal` schema has only BUY, HOLD and SELL, plus reasoning, optional entry price, optional stop loss and free-text `position_sizing`. It has no immutable snapshot identity, dependency versions, expiry, opaque position reference, per-position management scope, target-remaining fraction or executable intent. It is not a substitute for either Jolla contract.
2. The Trader does not make a decision from one raw market-state snapshot alone. Its prompt consumes a Research Manager investment plan, analyst reports, instrument context and optionally a technical market report. The broader graph is a multi-role financial research workflow. That direction is useful for research, but it is not our one account-scoped AI decision authority.
3. `structured.py` uses Pydantic structured output where supported, but deliberately falls back to plain free-text generation when schema binding or invocation fails. For Jolla, a free-text fallback must be treated as a rejected decision, never as an executable proposal. The outer validation boundary must fail closed.
4. The canonical provider/client code supports Ollama and generic OpenAI-compatible endpoints, including custom model IDs. This makes it a useful reference for a small provider adapter if the Qwen benchmark proves we need one. It does not justify importing the full framework.
5. The pinned `pyproject.toml` for the 07 copy includes a broad set of LangChain provider packages, LangGraph, pandas, Backtrader, yfinance, Redis and other dependencies. The full application is materially larger than the Pydantic schema/provider ideas we may study.

**Verdict:** RESEARCH ONLY. Study the small structured-schema and provider abstraction patterns. Do not import the graph, debate roles, free-text fallback path or portfolio manager. Build Jolla's two contracts independently and validate strictly.

### 8.5 dizengoff/releat — numeric RL reference; do not adopt its MT5 control plane

Pinned sources:

- [MIT licence](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/LICENSE), blob `1d97de9e4db4a8579b2d0b42a44a216b5bce6a02`
- [RL model](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/agents/t00001/agent_model.py), blob `262d58fe28c8570c57fa5d25136d814652118166`
- [Feature configuration](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/agents/t00001/feature_config.py), blob `a15c5cc33d318077986d86361b390b9b4ae19d04`
- [MT5 connector](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/releat/connectors/mt5.py), blob `335eea0a8db2b24532a1b894f51324b9b0ab31b9`
- [Flask MT5 API](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/apis/mt5.py), blob `d32c5523163d47742d30bd4373cdffaf136be220`
- [Trader loop](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/releat/trader/trader.py), blob `a3cb0a70bae4fa773b5ac428b91e4943c1c363d7`
- [Dependency manifest](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/pyproject.toml), blob `f80248272ddfe01c9015800473bbf8b3a3ecf3a0`
- [Dockerfile](https://github.com/dizengoff/releat/blob/1ce89febaeb897a65bb3516b297f455fd73a7cb5/infrastructure/releat/Dockerfile), blob `bedc0150e5b274a6b6c3a7409b8d59597c4084bb`

Confirmed observations:

1. `AgentModel` is a Ray RLlib TensorFlow actor-critic model, not an LLM. The selected example is EURUSD-focused and uses numeric tick/price/spread features. It is a possible future numeric-model research lead, not the primary AI trader.
2. The feature config in this revision defines rolling 30-second and 5-minute feature groups. The agent config separately uses a 10-second trade timeframe. These are implementation-specific sampling choices, not validated universal settings.
3. The documented deployment is heavyweight: Python 3.10.10, TensorFlow 2.13, Ray 2.5, Aerospike, Redis, Docker, Ubuntu 20.04 and Wine/MT5. It conflicts with the first milestone's small, local-first footprint and would compete for the laptop's limited CPU/RAM/storage.
4. **The close-position identifier appears to be passed in the wrong field.** `get_positions()` drops the `ticket` column but retains `identifier`. `close_position()` then puts that identifier into the request's `position` field. MetaQuotes documents the Python `order_send` request's `position` as the position ticket, while `POSITION_IDENTIFIER` is a distinct stable lifecycle reference. This must not be copied; the bridge must resolve the current ticket from the stable identifier. See [Python order_send request fields](https://www.mql5.com/en/docs/python_metatrader5/mt5ordersend_py) and [position properties](https://www.mql5.com/en/docs/constants/tradingconstants/positionproperties).
5. **Retry logic is not safe for an external trade boundary.** Both open and close retry loops repeat whenever the retcode is not 10009. The MQL5 return-code table distinguishes PLACED (10008), DONE (10009) and DONE_PARTIAL (10010), as well as timeout and other results. Repeating all non-DONE outcomes can duplicate a request that was already accepted/placed or partially completed. Unknown/placed/partial cases need reconciliation before a retry. See [trade-server return codes](https://www.mql5.com/en/docs/constants/errorswarnings/enum_trade_return_codes).
6. **The HTTP trade API has no visible authentication in the inspected source.** Flask binds to `0.0.0.0` and exposes `/open` and `/close` routes that forward request JSON into the MT5 connector. Unless an external network boundary is guaranteed and verified, this exposes a trading control surface to other reachable hosts. Do not reuse this API as-is.
7. The README's clone instruction points to `releat215/releat`, while the inspected repository path is `dizengoff/releat`. Resolve repository ownership/canonical identity before treating the two URLs as interchangeable.

**Verdict:** RESEARCH ONLY. MIT permits reuse subject to its notice condition, but the current implementation is not a safe bridge and the full stack is excessive. Retain only the idea that separately trained numerical models might later be evaluated if they add measurable value.

### 8.6 EA31337 — GPL framework, submodule provenance matters

Pinned source: [`src/EA31337.mq5`](https://github.com/EA31337/EA31337/blob/9b9bd38c4e49dd6916f4fe3936e50e97fca7a692/src/EA31337.mq5), blob `f8e80398b472ca84dbb799ff677ad63ba91b1123`.

The main file initializes strategies via `InitStrategies()` and delegates tick handling to `ea.OnTick(...)`. This is a conventional multi-strategy framework, not an AI-originated discretionary decision contract.

The root licence is GPL-3.0. Its submodules are separately pinned and licensed; the indicators submodule had no licence file found at the referenced gitlink. The root licence does not remove the need to inspect submodule terms. No particular isolated utility has been identified as worth that compatibility burden.

**Verdict:** RESEARCH ONLY. Do not adopt the framework. If a later concrete utility is considered, inspect that exact submodule commit, file headers, dependencies and licence before any extraction.

### 8.7 What survives this audit for Jolla

These are design ideas only; none is currently approved third-party code:

| Source idea | Assessment against current architecture |
|---|---|
| Atomic temporary-file publication (`fsync` + replace) from Claudiodong | Useful for publishing non-authoritative snapshots across a process boundary; it does not replace SQLite intent/reservation transactions or broker reconciliation |
| Deal grouping by stable position identifier from xau-bot | Useful for research aggregation, but must handle partial-open lifecycles, every deal-entry type, and only finalize a trade when the broker confirms the position is closed |
| Pydantic schema definitions and provider adapters from TradingAgents | Potential small reference for schema validation and local Ollama client setup; Jolla still needs separate entry/management contracts and fail-closed response handling |
| Numeric tick feature engineering / RL experiments from ReLeAT | Future research only after dataset completeness and a baseline exist; not the discretionary decision authority |
| EA31337 strategy/indicator components | No concrete extraction need; GPL/submodule burden and existing V29 audit take priority |

Explicitly reject these patterns:

- Checking a duplicate batch after executing its rows.
- Symbol-only close/modify operations for a position-scoped system.
- Treating PLACED as FILLED or a successful request boolean as a completed deal.
- In-memory-only sequence/timestamp deduplication for broker commands.
- Unknown event/news state that still permits an event-sensitive entry.
- Synthetic account-risk defaults when the risk-state input cannot be read.
- Retrying every non-DONE retcode without reconciling the order/deal/position state.
- Passing a stable position identifier into an API field that requires the current position ticket.
- An unauthenticated HTTP API that exposes order/close operations.
- Importing a multi-agent research graph or an RL trading stack without a measured requirement.

### 8.8 Audit boundary and next research queue

This review is source inspection, not a security certification, runtime validation, profitability study or legal opinion. No dependencies were installed and no trading code was executed. The first two candidates have no root licence at the inspected commits, so their code remains off-limits for copying absent permission. For permissively licensed candidates, dependency and model/data licences still require separate review before adoption.

Next source work should focus on a specific proven gap rather than accumulating repositories. The highest-value follow-up is to inspect a minimal local MT5 bridge/API implementation and its restart/idempotency tests against Jolla's coordinator contract. FinRL remains an unreviewed lead, not an approved dependency. The V29 forensic audit is a separate read-only workstream and was not touched by this review.


## 9. Gold-first candidate audit — XAUUSD

**Scope correction (2026-11-14):** current market research is focused on **gold / XAUUSD**, not EURUSD. The earlier EURUSD and generic-FX repositories remain useful only for instrument-independent bridge and execution lessons. Their strategies, pip conventions, thresholds and performance claims are not evidence for XAUUSD. The first demo instrument must use the exact broker symbol and verified contract specifications (for example, a broker may expose `XAUUSD`, `XAUUSDc`, `XAUUSDm` or another suffix); never assume that the display name alone establishes contract economics.

This section records new gold-specific candidates at pinned revisions. The review is still source inspection only: no code was installed or run, no demo account was connected and no performance claim was independently reproduced.

### 9.1 Gold candidate register

| Repository | Pinned revision | Licence evidence at that revision | Fit for Jolla |
|---|---|---|---|
| [GifariKemal/xaubot-ai](https://github.com/GifariKemal/xaubot-ai/commit/10301c8665443d2b83569840df65de49b6890cbe) | `10301c8665443d2b83569840df65de49b6890cbe` | MIT root `LICENSE` present | Gold-specific SMC/features/backtest research only; not the AI decision architecture |
| [andyluu98/midas-agent](https://github.com/andyluu98/midas-agent/commit/289ac184bee091ce7e80fbb89aeaaf856b21f2cd) | `289ac184bee091ce7e80fbb89aeaaf856b21f2cd` | Apache-2.0 root `LICENSE` present. Its README incorrectly labels the upstream licence MIT | Gold research/report workflow reference only; multiple hard gates and context wiring defects |
| [MSam-data/XAUUSD-SMC-AI-Agent](https://github.com/MSam-data/XAUUSD-SMC-AI-Agent/commit/6ca2f0557539a4968e3e9af8ecff7984d2ad638f) | `6ca2f0557539a4968e3e9af8ecff7984d2ad638f` | No root `LICENSE` found; GitHub reports no detected licence | Do not copy; deterministic M5 order-block signal with an LLM approval step and aggressive fixed risk |
| [triqbit/mt5-ai-xauusd-trader](https://github.com/triqbit/mt5-ai-xauusd-trader/commit/133921f35fc6970ae05e82ce116e431ade4c9b6b) | `133921f35fc6970ae05e82ce116e431ade4c9b6b` | No root `LICENSE` found and GitHub reports no detected licence, despite MIT declarations in project metadata/docs | No reuse; large conventional ML/DRL platform and no LLM-led discretionary decision contract |
| [MT5-Automation-Labs/mt5-xauusd-bot](https://github.com/MT5-Automation-Labs/mt5-xauusd-bot/commit/93a9dacf7fd6c976b22dbf7f3785729cc9817de6) | `93a9dacf7fd6c976b22dbf7f3785729cc9817de6` | No root `LICENSE` found; GitHub reports no detected licence | Low-priority reference only; fixed EMA, MACD, RSI, momentum and scalping strategies |

A repository description, README badge, `pyproject.toml` licence field or source-file copyright comment is not a substitute for a licence grant. The triqbit repository says MIT in its project metadata and code/docs, but its inspected tree has no root licence file and GitHub detects none; its source is not approved for copying. The MSam and MT5-Automation-Labs repositories likewise remain off-limits for reuse unless a licence or written permission is established.

### 9.2 GifariKemal/xaubot-ai — strong gold feature research, wrong product architecture

Pinned files:

- [`README.md`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/README.md), blob `78451a3e3ab0a6145b37f3dbe85a23964fc03a85`
- [MIT `LICENSE`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/LICENSE), blob `b84941509624ca142baa704c75332184ec227ac3`
- [`src/config.py`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/src/config.py), blob `a428d1a7931897351adcf36ae6395e9bb357ce37`
- [`src/risk_engine.py`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/src/risk_engine.py), blob `fde88d17ed7fa62637be598a955cdb937b1aa6d1`
- [`src/mt5_connector.py`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/src/mt5_connector.py), blob `773e6efbcafc12a0ecb507dbc7ca4c658f4035fd`
- [`src/ml_model.py`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/src/ml_model.py), blob `461cbf5cbabf0bff808bfeff2f1026f211f9e642`
- [`src/auto_trainer.py`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/src/auto_trainer.py), blob `e2eb4acf66ddd981651187cfe40e685e5a594fcf`
- [`main_live.py`](https://github.com/GifariKemal/xaubot-ai/blob/10301c8665443d2b83569840df65de49b6890cbe/main_live.py), blob `4edc1949c28b4fd80c14d8745ea6e350c986916e`

The repository is explicitly XAUUSD/M15-oriented and combines XGBoost, Smart Money Concepts, an HMM regime detector and a large deterministic filter/risk stack. It is useful to study gold-specific feature engineering and its collection of backtest experiments. It is **not** an LLM discretionary trader: the actual live orchestrator selects `TradingModelV2`, computes SMC and regime data, and produces a conventional BUY/SELL/HOLD prediction.

Important incompatibilities and source defects:

1. **Pyramiding is active in the live position-check path.** `main_live.py` calls `_check_pyramid_opportunity()` when positions are open. The method can submit a second same-direction trade at the same lot size after a profit threshold and indicator agreement. This directly conflicts with Jolla V1's no-addition rule and one AI-managed exposure per symbol.

2. **Broker-side stop protection can be deliberately removed after rejection.** `_execute_trade_safe()` retries an order rejected with retcode 10016 by submitting it again with `sl=0`, relying on software-managed stop logic. Jolla's demo execution gate requires verified broker-side protection; this fallback is unacceptable.

3. **The order retry path does not classify all broker outcomes.** `send_order()` treats 10009 (DONE) as success and a small set of invalid requests as non-retryable. Other results flow into a generic retry branch. In particular, PLACED (10008), DONE_PARTIAL (10010) and TIMEOUT (10012) are not given explicit reconciliation states there. With IOC filling enabled, a partial fill or ambiguous request must not be blindly repeated. The close path also retries non-DONE results without reconciling the live remaining volume before the next request. Compare the code with [MQL5 trade-server return codes](https://www.mql5.com/en/docs/constants/errorswarnings/enum_trade_return_codes) and [Python `order_send`](https://www.mql5.com/en/docs/python_metatrader5/mt5ordersend_py).

4. **Gold contract economics are hard-coded.** Both the config sizing helper and risk engine assume a fixed XAU pip size/value instead of resolving the broker's contract size, tick size, tick value, profit currency and account currency. The code floors risk sizing to the broker minimum lot after calculation; this can turn a calculated size below the minimum (including a zero/negative Kelly budget) into a minimum-lot trade instead of rejecting it. The subsequent risk calculation can therefore exceed the intended cap. Jolla must size through broker-specific calculations using the verified symbol specification and stop geometry, then reject unrepresentable risk.

5. **Risk parameters and README claims disagree.** The inspected config defaults include 1.5% per trade, 3% daily loss and three concurrent positions. The README describes a different set of limits. Neither is an approved risk policy for Jolla.

6. **Automatic model replacement is built into the live process.** The orchestrator periodically retrains on recent bars, writes new model artifacts and reloads the models into the running bot, with an AUC-based rollback check. This is not the separated, versioned, offline model-release process required by Jolla. No frozen holdout or experiment registry equivalent to Jolla's benchmark was established in this review.

7. **News is not actually part of the inspected live pipeline.** `main_live.py` leaves `news_agent` disabled. The README's wider feature list must not be read as evidence that the running entry decision consumes a point-in-time macro/news snapshot.

8. **Performance claims are not accepted.** The README publishes a backtest summary, including 654 trades and a 2.64 profit factor, but this source review did not reproduce the data, execution-cost assumptions, chronological split or test protocol. Those headline figures are not evidence of an edge and are not imported into Jolla's benchmark.

**Verdict:** RESEARCH ONLY. MIT allows reuse subject to notice retention, but no component is selected. Retain the ideas of gold-specific feature engineering, regime labels and test-case inspiration only. Do not adopt the live strategy, pyramiding, auto-retraining path, risk defaults or execution connector.

### 9.3 andyluu98/midas-agent — closest gold-oriented LLM research, but not an executable Jolla design

Pinned files:

- [`README.md`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/README.md), blob `2ac47116af27e1a6ca0a68e641f4357e59380d53`
- [Root `LICENSE`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/LICENSE), blob `261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64`
- [`ultimate_gold_hunter.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/ultimate_gold_hunter.py), blob `bf54c838fa2cd6b200dd1dd71b2d39722f1236f2`
- [`super_watcher.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/super_watcher.py), blob `6cd1e236526e739b8f7b101517fd946cf5601b39`
- [`mt5_provider.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/tradingagents/dataflows/mt5_provider.py), blob `62deb750ede287769a224b6c968d695f16a59cf5`
- [`kronos_provider.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/tradingagents/dataflows/kronos_provider.py), blob `fd59aecc83022a47a44ab36b5842e9241e224fc8`
- [`position_sizer.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/tradingagents/dataflows/position_sizer.py), blob `2321b82e16e65084319828cb6a05984bad83f918`
- [`brief_renderer.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/tradingagents/dataflows/brief_renderer.py), blob `904bae94295fcdaef7dfadcc37c16bba291a0c26`
- [`schemas.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/tradingagents/agents/schemas.py), blob `55f0e3cfb12bc49e055ee508fce829fc81566b7b`
- [`structured.py`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/tradingagents/agents/utils/structured.py), blob `400e1a82b7cde4cf2d331c70d8914c05f2071fa8`
- [`pyproject.toml`](https://github.com/andyluu98/midas-agent/blob/289ac184bee091ce7e80fbb89aeaaf856b21f2cd/pyproject.toml), blob `3fd941a885573f96552c5e859fc70024145350d8`

Licence correction: the README says the project is a fork of TradingAgents under the MIT licence, but the pinned root `LICENSE` is Apache-2.0 (the same licence text as the pinned canonical upstream inspected in §8.4). Use the actual root licence, not the README's incorrect label, when evaluating any future reuse. Third-party dependencies, Kronos code/weights and data feeds have their own terms and still need separate review.

The gold hunter is a **human-reviewed research and decision-support script**, not an MT5 auto-executor. The README says to visually confirm and not place orders directly from its output. A search of the pinned repository for `mt5.order_send(`, `TRADE_ACTION_DEAL` and `order_send(` returned no matches. This is useful for studying a gold market-research report, not for copying an execution engine.

Confirmed issues:

1. **The advertised market context does not reach the council.** `ultimate_gold_hunter.py` fetches the live Exness MT5 price, balance, Kronos forecasts and TradingView report, and constructs a detailed `context_msg` containing these facts. It then calls `ta.propagate(ticker, trade_date)` without passing `context_msg`. The custom MT5/Kronos/TradingView context is therefore not supplied to the TradingAgents graph through that call. The graph's configured data vendors remain primarily yfinance/Alpha Vantage. The printed report can look grounded in the broker snapshot while the council itself did not consume it.

2. **The deterministic pipeline pre-selects the direction before the LLM.** The script returns before calling the council when Kronos M15 is neutral. The separate `super_watcher.py` only calls the gold hunter when its TradingView technical score reaches a threshold and Kronos consensus matches its direction. This is a signal-gated analyst, not an AI that independently decides whether any opportunity exists. It conflicts with Jolla's rule that a deterministic strategy must not be the only source of a trade thesis.

3. **The displayed lot direction is sourced from Kronos, not the council decision.** `brief_renderer._render_lot()` calls `calculate_position()` using `kronos.direction` and the Kronos M15 range. It does not first verify that the Portfolio Manager's final decision is BUY, SELL or HOLD in the same direction. The report can therefore show a sized direction even when the council's own final decision differs. The sizing/report layer must be subordinate to the actual approved AI proposal, never a competing decision-maker.

4. **The sizing assumptions are broker/account-specific and hard-coded.** `position_sizer.py` assumes an Exness Cent account, fixed Cent-to-standard conversion, fixed XAU pip convention and fixed USD-per-pip values. It does not derive the actual broker contract and account-currency economics from the connected symbol. This is unsuitable as a reusable sizing component. A pip convention chosen for chart discussion is not a broker risk calculation.

5. **Account identity checking is weak.** The gold hunter identifies a real account by checking whether the server-name string contains `"real"`; it does not bind the decision to exact server/login plus `ACCOUNT_TRADE_MODE` and `ACCOUNT_MARGIN_MODE`. The MT5 data helper initialises the terminal and returns a balance snapshot but does not provide Jolla's required immutable account binding or position ownership/reconciliation contract.

6. **The model contract and fallback do not match Jolla.** The inherited Trader schema remains BUY/HOLD/SELL with optional numeric entry/stop and free-text position sizing. It has no snapshot ID, dependency versions, expiry, opaque account/position references or separate position-management contract. Its structured helper falls back to free text on structured-output failure; Jolla must reject such output rather than treating it as a proposal.

7. **The workflow is paid and multi-agent.** The README describes an eight-agent council using DeepSeek APIs at an estimated per-session cost, plus external data services and a Kronos model. This conflicts with the current local-first, single-account AI decision-maker and zero-cost-first constraints. Its report organization and market-evidence checklist may be studied; its full council should not be adopted.

**Verdict:** RESEARCH ONLY. This is the most directly relevant gold-oriented LLM research reference in this batch, but the current implementation does not establish that the council reasons over the advertised MT5/Kronos/TradingView packet, and its sizing/report direction is not bound to the council's final action. Study the gold research brief and source-selection ideas only. Do not import its graph, prompts, gates, lot calculations or external-provider stack.

### 9.4 MSam-data/XAUUSD-SMC-AI-Agent — LLM as an approval filter, not the trader

Pinned sources:

- [`README.md`](https://github.com/MSam-data/XAUUSD-SMC-AI-Agent/blob/6ca2f0557539a4968e3e9af8ecff7984d2ad638f/README.md), blob `926cf42f87c850170da9de9190f1f0105b330c16`
- [`XAUUSD_ai_m5_strategy_agent.py`](https://github.com/MSam-data/XAUUSD-SMC-AI-Agent/blob/6ca2f0557539a4968e3e9af8ecff7984d2ad638f/XAUUSD_ai_m5_strategy_agent.py), blob `b1993e4e469f9a532e7fcc0a19d45017c31e656c`

The source tails a third-party MQL5 Market indicator's log for a pre-generated M5 Order Block signal, applies an M15 EMA50 trend filter and M5 candle-body filter, and only then asks Gemini to return EXECUTE/REJECT plus SL/TP. The direction and candidate opportunity are already chosen by the deterministic indicator. This is precisely the architecture Jolla rejected: an LLM used as a final approval gate rather than the primary discretionary decision-maker.

Additional concerns:

- `RISK_PERCENT = 5.0` is hardcoded.
- Lot sizing uses a simplified `risk_amt / (sl_dist * 100)` formula, then clamps to symbol minimum and a hard maximum of 10 lots. It does not establish actual tick-value, contract-size, account-currency or margin economics.
- The dependency on an external MQL5 Market indicator introduces a proprietary paid component that is not covered by this repository's files.
- The loop tails a log file as its signal source; it does not create an immutable multi-source snapshot or a durable account-scoped decision record.
- `OrderSend` success is accepted only when retcode is 10009, but the code has no durable intent/receipt reconciliation, duplicate protection across restart, stable position-management contract or partial-fill state machine.
- No root licence was found. Do not copy this code.

**Verdict:** RESEARCH ONLY / NO CODE REUSE. It is a concrete gold-specific example of the deterministic-signal-plus-LLM-approval design that Jolla must avoid.

### 9.5 Remaining gold candidates — screening disposition

- **triqbit/mt5-ai-xauusd-trader:** The inspected project is a large XAUUSD ML/DRL/ensemble platform rather than an LLM discretionary trader. Its `pyproject.toml` declares Python `>=3.11,<3.12`, and a broad CPU PyTorch, Stable-Baselines3, Gymnasium, scientific and service stack. No root licence file was found at the pinned commit despite MIT declarations in metadata/docs. Do not install, copy or treat its headline benchmark targets as evidence.
- **MT5-Automation-Labs/mt5-xauusd-bot:** The pinned tree is a multi-strategy indicator/scalping bot (EMA crossover, Bollinger, MACD, RSI divergence, momentum breakout and HFT-style EMA) with no root licence file found. It is not an AI-led discretionary system and offers no demonstrated gap over our own research.
 
### 9.6 Gold-first conclusion

The gold-specific audit does **not** identify a ready-made system to adopt:

- `XAUBot AI` is the best source in this group for studying XAUUSD feature engineering, regime labels and backtest organization, but its actual decision-maker is conventional ML/SMC and its live safety model conflicts with our no-pyramiding, broker-protection and offline-release requirements.
- `Midas Agent` is the closest gold-oriented LLM analysis workflow, but its advertised MT5/Kronos/TradingView context is not passed into the council, it pre-gates direction and computes the displayed lot from Kronos rather than the council's final decision. Its execution scope is intentionally human-reviewed, not broker automation.
- `MSam-data` demonstrates the exact LLM-as-signal-approver design we do not want.

No gold candidate is approved for code reuse. The best next step is not to add another indicator strategy. It is to define and benchmark the XAUUSD market-evidence packet against the current two AI contracts, using the broker's actual XAUUSD symbol, tick/contract specification, server time and point-in-time event/news evidence. Deterministic gold-specific indicators may be exposed as labelled measurements; they must not veto every thesis that does not match their preset direction.
