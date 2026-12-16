"""Explicit collector CSV source-family contracts for audited HFM archives.

The ten normalized source families share the verified v1.05/v1.06 CSV
headers. Collector version is bound separately to trusted catalogue metadata
and the append-only manifest history.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from source_admission import SourcePathKey

EXPECTED_MODE = "LIVE"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"
SUPPORTED_NORMALIZED_COLLECTOR_VERSIONS = frozenset({"1.05", "1.06"})

# One immutable v1.05 events.csv object contains an unquoted comma in detail.
# This exact-object policy is shared by archive verification and event writing.
KNOWN_V105_MALFORMED_EVENT_RUN_ID = "LIVE|HFMarketsKE-Live2|20261116_125446_93500228"
KNOWN_V105_MALFORMED_EVENT_PATH = "events.csv"
KNOWN_V105_MALFORMED_EVENT_ORDINAL = 3
KNOWN_V105_MALFORMED_EVENT_SHA256 = "c97e99acba49bb1f0e8074f887f08ee8df82bd3b31cbd150e7fa60a52ad3d86a"
KNOWN_V105_MALFORMED_EVENT_RUN_ID_FIELD = (
    " but CopyTicks reported an error; continuity is unproven so cursor will not advance"
)
KNOWN_V105_MALFORMED_EVENT_DETAIL_PREFIX = "Rows were preserved"
KNOWN_V105_MALFORMED_EVENT_SURPLUS_FIELD = "1794614399938"

TICK_SOURCE_NAMESPACE = "hfm-mt5-ticks-v1"
POLL_METRICS_SOURCE_NAMESPACE = "hfm-mt5-poll-metrics-v1"
COLLECTOR_EVENTS_SOURCE_NAMESPACE = "hfm-mt5-collector-events-v1"
QUOTE_SNAPSHOT_SOURCE_NAMESPACE = "hfm-mt5-quote-snapshots-v1"
MANIFEST_HISTORY_SOURCE_NAMESPACE = "hfm-mt5-manifest-history-v1"
CLOCK_SAMPLE_SOURCE_NAMESPACE = "hfm-mt5-clock-samples-v1"
COMPLETED_BAR_SOURCE_NAMESPACE = "hfm-mt5-completed-bars-v1"
FORMING_BAR_SAMPLE_SOURCE_NAMESPACE = "hfm-mt5-forming-bar-samples-v1"
SESSIONS_SOURCE_NAMESPACE = "hfm-mt5-sessions-v1"
SYMBOL_SPECIFICATION_SOURCE_NAMESPACE = "hfm-mt5-symbol-specifications-v1"

TICK_REQUIRED_HEADERS = frozenset({
    "symbol",
    "run_id",
    "batch_sequence",
    "tick_sequence",
    "tick_time_server",
    "tick_time_msc_server",
    "flags",
    "bid",
    "ask",
})

POLL_METRICS_V1_HEADERS = (
    "run_id",
    "poll_sequence",
    "symbol",
    "batch_sequence",
    "requested_from_msc",
    "requested_count",
    "cursor_initialized_before",
    "cursor_msc_before",
    "cursor_occurrences_before",
    "call_started_server_time_calculated",
    "call_finished_server_time_calculated",
    "call_started_gmt_time",
    "call_finished_gmt_time",
    "started_monotonic_us",
    "finished_monotonic_us",
    "duration_us",
    "returned_count",
    "copy_error",
    "api_status",
    "boundary_status",
    "batch_capped",
    "cursor_msc_after",
    "cursor_occurrences_after",
    "rows_persisted",
    "outcome",
)

QUOTE_SNAPSHOT_V1_HEADERS = (
    "poll_sequence",
    "symbol",
    "capture_server_time_calculated",
    "last_quote_server_time",
    "capture_gmt_time",
    "capture_local_time",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "clock_quality",
    "tick_time_server",
    "tick_time_msc_server",
    "quote_age_calculated_ms",
    "bid",
    "ask",
    "spread_price",
    "last",
    "volume",
    "volume_real",
    "tick_flags",
    "status",
)

MANIFEST_HISTORY_V1_HEADERS = ("field", "value")

CLOCK_SAMPLE_V1_HEADERS = (
    "poll_sequence",
    "server_time_calculated",
    "last_quote_server_time",
    "gmt_time",
    "local_time",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "clock_quality",
    "terminal_connected",
    "terminal_trade_allowed",
)

COMPLETED_BAR_V1_HEADERS = (
    "symbol",
    "timeframe",
    "bar_open_server_time",
    "open",
    "high",
    "low",
    "close",
    "tick_volume",
    "real_volume",
    "spread_points",
    "is_completed",
    "is_historical_seed",
)

FORMING_BAR_SAMPLE_V1_HEADERS = (
    "symbol",
    "timeframe",
    "bar_open_server_time",
    "sampled_server_time_calculated",
    "last_quote_server_time",
    "open",
    "high",
    "low",
    "close",
    "tick_volume",
    "real_volume",
    "spread_points",
    "status",
)

SESSIONS_V1_HEADERS = (
    "symbol",
    "session_type",
    "day",
    "session_index",
    "from_seconds_after_midnight",
    "to_seconds_after_midnight",
    "from_hhmm",
    "to_hhmm",
)

SYMBOL_SPECIFICATION_V1_HEADERS = (
    "observed_server_time_calculated",
    "last_quote_server_time",
    "reason",
    "symbol",
    "description",
    "path",
    "base_currency",
    "profit_currency",
    "margin_currency",
    "digits",
    "point",
    "contract_size",
    "tick_size",
    "tick_value",
    "tick_value_profit",
    "tick_value_loss",
    "volume_min",
    "volume_max",
    "volume_step",
    "volume_limit",
    "trade_calc_mode",
    "trade_mode",
    "execution_mode",
    "filling_mode_flags",
    "order_mode_flags",
    "stops_level_points",
    "freeze_level_points",
    "swap_mode",
    "swap_long",
    "swap_short",
    "bid",
    "ask",
    "quote_time_server",
    "has_tick",
    "spec_fingerprint",
)

SUPPORTED_BAR_TIMEFRAMES = (
    "PERIOD_M1",
    "PERIOD_M5",
    "PERIOD_M15",
    "PERIOD_H1",
    "PERIOD_H4",
)
COMPLETED_BAR_FILENAME_PATTERN = (
    r"bars_XAUUSD_(?P<timeframe>PERIOD_M1|PERIOD_M5|PERIOD_M15|PERIOD_H1|PERIOD_H4)_"
    r"(?P<date>[0-9]{8})\.csv"
)

COLLECTOR_EVENTS_V1_HEADERS = (
    "capture_server_time_calculated",
    "last_quote_server_time",
    "capture_gmt_time",
    "capture_local_time",
    "calculated_server_minus_gmt_seconds",
    "last_quote_lag_ms",
    "clock_quality",
    "poll_sequence",
    "code",
    "symbol",
    "detail",
    "run_id",
    "batch_sequence",
    "interval_start_msc",
    "interval_end_msc",
)


class SourceContractError(ValueError):
    """A source key does not belong to one of the explicitly allowed families."""


@dataclass(frozen=True)
class CsvSourceContract:
    source_namespace: str
    relative_path_pattern: str
    ordered_headers: tuple[str, ...] | None
    required_headers: frozenset[str]
    run_id_field: str | None
    symbol_field: str | None = None
    required_symbol: str | None = None


TICK_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=TICK_SOURCE_NAMESPACE,
    relative_path_pattern=r"(?:.*/)?ticks_XAUUSD_[A-Za-z0-9_.-]+\.csv",
    ordered_headers=None,
    required_headers=TICK_REQUIRED_HEADERS,
    run_id_field="run_id",
    symbol_field="symbol",
    required_symbol=EXPECTED_SYMBOL,
)

POLL_METRICS_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=POLL_METRICS_SOURCE_NAMESPACE,
    relative_path_pattern=r"(?:.*/)?tick_poll_metrics\.csv",
    ordered_headers=POLL_METRICS_V1_HEADERS,
    required_headers=frozenset(POLL_METRICS_V1_HEADERS),
    run_id_field="run_id",
    symbol_field="symbol",
    required_symbol=EXPECTED_SYMBOL,
)

QUOTE_SNAPSHOT_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
    relative_path_pattern=r"(?:.*/)?quote_snapshots\.csv",
    ordered_headers=QUOTE_SNAPSHOT_V1_HEADERS,
    required_headers=frozenset(QUOTE_SNAPSHOT_V1_HEADERS),
    # Run identity is bound by SourcePathKey and the verified catalogue row.
    run_id_field=None,
    symbol_field="symbol",
    required_symbol=EXPECTED_SYMBOL,
)

COLLECTOR_EVENTS_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=COLLECTOR_EVENTS_SOURCE_NAMESPACE,
    relative_path_pattern=r"(?:.*/)?events\.csv",
    ordered_headers=COLLECTOR_EVENTS_V1_HEADERS,
    required_headers=frozenset(COLLECTOR_EVENTS_V1_HEADERS),
    run_id_field="run_id",
    # Event symbol is payload and may be empty or include timeframe labels.
    symbol_field=None,
    required_symbol=None,
)

MANIFEST_HISTORY_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=MANIFEST_HISTORY_SOURCE_NAMESPACE,
    # MQL5 writes the manifest directly under the exact run directory.
    relative_path_pattern=r"manifest\.csv",
    ordered_headers=MANIFEST_HISTORY_V1_HEADERS,
    required_headers=frozenset(MANIFEST_HISTORY_V1_HEADERS),
    # Run identity is bound by SourcePathKey and verified catalogue metadata.
    run_id_field=None,
    symbol_field=None,
    required_symbol=None,
)

CLOCK_SAMPLE_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=CLOCK_SAMPLE_SOURCE_NAMESPACE,
    relative_path_pattern=r"clock_samples\.csv",
    ordered_headers=CLOCK_SAMPLE_V1_HEADERS,
    required_headers=frozenset(CLOCK_SAMPLE_V1_HEADERS),
    # Clock rows carry neither run_id nor symbol; manifest scope authorizes them.
    run_id_field=None,
    symbol_field=None,
    required_symbol=None,
)


COMPLETED_BAR_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=COMPLETED_BAR_SOURCE_NAMESPACE,
    relative_path_pattern=r"bars_XAUUSD_(?:PERIOD_M1|PERIOD_M5|PERIOD_M15|PERIOD_H1|PERIOD_H4)_[0-9]{8}\.csv",
    ordered_headers=COMPLETED_BAR_V1_HEADERS,
    required_headers=frozenset(COMPLETED_BAR_V1_HEADERS),
    run_id_field=None,
    symbol_field="symbol",
    required_symbol=EXPECTED_SYMBOL,
)

FORMING_BAR_SAMPLE_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
    relative_path_pattern=r"forming_bars\.csv",
    ordered_headers=FORMING_BAR_SAMPLE_V1_HEADERS,
    required_headers=frozenset(FORMING_BAR_SAMPLE_V1_HEADERS),
    run_id_field=None,
    symbol_field="symbol",
    required_symbol=EXPECTED_SYMBOL,
)


SESSIONS_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=SESSIONS_SOURCE_NAMESPACE,
    relative_path_pattern=r"sessions\.csv",
    ordered_headers=SESSIONS_V1_HEADERS,
    required_headers=frozenset(SESSIONS_V1_HEADERS),
    run_id_field=None,
    symbol_field="symbol",
    required_symbol=EXPECTED_SYMBOL,
)

SYMBOL_SPECIFICATION_SOURCE_CONTRACT = CsvSourceContract(
    source_namespace=SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
    relative_path_pattern=r"symbols\.csv",
    ordered_headers=SYMBOL_SPECIFICATION_V1_HEADERS,
    required_headers=frozenset(SYMBOL_SPECIFICATION_V1_HEADERS),
    run_id_field=None,
    symbol_field="symbol",
    required_symbol=EXPECTED_SYMBOL,
)


SOURCE_CONTRACTS = {
    contract.source_namespace: contract
    for contract in (
        TICK_SOURCE_CONTRACT,
        POLL_METRICS_SOURCE_CONTRACT,
        COLLECTOR_EVENTS_SOURCE_CONTRACT,
        QUOTE_SNAPSHOT_SOURCE_CONTRACT,
        MANIFEST_HISTORY_SOURCE_CONTRACT,
        CLOCK_SAMPLE_SOURCE_CONTRACT,
        COMPLETED_BAR_SOURCE_CONTRACT,
        FORMING_BAR_SAMPLE_SOURCE_CONTRACT,
        SESSIONS_SOURCE_CONTRACT,
        SYMBOL_SPECIFICATION_SOURCE_CONTRACT,
    )
}


def source_contract_for_namespace(source_namespace: str) -> CsvSourceContract:
    try:
        return SOURCE_CONTRACTS[source_namespace]
    except (KeyError, TypeError) as exc:
        raise SourceContractError(
            f"source namespace is not an explicitly supported collector CSV family: {source_namespace!r}"
        ) from exc


def validate_source_key(key: SourcePathKey) -> tuple[str, CsvSourceContract]:
    """Return the source-run suffix and exact contract, rejecting unsafe scope/path."""
    contract = source_contract_for_namespace(key.source_namespace)
    parts = key.run_id.split("|", 2)
    if len(parts) != 3:
        raise SourceContractError("run_id must be MODE|SERVER|source_run_id")
    mode, server, source_run_id = parts
    if mode != EXPECTED_MODE or server != EXPECTED_SERVER or not source_run_id:
        raise SourceContractError(
            "only LIVE / HFMarketsKE-Live2 collector runs are allowed"
        )

    relative = key.source_relative_path
    if not isinstance(relative, str):
        raise SourceContractError("source path must be text")
    path = PurePosixPath(relative)
    if (
        not relative
        or path.is_absolute()
        or ".." in path.parts
        or "\\" in relative
        or path.as_posix() != relative
        or re.fullmatch(contract.relative_path_pattern, relative) is None
    ):
        raise SourceContractError(
            f"source path does not match the {contract.source_namespace!r} filename contract"
        )
    # The raw archive catalogue stores relative_path from run_dir, not
    # from the Common Files/HFM root. The catalogue reader separately binds
    # this run-local filename to runs.source_path and the scoped run_id.
    expected_run_relative_path = {
        MANIFEST_HISTORY_SOURCE_NAMESPACE: "manifest.csv",
        CLOCK_SAMPLE_SOURCE_NAMESPACE: "clock_samples.csv",
        SESSIONS_SOURCE_NAMESPACE: "sessions.csv",
        SYMBOL_SPECIFICATION_SOURCE_NAMESPACE: "symbols.csv",
    }.get(contract.source_namespace)
    if expected_run_relative_path is not None and path.parts != (expected_run_relative_path,):
        raise SourceContractError(
            "source path must be the exact run-local filename for its source family"
        )
    if contract.source_namespace in {
        COMPLETED_BAR_SOURCE_NAMESPACE,
        FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
    }:
        if len(path.parts) != 1:
            raise SourceContractError(
                "bar source path must be a filename relative to the exact source run directory"
            )
        if contract.source_namespace == FORMING_BAR_SAMPLE_SOURCE_NAMESPACE:
            if path.name != "forming_bars.csv":
                raise SourceContractError("forming-bar source path must be forming_bars.csv")
        else:
            filename_match = re.fullmatch(COMPLETED_BAR_FILENAME_PATTERN, path.name)
            if filename_match is None:
                raise SourceContractError(
                    "completed-bar filename does not match its timeframe/date contract"
                )
            try:
                parsed_date = datetime.strptime(filename_match.group("date"), "%Y%m%d")
            except ValueError as exc:
                raise SourceContractError(
                    "completed-bar filename contains an invalid calendar date"
                ) from exc
            if parsed_date.strftime("%Y%m%d") != filename_match.group("date"):
                raise SourceContractError("completed-bar filename date is not canonical")

    return source_run_id, contract
