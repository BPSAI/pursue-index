"""Keys and gates for the operator-attended paid CLIs.

A paid run (``embed run``, ``transcribe run --live-smoke``) must:

* get its provider key from the OS keyring (service ``pursue``, one user per
  provider), falling back to the process environment. Nothing else is read:
  never a ``.env`` file, ``settings``, or argv;
* carry ``--approval``, the URL of a comment on a BPSAI issue or pull request
  that records the go-ahead for the run;
* carry a usable ``--cost-cap-usd``;
* stay at or under ``PAID_RUN_MAX_CAP_USD`` when the key came from the keyring.
  A larger run is run by the operator from their own shell, with an env key.

Every error here names where to look and what to do; none contains a value.
This module is a leaf: stdlib, ``keyring`` and the cap check only.
"""

from __future__ import annotations

import os
import re

import keyring

from pursue_index.cli.cost_cap import is_usable_cap

KEYRING_SERVICE = "pursue"
PAID_RUN_MAX_CAP_USD = 5.0

APPROVAL_URL = re.compile(
    r"^https://github\.com/BPSAI/[A-Za-z0-9_.-]+/(issues|pull)/\d+#issuecomment-\d+$"
)


class PaidRunKeyMissingError(Exception):
    """No key in the keyring or the environment. Nothing was sent."""

    never_sent = True


class PaidRunRefusedError(Exception):
    """A paid run refused before any key use or network call."""

    never_sent = True


def _from_keyring(user: str) -> str | None:
    """The keyring entry, or ``None`` when absent, unreadable, or no backend."""
    try:
        value = keyring.get_password(KEYRING_SERVICE, user)
    except Exception:  # KeyringError, no backend, or a locked/unavailable store
        return None
    return value or None


def resolve_key(user: str, env_name: str) -> tuple[str, str]:
    """``(key, source)``, with ``source`` ``"keyring"`` or ``"env"``.

    The keyring wins; the environment is the fallback. Raises
    ``PaidRunKeyMissingError`` (message names the service, user, variable and
    fix, never a value) when neither has one.
    """
    value = _from_keyring(user)
    if value:
        return value, "keyring"
    value = os.environ.get(env_name)
    if value:
        return value, "env"
    raise PaidRunKeyMissingError(
        f"no {user} key: not in the keyring (service {KEYRING_SERVICE!r}, user {user!r}) "
        f"and {env_name} is not set. Fix: python -m keyring set {KEYRING_SERVICE} {user}, "
        f"or export {env_name}."
    )


def check_paid_run(approval: str | None, cap_usd: float | None, key_source: str) -> None:
    """Raise ``PaidRunRefusedError`` unless the run may go ahead."""
    if not approval or not APPROVAL_URL.fullmatch(approval):
        raise PaidRunRefusedError(
            "refused: a paid run needs --approval, the URL of a BPSAI issue or pull-request "
            "comment recording the go-ahead (https://github.com/BPSAI/<repo>/issues/<n>"
            "#issuecomment-<id>); none valid was given. Nothing was sent. "
            "Fix: pass --approval <comment url>."
        )
    if cap_usd is None or not is_usable_cap(cap_usd):
        raise PaidRunRefusedError(
            "refused: a paid run needs --cost-cap-usd, a finite amount above 0 in USD, so the "
            f"spend is bounded; got {cap_usd}. Nothing was sent. Fix: pass --cost-cap-usd <usd>."
        )
    if key_source == "keyring" and cap_usd > PAID_RUN_MAX_CAP_USD:
        raise PaidRunRefusedError(
            f"refused: the key came from the keyring, which allows at most "
            f"${PAID_RUN_MAX_CAP_USD:.2f} per run; the cap is ${cap_usd:.2f}. A run above "
            f"${PAID_RUN_MAX_CAP_USD:.2f} is run by the operator from their own shell. "
            "Nothing was sent. Fix: lower --cost-cap-usd."
        )
