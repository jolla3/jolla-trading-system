# HFM XAUUSD research tools

These tools are for **Research authorization only**. They collect and archive market evidence. They do not send, modify or close orders.

## MQL5 collector

Source: \`mt5/JollaGoldReadOnlyCollector.mq5\` (EA version 1.05).

Copy it into the active terminal's \`MQL5/Experts/\` directory, not \`MQL5/Scripts/\`, because it uses EA event handlers \`OnInit\`, \`OnTimer\` and \`OnDeinit\`. Compile the copied source in that terminal's MetaEditor.

Initial allowlist: \`XAUUSD,XAUUSD247\`.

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

All collector outputs must be UTF-8 CSV files with an explicit header row; the writer uses `FILE_ANSI` plus `CP_UTF8`. Headerless output is not ingestible and must be treated as a collector defect, not repaired by guessing column names. It has no order/position API. Each CopyTicks call, including empty/error calls, is measured in `tick_poll_metrics.csv` using monotonic microseconds plus separate calculated-server/GMT clock observations. Tick rows append `boundary_status`, `copy_error`, batch returned/fresh counts and `batch_capped`; batch events append run/batch/interval identifiers. Unverified overlap or a non-zero API error preserves returned raw rows but pauses that symbol without advancing its cursor. A cap is continued through the inclusive millisecond/occurrence cursor; a cap with no progress pauses. TimeCurrent is only the last quote clock; TimeTradeServer is separately a calculated estimate. UTC must not be inferred from TimeCurrent during a closed session. Failed or unsynchronized bar-history reads retry independently every five seconds; partial unsynchronized rates are not promoted as completed bars.

Attach it to one chart in the intended Wine 10 MT5 terminal. The two configured symbols must already be selected in Market Watch; the EA does not call SymbolSelect or alter the user's Market Watch state. Compile with that terminal's MetaEditor. **Do not enable terminal trade permissions for this collector.** Compile success is not runtime completeness proof. First run a short Demo test, inspect all files and events, then test Live only while terminal trade permission remains disabled. The code has not been compiled in this repository environment.

## Python ingestor

Source: \`xauusd_market_data/ingest.py\`

It is standard-library-only and reads from the MT5 Common Files folder. It never deletes/edits source files. It skips files that changed recently or while a copy is being made, hashes source bytes, creates immutable gzip copies, and indexes run/chunk/symbol-spec/quality-event metadata in SQLite. It validates tick sequences across stable hourly chunks per run/symbol and persists run-level quality issues; affected symbol chunks are degraded. It accepts v1.04 tick files as legacy/unclassified while validating v1.05 batch metadata and poll metrics. Changed append-only CSVs receive a new content-addressed archive object. Duplicate quality-event rows are deduplicated.

Example dry run:

\`\`\`bash
python3 research/tools/xauusd_market_data/ingest.py \\
  --source "$HOME/.mt5-wine10/drive_c/users/jolla/AppData/Roaming/MetaQuotes/Terminal/Common/Files/JollaResearch/HFM" \\
  --archive "$HOME/jolla-market-research/archive" \\
  --dry-run
\`\`\`

After checking destination disk capacity, remove \`--dry-run\` to archive stable files. Keep the archive on a local Linux filesystem if possible; do not assume that an NTFS mount provides the locking/fsync behaviour needed by a future execution ledger. The archive is independent of the trading execution ledger.

Run unit tests:

\`\`\`bash
python3 -m unittest discover -s research/tools/xauusd_market_data/tests -v
\`\`\`
