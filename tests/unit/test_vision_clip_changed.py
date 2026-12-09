"""A video counts as described only from the clip it has now.

Each keyframe page records the sha256 of the clip its frame came from. A page
from another clip, or with no recorded sha256, is bought again under the cap.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pursue_index.embed.image_observations import load_observation_text
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.run import VisionRunReport, preflight_coverage, run_vision
from pursue_index.vision.video_frames import KEYFRAME_FRACTIONS

OLD, NEW = "a" * 64, "b" * 64


def _clip(sha: str | None, row_key: str = "") -> list[EligibleItem]:
    return [
        EligibleItem(
            "v1", n, VIDEO_KEYFRAME, Path("clip.mp4"), "Clip", row_key=row_key,
            expected_sha256=sha, frame_fraction=f,
        )
        for n, f in enumerate(KEYFRAME_FRACTIONS, start=1)
    ]


def _run(items: list[EligibleItem], out: Path, **kw) -> tuple[VisionRunReport, list[int]]:
    """Describe ``items`` into ``out``; returns the report and the frames bought."""
    bought: list[int] = []

    def examine(item: EligibleItem) -> dict:
        bought.append(item.page)
        return {"description": f"{item.row_key}{(item.expected_sha256 or '?')[0]}-{item.page}."}

    return run_vision(items, out, examine_fn=examine, load_image_fn=lambda i: i, **kw), bought


def _sidecar(out: Path) -> dict:
    return json.loads((out / "v1.json").read_text(encoding="utf-8"))


def _edit_pages(out: Path, edit) -> None:
    sidecar = _sidecar(out)
    for page in sidecar["pages"]:
        edit(page)
    (out / "v1.json").write_text(json.dumps(sidecar), encoding="utf-8")


def test_the_same_clip_is_not_described_again(tmp_path: Path) -> None:
    _run(_clip(OLD), tmp_path)
    before = (tmp_path / "v1.json").read_bytes()
    report, bought = _run(_clip(OLD), tmp_path)
    assert (report.ok, bought) == (True, [])
    assert (tmp_path / "v1.json").read_bytes() == before


def test_a_changed_clip_is_described_again(tmp_path: Path) -> None:
    _run(_clip(OLD), tmp_path)
    assert len(preflight_coverage(_clip(NEW), tmp_path).missing) == 4
    report, bought = _run(_clip(NEW), tmp_path)
    assert (report.ok, bought) == (True, [1, 2, 3, 4])
    assert [(p["page"], p["source_sha256"]) for p in _sidecar(tmp_path)["pages"]] == [
        (n, NEW) for n in (1, 2, 3, 4)
    ]
    assert _run(_clip(NEW), tmp_path)[1] == []


@pytest.mark.parametrize("edit", [
    lambda page: page.pop("source_sha256"),
    lambda page: page.update(source_sha256=None),
    lambda page: page.update(source_sha256=""),
])
@pytest.mark.parametrize("registered", [OLD, None])
def test_a_page_with_no_recorded_sha256_is_stale(tmp_path: Path, edit, registered) -> None:
    """Even when the registry names no clip either: nothing then shows a match."""
    _run(_clip(OLD), tmp_path)
    _edit_pages(tmp_path, edit)
    assert len(preflight_coverage(_clip(registered), tmp_path).missing) == 4
    assert _run(_clip(registered), tmp_path)[1] == [1, 2, 3, 4]


def test_the_new_text_never_mixes_two_clips(tmp_path: Path) -> None:
    """The cap runs out partway: what is published describes the new clip only."""
    _run(_clip(OLD), tmp_path)
    report, bought = _run(_clip(NEW), tmp_path, budget_usd=2.0, worst_case_item_usd=1.0)
    assert bought and len(report.missing) == 4 - len(bought) > 0
    text = load_observation_text(tmp_path / "index.json")[("v1", 1)]
    assert "b-1." in text and "a-" not in text
    rest, more = _run(_clip(NEW), tmp_path)
    assert rest.ok and sorted(bought + more) == [1, 2, 3, 4]


def test_the_old_clip_is_kept_until_a_new_frame_is_described(tmp_path: Path) -> None:
    _run(_clip(OLD), tmp_path)
    before = (tmp_path / "v1.json").read_bytes()
    report, bought = _run(_clip(NEW), tmp_path, budget_usd=0.5, worst_case_item_usd=1.0)
    assert (report.ok, bought) == (False, [])
    assert (tmp_path / "v1.json").read_bytes() == before


def test_the_old_description_is_superseded_not_lost(tmp_path: Path) -> None:
    _run(_clip(OLD), tmp_path, model="claude-old")
    _run(_clip(NEW), tmp_path, model="claude-new")
    sidecar = _sidecar(tmp_path)
    assert sidecar["our_pass"]["model"] == "claude-new"
    (old,) = sidecar["superseded_passes"]
    assert old["our_pass"]["model"] == "claude-old"
    assert [p["description"] for p in old["pages"]] == ["a-1.", "a-2.", "a-3.", "a-4."]
    assert old["superseded_at"]


def test_another_clip_of_the_card_keeps_its_text_and_number(tmp_path: Path) -> None:
    _run(_clip(OLD, "A") + _clip(OLD, "B"), tmp_path)
    _report, bought = _run(_clip(NEW, "A") + _clip(OLD, "B"), tmp_path)
    assert bought == [1, 2, 3, 4]
    lookup = load_observation_text(tmp_path / "index.json")
    assert "Ab-1." in lookup[("v1", 1)] and "Aa-" not in lookup[("v1", 1)]
    assert "Ba-1." in lookup[("v1", 2)]
