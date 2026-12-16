# Jolla AI Trading System — Architecture Short

**Status:** Target architecture retained. The current HFM LIVE-only XAUUSD foundation status and next gates are summarized in Sections 20–93. The only authorized real market-data input is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No other instrument or environment dataset is authorized, including any 247-labelled instrument; synthetic fixtures are software tests only. Older references are historical audit context, not approval. The 271-object LIVE raw archive and ten published LIVE snapshots passed integrity/catalogue verification; all 271 header fingerprints were repaired and independently recomputed. The exact closed eight-file HFM LIVE fixture passed a read-only audit with 183,273 source rows and 183,272 eligible benchmark rows. On earlier baseline commit `e1c113ce0a6ba34669bb25925b93f605e4864ea9`, the pinned host passed 264/264 research tests in 20.931 seconds using DuckDB 2.0.0. Native DuckDB CSV ordinality is NO-GO as source identity; Python strict logical-record parsing remains authoritative, and full gzip EOF/CRC, decompressed-size and SHA-256 verification remain mandatory. Pinned-host synthetic cost results are recorded in Section 21. The reviewed tick-writer design is recorded in Section 23. The typed XAUUSD schema/converter, verified archive descriptor, transactional callback contract and streaming archive writer passed the complete 303-test research unit suite on implementation commit `c606e26fe18e15d6890719dc879581ca26e69372` in 13.134 seconds on the pinned host (2026-11-18). Persistent-process crash/restart, lost-commit-ack replay, writer-lock and clean restart/reconciliation are accepted at their tested scope. Optional writer metrics passed pinned-host validation at `4ef890d` (12/12 focused; 321/321 full suite). The manifest-bound P1 profiler passed its focused tests and synthetic gate; its real-source three-repetition HFM LIVE XAUUSD baseline completed with exact profiled-database export/import and independent rebuild equivalence. The result is NOT_YET_SLO_ACCEPTED; a cadence-derived throughput SLO and separate confirmatory run remain open. A four-run STOPPED XAUUSD ingestion now exists as an isolated schema-v2 scratch profile (426 source admissions; 289,101 ticks); it is not canonical or a production store. Future Qwen shadow evaluation and execution authorization remain separately gated. The persistent-file subprocess crash harness passed (305/305 full suite). The Linux writer-lock implementation and persistent process-restart matrix passed pinned-host validation at their tested scope. The collector cadence-audit implementation passed 22/22 focused tests and 349/349 full research tests at branch HEAD `4d06101`; the first archive audit found one RUNNING_PARTIAL run and one blocked malformed-events run. No numeric cadence/recovery SLO is accepted. Collector v1.06 was compiled and observed active on HFM LIVE; the current run remains RUNNING and is not yet finalized or archived-cadence-audited. Independent boundary-diagnostic runtime validation remains open. The pure analysis module passed 23/23 focused tests and the full research suite passed 372/372 at branch HEAD 3c41492. The synthetic scale profiler is committed with eight focused tests. The post-repair 10k/100k profiles completed for all seven functions with stable three-repeat digests; the highest 100k process peak was 163,992 KiB (bar integrity). The 381-test full-suite run passed assertions but tracemalloc exposed one additional test connection leak, fixed at a3c852d; the final warning-visible rerun passed 49/49 archive tests and 381/381 complete research tests in 22.747 seconds, with no ResourceWarnings (§46).
**Version:** 0.9  
**Last updated:** 2026-12-16  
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

Broker orders, deals and positions are authoritative for execution reality. Record NO_NEW_EXPOSURE, rejected, expired, superseded and missing-data outcomes. Keep the future decision/risk/execution ledger in SQLite. For the current XAUUSD research path, immutable CSV/JSON bytes are raw evidence, SQLite `index.sqlite3` is only the archive catalogue, one DuckDB `research.duckdb` is the selected normalized analytical store (not yet implemented), and Parquet is an on-demand frozen-dataset export rather than a permanent mirror. DuckDB has no broker-command authority. No vector database or online self-modification in V1.

## Legacy facts and cautions

- Legacy workspace: ~/Projects/GROK/V20(29)/V20
- Main artifact: V20.mq5; the V29 label is a project tracking label, not the MQL5 filename.
- Captured V29 main-source SHA-256: 38cfa8d9e7964f038e6779705ea4bdd7a8b194336d37be858082e4339bfb5e21
- Installed source matched this main file and most includes; installed Core/V20Constants.mqh intentionally differed in session defaults (00–24 instead of 07–18) for the demo run. Preserve this as a recorded environment override, not an assumed source defect.
- Journal files contain mixed schemas/build provenance. Exploratory totals are not a validated V29 performance baseline.

## Read before any implementation task

Read PRD.md, architecture.md and this file. Challenge assumptions against source and data. Do not modify V29 in place, do not assume an old module is correct because it exists, and do not begin implementation before Gate 0, architecture decisions and the applicable authorization stage are satisfied.



### Current XAUUSD research storage (DuckDB host benchmark reviewed; implementation pending)

- Active research tuple: HFM LIVE / HFMarketsKE-Live2 / exact symbol XAUUSD. No other instrument or environment dataset is eligible for this research workstream.
- Preserve the immutable source CSV/JSON archive. SQLite `index.sqlite3` remains the raw-archive catalogue only. The selected normalized analytical store is one persistent local DuckDB `research.duckdb`; Parquet is exported only for frozen datasets. The separate future account decision/risk/execution ledger remains SQLite.
- The normalizer and normalized DuckDB store are not implemented yet. Read only immutable archived bytes; preserve source hash/path/row lineage, broker-server time semantics, and append-only checkpoint/replay safety. DuckDB MVP access is one writer process, two threads initially, 4 GiB memory cap.
- Host fixture: eight closed LIVE XAUUSD chunks, 183,273 physical rows; sequence 183,273 is excluded because its batch crosses the hourly boundary. Benchmark prefix is exactly 183,272 rows, sequences 1–183,272. All eight source hashes remained unchanged during schema audit.
- The three-path host benchmark completed on 2026-11-16: median durable ingestion was 3.838 s for SQLite executemany, 4.644 s for DuckDB Appender and 0.887 s for DuckDB native CSV. Final database size was 67.54 MiB for SQLite and 6.26 MiB for either DuckDB path. All three stores passed full ordered row/provenance equivalence and independent Python query references on three rotated repetitions.
- DuckDB analytical aggregates and time windows were substantially faster, but point lookups were roughly 90–260× slower than SQLite; DuckDB EXPLAIN showed sequential scans despite the compound unique index. The benchmark supports DuckDB for the normalized analytical store on this fixture, with native CSV as the initial bulk-ingest candidate. It does not validate a production normalizer, multi-run growth, cold-cache performance or the append/replay protocol. The prior one-shot comparator abort remains unexplained; the replacement harness passed.

## 12. Gold-first research data path

Historical broker-inventory note only, not a product allowlist or data source: the original audit considered multiple candidate symbols and found different point-in-time margin results and unsynchronized quotes. Those candidates were not accepted. The only approved research input is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD.

A research-only MQL5 EA polls CopyTicks on a 500 ms OnTimer cycle and collects completed/forming M1/M5/M15/H1/H4 bars. It must not rely on OnTick for lossless events, deduplicate by timestamp alone, silently accept maximum-sized batches or apply one server-to-UTC offset to historical records. The EA only observes symbols already selected in Market Watch. TimeCurrent (last quote time) and TimeTradeServer (calculated server-clock estimate) remain separate; UTC conversion is provisional until clock provenance is sufficient. It writes immutable per-run UTF-8 CSV files to unique Common Files paths, each with its schema header row; a local Python ingestor validates, hashes, compresses and indexes them. Missing headers or malformed columns are data-quality failures, not an invitation to infer a schema from the first data row. No order/position API, account credentials, balances or positions are exported. Terminal trade permission remains untouched.

The collector v1.05 raw contract appends per-row tick boundary/copy-error/batch-cap metadata, emits one `tick_poll_metrics.csv` row for every CopyTicks call, links batch-specific events by run/batch/interval, retries unsynchronized bar history, and makes Python validate tick sequences across all stable hourly chunks per run/symbol. v1.04 files remain readable as legacy/unclassified. The exact field contract and recovery rules are in section 3.7 of `research/xauusd-market-data-collector-and-qwen-benchmark.md`.

The versioned packet is `schemas/xauusd-market-state-v1.schema.json`. It separates exact contract identity, quote/time provenance, bars, ticks, measurements, sessions, external macro/events/news and data-quality status. The Qwen case matrix is `research/benchmarks/xauusd-challenge-set-v1.yaml`. Entry and position-management decisions are benchmarked separately with strict structured output, factual/decision/economic scorecards, multiple blinded reviewers, always-abstain and a transparent baseline, and a sealed chronological holdout.

Detailed design, evidence, failure modes, acceptance checks and the implementation boundary are in `research/xauusd-market-data-collector-and-qwen-benchmark.md`. This remains Research authorization only. It does not alter V29, authorize orders or advance the existing Shadow/Demo/Live gates.


## 13. First deliverable — Gold Research Workbench + one-symbol Qwen shadow

Preserve section 12's v1.05 collector contract, market-state input schema, challenge set and detailed Gold specification. Research/Shadow has no broker-command path.

**Repository status:** `work/xauusd-market-pipeline-20261114` retains 56 commits from main. Documentation integration and the V29 source audit are on `research/v29-source-audit-20261116`, 61 commits ahead of main and zero behind (56 implementation + 3 docs + 2 audit/import). The older `research/gold-workbench-establishment` branch remains intact and is not merged wholesale. The exporter feature branch starts from the integrated audit head.

**Legacy V29:** source-level audit is committed. The historical multi-commodity runtime error is not yet reproduced or root-caused; no legacy code change is authorized.

**Exporter contract:** separate read-only EA/chart. Production shadow is exact LIVE / HFMarketsKE-Live2 / XAUUSD; a separate explicit DEMO / HFMarketsKE-Demo2 / XAUUSD tuple is allowed only for engineering validation. LIVE and DEMO source/published directories never mix; the publisher defaults to LIVE and requires explicit DEMO selection. Company/server/account mode/symbol selection are rechecked at every timer event. XAUUSD must already be in Market Watch. No `SymbolSelect`, no trade APIs, no collector file reads/writes. A 5-second timer detects completed M15 boundaries; each snapshot requests exactly 64 synchronized completed bars plus one separate forming bar for M1/M5/M15/H1/H4. Quote age and symbol contract fingerprint are mandatory. CopyTicks is disabled by default to minimize history sync; enable a maximum 64-tick descriptive sample only after a controlled DEMO load baseline. It is never a second continuous tick collector. Total CopyRates duration/request count is recorded.

**Publication:** MQL5 writes a unique pending payload, flushes/closes it, then writes a readiness manifest. Python validates manifest, payload size, SHA-256, schema and exact identity, then publishes through same-filesystem `os.replace` from a temporary file in the final directory. Do not assume MQL5 `FileMove` is atomic. Qwen reads only final immutable snapshots. Missing session/news enrichment is explicitly unknown/degraded, never “no events.”

**Non-interference:** the exporter never touches `JollaResearch/HFM/`, active collector CSVs, collector settings or terminal permissions. Separate chart context still shares terminal/history resources. Measure CopyRates/CopyTicks duration and collector TIMER_LAG/poll changes; fail closed on partial bars, stale quote, identity mismatch or publication error.

**Current work order:** (1) repository integration complete, (2) V29 source audit complete but historical runtime cause pending, (3) implement and test this exporter/handoff, (4) implement Qwen output schema/runner, (5) pin and benchmark installed 4B Qwen, (6) begin XAUUSD-only shadow observations.


## 14. Current milestone — XAUUSD research data foundation (2026-11-16)

This is the current delivery position, not a replacement for the product destination above. The target remains the portfolio-aware AI trading system described by PRD.md and architecture.md: one account-scoped AI authority, independent entry and per-position management decisions, deterministic account supervision, one execution coordinator, replay, learning and separately gated Research/Shadow/Demo/Live stages.

### Current scope

- Active LIVE research tuple: HFM / HFMarketsKE-Live2 / exact symbol XAUUSD.
- The inspected collector v1.05 run manifest recorded `configured_symbols=XAUUSD` and `RUNNING`. The repository source default has since been narrowed to `XAUUSD` only and guarded by a static test; the full host test suite and clean MetaEditor compile remain pending. No active terminal instance was changed. Source, compiled EA and runtime configuration remain distinct evidence.
- Separate read-only snapshot exporter, own EA/chart and output namespace; completed M15 boundary capture of M1/M5/M15/H1/H4 bars plus quote.
- Closed payload + readiness manifest; Python validates identity, schema, size and SHA-256, then atomically publishes immutable snapshots.
- Historical symbol-audit references elsewhere in this document are retained as context only. They do not authorize another market-data source, engineering dataset, comparison or research input.

### Evidence captured

- MetaEditor: 0 errors, 0 warnings; EX5 installed.
- 64 Python/static source-contract tests passed.
- Ten LIVE XAUUSD snapshots (M15 opens 15:45–18:00 broker time) published and independently audited; all source/archive bytes and manifest hashes/sizes matched; nine consecutive M15 intervals had no gaps. Across the ten snapshots, 3,200 completed bars and 50 forming bars passed OHLC/field checks, all ten quotes passed consistency checks, and 370 complete overlapping M1/M5/M15 aggregation comparisons had zero OHLC mismatches.
- One 60-second coexistence sample showed collector progress and no sign of degradation in the observed records; CPU averaged 9.60% of one core, peaked at 17%, RSS about 152–154 MiB. This is not proof of zero impact or a before/after baseline.
- Data quality remains degraded: tick sample disabled, external context/session schedule absent, instrument class unknown. Not approved as unqualified AI input.
- Completed bars use naive broker-server wall time; observed server clock UTC+2, EAT UTC+3.

### Selected research-storage decision (not yet implemented)

- Keep immutable gzip CSV/JSON as raw evidence and the existing SQLite `index.sqlite3` as the archive catalogue.
- Add one persistent DuckDB `research.duckdb` for normalized analytical observations. Parquet is an on-demand export format for frozen datasets, not a second permanent copy.
- Normalize only from archived bytes. Use append-only row checkpoints, prefix verification and atomic data/checkpoint transactions. Preserve run/source hash/row-number lineage.
- Active scope is LIVE / HFMarketsKE-Live2 / XAUUSD only. The future execution/risk ledger remains separate SQLite.
- DuckDB access is single-writer-process in this MVP; serialize ingestion and queries. The host benchmark used two threads and a 4 GiB memory cap and supports them as initial settings for this fixture, subject to later scale testing.
- Pin `duckdb==2.0.0` for Python 3.11+; the host's Python 3.14.4 was verified. Reuse one persistent environment at `$HOME/.venvs/jolla-xauusd-research` across worktrees. Never reinstall per benchmark or install into system Python.
- Historical note: the earlier one-shot comparator failure remains unexplained. The replacement three-path harness independently passed full row/provenance and query equivalence on all three repetitions.

### What is still missing

1. Finish and document bounded coexistence acceptance without modifying the active collector.
2. Verify the XAUUSD-only source-default patch with the full host test suite and a clean MetaEditor compile; confirm no active runtime was changed.
3. Finalize the typed DuckDB schema and append/replay/checkpoint design for the selected normalized research store. The host benchmark is complete for the audited fixture; existing raw CSV archive/index metadata and JSON snapshot publisher are not that database.
4. Define and test raw-to-normalized lineage, broker-time semantics, append-only checkpoints, idempotency, duplicate/late-record handling, quality propagation and replay.
5. Build reproducible analytical datasets: frequency, spread, quote gaps, volatility, sessions, regimes and price action.
6. Build the strict XAUUSD entry-shadow schema/runner/journal; verify and pin the local model; benchmark grounding, decision quality and latency.
7. Continue the four-week collection coverage review; duration alone does not prove sufficiency.
8. Preserve the future replay, portfolio AI, position-management, risk supervisor, coordinator and execution gates. No broker command path is part of this milestone.

### Rules for future updates

Keep the destination, dated milestone evidence and transition roadmap together. Do not replace future requirements with progress notes; do not label planned components as implemented. Historical alternate-symbol broker evidence is retained only as audit context; it is not a product dataset, development corpus or future allowlist.


### Archive-to-normalized-store blockers (2026-11-16)

The three-path host benchmark supports DuckDB for analytical research, but the normalizer is not ready to implement against the current archive catalogue.

- The existing Python ingestor is the CSV raw archiver/cataloguer. It is not the DuckDB normalizer. The normalizer must consume only immutable, catalogued gzip archive objects.
- The catalogue stores multiple hashes for a path but does not record every observed version event or a monotonic path head. A previously seen old hash can reappear and be skipped by INSERT OR IGNORE; add source-version observations and explicit head/revision state.
- Quality events currently deduplicate by content fingerprint, collapsing identical event occurrences at different source rows. Stable occurrence identity is run + source-relative path + source record number; the immutable file hash remains provenance.
- The publisher's immutable JSON snapshots are not yet archived/catalogued with the CSV chunks. Archive and catalogue them before normalizing snapshot facts.
- Recompute versioned batch/run quality assessments from the current source-version set. Do not treat sticky historical chunk status or old issue rows as the latest truth.
- SQLite is read-only input to normalization. DuckDB owns normalized facts and checkpoints in one transaction. No cross-database atomicity is assumed.
- The existing single 60-second coexistence sample does not close the collector/exporter interference gate. The repository source default is now XAUUSD-only, but the static guard and clean MetaEditor compile still need host verification. The active terminal instance remains untouched.

