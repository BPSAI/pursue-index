// Checks the built /finds/ page against the facet helper. It reads
// dist/finds/index.html, so it skips unless `npm run build` has run first.
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { findFacets } from "../src/lib/finds-facets.ts";
import { matchesListing, parseListingQuery } from "../src/lib/finds-listing.ts";

const here = dirname(fileURLToPath(import.meta.url));
const web = join(here, "..");
const page = join(web, "dist", "finds", "index.html");
const built = existsSync(page);

function frontmatter(text) {
  const fm = text.split(/^---\s*$/m)[1] ?? "";
  const list = (key) => {
    const inline = fm.match(new RegExp(`^${key}:\\s*\\[(.*)\\]\\s*$`, "m"));
    if (inline) return inline[1].split(",").map((s) => s.trim().replace(/^["']|["']$/g, "")).filter(Boolean);
    const block = fm.match(new RegExp(`^${key}:\\s*\\n((?:[ \\t]*-[^\\n]*\\n?)+)`, "m"));
    if (!block) return [];
    return block[1].split("\n").map((l) => l.replace(/^\s*-\s*/, "").trim().replace(/^["']|["']$/g, "")).filter(Boolean);
  };
  const slug = fm.match(/^slug:\s*["']?([^"'\n]+?)["']?\s*$/m)?.[1];
  return { slug, cards: list("cards"), tags: list("tags"), draft: /^draft:\s*true\s*$/m.test(fm) };
}

function readPublished() {
  const dir = join(web, "src/content/finds");
  // Recursive, like the content collection's `**/*.{md,mdx}` glob loader.
  return readdirSync(dir, { recursive: true })
    .map(String)
    .filter((f) => /\.mdx?$/.test(f))
    .map((f) => {
      const fm = frontmatter(readFileSync(join(dir, f), "utf8"));
      return { ...fm, id: fm.slug ?? f.replace(/\.mdx?$/, "") };
    })
    .filter((e) => !e.draft);
}

describe("built /finds/ page", { skip: !built && "dist/ not built" }, () => {
  // Inputs are read only when the build exists; otherwise the suite is skipped.
  const manifest = built ? JSON.parse(readFileSync(join(web, "src/data/manifest.json"), "utf8")) : null;
  const displayDates = built ? JSON.parse(readFileSync(join(web, "..", "data/display_dates.json"), "utf8")) : null;
  const published = built ? readPublished() : [];
  const html = built ? readFileSync(page, "utf8") : "";
  const rendered = [...html.matchAll(/<li\b[^>]*\bdata-id="?([^"\s>]+)/g)].map((m) => m[1]);
  const data = built
    ? JSON.parse(html.match(/<script[^>]*id="?finds-data"?[^>]*>([\s\S]*?)<\/script>/)[1])
    : [];

  test("every published entry is rendered, exactly once", () => {
    assert.deepEqual([...rendered].sort(), published.map((e) => e.id).sort());
  });

  test("the default list is one flat list, strictly newest published first", () => {
    const byId = new Map(data.map((d) => [d.id, d.published]));
    const dates = rendered.map((id) => byId.get(id));
    for (let i = 1; i < dates.length; i++) {
      assert.ok(dates[i - 1] >= dates[i], `${rendered[i - 1]} (${dates[i - 1]}) before ${rendered[i]} (${dates[i]})`);
    }
    assert.ok(!/<h2\b[^>]*\bid="decade-/.test(html), "no decade headers in the default view");
  });

  test("the filter controls ship hidden, so the full list needs no script", () => {
    assert.match(html, /<section[^>]*id="?finds-controls"?[^>]*\bhidden\b/);
    assert.ok(!/<li\b[^>]*\bdata-id[^>]*\bhidden\b/.test(html));
  });

  const queries = ["agency=NASA", "release=Release+8", "tag=nasa", "agency=FBI&release=Release+3", "tag=radar&agency=CIA"];
  for (const qs of queries) {
    test(`query "${qs}" shows exactly the entries the facet helper assigns`, () => {
      const s = parseListingQuery(qs);
      const expected = published
        .filter((e) => {
          const f = findFacets({ data: { cards: e.cards } }, manifest, displayDates);
          const any = (want, have) => want.length === 0 || want.some((w) => have.includes(w));
          return any(s.tags, e.tags) && any(s.agencies, f.agencies) && any(s.releases, f.releases);
        })
        .map((e) => e.id)
        .sort();
      const shown = data.filter((i) => matchesListing(i, s)).map((i) => i.id).sort();
      assert.deepEqual(shown, expected);
    });
  }
});
