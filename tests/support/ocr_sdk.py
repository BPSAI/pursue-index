"""A fake Anthropic SDK client for OCR, to put under the real ``PageClient``."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from pursue_index.anthropic_client import PageClient
from pursue_index.ocr import llm as ocr_llm

PAGE_USD = 1_000 * 3.00 / 1e6 + 1_000 * 15.00 / 1e6  # what ``usage()`` costs


def usage(**tokens: int | None) -> SimpleNamespace:
    counts = {"input_tokens": 1_000, "output_tokens": 1_000,
              "cache_read_input_tokens": None, "cache_creation_input_tokens": None}
    return SimpleNamespace(**{**counts, **tokens})


def answer(used: object) -> SimpleNamespace:
    return SimpleNamespace(
        content=[SimpleNamespace(text='{"text": "new", "confidence": 90}')], usage=used
    )


class Sdk:
    """``script`` is used up one entry per request; after it, every request is
    answered with ``usage()``. An exception in the script is raised."""

    def __init__(self) -> None:
        self.messages = self
        self.script: list[Any] = []
        self.delay = 0.0
        self.sent = self.live = self.peak = 0
        self.on_send: Callable[[int], None] = lambda _live: None
        self._lock = threading.Lock()

    def create(self, **_request: Any) -> Any:
        with self._lock:
            self.sent += 1
            self.live += 1
            self.peak = max(self.peak, self.live)
            step = self.script.pop(0) if self.script else answer(usage())
            self.on_send(self.live)
        time.sleep(self.delay)
        with self._lock:
            self.live -= 1
        if isinstance(step, Exception):
            raise step
        return step


def install_sdk(monkeypatch: pytest.MonkeyPatch) -> Sdk:
    """OCR calls reach the returned fake, for the default model.

    The caller sets the data root. No setting is patched here: from pytest 9.2
    ``monkeypatch`` cannot undo two patches of one attribute of the lazy
    ``settings``, and the failed undo leaks every other patch of that test.
    """
    fake = Sdk()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(ocr_llm, "_client", PageClient(fake))
    monkeypatch.setattr("pursue_index.anthropic_retry._FIRST_BACKOFF_S", 0.0)
    return fake
