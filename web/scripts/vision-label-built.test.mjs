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

function kindOf(text) {
  const header = text.match(/^\[\[IMAGE-OBSERVATIONS via pursue vision pass([^\]]*)\]\]/);
  if (!header) return "ocr";
  return header[1].endsWith(", video keyframes") ? "video" : "image";
}

const kindsByCard = new Map();
const pages = readAssetJsonSync(join(web, "public/data/pages.json"), { existsSync, readFileSync });
for (const { card_id, text } of pages) {
  if (!text?.trim()) continue;
  kindsByCard.set(card_id, (kindsByCard.get(card_id) ?? new Set()).add(kindOf(text)));
}

function heading(cardId) {
  const html = readFileSync(join(web, "dist/card", cardId, "index.html"), "utf8");
  const section = html.slice(html.search(/<section[^>]*id="ocr"/));
  return section.match(/<h2[^>]*>([\s\S]*?)<\/h2>/)[1]
    .replace(/<[^>]+>/g, "").replace("▸", "").replace(/\s+/g, " ").trim();
}

const EXPECTED = {
  image: "IMAGE OBSERVATIONS",
  video: "VIDEO OBSERVATIONS",
  "image+ocr": "OCR TRANSCRIPT AND IMAGE OBSERVATIONS",
  ocr: "OCR TRANSCRIPT",
};

for (const [kinds, expected] of Object.entries(EXPECTED)) {
  test(`built card pages: ${kinds} cards are headed "${expected}"`, { skip: !built }, () => {
    const ids = [...kindsByCard].filter(([, k]) => [...k].sort().join("+") === kinds).map(([id]) => id)
      .filter((id) => existsSync(join(web, "dist/card", id, "index.html")));
    // No video has been described yet, so that set may be empty.
    assert.ok(ids.length > 0 || kinds === "video", `no ${kinds} card to check`);
    const wrong = ids.filter((id) => heading(id) !== expected).map((id) => `${id}: ${heading(id)}`);
    assert.deepEqual(wrong, []);
  });
}
