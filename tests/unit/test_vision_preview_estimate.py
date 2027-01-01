"""The no-spend preview itemises what describing the outstanding items would cost."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.scrape.types import CardMetadata, Manifest
from pursue_index.vendor.cost_estimate import records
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
    image_rate = estimate.prior_per_item_usd("img_card")
    frame_rate = estimate.prior_per_item_usd(VIDEO_KEYFRAME)
    assert frame_rate < image_rate
    assert lines[1].worst_case_usd == pytest.approx(4 * worst_case_call_usd(VISION_MODEL))


def test_typical_output_is_pinned_per_kind() -> None:
    assert estimate._TYPICAL_OUTPUT_TOKENS_BY_KIND[VIDEO_KEYFRAME] == 575
    assert estimate._TYPICAL_INPUT_TOKENS == 1_600
    assert estimate._TYPICAL_OUTPUT_TOKENS == 800
    assert estimate.typical_list_call_usd(kind=VIDEO_KEYFRAME) == pytest.approx(
        (1600 * 5 + 575 * 25) / 1e6
    )
    assert estimate.typical_list_call_usd(kind="img_card") == pytest.approx(
        (1600 * 5 + 800 * 25) / 1e6
    )
    assert estimate.typical_list_call_usd(kind=None) == estimate.typical_list_call_usd()


def test_the_list_price_is_the_same_tokens_at_list_rates() -> None:
    # 1,600 input at $5/M and 800 output at $25/M
    assert estimate.typical_list_call_usd() == pytest.approx(0.028)
    assert estimate.typical_list_call_usd("unlisted-model") is None


def _preview(
    tmp_path: Path, monkeypatch, *, with_image: bool = True, clips: int = 1
) -> str:
    def refuse(*_a, **_kw):
        raise AssertionError("the preview must not reach the client")

    monkeypatch.setattr(client, "examine_image", refuse)
    monkeypatch.setattr(client, "require_client", refuse)
    registry = tmp_path / "registry.jsonl"
    ids = ["v1"] + [f"v{n}" for n in range(2, clips + 1)]
    registry.write_text("".join(
        json.dumps({"card_id": cid, "byte_sha256": CLIP_SHA, "current_key": f"{cid}.mp4"}) + "\n"
        for cid in ids
    ))
    monkeypatch.setattr(img_source, "default_registry_path", lambda: registry)
    manifest = tmp_path / "m.json"
    manifest.write_text(Manifest(
        source_url="https://www.war.gov/uap-csv.csv",
        fetched_at=datetime.now(UTC), csv_sha256="0" * 64,
        cards=[
            *(CardMetadata(card_id=cid, title="Clip", asset_type="VID", agency="DOW")
              for cid in ids),
            *(
                [CardMetadata(
                    card_id="i1", title="Photo", asset_type="IMG", agency="FBI",
                    asset_url="https://media.defense.gov/x.jpg", asset_filename="i1.jpg",
                )]
                if with_image else []
            ),
        ],
    ).model_dump_json(by_alias=True))
    result = CliRunner().invoke(
        app, ["vision", "run", "--manifest", str(manifest), "--out", str(tmp_path / "obs")]
    )
    return f"exit {result.exit_code}\n{result.output}"


def _history(path: Path, n: int, *, backfill: bool) -> None:
    """Synthetic history for the video-keyframe task: token totals only, or measured."""
    for k in range(n):
        records.append_line(path, {
            "schema": "cost-record/v1", "recorded_at": None, "run_id": f"synthetic-{k}",
            "task_type": "vision-video-keyframe", "model": VISION_MODEL, "items": 10,
            "expected_usd": None if backfill else 1.0,
            "expected_lo_usd": None if backfill else 0.5,
            "expected_hi_usd": None if backfill else 2.0,
            "expected_basis": "backfill" if backfill else "prior",
            "history_n": None if backfill else 0, "cap_usd": None if backfill else 9.0,
            "actual_list_usd": None if backfill else 1.0 + k,
            "actual_metered_usd": None, "actual_billed_usd": None,
            "tokens_in": 16_000, "tokens_out": 5_750,
            "tokens_cache_read": None, "tokens_cache_write": None,
            "source": "synthetic", "note": None,
        })


def test_the_preview_prints_expected_at_list_and_the_cap_at_ceiling(
    tmp_path: Path, monkeypatch
) -> None:
    output = _preview(tmp_path, monkeypatch, with_image=False, clips=125)  # 500 keyframes
    assert output.startswith("exit 1\n")  # still a shortfall
    assert "video keyframes: 500 item(s) on 125 card(s)" in output
    expected = 500 * (1600 * 5 + 575 * 25) / 1e6  # about $11
    cap = 500 * worst_case_call_usd(VISION_MODEL)
    (line,) = [ln for ln in output.splitlines() if ln.strip().startswith("expected $")]
    assert f"expected ${expected:.2f} (from 0 runs, list rates; " in line
    assert f"${expected / 2:.2f}-${expected * 2:.2f})" in line
    assert "expected_basis prior" in line and "history_n 0" in line
    assert f"cap ${cap:.2f} (hard stop, ceiling rates)" in output
    assert expected != pytest.approx(cap)
    assert "probe first: 3 item(s)" in output
    assert "typical" not in output.lower()
    assert "no calls made" in output


def test_a_single_backfill_record_is_one_run_so_still_a_prior_with_a_probe(
    tmp_path: Path, monkeypatch, _cost_log_in_tmp: Path
) -> None:
    _history(_cost_log_in_tmp, 1, backfill=True)
    output = _preview(tmp_path, monkeypatch, with_image=False)
    assert "history_n 1" in output
    assert "expected_basis prior" in output
    assert "from 1 runs" in output
    assert "probe first: 3 item(s)" in output


def test_three_measured_records_make_the_basis_history_and_no_probe(
    tmp_path: Path, monkeypatch, _cost_log_in_tmp: Path
) -> None:
    _history(_cost_log_in_tmp, 3, backfill=False)
    output = _preview(tmp_path, monkeypatch, with_image=False)
    assert "expected_basis history" in output and "history_n 3" in output
    assert "probe first" not in output
    assert "from 3 runs" in output
    assert re.search(r"expected \$\d", output)


def test_a_missing_history_file_is_no_history(tmp_path: Path, monkeypatch) -> None:
    output = _preview(tmp_path, monkeypatch, with_image=False)
    assert "history_n 0" in output


def test_described_items_are_not_estimated(tmp_path: Path, monkeypatch) -> None:
    run_vision(
        _items()[1:], tmp_path / "obs", load_image_fn=lambda i: i,
        examine_fn=lambda _i: {"description": "x"},
    )
    output = _preview(tmp_path, monkeypatch, with_image=False)
    assert output.startswith("exit 0\n")
    assert "estimate" not in output
