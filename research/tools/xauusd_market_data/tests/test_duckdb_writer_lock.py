from __future__ import annotations

import argparse
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import duckdb

TOOL_DIR = Path(__file__).resolve().parents[1]
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import duckdb_writer_lock as writer_lock  # noqa: E402


def _worker_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=("hold", "try"), required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--ready-marker")
    parser.add_argument("--connect-marker")
    args = parser.parse_args(argv)

    if args.worker == "hold":
        with writer_lock.locked_duckdb_connection(args.database):
            Path(args.ready_marker).write_text("connected-and-locked\n", encoding="ascii")
            while True:
                time.sleep(60)

    real_connect = duckdb.connect

    def tracked_connect(*connect_args, **connect_kwargs):
        if args.connect_marker:
            Path(args.connect_marker).write_text("duckdb.connect called\n", encoding="ascii")
        return real_connect(*connect_args, **connect_kwargs)

    writer_lock.duckdb.connect = tracked_connect
    try:
        with writer_lock.locked_duckdb_connection(args.database):
            print("ACQUIRED", flush=True)
            return 0
    except writer_lock.WriterLockUnavailable:
        print("BUSY", flush=True)
        return 23


class DuckDBWriterLockTests(unittest.TestCase):
    """Process-level ownership tests using a persistent disposable DuckDB file."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="xauusd-writer-lock-")
        self.root = Path(self.temp.name)
        self.database = self.root / "research-test.duckdb"
        self.lock_path = Path(f"{self.database}.writer.lock")

        db = duckdb.connect(str(self.database))
        db.execute("CREATE TABLE lock_probe (value INTEGER)")
        db.close()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _environment(self) -> dict[str, str]:
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONPATH"] = (
            str(TOOL_DIR)
            + os.pathsep
            + env.get("PYTHONPATH", "")
        )
        return env

    def _command(self, mode: str, **extra: str) -> list[str]:
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "--worker",
            mode,
            "--database",
            str(self.database),
        ]
        for key, value in extra.items():
            command.extend((f"--{key.replace('_', '-')}", value))
        return command

    def _run_try(self, connect_marker: Path | None = None) -> subprocess.CompletedProcess[str]:
        extra = {}
        if connect_marker is not None:
            extra["connect_marker"] = str(connect_marker)
        return subprocess.run(
            self._command("try", **extra),
            cwd=str(TOOL_DIR),
            env=self._environment(),
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def _start_holder(self) -> subprocess.Popen[str]:
        marker = self.root / "holder-ready"
        process = subprocess.Popen(
            self._command("hold", ready_marker=str(marker)),
            cwd=str(TOOL_DIR),
            env=self._environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 15.0
        while not marker.exists():
            if process.poll() is not None:
                stdout, stderr = process.communicate()
                self.fail(
                    "writer-holder exited before acquiring the lock: "
                    f"returncode={process.returncode}\nstdout={stdout}\nstderr={stderr}"
                )
            if time.monotonic() >= deadline:
                process.kill()
                stdout, stderr = process.communicate(timeout=10)
                self.fail(
                    "writer-holder did not acquire the lock within 15 seconds: "
                    f"stdout={stdout}\nstderr={stderr}"
                )
            time.sleep(0.01)
        return process

    def test_second_process_is_rejected_before_duckdb_connect_then_normal_release(self) -> None:
        connect_marker = self.root / "second-connect-called"
        with writer_lock.locked_duckdb_connection(self.database) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM lock_probe").fetchone()[0], 0)
            result = self._run_try(connect_marker)

            self.assertEqual(result.returncode, 23, result.stdout + result.stderr)
            self.assertIn("BUSY", result.stdout)
            self.assertFalse(
                connect_marker.exists(),
                "contending process reached duckdb.connect() before acquiring the sidecar",
            )

        self.assertTrue(self.lock_path.is_file())
        inode_after_release = self.lock_path.stat().st_ino
        self.assertEqual(self._run_try(connect_marker).returncode, 0)
        self.assertTrue(connect_marker.exists())
        self.assertEqual(self.lock_path.stat().st_ino, inode_after_release)

    def test_sigkill_releases_lock_without_deleting_or_replacing_sidecar(self) -> None:
        holder = self._start_holder()
        try:
            before = self.lock_path.stat()
            self.assertTrue(stat.S_ISREG(before.st_mode))

            self.assertIsNone(holder.poll())
            holder.kill()
            stdout, stderr = holder.communicate(timeout=10)
            self.assertEqual(
                holder.returncode,
                -signal.SIGKILL,
                f"holder was not killed with SIGKILL: stdout={stdout}\nstderr={stderr}",
            )

            reacquire = self._run_try()
            self.assertEqual(reacquire.returncode, 0, reacquire.stdout + reacquire.stderr)
            after = self.lock_path.stat()
            self.assertEqual((after.st_dev, after.st_ino), (before.st_dev, before.st_ino))
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.communicate(timeout=10)

    def test_lock_descriptor_is_close_on_exec_and_sidecar_is_private(self) -> None:
        lock = writer_lock.DuckDBWriterLock(self.database)
        lock.acquire()
        try:
            descriptor = lock.fileno()
            self.assertFalse(os.get_inheritable(descriptor))
            metadata = os.fstat(descriptor)
            self.assertTrue(stat.S_ISREG(metadata.st_mode))
            self.assertEqual(stat.S_IMODE(metadata.st_mode), 0o600)

            probe = (
                "import os,sys; "
                "fd=int(sys.argv[1]); expected=os.path.realpath(sys.argv[2]); "
                "p=f'/proc/self/fd/{fd}'; "
                "target=os.path.realpath(os.readlink(p)) if os.path.exists(p) else ''; "
                "print('INHERITED' if target == expected else 'NOT_INHERITED')"
            )
            child = subprocess.run(
                [sys.executable, "-B", "-c", probe, str(descriptor), str(self.lock_path)],
                capture_output=True,
                text=True,
                timeout=10,
                close_fds=False,
                check=False,
            )
            self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
            self.assertEqual(child.stdout.strip(), "NOT_INHERITED")
        finally:
            lock.release()

    def test_database_symlink_is_rejected(self) -> None:
        alias = self.root / "research-alias.duckdb"
        alias.symlink_to(self.database)
        with self.assertRaisesRegex(writer_lock.WriterLockError, "database target must not be a symlink"):
            writer_lock.DuckDBWriterLock(alias).acquire()
        self.assertFalse(Path(f"{alias}.writer.lock").exists())

    def test_hardlinked_database_target_is_rejected(self) -> None:
        alias = self.root / "research-hardlink.duckdb"
        os.link(self.database, alias)
        with self.assertRaisesRegex(
            writer_lock.WriterLockError,
            "database target must have exactly one hard link",
        ):
            writer_lock.DuckDBWriterLock(alias).acquire()
        self.assertFalse(Path(f"{alias}.writer.lock").exists())

    def test_sidecar_symlink_is_rejected_without_following_it(self) -> None:
        target = self.root / "unrelated.txt"
        target.write_text("preserve me", encoding="utf-8")
        self.lock_path.symlink_to(target)

        with self.assertRaises(writer_lock.WriterLockError):
            writer_lock.DuckDBWriterLock(self.database).acquire()

        self.assertEqual(target.read_text(encoding="utf-8"), "preserve me")
        self.assertTrue(self.lock_path.is_symlink())

    def test_non_regular_sidecar_is_rejected(self) -> None:
        self.lock_path.mkdir()
        with self.assertRaises(writer_lock.WriterLockError):
            writer_lock.DuckDBWriterLock(self.database).acquire()
        self.assertTrue(self.lock_path.is_dir())

    def test_hardlinked_sidecar_is_rejected(self) -> None:
        original = self.root / "unrelated-lock-file"
        original.write_text("not an ownership record", encoding="utf-8")
        os.link(original, self.lock_path)

        with self.assertRaisesRegex(
            writer_lock.WriterLockError,
            "ownership/link count is unsafe",
        ):
            writer_lock.DuckDBWriterLock(self.database).acquire()

        self.assertEqual(original.read_text(encoding="utf-8"), "not an ownership record")
        self.assertEqual(os.stat(original).st_ino, os.stat(self.lock_path).st_ino)

    def test_missing_parent_directory_is_not_created(self) -> None:
        missing_parent = self.root / "must-not-be-created"
        database = missing_parent / "research.duckdb"
        with self.assertRaises(writer_lock.WriterLockError):
            writer_lock.DuckDBWriterLock(database).acquire()
        self.assertFalse(missing_parent.exists())

    def test_duckdb_open_failure_releases_already_acquired_lock(self) -> None:
        with patch("duckdb_writer_lock.duckdb.connect", side_effect=RuntimeError("injected open failure")):
            with self.assertRaisesRegex(RuntimeError, "injected open failure"):
                with writer_lock.locked_duckdb_connection(self.database):
                    self.fail("injected DuckDB open failure must not yield a connection")

        reacquire = self._run_try()
        self.assertEqual(reacquire.returncode, 0, reacquire.stdout + reacquire.stderr)

    def test_lock_object_cannot_be_acquired_twice(self) -> None:
        lock = writer_lock.DuckDBWriterLock(self.database)
        with lock:
            with self.assertRaisesRegex(writer_lock.WriterLockError, "already active"):
                lock.acquire()
        self.assertEqual(self._run_try().returncode, 0)


if __name__ == "__main__":
    if "--worker" in sys.argv:
        raise SystemExit(_worker_main(sys.argv[1:]))
    unittest.main()
