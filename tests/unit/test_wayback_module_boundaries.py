"""Module boundaries of the wayback helpers: one owner per name, explicit arguments."""

from __future__ import annotations

import http.client
import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))

import _wayback_annotations
import _wayback_identity
import _wayback_origin
import _wayback_read
import _wayback_sitemap
import wayback_save


def test_user_agent_is_owned_by_the_network_layer() -> None:
    assert _wayback_identity.USER_AGENT.startswith("Mozilla/5.0")
    assert "USER_AGENT =" not in inspect.getsource(_wayback_sitemap)
    assert "USER_AGENT =" not in inspect.getsource(wayback_save)


def test_compatibility_reexports_are_gone() -> None:
    assert not hasattr(_wayback_sitemap, "_collect_urls")
    assert not hasattr(wayback_save, "_collect_urls")
    assert wayback_save.esc is _wayback_annotations.escape_command
    assert "SitemapReadTimeoutError" not in _wayback_read.__all__
    assert _wayback_origin.SitemapReadTimeoutError is not None


def test_decode_is_public_in_its_owner() -> None:
    assert "decode_body" in _wayback_read.__all__
    assert not hasattr(_wayback_read, "_decode")
    assert not hasattr(_wayback_sitemap, "_decode")


def test_collection_path_takes_explicit_arguments() -> None:
    for fn in (_wayback_sitemap._collect, _wayback_sitemap.collect_or_exit):
        params = list(inspect.signature(fn).parameters)
        assert params == ["sitemap", "sitemap_origin", "urls"]


def test_explicit_urls_skip_the_sitemap() -> None:
    got = _wayback_sitemap._collect("unused.xml", None, ["https://x.example/a"])
    assert got.urls == ["https://x.example/a"]


def test_read_timeout_is_transient_even_if_it_is_a_refusal() -> None:
    """The timeout subclasses a refusal; the transient check must run first."""
    timeout = _wayback_origin.SitemapReadTimeoutError(120)
    assert isinstance(timeout, _wayback_origin.SitemapRefusedError)
    assert _wayback_sitemap._is_transient(timeout) is True


def test_empty_sitemap_is_transient_but_other_refusals_are_not() -> None:
    assert _wayback_sitemap._is_transient(_wayback_origin.EmptySitemapError("x"))
    assert not _wayback_sitemap._is_transient(_wayback_origin.SitemapRefusedError("x"))
    assert not _wayback_sitemap._is_transient(_wayback_origin.SitemapTooLargeError())
    assert _wayback_sitemap._is_transient(http.client.IncompleteRead(b""))


def test_site_origin_is_owned_with_the_request_identity() -> None:
    """The site's identity constants live together, so the CLI need not import
    the fetch module for one string."""
    import _wayback_cli

    assert getattr(_wayback_identity, "SITE_ORIGIN", None) == "https://pursueindex.com/"
    assert "SITE_ORIGIN =" not in inspect.getsource(_wayback_sitemap)
    assert "from _wayback_sitemap" not in inspect.getsource(_wayback_cli)


def test_identity_module_is_named_for_what_it_holds() -> None:
    """The module holds the site's identity constants and no HTTP code."""
    import importlib.util

    assert importlib.util.find_spec("_wayback_identity") is not None
    assert importlib.util.find_spec("_wayback_http") is None
