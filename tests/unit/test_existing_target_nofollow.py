"""An existing publish target is hashed only as a regular file, never through a link.

A link that appears at the target after the mirror's own symlink check (or
after the exclusive create fails) is reported as an unsafe target: neither the
link nor the file it points at is read as if it were the published copy.
"""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path

from pursue_index.release.exclusive_publish import (
    EXISTING_MATCH,
    EXISTING_MISMATCH,
    PUBLISHED,
    publish_exclusive,
)
from pursue_index.release.image_mirror import run_image_mirror
from tests.unit._image_mirror_helpers import JPG, JPG_SHA, A, _archive, _card, _kw, _put, _registry


def _staged(tmp_path: Path, data: bytes) -> Path:
    tmp = tmp_path / ".stage.tmp"
    tmp.write_bytes(data)
    return tmp


def test_an_existing_link_target_is_not_hashed_through(tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere.jpg"
    elsewhere.write_bytes(JPG)  # the link points at matching bytes
    target = tmp_path / "t.jpg"
    target.symlink_to(elsewhere)
    status, actual = publish_exclusive(_staged(tmp_path, JPG), target, JPG_SHA)
    assert status not in (PUBLISHED, EXISTING_MATCH, EXISTING_MISMATCH)
    assert actual == ""
    assert target.is_symlink() and elsewhere.read_bytes() == JPG


def test_an_existing_fifo_target_is_refused_without_blocking(tmp_path: Path) -> None:
    target = tmp_path / "t.jpg"
    os.mkfifo(target)
    # A writer that opens and closes, so a blocking reader would see EOF, not hang.
    writer = threading.Thread(target=lambda: os.close(os.open(target, os.O_WRONLY)))
    writer.start()
    try:
        status, actual = publish_exclusive(_staged(tmp_path, JPG), target, JPG_SHA)
    finally:
        release = os.open(target, os.O_RDONLY | os.O_NONBLOCK)
        writer.join(5)
        os.close(release)
    assert status not in (PUBLISHED, EXISTING_MATCH, EXISTING_MISMATCH)
    assert actual == ""


def test_an_existing_regular_target_is_still_compared(tmp_path: Path) -> None:
    target = tmp_path / "t.jpg"
    target.write_bytes(b"other")
    status, actual = publish_exclusive(_staged(tmp_path, JPG), target, JPG_SHA)
    assert status == EXISTING_MISMATCH
    assert actual == hashlib.sha256(b"other").hexdigest()
    assert publish_exclusive(_staged(tmp_path, b"other"), target, actual) == (
        EXISTING_MATCH, actual)


def _setup_mirror(tmp_path: Path) -> tuple[Path, Path, Path]:
    reg = _registry(tmp_path / "reg.jsonl", (A, JPG_SHA, f"archive/{JPG_SHA}.jpg"))
    _put(tmp_path / "images", A, "p.jpg", JPG)
    _archive(tmp_path).mkdir(parents=True)
    target = _archive(tmp_path) / f"{JPG_SHA}.jpg"
    elsewhere = tmp_path / "elsewhere.jpg"
    elsewhere.write_bytes(JPG)
    return reg, target, elsewhere


def _hide_link(monkeypatch, target: Path, *, also_is_file: bool) -> None:
    """The link appears only after the mirror looked: its checks see no link."""
    real_is_symlink, real_is_file = Path.is_symlink, Path.is_file
    monkeypatch.setattr(Path, "is_symlink",
                        lambda self: False if self == target else real_is_symlink(self))
    if also_is_file:
        monkeypatch.setattr(Path, "is_file",
                            lambda self: False if self == target else real_is_file(self))


def _result(rep) -> tuple[str, str]:
    (hit,) = [v for k, v in rep.results.items() if k.startswith(A)]
    return hit


def test_a_link_planted_after_the_symlink_check_is_an_unsafe_target(
        tmp_path: Path, monkeypatch) -> None:
    reg, target, elsewhere = _setup_mirror(tmp_path)
    target.symlink_to(elsewhere)
    _hide_link(monkeypatch, target, also_is_file=False)
    status, _detail = _result(run_image_mirror([_card(A)], **_kw(tmp_path, reg)))
    assert status == "unsafe_target"
    assert os.path.islink(target)


def test_a_link_planted_before_the_exclusive_create_is_an_unsafe_target(
        tmp_path: Path, monkeypatch) -> None:
    reg, target, elsewhere = _setup_mirror(tmp_path)
    target.symlink_to(elsewhere)
    _hide_link(monkeypatch, target, also_is_file=True)
    status, _detail = _result(run_image_mirror([_card(A)], **_kw(tmp_path, reg)))
    assert status == "unsafe_target"
    assert os.path.islink(target) and elsewhere.read_bytes() == JPG
