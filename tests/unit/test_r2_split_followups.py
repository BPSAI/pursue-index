"""Split follow-ups: one ``_process_card`` binding, and the pre-split ``--help`` text."""

from __future__ import annotations

import contextlib
from pathlib import Path
from types import SimpleNamespace

# The harness puts scripts/ on sys.path, so it must import before the scripts/ modules.
# isort: off
from tests.unit.r2_verify_harness import r2

import _r2_card
# isort: on

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "r2_archive_assets_help.txt"


def test_run_cards_calls_the_patched_r2_card_process_card(monkeypatch):
    calls = []

    def fake(card, *a, **k):
        calls.append(card)
        return "unchanged"

    monkeypatch.setattr(_r2_card, "_process_card", fake)
    args = type("A", (), {"full_hash": False, "approved_hosts": None, "dry_run": True,
                          "bucket": "b", "registry": Path("x")})()
    state = r2.RunState()
    monkeypatch.setattr(r2, "unlisted_card_hosts", lambda *a, **k: False)
    r2._run_cards(args, [SimpleNamespace(card_id="card-1")], {}, object(), state)
    assert [c.card_id for c in calls] == ["card-1"]


def test_parser_description_is_the_pre_split_docstring(monkeypatch, capsys):
    captured = {}
    real = r2.add_core_args

    def spy(parser):
        captured["description"] = parser.description
        real(parser)

    monkeypatch.setattr(r2, "add_core_args", spy)
    with contextlib.suppress(SystemExit):
        r2._parse_args(["--help"])
    assert captured["description"] == FIXTURE.read_text(encoding="utf-8")
