// Tests for build_card_provenance.mjs: one provenance entry per manifest card.
// Synthetic sources first, then checks over the committed corpus.

import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { buildCardProvenance, loadSources, serialize } from "./build_card_provenance.mjs";
import { warnBytesRegistry } from "./_bytes_registry.mjs";

const CSV = "c".repeat(64);
const MANIFEST_URL = "https://www.example.gov/data.csv";
const sha = (ch) => ch.repeat(64);

const card = (card_id, asset_type, extra = {}) => ({
  card_id, asset_type, title: card_id, asset_url: null, dvids_video_id: null, ...extra,
});
const fetched = (card_id, asset_url, byte_sha256, fetched_at, extra = {}) => ({
  card_id, asset_url, byte_sha256, byte_size: 10, fetched_at, ...extra,
});
const tier0 = (row_key, extra = {}) => ({
  card_id: row_key.split("#")[0], row_key, tier: "previously_released_in_part",
  evidence: "Partially posted on the vault.", prior_source: "The Vault",
  source: "manifest description", stated_date: null, date_basis: null, ...extra,
});
const resolved = (row_key, extra = {}) => ({
  card_id: row_key.split("#")[0], row_key, tier: "previously_released", source: "ntrs_metadata",
  artifact_url: "https://example.org/doc", established_date: "2001-02-03",
  date_basis: "ntrs_distribution_date", prior_publication: "", ...extra,
});

function sources(cards, over = {}) {
  const counts = new Map();
  const rows = cards.map((c) => {
    const n = counts.get(c.card_id) ?? 0;
    counts.set(c.card_id, n + 1);
    return { card_id: c.card_id, row_key: `${c.card_id}#${n}` };
  });
  const artifact = (body) => ({ csv_sha256: CSV, corpus_manifest_url: MANIFEST_URL, ...body });
  return {
    manifest: { csv_sha256: CSV, cards },
    registryRows: over.registryRows ?? [],
    byteHistory: over.byteHistory ?? {},
    pages: over.pages ?? [],
    cleanedPages: over.cleanedPages ?? [],
    artifacts: {
      tier0: artifact({ claims: over.tier0 ?? [] }),
      identifier: artifact({ claims: over.identifier ?? [] }),
      ntrs: artifact({ claims: over.ntrs ?? [] }),
      era: artifact({ cards: over.eraRows ?? rows }),
      ...over.artifacts,
    },
  };
}
const build = (cards, over) => buildCardProvenance(sources(cards, over)).cards;

