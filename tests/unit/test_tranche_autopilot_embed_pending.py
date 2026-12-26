"""The autopilot has no embed stage, so it must not ship vectors built from
text a card no longer has."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pursue_index.embed.store import IndexRow, text_sha, write_index
from pursue_index.tranche_autopilot.worklists import preview_scope
from tests.support.autopilot_fakes import SHA, make_checkout, receipt

CARD = "0123456789abcdef"


@pytest.mark.parametrize(("embedded", "pending"), [("old", [CARD]), ("new", []), (None, [CARD])])
def test_a_card_without_current_vectors_is_content_work(
    tmp_path: Path, embedded: str | None, pending: list[str]
) -> None:
    repo = make_checkout(tmp_path, receipt())
    (repo / "data" / "manifests" / "latest.json").write_text(
        json.dumps({"cards": [{"card_id": CARD}]})
    )
    root = tmp_path / "root"
    card_dir = root / "ocr" / CARD
    card_dir.mkdir(parents=True)
    (card_dir / "meta.json").write_text(json.dumps({"status": "ok"}))
    (card_dir / "pages.jsonl").write_text(json.dumps({"page": 1, "text": "new"}) + "\n")
    if embedded is not None:
        index = root / "embeddings" / "voyage-3" / "index.json"
        index.parent.mkdir(parents=True)
        write_index(index, "voyage-3", 2, [IndexRow(CARD, 1, text_sha(embedded), 0)])
        (index.parent / "vectors.bin").write_bytes(b"\0" * 8)

    check = preview_scope(repo, receipt(), SHA, root)

    assert check.embed_ids == pending
    assert check.empty is (pending == [])
