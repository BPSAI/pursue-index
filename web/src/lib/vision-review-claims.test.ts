/**
 * The pages that describe the vision pass keep videos apart from images. The
 * image wording is held to data/vision-review-record.json by
 * tests/unit/test_vision_review_record.py; the record covers no videos, so
 * these pages must call a video description machine-written, not yet reviewed.
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const page = (name: string) =>
  readFileSync(new URL(`../pages/${name}.astro`, import.meta.url), "utf8")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

for (const name of ["methodology", "about", "index"]) {
  test(`${name}: a video description is called machine-written, not yet reviewed`, () => {
    assert.match(page(name), /\bvideos?\b[^.]*machine-written, not yet reviewed\./i);
  });

  test(`${name}: "not yet reviewed" is only ever said of videos`, () => {
    const denials = page(name).split(/\.\s/).filter((s) => /not yet (been )?reviewed/i.test(s));
    assert.ok(denials.length > 0);
    for (const sentence of denials) assert.match(sentence, /\bvideos?\b/i);
  });
}
