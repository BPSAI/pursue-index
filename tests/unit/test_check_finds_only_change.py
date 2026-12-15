"""``scripts/check_finds_only_change.py``: a plain path allowlist for a finds-only change.

Every path the branch changed since its merge-base with the public ref (committed,
staged, unstaged, deleted or untracked-and-not-ignored) must be a finds entry, a finds OG
image, ``llms*.txt`` or the stamp itself, and the stamp's builder commit must be an
ancestor of the public ref.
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


def _publish(repo: Path, ref: str = "refs/remotes/origin/main") -> None:
    """Point the public ref (``origin/main`` by default) at HEAD."""
    _git(repo, "update-ref", ref, "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repo whose last commit is a stamped build naming the commit before it, and
    whose ``origin/main`` is that last commit."""
    repo = tmp_path / "index"
    repo.mkdir()
    _git(repo, "init", "-q")
    for rel, text in FILES.items():
        _write(repo, rel, text)
    builder = _commit(repo, "build")
    _write(repo, "data/build-stamp.json", json.dumps({"builder_commit": builder}) + "\n")
    _commit(repo, "stamp")
    _publish(repo)
    return repo


def _run(repo: Path, capsys, *extra: str) -> tuple[int, str]:
    code = check.main(["--root", str(repo), *extra])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def _code_lands_on_main(repo: Path) -> None:
    """Code commits merged to main after the stamp's builder commit, then a finds
    branch started from that main."""
    _write(repo, "src/pursue_index/x.py", "x = 2\n")
    _write(repo, "web/src/pages/index.astro", "<p>home 2</p>\n")
    _commit(repo, "code on main")
    _write(repo, "src/pursue_index/y.py", "y = 1\n")
    _commit(repo, "more code on main")
    _publish(repo)


def test_finds_branch_on_a_main_with_code_after_the_builder_commit_passes(
    repo: Path, capsys
) -> None:
    _code_lands_on_main(repo)
    _write(repo, "web/src/content/finds/b.mdx", "---\ntitle: B\n---\nB\n")
    _write(repo, "web/public/og/finds/b.png", "png b\n")
    _write(repo, "web/public/llms.txt", "llms 2\n")
    _commit(repo, "finds")
    _write(repo, "data/build-stamp.json", json.dumps({"builder_commit": _stamped(repo)}) + " \n")
    code, out = _run(repo, capsys)
    assert code == 0, out
    assert "finds-only change: OK" in out


def test_finds_branch_that_also_changes_code_on_such_a_main_fails(repo: Path, capsys) -> None:
    _code_lands_on_main(repo)
    _write(repo, "web/src/content/finds/b.mdx", "---\ntitle: B\n---\nB\n")
    _write(repo, "src/pursue_index/z.py", "z = 1\n")
    _commit(repo, "finds and code")
    code, out = _run(repo, capsys)
    assert code == 1
    outside = out.split("outside")[-1]
    assert "src/pursue_index/z.py" in outside
    assert "src/pursue_index/x.py" not in outside and "src/pursue_index/y.py" not in outside
    assert "FAILED" in out


def test_branch_diff_ignores_main_advancing_after_the_branch_point(repo: Path, capsys) -> None:
    branch = _git(repo, "rev-parse", "HEAD")
    _write(repo, "src/pursue_index/x.py", "x = 3\n")
    _commit(repo, "code on main after the branch point")
    _publish(repo)
    _git(repo, "checkout", "-q", "--detach", branch)
    _write(repo, "web/src/content/finds/b.mdx", "B\n")
    _commit(repo, "finds")
    code, out = _run(repo, capsys)
    assert code == 0, out


def test_builder_commit_not_an_ancestor_of_the_public_ref_fails(repo: Path, capsys) -> None:
    _write(repo, "web/src/content/finds/b.mdx", "B\n")
    unpublished = _commit(repo, "unpublished commit")
    _write(repo, "data/build-stamp.json", json.dumps({"builder_commit": unpublished}) + "\n")
    code, out = _run(repo, capsys)
    assert code == 1
    assert "is not an ancestor of origin/main" in out
    assert "OK" not in out


def test_public_ref_option_is_used_for_base_and_ancestry(repo: Path, capsys) -> None:
    _code_lands_on_main(repo)
    _publish(repo, "refs/heads/published")
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    _write(repo, "web/src/content/finds/b.mdx", "B\n")
    _commit(repo, "finds")
    code, out = _run(repo, capsys, "--public-ref", "published")
    assert code == 0, out


def test_missing_public_ref_fails_closed(repo: Path, capsys) -> None:
    _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    code, out = _run(repo, capsys)
    assert code == 1 and "ERROR" in out


def test_option_like_public_ref_is_refused(repo: Path, capsys) -> None:
    code, out = _run(repo, capsys, "--public-ref=--all")
    assert code == 1 and "ERROR" in out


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
