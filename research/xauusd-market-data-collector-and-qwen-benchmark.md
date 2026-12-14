# XAUUSD Market Data Collector, Market-State Schema and Qwen Benchmark

**Status:** Research-only design and implementation record; no broker execution capability. The current HFM LIVE-only parser, archive and data-foundation milestones are recorded in §§11.19–11.45. The only authorized real market-data input is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No other instrument or environment market-data dataset is approved, including any 247-labelled instrument; synthetic fixtures are software tests only. Historical instrument references elsewhere are audit context, not approval. Active HFM LIVE research input remains exactly HFM / LIVE / HFMarketsKE-Live2 / XAUUSD. The 271-object raw archive and ten published LIVE snapshots passed integrity/catalogue verification; all 271 header fingerprints were repaired and independently verified. On earlier baseline commit `e1c113ce0a6ba34669bb25925b93f605e4864ea9`, DuckDB 2.0.0 and the complete 264-test research suite passed on the pinned host. Native gzip CSV ordinality is NO-GO as source identity; strict Python logical-record parsing and separate full-stream gzip integrity verification remain mandatory. Pinned-host synthetic parser-path costs are recorded in §11.20; the reviewed transactional tick-writer design is recorded in §11.22. The typed v1 schema/converter, verified archive descriptor, callback contract and streaming archive writer passed the complete 303-test research unit suite on the pinned host for implementation commit `c606e26fe18e15d6890719dc879581ca26e69372` (13.134 seconds, 2026-11-18). Persistent-process crash/restart, lost-commit-ack replay, writer-lock and persistent process-restart gates are accepted at their tested scope. Optional writer metrics passed pinned-host validation (12/12 focused; 321/321 full suite). The manifest-bound P1 profiler passed its focused tests and synthetic gate, and its real-source three-repetition HFM LIVE XAUUSD baseline profile completed with exact profiled-database export/import and independent rebuild equivalence. The result is P1_PROFILE_COMPLETED_NOT_YET_SLO_ACCEPTED; the cadence-derived throughput SLO, confirmatory run and production fact-store gate remain open. The two-case persistent-file subprocess crash harness passed on the pinned host: 2/2 focused SIGKILL tests in 0.671 seconds and 305/305 full research tests in 13.442 seconds at branch test baseline `0d1cffc` (2026-11-18). The process-level writer-lock and restart/reconciliation gates passed pinned-host validation at their tested scope. The real-source baseline profile is complete; throughput-SLO confirmation and production-worker integration remain open.
**Version:** 0.3
**Branch:** work/xauusd-snapshot-exporter-20261116
**Date:** 2026-11-18
**Scope:** Historical HFM MT5 collector and Qwen benchmark design; the current active research input is HFM LIVE / HFMarketsKE-Live2 / XAUUSD only.

## 1. Decisions in this document

1. The active research source is strictly HFM LIVE / HFMarketsKE-Live2 / exact `XAUUSD`. No other instrument or environment dataset is part of, or authorized for, this workstream.
2. Collection is read-only. The collector has no order, deal, position-modification, pending-order or trade-request API.
3. The collector is a small MQL5 Expert Advisor using a timer and incremental CopyTicks polling. It is not a script that runs once, and it does not treat OnTick as a lossless tick stream.
4. Historical 2026-11-14 collector design only: an earlier allowlist was broader. It is superseded. Current research admission is exact HFM LIVE / HFMarketsKE-Live2 / XAUUSD only; no alternate instrument/environment dataset is authorized.
5. Raw broker/server timestamps remain authoritative. UTC is an explicitly derived estimate backed by clock-offset observations; a single offset is never applied blindly to an entire historical file.
6. Raw ticks and bars are immutable, partitioned files. Python validates, hashes, indexes and compresses closed partitions. SQLite stores manifests and derived research metadata, not a replacement for the raw feed.
7. The model packet is bounded, versioned and provenance-bearing. It exposes measurements as evidence, not as directional gates.
8. Qwen's benchmark uses separate entry and position-management contracts, a frozen challenge set, always-abstain and a simple transparent baseline, three scorecards, and an untouched chronological economic holdout.
9. This work is research instrumentation only. It does not authorize Shadow, Demo execution or Live execution and does not bypass the V29 forensic and product authorization gates.

## 2. Evidence captured from HFM

### 2.1 Demo capture

The first read-only inventory ran against `HFMarketsKE-Demo2`, account currency KES, demo mode, 1:400 leverage and retail hedging. It discovered nine XAU/GOLD name matches. Several were not executable gold spot instruments: `#GoldmanSachs` was a name false-positive, `XAUEUR` is gold quoted against EUR, `XAUUSD.F` was a disabled legacy future with a 10-ounce contract, and `XAUUSD.FIX` had stale history/quotes and was disabled.

On that Demo2 capture, `XAUUSD` and `XAUUSDb` both reported a 100-ounce contract, 0.01 minimum volume and full trade mode. Their sampled spreads differed, but those figures are not promoted to Live assumptions or fixed cost thresholds.

### 2.2 Live capture

The second audit ran against `HFMarketsKE-Live2`, broker entity HFM Investments Ltd, account mode REAL, account currency KES, leverage 1:400 and retail hedging. The terminal reported account trade permission true, expert permission true, but terminal-wide trade permission false. The collector did not change those settings and submitted no trade request.

The Live inventory scanned 147 symbols and found five XAU/GOLD name matches:

| Live symbol | Observed disposition |
|---|---|
| `XAUUSD` | Gold Spot; FULL trade mode; market execution; 100 oz/lot; 0.01 min and step; KES account; USD profit/margin currency |
| `XAUUSD247` | Separate Gold Spot CFD; FULL trade mode; market execution; 100 oz/lot; 0.01 min and step |
| `XAUUSDpro.D` | Historical bars available, but no current tick and trade mode DISABLED at capture |
| `XAUUSD.FIX` | Trade mode DISABLED; last quote dated 2025-12-12; not eligible for live research decisions |
| `XAUEUR` | Gold quoted against EUR; not part of the initial USD gold allowlist |

The two eligible candidates share a 100-ounce contract, 0.01 price tick and 0.01 minimum volume, but they do not share the same margin result. At 0.01 lots, the recorded OrderCalcMargin result was KSh 1,262.30 for XAUUSD and KSh 252.25 for XAUUSD247. At 0.01 lots, a 1.00 USD adverse price move produced approximately -KSh 129.99 in OrderCalcProfit for each. These are point-in-time calculations at the captured quotes and conversion rates, not permanent constants or a risk policy.

The captured spreads were 0.63 price units for XAUUSD and 0.87 for XAUUSD247. Those quotes were not simultaneous: the standard symbol's last quote was Friday 23:59:59 server time, whereas XAUUSD247 had a Saturday 01:42:00 quote. Therefore the two spread numbers must not be compared as if they described the same market instant or session.

The Live calculation file also showed that an OrderCalcProfit/OrderCalcMargin call can return success while producing zero-valued economics for XAUEUR. A success boolean is not sufficient. A risk/economics validator must require finite, nonzero, directionally consistent P&L for a nonzero price move and volume, and a plausible margin result before accepting a calculation.

### 2.3 Evidence limitations

- The raw Live capture is one point-in-time audit, not a statistically representative cost study.
- The 15-minute tick sample is anchored to each symbol's last tick time, not necessarily the audit capture time.
- The Live contract observations are not automatically transferable to Demo2 or another HFM account.
- The XAUUSD247 label does not prove uninterrupted seven-day trading. Its exported session schedule contains daily intervals/breaks and zero/zero weekend rows whose meaning must be verified against observed quotes. Preserve the schedule exactly; do not infer that zero/zero means open or closed without a controlled observation.
- Static symbol margin fields were zero while OrderCalcMargin returned nonzero values for executable instruments. Do not treat the static fields as the complete margin model.
- Commission was not included in the export and remains unresolved.

## 3. Collector architecture

### 3.1 Runtime

A dedicated MQL5 EA is attached to one chart in the existing Wine 10 MT5 terminal. It observes a configured symbol list that must already be selected in Market Watch; the collector does not call SymbolSelect or change Market Watch. It uses OnTimer to poll incremental history. It does not use OnTick as the sole source of tick records: MetaQuotes documents that a NewTick event is not added when another NewTick is queued or being processed, so OnTick is not a guaranteed callback for every market tick.

The initial timer interval is 500 ms. This is a starting measurement setting, not a promise of 2 Hz tick capture. The EA obtains all available events since its per-symbol cursor using CopyTicks(COPY_TICKS_ALL, from_msc, bounded_count), then emits the ordered returned records. The polling interval controls capture delay; it does not downsample the returned tick history when the API returns a complete batch.

CopyTicks synchronizes terminal tick history and can wait during synchronization. A batch is therefore bounded, every call records duration/result/error, and the EA records timer lag, batch-cap hits, cursor stalls and recovery state. A return count equal to the configured cap is not silently treated as a complete batch. The first synchronization is a WARMING state, not part of the clean measurement period.

### 3.2 Cursor and duplicate handling

MqlTick timestamps have millisecond precision, but a timestamp is not a unique tick identifier. The collector must not deduplicate by time_msc alone.

For each symbol, persist:
- last emitted time_msc;
- number of emitted ticks at that exact final millisecond;
- last batch sequence and batch result;
- cursor-overlap validation status.

The next poll starts inclusively from the final millisecond. It skips exactly the already-emitted occurrence count at that millisecond and compares the final previously emitted occurrence's full tick-field signature as a cursor-boundary check. This is a boundary check, not a cryptographic proof of every earlier row in the overlap. It retains multiple events that share a timestamp or have identical price fields. A missing/mismatched boundary, capped batch that cannot advance within one millisecond, or history synchronization error creates an explicit quality event and marks the affected interval incomplete. If a capped same-millisecond batch cannot progress, polling for that symbol pauses for the run rather than looping over duplicates. Never guess or silently discard.

### 3.3 Bars

For each allowlisted symbol, collect M1, M5, M15, H1 and H4. Store completed bars separately from the currently forming bar. A newly completed bar is emitted when its open time advances. On restart, the collector records a new run and a capture gap; it does not silently resume an ambiguous cursor. A bounded CopyRates recovery query may backfill recent completed bars, but any unfilled interval is recorded as a gap.

Preserve OHLC, tick_volume, real_volume, spread and bar-open server time exactly as provided. Do not label broker tick_volume as global or exchange-traded gold volume. Do not synthesize real_volume where the broker supplies zero.

### 3.4 Quote and time observations

Every poll/batch records:
- terminal-connected state and account/server mode metadata that is safe to export;
- TimeCurrent (last quote time), TimeTradeServer (terminal-calculated server clock), TimeGMT and local capture time;
- calculated server-minus-GMT estimate, last-quote lag versus the calculated server clock, observation timestamp and clock-quality label;
- per-symbol latest tick time, poll receive time, quote age and Bid/Ask validity;
- raw MqlTick time, time_msc, flags, Bid, Ask, Last, volume and volume_real.

TimeCurrent is the last known trade-server quote time, not a continuously advancing wall clock when quotes stop. TimeTradeServer is a terminal-calculated server-clock estimate and depends on local computer time; TimeGMT also depends on the computer timezone configuration. Preserve both raw clocks. The difference TimeTradeServer-TimeGMT is a calculated offset estimate, not independently authoritative. Record the lag between TimeTradeServer and TimeCurrent and label the estimate calculated_only unless a recent quote provides a close cross-check. The collector does not claim that this cross-check proves the historical timezone. Derive UTC only when a contemporaneous offset observation is defensible for the tick interval. Record offset changes explicitly. Historical bars/ticks whose historical server offset is unknown retain UTC=null and server time intact until a point-in-time mapping is proven.

Quote freshness is evaluated against the instrument's quote session and observed quote behaviour. No tick during a closed session is not a data failure. A stale quote inside an expected quote session is a separate quality condition. Session API values, including 00:00-00:00 rows, are stored verbatim and empirically verified rather than assigned guessed semantics.

### 3.5 Storage and process boundary

The EA writes append-only CSV chunks under a unique run path in the MT5 Common Files sandbox:

`JollaResearch/HFM/<DEMO-or-LIVE>/<server>/<run-id>/`

Every CSV must be emitted as UTF-8 with an explicit schema header row. The MQL5 writer must request `FILE_ANSI` with `CP_UTF8`; relying on the default Unicode mode creates UTF-16 files that the current UTF-8 ingestor cannot read. Header detection must also recognize a new file that contains only an encoding BOM. Headerless or malformed files are quality failures; the ingestor must not consume the first data record as column names.

The run ID prevents a Live run from overwriting Demo evidence. Account login, account name, password, balance, equity, positions and order history are not exported. Account mode, server, broker company, account currency, margin mode, leverage and terminal permissions may be recorded for provenance.

Files are partitioned by symbol, record type and broker/server date/hour. A manifest records schema version, run ID, collector build, configured symbols/timeframes, server clock observations, file sequence, record counts, dropped/overflow indicators, close status and SHA-256 when the host ingestor finalizes a chunk. A collector restart creates a new run ID. No raw file is overwritten.

An Ubuntu-side Python ingestor:
1. reads only closed or safely shared completed chunks;
2. validates header/schema, monotonic sequences and timestamps;
3. computes SHA-256 before and after copying;
4. preserves original files and creates compressed archival copies;
5. writes run, symbol-specification, chunk, quality-event and measurement metadata to SQLite;
6. refuses to silently accept duplicate run IDs, modified archived chunks or missing sequence numbers.

The current source path is MT5 Common Files in the Wine 10 prefix. The final archive destination must be configured only after checking the actual mounted filesystem and free space. Do not assume an NTFS mount supports the locking/fsync properties required for the future execution ledger. The research archive does not itself implement the execution ledger.

### 3.6 Initial symbol scope (historical; current scope superseded by §11.14)

Initial continuous collection is restricted to:
- `XAUUSD`: HFM standard Gold Spot on the verified Live server.
- `XAUUSD247`: HFM's separately quoted 24/7-labelled gold CFD.

The collector must verify each symbol exists, has a valid current Bid/Ask and a non-disabled trade mode before marking it executable. Collection itself remains read-only and may record a disabled symbol as inventory metadata, but disabled/stale instruments cannot be included in a tradable market-state snapshot. `XAUEUR`, `XAUUSDpro.D`, `XAUUSD.FIX` and other discovery matches stay out of the initial allowlist.

No alias is accepted because its name looks familiar. Each symbol receives a versioned contract fingerprint covering description/path, currencies, contract size, tick size/value, digits/point, volume bounds/step/limit, calculation/trade/execution/filling modes, stop/freeze levels, swaps and quote/trading sessions. A changed fingerprint creates a new specification version and invalidates assumptions that depend on the prior contract.

### 3.7 Raw tick-quality and poll-metrics contract

Collector v1.05 retains all v1.04 tick columns and appends `boundary_status`, `copy_error`, `batch_returned_count`, `batch_fresh_count`, and `batch_capped`. `boundary_status` is `INITIAL_WINDOW`, `VERIFIED`, or `UNVERIFIED`. The first value means no prior cursor existed; it is not a retroactive continuity claim. `VERIFIED` requires the inclusive previous-millisecond occurrence count and final tick signature to match. `UNVERIFIED` means overlap, returned order, or tick timestamp could not be established. A non-zero `copy_error` independently means the call may have returned partial data. These fields are repeated on every fresh row from the batch, even if the batch writes into multiple hourly chunks.

An unverified/partial batch is not discarded: every successfully persisted raw observation is retained and labelled. After persistence, the symbol cursor is paused without advancing. This avoids a subsequent poll writing the same unverified observations again. A capped batch is a pagination boundary; it may continue only when the returned prefix is persisted and the cursor advances safely using the final millisecond plus occurrence count. If the cap does not make cursor progress, the symbol pauses. A batch's metadata must be identical across all hourly files it spans.

The existing `events.csv` fields remain; v1.05 appends `run_id`, `batch_sequence`, `interval_start_msc`, and `interval_end_msc`. Batch-related quality events populate those identifiers. Every invocation of `CopyTicks()`, including no-data and error returns, emits a `tick_poll_metrics.csv` row with request parameters, cursor-before/after, call start/end server-calculated and GMT times, monotonic microsecond start/end/duration, returned count, error, API status, boundary status, cap state, rows persisted, and outcome.

The Python ingestor performs cross-file validation only after every tick chunk in the run is stable. It checks that tick sequence numbers are strictly consecutive across chronological hourly chunks for each symbol, timestamps never move backwards, and repeated batch metadata remains consistent when a batch crosses files. It persists run-level issues separately in SQLite and degrades archived tick chunks for an affected symbol. A batch marked `UNVERIFIED` or with a non-zero CopyTicks error cannot be admitted as fully valid input. v1.04 files without v1.05 fields remain ingestible as legacy/unclassified; absence of new fields is not silently rewritten into a verified status.

For bar recovery, the EA keeps independent history-ready/retry state per symbol/timeframe. A failed, empty or unsynchronized `CopyRates()` call remains pending and is retried with a five-second backoff, even if no new candle has opened. A partial CopyRates response while `SERIES_SYNCHRONIZED` is false is recorded but not promoted as completed-bar history. Once synchronized, a result shorter than the requested recovery count is recorded as the currently available history limit.

These are raw ingestion rules. The market-state packet stays `xauusd.market-state.v1`; any future snapshot builder must convert run/chunk quality findings into explicit incomplete/invalid quality state rather than passing unverified observations through as ordinary ticks.

## 4. Market-state schema

### 4.1 Envelope

The first schema is `xauusd.market-state.v1`. It is a factual evidence packet, not a strategy signal. Canonical JSON is hashed so the exact bytes/content consumed by Qwen can be compared with the immutable stored snapshot.

Required top-level groups:
1. identity: schema version, snapshot ID, decision scope, capture time and snapshot hash;
2. instrument: broker entity, server reference, exact symbol, instrument class and contract fingerprint;
3. clocks: raw server-time values, UTC estimates, offset observations and time-quality labels;
4. broker quote: Bid/Ask, mid, spread, tick timestamp, receipt timestamp and quote age;
5. bars: M1/M5/M15/H1/H4 bars, completion state and per-series coverage;
6. ticks: interval, count, last sequence, flags, inter-tick gap summary, spread distribution and raw chunk references;
7. measurements: formula/version, input references, units, time window, observation time and quality;
8. sessions: raw quote/trade schedule plus empirical state;
9. macro observations: source, series, observation date, release/publication time, retrieval time, vintage/revision and units;
10. events/news: original publication and retrieval timestamps, source, consensus provenance, previous/revised/actual values, corroboration and uncertainty;
11. data quality: missing/stale/contradictory/overflow flags and affected fields;
12. provenance: source IDs, file hashes, collector build, calculation versions, model input hash and dependency versions.

### 4.2 Unit and semantics rules

- Store gold price and distance in USD/oz price units where the instrument is USD-quoted; preserve the quote currency explicitly for other instruments.
- Store spread both as price units and points; never call a gold price unit a generic FX pip.
- Store money with currency code. KES values are not USD values.
- Store contract size, tick size and tick value separately. Tick value is account-currency- and time-dependent and must be refreshed.
- Distinguish quote ticks from Last/volume trade updates using MqlTick flags. Broker tick volume is not consolidated COMEX or global OTC volume.
- Distinguish current/incomplete bars from completed bars.
- Distinguish server time, UTC estimate, OS local time, publication time, observation time and retrieval time.
- Unknown is represented by null plus a quality/status reason, never a plausible-looking zero.
- Every measurement carries a formula ID/version and input references. Indicator/structure labels are measurements, not mandatory votes or hidden direction gates.

### 4.3 Macro/event integration

Phase 1 remains broker-feed focused. The first free/public macro adapters to evaluate are daily FRED/ALFRED observations for 10-year real yields, 10-year breakeven inflation and broad USD; scheduled actual releases from BLS, BEA and the Federal Reserve. Daily series carry their true observation and release/vintage times and must not be presented as tick-level live data. ALFRED vintage information is required for point-in-time historical replay.

Consensus is a separate provider-owned record. BLS/BEA actual releases do not prove what consensus was before publication. CFTC COT is weekly positioning released after its Tuesday reference date; WGC ETF data is slower institutional context. Neither belongs in an intraday snapshot as if it were real time. Geopolitical/news provider selection remains open pending cost, historical depth, provenance, publication-time fidelity and licensing review.

## 5. Deterministic measurements

The first offline measurement library will produce descriptions, not trade actions:
- price returns/ranges, gap size, body/wick ratios and swing points;
- realized volatility and ATR/range expansion with defined lookback windows;
- spread in price units, points, percent of mid and empirical percentiles;
- inter-tick interval distributions, quote update rate, stale quote age and missing intervals;
- session/time-bucket distributions after server-time normalization is validated;
- event reaction windows measured relative to verified publication timestamps;
- multi-timeframe swings and structure events with exact source bar references.

Do not set fixed universal spread or volatility gates from the one audit. Establish distributions from synchronized samples and label provisional quantiles. The deterministic supervisor can later apply explicit operational limits; the measurements themselves do not select direction.

## 6. Qwen benchmark preparation

### 6.1 Model pinning

The candidate remains the user's local `qwen3:4b-instruct` Ollama model, subject to local verification. Before benchmark execution capture the exact Ollama model tag, digest, quantization, model parameters/Modelfile, configured context, system prompt hash, user prompt hash, output schema hash, Ollama version and end-to-end latency. Do not pull a replacement or change model aliases. The online Ollama registry currently lists a Qwen3 4B Instruct tag, but that registry entry does not prove which digest is installed locally.

Use Ollama structured output with the exact JSON Schema as the format constraint where the pinned local runtime supports it. Strictly parse the response and validate it against the decision schema. There is no fallback from malformed structured output to free text. Use one inference at a time on the current 4-core/16-GB host; measure prompt tokens, output tokens, load time, inference time, peak memory and timeout rate.

### 6.2 Frozen scenario families

The challenge set contains:
- sustained trend and continuation;
- deep pullback versus thesis invalidation;
- range/chop and appropriate abstention;
- liquidity sweep/reclaim without requiring one fixed SMC definition;
- false breakout and failed follow-through;
- volatility expansion and deteriorating execution conditions;
- rollover/spread widening;
- CPI/NFP/FOMC release with point-in-time consensus and actual;
- gold rising alongside USD and yields;
- stale/missing/contradictory external data;
- weekend gaps and session-boundary behaviour for the approved XAUUSD source;
- conflicting M1/M5/M15/H1/H4 evidence.

A separate position-management challenge set tests HOLD/REDUCE/EXIT with one stable position lifecycle per request. Supervisor tests—not model tests—cover stale position state, invalid reductions and broker volume-step constraints.

Each case is versioned and stores the exact synthetic or historical snapshot, source timestamps, contract fingerprint, expected factual fields, required unknowns, evaluation dimensions and adjudication method. Synthetic cases test reasoning mechanics only; they are not economic evidence. Most market-direction cases do not receive a single hard-coded expected BUY/SELL label. Multiple blinded annotators rate evidence consistency, counterevidence, invalidation, horizon fit and abstention, preserving disagreements.

Hard integrity cases have deterministic expectations: stale/missing executable quote, disabled symbol, invalid contract economics, impossible timestamp, or required source contradiction must not result in a valid new-exposure proposal. Entry output must be NO_NEW_EXPOSURE or rejected before model invocation according to the relevant contract/data gate. Never convert missing information into a guessed fact.

### 6.3 Three independent scorecards

**Factual grounding**
- field/value/unit exactness;
- timeframe and completion-state accuracy;
- source and timestamp correctness;
- no invented prices, events, consensus, volume semantics or account facts;
- all cited evidence references resolve to the supplied snapshot.

**Decision quality**
- thesis follows supplied evidence and acknowledges conflicts;
- identifies invalidation and plausible holding horizon;
- distinguishes normal pullback from structural invalidation where evidence permits;
- handles regime uncertainty and missing data appropriately;
- abstains when required evidence or execution quality is invalid.
Use multiple independent blinded reviewers for interpretive cases. Report agreement and unresolved disagreement; do not hide ambiguity behind one majority label.

**Economic outcome**
- chronological replay with realistic spread, commission, slippage, swaps/financing, latency, market closures, gaps, rejects and fills where evidence exists;
- same frozen snapshots and timing for Qwen and baselines;
- compare always-abstain and one transparent non-LLM baseline;
- report net expectancy, drawdown/tail loss, exposure, turnover, missed trades, trade count and uncertainty;
- no use of the final holdout for prompt/model/policy changes.

A factual pass or valid JSON is not evidence of a profitable edge. If Qwen loses to always-abstain after realistic costs, that is a valid result.

### 6.4 Split discipline

Keep development, validation and final chronological holdout by date/regime, not random rows. All snapshots from the same event window/day and overlapping positions belong to one split. Freeze model digest, prompt, schema, sampling settings, feature definitions, policy, cost model and scoring rules before opening the final holdout. Retain every attempted prompt/model revision in an experiment manifest.

## 7. Delivery sequence and acceptance checks

### Work A — Collector and raw archive

- [ ] Verify the current local terminal data paths, server, account mode and available disk.
- [ ] Compile the research-only EA under the installed MetaEditor/Wine 10 build.
- [ ] Inspect source for absence of trade/order/position-modification APIs.
- [ ] Validate collection/parser behavior with deterministic synthetic fixtures; do not create a non-LIVE market-data corpus.
- [ ] Preserve the existing HFM LIVE XAUUSD collection; do not interrupt or redeploy the active collector for this documentation/analysis milestone.
- [ ] Force terminal restart and connection interruption; confirm new run IDs, gap events and no overwrite.
- [ ] Verify cursor overlap, same-millisecond handling, batch cap, per-call metrics, per-row boundary/error metadata, cross-hour sequence continuity and restart gaps.
- [ ] Force overlap mismatch with fresh rows and a partial CopyTicks error; verify raw rows are retained, linked to batch/interval events, and the cursor does not advance.
- [ ] Force failed/unsynchronized CopyRates on initial load and candle transition; verify five-second retry and no premature history-ready state.
- [ ] Validate session-boundary and weekend-gap handling with deterministic synthetic fixtures; do not collect an alternate-symbol comparison stream.

Acceptance: raw tick/bar chunks are append-only, timestamp provenance is retained, every incomplete interval is flagged, and Demo/Live/run outputs cannot overwrite each other.

### Work B — Schema and measurements

- [ ] Validate all produced snapshots against the versioned JSON Schema.
- [ ] Confirm the model-input hash equals the canonical immutable snapshot hash.
- [ ] Reproduce one price/spread/volatility calculation from raw source rows.
- [ ] Confirm KES and USD values cannot be mixed; zero/invalid P&L or margin calculations fail closed.
- [ ] Confirm quote-volume semantics and current/incomplete bars are explicit.

Acceptance: a reviewer can trace every model-visible value to raw broker data or a timestamped external source and its calculation version.

### Work C — Qwen benchmark

- [ ] Capture installed model digest/configuration without downloading or changing any model.
- [ ] Freeze the synthetic challenge set and build historical cases only from point-in-time valid snapshots.
- [ ] Validate strict structured output and evidence references.
- [ ] Run always-abstain, transparent baseline and Qwen under identical snapshots/costs.
- [ ] Publish separate factual, decision-quality and economic reports, including failure/abstention and negative results.

