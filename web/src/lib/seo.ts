/**
 * Schema.org JSON-LD builders for pursue-index.
 *
 * Each function in this module returns a plain JS object that the
 * `JsonLd.astro` component serializes into a `<script type="application/ld+json">`
 * tag. The schema choices are oriented for AI Overviews / LLM-citation
 * surfacing (the GEO discipline), not for traditional
 * SEO ranking signals.
 *
 * **Posture:** pursue-index is a primary-source archive. NO marketing
 * copy, NO promotional language, NO synthetic fields. All values
 * populated here come from real corpus data or factual descriptors of
 * the archive's structure. The `seo.test.ts` guard test runs a banned
 * word list against every builder's output.
 */

import type { MachineDescription } from "./card-lead-text.ts";

export const SITE_ORIGIN = "https://pursueindex.com";

/** Schema-context-tagged JSON object. */
export type JsonLdObject = {
  "@context"?: string;
  "@type": string;
  [key: string]: unknown;
};

// ---------------------------------------------------------------------------
// Organization
// ---------------------------------------------------------------------------

export function organizationJsonLd(): JsonLdObject {
  return {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: "pursue-index",
    url: SITE_ORIGIN,
    description:
      "Citable archive of the U.S. Department of War PURSUE UAP document releases.",
    sameAs: [
      "https://github.com/BPSAI/pursue-index",
    ],
  };
}

// ---------------------------------------------------------------------------
// WebSite (with SearchAction)
// ---------------------------------------------------------------------------

export function websiteJsonLd(): JsonLdObject {
  return {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: "PURSUE://INDEX",
    url: SITE_ORIGIN,
    description:
      "Searchable archive of the U.S. Department of War PURSUE UAP document releases.",
    potentialAction: {
      "@type": "SearchAction",
      target: {
        "@type": "EntryPoint",
        urlTemplate: `${SITE_ORIGIN}/search?q={search_term_string}`,
      },
      "query-input": "required name=search_term_string",
    },
  };
}

// ---------------------------------------------------------------------------
// Dataset
// ---------------------------------------------------------------------------

export interface DatasetInputs {
  cardCount: number;
  ocrPageCount: number;
  lastTrancheDate: string;
  release01Date: string;
}

export function datasetJsonLd(inputs: DatasetInputs): JsonLdObject {
  return {
    "@context": "https://schema.org",
    "@type": "Dataset",
    name: "PURSUE — Department of War UAP Document Corpus (pursue-index)",
    description:
      `Hash-pinned, OCR-indexed archive of U.S. Department of War PURSUE UAP document releases. ${inputs.cardCount} manifest rows across ${inputs.ocrPageCount} OCR'd pages; sha-256-addressed bytes, page-level citations, machine-readable manifest.`,
    url: SITE_ORIGIN,
    // `manifest.json` is a build-time source file under `src/data/`, never
    // published — `cards-summary.json` is its public, machine-readable
    // derivative (prebuild-generated, see `scripts/build_cards_summary.mjs`).
    identifier: `${SITE_ORIGIN}/data/cards-summary.json`,
    keywords: [
      "UAP",
      "UFO",
      "Department of War",
      "primary sources",
      "declassified documents",
      "OCR",
      "PURSUE",
      "FBI",
      "NASA",
      "Department of State",
      "FOIA",
    ],
    // Dual licensing: Apache-2.0 for code/indexing layer; public-domain
    // for the underlying U.S. Government work.
    license: [
      "https://www.apache.org/licenses/LICENSE-2.0",
      "https://www.usa.gov/government-works",
    ],
    creator: {
      "@type": "Organization",
      name: "pursue-index",
      url: SITE_ORIGIN,
    },
    datePublished: inputs.release01Date,
    dateModified: inputs.lastTrancheDate,
    isAccessibleForFree: true,
    distribution: [
      {
        "@type": "DataDownload",
        encodingFormat: "application/json",
        contentUrl: `${SITE_ORIGIN}/data/cards-summary.json`,
      },
      {
        "@type": "DataDownload",
        encodingFormat: "application/json",
        // `pages.json` ships as parts + a chunk manifest (see
        // `chunked-asset.js`), but the Worker answers this public URL with
        // the reassembled bytes (`serveChunkedAsset`), so crawlers get the
        // whole dataset here, not the internal chunk descriptor.
        contentUrl: `${SITE_ORIGIN}/data/pages.json`,
      },
    ],
  };
}

// ---------------------------------------------------------------------------
// DigitalDocument (card pages)
// ---------------------------------------------------------------------------

export interface CardLike {
  card_id: string;
  title: string;
  agency: string;
  release_date?: string | null;
  asset_url?: string | null;
  asset_filename?: string | null;
}

/** Maximum length of each text embedded in the DigitalDocument JSON-LD. */
const MAX_TEXT_BYTES = 5000;

/**
 * A page image or video with the description a model wrote of it. The
 * description is its own TextObject so that the credit and the source type
 * apply to the words: on the ImageObject or VideoObject they would say a model
 * made the agency's image or video.
 */
function describedMedia(cardUrl: string, description: MachineDescription, note?: string): JsonLdObject {
  const text = description.text.slice(0, MAX_TEXT_BYTES);
  return {
    "@type": description.kind === "video" ? "VideoObject" : "ImageObject",
    url: `${cardUrl}#page-${description.page}`,
    description: {
      "@type": "TextObject",
      text: note ? `${text}\n\n${note}` : text,
      creditText: `Machine-written description, generated by ${description.model}`,
      digitalSourceType: "https://schema.org/TrainedAlgorithmicMediaDigitalSource",
    },
  };
}

