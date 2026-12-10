"""``pursue ingest run --from-diff`` runs its OCR stage under a cost cap too."""

from __future__ import annotations

from pathlib import Path

import anthropic
import pytest
import typer

from pursue_index.config import settings
from pursue_index.ocr import llm as ocr_llm
from pursue_index.release.rates import OCR_MIN_CAP_USD
from tests.support.ingest_corpus import A, B, Corpus, staged_corpus
from tests.support.ocr_sdk import WORST_TOKENS, WORST_USD, Sdk, answer, install_sdk, usage

REAL_OCR_IMAGE = ocr_llm.ocr_image


def timeout() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=None)  # type: ignore[arg-type]


@pytest.fixture
def corpus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Corpus:
    return staged_corpus(tmp_path, monkeypatch)


@pytest.fixture
def sdk(corpus: Corpus, monkeypatch: pytest.MonkeyPatch) -> Sdk:
    monkeypatch.setattr(ocr_llm, "ocr_image", REAL_OCR_IMAGE)
    return install_sdk(monkeypatch)


def test_a_paid_run_without_a_cap_is_refused_before_the_download(
    corpus: Corpus, sdk: Sdk, monkeypatch: pytest.MonkeyPatch
) -> None:
    downloads: list[object] = []
    monkeypatch.setattr("pursue_index.cli.download_ocr_cli.download_run",
                        lambda **kw: downloads.append(kw))
    result = corpus.run(ocr_budget_usd=None)
    assert result.exit_code == 2, result.output
    assert "--ocr-budget-usd" in result.output
    assert (downloads, sdk.sent, corpus.embedder.texts) == ([], 0, [])


@pytest.mark.parametrize("cap", [None, 0, -1, float("nan"), float("inf")])
def test_nothing_is_promoted_without_a_usable_cap(
    cap: float | None, corpus: Corpus, sdk: Sdk, monkeypatch: pytest.MonkeyPatch
) -> None:
    promoted: list[object] = []
    monkeypatch.setattr("pursue_index.cli.ingest_promote.promote_and_report",
                        lambda *paths: promoted.append(paths))
    result = corpus.run(ocr_budget_usd=cap)
    assert result.exit_code == 2, result.output
    assert "--ocr-budget-usd" in result.output
    assert promoted == []
    assert not (corpus.root / "worklist.txt").exists()

    assert corpus.run(ocr_budget_usd=5.0).exit_code == 0
    assert len(promoted) == 1


def test_a_cap_below_one_page_and_its_retry_is_refused_before_anything(
    corpus: Corpus, sdk: Sdk, monkeypatch: pytest.MonkeyPatch
) -> None:
    promoted: list[object] = []
    downloads: list[object] = []
    monkeypatch.setattr("pursue_index.cli.ingest_promote.promote_and_report",
                        lambda *paths: promoted.append(paths))
    monkeypatch.setattr("pursue_index.cli.download_ocr_cli.download_run",
                        lambda **kw: downloads.append(kw))
    result = corpus.run(ocr_budget_usd=0.2)
    assert result.exit_code == 2, result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert (
        "--ocr-budget-usd: a paid OCR cap must be at least $0.21, one page's first "
        "request plus its retry; got $0.20"
    ) in result.output
    assert (promoted, downloads, sdk.sent, corpus.embedder.texts) == ([], [], 0, [])
    assert not (corpus.root / "worklist.txt").exists()


def test_the_approval_gate_still_comes_before_the_cap(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "pursue_index.cli.ingest_promote.resolve_approved_snapshot", _not_approved
    )
    result = corpus.run(ocr_budget_usd=None)
    assert result.exit_code == 1
    assert "--ocr-budget-usd" not in result.output


def _not_approved(*_args: object) -> Path:
    raise typer.Exit(1)


@pytest.fixture
def one_page_at_a_time(sdk: Sdk, monkeypatch: pytest.MonkeyPatch) -> Sdk:
    """Pages are sent one at a time, so which request passes the cap is fixed.
    Each card has one page, and a page alone never reaches ``OCR_MIN_CAP_USD``
    without a failed attempt, which is counted at its worst case."""
    monkeypatch.setattr(settings, "page_concurrency", 1)
    assert 2 * WORST_USD < OCR_MIN_CAP_USD <= 3 * WORST_USD
    return sdk


def test_the_card_finished_before_the_cap_is_embedded(
    corpus: Corpus, one_page_at_a_time: Sdk
) -> None:
    """The first card's page times out twice and then succeeds, passing the cap."""
    sdk = one_page_at_a_time
    sdk.script = [timeout(), timeout(), answer(usage(**WORST_TOKENS))]
    result = corpus.run(ocr_budget_usd=OCR_MIN_CAP_USD)
    assert result.exit_code == 2, result.output
    assert "BUDGET EXCEEDED" in result.output
    assert sdk.sent == 3
    assert corpus.embedder.texts == ["new"]
    assert sorted(str(corpus.meta(c)["status"]) for c in (A, B)) == ["failed", "ok"]


def test_a_cap_passed_by_the_last_page_still_fails_the_run(
    corpus: Corpus, one_page_at_a_time: Sdk
) -> None:
    """The first card's page times out once; the second card's page passes the cap."""
    sdk = one_page_at_a_time
    sdk.script = [timeout(), *[answer(usage(**WORST_TOKENS))] * 2]
    result = corpus.run(ocr_budget_usd=OCR_MIN_CAP_USD)
    assert result.exit_code == 2, result.output
    assert sdk.sent == 3
    assert corpus.embedder.texts == ["new", "new"]
    assert "not embedded" not in result.output
