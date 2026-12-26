"""Values interpolated into a log line or posted text cannot act as markup or commands."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _r2_run_state  # noqa: E402

from pursue_index.scrape.year_normalize_report import _inert  # noqa: E402

_FW = {chr(c + 0xFEE0) for c in range(0x21, 0x7F)}


def _drift_stderr(capsys, card: str, old: str, new: str) -> str:
    state = _r2_run_state.RunState()
    state.drift.append((card, old, new))
    args = SimpleNamespace(fail_on_drift=True)
    assert _r2_run_state.drift_outcome(args, state, {}) == 1
    return capsys.readouterr().err


def test_drift_line_escapes_newline_and_percent(capsys) -> None:
    err = _drift_stderr(capsys, "card\n::error::boom", "50%\r", "new")
    assert err.count("\n") == 1
    assert "%0A" in err and "%25" in err and "%0D" in err
    assert not any(line.startswith("::") for line in err.splitlines())


def test_drift_line_value_starting_with_colons_is_not_a_command(capsys) -> None:
    err = _drift_stderr(capsys, "::error::x", "o", "n")
    assert all(not line.startswith("::") for line in err.splitlines())
    assert "BYTE DRIFT: ::" not in err


def test_underscore_wrapped_sha_is_neutralized() -> None:
    out = _inert("see _abc1234_ now")
    assert any(f in out for f in _FW)
    assert "_abc1234_" not in out


def test_underscore_wrapped_sha_after_cue_is_neutralized() -> None:
    out = _inert("commit _deadbeefcafe_")
    assert "_deadbeefcafe_" not in out
    assert any(f in out for f in _FW)


def test_double_underscore_wrapped_sha_is_neutralized() -> None:
    out = _inert("__abc1234__")
    assert any(f in out for f in _FW)


def _no_command_lines(out: str) -> bool:
    return all(not line.startswith("::") for line in out.splitlines())


def test_size_alert_line_escapes_its_values(capsys) -> None:
    _r2_run_state.RunState().note_growth("card\n::error::boom%", 10, 100, 20)
    out = capsys.readouterr().out
    assert out.count("\n") == 1
    assert "%0A" in out and "%25" in out
    assert _no_command_lines(out)


def test_disposition_covered_line_escapes_its_values(capsys) -> None:
    state = _r2_run_state.RunState()
    state.drift.append(("card\n::error::boom", "old%", "new"))
    disp = SimpleNamespace(disposition=_r2_run_state.RESAVE_CONTENT_VERIFIED)
    args = SimpleNamespace(fail_on_drift=True)
    assert _r2_run_state.drift_outcome(args, state, {("card\n::error::boom", "new"): disp}) == 0
    out = capsys.readouterr().out
    covered = [line for line in out.splitlines() if "drift covered by a disposition" in line]
    assert len(covered) == 1
    assert "%0A" in covered[0] and "%25" in covered[0]
    assert _no_command_lines(out)
