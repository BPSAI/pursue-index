"""The page clients need an explicitly configured key.

Given no key, the SDK looks for credentials of its own, so a run could be
billed to an account nobody chose. The SDK module is faked throughout.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from pursue_index import anthropic_client
from pursue_index.clean import client as clean_client
from pursue_index.clean.qc import judge as qc_judge
from pursue_index.config import settings
from pursue_index.ocr import llm as ocr_llm

_BUILDERS = [
    pytest.param(lambda: anthropic_client.build_page_client(), id="shared"),
    pytest.param(lambda: ocr_llm._get_anthropic_client(), id="ocr"),
    pytest.param(lambda: clean_client._get_client(), id="clean"),
    pytest.param(lambda: qc_judge._get_client(), id="judge"),
]


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Keyword arguments of every SDK client constructed."""
    seen: list[dict[str, Any]] = []

    def construct(**kwargs: Any) -> object:
        seen.append(kwargs)
        return SimpleNamespace(messages=SimpleNamespace(create=None))

    fake = SimpleNamespace(
        Anthropic=construct,
        DefaultHttpxClient=lambda **_: object(),
        Timeout=lambda *_, **__: object(),
    )
    monkeypatch.setitem(sys.modules, "anthropic", fake)  # type: ignore[arg-type]
    monkeypatch.setattr(ocr_llm, "_client", None)
    monkeypatch.setattr(clean_client, "_client", None)
    monkeypatch.setattr(qc_judge, "_client", None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return seen


@pytest.mark.parametrize("build", _BUILDERS)
@pytest.mark.parametrize("blank", [None, "", "  "])
def test_without_a_key_no_client_is_constructed(
    build: Callable[[], object], blank: str | None,
    built: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch,
) -> None:
    if blank is not None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", blank)
    monkeypatch.setattr(settings, "anthropic_api_key", SecretStr(blank or ""))
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY") as caught:
        build()
    assert "anthropic_api_key" in str(caught.value), "names the setting too"
    assert built == []


@pytest.mark.parametrize("build", _BUILDERS)
@pytest.mark.parametrize("source", ["env", "settings"])
def test_the_client_gets_exactly_the_configured_key(
    build: Callable[[], object], source: str,
    built: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch,
) -> None:
    if source == "env":
        monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy-key")
    else:
        monkeypatch.setattr(settings, "anthropic_api_key", SecretStr("dummy-key"))
    build()
    assert [kwargs["api_key"] for kwargs in built] == ["dummy-key"]