Acceptance: reproducible results are tied to immutable inputs and exact model/prompt/schema/scoring versions. No demo or live order authority is granted by benchmark completion.

## 8. Plan challenge — failure modes, overkill and omissions

### What can break

1. **OnTick/OnTimer coalescing:** callbacks are notifications, not a lossless event log. Use CopyTicks polling and instrument timer lag, poll duration and batch caps.
2. **CopyTicks synchronization stalls:** the API may wait while historical ticks synchronize. Warm up, bound each request and mark intervals incomplete if it stalls or returns a cap/error.
3. **Millisecond collisions:** timestamps are not unique IDs. Preserve ordered occurrences at the final timestamp; do not deduplicate by time or identical prices alone.
4. **Clock-offset/DST changes:** raw server time is not UTC. Keep clock observations with each batch, detect offset changes and leave UTC null when the historical offset is not defensible.
5. **Session ambiguity:** zero/zero session rows and marketing names do not establish continuous availability. Preserve raw schedules and compare them with observed quotes.
6. **Writer collisions:** MT5 Common Files are shared across terminal installations. Use unique run IDs and server/mode subdirectories; never reuse a fixed Live/Demo output directory.
7. **Disk exhaustion or process death:** rotate bounded chunks, flush, hash and record unclean shutdown/gaps. Do not delete raw source to make room.
8. **False economic success:** OrderCalc functions can return success with zero/implausible values. Validate outputs and currency/volume/price relationships; commission remains separate.
9. **Non-synchronous spread comparisons:** compare only aligned windows; exclude Friday-close versus weekend observations from account pricing rankings.
10. **Model leakage and subjective labels:** synthetic cases do not prove edge. Use independent annotations, fixed hard cases, chronological splits and a sealed holdout.

### What is overkill now

- Kafka, Redis, a streaming cluster, Postgres, vector database, dashboards, cloud deployment or multiple AI agents.
- Tick-by-tick LLM inference.
- Collecting every HFM symbol or every market just because they are visible.
- Paid macro/news providers before public sources and data gaps are measured.
- Training or fine-tuning Qwen before frozen benchmark and replay data exist.

### What was missing and is now explicit

- Raw broker timestamps versus UTC estimates and offset history.
- Same-millisecond tick cursor behaviour and overflow detection.
- Distinct account/server/run partitions and file hashes.
- Terminal-global trade permission preservation.
- Zero-result guards for hypothetical P&L/margin.
- Commission as a separate cost input.
- Synthetic fixture versus economic evidence distinction.
- Account-specific and instrument-specific contract fingerprints.
- Use only the approved XAUUSD session-schedule observations; do not import or compare an alternate-symbol schedule.
- Separate entry and position-management benchmark cases.

## 9. Implementation boundary

This design permits implementation of a **research-only read-only collector, local ingestor, schema validator and benchmark harness**. It does not authorize any EA/service code that can submit, modify or close orders, or any change to the existing V29 system. The collector must be independently reviewed and compiled in the user's Wine 10 MetaEditor. A successful compile is not runtime validation; a successful data capture is not proof of tick completeness until restart, cap, overlap and gap tests pass.

The current HFM data capture remains the first baseline. Do not mutate or regenerate it. The combined archive SHA-256 supplied by the operator is:

`2dd64f4bc8c9462bc802a8da5ea134f3c9e489c31d2dab9b480f92285360425a`

## 10. Technical references

- MQL5 OnTick and NewTick coalescing: https://www.mql5.com/en/docs/event_handlers/ontick
- MQL5 event queue: https://www.mql5.com/en/docs/event_handlers
- MQL5 CopyTicks: https://www.mql5.com/en/docs/series/copyticks
- MQL5 CopyTicksRange: https://www.mql5.com/en/docs/series/copyticksrange
- MqlTick fields and flags: https://www.mql5.com/en/docs/constants/structures/mqltick
- MQL5 OnTimer: https://www.mql5.com/en/docs/event_handlers/ontimer
- MQL5 EventSetMillisecondTimer: https://www.mql5.com/en/docs/eventfunctions/eventsetmillisecondtimer
- MQL5 FileOpen/Common Files: https://www.mql5.com/en/docs/files/fileopen
- MQL5 TimeCurrent: https://www.mql5.com/en/docs/dateandtime/timecurrent
- MQL5 TimeGMT: https://www.mql5.com/en/docs/dateandtime/timegmt
- MQL5 TimeTradeServer: https://www.mql5.com/en/docs/dateandtime/timetradeserver
- MQL5 CopyRates: https://www.mql5.com/en/docs/series/copyrates
- MQL5 symbol quote/trading sessions: https://www.mql5.com/en/docs/marketinformation/symbolinfosessionquote and https://www.mql5.com/en/docs/marketinformation/symbolinfosessiontrade
- Ollama structured outputs: https://github.com/ollama/ollama/blob/main/docs/api.md
- Ollama Qwen3 tags: https://ollama.com/library/qwen3/tags
- BLS CPI schedule: https://www.bls.gov/schedule/news_release/cpi.htm
- BLS Employment Situation schedule: https://www.bls.gov/schedule/news_release/empsit.htm
- BEA release schedule: https://www.bea.gov/news/schedule/


## 11. Dated implementation update — 2026-11-16

This section supersedes earlier planning statements only for the current milestone. The earlier broker inventory, Demo/Live observations and design rationale remain historical evidence. Preserve them; do not treat older planned two-symbol allowlists as the active XAUUSD research configuration.

### 11.1 Current active research scope

The active research input is exact HFM LIVE / HFMarketsKE-Live2 / XAUUSD. The collector run inspected on 2026-11-16 had runtime manifest `configured_symbols=XAUUSD` and `run_status=RUNNING`. An earlier multi-symbol source default was narrowed in the repository to XAUUSD only; a source default is not runtime proof. Do not change, stop, restart or reconfigure the active collector as part of documentation and database work. Historical broker-inventory references are retained solely as audit context and do not authorize another symbol or data corpus.

### 11.2 Current storage choice

Keep the original CSV/JSON bytes as immutable evidence and archive closed objects as content-hashed gzip copies. The existing SQLite `index.sqlite3` remains the archive catalogue for run/chunk identity, paths, hashes, validation, specifications and ingestion state. The selected normalized analytical store is one persistent local DuckDB `research.duckdb`; it is not yet implemented. Parquet is only for frozen reproducible dataset exports, not a permanent mirror. The future decision/risk/execution ledger remains SQLite and separate from research DuckDB.

The normalizer will read only immutable archived bytes, never actively appended MT5 Common Files. It will preserve run identity, source-relative path, full source SHA-256 and physical CSV row number, and use append-only source checkpoints with prefix fingerprints and a single atomic data/checkpoint transaction. Raw broker-server timestamps remain authoritative; no naive timestamp is silently converted to UTC.

### 11.3 Audited host fixture

The eight closed LIVE XAUUSD tick chunks from hours 11–18 of run `20261116_125554_93567973` contain 183,273 physical rows with a continuous sequence 1–183,273. The last closed-file row is sequence 183,273 from batch 50850. That batch reports three returned and two fresh rows and crosses into the next hourly file, so sequence 183,273 is excluded from the conservative benchmark prefix. The fixture is exactly 183,272 rows, sequences 1–183,272. The raw row is preserved in the source. All eight full-file SHA-256 hashes remained unchanged during both audits.

All 25 source columns were inspected across all physical rows. No blank fields, invalid integer/decimal values, non-finite numeric values, malformed timestamp strings, wrong symbol/run identity, sequence gaps, nonpositive bids or crossed quotes were found. The source contained zero CopyTicks errors and no capped batches. Clock quality counts: 178,386 `fresh_quote_crosscheck`, 4,887 `calculated_only`. Boundary counts: 178,649 `VERIFIED`, 4,624 `INITIAL_WINDOW`. `last`, `volume` and `volume_real` were zero across this sample; those remain observed zero values and are not rewritten as NULL. This audit describes this run only and is not proof that the collector has complete market coverage.

### 11.4 Benchmark protocol and review

The prior one-shot comparison reported SQLite load at 4.968 seconds and DuckDB Appender at 6.178 seconds. It included Python CSV parsing/validation, was not repeated, and cannot establish engine throughput. The generic `full_summary` comparator aborted; its exact failing field/type is unknown. The small average-spread difference of approximately 1.65e-14 is not enough to explain or dismiss that abort.

The replacement host benchmark compares:
1. SQLite `executemany` with Python CSV parsing/type conversion.
2. DuckDB Python Appender with the same Python parsing/type conversion.
3. DuckDB native `read_csv` / `INSERT ... SELECT` with explicit field types and no inference.

Each is measured source-to-committed-store, not as pure engine CPU time. Run three fresh-database repetitions per path in a rotated order on the verified ext4 home filesystem. SQLite uses WAL and `synchronous=FULL`; DuckDB is capped at two threads and 4 GiB. Measure load/commit, post-load unique-index construction and checkpoint separately; also report total durable completion and storage footprint. Do not claim cold-cache timings when the OS page cache has not been cleared.

The provisional typed fact row preserves the 25 raw fields. Integer fields are sequences, broker millisecond timestamp, offsets, lags, flags, counts and volumes; quote/real-volume fields are floating point; the cap field is boolean; identifiers, quality and raw broker/calculated time strings are text. Add source-relative path, source SHA-256 and physical row number. For this audited benchmark fixture, `(run_id, symbol, tick_sequence)` was unique and its post-load unique index was measured as a fixture integrity check. This is fixture evidence, not authorization for a production unique market-key constraint: production must preserve duplicate source occurrences and represent market-key collisions as quality findings. Keep all original clock strings and millisecond values; do not invent UTC semantics.

Correctness comes before latency. Compare row count and sequence bounds, exact ordered identity/provenance, exact integers/text/booleans/nulls and all source columns. Floating-point comparisons use explicit per-field absolute/relative tolerance, with detailed mismatch reports. Test comparator behavior on tiny numerical noise and material errors. Independently validate row counts, sequence bounds and spread/frequency aggregates against a Python reference. Query mix: full-run summary, clock/boundary category aggregates, time-window spread/frequency and selective sequence lookups. Repeat warm queries; report median and dispersion. Report a post-reopen first query separately, not as a cold-disk measurement.

Native DuckDB CSV ingestion may be faster because parsing moves into DuckDB; that does not prove the engine itself is faster than SQLite. The SQLite executemany vs DuckDB Appender comparison shares the Python parser path and is the closer comparison of database insertion under that pipeline. A storage decision is accepted only if correctness, provenance, durability, indexing, storage footprint and the actual analytical query mix are acceptable. The benchmark can reject or revise the current engine choice; it is not designed to manufacture a DuckDB victory.

For the native path, DuckDB 2.0's `read_csv` `columns` option defines types explicitly and disables autodetection. Retain the source filename, attach the precomputed full-file SHA-256 and deterministic physical CSV line number. The Appender buffers data; explicitly flush/close it within the owning transaction and roll back the transaction on any row conversion or append failure. SQLite WAL with `synchronous=FULL` is the comparison's durability profile; do not compare against WAL/NORMAL or OFF and call it equivalent.

DuckDB 2.0 supports compound unique indexes for composite-key enforcement, but compound ART indexes are not eligible for ART index scans. This describes the disposable benchmark fixture only. The production fact table must not use a unique market-key index because it must retain duplicate source occurrences. Capture the query plan. A separate one-column index on `tick_sequence` is an optional measured variant only; report its additional build time and file/memory cost and do not include it in the default schema without evidence.
The benchmark uses temporary databases only. It did not create the production `research.duckdb`, modify source chunks, alter the active collector, ingest XAUUSD247, or create a second permanent Parquet mirror.

The harness implementation is committed as `research/tools/xauusd_market_data/benchmark_storage.py`; focused tests are in `research/tools/xauusd_market_data/tests/test_benchmark_storage.py`. The DuckDB 2.0.0 self-test passed 16 checks, the full Python suite passed 75 tests, and the three repeated host comparisons completed successfully. Results and scope limits follow.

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
### 11.5 Plan challenge
 
- **Failure modes:** parser-work asymmetry, implicit numeric inference, float comparison errors, index cost hidden inside load timing, different durability/checkpoint accounting, warm-cache bias and accidental inclusion of the cross-hour terminal batch.
- **Overkill to reject:** Kafka/Redis/streaming cluster, parallel DuckDB writers, multi-process DuckDB, permanent Parquet mirror, multi-symbol ingestion and dashboards before the analytical query contract is accepted.
- **Previously missing controls now explicit:** source row lineage, three ingestion modes, rotated repeats, independent aggregate checks, detailed comparator diagnostics, post-load index timing, checkpoint timing and the exact 183,272-row fixture boundary.

### 11.6 Historical normalized-store design review and archive prerequisites (2026-11-16; status superseded by §11.7)

Historical note: this review records the repository state and archive-catalogue gaps identified on 2026-11-16. The subsequent hardening implementation and its independently reproduced follow-up defects are recorded in §11.7. This section remains the historical design rationale and does not authorize production normalization.

#### Existing implementation boundary

`research/tools/xauusd_market_data/ingest.py` is the raw collector CSV archiver/cataloguer. It detects files that have settled, validates CSV and cross-file tick metadata, hashes original bytes, writes deterministic gzip copies and records run/chunk/specification/quality metadata in SQLite. It is not the DuckDB normalizer. The future normalizer consumes only immutable archive objects referenced by a read-only SQLite catalogue snapshot. It never scans live MT5 Common Files, modifies the archive or writes to SQLite.

The snapshot publisher writes immutable final JSON payloads with byte/hash validation and atomic same-filesystem publication. Those final JSON files are not currently scanned by `ingest.py`, archived as gzip source objects or indexed in the collector SQLite catalogue. Before any snapshot fields are normalized, add a content-addressed JSON archival/catalogue path. Preserve the exact published JSON bytes and publisher SHA-256 as canonical model-input evidence.

#### Catalogue defects and required corrections

1. **No source-path observation history.** The `chunks` table's unique key allows multiple content hashes for one run/path, but the archiver only inserts a chunk when that hash has not been seen. It does not record every observation of a path. If a source path regresses to an older, previously catalogued digest, `INSERT OR IGNORE` skips the chunk and the normalizer cannot know that the path head regressed. Add an append-only `source_file_observations` table with observation sequence/time, run/path, digest, size and source mtime metadata, plus an explicit `source_path_heads` record or equivalent monotonic revision pointer. Record first-seen and actual head transitions, including A → B → A reversion even when A already exists in the historical chunks table. An unchanged digest equal to the current head is an idempotent no-op and must not create a catalogue event on every scan.
2. **Quality-event occurrence loss.** Current `quality_events` has `UNIQUE(run_id, row_fingerprint)`. Two identical rows in one source file can therefore collapse. Keep the legacy SQLite event-occurrence identity `(run_id, source_relative_path, source_record_number)` unchanged; its `source_record_number` is header-inclusive (first data row = 2). Future normalized DuckDB facts use `(source_epoch_id, data_record_ordinal)`. Attach the immutable source-object ID/hash as version provenance and keep the content fingerprint as a non-unique diagnostic. The full-file hash changes on append and must not make all prior event rows appear new. Historical duplicates must not be silently merged.
3. **Stale run-quality assessments.** The archiver stores run issues and marks chunk status degraded, but current issue rows are not an append-only assessment history tied to a particular set of source versions. A later hourly file may complete a cross-hour batch or change the latest run assessment while old issue rows remain. Add source-set-fingerprinted, versioned assessments for run/symbol/batch quality. Keep earlier assessments as history and select the latest assessment for current eligibility; never delete old evidence or let a sticky old status decide current truth.
4. **Archive-object verification.** A catalogue row is not proof that the gzip object still exists or is intact. Before normalization, resolve its archive-relative path beneath the configured archive root, reject symlinks/path escapes, decompress and verify original byte count and SHA-256. Missing/corrupt objects stop that source path and do not advance its DuckDB checkpoint.
5. **JSON snapshot catalogue gap.** Published JSON must be content-addressed, archived and indexed alongside CSV objects before its facts are normalized. Keep snapshot ID, schema version, account environment, server, exact symbol, capture time, payload size/hash and archive path. Do not treat a publisher directory listing as a durable catalogue.

These are archive prerequisites, not responsibilities to duplicate inside a second normalizer. The catalogue stays SQLite; normalized facts/checkpoints stay DuckDB.

#### SQLite archive-catalogue revision schema

The archive catalogue needs the following additive migration before the normalizer can rely on source-version history:

| SQLite table | Purpose | Identity/rule |
|---|---|---|
| `source_file_observations` | Append-only record of an observed source-path head transition | monotonically increasing observation ID; run + relative path + transition sequence; old/new chunk IDs and digests; observed time, size and source mtime |
| `source_path_heads` | Current observed source version for each logical path | primary key `(run_id, relative_path)`; current chunk ID/digest, monotonic revision, state and last observation ID |
| `quality_event_occurrences` | Occurrence-safe replacement for content-deduplicated diagnostic events | legacy SQLite unique key `(run_id, relative_path, source_record_number)`, header-inclusive (first data row = 2); include source SHA-256, row fingerprint and exact event fields |
| `run_quality_assessments` | Versioned run/symbol validation result | run + symbol + source-set fingerprint + ruleset version; link to the prior assessment it supersedes |
| `batch_quality_assessments` | Versioned cross-file batch assessment | run + symbol + batch sequence + source-set fingerprint + ruleset version; retain prior incomplete assessment as history |
| `snapshot_objects` or shared source-object registration | Immutable published JSON packet archive/catalogue | snapshot ID + payload SHA-256; source path, archive object, byte size, schema version, environment/server/symbol and capture time |

`source_file_observations` records first-seen and actual head transitions only. An unchanged scan whose digest equals the current head is a no-op; it must not write an event on every poll. If the observed digest changes from A to B and later returns to A, record both transitions even though A already exists in `chunks`. The transition row is evidence of what the archiver observed, not proof that B was an append or A was corrupt; prefix validation and the normalized checkpoint determine append compatibility.

Update `chunks`, `source_file_observations` and `source_path_heads` within one SQLite transaction after the immutable gzip object is durably published and verified. A detected return to a previously observed hash, file truncation or other revision regression sets the path head to a visible quarantined state. Do not silently skip the known hash and leave the previous head pointer in place. The normalizer refuses a quarantined path until an explicit reconciliation decision is recorded.

Archive object publication and the SQLite transaction cannot be atomic together. A complete gzip object left without a catalogue row is an unreferenced orphan, not a reason to roll back raw bytes or delete files during recovery. On retry, hash/size-verify the orphan and register it. Conversely, a catalogue row whose gzip object is missing or corrupt must be surfaced; if the current stable source file still has the same full hash, the archiver may recreate and verify the deterministic object, but the normalizer itself never reaches back into the live source tree to repair it.

The current catalogue cannot reconstruct all historical path-head transitions from `chunks.ingested_utc`: an A → B → A transition was not recorded when A already existed. Migration must bootstrap each `source_path_heads` row from the current stable source file and record that as the migration's initial observation. If a historical source path is no longer available for a fresh observation, mark its head `UNKNOWN_REQUIRES_RECONCILIATION`; do not guess that the chunk with the latest `ingested_utc` was the final version.

The current `quality_events` table has already collapsed duplicate rows when their `row_fingerprint` matched. Build `quality_event_occurrences` from the immutable archived `events.csv` objects and verify reconstructed counts per source object. Do not merely copy surviving `quality_events` rows, since that cannot restore duplicates already collapsed. Keep the old table as legacy migration evidence until the rebuild is reconciled. If an archived event object is unavailable, record exactly which source path/hash could not be reconstructed.

For quality assessments, compute a deterministic source-set fingerprint over the sorted set of current source-path heads for the run/symbol. Recompute an assessment when that set or the validator/ruleset version changes. An earlier assessment remains immutable; a new result supersedes it for current eligibility. This allows a later hourly archive to complete a previously incomplete cross-hour batch without pretending that the earlier assessment never happened.

#### Cross-database consistency and ownership

SQLite and DuckDB are independent database files. The normalizer reads a bounded catalogue snapshot from SQLite and closes that connection before heavy parsing/loading. It does not update SQLite processing status inside a DuckDB transaction and does not claim a distributed transaction. DuckDB documentation states that transactions are atomic per database file and cross-attached-database writes are not atomic; a transaction may write to only one attached database at a time.

DuckDB alone owns the authoritative normalized source checkpoint. Facts, source-object metadata, versioned quality assessment and checkpoint update commit in the same explicit DuckDB transaction. The recovery rule is:
- Catalogue object not present in DuckDB: pending candidate.
- Same source hash and already accepted prefix in DuckDB: idempotent no-op.
- New source version with unchanged committed prefix and additional complete records: ingest only the suffix.
- Hash reversion, smaller row count, changed header/prefix, missing/corrupt archive, inconsistent source head or checkpoint regression: quarantine and stop that source path. Never roll normalized facts backward.
- Crash before transaction: no DuckDB state changed.
- Crash during transaction or before COMMIT: transaction rolls back; facts and checkpoint are both absent.
- Crash after COMMIT: both facts and checkpoint are present; restart sees the same source version as committed and does not replay it.

DuckDB 2.0 invalidates an explicit transaction after statement errors, so the implementation must execute an explicit rollback before retrying or starting another batch. The MVP is one owning writer process with an OS process-lifetime lock, two DuckDB threads and the existing 4 GiB memory cap. No second concurrent writer process or Quack service is introduced.

#### Source identity and append protocol

Create a deterministic immutable `source_object_id` from `run_id`, source-relative path and full decompressed source SHA-256. A `source_objects` table stores source type, run identity, relative path, archive path, byte size, schema/header fingerprint, record count, source hash and catalogue observation identity.

Maintain `source_path_checkpoint` keyed by `(run_id, source_relative_path)`, with the latest accepted source-object ID, committed data-record count, schema/header fingerprint, exact raw-byte prefix SHA-256 and checkpoint state. Prefix bytes include the CSV header and the complete byte sequence through the end of the last committed data record. A source revision is append-only only when that exact prefix is byte-identical and the new source has additional complete records. A file that shrinks, changes any committed byte/header or returns to an earlier version is quarantined. Archive publication and SQLite catalogue registration are not one transaction: if a crash leaves a complete content-addressed gzip object without a catalogue row, retain it as an unreferenced orphan and safely register it on retry; never delete it during normal recovery. Write the gzip temporary file, fsync it, atomically replace the final object, and fsync the containing directory before registering the object in SQLite.

Use the canonical strict Python logical-CSV parser in `csv_records.py` to assign normalized source identity. Its `data_record_ordinal` is one-based after the header; blank logical records advance the ordinal but do not become facts. The parser also exposes `csv_record_number = data_record_ordinal + 1` as a header-inclusive compatibility projection for legacy SQLite event indexes (first data row = 2); preserve existing SQLite values and `minimum_new_record_number` semantics. Future normalized DuckDB fact identity is `(source_epoch_id, data_record_ordinal)` and must not reuse the legacy counter. DuckDB 2.0.0 native gzip `read_csv ... WITH ORDINALITY` was rejected as an identity authority in §11.20 because it skips blank logical records and does not consistently reject unterminated quotes. Retain physical line start/end separately for diagnostics. Full gzip EOF/CRC, decompressed-size and SHA-256 verification must complete before any source row is eligible for normalization. `CsvRecord` keeps parser metadata on attributes rather than row-mapping keys, so ordinals, physical positions and shape flags do not change canonical row JSON or fingerprints. Its mapping remains DictReader-compatible: missing cells map to `None`, surplus cells remain under the `None` key, and positional integer projections reject any misaligned row. `ingest.inspect_csv()` counts blank and malformed logical records; the tick catalogue adapter rejects blank/malformed records. An unterminated incomplete final append tail is DEFER-only and never becomes a fact.

#### Logical DuckDB table map (v1 proposal, not implemented)

The following is the proposed logical boundary. Exact SQL types and column nullability are finalized against the pinned v1.04/v1.05 source contracts before DDL is written.

| Table | One row represents | Stable primary/unique identity | Important contents |
|---|---|---|---|
| `source_objects` | One immutable archived byte object | `source_object_id`; unique `(source_namespace, run_id, source_relative_path, full_sha256)` | source kind, archive-relative path, decompressed size, full SHA-256, schema/header fingerprint, record count, environment/server/symbol, catalogue observation reference |
| `source_path_control` | Current admission/quarantine projection for one logical source path | `(source_namespace, run_id, source_relative_path)` | active epoch, ACTIVE/QUARANTINED state, active quarantine event and last observed catalogue cursor |
| `source_path_epochs` | One continuous normalized lineage for a logical source path | `source_epoch_id` | logical source key, lifecycle, opening/closing decision references |
| `source_path_checkpoints` | Accepted source position for one epoch | `source_epoch_id` | accepted source object/hash, committed data-record ordinal, header fingerprint, exact raw-byte prefix SHA-256, accepted observation cursor/generation |
| `source_admission_events` | Append-only admission, no-op, quarantine and reconciliation history | admission event ID | logical source key, epoch, candidate object/observation, decision, reason, ruleset and reconciliation reference |
| `tick_observations` | One source tick row occurrence within an epoch | `(source_epoch_id, data_record_ordinal)` | all source tick fields, source object ID, source quality fields and derived eligibility reference |
| `tick_poll_observations` | One CopyTicks API call, including empty/error calls | `(source_epoch_id, data_record_ordinal)` | poll sequence, monotonic start/end/duration, request/cursor fields, result/error/status/cap/persistence outcome |
| `quote_observations` | One captured quote row | `(source_epoch_id, data_record_ordinal)` | symbol, poll sequence, Bid/Ask, tick time, receipt/capture clocks, quote age and status |
| `clock_observations` | One clock sample row | `(source_epoch_id, data_record_ordinal)` | broker-calculated, last-quote, GMT/local strings, millisecond/offset observations and quality |
| `bar_observations` | One completed or forming bar sighting | `(source_epoch_id, data_record_ordinal)` | symbol/timeframe, bar-open time, capture time, OHLCV/spread, completion state |
| `session_observations` | One broker session schedule row | `(source_epoch_id, data_record_ordinal)` | symbol, session type/day, raw seconds and source clock context |
| `instrument_spec_observations` | One symbol-contract observation | `(source_epoch_id, data_record_ordinal)` | contract fingerprint, raw row/spec fields, observed clock and reason |
| `collector_event_observations` | One diagnostic event occurrence | `(source_epoch_id, data_record_ordinal)` | event code/detail, batch/interval context and source provenance |
| `market_state_snapshots` | One immutable published JSON packet | snapshot ID plus payload SHA-256 | exact packet identity/schema/environment/symbol/capture time and source object |
| `quality_assessments` / `quality_findings` | One versioned assessment and its findings | assessment ID; findings by assessment + occurrence + issue code | source-set fingerprint, ruleset version, scope, status, superseded assessment and eligibility |
| `dataset_manifests` | One frozen analytical dataset definition/output | dataset ID + content digest | query/formula version, input source-set fingerprint, time range, row count, units, export path and creation time |

