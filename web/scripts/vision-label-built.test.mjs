// Checks the heading over a card's text on the built card pages against the
// text pages.json publishes for that card. It reads dist/card/<id>/index.html,
// so it skips unless `npm run build` has run first.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { readAssetJsonSync } from "../src/lib/chunked-asset.js";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const built = existsSync(join(web, "dist", "card"));
const MARKER = "[[IMAGE-OBSERVATIONS via pursue vision pass";

const textsByCard = new Map();
const pages = readAssetJsonSync(join(web, "public/data/pages.json"), { existsSync, readFileSync });
for (const { card_id, text } of pages) {
  if (!text?.trim()) continue;
  textsByCard.set(card_id, [...(textsByCard.get(card_id) ?? []), text.startsWith(MARKER)]);
}

function heading(cardId) {
  const html = readFileSync(join(web, "dist/card", cardId, "index.html"), "utf8");
  const section = html.slice(html.search(/<section[^>]*id="ocr"/));
  return section.match(/<h2[^>]*>([\s\S]*?)<\/h2>/)[1]
    .replace(/<[^>]+>/g, "").replace("▸", "").replace(/\s+/g, " ").trim();
}

const EXPECTED = {
  description: ["MACHINE-WRITTEN DESCRIPTION", (v) => v.every(Boolean)],
  mixed: ["OCR TRANSCRIPT AND MACHINE-WRITTEN DESCRIPTIONS", (v) => v.some(Boolean) && !v.every(Boolean)],
  ocr: ["OCR TRANSCRIPT", (v) => !v.some(Boolean)],
};

for (const [kind, [expected, matches]] of Object.entries(EXPECTED)) {
  test(`built card pages: ${kind} cards are headed "${expected}"`, { skip: !built }, () => {
    const ids = [...textsByCard].filter(([, v]) => matches(v)).map(([id]) => id)
      .filter((id) => existsSync(join(web, "dist/card", id, "index.html")));
    assert.ok(ids.length > 0, `no ${kind} card to check`);
    const wrong = ids.filter((id) => heading(id) !== expected).map((id) => `${id}: ${heading(id)}`);
    assert.deepEqual(wrong, []);
  });
}
