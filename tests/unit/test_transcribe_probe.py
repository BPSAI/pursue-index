"""Audio channel probe — ffprobe, fully injectable so tests never shell out.

``multichannel=True`` is only requested from AssemblyAI when the source file
is true stereo (>=2 channels carrying different signals); mono and dual-mono
tapes (two channels, one signal) get diarization instead of a channel split.
The decision is relative (difference level vs sum level) and fails toward mono.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from pursue_index.transcribe.probe import (
    DUAL_MONO_RELATIVE_DB,
    is_stereo,
    probe_channel_count,
)


def _fake_run(returncode: int, stdout: str = "", stderr: str = ""):
    def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)

    return run


def test_probe_channel_count_parses_stereo() -> None:
    run = _fake_run(0, stdout='{"streams": [{"channels": 2}]}')
    assert probe_channel_count(Path("/tmp/a.mp4"), run=run) == 2


def test_probe_channel_count_parses_mono() -> None:
    run = _fake_run(0, stdout='{"streams": [{"channels": 1}]}')
    assert probe_channel_count(Path("/tmp/a.mp4"), run=run) == 1


def test_probe_channel_count_none_on_ffprobe_failure() -> None:
    run = _fake_run(1, stderr="no such file")
    assert probe_channel_count(Path("/tmp/missing.mp4"), run=run) is None


def test_probe_channel_count_none_on_malformed_json() -> None:
    run = _fake_run(0, stdout="not json")
    assert probe_channel_count(Path("/tmp/a.mp4"), run=run) is None


def test_probe_channel_count_none_on_no_audio_stream() -> None:
    run = _fake_run(0, stdout='{"streams": []}')
    assert probe_channel_count(Path("/tmp/a.mp4"), run=run) is None


def _astats_stderr(rms_db: str) -> str:
    """ffmpeg's ``astats`` log summary for a single mixed-down mono channel."""
    return (
        "[Parsed_astats_1 @ 0x1] Channel: 1\n"
        f"[Parsed_astats_1 @ 0x1] RMS level dB: {rms_db}\n"
        "[Parsed_astats_1 @ 0x1] Overall\n"
        "[Parsed_astats_1 @ 0x1] RMS difference: 1.0\n"
        f"[Parsed_astats_1 @ 0x1] RMS level dB: {rms_db}\n"
        "[Parsed_astats_1 @ 0x1] Peak level dB: -3.0\n"
    )


def _is_diff_cmd(cmd: list[str]) -> bool:
    return "c0-c1" in " ".join(cmd)


def _probe_and_ffmpeg_run(
    channels: int,
    *,
    diff_rms_db: str = "-inf",
    sum_rms_db: str = "-20",
    ffmpeg_returncode: int = 0,
    ffmpeg_stderr: str | None = None,
    calls: list[list[str]] | None = None,
):
    """Route ffprobe (channel count) and ffmpeg (difference / sum RMS) to canned output."""

    def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        if calls is not None:
            calls.append(cmd)
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(
                cmd, 0, stdout=f'{{"streams": [{{"channels": {channels}}}]}}', stderr=""
            )
        stderr = ffmpeg_stderr
        if stderr is None:
            stderr = _astats_stderr(diff_rms_db if _is_diff_cmd(cmd) else sum_rms_db)
        return subprocess.CompletedProcess(cmd, ffmpeg_returncode, stdout="", stderr=stderr)

    return run


def _diff_at(delta_vs_sum: float, sum_db: float = -20.0) -> str:
    """Difference level (dB string) sitting ``delta_vs_sum`` dB from the sum level."""
    return str(round(sum_db + delta_vs_sum, 2))


def test_is_stereo_true_for_genuinely_different_channels() -> None:
    run = _probe_and_ffmpeg_run(2, diff_rms_db=_diff_at(-0.2))
    assert is_stereo(Path("/tmp/a.mp4"), run=run) is True


def test_is_stereo_false_for_mono() -> None:
    calls: list[list[str]] = []
    run = _probe_and_ffmpeg_run(1, calls=calls)
    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False
    # A single channel is never worth decoding for a difference check.
    assert [c[0] for c in calls] == ["ffprobe"]


def test_is_stereo_false_for_dual_mono_silent_difference() -> None:
    """Two channels carrying the same signal: L-R is digital silence (-inf dB)."""
    run = _probe_and_ffmpeg_run(2, diff_rms_db="-inf")
    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False


def test_is_stereo_false_for_near_identical_channels_below_absolute_floor() -> None:
    run = _probe_and_ffmpeg_run(2, diff_rms_db="-90.3", sum_rms_db="-80")
    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False


def test_is_stereo_false_for_near_dual_mono_two_microphones() -> None:
    for delta in (-17.7, -8.1):
        run = _probe_and_ffmpeg_run(2, diff_rms_db=_diff_at(delta))
        assert is_stereo(Path("/tmp/a.mp4"), run=run) is False, delta


def test_is_stereo_relative_boundary_is_inclusive() -> None:
    at = _probe_and_ffmpeg_run(2, diff_rms_db=_diff_at(DUAL_MONO_RELATIVE_DB))
    assert is_stereo(Path("/tmp/a.mp4"), run=at) is False
    above = _probe_and_ffmpeg_run(2, diff_rms_db=_diff_at(DUAL_MONO_RELATIVE_DB + 0.1))
    assert is_stereo(Path("/tmp/a.mp4"), run=above) is True


def test_is_stereo_measures_difference_and_sum_with_ffmpeg_astats() -> None:
    calls: list[list[str]] = []
    run = _probe_and_ffmpeg_run(2, diff_rms_db="-20", calls=calls)
    is_stereo(Path("/tmp/a.mp4"), run=run)
    joined = [" ".join(c) for c in calls if c[0] == "ffmpeg"]
    assert any("pan=mono|c0=c0-c1" in j and "astats" in j for j in joined)
    assert any("0.5*c0+0.5*c1" in j and "astats" in j for j in joined)
    assert all("/tmp/a.mp4" in c for c in calls if c[0] == "ffmpeg")


def test_is_stereo_mono_when_ffmpeg_fails() -> None:
    run = _probe_and_ffmpeg_run(2, ffmpeg_returncode=1, ffmpeg_stderr="Invalid data")
    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False


def test_is_stereo_mono_when_ffmpeg_output_has_no_rms_line() -> None:
    run = _probe_and_ffmpeg_run(2, ffmpeg_stderr="nothing useful here\n")
    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False


def test_is_stereo_mono_when_sum_check_fails() -> None:
    def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(
                cmd, 0, stdout='{"streams": [{"channels": 2}]}', stderr=""
            )
        if _is_diff_cmd(cmd):
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=_astats_stderr("-20"))
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="boom")

    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False


def test_is_stereo_mono_when_ffmpeg_times_out() -> None:
    def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "ffprobe":
            return subprocess.CompletedProcess(
                cmd, 0, stdout='{"streams": [{"channels": 2}]}', stderr=""
            )
        raise subprocess.TimeoutExpired(cmd, 1)

    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False


def test_is_stereo_false_when_probe_fails_unknown_treated_as_mono() -> None:
    run = _fake_run(1, stderr="boom")
    assert is_stereo(Path("/tmp/a.mp4"), run=run) is False
