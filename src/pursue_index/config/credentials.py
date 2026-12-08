"""Resolve third-party API keys for SDK client construction.

``settings`` reads ``.env`` through pydantic-settings but never exports it to
``os.environ``, so an SDK constructed with no ``api_key`` only sees the real
process environment. These helpers close that gap: the environment wins when
set, otherwise the settings (``.env``) value is used.
"""

from __future__ import annotations

import os

from pursue_index.config.settings import settings


def anthropic_api_key() -> str | None:
    """The Anthropic key: process environment first, then settings/.env.

    Returns ``None`` when neither has one. Do not hand that to the SDK, which
    then looks for credentials itself; use ``require_anthropic_api_key``.
    """
    return (
        os.environ.get("ANTHROPIC_API_KEY")
        or settings.anthropic_api_key.get_secret_value()
        or None
    )


class MissingAPIKeyError(RuntimeError):
    """No Anthropic key is configured."""


def require_anthropic_api_key() -> str:
    """The configured Anthropic key, or ``MissingAPIKeyError``."""
    key = anthropic_api_key()
    if key is None or not key.strip():
        raise MissingAPIKeyError(
            "no Anthropic API key is configured: set ANTHROPIC_API_KEY in the "
            "environment or in .env (settings.anthropic_api_key); no client was built"
        )
    return key
