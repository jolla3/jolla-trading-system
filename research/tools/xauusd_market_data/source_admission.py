#!/usr/bin/env python3
"""DuckDB-owned source admission state machine.

This module is intentionally separate from the raw SQLite archive ingestor.
Callers provide a bounded snapshot of SQLite source observations and the result
of immutable-archive/prefix verification. This module never opens MT5 Common
Files, parses CSV, or creates a production database by itself.
"""

from __future__ import annotations

import json
import re
import uuid
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterator

from collector_csv_contracts import SourceContractError, validate_source_key

try:
    import duckdb
except ImportError as exc:  # pragma: no cover - depends on selected research venv
    raise RuntimeError(
        "DuckDB is required. Use the pinned research environment and duckdb==2.0.0."
    ) from exc


EXPECTED_ACCOUNT_MODE = "LIVE"
EXPECTED_SERVER = "HFMarketsKE-Live2"
EXPECTED_SYMBOL = "XAUUSD"
STATE_RULESET_VERSION = "source-admission-v1"

RELATIONSHIP_FIRST_SEEN = "FIRST_SEEN"
RELATIONSHIP_APPEND_ONLY = "APPEND_ONLY"
RELATIONSHIP_REVERSION = "REVERSION"
RELATIONSHIP_SHRUNK = "SHRUNK"
RELATIONSHIP_PREFIX_CHANGED = "PREFIX_CHANGED"
RELATIONSHIP_PREFIX_UNKNOWN = "PREFIX_UNKNOWN"
RELATIONSHIP_MIGRATION_BOOTSTRAP = "MIGRATION_BOOTSTRAP"

UNSAFE_RELATIONSHIPS = {
    RELATIONSHIP_REVERSION,
    RELATIONSHIP_SHRUNK,
    RELATIONSHIP_PREFIX_CHANGED,
    RELATIONSHIP_PREFIX_UNKNOWN,
    RELATIONSHIP_MIGRATION_BOOTSTRAP,
}


class SourceAdmissionStateError(RuntimeError):
    """Persisted source-path control/checkpoint state is internally inconsistent."""


class AdmissionAction(str, Enum):
    BASELINE = "BASELINE"
    APPEND = "APPEND"
    NOOP = "NOOP"
    DEFER = "DEFER"
    QUARANTINE = "QUARANTINE"
    BLOCKED = "BLOCKED"
    REJECTED_SCOPE = "REJECTED_SCOPE"


@dataclass(frozen=True)
class SourcePathKey:
    source_namespace: str
    run_id: str
    source_relative_path: str

    def __post_init__(self) -> None:
        for name, value in (
            ("source_namespace", self.source_namespace),
            ("run_id", self.run_id),
            ("source_relative_path", self.source_relative_path),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        path = PurePosixPath(self.source_relative_path)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("source_relative_path must be a safe relative POSIX path")


@dataclass(frozen=True)
class ObservedRevision:
    observation_id: int
    relationship: str
    source_object_id: str | None
    sha256: str
    original_size: int
    record_count: int | None
    header_fingerprint: str | None
    previous_sha256: str | None
    archive_verified: bool
    chunk_validation_status: str | None = None  # Structural status only; never an admission signal.


@dataclass(frozen=True)
class ObservedHead:
    observation_id: int
    observation_count: int
    source_object_id: str
    sha256: str
    original_size: int
    record_count: int
    header_fingerprint: str
    archive_verified: bool


@dataclass(frozen=True)
class PathSnapshot:
    account_mode: str
    server: str
    symbol: str
    observations: tuple[ObservedRevision, ...]
    head: ObservedHead


@dataclass(frozen=True)
class AcceptedCheckpoint:
    source_epoch_id: str
    source_object_id: str
    sha256: str
    original_size: int
    record_count: int
    header_fingerprint: str
    prefix_sha256: str
    accepted_observation_id: int
    accepted_observation_count: int


@dataclass(frozen=True)
class SourcePathState:
    state: str
    active_source_epoch_id: str | None
    active_quarantine_event_id: str | None
    last_observed_observation_id: int | None
    checkpoint: AcceptedCheckpoint | None


@dataclass(frozen=True)
class AdmissionDecision:
    action: AdmissionAction
    reason_code: str
    detail: str


@dataclass(frozen=True)
class AdmissionResult:
    action: AdmissionAction
    reason_code: str
    detail: str
    source_epoch_id: str | None = None
    quarantine_event_id: str | None = None


@dataclass(frozen=True)
class VerifiedTickSource:
    """Immutable archive identity established by catalogue_snapshot verification."""

    archive_root: str
    archive_relative_path: str
    source_object_id: str
    sha256: str
    original_size: int
    complete_record_count: int
    observed_record_count: int
    header_fingerprint: str
    ends_with_line_terminator: bool
    catalogued_collector_version: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.archive_root, str) or not Path(self.archive_root).is_absolute():
            raise ValueError("archive_root must be an absolute path")
        if not isinstance(self.archive_relative_path, str) or not self.archive_relative_path:
            raise ValueError("archive_relative_path must be non-empty")
        relative = PurePosixPath(self.archive_relative_path)
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or "\\" in self.archive_relative_path
            or relative.as_posix() != self.archive_relative_path
        ):
            raise ValueError("archive_relative_path must be a normalized safe relative POSIX path")
        if not _valid_object_id(self.source_object_id) or not _valid_sha256(self.sha256):
            raise ValueError("verified source object identity or SHA-256 is invalid")
        if (
            not isinstance(self.original_size, int)
            or isinstance(self.original_size, bool)
            or self.original_size <= 0
            or not isinstance(self.complete_record_count, int)
            or isinstance(self.complete_record_count, bool)
            or self.complete_record_count < 0
            or not isinstance(self.observed_record_count, int)
            or isinstance(self.observed_record_count, bool)
            or self.observed_record_count < self.complete_record_count
            or self.observed_record_count > self.complete_record_count + 1
        ):
            raise ValueError("verified source size or logical record counts are invalid")
        if not isinstance(self.header_fingerprint, str) or not self.header_fingerprint:
            raise ValueError("verified source header fingerprint is required")
        if not isinstance(self.ends_with_line_terminator, bool):
            raise ValueError("ends_with_line_terminator must be boolean")
        if self.catalogued_collector_version is not None and (
            not isinstance(self.catalogued_collector_version, str)
            or not self.catalogued_collector_version
            or self.catalogued_collector_version != self.catalogued_collector_version.strip()
        ):
            raise ValueError("catalogued_collector_version must be non-empty trimmed text when present")


@dataclass(frozen=True)
class FactWriteContext:
    action: str
    key: SourcePathKey
    source_epoch_id: str
    verified_source: VerifiedTickSource
    previous_accepted_record_count: int
    previous_accepted_original_size: int
    previous_accepted_prefix_sha256: str | None
    expected_ordinal_start: int
    expected_ordinal_end: int

    @property
    def expected_occurrence_count(self) -> int:
        return max(0, self.expected_ordinal_end - self.expected_ordinal_start + 1)


@dataclass(frozen=True)
class FactWriteResult:
    source_epoch_id: str
    source_object_id: str
    source_sha256: str
    original_size: int
    header_fingerprint: str
    complete_record_count: int
    committed_ordinal_start: int | None
    committed_ordinal_end: int | None
    occurrence_count: int
    accepted_count: int
    degraded_count: int
    rejected_count: int
    fact_count: int


FactWriter = Callable[[duckdb.DuckDBPyConnection, FactWriteContext], FactWriteResult]


