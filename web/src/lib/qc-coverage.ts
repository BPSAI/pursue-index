/**
 * The QC denominators for /methodology, from `public/data/qc-coverage.json`.
 *
 * The clean-QC bundle only lists the cards the page-level judge covered, so
 * its figures say nothing about the rest of the corpus. qc-coverage.json
 * (built by scripts/build_qc_coverage.py, gated in CI) gives every distinct
 * manifest card one status; this turns it into plain sentences. Every number
 * comes from the payload, and a clause whose count is zero is left out.
 *
 * `partially_judged` cards (judged, but their page count changed after the
 * sweep) count toward the judged figure and are named in the same sentence.
 *
 * Two phrasings are conditional on the payload rather than assumed:
 *   - "all PDF documents with OCR text" only when every PDF card is judged
 *     and every judged card is a PDF;
 *   - "videos" only when every no-text card is a video-only card.
 */

export interface QcCoverageCard {
  card_id: string;
  asset_types: string[];
  status: string;
  vision_text_pages?: number[];
  /** Set on partially_judged cards: pages judged at the sweep, pages now. */
  judged_pages?: number;
  current_pages?: number;
  /** What the Operator could not confirm in the description this card publishes. */
  review_exception?: string;
}

export interface QcCoverage {
  schema_version: number;
  total_cards: number;
  status_counts: Record<string, number>;
  unverified_other: string[];
  vision_text_pages_in_judged_cards: { cards: number; pages: number };
  cards: QcCoverageCard[];
}

const fmt = (n: number) => n.toLocaleString("en-US");

function count(n: number, singular: string, plural: string): string {
  return `${fmt(n)} ${n === 1 ? singular : plural}`;
}

const verb = (n: number, singular: string, plural: string) => (n === 1 ? singular : plural);

/**
 * Said of `operator_reviewed_vision` cards and of the image-only pages in judged
 * documents: tests hold both to data/vision-review-record.json.
 */
const OPERATOR_REVIEW =
  "reviewed by the Operator, except that the reticle positions could not be confirmed and are the vision model's own readings";

export function describeQcCoverage(doc: QcCoverage): string[] {
  const n = (status: string) => doc.status_counts[status] ?? 0;
  // A partially judged card was judged, but its page count has changed
  // since the sweep; it counts as judged and is then called out.
  const partial = n("partially_judged");
  const judged = n("judged") + partial;
  const isJudged = (c: QcCoverageCard) => c.status === "judged" || c.status === "partially_judged";
  const lines: string[] = [];

  const pdfCards = doc.cards.filter((c) => c.asset_types.includes("PDF"));
  const judgedCards = doc.cards.filter(isJudged);
  const allPdfJudged =
    judged > 0 &&
    pdfCards.every(isJudged) &&
    judgedCards.every((c) => c.asset_types.includes("PDF"));
  lines.push(
    `Of ${count(doc.total_cards, "card", "cards")}, ${fmt(judged)}` +
      (allPdfJudged ? " (all PDF documents with OCR text)" : "") +
      ` ${verb(judged, "is", "are")} QC-judged page by page` +
      (partial > 0 ? `, ${fmt(partial)} of them only partially since a later re-OCR.` : "."),
  );

  // A described video is unverified_vision in either version; only images are
  // in the review record. Version 1 gave every described image that status
  // too, and all of them were reviewed. Version 2 gives a reviewed image
  // operator_reviewed_vision and keeps unverified_vision for the unrecorded.
  const videos = doc.cards.filter(
    (c) => c.status === "unverified_vision" && !c.asset_types.includes("IMG"),
  ).length;
  const splitsReviewed = doc.schema_version >= 2;
  const images = splitsReviewed ? n("operator_reviewed_vision") : n("unverified_vision") - videos;
  const unrecorded = splitsReviewed ? n("unverified_vision") - videos : 0;
  const transcripts = n("unverified_transcript");
  if (images > 0) {
    lines.push(
      `${count(images, "image description", "image descriptions")} ${verb(images, "was", "were")} ${OPERATOR_REVIEW}.`,
    );
  }
  if (videos > 0) {
    lines.push(
      `${count(videos, "video description", "video descriptions")} ${verb(videos, "is", "are")} ` +
        `machine-written, not yet reviewed.`,
    );
  }
  if (unrecorded > 0) {
    lines.push(
      `${count(unrecorded, "vision-model description", "vision-model descriptions")} ` +
        `${verb(unrecorded, "has", "have")} no Operator review on record.`,
    );
  }
  if (transcripts > 0) {
    lines.push(
      `${count(transcripts, "audio transcript", "audio transcripts")} ${verb(transcripts, "is", "are")} ` +
        `not yet independently verified.`,
    );
  }

  // A transcript whose second-engine cross-check landed below the agreement
  // threshold: the comparison ran, but its disagreeing spans need a human
  // pass before the transcript counts as judged.
  const review = n("review");
  if (review > 0) {
    lines.push(
      `${count(review, "audio transcript", "audio transcripts")} ${verb(review, "has", "have")} ` +
        `a second-engine cross-check flagging spans for human review.`,
    );
  }

  // Two engines agreeing is not the page-by-page QC judge, and not an
  // accuracy check, so it is reported on its own line and never counted as judged.
  const asrVerified = n("asr_verified");
  if (asrVerified > 0) {
    lines.push(
      `${count(asrVerified, "audio transcript", "audio transcripts")} ${verb(asrVerified, "was", "were")} ` +
        `cross-checked by a second ASR engine (word-level agreement, not page-judged).`,
    );
  }

  const stale = n("stale");
  if (stale > 0) {
    lines.push(
      `${count(stale, "card", "cards")} ${verb(stale, "has", "have")} changed since the QC sweep ` +
        `and ${verb(stale, "is", "are")} not counted as judged until re-judged.`,
    );
  }

  const noText = n("no_text");
  if (noText > 0) {
    const allVideo = doc.cards
      .filter((c) => c.status === "no_text")
      .every((c) => c.asset_types.length === 1 && c.asset_types[0] === "VID");
    const subject = allVideo ? count(noText, "video", "videos") : count(noText, "card", "cards");
    lines.push(`${subject} ${verb(noText, "carries", "carry")} no text.`);
  }

  const other = doc.unverified_other;
  if (other.length > 0) {
    lines.push(
      `${count(other.length, "other card", "other cards")} ${verb(other.length, "is", "are")} ` +
        `not yet verified: ${other.join(", ")}.`,
    );
  }

  const vp = doc.vision_text_pages_in_judged_cards;
  if (vp.pages > 0) {
    lines.push(
      `Within the judged documents, ${count(vp.pages, "image-only page", "image-only pages")} ` +
        `across ${count(vp.cards, "card", "cards")} ${verb(vp.pages, "carries", "carry")} our vision ` +
        `description instead of OCR; ${vp.pages === 1 ? "that description was" : "those descriptions were"} ` +
        `${OPERATOR_REVIEW}.`,
    );
  }

  return lines;
}