describe("claims", () => {
  test("a card with no claim is explicit, not omitted", () => {
    const out = build([card("a", "PDF")]);
    assert.equal(out.a.claim_status, "no_claim");
    assert.equal(out.a.claim, null);
  });

  test("a card no claim stage has covered is not_processed, not no_claim", () => {
    assert.equal(build([card("a", "PDF")], { eraRows: [] }).a.claim_status, "not_processed");
  });

  test("a description claim keeps its quote, and names where the statement is made", () => {
    const { claim, claim_status } = build([card("a", "PDF")], { tier0: [tier0("a#0")] }).a;
    assert.equal(claim_status, "claim");
    assert.deepEqual(claim, {
      tier: "previously_released_in_part",
      source: "manifest description",
      prior_source: "The Vault",
      evidence: "Partially posted on the vault.",
      artifact_url: null,
      statement_url: MANIFEST_URL,
      established_date: null,
      date_basis: null,
    });
  });

  test("a resolved claim carries its artifact URL, date and date basis", () => {
    const { claim } = build([card("a", "PDF")], { ntrs: [resolved("a#0")] }).a;
    assert.equal(claim.artifact_url, "https://example.org/doc");
    assert.equal(claim.established_date, "2001-02-03");
    assert.equal(claim.date_basis, "ntrs_distribution_date");
    assert.equal(claim.statement_url, null);
  });

  test("the strongest tier wins, then the claim a reader can follow", () => {
    const cards = [card("a", "PDF")];
    const strongest = build(cards, { tier0: [tier0("a#0")], ntrs: [resolved("a#0")] }).a;
    assert.equal(strongest.claim.tier, "previously_released");
    const followable = build(cards, {
      tier0: [tier0("a#0", { tier: "previously_released" })], ntrs: [resolved("a#0")],
    }).a;
    assert.equal(followable.claim.artifact_url, "https://example.org/doc");
  });

  test("a claim on any of a card's rows is the card's claim; an unkeyed claim is no one's", () => {
    const cards = [card("a", "PDF"), card("a", "VID"), card("b", "PDF")];
    const out = build(cards, { tier0: [tier0("a#1"), { ...tier0("b#0"), row_key: "" }] });
    assert.equal(out.a.claim_status, "claim");
    assert.equal(out.b.claim_status, "no_claim");
  });

  test("an artifact built from another manifest revision is not joined", () => {
    const stale = { csv_sha256: sha("d"), corpus_manifest_url: MANIFEST_URL };
    const doc = buildCardProvenance(sources([card("a", "PDF")], {
      artifacts: { tier0: { ...stale, claims: [tier0("a#0")] }, era: { ...stale, cards: [{ row_key: "a#0" }] } },
    }));
    assert.equal(doc.cards.a.claim_status, "not_processed");
    assert.equal(doc.generated_from.claim_artifacts.tier0.applied, false);
    assert.equal(doc.generated_from.claim_artifacts.ntrs.applied, true);
  });

  test("only an http(s) address becomes a citation URL", () => {
    const cards = [card("a", "PDF")];
    const url = (over) => build(cards, { ntrs: [resolved("a#0", over)] }).a.claim.artifact_url;
    assert.equal(url({ artifact_url: "javascript:alert(1)" }), null);
    assert.equal(url({ artifact_url: "//example.org/x" }), null);
    const named = build(cards, { tier0: [tier0("a#0", { prior_source: "https://example.org/v" })] });
    assert.equal(named.a.claim.artifact_url, "https://example.org/v");
  });

  test("a tier that is not a positive claim is refused", () => {
    assert.throws(
      () => build([card("a", "PDF")], { tier0: [tier0("a#0", { tier: "no_prior_release_found" })] }),
      /no_prior_release_found/,
    );
  });
});

describe("files", () => {
  const url = "https://www.example.gov/a.pdf";

  test("first and latest fetch span the rows; the hash is the latest fetch's", () => {
    const out = build([card("a", "PDF", { asset_url: url })], {
      registryRows: [
        fetched("a", url, sha("2"), "2026-06-01T00:00:00.5+00:00", { byte_size: 22 }),
        fetched("a", url, sha("1"), "2026-05-01T00:00:00+00:00"),
      ],
      byteHistory: { a: [{}, {}] },
    }).a;
    assert.deepEqual(out.files, [{
      asset_type: "PDF", source_url: url, source_url_basis: "asset_url",
      byte_sha256: sha("2"), byte_size: 22,
      first_fetched_at: "2026-05-01T00:00:00+00:00",
      latest_fetched_at: "2026-06-01T00:00:00.5+00:00",
    }]);
    assert.equal(out.altered, true);
  });

  test("a re-fetch that returns to earlier bytes reports those bytes", () => {
    const out = build([card("a", "PDF", { asset_url: url })], {
      registryRows: ["1", "2", "1"].map((c, i) => fetched("a", url, sha(c), `2026-05-0${i + 1}T00:00:00+00:00`)),
    }).a;
    assert.equal(out.files[0].byte_sha256, sha("1"));
  });

  test("audio and video use the DVIDS page the manifest id names", () => {
    const page = "https://www.dvidshub.net/video/77";
    const out = build([card("v", "VID", { dvids_video_id: "77" })], {
      registryRows: [fetched("v", page, sha("7"), "2026-05-01T00:00:00+00:00", { dvids_video_id: "77" })],
    }).v;
    assert.equal(out.files[0].source_url, page);
    assert.equal(out.files[0].source_url_basis, "dvids_video_id");
    assert.equal(out.files[0].byte_sha256, sha("7"));
    assert.equal(out.altered, false);
  });

  test("a card backed by a document and videos never mixes their hashes", () => {
    const rows = [
      card("a", "PDF", { asset_url: url, dvids_video_id: "1" }),
      card("a", "VID", { asset_url: url, dvids_video_id: "1" }),
      card("a", "VID", { asset_url: url, dvids_video_id: "2" }),
    ];
    const at = "2026-05-01T00:00:00+00:00";
    const out = build(rows, {
      registryRows: [
        fetched("a", url, sha("d"), at),
        fetched("a", "https://www.dvidshub.net/video/1", sha("1"), at, { dvids_video_id: "1" }),
        fetched("a", "https://www.dvidshub.net/video/2", sha("2"), at, { dvids_video_id: "2" }),
      ],
    }).a;
    assert.deepEqual(out.files.map((f) => [f.asset_type, f.byte_sha256]),
      [["PDF", sha("d")], ["VID", sha("1")], ["VID", sha("2")]]);
  });

  test("a file with no recorded fetch is listed with empty fetch fields", () => {
    const [file] = build([card("a", "PDF", { asset_url: url })]).a.files;
    assert.equal(file.source_url, url);
    assert.equal(file.byte_sha256, null);
    assert.equal(file.first_fetched_at, null);
    assert.equal(file.latest_fetched_at, null);
  });
});

