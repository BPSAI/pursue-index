/**
 * Telling our vision pass's descriptions apart from OCR text on the card page.
 *
 * pages.json carries both in the same `text` field. An image-only page inside a
 * document keeps its OCR row's `engine` and `confidence`, so the marker that
 * opens every description is the only reliable signal.
 */

/** Mirrors `OBSERVATIONS_HEADER` in src/pursue_index/page_text.py. */
export const VISION_TEXT_MARKER = "[[IMAGE-OBSERVATIONS via pursue vision pass";

export const VISION_LABEL = "Machine-written description";

export const VISION_NOTE =
  "Written by an AI model from the image or video frames. It is not OCR and has not yet been reviewed by a person.";

export function isVisionText(text: string): boolean {
  return text.startsWith(VISION_TEXT_MARKER);
}

export type CardTextKind = "ocr" | "vision" | "mixed";

/** What a card's page texts are, ignoring blank pages; "ocr" when there are none. */
export function cardTextKind(texts: string[]): CardTextKind {
  const flags = texts.filter((t) => t.trim()).map(isVisionText);
  if (!flags.includes(true)) return "ocr";
  return flags.includes(false) ? "mixed" : "vision";
}

export const CARD_TEXT_HEADING: Record<CardTextKind, string> = {
  ocr: "OCR TRANSCRIPT",
  vision: "MACHINE-WRITTEN DESCRIPTION",
  mixed: "OCR TRANSCRIPT AND MACHINE-WRITTEN DESCRIPTIONS",
};

/** What one description covers: a clip, an image, or a page of a document. */
export function visionUnit(assetType?: string): string {
  if (assetType === "VID") return "CLIP";
  return assetType === "IMG" ? "IMAGE" : "PAGE";
}
