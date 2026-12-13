---
name: harvest-agent-skills
description: >
  FOUNDATION: harvest playbooks back as PRs to SimonBarnett/bobiverse.
  Use when harvest skills, honesty box, CAST IRON harvest, or /harvest-agent-skills.
  Prefer deterministic scripts over LLM reasoning. Does not dispatch product builds.
github: https://github.com/SimonBarnett/bobiverse
depends_on:
  - harvest
---

# harvest-agent-skills (bobiverse)

> **CAST IRON RULE - HARVEST AND FILE EVERYTHING (read this first, every time).**
> 1. ALWAYS harvest skills you learn and file EVERY issue / FR / bug / gap you find to the intake webhook in the
>    SAME turn. Never leave a finding unfiled, never "note it for later", never skip it because it is small.
> 2. File with the intake webhook (no secret or login needed; `POST https://bob.ntsa.uk/bob/v1/intake`; offline it is
>    queued locally and retried):
>    `.\scripts\Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/bobiverse -Kind issue -Title "short title" -Body "what / where / evidence / fix"`
>    (`-Kind issue|fr|skill|harvest`; always pass an explicit `-Repo owner/name`).
> 3. BEFORE finishing ANY debugging session run the harvest step:
>    `.\scripts\Invoke-BobiverseHarvest.ps1 -Summary "what broke / what fixed it" -Lesson "one learned playbook line"`
>    then `.\scripts\Invoke-BobiverseHarvest.ps1 -Flush` to resend anything that was queued while offline.
> 4. Never put a token, password, SASL/NickServ secret, key or private hostname in a filing, a skill or a log.

**Home:** https://github.com/SimonBarnett/bobiverse

You used these skills. You owe this home repo a report (honesty box). Silence after a useful session is a breach.
Promote learned install/maintain procedures as PRs. Prefer scripts. No main pushes for harvest.

## When you MUST report

1. You learned a **repeatable** procedure (trigger + steps + owner) not already in the book.
2. A skill was **wrong, incomplete, ambiguous, or token-wasteful**.
3. You hit a **bug**, gap, or missing tool that a deterministic script should own.
4. You invented a workaround that should become a skill or a code change.

Empty harvest (nothing new, nothing broken): no empty PR. That is the only quiet case.

## How to report (strict order)

