"""The byte-drift gate accepts a changed file only when a verdict names that exact pair."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _r2_run_state  # noqa: E402
import _r2_verdict_bundle  # noqa: E402
import r2_archive_assets as r2  # noqa: E402

from tests.unit.r2_verify_harness import NEW_BODY, OLD_BODY, World, sha  # noqa: E402

CARD = "a" * 16
OLD, X, Y = "1" * 64, "2" * 64, "3" * 64


def _verdict(card=CARD, pre=OLD, post=X, category="re_processing", verdict="false_positive"):
    return {
        "card_id": card, "pre_byte_sha256": pre, "post_byte_sha256": post,
        "category": category, "verdict": verdict, "decided_at": "2026-05-22T22:35:41+00:00",
    }


def _bundle(path: Path, *verdicts: dict, version=2) -> Path:
    path.write_text(json.dumps({
        "bundle_schema_version": version,
        "verdicts": {v["card_id"]: v for v in verdicts},
    }))
    return path


def _outcome(drift, verdicts, dispositions=None) -> int:
    args = SimpleNamespace(fail_on_drift=True)
    state = _r2_run_state.RunState(drift=list(drift))
    return _r2_run_state.drift_outcome(args, state, dispositions or {}, verdicts=verdicts)


def _load(tmp_path, *verdicts):
    return _r2_verdict_bundle.load_verdicts(_bundle(tmp_path / "b.json", *verdicts))


def test_the_exact_pair_is_covered_and_printed(tmp_path, capsys):
    assert _outcome([(CARD, OLD, X)], _load(tmp_path, _verdict())) == 0
    out = capsys.readouterr().out
    assert f"covered by /altered verdict: {CARD} {OLD[:12]} -> {X[:12]} (re_processing, false_positive, decided 2026-05-22)" in out


def test_any_verdict_value_counts(tmp_path):
    assert _outcome([(CARD, OLD, X)], _load(tmp_path, _verdict(verdict="altered"))) == 0


def test_same_card_different_new_sha_is_not_covered(tmp_path, capsys):
    assert _outcome([(CARD, OLD, Y)], _load(tmp_path, _verdict())) == 1
    assert "BYTE DRIFT" in capsys.readouterr().err


def test_old_matches_new_does_not(tmp_path):
    assert _outcome([(CARD, OLD, Y)], _load(tmp_path, _verdict(post=X))) == 1


def test_new_matches_old_does_not(tmp_path):
    assert _outcome([(CARD, Y, X)], _load(tmp_path, _verdict(pre=OLD))) == 1


def test_no_verdict_for_the_card_is_not_covered(tmp_path):
    assert _outcome([("b" * 16, OLD, X)], _load(tmp_path, _verdict())) == 1


def test_mixed_disposition_and_verdict_cover_both(tmp_path):
    disp = SimpleNamespace(disposition=_r2_run_state.RESAVE_CONTENT_VERIFIED)
    drift = [("c" * 16, OLD, Y), (CARD, OLD, X)]
    assert _outcome(drift, _load(tmp_path, _verdict()), {("c" * 16, Y): disp}) == 0


def test_a_missing_bundle_covers_nothing_and_does_not_crash(tmp_path):
    verdicts = _r2_verdict_bundle.load_verdicts(tmp_path / "absent.json")
    assert not verdicts
    assert _outcome([(CARD, OLD, X)], verdicts) == 1


@pytest.mark.parametrize("text", ["{not json", "[]", '{"bundle_schema_version": 2}', '{"bundle_schema_version": 2, "verdicts": []}'])
def test_a_malformed_bundle_fails_closed(tmp_path, text):
    p = tmp_path / "b.json"
    p.write_text(text)
    with pytest.raises(_r2_verdict_bundle.VerdictBundleError):
        _r2_verdict_bundle.load_verdicts(p)


@pytest.mark.parametrize("version", [1, 3, None])
def test_an_unsupported_schema_version_fails_closed(tmp_path, version):
    with pytest.raises(_r2_verdict_bundle.VerdictBundleError):
        _r2_verdict_bundle.load_verdicts(_bundle(tmp_path / "b.json", _verdict(), version=version))


def test_main_exits_1_on_a_malformed_bundle(tmp_path, monkeypatch, capsys):
    w = World(tmp_path, monkeypatch)
    w.add_card(1, prior=OLD_BODY, body=NEW_BODY, head_matches_prior=False)
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    rc = w.run("--fail-on-drift", "--dispositions", str(w.dispositions), "--verdict-bundle", str(bad))
    assert rc == 1
    assert "verdict" in capsys.readouterr().err.lower()


def test_main_accepts_a_drift_the_bundle_names(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch)
    cid = w.add_card(1, prior=OLD_BODY, body=NEW_BODY, head_matches_prior=False)
    w.head[w.cards[-1]["asset_url"]] = (len(NEW_BODY), '"e2"')
    b = _bundle(tmp_path / "b.json", _verdict(card=cid, pre=sha(OLD_BODY), post=sha(NEW_BODY)))
    assert w.run("--fail-on-drift", "--dispositions", str(w.dispositions), "--verdict-bundle", str(b)) == 0
    assert r2  # the script module is the one under test
