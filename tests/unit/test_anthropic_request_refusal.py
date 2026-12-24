"""A profile that is not signed in refuses at the first request without SDK text.

A named profile whose token file is missing or expired builds a client, and
the SDK raises ``CredentialsError`` (whose text names a token file path) only
when a request is sent. Each paid client turns that into this module's refusal.

The fakes below raise from ``messages.create``; the real-SDK tests build
``anthropic.Anthropic`` against a throwaway config directory and a closed local
port, and refuse any socket connection, so nothing leaves the machine.
"""

from __future__ import annotations

import json
import socket
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
from PIL import Image
from pydantic import SecretStr

from pursue_index.anthropic_client import PageClient
from pursue_index.clean.qc import judge as qc_judge
from pursue_index.config import settings
from pursue_index.config.credentials import (
    MissingAnthropicCredentialError,
    build_anthropic_client,
)
from pursue_index.vision import client as vision_client

_PROFILE = "test-profile"
_SDK_TEXT = "Credentials file not found at /opt/sdk-config/credentials/x.json"
_REQUEST: dict[str, Any] = {
    "model": "m", "max_tokens": 1, "messages": [{"role": "user", "content": "x"}],
}
_CLOSED_PORT = "http://127.0.0.1:9"


def _assert_is_the_refusal(exc: BaseException, *, forbidden: str = _SDK_TEXT) -> None:
    text = str(exc)
    assert "ANTHROPIC_PROFILE" in text
    assert "ant auth login --profile <name>" in text
    assert "first request" in text
    assert forbidden not in text
    assert "/" not in text.replace("--profile <name>", ""), "no filesystem path"
    assert exc.__cause__ is None
    assert exc.__context__ is None


class _RefusingSDK:
    """An SDK client whose every request fails as an unsigned profile does."""

    def __init__(self) -> None:
        self.calls = 0
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **_: Any) -> Any:
        self.calls += 1
        raise anthropic.CredentialsError(_SDK_TEXT)


def test_page_client_turns_a_request_credentials_error_into_the_refusal() -> None:
    sdk = _RefusingSDK()
    with pytest.raises(MissingAnthropicCredentialError) as caught:
        PageClient(sdk).messages.create(**_REQUEST)
    _assert_is_the_refusal(caught.value)
    assert sdk.calls == 1, "not retried"


def test_vision_client_turns_a_request_credentials_error_into_its_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sdk = _RefusingSDK()
    monkeypatch.setattr(vision_client, "_client", sdk)
    with pytest.raises(vision_client.VisionClientError) as caught:
        vision_client.examine_image(Image.new("RGB", (8, 8)))
    _assert_is_the_refusal(caught.value)
    assert sdk.calls == 1, "not retried"


def test_judge_turns_a_request_credentials_error_into_the_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sdk = _RefusingSDK()
    monkeypatch.setattr(qc_judge, "_client", sdk)
    with pytest.raises(MissingAnthropicCredentialError) as caught:
        qc_judge.grade_page(raw_text="r", cleaned_text="c", model_id="m")
    _assert_is_the_refusal(caught.value)
    assert sdk.calls == 1, "not retried"


@pytest.fixture
def sdk_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """A throwaway SDK config directory, no other credential, and no sockets.

    Returns the addresses of every connection attempted (expected: none).
    """
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                 "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(settings._real(), "anthropic_profile", "")
    monkeypatch.setattr(settings._real(), "anthropic_api_key", SecretStr(""))

    attempted: list[Any] = []

    def refuse_connect(self: socket.socket, address: Any) -> None:
        attempted.append(address)
        raise OSError("network disabled in this test")

    monkeypatch.setattr(socket.socket, "connect", refuse_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse_connect)
    return attempted


def _assert_no_path(exc: BaseException, tmp_path: Path) -> None:
    _assert_is_the_refusal(exc, forbidden=str(tmp_path))
    for linked in (exc.__cause__, exc.__context__):
        assert linked is None or str(tmp_path) not in str(linked)


def test_real_sdk_unknown_profile_refuses_at_construction(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    with pytest.raises(MissingAnthropicCredentialError) as caught:
        build_anthropic_client(anthropic.Anthropic, base_url=_CLOSED_PORT, max_retries=0)
    _assert_no_path(caught.value, tmp_path)
    assert sdk_home == []


def test_real_sdk_profile_without_a_token_refuses_at_the_first_request(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Observed with the installed SDK: a ``configs/<name>.json`` with no token
    file builds a client, and ``CredentialsError`` is raised by the first request.
    """
    configs = tmp_path / "configs"
    configs.mkdir()
    config = configs / f"{_PROFILE}.json"
    config.write_text(json.dumps({"authentication": {"type": "user_oauth"}}))
    config.chmod(0o600)
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)

    client = build_anthropic_client(anthropic.Anthropic, base_url=_CLOSED_PORT, max_retries=0)
    with pytest.raises(MissingAnthropicCredentialError) as caught:
        PageClient(client).messages.create(**_REQUEST)
    _assert_no_path(caught.value, tmp_path)
    assert sdk_home == []
