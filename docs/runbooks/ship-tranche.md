---
description: Drive a detected war.gov tranche through the operated release, deterministically
argument-hint: [<csv_sha256>]  (omit to use the newest open tranche-detected issue)
---

# Ship Tranche

The turnkey document-release driver. Runs the dialed-in sequence with a hard
**verify-before-spend** engine gate so the Release-4 fumble (stale env →
tesseract-primary, download-concurrency 4 mistaken for OCR, skipped curate,
stale model) cannot recur. Two human gates only: **approval** and **deploy**.

## Input
$ARGUMENTS

## Preconditions
- Run from `pursue-index/` on a release branch. Do NOT load credentials yet:
  the operator's credential file is sourced after the approval step (step 3).
  Details of that file live in the private ops runbook.
- The operated config is non-negotiable: OCR `--engine llm-dots` (Sonnet 4.6, dots
  content-filter backstop) at `--concurrency 48 --page-concurrency 48`. tesseract/surya/auto are retired.
- Each spending stage runs in its own memory scope (no budget carryover between stages).
- **Fresh worktree setup.** A new `git worktree` shares nothing with the checkout
  it came from, and a shared virtualenv's editable install imports the *other*
  checkout's `pursue_index`, so the gates would test the wrong code. Once per
  worktree:
  1. A worktree-local virtualenv, outside the worktree:
     ```
     python3 -m venv /tmp/pursue-venv-<name>
     /tmp/pursue-venv-<name>/bin/pip install --require-hashes --no-deps -r requirements-ship.txt
     /tmp/pursue-venv-<name>/bin/pip install --no-deps -e .
     ```
     `requirements-ship.txt` pins every dependency of the ship-ready extras
     (`[tool.pursue.ship]` in `pyproject.toml`) with hashes; regenerate it with
     `make ship-lock` when those change.
     Then run every gate with `make ship-ready PYTHON=/tmp/pursue-venv-<name>/bin/python`.
  2. `cd web && npm ci`, once. Without it the astro build fails with `astro: not found`.
  3. **No `PYTHONPATH` at all.** Do not prefix `PYTHONPATH=src` on any command: it
     leaks into the test subprocesses, which build stub checkouts. `make ship-ready`
     now refuses to start when it is set, and when `pursue_index` imports from
     anywhere but this checkout's `src/pursue_index`.
  4. `INTERMEDIATES_LABEL` is the real tag this release gets, for example `v1.8.1`;
     never the `vX.Y.Z` placeholder (it is refused). A label also requires
     `PURSUE_DATA_ROOT`, the data root the archive is packed from.

## Workflow

1. **Resolve the tranche.** If `$ARGUMENTS` is a sha, use it. Else take the newest
   open issue carrying the `tranche-detected` label that was filed by the poll bot:
   `gh issue list --state open --label tranche-detected --author "app/github-actions" --limit 1 --json number,title,body`.
   Never select by free-text title search (the repo is public; anyone can file a
   look-alike issue). Extract the sha and set `SHA` from it, then validate
   IMMEDIATELY, before any other use:
   ```
   printf '%s' "$SHA" | grep -Eq '^[0-9a-f]{64}$' || { echo "bad SHA"; exit 1; }
   ```
   `SHA` must match `^[0-9a-f]{64}$`. On mismatch, STOP — do not run any later step.
   Every later expansion of `SHA` is double-quoted.
2. **Load the already-computed diff (no recompute).** Read the diff from
   `data/tranche-diffs/tranche-diff-"${SHA:0:12}".md` (+ the `.json`) and the poll
   verdict. The poll's snapshot job commits that receipt, with the byte verdicts,
   alongside the machine-readable record `data/tranche-ready/"${SHA:0:12}".json`. Inspect the worklist header to confirm CSV SHA and source URL (byte-provenance).
   Summarize: verdict, added/removed/field-only/new-columns, the scoped
   work-list, and the `~$` estimate. Do NOT re-fetch bytes.
