# HFM XAUUSD research tools

These tools are for **Research authorization only**. They collect and archive market evidence. They do not send, modify or close orders.

## MQL5 collector

Source: \`mt5/JollaGoldReadOnlyCollector.mq5\` (EA version 1.06).

Copy both `mt5/JollaGoldReadOnlyCollector.mq5` and its required include `mt5/JollaCsvWriter.mqh` into the active terminal's `MQL5/Experts/` directory, keeping the two files side by side. Do not put the EA in `MQL5/Scripts/`: it uses EA event handlers `OnInit`, `OnTimer` and `OnDeinit`. Compile the copied source in that terminal's MetaEditor.

Collector source input default in the repository is `XAUUSD` only (source patch commit `51af6d130e05bbc2e48752adba3ba0d4fdf8338a`). A static source-contract test guards this default. Historical broker-inventory references do not authorize any additional instrument or data corpus. This repository edit does not alter an already-running terminal instance.

Inputs default to:
- 500 ms timer poll interval (not a lossless callback guarantee);
- 15-minute first-run tick history lookback;
- 20,000 tick rows maximum per CopyTicks call;
- 500 completed-bar recovery rows;
- 5-second clock/quote/forming-bar snapshots.

The EA writes unique runs under:

\`\`\`text
Common Files/JollaResearch/HFM/<DEMO-or-LIVE>/<server>/<run-id>/
\`\`\`

All collector outputs are UTF-8 CSV files with explicit headers. The collector uses `FILE_BIN` plus the shared `JollaCsvWriter.mqh` serializer for explicit quoting, UTF-8 bytes and CRLF. Headerless output is not ingestible and must be treated as a collector defect, not repaired by guessing column names. It has no order/position API. Each CopyTicks call, including empty/error calls, is measured in `tick_poll_metrics.csv` using monotonic microseconds plus separate calculated-server/GMT clock observations. Tick rows append `boundary_status`, `copy_error`, batch returned/fresh counts and `batch_capped`; batch events append run/batch/interval identifiers. Unverified overlap or a non-zero API error preserves returned raw rows but pauses that symbol without advancing its cursor. A cap is continued through the inclusive millisecond/occurrence cursor; a cap with no progress pauses. Version 1.06 records per-symbol `INITIALIZING`, `ACTIVE`, retrying and terminal `STALLED_*` states in `events.csv`/`manifest.csv`, emits them in per-symbol heartbeat output, and writes final status at deinitialization. A stalled symbol is not automatically restarted; bars and quote snapshots may continue while its tick stream remains stalled. TimeCurrent is only the last quote clock; TimeTradeServer is separately a calculated estimate. UTC must not be inferred from TimeCurrent during a closed session. Failed or unsynchronized bar-history reads retry independently every five seconds; partial unsynchronized rates are not promoted as completed bars.

Attach it to one chart in the intended Wine 10 MT5 terminal. Every symbol enabled in the collector's actual runtime inputs must already be selected in Market Watch; the EA does not call SymbolSelect or alter the user's Market Watch state. Compile with that terminal's MetaEditor. **Do not enable terminal trade permissions for this collector.** Compile success is not runtime completeness proof. First run a short Demo test, inspect all files and events, then test Live only while terminal trade permission remains disabled. The code has not been compiled in this repository environment.

## Persistent Python research environment

The complete XAUUSD research toolchain uses one persistent virtual environment outside the repository:

```bash
VENV="$HOME/.venvs/jolla-xauusd-research"
mkdir -p "$HOME/.venvs"

if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi

"$VENV/bin/python" -m pip install \
  --timeout 120 --retries 10 --resume-retries 10 \
  -r research/tools/xauusd_market_data/requirements-research.txt

"$VENV/bin/python" -c 'import duckdb, jsonschema; print("DuckDB", duckdb.__version__); print("JSON Schema", jsonschema.__version__ if hasattr(jsonschema, "__version__") else "available")'
```

The combined requirements pin DuckDB at `2.0.0` and include the snapshot publisher dependency. Create this environment once and reuse it across branches and worktrees. Re-running the requirements command checks the declared dependencies and does not download/reinstall packages that already satisfy them. Do not create a temporary venv per benchmark, remove this environment during ordinary cleanup, or install into system Python. The publisher-only `requirements-snapshot-publisher.txt` remains available for a minimal publisher installation; DuckDB 2.0.0 requires Python 3.11 or newer.

Use the environment's interpreter for research tools and tests:

```bash
"$HOME/.venvs/jolla-xauusd-research/bin/python" research/tools/xauusd_market_data/ingest.py --help
"$HOME/.venvs/jolla-xauusd-research/bin/python" -m unittest discover \
  -s research/tools/xauusd_market_data/tests -p 'test_*.py' -v
```


## Selected normalized research store (not implemented yet)

The current target separates four responsibilities:
1. Original collector CSV and published JSON bytes remain immutable raw evidence; archive them as content-hashed gzip copies.
2. The existing SQLite `index.sqlite3` remains the archive catalogue for run/chunk identity, source hashes/paths, validation findings, symbol specifications and ingestion state. It is not the normalized fact database.
3. One persistent local DuckDB `research.duckdb` is selected for typed, queryable market observations. The future account decision/risk/execution ledger remains separate SQLite.
4. Parquet is an on-demand format for frozen reproducible research/model datasets, not a permanent second mirror.

The normalized path must read immutable archived bytes, never actively appended MT5 files. Preserve source run, relative path, full-file SHA-256 and logical CSV data-record ordinal; retain physical line positions separately for diagnostics. Retain broker-server time semantics; do not silently convert naive server-time strings to UTC. The active scope is LIVE / HFMarketsKE-Live2 / XAUUSD only. The normalized database and normalizer have not yet been implemented or performance-accepted.

### Host benchmark fixture and acceptance

The audited fixture is the first 183,272 rows (tick sequences 1–183,272) from eight closed LIVE XAUUSD hourly chunks. The physical sequence 183,273 belongs to a batch that crosses into the next hour, so that terminal batch is excluded from the benchmark prefix without altering the raw file. The audit checked all 25 source columns and verified unchanged source hashes.

The replacement benchmark compared SQLite `executemany`, DuckDB Python Appender and DuckDB native `read_csv` ingestion with explicit column types. It repeated each path three times in rotated order, measured uniqueness-index creation and checkpoint separately, and evaluated representative analytical queries. These are source-to-committed-store timings, not a pure CPU/engine microbenchmark. The completed result supports DuckDB for the tested analytical workload; limits are recorded below.



## Disposable SQLite/DuckDB host benchmark

Source: `xauusd_market_data/benchmark_storage.py`.

This is a host benchmark harness, not the normalized research ingestor. It reads only the exact pinned LIVE / HFMarketsKE-Live2 / XAUUSD run fixture documented in PRD.md and the detailed research specification. It requires the eight audited hour-11 through hour-18 source files to match their recorded SHA-256 hashes. The fixture has 183,273 physical rows; sequence 183,273 is excluded because batch 50850 crosses the hourly boundary. The benchmark loads exactly 183,272 rows and retains the excluded source row untouched.

The harness compares SQLite `executemany`, DuckDB Python Appender and DuckDB native `read_csv` with explicit field types. It checks complete ordered row/provenance equality, independent Python aggregate references, point lookups, unique-key construction, checkpoints and the representative query mix. It repeats the three paths in rotated order three times. It refuses non-ext4 home storage, fewer than 3 GiB free disk, mismatched source hashes, changed schema or any fixture drift.

The source-to-store numbers include parsing and conversion where applicable; native DuckDB CSV parsing is an end-to-end ingestion path, not a pure engine-speed measurement. The benchmark used temporary databases under the home directory and deleted them at exit. It did not create `research.duckdb`, modify raw CSVs, write benchmark logs/results, or touch the active MT5 collector.

Validation observed on 2026-11-16: the DuckDB 2.0.0 self-test passed 16 checks and the complete Python test suite passed 75 tests. The full three-repeat host benchmark passed. Median durable totals: SQLite executemany 3.838 s, DuckDB Appender 4.644 s, DuckDB native CSV 0.887 s. Final database sizes: SQLite 67.54 MiB; DuckDB 6.26 MiB. All three repetitions passed full ordered row/provenance equivalence, independent Python aggregate/point-reference checks and cross-store query equivalence; source hashes were unchanged.

Warm analytical medians favored DuckDB (full summary about 2.8 ms versus 99.1 ms in SQLite; quality aggregate about 5.7–6.9 ms versus 189.9 ms; time windows about 1.7–2.4 ms versus 40–47 ms). SQLite point lookups were about 0.018–0.030 ms, versus about 2.1–5.7 ms in DuckDB. DuckDB EXPLAIN showed sequential scans despite the compound unique index. The benchmark therefore supports DuckDB as the analytical research store on this fixture, with native CSV as the initial bulk-ingest candidate, but not as a low-latency point-lookup store. The normalized ingestor and append/replay protocol are not implemented; larger multi-run and cold-cache behavior remain untested.

Run the comparator/API integration self-test first:

```bash
REPO="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

PYTHONDONTWRITEBYTECODE=1 "$PY" -B \
  "$REPO/research/tools/xauusd_market_data/benchmark_storage.py" \
  --self-test
```

Run the complete three-repeat host benchmark only after the self-test passes:

```bash
REPO="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
RUN="$HOME/.mt5-wine10/drive_c/users/jolla/AppData/Roaming/MetaQuotes/Terminal/Common/Files/JollaResearch/HFM/LIVE/HFMarketsKE-Live2/20261116_125554_93567973"

PYTHONDONTWRITEBYTECODE=1 "$PY" -B \
  "$REPO/research/tools/xauusd_market_data/benchmark_storage.py" \
  --run-dir "$RUN"
```

The full existing test suite includes comparator tests and the small DuckDB integration self-test. Run it with bytecode generation disabled to keep the repository clean:

```bash
PYTHONDONTWRITEBYTECODE=1 "$HOME/.venvs/jolla-xauusd-research/bin/python" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests -p 'test_*.py' -v
```


## Python ingestor

Source: \`xauusd_market_data/ingest.py\`

It is standard-library-only and reads from the MT5 Common Files folder. It never deletes/edits source files. It skips files that changed recently or while a copy is being made, hashes source bytes, creates immutable gzip copies, and indexes run/chunk/symbol-spec/quality-event metadata in SQLite. This is the raw archive/catalogue path; it does not yet create or update the selected normalized DuckDB research database. It validates tick sequences across stable hourly chunks per run/symbol and persists run-level quality issues; affected symbol chunks are degraded. It accepts v1.04 tick files as legacy/unclassified while validating v1.05 batch metadata and poll metrics. Changed CSV revisions receive new content-addressed archive objects and observed source-head transitions. Manifest parsing preserves ordered occurrences: `run_status` is append-only lifecycle history whose effective value is the final occurrence; every other manifest field is singleton and a repeated field is a validation error. The legacy quality_events table retains its historical content-fingerprint deduplication behavior; the hardening migration adds quality_event_occurrences with stable path-and-record identity, reconstructed from verified archived events.csv objects. Do not use the legacy table as the authoritative occurrence ledger.

Historical six-run example (retained for provenance only; it is not the current
admission authority and does not authorize archival or normalized ingestion):

\`\`\`bash
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
"$PY" research/tools/xauusd_market_data/ingest.py \\
  --source "$HOME/.mt5-wine10/drive_c/users/jolla/AppData/Roaming/MetaQuotes/Terminal/Common/Files/JollaResearch/HFM" \\
  --archive "$HOME/jolla-market-research/archive" \\
  --account-mode LIVE \\
  --server HFMarketsKE-Live2 \\
  --run-id 20261116_125446_93500228 \\
  --run-id 20261116_125554_93567973 \\
  --run-id 20261118_215514_99190 \\
  --run-id 20261118_215906_331088 \\
  --run-id 20261119_114955_50180016 \\
  --run-id 20261119_184903_179736 \\
  --dry-run
\`\`\`

This historical dry run does **not** authorize ingestion or create/modify the
archive. It only reports stable and unstable source files after validating the
selected manifests. Do not reuse this six-run command to authorize archival.
The current authority is the exact nine-run allowlist in **Nine-run raw
archival milestone (2026-12-10)** below; any archival action must use that
allowlist with no omissions or duplicates and receive its own authorization.
After a separate authorization and destination-capacity review, keep the
archive on a local Linux filesystem if possible; do not assume that an NTFS
mount provides the locking/fsync behaviour needed by a future execution ledger.
The archive is independent of the trading execution ledger.

Run unit tests:

\`\`\`bash
python3 -m unittest discover -s research/tools/xauusd_market_data/tests -v
\`\`\`

## Normalizer readiness: archive hardening implemented; admission and coverage gates remain

SQLite archive-catalogue hardening is implemented and published. It is not the DuckDB normalizer.

The additive migration `0002_archive_catalogue_hardening` preserves legacy tables and adds:
- `source_objects` for immutable source-object inventory;
- `source_file_observations` and `source_path_heads` for observed path revisions, including A→B→A;
- `quality_event_occurrences` keyed by run + source-relative path + source record number, plus conflict and recovery-gap records;
- versioned source-set-fingerprinted quality assessments;
- `snapshot_objects` and `archive_integrity_findings`;
- integrity verification, safe path handling, immutable no-replace gzip publication, orphan discovery and explicit missing-object repair.

The final hardening implementation was published in commits c88f74bb6b5b61882113e25769cf49512b9a2550 and 1bcc3553f374cc513149ce7cfaddf46322d32739. Snapshot retry integrity is fixed in commit `01585c4216987cb57dc7a065486e5a21c4ad47b4`. Assessment A→B→A identity is fixed in commit `e05052232b5e5a584da39e90b570cc1d989a5c0e`. Host acceptance on 2026-11-17: **41 archive-catalogue tests and 117 complete research tests passed**. The worktree was clean at the remote branch head. Non-failing ResourceWarnings from existing test fixtures/connection handling remain cleanup work.

### Current limitations that affect normalizer readiness

1. **Observed source head is not accepted normalized state.** `ingest.py` records every changed relationship and advances `source_path_heads` even for REVERSION, SHRUNK, PREFIX_CHANGED and PREFIX_UNKNOWN. A syntactically valid CSV may still have `chunks.validation_status='valid'`. These fields preserve raw observations; neither is an admission authority.
2. **The isolated DuckDB admission-state prototype is host-accepted at f136fa0: 25/25 focused admission tests and 142/142 full research tests passed. The SQLite snapshot adapter, streamed archive verifier and fact loader remain unimplemented.** `source_admission.py` evaluates bounded observation snapshots and persists epochs, checkpoints, quarantine and admission events in the supplied DuckDB connection. It does not read SQLite/archive files, parse CSV or load market facts. The SQLite snapshot adapter and production normalizer remain unimplemented. See `architecture.md` §16.8.8.
3. **Snapshot archival is opt-in and coverage remains unproven.** `publish_snapshots.py` archives/registers JSON only when `--archive-root` is provided. A failure can leave published JSON without a catalogue row; orphan scanning does not infer/register snapshot identity.
4. **Native DuckDB gzip CSV ordinality is now a documented NO-GO.** The pinned-host matrix proved that blank logical records are skipped in both reader modes and serial unterminated-quote handling is not reliably strict. Python gzip rejected the CRC-corrupted fixture while DuckDB native CSV read accepted it. Keep Python logical-record identity and full-stream gzip integrity verification mandatory. The strict Python plus bounded Appender path is the correctness-first candidate; its pinned-host synthetic median was 3.592350 seconds, so production-normalizer throughput still needs measurement and safe optimization.

### DuckDB 2.0.0 gzip / logical-ordinality experiment

Source: `xauusd_market_data/duckdb_csv_ordinality.py`; tests: `tests/test_duckdb_csv_ordinality.py`.

Run on the pinned research host:

```bash
REPO="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

