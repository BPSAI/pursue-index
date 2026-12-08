"""The Anthropic client the page stages share: backoff and rate-limit logging.

Every response comes from an in-process transport; nothing touches the network.
"""

from __future__ import annotations

import threading
from typing import Any

import anthropic
import pytest

from pursue_index import anthropic_client
from pursue_index.clean import client as clean_client
from pursue_index.ocr import llm as ocr_llm

_BODY = {
    "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
    "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
    "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
}
_LIMIT_HEADERS = {
    "anthropic-ratelimit-requests-limit": "50",
    "anthropic-ratelimit-requests-remaining": "49",
    "anthropic-ratelimit-input-tokens-reset": "2026-01-01T00:00:00Z",
}
_REQUEST: dict[str, Any] = {
    "model": "m", "max_tokens": 1, "messages": [{"role": "user", "content": "x"}],
}


class _Response:
    """Duck-typed stand-in for the SDK's response object in the hook."""

    def __init__(self, headers: dict[str, str]) -> None:
        self.headers = headers


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, dict[str, Any]]]:
    seen: list[tuple[str, str, dict[str, Any]]] = []

    class _Log:
        def info(self, event: str, **kw: Any) -> None:
            seen.append(("info", event, kw))

        def debug(self, event: str, **kw: Any) -> None:
            seen.append(("debug", event, kw))

    monkeypatch.setattr(anthropic_client, "log", _Log())
    return seen


def _client_answering(
    monkeypatch: pytest.MonkeyPatch, answers: list[tuple[int, dict[str, str]]]
) -> tuple[Any, list[float]]:
    """The real client over a scripted transport, plus the sleeps it makes."""
    import importlib

    base = importlib.import_module("anthropic._base_client")
    http = getattr(base, "httpx2", None) or base.httpx
    script = iter(answers)

    def handler(_request: Any) -> Any:
        status, headers = next(script)
        return http.Response(status, headers=headers, json=_BODY if status == 200 else {})

    real_http_client = anthropic.DefaultHttpxClient
    monkeypatch.setattr(
        anthropic, "DefaultHttpxClient",
        lambda **kw: real_http_client(transport=http.MockTransport(handler), **kw),
    )
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    sleeps: list[float] = []
    monkeypatch.setattr(base.time, "sleep", sleeps.append)
    return anthropic_client.build_page_client(), sleeps


@pytest.mark.parametrize("status", [429, 529])
def test_a_throttled_request_waits_for_retry_after(
    status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, sleeps = _client_answering(
        monkeypatch, [(status, {"retry-after": "37"}), (status, {"retry-after": "90"}), (200, {})]
    )
    assert client.messages.create(**_REQUEST).content[0].text == "ok"
    assert sleeps == [37.0, 90.0]


def test_a_long_throttle_outlasts_the_sdk_default_of_two_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, sleeps = _client_answering(
        monkeypatch, [(429, {"retry-after": "5"})] * 6 + [(200, {})]
    )
    assert client.messages.create(**_REQUEST).content[0].text == "ok"
    assert sleeps == [5.0] * 6


def test_limits_are_logged_once_at_info_and_every_time_at_debug(
    monkeypatch: pytest.MonkeyPatch, events: list[tuple[str, str, dict[str, Any]]]
) -> None:
    client, _ = _client_answering(monkeypatch, [(200, _LIMIT_HEADERS)] * 3)
    for _ in range(3):
        client.messages.create(**_REQUEST)

    assert [level for level, _, _ in events].count("info") == 1
    assert [level for level, _, _ in events].count("debug") == 3
    info = next(kw for level, _, kw in events if level == "info")
    assert info["requests_limit"] == "50"
    assert info["requests_remaining"] == "49"
    assert info["input_tokens_reset"] == "2026-01-01T00:00:00Z"


def test_only_the_known_limit_headers_are_logged(
    events: list[tuple[str, str, dict[str, Any]]],
) -> None:
    hook = anthropic_client.RateLimitLogger()
    hook(_Response({
        **_LIMIT_HEADERS,
        "anthropic-organization-id": "org-secret",
        "anthropic-ratelimit-workspace-name": "ws-secret",
        "request-id": "req-secret",
    }))
    assert events
    assert "secret" not in repr(events)


def test_a_response_without_limit_headers_does_not_use_up_the_info_line(
    events: list[tuple[str, str, dict[str, Any]]],
) -> None:
    hook = anthropic_client.RateLimitLogger()
    hook(_Response({}))
    assert events == []
    hook(_Response(_LIMIT_HEADERS))
    assert [level for level, _, _ in events] == ["debug", "info"]


@pytest.mark.parametrize(
    ("mod", "name"), [(ocr_llm, "_get_anthropic_client"), (clean_client, "_get_client")]
)
def test_concurrent_first_calls_share_one_client(
    mod: Any, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[object] = []
    gate = threading.Barrier(8)

    def slow_build() -> object:
        threading.Event().wait(0.02)
        built.append(object())
        return built[-1]

    monkeypatch.setattr(mod, "_client", None)
    monkeypatch.setattr(anthropic_client, "build_page_client", slow_build)

    def call() -> None:
        gate.wait(5)
        getattr(mod, name)()

    threads = [threading.Thread(target=call) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(built) == 1
