# Payload overlay

The payload overlay keeps a change you made to a shipped payload file alive
across `bpsai-pair upgrade` runs. Without it, `upgrade` rewrites every managed
file under `.claude/` back to the version it ships, so a local edit to, say, a
hook script is lost on the next upgrade. The overlay gives that change a
recorded home: you place your version of the file in `.claude/overlay/`, record
who approved it and which upstream version it was approved against, and
`upgrade` applies your file on top of the vendored one on every run.

The overlay is a straight file copy. There is no merge. Your overlay file
replaces the shipped file byte-for-byte, so it is only as current as the
approval you recorded for it.

## Scope

The overlay covers the payload subtrees that `upgrade` manages:

| Subtree | Overlay path | Shadow target |
|---------|--------------|---------------|
| hooks | `.claude/overlay/hooks/<file>` | `.claude/hooks/<file>` |
| agents | `.claude/overlay/agents/<file>` | `.claude/agents/<file>` |
| skills | `.claude/overlay/skills/<file>` | `.claude/skills/<file>` |
| commands | `.claude/overlay/commands/<file>` | `.claude/commands/<file>` |

Anything else is refused. In particular, `.claude/settings.json` is not
overlayable. An overlay file under a subtree that is not listed above is
refused as `unknown_subtree`. An overlay file for a path that has no shipped
counterpart is refused as `no_upstream_counterpart`. The overlay changes file
content only. To disable a hook's wiring
rather than patch its content, use the `command_intents.json` opt-out described
in the project `CLAUDE.md`.

## Layout

```
.claude/overlay/
├── OVERRIDES.yaml        # operator-authored approval records (the source of truth)
├── README.md             # two-paragraph pointer back to this doc
├── hooks/                # overlay copies of hook scripts
├── agents/
├── skills/
└── commands/
```

The `hooks/`, `agents/`, `skills/`, and `commands/` directories ship empty in
every new project, each tracked with a `.gitkeep` file, so git keeps them.

## Getting an overlay directory

Run the explicit, opt-in scaffold command:

```bash
bpsai-pair payload overlay init
```

It copies the `.claude/overlay/` scaffold into the project. It is idempotent:
if `.claude/overlay/` already exists, even partially, nothing is overwritten
and the command reports that there is nothing to do. The command writes no
audit row, because scaffolding is an operator action rather than a workflow
bypass.

`bpsai-pair upgrade` never creates `.claude/overlay/`. A project without that
directory gets no overlay behavior at all, and an `upgrade` on such a project
behaves exactly as it did before the overlay existed.

## OVERRIDES.yaml

`.claude/overlay/OVERRIDES.yaml` holds one entry per overlay file. Every field
is required except `approved_upstream_sha256` and `approved_overlay_sha256`,
which only `payload overlay approve` writes.

```yaml
overrides:
  - path: hooks/git_commit_guard_announce.py
    approved_upstream_sha256: "<64 hex characters, written by payload overlay approve>"
    approved_overlay_sha256: "<64 hex characters, written by payload overlay approve>"
    approved_by: your-github-handle
    approved_at: "2026-10-16T12:00:00Z"
    reason: "why this hook differs from upstream"
    since_version: "2.40.0"
```

| Field | Meaning |
|-------|---------|
| `path` | The overlay relpath, relative to `.claude/overlay/` (for example `hooks/guard.py`). Each path appears once. |
| `approved_upstream_sha256` | The shipped manifest's digest for this path at approval time. This is the baseline that upstream drift is measured against. Only `payload overlay approve` writes it; never hand-write it. |
| `approved_overlay_sha256` | The overlay SOURCE file's own content digest at approval time. For a hook overlay, the approval is bound to BOTH digests: if someone edits the overlay source after approval, this digest no longer matches, and the hook is refused even though `approved_upstream_sha256` is unchanged. Only `payload overlay approve` writes it; `None`/absent means unapproved for hooks. |
| `approved_by` | The handle of the person who approved the overlay. |
| `approved_at` | An ISO 8601 timestamp of the approval. |
| `reason` | Why the overlay exists. |
| `since_version` | The shipped payload version the approval was made against. |