describe("text sources", () => {
  const page = (card_id, n, engine, text = "words") => ({ card_id, page: n, engine, text });

  test("each engine is counted, with the model and how it is known", () => {
    const vision = "[[IMAGE-OBSERVATIONS via pursue vision pass, model-v]]\n\nA photograph.";
    const out = build([card("a", "PDF")], {
      pages: [page("a", 1, "llm"), page("a", 2, "llm"), page("a", 3, "dots"), page("a", 4, "llm", vision)],
    }).a;
    assert.deepEqual(out.text_sources, [
      { method: "ocr", engine: "llm", model: "claude-sonnet-4-6", model_basis: "pipeline_setting", pages: 2 },
      { method: "ocr", engine: "dots", model: "dots.mocr", model_basis: "pipeline_setting", pages: 1 },
      { method: "vision", engine: "vision-observations", model: "model-v", model_basis: "recorded", pages: 1 },
    ]);
  });

  test("a video description names its model without the video marker", () => {
    const video = "[[IMAGE-OBSERVATIONS via pursue vision pass, model-v, video keyframes]]\n\nA clip.";
    const out = build([card("a", "VID")], { pages: [page("a", 1, "vision-observations", video)] }).a;
    assert.deepEqual(out.text_sources, [
      { method: "vision", engine: "vision-observations", model: "model-v", model_basis: "recorded", pages: 1 },
    ]);
  });

  test("a transcript names its engine, and says the request left the model to the service", () => {
    const out = build([card("a", "AUD")], { pages: [page("a", 1, "assemblyai")] }).a;
    assert.deepEqual(out.text_sources, [
      { method: "transcript", engine: "assemblyai", model: null, model_basis: "service_default", pages: 1 },
    ]);
  });

  test("an engine whose model was not fixed gets no model", () => {
    const out = build([card("a", "PDF")], { pages: [page("a", 1, "llm-anthropic")] }).a;
    assert.equal(out.text_sources[0].method, "ocr");
    assert.equal(out.text_sources[0].model, null);
    assert.equal(out.text_sources[0].model_basis, null);
  });

  test("a card with no text has an empty list", () => {
    assert.deepEqual(build([card("v", "VID")]).v.text_sources, []);
  });
});

