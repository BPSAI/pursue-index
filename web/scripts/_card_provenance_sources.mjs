// Files and text sources for build_card_provenance.mjs: what was fetched for a
// card, and what read it.

/** The model behind `llm` OCR rows: Settings.ocr_llm_model in the pipeline. */
export const OCR_LLM_MODEL = "claude-sonnet-4-6";

/** Opens a page whose text is our vision description: page_text.OBSERVATIONS_HEADER. */
export const OBSERVATIONS_HEADER = "[[IMAGE-OBSERVATIONS via pursue vision pass";

// Page engines in pages.json. `model` only where the pipeline fixes it. The
// transcription request names no model, so the service picks its default;
// `llm-anthropic` rows come from a retired path that ran with more than one.
const ENGINES = {
  llm: { method: "ocr", model: OCR_LLM_MODEL },
  dots: { method: "ocr", model: "dots.mocr" },
  "llm-anthropic": { method: "ocr", model: null },
  surya: { method: "ocr", model: null },
  tesseract: { method: "ocr", model: null },
  assemblyai: { method: "transcript", model: null, model_basis: "service_default" },
};

/** The file a manifest row stands for, and which manifest field names it. */
function fileOf(card) {
  const isAv = card.asset_type === "VID" || card.asset_type === "AUD";
  if (isAv && card.dvids_video_id) {
    return {
      source_url: `https://www.dvidshub.net/video/${encodeURIComponent(card.dvids_video_id)}`,
      source_url_basis: "dvids_video_id",
      matches: (row) => String(row.dvids_video_id ?? "") === String(card.dvids_video_id),
    };
  }
  return {
    source_url: card.asset_url ?? null,
    source_url_basis: card.asset_url ? "asset_url" : null,
    matches: (row) => Boolean(card.asset_url) && row.asset_url === card.asset_url,
  };
}

/** Registry rows oldest first. Sub-millisecond ties fall back to the string. */
function byFetchTime(a, b) {
  const delta = Date.parse(a.fetched_at) - Date.parse(b.fetched_at);
  if (delta !== 0) return delta;
  return a.fetched_at < b.fetched_at ? -1 : a.fetched_at > b.fetched_at ? 1 : 0;
}

/**
 * One entry per distinct file behind a card, in manifest order. A card can be
 * backed by a document and several videos; each keeps its own hash and fetches.
 */
export function filesFor(cards, registryRows) {
  const files = new Map();
  for (const card of cards) {
    const { source_url, source_url_basis, matches } = fileOf(card);
    if (files.has(source_url)) continue;
    const fetches = registryRows.filter((r) => r.byte_sha256 && r.fetched_at && matches(r)).sort(byFetchTime);
    const latest = fetches.at(-1);
    files.set(source_url, {
      asset_type: card.asset_type,
      source_url,
      source_url_basis,
      byte_sha256: latest?.byte_sha256 ?? null,
      byte_size: latest?.byte_size ?? null,
      first_fetched_at: fetches[0]?.fetched_at ?? null,
      latest_fetched_at: latest?.fetched_at ?? null,
    });
  }
  return [...files.values()];
}

const FETCH_FIELDS = ["byte_sha256", "byte_size", "first_fetched_at", "latest_fetched_at"];

/**
 * With the registry unusable: each file keeps the fetch record the committed
 * payload has for the same card and the same source, and any other file keeps
 * none. A record is never moved onto a source it was not fetched from.
 */
export function carryFetches(files, committedFiles) {
  return files.map((file) => {
    const prior = file.source_url
      ? (committedFiles ?? []).find((f) => f.source_url === file.source_url && f.asset_type === file.asset_type)
      : undefined;
    if (!prior) return file;
    return { ...file, ...Object.fromEntries(FETCH_FIELDS.map((k) => [k, prior[k] ?? null])) };
  });
}

function sourceOf(page) {
  if ((page.text ?? "").startsWith(OBSERVATIONS_HEADER)) {
    // A video's description has ", video keyframes" after the model name.
    const model = page.text.slice(OBSERVATIONS_HEADER.length).match(/^, ([^\],\n]+)[^\]\n]*\]\]/)?.[1] ?? null;
    return { method: "vision", engine: "vision-observations", model, model_basis: model && "recorded" };
  }
  const known = Object.hasOwn(ENGINES, page.engine) ? ENGINES[page.engine] : { method: "other", model: null };
  return {
    method: known.method,
    engine: page.engine,
    model: known.model,
    model_basis: known.model_basis ?? (known.model && "pipeline_setting"),
  };
}

/** Distinct sources with page counts, most pages first. */
function countPages(sources) {
  const groups = new Map();
  for (const source of sources) {
    const key = JSON.stringify(source);
    const group = groups.get(key) ?? { ...source, pages: 0 };
    group.pages += 1;
    groups.set(key, group);
  }
  return [...groups.entries()]
    .sort(([ka, a], [kb, b]) => b.pages - a.pages || (ka < kb ? -1 : 1))
    .map(([, group]) => group);
}

/** What produced a card's published text. */
export const textSourcesFor = (pages) => countPages(pages.map(sourceOf));

/**
 * The model behind a card's "Cleaned" text, as each page of pages-cleaned.json
 * records it. A page the cleanup left empty has no cleaned text.
 */
export const cleanedTextFor = (pages) =>
  countPages(
    pages
      .filter((page) => page.text)
      .map(({ model_id }) => ({ model: model_id || null, model_basis: model_id ? "recorded" : null })),
  );
