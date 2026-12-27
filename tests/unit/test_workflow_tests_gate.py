"""``scripts/workflow_tests_gate.py``: warn on data-only PRs, else block.

Runs against a throwaway git repository. The classifier is read from the BASE
commit, so a head that edits it cannot warn itself.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODE_SRC = (ROOT / "scripts" / "workflow_tests_mode.py").read_text(encoding="utf-8")
_spec = importlib.util.spec_from_file_location("wtg", ROOT / "scripts" / "workflow_tests_gate.py")
wtg = importlib.util.module_from_spec(_spec)
sys.modules["wtg"] = wtg
_spec.loader.exec_module(wtg)


def _git(cwd: Path, *args: str) -> str:
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "PATH": "/usr/bin:/bin", "HOME": str(cwd)}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


def _write(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _write(tmp_path, "scripts/workflow_tests_mode.py", MODE_SRC)
    _write(tmp_path, "data/a.json", "{}")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def _head(repo: Path, edits: dict[str, str]) -> tuple[str, str]:
    base = _git(repo, "rev-parse", "HEAD")
    for rel, text in edits.items():
        _write(repo, rel, text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "head")
    return base, _git(repo, "rev-parse", "HEAD")


def test_data_only_pr_warns(repo: Path) -> None:
    base, head = _head(repo, {"data/a.json": '{"x": 1}'})
    assert wtg.decide_mode(repo, "pull_request", base, head) == "warn"


def test_pr_touching_scripts_blocks(repo: Path) -> None:
    base, head = _head(repo, {"data/a.json": "[]", "scripts/x.py": "pass\n"})
    assert wtg.decide_mode(repo, "pull_request", base, head) == "block"


def test_head_cannot_edit_the_rule_to_warn_itself(repo: Path) -> None:
    always_warn = 'print("warn")\n'
    base, head = _head(repo, {"scripts/workflow_tests_mode.py": always_warn})
    assert wtg.decide_mode(repo, "pull_request", base, head) == "block"


def test_a_base_without_the_classifier_blocks(repo: Path) -> None:
    _git(repo, "rm", "-q", "scripts/workflow_tests_mode.py")
    _git(repo, "commit", "-qm", "drop")
    base, head = _head(repo, {"data/a.json": "[1]"})
    assert wtg.decide_mode(repo, "pull_request", base, head) == "block"


@pytest.mark.parametrize("event", ["push", "workflow_dispatch", "", None])
def test_non_pr_events_block(repo: Path, event: str | None) -> None:
    base, head = _head(repo, {"data/a.json": "[2]"})
    assert wtg.decide_mode(repo, event, base, head) == "block"


@pytest.mark.parametrize("base,head", [("", ""), ("deadbeef", "cafe"), (None, None)])
def test_an_uncomputable_diff_blocks(repo: Path, base: str | None, head: str | None) -> None:
    assert wtg.decide_mode(repo, "pull_request", base, head) == "block"


def test_an_empty_diff_blocks(repo: Path) -> None:
    sha = _git(repo, "rev-parse", "HEAD")
    assert wtg.decide_mode(repo, "pull_request", sha, sha) == "block"


def test_odd_classifier_output_blocks(repo: Path) -> None:
    _write(repo, "scripts/workflow_tests_mode.py", 'print("WARN please")\n')
    _git(repo, "commit", "-qam", "odd")
    base, head = _head(repo, {"data/a.json": "[3]"})
    assert wtg.decide_mode(repo, "pull_request", base, head) == "block"


def _fake_env(monkeypatch: pytest.MonkeyPatch, mode: str, rc: int) -> list[str]:
    monkeypatch.setattr(wtg, "decide_mode", lambda *a, **k: mode)
    monkeypatch.setattr(wtg, "run_tests", lambda target: rc)
    return []


def test_warn_mode_turns_a_failure_into_a_warn_line(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake_env(monkeypatch, "warn", 1)
    assert wtg.main(["tests/unit/t.py"], {}) == 0
    assert "WARN: workflow-tests: tests/unit/t.py failed" in capsys.readouterr().out


def test_block_mode_keeps_the_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_env(monkeypatch, "block", 1)
    assert wtg.main(["tests/unit/t.py"], {}) == 1


def test_a_passing_run_exits_zero_in_either_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    for mode in ("warn", "block"):
        _fake_env(monkeypatch, mode, 0)
        assert wtg.main(["tests/unit/t.py"], {}) == 0


@pytest.mark.parametrize("bad", ["abc123", "g" * 40, "A" * 40, "a" * 39, "a" * 41,
                                 "--output=x", "HEAD", ""])
def test_a_base_or_head_that_is_not_40_hex_blocks(repo: Path, bad: str) -> None:
    base, head = _head(repo, {"data/a.json": '{"x": 2}'})
    assert wtg.decide_mode(repo, "pull_request", base, head) == "warn"
    assert wtg.decide_mode(repo, "pull_request", bad, head) == "block"
    assert wtg.decide_mode(repo, "pull_request", base, bad) == "block"