Implementation remains blocked until coexistence evidence, source-default test/compile verification, archive-catalogue fixes and the full append/recovery failure contract are closed and documented.

## 15. Archive catalogue and normalized-store readiness (2026-11-17)

### Implemented and host-verified

SQLite migration 0002 is implemented and published in commits c88f74b and 1bcc355. It adds immutable source-object inventory, observed source transitions/heads, occurrence-safe quality events, versioned assessments, snapshot objects and archive-integrity findings while preserving legacy tables.

Snapshot retry integrity is fixed in commit `01585c4216987cb57dc7a065486e5a21c4ad47b4`: existing matching gzip objects are verified before idempotent success; only missing objects may be repaired from exact hash/size-matching bytes; corrupt objects are preserved and cause failure.

Assessment revision identity is fixed in commit `e05052232b5e5a584da39e90b570cc1d989a5c0e`. The source-set fingerprint includes each path's head source-object ID and monotonic observation_count; supersession orders by created_utc DESC, rowid DESC. A→B→A produces A1 → B → A2; unchanged scans remain no-ops.

Host acceptance on 2026-11-17: **41/41** focused archive-catalogue tests and **117/117** full research tests passed. The worktree was clean at the remote branch head. Non-failing ResourceWarnings from existing test fixtures/connection handling remain cleanup work. The active MT5 collector was not modified, and production `research.duckdb` remains uncreated.

### Historical limitations snapshot (2026-11-17; current status is updated in Sections 20–21)

1. **Observed source head is not accepted normalized state.** `ingest.py` records every changed relationship, including REVERSION, SHRUNK, PREFIX_CHANGED and PREFIX_UNKNOWN. `chunks.validation_status='valid'` can describe a structurally valid file whose revision is unsafe to append.
2. **Admission and catalogue verification are implemented, but the real fact loader is not.** `source_admission.py` persists quarantine, checkpoints and source epochs; `catalogue_snapshot.py` produces a verified one-path snapshot from SQLite metadata and immutable archives. They remain separate from `ingest.py` and no production fact writer is connected. The tested fact-writer callback proves transaction atomicity only with synthetic rows. See `architecture.md` §16.8.8–§16.8.9 and detailed research design §11.9–§11.10.
3. **The snapshot reconciliation tool is host-accepted; real-data coverage is not.** `snapshot_reconciliation.py` passed 34/34 focused tests, 18/18 publisher regression tests and the 206/206 full suite at `444cbf1`. It audits published JSON, catalogue rows and content-identifiable canonical gzip orphans. A read-only audit against the actual published LIVE directory and existing catalogue is still required before any whole-directory coverage claim or repair.
4. **The raw LIVE archive is still incomplete after two failed writes.** The canonical-row/retry fix passed 43 archive tests and 216 full research tests at `1c99aa1`, but the next LIVE retry found an underscored run ID parsed as a huge integer and raised SQLite `OverflowError`. Read-only audit found 119 valid gzip objects, all unregistered, and a healthy but empty catalogue. The strict decimal/int64 parser and malformed 16-column event regression are committed at `f00a1e4`. Host acceptance passed 44 archive tests, 25 ingestor tests and 217 full-suite tests on `e2cf6f2`. A further fail-closed projection fix is committed at `a35db1a`: any malformed event row now stores all three optional numeric projections as `NULL`, while retaining exact raw bytes/fingerprint. The latest change awaits host tests. Preserve the partial archive; do not delete/recreate or retry until the new tests pass. See `architecture.md` §16.8.12–§16.8.13 and PRD.md §17.13–§17.14.
5. **Parser gate completed:** DuckDB 2.0.0 native gzip CSV ordinality is NO-GO as source identity. The strict Python logical-record parser remains authoritative, with separate full-stream gzip integrity verification. Pinned-host synthetic parser-path costs and their limits are summarized in Section 21.

### Normative source admission rules

- SQLite records observed source history; DuckDB owns accepted checkpoints, quarantine and source epochs.
- FIRST_SEEN is eligible only after full archive, exact environment/server/symbol and schema verification, and a history without unsafe transitions.
- APPEND_ONLY is only a candidate; prove an exact byte-prefix match against the accepted DuckDB checkpoint.
- UNCHANGED is a no-op only when object identity and prefix match the accepted checkpoint.
- REVERSION, SHRUNK, PREFIX_CHANGED, PREFIX_UNKNOWN, MIGRATION_BOOTSTRAP, missing/corrupt archive objects and inconsistent observation history block the path.
- Quarantine persists across restart and later scans. Only an auditable operator reconciliation can create a new source epoch from the current verified observed head.
- Normalized occurrence identity is `(source_epoch_id, data_record_ordinal)`; facts from separate epochs are not silently stitched.
- Never use `chunks.validation_status` or the latest `source_path_heads` row alone as an admission gate.
- Facts, quality state, admission events and checkpoint commit in one DuckDB transaction. SQLite is read-only upstream inventory; no cross-database atomicity is claimed.
- Normalize snapshot facts only from verified catalogue rows and gzip objects for the exact published JSON bytes.

### Snapshot publishing operations

The `--archive-root` flag remains optional for backward compatibility. For every LIVE snapshot intended for normalized research, use it and audit catalogue coverage. The snapshot retry fix verifies existing archive bytes before idempotent success, repairs only missing objects from exact matching bytes, and preserves/fails on corrupt objects. The publisher's JSON publish, gzip archive and SQLite registration remain separate durability steps; interrupted registration and unindexed published JSON still require explicit reconciliation.

### Gzip and suffix processing

Pinned-host DuckDB 2.0.0 tests reject native `read_csv ... WITH ORDINALITY` as source identity. Blank logical records are skipped and malformed-quote strictness differs by reader mode. Use the canonical strict Python logical-record parser and independently verify gzip through EOF/CRC, decompressed size and SHA-256. The strict parser plus bounded Appender measured 3.592350 seconds on the synthetic fixture; production-normalizer throughput remains to be qualified. Do not split compressed CSV by physical newline.

### Remaining gates

1. **Completed:** the 271-object LIVE archive/catalogue integrity verification and read-only reconciliation of all ten published LIVE snapshots. All ten were reported CATALOGUED_AND_VERIFIED; zero missing catalogue rows, missing archives or unidentifiable/recoverable gzip orphans.
2. Complete exporter/collector coexistence using a recorded baseline and exporter-enabled window across multiple M15 boundaries; do not disturb the active collector.
3. Complete a clean MetaEditor compile for the intended exporter build without installing it over or changing the active collector/runtime.
4. **Completed in Section 21:** DuckDB 2.0.0 ordinality matrix and synthetic cost benchmark. Native ordinality is NO-GO; strict Python logical-record numbering remains mandatory.
5. After the remaining design and operational gates, implement the normalized LIVE / HFMarketsKE-Live2 / XAUUSD tick fact writer with transactional DuckDB checkpoints and failure-injection coverage. Production `research.duckdb` remains uncreated. No alternate-instrument dataset is part of this product.

### Historical next gate (as of 2026-11-17; superseded by Sections 20–21)

This earlier checkpoint predates the verified 271-object LIVE archive/catalogue and ten-snapshot read-only reconciliation, as well as the pinned DuckDB parser experiment. The current parser decision, 264-test acceptance and synthetic cost results are recorded in Sections 20–21. Exporter/collector coexistence and clean MetaEditor compile remain separate operational gates; no production `research.duckdb` is authorized.


### Raw LIVE archive bootstrap status — 2026-11-17

The exact-scope CLI and dry run are host-accepted: two LIVE / HFMarketsKE-Live2 runs, 266 stable CSVs, 3 unstable CSVs, no selected-scope errors. Two actual archive attempts failed before SQLite catalogue rows committed: first on mixed `None`/string keys from an over-wide event row; second because Python `int()` accepted a run ID containing underscores and SQLite rejected the resulting out-of-range integer. The canonical-row recovery correction passed 43 archive tests and 216 full research tests at `1c99aa1`. A stricter decimal/int64 parser and regression coverage are committed at `f00a1e4`; duplicate test-definition cleanup is at `97a2381`. Latest host tests are pending. Read-only audit found 119 decompressible but unregistered gzip objects, with zero corrupt objects; SQLite integrity is `ok` but the catalogue remains empty. Preserve the partial archive. No normalized DuckDB loader is authorized.



## 16. Current LIVE archive state (2026-11-17)

This section supersedes the earlier short-document statements that the catalogue is empty and 119 gzip objects are unregistered. Those describe prior failed attempts only.

At branch HEAD `b50a9e943642a9ff0272dc4852da3de6989e3aec`, the strict integer parser and malformed-event fail-closed projection are implemented, but host acceptance of this exact HEAD has not yet been evidenced. The operator's latest exact LIVE / HFMarketsKE-Live2 ingestion selected two runs and reported 5 newly archived bar revisions, 264 skipped-or-unstable files, 12 validation issues and exit code 1. The skip counter includes unchanged files; it is not an unstable count.

Read-only SQLite checks: integrity `ok`, zero FK violations, 2 runs, 271 source objects, 271 source observations, 266 source-path heads, 12 ingest issues, 5 run-quality issues and zero recorded archive-integrity findings. The 12 issue rows include repeated representations; distinct source findings include a malformed event row, CopyTicks error 4403/degraded pause and an UNVERIFIED batch/poll pause. A read-only revision check found 261 unchanged files, five APPEND_ONLY bar revisions and three uncatalogued paths. Of the latter, quote_snapshots.csv was stable in that check; clock_samples.csv and forming_bars.csv were still changing.

**Still not proven:** full verification of every gzip object, complete source/snapshot coverage, normalized admission, DuckDB fact loading or production research.duckdb. Zero archive_integrity_findings is not a substitute for streaming SHA-256/size/CRC verification.

Next: host-test exact HEAD; stream-verify all 271 referenced gzip objects; reconcile the three uncatalogued paths only from stable observations; run the real LIVE snapshot audit read-only; close coexistence and CSV physical-record numbering/gzip suffix semantics; then challenge/update the normalized-store contract before implementation. Do not create production research.duckdb yet. Active scope remains HFM LIVE / HFMarketsKE-Live2 / exact XAUUSD only. Use synthetic fixtures only for software tests; do not use alternate-instrument or DEMO market-data datasets. Never disturb the active collector/runtime.

## 16. Current XAUUSD research toolkit design (2026-11-17)

**Active scope:** HFM LIVE / HFMarketsKE-Live2 / exact XAUUSD only. No other instrument's data, fixtures or metrics enter this workstream. Synthetic fixtures are for engineering tests only.

**Current implementation:** raw gzip archive + SQLite source/revision catalogue; DuckDB admission/quarantine prototype; read-only tick-source catalogue adapter; snapshot publisher/reconciler; MQL5 collector/exporter; one market-state JSON schema. No production DuckDB fact loader or analytical toolkit exists yet.

**Target data flow:** immutable archived bytes → typed source-family verification → DuckDB admission/checkpoint → normalized observations + occurrence-level quality → feature-specific eligible views → versioned measurements and frozen datasets.

**First descriptive toolkit:** tick/quote frequency, spread distributions, quote/poll gaps, volatility/ranges, session buckets, bar integrity and clock consistency. Every output must include formula version, units, exact window, source-set fingerprint, sample/coverage denominator, provenance and quality status. These measurements describe evidence; they do not choose trade direction.

**Hard rules:** preserve every source occurrence; use (source_epoch_id, data_record_ordinal) identity for normalized facts; retain legacy SQLite event `source_record_number` values unchanged (header-inclusive, first data row = 2); prove logical CSV record numbering separately from physical line positions; keep raw server time and only derive UTC where clock evidence supports it; distinguish closed sessions from collector outages; retain malformed/unverified observations but exclude them from metrics whose contracts require continuity; never synthesize missing ticks/bars or coerce invalid values to zero.

**Current blockers:** latest malformed-row fix awaits pinned-host tests (45 archive, 25 ingestor, 218 full suite expected); current LIVE archive has 271 gzip objects, 266 path heads, 12 ingestion issues and five run-quality issues; SQLite integrity is ok with zero foreign-key violations, but full gzip verification and ten-snapshot catalogue reconciliation remain open. The existing catalogue adapter is tick-specific, not a complete adapter for bars/quotes/clocks/sessions/events/snapshots. Production research.duckdb remains uncreated.

**Next order:** accept the pending host tests → perform one bounded read-only archive/snapshot verification → prove CSV record ordinals and gzip suffix cost → implement typed source-family adapters and transactional DuckDB fact loading → implement pure quality/measurement functions → publish descriptive LIVE reports only for eligible windows.

Full design and failure contract: architecture.md §16.8.14 and research/xauusd-market-data-collector-and-qwen-benchmark.md §11.14.


## 17. Current LIVE XAUUSD raw-data status (2026-11-17)

- Standard LIVE research scope: HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only. No alternate-instrument or DEMO market-data corpus is authorized for engineering, parser, ingestion, integrity or analysis-tool validation. Use deterministic synthetic fixtures for software tests.
- Raw archive: 271/271 gzip objects verified by decompressed SHA-256 and byte count; 271/271 CSV objects parsed; catalogue record counts matched; 379,521 logical records; one malformed-width event row; SQLite integrity OK and zero FK violations.
- Snapshots: 10/10 published LIVE JSON snapshots are catalogued and verified; no missing rows/archives or gzip orphans.
- Quality: retain the malformed event occurrence, CopyTicks 4403 degraded poll and UNVERIFIED batch/poll as explicit quality evidence. Do not treat affected intervals as continuous verified tick coverage.
- Metadata defect: the catalogue header-fingerprint field is not populated because both `process_run()` registration calls omit `header_fp`. The 271 reported comparisons are missing metadata, not proven header mismatches. Confirm NULL counts, then implement NULL-only backfill from verified immutable bytes.
- Still open: exact-HEAD host test acceptance of the final fail-closed event fix, complete semantic source admission, CSV logical-record ordinal proof, exporter/collector coexistence, typed adapters for all source families, transactional DuckDB fact writer and descriptive analytics.
- Do not create production `research.duckdb` until those gates pass. Do not modify the live collector/runtime or add order authority.

Full evidence and recovery contract: PRD.md §17.16, architecture.md §16.8.15 and research/xauusd-market-data-collector-and-qwen-benchmark.md §11.15.

## 18. LIVE XAUUSD tick-quality and collector CSV writer findings (2026-11-17)

This supersedes the older open archive/snapshot statements in §§16–17 for the inspected archive state.

- **Archive:** 271/271 gzip objects hash/size/CRC-verified; 10/10 published snapshots catalogued and verified; SQLite integrity OK, zero FK violations.
- **Header metadata:** `source_objects.header_fingerprint` is 271 NULL / 0 populated. This is a registration omission; the tick adapter derives the value from archived headers. Implement new-object persistence and verified NULL-only backfill separately.
- **Tick preflight:** 14/14 tick paths structurally verified as path-level `BASELINE` candidates, 285,797 records, no exceptions. No DuckDB facts or checkpoints were written.
- **Sequence labels:** STOPPED 4,438/4,438 and RUNNING 281,359/281,359 have contiguous sequence labels with no duplicates. This does not prove upstream tick completeness.
- **Quality:** STOPPED batch 1 returned/persisted 4,438 but carried CopyTicks 4403 (`ERR_HISTORY_TIMEOUT`) and paused. RUNNING batch 85775 persisted two rows but poll 85776 failed its expected one-occurrence cursor overlap and paused `UNVERIFIED`. Preserve both windows as degraded; do not synthesize or discard observations.
- **Collector defect:** STOPPED `events.csv` record 4 is 16 fields against 15 headers. A comma in the unescaped event detail was written by `FileWrite()` on a comma-delimited `FILE_CSV` handle, shifting all later columns. The ingestion path quarantines the malformed row and NULLs its optional numeric projections; the raw bytes remain immutable.

**Serializer acceptance:** chart-independent MQL5 Service compiled with 0 errors/0 warnings and ran in the isolated portable terminal. Python verified the 10 fixture records, 20,000-row serializer output and legacy baseline, plus all ten production-schema append fixtures in a unique Common Files test subfolder. Special-field round trips, close/reopen append and legacy-prefix preservation passed. The isolated test terminal was subsequently reported with automated trading disabled. No live collector files were touched.

**Writer audit:** `JollaGoldReadOnlyCollector.mq5` has 21 `FileWrite()` calls: 10 fixed headers and 11 data rows across events, tick metrics, manifest, clock, symbols, sessions, quotes, ticks, bars and forming bars. Every CSV family uses the shared `OpenAppendCsv()` with `FILE_CSV|FILE_COMMON`; migration must preserve common-folder append semantics while switching to binary encoding. The separate snapshot exporter writes JSON and is not part of this CSV change. Ten-schema close/reopen append and byte-preserving legacy-prefix compatibility have passed in a dedicated Common Files test folder. Production writer integration remains pending.

