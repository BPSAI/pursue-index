"""The fingerprint in a refused-URL message never depends on userinfo, whatever the URL's shape."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _r2_url  # noqa: E402


def _fingerprint(url: str) -> str:
    return _r2_url._redacted(url).rsplit("[", 1)[1]


@pytest.mark.parametrize(
    ("with_userinfo", "without"),
    [
        ("user:s3cret@good.example/x", "good.example/x"),
        ("//user:s3cret@good.example/x", "//good.example/x"),
        ("https:/user:s3cret@good.example/x", "https:/good.example/x"),
        ("https:///user:s3cret@good.example/x", "https:///good.example/x"),
        ("https://user:s3cret@good example/x", "https://good example/x"),
    ],
)
def test_malformed_url_fingerprint_is_that_of_the_url_without_userinfo(with_userinfo, without):
    assert "s3cret" not in _r2_url._redacted(with_userinfo)
    assert _fingerprint(with_userinfo) == _fingerprint(without)


@pytest.mark.parametrize(
    "shape",
    [
        "{}good.example/x",
        "//{}good.example/x",
        "https:/{}good.example/x",
        "https:{}good.example/x",
        "https://{}good example/x",
        "{}good.example",
    ],
)
def test_malformed_url_fingerprint_does_not_depend_on_the_credential(shape):
    prints = {_fingerprint(shape.format(cred)) for cred in ("alice:one@", "bob:two@", "x@")}
    assert len(prints) == 1
