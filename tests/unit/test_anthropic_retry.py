"""How often the page client retries each kind of failure, and how long it waits.

Responses come from an in-process transport and ``time.sleep`` is recorded
instead of slept, so nothing here touches the network or takes real time.
"""

from __future__ import annotations

import importlib
from email.utils import formatdate
from typing import Any

import anthropic
import pytest

from pursue_index import anthropic_client

_BASE = importlib.import_module("anthropic._base_client")
_HTTP = getattr(_BASE, "httpx2", None) or _BASE.httpx
_BODY = {
    "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
    "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
    "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
}
_OK: tuple[int, dict[str, str]] = (200, {})


class _Api:
    """The real page client over a scripted transport.

    Each script entry is ``(status, headers)`` or an exception class to raise;
    the last entry repeats.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.script: list[Any] = [_OK]
        self.sent: list[Any] = []
        self.sleeps: list[float] = []
        self.now = 1_800_000_000.0
        real_http_client = anthropic.DefaultHttpxClient
        monkeypatch.setattr(
            anthropic, "DefaultHttpxClient",
            lambda **kw: real_http_client(transport=_HTTP.MockTransport(self._answer), **kw),
        )
        monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
        monkeypatch.setattr("time.sleep", self._sleep)
        monkeypatch.setattr("time.time", lambda: self.now)
        self.client = anthropic_client.build_page_client()

    def _sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def _answer(self, request: Any) -> Any:
        step = self.script[min(len(self.sent), len(self.script) - 1)]
        self.sent.append(request)
        if isinstance(step, type):
            raise step("scripted", request=request)
        status, headers = step
        return _HTTP.Response(status, headers=headers, json=_BODY if status == 200 else {})

    def create(self, *script: Any) -> str:
        self.script = list(script)
        message = self.client.messages.create(
            model="m", max_tokens=1, messages=[{"role": "user", "content": "x"}]
        )
        return str(message.content[0].text)


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> _Api:
    return _Api(monkeypatch)


@pytest.mark.parametrize(("failure", "retries"), [
    ((429, {}), 8),
    ((529, {}), 8),
    ((500, {}), 2),
    ((502, {}), 2),
    ((503, {}), 2),
    ((504, {}), 2),
    (_HTTP.ReadTimeout, 2),
    (_HTTP.ConnectTimeout, 2),
    (_HTTP.ConnectError, 2),
    (_HTTP.RemoteProtocolError, 2),
    ((400, {}), 0),
    ((401, {}), 0),
])
def test_each_kind_of_failure_has_its_own_retry_count(
    api: _Api, failure: Any, retries: int
) -> None:
    with pytest.raises(anthropic.APIError):
        api.create(failure)
    assert len(api.sent) == 1 + retries
    assert len(api.sleeps) == retries
    assert all(0 < s <= 8 for s in api.sleeps), "short backoff without a retry-after"


def test_throttles_do_not_use_up_the_retries_for_other_failures(api: _Api) -> None:
    script = [(429, {})] * 5 + [(500, {})] * 2 + [(529, {})] * 3 + [_OK]
    assert api.create(*script) == "ok"
    api.sent.clear()
    with pytest.raises(anthropic.InternalServerError):
        api.create(*[(429, {})] * 5, *[(500, {})] * 3, _OK)


def test_the_server_can_rule_a_retry_out(api: _Api) -> None:
    with pytest.raises(anthropic.RateLimitError):
        api.create((429, {"x-should-retry": "false"}))
    assert len(api.sent) == 1


def test_the_read_timeout_is_minutes_below_the_sdk_default(api: _Api) -> None:
    api.create(_OK)
    timeout = api.sent[0].extensions["timeout"]
    assert timeout["read"] == 240
    assert timeout["connect"] <= 10


# --- retry-after -----------------------------------------------------------
def test_a_day_long_retry_after_fails_the_page_at_once(api: _Api) -> None:
    with pytest.raises(RuntimeError, match=r"HTTP 429.*86400 s.*300 s") as caught:
        api.create((429, {"retry-after": "86400"}), _OK)
    assert api.sleeps == []
    assert len(api.sent) == 1
    assert isinstance(caught.value.__cause__, anthropic.RateLimitError)


@pytest.mark.parametrize("headers", [
    {"retry-after": "301"},
    {"retry-after-ms": "301000"},
    {"retry-after": formatdate(1_800_000_000 + 3600, usegmt=True)},
    {"retry-after": "inf"},
    {"retry-after": "nan"},
])
@pytest.mark.parametrize("status", [429, 503, 529])
def test_every_form_of_an_overlong_wait_fails_the_page(
    api: _Api, status: int, headers: dict[str, str]
) -> None:
    with pytest.raises(RuntimeError, match="longest single wait"):
        api.create((status, headers), _OK)
    assert api.sleeps == []


def test_repeated_waits_fail_when_the_total_passes_fifteen_minutes(api: _Api) -> None:
    with pytest.raises(RuntimeError, match=r"960 s.*900 s"):
        api.create((429, {"retry-after": "240"}))
    assert api.sleeps == [240, 240, 240]


def test_waits_up_to_the_limits_are_honoured(api: _Api) -> None:
    assert api.create(*[(429, {"retry-after": "300"})] * 3, _OK) == "ok"
    assert api.sleeps == [300, 300, 300]


def test_the_total_starts_again_for_the_next_page(api: _Api) -> None:
    script = [(429, {"retry-after": "300"})] * 2 + [_OK]
    for _ in range(3):
        api.sent.clear()
        assert api.create(*script) == "ok"


@pytest.mark.parametrize("value", ["0", "-5", "soon"])
def test_an_unusable_retry_after_falls_back_to_the_short_backoff(
    api: _Api, value: str
) -> None:
    assert api.create((429, {"retry-after": value}), _OK) == "ok"
    assert len(api.sleeps) == 1
    assert 0 < api.sleeps[0] <= 8
