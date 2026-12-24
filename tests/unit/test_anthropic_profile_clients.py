"""Each paid client signs in with a named profile when one is set, else a key.

``anthropic.Anthropic`` is replaced by a recorder; no request is sent.
"""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
from pydantic import SecretStr

from pursue_index import anthropic_client
from pursue_index.clean.qc import judge as qc_judge
from pursue_index.config import settings
from pursue_index.config.credentials import MissingAnthropicCredentialError
from pursue_index.vision import client as vision_client

_PROFILE = "test-profile"
_SDK_SECRET_TEXT = "profile file /opt/sdk-config/configs/x.json has no token"

_BUILDERS = [
    pytest.param(anthropic_client.build_page_client, MissingAnthropicCredentialError, id="page"),
    pytest.param(vision_client._get_anthropic_client, vision_client.VisionClientError,
                 id="vision"),
    pytest.param(qc_judge._get_client, MissingAnthropicCredentialError, id="judge"),
]


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Keyword arguments of every ``anthropic.Anthropic`` constructed."""
    seen: list[dict[str, Any]] = []

    def record(**kwargs: Any) -> object:
        seen.append(kwargs)
        return SimpleNamespace(messages=SimpleNamespace(create=None))

    monkeypatch.setattr(anthropic, "Anthropic", record)
    monkeypatch.setattr(vision_client, "_client", None)
    monkeypatch.setattr(qc_judge, "_client", None)
    monkeypatch.delenv("ANTHROPIC_PROFILE", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(settings._real(), "anthropic_profile", "")
    monkeypatch.setattr(settings._real(), "anthropic_api_key", SecretStr(""))
    return seen


@pytest.mark.parametrize(("build", "_error"), _BUILDERS)
def test_a_named_profile_is_passed_and_no_key(
    build: Callable[[], object], _error: type, built: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "stray-key")
    build()
    assert len(built) == 1
    assert built[0]["profile"] == _PROFILE
    assert "api_key" not in built[0]
    assert built[0]["max_retries"] == 0


@pytest.mark.parametrize(("build", "_error"), _BUILDERS)
def test_only_a_key_is_passed_as_api_key(
    build: Callable[[], object], _error: type, built: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy-key")
    build()
    assert len(built) == 1
    assert built[0]["api_key"] == "dummy-key"
    assert "profile" not in built[0]


@pytest.mark.parametrize(("build", "error"), _BUILDERS)
def test_neither_refuses_before_construction(
    build: Callable[[], object], error: type, built: list[dict[str, Any]],
) -> None:
    with pytest.raises(error) as caught:
        build()
    assert "ANTHROPIC_PROFILE" in str(caught.value)
    assert "ANTHROPIC_API_KEY" in str(caught.value)
    assert built == []


@pytest.mark.parametrize(("build", "error"), _BUILDERS)
def test_a_profile_that_is_not_signed_in_becomes_the_module_refusal(
    build: Callable[[], object], error: type, built: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(**_: Any) -> object:
        raise anthropic.CredentialsError(_SDK_SECRET_TEXT)

    monkeypatch.setattr(anthropic, "Anthropic", refuse)
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    with pytest.raises(error) as caught:
        build()
    text = str(caught.value)
    assert "ANTHROPIC_PROFILE" in text
    assert "ant auth login --profile <name>" in text
    assert _SDK_SECRET_TEXT not in text
    assert "/" not in text.replace("--profile <name>", ""), "no filesystem path"
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__
