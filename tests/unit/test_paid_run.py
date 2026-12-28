"""Paid-run keys (keyring, then env) and the approval / cap gate.

No real keyring, no network, no live provider: an in-memory keyring backend,
monkeypatched env, and fake adapters.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import keyring
import pytest
from keyring.errors import KeyringError
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.config import paid_run
from pursue_index.config.paid_run import (
    APPROVAL_URL,
    PaidRunKeyMissingError,
    PaidRunRefusedError,
    check_paid_run,
    resolve_key,
)
from tests.conftest import MemoryKeyring

runner = CliRunner()
SENTINEL = "SENTINEL-secret-value-9f3a"
OK_URL = "https://github.com/BPSAI/pursue-index/issues/12#issuecomment-345"


def _keyring(entries: dict[tuple[str, str], str]) -> None:
    keyring.set_keyring(MemoryKeyring.make(entries))  # type: ignore[arg-type]


# --- resolve_key -----------------------------------------------------------


def test_keyring_wins_over_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _keyring({("pursue", "voyage"): "from-keyring"})
    monkeypatch.setenv("VOYAGE_API_KEY", "from-env")
    assert resolve_key("voyage", "VOYAGE_API_KEY") == ("from-keyring", "keyring")


def test_env_used_when_keyring_has_no_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOYAGE_API_KEY", "from-env")
    assert resolve_key("voyage", "VOYAGE_API_KEY") == ("from-env", "env")


def test_env_used_when_keyring_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object) -> str:
        raise KeyringError("locked")

    monkeypatch.setattr(keyring, "get_password", boom)
    monkeypatch.setenv("VOYAGE_API_KEY", "from-env")
    assert resolve_key("voyage", "VOYAGE_API_KEY") == ("from-env", "env")


def test_neither_present_is_refused_naming_where_but_no_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    monkeypatch.setenv("OTHER_KEY", SENTINEL)  # a planted value that must never surface
    _keyring({("pursue", "other"): SENTINEL})
    with pytest.raises(PaidRunKeyMissingError) as exc:
        resolve_key("voyage", "VOYAGE_API_KEY")
    msg = str(exc.value)
    assert exc.value.never_sent is True
    assert "pursue" in msg and "voyage" in msg and "VOYAGE_API_KEY" in msg
    assert "python -m keyring set pursue voyage" in msg
    assert SENTINEL not in msg


def test_a_set_value_never_enters_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VOYAGE_API_KEY", SENTINEL)
    with pytest.raises(PaidRunRefusedError) as exc:
        check_paid_run(None, 1.0, resolve_key("voyage", "VOYAGE_API_KEY")[1])
    assert SENTINEL not in str(exc.value)


def test_a_dotenv_file_is_never_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".env").write_text(f"VOYAGE_API_KEY={SENTINEL}\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    with pytest.raises(PaidRunKeyMissingError):
        resolve_key("voyage", "VOYAGE_API_KEY")


# --- approval URL ----------------------------------------------------------


@pytest.mark.parametrize("url", [
    OK_URL,
    "https://github.com/BPSAI/pursue-index/pull/7#issuecomment-1",
])
def test_comment_urls_are_accepted(url: str) -> None:
    assert APPROVAL_URL.match(url)
    check_paid_run(url, 1.0, "env")


@pytest.mark.parametrize("url", [
    "https://github.com/BPSAI/pursue-index/issues/12",
    "https://github.com/other-org/pursue-index/issues/12#issuecomment-345",
    "http://github.com/BPSAI/pursue-index/issues/12#issuecomment-345",
    OK_URL + "x",
    OK_URL + "\nextra",
    OK_URL + "\n",  # `$` alone matches before a final newline
    "",
])
def test_other_shapes_are_refused(url: str) -> None:
    with pytest.raises(PaidRunRefusedError) as exc:
        check_paid_run(url, 1.0, "env")
    assert "--approval" in str(exc.value)


# --- the gate --------------------------------------------------------------


def test_missing_approval_refused() -> None:
    with pytest.raises(PaidRunRefusedError):
        check_paid_run(None, 1.0, "env")


@pytest.mark.parametrize("cap", [None, float("inf"), float("nan"), 0.0, -1.0])
def test_missing_or_unusable_cap_refused(cap: float | None) -> None:
    with pytest.raises(PaidRunRefusedError) as exc:
        check_paid_run(OK_URL, cap, "env")
    assert "--cost-cap-usd" in str(exc.value)


def test_keyring_cap_over_five_refused_env_cap_not() -> None:
    check_paid_run(OK_URL, 5.0, "keyring")
    with pytest.raises(PaidRunRefusedError) as exc:
        check_paid_run(OK_URL, 5.01, "keyring")
    assert "own shell" in str(exc.value)
    check_paid_run(OK_URL, 5.01, "env")


# --- embed CLI -------------------------------------------------------------


def _manifest(tmp_path: Path) -> Path:
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps({
        "source_url": "https://example.com/x.csv", "fetched_at": "2026-05-08T00:00:00Z",
        "csv_sha256": "deadbeef", "cards": [],
    }))
    return p


class _Summary:
    embedded = skipped = total_tokens = cards_seen = 0
    spent_usd = 0.0


@pytest.fixture
def embed_fakes(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    from pursue_index.embed import pipeline as embed_pipeline
    from pursue_index.embed import voyage as voyage_mod

    seen: dict[str, Any] = {"adapters": 0, "runs": 0}

    class _Adapter:
        model = "voyage-3"

        def __init__(self, **kw: Any) -> None:
            seen["adapters"] += 1
            seen["api_key"] = kw.get("api_key")

    def _run(**_kw: Any) -> _Summary:
        seen["runs"] += 1
        return _Summary()

    monkeypatch.setattr(voyage_mod, "VoyageAdapter", _Adapter)
    monkeypatch.setattr(embed_pipeline, "embed_run", _run)
    return seen


def _embed(tmp_path: Path, *extra: str) -> Any:
    return runner.invoke(app, [
        "embed", "run", "--manifest", str(_manifest(tmp_path)),
        "--image-observations-index", str(tmp_path / "none.json"), *extra,
    ])


def test_embed_without_approval_exits_2_and_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any]
) -> None:
    monkeypatch.setenv("VOYAGE_API_KEY", SENTINEL)
    r = _embed(tmp_path, "--cost-cap-usd", "1")
    assert r.exit_code == 2, r.stdout
    assert "--approval" in r.stdout and SENTINEL not in r.stdout
    assert embed_fakes["adapters"] == 0 and embed_fakes["runs"] == 0


def test_embed_without_cap_exits_2_and_builds_no_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any]
) -> None:
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    r = _embed(tmp_path, "--approval", OK_URL)
    assert r.exit_code == 2, r.stdout
    assert "--cost-cap-usd" in r.stdout
    assert embed_fakes["adapters"] == 0


def test_embed_keyring_key_over_five_refused_before_adapter(
    tmp_path: Path, embed_fakes: dict[str, Any]
) -> None:
    _keyring({("pursue", "voyage"): "kr-key"})
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "5.01")
    assert r.exit_code == 2, r.stdout
    assert embed_fakes["adapters"] == 0


def test_embed_uses_the_keyring_key(tmp_path: Path, embed_fakes: dict[str, Any]) -> None:
    _keyring({("pursue", "voyage"): "kr-key"})
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "2")
    assert r.exit_code == 0, r.stdout
    assert embed_fakes["api_key"] == "kr-key" and embed_fakes["runs"] == 1


def test_embed_env_key_may_exceed_five(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any]
) -> None:
    monkeypatch.setenv("VOYAGE_API_KEY", "env-key")
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "9")
    assert r.exit_code == 0, r.stdout
    assert embed_fakes["api_key"] == "env-key"


def test_embed_no_key_names_service_and_var(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any]
) -> None:
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "1")
    assert r.exit_code == 2
    assert "VOYAGE_API_KEY" in r.stdout and "keyring set pursue voyage" in r.stdout


# --- transcribe CLI --------------------------------------------------------


def _tx_setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[list[Any], list[str]]:
    import pursue_index.transcribe.client as client_mod
    import pursue_index.transcribe.probe as probe_mod
    from tests.unit.test_transcribe_cli import _aud_card, _write_manifest

    calls: list[Any] = []

    def fake_transcribe(path: Path, **kw: Any) -> Any:
        calls.append(path.name)
        return client_mod.TranscriptResult(
            utterances=[{"speaker": "A", "text": "x", "start": 0, "end": 100}],
            audio_duration_s=1.0, speakers=["A"], multichannel=False, raw={})

    monkeypatch.setattr(client_mod, "transcribe_file", fake_transcribe)
    monkeypatch.setattr(probe_mod, "is_stereo", lambda p, **kw: False)
    monkeypatch.setattr(probe_mod, "audio_duration_s", lambda p, **kw: 60.0)
    audio = tmp_path / "audio"
    audio.mkdir()
    (audio / "aud1.mp4").write_bytes(b"x")
    _write_manifest(tmp_path / "m.json", [_aud_card("aud1")])
    base = ["transcribe", "run", "--manifest", str(tmp_path / "m.json"),
            "--audio-dir", str(audio), "--out", str(tmp_path / "ocr")]
    return calls, base


def test_transcribe_live_without_approval_exits_2_before_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "k")
    calls, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, [*base, "--live-smoke", "aud1", "--cost-cap-usd", "1"])
    assert r.exit_code == 2, r.stdout
    assert "--approval" in r.stdout and calls == []


def test_transcribe_live_without_cap_exits_2_before_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "k")
    calls, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, [*base, "--live-smoke", "aud1", "--approval", OK_URL])
    assert r.exit_code == 2, r.stdout
    assert calls == []


def test_transcribe_keyring_key_over_five_refused_before_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _keyring({("pursue", "assemblyai"): "kr"})
    calls, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, [*base, "--live-smoke", "aud1", "--approval", OK_URL,
                            "--cost-cap-usd", "6"])
    assert r.exit_code == 2, r.stdout
    assert calls == []


@pytest.mark.parametrize("flag", ["--cost-cap-usd", "--budget-usd"])
def test_both_cap_spellings_run_and_set_the_same_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "k")
    calls, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, [*base, "--live-smoke", "aud1", "--approval", OK_URL, flag, "3"])
    assert r.exit_code == 0, r.stdout
    assert calls == ["aud1.mp4"]
    assert "of the $3.00 cap" in r.stdout


def test_transcribe_help_names_cost_cap_usd() -> None:
    r = runner.invoke(app, ["transcribe", "run", "--help"])
    assert "--cost-cap-usd" in r.stdout and "--approval" in r.stdout


def test_preflight_needs_neither_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, base)
    assert "refused" not in r.stdout


def test_api_key_resolves_through_the_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    from pursue_index.transcribe import _wire

    _keyring({("pursue", "assemblyai"): "kr-aai"})
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "env-aai")
    assert _wire.api_key() == "kr-aai"
    assert paid_run.KEYRING_SERVICE == "pursue"