3. **Approval (automated).** `pursue ingest approve --tranche "$SHA" --note "automated"` runs the TOCTOU re-audit. A tranche whose diff carries a rename or quarantine that needs a ruling stops here for the operator.
   Only now load the operator's credential file (the private operations checkout
   holds it; see the private ops runbook): `set -a; source "$OPERATOR_ENV_FILE"; set +a`.
4. **VERIFY-BEFORE-SPEND (the guard).** Before any OCR, confirm the operated
   methodology + the 3-tier storage contract, or REFUSE:
   ```
   pursue storage verify   # NAS + main R2 (pursue-pdfs) configured; backup R2 (pursue-pdfs-backup) warn-only
   pursue ingest run --tranche "$SHA" --from-diff --dry-run   # scope + WRITES data/ingest-worklist.txt, no spend
   python scripts/ship_preflight_ocr.py --engine llm-dots --concurrency 48   # same values as step 6; key present
   ```
   If the preflight fails (engine not llm-dots/llm, concurrency < 8, or no key), STOP and fix — do not spend.
   `pursue storage verify` exits non-zero if the NAS or main R2 tier is
   unconfigured. A missing backup R2 tier prints a `WARN:` line and exits 0: the
   backup archive does not gate shipping. Read its WARN/WARNING lines;
   backup-tier caveats are documented in the private ops runbook.
   The `--from-diff --dry-run` step MATERIALIZES `data/ingest-worklist.txt` for
   the detected tranche (credential-free, no spend) so the OCR step below runs on
   the RIGHT card set — do not skip it (Codex #101 P1).
5. **Promote:** `pursue ingest run --tranche "$SHA"` (deterministic, no spend). Does
   NOT rewrite the worklist — step 4's dry-run already wrote it for this tranche.
   It refuses (exit 5) before promoting anything when `PURSUE_DATA_ROOT` is unset
   or not a directory, because the poster/thumb builders it runs after
   promotion read the data root.
   It also does **not** download: it prints the remaining pipeline and exits.
5b. **Download the bytes** (deterministic, no LLM spend — a separate stage, easy to
   miss because step 5 looks like it ingested):
   ```
   pursue download run --manifest data/manifests/latest.json --worklist data/ingest-worklist.txt
   ```
   Confirm `download.summary downloaded=N total=N` with N = the scoped count.
   After download completes, build PDF thumbnails:
   ```
   python scripts/build_pdf_thumbs.py
   ```
5c. **A/V cards (auto-fetched bytes).** war.gov never publishes direct links
   for `VID`/`AUD`, so those cards land with `asset_url=None`. They will NOT
   appear in the worklist and are invisible to every step below — check for
   them explicitly, then fetch:
   ```
   pursue av-fetch run --manifest data/manifests/latest.json \
       --release-date "<M/D/YY>" --staging-dir <dir> --dry-run   # scope preview, no fetch
   pursue av-fetch run --manifest data/manifests/latest.json \
       --release-date "<M/D/YY>" --staging-dir <dir>             # the fetch; exits non-zero on any shortfall
   python scripts/ingest_release_videos.py --release-date "<M/D/YY>" \
       --desktop <dir> --env "$OPERATOR_ENV_FILE" \
       --source-label "war.gov/release_NN (DVIDS videos)" --dry-run
   ```
   `av-fetch run` resolves each card's DOD asset URL from its `/video/<id>`
   page (VID and AUD alike) and downloads directly — same
   Chrome-impersonation client as war.gov, no operator download step. Its
   `--staging-dir` output is exactly what `--desktop` already consumes,
   unchanged. If `av-fetch run` can't reach an asset (CDN block, transport
   error), it reports the card and exits non-zero — fall back to an operator
   download into the same `--staging-dir` for the missing card_ids only. The
   `ingest_release_videos.py --dry-run` maps cards→files by DOD asset id;
   require `matched = N / 0 cards-without-file / 0 files-without-card` before
   the real run (drop `--dry-run`). Stages to NAS + R2 (`archive/<sha>.mp4` +
   `<card_id>.mp4` pointer) and appends a registry row. Then
   `scripts/build_video_posters.py`.