PYTHONDONTWRITEBYTECODE=1 "$PY" -B \
  "$REPO/research/tools/xauusd_market_data/duckdb_csv_ordinality.py" \
  --self-test

PYTHONDONTWRITEBYTECODE=1 "$PY" -B \
  "$REPO/research/tools/xauusd_market_data/duckdb_csv_ordinality.py" \
  --benchmark --benchmark-rows 183273 --prefix-rows 164945 --repetitions 3
```

The parity command returns exit status 3 when it completes but finds one or more `NO_GO` cases. That is the experiment's explicit native-reader decision, not a harness crash. Run the cost command separately so the expected non-zero parity result does not stop the benchmark in a shell using `set -e`.

The fixture matrix compares DuckDB gzip `read_csv ... WITH ORDINALITY` with the accepted `csv_records.read_csv_records` implementation. It runs both parallel-reader settings and covers UTF-8 BOM, LF, CRLF, blank logical records, quoted delimiters, quoted multiline fields, empty fields, terminal and non-terminal newlines, short/over-wide records and unterminated quotes. Empty fields are explicitly kept as empty VARCHAR values with `force_not_null`; schema inference is disabled. The CRC probe separately corrupts a disposable gzip trailer and observes whether both Python gzip and DuckDB reject it. Python full-stream gzip/CRC verification remains mandatory before source admission regardless of DuckDB's result.

The cost comparison creates a synthetic 25-column gzip fixture with the requested row count and measures (a) a native full scan, (b) native gzip parsing plus a `WITH ORDINALITY` suffix filter stored in a disposable DuckDB database, and (c) a full strict Python logical-record scan with only the verified suffix passed in bounded batches through the DuckDB Appender. The default fixture size matches the pinned audit's 183,273 source records; it is synthetic and is not a timing claim about the eight real LIVE files or the future typed normalizer. Each repetition uses disposable file-backed databases. All temporary source files, databases and spill files are removed automatically. No LIVE source, archive catalogue, active collector or production `research.duckdb` is read or modified.

Treat any `NO_GO` fixture as a native-reader parity failure, not a test to work around with physical-line splitting. Native DuckDB parsing is not eligible for source identity under the observed DuckDB 2.0.0 behavior. Retain strict Python logical-record parsing and feed verified bounded rows to DuckDB. The gzip verifier must independently read through EOF and validate CRC, decompressed size and SHA-256 before source admission.

**Pinned-host acceptance (2026-11-18, branch HEAD `e1c113ce0a6ba34669bb25925b93f605e4864ea9`):** DuckDB `2.0.0`; complete research suite **264/264 passed** in **20.931 seconds**; ordinality matrix **24 cases / 3 NO-GO cases** (expected exit 3); synthetic three-repeat benchmark exit 0.

| Synthetic parser path | Median |
|---|---:|
| DuckDB native full gzip scan | 0.327590 s |
| DuckDB native ordinal-filter scan | 0.303520 s |
| DuckDB native ordinal-filter plus suffix store | 0.652322 s |
| Strict Python parser plus bounded DuckDB Appender/store | 3.592350 s |

Fixture: 183,273 rows, 164,945-row prefix, 18,328 suffix rows, 25 columns and 1,083,634 compressed bytes. The filter/full-scan ratio was 0.927. The native path is invalid for source identity/integrity, so its faster store timing is not an eligible alternative. The Python path's timing is a synthetic cost baseline, not production-normalizer throughput or a measurement of the real HFM LIVE gzip objects. The experiment used disposable fixtures and temporary databases; no live archive, SQLite catalogue, active collector or production `research.duckdb` was touched.

The next step is to design and adversarially review the narrow tick-only transactional fact writer before implementation. Preserve bounded batches and one DuckDB transaction for facts, quality occurrences, admission events and accepted checkpoints.

### Isolated admission-state prototype (not connected to ingestion)

Source: `xauusd_market_data/source_admission.py`; tests: `tests/test_source_admission.py`.

This module is the DuckDB control-state component, not the normalizer. It accepts a caller-supplied bounded observation snapshot and explicit results for immutable-archive and exact-prefix verification. It does not itself open SQLite, inspect archive gzip files, read Common Files, parse CSV, insert tick facts or import from `ingest.py`. The separate read-only input provider now exists as `catalogue_snapshot.py`; the two modules are deliberately not wired into `ingest.py`.

The DuckDB tables for source control, epochs, checkpoints and admission events are created only in the connection supplied by the caller. Tests create file-backed databases inside `TemporaryDirectory`, close/reopen them to prove persistence, and remove them on exit. Baseline/append/reconciliation operations require a fact-writer callback that runs in the same transaction as the checkpoint and admission event. The callback is used only with synthetic rows in tests; it is not a production fact schema.

Append-only bytes with no additional complete data rows return `DEFER`: no facts or checkpoint are advanced and the path is not quarantined. The next scan re-evaluates all transitions since the accepted cursor. An unsafe transition still quarantines, even when a later head looks append-compatible.

Run the isolated state tests:
```bash
PYTHONDONTWRITEBYTECODE=1 "$HOME/.venvs/jolla-xauusd-research/bin/python" -B -m unittest discover \\
  -s research/tools/xauusd_market_data/tests \\
  -p 'test_source_admission.py' -v
```

Host acceptance on 2026-11-17 at commit `f136fa09d54e5472e96861d382d31d01b8e7ff03`: **25/25** isolated admission tests and **142/142** full research tests passed; the worktree was clean. Two non-failing `ResourceWarning`s from existing gzip test fixtures remain cleanup work. This validates only the state prototype against synthetic snapshots, not the correctness of a future SQLite/archive adapter.

### Rules the future normalizer must enforce

- SQLite records observed source history; DuckDB owns accepted checkpoints, quarantine and source epochs.
- FIRST_SEEN is eligible only after full archive, exact environment/server/symbol and schema verification, and a history without unsafe transitions.
- APPEND_ONLY is only a candidate; prove exact byte-prefix equality with the accepted checkpoint.
- UNCHANGED is a no-op only when it agrees with the accepted object and prefix.
- REVERSION, SHRUNK, PREFIX_CHANGED, PREFIX_UNKNOWN, MIGRATION_BOOTSTRAP, missing/corrupt archives and inconsistent observation history block the path.
- Quarantine persists through restart and later scans. Only an auditable operator reconciliation can create a new source epoch from the current verified observed head.
- Normalized occurrence identity is `(source_epoch_id, source_record_number)`; epochs are not silently stitched together.
- Never use `chunks.validation_status` or the latest `source_path_heads` row alone to admit a revision.
- Facts, quality state, admission events and checkpoints commit in one DuckDB transaction. SQLite remains a read-only upstream catalogue; no cross-database atomicity is claimed.
- Normalize snapshots only from verified catalogue rows and gzip objects for the exact published JSON bytes.


### Read-only SQLite catalogue snapshot adapter — implemented and host-accepted

Implemented at `xauusd_market_data/catalogue_snapshot.py` and host-accepted on 2026-11-17. The source adapter deliberately remains separate from `ingest.py`. Its verified details are:

- source_file_observations.id is global AUTOINCREMENT; source_path_heads.observation_count is per path. IDs may have gaps.
- source_objects.header_fingerprint is nullable and the current ingestor does not populate it. Derive it from verified archived CSV headers and cross-check any stored value.
- The catalogue writer uses SQLite DELETE journal mode. Read the run/head/history/object/chunk metadata in one short read-only transaction, then close it before gzip/CSV verification.
- Accepted checkpoints require proof that their observation cursor belongs to the path, its prefix count matches the saved generation, and its object/hash match. Only then read the suffix.
- Verify gzip SHA-256, decompressed byte count and CRC in constant memory; verify CSV headers, row count, symbol and run identity from immutable archive objects. Do not call the existing full-buffer gzip verifier for large tick files.
- Permanent catalogue/archive integrity faults quarantine in DuckDB. Temporary SQLite busy/locked or availability failures abort without mutating state. A missing head needs an explicit quarantine API rather than a fabricated head.
- No SQLite writes/migrations, active Common Files access, facts loader or production research.duckdb.
- Unterminated incomplete tail rows are counted as raw observed CSV rows but excluded from complete-record count; the state evaluator returns DEFER when there is no new complete record.

Focused tests (terminal-only, bytecode disabled):

```bash
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover -s research/tools/xauusd_market_data/tests -p 'test_catalogue_snapshot.py' -v
PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover -s research/tools/xauusd_market_data/tests -p 'test_source_admission.py' -v
PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover -s research/tools/xauusd_market_data/tests -p 'test_*.py' -v
```

Host acceptance at commit `8006f6fb2753aa86693cc2802b900f12f5ee2cc7`: **27/27** catalogue-adapter tests, **28/28** source-admission tests and **172/172** full research tests passed on Python 3.14.4 / DuckDB 2.0.0; exit code 0 and clean worktree. Two non-failing `ResourceWarning` diagnostics came from existing `test_archive_catalogue.py` fixture writers. This accepts the adapter and state boundary against disposable fixtures only. It does not establish whole-dataset LIVE snapshot coverage, connect a production fact writer, authorize normalized tick facts or create `research.duckdb`. The detailed contract and failure matrix are in architecture.md §16.8.9 and PRD.md §17.10.

### Snapshot publishing operations

The `--archive-root` flag remains optional for backward compatibility. Every LIVE snapshot intended for normalized research must use it and pass a catalogue-coverage audit. The snapshot retry implementation verifies existing archive bytes before idempotent success, repairs only missing objects from exact matching bytes, and preserves/fails on corrupt objects. The JSON publish, gzip archive and SQLite registration remain separate durability steps; unindexed published JSON still requires identity-aware reconciliation.

### Snapshot coverage/reconciliation — implemented and host-accepted; real-data audit pending

Implemented draft: `xauusd_market_data/snapshot_reconciliation.py`. A separate read-only audit is the default; explicit `--apply` registers only identities proven from exact validated bytes. It shares the publisher's `.snapshot-publisher.lock` file. That coordination file may be created in the published directory when absent; audit does not change SQLite database bytes, archive objects or published JSON payloads.

The audit requires an existing catalogue database/schema and published directory. It uses a short SQLite `mode=ro` / `query_only` snapshot, closes the transaction before gzip verification, and never calls migration-capable `connect_catalogue`. Apply opens the existing DB with SQLite `mode=rw` (not create mode), does not migrate, and commits one snapshot identity per transaction. Published JSON is re-read immediately before apply to reject a changed payload. Gzip objects are opened without following symlinks and checked for stable file identity, CRC, decompressed size and digest.

A published JSON file is an identity anchor only after stable-file, strict JSON, schema, exact filename/embedded ID and LIVE / HFM / HFMarketsKE-Live2 / XAUUSD checks. A canonical `snapshots/real/HFMarketsKE-Live2/<sha256>.json.gz` orphan is recoverable only after the decompressed digest matches its filename and the embedded packet identity/schema pass. The gzip path alone is insufficient. Unidentifiable/corrupt gzip orphans remain findings. Existing catalogue-only rows also have their archived JSON/schema/embedded identity validated. The tool never fabricates `run_id`.

**Host acceptance (2026-11-17, commit `444cbf1241fb33eae35d05227eb36d21c205885f`):** snapshot reconciliation **34/34 passed**; publisher regression **18/18 passed**; full research suite **206/206 passed**. Host environment: Python 3.14.4 / DuckDB 2.0.0. Exit code 0 and clean worktree at the exact remote branch head. All 34 uniquely named reconciliation test methods were discovered and executed. Two non-failing `ResourceWarning` diagnostics came from existing gzip fixture writers in `test_archive_catalogue.py`; both tests passed. This accepts the implementation against disposable fixtures only, not the actual LIVE directory's coverage.

Run these commands on the pinned host environment:

```bash
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

echo "=== RECONCILIATION REGRESSION TESTS ==="
PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_snapshot_reconciliation.py' -v

echo
echo "=== PUBLISHER REGRESSION TESTS ==="
PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_publish_snapshots.py' -v

echo
echo "=== FULL RESEARCH SUITE ==="
PYTHONDONTWRITEBYTECODE=1 "$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_*.py' -v
```

The focused reconciliation, publisher regression and full research suites passed on the host. The subsequent read-only audit of the actual published LIVE directory reported all ten snapshots as `CATALOGUED_AND_VERIFIED`, with zero missing catalogue rows, missing archives, recoverable gzip orphans or unidentifiable gzip orphans. The observed 271-object raw archive was also integrity-verified. The example below remains available for a future re-audit:

```bash
"$PY" -B research/tools/xauusd_market_data/snapshot_reconciliation.py \
  --archive-root "$ARCHIVE_ROOT" \
  --published-dir "$PUBLISHED_DIR"
