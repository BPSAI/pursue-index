/**
 * The reticle-position exception on card pages and in their JSON-LD. The cards
 * it applies to come from data/vision-review-record.json.
 */

export const RETICLE_EXCEPTION =
  "Reticle positions are the vision model's own readings, not confirmed by the Operator.";

export interface VisionReviewRecord {
  reviews: { card_ids: string[]; exceptions: { card_ids: string[] }[] }[];
}

/**
 * What to state for a card, or undefined when the exception does not cover it.
 * Where the page shows OCR, the positions are only in the card's published
 * image observations, so the note says which positions it means.
 */
export function reticleNote(
  record: VisionReviewRecord,
  cardId: string,
  showsDescription: boolean,
): string | undefined {
  const covered = record.reviews.some((r) => r.exceptions.some((e) => e.card_ids.includes(cardId)));
  if (!covered) return undefined;
  return showsDescription
    ? RETICLE_EXCEPTION
    : `Our image observations for this card, published separately, give reticle positions. ${RETICLE_EXCEPTION}`;
}
