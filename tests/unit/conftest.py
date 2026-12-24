"""Fixtures shared by the unit tests: no-network name resolution and an SDK profile on disk."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from pursue_index.config import settings

PUBLIC_IP = "93.184.216.34"


@pytest.fixture()
def dns(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Name resolution without a network: ``{host: ip}``; any unlisted host gets a public IP."""
    table: dict[str, str] = {}

    def fake_getaddrinfo(host, port=None, *args, **kwargs):
        ip = table.get(str(host), PUBLIC_IP)
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, port or 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    return table


@pytest.fixture()
def profile_on_disk(tmp_path_factory: pytest.TempPathFactory,
                    monkeypatch: pytest.MonkeyPatch) -> str:
    """A throwaway SDK config directory holding a config for ``test-profile``,
    so a client builds with that profile (it has no token; no request is sent)."""
    config_dir = tmp_path_factory.mktemp("sdk-config")
    (config_dir / "configs").mkdir()
    config = config_dir / "configs" / "test-profile.json"
    config.write_text(json.dumps({"authentication": {"type": "user_oauth"}}))
    config.chmod(0o600)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(config_dir))
    return "test-profile"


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
