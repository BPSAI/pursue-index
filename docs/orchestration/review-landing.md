# The landing predicate

The landing predicate. Binds every session that lands a PR — human or agent, any tier. §1–§2 are the rule; §3–§6 are fleet policy that an orchestrating instance may extend in its own `docs/orchestration/` copy, which must cite this file and may not weaken §1–§2.

---

## 1. The predicate

A code PR may merge when **all** of these hold:

1. **Native review has run on the final head** — `bpsai-pair review pr <N>`, executed from the
   **target repo's** working directory (the tool infers the repo from cwd), with stdout captured to
   a file. Full finding bodies exist only on stdout; `.paircoder/reviews/findings.jsonl` is a
   titles-only index. Reviewing the diff inline in the session is a violation of the review
   contract.
2. **Every P-level finding is dispositioned** — see §2.
3. **Zero unanswered external-reviewer threads on the final head sha.** Each root thread from the
   review connector has an in-thread reply carrying the fix commit and its evidence, or a reasoned
   won't-fix. **"The reviewer ran" is not the gate**; an answered-thread count on the *final* head
   is.
4. **CI green on that same head**, not on an ancestor.

Mechanical form: `bpsai-pair pr merge-guard-check --pr N` and `bpsai-pair pr merge N` check only part of these conditions (the review-state and thread legs); CI green on the head and the §2 disposition table are not verified by them and stay yours to confirm, as does branch protection. `bpsai-pair review pr N` runs the native review.

A native review on the head is a non-empty review body bound to the head; a reply is not a review.

A head that moves after the predicate was evaluated invalidates it. Re-evaluate; do not carry a
verdict forward across a push.

**Verify from a fresh fetch before concluding a commit or history is missing.** `git fetch`, then
`git merge-base --is-ancestor <sha> <branch>`. A worktree or checkout created before the last push
has a stale ref, so "not in my `git log`" means "not in my stale ref", not "gone". A false "history
was force-pushed / work was lost" report sends people chasing nothing — and if it is banked in agent
memory it outlives the session that wrote it, so correct the memory too, not just the reply.

## 2. Finding disposition — no silent tech debt

**Every P-level finding is resolved in the PR, P2 included.** A finding may be left unresolved only
when it is a genuine zero-impact nit, or there is a **significant, concretely stated reason**, and
that reason is written on the PR.

Record the outcome as a disposition table in the PR's round summary:

```markdown
| Finding | Source | Disposition |
|---|---|---|
| <one line> | native P1 / connector P2 / … | Fixed in <sha> + test, or Stated reason: <why> |
```

Two exception patterns that recur and are accepted when stated:

- **Payload files** (`.claude/**` re-pinned by `bpsai-pair upgrade`): a local fix is overwritten, so
  route it upstream instead of editing in the consuming repo.
- **Documented design trade-offs**, where two review rounds pull in opposite directions. Pick one,
  write the reason into the code or test module itself so the next round reads it, and say so.

## Fleet policy (defaults; an orchestrator may extend)

## 3. Reviewer rationing — the seat is a budget

With no orchestrator (solo, or Team without the Computer package), you are the orchestrator; the defaults below apply.

The external review connector is a **metered account seat**, not a free check.

- 🔴 **Never write the connector's mention literally** — in a PR comment, a commit message, an issue
  body or a summary. The connector fires on the literal string **anywhere in any comment**, and every
  occurrence is an attempt against the seat. In prose, write **"an explicit review request"**.
- **One request per PR, made on the final head**, by the orchestrating session — not per fix round.
- **Driver PRs open as DRAFT.** The orchestrator flips a PR ready **once**, after native-review
  remediation. The seat follows the PR author and toggling does not move the cost.
- The account limit's **reset cadence is undocumented**. Treat exhaustion as a stop, not a retry
  loop: when the reviewer is unavailable, the predicate is *pending*, never *waived*.

**The Codex fallback review is a substitute, not a waiver.** When the connector's latest response on
the final head is a quota refusal, `bpsai-pair pr request-review --pr <N> --auto-fallback` (or
`bpsai-pair review codex <N>` directly) runs a fallback review on that head. It counts toward the
external-review leg only under a live `merge_gate: warn` loosening, and only when the fallback
marker, its receipt and the quota notice all bind to the **same** head sha — a refusal or a
fallback on an earlier push does not carry forward. Every P-level finding it raises is dispositioned
per §2 and every thread it opens is answered in-thread, exactly as for the connector. Under
`merge_gate: enforce` it never satisfies the review leg in v1; there, the leg stays pending until
the connector reviews the head.

## 4. Tail discipline — when to stop reviewing

With no orchestrator, you are the orchestrator; the defaults below apply.

- **Stop** when a round produces no new P-level findings, or after **two consecutive no-change
  rounds**.
- **Round 4 on one PR is a redesign signal, not a polish signal.** Fold what remains into the owning
  epic or a tracking issue and stop iterating.
- If reviews keep flagging the same mechanism from opposite directions, the **structure** is wrong,
  not the parameters. Change the shape; don't tune it again.
- Every landing brief carries explicit wall-clock, turn and spend caps.

## 5. CI spend

With no orchestrator, you are the orchestrator; the defaults below apply.

CI spend is a material cost and should be optimized. The following practices help keep it under control:

- **Batch fixes per review round and push once per round** — never per fix.
- Every workflow declares a **concurrency group with `cancel-in-progress`**.
- **Never `gh run rerun`** to pull a base-branch fix into a PR: rerun reuses the original merge ref.
  Push a merge-from-base instead.
- Heavy suites belong on the self-hosted runner; adopt the labels once the org runner group admits
  the repo.

## 6. Who does which part

With no orchestrator, you are the orchestrator and also the driver; the defaults below apply.

The orchestrating session keeps: reading findings, **deciding** dispositions, ruling on contradictory
findings, filing issues, the single review request, the ready-flip, and the merge.

**Clear the request.** A review posted for someone who asked for it is also submitted as a formal
review — `bpsai-pair gh pr review <N> --approve|--request-changes|--comment --body-file <f>
--audience <a>` — because only a formal review clears GitHub's review-requested flag and sets
`reviewDecision`, which is what the requester scans to confirm every request was answered.

The fix loop itself — apply, test, reply in threads, summarize — is **dispatched to a right-sized
driver agent** when one is available. With no other driver available, the same session runs the loop itself. Where a separate driver exists, an orchestrator that runs its own fix rounds
spends the context its judgement needs on work a driver does better.