5d. **Transcribe audio (A/V cards with audio):**
    After A/V fetch, run the verify-before-spend coverage check for the tranche:
    ```
    pursue transcribe run --manifest data/manifests/latest.json --release-date <tranche release date>
    ```
    This is a preflight only: it lists eligible AUD rows against produced transcripts,
    makes no AssemblyAI call, and exits non-zero on a coverage shortfall. The bulk
    transcription pass is operator-attended (see the private ops runbook); use
    `--live-smoke <card_id> --budget-usd <usd>` to smoke-test a single card; the cap
    is required, and a file whose duration would pass it is not sent. Transcript sidecars land
    under the OCR data root next to each card's other sidecars.
6. **OCR (the spend):** `pursue ocr run --manifest data/manifests/latest.json --worklist data/ingest-worklist.txt --engine llm-dots --concurrency 48 --page-concurrency 48 --force --budget-usd "$OCR_BUDGET_USD"`.
   `--budget-usd` is this stage's hard cost cap, and a paid engine is refused without
   it. At the cap no more requests are sent, unfinished cards are marked failed and keep
   their previous rows, and the command prints `BUDGET EXCEEDED` and exits 2. Re-run to
   resume: finished pages come from the cache and cost nothing.
   **On a re-run, pass what is left of the allowance, not the same figure again.** The cap
   covers one run and knows nothing of earlier ones. Every run ends by printing
   `OCR pass summary — $X`, also when it fails or is interrupted. What is left is the
   allowance minus the `$X` of every run so far: with $20 allowed and runs of $12.3456 and
   $3.1000, pass `--budget-usd 4.55`. Count a run that died without printing the line at its
   full cap. If nothing is left, stop and get a new allowance first.
   Pages the content filter blocks are charged once; later runs read them with dots.mocr
   without sending them. `--retry-refused` sends them again, under the cap; leave it off when
   resuming, or the same pages are paid for again. A new model or prompt also sends them.
   **Read the first log lines and confirm `engine=llm-dots` / `model=claude-sonnet-4-6` — kill immediately on `auto`/`tesseract`.**
   `--concurrency` is how many cards are open; `--page-concurrency` (default 16, or
   `PURSUE_PAGE_CONCURRENCY`) is how many pages are in flight across them. The first
   response logs `anthropic.rate_limits.first`; lower the page limit if the run is
   throttled constantly. `pursue clean run` takes the same option.
   Note `ocr.start_all` reports `pdf_cards=N` — N counts **PDF cards only**.
   `IMG` cards are not OCR'd here; they are covered by the vision path at embed.
   Each spending stage runs in its own memory scope; do not reuse the same process.
7. **PDF r2-mirror + verify (after OCR):** the curate clean-qc judge
   renders page images from the NAS-local `r2-mirror/archive/<pdf_sha256>.pdf`.
   A normal ingest uploads PDFs to R2 but does NOT stage that local copy (the
   Release-4 gap → silent `missing_page_image`). Stage them, then gate:
   ```
   pursue storage mirror-pdfs  --worklist data/ingest-worklist.txt   # idempotent, sha-verified copy
   pursue storage verify-mirror --worklist data/ingest-worklist.txt  # fail-fast; exits non-zero if any missing
   pursue storage mirror-images --worklist data/ingest-worklist.txt  # IMG cards: images/ -> archive/<sha>.<ext>, sha-verified vs the registry
   pursue storage verify-image-mirror --worklist data/ingest-worklist.txt  # fail-fast; exits non-zero if any missing or mismatched
   ```
   `mirror-pdfs` is a no-op for already-mirrored cards. If `verify-mirror`
   fails, STOP — do not run clean-qc until every in-scope PDF card resolves its
   `r2-mirror/archive/<sha>.pdf`, or the judge produces silent misses. The same
   STOP rule applies to `verify-image-mirror` (every in-scope IMG card must
   resolve its `r2-mirror/archive/<sha>.<ext>`); `mirror-images` never
   overwrites and never writes on a sha mismatch, so a failure there is a real
   data problem to investigate, not to force.
   The first run after the image stage lands should use `--all-image-cards`
   instead of `--worklist` to backfill existing image cards (operator-attended).
   Both commands print a `[scope] …` line when the worklist contains non-PDF
   cards (`IMG`/`VID`/`AUD` have no PDF and are excluded by design). Scoping
   fails closed — an unknown card or one with no `asset_type` stays gated. If
   the skipped count is anything other than the tranche's non-PDF cards, STOP.
