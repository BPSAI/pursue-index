/**
 * Cross-check coverage figures for /methodology (issue #140).
 *
 * The clean-QC bundle's verdict tallies count every page, including pages
 * the judge never assessed. The producer records those as
 * `operator-review` rows and counts them separately:
 *
 *   - `runner_errors`       — the judge could not evaluate the page (API
 *                             error, unrenderable page image).
 *   - `indeterminate_pages` — the judge did not read the page and the row
 *                             does not say why.
 *
 * Both are subsets of `operator_review`. The rule applied here:
 *
 *   assessed pages          = total_pages − runner_errors − indeterminate_pages
 *   assessed operator-review = operator_review − runner_errors − indeterminate_pages
 *   judge_ok                  (unchanged; an unassessed page is never ok)
 *
 * and both percentages are taken over assessed pages. Checked against the
 * published bundles: v10 had operator_review 4744 with runner_errors 111
 * and judge_ok 6524 (6524 + 4744 = total 11268, so the 111 sat inside
 * operator_review); v11 re-judged those 111 pages and reports
 * operator_review 4695, runner_errors 0, judge_ok 6573 — the same 11268.
 *
 * A bundle older than these fields falls back to the whole-page figures
 * and makes no claim either way about unevaluated pages.
 */

export interface CleanQcCoverageStats {
  total_pages: number;
  judge_ok: number;
  operator_review: number;
  runner_errors?: number;
  indeterminate_pages?: number;
}

/**
 * The stale cards: bundle card ids that `qc-coverage` does not list as
 * `judged` or `partially_judged`. `build_qc_coverage.py` drops a stale card
 * from the payload it publishes (it shows as unjudged), so the published
 * coverage never carries a `stale` status; the bundle still has the card's
 * pages, and that is where the stale set is found. A bundle card that left
 * the manifest is likewise not counted.
 */
export function staleCardIds(
  bundleCards: readonly { card_id: string }[],
  coverageCards: readonly { card_id: string; status: string }[],
): Set<string> {
  const judged = new Set(
    coverageCards.filter((c) => c.status === "judged" || c.status === "partially_judged").map((c) => c.card_id),
  );
  return new Set(bundleCards.filter((c) => !judged.has(c.card_id)).map((c) => c.card_id));
}

/**
 * Leave stale cards out of the bundle's aggregate stats. The bundle keeps no
 * per-card verdict split, so a stale card's pages come out of `total_pages`
 * exactly and out of `judge_ok` / `operator_review` pro rata. The
 * unevaluated counts are subsets of `operator_review`, so they shrink with it
 * (otherwise stale pages could push them past what is left to subtract from).
 */
export function withoutStaleCards<S extends CleanQcCoverageStats>(
  stats: S,
  bundleCards: readonly { card_id: string; page_count: number }[],
  stale: ReadonlySet<string>,
): S {
  const stalePages = bundleCards.reduce((n, c) => n + (stale.has(c.card_id) ? c.page_count : 0), 0);
  if (stalePages <= 0 || stats.total_pages <= 0) return stats;
  const drop = Math.min(stalePages, stats.total_pages);
  const reviewDrop = Math.min(stats.operator_review, Math.round((drop * stats.operator_review) / stats.total_pages));
  const okDrop = Math.min(stats.judge_ok, drop - reviewDrop);
  const operatorReview = stats.operator_review - reviewDrop;
  const keep = stats.operator_review > 0 ? operatorReview / stats.operator_review : 0;
  let room = operatorReview;
  const shrink = (n: number | undefined) => {
    if (n === undefined) return undefined;
    const v = Math.min(room, Math.round(n * keep));
    room -= v;
    return v;
  };
  const out: S = {
    ...stats,
    total_pages: stats.total_pages - drop,
    judge_ok: stats.judge_ok - okDrop,
    operator_review: operatorReview,
  };
  if (stats.runner_errors !== undefined) out.runner_errors = shrink(stats.runner_errors);
  if (stats.indeterminate_pages !== undefined) out.indeterminate_pages = shrink(stats.indeterminate_pages);
  return out;
}

export interface CleanQcCoverage {
  /** True when the bundle carries the unevaluated-page counts at all. */
  reportsUnevaluated: boolean;
  totalPages: number;
  assessedPages: number;
  /** runner_errors + indeterminate_pages. */
  unevaluatedPages: number;
  judgeOk: number;
  /** operator-review pages the judge actually assessed. */
  operatorReview: number;
  /** Percentages of assessed pages; null when no page was assessed. */
  judgeOkPct: number | null;
  operatorReviewPct: number | null;
}

export function cleanQcCoverage(stats: CleanQcCoverageStats): CleanQcCoverage {
  const reportsUnevaluated =
    stats.runner_errors !== undefined || stats.indeterminate_pages !== undefined;
  const unevaluatedPages = (stats.runner_errors ?? 0) + (stats.indeterminate_pages ?? 0);
  const assessedPages = Math.max(0, stats.total_pages - unevaluatedPages);
  const operatorReview = Math.max(0, stats.operator_review - unevaluatedPages);
  const pct = (n: number) => (assessedPages > 0 ? Math.min(100, Math.round((n / assessedPages) * 100)) : null);
  return {
    reportsUnevaluated,
    totalPages: stats.total_pages,
    assessedPages,
    unevaluatedPages,
    judgeOk: stats.judge_ok,
    operatorReview,
    judgeOkPct: pct(stats.judge_ok),
    // The complement, so the two always add up to 100 whatever the rounding
    // or the clamp above did.
    operatorReviewPct: assessedPages > 0 ? 100 - (pct(stats.judge_ok) ?? 0) : null,
  };
}

/**
 * The assessed/unevaluated sentence, or "" for a bundle that predates the
 * counts (nothing is claimed either way).
 */
export function describeCleanQcAssessment(c: CleanQcCoverage): string {
  if (!c.reportsUnevaluated) return "";
  if (c.unevaluatedPages === 0) {
    return `All ${c.totalPages.toLocaleString("en-US")} pages were assessed.`;
  }
  return (
    `${c.assessedPages.toLocaleString("en-US")} pages assessed; ` +
    `${c.unevaluatedPages.toLocaleString("en-US")} could not be evaluated.`
  );
}
