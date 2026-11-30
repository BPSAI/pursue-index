"""Operator verdicts the byte-drift gate reads (read only; the file is never written).

``web/src/data/verdict-bundle.json`` holds, per card, the operator's verdict on one
exact byte change (``pre_byte_sha256`` -> ``post_byte_sha256``). A drift pair is
covered only when a verdict names that exact card and both hashes.

The bundle under ``web/src/data/`` is published data by design: the same file the site
builds ``/altered/`` from, committed and changed only through a reviewed pull request.
That review is its trust boundary, as for the byte-change dispositions file.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

SUPPORTED_SCHEMA_VERSION = 2


def add_verdict_bundle_arg(parser: argparse.ArgumentParser, default: Path) -> None:
    """The ``--verdict-bundle`` option of the byte-drift gate."""
    parser.add_argument(
        "--verdict-bundle",
        type=Path,
        default=default,
        help="Curate verdict bundle (read only). With --fail-on-drift, a drift pair is "
        "covered when a verdict names that exact card, old sha and new sha.",
    )


class VerdictBundleError(Exception):
    """The verdict bundle is unreadable or of an unsupported schema."""


def load_verdicts(path: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Verdicts keyed ``(card_id, pre sha, post sha)``; a missing file yields none.

    Anything malformed, or any schema version other than 2, raises ``VerdictBundleError``
    so the gate fails closed instead of covering drift by accident."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise VerdictBundleError(f"verdict bundle {path} is unreadable: {exc}") from exc
    if not isinstance(data, dict):
        raise VerdictBundleError(f"verdict bundle {path} is not a JSON object")
    version = data.get("bundle_schema_version")
    if version != SUPPORTED_SCHEMA_VERSION or isinstance(version, bool):
        raise VerdictBundleError(
            f"verdict bundle {path} has bundle_schema_version {version!r}; "
            f"only {SUPPORTED_SCHEMA_VERSION} is supported"
        )
    raw = data.get("verdicts")
    if not isinstance(raw, dict):
        raise VerdictBundleError(f"verdict bundle {path} has no 'verdicts' object")
    out: dict[tuple[str, str, str], dict[str, Any]] = {}
    for card_id, v in raw.items():
        if not isinstance(v, dict):
            raise VerdictBundleError(f"verdict bundle {path}: verdict for {card_id} is not an object")
        pre, post = v.get("pre_byte_sha256"), v.get("post_byte_sha256")
        if not isinstance(pre, str) or not isinstance(post, str):
            raise VerdictBundleError(f"verdict bundle {path}: verdict for {card_id} lacks its sha256 pair")
        out[(card_id, pre, post)] = v
    return out


def _cmd(value) -> str:
    """Escape a bundle value for a log line (``%``, CR, LF, as GitHub Actions workflow
    commands require), so a value can never end the line and start a command of its own."""
    return str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def covered_line(card_id: str, old: str, new: str, verdict: dict[str, Any]) -> str:
    """The log line for one drift pair an /altered verdict covers."""
    return (
        f"[r2-archive] covered by /altered verdict: {_cmd(card_id)} {old[:12]} -> {new[:12]} "
        f"({_cmd(verdict.get('category'))}, {_cmd(verdict.get('verdict'))}, "
        f"decided {_cmd(str(verdict.get('decided_at', ''))[:10])})"
    )


def print_accepted_summary(accepted: list[tuple[str, dict[str, Any]]]) -> None:
    """How many drift pairs an /altered verdict accepted, by verdict value and category;
    a ``::notice::`` names each card accepted on a verdict other than false_positive."""

    def tally(field: str) -> str:
        counts = Counter(_cmd(v.get(field)) for _, v in accepted)
        return ", ".join(f"{k}={counts[k]}" for k in sorted(counts))

    line = f"[r2-archive] accepted by /altered verdict pair: {len(accepted)}"
    if accepted:
        line += f" (verdict: {tally('verdict')}; category: {tally('category')})"
    print(line)
    for card_id, v in accepted:
        if v.get("verdict") != "false_positive":
            print(
                f"::notice::byte drift on {_cmd(card_id)} accepted on a /altered verdict of "
                f"{_cmd(v.get('verdict'))} ({_cmd(v.get('category'))})"
            )
