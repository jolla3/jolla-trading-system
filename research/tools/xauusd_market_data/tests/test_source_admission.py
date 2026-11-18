from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

from source_admission import (
    AdmissionAction,
    AcceptedCheckpoint,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
    SourcePathKey,
    VerifiedTickSource,
    FactWriteContext,
    FactWriteResult,
    apply_catalogue_failure,
    apply_snapshot as _apply_snapshot,
    evaluate_source_path,
    initialize_state,
    reconcile_quarantine as _reconcile_quarantine,
)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def revision(
    observation_id: int,
    relationship: str,
    value: str,
    previous: str | None,
    *,
    size: int,
    rows: int,
    verified: bool = True,
    chunk_status: str | None = None,
    header: str = "header-v1",
) -> ObservedRevision:
    source_hash = digest(value)
    return ObservedRevision(
        observation_id=observation_id,
        relationship=relationship,
        source_object_id=f"object-{source_hash[:12]}",
        sha256=source_hash,
        original_size=size,
        record_count=rows,
        header_fingerprint=header,
        previous_sha256=digest(previous) if previous else None,
        archive_verified=verified,
        chunk_validation_status=chunk_status,
    )


def snapshot(
    observations: tuple[ObservedRevision, ...],
    *,
    generation: int | None = None,
    account_mode: str = "LIVE",
    server: str = "HFMarketsKE-Live2",
    symbol: str = "XAUUSD",
    head_verified: bool | None = None,
) -> PathSnapshot:
    if not observations:
        raise ValueError("snapshot helper requires at least one observation")
    last = observations[-1]
    head = ObservedHead(
        observation_id=last.observation_id,
        observation_count=generation if generation is not None else len(observations),
        source_object_id=last.source_object_id,
        sha256=last.sha256,
        original_size=last.original_size,
        record_count=last.record_count,
        header_fingerprint=last.header_fingerprint,
        archive_verified=last.archive_verified if head_verified is None else head_verified,
    )
    return PathSnapshot(
        account_mode=account_mode,
        server=server,
        symbol=symbol,
        observations=observations,
        head=head,
    )


def synthetic_verified_source(source_snapshot: PathSnapshot) -> VerifiedTickSource:
    head = source_snapshot.head
    return VerifiedTickSource(
        archive_root="/tmp/xauusd-admission-synthetic",
        archive_relative_path=f"objects/{head.source_object_id}.csv.gz",
        source_object_id=head.source_object_id,
        sha256=head.sha256,
        original_size=head.original_size,
        complete_record_count=head.record_count,
        observed_record_count=head.record_count,
        header_fingerprint=head.header_fingerprint,
        ends_with_line_terminator=True,
    )


def apply_snapshot(*args, **kwargs):
    if kwargs.get("write_facts") is not None and "verified_source" not in kwargs:
        kwargs["verified_source"] = synthetic_verified_source(args[2])
    return _apply_snapshot(*args, **kwargs)


def reconcile_quarantine(*args, **kwargs):
    if "verified_source" not in kwargs:
        kwargs["verified_source"] = synthetic_verified_source(args[2])
    return _reconcile_quarantine(*args, **kwargs)


def fact_result_for_context(
    context: FactWriteContext,
    *,
    occurrence_count: int | None = None,
    accepted_count: int | None = None,
    degraded_count: int = 0,
    rejected_count: int = 0,
    fact_count: int | None = None,
    source_sha256: str | None = None,
) -> FactWriteResult:
    expected = context.expected_occurrence_count
    observed = expected if occurrence_count is None else occurrence_count
    accepted = observed if accepted_count is None else accepted_count
    facts = accepted + degraded_count if fact_count is None else fact_count
    if observed == 0:
        committed_start = committed_end = None
    else:
        committed_start = context.expected_ordinal_start
        committed_end = context.expected_ordinal_start + observed - 1
    return FactWriteResult(
        source_epoch_id=context.source_epoch_id,
        source_object_id=context.verified_source.source_object_id,
        source_sha256=source_sha256 or context.verified_source.sha256,
        original_size=context.verified_source.original_size,
        header_fingerprint=context.verified_source.header_fingerprint,
        complete_record_count=context.verified_source.complete_record_count,
        committed_ordinal_start=committed_start,
        committed_ordinal_end=committed_end,
        occurrence_count=observed,
        accepted_count=accepted,
        degraded_count=degraded_count,
        rejected_count=rejected_count,
        fact_count=facts,
    )


class SourceAdmissionStateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-admission-")
        self.db_path = Path(self.temp.name) / "admission-test.duckdb"
        self.db = duckdb.connect(str(self.db_path))
        initialize_state(self.db)
        self.db.execute(
            """
            CREATE TABLE test_facts (
                source_epoch_id VARCHAR NOT NULL,
                source_record_number BIGINT NOT NULL,
                payload VARCHAR NOT NULL,
                PRIMARY KEY (source_epoch_id, source_record_number)
            )
            """
        )
        self.key = SourcePathKey(
            "hfm_collector_csv",
            "LIVE|HFMarketsKE-Live2|test-run",
            "ticks_XAUUSD_20261117_10.csv",
        )

    def tearDown(self) -> None:
        self.db.close()
        self.temp.cleanup()

    def make_first_seen(self, *, key: SourcePathKey | None = None) -> PathSnapshot:
        first = revision(10, "FIRST_SEEN", "a", None, size=100, rows=10)
        return snapshot((first,))

    def make_accepted_baseline(self, *, key: SourcePathKey | None = None) -> tuple[str, PathSnapshot]:
        source_key = key or self.key
        initial = self.make_first_seen()
        epoch_id = "epoch-" + source_key.run_id.rsplit("|", 1)[-1]
        result = apply_snapshot(
            self.db,
            source_key,
            initial,
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=initial.head.sha256,
            decision_id="baseline-" + source_key.run_id,
            source_epoch_id=epoch_id,
            write_facts=self.write_fact_range(epoch_id, 1, 10),
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(result.source_epoch_id, epoch_id)
        return epoch_id, initial

    def checkpoint(self, epoch_id: str) -> AcceptedCheckpoint:
        row = self.db.execute(
            """
            SELECT source_epoch_id, source_object_id, source_sha256, original_size,
                   record_count, header_fingerprint, prefix_sha256,
                   accepted_observation_id, accepted_observation_count
            FROM source_path_checkpoints WHERE source_epoch_id=?
            """,
            (epoch_id,),
        ).fetchone()
        self.assertIsNotNone(row)
        return AcceptedCheckpoint(*row)

    def append_snapshot(
        self,
        *,
        observation_id: int = 20,
        relationship: str = "APPEND_ONLY",
        value: str = "b",
        previous: str = "a",
        size: int = 200,
        rows: int = 20,
        verified: bool = True,
        chunk_status: str | None = None,
        generation: int = 2,
    ) -> PathSnapshot:
        item = revision(
            observation_id, relationship, value, previous,
            size=size, rows=rows, verified=verified, chunk_status=chunk_status,
        )
        return snapshot((item,), generation=generation, head_verified=True)

    def write_fact_range(
        self,
        epoch_id: str,
        start: int,
        end: int,
    ):
        def writer(
            db: duckdb.DuckDBPyConnection,
            context: FactWriteContext,
        ) -> FactWriteResult:
            if context.source_epoch_id != epoch_id:
                raise ValueError("test writer epoch does not match context")
            if (context.expected_ordinal_start, context.expected_ordinal_end) != (start, end):
                raise ValueError(
                    "test writer requested range does not match admission context: "
                    f"{context.expected_ordinal_start}-{context.expected_ordinal_end} "
                    f"!= {start}-{end}"
                )
            expected_count = context.expected_occurrence_count
            if expected_count:
                db.executemany(
                    "INSERT INTO test_facts VALUES (?, ?, ?)",
                    [
                        (epoch_id, number, f"row-{number}")
                        for number in range(start, end + 1)
                    ],
                )
            return FactWriteResult(
                source_epoch_id=context.source_epoch_id,
                source_object_id=context.verified_source.source_object_id,
                source_sha256=context.verified_source.sha256,
                original_size=context.verified_source.original_size,
                header_fingerprint=context.verified_source.header_fingerprint,
                complete_record_count=context.verified_source.complete_record_count,
                committed_ordinal_start=start if expected_count else None,
                committed_ordinal_end=end if expected_count else None,
                occurrence_count=expected_count,
                accepted_count=expected_count,
                degraded_count=0,
                rejected_count=0,
                fact_count=expected_count,
            )
        return writer

    def test_first_seen_baseline_and_unchanged_rescan_are_idempotent(self) -> None:
        epoch_id, initial = self.make_accepted_baseline()
        first_events = self.db.execute(
            "SELECT COUNT(*) FROM source_admission_events"
        ).fetchone()[0]
        first_facts = self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0]

        unchanged = PathSnapshot(
            account_mode=initial.account_mode,
            server=initial.server,
            symbol=initial.symbol,
            observations=(),
            head=initial.head,
        )
        result = apply_snapshot(
            self.db,
            self.key,
            unchanged,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=None,
            decision_id="unchanged-rescan-1",
        )

        self.assertEqual(result.action, AdmissionAction.NOOP)
        self.assertEqual(result.source_epoch_id, epoch_id)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0],
            first_events,
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0],
            first_facts,
        )

    def test_unchanged_head_without_exact_prefix_proof_is_quarantined(self) -> None:
        _, initial = self.make_accepted_baseline()
        unchanged = PathSnapshot(
            account_mode=initial.account_mode,
            server=initial.server,
            symbol=initial.symbol,
            observations=(),
            head=initial.head,
        )
        decision = evaluate_source_path(
            unchanged,
            self.checkpoint("epoch-" + self.key.run_id.rsplit("|", 1)[-1]),
            exact_prefix_matches_checkpoint=False,
        )
        self.assertEqual(decision.action, AdmissionAction.QUARANTINE)
        self.assertEqual(decision.reason_code, "ACCEPTED_PREFIX_MISMATCH")

    def test_catalogue_failure_preserves_existing_checkpoint_and_epoch(self) -> None:
        key = SourcePathKey(
            "hfm-mt5-ticks-v1",
            self.key.run_id,
            self.key.source_relative_path,
        )
        epoch_id, _ = self.make_accepted_baseline(key=key)
        checkpoint_before = self.checkpoint(epoch_id)
        facts_before = self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0]
        result = apply_catalogue_failure(
            self.db,
            key,
            decision_id="catalogue-head-disappeared",
            reason_code="OBSERVED_HEAD_MISSING_OR_DUPLICATE",
            detail="source_path_heads row disappeared during catalogue inspection",
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)
        self.assertEqual(result.source_epoch_id, epoch_id)
        self.assertEqual(self.checkpoint(epoch_id), checkpoint_before)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], facts_before)
        control = self.db.execute(
            """
            SELECT active_source_epoch_id, state, last_observed_observation_id
            FROM source_path_control
            WHERE source_namespace=? AND run_id=? AND source_relative_path=?
            """,
            (key.source_namespace, key.run_id, key.source_relative_path),
        ).fetchone()
        self.assertEqual(
            control,
            (epoch_id, "QUARANTINED", checkpoint_before.accepted_observation_id),
        )
        event = self.db.execute(
            """
            SELECT observed_observation_id, source_object_id
            FROM source_admission_events WHERE decision_id=?
            """,
            ("catalogue-head-disappeared",),
        ).fetchone()
        self.assertEqual(event, (None, None))

    def test_accepted_checkpoint_digest_must_match_full_current_head(self) -> None:
        result = apply_snapshot(
            self.db,
            self.key,
            self.make_first_seen(),
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest("not-the-source"),
            decision_id="wrong-baseline-prefix-digest",
            source_epoch_id="wrong-prefix-epoch",
            write_facts=lambda db, context: FactWriteResult(
                source_epoch_id=context.source_epoch_id,
                source_object_id=context.verified_source.source_object_id,
                source_sha256=context.verified_source.sha256,
                original_size=context.verified_source.original_size,
                header_fingerprint=context.verified_source.header_fingerprint,
                complete_record_count=context.verified_source.complete_record_count,
                committed_ordinal_start=1,
                committed_ordinal_end=10,
                occurrence_count=10,
                accepted_count=10,
                degraded_count=0,
                rejected_count=0,
                fact_count=10,
            ),
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)
        self.assertEqual(result.reason_code, "ACCEPTED_PREFIX_DIGEST_MISMATCH")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_epochs").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 0)

    def test_baseline_without_fact_writer_quarantines_instead_of_advancing_checkpoint(self) -> None:
        result = apply_snapshot(
            self.db,
            self.key,
            self.make_first_seen(),
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest("p"),
            decision_id="baseline-without-fact-writer",
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)
        self.assertEqual(result.reason_code, "FACT_WRITER_REQUIRED")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_epochs").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 0)
        self.assertEqual(
            self.db.execute("SELECT state FROM source_path_control").fetchone()[0],
            "QUARANTINED",
        )

    def test_zero_occurrence_writer_result_rolls_back_baseline(self) -> None:
        def zero_writer(
            db: duckdb.DuckDBPyConnection,
            context: FactWriteContext,
        ) -> FactWriteResult:
            return fact_result_for_context(
                context,
                occurrence_count=0,
                accepted_count=0,
                fact_count=0,
            )

        with self.assertRaisesRegex(ValueError, "occurrence count mismatch"):
            apply_snapshot(
                self.db,
                self.key,
                self.make_first_seen(),
                exact_prefix_matches_checkpoint=None,
                accepted_prefix_sha256=self.make_first_seen().head.sha256,
                decision_id="zero-writer-result",
                source_epoch_id="zero-writer-epoch",
                write_facts=zero_writer,
            )

        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_epochs").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_control").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 0)

    def test_short_append_writer_result_rolls_back_checkpoint_and_event(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        checkpoint_before = self.checkpoint(epoch_id)
        facts_before = self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0]
        events_before = self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0]

        def short_writer(
            db: duckdb.DuckDBPyConnection,
            context: FactWriteContext,
        ) -> FactWriteResult:
            return fact_result_for_context(
                context,
                occurrence_count=context.expected_occurrence_count - 1,
                accepted_count=context.expected_occurrence_count - 1,
                fact_count=context.expected_occurrence_count - 1,
            )

        candidate = self.append_snapshot()
        with self.assertRaisesRegex(ValueError, "occurrence count mismatch"):
            apply_snapshot(
                self.db,
                self.key,
                candidate,
                exact_prefix_matches_checkpoint=True,
                accepted_prefix_sha256=candidate.head.sha256,
                decision_id="short-append-writer-result",
                write_facts=short_writer,
            )

        self.assertEqual(self.checkpoint(epoch_id), checkpoint_before)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], facts_before)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0],
            events_before,
        )

    def test_wrong_source_provenance_writer_result_rolls_back_baseline(self) -> None:
        def wrong_source_writer(
            db: duckdb.DuckDBPyConnection,
            context: FactWriteContext,
        ) -> FactWriteResult:
            return fact_result_for_context(context, source_sha256="f" * 64)

        source = self.make_first_seen()
        with self.assertRaisesRegex(ValueError, "provenance does not match"):
            apply_snapshot(
                self.db,
                self.key,
                source,
                exact_prefix_matches_checkpoint=None,
                accepted_prefix_sha256=source.head.sha256,
                decision_id="wrong-source-provenance",
                source_epoch_id="wrong-source-epoch",
                write_facts=wrong_source_writer,
            )

        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_epochs").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 0)

    def test_uncheckpointed_safe_append_history_can_form_one_verified_baseline(self) -> None:
        first = revision(10, "FIRST_SEEN", "a", None, size=100, rows=10)
        second = revision(20, "APPEND_ONLY", "b", "a", size=200, rows=20)
        full_history = snapshot((first, second))
        result = apply_snapshot(
            self.db,
            self.key,
            full_history,
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest("b"),
            decision_id="baseline-after-two-safe-revisions",
            source_epoch_id="epoch-coalesced",
            write_facts=self.write_fact_range("epoch-coalesced", 1, 20),
        )
        self.assertEqual(result.action, AdmissionAction.BASELINE)
        cp = self.checkpoint("epoch-coalesced")
        self.assertEqual(cp.source_object_id, second.source_object_id)
        self.assertEqual(cp.record_count, 20)
        self.assertEqual(cp.accepted_observation_count, 2)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 20)

    def test_append_commits_facts_and_checkpoint_in_the_same_transaction(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        candidate = self.append_snapshot()
        result = apply_snapshot(
            self.db,
            self.key,
            candidate,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=candidate.head.sha256,
            decision_id="append-1",
            write_facts=self.write_fact_range(epoch_id, 11, 20),
        )
        self.assertEqual(result.action, AdmissionAction.APPEND)
        cp = self.checkpoint(epoch_id)
        self.assertEqual(cp.sha256, digest("b"))
        self.assertEqual(cp.record_count, 20)
        self.assertEqual(cp.accepted_observation_id, 20)
        self.assertEqual(cp.accepted_observation_count, 2)
        self.assertEqual(cp.prefix_sha256, cp.sha256)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 20)
        self.assertEqual(
            self.db.execute(
                "SELECT event_type FROM source_admission_events WHERE decision_id='append-1'"
            ).fetchone()[0],
            "APPEND_ACCEPTED",
        )

    def test_append_without_a_complete_new_record_is_deferred_not_quarantined(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        before = self.checkpoint(epoch_id)
        candidate = self.append_snapshot(
            observation_id=20,
            value="b",
            previous="a",
            size=150,
            rows=10,
            generation=2,
        )
        result = apply_snapshot(
            self.db,
            self.key,
            candidate,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=digest("q"),
            decision_id="defer-incomplete-suffix",
            write_facts=self.write_fact_range(epoch_id, 11, 20),
        )
        self.assertEqual(result.action, AdmissionAction.DEFER)
        self.assertEqual(self.checkpoint(epoch_id), before)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 10)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0], 1)
        self.assertEqual(
            self.db.execute("SELECT state FROM source_path_control").fetchone()[0],
            "ACTIVE",
        )

    def test_incomplete_append_then_complete_append_coalesces_from_accepted_prefix(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        incomplete = revision(20, "APPEND_ONLY", "b", "a", size=150, rows=10)
        complete = revision(30, "APPEND_ONLY", "c", "b", size=250, rows=20)
        candidate = snapshot((incomplete, complete), generation=3)
        result = apply_snapshot(
            self.db,
            self.key,
            candidate,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=candidate.head.sha256,
            decision_id="append-after-incomplete-observation",
            write_facts=self.write_fact_range(epoch_id, 11, 30),
        )
        self.assertEqual(result.action, AdmissionAction.APPEND)
        cp = self.checkpoint(epoch_id)
        self.assertEqual(cp.record_count, 20)
        self.assertEqual(cp.accepted_observation_id, 30)
        self.assertEqual(cp.accepted_observation_count, 3)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 20)

    def test_prefix_mismatch_quarantines_without_advancing_checkpoint_or_facts(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        before = self.checkpoint(epoch_id)
        result = apply_snapshot(
            self.db,
            self.key,
            self.append_snapshot(),
            exact_prefix_matches_checkpoint=False,
            accepted_prefix_sha256=digest("q"),
            decision_id="prefix-mismatch",
            write_facts=self.write_fact_range(epoch_id, 11, 20),
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)
        after = self.checkpoint(epoch_id)
        self.assertEqual(after, before)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 10)
        state = self.db.execute(
            "SELECT state, active_quarantine_event_id FROM source_path_control"
        ).fetchone()
        self.assertEqual(state, ("QUARANTINED", "prefix-mismatch"))

    def test_each_non_append_relationship_quarantines_an_accepted_path(self) -> None:
        unsafe = (
            "REVERSION",
            "SHRUNK",
            "PREFIX_CHANGED",
            "PREFIX_UNKNOWN",
            "MIGRATION_BOOTSTRAP",
        )
        for relationship in unsafe:
            with self.subTest(relationship=relationship):
                key = SourcePathKey(
                    "hfm_collector_csv",
                    f"LIVE|HFMarketsKE-Live2|unsafe-{relationship}",
                    "ticks_XAUUSD.csv",
                )
                epoch_id, _ = self.make_accepted_baseline(key=key)
                candidate = self.append_snapshot(relationship=relationship)
                decision = evaluate_source_path(
                    candidate,
                    self.checkpoint(epoch_id),
                    exact_prefix_matches_checkpoint=True,
                )
                self.assertEqual(decision.action, AdmissionAction.QUARANTINE)
                result = apply_snapshot(
                    self.db,
                    key,
                    candidate,
                    exact_prefix_matches_checkpoint=True,
                    accepted_prefix_sha256=digest("q"),
                    decision_id="unsafe-" + relationship,
                )
                self.assertEqual(result.action, AdmissionAction.QUARANTINE)

    def test_unsafe_intermediate_transition_is_not_hidden_by_later_append(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        unsafe = revision(20, "PREFIX_CHANGED", "b", "a", size=200, rows=20)
        later_append = revision(30, "APPEND_ONLY", "c", "b", size=300, rows=30)
        candidate = snapshot((unsafe, later_append), generation=3)
        decision = evaluate_source_path(
            candidate,
            self.checkpoint(epoch_id),
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(decision.action, AdmissionAction.QUARANTINE)
        self.assertEqual(decision.reason_code, "UNSAFE_SOURCE_RELATIONSHIP")

    def test_structurally_valid_chunk_cannot_override_unsafe_revision(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        unsafe = self.append_snapshot(
            relationship="PREFIX_CHANGED",
            chunk_status="valid",
        )
        decision = evaluate_source_path(
            unsafe,
            self.checkpoint(epoch_id),
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(decision.action, AdmissionAction.QUARANTINE)

    def test_missing_intermediate_archive_is_not_admitted(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        missing_archive = self.append_snapshot(verified=False)
        # The current head is verified, but the observed intermediate object is not.
        missing_archive = PathSnapshot(
            account_mode=missing_archive.account_mode,
            server=missing_archive.server,
            symbol=missing_archive.symbol,
            observations=(
                revision(20, "APPEND_ONLY", "b", "a", size=200, rows=20, verified=False),
            ),
            head=ObservedHead(
                observation_id=20,
                observation_count=2,
                source_object_id="object-" + digest("b")[:12],
                sha256=digest("b"),
                original_size=200,
                record_count=20,
                header_fingerprint="header-v1",
                archive_verified=True,
            ),
        )
        decision = evaluate_source_path(
            missing_archive,
            self.checkpoint(epoch_id),
            exact_prefix_matches_checkpoint=True,
        )
        self.assertEqual(decision.action, AdmissionAction.QUARANTINE)
        self.assertEqual(decision.reason_code, "HISTORICAL_ARCHIVE_UNVERIFIED")

    def test_non_boolean_archive_verification_fails_closed_and_persists_quarantine(self) -> None:
        first = revision(10, "FIRST_SEEN", "a", None, size=100, rows=10)
        untrusted = ObservedRevision(
            observation_id=10,
            relationship="FIRST_SEEN",
            source_object_id=first.source_object_id,
            sha256=first.sha256,
            original_size=first.original_size,
            record_count=first.record_count,
            header_fingerprint=first.header_fingerprint,
            previous_sha256=None,
            archive_verified="true",  # type: ignore[arg-type]
        )
        candidate = snapshot((untrusted,), head_verified=True)
        result = apply_snapshot(
            self.db,
            self.key,
            candidate,
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest("p"),
            decision_id="string-is-not-true",
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)
        self.assertEqual(result.reason_code, "HISTORICAL_ARCHIVE_UNVERIFIED")
        self.assertEqual(
            self.db.execute("SELECT state FROM source_path_control").fetchone()[0],
            "QUARANTINED",
        )

    def test_boolean_head_cursor_is_rejected_and_recorded_safely(self) -> None:
        first = self.make_first_seen()
        bad_head = ObservedHead(
            observation_id=True,  # type: ignore[arg-type]
            observation_count=1,
            source_object_id=first.head.source_object_id,
            sha256=first.head.sha256,
            original_size=first.head.original_size,
            record_count=first.head.record_count,
            header_fingerprint=first.head.header_fingerprint,
            archive_verified=True,
        )
        candidate = PathSnapshot(
            first.account_mode, first.server, first.symbol, first.observations, bad_head
        )
        result = apply_snapshot(
            self.db,
            self.key,
            candidate,
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest("p"),
            decision_id="boolean-head-cursor",
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)
        self.assertEqual(result.reason_code, "INVALID_HEAD_CURSOR")
        self.assertEqual(
            self.db.execute("SELECT observed_observation_id FROM source_admission_events").fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute("SELECT state FROM source_path_control").fetchone()[0],
            "QUARANTINED",
        )

    def test_migration_bootstrap_cannot_establish_an_implicit_first_baseline(self) -> None:
        bootstrap = revision(
            10, "MIGRATION_BOOTSTRAP", "a", None, size=100, rows=10,
        )
        candidate = snapshot((bootstrap,))
        result = apply_snapshot(
            self.db,
            self.key,
            candidate,
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest("p"),
            decision_id="migration-bootstrap",
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)
        self.assertEqual(result.reason_code, "BASELINE_HISTORY_NOT_FIRST_SEEN")

    def test_observation_cursor_and_generation_mismatches_fail_closed(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        cases = (
            (
                "cursor-regression",
                self.append_snapshot(observation_id=10),
                "OBSERVATION_CURSOR_REGRESSION",
            ),
            (
                "generation-mismatch",
                self.append_snapshot(generation=3),
                "OBSERVATION_GENERATION_MISMATCH",
            ),
        )
        for name, candidate, reason_code in cases:
            with self.subTest(case=name):
                decision = evaluate_source_path(
                    candidate,
                    self.checkpoint(epoch_id),
                    exact_prefix_matches_checkpoint=True,
                )
                self.assertEqual(decision.action, AdmissionAction.QUARANTINE)
                self.assertEqual(decision.reason_code, reason_code)

    def test_wrong_head_identity_fails_closed(self) -> None:
        first = revision(10, "FIRST_SEEN", "a", None, size=100, rows=10)
        other = revision(20, "APPEND_ONLY", "b", "a", size=200, rows=20)
        candidate = PathSnapshot(
            "LIVE", "HFMarketsKE-Live2", "XAUUSD",
            (first, other),
            ObservedHead(20, 2, "wrong-object", digest("b"), 200, 20, "header-v1", True),
        )
        decision = evaluate_source_path(
            candidate, None, exact_prefix_matches_checkpoint=None
        )
        self.assertEqual(decision.action, AdmissionAction.QUARANTINE)
        self.assertEqual(decision.reason_code, "HEAD_HISTORY_MISMATCH")

    def test_only_exact_live_hfm_xauusd_scope_is_accepted(self) -> None:
        first = self.make_first_seen()
        for kwargs in (
            {"account_mode": "DEMO"},
            {"server": "HFMarketsKE-Demo2"},
            {"symbol": "XAUUSD247"},
        ):
            with self.subTest(kwargs=kwargs):
                candidate = PathSnapshot(
                    kwargs.get("account_mode", first.account_mode),
                    kwargs.get("server", first.server),
                    kwargs.get("symbol", first.symbol),
                    first.observations,
                    first.head,
                )
                decision = evaluate_source_path(
                    candidate, None, exact_prefix_matches_checkpoint=None
                )
                self.assertEqual(decision.action, AdmissionAction.REJECTED_SCOPE)

    def test_run_id_must_encode_the_same_live_server_scope_as_the_snapshot(self) -> None:
        bad_key = SourcePathKey(
            "hfm_collector_csv",
            "DEMO|HFMarketsKE-Demo2|mislabelled-run",
            "ticks_XAUUSD.csv",
        )
        result = apply_snapshot(
            self.db,
            bad_key,
            self.make_first_seen(),
            exact_prefix_matches_checkpoint=None,
            accepted_prefix_sha256=digest("p"),
            decision_id="mismatched-run-scope",
        )
        self.assertEqual(result.action, AdmissionAction.REJECTED_SCOPE)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_control").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0], 0)

    def test_quarantine_survives_reconnect_and_later_safe_observation(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        unsafe = self.append_snapshot(relationship="PREFIX_CHANGED")
        quarantined = apply_snapshot(
            self.db,
            self.key,
            unsafe,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=digest("q"),
            decision_id="persist-quarantine",
        )
        self.assertEqual(quarantined.action, AdmissionAction.QUARANTINE)
        quarantine_event_id = quarantined.quarantine_event_id

        self.db.close()
        self.db = duckdb.connect(str(self.db_path))
        initialize_state(self.db)

        later_append = self.append_snapshot(
            observation_id=30,
            relationship="APPEND_ONLY",
            value="c",
            previous="b",
            size=300,
            rows=30,
            generation=3,
        )
        blocked = apply_snapshot(
            self.db,
            self.key,
            later_append,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=digest("r"),
            decision_id="later-append-after-quarantine",
            write_facts=self.write_fact_range(epoch_id, 11, 30),
        )
        self.assertEqual(blocked.action, AdmissionAction.BLOCKED)
        self.assertEqual(blocked.quarantine_event_id, quarantine_event_id)
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*) FROM source_admission_events WHERE event_type='QUARANTINED'"
            ).fetchone()[0],
            1,
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 10)

    def test_reconciliation_creates_new_epoch_and_preserves_closed_epoch_facts(self) -> None:
        old_epoch, first = self.make_accepted_baseline()
        unsafe = revision(20, "PREFIX_CHANGED", "b", "a", size=200, rows=20)
        q_snapshot = snapshot((unsafe,), generation=2)
        q_result = apply_snapshot(
            self.db,
            self.key,
            q_snapshot,
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=digest("q"),
            decision_id="reconcile-quarantine",
        )
        self.assertEqual(q_result.action, AdmissionAction.QUARANTINE)

        # Reconciliation sees the full current catalogue history and chooses the
        # latest immutable head as a fresh baseline, even though prior history
        # contains a non-append relationship.
        full_history = (
            first.observations[0],
            unsafe,
            revision(30, "APPEND_ONLY", "c", "b", size=300, rows=30),
        )
        current_head = snapshot(full_history)
        result = reconcile_quarantine(
            self.db,
            self.key,
            current_head,
            accepted_prefix_sha256=current_head.head.sha256,
            decision_id="operator-rebase-1",
            operator_id="jolla",
            reason="Rebase after reviewing immutable archive and source transition history",
            evidence_refs=("sqlite-observation:30", "archive-object:" + full_history[-1].source_object_id),
            prior_quarantine_event_id=q_result.quarantine_event_id or "",
            source_epoch_id="epoch-rebased",
            write_facts=self.write_fact_range("epoch-rebased", 1, 30),
        )

        self.assertEqual(result.action, AdmissionAction.BASELINE)
        self.assertEqual(result.source_epoch_id, "epoch-rebased")
        self.assertEqual(
            self.db.execute(
                "SELECT state FROM source_path_epochs WHERE source_epoch_id=?",
                (old_epoch,),
            ).fetchone()[0],
            "CLOSED",
        )
        self.assertEqual(
            self.db.execute(
                "SELECT state FROM source_path_epochs WHERE source_epoch_id='epoch-rebased'"
            ).fetchone()[0],
            "ACTIVE",
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts WHERE source_epoch_id=?", (old_epoch,)).fetchone()[0], 10)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts WHERE source_epoch_id='epoch-rebased'").fetchone()[0], 30)
        control = self.db.execute(
            "SELECT active_source_epoch_id, state, active_quarantine_event_id FROM source_path_control"
        ).fetchone()
        self.assertEqual(control, ("epoch-rebased", "ACTIVE", None))
        self.assertEqual(self.checkpoint("epoch-rebased").record_count, 30)

        retry = reconcile_quarantine(
            self.db,
            self.key,
            current_head,
            accepted_prefix_sha256=current_head.head.sha256,
            decision_id="operator-rebase-1",
            operator_id="jolla",
            reason="Rebase after reviewing immutable archive and source transition history",
            evidence_refs=("sqlite-observation:30", "archive-object:" + full_history[-1].source_object_id),
            prior_quarantine_event_id=q_result.quarantine_event_id or "",
            source_epoch_id="epoch-rebased",
            write_facts=self.write_fact_range("epoch-rebased", 1, 30),
        )
        self.assertEqual(retry.action, AdmissionAction.NOOP)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts WHERE source_epoch_id='epoch-rebased'").fetchone()[0], 30)

    def test_failed_reconciliation_rolls_back_epoch_close_facts_and_release(self) -> None:
        old_epoch, first = self.make_accepted_baseline()
        unsafe = revision(20, "PREFIX_CHANGED", "b", "a", size=200, rows=20)
        q_result = apply_snapshot(
            self.db,
            self.key,
            snapshot((unsafe,), generation=2),
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=digest("q"),
            decision_id="rollback-quarantine",
        )
        full_history = (
            first.observations[0],
            unsafe,
            revision(30, "APPEND_ONLY", "c", "b", size=300, rows=30),
        )

        def fail_after_fact_write(
            db: duckdb.DuckDBPyConnection,
            context: FactWriteContext,
        ) -> FactWriteResult:
            db.execute(
                "INSERT INTO test_facts VALUES ('epoch-never-committed', 1, 'temporary')"
            )
            raise RuntimeError("injected failure after fact write")

        with self.assertRaisesRegex(RuntimeError, "injected failure"):
            reconcile_quarantine(
                self.db,
                self.key,
                snapshot(full_history),
                accepted_prefix_sha256=snapshot(full_history).head.sha256,
                decision_id="failed-reconciliation",
                operator_id="jolla",
                reason="Injected rollback test",
                evidence_refs=("archive-object:" + full_history[-1].source_object_id,),
                prior_quarantine_event_id=q_result.quarantine_event_id or "",
                source_epoch_id="epoch-never-committed",
                write_facts=fail_after_fact_write,
            )

        self.assertEqual(
            self.db.execute("SELECT state FROM source_path_epochs WHERE source_epoch_id=?", (old_epoch,)).fetchone()[0],
            "ACTIVE",
        )
        self.assertEqual(
            self.db.execute("SELECT state, active_quarantine_event_id FROM source_path_control").fetchone(),
            ("QUARANTINED", q_result.quarantine_event_id),
        )
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_path_epochs WHERE source_epoch_id='epoch-never-committed'").fetchone()[0],
            0,
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 10)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_admission_events WHERE event_type='RECONCILED'").fetchone()[0],
            0,
        )

    def test_failed_append_rolls_back_fact_rows_checkpoint_and_event(self) -> None:
        epoch_id, _ = self.make_accepted_baseline()
        before = self.checkpoint(epoch_id)

        def fail_after_fact_write(
            db: duckdb.DuckDBPyConnection,
            context: FactWriteContext,
        ) -> FactWriteResult:
            db.execute(
                "INSERT INTO test_facts VALUES (?, 11, 'temporary')", (epoch_id,)
            )
            raise RuntimeError("injected append failure")

        with self.assertRaisesRegex(RuntimeError, "injected append failure"):
            apply_snapshot(
                self.db,
                self.key,
                self.append_snapshot(),
                exact_prefix_matches_checkpoint=True,
                accepted_prefix_sha256=self.append_snapshot().head.sha256,
                decision_id="failed-append",
                write_facts=fail_after_fact_write,
            )

        self.assertEqual(self.checkpoint(epoch_id), before)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 10)
        self.assertEqual(
            self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0],
            1,
        )

    def test_failed_initial_baseline_leaves_no_epoch_control_or_facts(self) -> None:
        def fail_after_fact_write(
            db: duckdb.DuckDBPyConnection,
            context: FactWriteContext,
        ) -> FactWriteResult:
            db.execute(
                "INSERT INTO test_facts VALUES ('never-committed', 1, 'temporary')"
            )
            raise RuntimeError("injected baseline failure")

        with self.assertRaisesRegex(RuntimeError, "injected baseline failure"):
            apply_snapshot(
                self.db,
                self.key,
                self.make_first_seen(),
                exact_prefix_matches_checkpoint=None,
                accepted_prefix_sha256=self.make_first_seen().head.sha256,
                decision_id="failed-baseline",
                source_epoch_id="never-committed",
                write_facts=fail_after_fact_write,
            )

        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_epochs").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_checkpoints").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_path_control").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM source_admission_events").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM test_facts").fetchone()[0], 0)

    def test_reconciliation_rejects_wrong_quarantine_reference(self) -> None:
        old_epoch, first = self.make_accepted_baseline()
        unsafe = revision(20, "PREFIX_CHANGED", "b", "a", size=200, rows=20)
        result = apply_snapshot(
            self.db,
            self.key,
            snapshot((unsafe,), generation=2),
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=digest("q"),
            decision_id="wrong-reference-quarantine",
        )
        current = snapshot((first.observations[0], unsafe))
        with self.assertRaisesRegex(ValueError, "does not match active quarantine"):
            reconcile_quarantine(
                self.db,
                self.key,
                current,
                accepted_prefix_sha256=current.head.sha256,
                decision_id="wrong-reference-rebase",
                operator_id="jolla",
                reason="wrong reference must fail",
                evidence_refs=("archive-object:" + unsafe.source_object_id,),
                prior_quarantine_event_id="not-the-active-event",
                write_facts=lambda db, context: None,
            )
        self.assertEqual(
            self.db.execute("SELECT state FROM source_path_epochs WHERE source_epoch_id=?", (old_epoch,)).fetchone()[0],
            "ACTIVE",
        )
        self.assertEqual(result.action, AdmissionAction.QUARANTINE)

    def test_reconciliation_requires_verified_current_head(self) -> None:
        _, first = self.make_accepted_baseline()
        unsafe = revision(20, "PREFIX_CHANGED", "b", "a", size=200, rows=20)
        q = apply_snapshot(
            self.db,
            self.key,
            snapshot((unsafe,), generation=2),
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=digest("q"),
            decision_id="unverified-head-quarantine",
        )
        current = snapshot((first.observations[0], unsafe), head_verified=False)
        with self.assertRaisesRegex(ValueError, "verified current observed head"):
            reconcile_quarantine(
                self.db,
                self.key,
                current,
                accepted_prefix_sha256=current.head.sha256,
                decision_id="unverified-rebase",
                operator_id="jolla",
                reason="must fail closed",
                evidence_refs=("archive-object:" + unsafe.source_object_id,),
                prior_quarantine_event_id=q.quarantine_event_id or "",
                write_facts=lambda db, context: None,
            )


if __name__ == "__main__":
    unittest.main()
