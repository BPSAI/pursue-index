/**
 * "Undated" means one thing on every page: the card page and the /finds
 * facets both resolve a card's date through `resolveCardDate`, and
 * `findFacets` agrees with it for range-only, abstained and bare entries.
 */

import { describe, test } from "node:test";
import assert from "node:assert/strict";

import { resolveCardDate } from "./display-date.ts";
import { findFacets } from "./finds-facets.ts";

const manifest = {
  cards: [{ card_id: "c1", agency: "FBI", release_date: "5/8/2026", incident_date: "8/14/1952" }],
};
const facetFor = (entries: object[]) =>
  findFacets({ data: { cards: ["c1"] } }, manifest, { entries: entries as never }).earliestDate;

describe("one undated rule", () => {
  test("range-only entry: the start of the range", () => {
    const e = { card_id: "c1", display_date: null, display_date_range: ["1947-06", "1947-07"] as [string, string] };
    assert.deepEqual(resolveCardDate(e, "8/14/1952"), { kind: "curated", value: "1947-06" });
    assert.equal(facetFor([e]), "1947");
  });
  test("abstention: undated on both", () => {
    const e = { card_id: "c1", display_date: null, display_date_abstention: "no usable evidence" };
    assert.deepEqual(resolveCardDate(e, "8/14/1952"), { kind: "undated", value: null });
    assert.equal(facetFor([e]), null);
  });
  test("neither: falls back to the manifest incident date on both", () => {
    const e = { card_id: "c1", display_date: null };
    assert.deepEqual(resolveCardDate(e, "8/14/1952"), { kind: "manifest", value: "8/14/1952" });
    assert.equal(facetFor([e]), "1952-08-14");
  });
  test("an approved display date wins", () => {
    const e = { card_id: "c1", display_date: "1946-03-02", display_date_range: ["1940", "1941"] as [string, string] };
    assert.deepEqual(resolveCardDate(e, "8/14/1952"), { kind: "curated", value: "1946-03-02" });
    assert.equal(facetFor([e]), "1946-03-02");
  });
  test("no entry at all is the manifest date", () => {
    assert.deepEqual(resolveCardDate(null, null), { kind: "manifest", value: null });
  });
});
