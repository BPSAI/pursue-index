"""A described clip becomes one searchable text, built from its keyframes."""

from __future__ import annotations

import json
from pathlib import Path

from pursue_index.embed.image_observations import load_observation_text
from pursue_index.embed.store import iter_card_pages
from pursue_index.page_text import OBSERVATIONS_HEADER
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.run import preflight_coverage, run_vision
from pursue_index.vision.video_frames import KEYFRAME_FRACTIONS


def _items(card_id: str = "v1", row_key: str = "") -> list[EligibleItem]:
    return [
        EligibleItem(
            card_id=card_id, page=n, kind=VIDEO_KEYFRAME, image_path=Path("clip.mp4"),
            title="Clip", row_key=row_key, expected_sha256="a" * 64, frame_fraction=f,
        )
        for n, f in enumerate(KEYFRAME_FRACTIONS, start=1)
    ]


def _describe(item: EligibleItem) -> dict:
    return {
        "image_type": "infrared frame", "description": f"Scene {item.row_key}{item.page}.",
        "visible_text": "IR HOT", "observations": [{"claim": f"claim {item.page}"}],
    }


def _run(items: list[EligibleItem], out: Path, examine=_describe, **kw):
    return run_vision(items, out, examine_fn=examine, load_image_fn=lambda i: i, **kw)


def _sidecar(out: Path, card_id: str = "v1") -> dict:
    return json.loads((out / f"{card_id}.json").read_text())


def test_each_keyframe_keeps_its_description_and_position(tmp_path: Path) -> None:
    assert _run(_items(), tmp_path).ok
    pages = _sidecar(tmp_path)["pages"]
    assert [(p["page"], p["kind"], p["frame_fraction"], p["source_sha256"]) for p in pages] == [
        (n, VIDEO_KEYFRAME, f, "a" * 64) for n, f in enumerate(KEYFRAME_FRACTIONS, 1)
    ]
    assert pages[2]["description"] == "Scene 3."


def test_the_clip_text_is_one_search_entry(tmp_path: Path) -> None:
    _run(_items(), tmp_path)
    lookup = load_observation_text(tmp_path / "index.json")
    assert list(lookup) == [("v1", 1)]
    text = lookup[("v1", 1)]
    assert text.startswith(OBSERVATIONS_HEADER)
    assert "4 of 4 sampled frames" in text
    assert "35% into the clip: Scene 2." in text
    assert text.count("IR HOT") == 1  # an overlay on every frame is stated once


def test_search_and_embed_read_the_same_clip_text(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    from _search_pages import emit_observation_only_pages

    _run(_items(), tmp_path / "obs")
    lookup = load_observation_text(tmp_path / "obs" / "index.json")
    docs, cards = emit_observation_only_pages(lookup, set(), {"v1": "Clip"})
    rows = iter_card_pages(tmp_path / "ocr", lookup)
    assert cards == 1
    assert [(d["card_id"], d["page"], d["text"]) for d in docs] == [
        (r.card_id, r.page, r.text) for r in rows
    ]


def test_repeated_descriptions_are_stated_once(tmp_path: Path) -> None:
    _run(_items(), tmp_path, lambda i: {**_describe(i), "description": "Static haze."})
    text = load_observation_text(tmp_path / "index.json")[("v1", 1)]
    assert text.count("Static haze.") == 1


def test_a_frame_with_only_observations_still_contributes(tmp_path: Path) -> None:
    _run(_items(), tmp_path, lambda i: {"observations": [{"claim": f"bright dot {i.page}"}]})
    assert "bright dot 4" in load_observation_text(tmp_path / "index.json")[("v1", 1)]


def test_resuming_a_partial_clip_rebuilds_its_text(tmp_path: Path) -> None:
    def flaky(item: EligibleItem) -> dict:
        if item.page in (1, 2):
            raise RuntimeError("no reply")
        return _describe(item)

    assert len(_run(_items(), tmp_path, flaky).missing) == 2
    assert "2 of 4 sampled frames" in _sidecar(tmp_path)["clips"][0]["text"]
    assert _run(_items(), tmp_path).ok
    (clip,) = _sidecar(tmp_path)["clips"]
    assert "4 of 4 sampled frames" in clip["text"]
    assert clip["text"].index("Scene 1.") < clip["text"].index("Scene 3.")


def test_clips_sharing_a_card_id_each_keep_their_text(tmp_path: Path) -> None:
    items = _items(row_key="A") + _items(row_key="B")
    _run(items, tmp_path)
    assert preflight_coverage(items, tmp_path).ok
    lookup = load_observation_text(tmp_path / "index.json")
    assert "Scene A1." in lookup[("v1", 1)] and "Scene B1." in lookup[("v1", 2)]


def test_an_image_card_sidecar_gains_no_video_fields(tmp_path: Path) -> None:
    item = EligibleItem("i1", 1, "img_card", Path("a.jpg"), "Photo")
    _run([item], tmp_path)
    sidecar = _sidecar(tmp_path, "i1")
    assert "clips" not in sidecar
    assert not {"kind", "frame_fraction", "source_sha256"} & set(sidecar["pages"][0])
