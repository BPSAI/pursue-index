"""The byte-drift gate makes pair acceptance visible: a summary by verdict value and
category, and a ::notice:: for any pair accepted on a verdict other than false_positive."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _r2_run_state  # noqa: E402

A, B, C = "a" * 16, "b" * 16, "c" * 16
OLD, NEW = "1" * 64, "2" * 64


def _v(card, category="re_processing", verdict="false_positive"):
    return {"card_id": card, "pre_byte_sha256": OLD, "post_byte_sha256": NEW,
            "category": category, "verdict": verdict, "decided_at": "2026-05-22"}


def _run(drift, verdicts, fail_on_drift=True):
    args = SimpleNamespace(fail_on_drift=fail_on_drift)
    state = _r2_run_state.RunState(drift=list(drift))
    keyed = {(v["card_id"], OLD, NEW): v for v in verdicts}
    return _r2_run_state.drift_outcome(args, state, {}, verdicts=keyed)


def test_summary_counts_by_verdict_and_category(capsys):
    verdicts = [_v(A), _v(B, category="procedural_correction"), _v(C)]
    assert _run([(c, OLD, NEW) for c in (A, B, C)], verdicts) == 0
    out = capsys.readouterr().out
    assert ("[r2-archive] accepted by /altered verdict pair: 3 "
            "(verdict: false_positive=3; category: procedural_correction=1, re_processing=2)") in out


def test_summary_prints_zero_when_nothing_is_accepted(capsys):
    _run([], [])
    assert "[r2-archive] accepted by /altered verdict pair: 0" in capsys.readouterr().out


def test_a_non_false_positive_verdict_emits_a_notice_naming_the_card(capsys):
    assert _run([(A, OLD, NEW), (B, OLD, NEW)], [_v(A), _v(B, verdict="altered")]) == 0
    out = capsys.readouterr().out
    notices = [line for line in out.splitlines() if line.startswith("::notice::")]
    assert len(notices) == 1
    assert B in notices[0] and "altered" in notices[0] and "re_processing" in notices[0]


def test_all_false_positive_emits_no_notice(capsys):
    _run([(A, OLD, NEW)], [_v(A)])
    assert "::notice::" not in capsys.readouterr().out


def test_no_summary_without_fail_on_drift(capsys):
    assert _run([(A, OLD, NEW)], [_v(A)], fail_on_drift=False) == 0
    assert "accepted by /altered verdict pair" not in capsys.readouterr().out


def test_a_bundle_removed_between_check_and_read_yields_no_verdicts(tmp_path, monkeypatch):
    import _r2_verdict_bundle

    path = tmp_path / "verdict-bundle.json"
    path.write_text("{}")

    def gone(self, *a, **k):
        raise FileNotFoundError(str(self))

    monkeypatch.setattr(Path, "read_text", gone)
    assert _r2_verdict_bundle.load_verdicts(path) == {}


def test_notice_escapes_bundle_values_so_no_command_is_injected(capsys):
    hostile = _v(A, verdict="altered\n::error::injected", category="x%y\r")
    _run([(A, OLD, NEW)], [hostile])
    out = capsys.readouterr().out
    assert not any(line.startswith("::error::") for line in out.splitlines())
    notice = next(line for line in out.splitlines() if line.startswith("::notice::"))
    assert "altered%0A::error::injected" in notice and "x%25y%0D" in notice
