"""Videos are described only through the capped ``--live`` path."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.config import settings
from pursue_index.scrape.types import CardMetadata
from pursue_index.vision import img_source
from tests.unit.test_vision_cli import _examination, _img_card, _patch_seams, _write_manifest


@pytest.fixture
def invoke(tmp_path: Path, monkeypatch):
    """Run the CLI over one image card and one textless video; returns (result, calls)."""
    monkeypatch.setattr(settings, "data_root", tmp_path / "data")
    registry = tmp_path / "registry.jsonl"
    monkeypatch.setattr(img_source, "default_registry_path", lambda: registry)
    calls: list[tuple[str, int]] = []

    def register_clip(sha: str) -> None:
        row = {"card_id": "v1", "byte_sha256": sha, "current_key": "v1.mp4"}
        registry.write_text(json.dumps(row) + "\n")

    def examine(item, **_kw) -> dict:
        calls.append((item.card_id, item.page))
        # A real response reports its usage; a run on a prior probes first and
        # stops before the rest if the probe measured nothing.
        return {**_examination(item), "_usage": {"input_tokens": 1_600, "output_tokens": 500}}

    _patch_seams(monkeypatch, examine)
    manifest = tmp_path / "m.json"
    video = CardMetadata(card_id="v1", title="Clip", asset_type="VID", agency="DOW")

    def run(*args: str, cards: list[CardMetadata] | None = None):
        _write_manifest(manifest, cards or [_img_card("imgA"), video])
        calls.clear()
        result = CliRunner().invoke(
            app, ["vision", "run", "--manifest", str(manifest), "--out", str(tmp_path / "o"), *args]
        )
        return result, list(calls)

    register_clip("a" * 64)
    run.video, run.register_clip = video, register_clip
    return run


_LIVE = ("--live", "--confirm-live", "--budget-usd", "5")


def test_run_skips_videos_and_says_so(invoke) -> None:
    result, calls = invoke("--run")
    assert calls == [("imgA", 1)]
    assert "skipped 4 video keyframe item(s) on 1 card(s)" in result.output
    assert "--live --budget-usd" in result.output and "--confirm-live" in result.output
    assert result.exit_code == 1  # the videos are still undescribed


def test_run_with_only_videos_makes_no_calls(invoke) -> None:
    result, calls = invoke("--run", cards=[invoke.video])
    assert calls == []
    assert "skipped 4 video keyframe item(s)" in result.output
    assert result.exit_code == 1


def test_live_smoke_refuses_a_video(invoke) -> None:
    result, calls = invoke("--live-smoke", "v1")
    assert calls == []
    assert result.exit_code == 2
    assert "--live --budget-usd" in result.output


def test_the_capped_path_describes_videos_and_run_then_has_nothing_to_skip(invoke) -> None:
    result, calls = invoke(*_LIVE)
    assert result.exit_code == 0, result.output
    assert calls == [("imgA", 1), ("v1", 1), ("v1", 2), ("v1", 3), ("v1", 4)]
    result, calls = invoke("--run")
    assert (result.exit_code, calls) == (0, [])
    assert "skipped" not in result.output


def test_a_replaced_clip_is_outstanding_until_the_capped_path_describes_it(invoke) -> None:
    invoke(*_LIVE)
    invoke.register_clip("b" * 64)
    result, calls = invoke("--run")
    assert (result.exit_code, calls) == (1, [])
    assert "skipped 4 video keyframe item(s)" in result.output
    result, calls = invoke(*_LIVE)
    assert (result.exit_code, calls) == (0, [("v1", 1), ("v1", 2), ("v1", 3), ("v1", 4)])


def test_an_unreadable_sidecar_is_named_and_nothing_is_examined(invoke, tmp_path: Path) -> None:
    (tmp_path / "o").mkdir()
    (tmp_path / "o" / "v1.json").write_text("{ truncated")
    result, calls = invoke(*_LIVE)
    assert calls == []
    assert result.exit_code == 1
    assert "v1.json" in result.output.replace("\n", "")
