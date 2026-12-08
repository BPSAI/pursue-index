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

import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { readAssetJsonSync } from "../src/lib/chunked-asset.js";
import { indexClaims, rowKeys } from "./_card_provenance_claims.mjs";
import { cleanedTextFor, filesFor, textSourcesFor } from "./_card_provenance_sources.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(here, "../..");
const OUT = resolve(here, "../public/data/card-provenance.json");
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

/** Pure transform from the parsed sources to the payload. */
export function buildCardProvenance({ manifest, registryRows, byteHistory, pages, cleanedPages, artifacts }) {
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
      files: filesFor(own.map((r) => r.card), fetches.get(id) ?? []),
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

/** Read every input from the checkout. A missing one fails the build. */
export function loadSources(root = ROOT) {
  const readJson = (rel) => JSON.parse(readFileSync(resolve(root, rel), "utf8"));
  const readPages = (name, pick) => {
    const pages = pick(readAssetJsonSync(resolve(root, "web/public/data", name), { existsSync, readFileSync }));
    if (!Array.isArray(pages)) throw new Error(`[build_card_provenance] ${name} is missing or has no page list`);
    return pages;
  };
  return {
    manifest: readJson("web/src/data/manifest.json"),
    registryRows: readFileSync(resolve(root, "data/asset-bytes-registry.jsonl"), "utf8")
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => JSON.parse(line)),
    byteHistory: readJson("web/src/data/byte-history.json"),
    pages: readPages("pages.json", (doc) => doc),
    cleanedPages: readPages("pages-cleaned.json", (doc) => doc?.pages),
    artifacts: Object.fromEntries(
      Object.entries(CLAIM_ARTIFACTS).map(([name, file]) => [name, readJson(`data/provenance/${file}`)]),
    ),
  };
}

function main() {
  const doc = buildCardProvenance(loadSources());
  for (const [name, { applied }] of Object.entries(doc.generated_from.claim_artifacts)) {
    if (!applied) {
      console.warn(
        `[build_card_provenance] ${CLAIM_ARTIFACTS[name]} was built from another manifest revision; not used`,
      );
    }
  }
  mkdirSync(dirname(OUT), { recursive: true });
  writeFileSync(OUT, serialize(doc), "utf8");
  const claimed = Object.values(doc.cards).filter((c) => c.claim).length;
  console.log(`build_card_provenance: ${doc.total_cards} cards, ${claimed} with a prior-release claim → ${OUT}`);
}

// Only run main() when invoked as a script (not when imported by tests).
if (process.argv[1] && fileURLToPath(import.meta.url) === resolve(process.argv[1])) main();
