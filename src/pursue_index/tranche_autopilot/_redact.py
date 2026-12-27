"""Secret scrubbing for child-process output (stdlib only).

Kept free of any ``pursue_index`` import so ``scripts/run_gates.py`` can load
it by file path without pulling in the package ``__init__`` (structlog,
settings) or the autopilot package. ``result.py`` re-exports ``redact``.
"""

from __future__ import annotations

import re

__all__ = ["redact"]

# Child output lands in ``steps[].detail``; mask anything shaped like a secret.
# Callers may pass several lines joined by "\n" (so a private key block is seen
# whole). The assignment and bearer patterns allow only spaces and tabs around
# their separator, so they never reach across a line end into the next line.
_SECRETS = re.compile(
    # Only a bare, unquoted "key:" (any case) standing alone as a word is prose,
    # not an assignment. A hyphenated header name (X-Api-Key:), a quoted JSON
    # name ("key":, "x-api-key":), "key=" and compound names such as API_KEY:
    # all still match, and a token-shaped value is caught below either way.
    r"(?i)\b(?!(?<![-\"'])key[ \t]*:)"
    r"([A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*)[\"']?[ \t]*[=:][ \t]*\S+"
    r"|\b(?:sk|pk|rk)-[A-Za-z0-9_-]{12,}"
    r"|(?i:\bbearer[ \t]+\S+)"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|(?<=://)[^/\s:@]+:[^@\s]+(?=@)"
    # Prefixed tokens a child can print: GitHub (git, gh), Voyage, Slack. The
    # lookbehind (not \b) also catches a token glued on after "_", as in
    # "TOKEN_ghp_...".
    r"|(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"
    r"|(?<![A-Za-z0-9])pa-[A-Za-z0-9_-]{30,}"
    r"|(?<![A-Za-z0-9])(?:xox[abeprs]|xapp)-[A-Za-z0-9-]{10,}"
    # Stripe and Google API keys, and Slack incoming-webhook paths.
    r"|(?<![A-Za-z0-9])(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{10,}"
    r"|(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}"
    r"|hooks\.slack\.com/services/[A-Za-z0-9/]+"
    # A JWT; an unsigned one ("alg": "none") ends in a bare "." with no signature.
    r"|(?<![A-Za-z0-9])eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"
    # A PEM or PGP private key up to its END line (or the end of the text).
    r"|-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----[\s\S]*?"
    r"(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|$)"
)


def redact(text: str) -> str:
    """Mask ``NAME_KEY=value``-style assignments and API-key-shaped tokens."""
    return _SECRETS.sub(lambda m: f"{m.group(1)}=<redacted>" if m.group(1) else "<redacted>",
                        text)