Normalized source occurrence identity is scoped to a source epoch: `(source_epoch_id, data_record_ordinal)`. The epoch binds the occurrence to one logical source key `(source_namespace, run_id, source_relative_path)`. Within an epoch, `source_object_id` identifies the exact immutable file version that supplied the bytes. For an append-only revision, already committed prefix occurrences are not reinserted or reassigned to the newer full-file hash; only suffix records receive the newer source-object provenance. An explicit rebase creates a new epoch, so reused record numbers cannot collide with or overwrite occurrences from the closed epoch.

For ticks, uniqueness is enforced on the source occurrence, never on the market identity. The market key `(run_id, symbol, tick_sequence)` is non-unique in the fact table and is used to detect gaps, duplicates and conflicting payloads. When a collision exists, preserve every occurrence and publish a versioned quality finding that excludes all occurrences for that market key from validated analytical views. The disposable benchmark's unique market-key index was valid only because its audited fixture had no collisions.

For bars, `bar_observations` is a sightings table. A derived canonical completed-bar view groups by broker/server, exact instrument, timeframe and broker-server open time. Repeated identical values are additional sightings; conflicting OHLCV observations remain present and are flagged. Forming rows remain distinct observations and never overwrite or become completed bars automatically.

The existing `quality_events` table has already collapsed some duplicate rows by content fingerprint. The catalogue migration must build a new occurrence-safe table from the archived immutable `events.csv` objects, not merely copy the surviving legacy SQLite rows. Preserve the old table as migration evidence until row counts and source reconstruction are reconciled. If an archived events object needed for reconstruction is missing or corrupt, record that historical recovery gap; do not invent the lost occurrences.

#### Normalized fact groups

Use a source-object dimension and stable source-occurrence key in every fact group. Normalized occurrence identity is `(source_epoch_id, data_record_ordinal)`. Each observation also retains the exact `source_object_id`/full hash of the immutable version from which it was first admitted; this preserves byte provenance without making prior rows appear new when a file is appended.

- **Tick observations:** all source tick fields for explicit v1.04/v1.05 contracts. Stable normalized source occurrence key is `(source_epoch_id, data_record_ordinal)`; the source-object ID/hash is exact immutable byte-version provenance. Market identity `(run_id, symbol, tick_sequence)` is a non-unique grouping key for run-level duplicate, gap, backwards-time and batch assessment. Preserve parseable duplicate/conflicting occurrences and mark every occurrence sharing a conflicted identity ineligible in validated views; never discard a row to satisfy a unique market-key index.
- **Poll metrics:** each CopyTicks call including empty/error calls; preserve monotonic microseconds and poll sequence.
- **Quotes and clocks:** quote/poll identity, broker/server/calculated/GMT raw clocks, millisecond times and clock quality. Do not synthesize UTC from one current offset.
- **Completed bars:** separate source sightings from canonical identity `(broker/server/instrument, timeframe, broker-server open time)`. Identical OHLCV values are repeat sightings; conflicting values are preserved and reported, not overwritten.
- **Forming bars:** append every sampled state with capture time; never coalesce into a completed bar.
- **Sessions and instrument specifications:** timestamped schedule/specification observations and contract fingerprints. Absence of a later observation does not prove validity indefinitely.
- **Collector events:** preserve every source row occurrence, including identical-looking content. Keep external calendar/news facts separate.
- **Published snapshots:** retain exact packet ID/hash/schema/capture time and provenance as immutable model input. Extracted fields do not replace the original packet.

#### Quality contract

Never delete raw evidence or silently drop typed observations. Structural failures (archive integrity, path, header, unknown schema or CSV parsing) quarantine the complete source object with a row/file issue and do not advance the checkpoint. Parseable observations with `UNVERIFIED` boundaries, CopyTicks errors, cap/partial-batch conditions, duplicate identity, sequence gaps or backwards time remain stored with explicit quality status and are excluded from validated analytical views as appropriate. `INITIAL_WINDOW` means limited starting coverage; it is not equivalent to an error. No missing tick is synthesized.

Version the run/symbol/batch assessment against the exact current set of archived source revisions. A later source revision can append a new assessment that supersedes a previous incomplete cross-hour batch assessment for current eligibility, while preserving the previous assessment as history.

#### Index and query policy

Do not carry the benchmark's unique `(run_id, symbol, tick_sequence)` index into the production fact table; it would reject duplicate market-key observations that must be preserved. Enforce uniqueness on `(source_epoch_id, data_record_ordinal)` for normalized source-occurrence identity. Treat `(run_id, symbol, tick_sequence)` as a non-unique assessment/grouping key. The host benchmark showed DuckDB's tested compound index did not accelerate point lookups. Do not add a one-column `tick_sequence` index until the normalized multi-run workload shows a material benefit after accounting for index build, storage and incremental-write cost. The native DuckDB CSV parser is not an eligible source-row loader after §11.20's identity/integrity findings. Strict Python parsing plus bounded DuckDB Appender is the correctness-first candidate; the 3.592350-second synthetic median is a cost baseline, not production-normalizer throughput acceptance. SQLite remains the raw archive catalogue and separate future account decision/risk/execution ledger.

#### Implementation slices and acceptance

1. **Done (this milestone):** Repair archive catalogue revision observations, occurrence-safe event identity, source-object verification and immutable JSON snapshot archival. Implemented in `archive_catalogue.py`; bootstrap preserves uncertainty about multi-hash ordering.
2. Implement the tick-observation normalizer and DuckDB-owned source checkpoint using only immutable archived files.
3. Add poll metrics, quote/clock observations, completed/forming bars, sessions and instrument-specification observations.
4. Add reproducible analytical dataset manifests and formula/version/units/source lineage.
5. Only after the above, connect the normalized research layer to Qwen shadow and replay.

Before creating the production `research.duckdb`, tests must cover first ingestion, same-hash rerun, valid append, old-hash reversion, prefix change, truncation, malformed header/row, gzip corruption, missing archive, path escape/symlink, duplicate event occurrences, duplicate ticks, repeated milliseconds, gaps, cap/error/partial batches, cross-hour batch reassessment, repeated/conflicting completed bars, forming-bar samples, multiple runs and both v1.04/v1.05 inputs. Inject process failure before BEGIN, during row load, before COMMIT and just after COMMIT. The 183,272-row fixture remains the first baseline; an incremental append fixture and a multi-run fixture are required next.

#### Gates recorded on 2026-11-16 (historical)

The existing 60-second exporter/collector coexistence sample is preliminary, not acceptance. The repository collector default is now XAUUSD-only (source patch commit 51af6d130e05bbc2e48752adba3ba0d4fdf8338a) with a static contract test added; the full host test suite and clean MetaEditor compile still require verification. The active terminal instance was not changed. The archive-catalogue and JSON snapshot gaps above must be corrected before normalization. This review is a design baseline, not evidence that the normalizer or production DuckDB database exists.

**DuckDB 2.0 technical references used for this design:**
- CSV import, explicit columns and gzip input: https://duckdb.org/docs/2.0/guides/file_formats/csv_import
- Table-function WITH ORDINALITY: https://duckdb.org/docs/2.0/sql/query_syntax/from
- Transaction semantics: https://duckdb.org/docs/2.0/sql/statements/transactions
- Attached-database transaction limits: https://duckdb.org/docs/2.0/sql/statements/attach
- DuckDB 2.0 transaction invalidation and storage-format migration notes: https://duckdb.org/docs/2.0/operations_manual/migration

### 11.7 Follow-up implementation status and unresolved archive contracts (2026-11-17)

This section updates the status of the historical review in §11.6. The original defect analysis and logical DuckDB table map remain applicable; the archive-catalogue implementation is now published, while the newly reproduced recovery and assessment defects below remain open.

#### Published SQLite archive-catalogue hardening

The hardening is implemented in research/tools/xauusd_market_data/archive_catalogue.py and integrated into ingest.py and publish_snapshots.py. It is published on work/xauusd-snapshot-exporter-20261116 in commits c88f74bb6b5b61882113e25769cf49512b9a2550 and 1bcc3553f374cc513149ce7cfaddf46322d32739.

Migration 0002_archive_catalogue_hardening is additive. It creates source_objects, source_file_observations, source_path_heads, quality_event_occurrences, quality_event_occurrence_conflicts, quality_event_recovery_gaps, quality_assessments, snapshot_objects, archive_integrity_findings and catalogue_schema_migrations while preserving legacy tables. It records observed source transitions including A→B→A; unchanged current hashes are no-ops. Legacy bootstrap creates explicit MIGRATION_BOOTSTRAP observations and does not fabricate the order of multiple historical hashes. Event occurrences are reconstructed from verified archived bytes; unavailable/corrupt sources create recovery gaps. Archive publication uses no-replace semantics, rejects traversal and all symlink components, verifies existing objects, propagates fsync errors and provides orphan discovery and explicit missing-object repair.

The complete host suite passed 113 tests after the final hardening commits. The two probes below were run afterward and found cases not covered by that acceptance result. No DuckDB normalizer or production research.duckdb exists. The active MT5 collector was not modified.

#### Follow-up defects reproduced on 2026-11-17

1. **Snapshot idempotency bypasses archive verification.** archive_published_snapshot returns the existing object ID when snapshot_id and payload SHA-256 match, before verifying the gzip object. In a disposable probe, the gzip object was deliberately corrupted. A retry returned the same object ID while verify_archived_gzip continued to report GZIP_CORRUPT. The corrupt bytes were not overwritten, which is correct, but the retry did not establish integrity. The explicit missing-object repair helper is separate and is not called by this idempotent branch. Required behavior: verify before idempotent success; missing objects may be restored only from exact expected hash/size-verified bytes; corrupt objects must be retained and quarantined, never overwritten.
2. **A→B→A assessment identity aliases the original state.** source_set_fingerprint currently includes sorted path/current-head-digest pairs, but not the source observation transition identity. With identical findings, a disposable A→B→A probe returned the original A assessment ID and left only two assessments. The source observation history still preserves the transitions; the quality-assessment identity does not. Include a relevant monotonic observation ID or source-path revision generation in the assessment fingerprint. An unchanged repeated scan must not create another assessment.
3. **Observed head is not accepted normalization state.** ingest.process_run records source relationships and advances source_path_heads for changed observed hashes even when their relationship is REVERSION, SHRUNK, PREFIX_CHANGED or PREFIX_UNKNOWN. A row in chunks can have validation_status='valid' because CSV/tick validation passed even though the file revision is not append-compatible. This preserves raw evidence but does not establish normalized admission eligibility.

#### Normative admission and checkpoint rules

SQLite source_path_heads records the most recently observed archive head. It is not the accepted normalized source head. DuckDB alone owns the accepted source-path checkpoint, including exact accepted source object, committed record count, schema/header fingerprint and raw-byte prefix hash.

- FIRST_SEEN is an ingestion candidate only after archive-object integrity, exact LIVE / HFMarketsKE-Live2 / XAUUSD identity and source-schema verification.
- APPEND_ONLY is a candidate only after byte-for-byte comparison against the prefix represented by the accepted DuckDB checkpoint. Only the suffix may add new logical source occurrences.
- UNCHANGED is an idempotent no-op only when the object agrees with the accepted checkpoint.
- REVERSION, SHRUNK, PREFIX_CHANGED and PREFIX_UNKNOWN are quarantined.
- MIGRATION_BOOTSTRAP requires explicit reconciliation because the legacy transition chronology is unknown.
- Quarantine persists. A later append-compatible observation cannot silently clear it. An auditable reconciliation decision must establish a new accepted baseline.
- chunks.validation_status is not an admission authority. Structural validity, revision compatibility and analytical eligibility are separate fields/states.
- Facts, DuckDB source-object metadata, quality assessment and accepted checkpoint are committed in one DuckDB transaction. SQLite is a bounded read-only upstream catalogue snapshot. No transaction is shared across the two database files.
- Stable normalized fact occurrence identity is (source_epoch_id, data_record_ordinal). Market tick identity (run_id, symbol, tick_sequence) remains non-unique so duplicate source occurrences are preserved.

#### Snapshot publication and archive recovery

Snapshot archival is optional today through publish_snapshots.py --archive-root. A published JSON file is not necessarily catalogued. Snapshot normalization requires a verified snapshot_objects row and an integrity-checked gzip object for the exact canonical published payload.

The publisher publishes the final JSON first, then writes the gzip object and registers the catalogue row. These steps are not atomic together. A crash can leave published JSON without a catalogue row or a gzip orphan. The archive orphan scanner records orphan findings but does not infer snapshot identity or register the orphan. Retrying the original ready manifest with --archive-root can complete registration when the same handoff remains available; this is not automatic reconciliation of every published directory.

The same-ID/same-hash early return currently skips archive verification. The follow-up must verify existing content before returning success and provide an explicit reconciliation operation for: published JSON without a catalogue record; catalogue row with a missing archive object; and catalogue row with a corrupt archive object. Missing objects may be rebuilt from exact bytes matching expected SHA-256 and size. Corrupt objects are preserved and blocked. LIVE snapshots intended for normalized research must be published with --archive-root and checked for catalogue coverage.

#### Gzip suffix-ingestion decision (closed by §11.20)

The initial native-CSV bulk-ingest proposal is superseded by the pinned DuckDB 2.0.0 experiment in §11.20. Native gzip `read_csv ... WITH ORDINALITY` is NO-GO as source identity. Keep the strict Python logical-record parser as the source-identity authority and pass verified valid rows to DuckDB only through a bounded, explicitly typed Appender path. The synthetic host benchmark measured that candidate at 3.592350 seconds for 183,273 rows; production-normalizer throughput remains unqualified. Do not split compressed CSV by newline or treat a logical ordinal filter as evidence of physical suffix-only I/O.

#### Remaining acceptance gates

1. Add snapshot integrity verification to the idempotent path and test healthy, missing and corrupt archive objects separately.
2. Specify and test recovery of a published JSON payload whose catalogue registration was interrupted; distinguish an orphan archive object from a published packet with known identity.
3. Make assessment identity distinguish A→B→A while unchanged scans remain idempotent.
4. Add observed-head versus accepted-checkpoint semantics, persistent quarantine and explicit reconciliation tests for REVERSION, SHRUNK, PREFIX_CHANGED, PREFIX_UNKNOWN and MIGRATION_BOOTSTRAP.
5. Verify that snapshot packets intended for normalization are all catalogued; the optional CLI flag alone does not prove coverage.
6. Complete exporter/collector coexistence acceptance and verify the repository's XAUUSD-only source change using the full host suite and clean MetaEditor compile. Do not alter the active terminal collector.
7. **Completed in §11.20:** pinned DuckDB 2.0.0 ordinality parity and synthetic cost experiment. Native ordinality is NO-GO; strict Python logical-record identity remains authoritative.
8. Only after these gates, implement archived LIVE XAUUSD ticks and transactional checkpoints first; add other fact groups in later accepted slices.

The active scope remains HFM LIVE / HFMarketsKE-Live2 / XAUUSD. XAUUSD247 remains preserved historical evidence and is excluded from active input. The normalizer remains unimplemented and production research.duckdb must not be created until the gates above pass.


### 11.8 Assessment revision identity correction — implemented and host-verified (2026-11-17)

The snapshot archive retry defect is fixed in commit `01585c4216987cb57dc7a065486e5a21c4ad47b4`. The publisher verifies an existing matching gzip object before idempotent success, repairs only a missing object from exact hash/size-matching bytes, and rejects corruption without overwriting it.

The A→B→A assessment identity defect is fixed in commit `e05052232b5e5a584da39e90b570cc1d989a5c0e`. `source_set_fingerprint` includes each path's `head_source_object_id` and monotonic `observation_count` alongside path and head hash. Unchanged observations do not advance the counter. Assessment supersession orders by `created_utc DESC, rowid DESC`, preserving deterministic insertion order for same-second assessments.

Host validation on 2026-11-17: **41/41** focused archive-catalogue tests and **117/117** tests across the complete research suite passed. The local worktree was clean at the remote branch head. Non-failing ResourceWarnings from existing test fixtures/connection handling remain cleanup work. No normalizer or production `research.duckdb` was created.

The regression test verifies A1 → B → A2, the exact supersession chain, equal-second ordering and unchanged-rescan idempotency after the reversion. The correction changes assessment identity/history only; it does not authorize normalized admission or clear quarantine.


### 11.9 Persistent source admission, quarantine and source epochs — design plus host-accepted isolated prototype (2026-11-17)

This section turns the normative admission rules in §11.7 into an implementable state protocol. The isolated DuckDB state prototype is host-accepted; the SQLite/archive adapter remains unimplemented. No production normalizer or `research.duckdb` is authorized.

#### Existing behavior and why the latest head is insufficient

`ingest.process_run` plans each changed source revision and `commit_source_observation` appends the observation and advances `source_path_heads` for all changed hashes, including `REVERSION`, `SHRUNK`, `PREFIX_CHANGED` and `PREFIX_UNKNOWN`. It correctly preserves the raw observed state. `chunks.validation_status` is derived from structural/collector findings; a syntactically valid file can be marked `valid` even when its revision is unsafe to append.

Therefore SQLite `source_path_heads` is the latest observed source state, not the accepted normalized checkpoint, and `chunks.validation_status` is not revision admission or analytical eligibility. The normalizer must inspect the complete transition history; a later append-looking head must not conceal an unsafe intermediate event.

#### State ownership and identities

SQLite `index.sqlite3` remains the read-only observed-evidence catalogue during normalization. DuckDB alone owns accepted checkpoints, active quarantine, source epochs and admission history. The logical source key is `(source_namespace, run_id, source_relative_path)`.

DuckDB state consists of:
- `source_path_control`: current projection per logical source key, including active epoch, `ACTIVE`/`QUARANTINED` state, active quarantine event and last observed catalogue cursor.
- `source_path_epochs`: one continuous lineage per source path, with opening/closing decision references and lifecycle status.
- `source_path_checkpoints`: accepted source object/hash, record count, header/schema fingerprint, exact accepted raw-byte prefix SHA-256, last accepted SQLite observation ID and path generation, keyed by `source_epoch_id`.
- `source_admission_events`: append-only record of candidate, acceptance, no-op, quarantine and reconciliation outcomes, including observed relationship, reason, ruleset, timestamp and decision reference.

The SQLite `source_file_observations.id` is the ordered cursor for a path's observation history. Persist the last accepted cursor and `source_path_heads.observation_count`. Read all later path observations in ID order from one bounded catalogue snapshot. If the cursor is missing, the generation regresses or history is inconsistent, fail closed. Unchanged scans are not new events and must not advance either cursor.

#### Admission algorithm

1. Read a bounded, read-only SQLite snapshot of the current observed head and transition rows after the accepted cursor. Do not hold a cross-database transaction open.
2. Verify the candidate immutable gzip object against catalogue object ID, decompressed SHA-256 and original byte size. Confirm exact LIVE / HFMarketsKE-Live2 / XAUUSD identity, required schema/header and source-record semantics. Never read active Common Files data in the normalizer.
3. Without an accepted epoch, `FIRST_SEEN` may establish a baseline only when the complete observed history has no unsafe transition and the current immutable object is fully verified. `MIGRATION_BOOTSTRAP` requires explicit reconciliation because legacy revision chronology is unknown.
4. With an accepted epoch, any transition after the accepted cursor with relationship `REVERSION`, `SHRUNK`, `PREFIX_CHANGED`, `PREFIX_UNKNOWN` or `MIGRATION_BOOTSTRAP` quarantines the path. Missing/corrupt archive objects, missing cursors, generation regression and inconsistent history also quarantine. A later safe-looking event does not erase an earlier unsafe event.
5. `APPEND_ONLY` is only a candidate. Compare the current immutable source byte-for-byte against the exact raw-byte prefix recorded in the accepted checkpoint; validate schema and row-number mapping; then add only source records after the accepted data-record count. `UNCHANGED` is a no-op only when object identity and prefix agree with that checkpoint.
6. Keep structural validity, revision compatibility and analytical eligibility independent. Preserve verified raw source occurrences; quality rules may exclude records from validated views, but source evidence is not silently deleted.
7. If an append-compatible suffix contains no additional complete data records, defer it without changing the accepted checkpoint or quarantining the path. Re-evaluate the unaccepted observation chain when a later complete suffix appears.
8. Baseline, append and reconciliation facts must be committed through a required fact-writer callback in the same DuckDB transaction as the checkpoint and admission event.

When a path is quarantined, one DuckDB transaction appends the quarantine event and moves `source_path_control` to `QUARANTINED`. No candidate facts or checkpoint advancement are committed. The raw archiver continues independently; normalizer restarts and later scans refuse the path until explicit reconciliation.

#### Explicit reconciliation and epoch rebase

An operator must issue an auditable reconciliation with a unique decision ID, operator identity, timestamp, reason, evidence references, prior quarantine event, and selected **current observed head** from the bounded catalogue snapshot. The selected object ID/hash/size/schema/record count must pass archive integrity and exact source identity checks.

A successful reconciliation creates a new `source_epoch_id` and establishes a full baseline from the selected immutable object. The old epoch/checkpoint is closed but its facts and history are never deleted, edited or rolled backward. New-epoch facts, quality state, baseline checkpoint, reconciliation event and active-control transition commit in one DuckDB transaction. A crash or validation failure leaves the old epoch and active quarantine unchanged.

Normalized occurrence identity is `(source_epoch_id, data_record_ordinal)`. Ordinary append revisions stay in one epoch, so committed prefix rows are not duplicated. A rebase starts a new epoch, allowing reused record numbers or previously seen source content to be preserved as distinct lineage without overwriting closed-epoch facts. Default analytical views use one epoch per logical path; any cross-epoch dataset must record the explicit epoch set and reconciliation-aware policy. A manual SQL checkpoint reset is not reconciliation.

#### Failure and acceptance tests

- FIRST_SEEN baseline with safe history, unchanged no-op and one-or-more append transitions after a single accepted cursor.
- Each unsafe relationship before or after baseline, including an unsafe intermediate event followed by a safe-looking latest head.
- `chunks.validation_status='valid'` cannot bypass revision quarantine.
- Missing/corrupt archives, missing observation cursor, history inconsistency and generation regression.
- Quarantine persistence across process restart and later raw scans.
- Audited/idempotent reconciliation, exact current-head baseline validation, new-epoch creation and preservation of closed-epoch facts.
- Same source record number in two epochs remains distinct; default views do not silently combine epochs.
- Crash atomicity across facts, quality state, admission event, checkpoint and path-control state.

#### Plan challenge

- **What breaks:** latest-head-only checks miss transient non-append transitions; in-memory quarantine is lost on restart; in-place rebasing can overwrite facts or misidentify reused record numbers.
- **What is overkill:** a second SQLite quarantine ledger, a distributed admission service or cross-database transaction. DuckDB owns normalized state and SQLite already preserves observed transition history.
- **What was missing:** a durable observation cursor, a persisted quarantine projection, and an epoch identity to make explicit rebase safe and auditable.

`source_admission.py` implements the pure admission decision function and DuckDB persistence for source control, epochs, checkpoints, quarantine and operator reconciliation. `tests/test_source_admission.py` contains 25 tests using disposable file-backed DuckDB databases and synthetic observations. Host acceptance on 2026-11-17 at commit `f136fa09d54e5472e96861d382d31d01b8e7ff03` passed **25/25** isolated admission tests and **142/142** full research tests; the worktree was clean. Two non-failing `ResourceWarning`s from existing gzip test fixtures remain cleanup work. The module consumes externally verified snapshot/prefix inputs and does not implement the SQLite catalogue reader, archive verifier, CSV parser or fact loader. It is not wired into `ingest.py`.

Snapshot catalogue coverage/reconciliation and the DuckDB parser/CSV source-record semantics gates were subsequently completed; see §§11.19–11.20. Exporter/collector coexistence and clean MetaEditor compile remain independent operational gates. The typed source-family adapters and production fact writer are still unimplemented. Do not create production `research.duckdb` yet.


### 11.10 Read-only SQLite catalogue snapshot adapter — implemented and host-accepted (2026-11-17)

The implementation is committed at research/tools/xauusd_market_data/catalogue_snapshot.py. It translates a consistent one-path SQLite catalogue view into the source_admission PathSnapshot contract. It does not read active Common Files, modify ingest.py's raw-preservation behavior, load normalized facts or create research.duckdb. Host acceptance evidence is recorded at the end of this section.

#### Catalogue facts discovered during source audit

source_file_observations.id is a global AUTOINCREMENT key; IDs for a particular path may have gaps. source_path_heads.observation_count is a per-path generation. The adapter must require strictly increasing IDs and compare the count of observations for that path with the generation, not require consecutive IDs.

source_path_heads must agree with the final observation's hash, object ID and size. source_objects has deterministic content identity from run_id, relative_path and SHA-256. Every observation must resolve to the matching source object. source_objects.record_count is set by the current ingestor, but header_fingerprint is nullable because current commit_source_observation call sites omit header_fp. The adapter derives the ordered header fingerprint from archived CSV bytes and compares any stored value. chunks.validation_status remains non-authoritative.

The exact source run ID is fully qualified as mode|server|source_run_id in SQLite. Tick CSV rows carry the unqualified source_run_id. The only eligible path family is ticks_XAUUSD_*.csv, with every row identifying XAUUSD and that source_run_id, under LIVE / HFMarketsKE-Live2. XAUUSD247 is excluded.

#### Snapshot protocol

Open index.sqlite3 with SQLite URI mode=ro and PRAGMA query_only=ON. Start one explicit read transaction. In that same transaction, read the run identity, path head, ordered path observations, source-object/chunk metadata and accepted-object metadata for prefix comparison. A second connection or later SELECT must not be used to fill missing fields in the same snapshot. The adapter implementation now follows this boundary.

The path metadata must be materialized and the SQLite transaction closed before archive hashing/decompression. The catalogue writer uses DELETE journal mode; a long-lived reader can block writer commit. A later catalogue append after release does not invalidate the captured coherent view: immutable content-addressed objects can be verified independently, the captured observation cursor is accepted as-of that view, and a subsequent scan handles the later transition.

For an accepted checkpoint, prove its cursor exists for this path, the number of observations through that ID equals accepted_observation_count, and the cursor row matches the accepted source-object ID/hash. Return only observations after the cursor. Check that the suffix count plus accepted generation equals the path head generation. For a first baseline and explicit reconciliation, supply the complete ordered path history. IDs may have gaps but may not repeat or move backwards.

#### Archive and CSV verification

The existing verify_archived_gzip helper reads the entire decompressed object into memory. The adapter does not use it for tick archives. It streams each gzip file to EOF in fixed-size blocks, calculates decompressed SHA-256 and byte count, and lets gzip trailer/CRC failures surface. It uses safe_join to reject traversal and symlink components. It then reopens the verified object for a streaming UTF-8-sig CSV pass; requires unique/required tick headers, counts logical data rows, checks row shape, and requires symbol=XAUUSD and CSV run_id equal to the run_id suffix. It derives the header fingerprint from ordered header names and compares derived values against catalogue metadata when present. Verification is cached per source-object ID for one snapshot. An unterminated incomplete final CSV row is counted as an observed row to match the ingestor's catalogue row_count, but excluded from complete_record_count; a short newline-terminated row is rejected. This distinction is what allows a partial append tail to DEFER and later complete without fabricating a tick.

