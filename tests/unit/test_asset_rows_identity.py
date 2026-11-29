"""An asset is compared only with its own earlier rows.

The fixtures are the registry rows of two real multi-video cards: one PDF plus
several DVIDS videos, each video at its own URL with its own filename and sha.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _r2_drift_scan as scan  # noqa: E402

from pursue_index.asset_rows import rows_of_asset, type_change  # noqa: E402

SINCE = datetime(1970, 1, 1, tzinfo=UTC)
PDF_URL = "https://www.war.gov/medialink/ufo/release_1/dow-uap-d23-mission-report.pdf"
PDF_SHA = "ea1cd5296143f378db533066b524c32c1ecfbfd43d74ec6be7d832c20fa271bb"


def _video(card: str, vid: str, dod: str, sha: str, when: str, name: str | None = None) -> dict:
    return {
        "card_id": card, "asset_url": f"https://www.dvidshub.net/video/{vid}",
        "asset_filename": name or dod, "byte_sha256": sha, "fetched_at": when,
        "source": "dvids", "dvids_video_id": vid, "dod_asset_filename": name or dod,
    }


def _pdf(card: str, when: str, url: str = PDF_URL, sha: str = PDF_SHA) -> dict:
    return {"card_id": card, "asset_url": url, "asset_filename": url.rsplit("/", 1)[1],
            "byte_sha256": sha, "fetched_at": when}


D8 = "d8e5687dc870892d"
V63 = "46fdeec860cdaa6b27b6fcc51d0b7e045347d494832cdc65f2038e702eaa58aa"
V67 = "3c510fe34677a0784c656105b9653ce3039d83de46f929f1ee6d6fb820ce3b8c"
CARD_TWO_VIDEOS = [
    _pdf(D8, "2026-05-12T02:20:01+00:00"),
    _video(D8, "1006063", "DOD_111688816.mp4", V63, "2026-05-11T17:45:46+00:00"),
    _video(D8, "1006067", "DOD_111688825.mp4", V67, "2026-05-11T17:45:52+00:00"),
    _video(D8, "1006067", "DOD_111688825.mp4", V67, "2026-07-11T17:16:16+00:00", "1006067.mp4"),
]

EA = "ea029a05470b8f4e"
CARD_THREE_VIDEOS = [
    _pdf(EA, "2026-05-12T02:20:12+00:00", sha="f" * 64),
    _video(EA, "1006076", "DOD_111688970.mp4", "38" * 32, "2026-05-11T17:45:56+00:00"),
    _video(EA, "1006078", "DOD_111688997.mp4", "74" * 32, "2026-05-11T17:45:56+00:00"),
    _video(EA, "1006079", "DOD_111689005.mp4", "5b" * 32, "2026-05-11T17:45:56+00:00"),
    _video(EA, "1006079", "DOD_111689005.mp4", "5b" * 32, "2026-07-11T17:16:18+00:00", "1006079.mp4"),
]


def _drift(card: str, rows: list[dict]) -> list[tuple[str, str, str]]:
    return scan.drift_and_coverage({card: rows}, SINCE, None, sweep=True)[0]


def test_two_video_card_has_no_false_drift() -> None:
    assert _drift(D8, CARD_TWO_VIDEOS) == []


def test_three_video_card_has_no_false_drift() -> None:
    assert _drift(EA, CARD_THREE_VIDEOS) == []


def test_every_distinct_video_is_net_new() -> None:
    rows = CARD_THREE_VIDEOS
    for i in (1, 2, 3):
        r = rows[i]
        assert rows_of_asset(rows[:i], r["asset_url"], r["asset_filename"]) == []
    # the first video of the other card is net-new against the PDF, not a type change
    r = CARD_TWO_VIDEOS[2]
    assert type_change(CARD_TWO_VIDEOS[:2], r["asset_url"], r["asset_filename"]) is None


def test_refetch_of_same_video_at_new_url_and_filename_is_not_drift() -> None:
    first = CARD_TWO_VIDEOS[2]
    again = dict(first, asset_url="https://www.dvidshub.net/video/1006067?x=1",
                 asset_filename="1006067.mp4", fetched_at="2026-08-01T00:00:00+00:00")
    assert _drift(D8, [*CARD_TWO_VIDEOS[:3], again]) == []


def test_moved_url_with_changed_bytes_is_still_drift() -> None:
    old = _pdf("c1", "2026-05-01T00:00:00+00:00", url="https://www.war.gov/a/doc.pdf", sha="a" * 64)
    moved = _pdf("c1", "2026-06-01T00:00:00+00:00", url="https://www.war.gov/b/doc.pdf", sha="b" * 64)
    assert _drift("c1", [old, moved]) == [("c1", "a" * 64, "b" * 64)]


def test_moved_url_without_a_filename_falls_back_to_the_single_prior_asset() -> None:
    old = _pdf("c1", "2026-05-01T00:00:00+00:00", url="https://www.war.gov/a/doc.pdf", sha="a" * 64)
    assert rows_of_asset([old], "https://www.war.gov/b/other.pdf", None) == [old]


def test_same_url_byte_change_is_still_drift() -> None:
    a = _pdf("c1", "2026-05-01T00:00:00+00:00", sha="a" * 64)
    b = _pdf("c1", "2026-06-01T00:00:00+00:00", sha="b" * 64)
    assert _drift("c1", [a, b]) == [("c1", "a" * 64, "b" * 64)]


def test_different_stable_ids_are_never_compared() -> None:
    one = _video("c2", "111", "clip.mp4", "a" * 64, "2026-05-01T00:00:00+00:00")
    two = _video("c2", "222", "clip.mp4", "b" * 64, "2026-05-02T00:00:00+00:00")
    assert _drift("c2", [one, two]) == []


def test_same_id_at_a_new_url_is_compared() -> None:
    one = _video("c2", "111", "clip.mp4", "a" * 64, "2026-05-01T00:00:00+00:00")
    two = dict(_video("c2", "111", "other.mp4", "b" * 64, "2026-05-02T00:00:00+00:00"),
               asset_url="https://mirror.example/111.mp4")
    assert _drift("c2", [one, two]) == [("c2", "a" * 64, "b" * 64)]


def test_shared_filename_across_urls_without_ids_is_ambiguous_not_drift() -> None:
    """Two earlier assets at different URLs share a filename and carry no stable id; a new
    asset with that filename at a third URL cannot be tied to either, so it is net-new.

    (The second row, ``b``, has exactly one earlier same-filename asset, so by the rule it is
    that asset's moved URL; with no stable id that case is indistinguishable from a move.)"""
    card = "0000aaaa0000bbbb"
    rows = [
        _pdf(card, "2026-05-12T00:00:00+00:00", url="https://www.war.gov/a/report.pdf", sha="a" * 64),
        _pdf(card, "2026-05-12T00:00:01+00:00", url="https://www.war.gov/b/report.pdf", sha="b" * 64),
    ]
    assert rows_of_asset(rows, "https://www.war.gov/c/report.pdf", "report.pdf") == []
    new = _pdf(card, "2026-05-13T00:00:00+00:00", url="https://www.war.gov/c/report.pdf", sha="c" * 64)
    drift, _covered, _skipped = scan.drift_and_coverage({card: [*rows, new]}, SINCE, None, sweep=True)
    assert [d for d in drift if d[2] == "c" * 64] == []


def test_shared_filename_at_one_prior_url_is_still_a_moved_url() -> None:
    """A single earlier asset with the same filename at another URL is the same document moved."""
    card = "0000aaaa0000cccc"
    old = _pdf(card, "2026-05-12T00:00:00+00:00", url="https://www.war.gov/a/report.pdf", sha="a" * 64)
    assert rows_of_asset([old], "https://www.war.gov/c/report.pdf", "report.pdf") == [old]
