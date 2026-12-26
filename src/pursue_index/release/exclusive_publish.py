"""Publish a verified temp file into a content-addressed store without ever overwriting.

A hard link fails if the target exists; where the filesystem refuses hard
links (CIFS can), an ``O_EXCL`` create plus a copy gives the same guarantee.
A target that appeared meanwhile is hashed and reported, never touched, and
the temp file is always removed. An existing target is opened without
following a symlink and hashed only if it is a regular file; a link, FIFO or
other non-regular file there is reported as ``EXISTING_UNSAFE``.

Published files get ``FILE_MODE`` (``0o644``) on purpose: they are
content-addressed, public-record bytes that are already served publicly, so
world-readable is the intent, not an oversight. On a CIFS mount the mount's
``file_mode`` option may override it; the chmod is best effort.

Pure filesystem I/O only: no network, no credentials.
"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
import stat
from pathlib import Path

_CHUNK = 1 << 20
FILE_MODE = 0o644  # one mode for a published file, whichever path publishes it

PUBLISHED = "published"
EXISTING_MATCH = "existing_match"
EXISTING_MISMATCH = "existing_mismatch"
EXISTING_UNSAFE = "existing_unsafe"


def sha256_file(path: Path) -> str:
    """Hex sha256 of ``path``, read in 1 MiB chunks."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def sha256_regular_nofollow(path: Path) -> str | None:
    """Hex sha256 of ``path`` if it is a regular file, else ``None``.

    The file is opened with ``O_NOFOLLOW`` (a symlink at ``path`` is never
    followed) and ``O_NONBLOCK`` (a FIFO does not block the open), and the
    open descriptor is checked to be a regular file before it is read, so the
    hash is of what is actually at ``path``.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            return None
        raise
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            return None
        h = hashlib.sha256()
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def _set_mode(target) -> None:
    """Best effort ``FILE_MODE`` (a path or fd); some network mounts ignore or refuse chmod."""
    try:
        if isinstance(target, int):
            os.fchmod(target, FILE_MODE)
        else:
            os.chmod(target, FILE_MODE)
    except OSError:
        pass


def _copy_exclusive(tmp: Path, target: Path) -> None:
    """Stream ``tmp`` into a new ``target``; ``FileExistsError`` if it exists."""
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, FILE_MODE)
    try:
        _set_mode(fd)
        with os.fdopen(fd, "wb") as out, tmp.open("rb") as src:
            shutil.copyfileobj(src, out, _CHUNK)
    except BaseException:
        target.unlink(missing_ok=True)  # our own partial file, created just above
        raise


def publish_exclusive(tmp: Path, target: Path, sha: str) -> tuple[str, str]:
    """Publish the verified ``tmp`` as ``target``; returns ``(status, actual_sha)``.

    ``status`` is ``PUBLISHED``, or, when ``target`` already existed,
    ``EXISTING_MATCH`` / ``EXISTING_MISMATCH`` with the existing file's sha,
    or ``EXISTING_UNSAFE`` (with an empty sha) when what is there is a
    symlink or not a regular file.
    """
    try:
        _set_mode(tmp)  # the link shares tmp's inode, and mkstemp makes it 0o600
        try:
            os.link(tmp, target)
        except FileExistsError:
            raise
        except OSError:
            _copy_exclusive(tmp, target)
    except FileExistsError:
        actual = sha256_regular_nofollow(target)
        if actual is None:
            return EXISTING_UNSAFE, ""
        return (EXISTING_MATCH if actual == sha else EXISTING_MISMATCH), actual
    finally:
        tmp.unlink(missing_ok=True)
    return PUBLISHED, sha
