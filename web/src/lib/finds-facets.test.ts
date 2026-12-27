import { describe, test } from "node:test";
import assert from "node:assert/strict";

import { findFacets, releaseNumbers, releaseLabel } from "./finds-facets.ts";

// Fixture manifest: three distinct release dates (out of order on purpose)
// so the release number is the rank of the date, not the row order.
const manifest = {
  cards: [
    { card_id: "aaaa000000000001", agency: "FBI", release_date: "6/12/2026", incident_date: "8/14/1952" },
    { card_id: "aaaa000000000002", agency: "CIA", release_date: "5/8/2026", incident_date: "1947" },
    { card_id: "aaaa000000000003", agency: "FBI", release_date: "11/20/2026", incident_date: "Late 1950" },
    { card_id: "aaaa000000000004", agency: "NASA", release_date: "5/8/2026", incident_date: null },
    { card_id: "aaaa000000000005", agency: "NASA", release_date: "5/8/2026", incident_date: "Undated" },
  ],
};
const entry = (cards: string[]) => ({ data: { cards } });
const approved = (pairs: Record<string, string | null>) => ({
  entries: Object.entries(pairs).map(([card_id, display_date]) => ({ card_id, display_date })),
});

describe("releaseNumbers", () => {
  test("numbers distinct release dates in calendar order from 1", () => {
    const n = releaseNumbers(manifest);
    assert.equal(n.get("5/8/2026"), 1);
    assert.equal(n.get("6/12/2026"), 2);
    assert.equal(n.get("11/20/2026"), 3);
  });
  test("label reads Release N", () => {
    assert.equal(releaseLabel(3), "Release 3");
  });
});

describe("findFacets", () => {
  test("releases: one label per distinct release, ordered by number", () => {
    const f = findFacets(entry(["aaaa000000000003", "aaaa000000000002", "aaaa000000000004"]), manifest, approved({}));
    assert.deepEqual(f.releases, ["Release 1", "Release 3"]);
  });
  test("agencies: distinct and sorted", () => {
    const f = findFacets(entry(["aaaa000000000004", "aaaa000000000001", "aaaa000000000003"]), manifest, approved({}));
    assert.deepEqual(f.agencies, ["FBI", "NASA"]);
  });
  test("earliestDate falls back to the manifest date when nothing is approved", () => {
    const f = findFacets(entry(["aaaa000000000001", "aaaa000000000002"]), manifest, approved({}));
    assert.equal(f.earliestDate, "1947");
  });
  test("an approved display date wins over the manifest date for that card", () => {
    const f = findFacets(entry(["aaaa000000000001", "aaaa000000000002"]), manifest, approved({ aaaa000000000001: "1946-03-02" }));
    assert.equal(f.earliestDate, "1946-03-02");
  });
  test("an abstention is undated, not the manifest date", () => {
    const abstained = { entries: [{ card_id: "aaaa000000000001", display_date: null, display_date_abstention: "no evidence" }] };
    assert.equal(findFacets(entry(["aaaa000000000001"]), manifest, abstained).earliestDate, null);
  });
  test("a null display date with no abstention falls back to the manifest date", () => {
    const f = findFacets(entry(["aaaa000000000001"]), manifest, approved({ aaaa000000000001: null }));
    assert.equal(f.earliestDate, "1952-08-14");
  });
  test("full manifest dates normalise to ISO", () => {
    const f = findFacets(entry(["aaaa000000000001"]), manifest, approved({}));
    assert.equal(f.earliestDate, "1952-08-14");
  });
  test("free-form dates yield their year; undated and missing yield null", () => {
    assert.equal(findFacets(entry(["aaaa000000000003"]), manifest, approved({})).earliestDate, "1950");
    assert.equal(findFacets(entry(["aaaa000000000004"]), manifest, approved({})).earliestDate, null);
    assert.equal(findFacets(entry(["aaaa000000000005"]), manifest, approved({})).earliestDate, null);
  });
  test("unknown card ids are ignored; no cards gives empty facets", () => {
    const f = findFacets(entry(["ffffffffffffffff"]), manifest, approved({}));
    assert.deepEqual(f, { releases: [], agencies: [], earliestDate: null });
    assert.deepEqual(findFacets(entry([]), manifest, approved({})), { releases: [], agencies: [], earliestDate: null });
  });
  test("tolerates a missing displayDates argument shape", () => {
    const f = findFacets(entry(["aaaa000000000002"]), manifest, { entries: [] });
    assert.equal(f.earliestDate, "1947");
  });
});

describe("contract with the entry page", () => {
  test("findFacets takes (entry, manifest, displayDates) and returns exactly releases, agencies, earliestDate", () => {
    assert.equal(findFacets.length, 3);
    const f = findFacets(entry(["aaaa000000000001"]), manifest, approved({}));
    assert.deepEqual(Object.keys(f).sort(), ["agencies", "earliestDate", "releases"]);
  });
});