```

After reviewing a complete audit report and confirming its exact scope, repair requires the additional explicit `--apply` flag. This remains separate from `ingest.py` and does not authorize normalized facts or production `research.duckdb`.

### Gzip and suffix processing

The pinned-host DuckDB 2.0.0 experiment closed the parser question: native `read_csv ... WITH ORDINALITY` is NO-GO as source identity. The matrix found blank-record omission in both modes and inconsistent unterminated-quote rejection. Use the canonical strict Python logical-record parser; keep full gzip EOF/CRC, decompressed-size and SHA-256 verification separate. The strict Python plus bounded Appender path measured 3.592350 seconds on the synthetic 183,273-row fixture, but production-normalizer throughput remains unqualified. Never split compressed CSV by physical newline.

### Required gates before implementation

The read-only archive/catalogue and published-snapshot audits passed for the observed historical state: 271 raw archive objects verified and all ten published LIVE snapshots reported CATALOGUED_AND_VERIFIED. The DuckDB parser/ordinality gate is complete and native ordinality is NO-GO. Remaining gates include current rolling-archive reconciliation, exporter/collector coexistence acceptance, typed source-family adapters, archive/catalogue restore and incomplete-file recovery, and integration of the tick-only transactional writer into a production worker. The only authorized real market-data input is HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD. No alternate-instrument or DEMO market-data corpus is authorized. Develop pure analysis calculations against deterministic synthetic fixtures only. Production `research.duckdb` remains uncreated until parser, source-family, transaction and recovery gates pass.

## One-symbol XAUUSD snapshot exporter

Source: `mt5/JollaXauusdSnapshotExporter.mq5` (EA version 1.00).

This is a separate read-only exporter. It does not use or read the collector's CSV output and does not write anywhere under `JollaResearch/HFM/`. Its only allowed tuples are:

| EA input | LIVE shadow source | DEMO engineering test |
|---|---|---|
| Expected account mode | `LIVE` | `DEMO` |
| Expected server | `HFMarketsKE-Live2` | `HFMarketsKE-Demo2` |
| Exact symbol | `XAUUSD` | `XAUUSD` |

The EA checks that XAUUSD is already selected in Market Watch. It never calls `SymbolSelect`. Select the exact symbol manually before starting it, or it refuses to start.

The timer runs every 5 seconds only to detect a new M15 bar. Each eligible snapshot requests 64 completed bars and one forming bar for M1/M5/M15/H1/H4. It rejects partial/unsynchronized bars and stale quotes and records the combined duration and request count for all CopyRates calls. The optional recent CopyTicks sample is **disabled by default** (`InpTickSampleCount=0`) and the EA refuses any nonzero value on LIVE. MT5 can wait during tick-history synchronization. Enable at most 64 ticks only in a controlled DEMO run after the baseline CopyRates/collector impact is measured. Any sample is descriptive only and is explicitly marked as non-continuous. The existing collector remains the only continuous tick capture.

The Common Files handoff is separate:

```text
JollaResearch/QwenShadow/<LIVE-or-DEMO>/<server>/XAUUSD/<exporter-run-id>/pending/
```

The EA closes a uniquely named `.pending.json` payload before writing its `.ready.json` manifest. It binds the manifest to the payload's byte count, SHA-256, snapshot ID, capture time and environment identity. On a failed/superseded attempt or EA shutdown, it may remove only its own incomplete pending payload/manifest; successfully manifested snapshots are left untouched. The Python publisher consumes only valid ready manifests and publishes immutable final snapshots. It never edits or deletes the handoff. LIVE and DEMO have different source directories and must use different published directories.

### Compile and test order

1. Copy `mt5/JollaXauusdSnapshotExporter.mq5` into the intended MT5 terminal's `MQL5/Experts/` directory.
2. Compile it in that terminal's MetaEditor. Resolve every compiler error and warning; the repository source has not been compiled by this environment.
3. First attach it to a dedicated DEMO chart using `DEMO`, `HFMarketsKE-Demo2`, `XAUUSD`. Do not test the first build on the running LIVE research terminal.
4. Confirm the log reports the correct DEMO identity and `SNAPSHOT_READY`, then verify all five timeframes contain exactly 64 completed bars plus a forming bar. Check that each ready manifest has a closed matching payload, correct byte count, exact environment/server/symbol and contract fingerprint.
5. Verify that the collector's existing `JollaResearch/HFM/` files and run state were not accessed or changed. Compare collector `TIMER_LAG` and CopyTicks poll-duration metrics before/during a short DEMO exporter run. Stop exporter testing if an adverse change appears.
6. Keep the terminal's Algo Trading setting OFF. The exporter has no order, position or deal API and must not require trading permission.

Only after compile and DEMO handoff validation should the LIVE tuple be considered. LIVE mode defaults to `LIVE / HFMarketsKE-Live2 / XAUUSD`; use it only on the intended terminal after a separate review. Do not stop, restart, reconfigure or modify the independent LIVE collector.

### Python publisher

The publisher-only dependency set supports Python 3.10+ and is listed in `xauusd_market_data/requirements-snapshot-publisher.txt`. For the complete research toolchain, use the persistent Python 3.11+ environment above, which also installs the pinned DuckDB dependency. No hosted service or paid API is used.

Example DEMO publication (use a separate destination):

```bash
VENV="$HOME/.venvs/jolla-xauusd-research"
if [[ ! -x "$VENV/bin/python" ]]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install \
  --timeout 120 --retries 10 --resume-retries 10 \
  -r research/tools/xauusd_market_data/requirements-research.txt

COMMON="$HOME/.mt5-wine10/drive_c/users/jolla/AppData/Roaming/MetaQuotes/Terminal/Common/Files"
HANDOFF="$COMMON/JollaResearch/QwenShadow/DEMO/HFMarketsKE-Demo2/XAUUSD/<exporter-run-id>/pending"

"$HOME/.venvs/jolla-xauusd-research/bin/python" \
  research/tools/xauusd_market_data/publish_snapshots.py \
  --handoff-dir "$HANDOFF" \
  --published-dir "$HOME/jolla-market-research/snapshots/DEMO" \
  --environment DEMO
```

Example LIVE publication has a separate destination (LIVE is the default environment):

```bash
COMMON="$HOME/.mt5-wine10/drive_c/users/jolla/AppData/Roaming/MetaQuotes/Terminal/Common/Files"
HANDOFF="$COMMON/JollaResearch/QwenShadow/LIVE/HFMarketsKE-Live2/XAUUSD/<exporter-run-id>/pending"

"$HOME/.venvs/jolla-xauusd-research/bin/python" \
  research/tools/xauusd_market_data/publish_snapshots.py \
  --handoff-dir "$HANDOFF" \
  --published-dir "$HOME/jolla-market-research/snapshots/LIVE"
