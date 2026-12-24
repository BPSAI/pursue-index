"""A profile that cannot sign in refuses without SDK text.

A named profile whose login is missing, has ended or cannot be refreshed builds
a client, and the SDK raises ``CredentialsError`` or ``WorkloadIdentityError``
(whose text can name a credentials file path) only when a request is sent.
Each paid client turns either into this module's refusal.

The fakes below raise from ``messages.create``; the real-SDK tests build
``anthropic.Anthropic`` against a throwaway config directory and a closed local
port, and refuse any socket connection, so nothing leaves the machine.
"""

from __future__ import annotations

import importlib.util
import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

import anthropic
import pytest
from PIL import Image
from pydantic import SecretStr

from pursue_index.anthropic_client import PageClient
from pursue_index.clean.qc import judge as qc_judge
from pursue_index.config import settings
from pursue_index.config.credentials import (
    MissingAnthropicCredentialError,
    anthropic_credential_present,
    build_anthropic_client,
    refusing_unsigned_profile,
)
from pursue_index.vision import client as vision_client

_PROFILE = "test-profile"
_SDK_TEXT = "Credentials file not found at /opt/sdk-config/credentials/x.json"
_REQUEST: dict[str, Any] = {
    "model": "m", "max_tokens": 1, "messages": [{"role": "user", "content": "x"}],
}
_CLOSED_PORT = "http://127.0.0.1:9"
_REAL_CONNECT = socket.socket.connect
_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(_SCRIPTS))


def _assert_is_the_refusal(exc: BaseException, *, forbidden: str = _SDK_TEXT) -> None:
    text = str(exc)
    assert "ANTHROPIC_PROFILE" in text
    assert "ant auth login --profile <name>" in text
    assert "missing, has ended, or could not be refreshed" in text
    assert "no request was sent" in text
    assert "There is no bypass." in text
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


# --- An ended login: the SDK's refresh failure is the same refusal ----------

_WORKLOAD_TEXT = (
    "credentials file for profile 'p' must include 'refresh_token': "
    "/opt/sdk-config/credentials/x.json"
)


def _workload_identity_error() -> type[Exception]:
    from anthropic.lib.credentials import WorkloadIdentityError

    return WorkloadIdentityError


@pytest.mark.parametrize("make_error", [
    lambda: anthropic.CredentialsError(_SDK_TEXT),
    lambda: _workload_identity_error()(_WORKLOAD_TEXT),
], ids=["credentials-error", "workload-identity-error"])
def test_both_sdk_sign_in_errors_become_the_refusal(make_error: Any) -> None:
    def send() -> None:
        raise make_error()

    with pytest.raises(MissingAnthropicCredentialError) as caught:
        refusing_unsigned_profile(send)
    _assert_is_the_refusal(caught.value)
    assert "/opt/sdk-config" not in str(caught.value)


def test_an_unrelated_error_is_not_mapped() -> None:
    def send() -> None:
        raise ValueError("other")

    with pytest.raises(ValueError, match="other"):
        refusing_unsigned_profile(send)


def _write_login(
    tmp_path: Path, credentials: dict[str, Any] | None, *, client_id: bool = True,
) -> None:
    """An interactive-login profile; with ``client_id`` its token is refreshed
    on expiry. ``credentials`` is written to the profile's credentials file."""
    authentication: dict[str, Any] = {"type": "user_oauth"}
    if client_id:
        authentication["client_id"] = "test-client"
    for folder, body in (("configs", {"authentication": authentication}),
                         ("credentials", credentials)):
        if body is None:
            continue
        (tmp_path / folder).mkdir(exist_ok=True)
        path = tmp_path / folder / f"{_PROFILE}.json"
        path.write_text(json.dumps(body))
        path.chmod(0o600)


_EXPIRED = {"access_token": "expired-access", "refresh_token": "refresh-me",
            "expires_at": 1_000_000_000}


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


# --- Preflight builds the client --------------------------------------------


