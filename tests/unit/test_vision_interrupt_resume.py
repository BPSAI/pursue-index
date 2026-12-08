"""An interrupted vision run keeps what it paid for, and a resume makes it searchable."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from pursue_index.embed.image_observations import load_observation_text
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.run import run_vision
from pursue_index.vision.sidecar import UnreadableObservationsError


def _clip(card_id: str) -> list[EligibleItem]:
    return [
        EligibleItem(
            card_id=card_id, page=n, kind=VIDEO_KEYFRAME, image_path=Path("clip.mp4"),
            title=card_id, expected_sha256="a" * 64, frame_fraction=n / 10,
        )
        for n in (1, 2)
    ]


class _Examiner:
    """Describes every item, recording each call; Ctrl-C lands on ``stop_at``."""

    def __init__(self, stop_at: tuple[str, int] | None = None) -> None:
        self.stop_at = stop_at
        self.calls: list[tuple[str, int]] = []

    def __call__(self, item: EligibleItem) -> dict:
        self.calls.append((item.card_id, item.page))
        if self.calls[-1] == self.stop_at:
            raise KeyboardInterrupt
        return {"description": f"Scene {item.card_id}-{item.page}."}


def _run(items: list[EligibleItem], out: Path, examine: _Examiner):
    return run_vision(items, out, examine_fn=examine, load_image_fn=lambda i: i)


def _searchable(out: Path) -> str:
    return "\n".join(load_observation_text(out / "index.json").values())


def test_a_card_finished_before_an_interrupt_is_already_searchable(tmp_path: Path) -> None:
    with pytest.raises(KeyboardInterrupt):
        _run(_clip("v1") + _clip("v2"), tmp_path, _Examiner(stop_at=("v2", 1)))
    assert "Scene v1-2." in _searchable(tmp_path)


def test_a_resume_buys_only_what_the_interrupt_left_undone(tmp_path: Path) -> None:
    items = _clip("v1") + _clip("v2")
    with pytest.raises(KeyboardInterrupt):
        _run(items, tmp_path, _Examiner(stop_at=("v2", 2)))
    resumed = _Examiner()
    assert _run(items, tmp_path, resumed).ok
    assert resumed.calls == [("v2", 2)]  # v1 and v2's first frame were already paid for
    text = _searchable(tmp_path)
    assert all(f"Scene {c}-{n}." in text for c in ("v1", "v2") for n in (1, 2))


def test_a_resume_lists_a_finished_card_the_index_does_not_have(tmp_path: Path) -> None:
    _run(_clip("v1"), tmp_path, _Examiner())
    (tmp_path / "index.json").unlink()
    resumed = _Examiner()
    _run(_clip("v1"), tmp_path, resumed)
    assert resumed.calls == []
    assert "Scene v1-1." in _searchable(tmp_path)


@pytest.mark.parametrize("first_run", [True, False])
def test_an_interrupted_write_leaves_no_partial_file(
    tmp_path: Path, monkeypatch, first_run: bool
) -> None:
    if not first_run:
        _run(_clip("v1")[:1], tmp_path, _Examiner())
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}

    def interrupted(*_a, **_kw) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        _run(_clip("v1"), tmp_path, _Examiner())
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


_DAMAGED = {
    "truncated": b'{"card_id": "v2", "pages": [',
    "not text": b"\xff\xfe\x00",
    "not an object": b"[]",
    "no pages": json.dumps({"card_id": "v2", "schema_version": 1, "our_pass": {}}).encode(),
}


@pytest.mark.parametrize("body", [
    {}, {"schema_version": 1}, {"card_ids": []}, {"schema_version": 1, "card_ids": None},
    {"schema_version": 1, "card_ids": "v0"}, {"schema_version": 1, "card_ids": [7]},
    {"schema_version": None, "card_ids": []},
])
def test_an_index_of_the_wrong_shape_stops_the_run_before_any_call(
    tmp_path: Path, body: dict
) -> None:
    index = tmp_path / "index.json"
    index.write_text(json.dumps(body))
    examine = _Examiner()
    with pytest.raises(UnreadableObservationsError, match=r"index\.json"):
        _run(_clip("v1"), tmp_path, examine)
    assert examine.calls == []
    assert json.loads(index.read_text()) == body


def test_an_empty_index_of_the_right_shape_is_added_to(tmp_path: Path) -> None:
    (tmp_path / "index.json").write_text(json.dumps({"schema_version": 1, "card_ids": []}))
    assert _run(_clip("v1"), tmp_path, _Examiner()).ok
    assert "Scene v1-2." in _searchable(tmp_path)


@pytest.mark.parametrize(("name", "damage"), [
    *(("v2.json", d) for d in _DAMAGED),
    *(("index.json", d) for d in _DAMAGED if d != "no pages"),  # an index has none
])
def test_an_unreadable_file_stops_the_run_before_any_call(
    tmp_path: Path, name: str, damage: str
) -> None:
    damaged = _DAMAGED[damage]
    (tmp_path / name).write_bytes(damaged)
    examine = _Examiner()
    with pytest.raises(Exception, match=name.replace(".", r"\.")):
        _run(_clip("v1") + _clip("v2"), tmp_path, examine)
    assert examine.calls == []
    assert [p.name for p in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == damaged


def test_a_page_the_schema_refuses_costs_only_itself(tmp_path: Path) -> None:
    def examine(item: EligibleItem) -> dict:
        confidence = 0.9 if item.page == 1 else "high"  # the schema wants a word
        return {"observations": [{"claim": f"dot {item.page}", "confidence": confidence}]}

    report = run_vision(_clip("v1"), tmp_path, examine_fn=examine, load_image_fn=lambda i: i)
    assert [key for key, _ in report.failures] == report.missing == [("v1", "", 1)]
    assert "dot 2" in _searchable(tmp_path)
