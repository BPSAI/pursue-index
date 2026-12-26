"""``anthropic_credential_works``: one free authenticated call before OCR spend.

Fake client factories only (no network); the precedence test builds the real
SDK client but sends nothing.
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from pursue_index.config import settings
from pursue_index.config.credentials import (
    MissingAnthropicCredentialError,
    anthropic_client_kwargs,
    anthropic_credential_works,
)

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(_SCRIPTS))
import ship_preflight_ocr  # type: ignore[import-not-found]  # noqa: E402

_PATH = "/opt/secret-sdk-dir/token.json"


class AuthenticationError(Exception):
    pass


class PermissionDeniedError(Exception):
    pass


class APIConnectionError(Exception):
    pass


class _Recorder:
    def __init__(self, raises: Exception | None = None) -> None:
        self.raises = raises
        self.built: list[dict[str, Any]] = []
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self.closed = False

    def factory(self, **kwargs: Any) -> Any:
        self.built.append(kwargs)
        outer = self

        class _Models:
            def list(self, **kw: Any) -> list:
                outer.requests.append(("models.list", kw))
                if outer.raises:
                    raise outer.raises
                return []

        class _Client:
            models = _Models()

            def __getattr__(self, name: str) -> Any:
                outer.requests.append((name, {}))
                raise AssertionError(f"unexpected client use: {name}")

            def close(self) -> None:
                outer.closed = True

        return _Client()


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_PROFILE", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(settings._real(), "anthropic_profile", "")
    monkeypatch.setattr(settings._real(), "anthropic_api_key", SecretStr(""))


def test_ok_sends_exactly_one_models_list_with_no_retries_and_short_timeout() -> None:
    rec = _Recorder()
    assert anthropic_credential_works({"ANTHROPIC_API_KEY": "k"}, client_factory=rec.factory) is True
    assert rec.requests == [("models.list", {"limit": 1})]
    assert rec.built == [{"api_key": "k", "max_retries": 0, "timeout": 10.0}]
    assert rec.closed


def test_a_profile_is_passed_to_the_factory() -> None:
    rec = _Recorder()
    assert anthropic_credential_works({"ANTHROPIC_PROFILE": "p"}, client_factory=rec.factory) is True
    assert rec.built[0]["profile"] == "p"


def test_no_credential_is_a_cause_and_sends_nothing() -> None:
    rec = _Recorder()
    out = anthropic_credential_works({}, client_factory=rec.factory)
    assert isinstance(out, str) and "no Anthropic credential" in out
    assert rec.built == [] and rec.requests == []


def test_a_sign_in_failure_is_not_signed_in_and_path_free() -> None:
    rec = _Recorder()

    def factory_ok(**kw: Any) -> Any:
        client = rec.factory(**kw)

        def boom(**_: Any) -> None:
            raise MissingAnthropicCredentialError("x")

        client.models.list = boom
        return client

    out = anthropic_credential_works({"ANTHROPIC_API_KEY": "k"}, client_factory=factory_ok)
    assert isinstance(out, str) and "not signed in" in out and "ant auth login" in out
    assert _PATH not in out


@pytest.mark.parametrize(
    ("exc", "word"),
    [
        (AuthenticationError(_PATH), "rejected"),
        (PermissionDeniedError(_PATH), "rejected"),
        (APIConnectionError(_PATH), "could not be reached"),
    ],
)
def test_rejected_and_unreachable_name_the_cause_without_sdk_text(exc: Exception, word: str) -> None:
    rec = _Recorder(raises=exc)
    out = anthropic_credential_works({"ANTHROPIC_API_KEY": "k"}, client_factory=rec.factory)
    assert isinstance(out, str) and word in out and "There is no bypass" in out
    assert _PATH not in out
    assert rec.requests == [("models.list", {"limit": 1})]


@pytest.mark.parametrize(
    ("exc", "word"),
    [
        (AuthenticationError(_PATH), "rejected"),
        (APIConnectionError(_PATH), "could not be reached"),
        (MissingAnthropicCredentialError("x"), "not signed in"),
    ],
)
def test_the_script_exits_1_with_the_cause(
    exc: Exception, word: str, capsys: pytest.CaptureFixture[str]
) -> None:
    rec = _Recorder(raises=exc)
    argv = ["--engine", "llm-dots", "--concurrency", "48"]
    assert ship_preflight_ocr.main(argv, {"ANTHROPIC_API_KEY": "k"}, rec.factory) == 1
    out = capsys.readouterr().out
    assert word in out and _PATH not in out


def test_the_script_exits_0_when_the_call_succeeds() -> None:
    rec = _Recorder()
    argv = ["--engine", "llm-dots", "--concurrency", "48"]
    assert ship_preflight_ocr.main(argv, {"ANTHROPIC_API_KEY": "k"}, rec.factory) == 0


def test_a_chosen_profile_beats_a_stray_env_key_in_the_real_sdk(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    anthropic = pytest.importorskip("anthropic")
    config_dir = tmp_path / "sdk-config"
    (config_dir / "configs").mkdir(parents=True)
    config = config_dir / "configs" / "test-profile.json"
    config.write_text(json.dumps({"authentication": {"type": "user_oauth"}}))
    config.chmod(0o600)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "stray-env-key")
    monkeypatch.setenv("ANTHROPIC_PROFILE", "test-profile")
    kwargs = anthropic_client_kwargs()
    assert kwargs == {"profile": "test-profile"}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        client = anthropic.Anthropic(**kwargs, max_retries=0)  # no request is sent
    try:
        assert client.api_key is None
        assert client.credentials is not None
        assert "X-Api-Key" not in client.auth_headers
        assert "stray-env-key" not in str(client.auth_headers)
    finally:
        client.close()
