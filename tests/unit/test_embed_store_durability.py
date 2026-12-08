"""The embed store survives interruption without buying vectors twice.

An index that cannot be read stops the run before any paid call, a partial
trailing vector never shifts the vectors after it, and every finished batch is
on disk before the next one is bought.
"""

from __future__ import annotations

import json
import os
import struct
from pathlib import Path

import pytest

from pursue_index.embed.pipeline import embed_run
from pursue_index.embed.store import IndexRow, load_prior_index_rows, write_index
from pursue_index.embed.voyage import EmbedResult

DIM = 4
STRIDE = DIM * 4


def vector_for(text: str) -> list[float]:
    return [float(ord(text[0])), float(len(text)), 1.0, 2.0]


class FakeEmbedder:
    model = "voyage-3"
    usd_per_million_tokens = 0.06

    def __init__(self, interrupt_on_call: int | None = None) -> None:
        self.calls: list[list[str]] = []
        self.interrupt_on_call = interrupt_on_call

    def embed_texts(self, texts: list[str], input_type: str = "document") -> EmbedResult:
        if len(self.calls) + 1 == self.interrupt_on_call:
            raise KeyboardInterrupt
        self.calls.append(list(texts))
        return EmbedResult(vectors=[vector_for(t) for t in texts], total_tokens=1)


class Store:
    """One card's pages plus the embed store built from them."""

    def __init__(self, root: Path) -> None:
        self.ocr, self.out = root / "ocr", root / "embeddings"
        self.index = self.out / "voyage-3" / "index.json"
        self.vectors = self.out / "voyage-3" / "vectors.bin"

    def pages(self, *texts: str) -> None:
        card = self.ocr / "card"
        card.mkdir(parents=True, exist_ok=True)
        (card / "meta.json").write_text(json.dumps({"status": "ok"}))
        rows = [json.dumps({"page": i, "text": t}) for i, t in enumerate(texts, start=1)]
        (card / "pages.jsonl").write_text("\n".join(rows) + "\n")

    def embed(self, embedder: FakeEmbedder | None = None, **kwargs: object) -> list[str]:
        """Run the stage; return the texts that were paid for."""
        embedder = embedder or FakeEmbedder()
        embed_run(self.ocr, self.out, embedder, **kwargs)  # type: ignore[arg-type]
        return [t for call in embedder.calls for t in call]

    def stored(self) -> dict[int, list[float]]:
        """Each indexed page's vector, read back at its offset."""
        raw = self.vectors.read_bytes()
        assert len(raw) % STRIDE == 0
        rows = load_prior_index_rows(self.index)
        assert all(r.offset % STRIDE == 0 for r in rows)
        return {r.page: list(struct.unpack_from(f"<{DIM}f", raw, r.offset)) for r in rows}


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path)


def _expected(*texts: str) -> dict[int, list[float]]:
    return {i: vector_for(t) for i, t in enumerate(texts, start=1)}


# --- the index -------------------------------------------------------------


def test_an_interrupted_index_write_leaves_the_old_index(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.pages("alpha")
    store.embed()
    before = store.index.read_bytes()

    def interrupted(*_a: object, **_k: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupted)
        with pytest.raises(KeyboardInterrupt):
            write_index(store.index, "voyage-3", DIM, [IndexRow("other", 1, "sha", 0)])

    assert store.index.read_bytes() == before
    assert sorted(p.name for p in store.index.parent.iterdir()) == ["index.json", "vectors.bin"]


ROW = {"card_id": "card", "page": 1, "text_sha": "s", "offset": 0}


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b'{"model_id": "voyage-3", "dim": 4, "pages": [{"card_', id="truncated"),
        pytest.param(b"\xff\xfe\x00", id="not-text"),
        pytest.param(b"[]", id="not-an-object"),
        pytest.param(b'{"dim": 4}', id="no-pages"),
        pytest.param(b'{"dim": 4, "pages": {}}', id="pages-not-a-list"),
        pytest.param(b'{"dim": 4, "pages": [{"card_id": "card"}]}', id="row-missing-fields"),
        pytest.param(json.dumps({"dim": 0, "pages": [ROW]}).encode(), id="rows-without-dim"),
    ],
)
def test_an_unreadable_index_stops_before_any_paid_call(store: Store, content: bytes) -> None:
    store.pages("alpha")
    store.embed()
    vectors = store.vectors.read_bytes()
    store.index.write_bytes(content)
    store.pages("alpha", "beta")
    embedder = FakeEmbedder()

    with pytest.raises(RuntimeError) as stopped:
        store.embed(embedder)

    assert str(store.index) in str(stopped.value)
    assert embedder.calls == []
    assert store.index.read_bytes() == content
    assert store.vectors.read_bytes() == vectors


