from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import tick_archive_writer as writer  # noqa: E402
from archive_catalogue import source_object_id  # noqa: E402
from duckdb_writer_lock import locked_duckdb_connection  # noqa: E402
from source_admission import (  # noqa: E402
    AdmissionAction,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
    SourcePathKey,
    VerifiedTickSource,
    apply_snapshot,
    initialize_state,
    reconcile_quarantine,
)
from tick_fact_storage import (  # noqa: E402
    TICK_V1_HEADERS,
    initialize_tick_fact_schema,
    tick_header_fingerprint,
)

ACCOUNT_MODE = "LIVE"
SERVER = "HFMarketsKE-Live2"
NAMESPACE = "hfm-mt5-ticks-v1"
EPOCH_MAIN = "epoch-persistent-main"
EPOCH_RECONCILED = "epoch-persistent-reconciled"


def valid_row(run_name: str, tick_sequence: int, *, bid: str = "3855.30") -> list[str]:
    return [
        "XAUUSD",
        run_name,
        "1",
        str(tick_sequence),
        "2026.11.18 10:00:00",
        str(1794996000000 + tick_sequence),
        "2026.11.18 10:00:01",
        "2026.11.18 10:00:00",
        "2026.11.18 08:00:01",
        "2026.11.18 11:00:01",
        "7200",
        "1000",
        "fresh_quote_crosscheck",
        "1000",
        "1030",
        bid,
        "3855.66",
        "0.00",
        "0",
        "0.00000000",
        "VERIFIED",
        "0",
        "1",
        "1",
        "false",
    ]


def csv_bytes(
    rows: list[list[str]],
    *,
    include_header: bool = False,
    terminate: bool = True,
) -> bytes:
    output = io.StringIO(newline="")
    csv_writer = csv.writer(output, lineterminator="\n")
    if include_header:
        csv_writer.writerow(TICK_V1_HEADERS)
    csv_writer.writerows(rows)
    raw = output.getvalue().encode("utf-8")
    return raw if terminate else raw.removesuffix(b"\n")


def _revision_json(revision: ObservedRevision) -> dict[str, object]:
    return asdict(revision)


def _source_json(source: VerifiedTickSource) -> dict[str, object]:
    return asdict(source)


def _snapshot_json(snapshot: PathSnapshot) -> dict[str, object]:
    return {
        "account_mode": snapshot.account_mode,
        "server": snapshot.server,
        "symbol": snapshot.symbol,
        "observations": [_revision_json(item) for item in snapshot.observations],
        "head": asdict(snapshot.head),
    }


def _snapshot_from_json(value: dict[str, object]) -> PathSnapshot:
    return PathSnapshot(
        account_mode=value["account_mode"],
        server=value["server"],
        symbol=value["symbol"],
        observations=tuple(
            ObservedRevision(**item) for item in value["observations"]
        ),
        head=ObservedHead(**value["head"]),
    )


def _worker_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true", required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--spec", required=True)
    args = parser.parse_args(argv)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))

    key = SourcePathKey(**spec["key"])
    snapshot = _snapshot_from_json(spec["snapshot"])
    source_data = spec.get("verified_source")
    verified_source = (
        VerifiedTickSource(**source_data) if source_data is not None else None
    )
    operation = spec["operation"]

    # Each operation is a fresh process and a fresh connection. The real lock
    # helper wraps the complete transaction and is released only after close.
    with locked_duckdb_connection(args.database) as db:
        if operation == "reconcile":
            result = reconcile_quarantine(
                db,
                key,
                snapshot,
                accepted_prefix_sha256=spec["accepted_prefix_sha256"],
                decision_id=spec["decision_id"],
                operator_id=spec["operator_id"],
                reason=spec["reason"],
                evidence_refs=tuple(spec["evidence_refs"]),
                prior_quarantine_event_id=spec["prior_quarantine_event_id"],
                source_epoch_id=spec["source_epoch_id"],
                verified_source=verified_source,
                write_facts=writer.write_tick_archive_facts,
            )
        else:
            result = apply_snapshot(
                db,
                key,
                snapshot,
                exact_prefix_matches_checkpoint=spec["exact_prefix_matches_checkpoint"],
                accepted_prefix_sha256=spec.get("accepted_prefix_sha256"),
                decision_id=spec["decision_id"],
                source_epoch_id=spec.get("source_epoch_id"),
                verified_source=verified_source,
                write_facts=(
                    writer.write_tick_archive_facts
                    if spec.get("write_facts", False)
                    else None
                ),
            )
    print(result.action.value, flush=True)
    return 0


