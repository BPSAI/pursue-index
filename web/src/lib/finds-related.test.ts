import { describe, test } from "node:test";
import assert from "node:assert/strict";

import { relatedFinds, listingReturnSearch } from "./finds-related.ts";

const e = (id: string, cards: string[], supplements?: string, title = id) => ({
  id,
  data: { title, cards, supplements },
});
const all = [
  e("a", ["c1", "c2"]),
  e("b", ["c2"]),
  e("c", ["c9"], "a"),
  e("d", ["c8"]),
  e("z", ["c1"], "q-missing"),
];

describe("relatedFinds", () => {
  test("includes entries that share a card", () => {
    const ids = relatedFinds(all[1], all).map((r) => r.id);
    assert.ok(ids.includes("a"));
  });
  test("includes entries this one supplements", () => {
    const ids = relatedFinds(all[2], all).map((r) => r.id);
    assert.deepEqual(ids, ["a"]);
  });
  test("includes entries that supplement this one", () => {
    const ids = relatedFinds(all[0], all).map((r) => r.id);
    assert.ok(ids.includes("c"));
  });
  test("never links to itself", () => {
    for (const x of all) assert.ok(!relatedFinds(x, all).some((r) => r.id === x.id));
  });
  test("de-duplicates an entry related two ways", () => {
    const pair = [e("a", ["c1"]), e("c", ["c1"], "a")];
    const r = relatedFinds(pair[0], pair);
    assert.equal(r.length, 1);
    assert.equal(r[0].id, "c");
  });
  test("stable order: by id regardless of input order", () => {
    const rev = [...all].reverse();
    assert.deepEqual(
      relatedFinds(all[0], all).map((r) => r.id),
      relatedFinds(all[0], rev).map((r) => r.id),
    );
    assert.deepEqual(relatedFinds(all[0], all).map((r) => r.id), ["b", "c", "z"]);
  });
  test("empty when nothing relates; dangling supplements ignored", () => {
    assert.deepEqual(relatedFinds(all[3], all), []);
  });
  test("returns id and title only", () => {
    assert.deepEqual(relatedFinds(all[2], all), [{ id: "a", title: "a" }]);
  });
});

describe("listingReturnSearch", () => {
  const origin = "https://x.test";
  test("returns the query when the referrer is the listing", () => {
    assert.equal(listingReturnSearch("https://x.test/finds/?tag=a&q=b", origin, "", null), "?tag=a&q=b");
  });
  test("honours a base path", () => {
    assert.equal(listingReturnSearch("https://x.test/idx/finds?tag=a", origin, "/idx", null), "?tag=a");
  });
  test("falls back to the stored query when the referrer is another page", () => {
    assert.equal(listingReturnSearch("https://x.test/finds/other", origin, "", "?tag=a"), "?tag=a");
  });
  test("ignores cross-origin referrers and non-query strings", () => {
    assert.equal(listingReturnSearch("https://evil.test/finds/?tag=a", origin, "", null), "");
    assert.equal(listingReturnSearch("", origin, "", "javascript:1"), "");
  });
  test("empty when the listing had no filters", () => {
    assert.equal(listingReturnSearch("https://x.test/finds/", origin, "", "?old=1"), "");
  });
});
