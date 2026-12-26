"""The path rule for the dependency-free workflow tests (gate-registry row 20).

``scripts/workflow_tests_mode.py`` reads the changed paths and prints ``warn``
only when every one is release or finds data; anything else, and any odd or
empty input, prints ``block``.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "workflow_tests_mode.py"


def _run(stdin: bytes) -> str:
    out = subprocess.run(
        [sys.executable, "-I", str(SCRIPT)], input=stdin, capture_output=True, check=True
    )
    return out.stdout.decode().strip()


DATA_ONLY = [
    "data/manifests/release-9.json",
    "data/build-stamp.json",
    "web/src/data/manifest.json",
    "web/public/data/snapshots/a.json",
    "web/public/data/thumbs/ab/cd.webp",
    "web/public/og/finds/x.png",
    "web/public/llms.txt",
    "web/public/llms-full.txt",
    "web/src/content/finds/x.mdx",
]


def test_data_only_diff_warns() -> None:
    assert _run("\0".join(DATA_ONLY).encode()) == "warn"


@pytest.mark.parametrize(
    "path",
    [
        "scripts/build_stamp.py",
        "src/pursue_index/x.py",
        ".github/workflows/release-gate.yml",
        "gates/checks.yaml",
        "tests/unit/test_x.py",
        "Makefile",
        "web/src/pages/index.astro",
        "web/src/data/manifest-loader.ts",
        "web/package.json",
        "worker/src/index.ts",
        "pyproject.toml",
        "data/helper.py",
        "docs/readme.md",
        "../data/x.json",
        "/data/x.json",
        '"data/caf\\303\\251.json"',
        "data/../scripts/x.json",
    ],
)
def test_any_code_or_odd_path_blocks(path: str) -> None:
    assert _run(("\0".join([*DATA_ONLY, path])).encode()) == "block"


def test_one_code_path_among_data_blocks() -> None:
    assert _run(b"data/build-stamp.json\0scripts/x.py") == "block"


@pytest.mark.parametrize("stdin", [b"", b"\0", b"\n", b"   \n"])
def test_empty_input_blocks(stdin: bytes) -> None:
    assert _run(stdin) == "block"


def test_undecodable_bytes_block_not_crash() -> None:
    assert _run(b"data/\xff.json") == "block"
