/**
 * Build-time facets for a /finds entry, derived from its `cards:` and the
 * manifest. Pure: no I/O, no clock, so the listing page, the entry page and
 * the tests all see the same answer.
 */

import { resolveCardDate, type DisplayDateLike } from "./display-date.ts";

export interface FacetCard {
  card_id: string;
  agency?: string | null;
  release_date?: string | null;
  incident_date?: string | null;
}
export interface FacetManifest {
  cards: readonly FacetCard[];
}
export interface FacetEntry {
  data: { cards: readonly string[] };
}
/** The shape of `data/display_dates.json`. Only approved dates are read. */
export interface FacetDisplayDates {
  entries?: readonly (DisplayDateLike & { card_id: string })[];
}
export interface FindFacets {
  /** Release labels ("Release 3"), ordered by release number. */
  releases: string[];
  /** Distinct agencies, sorted. */
  agencies: string[];
  /** Earliest document date: ISO "YYYY-MM-DD", or "YYYY-MM" / "YYYY" when only that is known. */
  earliestDate: string | null;
}

const MONTHS = [
  "january", "february", "march", "april", "may", "june",
  "july", "august", "september", "october", "november", "december",
];

function parseUsDate(s: string | null | undefined): number | null {
  const m = (s ?? "").match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!m) return null;
  const mo = Number(m[1]);
  const d = Number(m[2]);
  if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
  return Date.UTC(Number(m[3]), mo - 1, d);
}

/** Release number = rank (from 1) of a card's release date among all distinct release dates. */
export function releaseNumbers(manifest: FacetManifest): Map<string, number> {
  const dates = new Map<string, number>();
  for (const c of manifest.cards) {
    const t = parseUsDate(c.release_date);
    if (c.release_date && t !== null) dates.set(c.release_date, t);
  }
  const ordered = [...dates.entries()].sort((a, b) => a[1] - b[1]);
  return new Map(ordered.map(([d], i) => [d, i + 1]));
}

export function releaseLabel(n: number): string {
  return `Release ${n}`;
}

/** Normalise a manifest or display date to a sortable ISO prefix, or null when it names no date. */
export function normalizeDocDate(raw: string | null | undefined): string | null {
  const s = (raw ?? "").trim();
  if (!s) return null;
  const iso = s.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (iso) return s;
  const us = s.match(/\b(\d{1,2})\/(\d{1,2})\/(\d{4})\b/);
  if (us && parseUsDate(us[0]) !== null) {
    return `${us[3]}-${us[1].padStart(2, "0")}-${us[2].padStart(2, "0")}`;
  }
  const year = s.match(/(?<!\d)(?:19|20)\d{2}(?!\d)/);
  if (!year) return null;
  const lower = s.toLowerCase();
  const mi = MONTHS.findIndex((n) => new RegExp(`\\b${n}\\b`).test(lower));
  const yearOnly = year[0];
  if (mi >= 0 && /^[a-z]+,?\s+(\d{4})$/i.test(s)) {
    return `${yearOnly}-${String(mi + 1).padStart(2, "0")}`;
  }
  return yearOnly;
}

export function findFacets(
  entry: FacetEntry,
  manifest: FacetManifest,
  displayDates: FacetDisplayDates,
): FindFacets {
  const byId = new Map(manifest.cards.map((c) => [c.card_id, c]));
  // The same rule the card page uses (display-date.ts): an abstention is
  // undated, a range counts from its start, else the manifest date.
  const entries = new Map<string, DisplayDateLike>();
  for (const e of displayDates.entries ?? []) if (e.card_id) entries.set(e.card_id, e);
  const numbers = releaseNumbers(manifest);

  const releaseNums = new Set<number>();
  const agencies = new Set<string>();
  let earliest: string | null = null;
  for (const id of entry.data.cards) {
    const card = byId.get(id);
    if (!card) continue;
    const n = card.release_date ? numbers.get(card.release_date) : undefined;
    if (n !== undefined) releaseNums.add(n);
    if (card.agency) agencies.add(card.agency);
    const date = normalizeDocDate(resolveCardDate(entries.get(id), card.incident_date).value);
    if (date !== null && (earliest === null || date < earliest)) earliest = date;
  }
  return {
    releases: [...releaseNums].sort((a, b) => a - b).map(releaseLabel),
    agencies: [...agencies].sort(),
    earliestDate: earliest,
  };
}
