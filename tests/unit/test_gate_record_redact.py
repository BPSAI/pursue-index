"""The gate record redacts a row's output tail as one text, not line by line."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_rec = _load("_gate_record_under_test", ROOT / "scripts" / "_gate_record.py")
_redact = _load(
    "_gate_redact_under_test",
    ROOT / "src" / "pursue_index" / "tranche_autopilot" / "_redact.py",
).redact


def _stored_tail(tail: list[str]) -> list[str]:
    row = SimpleNamespace(id="r1", cls="block", cmd="x", reason="why")
    group = SimpleNamespace(rows=[row], blocks=True)
    record = _rec.Record("test", _redact)
    record.judge(group, 1, tail)
    return record.rows[0].output_tail


def test_multiline_private_key_canary_is_fully_redacted() -> None:
    tail = [
        "before",
        "-----BEGIN " + "PRIVATE KEY-----",
        "FAKE-CANARY-BODY-LINE-1",
        "FAKE-CANARY-BODY-LINE-2",
        "-----END " + "PRIVATE KEY-----",
        "after",
    ]
    stored = "\n".join(_stored_tail(tail))
    assert "FAKE-CANARY-BODY-LINE" not in stored
    assert "before" in stored and "after" in stored


def test_single_line_token_canary_is_still_redacted() -> None:
    stored = _stored_tail(["ok line", "API_TOKEN=FAKE-CANARY-TOKEN"])
    assert stored[0] == "ok line"
    assert "FAKE-CANARY-TOKEN" not in stored[1]
