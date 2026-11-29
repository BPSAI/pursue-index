"""Fast-failure backoff and early stop in the wayback save loop."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _wayback_backoff  # noqa: E402
import wayback_save  # noqa: E402

_DELAY = 0.5


def _run(
    monkeypatch: pytest.MonkeyPatch, outcomes: list[tuple[int, float]], n: int | None = None
) -> tuple[list[float], list[str], list[str]]:
    """Run the loop; each outcome is (status, elapsed seconds on the fake clock)."""
    now = [0.0]
    queue = list(outcomes)
    submitted: list[str] = []

    def fake(save_url: str, **_kw: object) -> int:
        assert queue, "submitted past the expected stop"
        status, elapsed = queue.pop(0)
        submitted.append(save_url)
        now[0] += elapsed
        return status

    monkeypatch.setattr(wayback_save, "_submit_save", fake)
    sleeps: list[float] = []
    plan = [f"https://pursueindex.com/p{i}" for i in range(n or len(outcomes))]
    return sleeps, submitted, _drive(plan, sleeps, now)


def _drive(plan: list[str], sleeps: list[float], now: list[float]) -> list[str]:
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        wayback_save._run_plan(
            plan,
            delay_seconds=_DELAY,
            sleep=sleeps.append,
            clock=lambda: now[0],
        )
    return buf.getvalue().splitlines()


def _backoffs(sleeps: list[float]) -> list[float]:
    return [s for s in sleeps if s != _DELAY]


def test_constants() -> None:
    assert wayback_save.SAVE_TIMEOUT_SECONDS == 120
    assert wayback_save.FAST_FAILURE_SECONDS == 10
    assert _wayback_backoff.BACKOFF_START_SECONDS == 30
    assert _wayback_backoff.BACKOFF_MAX_SECONDS == 240
    assert _wayback_backoff.MAX_CONSECUTIVE_FAST_FAILURES == 5
    assert _wayback_backoff.MAX_CONSECUTIVE_FAILURES == 5


def test_backoff_schedule_exact(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps, _, _ = _run(monkeypatch, [(429, 1.0)] * 5)
    assert _backoffs(sleeps) == [30, 60, 120, 240]


def test_backoff_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    from _wayback_backoff import backoff_seconds

    assert [backoff_seconds(k) for k in range(1, 8)] == [30, 60, 120, 240, 240, 240, 240]


def test_accepted_save_resets_backoff_and_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outcomes = [(429, 1.0)] * 3 + [(200, 5.0)] + [(0, 1.0)] * 4 + [(200, 5.0)]
    sleeps, submitted, lines = _run(monkeypatch, outcomes)
    assert _backoffs(sleeps) == [30, 60, 120, 30, 60, 120, 240]
    assert len(submitted) == 9
    assert not any("stopped early" in line for line in lines)


def test_slow_failure_causes_no_backoff_and_resets_fast_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    outcomes = [(0, 1.0)] * 3 + [(0, 10.0)]
    sleeps, submitted, lines = _run(monkeypatch, outcomes)
    assert _backoffs(sleeps) == [30, 60, 120]
    assert len(submitted) == 4
    assert not any("stopped early" in line for line in lines)


def test_early_stop_after_five_fast_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps, submitted, lines = _run(monkeypatch, [(429, 1.0)] * 5, n=8)
    assert len(submitted) == 5
    assert (
        "::warning::wayback-save: stopped early after 5 consecutive fast failures "
        "(likely rate-limited); 3 of 8 planned URLs not attempted"
    ) in lines
    assert any(line.startswith("[wayback-save] summary") for line in lines)
    assert _backoffs(sleeps) == [30, 60, 120, 240]


def test_early_stop_exit_code_zero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse

    monkeypatch.setattr(wayback_save, "_submit_save", lambda *_a, **_k: 429)
    monkeypatch.setattr(wayback_save.time, "sleep", lambda _s: None)
    args = argparse.Namespace(
        sitemap="x",
        url=[f"https://pursueindex.com/p{i}" for i in range(8)],
        history=tmp_path / "h.json",
        window_hours=24,
        delay_seconds=0.0,
        max_urls=1000,
        skip_origin_check=True,
        dry_run=False,
    )
    assert wayback_save._main_with_args(args) == 0


_ANY = (
    "::warning::wayback-save: stopped early after 5 consecutive failures; "
    "{k} of {n} planned URLs not attempted"
)


def test_slow_failures_stop_the_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps, submitted, lines = _run(monkeypatch, [(0, 120.0)] * 5, n=8)
    assert len(submitted) == 5
    assert _ANY.format(k=3, n=8) in lines
    assert any(line.startswith("[wayback-save] summary") for line in lines)
    assert _backoffs(sleeps) == []


def test_mixed_failures_stop_the_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    outcomes = [(429, 1.0), (0, 120.0), (429, 1.0), (0, 120.0), (429, 1.0)]
    _, submitted, lines = _run(monkeypatch, outcomes, n=8)
    assert len(submitted) == 5
    assert _ANY.format(k=3, n=8) in lines


def test_success_resets_any_failure_count(monkeypatch: pytest.MonkeyPatch) -> None:
    outcomes = [(0, 120.0)] * 4 + [(200, 5.0)] + [(0, 120.0)] * 4
    _, submitted, lines = _run(monkeypatch, outcomes)
    assert len(submitted) == 9
    assert not any("stopped early" in line for line in lines)


def test_no_warning_when_stop_failure_is_last_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, submitted, lines = _run(monkeypatch, [(0, 120.0)] * 5)
    assert len(submitted) == 5
    assert not any("stopped early" in line for line in lines)
    assert any(line.startswith("[wayback-save] summary") for line in lines)


def test_no_fast_warning_when_fast_stop_failure_is_last_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, lines = _run(monkeypatch, [(429, 1.0)] * 5)
    assert not any("stopped early" in line for line in lines)