STATE_DDL = """
CREATE TABLE IF NOT EXISTS source_path_epochs (
    source_epoch_id VARCHAR PRIMARY KEY,
    source_namespace VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    source_relative_path VARCHAR NOT NULL,
    state VARCHAR NOT NULL CHECK (state IN ('ACTIVE', 'CLOSED')),
    opening_decision_id VARCHAR NOT NULL UNIQUE,
    closing_decision_id VARCHAR,
    opened_at TIMESTAMP NOT NULL,
    closed_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS source_path_checkpoints (
    source_epoch_id VARCHAR PRIMARY KEY,
    source_object_id VARCHAR NOT NULL,
    source_sha256 VARCHAR NOT NULL,
    original_size BIGINT NOT NULL,
    record_count BIGINT NOT NULL,
    header_fingerprint VARCHAR NOT NULL,
    prefix_sha256 VARCHAR NOT NULL,
    accepted_observation_id BIGINT NOT NULL,
    accepted_observation_count BIGINT NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS source_path_control (
    source_namespace VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    source_relative_path VARCHAR NOT NULL,
    active_source_epoch_id VARCHAR,
    state VARCHAR NOT NULL CHECK (state IN ('ACTIVE', 'QUARANTINED')),
    active_quarantine_event_id VARCHAR,
    last_observed_observation_id BIGINT NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    PRIMARY KEY (source_namespace, run_id, source_relative_path)
);

CREATE TABLE IF NOT EXISTS source_admission_events (
    decision_id VARCHAR PRIMARY KEY,
    event_type VARCHAR NOT NULL,
    source_namespace VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    source_relative_path VARCHAR NOT NULL,
    source_epoch_id VARCHAR,
    observed_observation_id BIGINT,
    source_object_id VARCHAR,
    observed_relationship VARCHAR,
    reason_code VARCHAR NOT NULL,
    detail VARCHAR NOT NULL,
    prior_quarantine_event_id VARCHAR,
    operator_id VARCHAR,
    operator_reason VARCHAR,
    evidence_json VARCHAR,
    ruleset_version VARCHAR NOT NULL,
    occurred_at TIMESTAMP NOT NULL
);
"""


def initialize_state(db: duckdb.DuckDBPyConnection) -> None:
    """Create only the isolated admission-state tables in the supplied DB."""
    db.execute(STATE_DDL)


@contextmanager
def _transaction(db: duckdb.DuckDBPyConnection) -> Iterator[None]:
    db.execute("BEGIN TRANSACTION")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        with suppress(Exception):
            db.execute("ROLLBACK")
        raise


def _now_utc_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _valid_sha256(value: str) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _valid_object_id(value: str) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _safe_observation_id(value: Any) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


def _key_tuple(key: SourcePathKey) -> tuple[str, str, str]:
    return (key.source_namespace, key.run_id, key.source_relative_path)


def _scope_matches(snapshot: PathSnapshot) -> bool:
    return (
        snapshot.account_mode == EXPECTED_ACCOUNT_MODE
        and snapshot.server == EXPECTED_SERVER
        and snapshot.symbol == EXPECTED_SYMBOL
    )


def _scope_matches_key(key: SourcePathKey, snapshot: PathSnapshot) -> bool:
    return (
        _scope_matches(snapshot)
        and key.run_id.startswith(f"{EXPECTED_ACCOUNT_MODE}|{EXPECTED_SERVER}|")
    )


def _quarantine(code: str, detail: str) -> AdmissionDecision:
    return AdmissionDecision(AdmissionAction.QUARANTINE, code, detail)


def _head_matches_revision(head: ObservedHead, revision: ObservedRevision) -> bool:
    return (
        head.observation_id == revision.observation_id
        and head.source_object_id == revision.source_object_id
        and head.sha256 == revision.sha256
        and head.original_size == revision.original_size
        and head.record_count == revision.record_count
        and head.header_fingerprint == revision.header_fingerprint
    )


def _head_matches_checkpoint(head: ObservedHead, checkpoint: AcceptedCheckpoint) -> bool:
    return (
        head.observation_id == checkpoint.accepted_observation_id
        and head.observation_count == checkpoint.accepted_observation_count
        and head.source_object_id == checkpoint.source_object_id
        and head.sha256 == checkpoint.sha256
        and head.original_size == checkpoint.original_size
        and head.record_count == checkpoint.record_count
        and head.header_fingerprint == checkpoint.header_fingerprint
    )


def _validate_common_snapshot(
    snapshot: PathSnapshot,
    *,
    require_observations: bool,
) -> AdmissionDecision | None:
    head = snapshot.head
    if (
        not isinstance(head.observation_id, int) or isinstance(head.observation_id, bool) or head.observation_id <= 0
        or not isinstance(head.observation_count, int) or isinstance(head.observation_count, bool) or head.observation_count <= 0
    ):
        return _quarantine("INVALID_HEAD_CURSOR", "Observed head has a non-positive or non-integer observation cursor/generation")
    if not _valid_object_id(head.source_object_id) or not _valid_sha256(head.sha256):
        return _quarantine("INVALID_HEAD_IDENTITY", "Observed head has an invalid object ID or SHA-256")
    if (
        not isinstance(head.original_size, int) or isinstance(head.original_size, bool) or head.original_size <= 0
        or not isinstance(head.record_count, int) or isinstance(head.record_count, bool) or head.record_count < 0
        or not isinstance(head.header_fingerprint, str) or not head.header_fingerprint
    ):
        return _quarantine("INVALID_HEAD_METADATA", "Observed head has invalid size, record count or header fingerprint")
    if head.archive_verified is not True:
        return _quarantine("HEAD_ARCHIVE_UNVERIFIED", "Current immutable archive object is missing, corrupt or unverified")
    if not snapshot.observations:
        if require_observations:
            return _quarantine("OBSERVATION_HISTORY_MISSING", "No source observation history is available for the observed head")
        return None
    previous_id = 0
    for item in snapshot.observations:
        if not isinstance(item.observation_id, int) or isinstance(item.observation_id, bool) or item.observation_id <= previous_id:
            return _quarantine("OBSERVATION_ORDER_INVALID", "Observation IDs are not strictly increasing positive integers")
        previous_id = item.observation_id
        if not _valid_object_id(item.source_object_id) or not _valid_sha256(item.sha256):
            return _quarantine("INVALID_OBSERVATION_IDENTITY", f"Observation {item.observation_id} has invalid object identity")
        if (
            not isinstance(item.original_size, int) or isinstance(item.original_size, bool) or item.original_size <= 0
            or not isinstance(item.record_count, int) or isinstance(item.record_count, bool) or item.record_count < 0
            or not isinstance(item.header_fingerprint, str) or not item.header_fingerprint
        ):
            return _quarantine("INVALID_OBSERVATION_METADATA", f"Observation {item.observation_id} has invalid metadata")
    if not _head_matches_revision(head, snapshot.observations[-1]):
        return _quarantine("HEAD_HISTORY_MISMATCH", "Observed head does not match the final source observation")
    return None