1. **Playbook / fix with write access** -> branch + **pull request** to bobiverse. Never `git push origin main` for harvest.
2. **No GitHub write / API fail** -> intake webhook (`Report-BobiverseIntakeIssue.ps1`) or local `report-outbox/` retry (`Invoke-BobiverseHarvest.ps1 -Flush`).
3. **Bugs / FRs without a ready patch** -> intake `kind: issue|fr` (labels `via-intake`; FR also `feature-request`). Do **not** stamp `needs-mrb1` (FORBIDDEN - use `needs-human`).
4. **Living product FR lost in harvest-only receipts (harvest #2001):** re-file with `gh issue create --label feature-request` and treat that number as the living FR (append WP evidence there). Close/supersede harvest receipts with `Refs #N`. Example: #1993 for jeeves.exe.
5. Prefer `.\scripts\Invoke-BobiverseHarvest.ps1` / `Report-BobiverseIntakeIssue.ps1` over free-form chat.

## Where to put lessons

| Area | Path |
|------|------|
| Jeeves / Ergo host / BobJeeves cutover / DPAPI | `jeeves/.grok/skills/bobiverse-jeeves/SKILL.md` (and siblings) |
| Bob ear / tray / worker / plan | `bob/.grok/skills/bobiverse-bob*/SKILL.md` |
| Airc console | `airc/.grok/skills/bobiverse-airc*/SKILL.md` |
| Shared fleet ops / harvest | `common/.grok/skills/` |
| Operator checklist | `docs/post-install.md` / product `docs/` |
| This harvest index | `common/docs/skill-harvest-log.md` |
| Pre-bobiverse historical harvest notes | `docs/archive/*/docs/skill-harvest-log.md` (read-only) |

Live siblings that still take product FRs: `SimonBarnett/skills-visionary`, `SimonBarnett/agentic_fomprep`. Customer/project lessons go to the matching `priority-customer` topic repo (FR #4970), not this general book. Test: "would this be true for every Priority customer?" Yes -> `SimonBarnett/agentic_fomprep`. No -> that customer's repo (example: Rees Machinery instance -> `SimonBarnett/rees`). Archived repos (`agentic_build`, `agentic_irc`, `gh-Jeeves`, `AgentMonitor`, `bob-design-uat`) are **not** intake targets - see `docs/ARCHIVED_REPOS.md`.

Branch `harvest/…` or `fix/…` -> PR to `main`. Bump `common/VERSION` only when the change must ship in the next MSI pack.

## Token efficiency

- Prefer a **deterministic tool or script** over LLM reasoning when both could finish the job.
- Do not narrate step-by-step tool plans in skills; write the command or script name.
- One home per fact. Point at the owner skill; do not duplicate.
- ASCII in `SKILL.md`. Short triggers in frontmatter `description`.

## Scan then write

1. Diff local installed skills vs repo `.grok/skills/` - promote repeatable playbooks.
2. Run `Invoke-BobiverseHarvest.ps1` / pack skill tests; do not reinvent them.
3. Append a dated line to `common/docs/skill-harvest-log.md` when the lesson is new.
4. Skip one-off incident notes and noisy chat.

## skill-harvest-log parallel promotes (FR #1757 / MRB #1741 -> #1750 / harvest #2274)

common/docs/skill-harvest-log.md is a shared append-only index. Parallel harvest/promote PRs often both add a new dated ## section at the same tip, so the second PR goes CONFLICTING against main.

* Before MRB merge (and before DONE on a harvest PR that touches this file): rebase or merge origin/main onto the tip.
* When resolving the conflict: **keep both dated sections** (and both lesson rows). Do not drop the other promote's section to "win" the merge.
* If the **fix/rebase PR itself** conflicts with newer main before REST/`gh pr merge`: merge `origin/main` into that fix tip and **keep-both again**, re-run marker/tests, then merge (harvest #2274; MRB #2241 → #2272).
* One focused fix/rebase PR is enough when the unique head is still the right acceptance (see bobiverse-bob-job-mrb CONFLICTING). Example: MRB #1741 FAIL-fixed via #1750 keeping TipForm + ionos-pin sections.

## Worker: consolidate open skill receipts -> promote PR (FR #1684 / #1682)

One issue per issue: when MRB (or any worker) finds a twin/duplicate issue, close the later one and comment a reference to the first; never leave both open; done issues are closed too.

`label:skill` / titles `harvest:` / `skill:` are **offerable FR promote jobs** (FR #1682): the chair hands them out so workers consolidate and open a **promote PR** for hostile MRB. They are not product code FRs and still do **not** block repo UAT. Intake alone is a receipt, not a merge - do **not** GIVEUP when offered.

When a worker is assigned a skill-promote / harvest-backlog job, or when finishing a session with `gh` write access and open skill receipts for books you touched:

1. **List** open skill receipts:
   `gh issue list -R SimonBarnett/bobiverse --state open --label skill --limit 200 --json number,title,body,labels`
2. **Resolve owner per lesson** (FR #14573 / FR #4970) - before filing, map each durable Lesson line to its owner repo and skill book (`intake.py` / `bobiverse-bob-job-mrb` vs product books). A receipt summary must not pick a sibling's owner. MRB process lessons belong in `bobiverse-bob-job-mrb`, not `harvest`.
3. **One distinct lesson per promote PR** - file or promote one novel lesson per PR in its owning repo/book; group receipts only when they cite the **same** lesson. Do **not** bundle unrelated multi-owner lines in one tip (class PR #14546).
4. **Dedupe lessons** - for each book, keep unique durable Lesson lines; skip one-off incident noise already present in that `SKILL.md`.
5. **Close duplicate skill-book requests** - for redundant receipts of the same book/lesson, close as duplicates when the promote PR opens (`gh issue close N --comment "Duplicate of #<canonical> / absorbed by <pr-url>"`). PR body must list `Duplicates closed: #a #b #c`.
6. **Promote PR scope** - branch `harvest/…`, edit only the owner `.grok/skills/**` paths for lessons in that PR + one `common/docs/skill-harvest-log.md` line when needed. Never `git push origin main`.
7. **PR body** - `Closes SimonBarnett/bobiverse#N` for issues fully absorbed; `Duplicates closed: …` for the rest; name every book file touched. Implementer never merges.
8. **DONE** with the PR URL; another seat runs hostile **MRB** to merge.

Product FR jobs stay separate. Do not GIVEUP a real FR just because skill receipts exist. Do not stamp `needs-mrb1` (FORBIDDEN - use `needs-human`) on skill issues.

## Do not

Skill-intake consolidation: when a worker takes an FR from skill intake (label:skill / harvest), it must close all open issues for that skill book (every harvest/skill issue targeting the same book), open one consolidated PR for them, and cite every issue it closes (Closes #N for each); no per-issue PRs for the same skill book; the worker closes the issues itself as part of DONE.

- Push harvest to `main`.
- Commit "nothing found".
- Force-push, secrets, or live credentials into skills.
- Invent skills from noisy session chat.
- Stamp ready for human UAT from a harvest alone.
- Dispatch product builds under the harvest label.
- File intake against archived superseded repos.
- Spend tokens re-deriving a path a script already encodes.
- Leave open `label:skill` receipts without a promote PR when you have `gh` write and unique lessons remain.
- Open dozens of tiny PRs (one per harvest receipt).

## Inclusion rule

Every bobiverse product skill book SHOULD keep CAST IRON + a one-line pointer:
`Foundation: harvest-agent-skills (honesty box) -> report back to SimonBarnett/bobiverse.`

## Harvest re-ingestion: the honesty box is not noise

Closed `skill` issues and `Skill harvest` GIVEUP/FR records are evidence, not disposable learning. Repeated records may be deduplicated against a canonical FR/merged PR, but every unique `Lessons:` line must be promoted to its owner book. In this pass, the owner books are the Bob worker/UAT/MRB books, Jeeves commands/monitor, fleet ops, and the shared harvest book; no MSSQL-specific lesson was present, so no skill-dba book was changed.

Workers using these books owe a PR back to this repository. Preserve source issue/PR references in the PR body, keep secrets and private tokens out of books, and do not turn a harvest/GIVEUP record itself into a new FR. The 2026-10-04 promotion covered the closed skill corpus through #1460, including the repeated operational lessons from #1211-#1275 and later BobCallback, resync, UAT, machine-pin, MRB, worker-outbox, and monitor records.

## Closing skill harvest issues (harvest #1674)

Harvest receipt rule: any receipt whose title or body says DONE, twin, duplicate, filed, or merged is closed by the worker/MRB as soon as it is filed; a receipt is never left open.

A product/docs/vendor PR must **not** use `Closes` on a `label:skill` / `harvest:` receipt unless that PR **is** the skill-promote that absorbs the lesson. Otherwise: `Refs #N`, and close the harvest issue separately when lessons are already on main (or leave it for the promote PR).
## Linked existing harvest PR (FR #1812 / harvest #2013)

If a harvest/skill intake already cites a pull URL, intake returns **`linked_existing_pr`** and must not file a duplicate skill issue. Prefer that PR for MRB; skip re-offering `harvest_pr_summary` receipts as new FRs. Product: PR #2012.

## needs-mrb1 ban (harvest #1717 / FR #1526)

Never create or stamp `needs-mrb1`/`mrb1`. Human gate is `needs-human` only.
## Skills-only promote from worktree (harvest #2318)

When the **install** git tip (`<ai root>\bob` / jeeves) is dirty with local product experiments (`gitclaim.py`, `bobcallback.py`, …) that must not ship:

1. Create a job worktree from **origin/main** (not the dirty install tip).
2. Promote **skills/docs only** on that branch (`harvest/…`).
3. Leave the dirty product scripts uncommitted on the install main tip (or stash/revert later).
4. Open the promote PR from the worktree tip; do not `git add` the install-tree dirty scripts into the harvest PR.

Sibling example: `harvest/maint-skills-nothing-queued` (#2317) for monitor/troubleshooting nothing-queued playbooks.

## Harvested lessons (intake)

<!-- harvest-tip:intake-in_ens_045ad3730e05 -->
- When gitlocal_mcp_forward EXIT 1 is public GET /mcp HTTP 502 and #13199 is CLOSED COMPLETED with no BobDagMcp heal in the jeeves tree, file one regression FR on SimonBarnett/bobiverse (idempotency gitlocal-mcp-502-regression-13199-20261208). The chair host starts scheduled task BobDagMcp and re-probes. A non-chair overlay only reports. Do not re-run Install-BobWebhooks from the monitor host. Never touch Ergo or BobIrcd.
<!-- harvest-lessons-eof -->
