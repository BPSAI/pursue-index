"""The same-day notice for a changed sha on a published card (detection, text, filing)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from pursue_index.bytes_changed_detect import changed_pairs
from pursue_index.bytes_changed_notice import (
    LABEL,
    dedupe_key,
    issue_body,
    issue_title,
    plan_notice,
)

A = "a" * 64
B = "b" * 64
C = "c" * 64
URL1 = "https://example.test/x/one.pdf"
URL2 = "https://example.test/x/two.pdf"


def row(card: str, url: str, sha: str, at: str = "2026-12-01T01:00:00+00:00") -> dict[str, Any]:
    name = url.rsplit("/", 1)[1]
    return {"card_id": card, "asset_url": url, "asset_filename": name,
            "byte_sha256": sha, "fetched_at": at}


# ---- detection -------------------------------------------------------------

def test_changed_sha_on_published_card_is_a_pair() -> None:
    rows = [row("p1", URL1, A), row("p1", URL1, B, "2026-12-01T02:00:00+00:00")]
    assert changed_pairs(rows, 1, {"p1"}) == [("p1", A, B, "2026-12-01T02:00:00+00:00")]


def test_unchanged_sha_is_not_a_pair() -> None:
    rows = [row("p1", URL1, A), row("p1", URL1, A, "2026-12-01T02:00:00+00:00")]
    assert changed_pairs(rows, 1, {"p1"}) == []


def test_unpublished_card_is_not_a_pair() -> None:
    rows = [row("u1", URL1, A), row("u1", URL1, B)]
    assert changed_pairs(rows, 1, {"p1"}) == []


def test_each_asset_is_compared_with_its_own_previous_row() -> None:
    # The card's newest row is the other asset's; the new row of URL1 matches its own previous.
    rows = [row("p1", URL1, A), row("p1", URL2, B), row("p1", URL1, A)]
    assert changed_pairs(rows, 2, {"p1"}) == []
    rows = [row("p1", URL1, A), row("p1", URL2, B), row("p1", URL1, C)]
    assert [p[1:3] for p in changed_pairs(rows, 2, {"p1"})] == [(A, C)]


def test_net_new_asset_is_not_a_pair() -> None:
    rows = [row("p1", URL1, A), row("p1", "https://example.test/x/new.mp4", B)]
    assert changed_pairs(rows, 1, {"p1"}) == []


def test_only_rows_from_the_start_index_are_new() -> None:
    rows = [row("p1", URL1, A), row("p1", URL1, B), row("p1", URL1, B)]
    assert changed_pairs(rows, 2, {"p1"}) == []


# ---- text ------------------------------------------------------------------

AT = "2026-12-01T02:00:00+00:00"


def test_dedupe_key_is_card_and_both_shas() -> None:
    assert dedupe_key("p1", A, B) == ("p1", A, B)


def test_text_names_card_both_shas_and_time_only() -> None:
    title = issue_title("p1", A, B)
    body = issue_body("p1", A, B, AT)
    for token in ("p1", A, B):
        assert token in title
    for token in ("p1", A, B, AT):
        assert token in body
    assert LABEL == "bytes-changed"


# ---- the plan: pure, the caller supplies the lookup ------------------------

def lookup_of(existing: list[dict[str, Any]]) -> Any:
    return lambda title: next((i for i in existing if i["title"] == title), None)


def test_no_existing_issue_plans_a_file() -> None:
    plan = plan_notice("p1", A, B, AT, lookup_of([]))
    assert plan.action == "file"
    assert plan.key == ("p1", A, B)
    assert plan.title == issue_title("p1", A, B)
    assert plan.body == issue_body("p1", A, B, AT)
    assert plan.issue is None


def test_open_issue_for_the_triple_plans_a_comment() -> None:
    plan = plan_notice("p1", A, B, AT, lookup_of(
        [{"number": 7, "title": issue_title("p1", A, B), "state": "OPEN"}]))
    assert plan.action == "comment" and plan.issue == 7
    assert plan.body == issue_body("p1", A, B, AT)


def test_closed_issue_for_the_triple_is_skipped() -> None:
    plan = plan_notice("p1", A, B, AT, lookup_of(
        [{"number": 3, "title": issue_title("p1", A, B), "state": "closed"}]))
    assert plan.action == "skip-closed" and plan.issue == 3


def test_a_different_triple_is_not_matched() -> None:
    plan = plan_notice("p1", B, C, AT, lookup_of(
        [{"number": 7, "title": issue_title("p1", A, B), "state": "OPEN"}]))
    assert plan.action == "file"


def test_equal_shas_plan_nothing_and_never_call_the_lookup() -> None:
    def boom(title: str) -> Any:
        raise AssertionError("lookup called")
    plan = plan_notice("p1", A, A, AT, boom)
    assert plan.action == "ignore"


def test_the_library_prints_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    plan_notice("p1", A, B, AT, lookup_of([]))
    plan_notice("p1", A, A, AT, lookup_of([]))
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_the_modules_have_no_io_of_their_own() -> None:
    import ast

    root = Path(__file__).resolve().parent.parent
    for name in ("bytes_changed_notice.py", "bytes_changed_detect.py"):
        src = (root / "src" / "pursue_index" / name).read_text()
        tree = ast.parse(src)
        imported = {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)}
        imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        assert "subprocess" not in imported, name
        assert "print" not in calls, name
        assert "::" + "warning" not in src and "::" + "error" not in src, name


def test_no_poll_script_remains() -> None:
    root = Path(__file__).resolve().parent.parent
    assert not (root / "scripts" / "poll_bytes_changed.py").exists()
