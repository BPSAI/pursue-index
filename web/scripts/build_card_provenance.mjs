#!/usr/bin/env node
// Build web/public/data/card-provenance.json: where every card came from.
//
// One entry per distinct manifest card_id:
//
//   claim_status, claim   whether a source says the record, or its content, was
//                         public before this release, with the citation, the
//                         establishing date and how that date was established
//   files                 source URL, sha256 and size of the latest fetched
//                         bytes, and the first and latest recorded fetch
//   text_sources          what produced the searchable text: engine, model, pages
//   cleaned_text          the model behind the "Cleaned" text, and its pages
//   altered               whether the card is listed on /altered
//
// A card without a claim says so (`no_claim`, or `not_processed` when the claim
// stages have not covered it). `no_claim` is not a finding that the record was
// never released before; no search can establish that.
//
// Committed files only: no network, no data root. It runs in `prebuild` as well
// as in `make rebuild-derivatives`, after build_byte_history.mjs, so registry
// rows that land between releases reach the card pages and /altered together.
// Unchanged inputs give byte-identical output.
//
// The bytes registry is backup state, which never blocks shipping. When it is
// missing or has a malformed line, the build warns and rebuilds everything
// else; each file keeps the committed payload's fetch record for the same
// source, and any other file has none (the card page says "No fetch recorded").

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { readAssetJsonSync } from "../src/lib/chunked-asset.js";
import { readBytesRegistry, warnBytesRegistry } from "./_bytes_registry.mjs";
import { indexClaims, rowKeys } from "./_card_provenance_claims.mjs";
import { carryFetches, cleanedTextFor, filesFor, textSourcesFor } from "./_card_provenance_sources.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(here, "../..");
const OUT_REL = "web/public/data/card-provenance.json";
export const SCHEMA = "card-provenance/v1";

const CLAIM_ARTIFACTS = {
  tier0: "tier0-manifest-claims.json",
  identifier: "identifier-claims.json",
  ntrs: "ntrs-claims.json",
  era: "era-buckets.json",
};

function groupByCard(rows) {
  const groups = new Map();
  for (const row of rows) {
    const group = groups.get(row.card_id);
    if (group) group.push(row);
    else groups.set(row.card_id, [row]);
  }
  return groups;
}

/**
 * Pure transform from the parsed sources to the payload. `committedFiles`
 * (card_id -> committed entry) is given only when the registry is unusable.
 */
export function buildCardProvenance({
  manifest, registryRows, byteHistory, pages, cleanedPages, artifacts, committedFiles = null,
}) {
  const unnamed = manifest.cards.findIndex((c) => !c.card_id);
  if (unnamed !== -1) throw new Error(`[build_card_provenance] manifest row ${unnamed} has no card_id`);
  const claims = indexClaims(artifacts, manifest.csv_sha256);
  const keys = rowKeys(manifest.cards);
  const rows = groupByCard(manifest.cards.map((card, i) => ({ card_id: card.card_id, card, key: keys[i] })));
  const fetches = groupByCard(registryRows);
  const text = groupByCard(pages);
  const cleaned = groupByCard(cleanedPages);
  const cards = {};
  for (const id of [...rows.keys()].sort()) {
    const own = rows.get(id);
    cards[id] = {
      ...claims.claimFor(own.map((r) => r.key)),
      files: committedFiles
        ? carryFetches(filesFor(own.map((r) => r.card), []), committedFiles[id]?.files)
        : filesFor(own.map((r) => r.card), fetches.get(id) ?? []),
      text_sources: textSourcesFor(text.get(id) ?? []),
      cleaned_text: cleanedTextFor(cleaned.get(id) ?? []),
      altered: Object.hasOwn(byteHistory, id),
    };
  }
  return {
    schema: SCHEMA,
    generated_from: { manifest_csv_sha256: manifest.csv_sha256, claim_artifacts: claims.artifacts },
    total_cards: rows.size,
    cards,
  };
}

export const serialize = (doc) => `${JSON.stringify(doc, null, 2)}\n`;

/** Card_id -> committed entry, from the committed payload if there is one. */
function committedCards(root) {
  const doc = readAssetJsonSync(resolve(root, OUT_REL), { existsSync, readFileSync });
  return doc === null ? {} : (doc.cards ?? {});
}

/**
 * Read every input from the checkout. A missing one fails the build, except
 * the bytes registry (backup state): then `registryProblem` says why, and
 * `committedFiles` carries the committed payload's fetch records.
 */
export function loadSources(root = ROOT) {
  const registry = readBytesRegistry(resolve(root, "data/asset-bytes-registry.jsonl"));
  const readJson = (rel) => JSON.parse(readFileSync(resolve(root, rel), "utf8"));
  const readPages = (name, pick) => {
    const pages = pick(readAssetJsonSync(resolve(root, "web/public/data", name), { existsSync, readFileSync }));
    if (!Array.isArray(pages)) throw new Error(`[build_card_provenance] ${name} is missing or has no page list`);
    return pages;
  };
  return {
    manifest: readJson("web/src/data/manifest.json"),
    registryRows: registry.rows ?? [],
    registryProblem: registry.problem,
    committedFiles: registry.problem ? committedCards(root) : null,
    byteHistory: readJson("web/src/data/byte-history.json"),
    pages: readPages("pages.json", (doc) => doc),
    cleanedPages: readPages("pages-cleaned.json", (doc) => doc?.pages),
    artifacts: Object.fromEntries(
      Object.entries(CLAIM_ARTIFACTS).map(([name, file]) => [name, readJson(`data/provenance/${file}`)]),
    ),
  };
}

/** Build and write the payload under `root`; `log` takes the warnings. */
export function writeCardProvenance({ root = ROOT, log = console.warn, env = process.env } = {}) {
  const sources = loadSources(root);
  if (sources.registryProblem) {
    warnBytesRegistry(
      sources.registryProblem,
      "card provenance keeps the committed fetch record of each unchanged source; other files show none",
      { log, env },
    );
  }
  const doc = buildCardProvenance(sources);
  for (const [name, { applied }] of Object.entries(doc.generated_from.claim_artifacts)) {
    if (!applied) log(`[build_card_provenance] ${CLAIM_ARTIFACTS[name]} was built from another manifest revision; not used`);
  }
  const out = resolve(root, OUT_REL);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, serialize(doc), "utf8");
  const claimed = Object.values(doc.cards).filter((c) => c.claim).length;
  console.log(`build_card_provenance: ${doc.total_cards} cards, ${claimed} with a prior-release claim → ${out}`);
}

// Only run when invoked as a script (not when imported by tests).
if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) writeCardProvenance();
