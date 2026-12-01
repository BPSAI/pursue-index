// Stub: behaviour lands in the next commit.
export type SortKey = "published" | "document";
export interface ListingState { tags: string[]; agencies: string[]; releases: string[]; q: string; sort: SortKey }
export interface ListingItem {
  id: string; title: string; subtitle: string; summary: string; tags: string[];
  agencies: string[]; releases: string[]; earliestDate: string | null; published: string;
}
export function parseListingQuery(_s: string): ListingState { return { tags: ["?"], agencies: [], releases: [], q: "", sort: "published" }; }
export function serializeListingQuery(_s: ListingState): string { return "?"; }
export function matchesListing(_i: ListingItem, _s: ListingState): boolean { return false; }
export function orderListing(i: ListingItem[], _k: SortKey): ListingItem[] { return i; }
export function decadeOf(_d: string | null): string { return ""; }
export function groupByDecade(_i: ListingItem[]): { label: string; items: ListingItem[] }[] { return []; }
export function latestRelease(_r: string[]): string | null { return ""; }
