"""Extracting one frame of a clip, and loading it for the vision stage.

``subprocess`` is faked so the suite needs neither ffmpeg nor a real clip.
"""

from __future__ import annotations

import hashlib
import importlib.util
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from pursue_index.vision import render, video_frames
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem

CLIP = b"fixture clip bytes"
REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def ffmpeg(monkeypatch) -> list[list[str]]:
    """Fake ffprobe (a 100 s clip) and ffmpeg (writes a 1920x1080 frame)."""
    calls: list[list[str]] = []

    def run(cmd: list[str], **_kw) -> int:
        calls.append(cmd)
        Image.new("RGB", (1920, 1080), "gray").save(cmd[-1])
        return 0

    monkeypatch.setattr(subprocess, "check_output", lambda *_a, **_kw: "100.0\n")
    monkeypatch.setattr(subprocess, "check_call", run)
    return calls


def _item(tmp_path: Path, sha: str | None = None) -> EligibleItem:
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(CLIP)
    return EligibleItem(
        card_id="v1", page=2, kind=VIDEO_KEYFRAME, image_path=clip, title="t",
        expected_sha256=sha or hashlib.sha256(CLIP).hexdigest(), frame_fraction=0.35,
    )


@pytest.mark.parametrize(("duration", "fraction", "expected"), [
    (100.0, 0.35, 35.0),
    (2.0, 0.10, 0.5),  # past the fade-in
    (0.4, 0.10, 0.2),  # a clip too short for that uses its middle
    (0.4, 0.85, 0.34),  # and never its last frame's end, where no frame is left
])
def test_seek_stays_inside_the_clip(duration: float, fraction: float, expected: float) -> None:
    assert video_frames.seek_seconds(duration, fraction) == pytest.approx(expected)


def test_a_keyframe_loads_at_full_resolution_from_its_position(tmp_path: Path, ffmpeg) -> None:
    img = render.load_image_for(_item(tmp_path))
    assert (img.size, img.mode) == ((1920, 1080), "RGB")
    (cmd,) = ffmpeg
    assert cmd[cmd.index("-ss") + 1] == "35.000"
    assert "-vf" not in cmd


def test_a_clip_that_is_not_the_registered_bytes_is_refused(tmp_path: Path, ffmpeg) -> None:
    with pytest.raises(ValueError, match="sha256"):
        render.load_image_for(_item(tmp_path, sha="0" * 64))
    assert ffmpeg == []


def test_an_unreadable_clip_raises(tmp_path: Path, ffmpeg, monkeypatch) -> None:
    monkeypatch.setattr(subprocess, "check_output", lambda *_a, **_kw: "N/A\n")
    with pytest.raises(ValueError, match="duration"):
        render.load_image_for(_item(tmp_path))


def test_the_poster_builder_extracts_through_the_same_function(tmp_path: Path, ffmpeg) -> None:
    spec = importlib.util.spec_from_file_location(
        "build_video_posters", REPO_ROOT / "scripts" / "build_video_posters.py"
    )
    posters = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(posters)
    assert posters.extract_frame is video_frames.extract_frame
    out = tmp_path / "posters" / "v1.jpg"
    assert posters.extract_poster(tmp_path / "clip.mp4", out)
    assert ffmpeg == [[
        "ffmpeg", "-y", "-loglevel", "error", "-ss", "10.000", "-i", str(tmp_path / "clip.mp4"),
        "-vframes", "1", "-q:v", "4", "-vf", "scale=640:-1", str(out),
    ]]
