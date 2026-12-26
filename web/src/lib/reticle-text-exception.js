/**
 * The reticle exception as it appears inside published page text. The Worker
 * imports this too, so it is plain JavaScript. (The card page's own note is
 * `RETICLE_EXCEPTION` in ./reticle-exception.ts.)
 */

/** Mirrors `RETICLE_EXCEPTION` in src/pursue_index/page_text.py. */
export const RETICLE_TEXT_EXCEPTION =
  "The Operator reviewed this image but could not confirm the reticle positions, which are the vision model's own readings.";

/**
 * `excerpt`, taken from `text`, with the exception put back in front when
 * `text` states it and the cut left it out.
 *
 * @param {string} excerpt
 * @param {string} text
 * @returns {string}
 */
export function keepReticleException(excerpt, text) {
  return text.includes(RETICLE_TEXT_EXCEPTION) && !excerpt.includes(RETICLE_TEXT_EXCEPTION)
    ? `${RETICLE_TEXT_EXCEPTION} ${excerpt}`
    : excerpt;
}
