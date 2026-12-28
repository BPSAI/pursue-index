"""AssemblyAI spend is metered by audio duration and stopped at a cap.

``pursue transcribe run --live-smoke`` needs ``--budget-usd``. Each file's cost
is its duration at the pinned per-hour rate, once per channel when sent as
``multichannel``. A file whose cost would pass the cap is not sent, and a file
whose transcription failed counts at its full duration: it may have been billed.
No AssemblyAI call is made: the client, probe and duration seams are faked.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.scrape.types import CardMetadata, Manifest
from pursue_index.transcribe import spend
from pursue_index.transcribe.eligibility import EligibleItem
from pursue_index.transcribe.result import TranscriptResult
from pursue_index.transcribe.run import run_transcribe

HALF_HOUR_S = 1_800.0
HALF_HOUR_USD = spend.USD_PER_AUDIO_HOUR / 2


def _result(multichannel: bool, duration_s: float | None = HALF_HOUR_S) -> TranscriptResult:
    return TranscriptResult(
        utterances=[{"speaker": "A", "text": "words spoken", "start": 0, "end": 100}],
        audio_duration_s=duration_s, speakers=["A"], multichannel=multichannel, raw={},
    )


class _Aai:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[str] = []
        self.fail = fail

    def __call__(self, path: Path, *, multichannel: bool) -> TranscriptResult:
        self.sent.append(path.stem)
        if self.fail:
            raise TimeoutError("upload timed out")
        return _result(multichannel)


def _items(tmp_path: Path, n: int) -> tuple[list[EligibleItem], Path]:
    audio = tmp_path / "audio"
    audio.mkdir()
    for i in range(n):
        (audio / f"aud{i}.mp4").write_bytes(b"audio")
    items = [EligibleItem(card_id=f"aud{i}", title="T", dvids_video_id=None) for i in range(n)]
    return items, audio


def _run(tmp_path: Path, n: int, aai: _Aai, cap: float, **kw: Any) -> Any:
    items, audio = _items(tmp_path, n)
    options: dict[str, Any] = {"probe_fn": lambda _p: False, "duration_fn": lambda _p: HALF_HOUR_S}
    options.update(kw)
    return run_transcribe(
        items, audio, tmp_path / "out", transcribe_fn=aai,
        budget=spend.budget_for(cap), **options,
    )


def test_a_file_that_would_pass_the_cap_is_not_sent(tmp_path: Path) -> None:
    aai = _Aai()
    report = _run(tmp_path, 3, aai, cap=2.5 * HALF_HOUR_USD)
    assert aai.sent == ["aud0", "aud1"]
    assert report.spent_usd == pytest.approx(2 * HALF_HOUR_USD)
    assert report.stopped is not None and "aud2" in report.stopped
    assert ("aud2", "") in report.missing


def test_a_failed_file_counts_at_its_full_duration(tmp_path: Path) -> None:
    report = _run(tmp_path, 1, _Aai(fail=True), cap=10.0)
    assert report.spent_usd == pytest.approx(HALF_HOUR_USD)
    assert len(report.failed) == 1


def test_a_multichannel_file_counts_once_per_channel(tmp_path: Path) -> None:
    report = _run(tmp_path, 1, _Aai(), cap=10.0, probe_fn=lambda _p: True)
    assert report.spent_usd == pytest.approx(2 * HALF_HOUR_USD)


def test_a_file_of_unknown_duration_is_not_sent(tmp_path: Path) -> None:
    aai = _Aai()
    report = _run(tmp_path, 1, aai, cap=10.0, duration_fn=lambda _p: None)
    assert aai.sent == []
    assert report.spent_usd == 0.0
    assert "duration" in report.failed[0][1]


@pytest.mark.parametrize("cap", [None, 0.0, -1.0, float("nan"), float("inf")])
def test_a_cap_that_cannot_be_enforced_is_refused(cap: float | None) -> None:
    with pytest.raises(spend.BudgetOptionError):
        spend.budget_for(cap)


def test_the_rate_is_pinned_with_its_source() -> None:
    assert spend.USD_PER_AUDIO_HOUR > 0
    assert spend.RATE_SOURCE


# --- the command line -------------------------------------------------------


def _manifest(tmp_path: Path) -> Path:
    path = tmp_path / "m.json"
    card = CardMetadata(card_id="aud0", title="AUD", asset_type="AUD", agency="NASA",
                        dvids_video_id="1006119")
    path.write_text(Manifest(
        source_url="https://www.war.gov/uap-csv.csv", fetched_at=datetime.now(UTC),
        csv_sha256="0" * 64, cards=[card],
    ).model_dump_json(by_alias=True))
    return path


@pytest.fixture
def cli_aai(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Aai:
    import pursue_index.transcribe.client as client_mod
    import pursue_index.transcribe.probe as probe_mod

    aai = _Aai()
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.setattr(client_mod, "transcribe_file", aai)
    monkeypatch.setattr(probe_mod, "is_stereo", lambda _path, **_kw: False)
    monkeypatch.setattr(probe_mod, "audio_duration_s", lambda _path, **_kw: HALF_HOUR_S)
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "aud0.mp4").write_bytes(b"audio")
    return aai


def _invoke(tmp_path: Path, *extra: str) -> Any:
    return CliRunner().invoke(app, [
        "transcribe", "run", "--manifest", str(_manifest(tmp_path)),
        "--audio-dir", str(tmp_path / "audio"), "--out", str(tmp_path / "out"),
        "--live-smoke", "aud0", "--approval", "https://github.com/BPSAI/pursue-index/issues/1#issuecomment-1", *extra,
    ])


@pytest.mark.parametrize("cap", [[], ["--budget-usd", "0"], ["--budget-usd", "-1"],
                                 ["--budget-usd", "nan"], ["--budget-usd", "inf"]])
def test_the_live_path_needs_a_cap(cap: list[str], cli_aai: _Aai, tmp_path: Path) -> None:
    result = _invoke(tmp_path, *cap)
    assert result.exit_code == 2, result.output
    assert "--budget-usd" in result.output
    assert cli_aai.sent == []


def test_the_live_path_reports_its_spend(cli_aai: _Aai, tmp_path: Path) -> None:
    result = _invoke(tmp_path, "--budget-usd", "1")
    assert result.exit_code == 0, result.output
    assert cli_aai.sent == ["aud0"]
    assert f"${HALF_HOUR_USD:.4f}" in result.output


def test_the_live_path_stops_before_a_file_over_the_cap(cli_aai: _Aai, tmp_path: Path) -> None:
    result = _invoke(tmp_path, "--budget-usd", str(HALF_HOUR_USD / 2))
    assert result.exit_code == 2, result.output
    assert cli_aai.sent == []
    assert "BUDGET" in result.output
