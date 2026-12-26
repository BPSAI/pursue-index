"""``pursue clean run`` counts every request that reached the API.

A request counts at its usage, or at the page's worst case when the usage is
unknown: it failed after it was sent, or the response did not say. Only a
request the API turned away unread is free. The real ``clean_page`` and
``PageClient`` run over a scripted SDK client.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from pursue_index.anthropic_client import PageClient
from pursue_index.anthropic_retry import UNCERTAIN_RETRIES
from pursue_index.clean import client as clean_client
from pursue_index.clean import page_loop, runner
from tests.support import api_errors as err

_MODEL = "claude-haiku-4-5-20251001"
_PAGE = "page one of the scanned report, with teh usual errors"
WORST = clean_client.max_page_cost_usd(_PAGE)
USED = err.usage()
USED_USD = clean_client.estimate_cost_usd(
    input_tokens=1_000, output_tokens=1_000, cache_read_tokens=0, cache_creation_tokens=0
)
ATTEMPTS = 1 + UNCERTAIN_RETRIES


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> err.ScriptedSdk:
    fake = err.ScriptedSdk(default=err.text_reply(_PAGE.upper(), USED))
    monkeypatch.setattr(clean_client, "_client", PageClient(fake))
    monkeypatch.setattr("pursue_index.anthropic_retry._FIRST_BACKOFF_S", 0.0)
    return fake


def _run(tmp_path: Path, budget: float = 10.0) -> runner.CardReport:
    pages = tmp_path / "pages.jsonl"
    pages.write_text(json.dumps({"page": 1, "text": _PAGE}) + "\n")
    return runner.run_card(
        card_id="card", pages_path=pages, sidecar_path=tmp_path / "cleaned.jsonl",
        model_id=_MODEL, budget_usd=budget, running_cost_usd=0.0,
    )


def _failed_spend(tmp_path: Path) -> Any:
    with pytest.raises(runner.CleanPageError) as caught:
        _run(tmp_path)
    return caught.value


def test_an_answer_counts_at_its_usage(sdk: err.ScriptedSdk, tmp_path: Path) -> None:
    assert _run(tmp_path).cost_usd == pytest.approx(USED_USD)


@pytest.mark.parametrize("missing", [None, err.usage(input_tokens=0, output_tokens=0)])
def test_an_answer_without_usage_counts_at_the_worst_case(
    missing: Any, sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [err.text_reply(_PAGE.upper(), missing)]
    assert _run(tmp_path).cost_usd == pytest.approx(WORST)


@pytest.mark.parametrize("failure", [err.timeout, err.reset, lambda: err.status_error(500)])
def test_a_failed_attempt_then_an_answer_counts_both(
    failure: Any, sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [failure()]
    report = _run(tmp_path)
    assert sdk.sent == 2
    assert report.cost_usd == pytest.approx(WORST + USED_USD)


@pytest.mark.parametrize("failure", [err.timeout, err.reset, lambda: err.status_error(503)])
def test_every_attempt_sent_then_lost_counts_at_the_worst_case(
    failure: Any, sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [failure() for _ in range(ATTEMPTS)]
    caught = _failed_spend(tmp_path)
    assert sdk.sent == ATTEMPTS
    assert caught.partial_cost_usd == pytest.approx(ATTEMPTS * WORST)
    assert caught.card_id == "card"


def test_a_filter_block_counts_at_the_worst_case(sdk: err.ScriptedSdk, tmp_path: Path) -> None:
    """Assumed billed until a real bill shows a filter block is free."""
    sdk.script = [err.filter_block()]
    report = _run(tmp_path)
    assert report.pages_skipped == 1
    assert report.cost_usd == pytest.approx(WORST)
    row = json.loads((tmp_path / "cleaned.jsonl").read_text())
    assert row["cleanup_skipped"] == "content_filter"


@pytest.mark.parametrize("refused", [
    lambda: err.status_error(401), lambda: err.status_error(403),
    lambda: err.status_error(404), lambda: err.status_error(413),
    lambda: err.status_error(400, err.CREDIT_MESSAGE, "invalid_request_error"),
])
def test_a_request_refused_unread_is_free(
    refused: Any, sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [refused()]
    caught = _failed_spend(tmp_path)
    assert caught.partial_cost_usd == 0.0


def test_throttles_and_unmade_connections_are_free(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [err.status_error(429), err.status_error(529)] + [
        err.never_connected() for _ in range(ATTEMPTS)
    ]
    caught = _failed_spend(tmp_path)
    assert caught.partial_cost_usd == 0.0


@pytest.mark.parametrize("step", ["row_from_clean", "write_row"])
def test_a_billed_answer_counts_when_the_page_fails_after_it(
    sdk: err.ScriptedSdk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    def disk_full(*args: Any, **kwargs: Any) -> Any:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(runner.clean_sidecar, step, disk_full)
    failed = _failed_spend(tmp_path)
    assert isinstance(failed.__cause__, OSError)
    assert failed.partial_cost_usd == pytest.approx(USED_USD)


def test_a_page_reserves_every_attempt_it_may_send() -> None:
    item = page_loop.PageInput(page=1, raw_text=_PAGE, max_cost_usd=WORST)
    assert item.reserve_usd == pytest.approx(ATTEMPTS * WORST)
