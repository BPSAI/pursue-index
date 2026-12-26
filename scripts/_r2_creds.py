"""R2 client construction and the missing-credentials outcome for ``r2_archive_assets.py``.

Imported by ``r2_archive_assets.py`` after its bootstrap; ``make_r2_client`` stays
importable from there (other scripts import it by that path).
"""

from __future__ import annotations

import os
import sys
from typing import Any

from _r2_run_state import staleness_outcome
from _r2_scope import is_scoped

# The account id may come under any of these names, tried in this order. All three
# name the same primary account: pursue_index.storage.contract treats R2_ACCOUNT_ID and
# PURSUE_CF_ACCOUNT_ID as one, and the ingest helpers build this endpoint from R2_ACCOUNT_ID.
ACCOUNT_ID_KEYS = ("CF_ACCOUNT_ID", "PURSUE_CF_ACCOUNT_ID", "R2_ACCOUNT_ID")
_CREDS_HINT = (
    "CF_ACCOUNT_ID (or PURSUE_CF_ACCOUNT_ID or R2_ACCOUNT_ID), "
    "R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY"
)


def make_r2_client() -> Any:
    """boto3 client for R2's S3-compatible endpoint, or None on no creds."""
    try:
        import boto3  # type: ignore[import-untyped]
    except ImportError:
        print("[r2-archive] boto3 not installed", file=sys.stderr)
        return None
    # GH Actions secrets use CF_ACCOUNT_ID (per the workflow's env block); the
    # operator's local env uses PURSUE_CF_ACCOUNT_ID or R2_ACCOUNT_ID (the name the
    # ingest helpers and the storage contract read). Accept any, so the same script
    # works in every context without renaming a production secret.
    aid = next((os.environ[k] for k in ACCOUNT_ID_KEYS if os.environ.get(k)), None)
    akid = os.environ.get("R2_ACCESS_KEY_ID")
    sak = os.environ.get("R2_SECRET_ACCESS_KEY")
    if not (aid and akid and sak):
        print(f"[r2-archive] credentials not set; need {_CREDS_HINT}")
        return None
    return boto3.client(
        "s3",
        endpoint_url=f"https://{aid}.r2.cloudflarestorage.com",
        aws_access_key_id=akid,
        aws_secret_access_key=sak,
        region_name="auto",
    )


def no_credentials(args) -> int:
    """No R2 client. The weekly full-hash, a scoped run and ``--require-credentials``
    fail closed; every other caller warns and skips."""
    if args.full_hash or args.require_credentials or is_scoped(args):
        why = "--full-hash" if args.full_hash else "this run (scoped or --require-credentials)"
        print(
            f"[r2-archive] ERROR: R2 credentials are required for {why} ({_CREDS_HINT}) and "
            "boto3 must be installed; a pass that cannot archive must not look like a pass.",
            file=sys.stderr,
        )
        return 1
    print(
        "[r2-archive] WARNING: R2 credentials not set (or boto3 missing); "
        "skipping the archive step.",
        file=sys.stderr,
    )
    return staleness_outcome(args)