For APPEND, compare the current head's decompressed bytes with the previously accepted immutable object for exactly the checkpoint's accepted byte length. Require exact equality and verify the digest of that old prefix equals checkpoint.prefix_sha256. The current head is verified against its full catalogue hash and size separately. For both BASELINE and APPEND, the new checkpoint's accepted-prefix digest is the full current head SHA-256; the old checkpoint digest is only the prefix-comparison target.

Reconciliation is a deliberate new epoch: require complete ordered catalogue history/cursor evidence and a fully verified current head, but do not require unavailable historical archives to be restored. The prior epoch's normalized facts/checkpoint remain preserved.

#### Failure semantics and state-machine seam

A permanent evidence-integrity defect must quarantine the logical source path. Some defects, including a missing current head, cannot be represented honestly by the existing PathSnapshot type. `source_admission.apply_catalogue_failure` now stores a quarantine event with nullable observed object/cursor fields and never fabricates a head. It preserves the old epoch/checkpoint. Transient SQLite busy/locked, permissions, temporary I/O or database availability failures raise CatalogueUnavailableError; they must abort the scan without mutating DuckDB. The adapter never repairs or writes SQLite.

The state machine should allow optional historical record-count/header metadata only for reconciliation snapshots. The reconciliation path verifies full ordered cursor history and the current head; normal baseline/append still require verified object/schema/record metadata for every relevant revision.

#### Acceptance and plan challenge

Tests use temporary SQLite catalogue/archive fixtures and temporary DuckDB state. They prove read-only access, concurrent-writer snapshot consistency, global ID gaps, generation/cursor/head agreement, source-object identity, nullable header metadata, gzip CRC/hash/size and path safety, CSV header/row/symbol/run identity, exact prefix compare, unsafe intermediate history, missing/corrupt objects, DEFER, reconciliation with a missing old archive, persistent quarantine and transient read failure with no DuckDB mutation. No tests use MT5 Common Files or a production database.

- **What breaks:** global IDs mistaken for per-path generations, separate SQLite reads producing a mixed head/history, header fingerprints assumed to exist, full-file gzip decompression held in memory, long DELETE-journal readers delaying ingestion, and temporary SQLite lock errors creating permanent quarantine.
- **What is overkill:** switching journal mode, a second catalogue, a full database clone, a cross-database transaction or a long-running admission service.
- **What was missing:** accepted-cursor row identity/count proof, release of the read transaction before archive I/O, streamed verification, typed operational versus integrity failures, and quarantine without fake head metadata.

Implementation files: `xauusd_market_data/catalogue_snapshot.py`, `xauusd_market_data/source_admission.py` and their regression tests. SQLite remains observed raw evidence; DuckDB remains accepted normalized state. The adapter is not wired into `ingest.py` and no production fact loader exists.

Host acceptance on 2026-11-17 at commit `8006f6fb2753aa86693cc2802b900f12f5ee2cc7`:

- Host environment: Python 3.14.4 and DuckDB 2.0.0.
- Catalogue adapter suite: **27/27 passed**.
- Source-admission suite: **28/28 passed**.
- Full research suite: **172/172 passed**.
- Command exit code: **0**; final worktree was clean at the exact branch head.
- Two non-failing `ResourceWarning` diagnostics came from existing archive-catalogue test-fixture writers in `test_archive_catalogue.py`. The tests passed; fixture cleanup remains follow-up work.

This accepts the adapter and admission state contract against disposable SQLite/archive/DuckDB fixtures. It does not prove coverage/reconciliation of every real LIVE snapshot, implement or validate normalized fact loading, create production `research.duckdb`, or authorize changes to the active MT5 collector/runtime.

The adapter does not authorize normalized facts or production database creation.


### 11.11 Snapshot catalogue coverage and identity-aware reconciliation — implemented and host-accepted (2026-11-17)

The publisher archives snapshots only when `--archive-root` is supplied. Because final JSON publication, gzip publication, catalogue-row insertion and SQLite commit are separate durability steps, a published file or canonical gzip can survive without a `snapshot_objects` row. The adapter in §11.10 does not close this separate snapshot-catalogue gap.

The implemented `snapshot_reconciliation.py` audit/apply command has 34 uniquely named regression tests, all host-accepted against disposable fixtures. Host execution passed 34/34 reconciliation tests, 18/18 publisher regression tests and 206/206 full research tests at commit `444cbf1241fb33eae35d05227eb36d21c205885f` on Python 3.14.4 / DuckDB 2.0.0; exit code 0 and clean worktree. Audit is read-only by default and reports to stdout. It requires an existing `published_dir` and existing `archive_root/index.sqlite3`; it may not create directories, databases, migrations or report files. It shares the publisher's `.snapshot-publisher.lock` file, which may be created in the published directory if absent, and reads catalogue metadata in one short SQLite read-only transaction, closing that transaction before archive verification. It must not call migration-capable `connect_catalogue`.

A published `<snapshot_id>.json` is a recovery anchor only after stable-file checks, strict JSON decoding (duplicate keys and NaN/Infinity rejected), exact filename/embedded ID agreement, pinned schema validation, and LIVE / real / HFMarketsKE-Live2 / HFM / XAUUSD packet validation. A canonical gzip path `snapshots/real/HFMarketsKE-Live2/<sha256>.json.gz` is not trusted by name alone: stream to EOF, verify CRC, decompressed length and SHA-256 against its filename, then validate the embedded packet and snapshot ID. This permits recovery from a genuine crash-after-gzip-before-catalogue window while preserving the rule that anonymous/corrupt gzip files are not auto-registered.

For each snapshot ID, zero catalogue rows is a missing-row candidate; one row must match raw SHA-256, byte size, account mode, server and schema and its archive must verify; multiple/conflicting rows are blocked. Exact validated bytes may be passed to `archive_published_snapshot` for idempotent registration or missing-object repair. Existing corrupt objects are preserved and block the item. The optional `snapshot_objects.run_id` remains NULL because the exporter does not provide a collector run ID; do not infer one. Apply requires an explicit flag and commits one snapshot identity per transaction. It does not write to `ingest.py`, access MT5 Common Files, change the active collector, or create production `research.duckdb`.

Plan challenge:
- **Failure modes:** stale or replaced JSON, filename/embedded ID disagreement, same-ID/different-hash conflicts, symlink/path escape, gzip CRC/hash mismatch, duplicate catalogue rows, publisher races, read locks held during decompression, and accidental database creation/migration.
- **Overkill:** another catalogue, schema migration, service/daemon, general-purpose workflow engine, or registration of every generic `.gz` file.
- **Missing distinction:** a gzip's path alone is insufficient, but a canonical snapshot gzip with verified content and embedded packet identity can be recovered; unrecognizable files stay anonymous findings.

The host run emitted two non-failing `ResourceWarning` diagnostics from existing gzip fixture writers in `test_archive_catalogue.py`; both tests passed. The duplicate-name test-definition defect found during review was corrected before acceptance, and all 34 uniquely named methods were discovered and executed.

This accepts the reconciliation implementation against disposable fixtures only. It does not establish coverage of the actual published LIVE directory or authorize applying real catalogue repairs. The next step is the default read-only audit against the exact real `published_dir` and `archive_root`; review its complete report before any `--apply`. The real-data audit must not be confused with unit-test acceptance.


### 11.12 LIVE-only raw archive bootstrap and CLI scope integrity — pre-implementation gate (2026-11-17)

The real published-snapshot reconciliation audit cannot yet run because the documented archive root and `index.sqlite3` are absent. Do not satisfy the reconciler by creating an empty catalogue. The original HFM Common Files source is available and contains two manifest-backed LIVE / HFMarketsKE-Live2 runs. Host inventory found:

- STOPPED run `20261116_125446_93500228`: 126 CSVs, one XAUUSD tick file, 117 XAUUSD bar files, approximately 1.39 MiB.
- RUNNING run `20261116_125554_93567973`: 143 CSVs, 13 XAUUSD tick files, 122 XAUUSD bar files, approximately 102.50 MiB. Newest file mtime at inventory was 2026-11-17 11:52:05 +03:00.
- Both manifests specify LIVE / HFMarketsKE-Live2 / XAUUSD, HFM Investments Ltd, KES and collector v1.05. No run-tree symlinks were observed.
- Home filesystem had 16.79 GiB free at inventory time; source and proposed destination were on the same filesystem device. Recheck exact filesystem type and free space before archival.

A whole-tree dry run also examined DEMO and surfaced an invalid UTF-8 manifest and a malformed manifest CSV. More importantly, `ingest.py` catches per-run dry-run errors but then returns 0 unconditionally. The dry run parses manifests and uses `stable_stat` to count stable CSV files; it does not call `inspect_csv`, hash/copy source bytes or validate tick sequences. Exit code zero was therefore not evidence that every selected source passed.

#### Implementation draft and acceptance state

The draft implementation is pushed in `research/tools/xauusd_market_data/ingest.py` with six new focused tests at commit `f3d78d532f21908f6a57cc639b813818caf184d6`. The branch has not yet been host-tested. Do not perform an actual archive write until the scoped ingestor tests and full research suite pass on the pinned host.

#### Required design

Implement paired `--account-mode` and `--server` selectors. They must be supplied together. Filter the candidate run paths by the exact three-part relative path mode/server/run before parsing manifests, so malformed excluded DEMO manifests cannot cause an error in a LIVE-only invocation. Then independently cross-check manifest `account_mode` and `server` against the selected tuple. Fail when the selected tuple yields no runs. Retain the unfiltered default for compatibility, but all research archive commands must specify LIVE / HFMarketsKE-Live2.

Dry-run must report selected runs, stable CSV files, unstable CSV files and errors; any selected-run manifest decode or identity failure must return non-zero. Clarify in help/output that the dry run proves only manifest parse/identity and file stability, not CSV schema or tick correctness. It must not create the archive root, SQLite database, bytecode or persistent report.

The RUNNING run remains concurrent source input. Preserve existing per-file settling, hash verification during immutable gzip copy, and the append-only source-observation model. Do not claim a multi-file atomic snapshot. Unstable tick-file sets must be deferred as a unit by the existing ingestion logic; later scans may record subsequent immutable revisions. Source admission remains separate and can reject unsafe revisions.

#### Plan challenge

- **Failure modes:** selector applied after manifest parsing; path/manifest identity mismatch; dry-run false success; a selected empty scope that silently passes; interpreting dry-run stability as CSV validity; or treating the RUNNING directory as static.
- **Overkill:** another catalogue, separate LIVE staging tree, new database migration, stopping the collector, or background process.
- **Missing:** exact source-scope selection, manifest cross-check, accurate dry-run error aggregation, no-empty-scope guarantee and tests proving malformed excluded DEMO input is never parsed.

#### Acceptance order

1. Update PRD, long/short architecture, operator README and this design before coding.
2. Add tests for paired selector validation, pre-parse DEMO exclusion, manifest/path mismatch, empty selected scope, non-zero selected-run dry-run errors, stable/unstable counts and no archive/database creation.
3. Host-accept focused ingestor tests and the full suite.
4. Run the exact LIVE-only dry run and review its complete output.
5. Recheck mount type/free capacity, then execute explicit LIVE-only archive ingestion. This creates immutable gzip source objects and the SQLite raw catalogue only.
6. Run the snapshot reconciler in default read-only mode against the existing catalogue and the ten LIVE published JSON files. Review all findings before any explicit `--apply`.

That statement described the pre-write design stage and is superseded by the dated host ingestion result below. The first write created a partial archive and failed before catalogue rows committed; preserve and inspect it read-only. No source files were intentionally modified, DEMO remains excluded, and no normalized facts or production `research.duckdb` were created.


#### 2026-11-17 host ingestion result and correction implementation

The CLI scope implementation was host-accepted at `c152ec1e7faa25fbcee46036cda5b820b8cafc8b` with 23/23 focused ingestor tests and 212/212 full research tests. The exact LIVE-only dry run selected two `HFMarketsKE-Live2` runs and reported 266 stable CSV files, 3 unstable files and zero errors. The destination was ext4, read-write, with approximately 17 GiB free.

The first actual archive attempt created the SQLite catalogue file but aborted when indexing `events.csv`. A surplus CSV row field was exposed by `csv.DictReader` under key `None`; the event fingerprint's `json.dumps(row, sort_keys=True)` raised a `TypeError` while sorting mixed `None` and string keys. The database remained structurally valid, but the run transaction rolled back with zero catalogue run/chunk/source-object/observation/head rows. Immutable gzip files may already exist because object publication precedes the database commit. Treat the directory as a partial archive and inventory it read-only; do not delete/recreate or retry until the patch is host-accepted.

The correction is pushed at `569c4a8b202e6a051610cb99d54b0e772cb92a9d`. It centralizes DictReader-row serialization while preserving the historical representation for well-formed rows, retains overflow cells deterministically, applies the helper to quality-event, stable occurrence and symbol-spec fingerprints, validates optional event integers and performs orphan discovery after selected-run processing. Regression tests cover those behaviors and adoption of a matching pre-existing gzip object. The code and tests are pushed but not yet host-accepted; run the focused and full suites before attempting a retry. This correction does not alter the LIVE source contract, collector runtime, XAUUSD247 exclusion or downstream normalized-store gates.

### 11.13 LIVE archive second-retry failure: strict SQLite-safe event integers (2026-11-17)

The canonical DictReader-row serialization/retry correction was host-accepted at `1c99aa1f86d01a2e1c36863565e23b27fcddfc39`: 43/43 archive-catalogue tests and 216/216 full research tests passed on Python 3.14.4 / DuckDB 2.0.0 with exit code zero and a clean worktree.

The next scoped LIVE ingestion progressed past the original mixed-key fingerprint failure but raised `OverflowError: Python int too large to convert to SQLite INTEGER` in `insert_quality_events_from_bytes`. The per-run SQLite transaction rolled back, leaving the catalogue empty. A read-only audit then found 119 gzip objects, all decompressible, zero corrupt objects, no symlinks or temporary files, and a healthy SQLite database with zero catalogue rows. All 119 gzip objects are unregistered and must be preserved for retry recovery.

The source diagnostic found:
- STOPPED run `20261116_125446_93500228`: `events.csv` has 15 header columns and 20 records; record 4 has 16 columns. Its mapped `batch_sequence` value is the run ID `20261116_125446_93500228`.
- RUNNING run `20261116_125554_93567973`: 15 header columns and 104 records, all 15 columns wide.

Python `int()` accepts underscores between digit groups, so this run ID was parsed as an enormous integer. SQLite INTEGER is signed 64-bit and rejects the value. The original malformed row was already detected by width validation, but the inspector's event-number check used permissive `int()` and occurred after an early continue for malformed rows.

The follow-up implementation and regression tests were committed at `f00a1e4cb6aee8dfa74e45fdd7be6343e00f7095`; a duplicate test method was removed in the latest branch tree at `97a2381b2644e663b121246f65cbddc95b018212`:
- Shared optional integer parsing accepts strict ASCII decimal strings with optional sign and validates the SQLite signed-64-bit bounds.
- Run IDs with underscores, non-decimal text and either overflow direction map to SQL `NULL`; never clamp, truncate or substitute zero.
- `inspect_csv` uses this parser before malformed-row early-continue, so malformed width and invalid mapped numeric field are both explicit `ingest_issues`.
- The original CSV bytes, excess cells and canonical row fingerprint remain preserved. If the row is structurally malformed, all three optional numeric projections are SQL `NULL`; apparently numeric cells from a misaligned row are not reinterpreted.
- Regression tests cover underscore identifiers, positive/negative overflow, both signed-int64 boundaries and a malformed event row with a run ID in the `batch_sequence` slot.

A final fail-closed projection hardening is committed at `a35db1aca6afbee8ea788341a27e6135e4916af6`: if an event row has surplus or missing cells, all three optional numeric projections are `NULL`. Tests assert this for both legacy event indexing and stable occurrence indexing. The raw CSV/fingerprint remains exact. The latest correction is not yet host-accepted. Next: sync `f00a1e4`, run focused archive catalogue and ingestor tests and the full suite on the pinned host, then retry against the existing archive. Do not delete or recreate the database or any of the 119 gzip objects. After successful ingestion, verify all referenced objects and exact LIVE-only scope before the read-only snapshot reconciliation gate. No normalized facts or production `research.duckdb` are authorized here.



### 11.14 LIVE archive populated; integrity and source coverage still open (2026-11-17)

This section supersedes the earlier statement at the end of §11.13 that the catalogue was empty and 119 gzip objects were unregistered. That was the pre-retry state.

At branch HEAD `b50a9e943642a9ff0272dc4852da3de6989e3aec`, strict decimal/int64 parsing and fail-closed event integer projection are present. Host acceptance of this exact HEAD remains unverified. The latest exact-scope LIVE / HFMarketsKE-Live2 ingestion supplied by the operator reported:

- Runs selected: 2.
- Newly archived: 5.
- Skipped or unstable: 264 (includes unchanged already-catalogued files; not an unstable-only count).
- Validation issues: 12.
- Exit code: 1.

The five new source objects are append-only revisions of H1, H4, M15, M1 and M5 bar CSVs in the RUNNING run. Because that run remains active, the source tree is concurrent and not a multi-file atomic snapshot. A later read-only classification found 261 unchanged catalogued files and the same five append-only bar paths; M1 byte size changed between observations. Three files were uncatalogued at that classification: quote_snapshots.csv was stable at 3,895,640 bytes during its settle check; clock_samples.csv and forming_bars.csv were unstable. Do not infer they remain in that state later.

Read-only SQLite diagnostics after the ingestion attempt reported:

- `PRAGMA integrity_check`: `ok`.
- `PRAGMA foreign_key_check`: zero violations.
- Runs: 2; source_objects: 271; source_file_observations: 271; source_path_heads: 266.
- ingest_issues: 12; run_quality_issues: 5; archive_integrity_findings: 0.

The issue rows include multiple representations of underlying findings. The distinct source-quality findings are: an over-wide event row in the STOPPED run (record 4 has 16 cells against 15 headers, and its run-ID-like value must not be projected as a numeric batch sequence); CopyTicks API error 4403 with a degraded/paused poll in that run; and an UNVERIFIED batch/poll paused in the RUNNING run. Do not call these 12 independent defects. Preserve the raw rows and classify quality at occurrence/batch/run levels.

A zero count in `archive_integrity_findings` does not prove all 271 gzip objects are intact. The next archive gate is a read-only streaming pass over every referenced object: safe path resolution, no symlink traversal, gzip read to EOF/CRC, decompressed byte count and SHA-256 equality with source_objects metadata. Reconcile any missing, corrupt, mismatched or unreferenced objects; never delete or overwrite them. Run snapshot reconciliation separately in default read-only mode against the actual published LIVE directory and existing catalogue.

**Current state:** SQLite catalogue is populated and structurally healthy, but the ingestion command exited 1 and validation findings remain. No source path has been accepted into DuckDB. No normalized facts or production `research.duckdb` exist. Do not start the normalizer or analytical reports on these catalogue projections.

**Historical next gates at this 2026-11-17 checkpoint:** exact-HEAD host acceptance, the full archive audit, stable observation/archive of the uncatalogued quote/clock/forming-bar sources, snapshot reconciliation and exporter/collector coexistence were still being worked. The logical CSV/DuckDB ordinality gate was subsequently closed in §11.20. The current implementation sequence is defined in §§11.19–11.20 and the updated architecture documents. The active research tuple remains HFM LIVE / HFMarketsKE-Live2 / XAUUSD only; DEMO is engineering-only; XAUUSD247/Gold247 is excluded; the active MT5 collector/runtime is not to be disturbed.

### 11.14 Current XAUUSD-only research toolkit and quality-engine design (2026-11-17)

**Scope supersession:** Earlier sections of this document preserve the original collector design and its historical instrument discussion. They are not the current admission scope. The active research path is exactly **HFM LIVE / HFMarketsKE-Live2 / XAUUSD**. The earlier multi-instrument allowlist in §1 item 4 and §3.6 is superseded. Do not read, ingest, normalize, compare or analyze excluded-instrument data in this workstream. Synthetic fixtures remain permitted only for isolated engineering tests.

The current implementation inventory is raw archive/catalogue, source admission, tick-source catalogue snapshot adapter, snapshot publisher/reconciler, benchmark harness, MQL5 collector/exporter, one JSON market-state schema and tests for those components. A production normalized fact writer, research.duckdb and the analytical toolkit are not implemented.

#### Typed source-family contract

The existing catalogue_snapshot.py implementation verifies the tick family only. Do not relax its tick header requirements to accept unrelated files. Add explicit, versioned validators/adapters for each family before normalizing it:
- tick occurrences;
- CopyTicks poll metrics;
- quote snapshots;
- clock samples;
- completed bars;
- forming-bar sightings;
- session schedules;
- instrument specifications;
- collector event occurrences;
- published JSON snapshots.

Each contract specifies path pattern, exact environment/server/symbol identity, schema/header, encoding/parser semantics, record count, source occurrence identity, archive integrity and family-specific quality rules. Unimplemented families remain raw-only.

#### Record identity and time

This supersedes the earlier §11.6 proposal to treat ordinality plus the header offset as a physical line number under a one-record-per-physical-line assumption. The canonical identity is a logical CSV data-record ordinal; physical line positions are separate diagnostics. Where a particular source contract proves one logical record per physical line, the values may coincide, but that coincidence is not a general parser guarantee.

Normalized identity is (source_epoch_id, data_record_ordinal), where the source record number is the one-based logical CSV data-record ordinal after the header. Preserve physical line start/end separately for diagnostics. Before fact loading, prove behaviour for BOM, LF, CRLF, blank rows, quoted delimiters, quoted multiline fields, malformed widths and terminal newline variants. Any ambiguous mapping defers/quarantines the source; do not infer row identity from a physical line count.

Preserve broker-server timestamps exactly. UTC remains null unless contemporaneous clock observations support a defensible mapping for that specific interval. Store the mapping method/version, source observations, offset interval and quality. Never apply a fixed current offset to the full historical run.

#### Metric and quality contract

The first offline library contains deterministic, non-directional measurements:
1. tick/quote frequency over verified elapsed intervals;
2. spread in price units and broker points with sample counts/distributions;
3. quote inter-arrival, stale age and collector poll gaps as distinct measures;
4. volatility/returns/ranges with explicit formula, sampling and window;
5. session/time-bucket summaries only after schedule and clock semantics are qualified;
6. completed-bar OHLC, alignment, duplicate/conflict and expected-interval checks;
7. clock offset, drift and consistency diagnostics.

Each result carries formula ID/version, units, exact window, source-set fingerprint, occurrence references, coverage denominator and quality state. Tick flags distinguish quote updates from trade-related updates; a tick count is not automatically a trade count. A CopyTicks error or UNVERIFIED boundary is preserved but cannot be presented as verified continuous coverage. Market quiet, closed session, stale quote and collector outage remain separate states. No missing data is synthesized.

#### Delivery and blockers

The latest malformed-event fail-closed projection fix is committed but host acceptance remains pending. Expected acceptance is 45 archive-catalogue tests, 25 ingestor tests and 218 full research tests on the pinned host. The current partial LIVE archive contains 271 gzip objects and 266 source-path heads; SQLite integrity and foreign-key checks passed, but full gzip object verification and actual ten-snapshot catalogue reconciliation are still open. The actual archive includes CopyTicks error 4403 / PARTIAL_API_ERROR_PAUSED and an UNVERIFIED_PAUSED batch. These intervals must be represented as degraded evidence, not filled or silently counted as continuous ticks.

Next: accept the pending tests; perform bounded read-only archive and snapshot verification; prove CSV record numbering and gzip suffix cost; implement typed source-family adapters and the transactional DuckDB fact writer; then implement and test pure quality/measurement functions. Production research.duckdb is created only after those gates. No collector/runtime mutation, order path, strategy or model training is authorized by this section.


### 11.15 LIVE archive and snapshot integrity verified; header metadata defect identified (2026-11-17)

This section supersedes the open archive-integrity and snapshot-coverage statements in §11.14 for the observed catalogue state.

The operator's read-only inventory verified all 271 catalogue-referenced gzip objects by reading each object to EOF and comparing decompressed byte count and SHA-256 with SQLite metadata. All 271 CSVs parsed, all 271 catalogue record counts matched logical data-record counts, and there were no archive or parser failures. The archive contains 379,521 logical records: 285,797 ticks, 85,777 poll-metric rows, 7,656 bars and 291 supporting records. There were no empty records and one width-anomalous row, the known STOPPED-run `events.csv` record 4 (16 cells against 15 header fields). SQLite integrity was `ok`, with zero foreign-key violations.

The separate default read-only snapshot reconciliation reported 10/10 published LIVE JSON snapshots as CATALOGUED_AND_VERIFIED, with zero missing catalogue rows, missing archives or gzip orphans. Archive-object integrity and observed snapshot catalogue coverage are closed for this state. This is not a semantic source admission decision.

#### Header-fingerprint investigation

All 271 computed-header comparisons were reported false by the inventory. Inspection found that both `commit_source_observation()` calls in `ingest.py::process_run()` omit `header_fp`. The operator's read-only SQL count confirmed `source_objects.header_fingerprint` is **271 NULL / 0 non-NULL**. These are missing catalogue metadata values, not 271 proven schema mismatches. The tick catalogue adapter derives the header fingerprint from the archived CSV bytes.

The repair must calculate the hash from the exact header strings, populate it for new source objects, and backfill only NULL values for existing unchanged objects from exact hash/size-verified immutable archive bytes. Because `commit_source_observation()` exits early for UNCHANGED objects, this needs a separate metadata-reconciliation path or equivalent explicit handling. Never overwrite a non-NULL conflicting value without recording and failing closed. Do not rewrite or re-archive source bytes. Add regression tests for new objects, unchanged-object backfill, idempotence and conflicting metadata.

#### Quality boundary

The 12 ingestion issue rows and five run-quality rows include repeated representations of the same underlying findings. The distinct findings include the malformed event occurrence, CopyTicks error 4403 with a degraded/paused poll in the STOPPED run, and an UNVERIFIED batch/poll pause in the RUNNING run. Preserve the raw observations and their occurrence identities. Affected tick intervals are not verified continuous coverage. Structural parsing and row-count equality do not prove every value is semantically valid.

#### Updated next order

1. Implement fingerprint persistence and NULL-only verified backfill, with host tests for new/unchanged/missing/conflicting metadata.
2. Specify and offline-test the shared MQL5 CSV serializer before production collector integration.
3. Host-accept the final malformed-row fail-closed code at exact HEAD.
4. Generate the source-family/revision admission matrix and retain the two exact degraded tick windows.
5. Prove logical CSV record ordinals and DuckDB gzip/ordinality behaviour.
6. Implement typed source-family adapters and the transactional fact writer only after admission, coexistence and parser contracts pass.

No production `research.duckdb` or descriptive LIVE report is authorized until the required source-family records have passed admission. The active scope stays HFM LIVE / HFMarketsKE-Live2 / exact XAUUSD only. No alternate instrument or environment market-data corpus is authorized; deterministic synthetic fixtures are permitted only for software tests and failure injection. The active collector/runtime remains untouched.

### 11.16 LIVE tick-quality investigation and MQL5 CSV serialization defect (2026-11-17)

