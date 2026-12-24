// Invariants over the asset-bytes registry and the byte-history payload.
//
// The registry (data/asset-bytes-registry.jsonl) is written by the backup
// archive. The operator ruled that backup-archive state does not gate
// shipping, so the registry invariants (URL-stability, stale exclusions)
// only warn: a `WARN:` line, plus a `::warning` annotation under GitHub
// Actions so the finding is visible in the release-gate run. The
// byte-history ⊆ manifest invariant guards a public page (an /altered/
// cross-link that 404s) and still throws.

/** Cards whose non-excluded registry rows carry more than one asset_url. */
export function findUrlInstability(rows, exclusionKeys) {
  const urlsByCard = new Map();
  for (const row of rows) {
    const cid = row.card_id;
    if (!cid || exclusionKeys.has(`${cid}|${row.byte_sha256}`)) continue;
    const set = urlsByCard.get(cid) ?? new Set();
    set.add(row.asset_url);
    urlsByCard.set(cid, set);
  }
  const offenders = [];
  for (const [cid, urls] of urlsByCard) {
    if (urls.size > 1) offenders.push({ card_id: cid, urls: [...urls] });
  }
  return offenders;
}

/** Exclusion entries with no matching (card_id, byte_sha256) registry row. */
export function findStaleExclusions(doc, rows) {
  const registryKeys = new Set(
    rows.filter((r) => r.card_id && r.byte_sha256).map((r) => `${r.card_id}|${r.byte_sha256}`),
  );
  return (doc.exclusions || []).filter((ex) => !registryKeys.has(`${ex.card_id}|${ex.byte_sha256}`));
}

/**
 * Escape the message (data) part of a GitHub Actions workflow command.
 * `%` is encoded first so the later encodings are not double-encoded.
 */
export function escapeWorkflowData(text) {
  return String(text).replace(/%/g, "%25").replace(/\r/g, "%0D").replace(/\n/g, "%0A");
}

/**
 * Report a registry invariant's offenders without failing.
 *
 * Prints one `WARN:` line, and under GitHub Actions one `::warning`
 * annotation. Returns the offender count (0 prints nothing).
 */
export function warnRegistryInvariant(label, offenders, { log = console.log, env = process.env } = {}) {
  if (offenders.length === 0) return 0;
  const message =
    `${label}: ${offenders.length} offender(s) in the asset-bytes registry, which ` +
    `the backup archive writes; not a ship blocker: ${JSON.stringify(offenders)}`;
  log(`WARN: ${message}`);
  if (env.GITHUB_ACTIONS === "true") {
    log(`::warning title=backup registry invariant::${escapeWorkflowData(message)}`);
  }
  return offenders.length;
}

/** Throw when a byte-history card_id is not a current manifest card. */
export function assertByteHistoryInManifest(byteHistory, manifest) {
  const manifestIds = new Set((manifest.cards ?? []).map((c) => c.card_id).filter(Boolean));
  const orphans = Object.keys(byteHistory).filter((cardId) => !manifestIds.has(cardId));
  if (orphans.length === 0) return;
  throw new Error(
    `byte-history.json has ${orphans.length} card_id(s) not in manifest.json: ` +
    `${JSON.stringify(orphans)}. The /altered/<card_id>/ detail page renders ` +
    `for these but its "see /card/<card_id>/" cross-link 404s. Either: (a) ` +
    `restore the manifest entries (preferred if the cards are still ` +
    `upstream-published), (b) add an exclusion to ` +
    `data/byte-history-exclusions.json (if the registry rows are misroutes), ` +
    `or (c) prune the registry rows (rare — invokes append-only break).`,
  );
}
