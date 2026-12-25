"""Split follow-ups: one ``_process_card`` binding, and the ``--help`` description."""

from __future__ import annotations

import argparse
from pathlib import Path
from types import SimpleNamespace

# The harness puts scripts/ on sys.path, so it must import before the scripts/ modules.
# isort: off
from tests.unit.r2_verify_harness import r2

import _r2_card
import _r2_help
# isort: on


def test_run_cards_calls_the_patched_r2_card_process_card(monkeypatch):
    calls = []

    def fake(card, *a, **k):
        calls.append(card)
        return "unchanged"

    monkeypatch.setattr(_r2_card, "_process_card", fake)
    args = type("A", (), {"full_hash": False, "approved_hosts": None, "dry_run": True,
                          "bucket": "b", "registry": Path("x"), "worklist": None,
                          "tranche": None, "failed_out": None})()
    state = r2.RunState()
    monkeypatch.setattr(r2, "unlisted_card_hosts", lambda *a, **k: False)
    r2._run_cards(args, [SimpleNamespace(card_id="card-1")], {}, object(), state)
    assert [c.card_id for c in calls] == ["card-1"]


def test_parser_description_is_the_help_constant_and_names_both_head_skips(monkeypatch):
    seen = []
    real = argparse.ArgumentParser.parse_args

    def capture(self, *a, **k):
        seen.append(self)
        return real(self, *a, **k)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", capture)
    r2._parse_args([])  # the script's real parse path, defaults only
    parser = seen[0]
    assert parser.description is _r2_help.HELP_DESCRIPTION
    assert "ETag" in parser.description
    assert "Last-Modified" in parser.description
