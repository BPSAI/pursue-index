"""``pursue embed`` sub-command surface.

Split out of ``commands.py`` so the embed CLI's option list doesn't push the
parent module past the file/function size budget. Imports are lazy so the SDKs
only load when the command actually runs.

The external alex-zhang42 VLM augment corpus this command once consumed via
``--augment-from`` was retired 2026-07-11; image-only pages now draw our own
vision-pass text from the image-observations sidecars (see
``embed.image_observations``).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from pursue_index.cli.cost_cap import require_usable_cap
from pursue_index.cli.spend_record import record_embed_spend
from pursue_index.cli.worklist import (
    WorklistTrancheError,
    exit_on_tranche_error,
    worklist_card_ids,
)
from pursue_index.config import settings
from pursue_index.config.paid_run import (
    PaidRunKeyMissingError,
    PaidRunRefusedError,
    check_paid_run,
    resolve_key,
)
from pursue_index.scrape import load_manifest
from pursue_index.text_control import console_text

embed_app = typer.Typer(name="embed", help="Embed OCR pages into a vector index.")
console = Console()


def _refuse_or_exit(approval: str | None, cap_usd: float | None, key_source: str) -> None:
    """Exit 2 with the refusal text unless the paid run may go ahead."""
    try:
        check_paid_run(approval, cap_usd, key_source)
    except PaidRunRefusedError as exc:
        console.print(f"[red]error:[/red] {console_text(str(exc))}")
        raise typer.Exit(code=2) from exc


def _key_or_exit(provider: str) -> tuple[str, str]:
    """``(key, source)`` for ``provider``; exit 2 for an unknown provider or no key."""
    if provider not in ("voyage", "openai"):
        console.print(f"[red]error:[/red] unknown provider: {provider!r}")
        raise typer.Exit(code=2)
    user, env_name = ("voyage", "VOYAGE_API_KEY") if provider == "voyage" else (
        "openai", "OPENAI_API_KEY")
    try:
        return resolve_key(user, env_name)
    except PaidRunKeyMissingError as exc:
        console.print(f"[red]error:[/red] {console_text(str(exc))}")
        raise typer.Exit(code=2) from exc


def preflight_paid_embed(approval: str | None, cap_usd: float | None) -> None:
    """The embed gate, run early by a command whose embed step comes after other
    paid or irreversible steps (``ingest run --from-diff``): exit 2 unless the
    approval, the cap and the key's source would let the embed run go ahead.
    Reads where the key comes from; sends nothing and builds no adapter."""
    _refuse_or_exit(approval, cap_usd, "env")
    _, source = _key_or_exit(settings.embed_provider)
    _refuse_or_exit(approval, cap_usd, source)


def _make_embedder(
    provider: str, model: str, approval: str | None = None, cap_usd: float | None = None
) -> Any:
    """Resolve provider name -> embedder instance. Lazy-imports adapters.

    The key comes from the keyring, then the environment (``resolve_key``). The
    approval and cap gate runs once the key's source is known and before any
    adapter exists, so a refusal sends nothing.
    """
    api_key, source = _key_or_exit(provider)
    _refuse_or_exit(approval, cap_usd, source)
    if provider == "voyage":
        from pursue_index.embed import voyage as voyage_mod

        adapter: Any = voyage_mod.VoyageAdapter(api_key=api_key, model=model)
    else:
        from pursue_index.embed.openai import OpenAIAdapter

        adapter = OpenAIAdapter(api_key=api_key, model=model)
    adapter.key_source = source  # read by the spend ledger row; never the key
    return adapter


def _gated_embedder(
    provider: str | None, model: str | None, approval: str | None, cap_usd: float | None
) -> Any:
    """The approval and cap are checked before any key is read, then again once its
    source is known; either refusal exits 2 with nothing sent."""
    _refuse_or_exit(approval, cap_usd, "env")
    return _make_embedder(
        provider or settings.embed_provider, model or settings.embed_model, approval, cap_usd
    )


# Typer Options declared at module scope so the command function stays short.
# Each Option's help string is the user-facing surface; the rest is plumbing.
_OPT_MANIFEST = typer.Option(..., "--manifest", exists=True, dir_okay=False)
_OPT_PROVIDER = typer.Option(None, "--provider", help="voyage|openai")
_OPT_MODEL = typer.Option(None, "--model", help="Embedding model id")
_OPT_LIMIT = typer.Option(None, "--limit", help="Embed at most N new pages")
_OPT_WORKLIST = typer.Option(
    None,
    "--worklist",
    exists=True,
    dir_okay=False,
    help="Scope the run to the card_ids in this file (one per line), plus any "
    "manifest card whose vectors were not built from its current text. Omit to "
    "embed the whole OCR dir (the escape hatch). Written by `ingest run --from-diff`.",
)
_OPT_COST_CAP = typer.Option(
    None, "--cost-cap-usd", callback=require_usable_cap,
    help="Required: abort if est cost > cap, in USD above 0. A key from the keyring "
    "allows at most $5 per run; a larger run is the operator's, from their own shell.",
)
_OPT_APPROVAL = typer.Option(
    None, "--approval",
    help="Required: URL of the BPSAI issue or pull-request comment that approves this "
    "paid run (https://github.com/BPSAI/<repo>/issues/<n>#issuecomment-<id>).",
)
# The estimate held against the cap is made with this rate, so it is checked too.
_OPT_RATE = typer.Option(
    None, "--usd-per-million-tokens", callback=require_usable_cap, help="Override $/Mtok"
)
_OPT_BATCH = typer.Option(64, "--batch-size", help="Texts per provider call")
_OPT_IMAGE_OBS_INDEX = typer.Option(
    Path("web/src/data/image-observations/index.json"),
    "--image-observations-index",
    exists=False, dir_okay=False,
    help="Path to image-observations index JSON. Genuinely image-only pages "
    "(zero base OCR) whose card_id is listed there receive our own "
    "vision-pass description as their embedded text, instead of being dropped. "
    "The descriptions are reviewed by the Operator, except that the reticle "
    "positions could not be confirmed and are the vision model's own readings. "
    "Described videos, in the index's own video list, are embedded too: those "
    "are machine-written, not yet reviewed. "
    "Pass a non-existent path to disable.",
)


def _load_observation_lookup(
    index_path: Path | None,
) -> dict[tuple[str, int], str] | None:
    """Build the image-only vision-text lookup from the observations index.

    Returns ``None`` when the index path is absent or missing, so the embed
    pipeline behaves exactly as before for corpora with no image-observations.
    Otherwise returns ``{(card_id, page): our vision-pass text}`` — consumed by
    the pipeline to give genuinely image-only pages searchable content instead
    of dropping them (see ``embed.image_observations``).
    """
    if index_path is None or not index_path.exists():
        return None
    from pursue_index.embed.image_observations import load_observation_text

    lookup = load_observation_text(index_path)
    if lookup:
        console.print(
            f"[cyan]image-observations:[/cyan] {len(lookup)} image-only pages "
            f"carry our own vision-pass text"
        )
    return lookup or None


def _print_summary(summary: Any) -> None:
    console.print(
        f"[green]✔[/green] embed: {summary.embedded} embedded, "
        f"{summary.skipped} skipped, {summary.total_tokens} tokens, "
        f"{summary.cards_seen} cards"
    )


def pending_cards(
    manifest: Path,
    model: str | None = None,
    image_observations_index: Path = _OPT_IMAGE_OBS_INDEX.default,
) -> list[str]:
    """Manifest cards whose vectors were not built from their current text."""
    from pursue_index.embed.pending import cards_to_embed

    return cards_to_embed(
        manifest, settings.data_root, model or settings.embed_model, image_observations_index
    )


def _resolve_only_cards(
    manifest: Path, worklist: Path | None, model: str | None, image_observations_index: Path
) -> set[str] | None:
    """The worklist's cards plus ``pending_cards``; ``None`` without a worklist.

    The worklist names OCR work. A card whose OCR finished but whose embed did
    not is no longer on it, so embed adds those itself. The worklist is validated
    against ``manifest``'s tranche; exits 1 (naming both shas) on a
    stale/unlabeled one.
    """
    if worklist is None:
        return None
    promoted_sha = load_manifest(manifest).csv_sha256
    try:
        listed = worklist_card_ids(worklist, promoted_sha=promoted_sha) or set()
    except WorklistTrancheError as exc:
        exit_on_tranche_error(exc)
    return listed.union(pending_cards(manifest, model, image_observations_index))


@embed_app.command("run")
def embed_run_cmd(
    manifest: Path = _OPT_MANIFEST,
    provider: str = _OPT_PROVIDER,
    model: str = _OPT_MODEL,
    limit: int = _OPT_LIMIT,
    cost_cap_usd: float = _OPT_COST_CAP,
    approval: str = _OPT_APPROVAL,
    usd_per_million_tokens: float = _OPT_RATE,
    batch_size: int = _OPT_BATCH,
    image_observations_index: Path = _OPT_IMAGE_OBS_INDEX,
    worklist: Path = _OPT_WORKLIST,
) -> None:
    """Embed every OCR'd page that doesn't already have a current vector.

    A paid run: it needs ``--approval`` and ``--cost-cap-usd``, and takes its
    key from the keyring (service ``pursue``, user ``voyage``/``openai``) or,
    failing that, ``VOYAGE_API_KEY``/``OPENAI_API_KEY``. A refusal exits 2
    before anything is sent.

    ``--manifest`` is accepted for pipeline compatibility and, when
    ``--worklist`` is also given, read for its ``csv_sha256`` to validate the
    worklist's tranche header and for the cards to check — otherwise it is not
    read: the retired alex-zhang42 augment join was the only other consumer.
    """
    from pursue_index.embed import pipeline as embed_pipeline  # lazy

    settings.ensure_dirs()
    only_cards = _resolve_only_cards(manifest, worklist, model, image_observations_index)
    embedder = _gated_embedder(provider, model, approval, cost_cap_usd)
    obs_lookup = _load_observation_lookup(image_observations_index)
    _run_and_report(lambda: embed_pipeline.embed_run(
        ocr_dir=settings.ocr_dir,
        out_root=settings.embeddings_dir,
        embedder=embedder,
        batch_size=batch_size,
        limit=limit,
        cost_cap_usd=cost_cap_usd,
        usd_per_million_tokens=usd_per_million_tokens,
        only_cards=only_cards,
        obs_lookup=obs_lookup,
    ), lambda summary: record_embed_spend(
        summary, embedder, model, approval, cost_cap_usd))


def _run_and_report(run: Callable[[], Any], record: Callable[[Any], None]) -> None:
    """Run the pipeline, print its summary, and ``record`` the spend. Exits 2 if
    the billed tokens reached the cap (the batches paid for are saved either way);
    the spend of a cap-reached run is recorded first, and a failed record exits 3."""
    from pursue_index.embed.spend import EmbedCapReachedError  # lazy

    try:
        summary = run()
    except EmbedCapReachedError as exc:
        _print_summary(exc.summary)
        record(exc.summary)
        console.print(f"[red]BUDGET EXCEEDED[/red]: {exc}")
        raise typer.Exit(code=2) from exc
    _print_summary(summary)
    record(summary)
