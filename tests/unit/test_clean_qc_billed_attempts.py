"""``pursue clean qc run`` counts every request that reached the API.

The real ``grade_page`` runs over a scripted SDK client. A request counts at its
usage, cache writes included, or at the call's worst case when the usage is
unknown. Only a request the API turned away unread is free.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest

from pursue_index.anthropic_retry import UNCERTAIN_RETRIES
from pursue_index.clean.qc import judge, runner
from tests.support import api_errors as err

_MODEL = "claude-sonnet-4-6"
_RAW = "first page raw text"
_CLEANED = "first page cleaned text"
_VERDICT = {"verdict": "pass", "evidence": "", "severity": "none"}
_REPLY = json.dumps({"checks": {"hallucinated_facts": _VERDICT}})
USED_USD = (1_000 * 3.00 + 1_000 * 15.00) / 1e6
WORST = judge.max_call_cost_usd(_RAW, _CLEANED, _MODEL)
ATTEMPTS = 1 + UNCERTAIN_RETRIES


@pytest.fixture
def sdk(monkeypatch: pytest.MonkeyPatch) -> err.ScriptedSdk:
    fake = err.ScriptedSdk(default=err.text_reply(_REPLY, err.usage()))
    monkeypatch.setattr(judge, "_get_client", lambda: fake)
    monkeypatch.setattr("pursue_index.anthropic_retry._FIRST_BACKOFF_S", 0.0)
    return fake


def _write(path: Path, row: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(row) + "\n")
    return path


def _run(tmp_path: Path, budget: float = 10.0) -> runner.CardQcReport:
    return runner.run_card(
        card_id="abcd",
        raw_path=_write(tmp_path / "pages.jsonl", {"page": 1, "text": _RAW}),
        cleaned_path=_write(tmp_path / "pages_cleaned.jsonl", {
            "page": 1, "text_cleaned": _CLEANED,
            "input_sha256": "raw_1", "output_sha256": "cleaned_1",
        }),
        qc_path=tmp_path / "qc.jsonl", judge_model_id=_MODEL, budget_usd=budget,
    )


def _failed(tmp_path: Path) -> Any:
    with pytest.raises(runner.QcPageError) as caught:
        _run(tmp_path)
    return caught.value


def test_an_answer_counts_at_its_usage(sdk: err.ScriptedSdk, tmp_path: Path) -> None:
    report = _run(tmp_path)
    assert report.pages_graded == 1
    assert report.cost_usd == pytest.approx(USED_USD)


def test_cache_writes_are_priced_at_the_cache_write_rate(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [err.text_reply(_REPLY, err.usage(cache_creation_input_tokens=1_000_000))]
    assert _run(tmp_path).cost_usd == pytest.approx(USED_USD + 3.75)


def test_a_reply_that_does_not_parse_counts_at_its_usage(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [err.text_reply("not json", err.usage())]
    report = _run(tmp_path)
    assert report.pages_skipped_judge == 1
    assert report.cost_usd == pytest.approx(USED_USD)


def test_a_reply_that_is_not_text_counts_at_its_usage(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [SimpleNamespace(content=[SimpleNamespace(type="thinking")], usage=err.usage())]
    report = _run(tmp_path)
    assert report.pages_skipped_judge == 1
    assert report.cost_usd == pytest.approx(USED_USD)


def test_an_answer_without_usage_counts_at_the_worst_case(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [err.text_reply(_REPLY, None)]
    assert _run(tmp_path).cost_usd == pytest.approx(WORST)


@pytest.mark.parametrize("failure", [err.timeout, err.reset, lambda: err.status_error(500)])
def test_a_failed_attempt_then_an_answer_counts_both(
    failure: Any, sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [failure()]
    assert _run(tmp_path).cost_usd == pytest.approx(WORST + USED_USD)


@pytest.mark.parametrize("failure", [err.timeout, err.reset, lambda: err.status_error(502)])
def test_every_attempt_sent_then_lost_counts_at_the_worst_case(
    failure: Any, sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [failure() for _ in range(ATTEMPTS)]
    caught = _failed(tmp_path)
    assert sdk.sent == ATTEMPTS
    assert caught.partial_cost_usd == pytest.approx(ATTEMPTS * WORST)


def test_a_filter_block_counts_at_the_worst_case(sdk: err.ScriptedSdk, tmp_path: Path) -> None:
    sdk.script = [err.filter_block()]
    report = _run(tmp_path)
    assert report.pages_skipped_judge == 1
    assert report.cost_usd == pytest.approx(WORST)


@pytest.mark.parametrize("status", [401, 403, 404, 413])
def test_a_request_refused_unread_is_free(
    status: int, sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [err.status_error(status)]
    assert _failed(tmp_path).partial_cost_usd == 0.0


def test_a_throttled_request_is_free(sdk: err.ScriptedSdk, tmp_path: Path) -> None:
    sdk.script = [err.status_error(429)]
    assert _run(tmp_path).cost_usd == pytest.approx(USED_USD)


def _run_two_pages(tmp_path: Path, budget: float) -> runner.CardQcReport:
    raw = tmp_path / "pages.jsonl"
    cleaned = tmp_path / "pages_cleaned.jsonl"
    raw.write_text("".join(json.dumps({"page": p, "text": _RAW}) + "\n" for p in (1, 2)))
    cleaned.write_text("".join(json.dumps({
        "page": p, "text_cleaned": _CLEANED,
        "input_sha256": f"raw_{p}", "output_sha256": f"cleaned_{p}",
    }) + "\n" for p in (1, 2)))
    return runner.run_card(
        card_id="abcd", raw_path=raw, cleaned_path=cleaned,
        qc_path=tmp_path / "qc.jsonl", judge_model_id=_MODEL, budget_usd=budget,
    )


def test_a_page_whose_every_attempt_would_not_fit_is_not_sent(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    with pytest.raises(runner.QcBudgetExceededError) as caught:
        _run(tmp_path, budget=ATTEMPTS * WORST * 0.99)
    assert sdk.sent == 0
    assert caught.value.partial_cost_usd == 0.0


def test_the_cap_holds_when_every_attempt_of_the_last_page_is_billed(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    """After page 1 there is room for some of page 2's billed attempts, not all
    of them: page 2 is not started, so lost attempts cannot pass the cap."""
    budget = ATTEMPTS * WORST + USED_USD / 2
    sdk.script = [err.text_reply(_REPLY, err.usage())] + [err.timeout() for _ in range(ATTEMPTS)]
    with pytest.raises(runner.QcBudgetExceededError) as caught:
        _run_two_pages(tmp_path, budget)
    assert sdk.sent == 1
    assert caught.value.partial_cost_usd == pytest.approx(USED_USD)
    assert caught.value.partial_cost_usd <= budget


def test_a_page_that_fits_with_every_attempt_is_sent(
    sdk: err.ScriptedSdk, tmp_path: Path
) -> None:
    sdk.script = [err.timeout() for _ in range(ATTEMPTS)]
    caught = _failed_under(tmp_path, ATTEMPTS * WORST)
    assert caught.partial_cost_usd == pytest.approx(ATTEMPTS * WORST)


def _failed_under(tmp_path: Path, budget: float) -> Any:
    with pytest.raises(runner.QcPageError) as caught:
        _run(tmp_path, budget=budget)
    return caught.value


def test_a_billed_answer_counts_when_its_row_cannot_be_written(
    sdk: err.ScriptedSdk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def disk_full(*args: Any, **kwargs: Any) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(runner.qc_sidecar, "write_row", disk_full)
    failed = _failed(tmp_path)
    assert isinstance(failed.__cause__, OSError)
    assert failed.partial_cost_usd == pytest.approx(USED_USD)


def test_the_judge_client_has_no_hidden_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    built: list[dict[str, Any]] = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(judge, "_client", None)
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: built.append(kw) or object())
    judge._get_client()
    assert built and built[0]["max_retries"] == 0
