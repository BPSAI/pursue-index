/**
 * The methodology page states when the research-preview label comes off, in
 * terms a reader can check, and states two limits of the provenance record: a
 * negative prior-release finding is bounded, and dates on a card are
 * established by different means that the card names.
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../pages/methodology.astro", import.meta.url), "utf8");

/** Visible text of the <section id="..."> block, tags and JSX comments dropped. */
function sectionText(id: string): string {
  const start = source.indexOf(`<section id="${id}"`);
  assert.ok(start >= 0, `methodology page has a #${id} section`);
  const end = source.indexOf("</section>", start);
  return source
    .slice(start, end)
    .replace(/\{\/\*[\s\S]*?\*\/\}/g, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/\{" "\}/g, " ")
    .replace(/\s+/g, " ");
}

const preview = sectionText("research-preview");
const provenance = sectionText("provenance");

test("research preview: the label comes off on a stated condition, not on maturity", () => {
  assert.doesNotMatch(preview, /reaches maturity/i);
  assert.match(preview, /label comes off when all three/i);
});

test("research preview: (a) every card shows its provenance", () => {
  assert.match(preview, /every card shows its provenance/i);
  for (const part of [/where it came from/i, /when it was fetched/i, /SHA-256/, /OCR engine and model/i, /vision description/i]) {
    assert.match(preview, part);
  }
});

test("research preview: (b) every card has searchable text", () => {
  assert.match(preview, /every card has searchable text/i);
});

test("research preview: (c) the human QC backlog is closed", () => {
  assert.match(preview, /human QC backlog is closed/i);
});

test("research preview: the reader is told where each condition can be checked", () => {
  assert.match(preview, /card page/i);
  assert.match(preview, /reported per card in/i);
  assert.match(preview, /cleaned-text quality review/i);
});

test("provenance: a negative prior-release finding is bounded", () => {
  assert.match(provenance, /never establishes that a record was not released before/i);
  assert.match(provenance, /no prior release found, in the sources checked, as of the date of the check/i);
  assert.match(provenance, /No claim found/);
});

test("provenance: dates are established by different means and the card says which", () => {
  assert.match(provenance, /dates on a card are established by different means, and the card says which/i);
  for (const label of ["RELEASE", "INCIDENT", "First fetch", "Latest recorded fetch", "Established date", "Basis"]) {
    assert.ok(provenance.includes(label), `dates paragraph names the card label ${label}`);
  }
});