8. **Vision preflight (after OCR):** IMG-card assets, genuinely image-only PDF pages (zero base OCR)
   and videos with no text carry no searchable text until our own vision pass describes them; embed
   reads those descriptions from `web/src/data/image-observations/<card_id>.json`.
   - **Verify-before-spend preflight (no API calls):**
     ```
     pursue vision run --manifest data/manifests/latest.json --worklist data/ingest-worklist.txt
     ```
     Prints `vision coverage: P produced / E eligible` and **exits non-zero on
     any shortfall** (eligible items with no sidecar). This is safe in CI and
     for anyone — it never spends. Run it first; the missing list is the exact
     backfill worklist.
     A video with no text counts as four keyframe items. The preflight ends
     with an itemised cost estimate for whatever is outstanding, and for each
     kind of item it prints **two numbers, never blended**:
     - `expected $X (from N runs, list rates; $lo-$hi)`, with its
       `expected_basis` and `history_n`: what the run should cost at list
       prices, the median of the last runs of that kind times the items, with
       the 10th-90th percentile as the interval. It reads
       `{data_root}/logs/cost-records.jsonl` (a missing file is no history).
       With fewer than 3 usable runs the basis is `prior` (a formula of 1,600
       input and 575 output tokens per video keyframe, 800 for the other kinds,
       at list prices, with a 0.5x-2x interval) and the line adds
       `probe first: 3 item(s)`.
     - `cap $Y (hard stop, ceiling rates)`: the worst case at the ceiling rates
       `--budget-usd` is metered at. It is what the run may book, not a forecast.
   - **Probe first.** A capped run (`--live`) whose basis is `prior` describes
     the first 3 pending items of that kind, measures each call's cost from its
     reported usage, then prints the full-run estimate (`expected_basis probe`)
     before it continues. The probe goes through the same cap as the rest. If no
     probe item reported usage, the run stops before the rest. There is no
     `--no-probe`: a run on a prior always probes.
   - **Every capped run leaves a cost record.** Each `--live` (and confirmed
     `--redescribe`) run appends one `cost-record/v1` line per kind to
     `{data_root}/logs/cost-records.jsonl`: the estimate made before it, the
     metered token counts, and the cost at list and metered rates. A count the
     responses never reported is `null`, never `0`, and the billed cost is
     `null`. That history is what the next preview's `expected` reads. It is
     separate from the spend ledger, which is unchanged.
   - **`--redescribe` preflight** compares the top of the expected interval
     (`expected_hi`, at list rates) **converted to the meter's rates** with
     `--budget-usd`, because the cap charges at the ceiling rates, not list. It
     prints both: `expected high $X at list = $Y at the meter's rates vs
     --budget-usd $Z`, and refuses when $Y exceeds $Z. Not the cap, not the midpoint.
   - **The spend is operator-attended and never automatic.** `--live-smoke
     <card_id>` examines one image or document card via the pinned vision model
     (`claude-opus-4-8`, a code constant) and writes its sidecar: the smoke that
     proves the generator before any bulk run. `--run` is the attended bulk
     pass over images and image-only pages. Neither has a cap, so neither
     describes a video: `--live-smoke` refuses one and `--run` skips them, says
     so, and exits non-zero while any is undescribed. CI **never** passes
     either, and none of this is wired into `ship-tranche`'s automated path.
   - **Videos need the capped path:** `--live --budget-usd <usd> --confirm-live`,
     which is refused under CI. A failed call is charged against the cap at its
     worst-case cost, a content-filter block included, except a call the API
     turned away unread (429, 529, 401, 403, 404, 413, or a 400 that is not a
     filter block), which is not billed and costs nothing.
   - **An interrupted run can simply be repeated.** Each description is saved
     and listed in `index.json` as it is made, so only the rest is paid for. A
     run refuses to start if the index or one of its cards' sidecars is
     unreadable, and names the file; restore it from git. If a file cannot be
     written (a full disk, for example), the run stops before its next call and
     names the file and the error; fix that, then repeat the run.
   - **One live run at a time per output folder.** A second one stops before any
     call and names the lock file (`.vision-run.lock`) and the pid holding it.
     The lock ends with the process, so a leftover file never needs deleting.
   - **A replaced clip is described again.** Each keyframe records the sha256 of
     its clip. If the registry now names another clip, or no sha256 was
     recorded, the preflight counts the video as undescribed and the capped path
     pays for its frames again. The old text stays until the first new frame is
     saved, then moves to the sidecar's `superseded_passes`.
   - **Videos stay apart from the reviewed images.** A video's sidecar has
     `kind: "video-keyframes"` and `reviewed: false`, and the card goes in the
     index's `video_card_ids`, not `card_ids`. The site calls it
     machine-written, not yet reviewed. Never add a video to
     `data/vision-review-record.json`; it covers images only, and a test
     refuses one. A run also refuses to put both kinds in one sidecar.
   - Re-run the preflight after backfilling; it must reach `produced ⊇ eligible`
     (exit 0) before embed, or those image-only pages embed with no text.
