/**
 * What the card page calls its text: OCR, our vision pass's description, or
 * both. `card-lead-text.ts` tells the two apart.
 */

import type { LeadTexts } from "./card-lead-text.ts";

export type CardTextKind = "ocr" | "image" | "mixed";

/** What a card's texts are, ignoring blank pages; "ocr" when there are none. */
export function cardTextKind(lead?: LeadTexts): CardTextKind {
  if (!lead?.description) return "ocr";
  return lead.sourceText ? "mixed" : "image";
}

export const CARD_TEXT_HEADING: Record<CardTextKind, string> = {
  ocr: "OCR TRANSCRIPT",
  image: "IMAGE OBSERVATIONS",
  mixed: "OCR TRANSCRIPT AND IMAGE OBSERVATIONS",
};

/** What one description covers: a clip, an image, or a page of a document. */
export function visionUnit(assetType?: string): string {
  if (assetType === "VID") return "CLIP";
  return assetType === "IMG" ? "IMAGE" : "PAGE";
}