def evaluate_source_path(
    snapshot: PathSnapshot,
    checkpoint: AcceptedCheckpoint | None,
    *,
    exact_prefix_matches_checkpoint: bool | None,
    quarantined: bool = False,
) -> AdmissionDecision:
    """Evaluate a bounded SQLite observation snapshot without writing state.

    The caller must set archive_verified only after hashing/decompressing the
    immutable gzip object and checking its catalogue size/hash. For APPEND,
    exact_prefix_matches_checkpoint must come from a byte-for-byte comparison
    of the current immutable object with the accepted DuckDB prefix.
    """
    if not _scope_matches(snapshot):
        return AdmissionDecision(
            AdmissionAction.REJECTED_SCOPE,
            "SOURCE_SCOPE_NOT_ALLOWED",
            "Only LIVE / HFMarketsKE-Live2 / XAUUSD may enter this research path",
        )
    if quarantined:
        return AdmissionDecision(
            AdmissionAction.BLOCKED,
            "SOURCE_ALREADY_QUARANTINED",
            "Persistent quarantine requires explicit reconciliation; later observations cannot clear it",
        )

    invalid = _validate_common_snapshot(snapshot, require_observations=checkpoint is None)
    if invalid is not None:
        return invalid

    observations = snapshot.observations
    head = snapshot.head

    if checkpoint is None:
        first = observations[0]
        if first.relationship != RELATIONSHIP_FIRST_SEEN or first.previous_sha256 is not None:
            return _quarantine(
                "BASELINE_HISTORY_NOT_FIRST_SEEN",
                "A new baseline requires a known FIRST_SEEN origin; legacy bootstrap/unknown chronology requires reconciliation",
            )
        expected_previous: str | None = None
        expected_generation = 0
        previous_size = 0
        previous_count = -1
        for index, revision in enumerate(observations):
            expected_relationship = RELATIONSHIP_FIRST_SEEN if index == 0 else RELATIONSHIP_APPEND_ONLY
            if revision.relationship != expected_relationship:
                code = "UNSAFE_SOURCE_RELATIONSHIP" if revision.relationship in UNSAFE_RELATIONSHIPS else "SOURCE_HISTORY_INVALID"
                return _quarantine(code, f"Observation {revision.observation_id} relationship={revision.relationship}; expected {expected_relationship}")
            if revision.archive_verified is not True:
                return _quarantine("HISTORICAL_ARCHIVE_UNVERIFIED", f"Immutable archive for observation {revision.observation_id} is not verified")
            if revision.previous_sha256 != expected_previous:
                return _quarantine("OBSERVATION_CHAIN_BROKEN", f"Observation {revision.observation_id} does not continue the preceding source hash")
            if index and (
                revision.original_size <= previous_size
                or revision.record_count < previous_count
                or revision.header_fingerprint != observations[0].header_fingerprint
            ):
                return _quarantine("APPEND_METADATA_NOT_MONOTONIC", f"Observation {revision.observation_id} is not a schema-stable strict append")
            expected_previous = revision.sha256
            previous_size = revision.original_size
            previous_count = revision.record_count
            expected_generation += 1
        if head.observation_count != expected_generation:
            return _quarantine(
                "OBSERVATION_GENERATION_MISMATCH",
                f"Head generation {head.observation_count} != observed history count {expected_generation}",
            )
        return AdmissionDecision(
            AdmissionAction.BASELINE,
            "VERIFIED_FIRST_BASELINE",
            "Complete observed history is FIRST_SEEN followed only by verified APPEND_ONLY revisions",
        )

    if (
        not _valid_object_id(checkpoint.source_epoch_id)
        or not _valid_object_id(checkpoint.source_object_id)
        or not _valid_sha256(checkpoint.sha256)
        or not _valid_sha256(checkpoint.prefix_sha256)
    ):
        return _quarantine("INVALID_ACCEPTED_CHECKPOINT", "DuckDB accepted checkpoint contains invalid identity or digest fields")
    if (
        not isinstance(checkpoint.original_size, int) or isinstance(checkpoint.original_size, bool) or checkpoint.original_size <= 0
        or not isinstance(checkpoint.record_count, int) or isinstance(checkpoint.record_count, bool) or checkpoint.record_count < 0
        or not isinstance(checkpoint.header_fingerprint, str) or not checkpoint.header_fingerprint
    ):
        return _quarantine("INVALID_ACCEPTED_CHECKPOINT_METADATA", "DuckDB accepted checkpoint contains invalid size, count or schema metadata")
    if (
        not isinstance(checkpoint.accepted_observation_id, int) or isinstance(checkpoint.accepted_observation_id, bool) or checkpoint.accepted_observation_id <= 0
        or not isinstance(checkpoint.accepted_observation_count, int) or isinstance(checkpoint.accepted_observation_count, bool) or checkpoint.accepted_observation_count <= 0
    ):
        return _quarantine("INVALID_ACCEPTED_CURSOR", "DuckDB accepted checkpoint has an invalid observation cursor/generation")

    if not observations or observations[0].observation_id <= checkpoint.accepted_observation_id:
        # The provider may return only transitions after the checkpoint. No rows
        # means the current head must be exactly the accepted object/generation.
        if observations:
            return _quarantine("OBSERVATION_CURSOR_REGRESSION", "Observation snapshot includes an event at/before the accepted cursor")
        if not _head_matches_checkpoint(head, checkpoint):
            return _quarantine("HEAD_MOVED_WITHOUT_OBSERVATION", "Observed head differs from the accepted checkpoint without a new catalogue observation")
        if exact_prefix_matches_checkpoint is not True:
            return _quarantine(
                "ACCEPTED_PREFIX_MISMATCH",
                "An unchanged head is a no-op only after exact accepted-prefix verification",
            )
        return AdmissionDecision(
            AdmissionAction.NOOP,
            "ACCEPTED_HEAD_UNCHANGED",
            "Observed source object, generation and cursor match the accepted DuckDB checkpoint",
        )

    expected_previous = checkpoint.sha256
    expected_generation = checkpoint.accepted_observation_count
    previous_size = checkpoint.original_size
    previous_count = checkpoint.record_count
    previous_id = checkpoint.accepted_observation_id

    for revision in observations:
        if revision.observation_id <= previous_id:
            return _quarantine("OBSERVATION_CURSOR_REGRESSION", "Observation IDs do not advance beyond the accepted cursor")
        if revision.relationship != RELATIONSHIP_APPEND_ONLY:
            code = "UNSAFE_SOURCE_RELATIONSHIP" if revision.relationship in UNSAFE_RELATIONSHIPS else "SOURCE_HISTORY_INVALID"
            return _quarantine(code, f"Observation {revision.observation_id} relationship={revision.relationship}; accepted checkpoints permit APPEND_ONLY transitions only")
        if not revision.archive_verified:
            return _quarantine("HISTORICAL_ARCHIVE_UNVERIFIED", f"Immutable archive for observation {revision.observation_id} is not verified")
        if revision.previous_sha256 != expected_previous:
            return _quarantine("OBSERVATION_CHAIN_BROKEN", f"Observation {revision.observation_id} does not continue the accepted source hash chain")
        if (
            revision.original_size <= previous_size
            or revision.record_count < previous_count
            or revision.header_fingerprint != checkpoint.header_fingerprint
        ):
            return _quarantine("APPEND_METADATA_NOT_MONOTONIC", f"Observation {revision.observation_id} is not a schema-stable strict append")
        expected_previous = revision.sha256
        previous_size = revision.original_size
        previous_count = revision.record_count
        expected_generation += 1
        previous_id = revision.observation_id

    if head.observation_count != expected_generation:
        return _quarantine(
            "OBSERVATION_GENERATION_MISMATCH",
            f"Head generation {head.observation_count} != accepted generation plus transition count {expected_generation}",
        )
    if head.header_fingerprint != checkpoint.header_fingerprint:
        return _quarantine("HEADER_CHANGED", "Append candidate header/schema differs from the accepted checkpoint")
    if exact_prefix_matches_checkpoint is not True:
        return _quarantine(
            "ACCEPTED_PREFIX_MISMATCH",
            "The current immutable source does not prove byte-for-byte equality with the accepted DuckDB prefix",
        )
    if head.record_count < checkpoint.record_count:
        return _quarantine("APPEND_RECORD_COUNT_REGRESSION", "Append candidate has fewer complete records than the accepted checkpoint")
    if head.record_count == checkpoint.record_count:
        return AdmissionDecision(
            AdmissionAction.DEFER,
            "APPEND_SUFFIX_NOT_COMPLETE_YET",
            "Source bytes are append-compatible but contain no additional complete data records; retain the old checkpoint and retry after a later observation",
        )
    return AdmissionDecision(
        AdmissionAction.APPEND,
        "VERIFIED_APPEND",
        "All transitions since the accepted cursor are APPEND_ONLY and the current object matches the exact accepted prefix",
    )