**Schema append acceptance:** the isolated Service compiled with 0 errors/0 warnings. Python verified all 10 production header schemas, 30 records, exact dynamic string values, close/reopen append, and byte-preservation of a 46-byte legacy CSV prefix before binary append. Final: `CSV_SCHEMA_APPEND_ROUNDTRIP=PASS`; no production collector files changed.

**Writer benchmark:** the 100-row string-concatenation and 64/256 KiB byte-buffer optimizations remain rejected. The accepted per-row binary-vs-legacy `FILE_COMMON` lifecycle benchmark compiled, ran and passed independent verification: 48 files, 24 exact byte-parity pairs, 145,434 logical records and 35,168,874 bytes; test outputs were cleaned. Three-trial full-lifecycle medians were comparable for observed tick batches: binary/legacy 128/132 μs at 3 rows, 160/179 μs at 8, 177/185 μs at 10, 773/825 μs at 100, and 29,150/28,725 μs at 4,624. Poll append was 115/100 μs; first-file/header was 278/250 μs. This supports the binary helper for CSV escaping correctness, not a speedup claim. Plain tick fixtures prove lifecycle parity; special-character behavior remains covered by the ten-schema append gate. Production collector source remains unchanged; no active terminal restart or production `research.duckdb`.

Full details: PRD.md §17.17, architecture.md §16.8.16 and research/xauusd-market-data-collector-and-qwen-benchmark.md §11.16.

### Archived LIVE batch profile and reconciliation (2026-11-17)

**Archived LIVE batch profile and reconciliation (2026-11-17):** read-only verified source heads for RUNNING `20261116_125554_93567973` contain 281,359 tick rows in 73,512 batches across 13 files and 85,776 polls. Batch sizes: median 3, p95 8, p99 10, max 4,624; counts are 1 row 12,729, 2–10 rows 60,288, 11–100 rows 493, 101–1,000 one, 1,001–5,000 one. Nine batches crossed files; no batch was capped; one remains unverified. Strict two-way reconciliation passed. Another 12,263 positive polls each returned one overlap row, persisted zero, had verified boundaries and unchanged cursors; these are expected inclusive-cursor polls, not missing tick writes. The separate STOPPED run had one 4,438-row batch with CopyTicks error 4403 and is excluded from the healthy distribution. The remaining performance gate is a disposable `FILE_COMMON` production-lifecycle benchmark with seek/append/flush/close included, using observed batch sizes and one-row poll-metric appends. No active collector changes.

**Lifecycle benchmark status:** accepted 2026-11-17. MetaEditor logged 0 errors/0 warnings and generated a fresh EX5; the isolated Service reported `WRITE_PASS`; host verification passed inventory, exact values, encoding/line endings and all 24 byte-parity pairs, then cleaned only its 48 test files. The Wine launcher exit code was 1 despite the successful compile log and EX5, so compile acceptance uses the compiler result plus generated artifact. Remaining gate: review and migrate all 21 collector CSV `FileWrite()` callsites in an isolated collector copy; do not touch the active collector.

**Migration plan challenge:** the new helper takes strings, but collector callsites pass longs/ints and booleans as native values. Preserve MQL5's existing representations explicitly: long-to-decimal conversion, exact lowercase boolean strings, existing `DoubleToString()` precision, server-time strings and enum/status spellings. Change all 21 header/data calls and convert byte-count checks to boolean checks. Make `FileSeek(...,SEEK_END)` failure reject the append handle, keep the tick file open/flush/close lifecycle unchanged, and avoid recursive event logging on event-write failure. The typed all-schema parity fixture is now accepted, including special-character, empty/BOM-only and legacy-prefix append checks. Reuse it as a regression gate; complete static source-contract checks, then compile the isolated collector copy and exercise the converted production callsites. No schema/state-machine/flush-cadence/buffer optimization or active collector change.


**Typed conversion acceptance:** accepted 2026-11-17. The corrected isolated MT5 Service compiled 0 errors/0 warnings and wrote matching legacy/binary byte counts across all ten schemas (symbols 35 columns; 914/914 bytes). Independent verification passed the exact 26-file inventory, 10/10 payload parity pairs, 3/3 special-field files, empty/BOM-only/legacy-prefix append cases and NUL rejection: 55 logical records, 10,331 bytes. The verifier removed exactly 26 files and the empty test directory. Production collector source remains unchanged.


**Typed fixture correction and result:** the first verifier run caught one excess empty argument in the test-only legacy symbols row (36 fields instead of 35). The fixture was corrected, the failed output set was removed by exact inventory, and a fresh compiled Service run passed independent verification. The typed conversion gate is closed; production collector migration remains separate.

**Collector CSV migration (engineering gates accepted, 2026-11-17):** all 21 production CSV writes now use the shared binary writer across ten schemas. Typed acceptance passed 10/10 byte-identical schema pairs and the 26-file inventory; special fields, append edge cases and NUL rejection passed. Static production checks passed ten exact headers, eleven complete row assignments, zero legacy `FileWrite()` calls, checked EOF seek and tick/forming-bar lifecycle invariants. MetaEditor compiled the isolated collector with 0 errors/0 warnings; the installed EX5 hash was verified. The collector was not attached or launched: `FILE_COMMON` is shared across MT5 terminals, so a separate terminal does not isolate output. End-to-end runtime acceptance and deployment remain open; active LIVE collector/runtime remains untouched.

**Source-object header fingerprint repair:** the catalogue has an existing header_fingerprint column, but 271 source objects were registered with NULL because ingestion omitted the parameter and unchanged paths skip metadata reconciliation. Fix new/revision/recovery/unchanged ingestion using fingerprints recomputed from hash/size/CRC-verified immutable gzip headers. Add a scoped CLI with read-only dry-run, explicit --apply in one immediate transaction, NULL-only updates, conflict refusal and independent verify-only mode. No schema migration or source/archive rewrite. Full tests and dry-run review precede any real catalogue write.

**Header-fingerprint repair implementation staged:** ingestion now records verified header fingerprints for new/revision/recovery objects and safely reconciles NULLs on unchanged objects. Added a scoped dry-run/--apply/--verify-only CLI with immutable gzip validation, NULL-only updates, conflict refusal, transactional rollback and post-apply recomputation. Regression tests are added; pinned-host focused/full-suite acceptance and the actual read-only dry-run remain pending. No real catalogue write has run.


## 19. Current LIVE XAUUSD research status and next gate (2026-11-17)

### Completed evidence

- **Raw archive/catalogue:** 271 immutable LIVE / HFMarketsKE-Live2 objects passed gzip, decompressed-size and SHA-256 verification; ten published LIVE snapshots were separately reconciled as catalogued and verified.
- **Header metadata:** all 271 NULL `source_objects.header_fingerprint` values were populated from verified archive headers. Post-apply and independent read-only verification both passed 271/271. A SQLite backup passed integrity and count checks before the update.
- **Host tests:** at tested code commit `83104134d4494dddd2afd34b0a06c6fa2190c260`, collector source-contract tests passed 6/6, header-backfill tests passed 13/13 and the full research suite passed 237/237. The final worktree was clean. Existing non-failing ResourceWarnings remain fixture/cleanup work.
- **Admission foundation:** the DuckDB source-admission state machine, read-only SQLite catalogue snapshot adapter and snapshot reconciliation tool have prior host-accepted isolated-test evidence. These components are not yet a production fact loader.
- **Collector CSV migration:** the repository source migration and isolated static/typed/compile gates are accepted. Runtime acceptance remains deliberately deferred because MT5 `FILE_COMMON` is shared across terminals. The active collector was not attached, launched, restarted or modified as part of this metadata repair.

### Current data-quality boundary

The raw archive preserves the STOPPED-run CopyTicks error 4403 interval and the RUNNING-run UNVERIFIED cursor-boundary interval. Both remain degraded evidence and cannot be represented as verified continuous tick coverage. The malformed historical event record also remains unchanged. Any earlier alternate-instrument engineering/test proposal is rejected; only deterministic synthetic fixtures may be used for software tests.

### Next gate

The canonical strict Python logical-CSV reader, exact pinned eight-file fixture audit and DuckDB 2.0.0 parser experiment are complete. Native `read_csv ... WITH ORDINALITY` is NO-GO as source identity. The pinned-host synthetic comparison measured the strict Python parser plus bounded Appender path at 3.592350 seconds for 183,273 rows; this is a baseline, not production-normalizer throughput acceptance. Full gzip integrity verification remains a separate admission prerequisite.

The remaining gate is a docs-first design and adversarial review of the narrow tick-only transactional fact writer. Define typed tick conversions, `(source_epoch_id, data_record_ordinal)` identity, accepted-prefix checkpoints, verified archive input, bounded Appender batches, atomic facts/quality/admission/checkpoint commits, rollback and restart/replay semantics. Only after that design is challenged and settled should implementation begin against disposable databases. Production `research.duckdb` remains blocked until the writer passes append/reversion/quarantine/crash-recovery and multi-run tests.

### Explicitly not complete

- No production `research.duckdb` or normalized fact tables.
- No LIVE descriptive market report or frozen admitted research dataset.
- No Qwen shadow decision runner or proven economic edge.
- No demo or live broker execution authorization.
- No active MT5 collector runtime change.

The enduring product remains one local-first, account-scoped, portfolio-aware AI trader with separate entry and position-management decisions, one pinned model authority, a deterministic account supervisor and one execution coordinator. The data toolkit is its evidence foundation, not a replacement product.


## 20. HFM LIVE XAUUSD market-data roadmap (2026-11-18)

### Scope

The only market-data source for this workstream is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No other instrument or environment dataset is approved for engineering, testing, comparison, ingestion or research. Synthetic fixtures are allowed only for deterministic software tests and failure injection.

### Accepted progress

- 271 catalogue-referenced LIVE gzip objects were read to EOF/CRC; decompressed size, SHA-256 and logical record counts matched.
- The observed two-run archive contained 379,521 logical records: 285,797 ticks, 85,777 poll metrics, 7,656 bars and 291 supporting records.
- Ten of ten published LIVE JSON snapshots were catalogued and verified.
- All 271 missing header fingerprints were repaired and independently recomputed.
- SQLite catalogue integrity and foreign-key checks passed.
- A read-only preflight verified 14/14 current tick source objects and classified 14 path-level decisions as BASELINE. This is not normalized fact admission.
- The pinned eight-file HFM LIVE fixture audit passed all hashes; 183,273 source rows were preserved and 183,272 fell within the specific eligible benchmark prefix.

These are time-bounded archive/fixture results. Re-audit the latest rolling archive before claiming all current collector output is reconciled.

### Still incomplete

- End-to-end row-level provenance into normalized facts.
- Full archive plus catalogue restore/rebuild acceptance.
- Typed adapters for every HFM LIVE source family.
- Transactional tick fact writer and production normalized DuckDB database.
- Safe interrupted/incomplete-file finalization, retry and replay acceptance.
- Seven analysis tools and a complete historical data-quality engine.
- The first admitted HFM LIVE descriptive market report.

The malformed event occurrence and two degraded tick windows remain preserved and excluded from metrics requiring valid fields or verified continuity.

### Sequence

1. Latest read-only archive/provenance audit.
2. Row-to-object/run lineage verification.
3. Archive/catalogue restore and immutability drill.
4. Incomplete-file recovery contract and failure-injection tests.
5. Typed source-family admission.
6. Reviewed tick-writer design (Section 23); implement and acceptance-test against disposable DuckDB before production-store consideration.
7. Pure analysis functions and HFM LIVE reports only after metric-specific admission.

Do not modify the active collector or create production `research.duckdb` before the relevant gates pass.

## 21. DuckDB 2.0.0 parser experiment result (2026-11-18)

- **Native gzip CSV ordinality: NO-GO as source identity.** In the pinned-host 24-case matrix, blank logical records were skipped in both serial and parallel modes, shifting later ordinals. An unterminated quote was silently accepted as an empty result in serial mode but rejected in parallel mode.
- **Gzip integrity:** Python gzip rejected a deliberately damaged CRC trailer; DuckDB native CSV read accepted it. Full-stream EOF/CRC, decompressed-size and SHA-256 verification remain mandatory.
- **Good cases:** BOM, LF/CRLF, quoted delimiters, quoted multiline records, empty fields and terminal-newline variants matched. Short and over-wide records were rejected in both modes.
- **Pinned-host test result:** 264/264 complete research tests passed in 20.931 seconds with DuckDB 2.0.0. The matrix completed 24 cases with 3 expected NO-GO cases (exit status 3).
- **Pinned-host synthetic medians:** native full scan 0.327590 s; native ordinal-filter scan 0.303520 s; native filtered-store path 0.652322 s; strict Python parser plus bounded Appender/store 3.592350 s. The filter/full ratio was 0.927. The strict path is about 5.5× slower than the native filtered-store path in this synthetic comparison, but the native path is invalid for source identity and cannot be selected.
- **Scope:** 183,273 synthetic rows, 164,945-row prefix, 18,328 suffix rows, 25 columns, 1,083,634 compressed bytes, three repetitions. This is not a benchmark of actual HFM LIVE archives or the complete typed normalizer.
- **Decision:** canonical strict Python parsing remains the source-identity authority; bounded DuckDB Appender is the correctness-first writer candidate. Its measured cost is a baseline requiring review, not production throughput acceptance. DuckDB remains the selected analytical store.
- **Next:** design and adversarially review the narrow tick-only transactional fact writer before implementation. No production DB, collector/runtime change, LIVE report, Qwen authority/training or broker execution is authorized.

The harness and reproduction commands are documented in research/tools/README.md. The long-term AI trader destination and HFM LIVE-only data boundary remain unchanged.



## 22. HFM LIVE raw-data foundation: six-point status

| Requirement | Status | What is actually established |
|---|---|---|
| Archive/provenance audit | **Complete for the observed 271-object snapshot** | Two LIVE runs, 271 objects/observations, 266 path heads, 379,521 logical records and 10/10 published snapshots are documented. A fresh read-only audit is still required for later collector output. |
| Hash/size/CRC/record counts | **Complete for that snapshot** | All 271 gzip objects passed EOF/CRC, decompressed size, SHA-256 and CSV record-count reconciliation; header fingerprints are 271/271 correct. |
| Every record traceable to run/file | **Partial** | File/object/run/path provenance exists. End-to-end row lineage into normalized facts is not proven because the fact writer and normalized store do not exist. |
| Raw immutability/recoverability | **Partial** | Original bytes were preserved during metadata repair; SQLite backup passed integrity checks. Full raw-archive restore/rebuild is not tested. |
| Source catalogue/admission | **Partial** | Catalogue, source-admission state and tick-only adapter exist. Other typed adapters and the transactional fact writer remain open. BASELINE path decisions are not fact admission. |
| Incomplete-file recovery | **Open** | No end-to-end interruption, stable-finalization, retry and replay acceptance is recorded. |

Known quality exceptions remain preserved: one malformed event row, one STOPPED-run CopyTicks 4403 interval and one RUNNING-run UNVERIFIED cursor-boundary interval. Byte integrity does not make these market observations valid or continuous.

**Next:** re-audit the latest HFM LIVE archive read-only, verify row-level lineage, prove restore/recovery, complete family-specific admission, then implement and test transactional facts. HFM LIVE XAUUSD is the only market-data source; synthetic fixtures are tests, not alternate datasets.


## 23. Reviewed HFM LIVE transactional tick-writer design

**Status:** Design reviewed; implementation not started. Full contract is in architecture.md §16.8.21 and PRD.md §17.23.

- Source boundary: HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only. Synthetic fixtures are deterministic software tests, not market data.
- SQLite index.sqlite3 remains the read-only raw archive catalogue. DuckDB owns facts, occurrence quality, admission events, source epochs and checkpoints. No cross-database transaction is assumed.
- Canonical identity: (source_epoch_id, data_record_ordinal), one-based logical CSV data ordinal. csv_record_number is legacy header-inclusive compatibility only. Timestamp, price and tick_sequence are not unique keys.
- The existing apply_snapshot() + write_facts seam is retained but strengthened with a context and result contract. A callback cannot advance a checkpoint unless every expected ordinal is accounted for.
- tick_occurrence_quality records ACCEPTED, DEGRADED and REJECTED occurrences; tick_facts stores usable ACCEPTED/DEGRADED facts. Rejected source occurrences remain traceable without becoming market facts.
- Require the exact 25-column v1 header. Proposed exact types use BIGINT, BOOLEAN, raw clock VARCHAR, DECIMAL(18,10) prices and DECIMAL(18,8) volume_real; prove ranges/scales against all available HFM LIVE objects before schema freeze.
- One source-path admission is one DuckDB transaction. Appender flushes occur in bounded batches of at most 4,096 occurrences; flush is not commit. Facts, quality, event and checkpoint roll back together.
- One serialized writer worker and a process-level lock; same-process read-only analysis connections, with external readers only after the writer process closes. No distributed queue, second writer process, Quack or DuckLake for this MVP.
- Mandatory tests cover exact ordinal coverage, callback zero/short writes, Decimal roundtrip, failure after flush, hard-crash recovery, lost commit acknowledgement, partial-tail completion, prefix/reversion quarantine, duplicate-looking ticks and run/path isolation.

