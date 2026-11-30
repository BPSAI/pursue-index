"""Every child sitemap refused, but direct page URLs passed: save them, then fail.

Only the sitemap read, the HEAD probe and the save are faked.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_sitemap  # noqa: E402
import wayback_save  # noqa: E402

_ROOT = "https://pursueindex.com/sitemap-index.xml"
_NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
_EVIL_CHILD = "https://evil.example/sitemap-0.xml"
_A = "https://pursueindex.com/a"
_B = "https://pursueindex.com/b"
_REFUSED = "(1 refused; origin https://pursueindex.com/)"


def _mixed_root() -> str:
    return (
        f"<sitemapindex {_NS}><sitemap><loc>{_EVIL_CHILD}</loc></sitemap>"
        f"<url><loc>{_A}</loc></url><url><loc>{_B}</loc></url></sitemapindex>"
    )


def _run(monkeypatch, tmp_path, root, *, fail=(), fresh=(), extra=()):
    saves: list[str] = []
    monkeypatch.setattr(_wayback_sitemap, "_read_sitemap_text", lambda a: root)
    monkeypatch.setattr(wayback_save, "_head_origin_status", lambda u, **k: 200)

    def save(u, **_kw):
        saves.append(u)
        return 500 if u.endswith(fail) and fail else 200

    monkeypatch.setattr(wayback_save, "_submit_save", save)
    monkeypatch.setattr(wayback_save.time, "sleep", lambda _s: None)
    hist = tmp_path / "h.json"
    if fresh:
        now = datetime.now(UTC).isoformat()
        hist.write_text(json.dumps({u: now for u in fresh}))
    args = wayback_save._build_parser().parse_args(
        ["--sitemap", _ROOT, "--history", str(hist), *extra]
    )
    return wayback_save._main_with_args(args), saves, hist


def test_mixed_saves_both_then_fails(monkeypatch, tmp_path, capsys) -> None:
    rc, saves, hist = _run(monkeypatch, tmp_path, _mixed_root())
    out = capsys.readouterr().out
    assert rc == 1
    assert sorted(u.rsplit("/", 1)[-1] for u in saves) == ["a", "b"]
    assert set(json.loads(hist.read_text())) == {_A, _B}
    line = next(ln for ln in out.splitlines() if ln.startswith("::error::"))
    assert _REFUSED in line
    assert "2 page URL(s) were still saved before failing the run" in line
    assert "passed through but" not in out
    assert out.rindex("[wayback-save] OK") < out.index("::error::")


def test_mixed_one_failed_save_counts_one(monkeypatch, tmp_path, capsys) -> None:
    rc, _saves, hist = _run(monkeypatch, tmp_path, _mixed_root(), fail=("/b",))
    out = capsys.readouterr().out
    assert rc == 1
    assert "1 page URL(s) were still saved before failing the run" in out
    assert "2 page URL(s) were still saved" not in out
    assert len(json.loads(hist.read_text())) == 1


def test_mixed_all_fresh_still_fails(monkeypatch, tmp_path, capsys) -> None:
    rc, saves, _h = _run(monkeypatch, tmp_path, _mixed_root(), fresh=(_A, _B))
    out = capsys.readouterr().out
    assert rc == 1
    assert saves == []
    assert "0 page URL(s) were still saved before failing the run" in out


def test_mixed_dry_run_fails_with_would_have_been(monkeypatch, tmp_path, capsys) -> None:
    rc, saves, _h = _run(monkeypatch, tmp_path, _mixed_root(), extra=("--dry-run",))
    out = capsys.readouterr().out
    assert rc == 1
    assert saves == []
    assert "2 page URL(s) would have been saved" in out
    assert "were still saved" not in out


def test_empty_case_unchanged(monkeypatch, tmp_path, capsys) -> None:
    root = f"<sitemapindex {_NS}><sitemap><loc>{_EVIL_CHILD}</loc></sitemap></sitemapindex>"
    rc, saves, _h = _run(monkeypatch, tmp_path, root)
    out = capsys.readouterr().out
    assert rc == 1
    assert saves == []
    assert f"{_REFUSED}; nothing to save" in out
