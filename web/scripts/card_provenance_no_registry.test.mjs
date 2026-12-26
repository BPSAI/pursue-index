// build_card_provenance.mjs with the bytes registry missing or malformed (GR3.11).
//
// The registry is backup state, which never blocks shipping. The builder
// warns, still rebuilds every card's claim and text sources, and keeps the
// fetch records of the committed payload for a file whose source is
// unchanged. Any other file shows no fetch record ("No fetch recorded" on the
// card page): a page never shows a fetch record the registry did not support.

import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { createHash } from "node:crypto";

import { loadSources, writeCardProvenance } from "./build_card_provenance.mjs";

const CSV = "c".repeat(64);
const SHA_OLD = "1".repeat(64);
const SHA_NEW = "2".repeat(64);
const OUT = "web/public/data/card-provenance.json";
const card = (card_id, asset_url) => ({ card_id, asset_type: "PDF", title: card_id, asset_url });
const fetchRow = (card_id, asset_url, sha, at) => JSON.stringify({
  card_id, asset_url, byte_sha256: sha, byte_size: 7, fetched_at: at,
});
const committedFile = (source_url, sha) => ({
  asset_type: "PDF", source_url, source_url_basis: "asset_url", byte_sha256: sha, byte_size: 7,
  first_fetched_at: "2026-01-01T00:00:00Z", latest_fetched_at: "2026-01-01T00:00:00Z",
});

function root(t, { registry, committed }) {
  const dir = mkdtempSync(join(tmpdir(), "gr311-card-provenance-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const put = (rel, text) => {
    mkdirSync(dirname(join(dir, rel)), { recursive: true });
    writeFileSync(join(dir, rel), text);
  };
  const artifact = (body) => JSON.stringify({ csv_sha256: CSV, corpus_manifest_url: "https://x/m.csv", ...body });
  put("web/src/data/manifest.json", JSON.stringify({
    csv_sha256: CSV,
    cards: [card("kept", "https://x/kept.pdf"), card("moved", "https://x/moved-new.pdf"), card("fresh", "https://x/fresh.pdf")],
  }));
  put("web/src/data/byte-history.json", "{}\n");
  put("web/public/data/pages.json", JSON.stringify([{ card_id: "fresh", engine: "llm", text: "t" }]));
  put("web/public/data/pages-cleaned.json", JSON.stringify({ pages: [] }));
  for (const name of ["tier0-manifest-claims", "identifier-claims", "ntrs-claims"]) {
    put(`data/provenance/${name}.json`, artifact({ claims: [] }));
  }
  put("data/provenance/era-buckets.json", artifact({ cards: [] }));
  if (registry !== undefined) put("data/asset-bytes-registry.jsonl", registry);
  if (committed) put(OUT, JSON.stringify(committed));
  return dir;
}

const COMMITTED = {
  schema: "card-provenance/v1",
  cards: {
    kept: { files: [committedFile("https://x/kept.pdf", SHA_OLD)] },
    moved: { files: [committedFile("https://x/moved-old.pdf", SHA_OLD)] },
  },
};
const UNUSABLE = { missing: undefined, malformed: `${fetchRow("kept", "https://x/kept.pdf", SHA_NEW, "2026-02-01T00:00:00Z")}\n{oops\n` };

function run(dir) {
  const lines = [];
  writeCardProvenance({ root: dir, log: (l) => lines.push(l), env: {} });
  return { doc: JSON.parse(readFileSync(join(dir, OUT), "utf8")), lines };
}
const shaOf = (doc, id) => doc.cards[id].files[0].byte_sha256;

describe("card provenance: registry unavailable", () => {
  for (const [kind, registry] of Object.entries(UNUSABLE)) {
    test(`${kind}: keeps the committed fetch record of an unchanged source, and warns`, (t) => {
      const { doc, lines } = run(root(t, { registry, committed: COMMITTED }));
      assert.equal(shaOf(doc, "kept"), SHA_OLD);
      assert.equal(doc.cards.kept.files[0].latest_fetched_at, "2026-01-01T00:00:00Z");
      const warns = lines.filter((l) => l.startsWith("WARN: "));
      assert.equal(warns.length, 1, lines.join("\n"));
      assert.match(warns[0], /asset-bytes-registry\.jsonl unavailable/);
    });

    test(`${kind}: a file with a new source or no committed record shows no fetch`, (t) => {
      const { doc } = run(root(t, { registry, committed: COMMITTED }));
      for (const id of ["moved", "fresh"]) {
        const [file] = doc.cards[id].files;
        assert.equal(file.byte_sha256, null, id);
        assert.equal(file.latest_fetched_at, null, id);
      }
    });

    test(`${kind}: the rest of the payload is rebuilt for every card`, (t) => {
      const { doc } = run(root(t, { registry, committed: COMMITTED }));
      assert.deepEqual(Object.keys(doc.cards), ["fresh", "kept", "moved"]);
      assert.equal(doc.cards.fresh.text_sources[0].engine, "llm");
    });

    test(`${kind}: with no committed payload, no card shows a fetch`, (t) => {
      const { doc } = run(root(t, { registry }));
      for (const id of ["fresh", "kept", "moved"]) assert.equal(shaOf(doc, id), null, id);
    });
  }

  test("a usable registry is read as before, with no warning", (t) => {
    const registry = `${fetchRow("kept", "https://x/kept.pdf", SHA_NEW, "2026-02-01T00:00:00Z")}\n`;
    const { doc, lines } = run(root(t, { registry, committed: COMMITTED }));
    assert.equal(shaOf(doc, "kept"), SHA_NEW);
    assert.equal(shaOf(doc, "moved"), null);
    assert.deepEqual(lines.filter((l) => l.startsWith("WARN: ")), []);
  });
});

describe("card provenance: chunked committed payload", () => {
  test("registry missing: committedFiles reads the payload from its chunk manifest and parts", (t) => {
    const dir = root(t, { registry: undefined });
    const bytes = Buffer.from(JSON.stringify(COMMITTED));
    const cut = Math.floor(bytes.length / 2);
    const name = "card-provenance.json";
    const parts = [bytes.subarray(0, cut), bytes.subarray(cut)].map((b, i) => ({
      path: `${name}.part-${String(i).padStart(3, "0")}-${createHash("sha256").update(b).digest("hex").slice(0, 12)}.json`,
      bytes: b,
    }));
    const outDir = dirname(join(dir, OUT));
    mkdirSync(outDir, { recursive: true });
    for (const p of parts) writeFileSync(join(outDir, p.path), p.bytes);
    writeFileSync(join(dir, `${OUT}.chunks.json`), JSON.stringify({
      name, size: bytes.length, parts: parts.map((p) => ({ path: p.path, size: p.bytes.length })),
    }));
    assert.deepEqual(loadSources(dir).committedFiles, COMMITTED.cards);
  });
});