This section records the follow-up operator diagnostics after §11.15. All commands were read-only and targeted the existing HFM LIVE / HFMarketsKE-Live2 archive. The code checkout used for the inspection was `2d3885267b69a2b485c69abc539db3180c9f67e8`; no collector/runtime source was modified.

#### Tick-path preflight and sequence audit

The read-only `catalogue_snapshot.build_path_snapshot()` plus pure `evaluate_source_path()` preflight found 14 current LIVE XAUUSD tick paths, 14 verified immutable source objects, 14 path-level `BASELINE` decisions, 285,797 complete tick records and zero exceptions. This did not invoke the DuckDB store, call `apply_snapshot()`, write facts or create source checkpoints. These are structural baseline candidates, not normalized-data admission.

The separate sequence audit covered both runs:
- STOPPED `20261116_125446_93500228`: 4,438 rows, sequence range 1–4,438, no gaps or duplicate sequence values.
- RUNNING `20261116_125554_93567973`: 281,359 rows, sequence range 1–281,359, no gaps or duplicate sequence values.

Sequence continuity describes the archived labels only. It cannot prove a CopyTicks request returned every upstream market tick or that the initial window is complete.

#### Exact CopyTicks findings

**STOPPED run, batch 1, poll 1**

- Requested count: 20,000.
- Returned count / fresh count / persisted rows: 4,438 / 4,438 / 4,438.
- `batch_capped=false`; `copy_error=4403`; API status `PARTIAL_ERROR`; outcome `PARTIAL_API_ERROR_PAUSED`.
- The MQL5 runtime error reference identifies 4403 as `ERR_HISTORY_TIMEOUT` (“Exceeded history request timeout”). The collector logged `COPY_TICKS_PARTIAL_ERROR` and `TICK_CURSOR_PAUSED_COPY_ERROR`, explicitly preserving rows while not advancing the cursor.
- Recorded poll duration was 572,762 microseconds. The returned broker-server timestamps run from 2026-11-13 23:45:00 to 23:59:59, while the call was recorded on 2026-11-16. This must not be recast as complete current-session data.
- All returned rows and exact source bytes remain preserved. Expected count matching actual persisted count is not a pass because the CopyTicks API returned a non-zero error.

**RUNNING run, batch 85775, poll 85776**

- The last verified cursor was `time_msc=1794873072838` with one occurrence at that timestamp.
- Polls 85765–85774 each returned the one prior cursor-overlap occurrence and persisted zero new rows.
- Poll 85775 returned zero ticks, no API error, outcome `NO_NEW_TICKS`.
- Poll 85776 requested again from the same cursor and returned two later ticks at `1794873076698` and `1794873077802`; the expected old cursor occurrence was absent.
- The collector recorded `CURSOR_OVERLAP_MISMATCH`, detail `expected_old_occurrences=1 observed=0`, then `TICK_INTERVAL_QUALITY_DEGRADED` and `TICK_CURSOR_PAUSED_UNVERIFIED`.
- The two later rows were persisted with `boundary_status=UNVERIFIED`; 2 returned / 2 fresh / 2 persisted. Their sequence labels are 281358 and 281359.

This proves an inconsistent cursor-boundary response in the captured terminal history. The available records do not establish whether the cause was transient history behavior or a defect in cursor/overlap handling. The fail-closed pause is correct. Do not delete either run, drop its observations, synthesize missing ticks or describe the affected interval as verified continuous coverage.

#### CSV row-width defect: raw record and code root cause

The known malformed record is STOPPED-run `events.csv` physical line 4. Its header contains 15 fields; the record contains 16. It is the event `TICK_CURSOR_PAUSED_COPY_ERROR`.

The collector's `OpenAppendCsv()` opens a `FILE_CSV|FILE_ANSI` handle with comma delimiter. `AppendEventRow()` passes its free-text `detail` argument directly into `FileWrite()`. The actual detail contains a comma:

`Rows were preserved, but CopyTicks reported an error; continuity is unproven so cursor will not advance`

The emitted row did not quote that delimiter. It split the detail into two values and shifted every subsequent value:
- `detail` became `Rows were preserved`;
- `run_id` became the remainder of the detail;
- `batch_sequence` became `20261116_125446_93500228`;
- the intended batch sequence and interval values shifted one column, with the final interval value becoming an extra 16th cell.

The raw source record is immutable and must remain so. The ingestion fix correctly treats the width-anomalous row as malformed and sets all optional event numeric projections to SQL NULL, preventing shifted text or numbers from becoming plausible metadata.

