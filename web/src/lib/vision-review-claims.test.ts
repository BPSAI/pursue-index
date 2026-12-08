/**
 * No record in the repo shows a person reviewing the vision descriptions, so
 * the site must not say one did. When reviews are recorded, derive the wording
 * from that record and change this test with it.
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const page = (name: string) =>
  readFileSync(new URL(`../pages/${name}.astro`, import.meta.url), "utf8")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

for (const name of ["methodology", "about", "index"]) {
  test(`${name}: vision descriptions are not called reviewed or verified`, () => {
    assert.doesNotMatch(page(name), /operator[- ](reviewed|verified)/i);
  });

  test(`${name}: vision descriptions are called machine-written and not yet reviewed`, () => {
    assert.match(page(name), /machine-written/i);
    assert.match(page(name), /not yet (been )?reviewed/i);
  });
}