```

Optional catalogue integration: pass `--archive-root /path/to/archive` so published JSON is also registered as a content-addressed gzip object in `index.sqlite3` (`snapshot_objects`). Without the flag, behaviour is unchanged. Operators who want catalogue coverage must pass this flag explicitly; it is not the default.

### Archive catalogue hardening

`xauusd_market_data/archive_catalogue.py` extends the SQLite index with append-only source-file transition history, stable quality-event occurrences, versioned assessments, and crash-safe gzip publication. Legacy tables preserved. Migration idempotent. See `architecture.md` §16.7. Tests: `tests/test_archive_catalogue.py`.

The publisher validates the existing `xauusd.market-state.v1` schema, duplicate JSON keys, handoff identity, exact XAUUSD instrument, fresh quote, payload/manifest capture-time match, five complete 64-bar series, and a tick cursor that never claims continuous coverage. It publishes via a same-directory temporary file, `fsync`, and same-filesystem `os.replace`. A repeated snapshot ID with identical bytes is idempotent; the same ID with different bytes is a hard conflict.

Run the publisher tests and existing research-tool tests with:

```bash
"$HOME/.venvs/jolla-xauusd-research/bin/python" -m unittest discover -s research/tools/xauusd_market_data/tests -p 'test_*.py' -v
```

These tests validate the Python handoff and source-level read-only contract. They do not prove MQL5 compilation, Wine Common Files visibility, runtime history behavior, atomicity of MQL5 writes, or absence of terminal-load impact. Those require the controlled DEMO run.


### LIVE-only archive bootstrap — current state and retry gate

The intended destination is `$HOME/jolla-market-research/archive`. The source remains exactly two LIVE / HFMarketsKE-Live2 runs under MT5 Common Files: one STOPPED run (126 CSVs) and one RUNNING run (143 CSVs). The running directory is concurrent input, not an atomic snapshot. DEMO remains excluded from the active research source.

The paired `--account-mode LIVE --server HFMarketsKE-Live2` selector, pre-manifest path filter, manifest cross-check, selected-scope preflight and honest dry-run reporting are host-accepted at `c152ec1e7faa25fbcee46036cda5b820b8cafc8b`. Pinned-host results: 23/23 focused ingestor tests and 212/212 full research tests. The scoped dry run selected two LIVE runs and reported 266 stable CSVs, 3 unstable CSVs and zero errors.

Two actual LIVE-only archive attempts failed before SQLite catalogue rows committed. The first failed when a `csv.DictReader` surplus-field key (`None`) reached sorted JSON fingerprinting. The canonical-row serializer/retry-recovery correction was host-accepted at `1c99aa1f86d01a2e1c36863565e23b27fcddfc39`: 43/43 archive catalogue tests and 216/216 full research tests passed.

The second retry failed because Python `int()` accepts underscores between digits. One over-wide historical event row mapped run ID `20261116_125446_93500228` into `batch_sequence`; binding the resulting oversized integer to SQLite raised `OverflowError`. The second attempt also rolled back its per-run transaction.

Read-only recovery inventory found 119 gzip objects, all decompressible, no corrupt gzip files, no symlinks or temporary files, and a healthy SQLite database with zero rows. All 119 objects remain unregistered. The STOPPED run's `events.csv` has a 15-column header and 20 records; record 4 has 16 columns and the run ID mapped into `batch_sequence`. The RUNNING run has 104 records, all 15 columns wide.

The follow-up at `f00a1e4cb6aee8dfa74e45fdd7be6343e00f7095` changes optional event parsing to strict ASCII decimal plus SQLite signed-64-bit range checks. A duplicate test definition was removed in the latest branch tree at `97a2381b2644e663b121246f65cbddc95b018212`. Underscored identifiers and overflow become SQL `NULL`, not fabricated zero. `inspect_csv` uses the same parser before malformed-row early-continue, so the row records both `malformed_csv_row` and `invalid_event_integer`. Original CSV bytes, surplus values and fingerprints remain preserved. Structurally malformed event rows must project all three optional numeric fields as SQL `NULL`, because values from shifted columns are not trustworthy. Regression tests cover underscore identifiers, positive/negative overflow, exact boundaries and the real malformed-row shape. The final semantic hardening at `a35db1aca6afbee8ea788341a27e6135e4916af6` ensures malformed event rows with surplus or missing cells project all three optional numeric fields as SQL `NULL`, rather than retaining apparently numeric values from potentially shifted columns. The raw CSV and fingerprint preserve the exact source evidence. This latest hardening is **not yet host-accepted**.

Sync `f00a1e4` and run the focused archive catalogue and ingestor tests plus the full research suite before retrying. Preserve the existing database and all 119 gzip objects. After successful ingestion, verify exact LIVE-only run scope, SQLite integrity, issue records and every source-object gzip hash/size. Then run snapshot reconciliation in default read-only mode against the ten published LIVE snapshots. Do not create normalized facts or production `research.duckdb` during this gate.


## Current XAUUSD analytical toolkit status (2026-11-19)

**Approved real-data scope:** HFM / LIVE / HFMarketsKE-Live2 / exact XAUUSD only. No other instrument or environment market-data dataset is authorized. No 247-labelled instrument is permitted as a development dataset, parser corpus, testing corpus, comparison, analysis input or baseline. Deterministic synthetic fixtures are the only non-market inputs allowed for software tests and failure injection.

The repository contains the read-only MT5 collector/exporter, raw archive and SQLite catalogue, strict logical CSV parser, tick-specific catalogue snapshot adapter, DuckDB source-admission state machine, typed tick schema/converter, transactional tick writer, process lock, writer profiler and read-only cadence audit. These are substantial foundations, not a production end-to-end ingestion service. There is no production fact-ingestion worker, no production `research.duckdb`, and no complete typed adapter set for all source families.

The initial pure calculation library is now committed at `research/tools/xauusd_market_data/market_analysis.py`, with seven functions: tick frequency, spread distribution, quote gaps, realized volatility, session summaries, bar integrity and clock consistency. Synthetic regression tests are committed at `tests/test_market_analysis.py`, and the operator executed it successfully on the pinned Ubuntu host: **23/23 focused analysis tests passed**, followed by **372/372 complete research tests in 26.832 seconds** at branch HEAD 3c41492 (operator-run, not CI). There is no CLI/report orchestration, no normalized-source adapter for the whole source family set, and no accepted descriptive LIVE report. Treat this as an initial calculation implementation, not a completed or validated analytical toolkit.

Each result records formula version, source-set SHA-256, collector run ID, time basis, input/eligible/excluded counts and separate degraded/rejected counts. Every input observation, verified interval, session window and expected bar slot must carry an explicit collector run ID; DTOs do not invent a default source identity, and mixed runs are rejected. Spread and quote-gap calculations require verified intervals and report accepted observations outside coverage separately. Quote-gap v1 measures inter-arrival between valid Bid/Ask updates; separate stale-quote-age and poll-cadence-gap measurements are not yet implemented. Volatility v1 is unannualized tick-update log-return volatility, not a horizon-resampled volatility/range suite. Tick/quote calculations do not bridge unverified gaps. Clock calculations retain naive source clocks and do not assign UTC. Session windows and expected bar slots must be supplied by a caller with verified schedule/time semantics. Session spread summaries report both price units and points using the supplied tick size. Bar integrity distinguishes an expected slot with no completed observation from a slot with an observed-but-unusable completed bar. Synthetic results are software-test output, never market observations. LIVE reporting remains restricted to admitted HFM LIVE XAUUSD observations that satisfy each metric's quality and coverage contract.

The current v1 calculation API materializes each call's observations to validate source ordering and compute exact sample distributions. Million-record memory/throughput acceptance is therefore still open; do not claim the implementation is already production-scalable. Result metadata currently carries the source-set fingerprint and run ID but does not yet emit the complete contributing source-object/logical-record occurrence references. The future normalized adapter/report layer must bind each result to exact admitted occurrence provenance before it can be treated as reproducible research output.

Run the new focused tests on the pinned interpreter from the repository root:

~~~bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
"$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_market_analysis.py' -v
~~~

Then run the complete suite using the full-suite command in the test section below. The recorded operator result is 23/23 focused analysis tests and 372/372 complete research tests in 26.832 seconds at branch HEAD 3c41492; this is not CI evidence. The initial disposable synthetic profiler is committed as research/tools/xauusd_market_data/profile_market_analysis.py, with eight focused tests in tests/test_profile_market_analysis.py. Its focused tests and host profiling run are pending.

The raw archive remains immutable. SQLite `index.sqlite3` is the raw-source catalogue. DuckDB `research.duckdb` is the intended normalized analytical store but must not be created until typed source-family contracts, provenance, transactional replay/recovery, multi-run and restore/rebuild gates are accepted. The raw archiver is operator-invoked; it is not a scheduler. Collection, archive freshness and normalized-writer recovery capacity are separate operational concerns.

Normalized occurrence identity is `(source_epoch_id, data_record_ordinal)`, with logical CSV record ordinals and physical-line diagnostics kept separate. The current catalogue snapshot adapter is tick-specific; bars, quotes, poll metrics, clocks, forming bars, sessions/specifications, events/manifests and snapshots require explicit typed contracts. No missing market observations are synthesized, invalid fields are not coerced to zero, and uncertain timestamps are not silently shifted. See `architecture.md` §§16.8.14–16.8.18 and the current PRD milestone record.


## Read-only collector cadence audit (v1.05/v1.06, HFM LIVE XAUUSD)

research/tools/xauusd_market_data/audit_collector_cadence.py inspects archived collector output only. It requires a supported v1.05 or v1.06 manifest proving exactly HFM / LIVE / HFMarketsKE-Live2 / XAUUSD, plus manifest.csv, events.csv, tick_poll_metrics.csv and XAUUSD tick chunks. Older collector versions and different symbol scopes are excluded. Missing or invalid source history, gzip CRC/hash/size, stored header fingerprint/record count, exact ordered CSV header or required source file blocks the supported run.

The command verifies catalogue history and immutable gzip objects read-only, cross-checks manifest and catalogue run lifecycle, and requires the STOPPED event to match final poll_count. It reports actual poll intervals and sequence gaps, separates startup lookback from steady-state rows, reconciles rows_persisted to archived tick rows overall and per batch_sequence, and reports tick event-time bursts and events. TIMER_LAG is counted separately; tick API/cursor/boundary/persistence failures make the run ineligible for the clean SLO sample. RUNNING is partial.

Run the seventeen focused tests first, then the full research suite:

~~~bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

"$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_audit_collector_cadence.py' -v

"$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_*.py' -v
~~~

Then audit the existing archive; do not point it at live MT5 Common Files:

~~~bash
"$PY" -B research/tools/xauusd_market_data/audit_collector_cadence.py \
  --catalogue "$HOME/jolla-market-research/archive/index.sqlite3" \
  --archive-root "$HOME/jolla-market-research/archive"
~~~

The report is terminal-only JSON. It creates no result file, cache, database or temporary archive. Exit status 1 means there is no verified supported run or at least one supported run is blocked; inspect blocked_runs and excluded_runs. A completed audit is not an SLO. Choose a recovery target only after reviewing actual coverage, capture gaps, source arrival rates and separate archive freshness requirements.

### Independent tick-boundary diagnostic

Source: `mt5/diagnostics/JollaTickBoundaryDiagnostic.mq5` (standalone Script).

Copy it to the intended HFM LIVE terminal's `MQL5/Scripts/` directory and compile it in that terminal's MetaEditor. Run it with the terminal account set to `LIVE / HFMarketsKE-Live2`, with terminal trade permissions disabled. The defaults target the archived XAUUSD cursor at `1794873072838` ms and its persisted tick signature from the 2026-11-16 RUNNING capture.

The script independently queries the cursor through both a capped `CopyTicks()` sample and an inclusive, short `CopyTicksRange()` window. It prints connection state before/after each call, return and array counts, last error, elapsed microseconds, first/last timestamps, and every returned tick's exact signature using the collector's signature format. It checks whether the expected persisted cursor signature appears in each result.

This Script does not share or modify the EA's in-memory cursor, does not call `SymbolSelect`, does not write files or change the archive, and does not call trading APIs. It prints to the MT5 Experts/Journal log only. **The history queries can still cause MT5 to synchronize/download tick history and can wait up to 45 seconds.** Do not run it during a sensitive collection window; treat it as a diagnostic read, not a recovery action. A 4403 response or a capped sample means the returned sample may be incomplete and must be interpreted alongside both query results.

Static source checks for the independent boundary Script and v1.06 lifecycle can be run from the repository root:

```bash
python3 research/tools/mt5/tests/verify_tick_boundary_diagnostic.py .
python3 research/tools/mt5/tests/verify_tick_stream_lifecycle.py .
```

These are source-contract checks, not a substitute for MetaEditor compilation or a controlled MT5 execution. The diagnostic Script's runtime results must be reviewed manually; it never changes the collector's state.


### Analysis-library scale profiling gate

The passing test suites establish synthetic regression correctness at the tested cases; they do not establish million-record performance. Profile the seven entry points separately using synthetic-only workloads, first at 10k and 100k and then at 1m if measured headroom permits. Use three fresh-process repetitions per case. Report sample count/scenario, function wall time, base/input RSS and peak RSS during analysis. Generate data before the timed call, keep the seven workloads separate and emit results to the terminal only. Do not write benchmark logs or persistent fixtures. Include quote-update density, quality states, verified interval topology, session count and bar anomalies. Check exact-output parity and denominator/provenance invariants before accepting any optimization. Initial code-review candidates are input materialization, repeated exact-distribution sorting, per-interval grouping and per-session full scans; measure before changing code. Do not set an SLO or introduce parallel workers, DuckDB tables or Parquet for this synthetic engineering benchmark.


Run the initial synthetic scale profile. The default stops at 100,000 observations per function; inspect RSS output before opting into 1,000,000. Each repetition runs in a fresh process and writes results to the terminal only:

~~~bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

"$PY" -B research/tools/xauusd_market_data/profile_market_analysis.py \
  --counts 10000 100000 --repeats 3
~~~

After reviewing the first run's RSS numbers, profile one metric at a time at one million observations, for example:

~~~bash
"$PY" -B research/tools/xauusd_market_data/profile_market_analysis.py \
  --counts 1000000 --functions spread_distribution --repeats 3
~~~

Counts above one million require explicit --allow-large. Do not jump to larger counts until the measured peak RSS and available memory have been reviewed. The profiler is synthetic-only and does not read broker data, MT5, the archive, SQLite or DuckDB. Its peak RSS includes the prepared synthetic input; input_rss_kib and peak_increment_kib help distinguish the baseline input footprint from additional process high-water growth. Runtime is measured around the analysis call after input preparation.


### Validate the synthetic profiler before running it

Run its focused tests first:

~~~bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

"$PY" -B -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_profile_market_analysis.py' -v
~~~

The first default profile is 10k and 100k records for each of the seven entry points, three fresh-process repetitions each:

~~~bash
"$PY" -B research/tools/xauusd_market_data/profile_market_analysis.py \
  --counts 10000 100000 --repeats 3
~~~

Do not run the profile until the focused profiler tests pass. Inspect peak RSS and available memory before starting any 1m profile. The operator's initial host execution passed all eight profiler tests and completed the 10k/100k three-repeat synthetic benchmark with stable result digests. The later warning-visible full-suite run exposed unclosed SQLite test-fixture connections and a `VmRSS`/`ru_maxrss` mismatch; the repair is committed at `b0ffda3298ad36441b664c0561fffba62681bd5c`. The repaired tests and benchmark must be rerun before profiler acceptance is claimed.


### Profiler resource and RSS correction — host rerun required

The first operator run passed the eight focused profiler tests and completed the 10k/100k three-repeat synthetic benchmark. A subsequent warning-visible full-suite run identified 22 SQLite test-fixture context managers that committed/rolled back but did not close their connections, plus a mismatch between sampled `VmRSS` and `ru_maxrss`. Both are corrected at `b0ffda3298ad36441b664c0561fffba62681bd5c`. The repair adds explicit connection closing and a regression test for RSS high-water lag; it does not weaken the existing RSS assertion.

Run the affected focused files with ResourceWarnings treated as errors, then the full suite, and repeat the 10k/100k profile. The pre-repair RSS figures are provisional; do not start 1m profiling until the post-fix baseline is reviewed.


### Latest host result and final warning check (2026-11-19)

The post-repair synthetic profile completed at 10k and 100k for all seven analysis functions, with three fresh-process repetitions and stable result digests. At 100k, the largest observed process peak was 163,992 KiB for bar integrity; peak RSS includes prepared input DTOs. Median function times were 0.083766 s tick frequency, 0.180846 s spread, 0.238963 s quote gaps, 1.182953 s volatility, 0.200847 s sessions, 0.324050 s bar integrity and 0.558070 s clock consistency.

The warning-visible full suite passed 381 tests, but -X tracemalloc=25 exposed one further connection leak in test_archive_catalogue.py::ArchiveCatalogueTests.test_interrupted_publication_before_rename. The first connection had been opened inline and was not closed when the injected crash propagated. It is now closed in finally at commit a3c852d7f8a87f34c9b7089593f21aa59990bad8. The 381-test run predates this final fixture correction; do not claim warning-clean acceptance until the focused and full suites below pass without ResourceWarnings.

~~~bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_archive_catalogue.py' -v

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_*.py' -q
~~~

These profiles use deterministic synthetic inputs only. The seven functions still accept materialized DTO collections, and process-level RSS includes those inputs. This does not accept million-record scale, bounded source adapters, HFM LIVE report lineage, production DuckDB integration or an SLO. Do not run a 1m profile until the warning-visible full suite is clean and current host memory headroom has been reviewed.

### Final warning-visible host acceptance (2026-11-19)

The operator reran the repaired test module and the complete research suite after pulling the final fixture fix:

- `test_archive_catalogue.py`: **49/49 passed in 0.371 seconds**.
- Complete `test_*.py` suite: **381/381 passed in 22.747 seconds**.
- Both commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted.

The printed `ERROR run=...` for `broken-live-run/manifest.csv` is deliberate negative-path output from `test_selected_dry_run_manifest_error_returns_nonzero`. It verifies that invalid UTF-8 manifest bytes cause dry-run failure and no archive publication. It does not indicate a unittest failure.

The 10k/100k synthetic benchmark also completed for all seven functions with stable three-repeat digests; its exact measurements are above. This closes the warning-visible unit-test and initial synthetic profile gate only. It does not approve a 1m run until host memory headroom is checked, nor does it accept streaming adapters, source-row lineage, production DuckDB, a descriptive LIVE report or an SLO.


### One-million-slot synthetic bar-integrity result

The first 1m profile was run for `bar_integrity` only, with three sequential fresh-process repetitions. Each run processed 998,002 synthetic bar DTOs against 1,000,000 expected slots. The fixture deliberately includes missing expected slots and duplicate/conflicting/invalid observations; the net 1,998 row-count difference is not the number of missing bars. Median time was 3.496088 s; maximum input RSS 947,588 KiB; maximum process peak RSS 1,320,540 KiB (~1.26 GiB); maximum peak increment 372,968 KiB (~364 MiB). All digests matched (`faa86fc78bc635353aa064e66659077f5a2331b47b326be6d6c568f3a4f1c0d9`).

The pre-run host check showed 7.6 GiB available and 1 MiB swap used. Proceed to the other six functions at 1m sequentially, after another MemAvailable check; do not run them concurrently. This is synthetic profiling only and does not accept all-seven scale, source ingestion throughput or an SLO.


### Completed seven-function one-million-record synthetic profile

All seven functions completed three fresh-process repetitions at 1m; all 21 workers succeeded and each function's three result digests matched. Median times: tick frequency 0.905193 s, spread distribution 1.900715 s, quote gaps 2.484198 s, volatility 11.675421 s, sessions 2.098914 s, bar integrity 3.496088 s, clock consistency 6.964909 s. Maximum peak RSS: 654,412; 774,884; 790,744; 1,006,268; 707,492; 1,320,540; and 630,956 KiB, respectively. Maximum peak increments: 23,360; 143,820; 159,764; 375,204; 76,448; 372,968; and 236,388 KiB. Bar-integrity actual DTO rows were 998,002 against 1m expected slots due to injected anomaly cases. Peak RSS includes prepared DTO inputs. The maximum overall process peak was about 1.26 GiB; all functions were run sequentially. This accepts the pure in-memory API's synthetic 1m profile, not real-source parsing/ingestion, streaming, production integration or an SLO.

 
 
### Volatility and bar-integrity allocation review — host acceptance PASS

Pinned-host focused analysis tests: **24/24 passed**. Full research suite: **382/382 passed in 22.759 seconds** with `-B -W always::ResourceWarning`; no ResourceWarning appeared. The printed malformed-UTF-8 ERROR line is expected output from a negative-path dry-run test.

All seven one-million-record synthetic functions completed three sequential fresh-process repetitions with exact per-function digest parity against the accepted previous baseline. New medians: tick frequency 0.917141 s, spread distribution 1.990663 s, quote gaps 2.609296 s, volatility 11.674689 s, sessions 2.300134 s, bar integrity 2.804172 s, clock consistency 6.330848 s. Volatility peak increment fell from 375,204 to 131,392 KiB (65.0%) with no meaningful runtime improvement. Bar-integrity peak increment fell from 372,968 to 215,080 KiB (42.3%), process peak fell from 1,320,540 to 1,162,604 KiB, and median runtime improved 19.8%. Exact full measurements and digests are recorded in architecture.md §16.8.47 and PRD.md §17.49.

This accepts pure in-memory analysis behavior and the synthetic 1m optimization profile only. Inputs are still materialized. No bounded source-adapter, real archive parser/DuckDB throughput, production worker, LIVE report or SLO is accepted.


### Family-specific bounded source-adapter design — current decision (2026-11-19)

The repository already has a tick-only streaming path: csv_records.py, catalogue_snapshot.py, source_admission.py, tick_fact_storage.py and tick_archive_writer.py. Do not rebuild it. The v1.06 collector's non-tick CSV contracts are poll metrics (25 columns), quote snapshots (20), clock samples (10), completed bars (12), forming bars (13), sessions (8), symbol specs (35), events (15) and ordered manifest history (2 columns). The exporter snapshot is a distinct versioned JSON family.

Design rules: use csv_records.py ordinals for CSV occurrence identity; keep poll/batch/bar/spec keys as domain attributes; keep manifest ordered; keep forming bars separate; preserve missing values and raw clock basis; never infer UTC or coerce NULL to zero. Family-specific adapters must specify exact ordered headers, types, nullability and quality. Complete parseable bad rows may be rejected occurrences only when ordinal identity is unambiguous. Broken quoting, encoding, hash/CRC, wrong identity/header or unsafe source history quarantines the object.

The first new adapters should be poll metrics and events, then quote/clock, bars/forming bars, sessions, symbol specifications and manifest projection. JSON uses parent snapshot object/hash and JSON Pointer/array lineage, separately. Keep one local writer, one transaction, sequential Appenders and an initial 4,096-occurrence cap. No production worker or research.duckdb is approved by this design.

**Separate I/O optimization candidate:** the current catalogue snapshot verifier performs hash/CRC and CSV parsing in two decompression passes before the transactional writer's independent re-verification. A future preflight scanner can hash and parse the same stream once, but must keep the transaction-time recheck. Profile this independently; do not remove EOF/CRC, exact source/prefix checks or TOCTOU protections.

### Formula audit decision

All seven versioned v1 descriptive formulas are retained. Realized volatility v1 is unannualized event-time `sqrt(sum(log(P_i/P_(i-1))^2))), using midquote by default and respecting verified interval boundaries. It is not a fixed-horizon volatility estimate. High-frequency quote noise is a known limitation; a separately versioned fixed-grid midquote estimator and a realized-kernel comparison are future research candidates after HFM LIVE data admission. Clock v1 endpoint drift is similarly only a descriptive estimate; a robust slope requires an explicit quality/outlier policy. Do not modify v1 outputs in place. See PRD.md §17.51 and architecture.md §16.8.49.


