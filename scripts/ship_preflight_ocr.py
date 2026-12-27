#!/usr/bin/env python3
"""Refuse-before-spend OCR preflight for the ship-tranche runbook.

Checked in so the runbook runs a fixed script rather than granting inline
``python -c``. Checks the engine and concurrency the OCR step will use --
``--engine``/``--concurrency`` when given, else the same environment
variables ``pursue ingest run`` resolves (``PURSUE_OCR_ENGINE``,
``PURSUE_OCR_LLM_CONCURRENCY``) -- so a stale environment is refused.
The credential check sends one free authenticated request, so a signed-out,
rejected or unreachable credential is refused before spend.
Exits 0 when the operated methodology is satisfied, 1 otherwise.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from pursue_index.config.credentials import anthropic_credential_works
from pursue_index.release.ship import preflight_ocr


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    client_factory: Callable[..., Any] | None = None,
) -> int:
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", default=None)
    parser.add_argument("--concurrency", type=int, default=None)
    args = parser.parse_args(argv)
    raw = env.get("PURSUE_OCR_LLM_CONCURRENCY", "")
    credential_problem = anthropic_credential_works(env, client_factory=client_factory)
    result = preflight_ocr(
        engine=args.engine or env.get("PURSUE_OCR_ENGINE"),
        concurrency=args.concurrency if args.concurrency is not None else (int(raw) if raw.isascii() and raw.isdigit() else None),
        anthropic_credential_present=True if credential_problem is None else credential_problem,
    )
    print(result)
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
