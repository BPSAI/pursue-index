"""``pursue ingest run --from-diff`` runs its OCR stage under a cost cap too."""

from __future__ import annotations

from pathlib import Path

import pytest
import typer

from pursue_index.ocr import llm as ocr_llm
from tests.support.ingest_corpus import A, B, Corpus, staged_corpus
from tests.support.ocr_sdk import PAGE_USD, Sdk, install_sdk

REAL_OCR_IMAGE = ocr_llm.ocr_image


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


def test_the_card_finished_before_the_cap_is_embedded(corpus: Corpus, sdk: Sdk) -> None:
    result = corpus.run(ocr_budget_usd=PAGE_USD / 2)
    assert result.exit_code == 2, result.output
    assert "BUDGET EXCEEDED" in result.output
    assert sdk.sent == 1
    assert corpus.embedder.texts == ["new"]
    assert sorted(str(corpus.meta(c)["status"]) for c in (A, B)) == ["failed", "ok"]


def test_a_cap_passed_by_the_last_page_still_fails_the_run(corpus: Corpus, sdk: Sdk) -> None:
    result = corpus.run(ocr_budget_usd=PAGE_USD * 1.5)
    assert result.exit_code == 2, result.output
    assert sdk.sent == 2
    assert corpus.embedder.texts == ["new", "new"]
    assert "not embedded" not in result.output
