"""Verify-before-spend OCR preflight for the turnkey ship-tranche path.

Encodes the operated methodology as a hard gate: refuse to spend on OCR unless
the engine is the operated Sonnet path (llm-dots / llm), concurrency is the
operated 48 (a value below 8 is refused outright: it looks like the download
concurrency), and an Anthropic credential (named profile or key) resolves. This is the guard that makes the
Release-4 fumble (stale env → tesseract-primary, download-concurrency 4
mis-borrowed for OCR) impossible to repeat.
"""

from __future__ import annotations

from pursue_index.release.ship import estimate_cost_usd, preflight_ocr


def test_preflight_passes_operated_config():
    r = preflight_ocr(engine="llm-dots", concurrency=8, anthropic_credential_present=True)
    assert r.ok is True
    assert r.errors == []


def test_preflight_accepts_plain_llm():
    # llm (Sonnet, no dots backstop) is acceptable; dots is only the 400 fallback.
    r = preflight_ocr(engine="llm", concurrency=8, anthropic_credential_present=True)
    assert r.ok is True


def test_preflight_refuses_auto_and_tesseract():
    for bad in ("auto", "tesseract", "surya"):
        r = preflight_ocr(engine=bad, concurrency=8, anthropic_credential_present=True)
        assert r.ok is False
        assert any("engine" in e.lower() for e in r.errors), bad


def test_preflight_refuses_low_concurrency():
    r = preflight_ocr(engine="llm-dots", concurrency=4, anthropic_credential_present=True)
    assert r.ok is False
    assert any("concurrenc" in e.lower() for e in r.errors)


def test_the_operated_ocr_concurrency_is_48_and_the_floor_stays_8():
    from pursue_index.release import ship

    assert ship.OCR_CONCURRENCY_OF_RECORD == 48
    assert ship.OCR_MIN_CONCURRENCY == 8
    assert preflight_ocr(engine="llm-dots", concurrency=48, anthropic_credential_present=True).ok
    for low in (4, 7):
        r = preflight_ocr(engine="llm-dots", concurrency=low, anthropic_credential_present=True)
        assert not r.ok and any("operated 48" in e for e in r.errors), low
    assert "--concurrency 48" in " ".join(ship.OPERATED_STAGE_SEQUENCE)


def test_preflight_refuses_missing_credential_naming_both_remedies():
    r = preflight_ocr(engine="llm-dots", concurrency=8, anthropic_credential_present=False)
    assert r.ok is False
    text = " ".join(r.errors)
    assert "ANTHROPIC_PROFILE" in text and "ANTHROPIC_API_KEY" in text
    assert "neither a named profile nor a key" in text


def test_preflight_refuses_unset_engine():
    r = preflight_ocr(engine=None, concurrency=8, anthropic_credential_present=True)
    assert r.ok is False


def test_estimate_cost_scales_and_is_positive():
    assert estimate_cost_usd(pages=200) > estimate_cost_usd(pages=20) > 0.0
    # cards-only estimate (credential-free surface, no page counts yet) also works
    assert estimate_cost_usd(cards=14) > 0.0
