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