9. **Clean, then QC — two stages, both required.**
   a. **Clean (pursue-index, Haiku):** clean-qc consumes `pages_cleaned.jsonl`,
      which OCR does not produce. Skip this and clean-qc aborts with a
      *`pages_cleaned.jsonl` not found … PURSUE_DATA_ROOT points at the wrong
      mount* error, which misdescribes the cause.
      ```
      pursue clean run --manifest data/manifests/latest.json --cards <PDF card ids> --budget-usd 8.0
      ```
      **The default `--budget-usd` is `8.0`,** the per-tranche spend ceiling.
      Pass PDF card ids only.
   b. **QC (clean-QC stage, Sonnet vision judge):** Run and publish must be chained
      so publish never follows a failed run:
      ```
      curate clean-qc run --cards <PDF card ids> && curate publish clean-qc --version <N>
      ```
      **`--judge-all` is the default:** judge every page, not rules-first.
      To opt out and run rules-first only, pass `--rules-first`.
      An 81-page sample proved **51% of pages carry real issues the rules
      tier does not catch**. Sanity check against a prior release: sidecar rows
      should be ~100% judged with a `judge-ok` / `operator-review` mix,
      never 100% `no-corrections`. Typical spend ≈ $0.024/page, but the
      run refuses to start unless its cap covers the padded worst case,
      $0.14/page (`PER_PAGE_JUDGE_COST_USD`). Size the cap from that worst
      case, not from the typical figure: set `--budget-usd` (or
      `--hard-cap-usd`) to at least `n_pages × $0.14`, and check it with
      `estimate_run_cost_usd(n_pages)` from `curate.clean_qc.budget`
      before the run.
      To spot-check one page's raw OCR beside its cleaned text and provenance before publishing:
      ```
      python scripts/spotcheck_view.py <card_id> <page>
      ```
      After `curate publish` completes, copy the bundle to the web checkout:
      ```
      make bundle-copy
      ```
      This stages the clean-QC bundle to `web/public/data/clean-qc-bundle.json`
      for the release build.
