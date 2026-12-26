import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  CLAIM_FILTERS,
  CLAIM_FILTER_LABELS,
  citationHref,
  describeClaim,
  describeCleanedText,
  describeTextSource,
  formatFetch,
  isClaimFilter,
  matchesClaimFilter,
  provenanceEntry,
  type CardProvenanceEntry,
  type ProvenanceClaim,
} from "./card-provenance.ts";

const claim = (over: Partial<ProvenanceClaim> = {}): ProvenanceClaim => ({
  tier: "previously_released",
  source: "catalogue",
  prior_source: "The Vault",
  evidence: null,
  artifact_url: "https://example.org/doc",
  statement_url: null,
  established_date: "1999-11-28",
  date_basis: "wayback_first_capture",
  ...over,
});
const entry = (over: Partial<CardProvenanceEntry> = {}): CardProvenanceEntry => ({
  claim_status: "no_claim", claim: null, files: [], text_sources: [], cleaned_text: [], altered: false, ...over,
});

describe("citationHref", () => {
  test("passes absolute http(s) addresses unchanged", () => {
    assert.equal(citationHref("https://example.org/a?b=1"), "https://example.org/a?b=1");
    assert.equal(citationHref("HTTP://example.org/"), "HTTP://example.org/");
  });
  test("refuses every other shape", () => {
    for (const bad of [
      null, undefined, "", "The Vault", "war.gov/UFO", "//example.org/x", "javascript:alert(1)",
      " javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "java\tscript:alert(1)",
      "https://", "https://exa mple.org/", "https://example.org/\nx",
    ]) assert.equal(citationHref(bad), null, String(bad));
  });
});

describe("describeClaim", () => {
  test("a dated claim states its date and the basis of the date", () => {
    const d = describeClaim(entry({ claim_status: "claim", claim: claim() }));
    assert.equal(d.heading, "Previously released");
    assert.equal(d.date, "1999-11-28");
    assert.match(d.dateBasis ?? "", /first Internet Archive capture/i);
  });
  test("an undated claim says the date is not established", () => {
    const d = describeClaim(entry({
      claim_status: "claim", claim: claim({ established_date: null, date_basis: null }),
    }));
    assert.equal(d.date, null);
    assert.match(d.dateBasis ?? "", /no full date/i);
  });
  test("an unknown date basis is shown as written, never dropped", () => {
    const d = describeClaim(entry({ claim_status: "claim", claim: claim({ date_basis: "new_basis" }) }));
    assert.equal(d.dateBasis, "new basis");
  });
  test("no claim is neutral, and distinct from not yet checked", () => {
    const none = describeClaim(entry());
    const pending = describeClaim(entry({ claim_status: "not_processed" }));
    assert.equal(none.heading, "No claim found");
    assert.match(none.note ?? "", /absence of a prior release is not established/i);
    assert.notEqual(none.heading, pending.heading);
    for (const d of [none, pending]) {
      const text = `${d.heading} ${d.note}`;
      assert.doesNotMatch(text, /not (been )?previously|never (been )?released|first release|unreleased|\bnew\b/i);
    }
  });
});

describe("describeTextSource", () => {
  test("names the method, engine, model and page count", () => {
    assert.deepEqual(
      describeTextSource({ method: "ocr", engine: "llm", model: "model-a", model_basis: "pipeline_setting", pages: 12 }),
      { method: "OCR", engine: "llm", model: "model-a", modelNote: "pipeline setting", pages: "12 pages" },
    );
  });
  test("a missing model is stated", () => {
    const d = describeTextSource({ method: "ocr", engine: "llm-anthropic", model: null, model_basis: null, pages: 1 });
    assert.equal(d.model, "not recorded");
    assert.equal(d.modelNote, null);
    assert.equal(d.pages, "1 page");
  });
  test("a model left to the service is stated as that", () => {
    const d = describeTextSource({
      method: "transcript", engine: "assemblyai", model: null, model_basis: "service_default", pages: 2,
    });
    assert.equal(d.method, "Transcript");
    assert.equal(d.model, "service default");
    assert.equal(d.modelNote, "the request names no model");
  });
});

describe("describeCleanedText", () => {
  test("names the model and page count", () => {
    assert.deepEqual(describeCleanedText({ model: "model-a", model_basis: "recorded", pages: 2 }), {
      model: "model-a", modelNote: "recorded with the text", pages: "2 pages",
    });
  });
  test("a missing model is stated", () => {
    assert.deepEqual(describeCleanedText({ model: null, model_basis: null, pages: 1 }), {
      model: "not recorded", modelNote: null, pages: "1 page",
    });
  });
});

test("formatFetch renders UTC to the minute, and a missing fetch as null", () => {
  assert.equal(formatFetch("2026-05-12T02:15:33.899525+00:00"), "2026-05-12 02:15 UTC");
  assert.equal(formatFetch("2026-05-12T02:15:33+02:00"), "2026-05-12 00:15 UTC");
  assert.equal(formatFetch(null), null);
});

test("provenanceEntry throws for a card the payload does not cover", () => {
  assert.equal(provenanceEntry({ cards: { a: entry() } }, "a").claim_status, "no_claim");
  assert.throws(() => provenanceEntry({ cards: {} }, "a"), /card-provenance\.json has no entry for a/);
  assert.throws(() => provenanceEntry({ cards: {} }, "constructor"), /no entry/);
});

describe("claim filter", () => {
  test("selects by tier", () => {
    const released = { prior_release_claim: "previously_released" };
    assert.ok(matchesClaimFilter(released, ""));
    assert.ok(matchesClaimFilter(released, "previously_released"));
    assert.ok(!matchesClaimFilter(released, "previously_released_in_part"));
    assert.ok(matchesClaimFilter({ prior_release_claim: "no_claim" }, "no_claim"));
    assert.ok(!matchesClaimFilter({ prior_release_claim: "not_processed" }, "no_claim"));
    assert.ok(!matchesClaimFilter({}, "no_claim"));
  });
  test("every option has a label, and unknown hash values are refused", () => {
    for (const f of CLAIM_FILTERS) assert.ok(CLAIM_FILTER_LABELS[f]);
    assert.ok(isClaimFilter("no_claim"));
    assert.ok(!isClaimFilter("toString"));
    assert.ok(!isClaimFilter(null));
  });
});
