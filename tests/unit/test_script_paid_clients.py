"""The paid scripts: no hidden SDK retries, and ``draft_display_dates`` capped.

Each script builds its own SDK client. A retry inside the SDK is a request the
script never sees, so it cannot count it: every client is built with
``max_retries=0``. ``draft_display_dates.py`` needs ``--budget-usd``, counts each
request it sends, and stops before a card whose worst case would pass the cap.
No request leaves the process: the SDK classes are replaced.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
from pydantic import SecretStr

from pursue_index.config import settings
from tests.support import api_errors as err

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _proposal() -> SimpleNamespace:
    block = SimpleNamespace(type="tool_use", input={"display_date": "1952-03-01"})
    return SimpleNamespace(content=[block], usage=err.usage(), stop_reason="tool_use")


@pytest.fixture
def drafter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    mod = _load("draft_display_dates")
    sdk = err.ScriptedSdk(default=_proposal())
    built: list[dict[str, Any]] = []

    def build(**kw: Any) -> err.ScriptedSdk:
        built.append(kw)
        return sdk

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.delenv("ANTHROPIC_PROFILE", raising=False)
    monkeypatch.setattr(settings._real(), "anthropic_profile", "")
    monkeypatch.setattr(anthropic, "Anthropic", build)
    monkeypatch.setattr("pursue_index.anthropic_retry._FIRST_BACKOFF_S", 0.0)
    cards = [{"card_id": f"c{i}", "title": f"Card {i}"} for i in range(3)]
    (tmp_path / "m.json").write_text(json.dumps({"cards": cards}))
    (tmp_path / "pages.json").write_text(json.dumps(
        [{"card_id": f"c{i}", "page": 1, "text": "dated 1 March 1952"} for i in range(3)]
    ))
    mod.test_sdk, mod.test_built = sdk, built
    return mod


def _draft(mod: Any, tmp_path: Path, *extra: str) -> int:
    return int(mod.main([
        "--manifest", str(tmp_path / "m.json"), "--pages", str(tmp_path / "pages.json"),
        "--output", str(tmp_path / "out.jsonl"), *extra,
    ]))


def _worst(mod: Any) -> float:
    ocr = mod._ocr_for_card({"c0": [{"page": 1, "text": "dated 1 March 1952"}]}, "c0")
    return float(mod.max_call_usd(mod._build_user_message({"card_id": "c0", "title": "Card 0"}, ocr)))


@pytest.mark.parametrize("cap", [[], ["--budget-usd", "0"], ["--budget-usd", "-1"],
                                 ["--budget-usd", "nan"], ["--budget-usd", "inf"],
                                 ["--budget-usd", "-inf"]])
def test_drafting_needs_a_cap(cap: list[str], drafter: Any, tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as caught:
        _draft(drafter, tmp_path, *cap)
    assert caught.value.code == 2
    assert drafter.test_sdk.sent == 0


def test_drafting_builds_its_client_without_hidden_retries(drafter: Any, tmp_path: Path) -> None:
    assert _draft(drafter, tmp_path, "--budget-usd", "5") == 0
    assert drafter.test_built[0]["max_retries"] == 0
    assert drafter.test_sdk.sent == 3


def test_drafting_signs_in_with_a_named_profile_in_place_of_a_key(
    drafter: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", "test-profile")
    assert _draft(drafter, tmp_path, "--budget-usd", "5") == 0
    assert drafter.test_built[0]["profile"] == "test-profile"
    assert "api_key" not in drafter.test_built[0]


def test_drafting_refuses_with_no_credential(
    drafter: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(settings._real(), "anthropic_api_key", SecretStr(""))
    assert _draft(drafter, tmp_path, "--budget-usd", "5") == 2
    assert drafter.test_built == []


def test_drafting_counts_lost_attempts_and_stops_at_the_cap(
    drafter: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Card 0's three attempts are lost and count at the worst case, so card 1
    no longer fits under a cap of 3.5 worst cases."""
    worst = _worst(drafter)
    drafter.test_sdk.script = [err.timeout(), err.timeout(), err.timeout()]
    assert _draft(drafter, tmp_path, "--budget-usd", str(3.5 * worst)) == 2
    assert drafter.test_sdk.sent == 3
    assert "BUDGET" in capsys.readouterr().out


def test_drafting_stops_before_a_card_over_the_cap(drafter: Any, tmp_path: Path) -> None:
    assert _draft(drafter, tmp_path, "--budget-usd", str(_worst(drafter) / 2)) == 2
    assert drafter.test_sdk.sent == 0


def test_the_voyage_client_is_built_without_hidden_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pursue_index.embed import voyage

    built: list[dict[str, Any]] = []
    fake = types.ModuleType("voyageai")
    fake.Client = lambda **kw: built.append(kw) or object()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "voyageai", fake)
    voyage._make_client("test-key")
    assert built == [{"api_key": "test-key", "max_retries": 0}]


def test_the_transcribe_cap_reads_the_file_duration_from_ffprobe() -> None:
    from pursue_index.transcribe.probe import audio_duration_s

    def ffprobe(stdout: str, code: int = 0) -> Any:
        return lambda _cmd: SimpleNamespace(returncode=code, stdout=stdout, stderr="")

    assert audio_duration_s(Path("a.mp4"), run=ffprobe('{"format": {"duration": "61.5"}}')) == 61.5
    assert audio_duration_s(Path("a.mp4"), run=ffprobe("", code=1)) is None
    assert audio_duration_s(Path("a.mp4"), run=ffprobe('{"format": {}}')) is None
    assert audio_duration_s(Path("a.mp4"), run=ffprobe('{"format": {"duration": "nan"}}')) is None


def test_the_openai_retry_script_builds_its_client_without_hidden_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[dict[str, Any]] = []
    fake_openai = types.ModuleType("openai")
    fake_openai.OpenAI = lambda **kw: built.append(kw) or object()  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "openai", fake_openai)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    mod = _load("reocr_content_filter_retry")
    monkeypatch.setattr(mod, "_retry_each", lambda *_a, **_kw: None)
    assert mod.main(["--out-dir", str(tmp_path), "--nas-archive", str(tmp_path)]) == 0
    assert built == [{"max_retries": 0}]