10. **Embed:** `pursue embed run --manifest data/manifests/latest.json --worklist data/ingest-worklist.txt` (voyage-3, re-embeds changed pages).
    It also embeds any manifest card whose vectors were not built from its current
    text, such as one an interrupted run left behind. Step 4's dry run lists those
    under `embed only`. Run this step even when the work-list is empty.
    If the embed store has to be restored, restore its `index.json` and `vectors.bin`
    only together, from the same backup: the embed run and the publish builds refuse a
    pair whose vectors do not match the index's record.
11. **GEO discovery refresh (LS1.4):** `python scripts/build_llms_txt.py` — regenerates
    the `## Cards` sections + provenance line of `web/public/llms.txt` and
    `llms-full.txt` from the promoted manifest. Must run BEFORE `make ship-ready`:
    these live in `web/public/`, so the build copies whatever is on disk. Verify
    with `python scripts/build_llms_txt.py --check` (release-gate step 4b runs the
    same check, so skipping this reds the PR).
12. **Ship-ready gate:** `make ship-ready INTERMEDIATES_LABEL=vX.Y.Z` (substitute the real tag, e.g. `v1.8.1`, never the literal `vX.Y.Z`; the tag this
    release will get; `PURSUE_DATA_ROOT` set). Confirm astro built (~pages) and `cd web && npm run test` all-green. (Note: `make test` runs pytest under the .venv only if activated — validate the web tests explicitly.)
    ship-ready first records the commit it builds with. It refuses uncommitted
    code (`src`, `scripts`, `web/scripts`, the site code under `web/src`, the site
    build config, `Makefile`, `pyproject.toml`), gitignored files there other
    than bytecode caches, and a
    HEAD that is not on `origin/main`, so build on a branch cut from a fresh
    `origin/main` and commit the release only after this step. After the last data
    write it stamps `data/build-stamp.json` with that commit, then verifies the
    stamp, including that the commit is on `origin/main`.
    With `INTERMEDIATES_LABEL`, it also packs the intermediates archive into
    `$PURSUE_DATA_ROOT/release-assets/vX.Y.Z/` after `rebuild-derivatives` and the
    site build, rebuild-checks it, and pins its sha256 in the stamp
    (see `docs/intermediates.md`).
    The OCR-input freshness gate warns and counts cards with no recorded OCR input sha and fails only above `OCR_MAX_UNVERIFIABLE` (Makefile default 5 = the measured 0 on 2026-11-21 + 5): after clearing unverifiable cards, lower the default to the new count + a small margin, or pass `make ship-ready OCR_MAX_UNVERIFIABLE=N`.
    `rebuild-derivatives` (inside ship-ready) now rebuilds the DERIVED SITE
    PAYLOADS per tranche — embed index, video posters, atlas layout (atlas
    last; it needs the `.[build-tools]` extra installed in the venv or it
    fails loudly, which is correct). Read each builder's coverage line: the
    embed index must contain every embed-eligible card of the tranche
    (eligibility = at least one page with non-empty text), poster coverage
    must equal the manifest's distinct A/V card count, and a poster
    regenerates automatically when a card's registry byte sha changed. The
    coverage gate test enforces this in CI; a red there means a payload
    would ship stale — never bypass it.
    It also re-derives the prior-release claims under `data/provenance/` for the
    new manifest and builds `web/public/data/card-provenance.json`, the panel on
    every card page. NASA NTRS results are kept for cards that did not change. If
    the `ntrs-carry` line reports NASA rows not searched yet, run
    `pursue provenance ntrs` (network; it searches only new or changed cards,
    `--refresh` searches all) and rebuild.
13. **HUMAN GATE #2 — deploy.** Show the diff + build/test results. On "yes":
    commit on the tranche branch, create a PR to `main`, then merge the PR to deploy.
    (Native CF Workers Builds fire on merge; do NOT use `git push origin main`.)
    After merge, auto-fires close-tranche, registry-root, post-deploy-verify, indexnow.
    Then purge/confirm the live card count (edge cache may lag).
