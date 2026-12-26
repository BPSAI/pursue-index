"""The embed store's ``vectors.bin``, and whether an index belongs to it.

Offsets only mean something in the vector file they were written for. The index
records that file's length and hash, so an index restored beside another file is
noticed. Appending keeps the recorded part unchanged, so bytes after it, which an
interrupt between the append and the index write leaves, are not a mismatch.
"""

from __future__ import annotations

import hashlib
import os
import struct
from pathlib import Path
from typing import Any

from pursue_index import get_logger

__all__ = [
    "FLOAT_BYTES",
    "VECTORS_NAME",
    "EmbedStoreError",
    "check_vectors",
    "record_vectors",
    "restore_advice",
    "trim_to_whole_vectors",
    "vectors_to_bytes",
]

log = get_logger(__name__)

VECTORS_NAME = "vectors.bin"
FLOAT_BYTES = 4  # float32
_CHUNK = 1 << 20


class EmbedStoreError(RuntimeError):
    """The store on disk cannot be trusted, so nothing may be bought against it."""


def restore_advice(index_path: Path) -> str:
    """Either file alone, from another time, would pair pages with wrong vectors."""
    return (
        f"Nothing was embedded. Restore {index_path} and "
        f"{index_path.with_name(VECTORS_NAME)} together, from the same backup, or move "
        "both aside to embed the whole corpus again."
    )


def vectors_to_bytes(vectors: list[list[float]]) -> bytes:
    """Serialize [N, D] float32 little-endian, contiguous."""
    flat: list[float] = []
    for v in vectors:
        flat.extend(v)
    return struct.pack(f"<{len(flat)}f", *flat)


def trim_to_whole_vectors(vectors_path: Path, dim: int) -> int:
    """Cut a partial trailing vector; return the size, where the next one goes."""
    size = vectors_path.stat().st_size if vectors_path.exists() else 0
    whole = size - size % (dim * FLOAT_BYTES)
    if whole != size:
        log.warning("embed.store.trimmed", path=str(vectors_path), cut_bytes=size - whole)
        os.truncate(vectors_path, whole)
    return whole


def record_vectors(vectors_path: Path, dim: int) -> dict[str, object] | None:
    """The length and hash of the file's whole vectors, or ``None`` without a file."""
    if dim == 0 or not vectors_path.exists():
        return None
    size = vectors_path.stat().st_size
    whole = size - size % (dim * FLOAT_BYTES)
    return {"bytes": whole, "sha256": _sha256_of_first(vectors_path, whole)}


def check_vectors(index_path: Path, recorded: dict[str, Any] | None) -> int:
    """The size of the index's vector file; raises if it is missing or another one.

    ``recorded`` is what ``record_vectors`` gave the index, or ``None`` for an
    index written before that was recorded. A file shorter than its record is
    refused too: vectors are synced before the index names them, so an
    interrupted run cannot leave that pair.
    """
    vectors_path = index_path.with_name(VECTORS_NAME)
    if not vectors_path.exists():
        raise EmbedStoreError(
            f"{vectors_path} is missing, but {index_path} lists pages in it. "
            f"{restore_advice(index_path)}"
        )
    size = vectors_path.stat().st_size
    if recorded is None:
        return size
    length = recorded["bytes"]
    if size < length:
        reason = f"the index recorded {length} bytes of vectors and the file has {size}"
    elif _sha256_of_first(vectors_path, length) != recorded["sha256"]:
        reason = f"the file's first {length} bytes are not the vectors the index recorded"
    else:
        return size
    raise EmbedStoreError(
        f"{index_path} does not belong to {vectors_path}: {reason}. "
        f"{restore_advice(index_path)}"
    )


def _sha256_of_first(path: Path, length: int) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while length > 0 and (chunk := fh.read(min(_CHUNK, length))):
            digest.update(chunk)
            length -= len(chunk)
    return digest.hexdigest()