**Next:** implement the reviewed writer against disposable DuckDB databases and deterministic synthetic fixtures. Do not create production research.duckdb until all P0 correctness and P1 operational acceptance gates pass. The active collector, raw archive, product destination and broker-authorization gates remain unchanged.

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

## 24. Pinned-host writer validation and next gate (2026-11-18)

**Unit-test result:** Implementation commit `c606e26fe18e15d6890719dc879581ca26e69372` passed the complete research suite on the pinned host: **303/303 tests in 13.134 seconds (OK)**. The two previously failing focused tests passed first (2/2 in 0.205 seconds). The worktree was clean before the run. This is operator-run local evidence, not a CI result.

**Accepted:** typed v1 conversion, verified archive descriptor, callback/result validation and streaming writer pass the repository's current unit suite, including 11 focused writer tests for baseline/append, raw-prefix proof, exact occurrence quality, bounded Appender batches, partial-tail completion, gzip CRC failure and rollback after an Appender flush.

**Not accepted yet:** process-crash recovery before COMMIT; idempotent replay after COMMIT but before acknowledgement; persistent-file restart/reconciliation; process-lock contention and crash release; P1 throughput, peak memory, database/WAL growth and restore/rebuild. Unit tests do not authorize production ingestion.

**Next:** build the P0 subprocess crash/restart tests against persistent disposable DuckDB files. Prove no partial state after a pre-COMMIT kill and exact-once/no-op behavior after a post-COMMIT lost acknowledgement. Then measure P1 resource limits on the pinned host. Use only HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD as real market input; synthetic data remains test-only. Do not create production `research.duckdb`, alter the active collector/raw archive/SQLite catalogue, add another data family, publish LIVE reports, train/authorize Qwen or enable broker execution.

## 25. Persistent-file crash harness: pinned-host PASS (2026-11-18)

Both real subprocess crash cases passed on branch HEAD `0d1cffc`: 2/2 in 0.671 seconds. The complete research suite passed **305/305 in 13.442 seconds (OK)**. The test kills a real child process with SIGKILL using persistent disposable DuckDB files. Pre-COMMIT flushes left no partial facts/admission state and replay admitted once; post-COMMIT lost acknowledgement preserved the complete commit and retry returned NOOP. This is local host evidence, not CI.

## 26. Next: process-lifetime DuckDB writer lock (design reviewed, implementation pending)

Use one stable sidecar per canonical database path and acquire Linux `flock(LOCK_EX | LOCK_NB)` before opening DuckDB read-write. Keep the descriptor for the writer-process lifetime; close DuckDB before releasing it.

Never unlink the sidecar: stale file presence is not stale ownership and unlink/recreate can create competing inodes. SIGKILL should release the kernel lock without file deletion. A second cooperating writer fails closed. Reject symlinked/non-regular lock targets, do not create a missing parent, and use no-follow/close-on-exec flags. The lock is advisory and does not stop uncooperative direct DuckDB clients. Do not fork while holding it. No PID leases, distributed lock, Quack or DuckLake for this single-writer MVP.

Required tests: lock-before-open, second-process rejection, normal close/release, SIGKILL/reacquire, same sidecar inode, unsafe symlink/non-regular paths, no parent creation, release on DuckDB-open failure and no exec'd-child descriptor inheritance. Production `research.duckdb` remains prohibited.

## 27. Writer-lock implementation committed, host validation pending (2026-11-18)

The new `duckdb_writer_lock.py` module provides a lock-before-connect helper and a stable per-database sidecar. It uses nonblocking Linux flock, fails closed for a second cooperating writer, closes DuckDB before unlocking, never unlinks the sidecar and does not trust PID/stale-file metadata. It rejects symlinked, non-regular and hardlinked lock targets, requires an existing parent, and uses no-follow/close-on-exec flags with restrictive permissions.

The focused test module has 11 test methods covering process contention, pre-connect rejection, normal and SIGKILL release, same-inode reacquisition, exec descriptor non-inheritance, unsafe symlink/hard-link/non-regular filesystem targets, missing parent and failed database-open cleanup.

**Code and tests are committed; pinned-host validation is pending.** Run the focused test file first, then rerun the full research suite. The previous 305-test pass predates this addition; the expected full suite is 316 tests if there are no other changes. The helper is not yet wired into an ingestion worker, and production `research.duckdb` remains prohibited.


## 28. Writer-lock host validation passed; broader restart matrix remains

At branch commit `6d4fcb5`, the operator's pinned-host run passed the focused writer-lock module **11/11 in 1.448 seconds** and the full research suite **316/316 in 14.796 seconds (OK)**. This is local evidence, not CI, and supersedes §27's pending-validation status.

The standalone helper is accepted at focused host-test level. It is not yet integrated into an ingestion worker; no worker exists. The helper coordinates cooperating processes only and is advisory alongside DuckDB's native lock.

Next: test baseline, append, unchanged replay, partial-tail completion and explicit reconciliation across fresh processes/connections using persistent disposable DuckDB files. Then measure throughput, peak RSS, Appender/transaction timing, DB/WAL growth and restart cost. Production `research.duckdb` remains prohibited until all P0/P1 gates and separate review pass.


## 29. Persistent process-restart/reconciliation matrix added; host validation pending

New module: `research/tools/xauusd_market_data/tests/test_tick_archive_process_restarts.py` (4 tests). Each admission action runs in a fresh subprocess against one persistent disposable DuckDB file and uses the real writer-lock context.

Coverage: baseline → append → unchanged NOOP; incomplete-tail DEFER → later completion at the same ordinal; quarantine → safe retry remains BLOCKED → full-history explicit reconciliation into a new epoch with old facts preserved; isolation across multiple source paths and runs.

**Pinned-host PASS at `c0945eb`:** focused module **4/4 in 4.393 seconds**; full research suite **320/320 in 18.219 seconds (OK)**. Clean worktree before testing; operator-run local evidence, not CI. This complements the two SIGKILL crash tests.

Next: P1 throughput/phase timing, peak RSS, batch/transaction timing, DB/WAL growth, restart cost, external-reader lifecycle and fresh-database restore/rebuild equivalence. No ingestion worker exists yet. Production `research.duckdb` remains prohibited pending P1 acceptance and separate review.

## 30. Persistent process-restart matrix accepted; P1 operational gate next

At test commit `c0945eb`, pinned-host results were **4/4 focused in 4.393 seconds** and **320/320 full suite in 18.219 seconds (OK)**. This is operator-run evidence, not CI. The clean-restart matrix covers baseline/append/NOOP, partial-tail completion, quarantine/reconciliation and multiple-path/run isolation. Two SIGKILL crash windows remain separate tests.

Next: measure throughput, phase/transaction timing, peak RSS, batch counts, DB/WAL growth and restart cost on disposable DBs; verify restore/rebuild into a fresh DB. External-reader lifecycle remains open. No production ingestion worker exists and production `research.duckdb` remains prohibited until P1 acceptance and separate review.


## 31. P1 operational profile and restore/rebuild design

P1 is specified. Optional writer metrics passed pinned-host validation at `4ef890d`: 12/12 focused and 321/321 full suite. The manifest-bound profiler and synthetic end-to-end harness are committed, but host validation is pending. First run the focused profiler module and CLI self-test using synthetic fixtures; only after those pass should a read-only real-source manifest dry run be reviewed. Real-source measurements and restore/rebuild remain open. Then dry-run and freeze a read-only manifest of exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD immutable heads; real profiling requires explicit opt-in and the matching manifest digest. Use three fresh DBs, DuckDB 2.0.0, two threads, 4 GiB DuckDB memory limit and an 8 GiB process-RSS guard on the local ext4 home filesystem.

Measure catalogue/archive preflight, writer stream, nested quality/fact Appender flushes and batch counts, persisted verification, full admission transaction, rows/s with explicit denominators, peak RSS, DB/WAL before/after CHECKPOINT, spill/scratch size and fresh-process restart. Flush is not COMMIT. Do not manipulate the OS cache or claim cold-disk results. Test external read-only access only after the writer closes.

Export/import into an empty disposable DB and independently rebuild another DB from the frozen archive manifest. Compare exact facts, quality, lineage, checkpoints and admission semantics; verify imported constraints. Throughput has no numeric pass threshold until the real ingestion cadence/backlog/recovery objective is documented. All temporary artifacts must be removed. No production worker or production `research.duckdb` is authorized.

## 32. Writer metrics host validation passed

At `4ef890d`, focused writer tests passed **12/12 in 1.938 seconds** and the complete research suite passed **321/321 in 45.601 seconds (OK)** on the pinned host. The instrumented synthetic run and an uninstrumented replay produced identical quality rows, facts and stable checkpoint fields. Operator-run evidence, not CI. Next: implement and validate the synthetic-first manifest-bound profiler; real-source P1 and restore/rebuild are still open.


## 33. Manifest-bound P1 profiler committed; synthetic validation pending

`profile_tick_archive_writer.py` now provides synthetic end-to-end self-test, read-only manifest dry-run and explicit manifest-digest-authorized real profile modes. It checks exact HFM/LIVE/HFMarketsKE-Live2/XAUUSD tick scope, source history/hash integrity, process lock/reader handoff, three fresh DB repeats, RSS, Appender/transaction throughput, DB/WAL/CHECKPOINT, DuckDB export/import, independent rebuild, exact schema/data/constraint equivalence and temporary cleanup. Six focused tests are committed. The real profile mode runs the synthetic end-to-end gate before any real-source database repetition and rechecks catalogue source-head membership around every repetition, followed by a final full manifest validation. Host validation is pending; do not authorize a real profile until the focused tests pass and the dry-run manifest digest has been reviewed. Production `research.duckdb` remains prohibited.


## 34. Real-source P1 profile completed; throughput SLO still open

Pre-profile validation: focused profiler tests **6/6 in 3.806 seconds**; synthetic CLI self-test **PASS** (31 synthetic records, zero market observations, temporary root removed); full research suite **327/327 in 50.457 seconds (OK)**. Worktree clean; local operator evidence, not CI.

The operator ran the real-source P1 profiler at `22be159` against the reviewed HFM / LIVE / HFMarketsKE-Live2 / XAUUSD manifest `06cabedc3acdb9dbda13288faeabe4954c4d7ace092d77f0559c2cf9e9ccc0b9`. Result: `P1_PROFILE_COMPLETED_NOT_YET_SLO_ACCEPTED`. All three fresh disposable DB repetitions and their process/restore checks completed; the complete manifest was unchanged after the run. This is local operator evidence, not CI.

The 14 paths contain 285,797 complete records. Each repetition persisted 285,797 tick facts and quality rows plus 14 rows in each source-state table. Path dispositions sum to 276,733 ACCEPTED, 9,064 DEGRADED and zero REJECTED. Degraded rows remain flagged. Coverage is sparse, not continuous: one 2026-11-13 23:00 path and 13 hourly paths on 2026-11-16 from 11:00 through 23:00.

The synthetic gate passed (zero market observations). Writer reopen, separate read-only handoff, writer reacquisition, DuckDB export/import, independent source rebuild and exact ordered equivalence passed. The profile used DuckDB 2.0.0/Python 3.14.4, two threads, 4 GiB DuckDB memory limit, ext4 scratch and an 8 GiB RSS ceiling; reported process peak RSS was 682,151,936 bytes. Page cache was not cleared. The live catalogue/archive and MT5 runtime were not modified, and no production `research.duckdb` was created.

**Still open:** numeric throughput SLO and independent confirmatory run. Derive the target from actual collection cadence, expected worst-case backlog and acceptable recovery window, with headroom, then freeze it before the confirmatory run. This profile does not establish continuous history, raw archive/catalogue disaster recovery, production worker integration, other source families or trading readiness.


## 35. Collector cadence and recovery-SLO audit design

Next: build a **read-only** audit of archived HFM / LIVE / HFMarketsKE-Live2 / XAUUSD manifests, tick_poll_metrics.csv and hourly tick objects. Do not touch the live EA, source files or SQLite/archive contents.

