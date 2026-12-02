"""The same-day notice for a changed sha on a published card (detection, text, filing)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from pursue_index.bytes_changed_detect import changed_pairs
from pursue_index.bytes_changed_notice import (
    LABEL,
    NoticeError,
    emit_bytes_changed_notice,
    issue_body,
    issue_title,
    warning_line,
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

def test_text_names_card_both_shas_and_time_only() -> None:
    at = "2026-12-01T02:00:00+00:00"
    title = issue_title("p1", A, B)
    body = issue_body("p1", A, B, at)
    warn = warning_line("p1", A, B, at)
    assert warn.startswith("::warning")
    for text in (body, warn):
        for token in ("p1", A, B, at):
            assert token in text
    assert "p1" in title and A in title and B in title
    assert "\n" not in warn


# ---- filing ----------------------------------------------------------------

class FakeGh:
    def __init__(self, existing: list[dict[str, Any]] | None = None, fail_on: str | None = None):
        self.existing = existing or []
        self.fail_on = fail_on
        self.calls: list[list[str]] = []

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        sub = " ".join(args[:2])
        if self.fail_on and sub == self.fail_on:
            return subprocess.CompletedProcess(args, 1, "", "boom")
        if sub == "issue list":
            return subprocess.CompletedProcess(args, 0, json.dumps(self.existing), "")
        if sub == "issue create":
            self.existing.append({"number": 7, "title": args[args.index("--title") + 1],
                                  "state": "OPEN"})
            return subprocess.CompletedProcess(args, 0, "https://example.test/issues/7\n", "")
        return subprocess.CompletedProcess(args, 0, "", "")

    def verbs(self) -> list[str]:
        return [" ".join(c[:2]) for c in self.calls]


def test_changed_sha_emits_warning_and_one_issue(capsys: pytest.CaptureFixture[str]) -> None:
    gh = FakeGh()
    res = emit_bytes_changed_notice("p1", A, B, "2026-12-01T02:00:00+00:00", "poll", run=gh)
    assert res.action == "filed"
    assert gh.verbs().count("issue create") == 1
    create = next(c for c in gh.calls if c[:2] == ["issue", "create"])
    assert create[create.index("--label") + 1] == LABEL
    assert capsys.readouterr().out.count("::warning") == 1


def test_rerun_for_same_triple_comments_instead_of_filing() -> None:
    gh = FakeGh()
    emit_bytes_changed_notice("p1", A, B, "2026-12-01T02:00:00+00:00", "poll", run=gh)
    res = emit_bytes_changed_notice("p1", A, B, "2026-12-01T08:00:00+00:00", "poll", run=gh)
    assert res.action == "commented"
    assert gh.verbs().count("issue create") == 1
    assert gh.verbs().count("issue comment") == 1


def test_a_different_triple_files_its_own_issue() -> None:
    gh = FakeGh()
    emit_bytes_changed_notice("p1", A, B, "2026-12-01T02:00:00+00:00", "poll", run=gh)
    emit_bytes_changed_notice("p1", B, C, "2026-12-02T02:00:00+00:00", "poll", run=gh)
    assert gh.verbs().count("issue create") == 2


def test_closed_issue_for_the_triple_is_not_refiled() -> None:
    gh = FakeGh([{"number": 3, "title": issue_title("p1", A, B), "state": "CLOSED"}])
    res = emit_bytes_changed_notice("p1", A, B, "2026-12-01T02:00:00+00:00", "poll", run=gh)
    assert res.action == "already-closed"
    assert "issue create" not in gh.verbs() and "issue comment" not in gh.verbs()


def test_equal_shas_emit_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    gh = FakeGh()
    res = emit_bytes_changed_notice("p1", A, A, "2026-12-01T02:00:00+00:00", "poll", run=gh)
    assert res.action == "ignored" and gh.calls == []
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("fail_on", ["issue create", "issue list"])
def test_a_failure_to_file_raises(fail_on: str) -> None:
    gh = FakeGh(fail_on=fail_on)
    with pytest.raises(NoticeError):
        emit_bytes_changed_notice("p1", A, B, "2026-12-01T02:00:00+00:00", "poll", run=gh)


def test_unknown_source_is_refused() -> None:
    with pytest.raises(ValueError):
        emit_bytes_changed_notice("p1", A, B, "t", "elsewhere", run=FakeGh())  # type: ignore[arg-type]


# ---- the script ------------------------------------------------------------

def test_script_files_for_new_rows_and_exits_nonzero_on_failure(tmp_path: Path) -> None:
    import importlib.util
    import sys

    root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location(
        "poll_bytes_changed", root / "scripts" / "poll_bytes_changed.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["poll_bytes_changed"] = mod
    spec.loader.exec_module(mod)

    reg = tmp_path / "reg.jsonl"
    reg.write_text("\n".join(json.dumps(r) for r in [
        row("p1", URL1, A), row("p1", URL1, B, "2026-12-01T02:00:00+00:00")]) + "\n")
    man = tmp_path / "latest.json"
    man.write_text(json.dumps({"cards": [{"card_id": "p1"}]}))
    gh = FakeGh()
    assert mod.run(reg, man, 1, run=gh) == 0
    assert gh.verbs().count("issue create") == 1
    assert mod.run(reg, man, 1, run=FakeGh(fail_on="issue create")) == 1
    assert mod.run(reg, man, 2, run=FakeGh()) == 0
