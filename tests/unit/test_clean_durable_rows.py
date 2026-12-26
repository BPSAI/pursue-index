"""A cleaned page is on disk as soon as it finishes, whatever the others do.

Rows are therefore in completion order, and the builder puts them back in page
order.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from pursue_index.clean import runner
from pursue_index.clean.client import Usage

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_pages_cleaned  # type: ignore[import-not-found]  # noqa: E402
import build_review_priority  # type: ignore[import-not-found]  # noqa: E402

_MODEL = "claude-haiku-4-5-20251001"
_USAGE = Usage(input_tokens=900, output_tokens=200, cache_read_tokens=0, cache_creation_tokens=0)


class _Killed(BaseException):
    """Ends the run the way an interrupt does: not an ``Exception``."""


def _run(card_dir: Path, pages: int, limit: int) -> runner.CardReport:
    card_dir.mkdir(parents=True, exist_ok=True)
    rows = [{"page": n, "text": f"page {n} of the report"} for n in range(1, pages + 1)]
    (card_dir / "pages.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return runner.run_card(
        card_id=card_dir.name, pages_path=card_dir / "pages.jsonl",
        sidecar_path=card_dir / "pages_cleaned.jsonl", model_id=_MODEL,
        budget_usd=10.0, running_cost_usd=0.0, page_concurrency=limit,
    )


def _pages_on_disk(card_dir: Path) -> list[int]:
    path = card_dir / "pages_cleaned.jsonl"
    if not path.exists():
        return []
    return [json.loads(line)["page"] for line in path.read_text().splitlines()]


def _wait_for(card_dir: Path, pages: set[int]) -> list[int]:
    """What is on disk once ``pages`` are, or after two seconds."""
    deadline = time.monotonic() + 2
    while not pages <= set(_pages_on_disk(card_dir)) and time.monotonic() < deadline:
        time.sleep(0.005)
    return _pages_on_disk(card_dir)


def test_later_pages_are_on_disk_before_the_first_one_is_killed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = tmp_path / "c1"
    calls: list[int] = []
    at_the_kill: list[int] = []
    killed = threading.Event()

    def clean(raw_text: str, model_id: str, meter: object = None) -> tuple[str, Usage]:
        page = int(raw_text.split()[1])
        calls.append(page)
        if page == 1 and not killed.is_set():
            at_the_kill.extend(_wait_for(card, {2, 3, 4}))
            killed.set()
            raise _Killed
        return raw_text.upper(), _USAGE

    monkeypatch.setattr(runner, "clean_page", clean)
    with pytest.raises(_Killed):
        _run(card, pages=4, limit=4)
    assert sorted(at_the_kill) == [2, 3, 4]

    calls.clear()
    _run(card, pages=4, limit=4)
    assert calls == [1], "a resumed run only cleans the page that is missing"
    assert sorted(_pages_on_disk(card)) == [1, 2, 3, 4], "and no page is there twice"


def test_an_interrupt_still_saves_each_page_in_flight_as_it_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Page 1 outlives the interrupt. Page 2 must not have to wait for it."""
    card = tmp_path / "c1"
    interrupted = threading.Event()
    calls: list[int] = []
    seen_by_page_1: list[int] = []

    def clean(raw_text: str, model_id: str, meter: object = None) -> tuple[str, Usage]:
        page = int(raw_text.split()[1])
        calls.append(page)
        if page < 3:
            assert interrupted.wait(5)
        if page == 1:
            seen_by_page_1.extend(_wait_for(card, {2}))
        return raw_text.upper(), _USAGE

    real_write = runner.clean_sidecar.write_row

    def write(path: Path, row: dict[str, Any]) -> None:
        real_write(path, row)
        if row["page"] == 3:
            interrupted.set()
            raise KeyboardInterrupt

    monkeypatch.setattr(runner, "clean_page", clean)
    monkeypatch.setattr(runner.clean_sidecar, "write_row", write)
    with pytest.raises(KeyboardInterrupt):
        _run(card, pages=50, limit=3)
    assert 2 in seen_by_page_1
    assert sorted(calls) == [1, 2, 3], "no page starts after the interrupt"


def test_one_row_that_cannot_be_written_does_not_lose_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = tmp_path / "c1"
    together = threading.Barrier(4)
    real_write = runner.clean_sidecar.write_row

    def clean(raw_text: str, model_id: str, meter: object = None) -> tuple[str, Usage]:
        together.wait(5)
        return raw_text.upper(), _USAGE

    def write(path: Path, row: dict[str, Any]) -> None:
        if row["page"] in (2, 3):
            raise OSError(f"page {row['page']} not written")
        real_write(path, row)

    monkeypatch.setattr(runner, "clean_page", clean)
    monkeypatch.setattr(runner.clean_sidecar, "write_row", write)
    with pytest.raises(runner.CleanPageError, match="page 2 not written") as caught:
        _run(card, pages=4, limit=4)
    assert isinstance(caught.value.__cause__, OSError)
    assert sorted(_pages_on_disk(card)) == [1, 4]


# --- builders --------------------------------------------------------------
def _cleaned_row(page: int, generated_at: str = "2026-01-01T00:00:00+00:00") -> dict[str, Any]:
    return {
        "page": page, "card_id": "c1", "text_cleaned": f"text {page}", "model_id": _MODEL,
        "prompt_sha256": "p" * 64, "input_sha256": f"{page:064d}", "generated_at": generated_at,
    }


def _sidecar(tmp_path: Path, rows: list[dict[str, Any]]) -> Path:
    card = tmp_path / "ocr" / "c1"
    card.mkdir(parents=True)
    (card / "pages_cleaned.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return card.parent


def _built(tmp_path: Path, rows: list[dict[str, Any]]) -> dict[str, Any]:
    ocr_dir = _sidecar(tmp_path, rows)
    manifest, out = tmp_path / "m.json", tmp_path / "out.json"
    manifest.write_text(json.dumps({"cards": [{"card_id": "c1", "title": "t"}]}))
    assert build_pages_cleaned.build(ocr_dir, manifest, out, "test") == 0
    payload = json.loads(out.read_text())
    payload["meta"].pop("generated_at")
    return dict(payload)


def test_an_out_of_order_sidecar_builds_the_same_output(tmp_path: Path) -> None:
    in_order = [_cleaned_row(n) for n in range(1, 13)]
    shuffled = [in_order[i] for i in (10, 2, 0, 11, 1, 9, 3, 8, 4, 7, 5, 6)]
    expected = _built(tmp_path / "a", in_order)
    assert [p["page"] for p in expected["pages"]] == list(range(1, 13))
    assert _built(tmp_path / "b", shuffled) == expected


def test_the_newest_row_still_wins_in_an_out_of_order_sidecar(tmp_path: Path) -> None:
    newer = {**_cleaned_row(1, "2026-06-01T00:00:00+00:00"), "text_cleaned": "newer"}
    pages = _built(tmp_path, [newer, _cleaned_row(2), _cleaned_row(1)])["pages"]
    assert [(p["page"], p["text"]) for p in pages] == [(1, "newer"), (2, "text 2")]


def test_review_priorities_do_not_depend_on_sidecar_order(tmp_path: Path) -> None:
    ocr_dir = _sidecar(tmp_path, [_cleaned_row(n) for n in (3, 1, 2)])
    scores = build_review_priority.score_card("c1", ocr_dir / "c1")
    assert [s["page"] for s in scores] == [1, 2, 3]