14. **Finds + tag:** the identification pass, then drafting, checks and publication. The pass
    runs on the merged `main` commit right after step 13, not earlier: quotes must verify
    against the page data the deployed site builds from, and the merged commit is a stable pin.
    - **14a. Identification pass (automated).** Run the identification pass (see the private
      operations runbook) pinned to the merged commit. It checks the reassembled page data against
      its recorded hash, builds the per-release coverage table (cited by a find, named in a digest,
      or neither), assigns every new card to an event in the carried-forward event index and flags
      unassigned cards, runs the cross-release text-overlap and duplicate-card-id checks, and lists
      the existing finds and digest candidates the new cards touch.
    - **14b. Rank and decide (automated).** Rank the new candidates into tiers A, B and C. Before
      any entry is drafted, check every candidate against every existing `/finds` entry and against
      the cross-tranche tables of earlier digests, and record "new entry" or "supplements `<slug>`"
      for each candidate (the coverage audit pattern: a card- and event-level overlap table with
      one decision per pair). The finds overlap gate (`finds_validator`, R7C.37) enforces it at
      build time: two entries sharing a card need a cross-link or a declared `supplements:`.
    - **14c. Auto-draft (automated).** Draft tier A and B candidates and every enrichment to the
      written finds standard. Tier C candidates are banked, not drafted, unless asked.
    - **14d. Validate (automated).** Every draft passes the finds validator, and the private
      drafting checks. A draft that fails any check is left out of the PR and is listed in the
      report with the failure.
    - **14e. Draft PR and review packet (automated).** Open one draft PR per tranche, labelled
      `editorial-review-required`. The review packet goes in the private report, not in the PR.
    - **14f. Publish (human).** Publishing is a human step: a reviewer reads the packet and merges
      the finds PR, or declines entries with a reason. Merging is never automated. Only quote-verified,
      cross-linked `/finds` are published (astro build re-validates every `<Cite>`).

    After the finds PR is merged: `git tag vX.Y.Z && gh release create vX.Y.Z --latest` (both — a tag
    alone is not the release). Then, with the release commit checked out,
    `make release-intermediates TAG=vX.Y.Z` attaches the archive packed in step 12 and its
    `SHA256SUMS`; it refuses unless the stamp at `HEAD` pins that archive. Paste the sha256 line
    it prints into the release notes.
15. **Record:** update the private operations checkout's session record + write the finds digest (see the private ops runbook).

## Metadata-only tranches (autopilot)

A tranche whose receipt shows nothing but edits to allowlisted metadata fields
(dates, description, title and other display text, agency, location, pairing
and accessibility text) on cards that already exist needs no OCR, no A/V
fetch and no spend. Step 14 runs in delta mode for such a tranche: it only reports field edits
on cards that existing finds cite, and drafts nothing. For such a tranche, steps 3-12 may run unattended:

```
pursue tranche autopilot --tranche "$SHA" --result <path outside the checkout>.json \
  --ship-python <venv outside the checkout>/bin/python
```

`--ship-python` names the interpreter that runs ship-ready: a virtualenv
installed from this checkout (`pip install --require-hashes --no-deps -r requirements-ship.txt`,
then `pip install --no-deps -e .`)
and kept outside it, so its `pursue_index` is the checkout's own
`src/pursue_index` (see 'fresh worktree setup' above). Ship-ready's first row,
`scripts/check_ship_env.py`, refuses a `PYTHONPATH` and any other
`pursue_index`, so ship-ready runs under that interpreter with no
`PYTHONPATH`, `PYTHONHOME`, `PYTHONSTARTUP` or `PYTHONUSERBASE`; every other
step keeps the autopilot's own interpreter and environment. Before any step
runs, the autopilot runs the interpreter once (`-c`, no `PYTHONPATH`) to ask
where its `pursue_index` imports from. No `--ship-python`, a path that is not
an absolute path to an executable file, or a `pursue_index` from anywhere else
stops the run with exit `40` and a message naming the fix.

