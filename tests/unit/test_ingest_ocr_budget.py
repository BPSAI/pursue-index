"""``pursue ingest run --from-diff`` runs its OCR stage under a cost cap too."""

from __future__ import annotations

from pathlib import Path

import pytest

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
    return install_sdk(corpus.root, monkeypatch)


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