def _checkpoint_from_snapshot(
    source_epoch_id: str,
    snapshot: PathSnapshot,
    prefix_sha256: str,
) -> AcceptedCheckpoint:
    if not _valid_sha256(prefix_sha256):
        raise ValueError("accepted prefix digest must be a lowercase SHA-256")
    head = snapshot.head
    if prefix_sha256 != head.sha256:
        raise ValueError("accepted prefix digest must equal the fully accepted current source object's SHA-256")
    return AcceptedCheckpoint(
        source_epoch_id=source_epoch_id,
        source_object_id=head.source_object_id,
        sha256=head.sha256,
        original_size=head.original_size,
        record_count=head.record_count,
        header_fingerprint=head.header_fingerprint,
        prefix_sha256=prefix_sha256,
        accepted_observation_id=head.observation_id,
        accepted_observation_count=head.observation_count,
    )


def _load_checkpoint(
    db: duckdb.DuckDBPyConnection,
    source_epoch_id: str,
) -> AcceptedCheckpoint | None:
    row = db.execute(
        """
        SELECT source_epoch_id, source_object_id, source_sha256, original_size,
               record_count, header_fingerprint, prefix_sha256,
               accepted_observation_id, accepted_observation_count
        FROM source_path_checkpoints WHERE source_epoch_id=?
        """,
        (source_epoch_id,),
    ).fetchone()
    if row is None:
        return None
    return AcceptedCheckpoint(*row)


def _load_control(
    db: duckdb.DuckDBPyConnection,
    key: SourcePathKey,
) -> tuple[str | None, str, str | None, int] | None:
    row = db.execute(
        """
        SELECT active_source_epoch_id, state, active_quarantine_event_id,
               last_observed_observation_id
        FROM source_path_control
        WHERE source_namespace=? AND run_id=? AND source_relative_path=?
        """,
        _key_tuple(key),
    ).fetchone()
    return row



def _validate_persisted_checkpoint(
    checkpoint: AcceptedCheckpoint,
    expected_epoch_id: str,
) -> None:
    if (
        checkpoint.source_epoch_id != expected_epoch_id
        or not _valid_object_id(checkpoint.source_object_id)
        or not _valid_sha256(checkpoint.sha256)
        or not _valid_sha256(checkpoint.prefix_sha256)
        or not isinstance(checkpoint.original_size, int)
        or isinstance(checkpoint.original_size, bool)
        or checkpoint.original_size <= 0
        or not isinstance(checkpoint.record_count, int)
        or isinstance(checkpoint.record_count, bool)
        or checkpoint.record_count < 0
        or not isinstance(checkpoint.header_fingerprint, str)
        or not checkpoint.header_fingerprint
        or not isinstance(checkpoint.accepted_observation_id, int)
        or isinstance(checkpoint.accepted_observation_id, bool)
        or checkpoint.accepted_observation_id <= 0
        or not isinstance(checkpoint.accepted_observation_count, int)
        or isinstance(checkpoint.accepted_observation_count, bool)
        or checkpoint.accepted_observation_count <= 0
    ):
        raise SourceAdmissionStateError(
            "persisted source checkpoint is malformed or belongs to another source epoch"
        )


def read_source_path_state(
    db: duckdb.DuckDBPyConnection,
    key: SourcePathKey,
) -> SourcePathState:
    """Read one consistent public control/checkpoint snapshot without initializing state.

    The caller must invoke this outside another DuckDB transaction. It never
    creates tables, clears quarantine, repairs state, or changes checkpoints.
    """
    if not isinstance(key, SourcePathKey):
        raise TypeError("key must be a SourcePathKey")
    try:
        validate_source_key(key)
    except SourceContractError as exc:
        raise ValueError(f"source key is outside the explicit CSV allow-list: {exc}") from exc

    with _transaction(db):
        control = _load_control(db, key)
        if control is None:
            historical = db.execute(
                """
                SELECT 1 FROM source_path_epochs
                WHERE source_namespace=? AND run_id=? AND source_relative_path=?
                UNION ALL
                SELECT 1 FROM source_admission_events
                WHERE source_namespace=? AND run_id=? AND source_relative_path=?
                LIMIT 1
                """,
                (*_key_tuple(key), *_key_tuple(key)),
            ).fetchone()
            if historical is not None:
                raise SourceAdmissionStateError(
                    "source control is missing while epoch or admission-event history exists"
                )
            return SourcePathState("UNSEEN", None, None, None, None)

        active_epoch_id, state, quarantine_event_id, last_observed_id = control
        if (
            last_observed_id is None
            or not isinstance(last_observed_id, int)
            or isinstance(last_observed_id, bool)
            or last_observed_id < 0
        ):
            raise SourceAdmissionStateError("source control has an invalid observation cursor")
        if state not in {"ACTIVE", "QUARANTINED"}:
            raise SourceAdmissionStateError(f"source control has an unsupported state: {state!r}")

        active_rows = db.execute(
            """
            SELECT source_epoch_id FROM source_path_epochs
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
              AND state='ACTIVE'
            ORDER BY source_epoch_id
            LIMIT 2
            """,
            _key_tuple(key),
        ).fetchall()
        active_ids = [row[0] for row in active_rows]
        if len(active_ids) > 1:
            raise SourceAdmissionStateError("source path has multiple active epochs")

        checkpoint = None
        if active_epoch_id is None:
            if active_ids:
                raise SourceAdmissionStateError(
                    "source control omits an epoch that remains active"
                )
        else:
            if active_ids != [active_epoch_id]:
                raise SourceAdmissionStateError(
                    "source control and active source epoch disagree"
                )
            epoch = db.execute(
                """
                SELECT state, source_namespace, run_id, source_relative_path
                FROM source_path_epochs WHERE source_epoch_id=?
                """,
                (active_epoch_id,),
            ).fetchall()
            if len(epoch) != 1 or tuple(epoch[0]) != (
                "ACTIVE", *_key_tuple(key)
            ):
                raise SourceAdmissionStateError(
                    "active source epoch is missing or bound to another source path"
                )
            checkpoint = _load_checkpoint(db, active_epoch_id)
            if checkpoint is None:
                raise SourceAdmissionStateError(
                    "active source epoch has no accepted checkpoint"
                )
            _validate_persisted_checkpoint(checkpoint, active_epoch_id)

        if state == "ACTIVE":
            if active_epoch_id is None or quarantine_event_id is not None or checkpoint is None:
                raise SourceAdmissionStateError(
                    "ACTIVE source control requires one active epoch/checkpoint and no quarantine event"
                )
            if last_observed_id != checkpoint.accepted_observation_id:
                raise SourceAdmissionStateError(
                    "ACTIVE source control cursor differs from its accepted checkpoint"
                )
        else:
            if (
                not isinstance(quarantine_event_id, str)
                or not quarantine_event_id.strip()
            ):
                raise SourceAdmissionStateError(
                    "QUARANTINED source control has no active quarantine event ID"
                )
            event = db.execute(
                """
                SELECT event_type, source_namespace, run_id, source_relative_path,
                       source_epoch_id
                FROM source_admission_events WHERE decision_id=?
                """,
                (quarantine_event_id,),
            ).fetchall()
            if len(event) != 1 or tuple(event[0]) != (
                "QUARANTINED", *_key_tuple(key), active_epoch_id
            ):
                raise SourceAdmissionStateError(
                    "active quarantine event is missing or belongs to another source path/epoch"
                )
            if checkpoint is not None and last_observed_id < checkpoint.accepted_observation_id:
                raise SourceAdmissionStateError(
                    "QUARANTINED source control cursor regresses behind its accepted checkpoint"
                )

        return SourcePathState(
            state,
            active_epoch_id,
            quarantine_event_id,
            last_observed_id,
            checkpoint,
        )