### Poll-metrics and collector-events adapters — pinned-host validation PASS (2026-11-19)

The first two auxiliary source adapters are implemented and have passed synthetic software regression:

- Poll metrics: 25 ordered v1.06 columns; empty/error/partial/capped/paused outcomes remain operational evidence, never market ticks.
- Collector events: 15 ordered v1.06 columns; event code is open-ended and empty symbol/detail are preserved.
- Occurrence identity is source epoch plus logical CSV data-record ordinal, with object/hash provenance. Domain values such as poll sequence, event code and timestamp are not deduplication keys.
- Both adapters use separate typed fact and occurrence-quality tables and the existing caller-owned source-admission transaction. The writer does not commit or advance checkpoints.
- The active collector, MT5 terminal, Common Files, raw archive and production research database were not changed.

Pinned-host results (operator-run, not CI):

| Test gate | Result | Time |
|---|---:|---:|
| `test_auxiliary_collector_csv_adapters.py` | 17/17 passed | 0.671 s |
| `test_catalogue_snapshot.py` | 31/31 passed | 0.170 s |
| Complete `test_*.py` suite | 399/399 passed | 22.916 s |

The catalogue and complete-suite commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted. The printed malformed-UTF-8 ERROR line is expected negative-path output from a dry-run test.

This accepts synthetic adapter behavior and regression compatibility only. It does not prove HFM LIVE ingestion, source completeness/cadence, production worker operation, normalized DuckDB operation, a LIVE report or an ingestion/freshness SLO. The subsequent callback-dispatch implementation and its pinned-host acceptance are documented below.

### Explicit source-family writer dispatch — pinned-host validation PASS (2026-11-19)

`source_family_dispatch.py` resolves exactly three existing writers by exact namespace: ticks, poll metrics and collector events. Unknown namespaces fail closed. Its `write_source_family_facts(db, context)` callback is passed into `source_admission.apply_snapshot()` or `reconcile_quarantine()`; it does not open a transaction, commit, update checkpoints, create a connection or start a worker. `initialize_source_family_storage(db)` creates admission state before the three fact/quality table families.

Six tests in `tests/test_source_family_dispatch.py` cover writer mapping, unknown namespace, repeated schema initialization, real poll/events baseline+append admission, ordinal/fact/checkpoint persistence and complete rollback after a gzip CRC failure following a 4,096-row Appender flush.

Run on the pinned research host:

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

Pinned-host operator validation passed on 2026-11-19: the focused module passed **6/6 in 0.848 seconds** and the complete warning-visible research suite passed **405/405 in 23.275 seconds**. Both runs used `-B -W always::ResourceWarning` and emitted no ResourceWarning. The printed malformed-UTF-8 `ERROR run=...broken-live-run` diagnostic is expected negative-path output from the dry-run failure test; the suite completed `OK`. This is synthetic software regression evidence, not CI. It does not prove HFM LIVE ingestion, normalized production-store operation, a production worker, report availability or throughput.


### Quote-snapshot design decision (2026-11-19)

The next adapter targets only the v1.06 `quote_snapshots.csv` family (20 exact ordered columns; namespace `hfm-mt5-quote-snapshots-v1`). Each source row must identify `XAUUSD`. The CSV does not repeat `run_id`; the verified source key and catalogue run record must still establish LIVE / HFMarketsKE-Live2 identity. Do not change the current tick, poll or event in-row run-id requirements.

Occurrence identity remains source-path epoch plus logical CSV data-record ordinal and source object/hash. Preserve repeated poll observations. Parse price/volume fields with exact Decimal semantics. For the collector's exact `status=missing` sentinel, unavailable tick attributes must become SQL NULL, not zero-valued prices. Keep `future_tick` as a degraded source observation. Preserve the four raw naive clocks and never infer UTC.

Clock samples are not part of this next slice. Their rows contain neither symbol nor run_id, so they cannot safely inherit XAUUSD scope until ordered manifest history verifies the run's exact `configured_symbols`. Implement/validate that manifest dependency before registering the clock family.

The implementation and pinned-host verification gate are recorded in the following subsection. Passing synthetic tests only accepts software behavior; it does not prove live ingestion or authorize a production database/worker/report/SLO.


### Quote-snapshot adapter — pinned-host validation PASS (2026-11-19)

Implementation commit: `8015aed75ebe8f76bf63361fbda4beac8cbf06a4`.

The quote source contract, path-bound run-id support, typed fact/quality tables, bounded writer wrapper, dispatcher route and regression module are now present. The normalized quote row has exactly the source's 20 fields; the verified source epoch carries the full run/path identity. The earlier 405-test result is from before this implementation and does not validate it.

After pulling the branch, run:

```bash
export PYTHONDONTWRITEBYTECODE=1
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_quote_snapshot_adapter.py' -v &&
"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_source_family_dispatch.py' -v &&
"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s research/tools/xauusd_market_data/tests \
  -p 'test_*.py' -q
```

Operator-run pinned-host results after pulling corrected branch HEAD `4d7c1513789746cb79807a935571305a820285e3`: quote adapter **14/14 passed in 1.348 s**, dispatcher **6/6 passed in 0.700 s**, and the complete warning-visible research suite **419/419 passed in 23.003 s**. The commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 `ERROR run=.../broken-live-run` diagnostic is expected negative-path output. The first attempt before the dispatcher namespace-import fix failed at import and executed no quote tests. The corrected run is the accepted result. This validates synthetic software behavior only, not HFM LIVE ingestion, production worker/database, report availability or an SLO. No collector, terminal, Common Files, raw archive or production research database was modified.


### Ordered collector-manifest history adapter — pinned-host validation PASS (2026-11-19)

The v1.06 manifest adapter is implemented in `manifest_history_storage.py` and registered as the fifth exact source family. It uses namespace `hfm-mt5-manifest-history-v1`, the exact `field,value` header, and the root-level path `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<source_run_id>/manifest.csv`; both the path folder and manifest `run_id` occurrence must match the source key. There is no row-level symbol or run_id column.

Ordered field/value facts and occurrence quality are persisted by source epoch and logical ordinal. A separate scope projection proves collector/version, LIVE server/run identity, exactly `configured_symbols=XAUUSD`, and a valid lifecycle reaching RUNNING. Repeated `run_status` and numbered tick-stream transitions are preserved; duplicate singleton fields, invalid lifecycle/transition history, unconfigured symbol states and structural row failures cannot authorize scope. Unknown future keys and malformed-but-readable optional values remain DEGRADED raw evidence.

The clock-scope helper requires exactly one matching manifest path, ACTIVE source-path control, no quarantine, and projection/checkpoint equality for epoch, object ID, SHA-256 and logical record count. This is only a prerequisite helper: `clock_samples.csv` is not registered or ingested.

**Pinned-host validation PASS:** 24/24 manifest tests (1.666 s), five-family dispatcher 6/6 (0.713 s), complete warning-visible research suite 443/443 (23.809 s), on branch HEAD `d0c8e2e0fa69a02dbc096bb7ebeaaa693e4393e4`. Commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 `ERROR` / one-error dry-run summary is expected negative-path fixture output; the final unittest result was `OK`. This accepts synthetic software behavior only. No HFM LIVE clock/quote ingestion, production worker/database, report or SLO is claimed.


Next bounded slice: implement `clock_samples.csv` only after this accepted manifest scope proof. The clock writer must invoke `has_verified_xauusd_manifest_scope()` inside the source-admission callback transaction before writing any facts. Keep raw server/GMT/local clocks unchanged and do not convert naive collector time to UTC. A test pass will still not establish live clock ingestion or production operation.


### Clock-sample adapter implementation staged; host validation pending (2026-11-19)

The next bounded source is the exact v1.06 ten-column clock_samples.csv written by WriteClockSample. It has no row-level run_id or symbol. The writer must call the accepted manifest scope lookup inside the same apply_snapshot() transaction and persist an immutable per-clock-epoch binding to the manifest source epoch and retain the initial manifest object/SHA/count as provenance. Appends revalidate the current manifest projection against its current checkpoint and require the same bound epoch. Hash/count changes caused by ordinary manifest appends within that epoch are allowed; a reconciled/new epoch or lost/quarantined scope blocks the write.

Preserve four raw naive timestamps, verify the collector's exact server-minus-GMT and server-minus-last-quote arithmetic, preserve the 5,000 ms clock-quality classification, and retain terminal booleans as observations. In this OnTimer path, TimeCurrent() can reflect the last quote from any Market Watch instrument, not necessarily XAUUSD; do not interpret this as an XAUUSD quote timestamp. Do not convert to UTC/Nairobi, deduplicate by poll_sequence, or treat terminal_trade_allowed as permission. Strictly increasing persisted poll_sequence is required, with gaps allowed. The full failure matrix and synthetic gates are in PRD §§17.61–17.62 / architecture §§16.8.60–16.8.61. The clock writer is now registered as family six, with 15 focused synthetic tests committed; pinned-host execution remains pending. The preceding 443/443 suite predates this adapter.


Implementation is committed through code head 842b2732440d33c561f23de450aeef86436d24ce. The clock writer revalidates the manifest's current projection/checkpoint inside the source-admission transaction and binds each clock source epoch to one immutable manifest source epoch. Ordinary manifest appends within that epoch are allowed; a new epoch or lost scope is not. The manifest-epoch FK points to stable source_path_epochs so projection replacement does not block manifest append. Run the 15 focused clock tests, dispatcher tests and full warning-visible suite before acceptance. The suite includes fail-closed tests proving a missing binding cannot be silently recreated during append and a corrupted manifest-path binding cannot authorize another append.


## Completed bars and forming-bar samples: adapter design

The collector writes two different market-data products. They must remain separate in normalized storage.

- `bars_XAUUSD_PERIOD_<TF>_YYYYMMDD.csv` contains completed bars obtained with `CopyRates(..., 1, ...)` after the history series reports synchronized. The v1.06 header has 12 columns. The collector supports M1, M5, M15, H1 and H4, chunks each timeframe by the bar-open server date, writes oldest-first, marks `is_completed=true`, and retains `is_historical_seed`. A full recovery buffer may still leave older history unavailable; the seed flag is not a coverage certificate.
- `forming_bars.csv` contains current unfinished-bar observations obtained with `CopyRates(..., 0, 1, ...)`. Its 13-column rows are emitted only when the bar's OHLC, volume, spread or open-time signature changes. The signature omits sample clocks. This is change-triggered sparse output, not a fixed-cadence poll stream.

Both sources are run-local and carry `symbol` in each row but no row-level `run_id`; source-path folder identity binds the run. Only exact XAUUSD rows are in scope. The completed-bars path's timeframe and date must agree with its row values. Both retain source epoch plus logical CSV ordinal as occurrence identity; never deduplicate bars across runs or treat a forming sample as a completed candle.

Keep all timestamps as raw naive collector/server strings. In forming rows, `TimeCurrent()` may refer to the last quote from any Market Watch instrument; it is not proof of XAUUSD quote freshness. Do not infer sample cadence from missing forming rows.

The adapters are being designed as separate typed fact/quality families on the existing bounded single-writer source-admission path. This design does not change or compile the active MQL5 collector, admit HFM LIVE data, create production `research.duckdb`, or authorize a production worker.


### Bar adapter verification commands

After pulling the implementation branch, run the focused bar-source contract/admission tests and the extended dispatcher tests before the complete suite. These commands print directly to the terminal and create no persistent test log:

```bash
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
TESTS="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116/research/tools/xauusd_market_data/tests"

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_bar_source_adapters.py' -v

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_source_family_dispatch.py' -v

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_*.py' -q
```

**Pinned-host acceptance PASS (2026-11-19):** after pulling correction commit `ae95b9c69bca26cb925329f3b4cc40198fc2de35`, the focused bar module passed **16/16** (1.186 s), the eight-family dispatcher passed **6/6** (0.912 s), and the complete warning-visible suite passed **474/474** (30.472 s). No ResourceWarning appeared; the expected malformed-UTF-8 negative-path diagnostic was printed; exit code was 0. This is operator-run host evidence, not GitHub CI. The tests use temporary synthetic archives and DuckDB databases; they do not read or mutate MT5 Common Files or prove LIVE ingestion.



### Sessions and symbol-specification adapters — design decision (2026-11-19)

The next adapter slice is two separate run-local v1.06 files:

