from __future__ import annotations

import argparse
import contextlib
import csv
import gzip
import hashlib
import io
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import source_admission as admission  # noqa: E402
import tick_archive_writer as writer  # noqa: E402
from archive_catalogue import source_object_id  # noqa: E402
from source_admission import (  # noqa: E402
    AdmissionAction,
    ObservedHead,
    ObservedRevision,
    PathSnapshot,
    SourcePathKey,
    VerifiedTickSource,
    apply_snapshot,
    initialize_state,
)
from tick_fact_storage import (  # noqa: E402
    TICK_V1_HEADERS,
    initialize_tick_fact_schema,
    tick_header_fingerprint,
)


RUN_ID = "crash-fixture"
QUALIFIED_RUN_ID = "LIVE|HFMarketsKE-Live2|crash-fixture"
SOURCE_PATH = "ticks_XAUUSD_20261118_10.csv"
EPOCH_ID = "epoch-crash-fixture"


def valid_row(tick_sequence: int) -> list[str]:
    return [
        "XAUUSD",
        RUN_ID,
        "1",
        str(tick_sequence),
        "2026.11.18 10:00:00",
        "1794996000000",
        "2026.11.18 10:00:01",
        "2026.11.18 10:00:00",
        "2026.11.18 08:00:01",
        "2026.11.18 11:00:01",
        "7200",
        "1000",
        "fresh_quote_crosscheck",
        "1000",
        "1030",
        "3855.30",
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


def _source_from_args(args: argparse.Namespace) -> VerifiedTickSource:
    return VerifiedTickSource(
        archive_root=str(Path(args.archive_root).resolve()),
        archive_relative_path=args.archive_relative_path,
        source_object_id=args.source_object_id,
        sha256=args.sha256,
        original_size=args.original_size,
        complete_record_count=args.complete_record_count,
        observed_record_count=args.observed_record_count,
        header_fingerprint=args.header_fingerprint,
        ends_with_line_terminator=True,
    )


def _snapshot_for_source(source: VerifiedTickSource) -> tuple[SourcePathKey, PathSnapshot]:
    key = SourcePathKey(
        "hfm-mt5-ticks-v1",
        QUALIFIED_RUN_ID,
        SOURCE_PATH,
    )
    revision = ObservedRevision(
        observation_id=1,
        relationship="FIRST_SEEN",
        source_object_id=source.source_object_id,
        sha256=source.sha256,
        original_size=source.original_size,
        record_count=source.complete_record_count,
        header_fingerprint=source.header_fingerprint,
        previous_sha256=None,
        archive_verified=True,
    )
    head = ObservedHead(
        observation_id=1,
        observation_count=1,
        source_object_id=source.source_object_id,
        sha256=source.sha256,
        original_size=source.original_size,
        record_count=source.complete_record_count,
        header_fingerprint=source.header_fingerprint,
        archive_verified=True,
    )
    return key, PathSnapshot(
        account_mode="LIVE",
        server="HFMarketsKE-Live2",
        symbol="XAUUSD",
        observations=(revision,),
        head=head,
    )


def _signal_and_hold(marker: Path) -> None:
    marker.write_text("transaction gate reached\n", encoding="ascii")
    while True:
        time.sleep(60)


def _worker_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=("pause-before-commit", "pause-after-commit"), required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--archive-root", required=True)
    parser.add_argument("--archive-relative-path", required=True)
    parser.add_argument("--source-object-id", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--original-size", type=int, required=True)
    parser.add_argument("--complete-record-count", type=int, required=True)
    parser.add_argument("--observed-record-count", type=int, required=True)
    parser.add_argument("--header-fingerprint", required=True)
    parser.add_argument("--ready-marker", required=True)
    args = parser.parse_args(argv)

    source = _source_from_args(args)
    key, snapshot = _snapshot_for_source(source)
    db = duckdb.connect(args.database)

    if args.worker == "pause-before-commit":
        def pause_after_real_writer_flush(db_connection, context):
            # The production archive writer has flushed all bounded quality/fact
            # Appender batches and verified their transaction-visible rows.
            result = writer.write_tick_archive_facts(
                db_connection,
                context,
                batch_size=1,
            )
            _signal_and_hold(Path(args.ready_marker))
            return result

        callback = pause_after_real_writer_flush
    else:
        # Keep apply_snapshot() and its real admission body unchanged. Wrap only
        # the transaction context so the child stops after the real COMMIT and
        # before apply_snapshot() can return its success acknowledgement.
        original_transaction = admission._transaction

        @contextlib.contextmanager
        def commit_then_pause(db_connection):
            with original_transaction(db_connection):
                yield
            _signal_and_hold(Path(args.ready_marker))

        admission._transaction = commit_then_pause
        callback = writer.write_tick_archive_facts

    result = apply_snapshot(
        db,
        key,
        snapshot,
        exact_prefix_matches_checkpoint=None,
        accepted_prefix_sha256=source.sha256,
        decision_id="crash-fixture-baseline",
        source_epoch_id=EPOCH_ID,
        verified_source=source,
        write_facts=callback,
    )
    # Reaching this line means the transaction context returned to the caller.
    print(result.action.value, flush=True)
    db.close()
    return 0


class TickArchiveCrashRecoveryTests(unittest.TestCase):
    """Exercise the real admission + archive writer in disposable child processes."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-tick-crash-")
        self.root = Path(self.temp.name)
        self.archive_root = self.root / "archive"
        (self.archive_root / "objects").mkdir(parents=True)
        self.database = self.root / "crash-recovery.duckdb"
        self.ready_marker = self.root / "child-ready"

        output = io.StringIO(newline="")
        csv_writer = csv.writer(output, lineterminator="\n")
        csv_writer.writerow(TICK_V1_HEADERS)
        for sequence in (1, 2, 3):
            csv_writer.writerow(valid_row(sequence))
        raw_csv = output.getvalue().encode("utf-8")

        self.sha256 = hashlib.sha256(raw_csv).hexdigest()
        self.archive_relative_path = f"objects/{self.sha256}.csv.gz"
        archive_path = self.archive_root / self.archive_relative_path
        with gzip.open(archive_path, "wb") as stream:
            stream.write(raw_csv)

        self.source = VerifiedTickSource(
            archive_root=str(self.archive_root.resolve()),
            archive_relative_path=self.archive_relative_path,
            source_object_id=source_object_id(
                QUALIFIED_RUN_ID,
                SOURCE_PATH,
                self.sha256,
            ),
            sha256=self.sha256,
            original_size=len(raw_csv),
            complete_record_count=3,
            observed_record_count=3,
            header_fingerprint=tick_header_fingerprint(TICK_V1_HEADERS),
            ends_with_line_terminator=True,
        )
        self.key, self.snapshot = _snapshot_for_source(self.source)

        db = duckdb.connect(str(self.database))
        initialize_state(db)
        initialize_tick_fact_schema(db)
        db.close()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _kill_child_at_transaction_gate(self, mode: str) -> None:
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "--worker",
            mode,
            "--database",
            str(self.database),
            "--archive-root",
            str(self.archive_root),
            "--archive-relative-path",
            self.archive_relative_path,
            "--source-object-id",
            self.source.source_object_id,
            "--sha256",
            self.source.sha256,
            "--original-size",
            str(self.source.original_size),
            "--complete-record-count",
            str(self.source.complete_record_count),
            "--observed-record-count",
            str(self.source.observed_record_count),
            "--header-fingerprint",
            self.source.header_fingerprint,
            "--ready-marker",
            str(self.ready_marker),
        ]
        environment = os.environ.copy()
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        environment["PYTHONPATH"] = (
            str(TOOL_DIR)
            + os.pathsep
            + environment.get("PYTHONPATH", "")
        )
        process = subprocess.Popen(
            command,
            cwd=str(TOOL_DIR),
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        deadline = time.monotonic() + 20.0
        while not self.ready_marker.exists():
            if process.poll() is not None:
                stdout, stderr = process.communicate()
                self.fail(
                    f"crash worker exited before reaching {mode}: "
                    f"returncode={process.returncode}\nstdout={stdout}\nstderr={stderr}"
                )
            if time.monotonic() >= deadline:
                process.kill()
                stdout, stderr = process.communicate(timeout=10)
                self.fail(
                    f"crash worker did not reach {mode} within 20 seconds: "
                    f"stdout={stdout}\nstderr={stderr}"
                )
            time.sleep(0.01)

        self.assertIsNone(process.poll(), f"{mode} worker exited before parent SIGKILL")
        process.kill()
        stdout, stderr = process.communicate(timeout=10)
        self.assertEqual(
            process.returncode,
            -signal.SIGKILL,
            f"worker was not terminated by SIGKILL: stdout={stdout}\nstderr={stderr}",
        )

    def _table_counts(self, db: duckdb.DuckDBPyConnection) -> dict[str, int]:
        tables = (
            "source_path_epochs",
            "source_path_checkpoints",
            "source_path_control",
            "source_admission_events",
            "tick_occurrence_quality",
            "tick_facts",
        )
        return {
            table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in tables
        }

    def _unchanged_snapshot(self) -> PathSnapshot:
        return PathSnapshot(
            account_mode=self.snapshot.account_mode,
            server=self.snapshot.server,
            symbol=self.snapshot.symbol,
            observations=(),
            head=self.snapshot.head,
        )

    def _assert_noop_without_duplicates(self, db: duckdb.DuckDBPyConnection) -> None:
        counts_before = self._table_counts(db)
        result = apply_snapshot(
            db,
            self.key,
            self._unchanged_snapshot(),
            exact_prefix_matches_checkpoint=True,
            accepted_prefix_sha256=None,
            decision_id="crash-fixture-retry-noop",
        )
        self.assertEqual(result.action, AdmissionAction.NOOP)
        self.assertEqual(result.source_epoch_id, EPOCH_ID)
        self.assertEqual(self._table_counts(db), counts_before)
        self.assertEqual(counts_before["source_path_epochs"], 1)
        self.assertEqual(counts_before["source_path_checkpoints"], 1)
        self.assertEqual(counts_before["source_path_control"], 1)
        self.assertEqual(counts_before["source_admission_events"], 1)
        self.assertEqual(counts_before["tick_occurrence_quality"], 3)
        self.assertEqual(counts_before["tick_facts"], 3)

    def test_sigkill_after_appender_flush_before_commit_rolls_back_then_replay_is_exact_once(self) -> None:
        self._kill_child_at_transaction_gate("pause-before-commit")

        # Opening a new process/connection is the recovery operation. DuckDB
        # must discard the interrupted transaction before any replay is tried.
        db = duckdb.connect(str(self.database))
        try:
            self.assertEqual(
                self._table_counts(db),
                {
                    "source_path_epochs": 0,
                    "source_path_checkpoints": 0,
                    "source_path_control": 0,
                    "source_admission_events": 0,
                    "tick_occurrence_quality": 0,
                    "tick_facts": 0,
                },
            )

            replay = apply_snapshot(
                db,
                self.key,
                self.snapshot,
                exact_prefix_matches_checkpoint=None,
                accepted_prefix_sha256=self.source.sha256,
                decision_id="crash-fixture-baseline-replay",
                source_epoch_id=EPOCH_ID,
                verified_source=self.source,
                write_facts=writer.write_tick_archive_facts,
            )
            self.assertEqual(replay.action, AdmissionAction.BASELINE)
            self.assertEqual(replay.source_epoch_id, EPOCH_ID)
            self._assert_noop_without_duplicates(db)
        finally:
            db.close()

    def test_sigkill_after_commit_before_acknowledgement_reopens_as_noop(self) -> None:
        self._kill_child_at_transaction_gate("pause-after-commit")

        # The child was killed after the real COMMIT but before apply_snapshot
        # returned. Reopening must expose the committed baseline in full.
        db = duckdb.connect(str(self.database))
        try:
            self.assertEqual(
                self._table_counts(db),
                {
                    "source_path_epochs": 1,
                    "source_path_checkpoints": 1,
                    "source_path_control": 1,
                    "source_admission_events": 1,
                    "tick_occurrence_quality": 3,
                    "tick_facts": 3,
                },
            )
            checkpoint = db.execute(
                """
                SELECT source_sha256, original_size, record_count, prefix_sha256
                FROM source_path_checkpoints WHERE source_epoch_id=?
                """,
                (EPOCH_ID,),
            ).fetchone()
            self.assertEqual(
                checkpoint,
                (
                    self.source.sha256,
                    self.source.original_size,
                    self.source.complete_record_count,
                    self.source.sha256,
                ),
            )
            self._assert_noop_without_duplicates(db)
        finally:
            db.close()


if __name__ == "__main__":
    if "--worker" in sys.argv:
        raise SystemExit(_worker_main(sys.argv[1:]))
    unittest.main()
