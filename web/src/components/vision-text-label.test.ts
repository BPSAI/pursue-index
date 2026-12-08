/**
 * Text written by the vision pass is labelled as a machine-written description
 * wherever a card page shows it, never as OCR and never with a confidence
 * figure. The components are rendered for real (esbuild + render-to-string).
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { cardTextKind, VISION_TEXT_MARKER } from "../lib/vision-text.ts";

const bundle = await build({
  stdin: {
    contents: `
      import { h } from "preact";
      import { renderToString } from "preact-render-to-string";
      import { PageBlock } from "./CardOcrIsland.tsx";
      import CardReaderView from "./CardReaderView.tsx";
      export const pageBlock = (props) => renderToString(h(PageBlock, props));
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

const VISION = "[[IMAGE-OBSERVATIONS via pursue vision pass, claude-opus-4-8]]\n\nA bright dot.";
const OCR = "MEMORANDUM FOR RECORD";

const visible = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

function block(text: string, engine: string, confidence: number, assetType: string): string {
  return visible(rendered.pageBlock({
    pageData: { page: 1, text, engine, confidence, anchorId: "page-1" },
    assetType, expanded: true, onToggle() {}, highlightRegex: null, isActiveHighlightPage: false,
  }));
}

for (const [assetType, engine, confidence, unit] of [
  ["VID", "vision-observations", 100, "CLIP 1"],
  ["IMG", "vision-observations", 100, "IMAGE 1"],
  // An image-only page inside a document keeps its OCR row's engine and score.
  ["PDF", "llm", 10, "PAGE 1"],
] as const) {
  test(`${assetType}: a description is labelled machine-written, with no confidence`, () => {
    const html = block(VISION, engine, confidence, assetType);
    assert.match(html, /machine-written description/i);
    assert.match(html, /not yet reviewed/i);
    assert.doesNotMatch(html, /\d%/);
    assert.ok(html.includes(unit), html);
    assert.ok(html.includes("A bright dot."));
  });
}

test("OCR text keeps its page, confidence and engine", () => {
  const html = block(OCR, "llm", 87, "PDF");
  assert.match(html, /PAGE 1 · 87% · llm/);
  assert.doesNotMatch(html, /machine-written/i);
});

test("the reader view does not call a description OCR", () => {
  const reader = (text: string) => visible(
    rendered.reader({ pages: [{ page: 1, text }], initialPage: 1, onSwitchToRaw() {} }),
  );
  assert.match(reader(VISION), /machine-written description/i);
  assert.doesNotMatch(reader(VISION), /formatted from OCR|transcript/i);
  assert.match(reader(OCR), /formatted from OCR/);
  assert.doesNotMatch(reader(OCR), /machine-written/i);
});

test("the marker is the one the pipeline writes", () => {
  const source = readFileSync(
    new URL("../../../src/pursue_index/page_text.py", import.meta.url), "utf8",
  );
  assert.ok(source.includes(`OBSERVATIONS_HEADER = "${VISION_TEXT_MARKER}"`));
});

test("blank pages do not decide what a card's text is", () => {
  assert.equal(cardTextKind([VISION, " "]), "vision");
  assert.equal(cardTextKind([VISION, OCR]), "mixed");
  assert.equal(cardTextKind([OCR, ""]), "ocr");
  assert.equal(cardTextKind([]), "ocr");
});
