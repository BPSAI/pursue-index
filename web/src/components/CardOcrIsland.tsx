import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { buildHighlightRegex, tokenize } from "./highlight";
import CardPageBlock, { type CardPage } from "./CardPageBlock.tsx";
import CardReaderView from "./CardReaderView.tsx";
import CardCleanedView, {
  type CleanedStatus,
} from "./CardCleanedView.tsx";
import {
  loadReaderMode,
  readPageFromLocation,
  saveReaderMode,
  type ReaderMode,
} from "./reader-format.ts";
import { type CleanedPayload } from "./cleaned-pages.ts";
import { loadAssetJson } from "../lib/chunked-asset.js";
import { isVisionDescription } from "../lib/card-lead-text.ts";

interface PageDoc {
  id: string;
  card_id: string;
  page: number;
  title: string;
  text: string;
  confidence?: number;
  engine?: string;
}

interface Props {
  cardId: string;
  base: string;
  /**
   * Asset type of the parent card. Used to tailor the empty-state copy
   * for IMG / VID cards that legitimately have no OCR pages.
   */
  assetType?: string;
  /**
   * Source PDF URL (war.gov) so reader-mode can deep-link "Read on
   * war.gov →" to the same page in the official viewer.
   */
  assetUrl?: string | null;
}

type Status = "loading" | "missing" | "ready" | "error";

function normalizePages(rows: PageDoc[], cardId: string): CardPage[] {
  const filtered = rows.filter((r) => r.card_id === cardId);
  filtered.sort((a, b) => a.page - b.page);
  return filtered.map((r) => ({
    page: r.page,
    text: r.text ?? "",
    confidence: typeof r.confidence === "number" ? r.confidence : 0,
    engine: r.engine ?? "tesseract",
    anchorId: `page-${r.page}`,
  }));
}

function emptyStateCopy(assetType?: string): string {
  if (assetType === "IMG") {
    return "No OCR — this is an IMG card; see the source asset above.";
  }
  if (assetType === "VID") {
    return "No OCR — this is a VID card; see the source asset above.";
  }
  // AUD cards have no page OCR; the audio streams from our R2 archive
  // and is transcribed via AssemblyAI when a transcript is present.
  if (assetType === "AUD") {
    return "No OCR — this is an AUD card; the audio is served from our archive above.";
  }
  return "No OCR pages were extracted for this card. The source asset above is the canonical reference.";
}

/**
 * Read the `q` URL param (set by SearchIsland's result links) and produce a
 * highlight regex covering every token in it. Returns null when there's no
 * query (so the OCR text renders unchanged).
 */
function readQueryRegex(): { regex: RegExp | null; raw: string } {
  if (typeof window === "undefined") return { regex: null, raw: "" };
  const params = new URLSearchParams(window.location.search);
  const raw = params.get("q") ?? "";
  return { regex: buildHighlightRegex(tokenize(raw)), raw };
}

function activePageFromUrl(): number | null {
  if (typeof window === "undefined") return null;
  // Hash wins over query (see readPageFromLocation contract). The page-level
  // bootstrap script normalizes `?page=N` → `#page-N` before this island
  // hydrates, so by the time we read the URL the hash should already be
  // canonical — but checking both keeps us robust to script-load ordering.
  return readPageFromLocation(window.location.hash, window.location.search);
}

