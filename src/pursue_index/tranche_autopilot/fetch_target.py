"""Whether the checkout is the repo the freshness recheck fetches.

The fetch target is a slug the autopilot is given (``child_env.INDEX_SLUG``
unless its config or CLI says otherwise), never one read from git config.
This module only refuses: a GitHub ``origin`` naming another repo, a local
``insteadOf`` that would rewrite the fetch URL, or a local ``http.*`` or
``credential.*`` key that applies to it (a proxy, TLS or header setting, or a
credential helper that could run code) means the checkout is not the index or
its config is redirecting or reshaping the fetch, so the run stops.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from pursue_index.tranche_autopilot.child_env import fetch_url
from pursue_index.tranche_autopilot.gitops import (
    GitError,
    local_credential_keys,
    local_http_keys,
    local_url_rewrites,
)
from pursue_index.tranche_autopilot.result import repo_slug
from pursue_index.tranche_autopilot.runner import Runner
from pursue_index.tranche_autopilot.urlmatch import config_url_applies

__all__ = ["fetch_target_problem", "valid_slug"]

# The userinfo of a URL inside a config key: from "://" to the LAST "@" before
# any whitespace. A password may contain "@", and a free-text key may even
# carry a raw "/" there; masking a path that holds an "@" too is the safe side.
_USERINFO_RE = re.compile(r"(://)\S*@")

_SLUG = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def valid_slug(slug: str) -> bool:
    """``owner/name`` with neither part ``.``, ``..`` or only dots."""
    if not _SLUG.fullmatch(slug) or ".." in slug:
        return False
    return all(part.strip(".") for part in slug.split("/"))


def fetch_target_problem(runner: Runner, repo: Path, expected: str,
                         origin: str | None, *, env: Mapping[str, str]) -> str | None:
    """Why fetching ``expected`` into this checkout must be refused, or ``None``.

    ``origin`` is the checkout's ``origin`` URL (``gitops.origin_url``), read
    by the caller so the same value can drive anything else it reports. ``env``
    is the git child's environment (``child_env.git_env``).
    """
    found = repo_slug(origin) if origin else None
    if found is not None and found.casefold() != expected.casefold():
        return (f"origin names {found}, not the index {expected}: this checkout is not "
                "the index (set --expected-repo to promote another one)")
    try:
        rewrites = local_url_rewrites(runner, repo, env=env)
        http_keys = local_http_keys(runner, repo, env=env)
        credential_keys = local_credential_keys(runner, repo, env=env)
    except GitError as exc:
        return f"cannot read the checkout's fetch config: {_redact(str(exc))}"
    target = fetch_url(expected)
    # An empty prefix matches every URL (git prepends the base); a blank one is
    # refused too, failing closed.
    hits = sorted(_redact(key) for key, prefix in rewrites
                  if not prefix.strip() or target.startswith(prefix))
    if hits:
        return (f"the checkout's config rewrites the fetch URL of {expected} "
                f"({', '.join(hits)}); remove the insteadOf to run the autopilot")
    for section, keys in (("http", http_keys), ("credential", credential_keys)):
        applied = sorted(_redact(key) for key in keys
                         if _scoped_key_applies(section, key, target))
        if applied:
            return (f"the checkout's config sets {section} options for the fetch of "
                    f"{expected} ({', '.join(applied)}); remove them to run the autopilot")
    return None


def _redact(key: str) -> str:
    """``key`` with any URL userinfo (``user:token@``) masked, for messages: the
    refusal lands in the result JSON and logs."""
    return _USERINFO_RE.sub(r"\1***@", key)


def _scoped_key_applies(section: str, key: str, target: str) -> bool:
    """``<section>.<var>`` applies to every URL; ``<section>.<url>.<var>`` to
    the URLs git matches it against (URL-specific http keys win over the
    fetch's ``-c`` ones, and a credential helper can run code)."""
    config_url = key[len(section) + 1:].rpartition(".")[0]
    return not config_url or config_url_applies(config_url, target)
