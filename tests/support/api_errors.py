"""Anthropic SDK errors as the SDK itself builds them, for fake clients.

Nothing here touches the network: the responses are built in process.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx

_REQUEST = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
FILTER_MESSAGE = "Output blocked by content filtering policy"
CREDIT_MESSAGE = "Your credit balance is too low to access the Anthropic API."


def status_error(status: int, message: str = "scripted", error_type: str = "api_error") -> Any:
    """The error the SDK raises for ``status``, with the API's JSON body."""
    body = {"type": "error", "error": {"type": error_type, "message": message}}
    response = httpx.Response(status, request=_REQUEST, json=body)
    sdk = anthropic.Anthropic(api_key="test-key", max_retries=0)
    return sdk._make_status_error(message, body=body, response=response)


def filter_block(status: int = 400) -> Any:
    """The content filter's refusal of the model's output."""
    return status_error(status, FILTER_MESSAGE, "invalid_request_error")


def timeout() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=_REQUEST)


def reset() -> anthropic.APIConnectionError:
    """A connection that dropped after the request went out."""
    error = anthropic.APIConnectionError(request=_REQUEST)
    error.__cause__ = httpx.RemoteProtocolError("peer closed connection")
    return error


def never_connected() -> anthropic.APIConnectionError:
    """A connection that was never made, so nothing was sent."""
    error = anthropic.APIConnectionError(request=_REQUEST)
    error.__cause__ = httpx.ConnectError("connection refused")
    return error


def usage(**tokens: int | None) -> SimpleNamespace:
    counts: dict[str, int | None] = {
        "input_tokens": 1_000, "output_tokens": 1_000,
        "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
    }
    return SimpleNamespace(**{**counts, **tokens})


def text_reply(text: str, used: Any) -> SimpleNamespace:
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)], usage=used, stop_reason="end_turn"
    )


class ScriptedSdk:
    """A fake ``anthropic.Anthropic``: each request takes the next scripted step.

    A step that is an exception is raised; anything else is returned. Once the
    script is used up, ``default`` answers.
    """

    def __init__(self, default: Any) -> None:
        self.messages = self
        self.script: list[Any] = []
        self.default = default
        self.sent = 0

    def create(self, **_request: Any) -> Any:
        self.sent += 1
        step = self.script.pop(0) if self.script else self.default
        if isinstance(step, BaseException):
            raise step
        return step
