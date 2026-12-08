/**
 * What the card page calls its text, and who it says checked it: OCR, an image
 * description, or a video description. `card-lead-text.ts` tells them apart.
 */

import { isVideoDescription, type LeadTexts, type MachineDescription } from "./card-lead-text.ts";
import { reticleNote, type VisionReviewRecord } from "./reticle-exception.ts";

export type CardTextKind = "ocr" | "image" | "video" | "mixed";

/** What a card's texts are, ignoring blank pages; "ocr" when there are none. */
export function cardTextKind(lead?: LeadTexts): CardTextKind {
  if (!lead?.description) return "ocr";
  return lead.sourceText ? "mixed" : lead.description.kind;
}

export const CARD_TEXT_HEADING: Record<CardTextKind, string> = {
  ocr: "OCR TRANSCRIPT",
  image: "IMAGE OBSERVATIONS",
  video: "VIDEO OBSERVATIONS",
  mixed: "OCR TRANSCRIPT AND IMAGE OBSERVATIONS",
};

/** The card page's short account of the text below it. */
export const CARD_TEXT_SUMMARY: Record<CardTextKind, string> = {
  ocr: "Per-page OCR transcript renders below.",
  image: "An AI vision model's description of the image renders below.",
  video: "An AI vision model's description of sampled video frames renders below.",
  mixed:
    "Per-page OCR transcript renders below. Pages with no readable text carry an AI vision model's description, labelled as image observations.",
};

/** Said of every video description: the review record covers no videos. */
export const VIDEO_STATUS = "Machine-written, not yet reviewed";

/** Said of an image description in the review record. `reticleNote` adds the
 *  record's exception on the cards it covers: reviewed by the Operator, except
 *  that the reticle positions could not be confirmed and are the vision model's
 *  own readings. */
const IMAGE_STATUS = "Machine-written description, reviewed by the Operator.";

/**
 * Who checked the description a card shows, for the page and its JSON-LD. A
 * video never takes its status from the record, which covers images only. A
 * card showing no description can still need the reticle exception.
 */
export function descriptionNote(
  record: VisionReviewRecord,
  cardId: string,
  description?: MachineDescription,
): string | undefined {
  if (description?.kind === "video") return `${VIDEO_STATUS}.`;
  const reticle = reticleNote(record, cardId, !!description);
  const reviewed = !!description && record.reviews.some((r) => r.card_ids.includes(cardId));
  if (!reviewed) return reticle;
  return reticle ? `${IMAGE_STATUS} ${reticle}` : IMAGE_STATUS;
}

/** What one description covers: a clip, an image, or a page of a document. */
export function visionUnit(text: string, assetType?: string): string {
  if (isVideoDescription(text)) return "CLIP";
  return assetType === "IMG" ? "IMAGE" : "PAGE";
}