export default function CardOcrIsland({ cardId, base, assetType, assetUrl }: Props) {
  const [status, setStatus] = useState<Status>("loading");
  const [pages, setPages] = useState<CardPage[]>([]);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  // Highlight state captured once on mount — query is sticky to the URL.
  const [highlight] = useState(() => readQueryRegex());
  const [activePage] = useState<number | null>(() => activePageFromUrl());
  // Reader/raw/cleaned mode preference. Default "raw" preserves
  // backward-compat for existing visitors; new visitors discover Reader
  // and Cleaned via the toggle. The localStorage migration is implicit —
  // see loadReaderMode's union guard.
  const [mode, setMode] = useState<ReaderMode>(() =>
    typeof window === "undefined" ? "raw" : loadReaderMode(window.localStorage),
  );
  const setModePersisted = (next: ReaderMode) => {
    setMode(next);
    if (typeof window !== "undefined") {
      saveReaderMode(window.localStorage, next);
    }
  };

  // Lazy-loaded cleaned-pages mirror (Option C). The fetch fires on the
  // first transition to "cleaned" mode and the payload sticks for the
  // session — un-augmented users pay zero bytes.
  const [cleanedStatus, setCleanedStatus] = useState<CleanedStatus>("idle");
  const [cleanedPayload, setCleanedPayload] = useState<CleanedPayload | null>(null);

  // Gate the fetch on a ref instead of including cleanedStatus in the
  // useEffect deps. Pre-2026-05-11 the effect deps were
  // [mode, cleanedStatus, base], which caused the effect to re-fire on
  // every cleanedStatus transition (idle → loading → loaded). When the
  // user toggled Reader → Cleaned mid-session, the chain of re-fires
  // intermittently raced with the in-flight fetch and the .then
  // callback's setCleanedStatus("loaded") would land in a render scope
  // where the new state didn't propagate — payload set, status stuck on
  // "loading", indefinitely. Operator-reported as "sometimes loads,
  // sometimes doesn't — refresh fixes it." Gating via a ref means the
  // effect only fires on mode/base changes and the fetch starts exactly
  // once per session, with a cleanup-cancellation so a fast Reader →
  // Cleaned → Reader toggle doesn't leak setState into an unmounted /
  // mode-switched component.
  const cleanedFetchTriggeredRef = useRef(false);

  useEffect(() => {
    if (mode !== "cleaned") return;
    if (cleanedFetchTriggeredRef.current) return;
    cleanedFetchTriggeredRef.current = true;
    let cancelled = false;
    setCleanedStatus("loading");
    // Shared chunk-aware loader: pages-cleaned.json is over the per-asset
    // size limit and ships as parts; null means neither form exists (404).
    (loadAssetJson(`${base}/data/pages-cleaned.json`) as Promise<CleanedPayload | null>)
      .then((data) => {
        if (cancelled) return;
        if (!data) {
          setCleanedStatus("missing");
          return;
        }
        setCleanedPayload(data);
        setCleanedStatus("loaded");
      })
      .catch((err) => {
        if (cancelled) return;
        console.error(err);
        // Reset the trigger so a future mode toggle CAN retry.
        cleanedFetchTriggeredRef.current = false;
        setCleanedStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [mode, base]);

  useEffect(() => {
    const url = `${base}/data/pages.json`;
    (loadAssetJson(url) as Promise<PageDoc[] | null>)
      .then((data) => {
        if (!data) {
          setStatus("missing");
          return;
        }
        const normalized = normalizePages(data, cardId);
        setPages(normalized);
        // First page expanded by default; honor #page-N hash on mount.
        const initial: Record<number, boolean> = {};
        if (normalized.length > 0) initial[normalized[0].page] = true;
        if (activePage != null) initial[activePage] = true;
        setExpanded(initial);
        setStatus("ready");
      })
      .catch((err) => {
        console.error(err);
        setStatus("error");
      });
  }, [base, cardId, activePage]);

  // After the page list renders, scroll to the first match on the anchored
  // page when ?q= is present; otherwise fall back to scrolling the page top.
  useEffect(() => {
    if (status !== "ready" || typeof window === "undefined") return;
    if (activePage == null) return;
    // Defer to next frame so the DOM has the freshly-rendered <mark> nodes.
    const raf = requestAnimationFrame(() => {
      if (highlight.regex) {
        const firstMark = document.querySelector<HTMLElement>(
          `[data-pi-first-match="true"]`,
        );
        if (firstMark) {
          firstMark.setAttribute("data-active", "true");
          firstMark.scrollIntoView({ behavior: "smooth", block: "center" });
          return;
        }
      }
      const el = document.getElementById(`page-${activePage}`);
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return () => cancelAnimationFrame(raf);
  }, [status, pages, activePage, highlight]);

  const totalChars = useMemo(
    () => pages.reduce((acc, p) => acc + p.text.length, 0),
    [pages],
  );

  const descriptionsOnly = useMemo(() => {
    const withText = pages.filter((p) => p.text.trim());
    return withText.length > 0 && withText.every((p) => isVisionDescription(p.text));
  }, [pages]);

  if (status === "loading") {
    return (
      <div class="space-y-3">
        <div class="pi-sweep h-9"></div>
        <p class="pi-loading text-xs">
          DECLASSIFYING<span class="pi-caret"></span>
        </p>
      </div>
    );
  }

  if (status === "missing") {
    return (
      <div class="border border-[color:var(--color-border)] bg-[color:var(--color-bg)]/60 p-4 font-mono text-xs text-[color:var(--color-text-dim)]">
        <span class="text-[color:var(--color-signal-amber)]">[OCR PENDING]</span>
        <span class="block mt-1">
          The page index hasn't been published yet. Once it ships at{" "}
          <code class="text-[color:var(--color-signal-cyan)]">/data/pages.json</code>{" "}
          this surface activates automatically.
        </span>
      </div>
    );
  }

  if (status === "error") {
    return (
      <p class="font-mono text-sm text-[color:var(--color-signal-red)]">
        [ERR] Failed to load OCR text.
      </p>
    );
  }

  if (pages.length === 0) {
    return (
      <div class="border border-[color:var(--color-border)] bg-[color:var(--color-bg)]/60 p-4 font-mono text-xs text-[color:var(--color-text-dim)]">
        <span class="text-[color:var(--color-signal-amber)]">[NO OCR]</span>
        <span class="block mt-1">{emptyStateCopy(assetType)}</span>
      </div>
    );
  }

  const toggle = (page: number) =>
    setExpanded((prev) => ({ ...prev, [page]: !prev[page] }));

  return (
    <div class="space-y-3">
      <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] font-mono uppercase tracking-[0.15em] text-[color:var(--color-text-dim)]">
          <span>
            <span class="text-[color:var(--color-signal-green)]">{pages.length}</span>{" "}
            {descriptionsOnly && assetType !== "PDF" ? "DESCRIPTION" : "PAGE"}
            {pages.length === 1 ? "" : "S"}
          </span>
          <span class="text-[color:var(--color-text-faint)]">·</span>
          <span>
            <span class="text-[color:var(--color-text-bright)]">
              {totalChars.toLocaleString()}
            </span>{" "}
            CHARS
          </span>
          {highlight.raw && (
            <>
              <span class="text-[color:var(--color-text-faint)]">·</span>
              <span class="normal-case tracking-normal">
                <span class="text-[color:var(--color-text-faint)] uppercase tracking-[0.15em]">Q</span>
                <mark class="pi-mark ml-2 font-mono">{highlight.raw}</mark>
              </span>
            </>
          )}
        </div>
        <div
          role="group"
          aria-label="Text display mode"
          class="inline-flex font-mono text-[11px] uppercase tracking-[0.15em] border border-[color:var(--color-border)]"
        >
          <button
            type="button"
            aria-pressed={mode === "raw"}
            onClick={() => setModePersisted("raw")}
            class={`px-3 py-1.5 transition-colors ${
              mode === "raw"
                ? "bg-[color:var(--color-bg-elevated)] text-[color:var(--color-signal-cyan)]"
                : "text-[color:var(--color-text-dim)] hover:text-[color:var(--color-text-bright)]"
            }`}
          >
            Raw
          </button>
          <button
            type="button"
            aria-pressed={mode === "reader"}
            onClick={() => setModePersisted("reader")}
            class={`px-3 py-1.5 border-l border-[color:var(--color-border)] transition-colors ${
              mode === "reader"
                ? "bg-[color:var(--color-bg-elevated)] text-[color:var(--color-signal-cyan)]"
                : "text-[color:var(--color-text-dim)] hover:text-[color:var(--color-text-bright)]"
            }`}
          >
            Reader
          </button>
          <button
            type="button"
            aria-pressed={mode === "cleaned"}
            onClick={() => setModePersisted("cleaned")}
            class={`px-3 py-1.5 border-l border-[color:var(--color-border)] transition-colors ${
              mode === "cleaned"
                ? "bg-[color:var(--color-bg-elevated)] text-[color:var(--color-signal-cyan)]"
                : "text-[color:var(--color-text-dim)] hover:text-[color:var(--color-text-bright)]"
            }`}
          >
            Cleaned
          </button>
        </div>
      </div>
      {mode === "reader" && (
        <CardReaderView
          pages={pages.map((p) => ({ page: p.page, text: p.text }))}
          initialPage={activePage}
          assetUrl={assetUrl}
          onSwitchToRaw={() => setModePersisted("raw")}
        />
      )}
      {mode === "cleaned" && (
        <CardCleanedView
          cardId={cardId}
          status={cleanedStatus}
          payload={cleanedPayload}
          initialPage={activePage}
          assetUrl={assetUrl}
          onSwitchToRaw={() => setModePersisted("raw")}
        />
      )}
      {mode === "raw" && (
        <div class="space-y-2">
          {pages.map((p) => (
            <CardPageBlock
              key={p.page}
              pageData={p}
              assetType={assetType}
              expanded={!!expanded[p.page]}
              onToggle={() => toggle(p.page)}
              highlightRegex={highlight.regex}
              isActiveHighlightPage={activePage === p.page}
            />
          ))}
        </div>
      )}
    </div>
  );
}

