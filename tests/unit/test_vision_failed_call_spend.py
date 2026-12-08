"""A call that fails may still be billed, so the cap charges it at its worst case."""

from __future__ import annotations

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
