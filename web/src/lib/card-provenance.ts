// Wording and link rules for the provenance panel on /card/<id>, and the
// prior-release filter on the homepage. Data: public/data/card-provenance.json,
// built by scripts/build_card_provenance.mjs.
//
// Nothing here may say or imply that a record was NOT released before: a search
// that found nothing does not establish that. Cards without a claim get a neutral
// state instead.

export interface ProvenanceClaim {
  tier: string;
  source: string;
  prior_source: string | null;
  evidence: string | null;
  /** Where the earlier copy is. */
  artifact_url: string | null;
  /** Where the statement about an earlier release is made. */
  statement_url: string | null;
  established_date: string | null;
  date_basis: string | null;
}

export interface ProvenanceFile {
  asset_type: string;
  source_url: string | null;
  source_url_basis: string | null;
  byte_sha256: string | null;
  byte_size: number | null;
  first_fetched_at: string | null;
  latest_fetched_at: string | null;
}

export interface TextSource {
  method: string;
  engine: string;
  model: string | null;
  model_basis: string | null;
  pages: number;
}

/** The model that cleaned the OCR text shown as "Cleaned". */
export interface CleanedText {
  model: string | null;
  model_basis: string | null;
  pages: number;
}

export interface CardProvenanceEntry {
  claim_status: string;
  claim: ProvenanceClaim | null;
  files: ProvenanceFile[];
  text_sources: TextSource[];
  cleaned_text: CleanedText[];
  altered: boolean;
}

export const TIER_LABELS: Record<string, string> = {
  previously_released: "Previously released",
  previously_released_in_part: "Previously released in part",
  content_previously_published: "Content previously published",
};

export const DATE_BASIS_LABELS: Record<string, string> = {
  wayback_first_capture: "first Internet Archive capture",
  sitemap_lastmod: "last-modified date in the host's sitemap",
  http_last_modified: "Last-Modified header sent by the host",
  publisher_date: "date stated by the publisher",
  pdf_creation_date: "creation date inside the PDF",
  ntrs_distribution_date: "distribution date in NASA NTRS",
  ntrs_created_date: "record-created date in NASA NTRS",
};

export const CLAIM_SOURCE_LABELS: Record<string, string> = {
  catalogue: "archive catalogue",
  known_archive: "known archive",
  government_description: "the publisher's description of the record",
  ntrs_metadata: "NASA NTRS metadata",
};

const METHOD_LABELS: Record<string, string> = {
  ocr: "OCR",
  transcript: "Transcript",
  vision: "Vision description",
};

const MODEL_BASIS_LABELS: Record<string, string> = {
  pipeline_setting: "pipeline setting",
  recorded: "recorded with the text",
  service_default: "the request names no model",
};

/** A known label, else the raw value made readable, so nothing is dropped. */
export function labelFor(labels: Record<string, string>, value: string): string {
  return Object.hasOwn(labels, value) ? labels[value] : value.replaceAll("_", " ");
}

/**
 * The value when it is an absolute http(s) address, else null (render as text).
 * Same scheme allowlist as the claim model (provenance.require_web_url), plus a
 * refusal of whitespace and control characters, which browsers strip from links.
 */
export function citationHref(value: string | null | undefined): string | null {
  if (typeof value !== "string" || !/^https?:\/\//i.test(value)) return null;
  if (/[\s\u0000-\u001f\u007f]/.test(value)) return null;
  return URL.canParse(value) ? value : null;
}

export interface ClaimDescription {
  heading: string;
  note: string | null;
  date: string | null;
  dateBasis: string | null;
}

export function describeClaim(entry: CardProvenanceEntry): ClaimDescription {
  const { claim } = entry;
  if (claim) {
    return {
      heading: labelFor(TIER_LABELS, claim.tier),
      note: null,
      date: claim.established_date,
      dateBasis:
        claim.established_date && claim.date_basis
          ? labelFor(DATE_BASIS_LABELS, claim.date_basis)
          : "The source states no full date.",
    };
  }
  if (entry.claim_status === "no_claim") {
    return {
      heading: "No claim found",
      note:
        "The sources checked so far do not mention an earlier release of this record. " +
        "That settles nothing either way: absence of a prior release is not established.",
      date: null,
      dateBasis: null,
    };
  }
  return {
    heading: "Not yet checked",
    note: "This record has not been through the prior-release check.",
    date: null,
    dateBasis: null,
  };
}

/** The model and page count of any text source; a missing model is stated. */
export function describeCleanedText(source: CleanedText) {
  return {
    model: source.model ?? (source.model_basis === "service_default" ? "service default" : "not recorded"),
    modelNote: source.model_basis ? labelFor(MODEL_BASIS_LABELS, source.model_basis) : null,
    pages: `${source.pages.toLocaleString("en-US")} ${source.pages === 1 ? "page" : "pages"}`,
  };
}

export function describeTextSource(source: TextSource) {
  return {
    method: labelFor(METHOD_LABELS, source.method),
    engine: source.engine,
    ...describeCleanedText(source),
  };
}

/** "2026-05-12 02:15 UTC", or null when there is no recorded fetch. */
export function formatFetch(timestamp: string | null): string | null {
  if (!timestamp) return null;
  return `${new Date(timestamp).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

/** The card's entry. A manifest card without one is a build error, not a blank panel. */
export function provenanceEntry(
  doc: { cards: Record<string, CardProvenanceEntry> },
  cardId: string,
): CardProvenanceEntry {
  if (!Object.hasOwn(doc.cards, cardId)) {
    throw new Error(
      `card-provenance.json has no entry for ${cardId}; run node scripts/build_card_provenance.mjs`,
    );
  }
  return doc.cards[cardId];
}

/** Homepage filter values: a claim tier, or the neutral no-claim state. */
export const CLAIM_FILTER_LABELS: Record<string, string> = {
  ...TIER_LABELS,
  no_claim: "No claim found",
};
export const CLAIM_FILTERS: string[] = Object.keys(CLAIM_FILTER_LABELS);

export function isClaimFilter(value: string | null): value is string {
  return value !== null && CLAIM_FILTERS.includes(value);
}

/** `prior_release_claim` is set on each row by scripts/build_cards_summary.mjs. */
export function matchesClaimFilter(
  card: { prior_release_claim?: string | null },
  filter: string,
): boolean {
  return filter === "" || card.prior_release_claim === filter;
}
