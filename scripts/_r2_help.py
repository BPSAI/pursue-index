"""The ``r2_archive_assets.py --help`` description (kept out of the entry file for its size limit)."""

from __future__ import annotations

HELP_DESCRIPTION = """Content-addressed asset archive to Cloudflare R2.

Triggered by the auto-poll workflow on detected upstream CSV change, and on later
ticks for the tranche cards still without a registry row (``--worklist``, from
``r2_archive_backlog.py``). For every card in scope with an ``asset_url``, this script:

  1. HEADs the URL to get current content-length / ETag.
  2. Compares against the most recent registry row for that
     ``card_id``. Only a HEAD whose length AND ETag both equal that row's
     skips the GET; when the HEAD carries no ETag, a length AND Last-Modified
     that both equal the row's skip it instead. The card is then counted
     ``head-unchanged (unverified)``: a HEAD never certifies bytes. Any other
     change or missing value, or a HEAD error, fetches and hashes the card.
  3. Otherwise GETs the bytes via the same curl_cffi Chrome-TLS
     impersonation path the CSV fetcher uses (war.gov sits behind
     Akamai for PDFs too). Every type is STREAMED: chunks feed the sha256
     and a temporary file, so no response body is ever held in memory.
  4. Computes ``sha256`` over the bytes. Equal to the card's LATEST registry
     row = unchanged. Anything else is a new row and drift, even when the
     sha equals an OLDER row (a revert to earlier bytes is a change).
  5. PUTs the file to BOTH:

       ``archive/<sha256>.<ext>``       — append-only, content-addressed
       ``<card_id>.<ext>``              — current-version serving path
                                          (worker/pdf.js continues to
                                          read this exact key)

  6. Appends one row to ``data/asset-bytes-registry.jsonl`` with the
     full provenance tuple (card_id, asset_url, byte_sha256,
     byte_size, archive_key, current_key, fetched_at).

What this defeats (operator-stated 2026-05-11): "decent attempt to
defeat scrapers by keeping the same file name but serving other
content." A silent same-URL-different-bytes overlay can't fool the
archive because we content-address by BYTES, not by URL. If
upstream replaces the file at the same URL with content of equal
length and similar shape, byte_sha256 changes, the new version
lands at a new archive/<sha> key, and the registry now carries two
rows for that card_id — the diff is queryable from the JSONL
without re-fetching anything.

``--full-hash`` mode (the weekly verify) skips the HEAD shortcut: every
published asset (PDF, IMG, VID, AUD) is fetched and hashed. It requires
``--max-bytes-per-run``; exceeding the budget fails the run non-zero and
names how many cards were left unhashed, never a partial run with a green
exit. A completed run appends one record to ``full-hash-runs.jsonl`` (next
to the registry, or ``--run-record``); an incomplete run writes none.

``--fail-on-drift`` (the daily and weekly gates) reads the registry itself, not
only what the run fetched: the poll lane appends new-sha rows without that flag,
so by the next run the fetched sha equals the latest row. Every row appended
since the previous complete verify run (the newest ``drift-gate-passes.jsonl``
marker a passing gate wrote, else the newest complete ``--full-hash`` record in
``full-hash-runs.jsonl``, else the last 8 days) whose sha differs from the same
card's previous row fails the run unless a ``resave-content-verified`` disposition
covers ``(card_id, new sha)``. A card's first row is net-new, never drift.

Fetch bounds: a redirect is followed only to a host of the manifest's own asset URLs or
one listed in ``data/approved-asset-hosts.json`` (``--approved-hosts``), and only over
https on the default port; each hop is logged by host. An asset past twice its last
recorded size is fetched and hashed as usual and raises a ``SIZE ALERT`` (counted as
``size_alerts=N``, never a failure); one past the absolute ceiling fails that card.

Failure modes:

  * Missing R2 credentials → ``--full-hash`` (the weekly verify), a scoped run
    (``--worklist`` / ``--tranche``) and ``--require-credentials`` (both poll-lane
    runs pass it) fail closed, exit 1. An unscoped run without that flag warns,
    skips the archive step and exits 0. ``--dry-run`` needs none.
  * Per-card fetch failures → log the URL + error, continue to the
    next card. The registry only records successful archives.
  * Same byte sha already in archive → idempotent: still upload to
    ``<card_id>.<ext>`` (current pointer) but skip the archive PUT.

``--worklist FILE`` (one card_id per line) or ``--tranche SHA12`` (the cards that
tranche's diff names; its manifest snapshot unless ``--manifest`` is given) scopes a
run to those cards, intersected with ``--asset-types``. An unknown card id or a
missing diff fails the run; neither combines with ``--full-hash``. A scoped
``--dry-run`` only lists the scoped cards and makes no request at all.

``--probation FILE`` (the backlog listing's due quarantined cards): such a card's failed fetch
is still charged by record mode but warned about, not counted as a run failure. It is read after
argument parsing (an unreadable file exits 2), needs ``--worklist``/``--tranche`` and is refused
with ``--full-hash`` (exit 2). ``--failed-out`` is written in a ``finally`` once card processing
begins, even on a crash; a card whose processing raises is charged as that card's failure (the run
continues and exits non-zero). A host off the approved list is never charged.

``--pace-seconds`` (default 1.0; 0 turns pacing off; the poll retry passes 1 explicitly) spaces
every HEAD, GET and redirect hop to the asset host.

A run-wide failure (``_r2_crash.is_run_wide``: missing or partial credentials, an unreachable endpoint, or a
``ClientError`` coded AccessDenied, InvalidAccessKeyId, SignatureDoesNotMatch, NoSuchBucket or
ExpiredToken) stops the run with exit 1 and charges no card. So does the circuit breaker: 3
consecutive crashed cards, then one probe card; if the probe succeeds the 3 are charged as card-specific
failures and the run continues, if it crashes too (4 in a row) the run stops. Why: charging them would quarantine the backlog over one outage. Fix:
repair the credentials, bucket or endpoint, or the shared bug, and re-run. Bypass: none; a single
isolated crash is still charged to its own card. A crash also drops that card's pending drift entry.

``--asset-types PDF,IMG`` restricts a run to those types (the poll lane uses it
to keep large VID/AUD fetches out of the 30-minute tick; the daily HEAD pass and
the weekly full hash cover all four). A filtered ``--full-hash`` is never recorded
as complete.

Bandwidth note: first run is ~5 GB total across the referenced assets.
Subsequent runs HEAD first and re-GET only cards whose HEAD differs from
the last registry entry; ``--full-hash`` re-GETs everything.
"""
