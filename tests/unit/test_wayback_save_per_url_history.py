"""History is persisted per accepted save; the run summary counts honestly."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import wayback_save  # noqa: E402

_PRIOR = "https://pursueindex.com/prior"
_PRIOR_TS = datetime(2020, 1, 1, tzinfo=UTC)


def _args(history: Path, urls: list[str], **over: object) -> argparse.Namespace:
    base = {
        "sitemap": "unused",
        "url": urls,
        "history": history,
        "window_hours": 24,
        "delay_seconds": 0.0,
        "max_urls": 1000,
        "skip_origin_check": True,
        "dry_run": False,
    }
    base.update(over)
    return argparse.Namespace(**base)


def _seed(history: Path) -> None:
    wayback_save.save_history(history, {_PRIOR: _PRIOR_TS})


def _urls(n: int) -> list[str]:
    return [f"https://pursueindex.com/p{i}" for i in range(n)]


def _patch(monkeypatch: pytest.MonkeyPatch, outcomes: list[object]) -> None:
    """Each call to _submit_save pops one outcome; exceptions are raised."""
    queue = list(outcomes)

    def fake(_save_url: str, **_kw: object) -> int:
        item = queue.pop(0)
        if isinstance(item, BaseException):
            raise item
        return int(item)  # type: ignore[call-overload]

    monkeypatch.setattr(wayback_save, "_submit_save", fake)
    monkeypatch.setattr(wayback_save.time, "sleep", lambda _s: None)


def _on_disk(history: Path) -> dict[str, str]:
    return json.loads(history.read_text(encoding="utf-8"))


def test_interrupt_after_three_saves_keeps_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history = tmp_path / "h.json"
    _seed(history)
    urls = _urls(5)
    _patch(monkeypatch, [200, 200, 200, KeyboardInterrupt()])
    with pytest.raises(KeyboardInterrupt):
        wayback_save._main_with_args(_args(history, urls))
    assert set(_on_disk(history)) == {_PRIOR, *urls[:3]}


def test_failed_saves_write_nothing_for_that_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history = tmp_path / "h.json"
    _seed(history)
    urls = _urls(3)
    _patch(monkeypatch, [0, 429, 200])
    assert wayback_save._main_with_args(_args(history, urls)) == 0
    assert set(_on_disk(history)) == {_PRIOR, urls[2]}


def test_history_is_written_after_each_accepted_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history = tmp_path / "h.json"
    urls = _urls(2)
    seen: list[int] = []

    def fake(_u: str, **_k: object) -> int:
        seen.append(len(_on_disk(history)) if history.exists() else 0)
        return 200

    monkeypatch.setattr(wayback_save, "_submit_save", fake)
    monkeypatch.setattr(wayback_save.time, "sleep", lambda _s: None)
    wayback_save._main_with_args(_args(history, urls))
    assert seen == [0, 1]


def test_summary_counts_are_exact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    urls = _urls(6)
    _patch(monkeypatch, [200, 0, 429, 200, 0, 429])
    wayback_save._main_with_args(_args(tmp_path / "h.json", urls))
    out = capsys.readouterr().out
    assert (
        "[wayback-save] summary: 6 attempted; 2 accepted; "
        "2 status 0 (network error/timeout); 2 other (429: 2)"
    ) in out


def test_summary_with_no_other_statuses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _patch(monkeypatch, [200, 0])
    wayback_save._main_with_args(_args(tmp_path / "h.json", _urls(2)))
    assert (
        "summary: 2 attempted; 1 accepted; "
        "1 status 0 (network error/timeout); 0 other"
    ) in capsys.readouterr().out


def test_summary_printed_on_interrupt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _patch(monkeypatch, [200, 0, KeyboardInterrupt()])
    with pytest.raises(KeyboardInterrupt):
        wayback_save._main_with_args(_args(tmp_path / "h.json", _urls(4)))
    assert (
        "summary: 2 attempted; 1 accepted; "
        "1 status 0 (network error/timeout); 0 other"
    ) in capsys.readouterr().out


def test_dry_run_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history = tmp_path / "h.json"
    _patch(monkeypatch, [])
    assert wayback_save._main_with_args(_args(history, _urls(2), dry_run=True)) == 0
    assert not history.exists()
