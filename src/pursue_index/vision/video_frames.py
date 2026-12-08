"""Which frames of a clip are used, and how one is extracted with ffmpeg.

Shared by the poster builder (``scripts/build_video_posters.py``) and the
vision stage, so a card's first keyframe is the moment its poster shows.

The keyframe rule: every clip gets the same four positions, evenly spaced a
quarter of the clip apart, starting at the poster's 10% point. Positions are
fractions of the duration rather than timestamps, so the frames to examine are
known without opening the clip and are the same on every run.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

#: Skips a fade-in or color bar without landing outside a short clip.
POSTER_FRACTION = 0.10
KEYFRAME_FRACTIONS: tuple[float, ...] = (POSTER_FRACTION, 0.35, 0.60, 0.85)

_MIN_SEEK_SECONDS = 0.5


def video_duration_seconds(path: Path) -> float | None:
    """Best-effort ffprobe duration. Returns None on failure."""
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            text=True, timeout=30,
        )
        return float(out.strip())
    except Exception:
        return None


def seek_seconds(duration: float, fraction: float) -> float:
    """Where ``fraction`` of the clip is, but not before its first half second.

    A clip shorter than a second starts from its middle instead, so the seek
    always lands before the last frame.
    """
    return max(min(_MIN_SEEK_SECONDS, duration / 2), duration * fraction)


def extract_frame(
    video: Path, out: Path, fraction: float, encode_args: tuple[str, ...] = ()
) -> None:
    """Write the single frame at ``fraction`` of ``video`` to ``out``.

    ``out``'s extension picks the format; ``encode_args`` are ffmpeg output
    options (scale, quality). Raises when the clip has no readable duration,
    ffmpeg fails, or no frame was written.
    """
    duration = video_duration_seconds(video)
    if duration is None or duration <= 0:
        raise ValueError(f"no readable duration: {video.name}")
    # -ss before -i seeks on the input, so a long clip is not decoded from 0.
    subprocess.check_call(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{seek_seconds(duration, fraction):.3f}",
         "-i", str(video), "-vframes", "1", *encode_args, str(out)],
        timeout=60,
    )
    if not (out.exists() and out.stat().st_size > 0):
        raise ValueError(f"no frame at {fraction:.0%} of {video.name}")
