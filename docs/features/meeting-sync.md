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
5. `meeting export <transcript_id>...` writes transcripts as markdown under
   `plans/meetings/`, independently of the review chain. It writes one section
   per completed analysis among the transcript's newest 20 analyses (each
   analysis's own status must be `completed`). Older analyses are not
   exported, and the command prints a note when a transcript has more than 20.

`meeting doctor` checks the Aurora connection and that the staging dir cannot
be committed (`--fix` appends it to the repo-root `.gitignore`). Outside a git
repository the staging check is skipped; any other git failure (or no `git`)
fails it. The advisory locks are `.paircoder/meetings/.staging.lock` and
`.paircoder/meetings/.state.lock` (POSIX only).

## Configuration

| Key | Meaning |
|---|---|
| `AURORA_API_KEY` / `meeting.api_key_env` | The `ak_live_` / `ak_test_` key comes from this env var (or the env var named by `meeting.api_key_env`). Never a literal in `config.yaml`. |
| `AURORA_API_URL` / `meeting.aurora_base_url` | Base URL; default `https://api.aurora.bpsai.app`. The env override is set by the operator (https, or http for loopback). A URL from the committed `config.yaml` must be https on `bpsai.app`, a `*.bpsai.app` subdomain, or one of the two exact Aurora App Service hosts, so a clone or PR cannot point the Bearer key at another host. |
| `meeting.a2a_workspace` | Workspace the trace-ingest leg sends to (default `bpsai-fleet`); 1-63 lowercase letters, digits or hyphens. |
| `meeting.trace_agent` | The agent identity that emits the trace. No default. It must be the operator's own allow-listed agent; `bpsai-aurora` is refused. |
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
- `plans/meetings/` exports are TRACKED by default and contain full transcript
  text. Review before committing, or add the directory to `.gitignore`.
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