def _insert_event(
    db: duckdb.DuckDBPyConnection,
    *,
    decision_id: str,
    event_type: str,
    key: SourcePathKey,
    source_epoch_id: str | None,
    snapshot: PathSnapshot,
    reason_code: str,
    detail: str,
    prior_quarantine_event_id: str | None = None,
    operator_id: str | None = None,
    operator_reason: str | None = None,
    evidence_json: str | None = None,
) -> None:
    raw_relationship = snapshot.observations[-1].relationship if snapshot.observations else None
    relationship = raw_relationship if isinstance(raw_relationship, str) else None
    object_id = snapshot.head.source_object_id if isinstance(snapshot.head.source_object_id, str) else None
    observation_id = _safe_observation_id(snapshot.head.observation_id)
    db.execute(
        """
        INSERT INTO source_admission_events
        (decision_id, event_type, source_namespace, run_id, source_relative_path,
         source_epoch_id, observed_observation_id, source_object_id,
         observed_relationship, reason_code, detail, prior_quarantine_event_id,
         operator_id, operator_reason, evidence_json, ruleset_version, occurred_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            decision_id, event_type, *_key_tuple(key), source_epoch_id,
            observation_id, object_id,
            relationship, reason_code, detail, prior_quarantine_event_id,
            operator_id, operator_reason, evidence_json, STATE_RULESET_VERSION,
            _now_utc_naive(),
        ),
    )


def _persist_quarantine(
    db: duckdb.DuckDBPyConnection,
    key: SourcePathKey,
    snapshot: PathSnapshot,
    decision: AdmissionDecision,
    decision_id: str,
    control: tuple[str | None, str, str | None, int] | None,
) -> AdmissionResult:
    if control is not None and control[1] == "QUARANTINED":
        return AdmissionResult(
            AdmissionAction.BLOCKED,
            "SOURCE_ALREADY_QUARANTINED",
            "Existing quarantine remains active; repeated scans do not append duplicate quarantine events",
            control[0],
            control[2],
        )
    active_epoch_id = control[0] if control else None
    _insert_event(
        db,
        decision_id=decision_id,
        event_type="QUARANTINED",
        key=key,
        source_epoch_id=active_epoch_id,
        snapshot=snapshot,
        reason_code=decision.reason_code,
        detail=decision.detail,
    )
    values = (
        *_key_tuple(key), active_epoch_id, "QUARANTINED", decision_id,
        _safe_observation_id(snapshot.head.observation_id), _now_utc_naive(),
    )
    db.execute(
        """
        INSERT INTO source_path_control
        (source_namespace, run_id, source_relative_path, active_source_epoch_id,
         state, active_quarantine_event_id, last_observed_observation_id, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (source_namespace, run_id, source_relative_path) DO UPDATE SET
            state='QUARANTINED',
            active_quarantine_event_id=excluded.active_quarantine_event_id,
            last_observed_observation_id=excluded.last_observed_observation_id,
            updated_at=excluded.updated_at
        """,
        values,
    )
    return AdmissionResult(
        AdmissionAction.QUARANTINE,
        decision.reason_code,
        decision.detail,
        active_epoch_id,
        decision_id,
    )


def _fact_write_context(
    key: SourcePathKey,
    snapshot: PathSnapshot,
    verified_source: VerifiedTickSource,
    *,
    action: str,
    source_epoch_id: str,
    previous_checkpoint: AcceptedCheckpoint | None,
) -> FactWriteContext:
    if not isinstance(verified_source, VerifiedTickSource):
        raise ValueError("verified_source must come from a successful catalogue snapshot")
    head = snapshot.head
    if (
        head.archive_verified is not True
        or verified_source.source_object_id != head.source_object_id
        or verified_source.sha256 != head.sha256
        or verified_source.original_size != head.original_size
        or verified_source.complete_record_count != head.record_count
        or verified_source.header_fingerprint != head.header_fingerprint
    ):
        raise ValueError("verified archive descriptor does not match the selected observed head")

    previous_count = previous_checkpoint.record_count if previous_checkpoint else 0
    previous_size = previous_checkpoint.original_size if previous_checkpoint else 0
    previous_prefix = previous_checkpoint.prefix_sha256 if previous_checkpoint else None
    if previous_count > verified_source.complete_record_count:
        raise ValueError("accepted checkpoint record count exceeds the verified source head")

    return FactWriteContext(
        action=action,
        key=key,
        source_epoch_id=source_epoch_id,
        verified_source=verified_source,
        previous_accepted_record_count=previous_count,
        previous_accepted_original_size=previous_size,
        previous_accepted_prefix_sha256=previous_prefix,
        expected_ordinal_start=previous_count + 1,
        expected_ordinal_end=verified_source.complete_record_count,
    )


def _validate_fact_write_result(
    result: FactWriteResult,
    context: FactWriteContext,
) -> None:
    if not isinstance(result, FactWriteResult):
        raise TypeError("fact writer must return a FactWriteResult")
    source = context.verified_source
    expected_identity = (
        context.source_epoch_id,
        source.source_object_id,
        source.sha256,
        source.original_size,
        source.header_fingerprint,
        source.complete_record_count,
    )
    actual_identity = (
        result.source_epoch_id,
        result.source_object_id,
        result.source_sha256,
        result.original_size,
        result.header_fingerprint,
        result.complete_record_count,
    )
    if actual_identity != expected_identity:
        raise ValueError("fact writer result provenance does not match its write context")

    if (
        not isinstance(result.original_size, int)
        or isinstance(result.original_size, bool)
        or not isinstance(result.complete_record_count, int)
        or isinstance(result.complete_record_count, bool)
    ):
        raise ValueError("fact writer result contains invalid source-size/count types")

    count_fields = (
        result.occurrence_count,
        result.accepted_count,
        result.degraded_count,
        result.rejected_count,
        result.fact_count,
    )
    if any(
        not isinstance(value, int) or isinstance(value, bool) or value < 0
        for value in count_fields
    ):
        raise ValueError("fact writer result contains invalid occurrence/fact counts")

    expected_count = context.expected_occurrence_count
    if result.occurrence_count != expected_count:
        raise ValueError(
            f"fact writer occurrence count mismatch: expected={expected_count} "
            f"actual={result.occurrence_count}"
        )
    if result.accepted_count + result.degraded_count + result.rejected_count != expected_count:
        raise ValueError("fact writer quality counts do not account for every expected occurrence")
    if result.fact_count != result.accepted_count + result.degraded_count:
        raise ValueError("fact writer fact count does not equal ACCEPTED plus DEGRADED occurrences")

    if expected_count == 0:
        expected_range = (None, None)
    else:
        expected_range = (context.expected_ordinal_start, context.expected_ordinal_end)
        if any(
            not isinstance(value, int) or isinstance(value, bool)
            for value in (
                result.committed_ordinal_start,
                result.committed_ordinal_end,
            )
        ):
            raise ValueError("fact writer committed ordinal range must use integer ordinals")
    if (result.committed_ordinal_start, result.committed_ordinal_end) != expected_range:
        raise ValueError("fact writer committed ordinal range does not match the expected range")


def apply_snapshot(
    db: duckdb.DuckDBPyConnection,
    key: SourcePathKey,
    snapshot: PathSnapshot,
    *,
    exact_prefix_matches_checkpoint: bool | None,
    accepted_prefix_sha256: str | None,
    decision_id: str,
    source_epoch_id: str | None = None,
    verified_source: VerifiedTickSource | None = None,
    write_facts: FactWriter | None = None,
) -> AdmissionResult:
    """Evaluate and atomically persist one candidate snapshot.

    write_facts is an in-transaction hook for the later normalized loader. It
    is primarily used here to prove that facts and checkpoints cannot diverge.
    """
    if not isinstance(decision_id, str) or not decision_id.strip():
        raise ValueError("decision_id must be non-empty")
    if not _scope_matches_key(key, snapshot):
        return AdmissionResult(
            AdmissionAction.REJECTED_SCOPE,
            "SOURCE_SCOPE_NOT_ALLOWED",
            "Only LIVE / HFMarketsKE-Live2 / XAUUSD may enter this research path",
        )
    with _transaction(db):
        control = _load_control(db, key)
        checkpoint = None
        if control is not None and control[0] is not None:
            checkpoint = _load_checkpoint(db, control[0])

        if control is not None and control[1] == "QUARANTINED":
            return AdmissionResult(
                AdmissionAction.BLOCKED,
                "SOURCE_ALREADY_QUARANTINED",
                "Persistent quarantine requires explicit reconciliation",
                control[0],
                control[2],
            )

        if control is None:
            prior_epochs = db.execute(
                """
                SELECT source_epoch_id, state FROM source_path_epochs
                WHERE source_namespace=? AND run_id=? AND source_relative_path=?
                """,
                _key_tuple(key),
            ).fetchall()
            prior_events = db.execute(
                """
                SELECT COUNT(*) FROM source_admission_events
                WHERE source_namespace=? AND run_id=? AND source_relative_path=?
                """,
                _key_tuple(key),
            ).fetchone()[0]
            if prior_epochs or prior_events:
                active_epochs = [row[0] for row in prior_epochs if row[1] == "ACTIVE"]
                synthetic_control = (
                    (active_epochs[0] if len(active_epochs) == 1 else None),
                    "ACTIVE",
                    None,
                    0,
                )
                decision = _quarantine(
                    "DUCKDB_CONTROL_MISSING",
                    "DuckDB source control is missing while prior epoch/event history exists",
                )
                return _persist_quarantine(db, key, snapshot, decision, decision_id, synthetic_control)

        active_epochs = db.execute(
            """
            SELECT source_epoch_id FROM source_path_epochs
            WHERE source_namespace=? AND run_id=? AND source_relative_path=? AND state='ACTIVE'
            ORDER BY source_epoch_id
            """,
            _key_tuple(key),
        ).fetchall()
        active_epoch_ids = [row[0] for row in active_epochs]
        expected_active_ids = (
            [control[0]] if control is not None and control[1] == "ACTIVE" and control[0] is not None
            else []
        )
        inconsistent_state = (
            (checkpoint is None and control is not None and control[0] is not None)
            or (checkpoint is not None and (control is None or control[1] != "ACTIVE" or control[0] != checkpoint.source_epoch_id))
            or (control is not None and control[1] == "ACTIVE" and checkpoint is None)
            or (active_epoch_ids != expected_active_ids)
        )
        if inconsistent_state:
            decision = _quarantine(
                "DUCKDB_STATE_INCONSISTENT",
                "DuckDB source control and accepted checkpoint do not identify the same active epoch",
            )
            return _persist_quarantine(db, key, snapshot, decision, decision_id, control)

        decision = evaluate_source_path(
            snapshot,
            checkpoint,
            exact_prefix_matches_checkpoint=exact_prefix_matches_checkpoint,
            quarantined=False,
        )
        if decision.action == AdmissionAction.REJECTED_SCOPE:
            return AdmissionResult(decision.action, decision.reason_code, decision.detail)
        if decision.action == AdmissionAction.BLOCKED:
            return AdmissionResult(decision.action, decision.reason_code, decision.detail, control[0] if control else None, control[2] if control else None)
        if decision.action == AdmissionAction.QUARANTINE:
            return _persist_quarantine(db, key, snapshot, decision, decision_id, control)
        if decision.action in {AdmissionAction.NOOP, AdmissionAction.DEFER}:
            return AdmissionResult(
                decision.action, decision.reason_code, decision.detail,
                checkpoint.source_epoch_id if checkpoint else None,
            )
        if decision.action in {AdmissionAction.BASELINE, AdmissionAction.APPEND} and write_facts is None:
            decision = _quarantine(
                "FACT_WRITER_REQUIRED",
                "A baseline/append cannot advance the accepted checkpoint without writing its facts in the same DuckDB transaction",
            )
            return _persist_quarantine(db, key, snapshot, decision, decision_id, control)
        if decision.action in {AdmissionAction.BASELINE, AdmissionAction.APPEND} and verified_source is None:
            decision = _quarantine(
                "VERIFIED_SOURCE_REQUIRED",
                "A baseline/append requires the verified immutable archive descriptor from catalogue_snapshot",
            )
            return _persist_quarantine(db, key, snapshot, decision, decision_id, control)

        if accepted_prefix_sha256 is None or not _valid_sha256(accepted_prefix_sha256):
            decision = _quarantine(
                "ACCEPTED_PREFIX_DIGEST_MISSING",
                "A baseline/append cannot commit without the SHA-256 of its accepted raw-byte prefix",
            )
            return _persist_quarantine(db, key, snapshot, decision, decision_id, control)
        if accepted_prefix_sha256 != snapshot.head.sha256:
            decision = _quarantine(
                "ACCEPTED_PREFIX_DIGEST_MISMATCH",
                "The newly accepted byte prefix must hash to the current immutable source object's SHA-256",
            )
            return _persist_quarantine(db, key, snapshot, decision, decision_id, control)

        if decision.action == AdmissionAction.BASELINE:
            epoch_id = source_epoch_id or str(uuid.uuid4())
            if control is not None:
                decision = _quarantine(
                    "BASELINE_CONTROL_ALREADY_EXISTS",
                    "A new baseline cannot replace an existing source control row; explicit reconciliation is required",
                )
                return _persist_quarantine(db, key, snapshot, decision, decision_id, control)
            accepted = _checkpoint_from_snapshot(epoch_id, snapshot, accepted_prefix_sha256)
            now = _now_utc_naive()
            db.execute(
                """
                INSERT INTO source_path_epochs
                (source_epoch_id, source_namespace, run_id, source_relative_path,
                 state, opening_decision_id, opened_at)
                VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)
                """,
                (epoch_id, *_key_tuple(key), decision_id, now),
            )
            db.execute(
                """
                INSERT INTO source_path_checkpoints
                (source_epoch_id, source_object_id, source_sha256, original_size,
                 record_count, header_fingerprint, prefix_sha256,
                 accepted_observation_id, accepted_observation_count, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    accepted.source_epoch_id, accepted.source_object_id, accepted.sha256,
                    accepted.original_size, accepted.record_count, accepted.header_fingerprint,
                    accepted.prefix_sha256, accepted.accepted_observation_id,
                    accepted.accepted_observation_count, now,
                ),
            )
            db.execute(
                """
                INSERT INTO source_path_control
                (source_namespace, run_id, source_relative_path, active_source_epoch_id,
                 state, active_quarantine_event_id, last_observed_observation_id, updated_at)
                VALUES (?, ?, ?, ?, 'ACTIVE', NULL, ?, ?)
                """,
                (*_key_tuple(key), epoch_id, snapshot.head.observation_id, now),
            )
            _insert_event(
                db,
                decision_id=decision_id,
                event_type="BASELINE_ACCEPTED",
                key=key,
                source_epoch_id=epoch_id,
                snapshot=snapshot,
                reason_code=decision.reason_code,
                detail=decision.detail,
            )
            if write_facts is not None:
                context = _fact_write_context(
                    key, snapshot, verified_source,
                    action="BASELINE",
                    source_epoch_id=epoch_id,
                    previous_checkpoint=None,
                )
                _validate_fact_write_result(write_facts(db, context), context)
            return AdmissionResult(decision.action, decision.reason_code, decision.detail, epoch_id)

        if decision.action == AdmissionAction.APPEND:
            if checkpoint is None or control is None:
                raise RuntimeError("APPEND decision requires an active accepted checkpoint")
            accepted = _checkpoint_from_snapshot(checkpoint.source_epoch_id, snapshot, accepted_prefix_sha256)
            now = _now_utc_naive()
            if write_facts is not None:
                context = _fact_write_context(
                    key, snapshot, verified_source,
                    action="APPEND",
                    source_epoch_id=checkpoint.source_epoch_id,
                    previous_checkpoint=checkpoint,
                )
                _validate_fact_write_result(write_facts(db, context), context)
            db.execute(
                """
                UPDATE source_path_checkpoints
                SET source_object_id=?, source_sha256=?, original_size=?, record_count=?,
                    header_fingerprint=?, prefix_sha256=?, accepted_observation_id=?,
                    accepted_observation_count=?, updated_at=?
                WHERE source_epoch_id=?
                """,
                (
                    accepted.source_object_id, accepted.sha256, accepted.original_size,
                    accepted.record_count, accepted.header_fingerprint, accepted.prefix_sha256,
                    accepted.accepted_observation_id, accepted.accepted_observation_count,
                    now, accepted.source_epoch_id,
                ),
            )
            _insert_event(
                db,
                decision_id=decision_id,
                event_type="APPEND_ACCEPTED",
                key=key,
                source_epoch_id=checkpoint.source_epoch_id,
                snapshot=snapshot,
                reason_code=decision.reason_code,
                detail=decision.detail,
            )
            db.execute(
                """
                UPDATE source_path_control SET last_observed_observation_id=?, updated_at=?
                WHERE source_namespace=? AND run_id=? AND source_relative_path=?
                """,
                (snapshot.head.observation_id, now, *_key_tuple(key)),
            )
            return AdmissionResult(decision.action, decision.reason_code, decision.detail, checkpoint.source_epoch_id)

        raise RuntimeError(f"Unhandled admission action {decision.action}")



