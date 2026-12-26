"""The first write that fails stops the run: what it buys next could not be kept either."""

from __future__ import annotations

import errno
import json
import os
from collections import OrderedDict
from pathlib import Path

import pytest

from pursue_index.vision import sidecar
from pursue_index.vision.eligibility import EligibleItem
from pursue_index.vision.redescribe import RedescribePlan, redescribe_vision
from pursue_index.vision.run import run_vision
from pursue_index.vision.sidecar import build_sidecar
from tests.unit.test_vision_cli_video_paths import _LIVE, invoke  # noqa: F401 - fixture


def _items(*card_ids: str) -> list[EligibleItem]:
    return [EligibleItem(c, 1, "img_card", Path("x"), c) for c in card_ids]


@pytest.fixture
def full_disk(monkeypatch):
    """Make every write to the named file fail with ENOSPC."""
    real = os.replace

    def fail_for(name: str) -> None:
        def replace(src, dst) -> None:
            if Path(dst).name == name:
                raise OSError(errno.ENOSPC, "No space left on device")
            real(src, dst)

        monkeypatch.setattr(os, "replace", replace)

    return fail_for


class _Examiner:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, item: EligibleItem) -> dict:
        self.calls.append(item.card_id)
        return {"description": f"Scene {item.card_id}."}


@pytest.mark.parametrize("name", ["c1.json", "index.json"])
def test_a_failed_write_stops_the_run_before_the_next_call(
    tmp_path: Path, full_disk, name: str
) -> None:
    full_disk(name)
    examine = _Examiner()
    report = run_vision(
        _items("c1", "c2"), tmp_path, examine_fn=examine, load_image_fn=lambda i: i, budget_usd=5,
    )
    assert examine.calls == ["c1"]
    assert str(tmp_path / name) in report.stopped
    assert "No space left on device" in report.stopped
    assert report.spent_usd > 0  # the call already made is still reported


def test_an_index_failure_on_the_last_card_is_not_a_pass(tmp_path: Path, full_disk) -> None:
    """Its sidecar is on disk, but no reader can find it until a later run lists it."""
    full_disk("index.json")
    report = run_vision(
        _items("c1"), tmp_path, examine_fn=_Examiner(), load_image_fn=lambda i: i,
    )
    assert not report.missing
    assert not report.ok


def test_an_index_that_cannot_list_finished_cards_stops_before_any_call(
    tmp_path: Path, full_disk
) -> None:
    run_vision(_items("c1"), tmp_path, examine_fn=_Examiner(), load_image_fn=lambda i: i)
    (tmp_path / "index.json").unlink()
    full_disk("index.json")
    examine = _Examiner()
    with pytest.raises(sidecar.ObservationsWriteError, match=r"index\.json.*No space left"):
        run_vision(_items("c1", "c2"), tmp_path, examine_fn=examine, load_image_fn=lambda i: i)
    assert examine.calls == []


def test_a_redescribe_stops_at_its_first_failed_write(tmp_path: Path, full_disk) -> None:
    plan = RedescribePlan(items_by_card=OrderedDict((i.card_id, [i]) for i in _items("c1", "c2")))
    for card_id in plan.items_by_card:
        old = build_sidecar(
            card_id=card_id, title="T", model="old", pages=[{"page": 1, "description": "Old."}],
        )
        (tmp_path / f"{card_id}.json").write_text(json.dumps(old))
        plan.sidecars[card_id] = old
    full_disk("c1.json")
    examine = _Examiner()
    report = redescribe_vision(
        plan, tmp_path, examine_fn=examine, load_image_fn=lambda i: i, budget_usd=5,
    )
    assert examine.calls == ["c1"]
    assert str(tmp_path / "c1.json") in report.stopped
    assert [key for key, _ in report.failures] == [("c1", "", 1)]
    assert not report.ok


def test_the_cli_names_the_file_and_the_error_and_still_prints_the_spend(
    invoke, full_disk, tmp_path: Path  # noqa: F811 - the imported fixture
) -> None:
    full_disk("imgA.json")
    result, calls = invoke(*_LIVE)
    output = result.output.replace("\n", "")
    assert calls == [("imgA", 1)]
    assert result.exit_code == 1
    assert f"stopped: could not write {tmp_path / 'o' / 'imgA.json'}" in output
    assert "No space left on device" in output
    assert "vision spend:" in output
