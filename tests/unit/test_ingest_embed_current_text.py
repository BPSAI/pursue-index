"""A card is done only when its vectors were built from its current text.

OCR records the new ``pdf_sha256`` before embed starts, so the bytes-changed
scope cannot see a card whose OCR finished and whose embed did not. The embed
stage decides for itself, from the hash of the text each vector was built from.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pursue_index.cli import embed_cli
from pursue_index.config import settings
from pursue_index.embed.store import load_prior_index_rows, text_sha
from tests.support.ingest_corpus import A, B, Corpus, staged_corpus

NEW_TEXT = [f"new {A}", f"new {B}"]


@pytest.fixture
def corpus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Corpus:
    made = staged_corpus(tmp_path, monkeypatch)
    made.broken.clear()
    return made


def _embedded_shas() -> dict[str, str]:
    index = settings.embeddings_dir / settings.embed_model / "index.json"
    return {r.card_id: r.text_sha for r in load_prior_index_rows(index)}


def _assert_recovered(corpus: Corpus) -> None:
    """The next run embeds both cards and reads neither PDF again."""
    second = corpus.run()
    assert second.exit_code == 0, second.output
    assert corpus.embedder.texts == NEW_TEXT, second.output
    assert corpus.ocr_calls == [], "a forced run must not pay for OCR again"
    assert corpus.scope() == []
    assert _embedded_shas() == {A: text_sha(f"new {A}"), B: text_sha(f"new {B}")}

    third = corpus.run()
    assert third.exit_code == 0, third.output
    assert corpus.embedder.texts == [], "current vectors are not rebuilt"


def test_the_next_run_embeds_cards_whose_embed_raised(corpus: Corpus) -> None:
    corpus.embedder.error = RuntimeError("provider down")
    first = corpus.run()
    assert first.exit_code != 0
    assert corpus.ocr_calls and _embedded_shas()[A] == text_sha(f"old {A}")

    corpus.embedder.error = None
    _assert_recovered(corpus)


def test_the_next_run_embeds_cards_after_a_cost_cap_abort(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(corpus.embedder, "usd_per_million_tokens", 1e9)
    first = corpus.run("--cost-cap-usd", "0.01")
    assert isinstance(first.exception, RuntimeError), first.output

    monkeypatch.setattr(corpus.embedder, "usd_per_million_tokens", 0.0)
    _assert_recovered(corpus)


def test_the_next_run_embeds_cards_after_ctrl_c_between_ocr_and_embed(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(**_kw: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(embed_cli, "embed_run_cmd", interrupt)
        first = corpus.run()
    assert first.exit_code != 0
    assert sorted(corpus.ocr_calls) == [A, B]
    assert corpus.embedder.texts == []
    _assert_recovered(corpus)


def test_only_the_card_without_current_vectors_is_embedded(corpus: Corpus) -> None:
    assert corpus.run().exit_code == 0
    pages = settings.ocr_dir / B / "pages.jsonl"
    pages.write_text(json.dumps({"page": 1, "text": "repaired"}) + "\n")

    second = corpus.run()
    assert second.exit_code == 0, second.output
    assert corpus.embedder.texts == ["repaired"]


def test_an_embed_failure_is_taken_up_alongside_another_cards_ocr(corpus: Corpus) -> None:
    """A's embed failed; B's OCR failed. The next run re-reads only B, embeds both."""
    corpus.broken = {B}
    corpus.embedder.error = RuntimeError("provider down")
    assert corpus.run().exit_code != 0

    corpus.broken.clear()
    corpus.embedder.error = None
    second = corpus.run()
    assert second.exit_code == 0, second.output
    assert corpus.scope() == [B]
    assert corpus.ocr_calls == [B]
    assert corpus.embedder.texts == NEW_TEXT


def test_the_dry_run_names_the_cards_left_to_embed(corpus: Corpus) -> None:
    corpus.embedder.error = RuntimeError("provider down")
    corpus.run()
    corpus.embedder.error = None
    dry = corpus.run("--dry-run")
    assert dry.exit_code == 0, dry.output
    assert A in dry.output and B in dry.output
    assert corpus.embedder.texts == []
    assert corpus.scope() == [], "the work-list still names OCR work only"


def test_a_card_outside_the_manifest_is_not_taken_up(corpus: Corpus) -> None:
    assert corpus.run().exit_code == 0
    gone = settings.ocr_dir / "00000000000000cc"
    gone.mkdir()
    (gone / "meta.json").write_text(json.dumps({"status": "ok"}))
    (gone / "pages.jsonl").write_text(json.dumps({"page": 1, "text": "withdrawn"}) + "\n")
    result = corpus.run()
    assert result.exit_code == 0, result.output
    assert corpus.embedder.texts == []


def test_a_page_with_two_rows_settles_on_the_published_one(corpus: Corpus) -> None:
    """Append-only sidecars repeat a page. Embedding both rows would leave the
    older one missing from the index, and the card pending, after every run."""
    assert corpus.run().exit_code == 0
    rows = [
        {"page": 1, "text": "later", "generated_at": "2026-02-01"},
        {"page": 1, "text": "earlier", "generated_at": "2026-01-01"},
    ]
    (settings.ocr_dir / A / "pages.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    corpus.run()
    assert corpus.embedder.texts == ["later"]
    corpus.run()
    assert corpus.embedder.texts == []