def apply_catalogue_failure(
    db: duckdb.DuckDBPyConnection,
    key: SourcePathKey,
    *,
    decision_id: str,
    reason_code: str,
    detail: str,
    observed_observation_id: int | None = None,
    source_object_id: str | None = None,
    observed_relationship: str | None = None,
) -> AdmissionResult:
    """Persist an integrity quarantine when no honest PathSnapshot can be built.

    This path deliberately accepts no synthetic ObservedHead. Nullable event
    fields are used when catalogue corruption means the observed cursor/object
    cannot be trusted. Existing accepted epochs/checkpoints are left untouched.
    """
    if not isinstance(decision_id, str) or not decision_id.strip():
        raise ValueError("decision_id must be non-empty")
    if not isinstance(reason_code, str) or not reason_code.strip():
        raise ValueError("reason_code must be non-empty")
    if not isinstance(detail, str) or not detail.strip():
        raise ValueError("detail must be non-empty")
    if not isinstance(key, SourcePathKey):
        raise TypeError("key must be a SourcePathKey")
    run_parts = key.run_id.split("|")
    if (
        len(run_parts) != 3
        or run_parts[0] != EXPECTED_ACCOUNT_MODE
        or run_parts[1] != EXPECTED_SERVER
        or not run_parts[2]
    ):
        return AdmissionResult(
            AdmissionAction.REJECTED_SCOPE,
            "SOURCE_SCOPE_NOT_ALLOWED",
            "Catalogue failure is outside LIVE / HFMarketsKE-Live2",
        )
    try:
        validate_source_key(key)
    except SourceContractError as exc:
        return AdmissionResult(
            AdmissionAction.REJECTED_SCOPE,
            "SOURCE_PATH_NOT_ALLOWED",
            f"Catalogue failure path is not a registered exact-scope CSV source: {exc}",
        )
    if observed_observation_id is not None and (
        not isinstance(observed_observation_id, int)
        or isinstance(observed_observation_id, bool)
        or observed_observation_id <= 0
    ):
        observed_observation_id = None
    if not isinstance(source_object_id, str) or not source_object_id.strip():
        source_object_id = None
    if not isinstance(observed_relationship, str) or not observed_relationship.strip():
        observed_relationship = None

    with _transaction(db):
        control = _load_control(db, key)
        if control is not None and control[1] == "QUARANTINED":
            return AdmissionResult(
                AdmissionAction.BLOCKED,
                "SOURCE_ALREADY_QUARANTINED",
                "Existing quarantine remains active; repeated scans do not append duplicate quarantine events",
                control[0],
                control[2],
            )

        if control is not None:
            active_epoch_id = control[0]
            last_observed_id = control[3]
        else:
            active_rows = db.execute(
                """
                SELECT source_epoch_id FROM source_path_epochs
                WHERE source_namespace=? AND run_id=? AND source_relative_path=? AND state='ACTIVE'
                ORDER BY source_epoch_id
                """,
                _key_tuple(key),
            ).fetchall()
            if len(active_rows) > 1:
                raise RuntimeError(
                    "DuckDB has multiple active epochs for this source path; "
                    "catalogue quarantine cannot safely choose one"
                )
            active_epoch_id = active_rows[0][0] if active_rows else None
            last_observed_id = 0

        existing = db.execute(
            """
            SELECT event_type, source_namespace, run_id, source_relative_path,
                   source_epoch_id, observed_observation_id, source_object_id,
                   observed_relationship, reason_code, detail
            FROM source_admission_events WHERE decision_id=?
            """,
            (decision_id,),
        ).fetchone()
        expected = (
            "QUARANTINED", *_key_tuple(key), active_epoch_id,
            observed_observation_id, source_object_id, observed_relationship,
            reason_code, detail,
        )
        if existing is not None:
            if tuple(existing) != expected:
                raise ValueError("decision_id already exists with different catalogue-failure evidence")
            return AdmissionResult(
                AdmissionAction.NOOP,
                "CATALOGUE_FAILURE_ALREADY_RECORDED",
                "The same catalogue-integrity quarantine was already committed",
                active_epoch_id,
                decision_id,
            )

        now = _now_utc_naive()
        db.execute(
            """
            INSERT INTO source_admission_events
            (decision_id, event_type, source_namespace, run_id, source_relative_path,
             source_epoch_id, observed_observation_id, source_object_id,
             observed_relationship, reason_code, detail, prior_quarantine_event_id,
             operator_id, operator_reason, evidence_json, ruleset_version, occurred_at)
            VALUES (?, 'QUARANTINED', ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?, ?)
            """,
            (
                decision_id, *_key_tuple(key), active_epoch_id,
                observed_observation_id, source_object_id, observed_relationship,
                reason_code, detail, STATE_RULESET_VERSION, now,
            ),
        )
        db.execute(
            """
            INSERT INTO source_path_control
            (source_namespace, run_id, source_relative_path, active_source_epoch_id,
             state, active_quarantine_event_id, last_observed_observation_id, updated_at)
            VALUES (?, ?, ?, ?, 'QUARANTINED', ?, ?, ?)
            ON CONFLICT (source_namespace, run_id, source_relative_path) DO UPDATE SET
                active_source_epoch_id=COALESCE(
                    source_path_control.active_source_epoch_id,
                    excluded.active_source_epoch_id
                ),
                state='QUARANTINED',
                active_quarantine_event_id=excluded.active_quarantine_event_id,
                last_observed_observation_id=source_path_control.last_observed_observation_id,
                updated_at=excluded.updated_at
            """,
            (*_key_tuple(key), active_epoch_id, decision_id, last_observed_id, now),
        )
        return AdmissionResult(
            AdmissionAction.QUARANTINE,
            reason_code,
            detail,
            active_epoch_id,
            decision_id,
        )


