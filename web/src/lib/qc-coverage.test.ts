/**
 * The /methodology denominators sentence, built from qc-coverage.json.
 *
 * Fixtures only: the figures come from the payload the page imports, so the
 * tests pin how a payload is described, not what the corpus currently holds.
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cleanQcCoverage } from "./clean-qc-coverage.ts";
import { describeQcCoverage, staleCardIds, withoutStaleCards, type QcCoverage, type QcCoverageCard } from "./qc-coverage.ts";

function card(card_id: string, asset_types: string[], status: string, vision?: number[]): QcCoverageCard {
  return vision
    ? { card_id, asset_types, status, vision_text_pages: vision }
    : { card_id, asset_types, status };
}

function payload(cards: QcCoverageCard[]): QcCoverage {
  const status_counts: Record<string, number> = {
    judged: 0,
    partially_judged: 0,
    stale: 0,
    unverified_transcript: 0,
    asr_verified: 0,
    review: 0,
    operator_reviewed_vision: 0,
    unverified_vision: 0,
    no_text: 0,
    unverified_other: 0,
  };
  for (const c of cards) status_counts[c.status] += 1;
  const withVision = cards.filter((c) => c.vision_text_pages);
  return {
    schema_version: 2,
    total_cards: cards.length,
    status_counts,
    unverified_other: cards.filter((c) => c.status === "unverified_other").map((c) => c.card_id),
    vision_text_pages_in_judged_cards: {
      cards: withVision.length,
      pages: withVision.reduce((n, c) => n + (c.vision_text_pages?.length ?? 0), 0),
    },
    cards,
  };
}

test("describeQcCoverage: states every denominator from the payload", () => {
  const doc = payload([
    card("p1", ["PDF"], "judged"),
    card("p2", ["PDF", "VID"], "judged", [3, 4]),
    card("p3", ["PDF"], "judged", [1]),
    card("i1", ["IMG"], "operator_reviewed_vision"),
    card("a1", ["AUD"], "unverified_transcript"),
    card("a2", ["AUD"], "unverified_transcript"),
    card("v1", ["VID"], "no_text"),
    card("v2", ["VID"], "no_text"),
  ]);
  assert.deepEqual(describeQcCoverage(doc), [
    "Of 8 cards, 3 (all PDF documents with OCR text) are QC-judged page by page.",
    "1 image description was reviewed by the Operator, except that the reticle positions could not be confirmed and are the vision model's own readings.",
    "2 audio transcripts are not yet independently verified.",
    "2 videos carry no text.",
    "Within the judged documents, 3 image-only pages across 2 cards carry our vision description instead of OCR; those descriptions were reviewed by the Operator, except that the reticle positions could not be confirmed and are the vision model's own readings.",
  ]);
});

const ONE_REVIEWED =
  "1 image description was reviewed by the Operator, except that the reticle positions could not be confirmed and are the vision model's own readings.";

test("describeQcCoverage: a described video is not counted with the reviewed images", () => {
  const image = card("i1", ["IMG"], "operator_reviewed_vision");
  const videos = [card("v1", ["VID"], "unverified_vision"), card("v2", ["VID"], "unverified_vision")];
  assert.deepEqual(describeQcCoverage(payload([image, ...videos, card("a1", ["AUD"], "unverified_transcript")])).slice(1), [
    ONE_REVIEWED,
    "2 video descriptions are machine-written, not yet reviewed.",
    "1 audio transcript is not yet independently verified.",
  ]);
  assert.deepEqual(describeQcCoverage(payload(videos.slice(1))).slice(1), [
    "1 video description is machine-written, not yet reviewed.",
  ]);
});

test("describeQcCoverage: a version 1 payload keeps its videos apart from the reviewed images", () => {
  const image = card("i1", ["IMG"], "unverified_vision");
  const videos = [card("v1", ["VID"], "unverified_vision"), card("v2", ["VID"], "unverified_vision")];
  const doc = { ...payload([image, ...videos]), schema_version: 1 };
  assert.deepEqual(describeQcCoverage(doc).slice(1), [
    ONE_REVIEWED,
    "2 video descriptions are machine-written, not yet reviewed.",
  ]);
});

test("describeQcCoverage: a description outside the review record is not called reviewed", () => {
  const doc = payload([
    card("i1", ["IMG"], "operator_reviewed_vision"),
    card("i2", ["IMG"], "unverified_vision"),
    card("i3", ["IMG"], "unverified_vision"),
    card("v1", ["VID"], "unverified_vision"),
  ]);
  const lines = describeQcCoverage(doc);
  assert.ok(lines.includes(ONE_REVIEWED), lines.join("\n"));
  assert.ok(lines.includes("2 vision-model descriptions have no Operator review on record."), lines.join("\n"));
  assert.ok(lines.includes("1 video description is machine-written, not yet reviewed."), lines.join("\n"));
});

test("describeQcCoverage: a version 1 payload used unverified_vision for the reviewed images", () => {
  const doc = { ...payload([card("i1", ["IMG"], "unverified_vision")]), schema_version: 1 };
  const lines = describeQcCoverage(doc);
  assert.ok(lines.includes(ONE_REVIEWED), lines.join("\n"));
  assert.ok(!lines.some((l) => /no Operator review/.test(l)), lines.join("\n"));
});

test("describeQcCoverage: does not call the judged set 'all PDF documents' when a PDF is unjudged", () => {
  const doc = payload([
    card("p1", ["PDF"], "judged"),
    card("p2", ["PDF"], "unverified_other"),
    card("v1", ["VID"], "no_text"),
    card("a1", ["AUD"], "no_text"),
  ]);
  const lines = describeQcCoverage(doc);
  assert.equal(lines[0], "Of 4 cards, 1 is QC-judged page by page.");
  assert.ok(lines.includes("2 cards carry no text."));
  assert.ok(lines.includes("1 other card is not yet verified: p2."));
});

test("describeQcCoverage: omits clauses whose count is zero", () => {
  const doc = payload([card("p1", ["PDF"], "judged")]);
  assert.deepEqual(describeQcCoverage(doc), [
    "Of 1 card, 1 (all PDF documents with OCR text) is QC-judged page by page.",
  ]);
});

test("describeQcCoverage: formats thousands", () => {
  const cards = Array.from({ length: 1200 }, (_, i) => card(`v${i}`, ["VID"], "no_text"));
  assert.equal(describeQcCoverage(payload(cards))[0], "Of 1,200 cards, 0 are QC-judged page by page.");
});

test("describeQcCoverage: says how many judged cards were only partially judged", () => {
  const doc = payload([
    card("p1", ["PDF"], "judged"),
    card("p2", ["PDF"], "partially_judged"),
    card("p3", ["PDF", "VID"], "partially_judged"),
    card("v1", ["VID"], "no_text"),
  ]);
  assert.equal(
    describeQcCoverage(doc)[0],
    "Of 4 cards, 3 (all PDF documents with OCR text) are QC-judged page by page, " +
      "2 of them only partially since a later re-OCR.",
  );
});

test("describeQcCoverage: a single partially judged card reads in the singular", () => {
  const doc = payload([card("p1", ["PDF"], "judged"), card("p2", ["PDF"], "partially_judged")]);
  assert.equal(
    describeQcCoverage(doc)[0],
    "Of 2 cards, 2 (all PDF documents with OCR text) are QC-judged page by page, " +
      "1 of them only partially since a later re-OCR.",
  );
});

test("describeQcCoverage: a second-engine review flag is called out, not folded into unverified", () => {
  const doc = payload([
    card("p1", ["PDF"], "judged"),
    card("a1", ["AUD"], "review"),
    card("a2", ["AUD"], "unverified_transcript"),
  ]);
  const lines = describeQcCoverage(doc);
  assert.ok(
    lines.includes("1 audio transcript has a second-engine cross-check flagging spans for human review."),
    lines.join("\n"),
  );
  assert.ok(lines.includes("1 audio transcript is not yet independently verified."));
});

test("describeQcCoverage: a second-engine agreement is reported apart from page-judged", () => {
  const doc = payload([card("p1", ["PDF"], "judged"), card("a1", ["AUD"], "asr_verified")]);
  const lines = describeQcCoverage(doc);
  assert.ok(lines[0].startsWith("Of 2 cards, 1 (all PDF documents with OCR text) is QC-judged page by page"), lines[0]);
  assert.ok(
    lines.includes("1 audio transcript was cross-checked by a second ASR engine (word-level agreement, not page-judged)."),
    lines.join("\n"),
  );
});

test("describeQcCoverage: no 'changed since' line (stale cards are dropped upstream)", () => {
  const doc = payload([card("p1", ["PDF"], "judged")]);
  assert.ok(!describeQcCoverage(doc).some((l) => /changed since/i.test(l)));
});

test("the published coverage text denies verification only for audio transcripts", () => {
  const doc = JSON.parse(
    readFileSync(new URL("../../public/data/qc-coverage.json", import.meta.url), "utf8"),
  ) as QcCoverage;
  const lines = describeQcCoverage(doc);
  const about = lines.filter((l) => /image description|image-only page/.test(l));
  assert.equal(about.length, 2, lines.join("\n"));
  for (const line of about) {
    assert.match(line, /reviewed by the Operator, except that the reticle positions could not be confirmed and are the vision model's own readings\.$/);
    assert.doesNotMatch(line, /\bnot\b[^.;]*\b(verified|reviewed)\b|\bun(verified|reviewed)\b/i);
  }
  // The sentence follows the payload's own count; no corpus figure is assumed.
  const unverifiedAudio = lines.some((l) => /^\d+ audio transcripts? (is|are) not yet independently verified\.$/.test(l));
  assert.equal(unverifiedAudio, (doc.status_counts.unverified_transcript ?? 0) > 0, lines.join("\n"));
});

test("staleCardIds: partially_judged cards are not stale", () => {
  const stale = staleCardIds(
    [{ card_id: "a" }, { card_id: "b" }, { card_id: "c" }],
    [{ card_id: "a", status: "judged" }, { card_id: "b", status: "partially_judged" }, { card_id: "c", status: "unverified_other" }],
  );
  assert.deepEqual([...stale], ["c"]);
});

test("withoutStaleCards: percentages still add up to 100 when stale pages exceed the clamp", () => {
  const stats = { total_pages: 100, judge_ok: 60, operator_review: 40, runner_errors: 30, indeterminate_pages: 0 };
  const cards = [{ card_id: "a", page_count: 50 }, { card_id: "b", page_count: 50 }];
  const c = cleanQcCoverage(withoutStaleCards(stats, cards, new Set(["b"])));
  assert.equal(c.judgeOkPct! + c.operatorReviewPct!, 100);
  assert.ok(c.judgeOkPct! <= 100);
  // The clamp itself must not be what balances the books.
  const clamped = cleanQcCoverage({ total_pages: 50, judge_ok: 30, operator_review: 20, runner_errors: 30 });
  assert.equal(clamped.judgeOkPct! + clamped.operatorReviewPct!, 100);
});
