import type { LeadTexts } from "../lib/card-lead-text.ts";
import { CARD_TEXT_HEADING, cardTextKind } from "../lib/vision-text.ts";

/** The heading over a card's text, and who checked it. Rendered at build time. */
export default function CardTextIntro({
  lead,
  note,
  base,
}: {
  lead?: LeadTexts;
  note?: string;
  base: string;
}) {
  const video = lead?.description?.kind === "video";
  return (
    <>
      <h2 class="font-mono text-[11px] uppercase tracking-[0.2em] text-[color:var(--color-text-faint)] flex items-center gap-2">
        <span class="text-[color:var(--color-signal-green)]">▸</span> {CARD_TEXT_HEADING[cardTextKind(lead)]}
      </h2>
      {note && (
        <p class="text-sm leading-relaxed text-[color:var(--color-text)]">
          {note}{" "}
          <a
            href={`${base}/methodology#${video ? "video-descriptions" : "vision-review-record"}`}
            class="text-[color:var(--color-signal-cyan)] underline decoration-[color:var(--color-border-bright)] hover:decoration-[color:var(--color-signal-cyan)]"
          >
            {video ? "How videos are described →" : "Review record →"}
          </a>
        </p>
      )}
    </>
  );
}