- `sessions.csv`: namespace `hfm-mt5-sessions-v1`; eight columns from `WriteSessions`. Keep `QUOTE` and `TRADE` sessions distinct, and preserve weekday/session-index order. The seconds columns are MQL `datetime` values documented as seconds from midnight with the date ignored. The API example includes an end at `00:00`; preserve its raw integer and separate `HH:MM` display string. Do not rewrite midnight as `86,400` or invent a next-day marker. This is a one-time startup schedule snapshot, not a record of actual quotes/trades. Header-only or sparse rows do not prove the market was closed or that the query was complete.
- `symbols.csv`: namespace `hfm-mt5-symbol-specifications-v1`; exact 35-column header from `WriteSymbolSpecification`. Rows are emitted at `RUN_START` and on changes to a selected subset of contract properties, not on a fixed timer cadence. Preserve all occurrences, raw timestamps, enum strings, decimals and the source fingerprint. The fingerprint is not the hash of the visible row: it includes hidden properties and excludes some visible dynamic values. Validate its 64-hex form but do not recompute it.
- Both files carry symbol but not row-level `run_id`; require exact XAUUSD and the path's run-folder binding. Keep TimeTradeServer, TimeCurrent and symbol-specific MqlTick.time separate. Empty Bid/Ask/quote-time values become NULL only when `has_tick=false`.
- Use distinct typed fact/quality tables and dispatcher routes. Occurrence identity remains source-path epoch plus logical CSV ordinal. Do not deduplicate session slots or fingerprints, infer a UTC/Nairobi offset, infer live market activity from schedules, apply current specifications historically or use `symbols.csv` as a periodic quote feed.

The full failure matrix and synthetic acceptance gates are in PRD §17.66 and architecture §16.8.65. This design does not authorize modifying the collector, admitting LIVE data, creating production `research.duckdb`, starting a production ingestion worker or accepting an SLO.

### Sessions and symbol-specification adapter verification commands

After pulling the adapter implementation, run the focused session/specification tests, then the ten-family dispatcher test, then the complete warning-visible research suite. Output remains in the terminal; no persistent test log is created:

~~~bash
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
TESTS="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116/research/tools/xauusd_market_data/tests"

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_session_symbol_specification_adapters.py' -v

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_source_family_dispatch.py' -v

PYTHONDONTWRITEBYTECODE=1 "$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_*.py' -q
~~~

The focused module covers MQL header parity, direct run/path binding, XAUUSD-only rows, all seven schedule weekdays and both session types, midnight-end preservation, symbol-specification Decimal/enum/fingerprint/nullability behavior, source-occurrence append/no-op, and CRC rollback after an Appender flush. These are synthetic software tests, not LIVE ingestion evidence. **Pinned-host synthetic acceptance PASS (2026-11-19):** after pulling tested branch code head `2c1396f85f97ed4b177af0dab658d897890c6ff7`, the focused module passed **18/18** (1.877 s), the ten-family dispatcher passed **6/6** (0.912 s), and the complete warning-visible research suite passed **492/492** (31.654 s). All commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The expected malformed-UTF-8 negative-path diagnostic was printed; the full suite ended `OK` and the command exited 0. This is operator-run pinned-host evidence, not GitHub CI, and accepts synthetic adapter behavior only. It does not establish HFM LIVE ingestion, schedule completeness, quote freshness, production worker/database/report operation or an SLO. No collector, terminal, Common Files, raw archive or production research database was modified. See PRD §17.68 and architecture §16.8.68.

### JSON snapshot lineage adapter — design decision (2026-11-19)

The next adapter is the independent `xauusd.market-state.v1` JSON publisher archive. The immutable SQLite `snapshot_objects` row provides the parent object ID and SHA-256 of the uncompressed payload; its gzip archive path is digest-named. The exporter publisher deliberately stores `run_id=NULL`. Do not infer collector run identity from the opaque exporter token in `snapshot_id`, add a CSV source epoch or assume one snapshot points to a previous snapshot.

The design adds DuckDB `snapshot_object_facts` and `snapshot_json_occurrences`. Child rows retain the parent object ID/hash, RFC 6901 pointer, containing-array pointer and zero-based array index. It covers completed/forming bars, measurements, quality issues, external-context arrays (including opaque nested event-value arrays), nested input references and provenance/raw-chunk reference arrays. Run existing publisher/schema validation first, then parse the same verified bytes with Decimal for child serialization, because the current publisher semantic quote validator expects Python int/float. Decimal tokens remain exact; the original gzip archive remains authoritative. Parent and children are written in one caller-owned DuckDB transaction.

The exporter and collector are unchanged. Implementation has not started. The full source-identity, archive-verification, transaction, failure and synthetic-test contract is in PRD §17.69 and architecture §16.8.69.

### JSON snapshot lineage adapter — implementation and pinned-host synthetic acceptance

`json_snapshot_storage.py` reads only registered `snapshot_objects` rows through read-only SQLite, validates exact HFM LIVE / XAUUSD / `xauusd.market-state.v1` scope and the null exporter `run_id`, then verifies the content-addressed gzip bytes through EOF/CRC and decompressed SHA-256/size. It runs the existing publisher decoder, schema and semantic checks before a second `Decimal` parse of the same bytes. Every JSON array element and each forming-bar singleton is recorded by parent object ID/hash and RFC 6901 pointer/index. The writer uses caller-owned DuckDB transactions; JSON facts remain outside the CSV source-family dispatcher.

The focused module has **25 synthetic tests**. The writer uses two fully consumed `txid_current()` reads to require one explicit caller-owned DuckDB transaction and refuses autocommit writes. After pulling the implementation, run these terminal-only gates (no persistent test log):

~~~bash
(
set -Eeuo pipefail
trap 'rc=$?; echo; echo "=== EXIT CODE: $rc ==="; read -r -p "Copy output, then press Enter..." _ || true' EXIT

REPO="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
TESTS="$REPO/research/tools/xauusd_market_data/tests"

cd "$REPO"
git fetch origin
git pull --ff-only origin work/xauusd-snapshot-exporter-20261116
git log -1 --oneline
export PYTHONDONTWRITEBYTECODE=1

echo
echo "=== JSON SNAPSHOT LINEAGE TESTS ==="
"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_json_snapshot_storage.py' -v

echo
echo "=== COMPLETE RESEARCH SUITE ==="
"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_*.py' -q

echo
echo "=== BOTH JSON LINEAGE TEST GATES PASSED ==="
)
~~~

The lower-level extractor accepts finite Python floats from already-decoded JSON mappings, serializes them as compact JSON numbers and rejects non-finite floats. The verified production projection still reparses source bytes with `Decimal` for exact numeric preservation. This regression was added after the first pinned-host run returned 23/24 focused tests with one forming-bar serializer error; the shell did not proceed to the full suite.

**Pinned-host synthetic acceptance PASS (2026-11-20):** 25/25 focused JSON lineage tests (5.480 s) and 517/517 complete research tests (36.127 s). Both used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The expected malformed-UTF-8 negative-path diagnostic was printed. Exit code 0. This is not LIVE ingestion or production-worker acceptance. No LIVE snapshots have been normalized, the active exporter/collector and MT5 Common Files are untouched, and no production DuckDB or worker is authorized. See PRD §17.72 and architecture §16.8.72.


### JSON snapshot lineage adapter — finite-float serializer fix (2026-11-20)

The first pinned-host run exposed a direct-extractor fixture mismatch: the forming-bar test passed ordinary Python floats, but the canonical value serializer supported only `Decimal` and integers. The focused module reported 23/24 with one error; because the command used `set -e`, the complete research suite did not run.

The extractor now supports finite float values as JSON `NUMBER` occurrences using compact standard JSON serialization and rejects non-finite floats. The production `build_snapshot_projection()` still uses the existing publisher validation followed by a second parse of the same verified bytes with `Decimal`; exact source decimal preservation is unchanged. A regression test was added, bringing the focused module to **25 tests**. The successful pinned-host rerun is recorded below.


### JSON snapshot lineage adapter — pinned-host synthetic acceptance (2026-11-20)

At tested code head `d530e192c1a0a38f3e729479252f6e2be47fea40`, operator-run pinned-host gates passed: focused JSON lineage module **25/25** (5.480 s), complete warning-visible research suite **517/517** (36.127 s), final exit code **0**. Both commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared. The malformed-UTF-8 ERROR diagnostic is the expected negative-path fixture. This accepts synthetic adapter behavior only, including the direct-extractor finite-float regression and the production Decimal projection path. It is not GitHub CI, LIVE ingestion, production worker/database/report, restore/rebuild or SLO acceptance. No LIVE snapshot or production archive/catalogue/database was modified. A serialized worker and its separate authorization gates remain future work.

**Repeat host verification after documentation-only pull (2026-11-20):** The operator then pulled branch HEAD `e25acbaaa0bbf86f99ad10047dd96c3c6b759c8f` and reran both gates. The implementation and test file blob hashes were unchanged from tested code head `d530e192c1a0a38f3e729479252f6e2be47fea40`. The focused module again passed **25/25** in **5.711 seconds**; the complete research suite again passed **517/517** in **37.276 seconds**. Both commands used `-B -W always::ResourceWarning`; no ResourceWarning appeared, the malformed-UTF-8 diagnostic remained expected negative-path output, both suites ended `OK`, and exit code was **0**. This is a repeat of the same code-level synthetic acceptance after a docs-only update, not a new code change or LIVE/production validation.



## M11.1 serialized normalized-ingestion worker — design audit only (2026-11-20)

No integrated normalized worker exists yet. The current `ingest.py` is the raw archive producer and writes SQLite; it is not a normalized loader. The current test-only subprocess helpers call existing admission/writer primitives using fixture snapshots; they are not a production inventory/dispatch process.

The accepted worker boundary is a finite one-shot process with one Linux process lock, one read-write DuckDB connection, one source object at a time, and one transaction per object. CSV uses the read-only catalogue snapshot API, then `source_admission.apply_snapshot()` which owns the complete CSV facts/quality/admission/checkpoint transaction and invokes the explicit ten-family dispatcher. JSON remains separate: build one verified projection, then let the worker own one transaction around `write_snapshot_projection()`. Existing checkpoints and immutable JSON parent rows are durable progress; no Redis/Kafka, parallel writers, second checkpoint manager or queue is justified.

Before worker implementation, close these audited gaps:
- Add bounded read-only candidate inventory over SQLite `runs` + `source_path_heads`; the current path snapshot API takes one caller-supplied key.
- Add keyset-paged JSON catalogue selection; the current reader materializes up to 500,000 rows.
- Add a public consistent source control/checkpoint reader; current helpers are private to `source_admission.py`.
- Generalize catalogue-integrity quarantine beyond the current tick-only `apply_catalogue_failure()`, and do not quarantine transient I/O failures.
- Add versioned schema preflight and a separate setup path covering all ten CSV families plus JSON tables. The worker must refuse missing DB/schema and must never silently create a database.
- Enforce manifest-before-clock ordering and the current VERIFIED_XAUUSD manifest requirement.

The worker must not read MT5 Common Files, invoke raw `ingest.py`, write SQLite, auto-reconcile quarantined paths, repair archive objects, combine multiple source objects in one transaction, or report success after candidate failures. It is a one-shot operator-invoked CLI first; external scheduling is a later decision.

**M11.1 is design-only.** Full audit, transaction/crash matrix and challenge are recorded in PRD §17.73 and architecture §16.8.73. The next implementation slice is the bounded inventory/state/failure/schema prerequisites on disposable fixtures, not the worker loop and not LIVE ingestion.


## M11.2 serialized-ingestion prerequisites — pinned-host synthetic validation accepted (2026-11-20)

The prerequisite APIs are now implemented before the worker loop:

- catalogue_snapshot.read_source_path_inventory_page() returns a read-only, keyset-paged CSV inventory, maximum 512 candidates, exact HFM LIVE / HFMarketsKE-Live2 / XAUUSD source-family validation. Within a run, manifest.csv sorts before clock_samples.csv, including across page boundaries. Unknown paths inside eligible runs fail closed.
- json_snapshot_storage.read_catalogued_snapshot_page() returns read-only JSON catalogue pages, maximum 256 candidates, deterministic (snapshot_id, snapshot_object_id) cursor and duplicate snapshot_id detection across page boundaries. The worker must not use the legacy read_catalogued_snapshot_rows() bulk reader.
- source_admission.read_source_path_state() exposes UNSEEN, ACTIVE and QUARANTINED with epoch/checkpoint/event consistency checks. catalogue_snapshot.apply_catalogue_integrity_failure() accepts only a typed CatalogueIntegrityError, so transient unavailability/I/O errors cannot be quarantined through the worker-facing API.
- normalized_store_schema.initialize_normalized_store() explicitly initializes a pristine database with all ten CSV families and JSON parent/child tables in one transaction. preflight_normalized_store() validates the schema marker, required tables and structural table/column fingerprint without mutation. require_existing_database_file() rejects missing, empty, symlink and non-regular paths. The worker must preflight and must never auto-initialize.

CSV and JSON transaction ownership is unchanged. The CSV path transaction remains inside apply_snapshot(). The worker will own a JSON transaction around one write_snapshot_projection() call.

The new test_m11_prerequisites.py has 14 synthetic tests; the JSON storage test module adds three keyset-page regressions. Pinned-host operator validation at code head `f03ea2d` passed M11 prerequisites 14/14 (0.718 s), JSON storage 28/28 (6.707 s), and the complete research suite 534/534 (44.161 s). Commands used `-B -W always::ResourceWarning`; no ResourceWarning was emitted. Expected malformed-UTF-8 and dry-run negative-path fixture diagnostics appeared in the full run, which ended `OK`. The focused counts are subsets of the complete count.

The duplicate-snapshot boundary fixture directly inserts a second valid-shaped row in its disposable SQLite catalogue to model corruption. The supported `archive_published_snapshot()` writer still refuses same-ID/different-hash publication; its conflict rule is unchanged.

This is synthetic software acceptance for the M11.2 prerequisite APIs, not CI or LIVE/production ingestion.

### M11.2 pinned-host verification commands

~~~bash
(
set -Eeuo pipefail
trap 'rc=$?; printf "\n=== COMMAND EXIT CODE: %s ===\n" "$rc"; read -r -p "Copy output, then press Enter..." _ || true' EXIT

REPO="$HOME/Projects/trading/jolla-trading-system-snapshot-exporter-20261116"
PY="$HOME/.venvs/jolla-xauusd-research/bin/python"
TESTS="$REPO/research/tools/xauusd_market_data/tests"

cd "$REPO"
export PYTHONDONTWRITEBYTECODE=1

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_m11_prerequisites.py' -v

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_json_snapshot_storage.py' -v

"$PY" -B -W always::ResourceWarning -m unittest discover \
  -s "$TESTS" -p 'test_*.py' -q
)
~~~

