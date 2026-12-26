"""One live vision run at a time per output folder.

A run decides what to buy from what the folder already describes, so two at
once would pay for the same items and write over each other's pages.
"""

from __future__ import annotations

import fcntl
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = ".vision-run.lock"


class RunLockError(RuntimeError):
    """The output folder's lock could not be taken; nothing was run."""


@contextmanager
def run_lock(out_dir: Path) -> Iterator[None]:
    """Hold ``out_dir``'s lock, or raise ``RunLockError`` at once.

    The lock is an ``flock``, which the system drops when the process ends,
    however it ends. The file stays behind and locks nothing by itself; the pid
    in it only says who to look for.
    """
    path = out_dir / LOCK_NAME
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    except OSError as exc:
        raise RunLockError(f"could not open the lock {path}: {exc}") from exc
    try:
        _acquire(fd, path)
        yield
    finally:
        os.close(fd)  # releases the lock


def _acquire(fd: int, path: Path) -> None:
    """Lock ``fd`` without waiting and record this process's pid in it."""
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
    except BlockingIOError as exc:
        pid = os.read(fd, 32).decode(errors="replace").strip() or "unknown"
        raise RunLockError(
            f"another vision run (pid {pid}) holds {path}. Wait for it to finish, then run again."
        ) from exc
    except OSError as exc:
        raise RunLockError(f"could not take the lock {path}: {exc}") from exc