`OVERRIDES.yaml` is the authoritative record. The approval fields are never
inferred from the overlay file itself, and the gate that decides whether a
hook overlay applies reads `OVERRIDES.yaml` and the overlay source bytes on
disk directly -- never the `.paircoder/payload-overlay.json` sidecar below,
which is a convergence mirror only.

## The project sidecar: `.paircoder/payload-overlay.json`

`upgrade` and `payload overlay approve` mirror each valid overlay entry into
`.paircoder/payload-overlay.json`:

```json
{
  "overrides": [
    {
      "path": "hooks/git_commit_guard_announce.py",
      "overlay_sha256": "<hash of the overlay file's bytes>",
      "approved_upstream_sha256": "<same value as OVERRIDES.yaml>",
      "approved_overlay_sha256": "<same value as OVERRIDES.yaml>",
      "approved_by": "your-github-handle",
      "reason": "why this hook differs from upstream",
      "since_version": "2.40.0"
    }
  ]
}
```

The sidecar is a project-local, tool-written mirror. It is not part of the
shipped payload manifest, because the manifest is generated once per release
from the cookiecutter template, and a consumer's `upgrade` has no path to write
into it. `OVERRIDES.yaml` stays the source. The sidecar is never the comparison
source for drift. Hand edits to it are overwritten on the next run.

## How upgrade applies the overlay

Overlay application happens only during `bpsai-pair upgrade`. Each run:

1. Rewrites the vendored payload tree as it normally does.
2. Validates the overlay. A schema violation refuses the whole overlay: nothing
   is written, and the run records one skipped row per offending path.
3. Copies each valid overlay file over its shadow target under `.claude/`.
4. Checks each override for upstream drift (see below) and records an audit row.

Hook overlays have one extra requirement (see "Approval scope" below for how
this differs from agents, skills, and commands). A hook overlay applies only when its approval is complete and
bound to BOTH digests: `approved_by` must be a valid handle, `approved_at`
must parse, `approved_upstream_sha256` must equal the current shipped digest
for that path, and `approved_overlay_sha256` must equal a fresh hash of the
overlay source file's current bytes. The last check closes a gap the first
three leave open: without it, editing the overlay source after approval (with
the upstream digest untouched) would get the new content applied with no
re-approval. Otherwise the run refuses only that hook, and the rest of the
overlay still applies. The refusal is logged as `refused_unapproved_hook`,
whether the cause is a missing/invalid field, a stale upstream digest, or a
content mismatch.

### What "active" means

An overlay is ACTIVE iff its shadow target's bytes on disk currently match
the overlay's own content -- the sidecar's recorded digest when the sidecar
still names the path, or (if the sidecar has lost the entry) a fresh hash of
the overlay source file itself. This is a disk-derived fact, checked fresh
every run; it is never read off the sidecar alone, and it is never decided by
comparing the shadow against the newly-vendored bytes (an ordinary shadow
that simply hasn't been re-vendored yet this run would also differ from a
fresh release, and must never be mistaken for an active overlay). A refused
overlay whose shadow was deliberately left vendored is correctly NOT active.

### Reconciling an already-active overlay

Once an overlay has been applied, its shadow target holds the overlay's
bytes on disk, independent of any one run's `OVERRIDES.yaml` read. A later
`upgrade` (or `approve`) run can discover that this already-active overlay no
longer deserves to stay applied:

- For a **hook**, its approval went stale (a new release re-vendored the
  hook), its overlay source was edited after approval (content mismatch),
  or `OVERRIDES.yaml` itself became unparsable. The run restores the
  vendored bytes and writes exactly one `refused_unapproved_hook` row naming
  the reason (`unapproved`, `approval_stale`, or `approval_content_mismatch`)
  -- the SAME run's ordinary hook gate is skipped for that path, so it is
  never logged twice.
