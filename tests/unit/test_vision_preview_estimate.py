"""The no-spend preview itemises what describing the outstanding items would cost."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.scrape.types import CardMetadata, Manifest
from pursue_index.vision import client, estimate, img_source
from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.run import run_vision
from pursue_index.vision.spend import worst_case_call_usd

CLIP_SHA = "a" * 64


def _items() -> list[EligibleItem]:
    frames = [
        EligibleItem("v1", n, VIDEO_KEYFRAME, Path("c.mp4"), "Clip",
                     expected_sha256=CLIP_SHA, frame_fraction=0.1)
        for n in (1, 2, 3, 4)
    ]
    return [EligibleItem("i1", 1, "img_card", Path("a.jpg"), "Photo"), *frames]


def test_each_kind_is_its_item_count_times_the_per_item_rate() -> None:
    lines = estimate.itemise(_items())
    assert [(line.kind, line.cards, line.items) for line in lines] == [
        ("img_card", 1, 1), (VIDEO_KEYFRAME, 1, 4),
    ]
    rate = estimate.estimate_cost_usd(1)
    assert [line.typical_usd for line in lines] == pytest.approx([rate, 4 * rate])
    assert lines[1].worst_case_usd == pytest.approx(4 * worst_case_call_usd(VISION_MODEL))


def test_the_list_price_is_the_same_tokens_at_list_rates() -> None:
    # 1,600 input at $5/M and 800 output at $25/M
    assert estimate.typical_list_call_usd() == pytest.approx(0.028)
    assert estimate.typical_list_call_usd("unlisted-model") is None


def _preview(tmp_path: Path, monkeypatch) -> str:
    def refuse(*_a, **_kw):
        raise AssertionError("the preview must not reach the client")

    monkeypatch.setattr(client, "examine_image", refuse)
    monkeypatch.setattr(client, "require_client", refuse)
    registry = tmp_path / "registry.jsonl"
    registry.write_text(json.dumps(
        {"card_id": "v1", "byte_sha256": CLIP_SHA, "current_key": "v1.mp4"}
    ) + "\n")
    monkeypatch.setattr(img_source, "default_registry_path", lambda: registry)
    manifest = tmp_path / "m.json"
    manifest.write_text(Manifest(
        source_url="https://www.war.gov/uap-csv.csv",
        fetched_at=datetime.now(UTC), csv_sha256="0" * 64,
        cards=[CardMetadata(card_id="v1", title="Clip", asset_type="VID", agency="DOW")],
    ).model_dump_json(by_alias=True))
    result = CliRunner().invoke(
        app, ["vision", "run", "--manifest", str(manifest), "--out", str(tmp_path / "obs")]
    )
    return f"exit {result.exit_code}\n{result.output}"


def test_the_preview_lists_the_keyframes_and_the_estimate(tmp_path: Path, monkeypatch) -> None:
    output = _preview(tmp_path, monkeypatch)
    assert output.startswith("exit 1\n")  # still a shortfall
    assert all(f"v1 p{n}" in output for n in (1, 2, 3, 4))
    assert "video keyframes: 4 item(s) on 1 card(s) x $0.0840 = $0.34" in output
    assert "total: 4 item(s), $0.34 typical" in output
    assert "no calls made" in output


def test_described_items_are_not_estimated(tmp_path: Path, monkeypatch) -> None:
    run_vision(
        _items()[1:], tmp_path / "obs", load_image_fn=lambda i: i,
        examine_fn=lambda _i: {"description": "x"},
    )
    output = _preview(tmp_path, monkeypatch)
    assert output.startswith("exit 0\n")
    assert "estimate" not in output
