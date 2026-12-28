"""``pursue transcribe run`` — the transcription stage.

Split out of ``commands.py`` (same rationale as ``vision_cli``/``av_fetch_
cli``) to keep that module slim. AUD only — VID is never transcribed
(radar/FLIR has nothing to transcribe); see ``transcribe.eligibility``.

Scope is a release: ``--release-date`` selects the AUD rows of one tranche,
the same field ``av-fetch`` uses to reach the same rows, because AUD rows
carry no ``asset_url`` and so never appear in a tranche work list. Omitting
it covers the whole manifest.

Default run is the **verify-before-spend preflight**: select eligible AUD
rows, diff against produced transcripts, print the eligible-vs-produced
report, and exit non-zero on a coverage shortfall — no AAI calls, no ffprobe,
and no source audio needed. ``--live-smoke <card_id>`` is the ONLY live path:
it transcribes a single card so the AAI client/probe/sidecar chain can be
smoke-tested end-to-end without corpus spend. The bulk pass is
operator-attended, invoked directly against ``transcribe.run.run_transcribe``.

``--resume-job-id <id>`` (with ``--live-smoke``) is the manual recovery path for
a job AssemblyAI created but whose submit answer was lost: it skips the upload,
the submit and the channel probe, polls the existing job, and writes the same
sidecars through the normal writer.
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from pursue_index.cli.asr_diff_cli import asr_diff_app
from pursue_index.cli.asr_diff_live_cli import asr_diff_live
from pursue_index.cli.spend_record import record_transcribe_spend
from pursue_index.config import settings
from pursue_index.config.paid_run import PaidRunRefusedError, check_paid_run
from pursue_index.paths import repo_root
from pursue_index.scrape import load_manifest
from pursue_index.text_control import console_text
from pursue_index.transcribe import _wire, client, probe, spend
from pursue_index.transcribe.anchors import citation_anchors
from pursue_index.transcribe.eligibility import EligibleItem, select_eligible
from pursue_index.transcribe.errors import ApiKeyMissingError
from pursue_index.transcribe.redo import RedoRefusedError, redo_run
from pursue_index.transcribe.repage import repaginate_sidecar
from pursue_index.transcribe.result import TranscriptResult
from pursue_index.transcribe.run import (
    TranscribeFn,
    TranscribeRunReport,
    preflight_coverage,
    run_transcribe,
)

transcribe_app = typer.Typer(
    name="transcribe", help="Diarized transcription for AUD content (AUD only)."
)
asr_diff_app.command("live")(asr_diff_live)
transcribe_app.add_typer(asr_diff_app)
console = Console()

_OPT_MANIFEST = typer.Option(..., "--manifest", exists=True, dir_okay=False)
_OPT_RELEASE_DATE = typer.Option(
    None, "--release-date",
    help="Manifest release_date to scope to (matches av-fetch). Omit to cover "
    "the full manifest (the escape hatch).",
)
_OPT_AUDIO_DIR = typer.Option(
    None, "--audio-dir",
    help="Directory of source audio files, one per eligible row. Required "
    "only for --live-smoke; the preflight reads sidecars alone.",
)
_OPT_OUT = typer.Option(
    None, "--out",
    help="Transcript sidecar root (default: settings.ocr_dir — same "
    "consumption path as OCR'd PDFs).",
)
_OPT_LIVE_SMOKE = typer.Option(
    None, "--live-smoke",
    help="THE ONLY LIVE PATH. Transcribe exactly one card_id via AssemblyAI "
    "and write its sidecar — a single-file smoke test. CI never passes this.",
)
_OPT_RESUME_JOB_ID = typer.Option(
    None, "--resume-job-id",
    help="With --live-smoke: skip upload and submit, poll this existing "
    "AssemblyAI transcript id, and write the same sidecars. Recovery path for "
    "a submit that timed out after the job was created. --audio-dir must still "
    "hold the card's audio file (its name is recorded as the sidecar source).",
)
_OPT_REDO = typer.Option(
    False, "--redo-channel-duplicated",
    help="With --live-smoke: replace a card's existing transcript, only if its job "
    "ran multichannel, the stored transcript fails the channel-duplication check, "
    "and no committed find cites its pages. The old sidecar files are moved to "
    "<card>/superseded/<UTC timestamp>/ and moved back if the new run fails. "
    "The redo always sends mono (no channel probe); --cost-cap-usd applies as usual. "
    "There is no override.",
)


_OPT_BUDGET = typer.Option(
    None, "--cost-cap-usd", "--budget-usd",
    help="Required with --live-smoke (unless --resume-job-id): the most this run may "
    "spend on AssemblyAI, in USD, above zero (--budget-usd is the same option). Each "
    "file is priced by its duration before it is sent, and one that would pass the cap "
    "is not sent. A key from the keyring allows at most $5 per run; a larger run is "
    "the operator's, from their own shell.",
)
_OPT_APPROVAL = typer.Option(
    None, "--approval",
    help="Required with --live-smoke (unless --resume-job-id): URL of the BPSAI issue "
    "or pull-request comment that approves this paid run "
    "(https://github.com/BPSAI/<repo>/issues/<n>#issuecomment-<id>).",
)


def _unit_label(card_id: str, row_key: str) -> str:
    """One coverage unit, naming its row only when the card_id has more than one."""
    return f"{card_id}{f' [{row_key}]' if row_key else ''}"


def _print_report(report: TranscribeRunReport) -> None:
    console.print(
        f"[cyan]transcribe coverage:[/cyan] {len(report.produced)} produced / "
        f"{len(report.eligible)} eligible"
    )
    if report.empty:
        console.print(
            f"[red]![/red] {len(report.empty)} row(s) returned a transcript with "
            f"no content and remain uncovered:"
        )
        for card_id, row_key in report.empty:
            console.print(f"  [red]-[/red] {_unit_label(card_id, row_key)}")
    if report.missing:
        console.print(
            f"[red]![/red] {len(report.missing)} eligible row(s) have no "
            f"transcript (operator-attended AAI spend required):"
        )
        for card_id, row_key in sorted(report.missing):
            console.print(f"  [red]-[/red] {_unit_label(card_id, row_key)}")
    for (card_id, row_key), error in report.failed:
        console.print(f"  [red]x[/red] {_unit_label(card_id, row_key)}: {error}")


def _live_transcribe_fn(path: Path, *, multichannel: bool) -> TranscriptResult:
    return client.transcribe_file(path, multichannel=multichannel)


def _resumed_transcribe_fn(job_id: str) -> TranscribeFn:
    """Poll the existing ``job_id`` instead of uploading and submitting."""

    def fn(path: Path, *, multichannel: bool) -> TranscriptResult:
        return client.resume_transcript(job_id)

    return fn


def _no_probe(path: Path) -> bool:
    """Resume never probes; the result reports the multichannel the job ran with.

    A redo never probes either: the card's doubled transcript already proves its
    channels carry one signal, and a level probe can read noise on one channel
    as a stereo image, so a redo always sends mono."""
    return False


def _budget_or_exit(budget_usd: float | None) -> spend.TranscribeBudget:
    """The cap for a paid run; exits 2 if there is none that can be enforced."""
    try:
        return spend.budget_for(budget_usd)
    except spend.BudgetOptionError as exc:
        console.print(f"[red]error:[/red] --cost-cap-usd (--budget-usd): {exc}")
        raise typer.Exit(code=2) from exc


def _gate_paid_run(approval: str | None, cap_usd: float | None) -> str:
    """Refuse (exit 2) a new paid job without a valid approval, a usable cap, and
    a key whose source allows that cap; returns that source. Runs before any
    upload or submit."""
    try:
        check_paid_run(approval, cap_usd, "env")  # approval and cap, before any key read
        source = _wire.api_key_with_source()[1]
        check_paid_run(approval, cap_usd, source)
    except PaidRunRefusedError as exc:
        console.print(f"[red]error:[/red] {console_text(str(exc))}")
        raise typer.Exit(code=2) from exc
    except ApiKeyMissingError as exc:
        console.print(f"[red]error:[/red] {console_text(str(exc))}")
        raise typer.Exit(code=2) from exc
    return source


def _run_live_smoke(
    items: list[EligibleItem],
    audio_dir: Path | None,
    out: Path,
    card_id: str,
    resume_job_id: str | None = None,
    budget: spend.TranscribeBudget | None = None,
    redo: bool = False,
) -> None:
    """Transcribe a single card (the smoke target) via the live AAI client, or
    finish an already-created job when ``resume_job_id`` is given. A new job is
    metered against ``budget``; finishing one that exists sends no audio."""
    if audio_dir is None:
        console.print("[red]error:[/red] --live-smoke reads source audio; pass --audio-dir.")
        raise typer.Exit(code=2)
    scoped = [i for i in items if i.card_id == card_id]
    if not scoped:
        console.print(f"[red]error:[/red] {card_id!r} is not an eligible AUD row.")
        raise typer.Exit(code=2)

    def run() -> TranscribeRunReport:
        return run_transcribe(
            scoped, audio_dir, out,
            transcribe_fn=_resumed_transcribe_fn(resume_job_id) if resume_job_id
            else _live_transcribe_fn,
            probe_fn=_no_probe if resume_job_id or redo else probe.is_stereo,
            budget=budget, duration_fn=probe.audio_duration_s,
        )

    if not redo:
        report = run()
    else:
        try:
            report, old, restored = redo_run(
                card_id, out, repo_root(), run, lambda r: r.stopped is None and r.ok,
            )
        except RedoRefusedError as exc:
            console.print(f"[red]refusing to redo {card_id}:[/red] {console_text(str(exc))}")
            raise typer.Exit(code=2) from exc
        verb = "restored" if restored else "moved"
        console.print(f"superseded {card_id}: old sidecar files {verb} via {old}")
    console.print(
        f"[green]✔[/green] live-smoke wrote {len(report.produced)} row(s) for {card_id}"
    )
    _print_report(report)
    if budget is not None:
        console.print(
            f"AssemblyAI spend: ${report.spent_usd:.4f} of the ${budget.cap_usd:.2f} cap "
            f"(audio duration at ${spend.USD_PER_AUDIO_HOUR:.2f}/h)"
        )
    if report.stopped is not None:
        console.print(f"[red]BUDGET[/red]: {console_text(report.stopped)}")
        raise typer.Exit(code=2)
    if not report.ok:
        raise typer.Exit(code=1)


def _check_flags(redo: bool, live_smoke: str | None, resume_job_id: str | None) -> None:
    """Flag combinations that are usage errors; exits 2. ``--redo-channel-duplicated``
    needs ``--live-smoke`` and a fresh (paid) run."""
    if resume_job_id is not None and not _wire.is_valid_job_id(resume_job_id):
        console.print(
            "[red]error:[/red] --resume-job-id must be an opaque id matching "
            "[A-Za-z0-9_-]{8,128}."
        )
        raise typer.Exit(code=2)
    if resume_job_id and not live_smoke:
        console.print("[red]error:[/red] --resume-job-id requires --live-smoke <card_id>.")
        raise typer.Exit(code=2)
    if redo and not live_smoke:
        console.print("[red]error:[/red] --redo-channel-duplicated requires --live-smoke <card_id>.")
        raise typer.Exit(code=2)
    if redo and resume_job_id:
        console.print("[red]error:[/red] --redo-channel-duplicated cannot be combined with --resume-job-id.")
        raise typer.Exit(code=2)


@transcribe_app.command("run")
def transcribe_run(
    manifest: Path = _OPT_MANIFEST,
    release_date: str = _OPT_RELEASE_DATE,
    audio_dir: Path = _OPT_AUDIO_DIR,
    out: Path = _OPT_OUT,
    live_smoke: str = _OPT_LIVE_SMOKE,
    resume_job_id: str = _OPT_RESUME_JOB_ID,
    budget_usd: float = _OPT_BUDGET,
    approval: str = _OPT_APPROVAL,
    redo_channel_duplicated: bool = _OPT_REDO,
) -> None:
    """Preflight coverage (default) or a single-card live smoke (``--live-smoke``).

    Default: no spend — reports eligible-vs-produced and exits non-zero on a
    shortfall so a release gate can block on uncovered AUD content.

    ``--resume-job-id <id>`` (only with ``--live-smoke``) recovers a job whose
    submit timed out: it polls that existing transcript instead of uploading
    and submitting again, then writes the same sidecars.

    A new paid job (``--live-smoke`` without ``--resume-job-id``) needs
    ``--approval`` and ``--cost-cap-usd`` (alias ``--budget-usd``); the key comes
    from the keyring, then ``ASSEMBLYAI_API_KEY``. A refusal exits 2 before any
    upload or submit. The preflight and ``--resume-job-id`` need neither flag.

    ``--redo-channel-duplicated`` (only with ``--live-smoke``) replaces a card's
    channel-duplicated transcript when the narrow conditions hold; see its help.
    """
    _check_flags(redo_channel_duplicated, live_smoke, resume_job_id)
    # Uploading and submitting is paid; polling a job that exists is not.
    budget = _budget_or_exit(budget_usd) if live_smoke and not resume_job_id else None
    paid = (approval, _gate_paid_run(approval, budget_usd)) if budget is not None else None
    m = load_manifest(manifest)
    items = select_eligible(m, release_date)
    out_dir = out or settings.ocr_dir

    if live_smoke:
        try:
            _run_live_smoke(items, audio_dir, out_dir, live_smoke, resume_job_id, budget,
                            redo_channel_duplicated)
        finally:  # a run that sent anything is recorded, whatever its exit code
            if budget is not None and paid is not None:
                record_transcribe_spend(live_smoke, budget, *paid)
        return

    report = preflight_coverage(items, out_dir)
    _print_report(report)
    if not report.ok:
        raise typer.Exit(code=1)


@transcribe_app.command("repage")
def transcribe_repage(
    card: str = typer.Option(..., "--card", help="Card ID to re-paginate"),
    out: Path = _OPT_OUT,
    force: bool = typer.Option(
        False, "--force",
        help="Re-paginate even though pages.json or a find already cites this card's pages.",
    ),
) -> None:
    """Re-paginate an existing transcript sidecar using smaller page sizes.

    Reads the stored utterances from the sidecar and rewrites pages.jsonl with
    the new pagination. Idempotent: running twice produces the same result.
    Updates meta.json with the new page_count and per-row page counts.

    Page numbers are citation anchors, so this refuses a card whose pages
    are already in the committed pages.json or cited by a find, unless
    ``--force`` is given.
    """
    out_dir = out or settings.ocr_dir
    anchors = [] if force else citation_anchors(card, repo_root())
    if anchors:
        console.print(f"[red]refusing to re-page {card}: its page numbers are already cited[/red]")
        for anchor in anchors:
            console.print(f"  {anchor}")
        console.print("Re-paging moves those anchors. Pass --force to do it anyway.")
        raise typer.Exit(code=2)
    skipped = repaginate_sidecar(out_dir, card)
    if skipped:
        console.print(f"[yellow]skipped[/yellow] ({skipped}): {card}")
        return
    console.print(f"[green]✔[/green] re-paged {card}")
