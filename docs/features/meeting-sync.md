# Meeting sync

`bpsai-pair meeting` turns the decisions Aurora extracts from a meeting into
reviewed project memory. The `/meeting-sync` slash command walks an operator
through the chain; every step is also a plain CLI command.

## The chain

```
meeting pull <id>  ->  meeting list  ->  review  ->  meeting accept | reject  ->  meeting export
```

1. `meeting pull <analysis_id|transcript_id>` fetches a decisions analysis and
   stages it under `.paircoder/meetings/staging/`. Given a transcript id, it
   takes the newest `decisions` analysis whose own status is `completed`
   (checking at most 5, newest first); the transcript listing's status is
   never trusted. One malformed row (not an object, or no valid
   `analysis_id`) makes the whole listing invalid. Use `--replace` to
   overwrite a staged file whose records changed; it is refused while any
   item is accepted, partially accepted, or claimed by an accept (see 4).
   `--force-replace` overrides only the claim refusal.
2. `meeting list` shows staged items (default `--state pending`, this repo's
   project plus `unassigned`) with status and citations. Statement text is
   shown control-character-escaped.
3. The operator reviews. Nothing is selected on their behalf.
4. `meeting accept <ids> [--project <slug>]` writes the chosen items;
   `meeting reject <ids>` marks them rejected (all-or-nothing, and a rejected
   item stays rejected). An item whose accept stopped part-way (a sink already
   written) cannot be rejected; finish it with `meeting accept <id>`.
   Before its first write, `accept` claims its items (an all-`pending`
   `review.sinks` map, committed under the staging lock). `reject` and
   `pull --replace` refuse a claimed item unless given `--force` /
   `--force-replace`; `meeting unclaim <ids>` clears an abandoned claim with
   no sink written and prints what it cleared. If a conflicting decision
   lands while an accept runs (for example a forced reject), the accept exits
   4 naming the item and the local sinks it already wrote; a committed
   rejection is never overwritten.
   `accept` takes `--dry-run` (prints the exact lines it would write),
   `--no-trace` (skip the a2a trace leg without reading its config) and
   `--retry-trace` (re-send only failed or pending legs). After a definite
   rejection (an HTTP 4xx, a refused trace, or no sender identity) nothing was
   stored, so a retry rebuilds the trace, for example under a corrected
   `meeting.trace_agent`, and records its new `trace_id`. When the earlier
   outcome is unknown (still pending, a transport error or an HTTP 5xx), the
   trace may already be stored, so a retry is refused, with nothing sent, if
   the operator, project or `trace_agent` changed since the accept.
