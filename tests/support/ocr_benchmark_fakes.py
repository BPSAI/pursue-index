"""Shared fakes for the OCR benchmark harness tests.

The Anthropic SDK is faked here; nothing that uses these makes a network call.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

FIXTURE_PDF = Path(__file__).resolve().parents[1] / "fixtures" / "ocr_three_page.pdf"


# ---------------------------------------------------------------------------
# fakes
# ---------------------------------------------------------------------------
class _FakeUsage:
    def __init__(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.cache_read_input_tokens = 0
        self.cache_creation_input_tokens = 0


class _FakeContentBlock:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeMessage:
    def __init__(self, text: str, usage: _FakeUsage) -> None:
        self.content = [_FakeContentBlock(text)]
        self.usage = usage


class _FakeMessages:
    def __init__(self, reply_text: str) -> None:
        self.calls: list[dict[str, Any]] = []
        self._reply_text = reply_text

    def create(self, **kwargs: Any) -> _FakeMessage:
        self.calls.append(kwargs)
        return _FakeMessage(self._reply_text, _FakeUsage(1200, 400))


class _FakeAnthropic:
    def __init__(self, reply_text: str = '{"text": "page text", "confidence": 90}') -> None:
        self.messages = _FakeMessages(reply_text)
