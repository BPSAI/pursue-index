"""Page-image helpers for the LLM OCR engine: the cache hash and the encoding
sent to the Anthropic vision API."""

from __future__ import annotations

import base64
import hashlib
import io

from PIL import Image

# Anthropic vision API rejects images > 5 MB base64-encoded. Cap the longest
# edge so high-DPI rasters get downscaled before the encode step.
MAX_IMAGE_EDGE_PX = 1568


def image_hash(img: Image.Image) -> str:
    """Stable content hash for an image (RGB pixel bytes + size)."""
    buf = io.BytesIO()
    rgb = img if img.mode == "RGB" else img.convert("RGB")
    rgb.save(buf, format="PNG", optimize=False, compress_level=0)
    return hashlib.sha256(buf.getvalue()).hexdigest()


def resize_for_vision(img: Image.Image) -> Image.Image:
    """Cap the longest edge at ``MAX_IMAGE_EDGE_PX`` for the Anthropic API.

    300 DPI rasters of letter-sized pages routinely exceed the 5 MB base64
    limit; Anthropic's docs recommend ~1568px on the longest edge anyway.
    """
    longest = max(img.width, img.height)
    if longest <= MAX_IMAGE_EDGE_PX:
        return img
    scale = MAX_IMAGE_EDGE_PX / longest
    new_size = (int(img.width * scale), int(img.height * scale))
    return img.resize(new_size, Image.Resampling.LANCZOS)


def image_to_b64(img: Image.Image) -> str:
    """Encode an image as base64 PNG for the Anthropic vision API."""
    buf = io.BytesIO()
    rgb = img if img.mode == "RGB" else img.convert("RGB")
    resized = resize_for_vision(rgb)
    resized.save(buf, format="PNG")
    return base64.standard_b64encode(buf.getvalue()).decode("ascii")