It runs from a clean checkout on a release branch (never `main`) and refuses
unless every receipt bucket other than `field_only_changes` is zero and every
edited field is on the allowlist in `pursue_index.tranche_autopilot.eligibility`.
It then runs, in order: a `PURSUE_DATA_ROOT` preflight; an in-process preview
of the work-list scope (so nothing is approved for a tranche that turns out
to need OCR or A/V work); approve (skipped when `pursue ingest check` already
passes); the `--from-diff --dry-run` scope check (both work-lists must be
empty); storage verify; the OCR preflight (recorded as skipped: an
empty work-list has nothing to OCR); promote; ship-ready; one local commit
(only paths under `data/` and `web/`); and a poll freshness re-check.

Storage verify and ship-ready each run their rows of `gates/checks.yaml`
through the gate runner, `scripts/run_gates.py --surface autopilot --class all
--entry <step> --json <record>`. Ship-ready selects the same rows, in the same
order, as `make ship-ready`, including the release gate's web test rows (5c,
5d). So the web-tests step is recorded as skipped: its rows ran once, inside
ship-ready. Only the storage-verify call is given the storage credentials. A
failing `warn` row does not stop the run and is listed in the result's
`warnings`. A failing `block` row stops it with exit `30`, and the message
names the row.

The re-check fetches `main` from `BPSAI/pursue-index` over anonymous HTTPS,
with an empty temporary `HOME`. That repo is pinned and is never read from
git config; `--expected-repo owner/name` overrides it. A checkout whose
GitHub `origin` names another repo is refused. So is one whose local
`url.*.insteadOf` would rewrite the fetch URL, including an empty or blank
prefix (git treats an empty one as matching every URL). So is one with a local
or worktree `http.*` key that applies to the fetch URL: a general `http.<var>`
or a URL-scoped `http.<url>.<var>` whose URL git matches against
`https://github.com/BPSAI/pursue-index.git` (for example
`http.https://github.com/.proxy` or `.sslVerify`). Remove the key to run the
autopilot. The fetch also forces `http.sslVerify=true` and clears
`http.extraHeader`. A failed fetch fails the step closed.

Exit codes: `10` promoted and committed locally; `20` the tranche has content
work (the outcome string `refused-needs-lease` is kept for the result schema):
the autopilot does not ingest it, and the scheduler hands it to the capped
ingest lane (steps 3-12 above), which runs with no per-tranche operator
approval and stops before publish; `21` ineligible, or superseded by a newer
poll commit; `30` a gate failed (the result names the step); `40` a
precondition is missing (including the `--ship-python` interpreter); `41` the diff receipt's poll pull request has not
merged yet (nothing ran; retry once it has). The result JSON (`schemas/tranche-autopilot-result.schema.json`)
records every step with its status and duration, the commit sha, the changed
paths, and `operator_next`: the push, pull-request and merge commands, as text.

A run that stops after it started changing the checkout (the approval log,
the work-list, a promoted manifest) does not undo anything: the result lists
those tracked paths under `left_modified`. A retry runs in a fresh checkout on
a new branch, never in the stopped one.

The autopilot has no push, pull-request or merge path. **Step 13 (deploy) is
unchanged and stays a human gate**: a person reviews the commit, pushes the
branch, opens the PR and merges it. Steps 14-15 also stay attended.

## Gates (MANDATORY)
- **Deploy** (step 13) requires explicit human "yes" — it is the outward-facing, hard-to-reverse action.
  **Approval** (step 3) is automated; it stops for the operator only when a
  rename or quarantine needs a ruling. Spend is bounded by each stage's cap.
- **Never** move the OCR/embed spend or CF deploy into CI — the poll workflow's credential isolation is load-bearing.
- **Never** use `git push origin main` directly — create a PR and merge it (CF Workers Builds fire on merge).
- A headless run goes no further than the capped ingest lane (steps 3-12, each stage under its
  spend cap); it stops before step 13 (deploy) and reports. Spend over the cap stops and asks.
  Exception: a metadata-only tranche may run `pursue tranche autopilot` (see
  above) through a local commit; the deploy gate still waits for a human.
