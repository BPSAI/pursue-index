/**
 * One rule for "what date does this card have", shared by the card page and
 * the /finds facets so "undated" means the same thing on both.
 *
 *   1. an approved `display_date`;
 *   2. otherwise the start of `display_date_range` (the timeline plots it);
 *   3. otherwise, an abstention (`display_date_abstention`) is a decision
 *      that the card has no date: undated;
 *   4. otherwise the manifest's `incident_date`.
 */

export interface DisplayDateLike {
  display_date?: string | null;
  display_date_range?: readonly [string, string] | null;
  display_date_abstention?: unknown;
}

export type ResolvedCardDate =
  | { kind: "curated"; value: string }
  | { kind: "undated"; value: null }
  | { kind: "manifest"; value: string | null };

export function resolveCardDate(
  entry: DisplayDateLike | null | undefined,
  incidentDate: string | null | undefined,
): ResolvedCardDate {
  const curated = entry?.display_date || entry?.display_date_range?.[0] || null;
  if (curated) return { kind: "curated", value: curated };
  if (entry?.display_date_abstention) return { kind: "undated", value: null };
  return { kind: "manifest", value: incidentDate ?? null };
}
