"""Resolve third-party credentials for SDK client construction.

``settings`` reads ``.env`` through pydantic-settings but never exports it to
``os.environ``, so an SDK constructed with no credential only sees the real
process environment. These helpers close that gap: the environment wins when
set, otherwise the settings (``.env``) value is used.

An Anthropic client signs in with a named OAuth profile when one is set, else
with an API key, else it is not built. The profile wins over a key, so a stray
key cannot bill a run in place of the named sign-in.

A named profile that is not on disk refuses when the client is built. A profile
whose login is missing, has ended or cannot be refreshed builds a client and
refuses at its first request: send each request through
``refusing_unsigned_profile``. Every such refusal is
``MissingAnthropicCredentialError`` without the SDK's text, which can name a path.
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
    """No Anthropic credential is configured.

    ``never_sent``: the refusal came before any request was sent, so it was not
    billed (``api_billing.was_unread`` reads it).
    """

    never_sent = True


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
    "the Anthropic profile named by ANTHROPIC_PROFILE could not sign in: its "
    "login is missing, has ended, or could not be refreshed, so no request was "
    "sent. Fix: run `ant auth login --profile <name>` for that profile, or unset "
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

    With ``env``, only that mapping is read (no settings/.env fallback). A named
    profile counts only if an SDK client builds with it (no request is sent), so
    a profile with no config on disk, or no SDK installed, counts as absent. A
    key is not checked against anything.
    """
    if env is not None and env is not os.environ:
        profile = _profile_from(env.get("ANTHROPIC_PROFILE"))
        if profile:
            return _profile_builds_a_client({"profile": profile})
        return bool((env.get("ANTHROPIC_API_KEY") or "").strip())
    try:
        credential = anthropic_client_kwargs()
    except MissingAPIKeyError:
        return False
    return "profile" not in credential or _profile_builds_a_client(credential)


_WORKS_TIMEOUT_SECONDS = 10.0

_NOT_SIGNED_IN = (
    "the Anthropic profile is not signed in: its login is missing, has ended, or "
    "could not be refreshed, so OCR would fail card by card. Fix: run "
    "`ant auth login --profile <name>`, or unset ANTHROPIC_PROFILE to use "
    "ANTHROPIC_API_KEY. There is no bypass."
)
_REJECTED = (
    "Anthropic rejected the credential (401/403): the key or sign-in is invalid, "
    "revoked or not permitted. Fix: sign in again with "
    "`ant auth login --profile <name>`, or set a valid ANTHROPIC_API_KEY. "
    "There is no bypass."
)
_UNREACHABLE = (
    "Anthropic could not be reached to check the credential (connection error or "
    "timeout), so OCR spend is refused rather than assumed to work. Fix: check "
    "the network and retry. There is no bypass."
)
_UNVERIFIED = (
    "the Anthropic credential could not be checked (the SDK is missing, or the "
    "client could not be built or answered unexpectedly). Fix: install the "
    "anthropic package and confirm the profile or key. There is no bypass."
)


def _failure_cause(exc: BaseException) -> str:
    """A path-free refusal for ``exc``; the SDK's own text is never used."""
    names = {klass.__name__ for klass in type(exc).__mro__}
    if names & {"AuthenticationError", "PermissionDeniedError"}:
        return _REJECTED
    if "APIConnectionError" in names:
        return _UNREACHABLE
    return _UNVERIFIED


def anthropic_credential_works(
    env: Mapping[str, str] | None = None,
    *,
    client_factory: Callable[..., Any] | None = None,
) -> str | None:
    """Whether the credential authenticates: ``None`` when it does, else a path-free cause.

    ``None`` on success and a non-empty string on failure, so a failure is
    truthy and success is falsy: ``if anthropic_credential_works(...)`` means
    "refused".

    Resolves the credential as ``anthropic_credential_present`` does, then sends
    ONE free request (``client.models.list(limit=1)``, no retries, 10 s timeout)
    through ``refusing_unsigned_profile``. The failure string names the cause
    (not signed in, rejected 401/403, unreachable) and never carries SDK text.
    ``client_factory`` replaces ``anthropic.Anthropic`` (tests; no network).
    """
    try:
        if env is not None and env is not os.environ:
            profile = _profile_from(env.get("ANTHROPIC_PROFILE"))
            key = (env.get("ANTHROPIC_API_KEY") or "").strip()
            if profile:
                credential = {"profile": profile}
            elif key:
                credential = {"api_key": key}
            else:
                raise MissingAnthropicCredentialError(_NO_CREDENTIAL)
        else:
            credential = anthropic_client_kwargs()
        factory = client_factory
        if factory is None:
            import anthropic

            factory = anthropic.Anthropic
        client = refusing_unsigned_profile(
            lambda: factory(
                **credential, max_retries=0, timeout=_WORKS_TIMEOUT_SECONDS
            )
        )
        try:
            refusing_unsigned_profile(lambda: client.models.list(limit=1))
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()
    except MissingAnthropicCredentialError as exc:
        return _NO_CREDENTIAL if str(exc) == _NO_CREDENTIAL else _NOT_SIGNED_IN
    except Exception as exc:  # noqa: BLE001 - every failure refuses, none echoes
        return _failure_cause(exc)
    return None


def _profile_builds_a_client(credential: dict[str, str]) -> bool:
    try:
        import anthropic
    except ImportError:
        return False
    try:
        client = refusing_unsigned_profile(
            lambda: anthropic.Anthropic(**credential, max_retries=0)
        )
    except Exception:  # noqa: BLE001 - any failure to build counts as absent
        return False
    close = getattr(client, "close", None)
    if callable(close):
        close()
    return True


def build_anthropic_client(factory: Callable[..., Any], **options: Any) -> Any:
    """``factory(**anthropic_client_kwargs(), **options)``.

    A named profile that is not on disk can refuse here, at construction. A
    profile whose login is missing, has ended or cannot be refreshed usually
    builds and refuses at the first request instead; see
    ``refusing_unsigned_profile``. Either way the refusal is
    ``MissingAnthropicCredentialError`` without the SDK's text or cause, which
    can name a file path.
    """
    credential = anthropic_client_kwargs()
    return refusing_unsigned_profile(lambda: factory(**credential, **options))


_T = TypeVar("_T")


def refusing_unsigned_profile(send: Callable[[], _T]) -> _T:
    """``send()``, with the SDK's sign-in failures (``CredentialsError``, and
    ``WorkloadIdentityError`` from a refresh that has no refresh token, cannot
    connect or is refused) raised as ``MissingAnthropicCredentialError``.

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
    """Whether ``exc`` is an SDK sign-in failure.

    When ``WorkloadIdentityError`` cannot be imported, fail closed: an
    exception is still a sign-in failure if its class or one of its bases is
    named ``WorkloadIdentityError``, or its class lives in the SDK's
    ``anthropic.lib.credentials`` package, since its text can name a file path.
    """
    try:
        import anthropic
    except ImportError:
        return False
    kinds = [getattr(anthropic, "CredentialsError", None)]
    try:
        from anthropic.lib.credentials import WorkloadIdentityError
    except (ImportError, AttributeError):
        return any(
            isinstance(kind, type) and isinstance(exc, kind) for kind in kinds
        ) or any(
            klass.__name__ == "WorkloadIdentityError"
            or klass.__module__.startswith("anthropic.lib.credentials")
            for klass in type(exc).__mro__
        )
    kinds.append(WorkloadIdentityError)
    return any(isinstance(kind, type) and isinstance(exc, kind) for kind in kinds)
