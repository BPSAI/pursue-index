"""Vision observation stage (pipeline stage 6).

Generates machine-written image-observation sidecars for the three kinds of
content no OCR engine can turn into searchable text:

* **IMG-card assets** — cards whose ``asset_type == "IMG"`` (a photograph or
  illustration, not a document).
* **Image-only PDF pages** — pages with zero base OCR under the operated
  ``llm-dots`` engine (the same predicate the embed path uses in
  ``embed.store._read_card_pages``).
* **Videos with no text** — a fixed set of keyframes per clip
  (``video_frames.KEYFRAME_FRACTIONS``), joined into one text per clip.

The sidecars share the frozen May/July image-observations schema so the
existing loader (``embed.image_observations``) reads fresh output unchanged and
feeds it into both the static search payload and the embed vectors.

Spend is off by default: the default ``pursue vision run`` is a
verify-before-spend preflight (eligible-vs-produced coverage, no API calls).
Live work is reached only by naming it — ``--live-smoke <card_id>`` (one
card), ``--run`` (operator-attended bulk pass), or ``--live --budget-usd X``
(unattended bulk pass bounded by a dollar cap) — and CI never invokes any of
them; the CLI itself refuses ``--live`` when ``CI`` is set. Videos are
described only by ``--live``.
"""

from __future__ import annotations

from pursue_index.vision.client import VISION_MODEL

__all__ = ["VISION_MODEL"]
