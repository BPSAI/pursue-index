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


def _warn_lines(tail: list[str]) -> list[str]:
    row = SimpleNamespace(id="w1", cls="warn", cmd="x", reason="why")
    group = SimpleNamespace(rows=[row], blocks=True)
    record = _rec.Record("test", _redact)
    record.judge(group, 0, tail)
    return record.rows[0].warn_lines


def test_an_assignment_secret_does_not_eat_the_next_warn_line() -> None:
    tail = ["API_TOKEN=FAKE-CANARY-TOKEN", "WARN: registry unavailable, keeping committed payload"]
    stored = _stored_tail(tail)
    assert "FAKE-CANARY-TOKEN" not in stored[0]
    assert stored[1] == "WARN: registry unavailable, keeping committed payload"
    assert _warn_lines(tail) == ["WARN: registry unavailable, keeping committed payload"]


def test_an_empty_assignment_does_not_reach_across_the_newline() -> None:
    tail = ["API_TOKEN=", "WARN: next line stays whole"]
    assert _warn_lines(tail) == ["WARN: next line stays whole"]


def test_a_bearer_secret_does_not_eat_the_next_warn_line() -> None:
    tail = ["Authorization: Bearer", "WARN: next line stays whole"]
    assert _warn_lines(tail) == ["WARN: next line stays whole"]


def test_a_bare_key_colon_prose_line_passes_through_unchanged() -> None:
    for line in ("WARN: registry key: unavailable", "WARN: KEY: unavailable"):
        assert _redact(line) == line


def test_assignment_forms_are_still_redacted() -> None:
    for line in (
        "KEY=REDACT-ME-CANARY",
        "key=REDACT-ME-CANARY",
        "API_KEY: REDACT-ME-CANARY",
        "api_key: REDACT-ME-CANARY",
        "apiKey: REDACT-ME-CANARY",
        "password: REDACT-ME-CANARY",
        "secret: REDACT-ME-CANARY",
        "token: REDACT-ME-CANARY",
    ):
        assert "REDACT-ME-CANARY" not in _redact(line), line


def test_hyphenated_header_keys_are_still_redacted() -> None:
    for line in (
        "X-Api-Key: REDACT-ME-CANARY",
        "Api-Key: REDACT-ME-CANARY",
        "Ocp-Apim-Subscription-Key: REDACT-ME-CANARY",
        "x-api-key:REDACT-ME-CANARY",
        "X-Api-Key : REDACT-ME-CANARY",
    ):
        assert "REDACT-ME-CANARY" not in _redact(line), line


def test_json_quoted_key_names_are_still_redacted() -> None:
    for line in (
        '{"x-api-key": "REDACT-ME-CANARY"}',
        '{"key": "REDACT-ME-CANARY"}',
        "{'key': 'REDACT-ME-CANARY'}",
        '{"api_key": "REDACT-ME-CANARY"}',
    ):
        assert "REDACT-ME-CANARY" not in _redact(line), line


def test_only_the_bare_unquoted_key_colon_form_is_prose() -> None:
    for line in ("registry key: unavailable", "WARN: registry key: unavailable", "key: unavailable"):
        assert _redact(line) == line


def test_a_bare_key_colon_with_a_token_shaped_value_is_still_redacted() -> None:
    value = "sk-" + "A" * 20
    assert value not in _redact(f"key: {value}")
