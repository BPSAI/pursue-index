"""Fixtures shared by the unit tests: no-network name resolution and an SDK profile on disk."""

from __future__ import annotations

import json
import socket

import pytest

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
