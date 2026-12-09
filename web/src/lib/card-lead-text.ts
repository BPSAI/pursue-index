/**
 * The texts a card page's JSON-LD carries, split by who wrote them.
 *
 * pages.json publishes two kinds of text in the same `text` field: the source's
 * own words (OCR or transcript), and, for a page with nothing to read, the
 * description our vision pass wrote. The marker that opens a description is
 * what tells them apart.
 */

/** Mirrors `OBSERVATIONS_HEADER` in src/pursue_index/page_text.py. */
export const VISION_MARKER = "[[IMAGE-OBSERVATIONS via pursue vision pass";
/** Mirrors `VIDEO_HEADER_SUFFIX` there: follows the model name on a video's description. */
export const VIDEO_MARKER_SUFFIX = ", video keyframes";
const VISION_HEADER =
  /^\[\[IMAGE-OBSERVATIONS via pursue vision pass, ([^\],]+)(, video keyframes)?\]\]\s*/;

/** True when a page's published text is our vision pass's description, not OCR. */
export function isVisionDescription(text: string): boolean {
  return text.startsWith(VISION_MARKER);
}

/** True when that description is of a video, which the review record never covers. */
export function isVideoDescription(text: string): boolean {
  return text.match(VISION_HEADER)?.[2] === VIDEO_MARKER_SUFFIX;
}

export interface PageRow {
  card_id: string;
  page: number;
  text: string;
}

/** A description a model wrote of one page image or video clip, without its marker. */
export interface MachineDescription {
  kind: "image" | "video";
  page: number;
  model: string;
  text: string;
}

export interface LeadTexts {
  /** The source's own text on the lowest page that has any; "" when none does. */
  sourceText: string;
  /** The description of the lowest page that has one. */
  description?: MachineDescription;
}

export function leadTextsByCard(rows: PageRow[]): Record<string, LeadTexts> {
  const byCard: Record<string, LeadTexts> = {};
  const sourcePage: Record<string, number> = {};
  for (const row of rows) {
    if (!row || typeof row.text !== "string" || !row.text.trim()) continue;
    const { card_id, page, text } = row;
    const lead = (byCard[card_id] ??= { sourceText: "" });
    if (!isVisionDescription(text)) {
      if (page < (sourcePage[card_id] ?? Infinity)) {
        sourcePage[card_id] = page;
        lead.sourceText = text;
      }
      continue;
    }
    const header = text.match(VISION_HEADER);
    if (header && page < (lead.description?.page ?? Infinity)) {
      lead.description = {
        kind: isVideoDescription(text) ? "video" : "image",
        page,
        model: header[1],
        text: text.slice(header[0].length),
      };
    }
  }
  return byCard;
}
