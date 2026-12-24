"""Credential resolution for the Anthropic clients: a named profile, else a key.

Environment and settings are monkeypatched throughout; no SDK is called.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import SecretStr

from pursue_index.config import credentials, settings
from pursue_index.config.credentials import (
    MissingAnthropicCredentialError,
    MissingAPIKeyError,
    anthropic_client_kwargs,
    anthropic_credential_present,
    anthropic_profile,
)

_PROFILE = "test-profile"
_KEY = "dummy-key"


@pytest.fixture(autouse=True)
def _nothing_configured(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_PROFILE", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(settings._real(), "anthropic_profile", "")
    monkeypatch.setattr(settings._real(), "anthropic_api_key", SecretStr(""))


def test_settings_has_a_profile_field_read_from_the_unprefixed_variable() -> None:
    from pursue_index.config.settings import Settings

    field = Settings.model_fields["anthropic_profile"]
    assert "ANTHROPIC_PROFILE" in str(field.validation_alias)


def test_env_profile_wins_over_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    monkeypatch.setenv("ANTHROPIC_API_KEY", _KEY)
    assert anthropic_client_kwargs() == {"profile": _PROFILE}


def test_settings_profile_wins_over_settings_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings._real(), "anthropic_profile", _PROFILE)
    monkeypatch.setattr(settings._real(), "anthropic_api_key", SecretStr(_KEY))
    assert anthropic_client_kwargs() == {"profile": _PROFILE}


def test_env_profile_wins_over_settings_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    monkeypatch.setattr(settings._real(), "anthropic_profile", "other-profile")
    assert anthropic_profile() == _PROFILE


@pytest.mark.parametrize("shared", ["default", "admin", "", "  "])
def test_a_shared_env_profile_does_not_hide_a_named_settings_profile(
    shared: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", shared)
    monkeypatch.setattr(settings._real(), "anthropic_profile", _PROFILE)
    assert anthropic_profile() == _PROFILE
    assert anthropic_client_kwargs() == {"profile": _PROFILE}


def test_a_shared_profile_at_both_levels_is_no_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", "default")
    monkeypatch.setattr(settings._real(), "anthropic_profile", "admin")
    assert anthropic_profile() is None


def test_a_named_env_profile_beats_a_shared_settings_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    monkeypatch.setattr(settings._real(), "anthropic_profile", "default")
    assert anthropic_profile() == _PROFILE


def test_profile_value_is_stripped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", f"  {_PROFILE}\n")
    assert anthropic_profile() == _PROFILE


@pytest.mark.parametrize("shared", ["default", "admin", "DEFAULT", " Admin ", "", "   "])
@pytest.mark.parametrize("where", ["env", "settings"])
def test_shared_or_blank_profile_counts_as_unset_and_falls_back_to_a_key(
    shared: str, where: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    if where == "env":
        monkeypatch.setenv("ANTHROPIC_PROFILE", shared)
    else:
        monkeypatch.setattr(settings._real(), "anthropic_profile", shared)
    monkeypatch.setenv("ANTHROPIC_API_KEY", _KEY)
    assert anthropic_profile() is None
    assert anthropic_client_kwargs() == {"api_key": _KEY}


def test_key_order_is_env_then_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings._real(), "anthropic_api_key", SecretStr("settings-key"))
    assert anthropic_client_kwargs() == {"api_key": "settings-key"}
    monkeypatch.setenv("ANTHROPIC_API_KEY", _KEY)
    assert anthropic_client_kwargs() == {"api_key": _KEY}


@pytest.mark.parametrize("blank_key", [None, "", "  "])
def test_with_neither_it_refuses_naming_both_remedies(
    blank_key: str | None, monkeypatch: pytest.MonkeyPatch,
) -> None:
    if blank_key is not None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", blank_key)
    with pytest.raises(MissingAnthropicCredentialError) as caught:
        anthropic_client_kwargs()
    assert isinstance(caught.value, MissingAPIKeyError)
    message = str(caught.value)
    assert "ANTHROPIC_PROFILE" in message
    assert "ANTHROPIC_API_KEY" in message
    assert "ant auth login" in message
    assert not anthropic_credential_present()


def test_a_shared_profile_with_no_key_still_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", "default")
    with pytest.raises(MissingAnthropicCredentialError):
        anthropic_client_kwargs()


def test_the_refusal_never_carries_a_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", "admin")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "   ")
    with pytest.raises(MissingAnthropicCredentialError) as caught:
        anthropic_client_kwargs()
    assert "admin" not in str(caught.value)


@pytest.mark.parametrize(("env", "present"), [
    # A named profile also has to build a client; see test_anthropic_request_refusal.
    ({"ANTHROPIC_API_KEY": _KEY}, True),
    ({"ANTHROPIC_PROFILE": "default"}, False),
    ({}, False),
])
def test_credential_present(
    env: dict[str, str], present: bool, monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert anthropic_credential_present() is present


def test_old_key_only_helper_is_gone() -> None:
    assert not hasattr(credentials, "require_anthropic_api_key")
