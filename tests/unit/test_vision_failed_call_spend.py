"""A call that fails may still be billed, so the cap charges it at its worst case.

A rate-limit or overload refusal is the exception: nothing was generated.
"""

from __future__ import annotations

import http.server
import threading
from pathlib import Path

import pytest

from pursue_index.vision import client
from pursue_index.vision.eligibility import EligibleItem
from pursue_index.vision.run import run_vision
from pursue_index.vision.spend import worst_case_call_usd, worst_case_list_usd

_WORST = worst_case_call_usd(client.VISION_MODEL)


def _items(n: int) -> list[EligibleItem]:
    return [EligibleItem(f"img{i}", 1, "img_card", Path("x"), "T") for i in range(n)]


def test_timed_out_calls_exhaust_the_budget_at_the_worst_case_rate(tmp_path: Path) -> None:
    calls: list[object] = []

    def timed_out(img: object) -> dict:
        calls.append(img)
        raise TimeoutError("no reply")

    report = run_vision(
        _items(40), tmp_path, examine_fn=timed_out, load_image_fn=lambda i: i, budget_usd=1.0,
    )
    assert len(calls) == int(1.0 // _WORST)
    assert report.spent_usd == pytest.approx(len(calls) * _WORST)
    assert report.spent_list_usd == pytest.approx(
        len(calls) * worst_case_list_usd(client.VISION_MODEL)
    )


class _StatusError(Exception):
    """Carries ``status_code`` the way the SDK's ``APIStatusError`` does."""

    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def _run_failing(status_code: int, out: Path):
    calls: list[object] = []

    def refused(img: object) -> dict:
        calls.append(img)
        raise _StatusError(status_code)

    return calls, run_vision(
        _items(40), out, examine_fn=refused, load_image_fn=lambda i: i, budget_usd=1.0,
    )


@pytest.mark.parametrize("status_code", [429, 529])
def test_a_refusal_before_generation_does_not_use_the_budget(
    tmp_path: Path, status_code: int
) -> None:
    calls, report = _run_failing(status_code, tmp_path)
    assert len(calls) == len(report.failures) == len(report.missing) == 40
    assert report.spent_usd == 0
    assert report.spent_list_usd == 0


@pytest.mark.parametrize("status_code", [500, 503, 504])
def test_other_server_errors_are_charged_their_worst_case(
    tmp_path: Path, status_code: int
) -> None:
    calls, report = _run_failing(status_code, tmp_path)
    assert len(calls) == int(1.0 // _WORST)
    assert report.spent_usd == pytest.approx(len(calls) * _WORST)


def test_the_sdk_errors_carry_the_status_the_meter_reads() -> None:
    """The SDK's own 429 and 529 are recognised, and its 500 is not (local server)."""
    anthropic = pytest.importorskip("anthropic")

    class _Refuse(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(int(self.path.split("/")[1]))
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_a: object) -> None:
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), _Refuse) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        seen = {}
        for status in (429, 529, 500):
            sdk = anthropic.Anthropic(
                api_key="test-key", max_retries=0,
                base_url=f"http://127.0.0.1:{server.server_port}/{status}",
            )
            with pytest.raises(anthropic.APIStatusError) as caught:
                sdk.messages.create(
                    model="m", max_tokens=1, messages=[{"role": "user", "content": "x"}]
                )
            seen[status] = client.refused_unbilled(caught.value)
        server.shutdown()
    assert seen == {429: True, 529: True, 500: False}


def test_an_item_that_never_loaded_is_not_charged(tmp_path: Path) -> None:
    """Nothing was sent, so a missing clip does not use up the budget."""
    def missing(_item: EligibleItem) -> object:
        raise FileNotFoundError("no clip")

    report = run_vision(
        _items(40), tmp_path, examine_fn=lambda _i: {}, load_image_fn=missing, budget_usd=1.0,
    )
    assert len(report.failures) == 40
    assert report.spent_usd == 0


def test_the_client_does_not_resend_a_call_the_budget_counted_once(monkeypatch) -> None:
    """The SDK's own retries would each be billable but metered as one call."""
    anthropic = pytest.importorskip("anthropic")
    monkeypatch.setattr(client, "_client", None)
    monkeypatch.setattr("pursue_index.config.credentials.anthropic_api_key", lambda: "test-key")
    built = client._get_anthropic_client()
    assert isinstance(built, anthropic.Anthropic)
    assert built.max_retries == 0
    monkeypatch.setattr(client, "_client", None)
