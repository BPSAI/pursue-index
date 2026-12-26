// Checks the provenance panel on every built card page. It reads dist/card/, so
// it skips unless `npm run build` has run first.
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { citationHref, describeCleanedText, describeTextSource } from "../src/lib/card-provenance.ts";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const built = existsSync(join(web, "dist", "card"));
const { cards } = JSON.parse(readFileSync(join(web, "public/data/card-provenance.json"), "utf8"));

function panel(id) {
  const html = readFileSync(join(web, "dist", "card", id, "index.html"), "utf8");
  const start = html.search(/<section[^>]*\bid="?provenance"?[\s>]/);
  assert.notEqual(start, -1, `${id}: no provenance panel`);
  return html.slice(start, html.indexOf("</section>", start));
}

describe("built card pages", { skip: !built && "dist/ not built" }, () => {
  test("every card shows its files, text sources, claim state and byte history", () => {
    for (const [id, entry] of Object.entries(cards)) {
      const html = panel(id);
      for (const f of entry.files) {
        // A file with no asset-bytes registry row yet (the backup archive has not
        // reached it) has no sha or fetch dates: the panel says so instead.
        if (f.byte_sha256 === null) {
          assert.ok(html.includes("No fetch recorded"), `${id}: no fetch recorded`);
          continue;
        }
        assert.ok(html.includes(f.byte_sha256), `${id}: ${f.byte_sha256}`);
        assert.ok(html.includes(f.first_fetched_at.slice(0, 10)), `${id}: first fetch`);
        assert.ok(html.includes(f.latest_fetched_at.slice(0, 10)), `${id}: latest fetch`);
      }
      for (const s of entry.text_sources) {
        assert.ok(html.includes(s.engine), `${id}: ${s.engine}`);
        assert.ok(html.includes(describeTextSource(s).model), `${id}: ${s.model}`);
      }
      assert.ok(html.includes(`data-claim="${entry.claim?.tier ?? entry.claim_status}"`)
        || html.includes(`data-claim=${entry.claim?.tier ?? entry.claim_status}`), `${id}: claim`);
      assert.equal(html.includes(`/altered/${id}`), entry.altered, `${id}: altered link`);
    }
  });

  test("a card with cleaned text names the model that cleaned it", () => {
    for (const [id, entry] of Object.entries(cards)) {
      const block = panel(id).match(/<(\w+)[^>]*\bdata-cleaned-text\b[\s\S]*?<\/\1>/)?.[0];
      assert.equal(Boolean(block), entry.cleaned_text.length > 0, `${id}: cleaned block`);
      for (const c of entry.cleaned_text) {
        const { model, pages } = describeCleanedText(c);
        assert.ok(block.includes(model), `${id}: ${model}`);
        assert.ok(block.includes(pages), `${id}: ${pages}`);
      }
    }
  });

  test("the panel never asserts a negative, and links only http(s) or site paths", () => {
    for (const id of Object.keys(cards)) {
      const html = panel(id);
      assert.doesNotMatch(html, /not previously released|never released|first time released/i, id);
      for (const [, href] of html.matchAll(/\bhref="?([^"\s>]+)/g)) {
        assert.ok(/^\/(?!\/)/.test(href) || citationHref(href.replaceAll("&amp;", "&")), `${id}: ${href}`);
      }
    }
  });
});