- For **any subtree**, its overlay source file was deleted outright (an
  orphan: the tracking entry survives but nothing backs it any more). The
  run restores the vendored bytes and writes one `payload_overlay_removed`
  row. This is the only case that type is used for now -- an active hook's
  approval failure is `refused_unapproved_hook`, never `payload_overlay_removed`.

Every one of these is handled by the same chokepoint, which runs first on
every `upgrade`/`approve`, before anything else that reads or rewrites the
sidecar.

This restore does not depend on `.paircoder/payload-overlay.json` surviving:
if the sidecar is missing or corrupt, the chokepoint still finds an
already-active overlay by comparing its shadow target against the overlay
source file's own current bytes on disk. Losing the sidecar can therefore
never leave a refused hook's old overlay bytes executable, and can never
make retirement/stale-sync treat a live overlay-managed path as plain
vendored content, either.

`bpsai-pair release pin-payload` is unaffected by the overlay. It regenerates
the shipped manifest from the cookiecutter template and never materializes a
consumer tree, so it never reads or applies `.claude/overlay/`. Overlay
application is an `upgrade`-side concern only.

## Approval scope

Approval is digest-bound only for hook overlays. Agents, skills, and commands
have a schema-only check. The table states the limit per subtree:

| Subtree | Approval | Shipped file drifts after approval | Overlay source edited after approval |
|---------|----------|------------------------------------|--------------------------------------|
| `hooks/` | digest-bound: `approved_by` valid, `approved_at` parses, `approved_upstream_sha256` equals the shipped digest, and `approved_overlay_sha256` equals the overlay source's current bytes | Refused (`approval_stale`). The vendored bytes are restored and the hook does not apply. | Refused (`approval_content_mismatch`). |
| `agents/`, `skills/`, `commands/` | schema-only: a schema-clean `OVERRIDES.yaml` entry with `approved_upstream_sha256` present. Otherwise `missing_approved_upstream_sha256` refuses the overlay. `approved_overlay_sha256` is not checked. | Warning only. The overlay still applies. | Still applies. Nothing checks the edit. |

The hook refusal is logged as `refused_unapproved_hook`. Each apply of a
non-hook overlay writes a `payload_overlay_applied` or
`payload_overlay_applied_with_drift` audit row. A re-run that finds an
unchanged, non-drifted overlay already in place writes none, while a drifted
one is reported and logged every run.

Treat agent, skill, and command overlays as trusted repository content and
review them like any other commit. Note that `skills/<name>/scripts/*.py` can
execute, so a skill overlay is not inert text.

In both cases approval is self-attested. Nothing verifies who wrote
`approved_by` (the hook gate additionally checks it for handle syntax; the
other subtrees do not), so an approval records a decision. It is not an authorization boundary.

## Upstream drift and reapproval

An approval is tied to the shipped version of the file it replaced. When a
release changes that shipped file, the approved digest no longer matches the
shipped manifest, and the overlay has drifted.

Drift has a different effect per subtree (see "Approval scope" above):

- **`agents/`, `skills/`, `commands/`:** a drift warning does not stop the
  overlay. It still applies, so your file stays on disk. The run reports the
  drift, and `upgrade` writes a `payload_overlay_applied_with_drift` row
  instead of `payload_overlay_applied`. It does not clear the approval, and it
  does not re-check the overlay source's content.
- **`hooks/`:** drift is a refusal, not a warning. The approved upstream digest
  no longer matches the shipped manifest, so the hook is refused, its vendored
  bytes are restored, and the run logs `refused_unapproved_hook` with reason
  `approval_stale`. The hook stays off until you reapprove it.

To clear the warning, review the new upstream file, decide whether your overlay
still holds, and reapprove:

```bash
bpsai-pair payload overlay approve hooks/git_commit_guard_announce.py --approved-by your-github-handle
```

