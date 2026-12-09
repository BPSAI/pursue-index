"""Image loading/rendering for the vision stage.

IMG cards load the downloaded asset directly. Image-only PDF pages rasterize a
single page at 150 DPI — matching the frozen July artifact's ``pdftoppm -r 150``
provenance note (and comfortably under the vision API's size cap, which the
client downscales to anyway).
"""

from __future__ import annotations

import hashlib
import io
import tempfile
from pathlib import Path

from pdf2image import convert_from_path
from PIL import Image

from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.img_source import cached_file_sha256
from pursue_index.vision.video_frames import extract_frame

_RENDER_DPI = 150


def _load_keyframe(item: EligibleItem, clip: Path) -> Image.Image:
    """The item's frame, after checking the clip is the registered bytes.

    The clip is hashed once per run, not once per frame (the hash is cached
    until the file's size or mtime changes).
    """
    if item.frame_fraction is None:
        raise ValueError(f"{item.card_id}: keyframe item has no frame position")
    actual = cached_file_sha256(clip)
    if actual != item.expected_sha256:
        raise ValueError(
            f"{item.card_id}: {clip} sha256 {actual} != registered {item.expected_sha256}"
        )
    with tempfile.TemporaryDirectory() as tmp:
        frame = Path(tmp) / "frame.png"
        extract_frame(clip, frame, item.frame_fraction)
        with Image.open(frame) as img:
            return img.convert("RGB")


def load_image_for(item: EligibleItem, dpi: int = _RENDER_DPI) -> Image.Image:
    """Load the image for one eligible item.

    ``img_card`` opens the downloaded asset; ``image_only_page`` rasterizes just
    that one page of the source PDF at ``dpi``. Raises if ``image_path`` is
    missing — callers select only items whose asset exists. ``video_keyframe``
    extracts one full-resolution frame of the archived clip.
    """
    if item.image_path is None:
        raise ValueError(f"eligible item has no image_path: {item.card_id}")
    if item.kind == VIDEO_KEYFRAME:
        return _load_keyframe(item, item.image_path)
    if item.kind == "img_card":
        if item.expected_sha256 is None:
            return Image.open(item.image_path).convert("RGB")
        # Hash the bytes actually decoded, not the file as it was at planning.
        data = item.image_path.read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        if actual != item.expected_sha256:
            raise ValueError(
                f"{item.card_id}: {item.image_path} sha256 {actual} != "
                f"verified {item.expected_sha256}; the file changed after planning"
            )
        return Image.open(io.BytesIO(data)).convert("RGB")
    pages = convert_from_path(
        str(item.image_path), dpi=dpi, first_page=item.page, last_page=item.page
    )
    if not pages:
        raise ValueError(
            f"no page {item.page} rendered from {item.image_path}"
        )
    return pages[0].convert("RGB")
