import { describe, test } from "node:test";
import assert from "node:assert/strict";

import {
  parseListingQuery,
  serializeListingQuery,
  matchesListing,
  orderListing,
  groupByDecade,
  decadeOf,
  latestRelease,
  layoutListing,
  type ListingItem,
} from "./finds-listing.ts";

const item = (over: Partial<ListingItem>): ListingItem => ({
  id: "x",
  title: "T",
  subtitle: "",
  summary: "",
  tags: [],
  agencies: [],
  releases: [],
  earliestDate: null,
  published: "2026-01-01",
  ...over,
});

const items: ListingItem[] = [
  item({ id: "a", title: "Radar Return", summary: "Oak Ridge", tags: ["radar", "doe"], agencies: ["FBI"], releases: ["Release 1"], earliestDate: "1951-01-05", published: "2026-05-09" }),
  item({ id: "b", title: "Apollo", subtitle: "Light flashes", tags: ["nasa"], agencies: ["NASA"], releases: ["Release 1", "Release 8"], earliestDate: "1972-12-01", published: "2026-06-01" }),
  item({ id: "c", title: "Undated thing", tags: ["radar"], agencies: ["FBI", "CIA"], releases: ["Release 3"], earliestDate: null, published: "2026-07-01" }),
  item({ id: "d", title: "Early", tags: [], agencies: ["CIA"], releases: ["Release 3"], earliestDate: "1948", published: "2026-04-01" }),
];
const ids = (xs: ListingItem[]) => xs.map((x) => x.id);

describe("query state round trip", () => {
  test("empty query is the default state", () => {
    const s = parseListingQuery("");
    assert.deepEqual(s, { tags: [], agencies: [], releases: [], q: "", sort: "published" });
    assert.equal(serializeListingQuery(s), "");
  });
  test("every field survives parse(serialize(state))", () => {
    const s = { tags: ["radar", "nasa"], agencies: ["Department of War"], releases: ["Release 3"], q: "light flash", sort: "document" as const };
    const qs = serializeListingQuery(s);
    assert.deepEqual(parseListingQuery(qs), s);
    assert.deepEqual(parseListingQuery("?" + qs), s);
  });
  test("a hand-written query parses", () => {
    const s = parseListingQuery("?tag=radar&agency=FBI&release=Release+3&q=oak&sort=document");
    assert.deepEqual(s, { tags: ["radar"], agencies: ["FBI"], releases: ["Release 3"], q: "oak", sort: "document" });
  });
  test("unknown sort falls back to published; default sort is not serialised", () => {
    assert.equal(parseListingQuery("?sort=bogus").sort, "published");
    assert.equal(serializeListingQuery(parseListingQuery("?tag=a")), "tag=a");
  });
});

describe("matchesListing", () => {
  const m = (qs: string) => ids(items.filter((i) => matchesListing(i, parseListingQuery(qs))));
  test("no filters match everything", () => assert.deepEqual(m(""), ["a", "b", "c", "d"]));
  test("tag filter", () => assert.deepEqual(m("tag=radar"), ["a", "c"]));
  test("values within a facet are alternatives", () => assert.deepEqual(m("tag=radar&tag=nasa"), ["a", "b", "c"]));
  test("facets combine as AND", () => assert.deepEqual(m("tag=radar&agency=CIA"), ["c"]));
  test("agency filter matches any of an entry's agencies", () => assert.deepEqual(m("agency=FBI"), ["a", "c"]));
  test("release filter", () => assert.deepEqual(m("release=Release+3"), ["c", "d"]));
  test("text filter is case-insensitive over title, subtitle and summary", () => {
    assert.deepEqual(m("q=RADAR"), ["a"]);
    assert.deepEqual(m("q=light"), ["b"]);
    assert.deepEqual(m("q=oak"), ["a"]);
  });
  test("every word of the text filter must appear", () => {
    assert.deepEqual(m("q=oak+radar"), ["a"]);
    assert.deepEqual(m("q=oak+apollo"), []);
  });
});

describe("ordering and grouping", () => {
  test("published sort is newest first", () => {
    assert.deepEqual(ids(orderListing(items, "published")), ["c", "b", "a", "d"]);
  });
  test("document sort is newest document date first, undated last", () => {
    assert.deepEqual(ids(orderListing(items, "document")), ["b", "a", "d", "c"]);
  });
  test("decadeOf", () => {
    assert.equal(decadeOf("1952-08-14"), "1950s");
    assert.equal(decadeOf("1948"), "1940s");
    assert.equal(decadeOf(null), "Undated");
  });
  test("groups run newest decade first with Undated last, keeping the given order inside", () => {
    const g = groupByDecade(orderListing(items, "published"));
    assert.deepEqual(g.map((x) => x.label), ["1970s", "1950s", "1940s", "Undated"]);
    assert.deepEqual(g.map((x) => ids(x.items)), [["b"], ["a"], ["d"], ["c"]]);
  });
  test("latestRelease picks the highest release number across a list", () => {
    assert.equal(latestRelease(["Release 3", "Release 8", "Release 10"]), "Release 10");
    assert.equal(latestRelease([]), null);
  });
});


describe("layoutListing: the default view is one flat, newest-published list", () => {
  // Published order crosses decade boundaries: the newest entry is about the 1950s,
  // the next about the 2020s, the oldest about the 1970s.
  const mixed: ListingItem[] = [
    item({ id: "p3", earliestDate: "1972-01-01", published: "2026-03-01" }),
    item({ id: "p1", earliestDate: "1952-07-01", published: "2026-12-01" }),
    item({ id: "p2", earliestDate: "2023-10-01", published: "2026-09-15" }),
    item({ id: "p4", earliestDate: null, published: "2025-01-01" }),
  ];

  test("published: a single unlabelled group, strictly newest-first across decades", () => {
    const groups = layoutListing(mixed, "published");
    assert.equal(groups.length, 1);
    assert.equal(groups[0].label, null);
    const dates = groups[0].items.map((i) => i.published);
    assert.deepEqual(groups[0].items.map((i) => i.id), ["p1", "p2", "p3", "p4"]);
    for (let i = 1; i < dates.length; i++) assert.ok(dates[i - 1] > dates[i], "strictly newest-first");
  });

  test("document: decade groups, newest decade first, Undated last", () => {
    const groups = layoutListing(mixed, "document");
    assert.deepEqual(groups.map((g) => g.label), ["2020s", "1970s", "1950s", "Undated"]);
  });
});