`approve` reads the current upstream digest from the shipped manifest, never
from the overlay-shadowed project file, which already holds your bytes. It
hashes the overlay SOURCE file's own current bytes for `approved_overlay_sha256`.
It then rewrites the path's `approved_upstream_sha256`, `approved_overlay_sha256`,
`approved_at`, and `since_version` in `OVERRIDES.yaml`, regenerates the sidecar,
and writes one `payload_overlay_approved` row recording the old and new upstream
digest. It is the only command that changes either approval digest. Ordinary
`upgrade` runs leave both fields alone, so a drift warning (or a content-mismatch
refusal) keeps appearing until someone approves.

## Upgrade report lines

On every `upgrade` run that has overlay entries, the report prints one line per
active override:

```
  Active overlay overrides:
    override: hooks/git_commit_guard_announce.py (approved_by=your-github-handle, since_version=2.40.0)
```

If a non-hook override has drifted, a WARN line follows it (a drifted hook is refused instead, see above) and names the path, the
`since_version` it was approved against, and the reapproval command. A hook
overlay also prints `hook overlay active: <path> (approved_by=..., approved_at=...)`,
and a refused hook prints `Refusing unapproved hook overlay <path>: <reason>`.

## The overrides lint

`bpsai-pair arch check-overrides` runs the overlay checks without a full
`upgrade`, so CI can gate on them:

```bash
bpsai-pair arch check-overrides . --strict
```

It reports two kinds of finding:

- **Schema violations**, one line per path: `<path>: <code>: <message>`. The
  codes are `unknown_subtree`, `no_upstream_counterpart`, `symlinked_source`,
  `symlinked_target`, `missing_overrides_entry`,
  `missing_approved_upstream_sha256`, and `missing_overrides_file`. A stray
  overlay file with no `OVERRIDES.yaml` entry is `missing_overrides_entry`.
  A file with no shipped counterpart is `no_upstream_counterpart`.
- **Drift**, one line per drifted path: `⚠ <path>: upstream changed since the
  since_version=<v> approval -- re-approve with ...`.

Without `--strict` the command is advisory and exits 0. With `--strict` it exits
1 on any violation or drift. This repository's CI runs the strict form. When
the tree is clean, it prints
`✓ No overlay schema violations or upstream drift under <path>`.

## Verifying the payload in CI

`bpsai-pair payload verify` checks that this repo's `.claude/` payload is
exactly what its pinned `bpsai-pair` release shipped. It needs only the
published package, not a paircoder checkout:

```yaml
# .github/workflows/payload-verify.yml
name: payload-verify
on: [pull_request]
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      # The `version` in .paircoder/config.yaml
      - run: pip install bpsai-pair==X.Y.Z
      - run: bpsai-pair payload verify
```

Use `bpsai-pair payload verify --strict` only if your repo has none of its own
skills, agents or hooks: `--strict` turns every `extra` file into a failure.

It compares every file under `.claude/hooks/`, `agents/`, `skills/` and
`commands/` with the release's shipped manifest, and prints one line per
finding. A `modified` or `missing` shipped file, an `unapproved-overlay` or a
`stale-overlay-approval` exits 1. An approved overlay is listed as `overlay`
and passes, and an unapproved one fails even when `upgrade` left its shadow
vendored. An approval counts only while its `approved_upstream_sha256` equals
the shipped manifest's digest for that path, for every subtree; once upstream
changes it is a `stale-overlay-approval` naming both digests, until you review
the new upstream file and run `payload overlay approve` again. Your own
skills, agents and hooks are listed as `extra` and don't fail the check; pass
`--strict` to make them fatal. `.claude/settings.json` is merged content and
is never checked.

- **Version skew.** If the installed `bpsai-pair` is not the repo's payload
  version, the command exits 2 and names both. `--allow-version-skew`
  compares anyway. Bump the CI pin in the same commit as `bpsai-pair upgrade`.
- **Stale pins.** A `bpsai-pair==X` pin in `.github/workflows/*.yml` or
  `requirements*.txt` that is older than the payload version prints as
  `stale-pin`, and `--strict` makes it fail. `bpsai-pair fleet check --upgrade
  --commit` bumps these pins inside each member's upgrade commit. A stale pin
  in `pyproject.toml` is reported too, but never bumped: update it and
  regenerate your lockfile. A file that is not valid UTF-8 is listed as
  `skipped` and is neither scanned nor rewritten.
