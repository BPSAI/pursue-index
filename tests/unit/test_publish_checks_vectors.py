"""Both publish paths refuse a ``vectors.bin`` that does not belong to its index.

``scripts/build_embed_data.py`` and ``scripts/_atlas_parts.py`` read the native
embed store. Offsets only mean something in the file they were written for, so
each checks the pair with ``check_vectors`` before reading a vector: a missing,
short or swapped file stops the build with ``EmbedStoreError``'s own message,
which says to restore both files together. An index written before the record
existed still builds.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from pursue_index.embed.vectors_file import (
    VECTORS_NAME,
    EmbedStoreError,
    record_vectors,
    vectors_to_bytes,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL = "voyage-3"
DIM = 4

# Six cards, two pages each, one cluster per card: enough for UMAP.
_CENTRES = [
    [10.0, 0.0, 0.0, 0.0],
    [0.0, 10.0, 0.0, 0.0],
    [0.0, 0.0, 10.0, 0.0],
    [-10.0, 0.0, 0.0, 0.0],
    [0.0, -10.0, 0.0, 0.0],
    [0.0, 0.0, -10.0, 0.0],
]
VECTORS = [[x + d for x in c] for c in _CENTRES for d in (0.01, -0.01)]


def _load_script(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _keys() -> list[tuple[str, int]]:
    return [(f"card_{i // 2:03d}", (i % 2) + 1) for i in range(len(VECTORS))]


def _write_store(tmp_path: Path, *, recorded: bool = True) -> Path:
    """A native store whose index records its ``vectors.bin`` (or not)."""
    in_dir = tmp_path / "embeddings" / MODEL
    in_dir.mkdir(parents=True)
    vectors_path = in_dir / VECTORS_NAME
    vectors_path.write_bytes(vectors_to_bytes(VECTORS))
    index: dict[str, object] = {
        "model_id": MODEL,
        "dim": DIM,
        "n": len(VECTORS),
        "created_at": "2026-05-08T00:00:00Z",
        "pages": [
            {"card_id": cid, "page": page, "text_sha": "x" * 64, "offset": i * DIM * 4}
            for i, (cid, page) in enumerate(_keys())
        ],
    }
    if recorded:
        index["vectors"] = record_vectors(vectors_path, DIM)
    (in_dir / "index.json").write_text(json.dumps(index))
    return in_dir


def _write_inputs(tmp_path: Path) -> Path:
    """``pages.json`` (every page eligible) and a manifest; returns the out dir."""
    out_dir = tmp_path / "web" / "public" / "data"
    out_dir.mkdir(parents=True)
    (out_dir / "pages.json").write_text(json.dumps([
        {"card_id": cid, "page": page, "title": cid, "text": "readable ocr"}
        for cid, page in _keys()
    ]))
    manifest = tmp_path / "manifests" / "latest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({
        "cards": [
            {"card_id": f"card_{i:03d}", "agency": "NASA", "assets": []}
            for i in range(len(_CENTRES))
        ]
    }))
    return out_dir


def _short(vectors_path: Path) -> None:
    vectors_path.write_bytes(vectors_path.read_bytes()[: DIM * 4])


def _swapped(vectors_path: Path) -> None:
    vectors_path.write_bytes(vectors_to_bytes([[x + 1.0 for x in v] for v in VECTORS]))


def _missing(vectors_path: Path) -> None:
    vectors_path.unlink()


BROKEN: dict[str, tuple[Callable[[Path], None], str]] = {
    "short": (_short, "does not belong to"),
    "swapped": (_swapped, "are not the vectors the index recorded"),
    "missing": (_missing, "is missing"),
}


def _build_embed_data(tmp_path: Path) -> int:
    out_dir = tmp_path / "web" / "public" / "data"
    mod = _load_script("build_embed_data")
    return mod.build(
        embeddings_root=tmp_path / "embeddings",
        model_id=MODEL,
        out_dir=out_dir,
        audit_log=tmp_path / "audit-log.jsonl",
        approval_log=None,
    )


def _build_atlas(tmp_path: Path) -> int:
    mod = _load_script("build_atlas_layout")
    return mod.build(
        embeddings_root=tmp_path / "embeddings",
        model_id=MODEL,
        manifest_path=tmp_path / "manifests" / "latest.json",
        out_dir=tmp_path / "web" / "public" / "data",
        n_neighbors=2,
        random_state=42,
    )


BUILDS: dict[str, tuple[Callable[[Path], int], str]] = {
    "build_embed_data": (_build_embed_data, "embeddings.bin"),
    "atlas": (_build_atlas, "atlas-layout.json"),
}


@pytest.fixture(autouse=True)
def _scripts_on_path() -> None:
    # build_atlas_layout imports its sibling ``_atlas_parts`` from scripts/.
    if str(REPO_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "scripts"))


@pytest.mark.parametrize("build_name", sorted(BUILDS))
@pytest.mark.parametrize("breakage", sorted(BROKEN))
def test_a_vectors_file_that_is_not_the_indexs_stops_the_build(
    tmp_path: Path, build_name: str, breakage: str
) -> None:
    in_dir = _write_store(tmp_path)
    out_dir = _write_inputs(tmp_path)
    breaker, reason = BROKEN[breakage]
    breaker(in_dir / VECTORS_NAME)
    build, output = BUILDS[build_name]

    with pytest.raises(EmbedStoreError, match=reason) as raised:
        build(tmp_path)

    assert "together, from the same backup" in str(raised.value)
    assert not (out_dir / output).exists()


@pytest.mark.parametrize("build_name", sorted(BUILDS))
def test_an_index_written_before_the_record_existed_still_builds(
    tmp_path: Path, build_name: str
) -> None:
    _write_store(tmp_path, recorded=False)
    out_dir = _write_inputs(tmp_path)
    build, output = BUILDS[build_name]

    assert build(tmp_path) == 0
    assert (out_dir / output).exists()


@pytest.mark.parametrize("build_name", sorted(BUILDS))
def test_a_matching_pair_builds(tmp_path: Path, build_name: str) -> None:
    _write_store(tmp_path)
    out_dir = _write_inputs(tmp_path)
    build, output = BUILDS[build_name]

    assert build(tmp_path) == 0
    assert (out_dir / output).exists()
