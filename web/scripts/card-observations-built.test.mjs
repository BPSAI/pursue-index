// Reticle positions on card pages: the vision model's own readings, never shown
// as OCR. Covers every card in the review record's exception. The built-page
// checks read dist/card/, so they skip unless `npm run build` has run first.
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

import { readAssetJsonSync } from "../src/lib/chunked-asset.js";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const dist = join(web, "dist", "card");
const readJson = (path) => JSON.parse(readFileSync(path, "utf8"));
const EXCEPTION = "Reticle positions are the vision model's own readings, not confirmed by the Operator";
const RETICLE = /reticle position \[/i;

const [review] = readJson(join(web, "../data/vision-review-record.json")).reviews;
const excepted = review.exceptions.flatMap((e) => e.card_ids);
const rows = readAssetJsonSync(join(web, "public/data/pages.json"), { existsSync, readFileSync });
const exceptedRows = rows.filter((r) => excepted.includes(r.card_id));
// The review record and its exception cover images, never a video's description.
const isVideo = (r) => /^\[\[IMAGE-OBSERVATIONS [^\]]*, video keyframes\]\]/.test(r.text);
const isImageDescription = (r) => r.text.startsWith("[[IMAGE-OBSERVATIONS ") && !isVideo(r);
const positionRows = rows.filter((r) => RETICLE.test(r.text) && !isVideo(r));

const decode = (html) =>
  html.replaceAll("&#39;", "'").replaceAll("&#x27;", "'").replaceAll("&quot;", '"').replaceAll("&amp;", "&");
const visible = (html) =>
  decode(html.replace(/<(script|style)\b[\s\S]*?<\/\1>/g, " ").replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ");

/** The island's page views, rendered to HTML the way the browser would. */
async function renderer() {
  const { outputFiles } = await build({
    stdin: {
      contents: `
        import { h } from "preact";
        import { renderToString } from "preact-render-to-string";
        import CardPageBlock from "./src/components/CardPageBlock.tsx";
        import CardReaderView from "./src/components/CardReaderView.tsx";
        export const raw = (row) => renderToString(h(CardPageBlock, {
          pageData: { ...row, anchorId: "page-" + row.page }, expanded: true,
          onToggle() {}, highlightRegex: null, isActiveHighlightPage: false }));
        export const reader = (row) => renderToString(h(CardReaderView, {
          pages: [row], initialPage: 1, assetUrl: null, onSwitchToRaw() {} }));`,
      resolveDir: web,
    },
    bundle: true,
    write: false,
    format: "esm",
    jsx: "automatic",
    jsxImportSource: "preact",
  });
  return import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].contents).toString("base64")}`);
}

test("the record excepts 31 cards, and only those publish a reticle position", () => {
  assert.equal(excepted.length, 31);
  assert.equal(positionRows.length, 8);
  for (const row of positionRows) assert.ok(excepted.includes(row.card_id), row.card_id);
});

test("a page giving a reticle position is labelled image observations, with no confidence", async () => {
  const { raw, reader } = await renderer();
  for (const row of positionRows) {
    for (const html of [raw(row), reader(row)]) {
      const text = visible(html);
      assert.match(text, RETICLE, row.card_id);
      assert.match(text, /image observations/i, row.card_id);
      assert.doesNotMatch(text, /\d%|\bOCR\b|transcript/i, row.card_id);
    }
  }
});

test("an OCR page keeps its confidence and engine", async () => {
  const { raw, reader } = await renderer();
  const row = exceptedRows.find((r) => !positionRows.includes(r));
  assert.match(visible(raw(row)), new RegExp(`${Math.round(row.confidence)}% · ${row.engine}`));
  assert.match(visible(reader(row)), /formatted from OCR/);
});

describe("built card pages", { skip: !existsSync(dist) && "dist/ not built" }, () => {
  const pages = new Map(excepted.map((id) => [id, readFileSync(join(dist, id, "index.html"), "utf8")]));

  test("every excepted card states the exception beside its text", () => {
    const silent = excepted.filter((id) => {
      const html = pages.get(id);
      const start = html.search(/<section[^>]*\bid="?ocr"?[\s>]/);
      assert.notEqual(start, -1, id);
      return !visible(html.slice(start, html.indexOf("</section>", start))).includes(EXCEPTION);
    });
    assert.deepEqual(silent, []);
  });

  test("every card showing an image description states the review", () => {
    const described = [...new Set(rows.filter(isImageDescription).map((r) => r.card_id))];
    assert.ok(described.length > 0);
    const silent = described.filter((id) => {
      const html = readFileSync(join(dist, id, "index.html"), "utf8");
      const start = html.search(/<section[^>]*\bid="?ocr"?[\s>]/);
      const text = visible(html.slice(start, html.indexOf("</section>", start)));
      const [ld] = html.match(/\{[^<]*"@type":"DigitalDocument"[^<]*/);
      // The test above covers the rest of the claim: except that the reticle
      // positions could not be confirmed and are the vision model's own readings.
      return ![text, ld].every((s) => /reviewed by the Operator/.test(s) && !/not yet reviewed/i.test(s));
    });
    assert.deepEqual(silent, []);
  });

  test("a card giving reticle positions has no OCR or transcript label", () => {
    const labelled = positionRows
      .map((r) => r.card_id)
      .filter((id) => /OCR (transcript|text)/i.test(visible(pages.get(id))));
    assert.deepEqual(labelled, []);
  });

  test("every excepted card's JSON-LD states the exception, and not in the document's text", () => {
    const wrong = excepted.filter((id) => {
      const doc = [...pages.get(id).matchAll(/<script[^>]*application\/ld\+json[^>]*>([\s\S]*?)<\/script>/g)]
        .flatMap(([, json]) => JSON.parse(json))
        .find((ld) => ld["@type"] === "DigitalDocument");
      assert.ok(doc, id);
      const description = doc.image?.description?.text;
      const stated = description ?? doc.comment?.text ?? "";
      return !stated.includes(EXCEPTION) || /reticle/i.test(doc.text ?? "");
    });
    assert.deepEqual(wrong, []);
  });
});