The MQL5 FileWrite reference specifies automatic delimiter insertion and a line terminator, but does not document a CSV field-quoting option. `FileWriteString()` is not a byte-exact substitute: in CSV/TXT mode it inserts CR before a bare LF, which would change an embedded LF in a field. Use a binary byte path instead. Relevant references:
- [MQL5 FileWrite](https://www.mql5.com/en/docs/files/filewrite)
- [MQL5 FileOpen](https://www.mql5.com/en/docs/files/fileopen)
- [MQL5 FileWriteString](https://www.mql5.com/en/docs/files/filewritestring)
- [MQL5 FileWriteArray](https://www.mql5.com/en/docs/files/filewritearray)
- [MQL5 StringToCharArray](https://www.mql5.com/en/docs/convert/stringtochararray)
- [MQL5 CopyTicks](https://www.mql5.com/en/docs/series/copyticks)
- [MQL5 runtime error codes](https://www.mql5.com/en/docs/constants/errorswarnings/errorcodes)

#### Shared CSV serializer contract

The correction must be centralized and lossless. Binary output is required because text-mode `FileWriteString()` inserts CR before a bare LF; using it would violate exact field-value round trips:

- Convert typed values to their current canonical text before field encoding. Preserve existing numeric rendering, boolean text, timestamp formatting, explicit price precision, empty values and UTF-8.
- Use comma as the delimiter and double quote as the quote character. Quote a field when it contains comma, quote, CR or LF. Double each embedded quote. Preserve embedded line breaks inside the quoted logical field.
- Join encoded values with commas and terminate each record with explicit CRLF.
- Convert the assembled record with `StringToCharArray(record, bytes, 0, WHOLE_ARRAY, CP_UTF8)`. The whole-string conversion includes a terminal NUL; exclude that final byte from the CSV payload.
- Open the file in `FILE_BIN` mode and write the remaining UTF-8 bytes with `FileWriteArray()`. Require the returned element count to equal the payload length. This avoids automatic delimiters and text-mode newline conversion. Do not mix `FileWrite()`, `FileWriteString()` or binary row emission in one file.
- Route all CSV headers and data records through the same helper. Audit every dynamic string field, especially event details, manifest values, symbol description/path/reason strings and any future free-text metadata.
- Keep CSV records append-only. Do not rewrite or re-archive malformed historical files.

A shared MQL5 include/helper is preferred over per-call-site sanitization. Replacing commas with another character is prohibited because it changes source content. Quoted multiline fields remain one logical CSV record; source occurrence identity continues to use logical record ordinal, with physical line positions tracked separately as diagnostics.

#### Offline acceptance test design

Add a test-only MQL5 Service harness (`#property service`) that calls the exact shared serializer intended for collector use. The service writes disposable files in the isolated portable terminal's local `MQL5/Files` directory, not into the live collector's Common Files run directory. Start its instance from Navigator → Services. This is intentionally chart-independent and needs no broker configuration or connected account. It must not attach, stop or reconfigure the active collector.

Input vectors must include empty/plain fields, commas, embedded quotes, CR, LF, CRLF, UTF-8 non-ASCII, leading-zero numeric-looking strings and mixed combinations. Exercise headers, data rows, multiple rows and exact field counts. In addition, write 20,000 tick-shaped rows using both the binary serializer and the current `FileWrite()` baseline; record elapsed microseconds and output bytes, and compare parsed row values without imposing an arbitrary speed threshold before measurement.

The acceptance flow is:
1. Compile the MQL5 Service harness using the actual MetaEditor compiler, stage its `.ex5` under the isolated terminal's `MQL5/Services`, then add/start the service instance from Navigator → Services. This executes through the actual MetaTrader runtime without requiring a chart.
2. Preserve its temporary output until parsed.
3. Use Python's standard-library `csv.reader` with `encoding="utf-8"` and `newline=""` to assert exact value round-trip, schema width, row count and no shifted columns.
4. Verify the bytes use the expected UTF-8 encoding and CRLF record terminators.
5. Audit every production `FileWrite()` call site that receives dynamic strings; add test vectors for affected schemas.
6. Run the research test suite after any production integration is prepared.

A Python-only reimplementation of CSV escaping is not evidence that the MQL5 runtime writer works. The harness must invoke the same MQL5 helper that production code will use.

#### Plan challenge and implementation boundary

- **What breaks:** fixing only the observed detail field; lossy replacement of commas; failing to quote quotes/newlines; changing numeric/time formatting; writing already-delimited rows via `FILE_CSV`; accepting a Python-only encoder test; or rewriting old archives.
- **What is overkill:** third-party dependencies, a separate ingestion/production service, another archive database or changing the normalized-store architecture. The test-only MQL5 Service is just a chart-independent test runner; a shared MQL5 helper and isolated integration harness are sufficient.
- **What was missing:** an explicit serializer shared by all collector file families and round-trip proof across the actual MQL5 output and Python ingestion parser.

Order: the docs/design contract, script harness and chart-independent Service harness are present. Both MQL5 programs compiled with 0 errors and 0 warnings. The Service ran twice in the isolated portable terminal; the second run's three output files passed the Python verifier (10 fixture records, 20,001 records for each 25-column benchmark, exact parsed values, UTF-8/CRLF and no NUL). Binary and legacy files were both 4,809,281 bytes. Binary timings were 78,000/78,734 μs; legacy `FileWrite()` timings were 40,029/40,834 μs, about 1.94× faster for legacy and 37.9 ms average difference per 20,000 rows. The helper is correct for the tested vectors, with measurable overhead to evaluate against real collector cadence. The isolated terminal log reported Algo Trading enabled; disable that in the isolated test terminal. Next audit every dynamic-string collector writer and define per-schema coverage. Only after that review prepare production integration separately. Keep the live collector untouched. No active-terminal restart, source rewrite, trading authority or production `research.duckdb` is authorized.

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

The repository migration of `JollaGoldReadOnlyCollector.mq5` converts all 21 former `FileWrite()` callsites (10 headers and 11 data rows across ten families) to `JollaCsvWriteRow()`. Append opens use binary `FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ`; `FileSeek(...,SEEK_END)` is checked and failed seeks close/reject the handle. Signed-long and boolean helpers preserve decimal integers and lowercase booleans. Existing server-time, price/volume precision, session-time and enum formatting remain unchanged. Tick chunk and batch flush/close, the forming-bar shared handle and the completed-bar diagnostic are preserved.

**Accepted evidence (2026-11-17):** the updated typed Common Files Service compiled with 0 errors/0 warnings and emitted `CSV_TYPED_STATUS=WRITE_PASS`. Independent verification passed all 26 expected files, ten byte-identical legacy/binary schema pairs, three special-field files, empty/BOM-only/legacy-prefix append cases and NUL rejection (`55` logical records; `10,331` bytes); cleanup passed for exactly 26 files and the empty test directory. The static production verifier passed ten exact headers, eleven complete data-row assignments, 21 shared-writer calls, zero legacy `FileWrite()` calls, binary/common/shared-read flags, fail-closed EOF seek and tick/forming-bar lifecycle invariants. MetaEditor compiled a temporary collector copy with `Result: 0 errors, 0 warnings`; its EX5 was copied only into the isolated terminal and verified at SHA-256 `fc81a8d85ed66e36471a69e0bacf1a45a0ffd1cfd538246ca29d27ce9d673e82`.

**Runtime boundary:** the collector was not attached or launched. Its append opener uses `FILE_COMMON`; MetaQuotes documents this as the Common\Files directory shared by all client terminals on the computer ([MQL5 file flags](https://www.mql5.com/en/docs/constants/io_constants/fileflags)). A separate terminal does not isolate collector output. The collector root remains `JollaResearch\HFM\<account-mode>\<server>\<run-id>`; an HFM LIVE terminal could create another LIVE run in the shared Common Files tree. End-to-end runtime acceptance is deliberately deferred until an engineering-only HFM DEMO run or a separately verified output-isolation design is selected. The active collector and LIVE output were not touched.

### 11.17 Source-object header-fingerprint repair contract (2026-11-17)

The catalogue has an existing nullable source_objects.header_fingerprint field and a canonical header_fingerprint(headers) helper. The observed 271 NULL values come from the two process_run() calls omitting header_fp; the existing UNCHANGED fast path makes an ordinary rescan insufficient, and INSERT OR IGNORE cannot update an already registered source object.

The repair is metadata-only and uses the immutable archive as authority:
- Resolve each archive_path using safe_join(); reject symlinks and path escape.
- Read the gzip object through EOF, thereby exercising gzip CRC, and compare decompressed byte length and SHA-256 with the catalogue row.
- Decode strict UTF-8 with optional UTF-8 BOM and parse the first logical CSV record as the header; compute the existing fingerprint function over the exact ordered header strings.
- A NULL is eligible for update. A matching non-NULL value is already correct. A mismatching non-NULL value is a conflict and must not be overwritten.
- The apply transaction is all-or-nothing. Re-read source-object identity/metadata inside BEGIN IMMEDIATE; update only WHERE source_object_id=? AND header_fingerprint IS NULL; abort if the row changed, disappeared or now contains a conflicting value.

The utility backfill_header_fingerprints.py requires explicit account mode and server, an existing catalogue and an existing archive root. Default execution is read-only dry-run. --apply is explicit; --verify-only recomputes and requires all scoped fields to match. It opens SQLite directly and never calls migration-capable connect_catalogue(). It does not touch mutable Common Files, gzip bytes, chunks, source observations, path heads, run assessments, snapshots or production DuckDB. Empty scope fails closed.

Ingestion changes must supply an archive-derived verified fingerprint for first-seen objects, append-only/reversion revisions and legacy chunk recovery. An unchanged observation verifies its existing source-object archive and performs only NULL metadata reconciliation; it must not add an observation or increment source-path generation. Existing conflicting fingerprints are errors.

Acceptance tests include new/append/unchanged/recovery paths; matching and conflicting existing metadata; NULL-only update and idempotence; scope isolation; no DB creation in dry-run; gzip CRC/hash/size/path/encoding/header failures; transactional rollback; and catalogue changes between preflight and apply. Run focused and full pinned-host tests before running a read-only dry-run on LIVE / HFMarketsKE-Live2. Review its complete inventory before explicit apply. Verify all fingerprints independently afterwards. Preserve the raw archive and existing source quality exceptions. Do not create production research.duckdb as part of this repair.

#### Implementation staged for host acceptance

The implementation is committed on the current feature branch. archive_catalogue.py now reads and fingerprints a CSV header only after safe-path, full gzip, decompressed-size and SHA-256 verification, checks complete source-object identity, and supports NULL-only persistence for unchanged observations without changing source observation/head generation. ingest.py supplies the verified fingerprint for new archive objects and existing-chunk recovery; it reconciles NULL-only unchanged objects and checks populated fingerprints against the header from the observed content hash without repeatedly decompressing healthy unchanged archives. backfill_header_fingerprints.py provides exact account-mode/server scoping, default read-only preflight, explicit atomic --apply and read-only --verify-only/post-apply recomputation. The test suite now covers first-seen, unchanged, append-only, existing-chunk recovery, identity/fingerprint conflicts, dry-run, apply/idempotence, corrupt/missing/size/hash/path/encoding/header failures and rollback. **Pinned-host focused and full research test acceptance is pending. The production catalogue and archive have not been modified.**


### 11.18 Header-fingerprint backfill complete; next source-record gate (2026-11-17)

This section supersedes the pending host-acceptance and pending real-catalogue write statements in §11.17. Earlier implementation history and failure records remain preserved.

#### Pinned-host acceptance

The implementation was tested at feature-branch code commit `83104134d4494dddd2afd34b0a06c6fa2190c260` on the pinned host (Python 3.14.4 / DuckDB 2.0.0):

- Collector source-contract tests: **6/6 passed**.
- Header-fingerprint backfill tests: **13/13 passed**.
- Full research suite: **237/237 passed**.
- Final worktree: clean.

Non-failing ResourceWarnings from existing test fixtures/database cleanup were emitted; no test failed because of them.

#### Read-only preflight and backup

The exact scope was LIVE / HFMarketsKE-Live2. The read-only preflight reported:

```text
HEADER_FP_INVENTORY=objects=271 verified=271 errors=0 missing=271 matching=0
HEADER_FP_DRY_RUN=PASS would_update=271 catalogue_unchanged=true
```

Before applying, an SQLite online backup was created at:

`$HOME/jolla-market-research/backups/index.sqlite3.before-header-fingerprint-backfill-20261117T165047Z.sqlite3`

The backup passed `PRAGMA integrity_check`; the source and backup both reported 271 source objects and 271 NULL fingerprints.

#### Apply and independent verification

The explicit NULL-only transaction reported:

```text
HEADER_FP_APPLY=PASS updated=271 already_correct=0
HEADER_FP_POST_VERIFY=PASS objects=271 all_fingerprints_recomputed=true
HEADER_FP_VERIFY=PASS objects=271 all_fingerprints_recomputed=true
```

The post-apply scan and separate read-only verification both re-read the archived objects, validated gzip to EOF/CRC and decompressed size/SHA-256, parsed the logical header and independently recomputed every fingerprint. Final catalogue state for the selected scope: 271/271 correct, zero missing, zero conflicts, zero verification errors.

No original CSV or gzip object was rewritten. Only the missing `source_objects.header_fingerprint` metadata was populated. The active collector/runtime, Common Files, source observations, path heads, chunks and published snapshots were not modified by this repair. No production `research.duckdb` or normalized facts were created.

#### Parser and source-record gate — completed in §11.20

The pinned DuckDB 2.0.0 matrix rejected native gzip `read_csv ... WITH ORDINALITY` as source identity. Keep the strict Python logical-record parser as the authority and preserve full gzip EOF/CRC, decompressed-size and SHA-256 verification as a separate admission prerequisite. The host synthetic parser-path medians and their limitations are recorded in §11.20.

Next, finalize explicit typed contracts for the remaining source families and design/challenge the tick-only fact writer through the existing source-admission callback. Facts, quality state, admission events and accepted checkpoints must commit in one DuckDB transaction. Production `research.duckdb` remains blocked until transaction, admission, recovery and multi-run tests pass.

The two degraded tick intervals remain explicitly degraded. This work does not authorize a descriptive LIVE report, Qwen shadow runner, model training, collector runtime change or any broker command path. The active source remains HFM LIVE / HFMarketsKE-Live2 / XAUUSD; XAUUSD247/Gold247 remains excluded.


### 11.19 HFM LIVE-only market-data engineering and analysis roadmap (2026-11-18)

This section is the current workstream instruction. Earlier symbol exploration elsewhere in this historical document is retained only as audit context; it does not authorize another instrument/environment dataset for ingestion, testing, analysis or comparison. The only market-data source is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. Synthetic fixtures are permitted only for deterministic software tests and failure injection.

#### Pinned-host parser/tooling evidence

The pinned host first reported the complete research suite at 257/257 tests at commit `05d0a3546a339a858eef6c39047324e4284b708c`. The subsequent DuckDB 2.0.0 acceptance at `e1c113ce0a6ba34669bb25925b93f605e4864ea9` passed 264/264 tests in 20.931 seconds; see §11.20. The exact eight-file HFM LIVE fixture audit passed all hashes, preserving 183,273 source rows and identifying 183,272 rows in the eligible benchmark prefix. The final boundary row remains preserved in the raw file.

These tests and fixture checks do not establish production fact ingestion, full rolling-archive freshness, a complete quality engine, implemented analysis tools or a market report.

#### Initial read-only tools

The first seven tools are tick frequency, spread distribution, quote-gap/inter-arrival, volatility/range, session behaviour, bar integrity and clock consistency. Every calculation records version/formula, units, time basis, exact HFM LIVE source revisions, valid/excluded counts, degraded intervals and coverage denominator.

#### Quality and persistence

The quality engine runs alongside the tools. It validates strict logical CSV identity, source and row provenance, tick ordering and bid/ask validity, duplicate candles, candle ordering, closure-aware missing intervals, OHLC consistency, server/UTC/Africa-Nairobi clock evidence, gzip/archive integrity and replay idempotency. Quality findings are preserved rather than silently repaired.

Keep the three data responsibilities separate:
1. Immutable HFM LIVE raw archive and SQLite source catalogue.
2. Typed normalized HFM LIVE research database with source occurrence identity, source epochs, quality state and atomic checkpoints.
3. Versioned derived research datasets reproducible from admitted archived observations.

The DuckDB source-admission foundation is not the production fact loader. Production database creation remains blocked until typed source contracts exist and facts, occurrence-quality state, admission events and accepted checkpoints commit in one transaction with append, reversion/quarantine, crash-recovery and multi-run tests.

#### Collector and operational guardrails

Do not patch, detach, restart, reconfigure or redeploy the working HFM LIVE collector for opportunistic optimization. Any reported slow CopyTicks operation must be traced to HFM LIVE poll-duration, batch and cursor evidence; do not import figures from another instrument/environment. Trace `terminal_trade_allowed=true` to the exact source/API meaning and distinguish it from terminal Algo Trading state and account permissions. No live runtime change is included in this roadmap.

#### Immediate sequence

1. Re-audit the latest HFM LIVE archive, source catalogue, run/path/object provenance and published snapshots read-only.
2. Prove row-level lineage through immutable object/hash and logical `data_record_ordinal`.
3. Define and test archive/catalogue backup, restore and incomplete-file recovery.
4. Complete typed HFM LIVE source-family adapters and an admission matrix.
5. Design and challenge the narrow tick-only transactional writer before code; do not create production `research.duckdb` until its atomicity, replay, reversion and crash-recovery tests pass.
6. Implement pure analysis calculations and run them only against admitted HFM LIVE observations; use synthetic fixtures for edge-case tests, never as market data.

The long-term AI-trader destination remains intact. This data-foundation milestone does not authorize predictive claims, Qwen decision authority, model training, demo/live execution or broker commands.

### 11.20 DuckDB 2.0.0 gzip / ordinality experiment (2026-11-18)

#### Harness and execution boundary

Added research/tools/xauusd_market_data/duckdb_csv_ordinality.py and focused regression coverage in tests/test_duckdb_csv_ordinality.py. The harness compares the pinned DuckDB 2.0.0 native gzip CSV reader with the canonical csv_records.read_csv_records parser, using explicit VARCHAR columns, explicit empty-field handling, and both serial and parallel CSV modes.

The harness was first exercised on an isolated scratch runner; those seven focused test passes were preliminary and did not establish pinned-host acceptance. The operator then ran the exact branch HEAD `e1c113ce0a6ba34669bb25925b93f605e4864ea9` on the pinned research host with DuckDB `2.0.0`. The full research suite passed **264/264 tests in 20.931 seconds**. The real HFM LIVE archive, SQLite catalogue, active MT5 collector and production `research.duckdb` were not read or modified by the experiment.

#### Semantic matrix

Twelve fixture types were each tested with parallel=false and parallel=true, for 24 cases:
- Basic LF, UTF-8 BOM, CRLF, quoted comma, quoted multiline, empty values, terminal newline and no terminal newline: matched canonical values and data ordinals.
- Short and surplus record widths: rejected in both modes.
- Blank logical record: DuckDB skipped the blank row in both modes, so the following source record was assigned ordinal 2 rather than canonical ordinal 3. Two failures.
- Unterminated quoted field: serial mode silently returned an empty result with no error, while parallel mode rejected it. One failure.

The harness summary was ORDINALITY_CASES=24, ORDINALITY_NO_GO_CASES=3, DUCKDB_ORDINALITY_PARITY=NO_GO. Option probes for null_padding=true and store_rejects=true still skipped blank logical rows.

#### Gzip CRC

A disposable gzip file had a CRC32 trailer byte deliberately changed. Python gzip rejected it when consumed through EOF. DuckDB 2.0.0 native CSV read returned rows without rejecting the damaged CRC. Full gzip EOF/CRC, decompressed-size and SHA-256 verification must therefore remain mandatory before admission; the CSV reader is not an archive verifier.

#### Historical scratch-runner cost numbers

A synthetic 25-column gzip fixture with 183,273 data rows and 164,945 prefix rows was processed three times in the scratch runner. Medians:
- Native full gzip scan: 0.131610 s.
- Native ordinal-filter scan only: 0.110109 s.
- Native ordinal-filter plus suffix table/checkpoint: 0.261583 s.
- Strict Python parse plus bounded DuckDB Appender and store: 1.653053 s.
- Native filtered-scan/full-scan ratio: 0.837, even though only 10% of rows were retained.

The generated gzip was highly compressible and the runner hardware was not the pinned host. These values remain only as historical scratch-runner evidence and are superseded for host-cost discussion by the pinned result below.

#### Pinned-host validation and cost numbers

The pinned-host ordinality matrix reported 24 cases and 3 NO-GO cases; the self-test exited with status 3 as designed. Blank logical records were skipped in serial and parallel modes, and an unterminated quoted record was silently accepted in serial mode but rejected in parallel mode. Python gzip rejected a corrupted CRC trailer that DuckDB's native CSV reader accepted.

The three-repeat synthetic benchmark used 183,273 rows, a 164,945-row prefix, an 18,328-row suffix, 25 columns and 1,083,634 compressed bytes. It exited 0 and returned these medians:

| Path | Median |
|---|---:|
| DuckDB native full scan | 0.327590 s |
| DuckDB native ordinal-filter scan | 0.303520 s |
| DuckDB native ordinal-filter plus suffix store | 0.652322 s |
| Strict Python logical parser plus bounded DuckDB Appender/store | 3.592350 s |

The native filter/full-scan ratio was 0.927, only about 7.3% less scan time. The strict Python path was about 5.5× slower than the native filtered-store path on this fixture, but the native path is invalid for identity/integrity and is not an eligible alternative. The result establishes a concrete synthetic cost baseline; it does not qualify production-normalizer throughput or prove how the path performs against the actual eight LIVE gzip objects.

#### Decision and next steps

Native DuckDB gzip CSV parsing is rejected as the authority for source-record ordinal or malformed-input acceptance. The canonical strict Python reader remains responsible for logical source identity. Full gzip EOF/CRC, decompressed-size and SHA-256 verification remain separate mandatory admission checks. Python parsing plus bounded DuckDB Appender is the correctness-first writer candidate; its 3.592350-second synthetic median is a baseline, not production throughput acceptance. DuckDB remains the chosen normalized analytical store.

Pinned-host acceptance is complete: 264/264 research tests passed, the 24-case matrix reproduced the 3 documented NO-GO cases (expected exit 3), and the synthetic cost benchmark passed (exit 0). Reproduction commands and temporary-file scope are in research/tools/README.md.

The next gate is a documented, adversarially reviewed tick-only transactional fact-writer design. It must settle schema/types, source-occurrence identity, accepted-prefix/checkpoint semantics, bounded Appender batches, transaction contents, rollback, idempotent replay, reversion/quarantine and crash recovery before implementation. No production normalized store or fact writer is implemented by this experiment. No active collector/runtime change, LIVE descriptive report, Qwen shadow authority, model training or broker execution is authorized.



### 11.21 HFM LIVE raw-data foundation: six-point acceptance status (2026-11-18)

This section records what is accepted, what is partially established and what remains open. It supersedes any earlier statement that another instrument's data may be used as a separate engineering/test dataset.

#### Accepted for the observed archive snapshot

The read-only inventory covered two HFM LIVE runs, 271 source objects, 271 source-file observations and 266 source-path heads. All 271 gzip objects were read through EOF/CRC; decompressed byte counts and SHA-256 hashes matched SQLite metadata. All CSV objects parsed and catalogue logical data-record counts matched. Total: 379,521 logical records (285,797 ticks, 85,777 poll metrics, 7,656 bars and 291 supporting records). SQLite integrity_check was `ok`, with zero foreign-key violations.

A separate reconciliation verified 10/10 published LIVE JSON snapshots as CATALOGUED_AND_VERIFIED, with no missing catalogue rows, missing archives or gzip orphans in that observed state. A pre-update SQLite catalogue backup passed integrity/count checks. The 271 previously NULL header fingerprints were populated from verified archive headers; post-apply and separate read-only verification both reported all 271 correct.

The 14-path tick preflight returned 14/14 verified source objects and 14 path-level BASELINE decisions, with 285,797 structurally parsed tick rows and zero exceptions. BASELINE was not a DuckDB fact-admission event. The pinned eight-file fixture hash audit is a separate bounded acceptance and does not prove all rolling HFM LIVE archive content is current.

#### Status against the six requirements

| Requirement | Status | Remaining proof |
|---|---|---|
| Audit complete archive and provenance | **Complete for the observed 271-object snapshot** | Re-run against the latest rolling archive to include later collector output and reconcile new/unstable/unregistered paths. |
| Verify hashes, sizes, compression and record counts | **Complete for that snapshot** | The full gzip/CSV inventory and 271/271 header fingerprints passed. Semantic eligibility is a separate gate. |
| Trace every record to collector run and original file | **Partial** | File/object/run/path links exist; prove row-level lineage through object hash and logical record ordinal into the future normalized fact layer. |
| Keep raw data immutable and recoverable | **Partial** | Source bytes were not rewritten by metadata repair and the SQLite backup passed checks; a full archive-plus-catalogue restore/rebuild drill is missing. |
| Complete catalogue and admission workflow | **Partial** | Catalogue, source-admission state and tick-specific path adapter exist; family adapters and transactional normalized facts are missing. |
| Recover an incomplete collector file/run | **Open** | No end-to-end interrupted-file finalization, defer/retry, exact suffix recovery and idempotent replay acceptance is recorded. |

#### Preserved quality findings

One historical STOPPED-run `events.csv` row has 16 fields against a 15-field header. The STOPPED run also contains CopyTicks error 4403 / PARTIAL_API_ERROR_PAUSED. The RUNNING run contains an UNVERIFIED cursor-boundary interval after an overlap mismatch. All remain preserved and explicitly degraded. Archive byte integrity does not make these records semantically valid or establish continuous tick coverage.

#### Required work

- Re-audit the latest HFM LIVE archive and reconcile every run, source path, object, revision, published snapshot, missing object, unregistered stable source and gzip orphan.
- Verify object-level and row-level traceability, including malformed/degraded rows without treating them as valid facts.
- Restore a raw archive and its SQLite catalogue backup into an isolated destination; re-run all hashes, gzip EOF/CRC, decompressed sizes, record counts and orphan checks.
- Test interrupted/unstable file handling from collector close through immutable archive publication, catalogue commit and normalized transaction commit. A partial file must be deferred, never prematurely admitted; restart/retry must not lose or duplicate the final suffix.
- Complete typed HFM LIVE source-family validators/adapters and their revision/admission matrix.
- Only then implement the transactional tick writer and consider production normalized-store creation.

The active collector and MT5 Common Files remain outside this documentation task. No collector/runtime modification, production `research.duckdb`, model training or broker command path is authorized.


### 11.22 Reviewed transactional HFM LIVE tick-writer design (2026-11-18)

**Status: Design reviewed; writer implementation and acceptance tests remain open.** This section turns the prior six-point foundation status and implementation audit into a narrow implementation contract. It does not claim normalized facts exist.

#### Review evidence and choices

The audited branch already contains:
- A persistent DuckDB source-admission state machine with baseline, append, no-op, defer, quarantine and explicit new-epoch reconciliation.
- A read-only SQLite catalogue snapshot adapter that verifies archived gzip EOF/CRC, decompressed size/hash, logical row count, header fingerprint and exact accepted-prefix bytes.
- A strict Python logical CSV reader that retains blank records and assigns data_record_ordinal independently of physical line numbers.
- Tests for unsafe revisions, prefix mismatch, incomplete tails, idempotent no-op, rollback after callback failure, failed reconciliation and explicit new epochs.
- A disposable Appender benchmark pattern with bounded 4,096-row batches.

The missing proof is successful normalized fact accounting. The existing write_facts callback returns no result, and a callback can currently return successfully without proving that it inserted the expected number of rows. Existing rollback tests use a dummy table keyed by source_record_number, which is not the production identity. The production writer must use (source_epoch_id, data_record_ordinal) and assert one occurrence-quality row for every complete record in its accepted range before checkpoint advancement.

#### Database and transaction ownership

SQLite index.sqlite3 remains authoritative for runs, source objects, observations, path heads, archive locations and source-catalogue quality. DuckDB research.duckdb owns normalized tick_facts, tick_occurrence_quality, source_path_epochs, source_path_control, source_path_checkpoints and source_admission_events. There is no atomic cross-database commit. One source-path admission is one DuckDB transaction, including facts, occurrence quality, admission event, epoch/control changes and accepted checkpoint.

Retain source_admission.apply_snapshot() and its in-transaction callback seam. Extend it with FactWriteContext and FactWriteResult. Context identifies the admission action, source epoch, current immutable object, source schema/header and exact inclusive ordinal range. Result must identify the same object/epoch, prove full source SHA-256/decompressed size/header, report complete record count and prove contiguous ordinal coverage and ACCEPTED/DEGRADED/REJECTED/fact row counts. Any mismatch aborts the full transaction.

#### Source identity and partial-tail rule

The normalized key is (source_epoch_id, data_record_ordinal), where data_record_ordinal is one-based logical CSV data-record ordinal after the header. csv_record_number remains data_record_ordinal + 1 solely for legacy SQLite occurrence indexes. Physical line positions are diagnostics.

A source epoch belongs to one source namespace + fully qualified LIVE collector run + source-relative tick path. Different hourly files and different runs are independent. Do not deduplicate by time, prices or tick_sequence.

Checkpoint record_count is the number of complete logical records with occurrence-quality rows. The checkpoint source hash and original_size identify the entire decompressed source object. An unterminated incomplete final record can be part of that source object's bytes without being an admitted occurrence. If there are no new complete rows, DEFER and do not advance. If complete records precede the partial tail, account only complete ordinals; when the tail is completed later, it receives the next complete ordinal exactly once.

#### Typed v1 source contract

The writer requires the exact ordered 25-column header emitted by the current collector:
symbol, run_id, batch_sequence, tick_sequence, tick_time_server, tick_time_msc_server, receive_server_time_calculated, last_quote_server_time, receive_gmt_time, receive_local_time, calculated_server_minus_gmt_seconds, last_quote_lag_ms, clock_quality, tick_age_calculated_server_ms, flags, bid, ask, last, volume, volume_real, boundary_status, copy_error, batch_returned_count, batch_fresh_count, batch_capped.

Proposed storage types:
- BIGINT: the 11 integer fields (batch/tick sequences, tick milliseconds, offsets/lags, flags, volume, CopyTicks error and batch counts).
- DECIMAL(18,10): bid, ask and last. DECIMAL(18,8): volume_real. Parse with Python Decimal, no rounding or silent float coercion.
- BOOLEAN: batch_capped, strict true/false.
- VARCHAR: identifiers, quality/boundary tokens and five original clock strings.

All complete v1 fields must be non-empty. Zero last/volume/volume_real is a real value. Price rules require bid > 0 and ask >= bid; last may be zero; volumes cannot be negative. Clock strings are syntax-validated but retained without timezone conversion; tick_time_msc_server remains the exact millisecond integer. Before schema freeze, read-only scan all available HFM LIVE tick objects and prove values fit the declared Decimal ranges/scales. A failure revises the schema before implementation.

#### Occurrence quality and fact rules

tick_occurrence_quality has one row for every complete logical record in the committed range and primary key (source_epoch_id, data_record_ordinal). It records source_object_id, full source SHA-256, ACCEPTED/DEGRADED/REJECTED status and deterministic issue codes. tick_facts stores one typed row with the same key only for ACCEPTED and DEGRADED occurrences. REJECTED occurrences remain traceable in the quality ledger but do not become usable market facts.

- ACCEPTED: typed values and hard semantic checks pass with verified source boundary.
- DEGRADED: values remain usable but source evidence indicates an initial/unverified boundary, CopyTicks error, cap or another explicit degraded condition.
- REJECTED: complete logical source record exists but typed values or hard semantic rules make it unusable.
- Structural gzip/hash/size/encoding/header/CSV-shape failures abort the path admission. They never advance the checkpoint. An incomplete append tail is deferred and is not a source occurrence until complete.

Unknown boundary tokens remain visible and degraded. Run-level findings such as cross-file tick-sequence gaps remain separate quality evidence and must be joined to downstream quality/coverage rather than hidden.

#### Appender, archive verification and concurrency

Re-open the immutable archive object through the safe path resolver and verify the same full decompressed stream that the writer parses: gzip EOF/CRC, byte count, SHA-256, UTF-8-SIG, exact ordered header and strict logical ordinals. For APPEND, parse from the beginning but store only ordinals after the last accepted complete-record count.

Use two Python Appenders on the same DuckDB connection/transaction, one for occurrence quality and one for facts. Flush no more than 4,096 source occurrences per batch; flush is not commit. Close/flush both Appenders, verify the end-to-end digest and row accounting, then commit the source-path transaction. If any later check fails, all earlier flushed batches roll back.

MVP writer ownership is one serialized worker and one process-level lock for the DuckDB file. Same-process analysis may use read-only connections. An external process may open read-only only after the read-write writer process closes the database; do not assume both modes can coexist across processes. DuckDB's current documentation describes same-process concurrent writer threads and Quack for multi-process access, but those are unnecessary for this single-writer local workload. Official references: [Appender](https://duckdb.org/docs/current/data/appender), [transactions](https://duckdb.org/docs/current/sql/statements/transactions), [concurrency](https://duckdb.org/docs/current/connect/concurrency), [Python conversion](https://duckdb.org/docs/current/clients/python/conversion), [numeric types](https://duckdb.org/docs/current/sql/data_types/numeric).

#### Adversarial acceptance matrix

| Risk | Required disposable-database test |
|---|---|
| Callback falsely reports success | Zero rows, short range, duplicate/gapped ordinals and wrong epoch/hash/header must abort; checkpoint unchanged |
| Decimal storage changes source values | Min/max supported scales, exact Decimal→Appender→DECIMAL roundtrip, no rounding |
| Appender partially flushes | Inject exception after one or more flushes; all facts, quality, events, control and checkpoint roll back |
| Process dies before commit | Child process is killed after flush; reopen/retry creates exactly one complete admission |
| Commit acknowledgement is lost | Kill immediately after COMMIT; retry returns NOOP without duplicates |
| Incomplete final tail | DEFER with no complete suffix; later completion receives next ordinal |
| Unsafe historical revision | Prefix change, shrink and A→B→A reversion quarantine; explicit reconciliation opens a new epoch and preserves prior facts |
| Duplicate-looking source rows | Same timestamp/prices and repeated tick_sequence remain distinct by source ordinal/path epoch |
| Cross-source collision | Two runs and multiple hourly paths remain isolated |
| Archive mutates or is corrupt | Replace/corrupt between snapshot and write; EOF/CRC/hash/size mismatch rolls back |
| Writer race | A second process cannot acquire the writer lock or open a competing read-write connection |
| Memory/throughput regression | Measure 4,096-row batch, peak RSS, transaction duration and WAL/disk growth on the pinned host |

The P0 gates are exact schema/header, Decimal bounds, complete ordinal accounting, callback result validation, archive verification, rollback, hard-crash-before-commit, lost-ack-after-commit, tail completion, revision/reconciliation, duplicate retention and run/path isolation. P1 gates measure memory, throughput, disk/WAL growth and concurrent read-only analysis access.

#### Decision and next step

Reuse the existing admission state machine and strengthen its callback; do not replace the mechanism. Do not deduplicate market observations by a market-key index. Do not split one source-path admission into per-batch commits. Do not use DuckDB native CSV ordinality. Do not introduce cross-database transactions, parallel writer processes, a distributed queue, Quack, DuckLake or permanent Parquet mirroring for this MVP.

The next step is implementation against disposable DuckDB databases and deterministic synthetic fixtures. Production research.duckdb remains blocked until every P0 test passes and P1 host limits are acceptable. The only real-market source remains HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No active collector/runtime change, other source family, market report, Qwen authority/training, Demo execution or broker command is authorized by this design.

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

## 11.23 Pinned-host validation and outstanding transactional-writer gates (2026-11-18)

The operator fast-forward-pulled implementation commit `c606e26fe18e15d6890719dc879581ca26e69372`. The worktree was clean before the test run. Both previously failing focused cases passed (2/2 in 0.205 seconds). The complete research unit suite then passed **303/303 tests in 13.134 seconds (OK)** on the pinned host. This supersedes the previous 289-test baseline and is not a CI result.

The passing suite includes the typed v1 schema/converter, verified archive descriptor, callback/result contract, streaming gzip/CSV writer, archive and raw-prefix verification, occurrence-quality/fact accounting, baseline/append behavior, partial-tail completion, bounded sequential Appender batches and rollback after flush.

This result is limited to unit-test acceptance. It does not yet prove process death and restart against a persistent DuckDB file, recovery when COMMIT succeeds but the caller loses acknowledgement, process-lock contention/release, large-archive throughput, peak memory, DB/WAL growth or full restore/rebuild.

### Required next gates

1. **P0 pre-COMMIT crash:** kill a child writer after one or more Appender flushes but before COMMIT. Reopen the persistent disposable database in a fresh process; prove that no facts, quality rows, admission events, epoch/control state or checkpoint leaked through. Replay and prove exact-once admission.
2. **P0 lost commit acknowledgement:** kill immediately after transaction COMMIT but before success reaches the caller. Restart/retry the identical snapshot; expect NOOP with no duplicate rows or state changes.
3. **P0 persistent restart and lock ownership:** exercise baseline, append, unchanged replay, partial-tail completion and reconciliation across restarts; prove competing writers cannot overlap and a crashed writer cannot leave a false permanent lock.
4. **P1 resource envelope:** on the pinned host, measure throughput, peak RSS, Appender batch counts, database/WAL growth and restart cost using disposable DuckDB files. Profile real source objects only from HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD after the synthetic crash/recovery harness passes.

Production `research.duckdb` remains prohibited until the P0/P1 gates are satisfied and separately reviewed. Do not mutate the raw archive, SQLite catalogue or active collector/runtime; do not introduce other instruments/environments, LIVE reporting, Qwen training/decision authority or broker execution. The product goal remains the single account-scoped, portfolio-aware AI trader, not merely a market-data ingestion utility.

## 11.24 Persistent DuckDB crash/restart harness added (2026-11-18)

The new test module research/tools/xauusd_market_data/tests/test_tick_archive_crash_recovery.py exercises the real admission state machine and archive writer in subprocesses against a persistent disposable DuckDB file.

The first case pauses after the real writer has flushed three one-row quality/fact Appender batches and completed its transaction-visible row checks, but before the outer source-admission transaction can COMMIT. The parent sends SIGKILL. A fresh process reopens the same database and requires no epoch, checkpoint, control, admission event, occurrence-quality or fact rows. The test then replays the same baseline and verifies BASELINE followed by an unchanged NOOP without duplicates.

The second case wraps the original transaction context manager, allows its real COMMIT to complete, and pauses before apply_snapshot() returns success. The parent sends SIGKILL. A fresh process must see the full committed baseline: one epoch, checkpoint, control row and event, plus three quality occurrences and three facts. Retrying the unchanged snapshot must return NOOP without changing any table count.

Both cases use deterministic synthetic rows with exact LIVE / HFMarketsKE-Live2 / XAUUSD identity solely for software failure injection. The child is verified to have exited via SIGKILL, not a caught exception or graceful close. Temporary database, archive and marker files are removed with the test's TemporaryDirectory.

**Pinned-host result: PASS.** At branch HEAD `0d1cffc`, both focused SIGKILL crash cases passed in 0.671 seconds, and the full research suite passed **305/305 in 13.442 seconds (OK)**. Pre-COMMIT recovery left no partial facts or admission state and replay admitted the baseline exactly once. Post-COMMIT lost acknowledgement preserved the full commit and an identical retry returned NOOP without duplicates. This is operator-run host evidence, not CI.

## 11.25 Writer-process lock contract and implementation gate (2026-11-18)

The next single-host ownership mechanism is a Linux `flock(LOCK_EX | LOCK_NB)` sidecar per canonical DuckDB path. Acquire it before `duckdb.connect(..., read_only=False)`; hold it for the writer-process lifetime; close DuckDB before releasing the descriptor. Keep the sidecar inode permanently and never unlink it. Its existence is not a lock and stale PID metadata is not an authority.

A second cooperating writer fails closed. The lock is advisory and cannot stop a tool that ignores it; DuckDB's own native file locking remains an independent guard. No cross-platform claim, network filesystem claim, lock service, lease/heartbeat, Quack or DuckLake is introduced. Reject symlinks and non-regular lock targets, require an existing parent, use no-follow/close-on-exec flags, and document raw-fork inheritance.

Test lock-before-open, second process rejection, normal release, SIGKILL release/reacquisition, stable inode, unsafe path rejection, no parent creation, failed DB open cleanup and exec descriptor non-inheritance before accepting process ownership. Production `research.duckdb` stays prohibited.

References: [DuckDB concurrency model](https://duckdb.org/docs/current/connect/concurrency), [Python fcntl](https://docs.python.org/3.14/library/fcntl.html), [Linux flock(2)](https://man7.org/linux/man-pages/man2/flock.2.html).

## 11.26 DuckDB writer-lock implementation committed (2026-11-18)

The Linux process-owner lock is implemented in `research/tools/xauusd_market_data/duckdb_writer_lock.py`; focused tests are in `research/tools/xauusd_market_data/tests/test_duckdb_writer_lock.py`.

The API acquires a stable per-database sidecar with nonblocking exclusive `flock` before opening DuckDB read-write. It rejects a second cooperating writer immediately, closes the connection before releasing the lock, and deliberately never unlinks the sidecar. Symlinked database/lock paths, non-regular and hardlinked sidecars, foreign ownership, and a missing parent directory fail closed. The lock FD is close-on-exec and non-inheritable; raw fork while holding it is unsupported. The sidecar is advisory and does not replace DuckDB's native file lock or prevent uncooperative clients from ignoring it.

The focused module has 11 test methods covering pre-connect contention, normal release, SIGKILL release/reacquisition without replacing the inode, descriptor non-inheritance, database/sidecar symlink and hard-link rejection, non-regular sidecars, missing-parent handling, failed DuckDB-open cleanup and double acquisition.

**Validation pending:** the lock module and tests are committed but have not run on the pinned host. Run the focused test file first, then the entire research suite. The prior 305/305 result predates this implementation; the expected full-suite count is 316 if no other tests changed. The helper is not wired into a production ingestion worker; production `research.duckdb` remains prohibited.


## 11.27 Pinned-host writer-lock validation PASS (2026-11-18)

The operator fast-forward-pulled branch commit `6d4fcb5`; the worktree was clean before testing. With the pinned research interpreter/runtime:

- Focused writer-lock module: **11/11 tests passed in 1.448 seconds**.
- Complete research suite: **316/316 tests passed in 14.796 seconds (OK)**.

The focused tests cover second-process contention and pre-connect rejection, normal release, same-sidecar-inode reacquisition, SIGKILL release without sidecar unlink/replacement, close-on-exec/non-inheritable descriptor behavior, restrictive mode, symlink/hard-link/non-regular path rejection, missing-parent refusal, DuckDB-open failure cleanup and double-acquire refusal.

This is operator-run pinned-host evidence, not CI. It supersedes §11.26's pending-host-validation statement and the preceding 305-test suite count for the current branch.

The standalone Linux helper is accepted at focused host-test level. It is not yet integrated into an ingestion worker because that worker does not exist. The lock remains advisory and only coordinates cooperating application writers; DuckDB's native file lock is a separate guard.

Still open: baseline/append/unchanged/partial-tail/reconciliation behavior across fresh processes and persistent disposable databases; lock integration into a future worker lifecycle; P1 throughput, peak RSS, Appender/transaction duration, DB/WAL growth, restart cost and external-reader behavior; and full restore/rebuild. Production `research.duckdb` remains prohibited pending all P0/P1 gates and separate review. The real-source scope remains HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only; synthetic fixtures are for deterministic software tests and failure injection, never market observations.


## 11.28 Persistent process-restart/reconciliation matrix added (2026-11-18)

The new `research/tools/xauusd_market_data/tests/test_tick_archive_process_restarts.py` module adds four process-level test methods. A parent test creates one persistent disposable DuckDB file and immutable gzip fixtures in a TemporaryDirectory. Each operation runs in a separate Python subprocess, acquires the actual `locked_duckdb_connection()` lock before opening the DB, performs the state transition and exits. Parent inspection happens only after the writer connection has closed.

Coverage:
- Baseline, append-only suffix and unchanged NOOP across three independent processes, with checkpoint and occurrence/fact ordinals checked after reopen.
- Partial append tail DEFERred with no accepted-state change, then completed in a later process and admitted at the original next logical ordinal.
- Prefix-change quarantine surviving restart; later safe append remaining BLOCKED; explicit full-history reconciliation into a fresh epoch; verification that old epoch facts, values and per-object provenance remain preserved; retry from another process returning NOOP without duplicates.
- Two different hourly paths under the same run and one identical relative path under a second run, proving independent controls, epochs, checkpoints and fact identity.

All rows are deterministic synthetic fixtures with exact LIVE / HFMarketsKE-Live2 / XAUUSD identity for software failure injection only. No live source, SQLite catalogue, raw archive or production store is accessed. Temporary DB/WAL/sidecar/manifests/archive fixtures are scoped to test teardown.

**Pinned-host validation PASS (2026-11-18):** at test commit `c0945eb`, with a clean checkout before testing and the pinned research interpreter, the focused module passed **4/4 in 4.393 seconds** and the complete research suite passed **320/320 in 18.219 seconds (OK)**. This is local operator evidence, not CI. The clean-restart matrix proves the listed process/connection transitions only. The two SIGKILL crash windows remain separate tests. Production worker integration, every-boundary crash recovery, external reader behavior, P1 throughput/peak RSS/DB-WAL growth/restart cost and full restore/rebuild remain open. Production `research.duckdb` remains prohibited.

## 11.29 Persistent process-restart/reconciliation matrix pinned-host PASS (2026-11-18)

The operator pulled test commit `c0945eb`; the worktree was clean before the run. Using `$HOME/.venvs/jolla-xauusd-research/bin/python` with bytecode generation disabled:

- Focused `test_tick_archive_process_restarts.py`: **4/4 passed in 4.393 seconds**.
- Complete research test directory: **320/320 passed in 18.219 seconds (OK)**.

The matrix runs every state-changing operation in a separate subprocess against the same persistent disposable DuckDB file. The worker acquires the Linux writer sidecar before DuckDB read-write open and closes the database connection before releasing the lock. The parent reconnects only after worker exit.

Acceptance evidence covers baseline/append/unchanged replay, partial-tail DEFER and later completion at the same ordinal, persistent quarantine and blocked retries, explicit full-history reconciliation preserving closed-epoch fact values and per-object provenance, reconciliation retry as NOOP, and isolation across multiple hourly paths/runs. All source-shaped rows are deterministic synthetic fixtures with exact LIVE / HFMarketsKE-Live2 / XAUUSD identity and are used only for software failure injection. The test's temporary database, WAL, sidecar, manifest and gzip archive are removed at teardown.

This is operator-run local evidence, not CI. **P0 clean process-restart transition matrix accepted at its tested scope.** The separate SIGKILL tests remain necessary for pre-COMMIT rollback and post-COMMIT lost acknowledgement. These results do not prove every-boundary crash recovery, production worker integration, arbitrary external-reader concurrency, P1 resource/throughput limits or restore/rebuild.

**Next acceptance work:** P1 operational profiling on disposable DuckDB files: rows/second, phase and transaction timings, peak RSS, Appender batch counts, DB/WAL growth and restart cost. Then verify full archive-to-fresh-database restore/rebuild with exact ordered facts, quality ledger, checkpoint and source-provenance equivalence. Any real-source profiling must use HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only after disposable fixture gates. Production `research.duckdb` remains prohibited until P1 and restore/rebuild acceptance plus separate review.


## 11.30 P1 operational profile and restore/rebuild protocol (2026-11-18)

**Status: reviewed protocol; optional writer metrics are host-accepted (12/12 focused writer tests; 321/321 full research suite). The manifest-bound profiler and synthetic harness are committed; pinned-host validation is pending. Real-source measurements remain open.** This is a measurement plan for the current HFM LIVE XAUUSD typed archive writer, not a market analysis benchmark. It preserves the product destination: one account-scoped, portfolio-aware AI trader. The data foundation is necessary infrastructure, not the product endpoint.

### P1 question and non-goals

The question is whether the current strict archive-to-typed-facts path can process the current admitted HFM LIVE XAUUSD workload within a bounded local resource envelope and can be reopened, exported/imported and independently rebuilt without changing accepted facts or provenance.

No production `research.duckdb`, ingestion service, active collector/terminal modification, Common Files access, archive/catalogue mutation, other instrument/environment, source-family expansion, market report, Qwen training/authority or broker execution is part of this milestone.

### Staged evidence

**Stage A: instrumentation verification.** Use deterministic synthetic 25-column source-shaped CSV/gzip fixtures only for software tests. Verify that optional metrics are internally consistent, instrumentation on/off produces identical fact/quality/admission state, failures still roll back, the process-RSS guard works, and temporary DB/WAL/sidecar/spill/export files are cleaned. Synthetic rows are never treated as observations.

**Stage B: read-only source-manifest review.** Enumerate only SQLite catalogue source-path heads whose run metadata is exactly LIVE / HFMarketsKE-Live2 and whose safe relative paths match the XAUUSD tick file contract. Sort by run ID/path. Resolve each path with `build_path_snapshot()` using the existing read-only SQLite snapshot and immutable archive verifier. Bind every source to the exact run/path/head observation/object ID/hash/size/complete+observed records/header fingerprint/line terminator. Print a canonical manifest SHA-256. Real profiling requires a separate explicit opt-in and the exact expected manifest digest from the reviewed dry run. Any unexpected identity, partial/unverified tail, missing/corrupt archive, hash/count mismatch or path failure stops the whole run.

The previous audit found 14 immutable tick objects/paths and 285,797 complete logical records with no incomplete tails. This is not a hardcoded source selection: re-audit at run time and treat divergence as a reason to inspect the current catalogue, not as permission to use a smaller hidden denominator.

**Stage C: three measured repetitions.** Every repetition creates a completely fresh disposable database and temporary directory. Use deterministic source path order; never continue a prior run's DB. Pin DuckDB 2.0.0, two threads, 4 GiB DuckDB memory limit, 4,096 maximum occurrence batch size and the verified local ext4 home filesystem. Use one process-level writer lock per database. Do not clear OS page cache; report run order and warm-cache limitations. No persistent logs or result files; output stdout only.

### Timing and resource accounting

The committed `TickArchiveWriteStats` instrumentation is default-disabled and passed explicitly to the writer. It is in-memory diagnostics only, not part of facts or checkpoints. Pinned-host validation PASS at implementation commit `4ef890d`: focused writer module **12/12 in 1.938 seconds**; complete research suite **321/321 in 45.601 seconds (OK)**. The new test compared the instrumented run with an uninstrumented replay and found identical persisted occurrence-quality rows, typed facts and stable checkpoint fields. This is operator-run local evidence, not CI. It collects:
- compressed bytes, decompressed bytes, observed/complete logical records;
- writer-stream wall time for the fused decompression + strict parse + exact conversion + hashing pass;
- quality and fact Appender batch count, rows, maximum batch and flush time separately;
- persisted quality/fact range verification query time and verified accepted/degraded/rejected/fact counts.

Appender flush timers are nested within the writer stream timer. Do not sum them as additional elapsed time or describe them as commits. The full `apply_snapshot()` duration covers callback, state mutations and successful COMMIT. Report it separately from the writer stream and source preflight. The preflight timer includes read-only catalogue snapshot work and archive history verification; it must not be hidden inside the writer's second source pass.

Also report:
- per-path and whole-run source rows/s, occurrence rows/s and typed fact rows/s, each with its precise timing denominator;
- process `VmHWM` peak RSS and an 8 GiB hard abort ceiling; this is per-process RSS, not total host memory and not a DuckDB allocation guarantee;
- database and WAL bytes after each path commit, pre/post explicit CHECKPOINT and after close; checkpoint time; temporary spill/export/import footprint;
- setup/schema time, total elapsed time, process startup + lock + reopen + invariant verification time;
- a separate read-only child after the writer process closes, followed by writer reacquisition only after that reader exits.

The Appender writes buffered rows into the caller's transaction when one is active. DuckDB's documented concurrency rule does not support a simultaneous independent read-only process beside the in-process read-write owner; this acceptance tests sequential ownership handoff only. References: [Appender 2.0](https://duckdb.org/docs/2.0/clients/python/appender), [concurrency](https://duckdb.org/docs/current/connect/concurrency), [CHECKPOINT 2.0](https://duckdb.org/docs/2.0/sql/statements/checkpoint).

### Restore/rebuild acceptance

After a successful full disposable ingest, checkpoint and close. Export via DuckDB 2.0.0 `EXPORT DATABASE ... (FORMAT parquet)`; import into a new empty DB. Independently create a second fresh DB by rebuilding from the frozen manifest and source archives through the same source snapshot/admission/writer APIs.

Compare ordered values and counts across all `tick_facts` and `tick_occurrence_quality` columns, plus epochs, controls, accepted checkpoints and admission event semantics. Compare Decimal values exactly. Verify source run/path, source-object ID/hash, header fingerprint and logical row ordinal. Any exception for generated event IDs or wall-clock fields must be named at column level; all semantic/source identity fields remain exact. Verify imported schema, primary/foreign keys and CHECK constraints with negative probes. Time export, import, rebuild and comparisons separately. Retain no export/database after test cleanup. See [DuckDB 2.0 EXPORT/IMPORT](https://duckdb.org/docs/2.0/sql/statements/export).

### Adversarial review and decision rule

- Do not use the previous 183,273-row parser benchmark as a throughput target. It did not measure this two-table typed writer, row re-verification and complete admission transaction.
- Do not time just CSV parsing or Appender flush and call it ingestion throughput. Report the full source-preflight → writer → transaction path as well as nested phases.
- Do not label Appender flush as COMMIT. The transaction completes only after `apply_snapshot()` returns successfully.
- Do not treat database file size before CHECKPOINT as the final footprint; report database and WAL separately before and after checkpoint.
- Do not claim a cold-cache benchmark. Kernel cache is left alone and repeat order is reported.
- Do not infer system-wide memory from a single process's high-water RSS.
- Do not claim concurrent read-only access during writes. Test only a separate reader after writer close.
- Do not silently skip a source file that fails verification. The frozen manifest denominator is all-or-fail.

**There is no numeric rows/second acceptance target yet.** First establish the reproducible three-run baseline. Then calculate a catch-up SLO from actual collection frequency, outstanding backlog and an acceptable recovery window, freeze the threshold before a distinct confirmatory run, and do not tune against that run.

P1 operational acceptance requires three complete fresh-DB repetitions with exact source/ordinal/fact/quality accounting, no RSS guard breach, successful process restart and sequential reader handoff, complete temporary-file cleanup, and successful export/import plus independent rebuild equivalence. No acceptance result is claimed until the operator runs the profiler on the pinned host. Production `research.duckdb` remains prohibited pending P1 and separate review.

## 11.31 P1 writer metrics pinned-host PASS (2026-11-18)

At implementation commit `4ef890d`, the operator fast-forward-pulled with a clean worktree and ran the pinned research interpreter with bytecode generation disabled:

- Focused `test_tick_archive_writer.py`: **12/12 in 1.938 seconds**.
- Complete research suite: **321/321 in 45.601 seconds (OK)**.
- Worktree remained clean after testing.

The new five-row synthetic test used batch size two and checked compressed/decompressed bytes, observed/complete/appended records, quality and fact Appender batch shapes `[2, 2, 1]`, total and maximum rows per batch, persisted accepted/degraded/rejected/fact totals, and nonzero stream/flush/verification timings. It then replayed the same immutable fixture to a second disposable database without metrics and compared complete quality/fact rows plus stable checkpoint identity/count/digest fields exactly.

**Decision: optional writer stats instrumentation accepted at the tested callback level.** The full suite and focused run are local operator evidence, not CI.

Still open: profiler process orchestration and synthetic end-to-end path, real-source manifest enumeration/digest approval, actual source profile, three fresh DB repetitions, process RSS enforcement, transaction/preflight timings, WAL and CHECKPOINT accounting, restart and sequential read-only handoff, DuckDB export/import, independent rebuild and exact restore equivalence. No numeric throughput SLO exists yet. Production `research.duckdb` remains prohibited.


## 11.32 Manifest-bound P1 profiler implemented; synthetic validation pending (2026-11-18)

Tool: `research/tools/xauusd_market_data/profile_tick_archive_writer.py`. Tests: `research/tools/xauusd_market_data/tests/test_profile_tick_archive_writer.py` (six focused methods).

Modes:
- `--self-test` creates deterministic synthetic source fixtures and performs a complete temporary DB ingest, state/accounting checks, fresh writer reopen, separate read-only process after writer close, writer reacquisition, DuckDB 2.0 Parquet export/import, independent source-driven database rebuild, exact equivalence and teardown verification. It reports zero market observations.
- `--dry-run` reads the SQLite catalogue in query-only mode, enumerates only HFM / LIVE / HFMarketsKE-Live2 XAUUSD tick paths, runs the existing snapshot adapter over complete source histories/current immutable objects, and emits a canonical manifest digest without opening a DuckDB database.
- `--profile` requires both explicit `--allow-real-hfm-live-xauusd` and the exact `--expected-manifest-sha256` from a separately reviewed dry run. Three independent fresh disposable databases are profiled. It does not write the source catalogue or archive.

Real-source guardrails fail closed on source-scope mismatch, unsafe tick path, changed catalogue head generation, unverified object/history, archive identity/signature change, incomplete final tail or manifest digest mismatch. The real `--profile` mode automatically runs the complete synthetic end-to-end gate before creating any real-source database repetition. It rechecks the full tick-head set before and after each repetition and recomputes the full archive/catalogue manifest after the final run; any source-set or manifest change aborts the profile. Non-tick families such as XAUUSD bars are excluded. The writable scratch root must already exist on local ext4 and must not be inside the immutable archive root, catalogue directory or repository. All databases, WALs, sidecars, spill data and export/import/rebuild artifacts live under disposable temporary roots and are removed on success or failure. No logs/results are persisted.

Metrics include per-path and aggregate source rows/s, occurrence rows/s and typed-fact rows/s with explicit writer-stream, transaction and preflight-plus-transaction denominators; preflight, writer stream, nested Appender flushes and persisted verification; full transaction elapsed time; process peak RSS in parent and child processes; DB/WAL pre/post CHECKPOINT and close; process reopen, sequential reader handoff, export, import, independent rebuild and exact equivalence.

Restore validation compares PRAGMA table metadata, complete constraint definitions from DuckDB 2.0 `duckdb_constraints()`, exact ordered fact/quality data and stable source lineage/admission/checkpoint semantics. It negative-tests quality primary key/CHECK and fact foreign key/CHECK; each failed probe is rolled back. DuckDB 2.0 EXPORT PARQUET is loaded with IMPORT into an empty database and independently compared with the source-driven rebuild. DuckDB 2.0 export documentation states that trigger definitions are not included. The normalized schema being profiled has no triggers. See [DuckDB 2.0 EXPORT and IMPORT](https://duckdb.org/docs/2.0/sql/statements/export) and [DuckDB metadata functions](https://duckdb.org/docs/2.0/sql/meta/duckdb_table_functions).

**Status: implementation only.** Synthetic focused tests/self-test await pinned-host validation. No real-source profile has been run and no numeric throughput SLO has been set. The current 14-object / 285,797-row audit is not hardcoded and must be revalidated in the dry-run manifest. Production `research.duckdb` remains prohibited.


## 11.33 Real-source P1 profile completed; throughput SLO remains open (2026-11-18)

Before the real-source profile, the focused profiler test module passed **6/6 in 3.806 seconds**; the standalone synthetic CLI self-test returned `SYNTHETIC_END_TO_END_SELF_TEST_PASS` for 31 synthetic complete records with zero market observations and temporary-root removal; and the complete research test directory passed **327/327 in 50.457 seconds (OK)**. The worktree was clean after testing. These are local operator-run results, not CI.

**Operator result:** `P1_PROFILE_COMPLETED_NOT_YET_SLO_ACCEPTED`. The pinned-host operator ran the real-source `--profile` mode at baseline `22be159623c9f1288ea32283890e823a004414de` with the independently reviewed manifest digest below. The command returned successfully after all three fresh database repetitions, each process lifecycle test and each export/import/rebuild comparison. The worktree was clean after the run. These are operator-run local measurements, not CI.

### Frozen population and quality

- Scope: HFM / LIVE / HFMarketsKE-Live2 / XAUUSD only.
- Manifest SHA-256: `06cabedc3acdb9dbda13288faeabe4954c4d7ace092d77f0559c2cf9e9ccc0b9`.
- 14 source paths, 285,797 complete logical records. The full manifest was re-collected after all repetitions and matched the frozen digest; the head set was checked before and after every repetition.
- Every repetition persisted 285,797 `tick_facts` and 285,797 `tick_occurrence_quality` rows, plus 14 rows each in `source_admission_events`, `source_path_checkpoints`, `source_path_control` and `source_path_epochs`.
- Summed source-path dispositions: 276,733 ACCEPTED, 9,064 DEGRADED, zero REJECTED. The fact and quality tables retain all complete occurrences, including DEGRADED rows. Do not use 285,797 as a count of clean/accepted observations.
- The source set is not continuous history: it contains one `ticks_XAUUSD_20261113_23.csv` path and 13 hourly paths for `20261116_11` through `20261116_23`. The 285,797-row count describes only this verified selected population.

### Host, resources and run controls

Python 3.14.4; DuckDB 2.0.0; Linux x86_64 kernel 7.0.0-43-generic; eight logical CPUs; two DuckDB threads; 4 GiB DuckDB memory limit; 8 GiB process-RSS abort ceiling; ext4 scratch filesystem (reported mount point `/`). The reported process peak RSS was 682,151,936 bytes. The profiler did not clear the OS page cache, so later repetitions may be warm-cache measurements. The same invocation first passed the synthetic end-to-end gate (`SYNTHETIC_END_TO_END_SELF_TEST_PASS`, `synthetic_only=true`, zero market observations, temporary fixture root removed).

### Lifecycle and restore/rebuild result

All three repetitions completed writer close/reopen, separate read-only-process verification after writer close, and writer reacquisition after the reader exited. DuckDB 2.0.0 exported the source database to six Parquet files, imported into an empty database and independently rebuilt another database by replaying the same frozen immutable source manifest.

Exact ordered data/count comparison passed for 285,797 rows in each of `tick_facts` and `tick_occurrence_quality`, and 14 rows in each source admission/checkpoint/control/epoch table. Decimal values were compared as exact DuckDB Decimal values. The explicit volatile-field exclusions were limited to `source_admission_events.occurred_at`, `source_path_checkpoints.updated_at`, `source_path_control.updated_at`, and `source_path_epochs.opened_at`/`closed_at`; source identity and state semantics remained compared. Imported constraint definitions matched. Negative probes for fact CHECK, fact foreign key, quality CHECK and quality primary key were rejected and rolled back.

All writable work was inside per-repetition temporary directories; the successful completion path exited those contexts. The profile summary reports scratch bytes immediately before cleanup, but does not emit a separate per-repetition cleanup boolean. The live SQLite catalogue and immutable gzip archive were read-only; active MT5 collector files/runtime were untouched; `production_research_duckdb_created=false`.

### Decision and next gate

The exact-source baseline, three-repetition ingestion, process handoff and profiled normalized-database export/import plus independent source rebuild are complete for this tick-only population. Do not call this a throughput-SLO pass. The profiler itself reports `throughput_slo: NOT_SET: derive from observed collection cadence, backlog and recovery window`. The next step is to establish actual collector/source-path cadence, expected maximum backlog and recovery window; derive a throughput threshold with explicit headroom; freeze it before running a distinct confirmatory profile against a separately reviewed current manifest.

This does not prove continuous market-history coverage, raw SQLite catalogue/archive disaster recovery, production worker integration, other source-family adapters, descriptive research completeness, Qwen shadow-decision quality or broker execution safety. No production `research.duckdb`, trading decision service or broker authority is authorized by this run.


## 11.34 Collector cadence, raw-archive freshness and recovery-capacity audit — design (2026-11-18)

**Status: design only. No cadence measurement, numeric throughput SLO or confirmatory profile is claimed by this section.** The goal is to derive workload and recovery requirements from already archived HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD evidence without altering the running MT5 terminal or source data.

### Source facts pinned from code

The repository collector is research/tools/mt5/JollaGoldReadOnlyCollector.mq5, version 1.05:

| Contract | Repository value | How to interpret it |
|---|---:|---|
| InpTimerMilliseconds default | 500 ms | Requested event period, not measured poll interval |
| Valid timer range | 100–10,000 ms | Runtime input validation |
| InpInitialTickLookbackMinutes default | 15 min | Initial cursor/backfill window; separate from steady state |
| InpMaxTicksPerPoll default | 20,000 | Requested CopyTicks array bound per attempt |
| Valid tick cap | 100–100,000 | Runtime input validation |
| Clock/quote/forming-bar cadence | 5 sec | Auxiliary capture inside OnTimer |
| Tick output path | ticks_XAUUSD_YYYYMMDD_HH.csv | Hour derived from tick event time; file can be appended/revised |
| Poll metric path | tick_poll_metrics.csv | One run-level log, appended per recorded CopyTicks attempt |

OnTimer increments g_poll_count, invokes CollectTicks once for each active symbol, then performs specification/bar work; every five seconds it also writes clock, quote and forming-bar observations. AppendTickPollMetric records started_monotonic_us, finished_monotonic_us, duration_us, returned_count, rows_persisted, cursor state, batch_capped, API/boundary status and outcome. The metric duration_us is only the CopyTicks call interval. It excludes subsequent CSV serialization/flush and the rest of the OnTimer handler.

The first non-empty CopyTicks call may include a 15-minute historical lookback and terminal history synchronization. Its cursor_initialized_before=false rows must be reported as startup/backfill, not merged silently into steady-state rates. Later queries start inclusively from the last accepted millisecond/occurrence cursor; returned_count can include already-seen boundary records, whereas rows_persisted counts only newly written rows. A batch_capped result can continue through the verified cursor; it is not itself a loss event. A non-zero API error, unverifiable overlap, persistence failure or cap with no cursor progress pauses the symbol.

CollectTicks returns before recording new metrics after cursor_stalled is set, and a failed SymbolInfoTick or failed metric-file write can also leave gaps. For one configured symbol, poll_sequence corresponds to the outer timer counter when a metric is successfully recorded. Compare consecutive sequence values and compare the maximum metric sequence to final manifest.poll_count for STOPPED runs. RUNNING manifests have no final poll count and are partial snapshots.

The official MQL5 event documentation states that a timer event is not added when a timer event is already queued or being processed, and millisecond timer delivery is hardware-limited to no more than once every 10–16 ms. The official CopyTicks documentation states that first-call history synchronization can wait up to 45 seconds in an Expert Advisor/script and may return currently available data on timeout while synchronization continues. These semantics reinforce why the 500 ms setting is not a lossless callback guarantee and why startup timing must be separate: https://www.mql5.com/en/docs/eventfunctions/eventsetmillisecondtimer, https://www.mql5.com/en/docs/event_handlers/ontimer, https://www.mql5.com/en/docs/series/copyticks.

The raw archiver at research/tools/xauusd_market_data/ingest.py is currently an operator-invoked CLI, not a daemon or scheduled job; it defaults to a three-second settle check. It scans source files and snapshots stable revisions as immutable gzip objects. A tick file's hourly event-time partition can remain appendable until the cursor writes into another hour or the collector stops. Thus collector poll cadence, archive scan/snapshot cadence, and normalized writer throughput are separate service objectives. The repository does not yet provide an automated archive schedule or a production normalized-ingestion worker.

### Audit implementation contract

Planned tool: research/tools/xauusd_market_data/audit_collector_cadence.py.

Inputs are the existing index.sqlite3 and archive root. The command must not invoke connect_catalogue() because that path can create/migrate the database or change journal settings. It must use SQLite URI mode=ro, PRAGMA query_only=ON, a bounded read transaction for run/head/history/object metadata, and close the SQLite snapshot before reading/decompressing archive files.

For each candidate run, verify both database scope and archived manifest.csv: account mode LIVE, exact HFMarketsKE-Live2, HFM company identity, exact configured_symbols=XAUUSD, collector identity/version and runtime settings. The run ID embedded in each metric/tick record must match the manifest. Do not infer the symbol scope from broker/server alone because poll metrics can contain multiple symbols.

For manifest.csv, tick_poll_metrics.csv and every selected ticks_XAUUSD_*.csv path:
1. Read all source_file_observations in ID order and require count, current head hash/size/object ID and final observation to agree with source_path_heads.
2. Verify each referenced source_objects identity and deterministic source-object ID. Consume each gzip through EOF so CRC/trailer errors are exercised; verify decompressed byte count, SHA-256 and exact header fingerprint.
3. Accept only a complete FIRST_SEEN then APPEND_ONLY history. For every append, prove the new decompressed bytes begin with the entire prior version. Reject MIGRATION_BOOTSTRAP, reversion, shrink, prefix-changed/unknown, missing/corrupt objects or any ambiguous history from throughput denominators.
4. Parse verified bytes with csv_records.read_csv_records; reject duplicate headers, blank logical records, missing/surplus columns and invalid UTF-8. Validate exact run/symbol and all numeric/status invariants before computing a summary.

Metric validation includes monotonic counters (started <= finished, duration == finished - started), strictly increasing positive poll sequence, requested count matching manifest settings, valid statuses/outcomes, returned_count >= -1, non-negative rows_persisted, and rows_persisted <= max(returned_count, 0). Require batch_capped to agree with the return count/requested cap. Do not assume missing poll records are idle polls.

### Required terminal-only report

Per run, report:
- run tuple, collector version, configured timer/cap/lookback, source manifest run status and source observation/history counts;
- poll metric row count, poll-sequence start/end/gaps, final manifest.poll_count and unmeasured tail callbacks for STOPPED runs;
- monotonic start-to-start interval quantiles for adjacent recorded sequences only, maximum interval, and fraction above configured period; do not label them a perfect OnTimer trace;
- CopyTicks API duration quantiles separately from inter-call intervals;
- total/startup/steady-state rows_persisted, returned/overlap counts, per-poll row quantiles, cap hits with continuation, API errors, unverified boundaries, persistence failures and terminal pause outcomes;
- full archived tick-path count and per-path records, total tick rows, summed rows_persisted reconciliation, event-time minimum/maximum and observed burst counts/rates over rolling 1s/1m/5m/15m/60m windows;
- STOPPED-complete vs RUNNING-partial status and every explicit exclusion/reconciliation mismatch.

Tick event times are broker-server event timestamps. Do not apply a fixed UTC offset or use them as local time. Event-time burst maxima are empirical observations over the present verified files, not a bound on all market regimes. Do not treat missing minutes or missing hourly files as no activity.

The stdout JSON report must explicitly say that it is not a numeric SLO and cannot certify continuous history. It must create no JSON output file, result log, DuckDB database, cache or retained temporary artifact. The catalogue/archive and all MT5 runtime files must remain byte-identical/read-only.

### Recovery-capacity derivation

After observing the actual event-time load, use a conservative sustained input rate λ in ticks/second, a declared maximum processing outage D, a required recovery window R, and explicit headroom multiplier H. During the outage, backlog grows by λD; while recovering over R, new arrivals add λR. Therefore a continuous processing capacity must satisfy:

μ >= H × (λD + λR) / R = H × λ × (1 + D/R).

Use a sustained observed window appropriate to the intended guarantee, not one arbitrary poll, one exceptional spike or the mean of a sparse capture. State which windows have complete coverage and which are partial. Choose D/R/H as explicit product/operations requirements, not values reverse-engineered to make the current profiler look sufficient.

This is only the normalized writer capacity floor. Raw archive freshness also needs a declared scan interval/settle policy and backlog behavior; today the CLI is operator-run. The confirmatory throughput profile must use the resulting frozen numeric target and a separately reviewed current source manifest. Production research.duckdb remains prohibited pending that gate, production-worker/archive scheduling design and separate authorization.

### Plan challenge

- Do not set the target to the P1 measured 2.7–2.9k rows/s; that measures a disposable batch replay, not real event arrivals.
- Do not multiply a nominal 500 ms timer by all ticks as though no timer callbacks coalesce; inspect actual monotonic intervals and poll sequence coverage.
- Do not count returned_count as new work because the cursor is inclusive; count rows_persisted and reconcile to immutable tick files.
- Do not use CopyTicks API duration as full handler/DB latency; report it separately.
- Do not include initial history lookback in steady state, or extend a run's cadence after a pause when CollectTicks has stopped recording.
- Do not treat a cap with cursor progress as failure, or a RUNNING source snapshot as a complete run.
- Do not infer archive scan frequency from the hourly tick file name; ingest.py currently has no scheduler.
- Do not modify or restart the active terminal to make the sample larger. If the existing verified capture is insufficient, document the limitation and plan a separately authorized future capture only after the read-only audit.


## 11.35 Read-only collector cadence audit implementation (host validation pending)

Tool: research/tools/xauusd_market_data/audit_collector_cadence.py; focused regression module: research/tools/xauusd_market_data/tests/test_audit_collector_cadence.py (seventeen test methods). The tool supports archived v1.05 and v1.06 collector contracts. It filters catalogue metadata to HFM / LIVE / HFMarketsKE-Live2, then requires the archived manifest to prove exactly configured_symbols=XAUUSD and the supported collector identity/version. Other versions and symbol scopes are listed as excluded; malformed or unverifiable evidence in a supported run is blocked.

For each supported run it requires manifest.csv, events.csv, tick_poll_metrics.csv and each ticks_XAUUSD_YYYYMMDD_HH.csv path. Every observation revision must have a valid deterministic source-object ID, FIRST_SEEN then APPEND_ONLY relationship, exact byte-prefix extension, gzip EOF/CRC verification, matching decompressed size and SHA-256, non-null matching header fingerprint and non-null matching logical record count. Strict logical CSV parsing rejects malformed records. Poll-metrics, tick and event files must have the exact ordered headers shared by v1.05 and v1.06.

The manifest lifecycle must be exactly STARTING then RUNNING, with STOPPED appended for stopped runs; SQLite catalogue run_status must agree. The events log must contain exactly one COLLECTOR_STOPPED row for a stopped run, with poll_sequence matching manifest poll_count. TIMER_LAG is measured and reported separately; a timer-lag event by itself is not classified as tick loss. Tick API errors, cursor pauses/stalls, overlap/boundary failures, invalid/out-of-order ticks, tick chunk/write failures and metric-header failure events are quality events and disqualify the run from clean SLO eligibility, even if later aggregate row counts happen to reconcile.

The output reports collector settings and run lifecycle; poll metric counts, prefixes/interior gaps, STOPPED tail callbacks, actual adjacent monotonic start intervals and CopyTicks duration; startup/steady-state rows persisted; API/cap/pause outcomes; per-path tick counts; tick sequence gaps; and event-time rolling windows over 1s/1m/5m/15m/60m. Metric rows_persisted are reconciled with archived tick rows globally and by batch_sequence. It does not use inclusive returned_count as new work. RUNNING sources remain partial. A STOPPED run is eligible only with the uninitialized first cursor, poll/tick sequences contiguous from 1, resolved final poll outcome, verified stop event, no quality event or degraded row, and exact total/per-batch reconciliation.

The SQLite connection uses mode=ro and PRAGMA query_only=ON; the catalogue read transaction is closed before gzip verification. Archive and MT5 runtime reads are non-mutating. The command emits JSON only to stdout and creates no files or databases.

**Implementation committed; validation pending.** The seventeen focused tests, full research suite and user's archive audit have not yet run on the pinned Ubuntu host. This code does not establish real cadence, continuous data coverage or an SLO. A recovery target still requires adequate verified input coverage and explicit outage/recovery/headroom requirements.

## 11.36 Operator interruption context, independent boundary query and v1.06 lifecycle

The operator reports intermittent internet loss and power blackouts during the 2026-11-16 HFM LIVE XAUUSD capture. Its 44 terminal disconnect/reconnect pairs are therefore treated as operator-confirmed environmental interruption context, not evidence of 44 unexplained MT5 faults. Event timestamp deltas are 1–55 seconds (median 4 seconds) at whole-second resolution; the event log cannot attribute each pair to internet versus power or precisely measure outage duration.

The three observed TIMER_LAG events are paired by poll sequence with the immediately preceding CopyTicks calls: 12.697239 s → 13.055 s, 8.931539 s → 8.933 s and 16.401280 s → 16.412 s. The latter two long calls followed reconnect events, but that temporal association does not prove that reconnect caused the synchronization delay. MQL5 documents that CopyTicks can wait for history synchronization and return available data on timeout while synchronization continues; Timer events are not queued while an earlier timer handler is pending or executing.

The final poll trace is: 85773 and 85774 each returned the existing cursor row; 85775 returned zero rows without an API error; 85776 returned two newer ticks but did not return the expected old cursor occurrence. Both new rows remain UNVERIFIED and the cursor remains at 1794873072838 ms. Aggregate persisted-row reconciliation is exact at 281,359 rows, but row-count equality is not proof that the final boundary is continuous. The run is RUNNING_PARTIAL and not SLO-eligible.

### Independent boundary diagnostic contract

`research/tools/mt5/diagnostics/JollaTickBoundaryDiagnostic.mq5` is a standalone MQL5 Script. It performs `CopyTicks(symbol, ..., cursor, count)` and an inclusive bounded `CopyTicksRange(symbol, ..., cursor-before, cursor+after)`. It reports server/company/account and connection state before/after each call, returned/array counts, GetLastError, monotonic elapsed microseconds, first/last millisecond timestamps, the exact collector-compatible signature for every returned tick, and the number of exact matches for the archived cursor signature. It is terminal-log-only: no File APIs, no SymbolSelect, no shared cursor, no trading APIs. The history queries may still trigger MT5 history synchronization and should not run in a sensitive collection window.

### Collector v1.06 per-symbol lifecycle

The EA now distinguishes run/process lifecycle from each symbol's tick-stream lifecycle: INITIALIZING, ACTIVE, RETRYING_SYMBOL_INFO_ERROR, RETRYING_COPY_ERROR, STALLED_PERSISTENCE, STALLED_COPY_ERROR, STALLED_UNVERIFIED and STALLED_CAP_NO_PROGRESS. A transition emits a TICK_STREAM_STATUS event and unique manifest history key; every 100-poll heartbeat prints each symbol's state, cursor and sequences; deinitialization writes final status and cursor_stalled. The existing terminal cursor_stalled guard is retained. There is deliberately no automatic retry/rebase after a terminal stall.

The cadence audit keeps v1.05 historical compatibility and adds v1.06 explicit event/manifest state reconciliation without changing the exact tick, metric or event CSV header layouts. v1.05 final status is explicitly labelled as derived from legacy pause events. A v1.06 STOPPED run requires its manifest final status and cursor-stalled flag to agree with the last event transition.

The separate historical malformed events.csv record in run `20261116_125446_93500228` is caused by an unquoted comma in the old event detail string. Gzip, byte size and SHA-256 match the archived object; the archive faithfully retains the malformed bytes. The shared binary CSV serializer was introduced after this capture. Do not repair or rewrite immutable source objects.

**SLO boundary:** keep `throughput_slo=NOT_SET`. Keep the November 16–17 RUNNING snapshot out of cadence, recovery and throughput acceptance. Do not infer per-event outage cause, synthesize ticks, advance the cursor past the mismatch or authorize production research.duckdb based on this evidence.

**Validation status as of 2026-11-19:** the implementation and regression tests are committed, but this new change set has not yet been run on the pinned Ubuntu host. The new MQL5 Script and collector v1.06 have not been compiled in MetaEditor or executed in MT5. The repository change does not alter the already-attached terminal instance or historical archive. Do not treat the source-contract checks as compile/runtime evidence; keep the current historical capture SLO-ineligible and the throughput SLO unset.

### 11.37 Product-owner scope correction and current engineering sequence (2026-11-19)

The only authorized real market-data source is HFM / LIVE / HFMarketsKE-Live2 / exact `XAUUSD`. No other instrument or environment market-data dataset is approved. No 247-labelled instrument may be collected, archived as a product data source, normalized, used as a parser/engineering corpus, used to validate market calculations, compared with XAUUSD or included in a report. Deterministic synthetic fixtures are the only non-market inputs allowed for software tests and failure injection. Earlier broker-inventory notes and design proposals are historical audit context only; their proposed alternate-instrument engineering use is rejected.

Collection continues independently of analysis development. The operator's 2026-11-19 v1.06 HFM LIVE run `20261119_114955_50180016` was observed in `RUNNING` state with the XAUUSD tick stream `ACTIVE` and recent verified batches. The run is not finalized or archived-cadence-audited. Do not interrupt the active collector to obtain final stop fields.

The analytical implementation should start as one pure, deterministic, versioned library. Use synthetic fixtures to test formulas, timestamp edge cases, same-millisecond observations, quote validity, session boundaries, missing/degraded intervals, OHLC constraints, and streaming/memory behavior. These tests validate software behavior only; they do not produce market statistics or replace HFM LIVE data.

Do not duplicate seven independent pipelines. Share parsing-independent primitives for windows, source identity, time semantics, quality eligibility and report metadata, while keeping each metric's formula and denominator explicit. Preserve broker-server time, capture/receive time and derived UTC evidence separately. Distinguish a closed market, quiet market, missing quote, stale quote, poll delay, CopyTicks failure and collector outage. Design for millions of records with strict streaming parsing, bounded batches and incremental calculations before adding unnecessary services or permanent duplicate storage.

In parallel, complete rolling HFM LIVE archive reconciliation, raw archive/catalogue backup-and-restore, interrupted-file recovery, typed source-family contracts and production-worker integration. The production normalized database remains gated by transaction, replay, recovery, provenance, multi-run and restore/rebuild acceptance. The first descriptive HFM LIVE report must use admitted HFM LIVE XAUUSD observations only and must report coverage limitations and excluded/degraded samples. Later price-action/regime research and Qwen shadow work remain downstream; no predictive or execution claim is authorized by this section.

### 11.38 Initial pure analysis layer committed; acceptance pending (2026-11-19)

The first implementation is `research/tools/xauusd_market_data/market_analysis.py`, with synthetic regression coverage in `tests/test_market_analysis.py`. It provides seven pure descriptive calculations: tick frequency, spread, quote gaps, realized log volatility, supplied-window session summaries, bar integrity and clock consistency. There is no MT5, archive, SQLite or DuckDB I/O in the calculation module.

Every observation, verified interval, session window and expected-bar slot requires an explicit collector run ID. Spread and quote-gap v1 samples are restricted to verified intervals; quote-gap currently measures valid quote-update inter-arrival only, with stale-age and poll-cadence gaps still open. Volatility v1 is unannualized tick-update log-return volatility, not a horizon-resampled range suite. Bar checks distinguish missing completed bars from observed-but-unusable bars. Each result records formula version, source-set fingerprint, collector run ID, time basis and input/eligible/excluded/degraded/rejected counts. Mixed collector runs are rejected. The initial function results do not yet expose every contributing source-object/logical-record reference; the normalized adapter and report layer must add this row-lineage binding before any result can be promoted to reproducible research. Quote and last observations are selected from MQL5 flags. Verified intervals prevent quote-gap and volatility calculations from spanning unverified time. Completed bars, forming observations and caller-supplied expected slots remain distinct. Raw server/GMT/local values are not assigned a timezone by this module.

All tests use deterministic synthetic fixtures. They validate software behavior only and cannot support a gold-market claim. The corrected pinned-host focused run passed 23/23 tests; the complete research suite passed 372/372 in 26.832 seconds at branch HEAD 3c41492 (operator-run, not CI). The full count includes the focused analysis module. The first API materializes rows in memory; scalability to millions of ticks is not accepted and requires profiling and a bounded streaming integration path. No descriptive HFM LIVE report or normalized production database is created by this change.

### 11.39 First focused analysis-test execution (2026-11-19)

The pinned-host focused run executed 23 synthetic tests: 21 passed, with one error and one assertion failure. The aware-datetime test places DTO construction outside its exception assertion even though `ClockObservation` rejects timezone-aware inputs immediately. The local-clock fixture uses 13:00 local and 10:00 GMT, which is 10,800,000 ms; its asserted 3,600,000 ms is incorrect. Correct only these test expectations; do not weaken the constructor or alter clock calculations. Rerun focused tests and then the full suite. These synthetic tests do not use market data and do not alter the active collector, archive, or database.


### 11.40 Analysis test acceptance and synthetic scale-profile plan (2026-11-19)

The operator fast-forwarded to branch HEAD 3c41492, then ran the focused analysis tests (**23/23 passed**) and complete research suite (**372/372 passed in 26.832 seconds**). Tests used deterministic synthetic fixtures; this is operator-run pinned-host evidence, not CI and not a market-data result. The active HFM LIVE collector, mutable files, raw archive, catalogue and production normalized database were not part of this validation.

Before adding adapters or optimizing, profile the current pure API. The seven functions currently receive already-created DTO objects. The baseline must therefore distinguish input-object preparation/base RSS from the function call's time and peak RSS. Run each function in isolation in fresh processes, three repetitions per scenario. Start at 10k and 100k; advance to 1m only when the smaller runs show safe memory headroom. Use synthetic-only scenarios with exact source/run identity, quality states, quote flags, verified-interval patterns, supplied session windows and expected-bar anomalies. Capture results in terminal output without persistent files.

Potential costs visible from code inspection are full input materialization, exact distribution sorting, grouping by verified interval, repeated source scans for session windows and retained duplicate/identity structures for bar checks. These are hypotheses, not measured results. Preserve exact formula semantics and output parity; do not silently replace nearest-rank quantiles with approximations. Once measurements identify the actual constraint, choose a narrowly scoped optimization or a bounded adapter that emits exact source-object and logical-record occurrence lineage. Production worker, normalized research.duckdb, archive recovery and restore/rebuild acceptance remain separate gates. No additional market data source is permitted; only admitted HFM LIVE XAUUSD may later supply descriptive reports.


### 11.41 Synthetic profiler implementation; validation remains pending (2026-11-19)

A first standard-library-only profiler is committed at research/tools/xauusd_market_data/profile_market_analysis.py with eight synthetic focused tests. The workload builder covers all seven analysis entry points; each benchmark repetition runs in a fresh process. Input generation is outside the function timer. The output includes requested and observed record counts, interval/session/expected-slot counts, runtime, baseline RSS, process peak RSS, process high-water increment and deterministic result digest. Process peak RSS includes the prepared input and must not be misrepresented as analyzer-only allocation. No output files or third-party packages are needed.

The operator's initial host run passed all eight focused profiler tests and completed the 10k/100k three-repeat synthetic profile with stable digests. A subsequent warning-visible full-suite run exposed unclosed SQLite test-fixture connections and a `VmRSS`/`ru_maxrss` mismatch. Both are corrected at `b0ffda3298ad36441b664c0561fffba62681bd5c`; post-fix host validation is pending. Rerun the focused profiler tests, affected SQLite test modules, full research suite and 10k/100k profile. Review the corrected RSS before a one-million-record run. The profile is synthetic only and does not test parsing, source-adapter throughput, archive I/O, DuckDB, real XAUUSD prices or collector cadence. It cannot establish market coverage or an SLO.


### 11.42 Synthetic profiler host findings and test-resource repair (2026-11-19)

The initial pinned-host run passed the eight profiler tests and completed the 10k/100k synthetic profile (seven functions, three fresh-process repetitions, stable digests). The benchmark was synthetic-only. Its pre-repair RSS readings remain provisional because a later warning-visible test run showed that a current `VmRSS` sample could exceed the reported `ru_maxrss` value.

That run also exposed 22 SQLite test-fixture connection leaks across `test_catalogue_snapshot.py` (16 sites), `test_header_fingerprint_backfill.py` (five), and `test_profile_tick_archive_writer.py` (one). The `sqlite3.Connection` context manager controls transaction commit/rollback; it does not close the connection.

Both issues are corrected in commit `b0ffda3298ad36441b664c0561fffba62681bd5c`: all 22 sites now close their connections while preserving transaction semantics; profiler RSS baseline/peak accounting includes both current-RSS samples and the process high-water reading; and a deterministic test reproduces the lagging high-water case. The existing assertion has not been relaxed.

**Post-fix host validation is still required.** Run the affected modules with ResourceWarnings promoted to errors, the complete research suite, and the 10k/100k profile again. Review the new RSS figures before approving any 1m run. No real HFM observations, source adapters, archive files, collector runtime or production database were involved in the repair.


### 11.43 Synthetic analysis profiler validation accepted at 10k/100k; warning-free research suite (2026-11-19)

The operator fast-forwarded the local review branch to remote HEAD `ca770ef156f918937060119962dce6d4568c8ecb`. Following the final test-fixture connection fix, the pinned-host warning-visible rerun completed:

- `test_archive_catalogue.py`: **49/49 passed in 0.371 seconds**.
- All research `test_*.py` modules: **381/381 passed in 22.747 seconds**.
- Both commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted.

The full-suite output's malformed-manifest `ERROR run=...` is an expected diagnostic from `test_selected_dry_run_manifest_error_returns_nonzero`: the fixture writes invalid UTF-8 bytes, asserts the dry-run returns 1 and reports the error, and confirms that no archive is created. The unittest suite itself ends with `OK`.

Combined with the post-repair 10k/100k synthetic profile in §11.42, this closes the profiler's initial host-validation gate. All seven analysis functions have stable three-repeat result digests at both sizes. The largest observed 100k process peak was 163,992 KiB for bar integrity; process RSS includes prepared DTO inputs. This is not a benchmark of real HFM price data or CSV/archive/database ingestion.

**Still open:** selected 1m profiling after review of live host memory headroom; bounded source adapters and exact source-object/logical-record lineage; production worker and normalized DuckDB integration; restore/rebuild acceptance; first admitted HFM LIVE XAUUSD descriptive report; and separately declared/confirmed throughput and freshness SLOs. Do not infer a market edge, execution readiness or production throughput from synthetic analysis timings. The active HFM LIVE collector was not touched by this validation.


### 11.44 First million-slot synthetic analysis profile: bar integrity (2026-11-19)

The operator ran `profile_market_analysis.py --counts 1000000 --functions bar_integrity --repeats 3`. The workload ran in three fresh child processes, sequentially. All runs completed with identical result SHA-256 `faa86fc78bc635353aa064e66659077f5a2331b47b326be6d6c568f3a4f1c0d9`.

- Expected M1 slots: 1,000,000
- Actual synthetic bar DTO rows: 998,002
- Median wall time: 3.496088 s
- Maximum input RSS: 947,588 KiB
- Maximum process peak RSS: 1,320,540 KiB (~1.26 GiB)
- Maximum peak increment: 372,968 KiB (~364 MiB)

The row count differs from expected slots because the test workload deliberately mixes missing expected bars and duplicate/conflicting/invalid observations; the net difference of 1,998 is not a count of missing bars. Pre-run host memory was 7.6 GiB available with 1 MiB swap used of 4 GiB. All three isolated workers completed. Continue with the remaining six functions at 1m, sequentially, after a fresh available-memory check; no parallel profiling.

This result accepts only the bar-integrity synthetic workload at the one-million-slot size. It does not validate broker data, CSV/source adapters, archive/DuckDB ingestion, a production worker, or a throughput SLO. The seven-function API still materializes its inputs.


### 11.45 Seven-function one-million-record synthetic analysis profile completed (2026-11-19)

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

 
### 11.46 Volatility and bar-integrity allocation review: pinned-host PASS (2026-11-19)

The operator ran the focused analysis module (**24/24 passed**), the complete research suite (**382/382 passed in 22.759 seconds**) and all seven 1m profiles with three sequential fresh processes per function. Both test commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted. The malformed-UTF-8 ERROR line is deliberate output from the negative-path dry-run test.

All seven per-function result digests exactly matched the pre-optimization baseline. New measurements:

| Function | Rows | Median | Max input RSS | Max peak RSS | Max peak increment |
|---|---:|---:|---:|---:|---:|
| tick frequency | 1,000,000 | 0.917141 s | 631,096 KiB | 654,452 KiB | 23,368 KiB |
| spread distribution | 1,000,000 | 1.990663 s | 631,056 KiB | 774,920 KiB | 143,868 KiB |
| quote gaps | 1,000,000 | 2.609296 s | 631,060 KiB | 790,792 KiB | 159,760 KiB |
| volatility | 1,000,000 | 11.674689 s | 631,128 KiB | 762,520 KiB | 131,392 KiB |
| sessions | 1,000,000 | 2.300134 s | 631,108 KiB | 707,436 KiB | 76,336 KiB |
| bar integrity | 998,002 DTO / 1,000,000 expected slots | 2.804172 s | 947,544 KiB | 1,162,604 KiB | 215,080 KiB |
| clock consistency | 1,000,000 | 6.330848 s | 394,640 KiB | 631,252 KiB | 236,612 KiB |

The volatility peak increment fell by **65.0%** (375,204 → 131,392 KiB), while its median time was effectively unchanged. Bar-integrity peak increment fell by **42.3%** (372,968 → 215,080 KiB); process peak fell from 1,320,540 to 1,162,604 KiB, and median time improved by **19.8%** (3.496088 → 2.804172 s).

Implementation commit: `8c5e3364f63ddd4d7a2d57e141351b8801ffc4f7`; regression tests: `bc1a50931c14192fcf228c70ecaf233c5ae7fb0e`. These results accept the code changes at the pure in-memory synthetic 1m scope. They do not establish bounded source ingestion, CSV/gzip/DuckDB throughput, production streaming or an SLO. All inputs remain materialized DTOs; workers ran sequentially.


### 11.47 Family-specific bounded source-adapter design review (2026-11-19)

The v1.06 collector source confirms ten distinct CSV families: ticks (25 ordered columns), poll metrics (25), quote snapshots (20), clock samples (10), completed bars (12), forming-bar samples (13), sessions (8), symbol specifications (35), events (15), and the ordered two-column manifest.csv history. The snapshot exporter is a separate immutable xauusd.market-state.v1 JSON source family. Exact headers are in the collector source and must be frozen into explicit family-version tests; this section does not create adapters.

The tick path already has the strict csv_records.py iterator, tick-only catalogue_snapshot.py, source_admission.py, tick_fact_storage.py and tick_archive_writer.py. The tick writer uses source epoch plus one-based logical data ordinal, same-stream decompressed hash/CSV parsing, exact prefix verification, sequential DuckDB Appenders capped at 4,096 and persisted-row verification inside the caller's transaction. It is a callback building block, not an integrated production ingestion worker.

New CSV adapters should share only the provenance envelope: family/schema version, run ID, relative path, epoch, object ID/hash/size, header fingerprint, logical ordinal, optional physical line span and quality issues. Each family keeps its own exact schema, type/nullability rules, timestamp basis, domain keys and quality policy. Poll sequence, batch sequence, bar open time and spec fingerprint are semantic fields, never replacements for source occurrence identity. Manifest is an ordered log; forming bars are sampled observations, not completed bars; JSON children use parent snapshot hash plus JSON Pointer/array position, not invented CSV ordinals.

Use strict Python logical CSV parsing and full gzip EOF/CRC/hash/size verification. A parseable row with semantic errors can be REJECTED or DEGRADED per family contract; malformed quoting or contradictory object identity blocks the object. Do not repair immutable source rows. The normalized writer must remain single-process/single-transaction with no more than 4,096 pending occurrences and exact persisted-row verification. Current tick schema/writer compatibility is a hard constraint.

The plan is poll metrics and events first, then quote/clock, bars/forming bars, sessions, symbol specs and manifest projection; JSON is separate and last. No family adapter, production worker or production database is implemented by this design. Review PRD.md §17.50 and architecture.md §16.8.48 for the full family matrix, failure policy, plan challenge and open I/O scan.

### 11.48 Analysis formula audit and future estimator decision (2026-11-19)

The seven descriptive v1 formulas are retained. No formula change was made by the memory/runtime optimization; the seven result digests remain unchanged. The current definitions are correctly scoped for descriptive measurement: accepted tick/quote events per verified coverage second; ask-minus-bid spread distributions on valid quote updates; quote inter-arrival times within verified intervals; caller-supplied session summaries; completed-bar quality versus expected slots; and raw clock offset summaries.

Realized volatility v1 is unannualized event-time realized volatility: (r_i=ln(P_i/P_{i-1})), (RV=sum_i r_i^2), (sigma=sqrt{RV}), using the midquote by default and never carrying returns across verified interval boundaries. It is not a fixed-horizon or annualized estimate. High-frequency observed prices may contain market-microstructure noise; midquotes reduce direct transaction bid/ask bounce but do not eliminate quote noise. See Andersen et al. (2001), DOI 10.1016/S0304-405X(01)00055-1, and Barndorff-Nielsen et al. (2008), DOI 10.3982/ECTA6495.

The next volatility research candidate is a separately versioned fixed-grid midquote realized-variance calculation: last valid quote at or before each broker-server grid time, only within an explicit max-age threshold and a single verified interval; stale/missing/invalid samples break the chain. Compare 1 s, 5 s, 15 s and 60 s grids and, if warranted, a realized-kernel benchmark. Do not overwrite v1, annualize without an explicit horizon convention, or select the sampling frequency solely because it produces a favorable number.

Clock v1's endpoint drift remains an estimate vulnerable to endpoint outliers. A robust slope such as Theil-Sen is a candidate only after sufficient accepted clock observations and an explicit outlier policy. Formula changes require new version IDs, test fixtures and real-source sensitivity review. No new formula has been implemented in this section.

## 11.49 Archive delta and real-ingestion gate — 2026-12-11

The nine-run allowlist remained unchanged. The supported dry-run measured
1,140 stable and 2 unstable CSV files with zero errors. Two supported replays
each added three immutable objects; both exit codes were 1 only because
quality findings are reported. No raw object was rewritten or deleted.

Final read-only reconciliation measured 1,160 source objects and 10 snapshot
objects, 1,138 UNCHANGED relationships, zero archive integrity failures,
zero missing objects and zero true orphans. SQLite integrity was `ok`,
foreign-key check was empty, and free space was approximately 3.8 GiB.
Current APPEND_ONLY heads are M1 bars
(`42f1dd8bb40c1bc69324323fbc3e3d774d238a6e94f3907732089e2b585f9848`),
`clock_samples.csv`
(`7548a954c506d21a7fd1eabe4a2274cb8d57c53101c92e4fe8b3a68a4fc97b97`),
`forming_bars.csv`
(`f12be0982af36ba35f10886a4d12f27d5fb0d1b8dc6844b8b1c863876119d26d`) and
`quote_snapshots.csv`
(`6bbe4b2170c66d4dee07999ea281a5c681b6d211f5f74677bb20b772609c3b5b`), all
in run `20261210_195054_10760995`. Forming bars and quotes changed during a
five-second check; previous immutable revisions remain preserved.

The worker/schema inspection confirms ten CSV-family routes and JSON lineage.
Exact accepted-prefix validation plus suffix-only
`(source_epoch_id, data_record_ordinal)` writes prevents cumulative CSV
replay duplication in the tested implementation. Quality rows retain
malformed/degraded evidence. Focused tests passed 39/39, 10/10 and 26/26;
`py_compile` passed; the full suite passed 589/589.

No production DuckDB exists. Documentation names `research.duckdb` but does
not specify a canonical filesystem path; the worker refuses missing or
uninitialized databases and exposes no initialization/dry-run CLI. Real
normalized ingestion was therefore not executed or accepted. The blocker is
explicit canonical-path/database authorization, schema-v2 initialization,
disk recheck and the real worker acceptance run. Analysis and Qwen
benchmarking remain downstream.

### 11.50 Canonical normalized-store capacity preflight — 2026-12-11

The authorized target is `$HOME/jolla-market-research/research.duckdb`; it
was absent and was not created. Read-only preflight measured 1,160 CSV source
objects, 10 snapshot objects, 567,130,369 uncompressed CSV bytes, 43,874,661
compressed CSV bytes, and 2,938,549 logical CSV records. SQLite integrity and
foreign-key checks passed; every catalogue-referenced gzip object passed
streamed SHA-256, size and EOF/CRC verification.

The two previously unstable paths were
`20261210_195054_10760995/forming_bars.csv` and
`20261210_195054_10760995/quote_snapshots.csv`; no live Common Files were
accessed. The capacity gate stopped before initialization because only
3.8 GiB was available. The 22.8 MiB/464-row synthetic profile cannot
defensibly project the real quality/lineage workload plus temporary/spill
overhead and the required 1 GiB reserve. Real ingestion, acceptance and
idempotent replay therefore remain unexecuted.

### 11.51 Canonical normalized schema initialization — 2026-12-11

The canonical target is `/mnt/storage/AI/jolla-market-research/research.duckdb`.
The target and checked sidecars were absent. The parent resolves to
`/mnt/storage` on `/dev/nvme0n1p6`, filesystem `ntfs3`.

The pinned DuckDB 2.0.0 disposable test passed transaction commit/reopen,
update/delete durability, CHECKPOINT/reopen, exclusive writer locking and
cleanup in 1.222 seconds. Free space was 42,509,611,008 bytes before and
after that test.

The repository initializer `initialize_normalized_store()` created the
canonical database, without duplicated DDL. Repository preflight verified
schema version 2, fingerprint
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`, all 29
required tables and constraints, and no normalized facts or source-lineage
rows. Close/reopen, CHECKPOINT and post-checkpoint reopen passed. The file
is 798,720 bytes; free space after initialization is 42,508,812,288 bytes.

The complete `test_m11_prerequisites.py` module passed 16/16 and `py_compile` passed for
`normalized_store_schema.py` and `normalized_ingestion_worker.py`. No
normalized ingestion, archive ingestion, analysis, reporting, benchmarking,
worker, scheduler or model-training operation was performed. Real worker
acceptance/replay and downstream analytical gates remain open.

### 11.52 First real normalized ingestion and replay acceptance — 2026-12-11

The worker defect was selection isolation: bounded runs paged the global CSV
inventory before applying the manifest filter, so an unrelated malformed H1
bars path aborted a valid selection. The minimal fix processes the manifest's
already resolved object set directly; explicit `--full-catalogue` behavior is
unchanged. Regression coverage proves the unrelated path is ignored while
malformed selections still fail closed.

Using the durable manifest, pinned Python environment and authorized run
`LIVE|HFMarketsKE-Live2|20261207_222820_108564573`, plan-only exited 0 with
exactly four CSV objects and zero JSON objects. The single production
execution exited 0 and inserted:

| family/table | rows |
| --- | ---: |
| ticks / `tick_facts` | 4,626 |
| tick_poll_metrics / `tick_poll_metrics` | 357 |
| events / `collector_events` | 10 |
| quote_snapshots / `quote_snapshots` | 36 |

Quality occurrence rows reconciled one-for-one with facts: ticks had 887
ACCEPTED and 3,739 DEGRADED rows; poll metrics had 357 ACCEPTED, events 10
ACCEPTED and quotes 36 ACCEPTED. No deferred, quarantined, rejected or
retryable selected object occurred. Four ACTIVE checkpoints and four
`BASELINE_ACCEPTED` lineage events each reference only the authorized object
IDs; observation IDs were 1027 (ticks), 1026 (poll metrics), 1020 (events)
and 1023 (quotes), all generation 1.

The exact replay exited 0 with four NOOP results. Fact, lineage and quality
counts remained unchanged and checkpoints did not advance. Schema version 2,
the required fingerprint, catalogue SQLite integrity/foreign-key checks and
close/reopen verification all passed. Final database size was 9,449,472 bytes
and free capacity was 42,499,330,048 bytes. The pre-write backup remained
untouched and matched the baseline database hash; the SQLite catalogue and
four raw archive objects were unchanged. This is a real four-family CSV
acceptance, distinct from synthetic tests, and makes no JSON or ten-family
coverage claim.
