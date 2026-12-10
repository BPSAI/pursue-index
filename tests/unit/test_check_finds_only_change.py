"""``scripts/check_finds_only_change.py``: a plain path allowlist for a finds-only change.

Every path changed since the stamp's builder commit (committed, staged, unstaged or
untracked-and-not-ignored) must be a finds entry, a finds OG image, ``llms*.txt`` or the
stamp itself.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_finds_only_change as check  # noqa: E402

FILES = {
    "src/pursue_index/x.py": "x = 1\n",
    "web/src/pages/index.astro": "<p>home</p>\n",
    "web/src/content/finds/a.mdx": "---\ntitle: A\n---\nA\n",
    "web/public/og/finds/a.png": "png\n",
    "web/public/llms.txt": "llms\n",
    "web/public/llms-full.txt": "llms full\n",
    "web/public/data/pages.json": "[]\n",
    ".gitignore": "ignored/\n",
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _write(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text)


def _commit(repo: Path, msg: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-q", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repo whose last commit is a stamped build naming the commit before it."""
    repo = tmp_path / "index"
    repo.mkdir()
    _git(repo, "init", "-q")
    for rel, text in FILES.items():
        _write(repo, rel, text)
    builder = _commit(repo, "build")
    _write(repo, "data/build-stamp.json", json.dumps({"builder_commit": builder}) + "\n")
    _commit(repo, "stamp")
    return repo


def _run(repo: Path, capsys) -> tuple[int, str]:
    code = check.main(["--root", str(repo)])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_finds_only_change_passes(repo: Path, capsys) -> None:
    _write(repo, "web/src/content/finds/a.mdx", "---\ntitle: A2\n---\nA2\n")
    _write(repo, "web/src/content/finds/nested/b.mdx", "---\ntitle: B\n---\nB\n")
    _write(repo, "web/public/og/finds/b.png", "png b\n")
    _write(repo, "web/public/llms.txt", "llms 2\n")
    _write(repo, "web/public/llms-full.txt", "llms full 2\n")
    _commit(repo, "finds")
    _write(repo, "data/build-stamp.json", json.dumps({"builder_commit": _stamped(repo)}) + " \n")
    _write(repo, "web/src/content/finds/c.mdx", "untracked new find\n")
    code, out = _run(repo, capsys)
    assert code == 0, out
    assert "finds-only change: OK" in out


def test_no_change_at_all_passes(repo: Path, capsys) -> None:
    code, out = _run(repo, capsys)
    assert code == 0, out


def _stamped(repo: Path) -> str:
    return json.loads((repo / "data/build-stamp.json").read_text())["builder_commit"]


@pytest.mark.parametrize("rel", ["src/pursue_index/x.py", "web/src/pages/index.astro"])
def test_committed_change_outside_the_allowlist_fails(repo: Path, capsys, rel: str) -> None:
    _write(repo, "web/src/content/finds/a.mdx", "find edit\n")
    _write(repo, rel, "changed\n")
    _commit(repo, "mixed")
    code, out = _run(repo, capsys)
    assert code == 1
    assert rel in out and "web/src/content/finds/a.mdx" not in out.split("outside")[-1]
    assert "FAILED" in out


@pytest.mark.parametrize("rel", ["src/pursue_index/x.py", "web/src/pages/index.astro"])
def test_uncommitted_change_outside_the_allowlist_fails(repo: Path, capsys, rel: str) -> None:
    _write(repo, rel, "changed, not committed\n")
    code, out = _run(repo, capsys)
    assert code == 1 and rel in out


def test_staged_change_outside_the_allowlist_fails(repo: Path, capsys) -> None:
    _write(repo, "web/public/data/pages.json", "[1]\n")
    _git(repo, "add", "web/public/data/pages.json")
    code, out = _run(repo, capsys)
    assert code == 1 and "web/public/data/pages.json" in out


def test_untracked_file_outside_the_allowlist_fails(repo: Path, capsys) -> None:
    _write(repo, "web/src/pages/new.astro", "<p>new</p>\n")
    code, out = _run(repo, capsys)
    assert code == 1 and "web/src/pages/new.astro" in out


def test_deleted_file_outside_the_allowlist_fails(repo: Path, capsys) -> None:
    (repo / "src/pursue_index/x.py").unlink()
    code, out = _run(repo, capsys)
    assert code == 1 and "src/pursue_index/x.py" in out


def test_ignored_files_are_not_counted(repo: Path, capsys) -> None:
    _write(repo, "ignored/build-output.txt", "ignored\n")
    code, out = _run(repo, capsys)
    assert code == 0, out


@pytest.mark.parametrize("rel", [
    "web/src/content/findsx/a.mdx",          # a sibling of the finds directory
    "web/public/og/a.png",                   # an OG image that is not a find's
    "web/public/llms-extra.txt",             # not one of the real llms files
    "data/build-stamp.json.bak",
])
def test_near_misses_are_outside_the_allowlist(repo: Path, capsys, rel: str) -> None:
    _write(repo, rel, "x\n")
    code, out = _run(repo, capsys)
    assert code == 1 and rel in out


def test_missing_stamp_fails_closed(repo: Path, capsys) -> None:
    (repo / "data/build-stamp.json").unlink()
    code, out = _run(repo, capsys)
    assert code == 1 and "ERROR" in out


@pytest.mark.parametrize("value", ["HEAD", "--output=x", "a" * 39, None])
def test_invalid_builder_commit_fails_closed(repo: Path, capsys, value) -> None:
    _write(repo, "data/build-stamp.json", json.dumps({"builder_commit": value}) + "\n")
    code, out = _run(repo, capsys)
    assert code == 1 and "ERROR" in out


def test_builder_commit_not_in_the_repo_fails_closed(repo: Path, capsys) -> None:
    _write(repo, "data/build-stamp.json", json.dumps({"builder_commit": "f" * 40}) + "\n")
    code, out = _run(repo, capsys)
    assert code == 1 and "ERROR" in out
