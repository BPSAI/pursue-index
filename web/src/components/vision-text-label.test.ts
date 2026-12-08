/**
 * Text written by the vision pass is labelled as observations wherever a card
 * page shows it, never as OCR and never with a confidence figure. The
 * components are rendered for real (esbuild + render-to-string).
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { leadTextsByCard, VISION_MARKER } from "../lib/card-lead-text.ts";
import { cardTextKind } from "../lib/vision-text.ts";

const bundle = await build({
  stdin: {
    contents: `
      import { h } from "preact";
      import { renderToString } from "preact-render-to-string";
      import CardPageBlock from "./CardPageBlock.tsx";
      import CardReaderView from "./CardReaderView.tsx";
      export const pageBlock = (props) => renderToString(h(CardPageBlock, props));
      export const reader = (props) => renderToString(h(CardReaderView, props));
    `,
    resolveDir: fileURLToPath(new URL(".", import.meta.url)),
    loader: "js",
  },
  bundle: true,
  write: false,
  format: "esm",
  platform: "node",
  jsx: "automatic",
  jsxImportSource: "preact",
});
const rendered = await import(
  `data:text/javascript;base64,${Buffer.from(bundle.outputFiles[0].text).toString("base64")}`
);

const IMAGE = "[[IMAGE-OBSERVATIONS via pursue vision pass, claude-opus-4-8]]\n\nA bright dot.";
const OCR = "MEMORANDUM FOR RECORD";

const visible = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

function block(text: string, engine: string, confidence: number, assetType: string): string {
  return visible(rendered.pageBlock({
    pageData: { page: 1, text, engine, confidence, anchorId: "page-1" },
    assetType, expanded: true, onToggle() {}, highlightRegex: null, isActiveHighlightPage: false,
  }));
}

const reader = (text: string) => visible(
  rendered.reader({ pages: [{ page: 1, text }], initialPage: 1, onSwitchToRaw() {} }),
);

for (const [assetType, engine, confidence, unit] of [
  ["IMG", "vision-observations", 100, "IMAGE 1"],
  // An image-only page inside a document keeps its OCR row's engine and score.
  ["PDF", "llm", 10, "PAGE 1"],
] as const) {
  test(`${assetType}: a description is labelled image observations, with no confidence`, () => {
    const html = block(IMAGE, engine, confidence, assetType);
    assert.ok(html.includes(`${unit} · Image observations`), html);
    assert.ok(html.includes("A bright dot."));
    assert.doesNotMatch(html, /\d%|not yet reviewed/i);
  });
}

test("OCR text keeps its page, confidence and engine", () => {
  const html = block(OCR, "llm", 87, "PDF");
  assert.match(html, /PAGE 1 · 87% · llm/);
  assert.doesNotMatch(html, /observations/i);
});

test("the reader view does not call a description OCR", () => {
  assert.match(reader(IMAGE), /image observations by an AI vision model/i);
  assert.doesNotMatch(reader(IMAGE), /formatted from OCR|transcript|not yet reviewed/i);
  assert.match(reader(OCR), /formatted from OCR/);
  assert.doesNotMatch(reader(OCR), /observations/i);
});

test("the marker is the one the pipeline writes", () => {
  const source = readFileSync(
    new URL("../../../src/pursue_index/page_text.py", import.meta.url), "utf8",
  );
  assert.ok(source.includes(`OBSERVATIONS_HEADER = "${VISION_MARKER}"`));
});

test("blank pages do not decide what a card's text is", () => {
  const kind = (...texts: string[]) =>
    cardTextKind(leadTextsByCard(texts.map((text, i) => ({ card_id: "c", page: i + 1, text }))).c);
  assert.equal(kind(IMAGE, " "), "image");
  assert.equal(kind(IMAGE, OCR), "mixed");
  assert.equal(kind(OCR, ""), "ocr");
  assert.equal(kind(), "ocr");
});
