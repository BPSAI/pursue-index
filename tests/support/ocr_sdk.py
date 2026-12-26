"""A fake Anthropic SDK client for OCR, to put under the real ``PageClient``."""

from __future__ import annotations

import base64
import io
import threading
import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
from PIL import Image

from pursue_index.anthropic_client import PageClient
from pursue_index.ocr import llm as ocr_llm

PAGE_USD = 1_000 * 3.00 / 1e6 + 1_000 * 15.00 / 1e6  # what ``usage()`` costs

# A first request at its worst: the whole prompt at the cache-write price and all
# 4,096 output tokens. It costs ``ocr.budget.MAX_CALL_USD``.
WORST_TOKENS: dict[str, int | None] = {
    "input_tokens": 0, "output_tokens": 4_096, "cache_creation_input_tokens": 1_600 + 1_000 + 20,
}
WORST_USD = (2_620 * 3.75 + 4_096 * 15.00) / 1e6


def usage(**tokens: int | None) -> SimpleNamespace:
    counts = {"input_tokens": 1_000, "output_tokens": 1_000,
              "cache_read_input_tokens": None, "cache_creation_input_tokens": None}
    return SimpleNamespace(**{**counts, **tokens})


def answer(used: object) -> SimpleNamespace:
    return SimpleNamespace(
        content=[SimpleNamespace(text='{"text": "new", "confidence": 90}')], usage=used
    )


def status_error(status: int, message: str = "scripted") -> anthropic.APIStatusError:
    response = SimpleNamespace(status_code=status, headers={}, request=None)
    return anthropic.APIStatusError(message, response=response, body=None)  # type: ignore[arg-type]


def _page_width(request: dict[str, Any]) -> int:
    data = request["messages"][0]["content"][0]["source"]["data"]
    return Image.open(io.BytesIO(base64.b64decode(data))).width


class Sdk:
    """``script`` is used up one entry per request; after it, every request is
    answered with ``usage(**tokens)``. An exception in the script is raised.

    A page is known by its width: ``pages`` lists the ones sent, and the content
    filter blocks those in ``blocked``."""

    def __init__(self) -> None:
        self.messages = self
        self.script: list[Any] = []
        self.pages: list[int] = []
        self.requests: list[dict[str, Any]] = []
        self.blocked: set[int] = set()
        self.tokens: dict[str, int | None] = {}
        self.delay = 0.0
        self.sent = self.live = self.peak = 0
        self.on_send: Callable[[int], None] = lambda _live: None
        self._lock = threading.Lock()

    def create(self, **request: Any) -> Any:
        page = _page_width(request)
        with self._lock:
            self.pages.append(page)
            self.requests.append(request)
            self.sent += 1
            self.live += 1
            self.peak = max(self.peak, self.live)
            step = self.script.pop(0) if self.script else answer(usage(**self.tokens))
            self.on_send(self.live)
        time.sleep(self.delay)
        with self._lock:
            self.live -= 1
        if page in self.blocked:
            raise status_error(400, "Output blocked by content filtering policy")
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