Terminal output only. No persistent test log. Synthetic software tests only. No worker loop, LIVE ingestion, production normalized database, MT5/Common Files access, process-kill worker acceptance, rebuild equivalence or SLO is included in M11.2.


## M11.3 one-shot normalized-ingestion worker — implementation staged (2026-11-20)

Schema-v2 and typed JSON read-failure prerequisites are pinned-host accepted at branch head `95bbf158db37800e071c6839d91e395f613a0454`: DuckDB 2.0.0, M11 **15/15**, JSON **32/32**, complete suite **539/539**, no ResourceWarning. Fingerprint: `094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`.

Worker module and 14 worker-specific tests are committed at `0181d129475cdc13c866827a3a08aac85c4a2d87`; pinned-host worker validation is pending. Coverage includes real tick CSV baseline/replay, JSON insert/replay, explicit CLI/missing DB/schema-v1 refusal, manifest-gate page/run boundaries and SIGKILL before/after CSV and JSON COMMIT with restart checks.

**Known gaps:** worker-specific subprocess tests currently drive only the tick route end-to-end. The ten-family dispatcher has separate route tests, but worker integration for the other nine CSV families, worker-level DEFER/quarantine/page-error and exit-precedence coverage remain pending. Do not treat worker implementation as accepted until the gaps are covered and focused plus full-suite pinned-host runs pass.

The implementation plan and self-challenge are in PRD §§17.75–17.76 and architecture §§16.8.75–16.8.76. No LIVE ingestion, production DB, Common Files access, scheduling, reporting or trading is authorized. Independent rebuild equivalence, restore/reopen and resource profiling remain later gates.



### M11.3 expanded worker tests — pinned-host synthetic acceptance PASS (2026-11-20)

The worker module contains **26 tests**. The test-only partial-tail fixture correction is commit `0eeeaf97deaa556511b9f1583032f38129a0a020`: catalogue/chunk observed-row count is 2 while the archive contains one complete row plus one incomplete tail; the fact count remains 1. The correction preserves the canonical verifier, worker and admission code.

Operator-run pinned-host results at branch HEAD `682f03e4243b32c0e2f257f4eba051074e5955fa`, DuckDB 2.0.0:

- Isolated real partial-tail DEFER regression: **1/1** (0.370 s).
- Expanded worker module: **26/26** (14.633 s).
- Ten-family source dispatcher: **6/6** (1.154 s).
- Complete warning-visible research suite: **565/565** (64.599 s).

All used `-B -W always::ResourceWarning`; no ResourceWarning appeared and the full suite ended `OK`. The expected malformed-UTF-8 and worker failure messages were negative-path diagnostics. Focused worker and dispatcher tests are included in the complete-suite count. The first run had 25/26 because of the fixture metadata mismatch; after the test-only repair, all gates passed. This is synthetic software evidence, not CI or LIVE/production ingestion. All test inputs were disposable fixtures; no LIVE catalogue/archive or production research database was used.

**Next acceptance gates:** independent clean-room rebuild equivalence across facts, occurrences/quality, provenance, manifest scope, JSON parent/child lineage and durable state; fresh-file restore/reopen; bounded resource/runtime profiling; then a separate cadence-derived confirmatory SLO and LIVE-ingestion authorization review. No LIVE ingestion, production DB, Common Files access, scheduling, reporting or trading is authorized.

### M11.4 combined-store recovery/equivalence — harness staged, host validation pending

The current `profile_tick_archive_writer.py` remains tick-only. Do not generalize its previous results. The new test-only module `tests/test_normalized_store_recovery.py` now stages a complete schema-v2 synthetic recovery proof: ten CSV families and rich JSON in an immutable source fixture; two same-millisecond/same-price tick occurrences with distinct ordinals; two poll/quote sequences including a missing-quote row with NULL fact fields; Decimal and high-precision JSON values; worker DB1, export/import DB2, fresh-source worker rebuild DB3; exact DB1→DB2 and canonical DB1/DB2→DB3 comparisons across 29 tables; schema/constraint checks; negative data/provenance/quality/JSON drift probes; malformed export and NOT NULL drift rejection; child-process writer/read-only/writer hash handoff; replay NOOP against all stores; source-hash verification and cleanup.

**No M11.4 test has been run on the pinned host yet.** Run the focused recovery module and complete warning-visible research suite with DuckDB 2.0.0. All inputs are synthetic and disposable; do not use real LIVE catalogue/archive paths or production DB. The clean rebuild uses the same worker and proves source reproducibility, not independent parser correctness. The harness emits only terminal resource/timing diagnostics; cadence SLO remains unassigned until separate exact-scope real arrival data and a confirmatory profile. Full identity matrix/challenge: PRD §17.79 and architecture §16.8.79. No LIVE ingestion, production DB, scheduling, reporting or trading is authorized.

### M11.4 first pinned-host attempt — schema fingerprint failure (2026-11-20)

The first focused host run confirmed branch HEAD `78c5c88fe85e236887775ef86e76bbed6c42e686` and DuckDB `2.0.0`. DB1 built and passed complete-store preflight; export and import into fresh DB2 returned successfully. DB2 then failed live schema fingerprint preflight in `_assert_complete_store()`. The test ended ERROR before row comparison, clean-source rebuild, drift probes, process handoff, replay or profiling. The complete suite did not run because the command used `set -e`.

This does not show row loss; it also does not prove the difference is harmless metadata. M11.4 is **not passed**. Commit `be577e55a9a04b4d94ad8d2938a923af37d0bcfa` adds a field-level raw column/constraint diff between DB1 and DB2 at the restore boundary. It reports both fingerprints and per-table added/removed constraint metadata before cleanup. This is diagnostic-only and has not yet been exercised on the pinned host. Preserve fail-closed semantic constraint checks; do not update the expected fingerprint or mark acceptance until the exact difference is understood.


### M11.4 restore fingerprint correction — design recorded (2026-11-20)

The operator's DuckDB 2.0.0 diagnostic at branch head `9a898c3e10f6241f30856c61336b58d89de50c46` shows zero column differences but widespread raw constraint metadata differences after export/import. DuckDB defines `constraint_index` as the positional location of a constraint in a table definition. It is therefore excluded from semantic identity, not from the raw diagnostic.

The corrective implementation will construct an in-memory reference schema from the checked-in ten-family and JSON DDL, verify that this pristine schema still hashes to the existing pinned schema-v2 fingerprint, compare live columns/nullability exactly, and compare constraints as a multiset excluding only `constraint_index`. Type, SQL text, CHECK expression, affected column indexes/names, constraint name, referenced table/columns and deferred status remain required. The test comparator will use the same semantic representation. Direct positive/negative tests will distinguish a position-only change from actual constraint drift; the existing removal of `tick_facts.bid NOT NULL` must continue to fail closed.

No fingerprint, marker or schema-version change is planned. No automatic repair or production migration is allowed. The fix is not accepted until the full focused M11.4 recovery test and complete warning-visible research suite pass on the pinned DuckDB 2.0.0 host.


### M11.4 semantic schema correction — code committed, host validation pending (2026-11-20)

Code commit `cc13ae047b0803140122d4cf3cc95a80014721fb` plus diagnostic follow-up `aea3645dd421e5c4ed61e5244477833f4eedca0f`.

The validator now builds a cached in-memory reference schema from the checked-in ten-family and JSON DDL. Its raw DDL fingerprint must equal the existing pinned schema-v2 hash. Live columns remain exact. Constraint comparison excludes only positional `constraint_index`, retaining every other available semantic field. The restore comparator follows the same contract; failure diagnostics now distinguish raw catalog-order changes from semantic differences. Unit coverage proves that changing any non-positional field remains detectable and duplicate constraints remain significant.

The existing schema version, marker value and pinned fingerprint are unchanged. No migration, auto-repair or production operation was added.

**Host validation is pending.** The focused recovery module and complete warning-visible research suite must both pass under DuckDB 2.0.0 before M11.4 is accepted.


### M11.4 pinned-host synthetic recovery acceptance — PASS (2026-11-20)

The operator pulled branch HEAD `0e7deedf862d77033d47bce76e5030d740bd7cae` and verified DuckDB 2.0.0. Pinned-host output:

- `test_m11_prerequisites.py`: **16/16**.
- `test_normalized_store_recovery.py`: **1/1**, `M11_4_SYNTHETIC_FULL_STORE_RECOVERY_EQUIVALENCE_PASS`.
- Complete warning-visible research suite: **567/567** in 79.112 seconds, `OK`.
- No ResourceWarning appeared.

The recovery assertion path passed exact DB1→DB2 comparison for all 29 tables / 464 rows, plus canonical DB1→DB3 and DB2→DB3 comparisons for all 29 tables / 464 rows. It passed writer→reader→writer handoff for source/imported/rebuilt databases, ten CSV NOOP + one JSON NOOP on each, four deliberate fact/provenance/quality/JSON-child drift probes, damaged-export rejection and semantic schema-constraint drift rejection. Source catalogue/archive hashes were unchanged and the temporary scratch tree was cleaned. Schema version remains 2; the pinned v2 fingerprint was not rewritten.

This is synthetic software acceptance only. The clean rebuild uses the same worker/adapter implementation as the source build, so it proves reproducibility from immutable source inputs, not independent parser correctness. No market observations were used. Do not derive cadence/freshness SLOs from these synthetic measurements. No LIVE ingestion, production database, Common Files access, scheduler, reporting or trading authorization follows.

## Nine-run raw archival milestone (2026-12-10)

The prior six-run example is historical and superseded for this milestone.
The only admitted IDs are:

```text
20261116_125446_93500228
20261116_125554_93567973
20261118_215514_99190
20261118_215906_331088
20261119_114955_50180016
20261119_184903_179736
20261127_203034_38833531
20261207_222820_108564573
20261210_195054_10760995
```

The one-shot archival run selected these IDs with repeated `--run-id`
arguments. Preflight found 1,142 stable CSVs totaling 566,370,934 bytes,
with no deferred files or conflicts. It published 883 NEW objects and
skipped 259 paths; exit code 1 represented 64 quality findings. Post-audit
verified 1,154 source objects and 10 snapshot objects, with 1,138 UNCHANGED,
4 verified APPEND_ONLY, zero integrity failures and zero true orphans.
Five December 10 paths changed while the collector continued writing.
RUNNING remains RUNNING_PARTIAL; raw archival is not analytical eligibility.

Python 3.14.4, SQLite 3.46.1, DuckDB 2.0.0 and jsonschema 4.26.0 were used.
`py_compile` exited 0; focused tests passed 39/39, 10/10 and 7/7; the
complete warning-visible suite passed 589/589 in 73.917 seconds, exit 0,
without ResourceWarning. SQLite integrity and foreign-key checks passed.
No `research.duckdb` or normalized facts were created.

## Current archive delta and normalized-worker gate — 2026-12-11

The nine approved runs were preserved. The supported dry-run reported 1,140
stable and 2 unstable CSV files with zero errors. Two supported replays each
added three immutable objects; no raw object was rewritten or deleted.
Final verification measured 1,160 source objects, 10 snapshot objects, 1,138
UNCHANGED relationships, zero archive integrity failures, zero missing objects
and zero true orphans. SQLite integrity was `ok`, foreign-key check was empty,
and free space was approximately 3.8 GiB.

Current APPEND_ONLY candidates, all in run `20261210_195054_10760995`, are:
M1 bars (`42f1dd8b...`), `clock_samples.csv` (`7548a954...`),
`forming_bars.csv` (`f12be098...`) and `quote_snapshots.csv`
(`6bbe4b21...`). Forming bars and quotes changed during a bounded five-second
observation; their previous revisions remain immutable. RUNNING remains
RUNNING_PARTIAL.

The normalized worker reads only immutable archive objects and the SQLite
catalogue. It dispatches all ten CSV families and JSON. Exact-prefix admission
and suffix-only `(source_epoch_id, data_record_ordinal)` writes prevent
cumulative CSV replay duplication; occurrence-quality rows retain malformed
and degraded evidence. Focused tests passed 39/39, 10/10 and 26/26; the
complete suite passed 589/589 without ResourceWarning; `py_compile` passed.

No production `research.duckdb` exists. The docs specify the logical name but
not a canonical filesystem path. The worker requires an existing schema-v2
file and has no initialization or dry-run CLI, so real normalized ingestion
was not attempted. Next: explicitly authorize the path, initialize schema v2,
recheck disk, and run worker acceptance.

### Canonical normalized-store preflight (2026-12-11)

The only production target is `$HOME/jolla-market-research/research.duckdb`;
it was absent and was not created. Read-only measurements were 1,160 CSV
source objects, 10 JSON snapshots, 567,130,369 uncompressed CSV bytes,
43,874,661 compressed CSV bytes, and 2,938,549 CSV logical records. SQLite
integrity and foreign-key checks passed, as did streamed hash/size/EOF/CRC
verification of every catalogue-referenced gzip object.

The two previously unstable paths were
`20261210_195054_10760995/forming_bars.csv` and
`20261210_195054_10760995/quote_snapshots.csv`. Only immutable archive
revisions were inspected. The capacity gate stopped before initialization:
3.8 GiB remained on ext4, and the existing 22.8 MiB/464-row synthetic profile
cannot defensibly project the real workload plus temporary/spill space and
the required 1 GiB reserve. No real ingestion, acceptance, replay, database,
raw archive, or catalogue mutation occurred.

### Canonical normalized database initialized (2026-12-11)

The canonical path is `/mnt/storage/AI/jolla-market-research/research.duckdb`.
Its parent is on `/mnt/storage` (`/dev/nvme0n1p6`, `ntfs3`). The target was
absent before the operation. A disposable pinned-DuckDB 2.0.0 storage test
passed commit/reopen, update/delete, CHECKPOINT, second-writer rejection and
cleanup in 1.222 seconds; free space remained above 42.5 GB throughout.

