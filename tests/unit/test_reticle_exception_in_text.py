"""The published text of a description carries the reticle exception.

The Operator reviewed the images but could not confirm the reticle positions,
which are the vision model's own readings. A search or API reader sees a page's text and may never open the card page, so
the text itself has to say so, in ``pages.json`` and in what is embedded. The
cards come from the exception list in ``data/vision-review-record.json``.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from pursue_index.embed.image_observations import load_observation_text
from pursue_index.embed.pipeline import iter_card_pages
from pursue_index.page_text import OBSERVATIONS_HEADER
from pursue_index.release.chunked_asset import read_asset_json

REPO_ROOT = Path(__file__).resolve().parents[2]
EXCEPTION = (
    "The Operator reviewed this image but could not confirm the reticle positions, "
    "which are the vision model's own readings."
)
POSITION = "Tracked object at reticle position [1, 0]: dark blob"
CARDS = ("excepted", "reviewed", "unrecorded", "excepted-ocr")


def _write(path: Path, doc: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def _record(subject: str = "reticle positions") -> dict:
    return {
        "reviews": [
            {
                "card_ids": ["excepted", "reviewed", "excepted-ocr"],
                "exceptions": [{"subject": subject, "card_ids": ["excepted", "excepted-ocr"]}],
            }
        ]
    }


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo root with a review record, four described cards and one OCR page."""
    monkeypatch.setenv("PURSUE_REPO_ROOT", str(tmp_path))
    _write(tmp_path / "data" / "vision-review-record.json", _record())
    for card_id in CARDS:
        page = {"page": 1, "observations": [{"claim": POSITION}]}
        _write(tmp_path / "obs" / f"{card_id}.json", {"pages": [page]})
    _write(tmp_path / "obs" / "index.json", {"card_ids": list(CARDS)})
    _write(tmp_path / "ocr" / "excepted-ocr" / "meta.json", {"status": "ok"})
    _write(tmp_path / "ocr" / "excepted-ocr" / "pages.jsonl", {"page": 1, "text": "WHOT 12:01"})
    cards = [{"card_id": c, "title": c, "asset_type": "IMG"} for c in CARDS]
    _write(tmp_path / "latest.json", {"cards": cards})
    return tmp_path


def _search_text(root: Path) -> dict[str, str]:
    script = REPO_ROOT / "scripts" / "build_search_data.py"
    spec = importlib.util.spec_from_file_location("build_search_data", script)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = root / "pages.json"
    assert mod.build(root / "ocr", root / "latest.json", out, root / "obs" / "index.json") == 0
    return {d["card_id"]: d["text"] for d in json.loads(out.read_text(encoding="utf-8"))}


def _embed_text(root: Path) -> dict[str, str]:
    rows = iter_card_pages(root / "ocr", load_observation_text(root / "obs" / "index.json"))
    return {r.card_id: r.text for r in rows}


@pytest.mark.parametrize("published", [_search_text, _embed_text])
def test_only_an_excepted_cards_description_carries_the_exception(root: Path, published) -> None:
    text = published(root)
    assert set(text) == set(CARDS)
    assert {c for c in CARDS if EXCEPTION in text[c]} == {"excepted"}
    # Ahead of the positions, so a cut-off excerpt keeps it.
    assert text["excepted"].index(EXCEPTION) < text["excepted"].index(POSITION)
    assert text["excepted-ocr"] == "WHOT 12:01"


def test_search_and_embed_text_stay_identical(root: Path) -> None:
    assert _search_text(root) == _embed_text(root)


def test_the_exception_alone_is_not_a_description(root: Path) -> None:
    _write(root / "obs" / "excepted.json", {"pages": [{"page": 1, "observations": []}]})
    text = load_observation_text(root / "obs" / "index.json")
    assert EXCEPTION not in text[("excepted", 1)]


def test_an_unreadable_record_stops_the_build(root: Path) -> None:
    """Publishing the positions without the exception is the failure to prevent."""
    (root / "data" / "vision-review-record.json").unlink()
    with pytest.raises(FileNotFoundError):
        load_observation_text(root / "obs" / "index.json")


def test_an_exception_with_no_published_wording_stops_the_build(root: Path) -> None:
    _write(root / "data" / "vision-review-record.json", _record(subject="timestamps"))
    with pytest.raises(ValueError, match="timestamps"):
        load_observation_text(root / "obs" / "index.json")


def test_the_site_and_worker_recognise_the_published_sentence() -> None:
    source = (REPO_ROOT / "web" / "src" / "lib" / "reticle-text-exception.js").read_text("utf-8")
    assert f'"{EXCEPTION}"' in source


def test_the_published_payloads_carry_it() -> None:
    """What search and ``/api/retrieve`` serve, once rebuilt with qc-coverage v2."""
    data = REPO_ROOT / "web" / "public" / "data"
    if json.loads((data / "qc-coverage.json").read_text("utf-8"))["schema_version"] < 2:
        pytest.skip("published data not rebuilt since the exception joined the text")
    positions = {
        p["card_id"]: p["text"]
        for p in read_asset_json(data / "pages.json")
        if p["text"].startswith(OBSERVATIONS_HEADER) and "reticle position [" in p["text"]
    }
    assert positions
    assert [c for c, text in positions.items() if EXCEPTION not in text] == []
    served = {
        row[0]: row[3]
        for shard in (data / "retrieve").glob("rows-*.json")
        for row in json.loads(shard.read_text("utf-8"))
        if row and row[0] in positions
    }
    assert served == positions


def test_the_real_excepted_cards_carry_it_once_each() -> None:
    index = REPO_ROOT / "web" / "src" / "data" / "image-observations" / "index.json"
    record = json.loads((REPO_ROOT / "data" / "vision-review-record.json").read_text("utf-8"))
    (exception,) = record["reviews"][0]["exceptions"]
    text = load_observation_text(index)
    assert {c for (c, _page), t in text.items() if EXCEPTION in t} == set(exception["card_ids"])
    assert all(t.count(EXCEPTION) <= 1 for t in text.values())