def test_preflight_refuses_a_named_profile_with_no_config(
    sdk_home: list[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    assert anthropic_credential_present() is False
    assert anthropic_credential_present({"ANTHROPIC_PROFILE": _PROFILE}) is False
    assert sdk_home == []


def test_preflight_accepts_a_named_profile_that_builds_a_client(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_login(tmp_path, dict(_EXPIRED))
    assert anthropic_credential_present({"ANTHROPIC_PROFILE": _PROFILE}) is True
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    assert anthropic_credential_present() is True
    assert sdk_home == []


def test_preflight_accepts_a_key_without_building_a_client(
    sdk_home: list[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_client(*_: Any, **__: Any) -> Any:
        raise AssertionError("a key-only credential builds no client")

    monkeypatch.setattr(anthropic, "Anthropic", no_client)
    assert anthropic_credential_present({"ANTHROPIC_API_KEY": "k"}) is True
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    assert anthropic_credential_present() is True
    assert sdk_home == []


def test_preflight_counts_a_profile_as_absent_without_the_sdk(
    sdk_home: list[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_login(tmp_path, dict(_EXPIRED))
    monkeypatch.setitem(sys.modules, "anthropic", None)
    assert anthropic_credential_present({"ANTHROPIC_PROFILE": _PROFILE}) is False
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    assert anthropic_credential_present() is False


def test_ship_preflight_script_exits_1_for_a_profile_with_no_config(
    sdk_home: list[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ship_preflight_ocr  # type: ignore[import-not-found]

    argv = ["--engine", "llm-dots", "--concurrency", "48"]
    assert ship_preflight_ocr.main(argv, {"ANTHROPIC_PROFILE": _PROFILE}) == 1
    monkeypatch.setenv("ANTHROPIC_PROFILE", _PROFILE)
    assert ship_preflight_ocr.main(argv) == 1
    assert sdk_home == []


# --- No traceback on the paid paths -----------------------------------------


class _EndedLoginSDK(_RefusingSDK):
    def _create(self, **_: Any) -> Any:
        self.calls += 1
        raise _workload_identity_error()(_WORKLOAD_TEXT)


def test_vision_send_turns_an_ended_login_into_an_unbilled_vision_error() -> None:
    sdk = _EndedLoginSDK()
    with pytest.raises(vision_client.VisionClientError) as caught:
        vision_client._send(sdk, dict(_REQUEST))
    _assert_is_the_refusal(caught.value, forbidden="/opt/sdk-config")
    assert vision_client.refused_unbilled(caught.value)
    assert sdk.calls == 1


def test_an_ended_login_is_not_charged_to_a_page_attempt() -> None:
    from pursue_index.api_billing import AttemptMeter

    sdk = _EndedLoginSDK()
    meter = AttemptMeter(1.0)
    with pytest.raises(MissingAnthropicCredentialError):
        PageClient(sdk).through(meter).messages.create(**_REQUEST)
    assert meter.failed_usd == 0.0
    assert sdk.calls == 1, "not retried"


def test_draft_display_dates_reports_an_ended_login_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    spec = importlib.util.spec_from_file_location(
        "draft_display_dates_refusal", _SCRIPTS / "draft_display_dates.py",
    )
    assert spec and spec.loader
    draft = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(draft)

    sdk = _EndedLoginSDK()
    monkeypatch.setattr(draft, "anthropic_credential_present", lambda: True)
    monkeypatch.setattr(draft, "build_anthropic_client", lambda *_, **__: sdk)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"cards": [{"card_id": "c1", "title": "t"}]}))
    pages = tmp_path / "pages.json"
    pages.write_text(json.dumps([{"card_id": "c1", "page": 1, "text": "x"}]))
    output = tmp_path / "out.jsonl"

    code = draft.main([
        "--manifest", str(manifest), "--pages", str(pages), "--output", str(output),
        "--budget-usd", "1",
    ])
    out, err = capsys.readouterr()
    assert code == 1
    assert "Traceback" not in out + err
    assert "MissingAnthropicCredentialError" in out
    assert "/opt/sdk-config" not in out + err
    assert str(tmp_path / "credentials") not in out + err
    assert not output.exists() or output.read_text() == ""
    assert sdk.calls == 1, "not retried"


def _without_workload_identity_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    monkeypatch.setitem(
        sys.modules, "anthropic.lib.credentials", types.ModuleType("anthropic.lib.credentials")
    )
    with pytest.raises(ImportError):
        from anthropic.lib.credentials import WorkloadIdentityError  # noqa: F401


def _refused_through_the_gate(exc: Exception) -> BaseException:
    def send() -> None:
        raise exc

    with pytest.raises(MissingAnthropicCredentialError) as caught:
        refusing_unsigned_profile(send)
    return caught.value


def test_an_sdk_credentials_error_refuses_even_when_its_class_cannot_be_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without_workload_identity_error(monkeypatch)
    named = type("WorkloadIdentityError", (Exception,), {})
    in_module = type("Other", (Exception,), {"__module__": "anthropic.lib.credentials._workload"})
    subclass = type("Refused", (named,), {})
    for cls in (named, in_module, subclass):
        refusal = _refused_through_the_gate(cls(_SDK_TEXT))
        _assert_is_the_refusal(refusal)
        assert refusal.__cause__ is None
        assert refusal.__context__ is None


def test_an_unrelated_error_is_reraised_unchanged_when_the_class_cannot_be_imported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _without_workload_identity_error(monkeypatch)
    boom = RuntimeError("boom")

    def send() -> None:
        raise boom

    with pytest.raises(RuntimeError) as caught:
        refusing_unsigned_profile(send)
    assert caught.value is boom
