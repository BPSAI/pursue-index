"""GR3.7: the tracking-issue builder and the find-or-create rule."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import web_audit_tracking_issue as ti  # noqa: E402

RUN = "https://github.com/ORG/REPO/actions/runs/1"


def test_body_has_the_advisories_and_the_run_link():
    body = ti.build_issue_body("high: foo", RUN)
    assert "high: foo" in body
    assert RUN in body


def test_body_neutralises_fences_and_mentions():
    body = ti.build_issue_body("x ``` @someone y", RUN)
    # Only our own fence pair may remain, and mentions sit inside it.
    assert body.count("```") == 2
    assert body.index("@someone") > body.index("```")


def test_body_truncates_a_huge_advisory_list():
    body = ti.build_issue_body("a" * 200_000, RUN)
    assert len(body) < 30_000
    assert "truncated" in body


def test_no_open_issue_means_create():
    assert ti.plan_action([]) == ("create", None)


def test_unrelated_open_issues_are_ignored():
    issues = [{"number": 3, "title": "something else"}]
    assert ti.plan_action(issues) == ("create", None)


def test_one_open_issue_is_updated_not_duplicated():
    issues = [{"number": 7, "title": ti.TITLE}]
    assert ti.plan_action(issues) == ("update", 7)


def test_several_matches_update_the_oldest():
    issues = [{"number": 9, "title": ti.TITLE}, {"number": 4, "title": ti.TITLE}]
    assert ti.plan_action(issues) == ("update", 4)


def test_title_match_is_exact():
    issues = [{"number": 2, "title": ti.TITLE + " (copy)"}]
    assert ti.plan_action(issues) == ("create", None)


# --- the target repo is validated, and never the public repo -----------------


def test_a_malformed_repo_is_refused(monkeypatch, capsys):
    monkeypatch.setenv("RUN_URL", RUN)
    for bad in ("", "justname", "a/b/c", "a b/c", "/c", "a/"):
        assert ti.main(["--repo", bad, "--current-repo", "o/pub"]) != 0
    assert "owner/name" in capsys.readouterr().err


def test_the_public_repo_itself_is_refused(monkeypatch, capsys):
    monkeypatch.setenv("RUN_URL", RUN)
    assert ti.main(["--repo", "O/Pub", "--current-repo", "o/pub"]) != 0
    assert "public" in capsys.readouterr().err


def test_a_valid_other_repo_is_accepted(monkeypatch):
    monkeypatch.setenv("RUN_URL", RUN)
    calls = []
    monkeypatch.setattr(ti, "_gh", lambda *a: calls.append(a) or "[]")
    assert ti.main(["--repo", "o/private", "--current-repo", "o/pub"]) == 0
    assert any(a[:2] == ("issue", "create") for a in calls)


def test_an_unset_run_url_is_a_named_message_not_a_traceback(monkeypatch, capsys):
    monkeypatch.delenv("RUN_URL", raising=False)
    monkeypatch.setattr(ti, "_gh", lambda *a: "[]")
    assert ti.main(["--repo", "o/private", "--current-repo", "o/pub"]) != 0
    err = capsys.readouterr().err
    assert "RUN_URL" in err
    assert len(err.strip().splitlines()) == 1
