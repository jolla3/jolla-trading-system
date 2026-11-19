"""Explicit fact-writer routing for the validated HFM collector source families.

This module is a callback selector, not an ingestion worker. Admission owns the
transaction and checkpoint; writers own bounded source parsing and fact writes.
"""

from __future__ import annotations

import duckdb

from collector_csv_contracts import (
    CLOCK_SAMPLE_SOURCE_NAMESPACE,
    COMPLETED_BAR_SOURCE_NAMESPACE,
    FORMING_BAR_SAMPLE_SOURCE_NAMESPACE,
    SESSIONS_SOURCE_NAMESPACE,
    SYMBOL_SPECIFICATION_SOURCE_NAMESPACE,
    COLLECTOR_EVENTS_SOURCE_NAMESPACE,
    MANIFEST_HISTORY_SOURCE_NAMESPACE,
    POLL_METRICS_SOURCE_NAMESPACE,
    QUOTE_SNAPSHOT_SOURCE_NAMESPACE,
    SOURCE_CONTRACTS,
    TICK_SOURCE_NAMESPACE,
)
from collector_events_storage import (
    initialize_collector_events_schema,
    write_collector_events_archive_facts,
)
from quote_snapshots_storage import (
    initialize_quote_snapshots_schema,
    write_quote_snapshots_archive_facts,
)
from manifest_history_storage import (
    initialize_manifest_history_schema,
    write_manifest_history_archive_facts,
)
from clock_samples_storage import (
    initialize_clock_samples_schema,
    write_clock_samples_archive_facts,
)
from completed_bars_storage import (
    initialize_completed_bars_schema,
    write_completed_bars_archive_facts,
)
from forming_bar_samples_storage import (
    initialize_forming_bar_samples_schema,
    write_forming_bar_samples_archive_facts,
)
from sessions_storage import (
    initialize_sessions_schema,
    write_sessions_archive_facts,
)
from symbol_specifications_storage import (
    initialize_symbol_specifications_schema,
    write_symbol_specifications_archive_facts,
)
from source_admission import (
    FactWriteContext,
    FactWriteResult,
    FactWriter,
    initialize_state,
)
from tick_archive_writer import write_tick_archive_facts
from tick_fact_storage import initialize_tick_fact_schema
from tick_poll_metrics_storage import (
    initialize_tick_poll_metrics_schema,
    write_tick_poll_metrics_archive_facts,
)


class UnsupportedSourceFamilyError(ValueError):
    """The source namespace has no explicitly supported fact writer."""


_FACT_WRITERS: dict[str, FactWriter] = {
    TICK_SOURCE_NAMESPACE: write_tick_archive_facts,
    POLL_METRICS_SOURCE_NAMESPACE: write_tick_poll_metrics_archive_facts,
    COLLECTOR_EVENTS_SOURCE_NAMESPACE: write_collector_events_archive_facts,
    QUOTE_SNAPSHOT_SOURCE_NAMESPACE: write_quote_snapshots_archive_facts,
    MANIFEST_HISTORY_SOURCE_NAMESPACE: write_manifest_history_archive_facts,
    CLOCK_SAMPLE_SOURCE_NAMESPACE: write_clock_samples_archive_facts,
    COMPLETED_BAR_SOURCE_NAMESPACE: write_completed_bars_archive_facts,
    FORMING_BAR_SAMPLE_SOURCE_NAMESPACE: write_forming_bar_samples_archive_facts,
    SESSIONS_SOURCE_NAMESPACE: write_sessions_archive_facts,
    SYMBOL_SPECIFICATION_SOURCE_NAMESPACE: write_symbol_specifications_archive_facts,
}

if frozenset(_FACT_WRITERS) != frozenset(SOURCE_CONTRACTS):
    raise RuntimeError(
        "collector source contracts and source-family fact writers must have "
        "the same explicit allow-list"
    )


def resolve_source_fact_writer(source_namespace: str) -> FactWriter:
    """Return the exact writer registered for one validated source namespace."""
    if not isinstance(source_namespace, str) or not source_namespace.strip():
        raise UnsupportedSourceFamilyError("source namespace must be non-empty text")
    try:
        return _FACT_WRITERS[source_namespace]
    except KeyError as exc:
        raise UnsupportedSourceFamilyError(
            f"no fact writer is registered for source namespace {source_namespace!r}"
        ) from exc


def write_source_family_facts(
    db: duckdb.DuckDBPyConnection,
    context: FactWriteContext,
) -> FactWriteResult:
    """Dispatch the existing FactWriter callback without owning its transaction."""
    if not isinstance(context, FactWriteContext):
        raise TypeError("context must be a FactWriteContext")
    return resolve_source_fact_writer(context.key.source_namespace)(db, context)


def initialize_source_family_storage(db: duckdb.DuckDBPyConnection) -> None:
    """Idempotently initialize admission state before its ten fact families.

    Call once during database setup, outside an ingestion transaction. This
    function uses the caller's connection and never opens, commits or closes it.
    """
    initialize_state(db)
    initialize_tick_fact_schema(db)
    initialize_tick_poll_metrics_schema(db)
    initialize_collector_events_schema(db)
    initialize_quote_snapshots_schema(db)
    initialize_manifest_history_schema(db)
    initialize_clock_samples_schema(db)
    initialize_completed_bars_schema(db)
    initialize_forming_bar_samples_schema(db)
    initialize_sessions_schema(db)
    initialize_symbol_specifications_schema(db)