Keep three cadences separate: MT5 collection (v1.05 default 500 ms timer, 15-minute startup lookback, 20,000 CopyTicks cap); raw archiving (ingest.py is manual CLI with a 3-second default settle check, not a scheduled worker); normalized writing (P1's ~2.7–2.9k rows/s is disposable replay throughput, not live data arrival). Hourly tick filenames are event-time partitions, not an archive schedule.

Measure real monotonic poll start intervals, missing poll sequences, API-call duration, fresh rows_persisted (not overlapping returned_count), startup separately, caps/errors/pauses, run completion and tick event-time burst volumes. Verify source histories and gzip hashes/CRC read-only. RUNNING captures remain partial. MQL5 may coalesce timer events while handlers run; configured 500 ms is not a cadence measurement.

Backlog capacity formula after requirements are declared: μ >= H × λ × (1 + D/R), where λ is conservative observed input rate, D maximum outage, R allowed recovery window and H safety headroom. No numeric SLO yet. Archive scan frequency/freshness is a separate requirement. Production research.duckdb stays prohibited.


## 36. Read-only collector cadence audit implemented; host run pending

Added audit_collector_cadence.py with seventeen focused regression tests. It inspects archived v1.05 HFM / LIVE / HFMarketsKE-Live2 / XAUUSD runs and requires manifest.csv, events.csv, tick_poll_metrics.csv and all tick chunks. It verifies complete source-object history, mandatory header fingerprints and record counts, gzip CRC/hash/size, exact ordered v1.05 CSV headers, and manifest/catalogue lifecycle agreement.

The report measures actual monotonic poll intervals, identifies missing poll sequences and terminal callbacks, separates startup backfill, reconciles fresh rows with archive ticks overall and per batch, checks tick sequence continuity, and reports event-time bursts. It verifies the final COLLECTOR_STOPPED event against manifest.poll_count. TIMER_LAG is reported separately; tick API/cursor/boundary/persistence failure events disqualify a run from the clean SLO sample. RUNNING captures remain partial.

No MT5/Common Files or archive/catalogue writes, no output files, no production DuckDB. Pinned-host tests, full suite and operator archive audit remain pending. No throughput or recovery SLO has been selected.

## 37. Collector outage and tick-stream integrity

The operator confirms intermittent internet loss and power blackouts during the November 16–17 HFM LIVE XAUUSD capture. Its 44 terminal disconnect/reconnect pairs are environmental interruption evidence (1–55 s by whole-second timestamps, median 4 s); the logs cannot map individual pairs to internet versus power. Three long CopyTicks calls are temporally matched to following TIMER_LAG events. This explains cadence disruption but does not verify the final tick boundary.

The final cursor mismatch is preserved as two UNVERIFIED rows; cursor advancement remains paused. The independent terminal-log-only diagnostic compares CopyTicks and bounded CopyTicksRange at the archived cursor and prints exact signatures without changing collector state or files. Collector v1.06 adds explicit per-symbol INITIALIZING/ACTIVE/RETRYING/STALLED lifecycle state, manifest history and heartbeat visibility. The audit supports legacy v1.05 and explicit v1.06 reporting. The observed RUNNING capture remains partial and excluded from SLO acceptance. No recovery, numeric SLO or production database authorization follows from these measurements.

**Validation status as of 2026-11-19:** the implementation and regression tests are committed, but this new change set has not yet been run on the pinned Ubuntu host. The new MQL5 Script and collector v1.06 have not been compiled in MetaEditor or executed in MT5. The repository change does not alter the already-attached terminal instance or historical archive. Do not treat the source-contract checks as compile/runtime evidence; keep the current historical capture SLO-ineligible and the throughput SLO unset.

## 38. First collector cadence audit: host pass, archive gate still blocked (2026-11-19)

The pinned-host cadence-audit suite passed **22/22** and the full research suite passed **349/349 (OK)** at branch HEAD `4d06101`. The read-only archive audit found two exact-scope HFM LIVE XAUUSD candidates: one was audited, one was blocked, and none was excluded. Top-level status: `READ_ONLY_CADENCE_AUDIT_BLOCKED`.

The audited run `20261116_125554_93567973` is RUNNING_PARTIAL: 85,776 contiguous poll metrics over 42,924.400 seconds; interval p50 500.002 ms, p99 502.529 ms, max 16,411.892 ms; 281,359 archived tick rows reconcile to metrics, but two rows are UNVERIFIED and the terminal state is STALLED_UNVERIFIED. There is no verified stop event/final count. The other run is blocked by malformed `events.csv` logical record 3; preserve the immutable source.

The event-time maxima (21 ticks/1 s; 16.05 ticks/s over the busiest 1-minute window; 14.84 over 5 minutes; 13.7922 over 15 minutes; 11.9161 over 60 minutes) are partial-run observations, not an accepted input-rate envelope. Do not set `lambda`, `D`, `R`, `H` or `mu` yet. Raw archive freshness remains a separate requirement because archival is currently operator-invoked.

Historical next-gate note, superseded by the product-owner decision in §39: the operator has since compiled v1.06 and observed it actively collecting HFM LIVE XAUUSD. Do not start a DEMO market-data corpus or interrupt the current LIVE collection for this research milestone. The independent boundary diagnostic remains separate and must not be run during a sensitive collection window because its history queries may trigger synchronization. The long-term portfolio-aware AI trader remains the product destination.

## 39. Product-owner scope correction and current plan (2026-11-19)

**Approved market-data input:** HFM / LIVE / HFMarketsKE-Live2 / exact `XAUUSD`. No other instrument or environment market-data dataset is approved. No 247-labelled instrument is part of this product in any capacity: not a collection target, engineering corpus, parser corpus, analysis fixture, comparison, baseline or report input. Use deterministic synthetic fixtures only for software testing and failure injection. Historical instrument references elsewhere are audit history, not authorization.

**Keep collection running.** The operator has compiled v1.06 and observed HFM LIVE run `20261119_114955_50180016` in `RUNNING` state with tick stream `ACTIVE` and verified recent batch boundaries. The run is active and has not been finalized or archived-audited. Do not detach, restart, reconfigure or patch it for opportunistic work.

**Current engineering state:** collector/exporter and raw archive/catalogue are implemented; tick-specific DuckDB admission/storage/writer foundations and their documented host tests exist. The pure seven-measurement library passed 23/23 focused synthetic tests, and the complete research suite passed 372/372 in 26.832 seconds at branch HEAD 3c41492 on the pinned Ubuntu host (operator-run, not CI). Production fact ingestion, production DuckDB, complete source-family adapters, full restore/incomplete-file recovery, accepted descriptive LIVE reporting and million-record scale acceptance remain outstanding. The historical 349/349 test result is pinned-host operator evidence at its recorded commit, not a rerun at this document commit.

**Plan:** execute the focused and full tests, then measure memory/runtime before integrating a bounded source adapter. Continue archive recovery and typed source admission in parallel with the unchanged LIVE collection. Run reports only on admitted HFM LIVE XAUUSD records. Preserve source identities, quality exclusions, timestamp uncertainty and explicit coverage denominators. Keep throughput/freshness SLOs unset until measured and agreed.

## 40. Initial pure analysis layer (2026-11-19)

`research/tools/xauusd_market_data/market_analysis.py` implements seven pure measurements. `tests/test_market_analysis.py` contains deterministic synthetic regression tests. Every observation, verified interval, session window and expected bar slot requires an explicit collector run ID. Spread and quote-gap v1 use verified intervals; stale quote age and poll-cadence gaps remain open. Volatility v1 is unannualized tick-update log-return volatility. Absent completed bars are distinguished from observed-but-unusable bars. The module carries formula version, source-set fingerprint, one collector run ID, time basis and valid/excluded/degraded/rejected counts. It rejects mixed runs and keeps time/quality boundaries explicit. Exact contributing source-object/logical-record references are not yet surfaced; row-lineage integration remains open. It has no MT5, archive, SQLite or DuckDB I/O.

**Not yet accepted:** the first pinned-host focused run executed 23 synthetic tests: 21 passed and two test-expectation defects were identified and corrected in the test-only commit; the corrected focused rerun and full suite passed: 23/23 and 372/372, respectively. No CSV/source-family adapters, report CLI, normalized production worker or LIVE descriptive report exist. Inputs are currently materialized in memory, so million-record scale is not accepted. Run focused then full tests, profile memory/runtime and only then add bounded adapters for admitted HFM LIVE XAUUSD evidence. Keep the active collector running.


## 41. First focused analysis-test run (2026-11-19)

The pinned-host focused run executed 23 synthetic tests: 21 passed, with one error and one assertion failure. Both are test defects: the timezone-aware `ClockObservation` must be expected to fail at construction, and the clock fixture's 13:00 local versus 10:00 GMT values imply 10,800,000 ms, not 3,600,000 ms. Keep the DTO's immediate rejection and the analyzer unchanged; correct only the assertions. Focused rerun and full suite remain pending. No LIVE data or active collector state was touched.


## 42. Analysis regression suite accepted; profile before optimizing (2026-11-19)

Pinned-host operator result at 3c41492: focused analysis suite **23/23 passed**; full research suite **372/372 passed in 26.832 seconds**. This is local operator evidence, not CI, and uses deterministic synthetic inputs only. The full count includes the focused module.

Next, profile each analysis entry point independently with deterministic synthetic workloads at 10k, 100k, and then 1m observations subject to measured memory headroom. Capture function wall time and peak RSS separately from input construction, with three fresh-process repetitions and terminal-only results. Review exact-output parity and all quality/provenance denominators before accepting any optimization. Current candidate pressure points include materialized input lists, exact distribution sorting, per-interval grouping and repeated whole-input session scans; measure before refactoring. Do not add source adapters, production database, background worker, parallelism or new dependencies until the baseline establishes what is needed. LIVE collection continues unchanged; only admitted HFM LIVE XAUUSD may be used later for market reporting.


## 43. Synthetic profiler implemented; validate before scale runs (2026-11-19)

The standard-library-only profiler is committed at research/tools/xauusd_market_data/profile_market_analysis.py with eight focused synthetic tests. It profiles all seven analysis functions in fresh subprocesses, by default at 10k and 100k observations with three repetitions. It reports function runtime, input RSS, process peak RSS and output digest to terminal only. One million is an explicit next stage after reviewing smaller-run memory. The operator's first run passed the eight focused profiler tests and completed the 10k/100k three-repeat synthetic profile. A later warning-visible full-suite run exposed unclosed SQLite test-fixture connections and an inconsistent current-RSS/process-high-water comparison. Both defects are corrected at `b0ffda3298ad36441b664c0561fffba62681bd5c`; post-fix focused tests, full-suite validation and profile rerun remain pending. No scale, optimization or market-data claim is accepted.


## 44. Profiler test-resource and RSS repair (2026-11-19)

The first operator host run passed the eight focused synthetic profiler tests and completed the 10k/100k three-repeat profile. A later warning-visible full-suite run exposed unclosed SQLite test connections in three fixture modules and an inconsistent current-RSS/process-high-water comparison. Both defects are corrected at `b0ffda3298ad36441b664c0561fffba62681bd5c`; post-fix focused tests, full-suite validation and profile rerun remain pending. Do not advance to 1m or optimize the analysis formulas until the corrected baseline is accepted. The active HFM LIVE collector remains outside this work.


## 45. Synthetic profile results and final fixture connection repair (2026-11-19)

The post-repair 10k/100k synthetic benchmark completed for all seven descriptive measurements, three fresh-process repetitions each, with stable output digests. At 100k, median wall times ranged from 0.083766 s (tick frequency) to 1.182953 s (volatility); the highest process peak was 163,992 KiB (bar integrity). Peak RSS includes prepared inputs.

The full suite ran **381/381 tests OK** under tracemalloc, but the warning trace found one more leaked test connection in test_interrupted_publication_before_rename. The fixture now closes that connection in finally at commit a3c852d7f8a87f34c9b7089593f21aa59990bad8. The warning-visible rerun subsequently passed 49/49 archive tests and 381/381 complete research tests in 22.747 seconds with no ResourceWarnings (§46). Synthetic profile results do not establish market-data performance, a streaming adapter, million-record scale, or an SLO. Keep the active HFM LIVE collector untouched.

## 46. Final resource-clean host acceptance (2026-11-19)

After fast-forwarding to verified remote HEAD `ca770ef156f918937060119962dce6d4568c8ecb`, the operator reran the focused archive catalogue module and full research suite with `-B -W always::ResourceWarning`.

- Archive catalogue module: **49/49 passed in 0.371 seconds**.
- Full research suite: **381/381 passed in 22.747 seconds**.
- Neither run emitted a ResourceWarning.

The visible malformed-UTF-8 `ERROR run=...` line is expected output from the negative-path ingestion test. It asserts that invalid manifest bytes produce a nonzero dry-run result and no archive; unittest reports the overall suite as OK.

This accepts the research unit tests and SQLite fixture lifecycle at this tested scope. It does not accept production source-ingestion scale, source adapters/row lineage, production DuckDB or worker integration, a LIVE report or any SLO. The 10k/100k synthetic profile is recorded in §45; all seven pure functions have since completed sequential three-repeat 1m synthetic profiles (§48). The active HFM LIVE collector remains outside the test scope.


## 47. First 1m synthetic profile: bar integrity (2026-11-19)

Bar integrity completed three fresh-process runs at one million expected M1 slots. Each run processed 998,002 synthetic bar DTO rows; the fixture deliberately mixes missing expected slots with duplicate/conflicting/invalid bars, so the 1,998 row-count difference is not itself the number of missing bars. Median runtime was **3.496088 s**, maximum process peak RSS **1,320,540 KiB (~1.26 GiB)**, and maximum peak increment **372,968 KiB (~364 MiB)**. All three result digests matched: `faa86fc78bc635353aa064e66659077f5a2331b47b326be6d6c568f3a4f1c0d9`.

The operator's pre-run memory check showed 7.6 GiB available and 1 MiB swap used; all three sequential child processes completed. Proceed with the other six functions at 1m sequentially, after another available-memory check. Do not parallelize. This accepts only the bar-integrity synthetic case, not all-seven 1m scale, HFM data ingestion, production integration or an SLO.


## 48. Seven-function 1m synthetic profile completed (2026-11-19)

All seven in-memory analysis functions completed three fresh-process 1m profiles (21/21 worker runs) with stable per-function result digests. Median runtimes were 0.905 s tick frequency, 1.901 s spread, 2.484 s quote gaps, 11.675 s volatility, 2.099 s sessions, 3.496 s bar integrity and 6.965 s clock consistency. Highest process peak was 1,320,540 KiB for bar integrity; highest analysis increment was 375,204 KiB for volatility. Peak RSS includes prepared inputs. Bar integrity used 998,002 DTO rows against 1m expected slots because its synthetic fixture injects missing, duplicate, conflicting and invalid cases.

This accepts the existing pure API's reproducible synthetic 1m profile only. It does not measure source parsing/archive/database ingestion or production streaming. Exact source-row lineage, bounded adapters, production integration, accepted HFM LIVE reporting and SLOs remain open. The 1m workloads ran sequentially; do not infer that concurrent execution is safe.

 
## 49. Volatility and bar-integrity allocation review: host acceptance PASS (2026-11-19)

Pinned-host evidence after implementation commit `8c5e3364f63ddd4d7a2d57e141351b8801ffc4f7` and regression commit `bc1a50931c14192fcf228c70ecaf233c5ae7fb0e`:

- Focused analysis tests: **24/24 passed**.
- Full research suite: **382/382 passed in 22.759 s**, with `-B -W always::ResourceWarning` and no ResourceWarnings. The visible malformed-UTF-8 ERROR is the intentional negative-path dry-run test.
- All seven 1m functions completed three sequential fresh-process repetitions. Every new digest exactly matches its prior accepted value.

| Function | New median | Maximum peak RSS | Maximum peak increment |
|---|---:|---:|---:|
| Tick frequency | 0.917141 s | 654,452 KiB | 23,368 KiB |
| Spread distribution | 1.990663 s | 774,920 KiB | 143,868 KiB |
| Quote gaps | 2.609296 s | 790,792 KiB | 159,760 KiB |
| Volatility | 11.674689 s | 762,520 KiB | 131,392 KiB |
| Sessions | 2.300134 s | 707,436 KiB | 76,336 KiB |
| Bar integrity (998,002 DTO / 1m expected slots) | 2.804172 s | 1,162,604 KiB | 215,080 KiB |
| Clock consistency | 6.330848 s | 631,252 KiB | 236,612 KiB |

The volatility maximum analysis increment fell **65.0%** (375,204 → 131,392 KiB); runtime remained essentially unchanged. Bar-integrity increment fell **42.3%** (372,968 → 215,080 KiB), peak RSS fell about 12.0%, and median runtime improved **19.8%** (3.496088 → 2.804172 s). This accepts the allocation changes at the tested pure-analysis/synthetic 1m scope only. Inputs remain materialized; no source ingestion, bounded streaming or SLO is accepted.


## 50. Family-specific bounded source-adapter design review (2026-11-19)

**Design only; no non-tick adapter or production orchestration worker is implemented.** The repository already has a strict logical CSV parser, tick-specific catalogue snapshot verifier, source admission state machine, strict tick converter and bounded transactional tick archive callback. tick_archive_writer.py streams/hash-verifies the immutable gzip, validates the accepted raw-byte prefix, appends occurrence-quality/fact batches up to 4,096 and verifies persisted rows within the caller's transaction. This is a tick-only building block, not a production worker wired through ingest.py.

The exact v1.06 collector families are separate contracts: ticks (25 columns), poll metrics (25), quote snapshots (20), clock samples (10), completed bars (12), forming-bar samples (13), sessions (8), symbol specifications (35), events (15), and ordered manifest field,value history. The exporter publishes a separate schema-bound xauusd.market-state.v1 JSON object. Keep exact headers/version, strict field conversion, timestamp basis, nullability and quality policy per family.

For append-aware CSV, the row occurrence key is (source_epoch_id, data_record_ordinal) plus the exact source object/hash provenance. Domain keys such as poll_sequence, batch_sequence, bar open time or spec_fingerprint are not substitutes and must not deduplicate sightings. Forming bars are sampled observations, not completed candles. Manifest is an ordered log, not a last-value dictionary. JSON snapshots use parent object/hash and deterministic JSON Pointer/array index, not invented CSV ordinals.

Use csv_records.py as the only logical-record ordinal authority. Full gzip EOF/CRC, decompressed size, SHA-256, exact header and prefix history remain mandatory. A family-specific converter emits typed observations and ACCEPTED/DEGRADED/REJECTED outcomes; structural source identity/parser failures quarantine the object, while a complete malformed-width logical row can be a rejected occurrence only when ordinal identity is unambiguous and the family contract permits preservation. Never coerce missing data to zero or calculated server time to UTC.

Bounded ingestion means one object stream, one row conversion at a time, no whole-file Python row list, at most 4,096 pending occurrences, sequential Appenders, one owner process and a single transaction for facts, quality, admission events and checkpoint. Keep the current tick callback compatible; define a shared source context only after tests prove it does not weaken tick safety. Start new adapters with poll metrics and events. JSON snapshot adaptation comes last.

The code review also identified redundant preflight I/O: catalogue_snapshot._verify_object() hashes and parses in separate gzip passes before the transactional writer's independent verification pass. Future shared scanning may combine preflight hash and parse while preserving the separate transaction-time TOCTOU/integrity recheck.

Full family contracts, failure matrix, challenge and implementation order are in PRD.md §17.50 and architecture.md §16.8.48. The volatility/bar-integrity allocation changes in §49 passed pinned-host tests and all seven 1m three-repeat profiles with exact digest parity. Volatility's peak increment fell 65.0%; bar-integrity peak increment fell 42.3% and median runtime improved 19.8%.

## 51. Analysis formula audit: preserve v1; add complementary measures deliberately (2026-11-19)

The seven v1 metrics remain unchanged. Tick rate is accepted tick events per verified covered second; spread is ask-minus-bid on valid quote updates with nearest-rank quantiles; quote gaps are inter-arrival times inside verified intervals; sessions use supplied windows and covered time; bar integrity compares completed observations to independently generated expected slots; clock v1 reports raw naive offsets and an endpoint drift estimate.

Realized volatility v1 is (r_i=ln(P_i/P_{i-1})), (RV=sum r_i^2), (sigma=sqrt{RV}). It is unannualized event-time volatility on eligible updates (midquote by default), not a fixed-horizon or annualized estimate. Preserve formula ID `realized-log-volatility-v1`. High-frequency quote noise means this estimate should be compared with a separately versioned fixed-grid midquote RV and, if warranted by data quality, a realized-kernel benchmark. Candidate grid sensitivity: 1 s, 5 s, 15 s and 60 s; stale-quote age must be an explicit parameter and gaps must break the return chain. See PRD.md §17.51.

Clock v1's endpoint drift is only a descriptive estimate; a robust slope such as Theil-Sen is a future candidate, not a silent replacement. No formula or formula-version change is approved until an admitted HFM LIVE sample supports it. Literature: Andersen et al. (2001), DOI 10.1016/S0304-405X(01)00055-1; Barndorff-Nielsen et al. (2008), DOI 10.3982/ECTA6495.


## 52. Poll-metrics and collector-event adapters (2026-11-19)

**Next implementation slice:** ingest only the collector v1.06 append-only CSV families tick_poll_metrics.csv (25 exact ordered columns) and events.csv (15 exact ordered columns). They are operational evidence around the tick collector, not market ticks or signals.

Admission is limited to LIVE / HFMarketsKE-Live2 / XAUUSD runs and two distinct family namespaces with exact filename/header contracts. Both require exact run_id. Poll metrics additionally require symbol=XAUUSD. Event symbol and detail are payload and may be empty; event symbol can contain timeframe labels. Timestamp text keeps its original server-calculated, last-quote, GMT or local basis. No UTC or timezone inference.

Occurrence identity is (source_epoch_id, data_record_ordinal) plus source object/hash provenance. poll_sequence, batch_sequence, event code, time and interval are attributes, never dedupe keys. Each family gets its own typed fact table and quality ledger. Complete semantically invalid rows can be REJECTED occurrences; coherent API/continuity failures and unknown labels are DEGRADED. Structural/header/identity/encoding/gzip/history failures quarantine. A single unterminated final append tail is deferred, not promoted to a fact.

Reuse the logical CSV parser, read-only catalogue and admission state machine. Generalize only the verified-source and family-header seams while preserving the tick writer API/behavior. Use one bounded stream, one conversion at a time, <=4,096 pending rows, sequential Appenders and persisted source/range verification inside the caller transaction. No event bus, plugin framework, mega-table, collector change or production worker.

Tests must prove exact schema and source identity, all collector-v1.06 poll outcomes, duplicate domain values kept at separate ordinals, baseline/no-op/append and prefix checks, rejected/degraded policy, partial-tail handling, malformed-source quarantine, rollback and persisted-row verification. Passing synthetic tests will not constitute LIVE ingestion evidence.


## 53. Poll-metrics/events adapter implementation

The first two non-tick adapters are implemented and have passed pinned-host synthetic regression:

- hfm-mt5-poll-metrics-v1 → tick_poll_metrics + tick_poll_metric_occurrence_quality
- hfm-mt5-collector-events-v1 → collector_events + collector_event_occurrence_quality

They use exact v1.06 ordered headers, run-bound family path contracts and logical CSV ordinals. Poll values are strict typed counts/timing/statuses; empty/error polls remain operational evidence, never ticks. Event code stays open-ended; empty event symbol/detail are preserved, as are source clock bases. Occurrence identity is (source_epoch_id, data_record_ordinal), not poll number, event code or time.

auxiliary_csv_writer.py streams gzip objects, validates complete digest/EOF/CRC and accepted raw prefix, uses a 4,096-row upper bound and sequential Appenders, and verifies persisted quality/fact lineage inside the existing caller-owned transaction. It does not commit or move checkpoints. The legacy tick writer/schema remain separate.

Pinned-host validation is **PASS**: adapter tests **17/17**, catalogue snapshot **31/31**, and complete research suite **399/399**. The catalogue and full-suite runs used `-B -W always::ResourceWarning` and emitted no ResourceWarning. The malformed-UTF-8 ERROR line is expected negative-path output. This accepts synthetic software regression only: no production worker, HFM LIVE ingestion, production research database or LIVE report is accepted. Collector, terminal and Common Files were not touched.

## 54. Poll-metrics and collector-events adapter host acceptance (2026-11-19)

The first two non-tick adapters passed on the pinned host: 17/17 adapter tests (0.671 s), 31/31 catalogue snapshot tests (0.170 s), and 399/399 complete research tests (22.916 s). The catalogue and full-suite runs used `-B -W always::ResourceWarning` and emitted no ResourceWarning. The expected malformed-UTF-8 diagnostic is a negative-path test, not a suite failure.

This is software regression acceptance only. No production worker, HFM LIVE ingestion, normalized production DuckDB, LIVE report or throughput/freshness SLO is accepted. The subsequent callback-dispatch slice and its pinned-host acceptance are documented in §55.

## 55. Source-family writer dispatch implementation (2026-11-19)

The narrow callback selector and six integration tests are committed; pinned-host validation passed on 2026-11-19: **6/6 focused tests in 0.848 s** and **405/405 full research tests in 23.275 s**, using `-B -W always::ResourceWarning` with no ResourceWarnings. The malformed-UTF-8 dry-run diagnostic is expected negative-path output, not a suite failure. Add a small `source_family_dispatch.py` callback selector keyed only by `FactWriteContext.key.source_namespace`: existing tick writer unchanged, poll namespace to its existing typed writer, event namespace to its existing typed writer. The callback keeps the exact `FactWriter(db, context) -> FactWriteResult` shape so `apply_snapshot` and `reconcile_quarantine` remain the transaction owners. Unknown namespaces fail closed; never fall back to ticks.

The schema initializer calls `initialize_state(db)` before the three fact-schema initializers. It opens no database and creates no worker. Six tests cover exact route identity, unsupported namespace, idempotent setup, poll/event baseline+append through `apply_snapshot`, and total rollback after a gzip CRC failure following an Appender flush. The tests were run on the pinned host and passed.

Challenge: filename/payload dispatch, duplicated family converter/table configuration, swallowed errors, separate transactions, or a second checkpoint manager can corrupt provenance or atomicity. Plugin frameworks and multiple writers are overkill. Still missing: a serialized orchestration worker that connects catalogue scans, accepted checkpoints, verified snapshots and `apply_snapshot`; `ingest.py` remains raw archive/catalogue ingestion and is not modified in this slice. See PRD §17.55 and architecture §16.8.53.


## 56. Quote snapshots: next bounded adapter (2026-11-19)

**Next: quote_snapshots.csv only.** The exact v1.06 source is the 20-column `WriteQuoteSnapshot` output, namespace `hfm-mt5-quote-snapshots-v1`. Each row must carry `symbol=XAUUSD`. The file has no in-row `run_id`; its run identity remains mandatory through the verified LIVE / HFMarketsKE-Live2 source path, catalogue run metadata, immutable object and source epoch. The contract/parser must express this explicitly without weakening tick, poll or event row-identity checks.

Use logical CSV ordinal plus source epoch/object/hash as occurrence identity, not poll_sequence. Add a dedicated typed quote table and quality ledger, strict Decimal fields, exact missing-sentinel handling (unavailable tick fields become NULL, never zero prices), preserved future-tick observations as DEGRADED, and raw naive clock strings. Reuse the existing bounded auxiliary writer, source-admission transaction and exact namespace dispatcher; retain the 4,096-row cap, sequential Appenders, prefix/hash/CRC checks and rollback semantics.

**Clock samples are deliberately deferred.** Their ten-column rows have no symbol or run_id. The current catalogue run record does not prove the collector's `configured_symbols`. First validate ordered manifest history and prove the exact run is configured for XAUUSD only; then admit clock samples. Do not infer scope from filenames or directory names.

This is design-only until the quote adapter code and tests land. Synthetic test acceptance will not establish LIVE ingestion, production-worker operation, normalized production data, a descriptive LIVE report or an SLO. See PRD §17.56 and architecture §16.8.54.


### Quote adapter implementation status

The v1.06 quote adapter maps exactly the 20 source columns; run identity resolves through the source-epoch foreign key to the verified source path, not a fabricated CSV field. After the dispatcher namespace-import fix at `4d7c1513789746cb79807a935571305a820285e3`, pinned-host validation passed: quote tests 14/14 (1.348 s), dispatcher tests 6/6 (0.700 s), and full warning-visible research suite 419/419 (23.003 s). No ResourceWarning appeared. The malformed-UTF-8 diagnostic was expected negative-path output. This is synthetic software acceptance, not LIVE ingestion.


## 57. Quote-snapshot adapter host acceptance (2026-11-19)

At corrected branch HEAD `4d7c1513789746cb79807a935571305a820285e3`, pinned-host tests passed: quote adapter **14/14**, dispatcher **6/6**, complete research suite **419/419** in 23.003 s. All commands used `-B -W always::ResourceWarning`; none appeared. The malformed UTF-8 `ERROR` diagnostic is expected negative-path test output. This accepts synthetic adapter behavior and dispatcher compatibility only, not HFM LIVE ingestion, production worker/database, report or SLO.

Clock samples remain blocked until an ordered manifest-history adapter proves each run's exact `configured_symbols` set is XAUUSD-only. Preserve the manifest as an ordered two-column history with explicit repeated-key semantics; do not collapse it into a last-write-wins dictionary.


## 58. Ordered manifest history: next source-family design (2026-11-19)

Next implement only the v1.06 run-local `manifest.csv`: exact `field,value` header, no row-level run_id/symbol, path-bound run identity, ordered source occurrences by `(source_epoch_id, data_record_ordinal)`. Preserve repeated keys. Never flatten to a last-write-wins dictionary.

Validate collector name/version, run_id against the path, LIVE mode, exact HFM server and `configured_symbols`. Only a parsed one-symbol set `{"XAUUSD"}` plus a valid lifecycle containing RUNNING can produce VERIFIED_XAUUSD scope. `run_status` is STARTING→RUNNING→STOPPED, or STARTING→FAILED_NO_SYMBOLS/FAILED_TIMER; a partial STARTING prefix is PENDING. Preserve numbered `tick_stream_state_<symbol>_<transition>` history, final status/cursor pairs, unknown keys as DEGRADED and raw naive clocks. Identity/lifecycle contradictions never authorize clocks.

Persist raw manifest facts and quality separately from a source-epoch-linked run-scope projection. A future clock adapter must require that projection's epoch equals the manifest path control's current active epoch and that the path is not quarantined. Unknown/partial manifests cannot establish symbol scope.

Reuse the existing bounded writer and caller-owned admission transaction. Test strict header/path identity, configured-symbol edge cases, lifecycle/repeat-key rules, partial snapshots, append/CRC rollback and fail-closed clock-scope lookup. No clock route, production worker/database or LIVE ingestion until manifest and clock gates are separately accepted. See PRD §17.58 and architecture §16.8.57.


## 59. Manifest-history adapter pinned-host acceptance (2026-11-19)

Code head `d24705e90f03df6663a780325cc91e40b45b7b4a` adds the fifth exact writer, root-level run-bound `manifest.csv` contract, ordered field/value facts and quality, plus a derived scope projection tied to the active source epoch/checkpoint. Exact identity and XAUUSD-only configuration plus valid RUNNING lifecycle are required. Duplicate singleton keys, invalid lifecycle/transition history and unconfigured tick-state symbols fail closed. Unknown and malformed-but-readable optional entries remain DEGRADED raw evidence.

The cross-family helper requires exactly one exact run-local manifest path in ACTIVE control state, no quarantine, and matching active epoch/object/SHA/record count between projection and checkpoint. It is ready to serve as a prerequisite for a future clock adapter; no clock route is registered.

**Pinned-host validation PASS:** manifest tests 24/24 (1.666 s), dispatcher 6/6 (0.713 s), complete warning-visible research suite 443/443 (23.809 s), at branch HEAD `d0c8e2e0fa69a02dbc096bb7ebeaaa693e4393e4`. No ResourceWarning appeared; malformed UTF-8 diagnostic was expected negative-path output. This accepts synthetic software behavior only, not HFM LIVE ingestion, clock records, production worker/database or SLO.


## 60. Manifest adapter host gate (2026-11-19)

The pinned Ubuntu host passed 24/24 manifest tests, 6/6 five-family dispatcher tests and 443/443 complete research tests in 23.809 s using `-B -W always::ResourceWarning`, with no ResourceWarning. The expected malformed-UTF-8 fixture diagnostic does not indicate failure. Clock samples remain unregistered; future clock admission must call the current-active-manifest scope helper inside the source-admission transaction. No LIVE ingestion or production acceptance is implied.


## 61. Clock samples: implementation staged, host validation pending (2026-11-19)

Implement only clock_samples.csv next. Exact ten-column v1.06 contract from WriteClockSample: poll_sequence; server_time_calculated; last_quote_server_time; gmt_time; local_time; calculated_server_minus_gmt_seconds; last_quote_lag_ms; clock_quality; terminal_connected; terminal_trade_allowed. The row has no run_id or symbol, so the adapter must require the currently active, non-quarantined VERIFIED_XAUUSD manifest projection inside the same source-admission transaction.

Bind each clock source epoch immutably to the manifest source epoch and record the initial manifest object/SHA/count as provenance. On every append, revalidate that the current projection matches its current checkpoint and that its epoch is still the bound epoch. Hash/count may evolve within that same append-only manifest epoch; a new/reconciled epoch or lost scope fails closed. Preserve timestamps as raw naive strings. TimeCurrent in OnTimer is the last quote time from any Market Watch instrument, not guaranteed XAUUSD; the clock row is run-level operational evidence. Validate only the exact source arithmetic and its 5,000 ms label rule. Do not convert to UTC/Nairobi or imply workstation/server clock authority. terminal_trade_allowed is evidence only.

The typed clock facts, quality ledger, immutable manifest-epoch binding and sixth dispatcher route are now committed through code head `842b2732440d33c561f23de450aeef86436d24ce`. The manifest projection can evolve within the same source epoch; each clock append revalidates the current projection/checkpoint and requires that same bound epoch. A changed epoch or lost scope fails closed. Missing or altered binding metadata also fails closed. poll_sequence is not a key but persisted values must strictly increase (gaps allowed). **Host validation pending:** 15 focused clock tests, six dispatcher tests and the complete warning-visible suite must run on the pinned host. The previous 443/443 result predates this adapter. No LIVE clock ingestion, production worker/database or SLO is claimed. See PRD §§17.61–17.62 and architecture §§16.8.60–16.8.61.


## 62. Clock-sample adapter staging

Code is registered as the sixth source family; 15 focused synthetic tests have been added but are not yet pinned-host evidence. Run the clock, dispatcher and complete warning-visible test gates. No clock records have been ingested from HFM LIVE.


## 63. Clock-sample adapter pinned-host acceptance (2026-11-19)

The operator pulled fix commit `ad0054dafbdaa0c47c0822518380f20005dda938` after the first pinned-host run exposed a DuckDB unfinished-result error on the existing-manifest-binding append path. The adapter now drains the binding and sequence query results before Appender use and rejects duplicate bindings.

**Pinned-host gates passed:** clock adapter **15/15** (1.604 s); six-family dispatcher **6/6** (0.769 s); complete warning-visible research suite **458/458** (27.697 s). Commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 error is expected negative-path fixture output. The full suite ended `OK`; exit code 0.

This accepts synthetic adapter behavior only. It does not prove HFM LIVE clock ingestion, XAUUSD quote freshness, production-worker operation, a production normalized store, a descriptive LIVE report or any throughput/freshness SLO. Clock samples remain run-level evidence because `TimeCurrent()` in the collector timer can reflect any Market Watch instrument. No live collector or raw archive was modified.


## 64. Completed bars and forming-bar samples: next source-adapter slice (2026-11-19)

Implement two separate v1.06 source families, not one candle table:

- **Completed:** `bars_XAUUSD_PERIOD_<TF>_YYYYMMDD.csv`, exact 12-column header. Supported TFs: M1, M5, M15, H1 and H4. Run-folder ID, filename timeframe/date and every row's XAUUSD/timeframe/bar-open date must agree. `CopyRates` shift 1 plus synchronized history emits closed bars. Preserve `is_completed` and `is_historical_seed`; seed status is not proof of complete historical coverage. Source identity is epoch + CSV ordinal; the semantic bar key is not unique across runs.
- **Forming:** exact run-root `forming_bars.csv`, exact 13-column header. `CopyRates` shift 0 emits current unfinished-bar states. Rows are sparse/change-triggered because the collector suppresses unchanged OHLC/volume/spread signatures. They are not a fixed-cadence series, and cannot satisfy completed-bar coverage. Preserve repeated bar-open times and every CSV ordinal.
- Keep raw naive server times and exact Decimal/integer values; never infer UTC or XAUUSD quote freshness from `TimeCurrent`, which can reflect any Market Watch instrument.
- Separate fact and occurrence-quality tables/writers; reuse the existing bounded writer, admission transaction and dispatcher. Enforce completed-bar per-file chronology and filename/row identity; do not impose global timestamp ordering on interleaved forming samples.
- **Plan challenge:** do not merge the two semantics, deduplicate sightings, treat seed data as full history, infer cadence from forming gaps, add MQL fields or create a generalized candle framework.

Synthetic gates: exact MQL header/path parity, run binding, XAUUSD/timeframe/date checks, five timeframes, OHLC and scalar validation, completed chronology/rollback, seed flag, sparse forming/interleaving/duplicate occurrence behavior, CRC/prefix rollback, baseline/append/no-op, dispatcher and full warning-visible suite. This stage does not authorize LIVE ingestion, production worker or SLO. See PRD §17.64 and architecture §16.8.63.


## 65. Bar adapter implementation status (2026-11-19)

Completed-bar and forming-bar adapters are implemented and routed through the eight-family dispatcher. New files: `completed_bars_storage.py`, `forming_bar_samples_storage.py`, `tests/test_bar_source_adapters.py`. Contracts, exact XAUUSD path binding and MQL header-parity rules are in §64 / PRD §17.64. Completed rows enforce filename date/timeframe and source chronology; forming rows retain sparse/interleaved occurrences without cadence assumptions.

**Pinned-host synthetic acceptance PASS (2026-11-19):** completed/forming adapter tests **16/16** (1.186 s), eight-family dispatcher **6/6** (0.912 s), complete warning-visible research suite **474/474** (30.472 s); exit code **0**, no ResourceWarning. The malformed-UTF-8 diagnostic is expected negative-path fixture output. This is operator-run host evidence, not GitHub CI, and does not prove LIVE ingestion, production worker/database/report or SLO acceptance. See PRD §17.65 and architecture §16.8.64.



## 66. Sessions and symbol specifications: next adapter design (2026-11-19)

Implement two separate v1.06 source families, each bound to the exact HFM LIVE / HFMarketsKE-Live2 / XAUUSD run and exact row symbol:

- **Sessions:** run-root `sessions.csv`, exact 8-column header, quote and trade schedules kept separate, seven MQL weekday tokens and zero-based per-day session indices. The numeric `from_seconds_after_midnight` / `to_seconds_after_midnight` values must be preserved as BIGINTs exactly as emitted. MQL5 documents seconds from midnight with date ignored and shows an end at `00:00`; the adapter must not rewrite this as `86,400` or invent a next-day marker. `from_hhmm`/`to_hhmm` remain separate display fields. It is a startup schedule snapshot, not observed market activity. Header-only/sparse rows do not prove the market is closed or that schedule retrieval was complete.
- **Symbol specifications:** run-root `symbols.csv`, exact 35-column header. Rows are written at RUN_START and when the selected specification fingerprint changes, not at fixed cadence. Preserve all occurrences, reason, 64-hex fingerprint and exact decimals. The fingerprint is opaque: its inputs include properties absent from the CSV and exclude some visible dynamic fields. Do not recompute it from the row or use it as an archive hash.
- Keep TimeTradeServer, TimeCurrent and symbol-specific MqlTick.time separate. Empty Bid/Ask/quote-time fields are NULL only when `has_tick=false`; never turn them into zero. Do not infer UTC or use this file as a periodic quote/tick-value feed.
- Add separate typed fact/quality tables and dispatcher routes. Identity is source epoch + logical CSV ordinal, never a session slot or specification fingerprint. No collector change, LIVE ingestion, production worker/database or SLO is authorized.

Challenge: never replace numeric bounds with display HH:MM, rewrite a source `00:00` as `86,400`, infer a next-day marker or derive duration without a declared wrap rule, equate midnight with a zero-duration schedule,  conflate quote/trade schedules, infer market activity from a schedule, apply future specifications retrospectively, treat a fingerprint as a visible-row hash, or merge the different clocks. See PRD §§17.66–17.67 and architecture §§16.8.65–16.8.67.



## 67. Session and symbol-specification adapters staged (2026-11-19)

Two separate v1.06 families are implemented and registered: run-root `sessions.csv` (8 columns) and `symbols.csv` (35 columns). Each has typed facts, occurrence quality and source-ordinal identity; both use the shared bounded transactional writer. The test module covers exact collector headers/path binding, raw midnight-end session semantics, specification decimals/enums/has_tick nullability, opaque fingerprints, append/no-op and CRC rollback. **Pinned-host verification is pending**: focused adapter, ten-family dispatcher and full warning-visible suite must pass. The previous 474/474 result predates these families. No LIVE admission, collector change, production worker/database or SLO is authorized. See PRD §17.67 and architecture §16.8.67.


## 68. Session and symbol-specification adapters: pinned-host acceptance (2026-11-19)

At tested branch code head `2c1396f85f97ed4b177af0dab658d897890c6ff7`, the operator passed the focused session/specification module (**18/18**, 1.877 s), ten-family dispatcher (**6/6**, 0.912 s) and complete warning-visible research suite (**492/492**, 31.654 s). All commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The expected malformed-UTF-8 negative-path diagnostic was printed, the full suite ended `OK`, and exit code was **0**.

This accepts synthetic adapter and dispatcher behavior only. It does not prove LIVE ingestion, schedule completeness, quote freshness, a production worker/database/report or an SLO. No collector, terminal, Common Files, raw archive or production research database was modified. Full record: PRD §17.68 and architecture §16.8.68.

## 69. JSON snapshot lineage: design accepted, implementation not started (2026-11-19)

The next source is the independent `xauusd.market-state.v1` JSON exporter, not a CSV family. SQLite `snapshot_objects` supplies the immutable parent identity: deterministic object ID from snapshot ID + SHA-256 of the uncompressed payload, canonical digest-named gzip path, and null `run_id`. Validate the actual gzip bytes, strict JSON, schema and publisher semantic contract; do not parse the opaque exporter-run suffix or invent a parent-to-parent snapshot chain.

The planned DuckDB shape is `snapshot_object_facts` plus `snapshot_json_occurrences`. Child identity is parent object ID/hash + RFC 6901 JSON Pointer + zero-based array index; forming-bar singleton objects use the pointer with a null index. Preserve every schema-defined array occurrence, nested references and Decimal values. Run existing publisher/schema validation first, then parse the same verified bytes a second time with Decimal for lossless child serialization, because the current publisher semantic quote validator expects Python int/float. The original archive bytes remain authoritative. One caller-owned transaction writes parent and children; no CSV epoch/ordinal or dispatcher route is added.

**Status: design documented; implementation and pinned-host validation pending.** Full failure matrix and test gates: PRD §17.69 and architecture §16.8.69. This does not authorize LIVE ingestion, a production worker/database, report or SLO.

## 70. JSON snapshot lineage: implementation and pinned-host acceptance (2026-11-19 / 2026-11-20)

New `json_snapshot_storage.py` verifies read-only LIVE catalogue rows and their original gzip payloads, then writes one `snapshot_object_facts` parent plus RFC 6901 / zero-based-index child occurrences into `snapshot_json_occurrences`. It preserves all v1 arrays recursively, nested open-shaped event values, exact Decimal tokens and five forming-bar singleton pointers. Parent and child persistence is caller-transaction-owned; the adapter is not routed through the CSV dispatcher.

Twenty-five focused synthetic tests cover the object/archive contract, pointer lineage, nested arrays, replay/conflict, finite-float serialization and rollback. The writer checks `txid_current()` to refuse autocommit and require one explicit caller transaction. **Pinned-host synthetic acceptance PASS:** 25/25 focused tests and 517/517 complete research tests passed; exact timing and scope are recorded in Section 72. No LIVE rows were normalized, no production worker/database was used, and no exporter/collector source or archive was changed. Full contract and acceptance: PRD §§17.69–17.72 and architecture §§16.8.69–16.8.72.


## 71. JSON snapshot extractor float compatibility fix (2026-11-20)

The first pinned-host run exposed one failure in the forming-bar test: the direct extractor received ordinary Python floats, while its serializer accepted only Decimal and integers. The extractor now supports finite float JSON numbers and rejects non-finite floats. The production archive path still reparses verified payload bytes with Decimal, preserving exact numeric tokens. A regression test was added; focused count is now 25. **Pinned-host focused and full-suite reruns passed:** 25/25 focused and 517/517 complete research tests; evidence is in Section 72.


## 72. JSON snapshot lineage adapter pinned-host acceptance (2026-11-20)

At tested code head `d530e192c1a0a38f3e729479252f6e2be47fea40`, the pinned Ubuntu host passed **25/25** focused JSON lineage tests (5.480 s) and **517/517** complete research tests (36.127 s), using `-B -W always::ResourceWarning`. No ResourceWarning appeared. The malformed-UTF-8 diagnostic was expected negative-path fixture output. Exit code **0**. This is operator-run synthetic acceptance, not CI or LIVE ingestion/production-worker acceptance. No LIVE snapshots or production data stores were changed. Serialized worker and LIVE admission remain separate gates.

**Repeat host verification after documentation-only pull (2026-11-20):** The operator then pulled branch HEAD `e25acbaaa0bbf86f99ad10047dd96c3c6b759c8f` and reran both gates. The implementation and test file blob hashes were unchanged from tested code head `d530e192c1a0a38f3e729479252f6e2be47fea40`. The focused module again passed **25/25** in **5.711 seconds**; the complete research suite again passed **517/517** in **37.276 seconds**. Both commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared, the malformed-UTF-8 diagnostic remained expected negative-path output, both suites ended `OK`, and exit code was **0**. This is a repeat of the same code-level synthetic acceptance after a docs-only update, not a new code change or LIVE/production validation.



## 73. M11.1 serialized normalized-ingestion worker design audit (2026-11-20)

**Design only; no worker code or LIVE ingestion.** Existing primitives are accepted but not orchestrated:

- CSV: read-only `catalogue_snapshot.build_path_snapshot()` → `source_admission.apply_snapshot()` → explicit ten-family `source_family_dispatch`. Admission owns the CSV path transaction; the worker must not wrap it.
- JSON: bounded read-only snapshot inventory → `build_snapshot_projection()` → one worker-owned transaction around `write_snapshot_projection()`. JSON remains separate from the CSV dispatcher.
- One finite process, one DuckDB writer lock, one connection, one object at a time; no queues, parallel writers or daemon. Per-path CSV checkpoints and immutable JSON parent rows are the durable progress authorities.
- Manifest must precede clock samples. Quarantines/reconciliation remain operator-controlled. Raw `ingest.py` stays separate.

**Blocking gaps:** bounded read-only CSV path inventory; keyset-paged JSON catalogue reads (current reader materializes up to 500,000 rows); public consistent admission-state lookup; generalized catalogue-integrity quarantine beyond tick files; combined schema preflight/init for CSV + JSON. Existing subprocess tests exercise primitives, not an integrated worker.

Next: implement and test those prerequisites, then a one-shot worker on disposable file-backed DuckDB. Prove baseline/append/replay, pre-COMMIT and post-COMMIT crash recovery, partial-tail DEFER, quarantine, bounded resource behavior and independent rebuild. No production database or LIVE admission is authorized. Full challenge: PRD §17.73 and architecture §16.8.73.


## 74. M11.2 serialized-ingestion prerequisites (2026-11-20)

**Implementation and pinned-host synthetic validation accepted (operator-run, 2026-11-20; code head `f03ea2d`).** Added bounded CSV inventory (512/page, manifest before clock), keyset JSON catalogue paging (256/page), a public consistency-checking admission-state reader, typed integrity-only quarantine for all ten CSV families, and a separate versioned schema initializer/preflight for all CSV plus JSON tables. Transient catalogue availability/I/O failures are not quarantined. The worker must use page APIs, refuse missing/uninitialized databases, and never initialize schema itself.

Pinned-host results: M11 prerequisites **14/14** (0.718 s), JSON storage **28/28** (6.707 s), complete research suite **534/534** (44.161 s). Commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. Expected malformed-UTF-8/dry-run negative-path diagnostics were printed by the full suite, which ended `OK`. Focused counts are included in the complete count. This accepts only the M11.2 synthetic prerequisite slice, not worker orchestration, LIVE ingestion or production-database use. Full detail: PRD §17.74 and architecture §16.8.74.


## 75. M11.3 one-shot normalized-ingestion worker plan (2026-11-20)

**Worker/CLI design only. Schema and JSON failure-class prerequisites are committed; pinned-host validation is pending.** M11.2 previously passed at code head `f03ea2d`: 14/14 M11 tests, 28/28 JSON storage tests and 534/534 complete research tests. Those counts predate the new prerequisite code.

The pinned-host memory probe measured DuckDB 2.0.0, 29 exact main tables including the marker, 342 columns and 514 constraints (306 NOT NULL, 152 CHECK, 29 PK, 24 FK, 3 UNIQUE). `duckdb_constraints()` did not expose `is_deferred`. Schema v2 now checks live and stored metadata against fingerprint `094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`, rejects v1 and refuses automatic migration. JSON catalogue/archive transient failures now have typed `SnapshotLineageError` subclasses; missing archives and integrity contradictions remain non-retryable. New regression tests passed on the pinned host at branch head `95bbf158db37800e071c6839d91e395f613a0454`: DuckDB runtime 2.0.0, M11 prerequisites 15/15, JSON storage 32/32 and complete research suite 539/539. No ResourceWarning appeared; expected malformed-UTF-8 negative-path output was observed. This closes the prerequisite validation gate only.

Worker: one explicit-path CLI, exact LIVE / HFMarketsKE-Live2 / XAUUSD scope, one process lock, one DuckDB connection, bounded CSV pages followed by bounded JSON pages, one object at a time. CSV transaction remains inside `apply_snapshot()`; JSON gets one worker-owned parent/children transaction. Manifest opens the clock gate only after BASELINE/APPEND/NOOP plus a current verified scope; DEFER or failure blocks clock. Keep one current-run gate across pages, not an unbounded run-ID dictionary. Treat ClockManifestScopeError as retryable; manifest-epoch changes and poll-sequence regressions require operator review. Page failures stop their stream; independent streams may continue if the database is healthy.

Exit contract: 0 complete, 1 integrity/policy incomplete, 2 retryable/deferred, 3 fatal. DEFER is never success. Summary only to terminal; no logs or persistent cursor.

Acceptance requires real subprocess tests against disposable SQLite/gzip/DuckDB fixtures, ten-family dispatch, page-boundary manifest gate, error classification, replay, DEFER, quarantine and SIGKILL on CSV/JSON before and after COMMIT. Independent rebuild equivalence, resource profiling and SLO remain later gates. No LIVE ingestion, production DB, scheduling or trading is authorized. Full plan/challenge: PRD §17.75 and architecture §16.8.75.

## 76. M11.3 one-shot normalized-ingestion worker staged (2026-11-20)

Worker module and 14 dedicated tests are committed at `0181d129475cdc13c866827a3a08aac85c4a2d87`; worker host validation is pending. It requires explicit catalogue/archive/database paths, refuses to create a missing DB, holds one writer lock/connection, preflights schema v2, and runs bounded CSV then JSON sweeps. Existing CSV admission and JSON transaction ownership are preserved. Current tests cover tick CSV baseline/replay, JSON insert/replay, CLI, schema-v1 refusal, missing DB, manifest gate page/run boundaries, and SIGKILL before/after CSV/JSON COMMIT followed by restart.

**Known test coverage gap:** worker-specific end-to-end subprocess tests currently exercise the tick CSV route only. Ten-family dispatcher parity has separate tests; integrated worker routing for the other nine families, worker-level DEFER/quarantine/page-error and exit-precedence cases still need explicit coverage. Do not treat the worker as accepted yet. Pull and run focused worker tests plus the complete warning-visible suite on the pinned host. No LIVE ingestion, production DB, Common Files access, scheduling, reporting or trading is authorized. Independent rebuild, restore and resource-profile gates follow synthetic worker acceptance.


## 77. M11.3 worker orchestration acceptance hardening (2026-11-20)

Initial worker synthetic acceptance passed at branch head `90d3a9dab2bc52a3f6617b68dc69dbe52a330e79`: worker tests **14/14**, full research suite **553/553**, DuckDB 2.0.0, no ResourceWarning. This covers tick CSV and JSON insert/replay, manifest gate page/run boundaries, CLI/schema guards and CSV/JSON SIGKILL before/after COMMIT.

Remaining worker-specific gates: one real disposable SQLite/gzip/DuckDB worker run for all ten exact CSV families, including verified manifest before clock; explicit DEFER/no-checkpoint-advance; typed catalogue-integrity quarantine/readback; transient errors never quarantine; CSV/JSON page-failure isolation vs unexpected fatal stop; JSON archive-transient classification; and exit precedence 3 > 1 > 2 > 0. The current dispatcher route map and per-adapter tests do not substitute for worker-level inventory-to-persistence integration.

Use canonical adapter headers/row builders, exact LIVE / HFMarketsKE-Live2 / XAUUSD scope and synthetic fixtures only. A mocked DEFER result proves classification only, not source-admission partial-tail behavior; prefer a real partial-tail append. Page errors have no safe continuation cursor. Never quarantine transient I/O or continue after an unknown transaction outcome.

After implementation, require focused worker, dispatcher and full pinned-host warning-visible suite results before acceptance. Independent rebuild, restore/reopen and resource profiling remain separate later gates. No LIVE admission, production database, scheduling, reporting or trading is authorized. Full design/challenge: PRD §17.77 and architecture §16.8.77.



## 78. M11.3 expanded worker coverage — pinned-host synthetic PASS (2026-11-20)

At branch HEAD `682f03e4243b32c0e2f257f4eba051074e5955fa`, DuckDB 2.0.0 verified; isolated DEFER regression **1/1** (0.370 s), worker **26/26** (14.633 s), ten-family dispatcher **6/6** (1.154 s), complete warning-visible suite **565/565** (64.599 s). No ResourceWarning appeared. The partial-tail test-only correction is commit `0eeeaf97deaa556511b9f1583032f38129a0a020`; production validation is unchanged. Full details: PRD §17.78 and architecture §16.8.78.

The PASS covers synthetic ten-family worker integration, manifest-to-clock gate, real partial-tail DEFER/checkpoint preservation, typed quarantine, transient non-quarantine, page isolation/fatal stops, replay and CSV/JSON SIGKILL boundaries. It is operator-run software evidence, not CI or LIVE ingestion.

Next: independent clean-room rebuild equivalence (facts, occurrences, quality, provenance, JSON lineage and state), fresh-file restore/reopen, then pinned-host bounded-resource/runtime profiling and a separate cadence-derived confirmatory SLO. No LIVE ingestion, production DB, MT5/Common Files access, scheduling, reporting or trading authorization.


## 79. M11.4 combined schema-v2 recovery/equivalence design (2026-11-20)

M11.3 synthetic worker PASS is recorded in §78. The existing `profile_tick_archive_writer.py` is tick-only: its source selector, rebuild writer and exact table comparator omit the other nine CSV families and JSON parent/child lineage. Do not reuse its result as whole-store evidence.

Next design-first gate: inventory every schema-v2 table/key/generated ID/volatile timestamp; build a disposable synthetic catalogue/archive fixture covering all ten CSV families plus JSON; create a source-built DB, DuckDB EXPORT/IMPORT restore and a third clean-source rebuild; compare exact canonical row values, Decimal/provenance/ordinals/quality/JSON lineage and schema constraints; reopen in separate processes and prove replay NOOP/lock reacquisition. A fresh rebuild with the same worker proves source reproducibility, not independent parser correctness. No production code or LIVE source work until the comparison matrix is reviewed. Full challenge: PRD §17.79 and architecture §16.8.79.


## 80. M11.4 table identity matrix and build protocol

Schema v2 is 29 tables: four admission-state, twenty CSV fact/quality, two manifest/clock dependency, two JSON lineage and one marker. Canonical rebuild comparison maps generated source epochs/decision events by namespace/run/path and semantic event identity, and normalizes only system timestamps (`opened_at`, `closed_at`, `updated_at`, `occurred_at`, `bound_at`, `initialized_at`). CSV facts/quality, raw timestamps, hashes, ordinals, Decimals, manifest binding, JSON object IDs/pointers/indices/values remain exact. Import comparison is stricter: every row and constraint must be exact with no normalization. Duplicate event mappings fail closed.

First implementation: disposable fixture with all ten CSV families plus rich JSON; worker-built DB1; DuckDB EXPORT/IMPORT DB2; clean-source worker rebuild DB3; schema/constraint and all-29-table comparisons; negative comparator probes; separate-process writer/read-only/writer handoff; worker replay NOOP; source-hash and scratch cleanup checks. Record synthetic RSS/time/DB sizes without claiming an SLO. A rebuild with the same worker proves source reproducibility, not independent parser correctness.

Cadence SLO comes later from a separately reviewed exact HFM / LIVE / HFMarketsKE-Live2 / XAUUSD population and measured poll/batch/archive/JSON arrival plus end-to-end resource data. No numeric target from synthetic data or nominal timer. Full matrix and challenge: PRD §17.79 and architecture §16.8.79.


## 81. M11.4 full schema-v2 recovery harness staged — host validation pending

Test-only module `tests/test_normalized_store_recovery.py` stages one disposable integration test: ten CSV families + rich JSON fixture; worker-built DB1; DuckDB EXPORT/IMPORT DB2; clean-source rebuild DB3; exact restore and canonical rebuild comparison across all 29 tables; data/provenance/quality/JSON drift probes; malformed export and schema-constraint rejection; process writer/reader/writer hash handoff; CSV x10 + JSON replay NOOP; source-hash and scratch cleanup; synthetic timing/RSS/file-size report. No host result is claimed yet.

Rebuild canonicalization maps epoch/event IDs through path/semantic identity (including active epoch and quarantine event references) and normalizes only the declared system timestamp fields. Import comparison remains fully exact. The same worker builds DB1 and DB3, proving source reproducibility, not a second independent parser. Run the focused module plus complete warning-visible suite on DuckDB 2.0.0. Synthetic resource output does not assign an SLO; cadence SLO needs separately reviewed real exact-scope arrival and confirmatory profile data. No LIVE ingestion or production DB authorization. Full detail: PRD §17.79 and architecture §16.8.79.

## 82. M11.4 restore fingerprint failure (2026-11-20)

Pinned-host focused run used code head `78c5c88fe85e236887775ef86e76bbed6c42e686` and DuckDB `2.0.0`. Source-built DB1 passed schema preflight and DuckDB export/import completed. Restored DB2 failed live schema fingerprint preflight before any DB1→DB2 row comparison. The run stopped; DB3 rebuild, negative probes, process handoff, replay, profile and full research suite remain untested in this attempt.

Status: **M11.4 host validation failed / diagnosis pending**. Commit `be577e55a9a04b4d94ad8d2938a923af37d0bcfa` adds that raw source-vs-imported metadata diff to the focused test failure output. It is diagnostic-only and still needs a pinned-host rerun. Do not weaken the contract or treat this as data corruption/row loss without evidence. Keep semantic NOT NULL, PK, UNIQUE, FK and CHECK drift fail-closed.


## 83. M11.4 restore fingerprint correction plan (2026-11-20)

The diagnostic at code head `9a898c3e10f6241f30856c61336b58d89de50c46` reports zero column differences and widespread raw constraint-record differences after DuckDB export/import. `constraint_index` represents a constraint's position in a table definition, so it must not be treated as semantic identity.

The fix keeps the existing pinned v2 DDL hash and all constraint guarantees: build an in-memory reference from the exact checked-in ten-family + JSON schema initializers, verify that reference still produces the old pinned fingerprint, then compare the live columns exactly and compare constraint multisets excluding only `constraint_index`. Constraint type/text/expression, constraint names, affected column indexes/names, FK targets and deferred status remain part of the contract. The recovery harness must use the same canonical constraint representation for DB1/DB2 comparison.

Add positive and negative tests for position-only changes versus semantic constraint drift. Keep the missing `tick_facts.bid NOT NULL` probe rejecting the altered DB. Do not update the fingerprint, marker or schema version. No auto-repair or production migration is authorized.

**Status:** corrective design recorded; implementation and pinned-host rerun pending. M11.4 remains failed until the full focused recovery test and complete warning-visible research suite pass.


## 84. M11.4 semantic constraint correction implemented (2026-11-20)

Implementation: `cc13ae047b0803140122d4cf3cc95a80014721fb`; diagnostic follow-up: `aea3645dd421e5c4ed61e5244477833f4eedca0f`.

Preflight now builds a cached in-memory reference from the checked-in ten-family, JSON and marker DDL. The reference must still reproduce the original pinned v2 fingerprint. Live columns remain exact; constraint multisets ignore only positional `constraint_index`, retaining every other available semantic field. The recovery comparator uses the same representation, and failure diagnostics distinguish raw-position deltas from actual semantic differences. Direct unit coverage exercises position-only equality and semantic-field drift. The v2 version, marker and fingerprint were not changed.

**Pinned-host validation is pending.** Run the focused recovery module and complete warning-visible suite on DuckDB 2.0.0. This is not yet an M11.4 PASS.


## 85. M11.4 pinned-host synthetic acceptance PASS (2026-11-20)

At code HEAD `0e7deedf862d77033d47bce76e5030d740bd7cae`, DuckDB 2.0.0: schema prerequisites **16/16**, focused recovery **1/1**, complete warning-visible research suite **567/567** in 79.112 s. No ResourceWarning appeared.

The recovery harness passed exact DB1→DB2 comparison across **29 tables / 464 rows**, canonical DB1→DB3 and DB2→DB3 comparisons across **29 tables / 464 rows each**, writer-reader-writer handoff for all three databases, and ten CSV NOOP + one JSON NOOP replay on each. Fact/provenance/quality/JSON-child drift, damaged export and schema constraint removal were rejected. Source catalogue/archive remained unchanged; synthetic market observations: zero.

M11.4 synthetic recovery/equivalence is accepted at the tested scope. DB3 uses the same worker/adapter implementation as DB1, so this proves source reproducibility, not independent parser correctness. Cadence/freshness SLO remains unassigned; no LIVE ingestion, production DB or trading authority is implied.

## 86. Six-run HFM LIVE raw archive admission

Read-only audit: six stable HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD runs, 737 CSV files and 415 MB. The batch has 471 uncatalogued paths and seven revision candidates. Four full runs are absent from the existing catalogue. The 27 November run remains excluded because two source files changed during settle checks. The archive command must select exactly the six allowlisted IDs; other discovered directories remain excluded and do not invalidate the batch.

Quality: one malformed events.csv row in the Nov 16 short STOPPED run, five NUL-filled short records in the Nov 16 longer RUNNING run. The generic event-symbol flags were false positives because timeframe events use XAUUSD_PERIOD_* identifiers. Two v1.06 tick streams end STALLED_UNVERIFIED and must not be represented as continuous verified history.

Before raw archival, add an explicit exact run-ID allowlist, strict singleton manifest identity checks, LIVE/server/configured_symbols=XAUUSD enforcement, NUL/row-width quality findings, SHA-256 verification and prefix-based revision classification. Test synthetically before any source write.

Archive only immutable raw CSV bytes and SQLite catalogue metadata. Keep RUNNING runs partial and malformed files degraded. Exclude the changing Nov 27 run. No normalized LIVE ingestion, production DuckDB, worker, report, SLO or trading authority is granted.

## 87. Nine-run raw archival result (2026-12-10)

The original six-run scope is superseded by the exact nine IDs:
`20261116_125446_93500228`, `20261116_125554_93567973`,
`20261118_215514_99190`, `20261118_215906_331088`,
`20261119_114955_50180016`, `20261119_184903_179736`,
`20261127_203034_38833531`, `20261207_222820_108564573`,
`20261210_195054_10760995`.

Existing `ingest.py` ran once: 1,142 stable CSV files / 566,370,934 bytes,
883 NEW objects, 259 skipped paths, and 64 quality findings (exit 1).
Post-audit: 1,154 source objects, 10 snapshot objects, 1,138 UNCHANGED,
4 verified APPEND_ONLY, zero deferred paths, conflicts, integrity failures
or true orphans. Five December 10 files changed while the collector
continued writing; RUNNING remains RUNNING_PARTIAL. No normalized database,
facts, report, SLO or trading capability was created.

## 88. Archive delta and normalized-ingestion blocker — 2026-12-11

The nine-run allowlist was preserved. The supported dry-run measured 1,140
stable and 2 unstable CSV files with zero errors. Two safe replays added
three immutable objects each. Final checks measured 1,160 source objects,
10 snapshot objects, 1,138 unchanged paths, zero archive integrity failures,
zero missing objects and zero true orphans; SQLite integrity was `ok`,
foreign-key check was empty, and free space was approximately 3.8 GiB.

Current APPEND_ONLY candidates are M1 bars (`42f1dd8b...`),
`clock_samples.csv` (`7548a954...`), `forming_bars.csv` (`f12be098...`)
and `quote_snapshots.csv` (`6bbe4b21...`), all in run
`20261210_195054_10760995`. Forming bars and quote snapshots changed during a
five-second check, so their prior immutable revisions remain preserved.
RUNNING remains RUNNING_PARTIAL.

The worker covers all ten CSV families and JSON. Exact-prefix checks and
epoch-scoped logical ordinals prevent duplicate cumulative CSV replay in the
tested contract; quality metadata is retained. Focused tests passed 39/39,
10/10 and 26/26, full tests passed 589/589, and `py_compile` passed.

No `research.duckdb` exists. The docs do not specify its canonical filesystem
path, and the worker refuses missing databases without initialization or
dry-run support. Real normalized ingestion was not executed or accepted.
Next: authorize the path, initialize schema v2, recheck disk, then run worker
acceptance before analysis or Qwen benchmarking.

### 86. Canonical normalized-store preflight — 2026-12-11

Canonical target: `$HOME/jolla-market-research/research.duckdb` (absent; not
created). Read-only measurements: 1,160 CSV source objects, 10 JSON snapshots,
567,130,369 uncompressed CSV bytes, 43,874,661 compressed bytes, and
2,938,549 CSV logical records. SQLite integrity, foreign-key, and
catalogue-referenced gzip hash/size/EOF/CRC checks passed.

The two previously unstable paths were
`20261210_195054_10760995/forming_bars.csv` and
`20261210_195054_10760995/quote_snapshots.csv`; no live Common Files reads
were used. The capacity gate failed closed at 3.8 GiB free because the
available 22.8 MiB/464-row synthetic profile is not a defensible production
projection and the required 1 GiB reserve cannot be demonstrated. Schema v2,
real ingestion and idempotent replay did not execute.

### 89. Canonical normalized schema initialization (2026-12-11)

Canonical target: `/mnt/storage/AI/jolla-market-research/research.duckdb`.
The target was absent before creation. `/mnt/storage` resolves to
`/dev/nvme0n1p6` with filesystem `ntfs3`.

The pinned DuckDB 2.0.0 disposable storage test passed all durability,
reopen, CHECKPOINT, exclusive-writer and cleanup checks in 1.222 seconds.
The repository initializer created a 798,720-byte database. Repository
preflight verified schema version 2, fingerprint
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`, all 29
required tables/constraints, zero normalized fact or lineage rows, and
close/reopen plus CHECKPOINT/post-checkpoint reopen. Free space is
42,508,812,288 bytes.

The complete `test_m11_prerequisites.py` verification module passed 16/16 and both normalized modules
passed `py_compile`. No normalized ingestion occurred. Real worker/replay
acceptance and downstream analysis/reporting remain separate gates.

## 90. Version-bound v1.05 normalized admission — 2026-12-16

A representative compatibility probe checked one sample per registered CSV
family in each of the three STOPPED v1.05 runs. Sampled hashes/sizes, gzip, CSV
parsing and headers passed, with no sampled NUL rows. The complete `events.csv`
in `20261116_125446_93500228` has 20 records; ordinal 3 has 16 rather than 15
fields, and the other 19 records have the expected width. The full 301-path
sweep is still pending, so no all-path pass is claimed. Each v1.05 manifest has 30 records / 28 unique
fields and the exact LIVE / HFMarketsKE-Live2 / XAUUSD / collector 1.05
identity.

Decision: support v1.05 and v1.06 only when `runs.collector_version` from the
read-only catalogue exactly matches the manifest's singleton version. Do not
synthesize v1.06-only tick telemetry for v1.05. Preserve the one malformed
v1.05 event as a `REJECTED` quality occurrence with no fact, only for the exact
run/path/ordinal 3 and exactly one surplus field. All other structural errors
remain fail-closed; schema v2 already supports this without migration.

Planned candidate: four STOPPED runs / 426 current CSV heads. Do not resolve
or ingest the 301 v1.05 paths until their full sweep and anomaly disposition
pass. Five RUNNING runs remain excluded pending a separate partial-snapshot
policy. Validate in a new isolated scratch database; do not change raw archive
or canonical DuckDB.

## 91. v1.05 adapter verification — 2026-12-16

Implementation commit: `3ad3523f668ba875147e83b6135351d468339686`.
Catalogue-version binding, v1.05/v1.06 manifest matching, no fabricated v1.06
telemetry, and the exact one-row REJECTED event policy are implemented.

Focused regression: **160/160 passed across 7 suites**, Python 3.13.18 and
DuckDB 2.0.0. Tests used temporary fixtures only; no user archive or canonical
DuckDB was ingested or modified. The comprehensive v1.05 301-path archive
sweep remains mandatory before selection resolution or batch ingestion.

## 92. Quality-preserving STOPPED-run ingestion decision — 2026-12-16

The corrected v1.05 sweep passed **301/301** current path heads: zero
unexpected structural findings and one exact SHA-bound malformed event row.
Include all current heads from the four STOPPED runs (301 v1.05 + 125 v1.06 =
**426 CSV heads**) rather than rejecting an entire run because a source family
is missing or degraded.

Keep verifiable facts as `ACCEPTED` or `DEGRADED`; keep invalid occurrences
as `REJECTED` with source lineage and no fact. Missing families create no
synthetic data. The three v1.05 populations retain 4,438 partial-copy ticks,
33 paths with zero ticks, and 280,037 ticks with successful verified poll
boundaries and recorded timer-lag evidence. The malformed event remains one
rejected occurrence/no fact.

Resolve the exact 426-head manifest, pass worker `--plan-only` admission,
then ingest with ordinary converters into a new isolated combined scratch DB.
Keep the existing v1.06 scratch and canonical `research.duckdb` unchanged.
The five RUNNING runs remain excluded; canonical promotion is a later,
separate decision.

## 93. Four-run STOPPED scratch ingestion and analysis boundary (2026-12-16)

The exact four STOPPED HFM LIVE / HFMarketsKE-Live2 / XAUUSD runs (426 current CSV heads, collector v1.05/v1.06) were admitted into a new isolated schema-v2 DuckDB scratch profile. Plan-only and actual ingestion succeeded: 426 BASELINE admissions, zero blocked/fatal/integrity/quarantined/deferred/retryable paths. The scratch database contains 29 tables and 289,101 tick facts. The existing v1.06 scratch profile, raw archive and canonical `research.duckdb` were not modified.

Tick quality: 275,522 ACCEPTED and 13,579 DEGRADED (9,141 initial-window-only; 4,438 initial-window plus CopyTicks-error). The 49 collector-event facts have 50 quality occurrences, including one rejected malformed occurrence with no fact. The Nov 18 21:55 run has no tick facts because its only poll returned API error 4022. The Nov 16 run's 4,438 ticks remain degraded after CopyTicks error 4403. The Nov 18 21:59 and Dec 7 runs supply the verified tick streams; initial-window prefixes remain degraded.

Integrity reconciliation: 74,546 of 97,678 poll batches have tick facts and match poll counts/metadata exactly; 23,132 polls explicitly persisted zero rows, with zero unexpected findings. Tick sequences are unique/contiguous per run and timestamps never move backwards. The verified cursor chain has zero invalid transitions. The 74,543 positive-persisted verified polls all advance the millisecond cursor; 23,131 successful verified zero-row polls leave the full cursor pair unchanged and add no interval segment.

Downstream analysis stays per-run. The adapter must validate cursor pairs `(millisecond, occurrence-count)`, then project each advancing verified event-time transition into `[cursor_msc_before, cursor_msc_after + 1)`, merging only within a run. The added millisecond includes the terminal event-time bucket required by the half-open `VerifiedInterval` API. INITIAL_WINDOW, partial/error, capped or unverified transitions are excluded. A future same-millisecond occurrence-only advance cannot be represented by the current interval type and must fail closed for continuity metrics.

The existing analysis library remains pure. The next implementation is a separate read-only DuckDB adapter that produces per-run frequency, spread, quote-gap, volatility, bar, session and clock summaries with quality counts and deterministic source fingerprints. Do not infer UTC/Africa/Nairobi or Asia/London/New York sessions from server timestamps. This scratch result is not canonical promotion, complete-history evidence, an SLO, a strategy/backtest result, a descriptive LIVE report or trading authorization.
