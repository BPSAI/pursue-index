/**
 * Filter, sort, group and URL-query logic for the /finds listing. Pure, and
 * shared by the build-time render and the in-page script so both agree on
 * which entries a given query shows.
 */

export type SortKey = "published" | "document";

export interface ListingState {
  tags: string[];
  agencies: string[];
  releases: string[];
  q: string;
  sort: SortKey;
}

export interface ListingItem {
  id: string;
  title: string;
  subtitle: string;
  summary: string;
  tags: string[];
  agencies: string[];
  releases: string[];
  earliestDate: string | null;
  /** ISO date the entry was published. */
  published: string;
}

export function parseListingQuery(search: string): ListingState {
  const p = new URLSearchParams(search);
  const sort: SortKey = p.get("sort") === "document" ? "document" : "published";
  return {
    tags: p.getAll("tag"),
    agencies: p.getAll("agency"),
    releases: p.getAll("release"),
    q: p.get("q") ?? "",
    sort,
  };
}

/** Query string without the leading "?"; empty for the default state. */
export function serializeListingQuery(s: ListingState): string {
  const p = new URLSearchParams();
  for (const t of s.tags) p.append("tag", t);
  for (const a of s.agencies) p.append("agency", a);
  for (const r of s.releases) p.append("release", r);
  if (s.q.trim()) p.set("q", s.q);
  if (s.sort !== "published") p.set("sort", s.sort);
  return p.toString();
}

const anyOf = (wanted: string[], have: string[]) =>
  wanted.length === 0 || wanted.some((w) => have.includes(w));

export function matchesListing(item: ListingItem, s: ListingState): boolean {
  if (!anyOf(s.tags, item.tags)) return false;
  if (!anyOf(s.agencies, item.agencies)) return false;
  if (!anyOf(s.releases, item.releases)) return false;
  const words = s.q.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const hay = `${item.title} ${item.subtitle} ${item.summary}`.toLowerCase();
  return words.every((w) => hay.includes(w));
}

export function orderListing(items: readonly ListingItem[], sort: SortKey): ListingItem[] {
  const byPublished = (a: ListingItem, b: ListingItem) =>
    b.published.localeCompare(a.published) || a.id.localeCompare(b.id);
  const out = items.slice();
  if (sort === "published") return out.sort(byPublished);
  return out.sort((a, b) => {
    if (a.earliestDate === null && b.earliestDate !== null) return 1;
    if (b.earliestDate === null && a.earliestDate !== null) return -1;
    if (a.earliestDate !== null && b.earliestDate !== null) {
      const c = b.earliestDate.localeCompare(a.earliestDate);
      if (c !== 0) return c;
    }
    return byPublished(a, b);
  });
}

export const UNDATED = "Undated";

export function decadeOf(date: string | null): string {
  const y = date?.match(/^(\d{4})/);
  if (!y) return UNDATED;
  return `${Math.floor(Number(y[1]) / 10) * 10}s`;
}

/** Decade groups, newest first with Undated last; items keep their incoming order. */
export function groupByDecade(
  items: readonly ListingItem[],
): { label: string; items: ListingItem[] }[] {
  const groups = new Map<string, ListingItem[]>();
  for (const it of items) {
    const label = decadeOf(it.earliestDate);
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label)!.push(it);
  }
  const rank = (l: string) => (l === UNDATED ? -Infinity : parseInt(l, 10));
  return [...groups.entries()]
    .sort((a, b) => rank(b[0]) - rank(a[0]))
    .map(([label, its]) => ({ label, items: its }));
}

/**
 * How the list is laid out for a sort. "Newest published" is one flat, unlabelled
 * list, newest first across the whole page; decade groups appear only in the
 * document-date view the visitor picks.
 */
export function layoutListing(
  items: readonly ListingItem[],
  sort: SortKey,
): { label: string | null; items: ListingItem[] }[] {
  if (sort === "published") return [{ label: null, items: orderListing(items, "published") }];
  return groupByDecade(orderListing(items, sort));
}

export function latestRelease(labels: readonly string[]): string | null {
  let best: string | null = null;
  let bestN = -1;
  for (const l of labels) {
    const n = parseInt(l.replace(/\D+/g, ""), 10);
    if (n > bestN) {
      bestN = n;
      best = l;
    }
  }
  return best;
}
