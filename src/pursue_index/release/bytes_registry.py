"""Is ``data/asset-bytes-registry.jsonl`` usable whole, and the WARN when it is not.

The registry is written by the backup archive, and the operator ruled that
backup state never blocks shipping. A builder that derives a payload from it
asks :func:`registry_problem` first; on a problem it calls
:func:`warn_unavailable`, keeps its committed payload (or writes an empty
one) and exits 0. One malformed line makes the whole file unusable: dropping
only that line could drop a card's newest row and let an older one stand in
as current. The site's own reader is ``web/scripts/_bytes_registry.mjs``.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

__all__ = ["REGISTRY_NAME", "parse_registry", "registry_lines", "registry_problem", "warn_unavailable"]

REGISTRY_NAME = "data/asset-bytes-registry.jsonl"


def registry_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield ``(physical line number, line)`` for each non-blank line, splitting on ``\\n`` only.

    JSON allows U+2028, U+2029, U+0085, a bare carriage return and other
    separators raw inside a string, so ``str.splitlines()`` and text-mode
    universal newlines would cut a row in two. The site reader splits the same
    way. Stdlib only: the scripts load this file by path.
    """
    for number, line in enumerate(text.split("\n"), 1):
        if line.strip():
            yield number, line


def parse_registry(path: Path) -> tuple[list[dict[str, Any]] | None, str | None]:
    """``(rows, None)``, or ``(None, problem)`` when the registry is unusable whole.

    Lines split on a newline only, as the site reader does, so a bare carriage
    return gives the same line numbers on both sides.
    """
    if not path.is_file():
        return None, "the file is missing"
    rows: list[dict[str, Any]] = []
    for number, line in registry_lines(path.read_bytes().decode("utf-8")):
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            return None, f"line {number} is not valid JSON ({exc.msg})"
        if not isinstance(value, dict):
            return None, f"line {number} is not a JSON object"
        rows.append(value)
    return rows, None


def registry_problem(path: Path) -> str | None:
    """Why the registry at ``path`` cannot be read whole, or ``None`` if it can."""
    return parse_registry(path)[1]


def warn_unavailable(problem: str, skipped: str,
                     env: Mapping[str, str] | None = None) -> None:
    """Print one ``WARN:`` line, plus a ``::warning`` annotation under Actions."""
    env = os.environ if env is None else env
    message = (f"{REGISTRY_NAME} unavailable ({problem}): {skipped}. "
               "The backup archive writes this file; not a ship blocker")
    print(f"WARN: {message}", flush=True)
    if env.get("GITHUB_ACTIONS") == "true":
        print(f"::warning title=backup registry::{message}", flush=True)