The existing `initialize_normalized_store()` initializer created the
798,720-byte file. Repository preflight verified schema version 2, fingerprint
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`, all 29
required tables and constraints, zero normalized rows, and close/reopen plus
CHECKPOINT/post-checkpoint reopen. The complete `test_m11_prerequisites.py`
module passed 16/16
and `py_compile` passed for the schema and worker modules. Remaining free
space is 42,508,812,288 bytes.

This operation did not run normalized ingestion, archive ingestion, analysis,
reporting, benchmarking, workers, schedulers or model training. Worker
acceptance/replay and downstream analytical gates remain open.

### M11.5 exact-object normalized-worker selection (2026-12-11)

The normalized worker now requires one explicit execution mode:

* `--selection-manifest PATH` selects exact immutable CSV source heads and/or
  JSON snapshot objects.
* `--full-catalogue` is the only complete-catalogue mode.
* `--plan-only` is valid only with `--selection-manifest`; it resolves the same
  catalogue identity, archive verification and source-admission decisions using
  a read-only DuckDB connection and performs no DuckDB writes.

The required manifest is JSON version `1`:

```json
{
  "manifest_version": 1,
  "scope": {"account_mode": "LIVE", "server": "HFMarketsKE-Live2", "symbol": "XAUUSD"},
  "csv": [{
    "object_id": "<64 lowercase hex>",
    "source_namespace": "<allow-listed family>",
    "run_id": "LIVE|HFMarketsKE-Live2|<source-run>",
    "relative_path": "<catalogue-relative POSIX path>",
    "sha256": "<64 lowercase hex>",
    "original_size": 123,
    "archive_path": "runs/...",
    "observation_id": 1,
    "observation_count": 1,
    "relationship": "FIRST_SEEN"
  }],
  "json": [{
    "object_id": "<64 lowercase hex>",
    "snapshot_id": "<catalogued snapshot ID>",
    "run_id": null,
    "account_mode": "real",
    "server": "HFMarketsKE-Live2",
    "sha256": "<64 lowercase hex>",
    "original_size": 123,
    "archive_path": "snapshots/real/HFMarketsKE-Live2/...",
    "schema_version": "xauusd.market-state.v1"
  }]
}
```

The selector rejects empty, malformed, duplicate, unknown, stale or
metadata-substituted entries; non-STOPPED CSV runs; non-current heads;
ineligible/degraded/quarantined sources; incomplete or unsafe APPEND_ONLY
history; and any archive hash/size/EOF/CRC failure. Invalid or partially
resolved manifests fail before execution and never fall back to a global
sweep. Existing CSV cumulative-prefix/suffix-only admission, per-object CSV
transactions, JSON parent/child transactions, replay NOOP behavior and
quarantine rules are unchanged. The selector does not initialize or migrate
DuckDB, repair the archive, write SQLite, reconcile quarantine, or bypass
source-family admission.

The versioned schema has 28 normalized data/state tables in `REQUIRED_TABLES`
plus the physical `normalized_store_schema` marker table, for 29 physical
tables. This marker is the additional table; the schema fingerprint remains
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`.

### M11.5 real selection audit and plan-only gate (2026-12-11)

The canonical production database is
`/mnt/storage/AI/jolla-market-research/research.duckdb`. The read-only
catalogue remains `/home/jolla/jolla-market-research/archive/index.sqlite3`
with archive root `/home/jolla/jolla-market-research/archive`.

All four effective STOPPED runs were compared. The leading candidate
`20261207_222820_108564573` is STOPPED with exact LIVE /
HFMarketsKE-Live2 / XAUUSD identity, 125 current heads, all current
catalogued objects `valid`, and no run-level quality findings. Its 125
heads were independently checked against the immutable archive; four
current heads passed the current source-path contract and full streamed
hash/size/EOF/CRC plus CSV validation:

* ticks: `0ac1fca0133b2bbaaad1e2cad0b3ddccd0def2341385e4d64c81151906911939`,
  `ticks_XAUUSD_20261207_21.csv`;
* poll metrics: `33dd0efbc6171b5e6afd1998cc3ddecae7bcf9396e08fc62b44811922adbbe4a`,
  `tick_poll_metrics.csv`;
* events: `2352dde1ceccb91289c93e087a48e59d45495d6993b81a672c390c6f8feae234`,
  `events.csv`;
* quote snapshots: `1ea51acaf7934b7982df1c914c9f632a501ba29c85b6be9b969c6024ea19df49`,
  `quote_snapshots.csv`.

The remaining six CSV families are present in the catalogue, but their
catalogued relative paths are bare filenames. The current admission contract
requires the full `JollaResearch/HFM/LIVE/HFMarketsKE-Live2/<run>/...` path
for manifest, clock, completed-bar, forming-bar, sessions and symbol
specification families. They were therefore rejected fail-closed; no path
was rewritten and no admission rule was relaxed. The other STOPPED runs have
the same path-contract limitation (and one has quality findings).

All ten JSON snapshots independently passed object identity, catalogue
identity, archive path, gzip integrity, decoded JSON/schema and lineage
validation, but all ten have `data_quality_status=degraded`; none is eligible
for normalized ingestion. JSON real-data ingestion is explicitly deferred.

The candidate manifest is preserved outside the archive, catalogue and
DuckDB at `/tmp/opencode/real_selection_manifest_20261211.json`, schema
version 1, with four CSV entries and no JSON entries. Immediate
revalidation preceded its creation. The actual worker command was:

```text
PYTHONPATH=research/tools/xauusd_market_data uv run --with duckdb==2.0.0 --with jsonschema python3 research/tools/xauusd_market_data/normalized_ingestion_worker.py --catalogue /home/jolla/jolla-market-research/archive/index.sqlite3 --archive-root /home/jolla/jolla-market-research/archive --database /mnt/storage/AI/jolla-market-research/research.duckdb --selection-manifest /tmp/opencode/real_selection_manifest_20261211.json --plan-only
```

Plan-only completed successfully: schema version 2, selected CSV count 4,
selected JSON count 0, rejected selected objects 0, integrity/retryable/
fatal failures 0, and exit status 0. The worker used a read-only DuckDB
connection; syscall tracing showed the production database opened with
`O_RDONLY` only. Before/after SHA-256, size and timestamps were unchanged
for the production DuckDB, SQLite catalogue and all four selected archive
objects. No ingestion, checkpoint, analysis, reporting or benchmark ran.

### First real normalized-ingestion attempt (2026-12-11; blocked)

The authorized first real write was attempted exactly once on the canonical
database `/mnt/storage/AI/jolla-market-research/research.duckdb` for run
`LIVE|HFMarketsKE-Live2|20261207_222820_108564573`, using the durable manifest
`/mnt/storage/AI/jolla-market-research/selections/first-real-ingestion-20261211.json`
(SHA-256
`d9feb21cee4cfb863ea4199ce23cfc360240a6362bd5eff8d34d4a6450ee07de`).
The four authorized source object IDs were:

* ticks:
  `0ac1fca0133b2bbaaad1e2cad0b3ddccd0def2341385e4d64c81151906911939`
* tick_poll_metrics:
  `33dd0efbc6171b5e6afd1998cc3ddecae7bcf9396e08fc62b44811922adbbe4a`
* events:
  `2352dde1ceccb91289c93e087a48e59d45495d6993b81a672c390c6f8feae234`
* quote_snapshots:
  `1ea51acaf7934b7982df1c914c9f632a501ba29c85b6be9b969c6024ea19df49`

The worker returned exit code 1 before processing any selected candidate:
`CATALOGUE_INTEGRITY` for the unselected path
`bars_XAUUSD_PERIOD_H1_20261015.csv`, which does not resolve to exactly one
allow-listed XAUUSD CSV family. Records inserted by family: none. Quality,
checkpoint, admission, fact and lineage rows inserted: none. The canonical
database remains schema version 2 with fingerprint
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`; all
normalized tables remain empty and the database matches the pre-write backup
byte-for-byte. Replay was not run because the first execution failed.

The pre-write backup is
`/mnt/storage/AI/jolla-market-research/backups/research.pre-first-ingestion-20261211.duckdb`
(SHA-256
`dc9a080dfab1c5075fe496dbdfddd6e1a81389f32e5c4bb485b4b40c497a29e7`;
798,720 bytes). Execution logs are under
`/mnt/storage/AI/jolla-market-research/logs/` with base
`first-real-ingestion-20261211-20261210T215411Z`. The database was 798,720 bytes after
verification, with 42,507,997,184 bytes free and no WAL sidecar. The
catalogue and raw archive were read-only inputs and remain unchanged; the
four selected archive objects revalidated with matching decoded hashes and
sizes. This is real-data execution evidence, not synthetic acceptance.

### First real normalized-ingestion acceptance (2026-12-11; completed)

The minimal worker fix isolates selection-manifest runs from unrelated
catalogue inventory paths: the manifest's four resolved CSV objects are
validated and processed directly, while the existing global inventory sweep
is retained for explicit `--full-catalogue` runs. The regression test covers
the unrelated `bars_XAUUSD_PERIOD_H1_20261015.csv` failure; malformed
selection objects remain rejected. Focused selection, worker, admission,
CSV-record and JSON-replay tests passed.

The durable manifest selected exactly four real objects and zero JSON objects:
ticks
`0ac1fca0133b2bbaaad1e2cad0b3ddccd0def2341385e4d64c81151906911939`,
tick_poll_metrics
`33dd0efbc6171b5e6afd1998cc3ddecae7bcf9396e08fc62b44811922adbbe4a`,
events
`2352dde1ceccb91289c93e087a48e59d45495d6993b81a672c390c6f8feae234`, and
quote_snapshots
`1ea51acaf7934b7982df1c914c9f632a501ba29c85b6be9b969c6024ea19df49`.

The real plan-only run exited 0 with 4 CSV candidates, 0 JSON candidates,
zero rejected/integrity/retryable/fatal work, and no database hash change.
The one authorized production run exited 0 and admitted four BASELINE
objects. It inserted 4,626 `tick_facts`, 357 `tick_poll_metrics`, 10
`collector_events` and 36 `quote_snapshots`. Quality occurrences were
4,626 (ticks: 887 ACCEPTED, 3,739 DEGRADED), 357, 10 and 36 respectively;
no object was deferred or rejected. Each checkpoint is ACTIVE with one
FIRST_SEEN observation and provenance restricted to the four IDs. The
database remained schema v2 with fingerprint
`094dc86a4ae251d82c428da8acdbdd065b801a018089c56a0fe8d783daf2e208`.

The exact selection replay exited 0 with four CSV NOOP results, zero JSON
work, no duplicate facts/lineage/quality occurrences and no checkpoint
advancement. The pre-write backup
`/mnt/storage/AI/jolla-market-research/backups/research.pre-first-ingestion-20261211.duckdb`
was not overwritten and matched the pre-write database hash
`dc9a080dfab1c5075fe496dbdfddd6e1a81389f32e5c4bb485b4b40c497a29e7`.
The final database size was 9,449,472 bytes with 42,499,330,048 bytes free.
The SQLite catalogue and raw archive objects remained unchanged. This is
real-data acceptance for four CSV families only; it is not JSON ingestion or
ten-family coverage.


## Read-only four-run descriptive report (2026-12-17)

The report builder is `research/tools/xauusd_market_data/build_research_report.py`. It reads one selected DuckDB database in read-only mode and writes two repository artifacts:

- `research/xauusd-four-run-research-report-20261217.md` — human-readable per-run findings and limitations.
- `research/xauusd-four-run-research-report-20261217.json` — structured run metrics, quality counts, source fingerprints and supporting evidence.

For the accepted four-STOPPED-run scratch profile, the reproducible command is:

```bash
PYTHONDONTWRITEBYTECODE=1 "$HOME/.venvs/jolla-xauusd-research/bin/python" -B \
  research/tools/xauusd_market_data/build_research_report.py \
  --db /mnt/storage/AI/jolla-market-research/research-preflight-xauusd-stopped-426-20261216.duckdb \
  --force
```

The accepted scratch input for this report has SHA-256 `eef0e65954671ae99d3d4728fe6ea115dfad1ca0db04ae34c05464df96e21011`. The builder records the input database SHA-256 before and after analysis and must refuse successful completion if the database changes. It does not ingest, repair, checkpoint, or write normalized facts. The generator and its regression tests are part of the current implementation working tree and must be promoted with the documentation; a clean checkout needs the script file before this command can run. `--force` explicitly permits replacing the two existing report outputs; without it, existing outputs are not overwritten. Use the named isolated scratch database for this report, not the canonical `research.duckdb`.

### Run outcomes are not metric-eligibility decisions

The current coarse run outcomes are:

- `NO_TICK_FACTS`: no normalized tick facts exist; tick-derived metrics are unavailable.
- `LOADED_NO_ACCEPTED_TICKS`: facts exist, but none are accepted; accepted-tick metrics are unavailable.
- `LOADED_NO_VERIFIED_COVERAGE`: accepted observations exist but no positive verified interval is available.
- `NOT_ANALYZABLE`: an analysis error prevented computation.
- `ANALYZED`: the current adapter computed descriptive outputs for the run. This does **not** mean every metric passed a metric-specific minimum-coverage, sample-size, uncertainty or source-quality gate. Those policies remain a separate required engineering step.

Keep runs separate. Frequency uses accepted observations over verified covered duration; spread uses valid accepted Bid/Ask updates; quote gaps and realized log volatility must not bridge verified intervals. Do not interpolate gaps, pool different run IDs, infer UTC from broker-server timestamps, or treat the report as a BUY/SELL signal, strategy result or execution authorization. The 7 December run has only about 3.80 minutes of verified coverage and is not a like-for-like comparison with the approximately 13.53-hour main November run.

### Clock evidence and symbol-specification caveats

For the main run's largest accepted-tick gap (3,600,588 ms), the report's associated poll window is sequences 21,706–28,907 and has 720 clock samples. A separate diagnostic counted 721 samples over sequences 21,702–28,902. These are different sequence windows; state the bounds when comparing counts. The gap overlaps the captured 00:00–01:00 broker-server-time quote-session break, but this is supporting evidence, not proof of complete market history. The collector's OnTimer `TimeCurrent()` can reflect another Market Watch instrument, so `fresh_quote_crosscheck` is not proof of a fresh XAUUSD quote.

The 7 December symbol specification has `tick_size=0.01` but zero tick-value, tick-value-loss and tick-value-profit fields, with `ZERO_TICK_VALUE*` issues. Price-space spread/return calculations do not require those monetary fields. Point conversion may use the positive tick size only with a degraded-specification caveat. Monetary valuation and tick-value-derived P&L must not be computed from this specification.

The four-run report is preliminary descriptive research. A separate metric-specific eligibility policy must define minimum verified duration, accepted sample/return counts, quality dispositions and applicable symbol-specification requirements before any metric is considered eligible for downstream strategy research.
