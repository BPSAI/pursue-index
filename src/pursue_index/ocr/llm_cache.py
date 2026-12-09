"""On-disk result cache for LLM OCR, safe for pages running side by side.

One JSON file per key (image content plus prompt version). ``KeyedLocks`` lets
a caller hold one key across check, call and store, so identical pages in
flight make one API call.

A page the content filter blocked has a ``.refused`` file instead, for that key
and model: another model may well read it.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path


class CacheMissError(LookupError):
    """A cache-only read asked for a page that is not cached."""


@dataclass
class _Entry:
    lock: threading.Lock = field(default_factory=threading.Lock)
    users: int = 0


class KeyedLocks:
    """One lock per key, kept only while somebody holds or waits for it."""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._entries: dict[str, _Entry] = {}

    @contextmanager
    def hold(self, key: str) -> Iterator[None]:
        with self._guard:
            entry = self._entries.setdefault(key, _Entry())
            entry.users += 1
        try:
            with entry.lock:
                yield
        finally:
            with self._guard:
                entry.users -= 1
                if entry.users == 0:
                    del self._entries[key]


def load(cache_dir: Path, key: str) -> tuple[str, float] | None:
    """The cached ``(text, confidence)``, or ``None`` if absent or unreadable."""
    try:
        payload = json.loads((cache_dir / f"{key}.json").read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return payload["text"], float(payload["confidence"])


def store(cache_dir: Path, key: str, text: str, confidence: float) -> None:
    """Write the result beside its final name, then move it into place, so a
    reader finds the whole file or none."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    partial = cache_dir / f".{key}.{uuid.uuid4().hex}.tmp"
    try:
        partial.write_text(json.dumps({"text": text, "confidence": confidence}))
        os.replace(partial, cache_dir / f"{key}.json")
    finally:
        partial.unlink(missing_ok=True)


def _refusal_path(cache_dir: Path, key: str, model: str) -> Path:
    model_id = hashlib.sha256(model.encode("utf-8")).hexdigest()[:8]
    return cache_dir / f"{key}-m{model_id}.refused"


def is_refused(cache_dir: Path, key: str, model: str) -> bool:
    """Whether the content filter blocked this page when ``model`` read it."""
    return _refusal_path(cache_dir, key, model).exists()


def store_refusal(cache_dir: Path, key: str, model: str) -> None:
    """Record that the content filter blocked this page. The file's existence is
    the record; the model name in it is for people."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    _refusal_path(cache_dir, key, model).write_text(model + "\n")


def try_store_refusal(cache_dir: Path, key: str, model: str) -> str | None:
    """``store_refusal``, returning why it could not be written instead of raising."""
    try:
        store_refusal(cache_dir, key, model)
    except OSError as exc:
        return str(exc)
    return None