class TickArchivePersistentProcessRestartTests(unittest.TestCase):
    """Exercise admission state across real process/connection lifetimes."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-process-restarts-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        (self.archive_root / "objects").mkdir(parents=True)
        self.database = self.root / "persistent-restarts.duckdb"
        self.manifest = self.root / "operation.json"

        db = duckdb.connect(str(self.database))
        initialize_state(db)
        initialize_tick_fact_schema(db)
        db.close()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def key(self, run_name: str, source_path: str) -> SourcePathKey:
        return SourcePathKey(
            NAMESPACE,
            f"{ACCOUNT_MODE}|{SERVER}|{run_name}",
            source_path,
        )

    def archive_object(
        self,
        key: SourcePathKey,
        raw_csv: bytes,
        *,
        complete_records: int,
        observed_records: int,
    ) -> VerifiedTickSource:
        digest = hashlib.sha256(raw_csv).hexdigest()
        relative = f"objects/{digest}.csv.gz"
        destination = self.archive_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(destination, "wb") as stream:
            stream.write(raw_csv)
        return VerifiedTickSource(
            archive_root=str(self.archive_root.resolve()),
            archive_relative_path=relative,
            source_object_id=source_object_id(
                key.run_id,
                key.source_relative_path,
                digest,
            ),
            sha256=digest,
            original_size=len(raw_csv),
            complete_record_count=complete_records,
            observed_record_count=observed_records,
            header_fingerprint=tick_header_fingerprint(TICK_V1_HEADERS),
            ends_with_line_terminator=raw_csv.endswith((b"\n", b"\r")),
        )

    def revision(
        self,
        source: VerifiedTickSource,
        *,
        observation_id: int,
        relationship: str,
        previous_sha256: str | None,
    ) -> ObservedRevision:
        return ObservedRevision(
            observation_id=observation_id,
            relationship=relationship,
            source_object_id=source.source_object_id,
            sha256=source.sha256,
            original_size=source.original_size,
            record_count=source.complete_record_count,
            header_fingerprint=source.header_fingerprint,
            previous_sha256=previous_sha256,
            archive_verified=True,
        )

    def snapshot(
        self,
        observations: tuple[ObservedRevision, ...],
        *,
        generation: int,
    ) -> PathSnapshot:
        if not observations:
            raise ValueError("snapshot requires at least one observation")
        head_revision = observations[-1]
        head = ObservedHead(
            observation_id=head_revision.observation_id,
            observation_count=generation,
            source_object_id=head_revision.source_object_id,
            sha256=head_revision.sha256,
            original_size=head_revision.original_size,
            record_count=head_revision.record_count,
            header_fingerprint=head_revision.header_fingerprint,
            archive_verified=True,
        )
        return PathSnapshot(
            account_mode=ACCOUNT_MODE,
            server=SERVER,
            symbol="XAUUSD",
            observations=observations,
            head=head,
        )

    def unchanged_snapshot(self, accepted: ObservedRevision) -> PathSnapshot:
        head = ObservedHead(
            observation_id=accepted.observation_id,
            observation_count=accepted.observation_id,
            source_object_id=accepted.source_object_id,
            sha256=accepted.sha256,
            original_size=accepted.original_size,
            record_count=accepted.record_count,
            header_fingerprint=accepted.header_fingerprint,
            archive_verified=True,
        )
        return PathSnapshot(
            account_mode=ACCOUNT_MODE,
            server=SERVER,
            symbol="XAUUSD",
            observations=(),
            head=head,
        )

    def spec(
        self,
        *,
        operation: str,
        key: SourcePathKey,
        snapshot: PathSnapshot,
        source: VerifiedTickSource | None,
        decision_id: str,
        exact_prefix_matches_checkpoint: bool | None = True,
        accepted_prefix_sha256: str | None = None,
        source_epoch_id: str | None = None,
        write_facts: bool = False,
        **extra: object,
    ) -> dict[str, object]:
        return {
            "operation": operation,
            "key": asdict(key),
            "snapshot": _snapshot_json(snapshot),
            "verified_source": _source_json(source) if source is not None else None,
            "decision_id": decision_id,
            "exact_prefix_matches_checkpoint": exact_prefix_matches_checkpoint,
            "accepted_prefix_sha256": accepted_prefix_sha256,
            "source_epoch_id": source_epoch_id,
            "write_facts": write_facts,
            **extra,
        }

    def run_operation(self, spec: dict[str, object]) -> str:
        self.manifest.write_text(
            json.dumps(spec, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["PYTHONPATH"] = (
            str(TOOL_DIR) + os.pathsep + environment.get("PYTHONPATH", "")
        )
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "--worker",
                "--database",
                str(self.database),
                "--spec",
                str(self.manifest),
            ],
            cwd=str(TOOL_DIR),
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            "persistent worker failed:\n"
            f"stdout={result.stdout}\nstderr={result.stderr}",
        )
        action = result.stdout.strip()
        self.assertIn(
            action,
            {item.value for item in AdmissionAction},
            f"worker did not return one admission action: {result.stdout!r}",
        )
        return action

    def read_state(self) -> dict[str, object]:
        db = duckdb.connect(str(self.database), read_only=True)
        try:
            tables = (
                "source_path_epochs",
                "source_path_checkpoints",
                "source_path_control",
                "source_admission_events",
                "tick_occurrence_quality",
                "tick_facts",
            )
            counts = {
                table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in tables
            }
            checkpoints = db.execute(
                """
                SELECT source_epoch_id, source_object_id, source_sha256,
                       original_size, record_count, prefix_sha256,
                       accepted_observation_id, accepted_observation_count
                FROM source_path_checkpoints
                ORDER BY source_epoch_id
                """
            ).fetchall()
            epochs = db.execute(
                """
                SELECT source_epoch_id, run_id, source_relative_path, state
                FROM source_path_epochs
                ORDER BY source_epoch_id
                """
            ).fetchall()
            control = db.execute(
                """
                SELECT source_namespace, run_id, source_relative_path,
                       active_source_epoch_id, state, active_quarantine_event_id,
                       last_observed_observation_id
                FROM source_path_control
                ORDER BY run_id, source_relative_path
                """
            ).fetchall()
            events = db.execute(
                """
                SELECT decision_id, event_type, source_epoch_id, reason_code,
                       prior_quarantine_event_id
                FROM source_admission_events
                ORDER BY occurred_at, decision_id
                """
            ).fetchall()
            quality = db.execute(
                """
                SELECT source_epoch_id, data_record_ordinal, source_object_id,
                       source_sha256, quality_status
                FROM tick_occurrence_quality
                ORDER BY source_epoch_id, data_record_ordinal
                """
            ).fetchall()
            facts = db.execute(
                """
                SELECT source_epoch_id, data_record_ordinal, bid
                FROM tick_facts
                ORDER BY source_epoch_id, data_record_ordinal
                """
            ).fetchall()
            return {
                "counts": counts,
                "checkpoints": checkpoints,
                "epochs": epochs,
                "control": control,
                "events": events,
                "quality": quality,
                "facts": facts,
            }
        finally:
            db.close()

    def test_baseline_append_and_unchanged_noop_survive_process_restarts(self) -> None:
        key = self.key("persistent-main", "ticks_XAUUSD_20261118_10.csv")
        baseline_raw = csv_bytes(
            [valid_row("persistent-main", 1)],
            include_header=True,
        )
        baseline_source = self.archive_object(
            key, baseline_raw, complete_records=1, observed_records=1
        )
        baseline_revision = self.revision(
            baseline_source,
            observation_id=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        baseline_snapshot = self.snapshot((baseline_revision,), generation=1)

        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=baseline_snapshot,
                    source=baseline_source,
                    decision_id="persistent-baseline",
                    accepted_prefix_sha256=baseline_source.sha256,
                    source_epoch_id=EPOCH_MAIN,
                    write_facts=True,
                )
            ),
            AdmissionAction.BASELINE.value,
        )
        baseline_state = self.read_state()
        self.assertEqual(baseline_state["counts"]["source_path_epochs"], 1)
        self.assertEqual(baseline_state["counts"]["source_path_checkpoints"], 1)
        self.assertEqual(baseline_state["counts"]["tick_occurrence_quality"], 1)
        self.assertEqual(baseline_state["counts"]["tick_facts"], 1)

        append_raw = baseline_raw + csv_bytes(
            [valid_row("persistent-main", 2)]
        )
        append_source = self.archive_object(
            key, append_raw, complete_records=2, observed_records=2
        )
        append_revision = self.revision(
            append_source,
            observation_id=2,
            relationship="APPEND_ONLY",
            previous_sha256=baseline_source.sha256,
        )
        append_snapshot = self.snapshot((append_revision,), generation=2)
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=append_snapshot,
                    source=append_source,
                    decision_id="persistent-append",
                    accepted_prefix_sha256=append_source.sha256,
                    write_facts=True,
                )
            ),
            AdmissionAction.APPEND.value,
        )

        appended_state = self.read_state()
        self.assertEqual(appended_state["counts"]["source_path_epochs"], 1)
        self.assertEqual(appended_state["counts"]["source_path_checkpoints"], 1)
        self.assertEqual(appended_state["counts"]["source_admission_events"], 2)
        self.assertEqual(appended_state["counts"]["tick_occurrence_quality"], 2)
        self.assertEqual(appended_state["counts"]["tick_facts"], 2)
        self.assertEqual(
            appended_state["checkpoints"][0][2:],
            (
                append_source.sha256,
                len(append_raw),
                2,
                append_source.sha256,
                2,
                2,
            ),
        )
        self.assertEqual(
            [(row[0], row[1]) for row in appended_state["facts"]],
            [(EPOCH_MAIN, 1), (EPOCH_MAIN, 2)],
        )

        unchanged = self.unchanged_snapshot(append_revision)
        before_noop = appended_state["counts"].copy()
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=unchanged,
                    source=append_source,
                    decision_id="persistent-unchanged-replay",
                    exact_prefix_matches_checkpoint=True,
                )
            ),
            AdmissionAction.NOOP.value,
        )
        self.assertEqual(self.read_state()["counts"], before_noop)

    def test_partial_tail_defers_then_completes_same_ordinal_after_restart(self) -> None:
        key = self.key("partial-tail-run", "ticks_XAUUSD_20261118_11.csv")
        baseline_raw = csv_bytes(
            [valid_row("partial-tail-run", 1)],
            include_header=True,
        )
        baseline_source = self.archive_object(
            key, baseline_raw, complete_records=1, observed_records=1
        )
        baseline_revision = self.revision(
            baseline_source,
            observation_id=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=self.snapshot((baseline_revision,), generation=1),
                    source=baseline_source,
                    decision_id="partial-baseline",
                    accepted_prefix_sha256=baseline_source.sha256,
                    source_epoch_id="epoch-partial-tail",
                    write_facts=True,
                )
            ),
            AdmissionAction.BASELINE.value,
        )

        incomplete_row = valid_row("partial-tail-run", 2)[:-1]
        partial_raw = baseline_raw + csv_bytes([incomplete_row], terminate=False)
        partial_source = self.archive_object(
            key, partial_raw, complete_records=1, observed_records=2
        )
        partial_revision = self.revision(
            partial_source,
            observation_id=2,
            relationship="APPEND_ONLY",
            previous_sha256=baseline_source.sha256,
        )
        before_defer = self.read_state()
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=self.snapshot((partial_revision,), generation=2),
                    source=partial_source,
                    decision_id="partial-tail-defer",
                    exact_prefix_matches_checkpoint=True,
                )
            ),
            AdmissionAction.DEFER.value,
        )
        deferred_state = self.read_state()
        self.assertEqual(deferred_state["counts"], before_defer["counts"])
        self.assertEqual(deferred_state["checkpoints"], before_defer["checkpoints"])

        completed_raw = partial_raw + b",false\n"
        completed_source = self.archive_object(
            key, completed_raw, complete_records=2, observed_records=2
        )
        completed_revision = self.revision(
            completed_source,
            observation_id=3,
            relationship="APPEND_ONLY",
            previous_sha256=partial_source.sha256,
        )
        completed_snapshot = self.snapshot(
            (partial_revision, completed_revision),
            generation=3,
        )
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=completed_snapshot,
                    source=completed_source,
                    decision_id="partial-tail-complete",
                    accepted_prefix_sha256=completed_source.sha256,
                    write_facts=True,
                )
            ),
            AdmissionAction.APPEND.value,
        )
        completed_state = self.read_state()
        self.assertEqual(
            [(row[0], row[1]) for row in completed_state["quality"]],
            [("epoch-partial-tail", 1), ("epoch-partial-tail", 2)],
        )
        self.assertEqual(
            [(row[0], row[1]) for row in completed_state["facts"]],
            [("epoch-partial-tail", 1), ("epoch-partial-tail", 2)],
        )
        self.assertEqual(
            completed_state["checkpoints"][0][2:],
            (
                completed_source.sha256,
                len(completed_raw),
                2,
                completed_source.sha256,
                3,
                3,
            ),
        )

    def test_quarantine_survives_restart_and_reconciliation_preserves_old_epoch(self) -> None:
        key = self.key("reconcile-run", "ticks_XAUUSD_20261118_12.csv")
        baseline_raw = csv_bytes(
            [valid_row("reconcile-run", 1)],
            include_header=True,
        )
        baseline_source = self.archive_object(
            key, baseline_raw, complete_records=1, observed_records=1
        )
        revision_one = self.revision(
            baseline_source,
            observation_id=1,
            relationship="FIRST_SEEN",
            previous_sha256=None,
        )
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=self.snapshot((revision_one,), generation=1),
                    source=baseline_source,
                    decision_id="reconcile-baseline",
                    accepted_prefix_sha256=baseline_source.sha256,
                    source_epoch_id="epoch-reconcile-old",
                    write_facts=True,
                )
            ),
            AdmissionAction.BASELINE.value,
        )

        accepted_raw = baseline_raw + csv_bytes([valid_row("reconcile-run", 2)])
        accepted_source = self.archive_object(
            key, accepted_raw, complete_records=2, observed_records=2
        )
        revision_two = self.revision(
            accepted_source,
            observation_id=2,
            relationship="APPEND_ONLY",
            previous_sha256=baseline_source.sha256,
        )
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=self.snapshot((revision_two,), generation=2),
                    source=accepted_source,
                    decision_id="reconcile-append",
                    accepted_prefix_sha256=accepted_source.sha256,
                    write_facts=True,
                )
            ),
            AdmissionAction.APPEND.value,
        )

        changed_raw = csv_bytes(
            [
                valid_row("reconcile-run", 1, bid="3855.31"),
                valid_row("reconcile-run", 2),
            ],
            include_header=True,
        )
        changed_source = self.archive_object(
            key, changed_raw, complete_records=2, observed_records=2
        )
        revision_three = self.revision(
            changed_source,
            observation_id=3,
            relationship="PREFIX_CHANGED",
            previous_sha256=accepted_source.sha256,
        )
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=self.snapshot((revision_three,), generation=3),
                    source=changed_source,
                    decision_id="reconcile-quarantine",
                    exact_prefix_matches_checkpoint=False,
                )
            ),
            AdmissionAction.QUARANTINE.value,
        )
        quarantined_state = self.read_state()
        self.assertEqual(quarantined_state["control"][0][4], "QUARANTINED")
        self.assertEqual(quarantined_state["counts"]["tick_facts"], 2)

        # A later safe append remains blocked in another process after restart.
        later_raw = changed_raw + csv_bytes([valid_row("reconcile-run", 3)])
        later_source = self.archive_object(
            key, later_raw, complete_records=3, observed_records=3
        )
        revision_four = self.revision(
            later_source,
            observation_id=4,
            relationship="APPEND_ONLY",
            previous_sha256=changed_source.sha256,
        )
        self.assertEqual(
            self.run_operation(
                self.spec(
                    operation="apply",
                    key=key,
                    snapshot=self.snapshot((revision_four,), generation=4),
                    source=later_source,
                    decision_id="safe-append-still-blocked",
                    accepted_prefix_sha256=later_source.sha256,
                    write_facts=True,
                )
            ),
            AdmissionAction.BLOCKED.value,
        )
        blocked_state = self.read_state()
        self.assertEqual(blocked_state["counts"], quarantined_state["counts"])

        full_history = self.snapshot(
            (revision_one, revision_two, revision_three, revision_four),
            generation=4,
        )
        quarantine_event_id = quarantined_state["control"][0][5]
        reconciliation_spec = self.spec(
            operation="reconcile",
            key=key,
            snapshot=full_history,
            source=later_source,
            decision_id="operator-reconcile-after-restart",
            accepted_prefix_sha256=later_source.sha256,
            source_epoch_id=EPOCH_RECONCILED,
            operator_id="test-operator",
            reason="Verified complete history and selected the current immutable head as a new epoch",
            evidence_refs=(
                "sqlite-observation:1",
                "sqlite-observation:2",
                "sqlite-observation:3",
                "sqlite-observation:4",
                "archive-object:" + later_source.source_object_id,
            ),
            prior_quarantine_event_id=quarantine_event_id,
        )
        self.assertEqual(
            self.run_operation(reconciliation_spec),
            AdmissionAction.BASELINE.value,
        )

        reconciled_state = self.read_state()
        epoch_states = {
            row[0]: row[3] for row in reconciled_state["epochs"]
        }
        self.assertEqual(
            epoch_states,
            {
                "epoch-reconcile-old": "CLOSED",
                EPOCH_RECONCILED: "ACTIVE",
            },
        )
        self.assertEqual(
            reconciled_state["control"][0][3:6],
            (EPOCH_RECONCILED, "ACTIVE", None),
        )
        fact_identity = {(row[0], row[1]) for row in reconciled_state["facts"]}
        self.assertEqual(
            fact_identity,
            {
                ("epoch-reconcile-old", 1),
                ("epoch-reconcile-old", 2),
                (EPOCH_RECONCILED, 1),
                (EPOCH_RECONCILED, 2),
                (EPOCH_RECONCILED, 3),
            },
        )
        fact_values = {
            (row[0], row[1]): row[2] for row in reconciled_state["facts"]
        }
        self.assertEqual(
            fact_values[("epoch-reconcile-old", 1)],
            Decimal("3855.30"),
        )
        self.assertEqual(
            fact_values[(EPOCH_RECONCILED, 1)],
            Decimal("3855.31"),
        )
        old_quality_sources = {
            (row[1], row[2], row[3])
            for row in reconciled_state["quality"]
            if row[0] == "epoch-reconcile-old"
        }
        self.assertEqual(
            old_quality_sources,
            {
                (1, baseline_source.source_object_id, baseline_source.sha256),
                (2, accepted_source.source_object_id, accepted_source.sha256),
            },
        )
        new_quality_sources = {
            (row[1], row[2], row[3])
            for row in reconciled_state["quality"]
            if row[0] == EPOCH_RECONCILED
        }
        self.assertEqual(
            new_quality_sources,
            {
                (1, later_source.source_object_id, later_source.sha256),
                (2, later_source.source_object_id, later_source.sha256),
                (3, later_source.source_object_id, later_source.sha256),
            },
        )
        self.assertEqual(
            reconciled_state["counts"]["source_path_epochs"],
            2,
        )
        self.assertEqual(
            reconciled_state["counts"]["source_path_checkpoints"],
            2,
        )
        self.assertEqual(reconciled_state["counts"]["tick_occurrence_quality"], 5)
        self.assertEqual(reconciled_state["counts"]["tick_facts"], 5)
        self.assertEqual(
            reconciled_state["counts"]["source_admission_events"],
            4,
        )

        # A retry in yet another process must be idempotent after the commit.
        self.assertEqual(
            self.run_operation(reconciliation_spec),
            AdmissionAction.NOOP.value,
        )
        self.assertEqual(self.read_state()["counts"], reconciled_state["counts"])

    def test_multiple_paths_and_runs_keep_independent_checkpoints_and_facts(self) -> None:
        cases = (
            (
                "isolation-run-a",
                "ticks_XAUUSD_20261118_10.csv",
                "epoch-isolation-run-a-hour-10",
            ),
            (
                "isolation-run-a",
                "ticks_XAUUSD_20261118_11.csv",
                "epoch-isolation-run-a-hour-11",
            ),
            (
                "isolation-run-b",
                "ticks_XAUUSD_20261118_10.csv",
                "epoch-isolation-run-b-hour-10",
            ),
        )
        for index, (run_name, source_path, epoch_id) in enumerate(cases, start=1):
            with self.subTest(run_name=run_name, source_path=source_path):
                key = self.key(run_name, source_path)
                raw = csv_bytes(
                    [valid_row(run_name, index)],
                    include_header=True,
                )
                source = self.archive_object(
                    key, raw, complete_records=1, observed_records=1
                )
                revision = self.revision(
                    source,
                    observation_id=1,
                    relationship="FIRST_SEEN",
                    previous_sha256=None,
                )
                self.assertEqual(
                    self.run_operation(
                        self.spec(
                            operation="apply",
                            key=key,
                            snapshot=self.snapshot((revision,), generation=1),
                            source=source,
                            decision_id="isolation-baseline-" + str(index),
                            accepted_prefix_sha256=source.sha256,
                            source_epoch_id=epoch_id,
                            write_facts=True,
                        )
                    ),
                    AdmissionAction.BASELINE.value,
                )

        state = self.read_state()
        self.assertEqual(state["counts"]["source_path_epochs"], 3)
        self.assertEqual(state["counts"]["source_path_checkpoints"], 3)
        self.assertEqual(state["counts"]["source_path_control"], 3)
        self.assertEqual(state["counts"]["source_admission_events"], 3)
        self.assertEqual(state["counts"]["tick_occurrence_quality"], 3)
        self.assertEqual(state["counts"]["tick_facts"], 3)
        observed_scope = {
            (row[1], row[2], row[0], row[3])
            for row in state["epochs"]
        }
        self.assertEqual(
            observed_scope,
            {
                (
                    "LIVE|HFMarketsKE-Live2|isolation-run-a",
                    "ticks_XAUUSD_20261118_10.csv",
                    "epoch-isolation-run-a-hour-10",
                    "ACTIVE",
                ),
                (
                    "LIVE|HFMarketsKE-Live2|isolation-run-a",
                    "ticks_XAUUSD_20261118_11.csv",
                    "epoch-isolation-run-a-hour-11",
                    "ACTIVE",
                ),
                (
                    "LIVE|HFMarketsKE-Live2|isolation-run-b",
                    "ticks_XAUUSD_20261118_10.csv",
                    "epoch-isolation-run-b-hour-10",
                    "ACTIVE",
                ),
            },
        )
        self.assertEqual(
            {(row[0], row[1]) for row in state["facts"]},
            {
                ("epoch-isolation-run-a-hour-10", 1),
                ("epoch-isolation-run-a-hour-11", 1),
                ("epoch-isolation-run-b-hour-10", 1),
            },
        )


if __name__ == "__main__":
    if "--worker" in sys.argv:
        raise SystemExit(_worker_main(sys.argv[1:]))
    unittest.main()