# Explicit name for worker callers: only integrity-classified catalogue failures
# may be routed here. CatalogueUnavailableError and transient I/O failures must
# never be converted into persistent source quarantine.
apply_catalogue_integrity_failure = apply_catalogue_failure


def _validate_reconciliation_snapshot(snapshot: PathSnapshot) -> None:
    if not _scope_matches(snapshot):
        raise ValueError("Reconciliation source is outside LIVE / HFMarketsKE-Live2 / XAUUSD")
    head = snapshot.head
    if (
        not isinstance(head.observation_id, int) or isinstance(head.observation_id, bool) or head.observation_id <= 0
        or not isinstance(head.observation_count, int) or isinstance(head.observation_count, bool) or head.observation_count <= 0
        or not _valid_object_id(head.source_object_id)
        or not _valid_sha256(head.sha256)
        or not isinstance(head.original_size, int) or isinstance(head.original_size, bool) or head.original_size <= 0
        or not isinstance(head.record_count, int) or isinstance(head.record_count, bool) or head.record_count < 0
        or not isinstance(head.header_fingerprint, str) or not head.header_fingerprint
        or head.archive_verified is not True
    ):
        raise ValueError("Reconciliation requires a verified current observed head")
    if not snapshot.observations or not _head_matches_revision(head, snapshot.observations[-1]):
        raise ValueError("Reconciliation snapshot does not prove the current head's observation identity")
    if head.observation_count != len(snapshot.observations):
        raise ValueError("Reconciliation snapshot does not contain the complete path observation history")
    ids = [item.observation_id for item in snapshot.observations]
    if (
        any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in ids)
        or ids != sorted(set(ids))
    ):
        raise ValueError("Reconciliation observation history is not strictly ordered positive integers")


