"""The per-clip text of a video sidecar, built from its keyframe pages.

A video sidecar's ``pages`` hold one full examination per keyframe. Its
``clips`` hold one text per clip, which is what search and embed read: a clip
is one thing to find, and its frames repeat each other, so a description or an
on-screen overlay seen on several frames is stated once. No model call is made
here; the text is only the frames' own words.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable
from typing import Any

from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.video_frames import KEYFRAME_FRACTIONS

# The ``kind`` of a video's sidecar. An image or document sidecar has none.
VIDEO_SIDECAR = "video-keyframes"


def keyframe_fields(item: EligibleItem) -> dict[str, Any]:
    """What a keyframe page records about its frame; empty for any other item."""
    if item.kind != VIDEO_KEYFRAME:
        return {}
    return {
        "kind": VIDEO_KEYFRAME,
        "frame_fraction": item.frame_fraction,
        "source_sha256": item.expected_sha256,
    }


def describes_clip(page: dict[str, Any], sha256: str | None) -> bool:
    """True when ``page`` records that its frame came from the clip ``sha256``.

    A page with no recorded sha256 never does: nothing shows which clip it saw.
    """
    return bool(sha256) and page.get("source_sha256") == sha256


def is_superseded_by(page: dict[str, Any], item: EligibleItem) -> bool:
    """True when ``page`` describes an earlier version of keyframe ``item``'s clip."""
    return (
        item.kind == VIDEO_KEYFRAME
        and str(page.get("row_key", "") or "") == item.row_key
        and page.get("source_sha256") != item.expected_sha256
    )


def _frame_text(page: dict[str, Any]) -> str:
    """The frame's description, or its observation claims when it has none."""
    description = str(page.get("description", "") or "").strip()
    if description:
        return description
    return "; ".join(str(o["claim"]) for o in page.get("observations") or [])


def _distinct(values: Iterable[str]) -> list[str]:
    return [v for v in OrderedDict.fromkeys(v.strip() for v in values) if v]


def clip_text(pages: list[dict[str, Any]]) -> str:
    """One searchable text for the keyframe ``pages`` of a single clip."""
    pages = sorted(pages, key=lambda p: int(p["page"]))
    parts = [
        f"Video clip described from {len(pages)} of {len(KEYFRAME_FRACTIONS)} sampled frames."
    ]
    said: set[str] = set()
    for page in pages:
        text = _frame_text(page)
        if text and text not in said:
            said.add(text)
            parts.append(f"{page['frame_fraction']:.0%} into the clip: {text}")
    visible = _distinct(
        line for page in pages for line in str(page.get("visible_text") or "").splitlines()
    )
    if visible:
        parts.append("Visible text:\n" + "\n".join(visible))
    return "\n\n".join(parts)


def with_clips(sidecar: dict[str, Any]) -> dict[str, Any]:
    """``sidecar`` with ``clips`` rebuilt from its keyframe pages.

    Clips are numbered in the order their rows first appear in ``pages``.
    Pages are appended, or take the place of the same row's older ones, so a
    clip keeps its number when a later run completes or replaces it. The sidecar
    is marked as a video's and as unreviewed, since its text has just changed.
    One without keyframe pages is returned unchanged.
    """
    by_row: OrderedDict[str, list[dict[str, Any]]] = OrderedDict()
    for page in sidecar.get("pages", []):
        if page.get("kind") == VIDEO_KEYFRAME:
            by_row.setdefault(str(page.get("row_key", "") or ""), []).append(page)
    if not by_row:
        return sidecar
    clips = [
        {"clip": number, "row_key": row_key, "text": clip_text(pages)}
        for number, (row_key, pages) in enumerate(by_row.items(), start=1)
    ]
    return {**sidecar, "kind": VIDEO_SIDECAR, "reviewed": False, "clips": clips}
