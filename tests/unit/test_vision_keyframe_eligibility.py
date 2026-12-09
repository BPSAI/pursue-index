"""A VID card with no text of its own gets a fixed set of keyframe items.

Fixture registries in temp dirs only; no video is opened to plan.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pursue_index.config import settings
from pursue_index.scrape.types import CardMetadata, Manifest
from pursue_index.vision import img_source
from pursue_index.vision.eligibility import select_eligible
from pursue_index.vision.video_frames import KEYFRAME_FRACTIONS, POSTER_FRACTION

SHA_A, SHA_B = "a" * 64, "b" * 64


def _card(card_id: str, asset_type: str = "VID", dvids: str | None = "100") -> CardMetadata:
    has_url = asset_type in ("IMG", "PDF")
    return CardMetadata(
        card_id=card_id, title=f"{asset_type} {card_id}", asset_type=asset_type, agency="DOW",
        asset_url=f"https://www.war.gov/{card_id}.pdf" if has_url else None,
        asset_filename=f"{card_id}.pdf" if has_url else None, dvids_video_id=dvids,
    )


def _manifest(*cards: CardMetadata) -> Manifest:
    return Manifest(
        source_url="https://www.war.gov/uap-csv.csv",
        fetched_at=datetime.now(UTC), csv_sha256="0" * 64, cards=list(cards),
    )


def _row(card_id: str, sha: str, dvids: str = "100", ext: str = "mp4") -> dict:
    return {
        "card_id": card_id, "byte_sha256": sha, "archive_key": f"archive/{sha}.{ext}",
        "current_key": f"{card_id}.{ext}", "dvids_video_id": dvids,
    }


@pytest.fixture
def registry(tmp_path: Path, monkeypatch):
    path = tmp_path / "registry.jsonl"
    monkeypatch.setattr(settings, "data_root", tmp_path / "data")
    monkeypatch.setattr(img_source, "default_registry_path", lambda: path)

    def write(*rows: dict) -> None:
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))

    write()
    return write


def _ocr(ocr_dir: Path, card_id: str, *texts: str) -> None:
    (ocr_dir / card_id).mkdir(parents=True)
    (ocr_dir / card_id / "pages.jsonl").write_text(
        "".join(json.dumps({"page": n, "text": t}) + "\n" for n, t in enumerate(texts, 1))
    )


def test_the_frame_rule_is_at_most_four_evenly_spaced_from_the_poster_frame() -> None:
    assert KEYFRAME_FRACTIONS == (0.10, 0.35, 0.60, 0.85)
    assert KEYFRAME_FRACTIONS[0] == POSTER_FRACTION


def test_a_video_without_text_gets_one_item_per_keyframe(registry, tmp_path: Path) -> None:
    registry(_row("v1", SHA_A))
    items = select_eligible(_manifest(_card("v1")), None, tmp_path / "ocr")
    assert [(i.kind, i.page, i.frame_fraction, i.row_key) for i in items] == [
        ("video_keyframe", n, f, "") for n, f in enumerate(KEYFRAME_FRACTIONS, 1)
    ]
    clip = settings.r2_mirror_dir / "archive" / f"{SHA_A}.mp4"
    assert {(i.image_path, i.expected_sha256) for i in items} == {(clip, SHA_A)}


def test_the_newest_registered_clip_is_used(registry, tmp_path: Path) -> None:
    registry(_row("v1", SHA_A), _row("v1", SHA_B), _row("v1", "c" * 64, ext="jpg"))
    items = select_eligible(_manifest(_card("v1")), None, tmp_path / "ocr")
    assert {i.expected_sha256 for i in items} == {SHA_B}


def test_a_video_with_transcript_text_is_not_eligible(registry, tmp_path: Path) -> None:
    registry(_row("v1", SHA_A), _row("v2", SHA_B))
    _ocr(tmp_path / "ocr", "v1", "", "spoken words")
    _ocr(tmp_path / "ocr", "v2", "  ")
    items = select_eligible(_manifest(_card("v1"), _card("v2")), None, tmp_path / "ocr")
    assert {i.card_id for i in items} == {"v2"}


def test_a_video_paired_with_a_document_changes_nothing(registry, tmp_path: Path) -> None:
    """The document carries the card's text, and its row keys must not move."""
    registry(_row("mix", SHA_A))
    _ocr(tmp_path / "ocr", "mix", "text", "")
    manifest = _manifest(_card("mix", "PDF"), _card("mix", "VID"))
    items = select_eligible(manifest, None, tmp_path / "ocr")
    assert [(i.kind, i.page, i.row_key) for i in items] == [("image_only_page", 2, "")]


def test_each_video_row_of_a_shared_card_id_gets_its_own_clip(registry, tmp_path: Path) -> None:
    registry(_row("v1", SHA_A, "100"), _row("v1", SHA_B, "200"))
    manifest = _manifest(_card("v1", dvids="100"), _card("v1", dvids="200"))
    items = select_eligible(manifest, None, tmp_path / "ocr")
    assert len({i.coverage_key for i in items}) == 2 * len(KEYFRAME_FRACTIONS)
    assert [i.expected_sha256 for i in items] == [SHA_A] * 4 + [SHA_B] * 4


def test_one_row_never_borrows_another_rows_clip(registry, tmp_path: Path) -> None:
    registry(_row("v1", SHA_A, "100"))
    manifest = _manifest(_card("v1", dvids="100"), _card("v1", dvids="200"))
    items = select_eligible(manifest, None, tmp_path / "ocr")
    assert [i.image_path is None for i in items] == [False] * 4 + [True] * 4


@pytest.mark.parametrize("row", [
    None,
    {**_row("v1", SHA_A), "archive_key": "../../etc/passwd"},
    {**_row("v1", SHA_A), "archive_key": f"archive/{SHA_B}.mp4"},
])
def test_a_video_without_usable_bytes_stays_outstanding(registry, tmp_path: Path, row) -> None:
    if row:
        registry(row)
    items = select_eligible(_manifest(_card("v1")), None, tmp_path / "ocr")
    assert [i.image_path for i in items] == [None] * 4


def test_the_worklist_scopes_videos(registry, tmp_path: Path) -> None:
    registry(_row("v1", SHA_A), _row("v2", SHA_B))
    items = select_eligible(_manifest(_card("v1"), _card("v2")), {"v2"}, tmp_path / "ocr")
    assert {i.card_id for i in items} == {"v2"}
