"""On-disk result cache for LLM OCR, safe for pages running side by side.

One JSON file per key (image content plus prompt version). ``KeyedLocks`` lets
a caller hold one key across check, call and store, so identical pages in
flight make one API call.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path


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
