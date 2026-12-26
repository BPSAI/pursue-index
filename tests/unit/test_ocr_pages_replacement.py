"""How a card's new ``pages.jsonl`` replaces the old one: file mode and temp files."""

from __future__ import annotations

from pathlib import Path

import pytest

from pursue_index.ocr.runners import write_rows

ROW: dict[str, object] = {"page": 1, "text": "new", "confidence": 90.0, "engine": "llm"}
STALE = f".pages.jsonl.{'0a' * 16}.tmp"


@pytest.mark.parametrize("mode", [0o640, 0o664, 0o444])
def test_replacing_the_pages_keeps_their_file_mode(tmp_path: Path, mode: int) -> None:
    pages = tmp_path / "pages.jsonl"
    pages.write_text("old\n")
    pages.chmod(mode)
    assert write_rows(pages, [ROW], "llm") == (1, None)
    assert '"new"' in pages.read_text()
    assert oct(pages.stat().st_mode & 0o777) == oct(mode)


def _failing():  # type: ignore[no-untyped-def]
    yield ROW
    raise RuntimeError("page 2 broke")


@pytest.mark.parametrize("fails", [False, True])
def test_a_temp_file_from_a_killed_run_is_removed_and_not_used(
    tmp_path: Path, fails: bool
) -> None:
    (tmp_path / STALE).write_text('{"page": 1, "text": "stale"}\n')
    pages = tmp_path / "pages.jsonl"

    def rows():  # type: ignore[no-untyped-def]
        assert not (tmp_path / STALE).exists(), "removed before the first page"
        yield from _failing() if fails else [ROW]

    count, error = write_rows(pages, rows(), "llm")
    assert (count, error) == (1, "RuntimeError: page 2 broke" if fails else None)
    assert [p.name for p in tmp_path.iterdir()] == ([] if fails else ["pages.jsonl"])
    if not fails:
        assert "stale" not in pages.read_text()


def test_only_this_cards_own_temp_names_are_removed(tmp_path: Path) -> None:
    card, other = tmp_path / "card", tmp_path / "other"
    card.mkdir()
    other.mkdir()
    keep = [
        other / STALE, card / ".pages.jsonl.notes.tmp", card / "pages_cleaned.jsonl",
        card / f".pages_cleaned.jsonl.{'0a' * 16}.tmp",
    ]
    for path in keep:
        path.write_text("keep")
    write_rows(card / "pages.jsonl", [ROW], "llm")
    assert all(path.read_text() == "keep" for path in keep)
