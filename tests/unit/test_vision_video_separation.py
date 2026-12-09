"""Video descriptions are kept apart from the reviewed image descriptions.

``data/vision-review-record.json`` covers images only. A video description is
machine-written, not yet reviewed, so the sidecar, the index and the published
text each say which of the two a description is.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pursue_index.clean.qc.coverage import classify_cards
from pursue_index.embed.image_observations import load_observation_text, observed_card_ids
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.run import run_vision
from pursue_index.vision.sidecar import UnreadableObservationsError
from pursue_index.vision.video_frames import KEYFRAME_FRACTIONS
from tests.unit.test_vision_review_record import (
    OBSERVATIONS,
    RECORD,
    REPO,
    _bare_claims,
    _counted_images,
    _denials,
    _image_sidecars,
)

VIDEO_HEADER = "[[IMAGE-OBSERVATIONS via pursue vision pass, claude-opus-4-8, video keyframes]]\n\n"
IMAGE_HEADER = "[[IMAGE-OBSERVATIONS via pursue vision pass, claude-opus-4-8]]\n\n"


def _clip(card_id: str = "v1") -> list[EligibleItem]:
    return [
        EligibleItem(
            card_id, n, VIDEO_KEYFRAME, Path("clip.mp4"), "Clip",
            expected_sha256="a" * 64, frame_fraction=f,
        )
        for n, f in enumerate(KEYFRAME_FRACTIONS, start=1)
    ]


def _image(card_id: str = "i1") -> EligibleItem:
    return EligibleItem(card_id, 1, "img_card", Path("a.jpg"), "Photo")


def _run(items: list[EligibleItem], out: Path) -> list[EligibleItem]:
    """Describe ``items`` into ``out``; return the ones a call was made for."""
    called: list[EligibleItem] = []

    def examine(item: EligibleItem) -> dict:
        called.append(item)
        return {"description": f"Scene {item.page}.", "observations": []}

    run_vision(items, out, examine_fn=examine, load_image_fn=lambda i: i, model="claude-opus-4-8")
    return called


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_video_sidecar_says_what_it_is_and_that_it_is_unreviewed(tmp_path: Path) -> None:
    _run([_image(), *_clip()], tmp_path)
    video, image = _load(tmp_path / "v1.json"), _load(tmp_path / "i1.json")
    assert (video["kind"], video["reviewed"]) == ("video-keyframes", False)
    assert not {"kind", "reviewed"} & set(image)


def test_a_new_frame_makes_a_reviewed_video_unreviewed_again(tmp_path: Path) -> None:
    _run(_clip()[:2], tmp_path)
    path = tmp_path / "v1.json"
    path.write_text(json.dumps({**_load(path), "reviewed": True}), encoding="utf-8")
    _run(_clip(), tmp_path)
    assert _load(path)["reviewed"] is False


def test_the_index_lists_videos_apart_from_images(tmp_path: Path) -> None:
    _run([_image(), *_clip()], tmp_path)
    index = _load(tmp_path / "index.json")
    assert (index["card_ids"], index["video_card_ids"], index["card_count"]) == (["i1"], ["v1"], 1)
    assert "machine-written, not yet reviewed" in index["video_policy"]
    assert observed_card_ids(index) == ["i1", "v1"]


def test_a_resume_relists_each_finished_card_in_its_own_list(tmp_path: Path) -> None:
    _run([_image(), *_clip()], tmp_path)
    (tmp_path / "index.json").unlink()
    assert _run([_image(), *_clip()], tmp_path) == []
    index = _load(tmp_path / "index.json")
    assert (index["card_ids"], index["video_card_ids"]) == (["i1"], ["v1"])


def test_an_index_with_no_videos_gains_no_video_keys(tmp_path: Path) -> None:
    _run([_image()], tmp_path)
    assert set(_load(tmp_path / "index.json")) == {"schema_version", "card_ids", "card_count"}


def test_the_published_text_of_a_video_is_marked_as_one(tmp_path: Path) -> None:
    _run([_image(), *_clip()], tmp_path)
    text = load_observation_text(tmp_path / "index.json")
    assert text[("v1", 1)].startswith(VIDEO_HEADER)
    assert text[("i1", 1)].startswith(IMAGE_HEADER)


@pytest.mark.parametrize("first", ["image", "video"])
def test_one_sidecar_never_holds_both(tmp_path: Path, first: str) -> None:
    """Refused before any call: a mixed file could not be called reviewed or not."""
    runs = [[_image("c1")], _clip("c1")]
    done, refused = runs if first == "image" else reversed(runs)
    _run(done, tmp_path)
    before = (tmp_path / "c1.json").read_bytes()
    with pytest.raises(UnreadableObservationsError, match=r"c1\.json.*image and video"):
        _run(refused, tmp_path)
    assert (tmp_path / "c1.json").read_bytes() == before


def test_coverage_reads_the_video_list() -> None:
    manifest = {"cards": [{"card_id": "v1", "asset_type": "VID"}]}
    index = {"card_ids": [], "video_card_ids": ["v1"]}
    lookup = {("v1", 1): VIDEO_HEADER + "Scene."}
    assert classify_cards(manifest, {"cards": []}, [], index, lookup) == {"v1": "unverified_vision"}
    # Listed, but its sidecar renders nothing: a defect, not a video without text.
    assert classify_cards(manifest, {"cards": []}, [], index, {}) == {"v1": "unverified_other"}


def test_the_review_record_never_lists_a_video() -> None:
    (review,) = _load(RECORD)["reviews"]
    recorded = {*review["card_ids"], *(c for e in review["exceptions"] for c in e["card_ids"])}
    types: dict[str, set[str]] = {}
    for row in _load(REPO / "data" / "manifests" / "latest.json")["cards"]:
        types.setdefault(row["card_id"], set()).add(row["asset_type"])
    videos = {card_id for card_id, kinds in types.items() if kinds == {"VID"}}
    assert videos
    index = _load(OBSERVATIONS / "index.json")
    assert recorded & (videos | set(index.get("video_card_ids", []))) == set()
    assert set(index["card_ids"]) & videos == set()


def test_every_published_video_sidecar_is_listed_as_one_and_unreviewed() -> None:
    sidecars = [_load(p) for p in OBSERVATIONS.glob("*.json") if p.stem != "index"]
    videos = [s for s in sidecars if s.get("kind") == "video-keyframes" or "clips" in s]
    listed = _load(OBSERVATIONS / "index.json").get("video_card_ids", [])
    assert sorted(s["card_id"] for s in videos) == sorted(listed)
    assert [s["card_id"] for s in videos if s.get("reviewed") is not False] == []


def test_the_review_record_checks_leave_videos_out(tmp_path: Path) -> None:
    """Publishing a video must not ask for it to be added to the review record."""
    _run([_image(), *_clip()], tmp_path)
    assert set(_image_sidecars(tmp_path)) == {"i1"}
    cards = [
        {"card_id": "i1", "asset_types": ["IMG"], "status": "unverified_vision"},
        {"card_id": "v1", "asset_types": ["VID"], "status": "unverified_vision"},
        {"card_id": "p1", "asset_types": ["PDF", "VID"], "status": "judged", "vision_text_pages": [2]},
    ]
    assert _counted_images(cards) == {"i1", "p1"}


def test_the_claim_and_denial_scans_accept_the_files_a_video_run_writes(tmp_path: Path) -> None:
    (tmp_path / "index.json").write_bytes((OBSERVATIONS / "index.json").read_bytes())
    _run(_clip(), tmp_path)
    for path in (tmp_path / "index.json", tmp_path / "v1.json"):
        text = path.read_text(encoding="utf-8")
        assert (_denials(text), _bare_claims(text)) == ([], []), path.name