- `--json` prints one JSON document on every exit, refusals included, with
  `status` and `exit_code`. `--repo PATH` checks another checkout.

## Audit rows

Every overlay decision is written to the bypass log through the same facility
as other audited bypasses. Query them with `--type`:

| Row type | Written when |
|----------|--------------|
| `payload_overlay_applied` | A clean, non-drifted overlay applied during `upgrade`. |
| `payload_overlay_applied_with_drift` | An overlay applied while its upstream digest has drifted. |
| `payload_overlay_skipped` | A schema violation refused the overlay. One row per offending path. |
| `refused_unapproved_hook` | A hook overlay's approval is missing/invalid, stale, or content-mismatched -- whether it was never active yet, or the reconcile chokepoint caught it already active. The reason text names the category. |
| `payload_overlay_removed` | The reconcile chokepoint restored a shadow target to vendored bytes and dropped the sidecar entry because its overlay SOURCE file (or, for a deletion, its `OVERRIDES.yaml` entry too) was gone -- the orphan case. Never used for an active hook's approval failure; that is `refused_unapproved_hook`. |
| `payload_overlay_approved` | `payload overlay approve` re-approved a path. |
| `payload_overlay_sidecar_stale` | `.paircoder/payload-overlay.json` was unreadable (corrupt, truncated, or a crafted entry) and was treated as stale rather than raising -- the sidecar rebuilds from `OVERRIDES.yaml` and disk on the next successful apply. |

```bash
bpsai-pair audit bypasses --type payload_overlay_applied
bpsai-pair audit bypasses --type payload_overlay_skipped
```

A run that refuses any entry writes only skipped rows, and applies nothing. The
init scaffold writes no row. Scaffolding is an explicit operator action, not a
bypass.

## Worked example

This walks through shadowing one hook, from a fresh project to the report line.

1. Scaffold the overlay directory:

   ```bash
   bpsai-pair payload overlay init
   ```

2. Copy the hook you want to change into the overlay, then edit the copy:

   ```bash
   cp .claude/hooks/git_commit_guard_announce.py .claude/overlay/hooks/git_commit_guard_announce.py
   ```

3. Record the entry in `.claude/overlay/OVERRIDES.yaml`, leaving out
   `approved_upstream_sha256`. `approve` fills that in:

   ```yaml
   overrides:
     - path: hooks/git_commit_guard_announce.py
       approved_by: your-github-handle
       approved_at: "2026-10-16T12:00:00Z"
       reason: "announce the commit before the guard runs"
       since_version: "2.40.0"
   ```

4. Approve the entry. This writes the upstream digest, then regenerates
   `.paircoder/payload-overlay.json`:

   ```bash
   bpsai-pair payload overlay approve hooks/git_commit_guard_announce.py --approved-by your-github-handle
   ```

5. Run the upgrade:

   ```bash
   bpsai-pair upgrade
   ```

   The report now shows the override and the hook's active line:

   ```
     Active overlay overrides:
       override: hooks/git_commit_guard_announce.py (approved_by=your-github-handle, since_version=2.40.0)
       hook overlay active: hooks/git_commit_guard_announce.py (approved_by=your-github-handle, approved_at=2026-10-16T12:00:00Z)
   ```

   If the report instead shows the WARN line, the shipped hook has changed since
   your approval. Review it and rerun step 4.

Step 3 must come before step 4, and step 4 before step 5. An overlay entry with
no `approved_upstream_sha256` is a schema violation, so `upgrade` refuses it
until `approve` has written the digest.

## Out of scope

This overlay is data. It is not a template renderer. The future template
renderer, the template-rendering work tracked in the paircoder issue tracker,
will consume the overlay's files and approvals as input. This mechanism does
not render templates, expand placeholders, or decide how a shipped file is
generated. It applies a
recorded, approved file to the vendored tree and nothing more.
