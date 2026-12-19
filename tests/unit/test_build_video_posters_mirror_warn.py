"""A missing NAS r2-mirror warns and keeps the committed posters; a shrink still blocks.

The r2-mirror is the archive's local copy of the A/V bytes. The operator
ruled that backup-archive state does not gate shipping, so when the mirror
root is absent the poster builder prints a ``WARN:`` line, leaves the
committed ``video-posters/`` payload untouched and exits 0. The
``rebuild-derivatives`` refusal of a shrinking corpus is a separate,
ship-blocking check and must keep failing the target.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
MAKEFILE = REPO_ROOT / "Makefile"


def _load_module():
    spec = importlib.util.spec_from_file_location(
        "build_video_posters", REPO_ROOT / "scripts" / "build_video_posters.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_without_mirror(tmp_path: Path, posters: Path) -> int:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"cards": [{"card_id": "vid1", "asset_type": "VID"}]}))
    registry = tmp_path / "registry.jsonl"
    registry.write_text("")
    return _load_module().main([
        "--manifest", str(manifest),
        "--registry", str(registry),
        "--mirror-root", str(tmp_path / "does-not-exist"),
        "--posters-dir", str(posters),
    ])


def test_missing_mirror_warns_and_exits_zero(tmp_path: Path, capsys) -> None:
    rc = _run_without_mirror(tmp_path, tmp_path / "posters")
    out = capsys.readouterr().out
    assert rc == 0, out
    warns = [line for line in out.splitlines() if line.startswith("WARN:")]
    assert len(warns) == 1, out
    assert "r2-mirror" in warns[0] or "r2 mirror" in warns[0]
    assert "not a ship blocker" in warns[0]


def test_missing_mirror_keeps_the_committed_posters(tmp_path: Path, capsys) -> None:
    posters = tmp_path / "posters"
    posters.mkdir()
    index = {"posters": {"old1": "old1.jpg"}, "sources": {"old1": "a" * 64}}
    (posters / "index.json").write_text(json.dumps(index))
    (posters / "old1.jpg").write_bytes(b"jpg")
    assert _run_without_mirror(tmp_path, posters) == 0
    # Nothing pruned or rewritten: the previous payload ships as it was.
    assert json.loads((posters / "index.json").read_text()) == index
    assert (posters / "old1.jpg").read_bytes() == b"jpg"


def _recipe_line(fragment: str) -> str:
    lines = [ln for ln in MAKEFILE.read_text().splitlines() if fragment in ln]
    assert len(lines) == 1, (fragment, lines)
    return lines[0]


def test_shrink_refusal_still_fails_rebuild_derivatives() -> None:
    search = _recipe_line("scripts/build_search_data.py $(SHRINK_ARGS)")
    assert re.search(r"\|\|\s*\{[^}]*exit 1;\s*\}", search), search
    embed = _recipe_line("scripts/build_embed_data.py $(SHRINK_ARGS)")
    assert "|| true" not in embed and "|" not in embed.split("$(SHRINK_ARGS)")[1], embed
