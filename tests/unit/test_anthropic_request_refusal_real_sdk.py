"""The real SDK, given a profile that cannot sign in, refuses without SDK text.

These tests build ``anthropic.Anthropic`` against a throwaway config directory
and a closed local port (or a loopback stub that refuses the token refresh),
and refuse any other socket connection, so nothing leaves the machine. The
fakes that raise from ``messages.create`` are in
``test_anthropic_request_refusal``.
"""

from __future__ import annotations

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import anthropic
import pytest

from pursue_index.anthropic_client import PageClient
from pursue_index.config.credentials import (
    MissingAnthropicCredentialError,
    build_anthropic_client,
)
from tests.unit.test_anthropic_request_refusal import (
    _EXPIRED,
    _PROFILE,
    _REQUEST,
    _assert_is_the_refusal,
    _write_login,
)

_CLOSED_PORT = "http://127.0.0.1:9"
_REAL_CONNECT = socket.socket.connect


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


def _only_loopback(attempted: list[Any]) -> None:
    assert all(addr[0] in ("127.0.0.1", "::1") for addr in attempted), attempted


def _refusal_from_first_request(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                base_url: str = _CLOSED_PORT) -> BaseException:
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    client = build_anthropic_client(anthropic.Anthropic, base_url=base_url, max_retries=0)
    with pytest.raises(MissingAnthropicCredentialError) as caught:
        PageClient(client).messages.create(**_REQUEST)
    _assert_no_path(caught.value, tmp_path)
    return caught.value


def test_real_sdk_expired_token_whose_refresh_cannot_connect_refuses(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_login(tmp_path, dict(_EXPIRED))
    _refusal_from_first_request(tmp_path, monkeypatch)
    assert sdk_home, "the refresh was attempted"
    _only_loopback(sdk_home)


class _TokenEndpoint(BaseHTTPRequestHandler):
    """Answers every request 400, as a token endpoint refusing the refresh grant."""

    paths: ClassVar[list[str]] = []

    def do_POST(self) -> None:  # noqa: N802 - the handler's required name
        type(self).paths.append(self.path)
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.dumps({"error": "invalid_grant"}).encode()
        self.send_response(400)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: Any) -> None:
        return None


def test_real_sdk_refresh_refused_by_the_token_endpoint_refuses(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _TokenEndpoint)
    _TokenEndpoint.paths = []
    stub = server.server_address[:2]

    def connect(self: socket.socket, address: Any) -> None:
        sdk_home.append(address)
        if tuple(address[:2]) != stub:
            raise OSError("network disabled in this test")
        _REAL_CONNECT(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        _write_login(tmp_path, dict(_EXPIRED))
        _refusal_from_first_request(
            tmp_path, monkeypatch, base_url=f"http://127.0.0.1:{stub[1]}",
        )
    finally:
        server.shutdown()
        server.server_close()
    assert _TokenEndpoint.paths, "the refresh grant reached the stub"
    assert all("/oauth/" in path for path in _TokenEndpoint.paths), "no message was sent"
    _only_loopback(sdk_home)


def test_real_sdk_expired_token_without_a_refresh_token_refuses(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The SDK's own text for this case names the credentials file."""
    _write_login(tmp_path, {"access_token": "expired-access", "expires_at": 1_000_000_000})
    refusal = _refusal_from_first_request(tmp_path, monkeypatch)
    assert "credentials" not in str(refusal).replace("Anthropic credential", "")
    assert sdk_home == []


def test_real_sdk_a_stray_key_loses_to_a_profile_without_a_token(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    canary = "canary-key-never-sent"
    monkeypatch.setenv("ANTHROPIC_API_KEY", canary)
    _write_login(tmp_path, None)
    refusal = _refusal_from_first_request(tmp_path, monkeypatch)
    assert canary not in str(refusal)
    assert sdk_home == [], "nothing was sent with the key"
