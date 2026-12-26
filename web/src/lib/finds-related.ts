/**
 * Related /finds entries and the "back to the filtered list" query. Pure: no
 * I/O, so the entry page and the tests share one answer.
 */

export interface RelatedEntry {
  id: string;
  data: { title: string; cards: readonly string[]; supplements?: string | null };
}
export interface RelatedLink {
  id: string;
  title: string;
}

/**
 * Entries that share a card with `entry`, that `entry` supplements, or that
 * supplement it. Never `entry` itself; each entry appears once; ordered by id.
 */
export function relatedFinds(entry: RelatedEntry, all: readonly RelatedEntry[]): RelatedLink[] {
  const mine = new Set(entry.data.cards);
  const out = new Map<string, RelatedLink>();
  for (const other of all) {
    if (other.id === entry.id) continue;
    const sharesCard = other.data.cards.some((c) => mine.has(c));
    const supplementedByMe = entry.data.supplements === other.id;
    const supplementsMe = other.data.supplements === entry.id;
    if (sharesCard || supplementedByMe || supplementsMe) {
      out.set(other.id, { id: other.id, title: other.data.title });
    }
  }
  return [...out.values()].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
}

/**
 * The listing query ("?tag=x") a breadcrumb should return to. When the reader
 * came from the listing, its query is authoritative (empty if unfiltered).
 * Otherwise (e.g. via a related-entry link) the last query remembered for this
 * tab is used. Anything that is not a plain same-origin query yields "".
 */
export function listingReturnSearch(
  referrer: string,
  origin: string,
  base: string,
  stored: string | null,
): string {
  const ok = (s: string | null) => (s && s.startsWith("?") && s.length > 1 ? s : "");
  try {
    const url = new URL(referrer);
    const path = url.pathname.replace(/\/$/, "");
    if (url.origin === origin && path === `${base}/finds`) return ok(url.search);
  } catch {
    // no usable referrer: fall through to the stored query
  }
  return ok(stored);
}