describe("cleaned text", () => {
  const cleaned = (model_id, text = "words") => ({ card_id: "a", text, model_id });
  const of = (cleanedPages) => build([card("a", "PDF"), card("b", "PDF")], { cleanedPages });

  test("names the model each cleaned page records, with page counts", () => {
    const out = of([cleaned("model-b"), cleaned("model-a"), cleaned("model-a")]);
    assert.deepEqual(out.a.cleaned_text, [
      { model: "model-a", model_basis: "recorded", pages: 2 },
      { model: "model-b", model_basis: "recorded", pages: 1 },
    ]);
    assert.deepEqual(out.b.cleaned_text, []);
  });

  test("a cleaned page that records no model has none", () => {
    for (const missing of ["", undefined]) {
      assert.deepEqual(of([cleaned(missing)]).a.cleaned_text, [{ model: null, model_basis: null, pages: 1 }]);
    }
  });

  test("a page the cleanup left empty is not cleaned text", () => {
    assert.deepEqual(of([cleaned("model-a", "")]).a.cleaned_text, []);
  });
});

describe("output", () => {
  test("input order does not change the bytes", () => {
    const cards = [card("b", "PDF"), card("a", "PDF")];
    const rows = [["a", "1"], ["b", "2"]].map(([id, c]) => fetched(id, "u", sha(c), "2026-05-01T00:00:00+00:00"));
    const one = serialize(buildCardProvenance(sources(cards, { registryRows: rows })));
    const two = serialize(buildCardProvenance(sources([...cards].reverse(), { registryRows: [...rows].reverse() })));
    assert.equal(one, two);
  });

  test("a manifest row without a card_id is refused", () => {
    assert.throws(() => build([card("", "PDF")]), /card_id/);
  });
});

describe("committed corpus", () => {
  const here = dirname(fileURLToPath(import.meta.url));
  const src = loadSources();
  const doc = buildCardProvenance(src);
  if (src.registryProblem) {
    // Backup state: the checks below read the committed fetch records instead.
    warnBytesRegistry(src.registryProblem, "the committed-corpus checks read the committed fetch records", {
      log: console.log,
    });
  }

  test("every manifest card has an entry, and nothing else does", () => {
    const ids = [...new Set(src.manifest.cards.map((c) => c.card_id))].sort();
    assert.deepEqual(Object.keys(doc.cards), ids);
    assert.equal(doc.total_cards, ids.length);
  });

  test("every card with cleaned text names its model", () => {
    const withText = new Set(src.cleanedPages.filter((p) => p.text).map((p) => p.card_id));
    assert.ok(withText.size > 0);
    for (const [id, entry] of Object.entries(doc.cards)) {
      assert.equal(entry.cleaned_text.length > 0, withText.has(id), id);
      for (const c of entry.cleaned_text) assert.match(c.model, /^claude-haiku-4-5/, id);
    }
  });

  test("two builds over the same inputs are byte-identical", () => {
    assert.equal(serialize(doc), serialize(buildCardProvenance(loadSources())));
  });

  test("altered is exactly the /altered listing, and shows its current bytes", () => {
    const altered = Object.keys(doc.cards).filter((id) => doc.cards[id].altered);
    assert.deepEqual(altered, Object.keys(src.byteHistory).sort());
    for (const id of altered) {
      const shas = doc.cards[id].files.map((f) => f.byte_sha256);
      assert.ok(shas.includes(src.byteHistory[id][0].byte_sha256), id);
    }
  });

  test("the payload has no score and no yes/no prior-release field", () => {
    const keys = new Set();
    JSON.stringify(doc, (k, v) => (keys.add(k), v));
    for (const k of keys) assert.doesNotMatch(k, /novel|similar|score|archive_id/i);
    for (const entry of Object.values(doc.cards)) {
      const booleans = Object.entries(entry).filter(([, v]) => typeof v === "boolean").map(([k]) => k);
      assert.deepEqual(booleans, ["altered"]);
    }
  });

  test("the committed payload is served from web/public/data", () => {
    const shipped = JSON.parse(readFileSync(resolve(here, "../public/data/card-provenance.json"), "utf8"));
    assert.equal(shipped.schema, doc.schema);
    assert.deepEqual(Object.keys(shipped.cards), Object.keys(doc.cards));
  });
});