def test_a_missing_vector_file_stops_before_any_paid_call(store: Store) -> None:
    """Lost vectors are restored or rebuilt on purpose, not silently re-bought."""
    store.pages("alpha")
    store.embed()
    index = store.index.read_bytes()
    store.vectors.unlink()
    store.pages("alpha", "beta")
    embedder = FakeEmbedder()

    with pytest.raises(RuntimeError) as stopped:
        store.embed(embedder)

    assert str(store.vectors) in str(stopped.value)
    assert embedder.calls == []
    assert store.index.read_bytes() == index


# --- the vector file -------------------------------------------------------


def test_a_partial_trailing_vector_is_trimmed_before_the_next_append(store: Store) -> None:
    store.pages("alpha")
    store.embed()
    with store.vectors.open("ab") as fh:
        fh.write(b"\x01" * (STRIDE - 3))
    store.pages("alpha", "beta")

    assert store.embed() == ["beta"]

    assert store.vectors.stat().st_size == 2 * STRIDE
    assert store.stored() == _expected("alpha", "beta")


def test_a_partial_first_vector_is_trimmed_when_there_is_no_index(store: Store) -> None:
    """An append cut short on the very first batch leaves bytes and no index."""
    store.pages("alpha")
    store.vectors.parent.mkdir(parents=True)
    store.vectors.write_bytes(b"\x01" * 5)

    store.embed()

    assert store.stored() == _expected("alpha")


def test_a_page_whose_vector_was_cut_is_embedded_again(store: Store) -> None:
    store.pages("alpha", "beta", "gamma")
    store.embed()
    os.truncate(store.vectors, 2 * STRIDE + 3)

    assert store.embed() == ["gamma"]

    assert store.stored() == _expected("alpha", "beta", "gamma")


def test_a_cut_page_outside_the_run_never_takes_another_pages_vector(store: Store) -> None:
    """``limit`` leaves one cut page for later; its old offset is now reused."""
    store.pages("alpha", "beta", "gamma")
    store.embed()
    os.truncate(store.vectors, STRIDE + 3)

    assert store.embed(limit=1) == ["beta"]
    assert store.stored() == _expected("alpha", "beta")

    assert store.embed() == ["gamma"]
    assert store.stored() == _expected("alpha", "beta", "gamma")


def test_a_page_stored_off_a_vector_boundary_is_embedded_again(store: Store) -> None:
    """A store that was appended to after a partial vector holds shifted rows."""
    store.pages("alpha", "beta", "gamma")
    store.embed()
    raw = store.vectors.read_bytes()
    store.vectors.write_bytes(raw[:STRIDE] + b"\x01" * 4 + raw[STRIDE:])
    rows = load_prior_index_rows(store.index)
    for row in rows[1:]:
        row.offset += 4
    write_index(store.index, "voyage-3", DIM, rows)

    assert store.embed() == ["beta", "gamma"]

    assert store.stored() == _expected("alpha", "beta", "gamma")


def test_a_run_with_nothing_to_embed_still_trims(store: Store) -> None:
    store.pages("alpha")
    store.embed()
    with store.vectors.open("ab") as fh:
        fh.write(b"\x01" * 3)

    assert store.embed() == []

    assert store.stored() == _expected("alpha")


# --- each batch ------------------------------------------------------------


def test_an_interrupt_keeps_the_batches_already_paid_for(store: Store) -> None:
    store.pages("alpha", "beta", "gamma")

    with pytest.raises(KeyboardInterrupt):
        store.embed(FakeEmbedder(interrupt_on_call=3), batch_size=1)

    assert store.stored() == _expected("alpha", "beta")
    assert store.embed(batch_size=1) == ["gamma"]
    assert store.stored() == _expected("alpha", "beta", "gamma")
