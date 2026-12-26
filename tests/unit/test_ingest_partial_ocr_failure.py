"""``pursue ingest run --from-diff`` when OCR fails for some of its cards.

The cards that succeeded are embedded in the same run. A failed card keeps the
sha its rows were read from, which keeps it in scope until it succeeds.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import typer

from pursue_index.cli.ingest_from_diff import run_scoped_stages
from pursue_index.config import settings
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.scrape.types import CardMetadata
from tests.support.ingest_corpus import A, B, Corpus, sha, staged_corpus


@pytest.fixture
def corpus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Corpus:
    return staged_corpus(tmp_path, monkeypatch)


def test_the_next_run_takes_up_only_the_card_that_failed(corpus: Corpus) -> None:
    first = corpus.run()
    assert corpus.scope() == [A, B], first.output
    assert corpus.embedder.texts == [f"new {A}"], "A is embedded and B is not"
    assert first.exit_code == 1
    last_line = first.output.strip().splitlines()[-1]
    assert B in last_line and A not in last_line

    corpus.broken.clear()
    second = corpus.run()
    assert corpus.scope() == [B], second.output
    assert corpus.embedder.texts == [f"new {B}"]
    assert second.exit_code == 0, second.output
    assert corpus.meta(B)["pdf_sha256"] == sha(f"new {B}".encode())


def test_a_card_that_keeps_failing_stays_in_scope(corpus: Corpus) -> None:
    for _ in range(3):
        result = corpus.run()
        assert B in corpus.scope(), result.output
        assert result.exit_code == 1, result.output
        meta = corpus.meta(B)
        assert meta["status"] == "failed"
        assert meta["pdf_sha256"] == corpus.old_sha(B)


def test_a_card_failing_its_first_ocr_records_the_bytes_it_read(corpus: Corpus) -> None:
    (settings.ocr_dir / B / "meta.json").unlink()
    (settings.ocr_dir / B / "pages.jsonl").unlink()
    ocr_pipeline.ocr_card(
        CardMetadata(card_id=B, title="t", asset_type="PDF", agency="a"),
        corpus.root / f"{B}.pdf", settings.ocr_dir / B, engine="llm",
        pool=None, force=True,
    )
    assert corpus.meta(B)["status"] == "failed"
    assert corpus.meta(B)["pdf_sha256"] == sha(f"new {B}".encode())


def test_an_ocr_stage_that_never_started_embeds_nothing(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    embedded: list[object] = []

    def refuse(**_kw: object) -> None:
        raise typer.Exit(code=1)

    cli = "pursue_index.cli"
    monkeypatch.setattr(f"{cli}.download_ocr_cli.ocr_run", refuse)
    monkeypatch.setattr(f"{cli}.embed_cli.embed_run_cmd", lambda **kw: embedded.append(kw))
    with pytest.raises(typer.Exit):
        run_scoped_stages(corpus.root / "latest.json", corpus.root / "worklist.txt")
    assert embedded == []