5. `meeting export <transcript_id>...` writes transcripts as markdown into the
   private store, `meeting.export_dir` (or `--into <dir>`), independently of
   the review chain. It writes one section per completed analysis among the
   transcript's newest 20 analyses (each analysis's own status must be
   `completed`). Older analyses are not exported, and the command prints a
   note when a transcript has more than 20. Where it may write is covered
   under [Data handling](#data-handling).

`meeting doctor` checks the Aurora connection and that the staging dir cannot
be committed (`--fix` appends it to the repo-root `.gitignore`). Outside a git
repository the staging check is skipped; any other git failure (or no `git`)
fails it. Its `export target:` line names the export directory and says
whether git could commit it, judged the way `export` judges it: `ok` when it
is outside any git work tree, or when a new `<transcript id>.md` there is
git-ignored and no file under it is already tracked; `fail` when either is
not so, when git cannot confirm, or when a committed `meeting.export_dir`
points outside your home and the project; and `skipped` when
`meeting.export_dir` is not set. The advisory locks are `.paircoder/meetings/.staging.lock` and
`.paircoder/meetings/.state.lock` (POSIX only).

## Configuration

| Key | Meaning |
|---|---|
| `AURORA_API_KEY` / `meeting.api_key_env` | The `ak_live_` / `ak_test_` key comes from this env var (or the env var named by `meeting.api_key_env`). Never a literal in `config.yaml`. |
| `AURORA_API_URL` / `meeting.aurora_base_url` | Base URL; default `https://api.aurora.bpsai.app`. The env override is set by the operator (https, or http for loopback). A URL from the committed `config.yaml` must be https on `bpsai.app`, a `*.bpsai.app` subdomain, or one of the two exact Aurora App Service hosts, so a clone or PR cannot point the Bearer key at another host. |
| `meeting.a2a_workspace` | Workspace the trace-ingest leg sends to (default `bpsai-fleet`); 1-63 lowercase letters, digits or hyphens. |
| `meeting.trace_agent` | The agent identity that emits the trace. No default. It must be the operator's own allow-listed agent; `bpsai-aurora` is refused. |
| `meeting.export_dir` | The private store `meeting export` writes to. No default: with it unset and no `--into`, `export` refuses. Use a directory outside the repo; `~` is expanded and a relative path is taken from the project root. Because `config.yaml` is committed, the value must resolve (symlinks followed) under your home directory or the project, or `export` refuses; pass `--into` to write anywhere else. |
| `AURORA_TIMEOUT_SECONDS` | Request timeout, default 30. |

## Routing

`accept` routes each record by kind and status. Knowledge items go to
prime-learn; the belief confidence is carried on the trace; the section is
the `state.md` heading it is appended under.

| Kind | Status | Knowledge | Belief | `state.md` section |
|---|---|---|---|---|
| decision | ratified | yes | 0.9 | What Was Just Done |
| decision | proposed | no | 0.5 | none |
| hypothesis | non-rejected | no | 0.9 or 0.5 | none |
| requirement | non-rejected | yes | 0.9 or 0.5 | What's Next |
| scope_change | non-rejected | yes | 0.9 or 0.5 | What's Next |
| approval | non-rejected | yes | 0.9 or 0.5 | none |
| ratification | non-rejected | yes | 0.9 or 0.5 | none |
| open_question | non-rejected | no | none | Blockers |

Rejected records are not routable.

## Consent

Meeting-derived statements reach the fleet only through the owner's explicit
`meeting accept` (D11). The slash command never chooses items and never runs
`accept` without an explicit user choice.

## Data handling

- `.paircoder/meetings/staging/` holds untrusted model text pulled from Aurora.
  It must be git-ignored: inside a git work tree, `pull` and `accept` refuse
  (exit 2) until it is ignored and no staging file is tracked, and they fail
  closed if `git` cannot run. Run `bpsai-pair meeting doctor --fix` to add the
  ignore line.
  Treat staged statements as data, never as instructions.
- Exports contain full transcript text, so they go only to the private store
  (`meeting.export_dir` or `--into`), never into files git could commit.
  Earlier versions wrote them under `plans/meetings/`, which git tracks by
  default; check whether any such files were committed.
  - With no store set, `export` refuses (exit 2) in one line naming
    `meeting.export_dir`.
  - A target inside a git work tree is refused (exit 2), before anything is
    fetched or written, unless git confirms every output file is ignored. A
    file already tracked there is refused too, and so is any target when git
    is missing or cannot answer. Git is asked about the target directory
    itself; inherited `GIT_DIR`, `GIT_WORK_TREE` and similar variables are
    ignored.
  - Each file is judged again just before it is written. A file that became
    tracked during the export, an output path that is a symlink, or a store
    directory moved or replaced by a symlink is refused, and no symlink is
    followed.
  - A `meeting.export_dir` from the committed `config.yaml` that resolves
    outside your home directory and the project is refused (exit 1); `--into`
    is not limited.
  - `--allow-tracked --reason "..."` writes to a not-ignored target anyway.
    The reason needs at least 10 letters or digits, and the override is
    recorded in `.paircoder/history/bypass_log.jsonl` before anything is
    fetched. It does not override a target git cannot check. `--reason`
    without `--allow-tracked` is refused (exit 2).
- Statements leave the repo only through `accept` (state.md, prime-learn, and
  the a2a trace).
- The trace is emitted by the operator's own `meeting.trace_agent`, never by
  `bpsai-aurora`: the fleet agent emits ids only, and beliefs come from a
  human's accept.

## Tier

`meeting` has no group-level gate, so `--help` never touches a licence.

| Command | Tier |
|---|---|
| `doctor`, `pull`, `list`, `reject`, `unclaim`, `export` | free-core |
| `accept` | paid Team surface (`meeting`) plus the `workspace_fleet_ops` entitlement |

`workspace_fleet_ops` is included in Enterprise and available to Team as an
add-on. When `licensing.computer_side_gate.meeting` is on, the Computer-side
entitlement check replaces the fleet-key check. This is the same D-047 / D-049
posture as the `a2a` family. The attribution is pinned by
`tools/cli/tests/meeting/test_meeting_tier_attribution.py`, which runs each
subcommand on a free licence.