def reconcile_quarantine(
    db: duckdb.DuckDBPyConnection,
    key: SourcePathKey,
    snapshot: PathSnapshot,
    *,
    accepted_prefix_sha256: str,
    decision_id: str,
    operator_id: str,
    reason: str,
    evidence_refs: tuple[str, ...],
    prior_quarantine_event_id: str,
    source_epoch_id: str | None = None,
    verified_source: VerifiedTickSource | None = None,
    write_facts: FactWriter | None = None,
) -> AdmissionResult:
    """Explicitly rebase the selected current observed head into a new epoch."""
    if (
        not isinstance(decision_id, str) or not decision_id.strip()
        or not isinstance(operator_id, str) or not operator_id.strip()
        or not isinstance(reason, str) or not reason.strip()
    ):
        raise ValueError("decision_id, operator_id and reason must be non-empty")
    if write_facts is None:
        raise ValueError("reconciliation requires a fact writer in the same DuckDB transaction")
    if verified_source is None:
        raise ValueError("reconciliation requires a verified immutable archive descriptor")
    if isinstance(evidence_refs, str) or not evidence_refs or any(not isinstance(item, str) or not item.strip() for item in evidence_refs):
        raise ValueError("evidence_refs must contain at least one non-empty reference")
    if not _valid_sha256(accepted_prefix_sha256):
        raise ValueError("accepted_prefix_sha256 must be a lowercase SHA-256")
    if accepted_prefix_sha256 != snapshot.head.sha256:
        raise ValueError("reconciliation accepted-prefix digest must equal the selected current head SHA-256")
    if source_epoch_id is not None and (not isinstance(source_epoch_id, str) or not source_epoch_id.strip()):
        raise ValueError("source_epoch_id must be non-empty when supplied")
    if not _scope_matches_key(key, snapshot):
        raise ValueError("Reconciliation source key is outside LIVE / HFMarketsKE-Live2")
    _validate_reconciliation_snapshot(snapshot)
    evidence_json = json.dumps(list(evidence_refs), ensure_ascii=False, separators=(",", ":"))

    with _transaction(db):
        prior = db.execute(
            """
            SELECT event_type, source_namespace, run_id, source_relative_path,
                   source_epoch_id, source_object_id, operator_id, operator_reason,
                   evidence_json, prior_quarantine_event_id
            FROM source_admission_events WHERE decision_id=?
            """,
            (decision_id,),
        ).fetchone()
        if prior is not None:
            expected = (
                "RECONCILED", *_key_tuple(key), snapshot.head.source_object_id,
                operator_id, reason, evidence_json, prior_quarantine_event_id,
            )
            actual = (
                prior[0], prior[1], prior[2], prior[3], prior[5], prior[6],
                prior[7], prior[8], prior[9],
            )
            if actual != expected:
                raise ValueError("decision_id already exists with different reconciliation evidence")
            if source_epoch_id is not None and prior[4] != source_epoch_id:
                raise ValueError("decision_id retry does not match its committed source epoch")
            prior_checkpoint = _load_checkpoint(db, prior[4])
            if prior_checkpoint is None or prior_checkpoint.prefix_sha256 != accepted_prefix_sha256:
                raise ValueError("decision_id retry does not match its committed accepted prefix")
            return AdmissionResult(
                AdmissionAction.NOOP,
                "RECONCILIATION_ALREADY_COMMITTED",
                "The same reconciliation decision was already committed",
                prior[4],
            )

        control = _load_control(db, key)
        if control is None or control[1] != "QUARANTINED":
            raise ValueError("Source path is not quarantined")
        if control[2] != prior_quarantine_event_id:
            raise ValueError("prior_quarantine_event_id does not match active quarantine")

        quarantine = db.execute(
            """
            SELECT event_type, source_namespace, run_id, source_relative_path
            FROM source_admission_events WHERE decision_id=?
            """,
            (prior_quarantine_event_id,),
        ).fetchone()
        if quarantine != ("QUARANTINED", *_key_tuple(key)):
            raise ValueError("Referenced quarantine event does not belong to this source path")

        old_epoch_id = control[0]
        active_for_path = db.execute(
            """
            SELECT source_epoch_id FROM source_path_epochs
            WHERE source_namespace=? AND run_id=? AND source_relative_path=? AND state='ACTIVE'
            ORDER BY source_epoch_id
            """,
            _key_tuple(key),
        ).fetchall()
        expected_active = [old_epoch_id] if old_epoch_id is not None else []
        if [row[0] for row in active_for_path] != expected_active:
            raise ValueError("Source path has an orphaned or ambiguous active epoch; reconciliation cannot safely release it")
        now = _now_utc_naive()
        if old_epoch_id is not None:
            old = db.execute(
                "SELECT state FROM source_path_epochs WHERE source_epoch_id=?",
                (old_epoch_id,),
            ).fetchone()
            if old is None or old[0] != "ACTIVE":
                raise ValueError("Active source epoch is missing or already closed")
            db.execute(
                """
                UPDATE source_path_epochs SET state='CLOSED',
                    closing_decision_id=?, closed_at=?
                WHERE source_epoch_id=?
                """,
                (decision_id, now, old_epoch_id),
            )

        new_epoch_id = source_epoch_id or str(uuid.uuid4())
        accepted = _checkpoint_from_snapshot(new_epoch_id, snapshot, accepted_prefix_sha256)
        db.execute(
            """
            INSERT INTO source_path_epochs
            (source_epoch_id, source_namespace, run_id, source_relative_path,
             state, opening_decision_id, opened_at)
            VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?)
            """,
            (new_epoch_id, *_key_tuple(key), decision_id, now),
        )
        db.execute(
            """
            INSERT INTO source_path_checkpoints
            (source_epoch_id, source_object_id, source_sha256, original_size,
             record_count, header_fingerprint, prefix_sha256,
             accepted_observation_id, accepted_observation_count, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                accepted.source_epoch_id, accepted.source_object_id, accepted.sha256,
                accepted.original_size, accepted.record_count, accepted.header_fingerprint,
                accepted.prefix_sha256, accepted.accepted_observation_id,
                accepted.accepted_observation_count, now,
            ),
        )
        _insert_event(
            db,
            decision_id=decision_id,
            event_type="RECONCILED",
            key=key,
            source_epoch_id=new_epoch_id,
            snapshot=snapshot,
            reason_code="OPERATOR_RECONCILIATION",
            detail="Operator selected the verified current observed head as a new source-epoch baseline",
            prior_quarantine_event_id=prior_quarantine_event_id,
            operator_id=operator_id,
            operator_reason=reason,
            evidence_json=evidence_json,
        )
        db.execute(
            """
            UPDATE source_path_control
            SET active_source_epoch_id=?, state='ACTIVE',
                active_quarantine_event_id=NULL,
                last_observed_observation_id=?, updated_at=?
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
            """,
            (new_epoch_id, snapshot.head.observation_id, now, *_key_tuple(key)),
        )
        if write_facts is not None:
            context = _fact_write_context(
                key, snapshot, verified_source,
                action="RECONCILIATION",
                source_epoch_id=new_epoch_id,
                previous_checkpoint=None,
            )
            _validate_fact_write_result(write_facts(db, context), context)
        return AdmissionResult(
            AdmissionAction.BASELINE,
            "RECONCILED_NEW_SOURCE_EPOCH",
            "Verified current observed head was committed as a new epoch; closed-epoch evidence remains intact",
            new_epoch_id,
        )
