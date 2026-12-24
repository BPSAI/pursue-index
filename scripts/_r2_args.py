"""Argument definitions and defaults for ``r2_archive_assets.py``.

The ``DEFAULT_*`` paths (rooted at the data root, ``pursue_index.paths.repo_root``), the
asset types the registry tracks, and the core and verify flag groups. ``--worklist`` /
``--tranche`` live in ``_r2_scope`` and the drift/verdict flags in their own helpers.
Imported by ``r2_archive_assets.py`` after its bootstrap, which also owns ``_parse_args``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from _r2_drift_out import add_drift_out_arg, add_failed_out_arg
from _r2_run_state import RUN_RECORD_NAME
from _r2_verdict_bundle import add_verdict_bundle_arg

from pursue_index.paths import repo_root

_REPO_ROOT = repo_root()

DEFAULT_MANIFEST = _REPO_ROOT / "data" / "manifests" / "latest.json"
DEFAULT_REGISTRY = _REPO_ROOT / "data" / "asset-bytes-registry.jsonl"
DEFAULT_DISPOSITIONS = _REPO_ROOT / "data" / "byte-change-dispositions.jsonl"
DEFAULT_VERDICT_BUNDLE = _REPO_ROOT / "web" / "src" / "data" / "verdict-bundle.json"
DEFAULT_APPROVED_HOSTS = _REPO_ROOT / "data" / "approved-asset-hosts.json"
DEFAULT_TRANCHE_DIFFS = _REPO_ROOT / "data" / "tranche-diffs"
DEFAULT_SNAPSHOTS = _REPO_ROOT / "data" / "manifests" / "snapshots"
DEFAULT_BUCKET = "pursue-pdfs"
# Every asset type the registry tracks.
ASSET_TYPES = ("PDF", "IMG", "VID", "AUD")


def add_core_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--manifest", type=Path, default=None,
        help="Manifest to read (default: latest.json; with --tranche, that tranche's snapshot).",
    )
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument(
        "--approved-hosts",
        type=Path,
        default=DEFAULT_APPROVED_HOSTS,
        help="JSON list of hosts a redirect may reach besides the manifest's own "
        "(add a CDN host there when the upstream starts redirecting to one).",
    )
    parser.add_argument("--bucket", type=str, default=DEFAULT_BUCKET)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip R2 puts and registry writes; just print what would happen.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Process at most this many cards (testing). 0 = no limit.",
    )
    parser.add_argument(
        "--asset-types",
        type=lambda v: tuple(t.strip().upper() for t in v.split(",") if t.strip()),
        default=ASSET_TYPES,
        help=f"Comma-separated asset types to process (default: {','.join(ASSET_TYPES)}). "
        "The poll lane passes PDF,IMG.",
    )
    parser.add_argument(
        "--pace-seconds", type=float, default=1.0,
        help="Gap between requests to the asset host, HEAD pass included (default 1.0; 0 turns pacing off).",
    )


def add_verify_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--full-hash",
        action="store_true",
        help="Fetch and hash every published asset, whatever HEAD reports. "
        "Requires --max-bytes-per-run. Fails when R2 credentials are missing, as do "
        "scoped runs and --require-credentials; an unscoped run warns and skips.",
    )
    parser.add_argument(
        "--max-bytes-per-run",
        type=int,
        default=None,
        help="Byte budget for --full-hash. Exceeding it fails the run, naming "
        "the cards left unhashed.",
    )
    parser.add_argument(
        "--run-record",
        type=Path,
        default=None,
        help=f"Where a complete --full-hash run is recorded "
        f"(default: {RUN_RECORD_NAME} beside the registry).",
    )
    parser.add_argument(
        "--fail-on-drift",
        action="store_true",
        help="Exit non-zero, after the rows are written, when a card that already "
        "had registry rows now has a different sha (detected by this run, or by any "
        "lane's row appended since the previous complete run), unless a matching "
        "resave-content-verified disposition covers it.",
    )
    parser.add_argument("--dispositions", type=Path, default=DEFAULT_DISPOSITIONS)
    add_verdict_bundle_arg(parser, DEFAULT_VERDICT_BUNDLE)
    add_drift_out_arg(parser)
    add_failed_out_arg(parser)
    parser.add_argument(
        "--gate-marker",
        type=Path,
        default=None,
        help="Where a passing --fail-on-drift run is marked (default: drift-gate-passes.jsonl "
        "beside the registry). The drift gate also scans every registry row appended since "
        "the newest marker, else since the newest complete --full-hash record, else the "
        "last 8 days.",
    )
    parser.add_argument(
        "--max-full-hash-age-days",
        type=int,
        default=None,
        help="Exit non-zero, after the run, when the newest complete --full-hash "
        "record is older than this many days or there is none.",
    )
