"""Submit pursue-index URLs to the Wayback Machine.

Reads a list of URLs (sitemap-xml or CLI ``--url``) and GETs each at
``https://web.archive.org/save/<url>``. The Wayback save endpoint is
the long-standing one Brewster Kahle's project has exposed for years;
calling it strict-sequentially with a 2-second delay is the operator-
friendly rate-limit posture documented at
``https://archive.org/help/wayback_api.php``. Wayback accepts both GET
and POST against the save endpoint — we use GET because it's the
conventional shape for save-page-now and keeps the script trivially
inspectable in a browser if an operator wants to dry-run it manually.

Design constraints:

* **Strict-sequential.** Wayback rate-limits hard; concurrent saves
  produce ``429`` and (rarely) a temporary block on the source IP.
  ``--delay-seconds`` defaults to 2 s; tunable.
* **Idempotent.** A small JSON history file at
  ``data/wayback-history.json`` records the last save time per URL.
  URLs saved inside the freshness window (default 24 h) are skipped.
* **Origin-aware.** Wayback rejects 404/5xx origin URLs. By default
  the script HEADs each origin URL first and skips non-2xx/3xx URLs
  so the Wayback queue doesn't fill with dead pointers. Bypass with
  ``--skip-origin-check`` (e.g., archiving a known-removed URL).
* **No-op when no inputs.** If the sitemap has zero URLs or every URL
  is fresh, the script exits 0 with a one-line message.
* **DoS posture.** ``--max-urls`` caps the plan length (default 1000)
  so a runaway / attacker-controlled sitemap can't pin the Wayback
  queue.

The Wayback save endpoint itself returns 200 on accept; per-URL
failures (429, timeout, bot challenge, 404) are surfaced as GH Actions
``::warning::`` annotations but do **not** mark the run as failed —
exit 1 is reserved for catastrophic failure (unreadable history file
post-recovery, etc.). The next scheduled run picks the URL up again
once its freshness window expires.

History is persisted per accepted save: after each status-200 save the
merged history is rewritten atomically, so a run that is cancelled or
dies mid-plan keeps every save it already made. Failed saves write
nothing. The run ends with a one-line summary of totals (attempted,
accepted, status 0 for network error/timeout, other HTTP statuses by
code), printed even when the run is interrupted.

This script is intentionally tiny and pure-stdlib (only ``urllib`` /
``http.client``) so it can run on the ``ubuntu-latest`` GitHub runner
without ``pip install``.

Exit codes:
  0  — normal completion, including per-URL save failures
  1  — the root sitemap was not read, for any reason (network error after
       bounded retries, HTTP error, missing file, off-origin redirect, over
       the size cap, not UTF-8, not valid XML); ``::error::`` line printed
  1  — every child sitemap was refused (off-origin, oversize, not UTF-8, bad
       XML, unreadable), or the URL list is empty only because of refusals
       (``::error::`` line printed); when direct page URLs passed the origin
       check they are saved first and history is written, then the run exits
       1 and the ``::error::`` line (printed last) names how many were saved
  1  — every page URL in the sitemap was off its origin, so all were dropped
       before any request (``::error::`` line printed); explicit ``--url``
       arguments are never origin-filtered
  1  — a remote ``--sitemap`` given as plain ``http://`` (refused)
"""

from __future__ import annotations

import argparse
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from _wayback_annotations import escape_command as esc
from _wayback_backoff import (
    FAST_FAILURE_SECONDS,
    backoff_seconds,
    stop_warning,
)
from _wayback_cli import build_parser
from _wayback_helpers import (
    apply_max_urls_cap,
    build_plan,
    build_save_url,
    should_skip_origin_status,
)
from _wayback_history import format_summary as _format_summary
from _wayback_history import load_history, save_history
from _wayback_identity import USER_AGENT
from _wayback_sitemap import Collected, collect_or_exit

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HISTORY = _REPO_ROOT / "data" / "wayback-history.json"
DEFAULT_SITEMAP = _REPO_ROOT / "web" / "dist" / "sitemap-index.xml"
DEFAULT_DELAY_SECONDS = 2.0
DEFAULT_WINDOW_HOURS = 24
DEFAULT_MAX_URLS = 1000
SAVE_TIMEOUT_SECONDS = 120
ORIGIN_HEAD_TIMEOUT_SECONDS = 10

