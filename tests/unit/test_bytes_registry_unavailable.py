"""A missing or malformed bytes registry warns and skips byte-derived output (GR3.11).

``data/asset-bytes-registry.jsonl`` is written by the backup archive, and the
operator ruled that backup state never blocks shipping. The Python readers
on ``make rebuild-derivatives`` (the video-card index and the video posters)
print a ``WARN:`` line naming the registry and the reason, keep the committed
payload (or write an empty one where none exists) and exit 0. One malformed
line makes the whole file unusable: dropping only that line could drop a
card's newest row and let an older one stand in as current.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from pursue_index.release.bytes_registry import registry_problem, warn_unavailable

REPO_ROOT = Path(__file__).resolve().parents[2]


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _mp4_row(card_id: str, sha: str = "a" * 64) -> str:
    return json.dumps({"card_id": card_id, "byte_sha256": sha,
                       "current_key": f"{card_id}.mp4", "archive_key": f"archive/{sha}.mp4"})


_UNUSABLE = {"missing": None, "malformed": _mp4_row("v1") + "\n{not json\n"}


def _registry(tmp_path: Path, kind: str) -> Path:
    path = tmp_path / "asset-bytes-registry.jsonl"
    if _UNUSABLE[kind] is not None:
        path.write_text(_UNUSABLE[kind], encoding="utf-8")
    return path


def _warns(out: str) -> list[str]:
    return [ln for ln in out.splitlines() if ln.startswith("WARN: ")]


def test_registry_problem_names_a_missing_file_and_a_bad_line(tmp_path: Path) -> None:
    assert "missing" in str(registry_problem(tmp_path / "absent.jsonl"))
    bad = tmp_path / "r.jsonl"
    bad.write_text(_mp4_row("v1") + "\n\n{oops\n", encoding="utf-8")
    assert "line 3" in str(registry_problem(bad))
    bad.write_text("[1, 2]\n", encoding="utf-8")
    assert "line 1 is not a JSON object" in str(registry_problem(bad))
    bad.write_text(_mp4_row("v1") + "\n\n", encoding="utf-8")
    assert registry_problem(bad) is None


def test_warn_unavailable_prints_one_line_and_an_annotation_in_actions(capsys) -> None:
    warn_unavailable("the file is missing", "video-card index keeps the committed payload",
                     env={})
    out = capsys.readouterr().out
    assert _warns(out) == [out.strip()]
    assert "data/asset-bytes-registry.jsonl unavailable (the file is missing)" in out
    assert "not a ship blocker" in out
    warn_unavailable("line 2 is not valid JSON", "x", env={"GITHUB_ACTIONS": "true"})
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2 and lines[1].startswith("::warning title=backup registry::")


@pytest.mark.parametrize("kind", sorted(_UNUSABLE))
def test_video_card_index_keeps_the_committed_payload(tmp_path: Path, kind: str, capsys) -> None:
    out_path = tmp_path / "video-card-ids.json"
    committed = json.dumps({"card_ids": ["old"], "count": 1, "generated_at": "x"}) + "\n"
    out_path.write_text(committed, encoding="utf-8")
    _script("build_video_card_index").build(registry_path=_registry(tmp_path, kind),
                                            out_path=out_path)
    assert out_path.read_text(encoding="utf-8") == committed
    assert len(_warns(capsys.readouterr().out)) == 1


@pytest.mark.parametrize("kind", sorted(_UNUSABLE))
def test_video_card_index_with_no_payload_writes_an_empty_one(tmp_path: Path, kind: str) -> None:
    out_path = tmp_path / "video-card-ids.json"
    _script("build_video_card_index").build(registry_path=_registry(tmp_path, kind),
                                            out_path=out_path)
    assert json.loads(out_path.read_text(encoding="utf-8"))["card_ids"] == []


@pytest.mark.parametrize("kind", sorted(_UNUSABLE))
def test_video_posters_keep_the_committed_posters(tmp_path: Path, kind: str, capsys) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"cards": [{"card_id": "v1", "asset_type": "VID"}]}))
    posters = tmp_path / "posters"
    posters.mkdir()
    index = {"posters": {"old1": "old1.jpg"}, "sources": {"old1": "b" * 64}}
    (posters / "index.json").write_text(json.dumps(index))
    (posters / "old1.jpg").write_bytes(b"jpg")
    (tmp_path / "mirror").mkdir()
    rc = _script("build_video_posters").main([
        "--manifest", str(manifest), "--registry", str(_registry(tmp_path, kind)),
        "--mirror-root", str(tmp_path / "mirror"), "--posters-dir", str(posters),
    ])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert json.loads((posters / "index.json").read_text()) == index
    assert (posters / "old1.jpg").read_bytes() == b"jpg"
    [warn] = _warns(out)
    assert "asset-bytes-registry.jsonl unavailable" in warn


# ---- tests that read the committed registry ----------------------------------


@pytest.mark.parametrize("kind", sorted(_UNUSABLE))
def test_a_test_reading_an_unusable_committed_registry_skips_with_a_warn_reason(
        tmp_path: Path, kind: str) -> None:
    from tests.support.committed_registry import committed_registry_lines

    with pytest.raises(pytest.skip.Exception, match=r"^WARN: .*asset-bytes-registry\.jsonl "
                       r"unavailable .*not a ship blocker"):
        committed_registry_lines(_registry(tmp_path, kind))


def test_a_usable_committed_registry_gives_its_lines(tmp_path: Path) -> None:
    from tests.support.committed_registry import committed_registry_lines, committed_registry_rows

    path = tmp_path / "r.jsonl"
    path.write_text(_mp4_row("v1") + "\n\n" + _mp4_row("v2") + "\n", encoding="utf-8")
    assert len(committed_registry_lines(path)) == 2
    assert [r["card_id"] for r in committed_registry_rows(path)] == ["v1", "v2"]
