import { isVideoDescription, isVisionDescription } from "../lib/card-lead-text.ts";
import { VIDEO_STATUS, visionUnit } from "../lib/vision-text.ts";
import { splitWithRegex } from "./highlight";

export interface CardPage {
  page: number;
  text: string;
  confidence: number;
  engine: string;
  anchorId: string;
}

function formatConfidence(c: number): string {
  // confidence may be 0–1 (Tesseract per-page mean) or 0–100; normalize.
  if (!Number.isFinite(c) || c <= 0) return "—";
  const pct = c <= 1 ? c * 100 : c;
  return `${Math.round(pct)}%`;
}

export default function CardPageBlock({
  pageData,
  assetType,
  expanded,
  onToggle,
  highlightRegex,
  isActiveHighlightPage,
}: {
  pageData: CardPage;
  assetType?: string;
  expanded: boolean;
  onToggle: () => void;
  highlightRegex: RegExp | null;
  /** True for the page that should carry data-pi-active so we can scroll to
   *  its first <mark>. Only one page is "active" at a time. */
  isActiveHighlightPage: boolean;
}) {
  // A model's description was not read from the page, so an OCR confidence
  // says nothing about it.
  const described = isVisionDescription(pageData.text);
  const segments = expanded
    ? splitWithRegex(pageData.text, highlightRegex)
    : [];
  let firstMatchSeen = false;
  return (
    <section
      id={pageData.anchorId}
      class="border border-[color:var(--color-border)] bg-[color:var(--color-bg)]/60 scroll-mt-20"
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        class="w-full flex items-center gap-3 px-3 py-2 text-left font-mono text-[11px] uppercase tracking-[0.18em] text-[color:var(--color-text-dim)] hover:text-[color:var(--color-text-bright)] hover:bg-[color:var(--color-bg-elevated)] transition-colors"
      >
        <span class="text-[color:var(--color-signal-green)]">
          {expanded ? "▾" : "▸"}
        </span>
        <span class="text-[color:var(--color-signal-cyan)]">
          {described ? visionUnit(pageData.text, assetType) : "PAGE"} {pageData.page}
        </span>
        <span class="text-[color:var(--color-text-faint)]">·</span>
        {isVideoDescription(pageData.text) ? (
          <span>
            Video observations:{" "}
            <span class="text-[color:var(--color-signal-amber)]">{VIDEO_STATUS}</span>
          </span>
        ) : described ? (
          <span>Image observations</span>
        ) : (
          <>
            <span>{formatConfidence(pageData.confidence)}</span>
            <span class="text-[color:var(--color-text-faint)]">·</span>
            <span>{pageData.engine}</span>
          </>
        )}
      </button>
      {expanded && (
        <div class="border-t border-[color:var(--color-border)] px-4 py-3">
          {pageData.text.trim() ? (
            <pre
              data-pi-page={pageData.page}
              class="font-mono text-[12px] leading-relaxed text-[color:var(--color-text)] whitespace-pre-wrap break-words"
            >
              {segments.map((seg) => {
                if (seg.kind === "match") {
                  // Mark only the very first hit on the active page as the
                  // scroll-target — that's the "where do I start" anchor.
                  const isFirst = isActiveHighlightPage && !firstMatchSeen;
                  firstMatchSeen = true;
                  return (
                    <mark
                      class="pi-mark"
                      data-pi-first-match={isFirst ? "true" : "false"}
                    >
                      {seg.value}
                    </mark>
                  );
                }
                return <span>{seg.value}</span>;
              })}
            </pre>
          ) : (
            <p class="font-mono text-xs text-[color:var(--color-text-dim)]">
              <span class="text-[color:var(--color-signal-amber)]">[BLANK]</span>
              <span class="ml-2">No text extracted from this page.</span>
            </p>
          )}
        </div>
      )}
    </section>
  );
}