# --- network ---------------------------------------------------------


def _submit_save(save_url: str, *, timeout: float = SAVE_TIMEOUT_SECONDS) -> int:
    """GET the Wayback save endpoint. Returns HTTP status code (0 on network err)."""
    req = urllib.request.Request(
        save_url, method="GET", headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (urllib.error.URLError, TimeoutError):
        return 0


def _head_origin_status(
    url: str, *, timeout: float = ORIGIN_HEAD_TIMEOUT_SECONDS
) -> int:
    """HEAD the origin URL to determine if it's worth saving.

    Returns the integer status code, or 0 on network error. A 0 is
    treated as "skip" by callers — better to defer than to fire a
    Wayback save against a host that's currently flaky.
    """
    req = urllib.request.Request(
        url, method="HEAD", headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (urllib.error.URLError, TimeoutError):
        return 0


def _filter_dead_origins(
    plan: list[str], *, skip_origin_check: bool
) -> list[str]:
    """Drop URLs whose origin HEAD returns 4xx/5xx.

    Wires ``should_skip_origin_status`` into the plan so dead
    pointers never reach the Wayback queue. ``--skip-origin-check``
    bypasses this for cases where the operator wants to archive a
    known-removed URL (race: capture in Wayback before it's also
    expunged there).
    """
    if skip_origin_check:
        return plan
    keep: list[str] = []
    for url in plan:
        status = _head_origin_status(url)
        if status == 0:
            # Network error HEADing — defer rather than fire a save.
            print(
                f"::warning::wayback-save: origin HEAD failed for {esc(url)}; "
                "deferring to next run"
            )
            continue
        if should_skip_origin_status(status):
            print(
                f"::warning::wayback-save: origin status {status} for {esc(url)}; "
                "skipping Wayback save"
            )
            continue
        keep.append(url)
    return keep


def _run_plan(
    plan: list[str],
    *,
    delay_seconds: float,
    history: dict[str, datetime] | None = None,
    history_path: Path | None = None,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> dict[str, datetime]:
    """Submit each URL in ``plan``. Returns the new-history dict.

    When ``history`` and ``history_path`` are given, each accepted save
    is merged into ``history`` and written atomically right away, so a
    cancelled or crashed run keeps every save it already made. Failed
    saves write nothing.

    Per-URL failures are surfaced as ``::warning::`` GH Actions
    annotations (so the operator sees them in the run summary) but do
    not cause exit 1 — Wayback's 429 is recoverable on the next run
    and dropping the workflow on a single throttled URL would lose
    the partial-success history. See H3.

    A totals line is printed in a ``finally`` so it also appears when the
    run is interrupted; the interrupt itself still propagates.

    A save that fails in under ``FAST_FAILURE_SECONDS`` is a fast
    failure: a growing backoff is slept before the next request, and
    after ``MAX_CONSECUTIVE_FAST_FAILURES`` in a row, or after
    ``MAX_CONSECUTIVE_FAILURES`` failures of any kind in a row, the plan stops
    early. ``sleep`` and ``clock`` are injectable for tests.
    """
    sleep = sleep or time.sleep
    clock = clock or time.monotonic
    fast_streak = 0
    fail_streak = 0
    new_history: dict[str, datetime] = {}
    statuses: Counter[int] = Counter()
    try:
        for i, url in enumerate(plan):
            if i > 0:
                sleep(delay_seconds)
            save_url = build_save_url(url)
            started = clock()
            status = _submit_save(save_url)
            elapsed = clock() - started
            statuses[status] += 1
            if status == 200:
                new_history[url] = datetime.now(UTC)
                if history is not None and history_path is not None:
                    history[url] = new_history[url]
                    save_history(history_path, history)
                print(f"[wayback-save] OK  {esc(url)}")
                fast_streak = 0
                fail_streak = 0
            else:
                print(
                    f"::warning::wayback-save: {esc(url)} returned status {status} "
                    "(will retry on next scheduled run)"
                )
                fast_streak = fast_streak + 1 if elapsed < FAST_FAILURE_SECONDS else 0
                fail_streak += 1
                skipped = len(plan) - i - 1
                stop = stop_warning(fast_streak, fail_streak, skipped, len(plan))
                if stop is not None:
                    if skipped:
                        print(stop)
                    break
                if fast_streak and i < len(plan) - 1:
                    sleep(backoff_seconds(fast_streak))
    finally:
        print(_format_summary(sum(statuses.values()), statuses[200], statuses))
    return new_history


def _build_parser() -> argparse.ArgumentParser:
    return build_parser(
        __doc__,
        sitemap=str(DEFAULT_SITEMAP),
        history=DEFAULT_HISTORY,
        delay=DEFAULT_DELAY_SECONDS,
        window_hours=DEFAULT_WINDOW_HOURS,
        max_urls=DEFAULT_MAX_URLS,
    )


def deferred_failure_line(head: str, count: int, *, dry_run: bool) -> str:
    """Final ``::error::`` line for a deferred failure, naming the saved count."""
    tail = "would have been saved" if dry_run else "were still saved before failing the run"
    return f"{head}; {count} page URL(s) {tail}"


def _main_with_args(args: argparse.Namespace) -> int:
    """Entry point taking parsed args — exposed for integration tests."""
    # The one place the Namespace is unpacked for collection; ``sitemap_origin``
    # may be absent on a hand-built Namespace, where ``None`` means the default.
    collected = collect_or_exit(
        args.sitemap, getattr(args, "sitemap_origin", None), args.url
    )
    if isinstance(collected, int):
        return collected
    rc, count = _run_collected(args, collected)
    head = collected.deferred_error
    if head is None:
        return rc
    print(deferred_failure_line(head, count, dry_run=args.dry_run))
    return 1


def _run_collected(args: argparse.Namespace, collected: Collected) -> tuple[int, int]:
    """Plan and save; return the exit code and the saved (or planned) count."""
    urls = collected.urls
    if not urls:
        print("[wayback-save] no URLs to consider; exit 0")
        return 0, 0

    history = load_history(args.history)
    now = datetime.now(UTC)
    window = timedelta(hours=args.window_hours)
    plan = build_plan(urls, history=history, now=now, window=window)
    plan, cap_warning = apply_max_urls_cap(plan, max_urls=args.max_urls)
    if cap_warning is not None:
        print(cap_warning)
    print(
        f"[wayback-save] {len(urls)} urls; "
        f"{len(plan)} stale (>{args.window_hours}h); "
        f"{len(urls) - len(plan)} skipped fresh or capped"
        + (
            f"; {collected.dropped_pages} off-origin page URL(s) dropped"
            if collected.dropped_pages
            else ""
        )
    )

    if args.dry_run:
        for url in plan:
            print(f"[wayback-save] PLAN {esc(url)}")
        return 0, len(plan)
    if not plan:
        return 0, 0

    plan = _filter_dead_origins(plan, skip_origin_check=args.skip_origin_check)
    if not plan:
        save_history(args.history, history)
        return 0, 0

    new_history = _run_plan(
        plan,
        delay_seconds=args.delay_seconds,
        history=history,
        history_path=args.history,
    )
    history.update(new_history)
    save_history(args.history, history)
    return 0, len(new_history)


def main() -> int:
    args = _build_parser().parse_args()
    return _main_with_args(args)


if __name__ == "__main__":
    raise SystemExit(main())
