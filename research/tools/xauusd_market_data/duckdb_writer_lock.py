"""Single-process owner lock for a local DuckDB writer database.

The lock is advisory and coordinates only cooperating application processes.
Acquire it before opening DuckDB read-write and retain it until after the
connection is closed. The sidecar inode is deliberately never unlinked.
"""

from __future__ import annotations

import errno
import fcntl
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Mapping

import duckdb


class WriterLockError(RuntimeError):
    """The writer lock could not be safely established or released."""


class WriterLockUnavailable(WriterLockError):
    """Another cooperating process currently owns the database writer lock."""


def _canonical_database_path(database_path: str | os.PathLike[str]) -> Path:
    if not isinstance(database_path, (str, os.PathLike)):
        raise WriterLockError("database_path must be a filesystem path")
    candidate = Path(database_path).expanduser()
    if not candidate.name or candidate.name in {".", ".."}:
        raise WriterLockError("database_path must name a database file")

    try:
        parent = candidate.parent.resolve(strict=True)
    except OSError as exc:
        raise WriterLockError(
            f"database parent directory must already exist: {candidate.parent}"
        ) from exc
    if not parent.is_dir():
        raise WriterLockError(f"database parent is not a directory: {parent}")

    canonical = parent / candidate.name
    try:
        target_stat = os.lstat(canonical)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise WriterLockError(f"cannot inspect database path {canonical}: {exc}") from exc
    else:
        if stat.S_ISLNK(target_stat.st_mode):
            raise WriterLockError(f"database target must not be a symlink: {canonical}")
        if not stat.S_ISREG(target_stat.st_mode):
            raise WriterLockError(f"database target must be a regular file: {canonical}")
        if target_stat.st_nlink != 1:
            raise WriterLockError(
                f"database target must have exactly one hard link: {canonical}"
            )
    return canonical


class DuckDBWriterLock:
    """A non-blocking, process-lifetime exclusive lock for one DuckDB path.

    Linux flock locks are associated with open file descriptions. The lock
    survives normal Python exceptions and is released by the kernel after the
    final descriptor is closed, including process death. A raw fork while the
    lock is held can inherit that open description and is unsupported.
    """

    def __init__(self, database_path: str | os.PathLike[str]) -> None:
        self.database_path = _canonical_database_path(database_path)
        self.lock_path = Path(f"{self.database_path}.writer.lock")
        self._fd: int | None = None
        self._owner_pid: int | None = None

    @property
    def acquired(self) -> bool:
        return self._fd is not None and self._owner_pid == os.getpid()

    def fileno(self) -> int:
        if self._fd is None or self._owner_pid != os.getpid():
            raise WriterLockError("writer lock is not owned by this process")
        return self._fd

    def acquire(self) -> "DuckDBWriterLock":
        if self._fd is not None:
            raise WriterLockError("this DuckDBWriterLock object is already active")
        if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_CLOEXEC"):
            raise WriterLockError(
                "safe writer locking requires O_NOFOLLOW and O_CLOEXEC support"
            )

        try:
            existing = os.lstat(self.lock_path)
        except FileNotFoundError:
            existing = None
        except OSError as exc:
            raise WriterLockError(
                f"cannot inspect DuckDB writer sidecar {self.lock_path}: {exc}"
            ) from exc
        if existing is not None:
            if stat.S_ISLNK(existing.st_mode) or not stat.S_ISREG(existing.st_mode):
                raise WriterLockError(
                    f"writer sidecar must be a regular non-symlink file: {self.lock_path}"
                )
            if existing.st_uid != os.geteuid() or existing.st_nlink != 1:
                raise WriterLockError(
                    f"writer sidecar ownership/link count is unsafe: {self.lock_path}"
                )

        # O_NONBLOCK prevents a raced replacement with a FIFO from hanging
        # the writer before fstat can reject the non-regular object.
        flags = (
            os.O_CREAT
            | os.O_RDWR
            | os.O_NOFOLLOW
            | os.O_CLOEXEC
            | getattr(os, "O_NONBLOCK", 0)
        )
        try:
            fd = os.open(self.lock_path, flags, 0o600)
        except OSError as exc:
            raise WriterLockError(
                f"cannot safely open DuckDB writer sidecar {self.lock_path}: {exc}"
            ) from exc

        locked = False
        try:
            file_stat = os.fstat(fd)
            if not stat.S_ISREG(file_stat.st_mode):
                raise WriterLockError(
                    f"writer sidecar must be a regular file: {self.lock_path}"
                )
            if file_stat.st_uid != os.geteuid():
                raise WriterLockError(
                    f"writer sidecar is not owned by the current user: {self.lock_path}"
                )
            if file_stat.st_nlink != 1:
                raise WriterLockError(
                    f"writer sidecar must have exactly one hard link: {self.lock_path}"
                )

            try:
                path_stat = os.stat(self.lock_path, follow_symlinks=False)
            except OSError as exc:
                raise WriterLockError(
                    f"cannot verify writer sidecar path {self.lock_path}: {exc}"
                ) from exc
            if (
                stat.S_ISLNK(path_stat.st_mode)
                or (path_stat.st_dev, path_stat.st_ino)
                != (file_stat.st_dev, file_stat.st_ino)
            ):
                raise WriterLockError(
                    f"writer sidecar path changed while opening: {self.lock_path}"
                )

            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except OSError as exc:
                if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK}:
                    raise WriterLockUnavailable(
                        f"another process owns the DuckDB writer lock: {self.lock_path}"
                    ) from exc
                raise WriterLockError(
                    f"cannot acquire DuckDB writer lock {self.lock_path}: {exc}"
                ) from exc

            # Restrict pre-existing sidecars too, but only after ownership has
            # been acquired. The contents are intentionally not used as a
            # lease or stale-owner signal.
            os.fchmod(fd, 0o600)
            os.set_inheritable(fd, False)
            self._fd = fd
            self._owner_pid = os.getpid()
            return self
        except BaseException:
            if locked:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                except OSError:
                    pass
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    def release(self) -> None:
        fd = self._fd
        if fd is None:
            return
        owner_pid = self._owner_pid
        self._fd = None
        self._owner_pid = None

        try:
            # After raw fork, the child's descriptor refers to the same open
            # file description as the parent's. Closing only the child's copy
            # must not explicitly unlock the parent's still-live ownership.
            if owner_pid == os.getpid():
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def __enter__(self) -> "DuckDBWriterLock":
        return self.acquire()

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.release()

    def __del__(self) -> None:  # pragma: no cover - defensive process cleanup
        try:
            self.release()
        except Exception:
            pass


@contextmanager
def locked_duckdb_connection(
    database_path: str | os.PathLike[str],
    *,
    config: Mapping[str, object] | None = None,
) -> Iterator[duckdb.DuckDBPyConnection]:
    """Open one read-write DuckDB connection under the process owner lock.

    The sidecar is acquired before duckdb.connect(). On exit the connection is
    closed before the sidecar is unlocked. A failed connect also releases it.
    """
    lock = DuckDBWriterLock(database_path)
    lock.acquire()
    connection: duckdb.DuckDBPyConnection | None = None
    try:
        if config is None:
            connection = duckdb.connect(str(lock.database_path), read_only=False)
        else:
            connection = duckdb.connect(
                str(lock.database_path),
                read_only=False,
                config=dict(config),
            )
        yield connection
    finally:
        try:
            if connection is not None:
                connection.close()
        finally:
            lock.release()
