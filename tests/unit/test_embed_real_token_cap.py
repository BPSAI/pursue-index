"""``pursue embed run`` stops at its cap on the tokens it was billed for.

The chars/4 estimate is only a check before the run starts. Each batch then
adds the ``total_tokens`` the embedder reports, priced at the run's rate, and
the run stops once that reaches the cap. A batch that reports no tokens counts
at its worst case, one token per byte.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pursue_index.embed import pipeline as embed_pipeline
from pursue_index.embed.spend import EmbedCapReachedError
from pursue_index.embed.voyage import EmbedResult

_RATE = 1.0  # USD per million tokens


class _BilledEmbedder:
    """Bills far more than chars/4 suggests: ``tokens`` per batch."""

    model = "voyage-3"
    usd_per_million_tokens = _RATE

    def __init__(self, tokens: int) -> None:
        self.tokens = tokens
        self.batches = 0

    def embed_texts(self, texts: list[str], input_type: str = "document") -> EmbedResult:
        self.batches += 1
        return EmbedResult(vectors=[[1.0, 0.0] for _ in texts], total_tokens=self.tokens)


def _ocr(tmp_path: Path, pages: int) -> Path:
    card = tmp_path / "ocr" / "card"
    card.mkdir(parents=True)
    (card / "meta.json").write_text(json.dumps({"status": "ok"}))
    (card / "pages.jsonl").write_text("".join(
        json.dumps({"page": n, "text": f"page {n} text"}) + "\n" for n in range(1, pages + 1)
    ))
    return card.parent


def _index_rows(tmp_path: Path) -> int:
    index = json.loads((tmp_path / "out" / "voyage-3" / "index.json").read_text())
    return len(index["pages"])


def test_the_run_stops_once_billed_tokens_reach_the_cap(tmp_path: Path) -> None:
    embedder = _BilledEmbedder(tokens=1_000_000)  # $1.00 a batch
    with pytest.raises(EmbedCapReachedError) as caught:
        embed_pipeline.embed_run(
            ocr_dir=_ocr(tmp_path, 10), out_root=tmp_path / "out", embedder=embedder,
            batch_size=2, cost_cap_usd=2.5,
        )
    assert embedder.batches == 3, "the batch that reached the cap was the last bought"
    assert caught.value.summary.spent_usd == pytest.approx(3.0)
    assert caught.value.summary.embedded == 6
    assert _index_rows(tmp_path) == 6, "every batch paid for is saved"


def test_a_run_under_the_cap_reports_what_it_was_billed(tmp_path: Path) -> None:
    summary = embed_pipeline.embed_run(
        ocr_dir=_ocr(tmp_path, 4), out_root=tmp_path / "out",
        embedder=_BilledEmbedder(tokens=100_000), batch_size=2, cost_cap_usd=1.0,
    )
    assert summary.spent_usd == pytest.approx(0.2)


def test_a_batch_that_reports_no_tokens_counts_one_token_per_byte(tmp_path: Path) -> None:
    summary = embed_pipeline.embed_run(
        ocr_dir=_ocr(tmp_path, 2), out_root=tmp_path / "out",
        embedder=_BilledEmbedder(tokens=0), batch_size=2, cost_cap_usd=1.0,
    )
    sent = len(b"page 1 text") + len(b"page 2 text")
    assert summary.spent_usd == pytest.approx(sent * _RATE / 1e6)