/**
 * `sourceText` is the document's own words (OCR or transcript) and the only
 * thing published as `text`; a model's description goes on the page `image` or
 * the `video`. `note` says who checked a description and what it can be relied
 * on for: it goes with the description's words, or in a comment when the page
 * has no description.
 */
export function digitalDocumentJsonLd(
  card: CardLike,
  sourceText: string,
  description?: MachineDescription,
  note?: string,
): JsonLdObject {
  const url = `${SITE_ORIGIN}/card/${card.card_id}`;
  const sameAs: string[] = [];
  if (card.asset_url) sameAs.push(card.asset_url);

  const out: JsonLdObject = {
    "@context": "https://schema.org",
    "@type": "DigitalDocument",
    identifier: card.card_id,
    name: card.title,
    url,
    sameAs,
    creator: {
      "@type": "GovernmentOrganization",
      name: card.agency,
    },
    isAccessibleForFree: true,
    inLanguage: "en",
  };
  if (sourceText) out.text = sourceText.slice(0, MAX_TEXT_BYTES);
  if (description) out[description.kind] = describedMedia(url, description, note);
  else if (note) out.comment = { "@type": "Comment", text: note };
  if (card.release_date) {
    // Best-effort date normalization: the manifest's release_date is in
    // M/D/YY (US) shape. We pass it through unchanged in the schema —
    // a strict ISO normalizer would mask real provenance data.
    out.datePublished = card.release_date;
  }
  return out;
}

// ---------------------------------------------------------------------------
// Article (finds entries)
// ---------------------------------------------------------------------------

export interface FindsEntryLike {
  id: string;
  data: {
    title: string;
    summary: string;
    cards: string[];
    published: Date;
    updated?: Date;
    tags?: string[];
    author?: string;
  };
}

function isoDate(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function articleJsonLd(entry: FindsEntryLike): JsonLdObject {
  const published = isoDate(entry.data.published);
  const modified = entry.data.updated ? isoDate(entry.data.updated) : published;
  const authorName = entry.data.author ?? "pursue-index";
  return {
    "@context": "https://schema.org",
    "@type": "Article",
    headline: entry.data.title,
    description: entry.data.summary,
    url: `${SITE_ORIGIN}/finds/${entry.id}`,
    datePublished: published,
    dateModified: modified,
    author: {
      "@type": "Organization",
      name: authorName,
      url: SITE_ORIGIN,
    },
    publisher: {
      "@type": "Organization",
      name: "pursue-index",
      url: SITE_ORIGIN,
    },
    keywords: entry.data.tags ?? [],
    citation: entry.data.cards.map((id) => ({
      "@type": "CreativeWork",
      "@id": `${SITE_ORIGIN}/card/${id}`,
      url: `${SITE_ORIGIN}/card/${id}`,
      identifier: id,
    })),
    isAccessibleForFree: true,
    inLanguage: "en",
  };
}

// ---------------------------------------------------------------------------
// BreadcrumbList
// ---------------------------------------------------------------------------

export interface Crumb {
  name: string;
  url: string;
}

export function breadcrumbJsonLd(crumbs: Crumb[]): JsonLdObject {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: crumbs.map((c, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: c.name,
      item: c.url.startsWith("http") ? c.url : `${SITE_ORIGIN}${c.url}`,
    })),
  };
}

// ---------------------------------------------------------------------------
// ItemList (crawler-visible card enumeration)
// ---------------------------------------------------------------------------
//
// The homepage dropped its inline cards prop to cut
// DOM size from 695 KB → 26 KB and now fetches /data/cards-summary.json
// at runtime. AI crawlers + search engines that don't execute JS would
// see EMPTY cards — regressing the earlier GEO win. The homepage
// renders an ItemList JSON-LD block in <head> at SSR time enumerating
// card_id + title + canonical URL for every card, so crawlers have the
// authoritative card enumeration without parsing the runtime payload.

/** One row of an ItemList — schema.org ListItem inputs. */
export interface ItemListEntry {
  /** Identifier (e.g. card_id) — embedded as ListItem.identifier. */
  id: string;
  /** Human-readable name surfaced to crawlers. */
  name: string;
  /** Canonical URL the ListItem points to. */
  url: string;
}

/**
 * Build a schema.org ItemList JSON-LD payload from an enumerated list
 * of items. Each entry becomes a positional ListItem; the `numberOfItems`
 * field is set to `items.length`. Safe for the empty case (returns an
 * ItemList with `numberOfItems: 0` and an empty `itemListElement`).
 *
 * Used by `web/src/pages/index.astro` to keep the crawler-visible card
 * enumeration after the runtime-fetch refactor. See the fix-pass review
 * notes for the architectural rationale.
 */
export function itemListJsonLd(items: ItemListEntry[]): JsonLdObject {
  return {
    "@context": "https://schema.org",
    "@type": "ItemList",
    numberOfItems: items.length,
    itemListElement: items.map((item, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: item.name,
      url: item.url,
      identifier: item.id,
    })),
  };
}

// ---------------------------------------------------------------------------
// Speakable
// ---------------------------------------------------------------------------

export function speakableJsonLd(cssSelectors: string[]): JsonLdObject {
  if (cssSelectors.length === 0) {
    throw new Error("speakableJsonLd requires at least one CSS selector");
  }
  return {
    "@context": "https://schema.org",
    "@type": "SpeakableSpecification",
    cssSelector: cssSelectors,
  };
}
