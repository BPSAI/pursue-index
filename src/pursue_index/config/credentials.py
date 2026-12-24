"""Resolve third-party credentials for SDK client construction.

``settings`` reads ``.env`` through pydantic-settings but never exports it to
``os.environ``, so an SDK constructed with no credential only sees the real
process environment. These helpers close that gap: the environment wins when
set, otherwise the settings (``.env``) value is used.

An Anthropic client signs in with a named OAuth profile when one is set, else
with an API key, else it is not built. The profile wins over a key, so a stray
key cannot bill a run in place of the named sign-in.

A named profile that is not on disk refuses when the client is built. A profile
whose token is missing or expired builds a client and refuses at its first
request: send each request through ``refusing_unsigned_profile``. Both refusals are
``MissingAnthropicCredentialError`` without the SDK's text, which names a path.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from typing import Any, TypeVar

from pursue_index.config.settings import settings

# Profile names that do not choose an account: the SDK's fallback and a name
# commonly given to an all-access sign-in. Either counts as no profile.
_SHARED_PROFILES = frozenset({"", "default", "admin"})


class MissingAPIKeyError(RuntimeError):
    """No Anthropic credential is configured."""


class MissingAnthropicCredentialError(MissingAPIKeyError):
    """Neither a named Anthropic profile nor an API key resolved, or the named
    profile could not sign in. Names the variables only, never a value."""


_NO_CREDENTIAL = (
    "no Anthropic credential is configured, so no client was built (given none, "
    "the SDK would look for credentials of its own and could bill an account "
    "nobody chose). Fix: set ANTHROPIC_PROFILE (settings.anthropic_profile) to a "
    "named profile signed in with `ant auth login --profile <name>`, or set "
    "ANTHROPIC_API_KEY (settings.anthropic_api_key), in the environment or .env. "
    "There is no bypass; a shared profile name does not count."
)

_PROFILE_NOT_SIGNED_IN = (
    "the Anthropic profile named by ANTHROPIC_PROFILE is not signed in: a profile "
    "that is not on disk refuses when the client is built, and one whose token is "
    "missing or expired refuses at the first request, so no request was sent. "
    "Fix: run `ant auth login --profile <name>` for that profile, or unset "
    "ANTHROPIC_PROFILE to fall back to ANTHROPIC_API_KEY. There is no bypass."
)


def _profile_from(value: str | None) -> str | None:
    name = (value or "").strip()
    return None if name.casefold() in _SHARED_PROFILES else name


def anthropic_profile() -> str | None:
    """The named Anthropic profile: process environment first, then settings/.env.

    A shared or blank name at either level falls through to the next, so a
    shared name in the environment does not hide a named one in ``.env``.
    Returns ``None`` when neither level names one.
    """
    return (
        _profile_from(os.environ.get("ANTHROPIC_PROFILE"))
        or _profile_from(settings.anthropic_profile)
    )


def anthropic_api_key() -> str | None:
    """The Anthropic key: process environment first, then settings/.env.

    Returns ``None`` when neither has one. Do not hand that to the SDK, which
    then looks for credentials itself; use ``anthropic_client_kwargs``.
    """
    return (
        os.environ.get("ANTHROPIC_API_KEY")
        or settings.anthropic_api_key.get_secret_value()
        or None
    )


def anthropic_client_kwargs() -> dict[str, str]:
    """The credential argument for ``anthropic.Anthropic``.

    ``{"profile": name}`` for a named profile, else ``{"api_key": key}``, else
    ``MissingAnthropicCredentialError``.
    """
    profile = anthropic_profile()
    if profile:
        return {"profile": profile}
    key = anthropic_api_key()
    if key and key.strip():
        return {"api_key": key}
    raise MissingAnthropicCredentialError(_NO_CREDENTIAL)


def anthropic_credential_present(env: Mapping[str, str] | None = None) -> bool:
    """Whether a client could be given a credential (a named profile or a key).

    With ``env``, only that mapping is read (no settings/.env fallback).
    """
    if env is not None and env is not os.environ:
        key = env.get("ANTHROPIC_API_KEY") or ""
        return bool(_profile_from(env.get("ANTHROPIC_PROFILE")) or key.strip())
    try:
        anthropic_client_kwargs()
    except MissingAPIKeyError:
        return False
    return True


def build_anthropic_client(factory: Callable[..., Any], **options: Any) -> Any:
    """``factory(**anthropic_client_kwargs(), **options)``.

    The SDK raises ``CredentialsError`` at construction when the named profile
    is not on disk. That becomes ``MissingAnthropicCredentialError`` without the
    SDK's text or cause, which can name a file path. A missing or expired token
    passes here and fails at the first request; see ``refusing_unsigned_profile``.
    """
    credential = anthropic_client_kwargs()
    return refusing_unsigned_profile(lambda: factory(**credential, **options))


_T = TypeVar("_T")


def refusing_unsigned_profile(send: Callable[[], _T]) -> _T:
    """``send()``, with the SDK's ``CredentialsError`` raised as
    ``MissingAnthropicCredentialError``.

    Send each request (and build each client) through it. The SDK's text,
    cause and context are dropped: they can name a token file path, and a
    caller may write the error into a record. The refusal is raised outside
    the ``except`` block so that no ``__context__`` is attached.
    """
    try:
        return send()
    except Exception as exc:
        if not _is_sdk_credentials_error(exc):
            raise
    raise MissingAnthropicCredentialError(_PROFILE_NOT_SIGNED_IN) from None


def _is_sdk_credentials_error(exc: Exception) -> bool:
    try:
        import anthropic
    except ImportError:
        return False
    credentials_error = getattr(anthropic, "CredentialsError", None)
    return isinstance(credentials_error, type) and isinstance(exc, credentials_error)
