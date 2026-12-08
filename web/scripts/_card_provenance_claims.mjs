// Prior-release claims for build_card_provenance.mjs: which claim, if any, each
// card carries, read from the committed artifacts under data/provenance/.
//
// A claim joins a card by the manifest row it names (`row_key`, "<card_id>#<n>",
// defined in src/pursue_index/row_key.py). Row numbers only mean something within
// one manifest revision, so an artifact built from another revision is left out
// whole.

/** Strongest first. Same order as claim_precedence.POSITIVE_TIER_PRECEDENCE. */
export const TIER_PRECEDENCE = [
  "previously_released",
  "previously_released_in_part",
  "content_previously_published",
];

const isWebUrl = (value) => typeof value === "string" && /^https?:\/\/\S+$/i.test(value);

/** One key per manifest row, in manifest order. */
export function rowKeys(cards) {
  const seen = new Map();
  return cards.map(({ card_id }) => {
    const n = seen.get(card_id) ?? 0;
    seen.set(card_id, n + 1);
    return `${card_id}#${n}`;
  });
}

/** The publisher's own description says it: quoted, and cited to the manifest. */
function fromDescription(claim, artifact) {
  return {
    tier: claim.tier,
    source: claim.source,
    prior_source: claim.prior_source || null,
    evidence: claim.evidence || null,
    artifact_url: isWebUrl(claim.prior_source) ? claim.prior_source : null,
    statement_url: isWebUrl(artifact.corpus_manifest_url) ? artifact.corpus_manifest_url : null,
    established_date: claim.stated_date ?? null,
    date_basis: claim.date_basis ?? null,
  };
}

/** A copy or publication was located; cited to that artifact when it has a URL. */
function fromResolved(claim, artifact) {
  const described = claim.source === "government_description";
  return {
    tier: claim.tier,
    source: claim.source,
    prior_source: claim.prior_publication || null,
    evidence: null,
    artifact_url: isWebUrl(claim.artifact_url) ? claim.artifact_url : null,
    statement_url: described && isWebUrl(artifact.corpus_manifest_url) ? artifact.corpus_manifest_url : null,
    established_date: claim.established_date ?? null,
    date_basis: claim.date_basis ?? null,
  };
}

const READERS = { tier0: fromDescription, identifier: fromResolved, ntrs: fromResolved };

/** Strongest tier, then one with an address to follow, then a dated one. */
function strongest(claims) {
  const rank = (c) => [TIER_PRECEDENCE.indexOf(c.tier), c.artifact_url ? 0 : 1, c.established_date ? 0 : 1];
  const compare = (a, b) => {
    const [x, y] = [rank(a), rank(b)];
    const i = x.findIndex((v, k) => v !== y[k]);
    return i === -1 ? 0 : x[i] - y[i];
  };
  return [...claims].sort(compare)[0] ?? null;
}

/**
 * Index the claim artifacts for one manifest revision.
 *
 * `claimFor(keys)` gives `{claim_status, claim}` for a card's row keys:
 *   claim          a claim names one of the rows
 *   no_claim       every row was examined and none carries a claim
 *   not_processed  some row has not been examined yet
 */
export function indexClaims(artifacts, csvSha256) {
  const applied = (name) => Boolean(csvSha256) && artifacts[name].csv_sha256 === csvSha256;
  const byRow = new Map();
  for (const [name, read] of Object.entries(READERS)) {
    if (!applied(name)) continue;
    for (const raw of artifacts[name].claims) {
      if (!TIER_PRECEDENCE.includes(raw.tier)) {
        throw new Error(`[build_card_provenance] ${name} claim ${raw.row_key}: ${raw.tier} is not a claim tier`);
      }
      if (!raw.row_key) continue;
      byRow.set(raw.row_key, [...(byRow.get(raw.row_key) ?? []), read(raw, artifacts[name])]);
    }
  }
  const examined = new Set(applied("era") ? artifacts.era.cards.map((row) => row.row_key) : []);
  return {
    artifacts: Object.fromEntries(
      Object.entries(artifacts).map(([name, a]) => [
        name, { manifest_csv_sha256: a.csv_sha256 ?? null, applied: applied(name) },
      ]),
    ),
    claimFor(keys) {
      const claim = strongest(keys.flatMap((k) => byRow.get(k) ?? []));
      if (claim) return { claim_status: "claim", claim };
      const done = keys.every((k) => examined.has(k));
      return { claim_status: done ? "no_claim" : "not_processed", claim: null };
    },
  };
}
