---
name: bobiverse-bob-job-mrb
description: >
  The single skill for MRB jobs - process diagram from Jeeves assign through ACK, vision-first tests-first hostile review and drift check, docs review, one docs or fix PR and merge to DONE; steps, evidence required, who owns what (the originating agent owns the hostile MRB).
depends_on:
  - bobiverse-bob-job-irc
---

# bobiverse bob - MRB job (hostile review)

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
> 5. **CAST IRON FR #9906 - Never set GIT_ASKPASS to echo GH_TOKEN / GITHUB_TOKEN / `gh auth token`.**
>    HTTPS push during harvest-lesson conflict folds must use `GH_TOKEN` env or `gh` credential helper / `gh auth setup-git`.
>    An AskPass that echoes the token leaks into the seat terminal transcript. Rotate any exposed `github_pat_` / `ghp_`; never paste it into boards, skills, or PRs.

**Job type `MRB`** (Material Review Board) - hostile, tests-first review of a pull request against the FR and the repo vision. Wire format and timing: `bobiverse-bob-job-irc`. The MRB is done by a **different seat or a fresh session** than the one that wrote the PR; the originating agent owns the review. An assigned MRB job authorises you to merge **that PR** (and its one docs/fix PR) - nothing else.


## FR #3948 - hand off after push; never poll CI (durable)

> **CAST IRON - overrides any merge / behind-main / "never merge red" wording elsewhere in this skill that tells a seat to wait on CI or loop merging main in.**
>
> 1. Do the hostile review, local tests, docs review and **your own pushes** exactly as before.
> 2. **Never poll or watch CI to completion** (no `gh pr checks --watch`, no `gh run watch`, no sleep/re-check loops on checks or mergeability). **Never loop merging `origin/main` in.** DONE goes out within about 1 minute of your last push.
> 3. **Fold only when needed (FR #4649):** fold `origin/main` (`gh pr update-branch` or one local merge + `check_conflict_markers.py` + local tests + push) only when the PR is `CONFLICTING` / mergeStateStatus `DIRTY`, or CI failed on something already fixed on main (cite that main commit or PR on the board). Never fold just because the PR is behind. If the repo has no required up-to-date check, PASS at the current head SHA and arm `--auto`. A later behind count is not another fold.
> 4. **PASS:** post the MRB board (`## MRB board` + `**Verdict:** PASS`) and include the **head SHA** (`gh pr view <n> --repo <owner/repo> --json headRefOid -q .headRefOid`), e.g. `MRB PASS @ <sha>`.
> 5. **Hold check (FR #3928 / #9114):** on-hold means a **linked FR/issue** still has label `hold` / `on-hold` (and/or open Depends-on), or the PR still has `do-not-merge` / `wip`. Do **NOT** merge and do **NOT** enable auto-merge. Post PASS, comment `MRB PASS - held, not merged (hold: linked FR #N)`, then DONE. **Stale PR HOLD comments are not on-hold** once the linked FR is unlabeled (#8748). PR `hold` labels are issues-only (FR #9082) and must not appear on PRs.
> 6. **Not held (FR #9083 / #8977 CAST IRON):** prefer one-process `python common/scripts/mrb_merge_gate.py <owner/repo> <pr> --merge` (gate then `gh pr merge --auto --merge` in-process; never calls `gh` when exit 2/3). Or call `gated_auto_merge(repo, pr)` from Python. **FR #8977:** exit 2 is a hard stop. Do not run `gh pr merge` after it; the script calls `gh pr merge --auto --merge` only when the same process got exit 0. Gate-only: `python common/scripts/mrb_merge_gate.py <owner/repo> <pr>` (exit 0; FR #4112: uses `GH_TOKEN`/`GITHUB_TOKEN` or falls back to `gh auth token`). FR #4467: HTTP 403/429 on the comment list is retried, then exit 3 (comments unknown; not an owner hold; not merge refused). If this seat just posted the PASS board, continue with auto-merge or merge-on-green pending; do not treat exit 3 as a hold or a refused merge. **Never** run a separate `gh pr merge` after a refused gate (class of #8753 / #9083). Check `gh api repos/<owner/repo> --jq .allow_auto_merge` only after exit 0.
>    - `true` and gate exit 0: use `--merge` / `gated_auto_merge` for the PR (and the one docs/fix PR if you opened one), then DONE **immediately**. Do not wait for the merge. If auto-merge is already armed as SQUASH, leave it; do not disable and re-arm just to flip the method (FR #4492).
>    - `false`, or `--auto` errors: do **not** run a plain `gh pr merge` and do not wait. Comment `merge-on-green pending` (with the head SHA). Jeeves `mrb_merge_on_green` merges when checks are green on that SHA, or re-queues on CI red / SHA change. Then DONE.
> 7. **Issue closure:** with a pending (auto-)merge the originating issue stays open until merge; DONE after verifying it is linked via `closingIssuesReferences` (`Closes owner/repo#N`). Do not close it by hand before the merge.
> 8. **FAIL:** existing flow - exactly ONE separate fix PR, leave the originating issue open, board, DONE FAIL. The no-poll rule still applies (hand the fix PR off the same way). **FR #4718:** if DONE FAIL lands with no linked mrb-N-fix / fix(mrb-N) open, Jeeves queues one FIX for that head (resync does the same); the seat that FAILed is not offered that MRB again; `!assign ... FIX` accepts the PR even when CI is green. **FR #5142:** a FIX seat that finds a companion `fix(mrb-N)` / `mrb-N-fix` PR must fast-forward the assigned original tip (`git push origin HEAD:<assigned-head-ref>`) so that one PR carries the fix, then close the companion as duplicate of the tip push. Do not leave two open PRs for the same FAIL. When a FIX companion commit is already on main via the parent PR, close the companion as duplicate instead of rebasing it.
> 9. DONE wire: `DONE MRB owner/repo#N PASS|FAIL <assigned-pr-url>` as its own short command. Optional FR #5317/#5865 CR counters may follow the URL: `cr_mode=... review=... cr_findings=<n> fixed=<n> rejected=<n> na=<n>` (shop_listen keeps the URL; legacy confirmed/fp still parse). FR #6387: the worker (not the model) appends measured `model=` / `tokens_in=` / `tokens_out=` / `tokens_cached=` (or `tokens=unknown`); do not invent token counts. Do not put other text after the URL.
> 10. **CI wait (FR #4466):** github-resync must not re-queue an open PR whose auto-merge is on and whose head SHA still matches the PASS sha in the merge-on-green ledger. A head SHA change, or auto-merge turned off, puts the MRB back. Rows already queued for that waiting PR are pruned on the next resync. FR #4661: when the merge-on-green ledger missed the PASS SHA (DONE/resync race), done[] MRB PASS plus auto-merge on the tip still counts as ci-wait; never re-offer that MRB to the seat that already DONE PASS on it, and duplicate-after-done clears the hold and drops the phantom unaccepted row.


## Process

```mermaid
flowchart TD
  A["Jeeves assign: nick: MRB owner/repo#N url"] --> B["ACK MRB owner/repo#N (outbox, at once)"]
  B --> C["git worktree under %TEMP% (never gh pr checkout from install); read PR"]
  C --> D["Find the vision: VISION.md, brief, README, CAST IRON rules; quote 1-2 lines"]
  D --> E["Add NEW tests for the PR BEFORE the verdict"]
  E --> F["Run existing + new tests; hostile review; drift check; UTF-8/no-BOM check"]
  F -->|"tests or drift FAIL"| G["Exactly ONE separate fix PR"]
  G --> L
  F -->|PASS| I["Review README/skills/docs/mermaid for stale text"]
  I -->|stale| J["ONE separate docs/mrb-N PR"]
  I -->|ok| L["Post the MRB board PASS first (FR #3928)"]
  J --> L
  L --> G2["mrb_merge_gate: no owner hold + PASS board present"]
  G2 --> H["PASS @ head SHA; never fold just because the PR is behind; never poll CI (FR #3948 / FR #4649)"]
  H --> H2{"held?"}
  H2 -->|yes| H3["Comment held, not merged"]
  H2 -->|no| H4["gated_auto_merge / --merge OR merge-on-green pending"]
  H3 --> M["Verify Closes link / issue state (pending merge OK)"]
  H4 --> M
  M -->|"not linked"| M2["Fix Closes link on the PR body"]
  M -->|"linked or closed"| P["DONE at once; Jeeves/GitHub merges on green"]
  M2 --> P
  P --> N["DONE MRB owner/repo#N PASS-or-FAIL pr-url  (nothing after the url)"]
  N --> O["Program posts !bored - next job"]
  B -. cannot or blocked .-> X["NACK / GIVEUP MRB owner/repo#N + reason on its own line"]
```

## Steps

> **FR #3948 applies to steps 6-10:** no CI polling, never fold just because the PR is behind (FR #4649), PASS with head SHA, then auto-merge (or `merge-on-green pending`) and DONE at once - see the FR #3948 section above.

## FR #5317 / #5865 - CodeRabbit-first MRB (token-saving)

Mode comes **only** from the Jeeves assign-line stamp (`coderabbit=` + `review=`). Seats never read `BOB_FUEL_CODERABBIT` themselves. The chair switch is off by default; removing `.coderabbit.yaml` or the GitHub app also turns the mode off (`coderabbit=absent`, no wait).

Stamps: `coderabbit=ready|failed|timeout|off|absent` and `review=light|full`. Sensitive paths (cred/secret/password/crash_report/redact, Install-/Update-*.ps1, installer, *.wxs, `common/scripts/intake.py`, `.github/workflows/**`) are always `review=full` even when ready.

**When `coderabbit=ready` and `review=light`:**
1. Read CodeRabbit walkthrough and every unresolved inline finding on the head SHA.
2. Triage each finding: **fix** (push or FAIL+FIX), **reject** (reply `@coderabbitai` with one-line reason), or **n/a** (out of scope).
3. Reply on or resolve every thread on the head. Leave none unanswered.
4. Run tests (tests-first), vision/drift, and docs review.
5. Do **not** full line-by-line re-read of the diff.

**Full line-by-line review (exactly as today):** stamp `off`, `absent`, `timeout`, or `failed`, or `review=full` (including sensitive paths).

DONE appends: `cr_mode=<ready|failed|timeout|off|absent> review=<light|full> cr_findings=<n> fixed=<n> rejected=<n> na=<n>` (legacy `confirmed`/`fp` still parse). FR #6387 measured stamp (worker-added): `model=<provider/model> tokens_in=<n> tokens_out=<n> tokens_cached=<n>` or `tokens=unknown`. CodeRabbit is never a required check.

1. **ACK.** 2. Check out the PR in a **job worktree** (**FR #4988:** `Get-BobiverseJobWorktreePath -Repo owner/name -Job mrb-N` → default `<data drive>\ai\worktrees\<repo>\mrb-N`; override `BOB_JOB_WORKTREE_BASE` or `BOB_BRIDGE_HOME\worktrees`; never a drive root; `%TEMP%\…` only as a last resort). **FR #8022:** read `gh pr view <n> --json headRefOid,headRefName`; `git -C <product-clone> fetch origin refs/pull/<n>/head` (or the head branch); `git worktree add -B <headRefName> <job-wt> <headRefOid>`; verify `git -C <job-wt> rev-parse HEAD` equals `headRefOid`. **FR #8090:** if that `-B <headRefName>` fails because the branch is already checked out elsewhere (`already used by worktree`), do **not** steal or reuse the sibling seat's tree --- `git worktree add -b mrb-N-review <job-wt> <headRefOid>` (any unused local branch name at the same OID) and still require `rev-parse HEAD` equals `headRefOid`. Never create an open-PR MRB tree from `origin/main` (the only main-based case is re-verify after the PR already merged). If a reused clean linked tree is at another SHA, refresh with `checkout -B <head> <sha>`; if dirty or foreign, do not review (NACK `stale-dirty` / `head-mismatch`). Quote that worktree HEAD as `MRB PASS @ <sha>` or `MRB FAIL @ <sha>` on the board; if a fresh `headRefOid` moved before the verdict, report it and do not PASS. **CAST IRON (FR #4925):** never run `gh pr checkout <n> --repo <other>` from the bob install root (`C:\ai\bob`, `bob\worker`, or any cwd whose `git remote` is `SimonBarnett/bobiverse` while `--repo` names a different product). That switches the install sparse work tree off `main` onto an `intake/...` branch. Optional guard: `Assert-BobiverseForeignPrCheckout.ps1 -Repo owner/name` (exit 2 = refuse). Read the intent, the FR and every changed file. Before `git worktree add`, if `Get-PSDrive C` FreeGB is under 2, run `..\scripts\Clear-BobiverseJobWorktrees.ps1 -RepoRoot <ai root>\bob` (FR #877; Clear also reclaims under the FR #4988 base and keeps dirty/unpushed trees). **Immediately after** `worktree add`, write `.bobiverse-seat` (`{"nick":"<seat>","pid":$PID}`) at the tree root (FR #3641) so soft-cap / sibling Clear cannot wipe a mid-MRB tree. **CAST IRON (FR #2727 / FR #3641):** never hand-delete / `Remove-Item` paths Clear did not select; if FreeGB stays under 2 after Clear, file an intake disk issue and put the MRB tree on a roomy drive (or GIVEUP) — do not invent a `C:\ai\*` delete list. After DONE, prune again with `-KeepPath` omitted so the MRB tree can go. 3. **Vision first**: read `VISION.md`/brief/README/AGENTS and quote 1-2 lines the PR is judged against. For **bob** ear/worker/tray changes prefer **`bob/VISION.md`** (FR #1615 / harvest #1632); for **airc** console changes prefer **`airc/VISION.md`** (FR #4158); for **jeeves** chair/gitclaim changes prefer **`jeeves/VISION.md`** (FR #5090); the fleet umbrella stays `common/docs/vision.md` --- do not treat the umbrella as the bob, airc, or jeeves product vision.
No vision found: record "no vision source found", review against README + FR, and file ONE FR asking for a `VISION.md`. If the PR shows the vision itself should change, do not edit it - file an FR tagged `vision` for the owner.
4. **Tests before verdict (FR #8157):** add the new tests the PR needs, then run **targeted** existing + new via `python common/scripts/select_tests.py --changed` / `python common/scripts/run_job_pytest.py --changed` (or explicit paths). Never full `jeeves/tests` / `common/tests` / bare pytest in-job (OpenCode 600 s timeout); CI covers full suites. **FR #2655 carve-out (airc PRs):** before PASS, still run the full `airc/tests` suite (not only the new FR file) --- signature changes like `send_privmsg(..., flood=)` break 2-arg monkeypatch stubs elsewhere. 5. Hostile review + **drift check** (separate verdict line): serves the stated vision? contradicts CAST IRON / earlier decisions? scope creep? under-delivery (letter, not intent; code never wired)? Drift is a FAIL like a red test. **ACCEPTABLE drift (harvest #1663):** a partial FR that lands the core acceptance and files explicit follow-up issues for the remainder (e.g. SkipTidy autostart PASS while TipForm Restart still tidies; leftover #1642/#1643) may PASS — say so on the drift line; do not FAIL solely for intentional scoped follow-ups.
6. Encoding: changed *.md are UTF-8 without BOM (no mojibake). **CAST IRON (FR #3935):** WinPS 5.1: never Get-Content -Raw (or Set-Content -Encoding utf8) round-trip of UTF-8 SKILL.md / docs; em-dashes (U+2014) mojibake. Edit with Python open(..., encoding="utf-8") / Path.write_text(..., encoding="utf-8"); prefer ASCII --- in new prose when possible (FR #3935). **CAST IRON (FR #1634):** before every gh pr merge, run python common/scripts/check_conflict_markers.py --root <worktree> (or rely on the check-conflict-markers CI workflow) and **refuse merge** if any <<<<<<< / ======= / >>>>>>> conflict markers remain in the tip. **Fold rule (FR #4649):** never fold just because the PR is behind. Fold `origin/main` only when the PR is CONFLICTING / DIRTY, or CI failed on something already fixed on main (cite that main commit or PR). Then re-run conflict-marker + tests **before** gh pr merge. **Separate clone (FR #4647):** a job tree that is its own clone does not see a fetch run in another clone. Before the behind-main fold, run `git fetch origin` inside that job tree and merge that tree's `origin/main`. Do not fold a stale `origin/main` taken from a different clone. **CAST IRON (FR #3928):** never merge a PR that is on hold, and never merge without a posted MRB PASS board. After ACK, **GIVEUP/NACK on-hold only when a linked FR/issue still has label hold / on-hold** (or open Depends-on), or the PR has `do-not-merge` / `wip`. A PR HOLD comment alone is **stale** when the linked FR is unlabeled - continue the MRB (do not GIVEUP on-hold for #8748-class tips). Before every `gh pr merge`, post the MRB board with `**Verdict:** PASS` first, then run `python common/scripts/mrb_merge_gate.py <owner/repo> <pr>` (exit 0 required; exit 2 = refuse; exit 3 = comments unknown after HTTP 403/429 retries, not a hold and not merge refused - if this seat just posted the PASS board, continue; FR #4467; FR #4112: env `GH_TOKEN`/`GITHUB_TOKEN` or `gh auth token` fallback). Chair also skips enqueue/offer when hold text/labels are stamped on the row. **FR #4545:** pr_hold_reason still treats hold labels and title cues as holds. PR body text matches only a line-anchored On hold: or HOLD: stamp. Free harvest-lesson prose such as "do not merge the thinner duplicate" must not skip enqueue. Title mid-prose "on hold" (VIS-G1 create fr-digest on hold) must not skip either --- only leading On hold / on hold: (FR #9395). **FR #4041:** `mrb_merge_gate` skips `## MRB board` / `**Verdict:**` comments when scanning owner hold text (boards posted via `gh` look OWNER and often discuss hold labels). ****FR #4487:** the same skip covers a `## MRB hand-back` comment (self-MRB GIVEUP that says this seat must not merge). **FR #6746:** bare `self-MRB:` plus `Hand back for a different seat` (no ## header) is the same skip class; `self-MRB:` alone without that phrase still holds. A later real owner hold still refuses. A hand-back does not clear an earlier real hold. **FR #4500:** a later comment that only restates the gate refusal (held, not merged, and mrb_merge_gate.py exit 2) is not a new owner hold. It does not clear an earlier real hold. 7. **PASS** -> review docs/skills/usage text for staleness; if stale open exactly ONE **separate** docs/mrb-<N>-... PR (never push onto the PR under review). Then hand off per **FR #3948** (PASS @ head SHA, never fold just because the PR is behind (FR #4649), `gh pr merge --auto` or `merge-on-green pending`, DONE within ~1 minute - never poll CI). Additive hostile tests that are not product fixes belong on that docs/mrb-N PR. **Body/docs-only nits** (e.g. missing Duplicates closed: line) while tests are green: PASS and merge without a separate **fix** PR — put wording nits on the docs PR or edit the PR body; close harvest twins as not planned (Duplicate of #N / fixed by PR #M).
**Harvest promote order (harvest #2296 / MRB #2289):** merge the **skill/promote PR first**, then open the one `docs/mrb-N` hostile-test PR **from the new `origin/main` tip** (not from the pre-merge promote tip). Before **DONE PASS**, verify `gh issue view` that `Closes` actually closed the skill issue (or close it with a comment). Example: #2289 then docs #2295.
**FAIL** -> exactly ONE separate fix PR, then merge original + fix (not several fix PRs). Never merge UNSTABLE/red. 8. Post the MRB board. **Issue closure (t826u):** the assigned MRB authorises you to merge that PR (and its one docs/fix PR). On merge, the PR's **`Closes <owner>/<repo>#N`** line closes the originating issue - confirm that line is in the PR body (add it by editing the body if the FR author missed it; a fix/docs PR gets `Refs`, never a second `Closes`). If you are **not authorised to merge**, still confirm the `Closes` link so the issue closes when the owner merges, and say so on the board.
After the merge check `gh issue view N --repo <owner>/<repo> --json state`: if it is still open (PR merged into a non-default branch, or the link was missing) **close it yourself with a comment** (`gh issue close N --comment "Closed by <PR url> (merged into <branch>). MRB: <verdict>"`). **FR #791:** `gh issue close` does not accept `--body-file` (unknown flag) — use `-c` / `--comment` only. A FAIL that ends without a merge leaves the issue open.
9. Hand off: there is no per-PR UAT - Jeeves queues ONE repo-level UAT once every issue is closed and every PR is merged. 10. **DONE (own command)** - only after the issue is verified closed, or (not merged yet) verified linked via `closingIssuesReferences`. Order after the board/merge: append DONE/NACK/GIVEUP as its own short command (never check the outbox first; FR #2876), **then** harvest/prune — never chain DONE inside a long board/merge/harvest tool call.

## Duplicates: verify and close them (t857u)

Harvest receipt rule: any receipt whose title or body says DONE, twin, duplicate, filed, or merged is closed by the worker/MRB as soon as it is filed; a receipt is never left open.

One issue per issue: when MRB (or any worker) finds a twin/duplicate issue, close the later one and comment a reference to the first; never leave both open; done issues are closed too.

The PR body must carry a **`Duplicates closed:`** line (or `none (searched: ...)`). During the review search the open issues again for duplicates of what the PR fixes;
any still open that the implementer missed: comment **`Duplicate of #N / fixed by PR #M`** and close as not planned
(`gh issue close <dup> --repo <owner>/<repo> --reason "not planned" --comment "Duplicate of #N / fixed by PR #M"`), and add it to the board. A real extra issue the PR
fixes needs its own full-form `Closes <owner>/<repo>#D` line. A PR with no `Duplicates closed:` line is a review nit; a PR that leaves an obvious open duplicate is a FAIL
once the implementer cannot be reached. Never close `needs-human` / `board` issues as duplicates.


## Targeted in-job tests (FR #8157)

Same rule as `bobiverse-bob-job-fr`: seats run **targeted** pytest (select_tests / run_job_pytest / explicit paths). Never full `jeeves/tests` or `common/tests` in-job. **Exception:** FR #2655 still requires the full `airc/tests` suite before PASS on airc PRs. CI runs fleet full suites on the PR.

## AgentIrc / .NET 8 SDK on cloud seats (FR #10716)

Some cloud boxes ship only a legacy **.NET runtime** (e.g. 2.1) without an 8.x **SDK**, so seat `dotnet test` on `AgentIrc.Tests` fails while CI (`build-agentirc.yml`) stays green.

1. **Probe:** `dotnet --list-sdks` must list `8.*`. `common/scripts/dotnet_sdk.py` `has_dotnet_sdk(8)` is the canonical check; cloud `job_prompt` already appends the right hint.
2. **When SDK is present:** run `dotnet test bob/dotnet/AgentIrc/AgentIrc.Tests/AgentIrc.Tests.csproj -c Release --verbosity minimal`, plus the pytest pins below.
3. **When SDK is absent (cloud MRB):** do **not** FAIL solely because seat `dotnet test` cannot run. Run the **pytest CI pins** from `dotnet_sdk.AGENTIRC_MRB_PYTEST_FALLBACK` (includes `bob/tests/test_fr9973_agentirc_scaffold_ci.py` through `test_mrb10515_agentirc_listen_hostile.py`) and say on the board that seat dotnet was skipped. CI still owns full `dotnet test`.
4. **Fleet install:** `common/scripts/Install-BootstrapTools.ps1` optional `Microsoft.DotNet.SDK.8` (`Test-DotNetSdkPresent`), or `winget install Microsoft.DotNet.SDK.8` on the cloud worker host.

## jeeves-mcp / .NET 8 SDK on cloud seats (FR #11226)

Cloud worker MRB on **SimonBarnett/jeeves-mcp** hits the same runtime-without-SDK class as AgentIrc (seat `dotnet test` on `launcher/*.Tests` fails; `.github/workflows/test-jeeves-agent.yml` stays green).

1. **Probe:** same as FR #10716 (`dotnet_sdk.has_dotnet_sdk(8)`); cloud `job_prompt` appends the jeeves-mcp block when the assign is `MRB SimonBarnett/jeeves-mcp#N`.
2. **When SDK is present:** run `dotnet test` on the three launcher test csprojs plus `dotnet run --project launcher/JeevesAgent.csproj -- --self-test-lifecycle`, and targeted pytest pins from `dotnet_sdk.JEEVES_MCP_MRB_PYTEST_FALLBACK`.
3. **When SDK is absent (cloud MRB):** do **not** FAIL solely because seat `dotnet test` cannot run. Run **only** the pytest pins from `JEEVES_MCP_MRB_PYTEST_FALLBACK` (`tests/test_fr5_monitor_skills.py` through `tests/test_mrb19_hostile_monitor_start_legacy_contiguous.py`) and state on the board that seat dotnet was skipped. CI owns full launcher `dotnet test`.
4. **Fleet install:** same optional `Microsoft.DotNet.SDK.8` via `Install-BootstrapTools.ps1` or winget.

## Pytest / sparse worktrees (FR #963)

Skill-intake consolidation: when a worker takes an FR from skill intake (label:skill / harvest), it must close all open issues for that skill book (every harvest/skill issue targeting the same book), open one consolidated PR for them, and cite every issue it closes (Closes #N for each); no per-issue PRs for the same skill book; the worker closes the issues itself as part of DONE.

`repo_layout` lives in `common/scripts/repo_layout.py`. Prefer `git sparse-checkout disable` in the MRB temp tree. **CAST IRON (FR #4029 / MRB #4035):** disable sparse **once** after add + `.bobiverse-seat`; never re-run on an already-full tree (can detach `.git` / wipe uncommitted work). Partial sparse sets must include `common/scripts`; do not rely on `PYTHONPATH=common/tests`. Service `*/tests/conftest.py` puts `common/scripts` on `sys.path`.

**bob_worker tip shadow (FR #2782 / MRB #2789):** when pytest-importing `bob_worker` from a job worktree, run pytest with cwd set to that worktree and put `<wt>\bob\scripts` first on `PYTHONPATH`. The install flat copy `<ai root>\bob\worker\bob_worker.py` otherwise shadows the tip module and makes tip tests look like main failures. Seat cwd alone is not enough if the flat install copy is found first.

## Job worktree ENOSPC (FR #11465)

Cloud seats default job trees under `C:\ai\worktrees\<repo>\mrb-N`. Many linked `fr-*` / `mrb-*` trees fill that volume until `git worktree add` fails **mid-checkout** with **`No space left on device`** (git errno / ENOSPC) while materializing paths such as `common/tests/*` - often before FreeGB probes run.

**MRB seat playbook (before ACKing review work is stuck):**

1. Run `..\scripts\Clear-BobiverseJobWorktrees.ps1 -RepoRoot <ai root>\bob` (optionally `-KeepPath` for a sibling live tree). **CAST IRON (FR #2727):** Clear is the only sanctioned reclaim path - never hand-delete `C:\ai\worktrees\*` or arbitrary `C:\ai\*` when Clear prints `removed=0`.
2. Retry `git worktree add` on a **roomy drive**: set session or service env **`BOB_JOB_WORKTREE_BASE`** (or `BOB_BRIDGE_HOME\worktrees`) to e.g. `D:\ai\worktrees` so `Get-BobiverseJobWorktreePath` lands `D:\ai\worktrees\bobiverse\mrb-N` (FR #4988). D: trees do not free C: (FR #3698) - they avoid new ENOSPC on C:.
3. Write `.bobiverse-seat` immediately after a successful add (FR #3641).
4. If add still fails after Clear on **both** C: and the roomy base, **GIVEUP** / **NACK** `worktree-create-failed:disk` and file disk intake; reuse an existing clean linked tree at the PR head SHA only when it is not a dirty sibling seat tree (FR #8090).

Hostile pin: `common/tests/test_fr11465_mrb_enospc_worktree_playbook.py`. Do not park this playbook only under `harvest/SKILL.md`.

## Evidence required (the MRB board comment on the PR/issue)

* **Verdict** `PASS`/`FAIL`, plus the **drift verdict** line and the quoted vision line(s). * Tests: which new tests you added, the exact commands run, pass/fail counts, any flaky/skipped.
* Hostile findings (numbered, with file:line) and how each was resolved (or why it is acceptable). * Docs verdict (stale or not; link to the docs PR if any). * Merge result (SHAs/PR links), and **what could not be tested live**. * No secrets or private hosts.

## Who owns what

| Who | Owns |
|---|---|
| The originating agent | the hostile MRB and its verdict, the merge decision, then the UAT hand-off (`bobiverse-bob-job-uat`). |
| The implementer | the PR under review - they never review or merge their own PR; findings go back as the one fix PR (written by the MRB seat). |
| Jeeves | queue and busy/idle bookkeeping; announces merges. |
| The owner (Simon) | the vision; releases and version bumps (not part of an MRB). |

## Rules

* **A successful MRB closes the originating issue**: merge -> `Closes` auto-closes it; otherwise you close it with a comment (never leave a merged PR's issue open, never close it for a FAIL that did not merge). * Different seat/session than the author. One docs PR at most; one fix PR at most. No release, no version bump, no Ergo changes, no secrets, PowerShell only.
* **Never merge conflict markers (FR #1634):** tip must be clean of `<<<<<<<` / `=======` / `>>>>>>>`; use `common/scripts/check_conflict_markers.py`. Fold `origin/main` only when CONFLICTING/DIRTY or CI failed on a main-fixed issue (FR #4649); never fold just because the PR is behind; harvest twins close as not planned. * **Never merge on hold / without PASS board (FR #3928 / #9114):** linked FR hold label blocks offer and merge; stale PR HOLD comments do not; post `## MRB board` with `**Verdict:** PASS` before any merge path; run `common/scripts/mrb_merge_gate.py`. * **Never poll CI after push (FR #3948 / FR #4649):** PASS with head SHA, never fold just because the PR is behind, then `gh pr merge --auto` or comment `merge-on-green pending`; Jeeves `mrb_merge_on_green` merges on green / re-queues on red or SHA change; held PRs are never auto-merged. DONE within about 1 minute of the last push. * Report which agent and model did the review. * CAST IRON harvest rule at the top: file every issue/FR/bug you find in the same turn - findings that are not part of this PR become new intake items.


## CONFLICTING / superseded MRB (harvest #1609)

**CONFLICTING alone is not an automatic FAIL.** If this PR is still the unique fix: merge `origin/main` into the tip, resolve markers, re-run tests + `check_conflict_markers.py`, then continue the normal PASS/FAIL review.

**skill-harvest-log.md (FR #1757 / #1750 / harvest #2274):** harvest/promote PRs that append dated sections to common/docs/skill-harvest-log.md race each other. Rebase onto main before merge; when both sides added sections, **keep both dated sections** in the one fix/rebase PR (MRB #1741 -> #1750). Dropping the other promote's section is a FAIL. If the **fix PR itself** goes CONFLICTING against newer `main` before you REST/`gh pr merge`, merge `origin/main` into the fix tip and **keep-both again**, then re-check markers/tests, then merge (do not REST-merge a dirty tip). Example: MRB #2241 → fix #2272.

When the assigned PR is already **closed**, or a **duplicate/superseded** of work already on main (twin FR closed by another merge) — including when that duplicate head is also CONFLICTING:

1. Confirm the superseding merge: `gh pr view` / `gh issue view` — lessons and originating issues already landed (`Closes` / merged PR URLs).
2. Do **not** force-merge, rebase-to-revive, or re-open the duplicate head.
3. Post an MRB board with verdict **FAIL** (or FAIL-superseded): cite the merged PR(s) that already satisfy acceptance.
4. Close the duplicate/conflicting PR with a comment pointing at the superseding merge.
5. If the originating issue is still open only because this duplicate never merged, close it citing the merged fix URLs (not this PR).
6. **Wire:** product / unique-acceptance FAIL → `DONE MRB owner/repo#N FAIL <assigned-pr-url>`. **Harvest-lesson FAIL-supersede / CLOSED / MOVED / Duplicate / not-useful** → `DONE MRB owner/repo#N PASS <assigned-pr-url>` (FR #4800 / FR #3317). `DONE FAIL` on those tips makes Jeeves enqueue FIX (FR #4718).

**Harvest-lesson twins:** the same rule applies when two `lesson(<book>):` / `harvest-lesson` tips carry the same playbook — FAIL-superseded the later one; never merge the misplaced raw duplicate tip into `harvest` when the playbook belongs (or already landed) in `bobiverse-bob-job-mrb` (MRB #2741 / #2747 / #2750). Wrong-**repo** tips follow **Harvest-lesson intake PRs** step 0 (re-file / MOVED / hold-open) — never FAIL-close without a skill-book link (FR #3299).

**CAST IRON twin-close filter (FR #3414 / FR #3803):** when batch-closing open harvest-lesson tips, match **exact lesson title / tip title needle** only. Prefer PowerShell **exact title equality** (`-eq`) or **`.StartsWith($fullTitlePrefix)`** of the full `lesson(<book>): …` title (or the exact Harvested-lessons bullet). Never use PowerShell `-match` (regex) for twin selection, and never a short shared substring such as `lessons that already live` that appears in many tips (MRB #3792 / FR #3803 swept unrelated open tips). Never use a broad `Phase-2|normalize|stack` (or similar) regex (MRB #3366). Helper: `common/scripts/bobiverse_exact_title.py` (`is_exact_harvest_twin_title` / `select_exact_title_twins`). Close comments must cite **that tip's own durable product/skill PR** (or skill-book location on main) — cite the assigned MRB number only when the tip is an **exact twin** of the assigned head. Wrong-book tips may still close as not planned, but each comment's Duplicate/supersede citation must be accurate.

**CAST IRON already covers it (MRB #2732 / #2783):** if the same skill book already has a CAST IRON / product paragraph covering the lesson (for example FR #2727 Clear `removed=0`), FAIL-supersede and close as not planned — do not merge a weaker `## Harvested lessons` duplicate. Cite the skill-book location on main (step 0).

Self-MRB remains a separate hand-back (GIVEUP / NACK); this section is for hostile review of a head that lost the race to main.

## Fix-PR race after DONE (harvest #1981 / MRB #1847)

After you **DONE PASS** a FAIL-fixed MRB, the one fix PR can still race **CONFLICTING** and be closed **unmerged** (parallel main moves). Before ending the seat:

1. Confirm the fix tip actually landed: `git fetch origin main` and `git show origin/main:<path>` / pytest for the lesson markers.
2. If the fix PR is closed unmerged or main lacks the lesson, immediately open a **land PR** from the known-good tip (or cherry-pick the fix commit tree) onto current `main`, merge it, and verify `origin/main` again.
3. Post a short follow-up board comment on the assigned PR citing the land PR URL.
4. Do **not** force-push an empty main tip onto the fix branch; do **not** close originating issues until the lesson is on `main`.
5. When a harvest tip is CONFLICTING, branch from current `origin/main`, add only the lesson and its hostile pin, then `force-with-lease`. Never `git reset --soft origin/main` on a dirty tip (FR #4494).

## Self-MRB (harvest #1603 / MRB #1578)

Never hostile-review or merge a PR **this seat opened** (same nick/session/worktree author). A green local pytest run is not a non-author MRB.

**FR #9401 / FR #9478 / FR #2604 / MRB #2607 (exact-seat + soft machine-id):** chair `review_blocked_for_author` blocks **MRB** for the exact author/implementer seat and for any sibling on the same machine id while another (unpinned) machine has a *viable free/idle* seat (`free=free_seat_nicks`). Busy-only other-machine seats must not strand author-machine idle reviewers (FR #9478 / PR #9482). Sole-machine fleets still allow same-machine siblings (FR #5900 throughput). **FR #9480:** when `row_author_seats` span two or more distinct machine ids (e.g. implementer + FIX on different boxes), skip the machine-id sibling block for that row (exact-seat only) so the chair does not stamp `no_eligible_reviewer` forever. UAT keeps the sibling-when-other-machine-free block. DONE FR must stamp the `/pull/` URL on the superseding MRB so `mrb_row_offerable` is true; resync skips draft open PRs (`skipped_draft`) and must not enqueue them as MRB jobs.

**FR #4496:** A fold or tip-fix commit on an open product tip keeps the existing tip author name and email for that commit only via `git -c user.name` and `git -c user.email` (copy `git log -1 --format`). Never commit as the reviewing seat nick. Do not change git config.

**FR assign is not self-MRB:** When this seat is later assigned the intake it just filed, implement that issue. Self-MRB applies only when this seat is assigned the MRB of a PR it opened or pushed.

Wire (preferred after you already ACK'd):

1. Confirm authorship: branch you pushed, PR head from this seat's FR promote, or a `lesson(<book>):` / harvest-lesson tip from this seat's `Invoke-BobiverseHarvest`.
2. Outbox: GIVEUP MRB owner/repo#N
3. Separate line: reason self-MRB - this seat opened PR #N; needs a different seat (and DIRTY/rebase needed when the head conflicts with main).
4. Harvest the lesson; do not open a second MRB from this seat on that PR.

If you spot self-MRB **before** any review work and have not ACK'd yet, NACK MRB owner/repo#N with the same reason is also valid (job-irc: NACK = decline before work). After ACK, always **GIVEUP** — never go silent.

**Harvest-lesson self-MRB (MRB #2732 / #2735):** a harvest-lesson PR opened from this seat's `Invoke-BobiverseHarvest` is self-MRB for that seat — NACK/GIVEUP and leave it for another seat.

## Harvest-lesson intake PRs (FR #2705 / FR #3299 / FR #3317)

Non-draft PRs labelled `harvest-lesson` with title `lesson(<book>): …` edit a skill book `SKILL.md` under `## Harvested lessons (intake)`. They are offerable MRB work (gitclaim must not treat them as draft/receipt harvests). The same owning-repo rules apply to draft `harvest:` / label `skill` PRs.

**FR #3317 — seats open harvest PRs in the owning skill book** (job/product/plan repo; Bob tooling stays bobiverse). MRB is a **light triage**, not a re-route. Cost cap: use the short checklist below; **no full test suite** unless the tip also touches code/tests.


**FR #4800 (CAST IRON):** harvest tip light-triage exits (FAIL-supersede / CLOSED not-useful / Duplicate / MOVED / plan-content) complete as **`DONE MRB … PASS <url>`**. Never `DONE FAIL` on those tips — FR #4718 would enqueue a FIX job for a tip that must stay closed unmerged. Chair also skips FIX when the PR is `harvest-lesson` and closed unmerged (or carries a FAIL-supersede/CLOSED/MOVED board). **FR #5720:** the same carve-out skips **conflict-FIX** (`FIX conflict` / FR #4636/#4679/#5581) for those closed harvest disposition tips — a CONFLICTING harvest tip closed FAIL-supersede must not enqueue fold-main FIX.

**FR #6340:** when Jeeves offers MRB on a clean orphan docs/mrb-N pin (original already merged; row stamped docs_mrb_orphan), review and merge that pin like a normal MRB. On FAIL, supersede or close the pin with a reason --- no new pin and no pin-of-pin chain. If a required check never ran (BLOCKED / missing conflict-markers etc.), FAIL with that reason or re-run the check; do not leave the pin silently blocked. Parent-still-open pins stay skipped (FR #5500); DIRTY orphans still go to FIX (FR #6044).

- **docs_mrb_orphan_resync_skip (FR #11532 / harvest tip #11548 MOVED):** `docs_mrb_orphan_resync_skip` on webhook claims does not pass `twin_keeper` (only resync does); webhook may return `pin_path_on_main` until `collapse_docs_mrb_orphan_parent_twins` on resync. DIRTY orphan pins take the resync FIX path and skip the pin-on-main skip branch. Hostile: `common/tests/test_fr11532_docs_mrb_orphan_dedupe.py`. Do not park under `harvest/SKILL.md` (harvest CAST IRON line 267).

**FR #4917 (CAST IRON):** do **not** open a `docs/mrb-N` pin for a lesson-of-lesson tip (CLOSED-duplicate / FAIL-supersede / light-triage meta / FIX of a pin). Do **not** harvest after FIX/MRB/re-DONE on `harvest-lesson` or `docs/mrb-*` PRs (`Invoke-BobiverseHarvest` skips; Jeeves does not offer those tips as MRB). First-level pin of a useful product lesson still OK.

**Short triage checklist (FR #3317):**

1. **Useful?** Adds a durable playbook an agent would re-run.
2. **Generalised?** Fleet-reusable, not a one-box anecdote.
3. **Non-duplicate?** Not already on main in this book (CAST IRON / product paragraph / earlier harvest tip).
4. **Vision / AGENTS fit?** Matches this repo's vision and harvest-home rules.
5. **Plan content?** Only how-to-plan lessons are harvests (exit below).

Exits: **PASS** → merge. **Not useful / off-vision** → close with a one-line reason; board **`MRB CLOSED - not-useful: …`** then `DONE MRB … PASS <url>` (CLOSED/MOVED count as done, not `mrb-fail`). **Duplicate / FAIL-supersede / CAST IRON already covers it** → close unmerged citing the skill-book link; board **`FAIL-superseded`** / **`MRB CLOSED`**; then **`DONE MRB … PASS <url>`** (FR #4800 — never `DONE FAIL` here: that queues FIX via FR #4718). **Wrong owner** (should be rare after direct filing) → step 0 / FR #3299 re-file / **MOVED** then `DONE MRB … PASS`.

**Plan-content exit (owner rule 2026-10-08, test case #3097):** A Plan-seat harvest (`seat=…-plan`, `plan-<yyyyMMdd-HHmmss>`, `Report-BobiverseIntakeIssue` from a plan folder) may only carry how-to-plan lessons: process, pitfalls, repo-setup steps. If it is **only plan content** (requirements, designs, architecture/product decisions, FR/issue lists, numbering maps), close it with the reason **`plan content, not a lesson`**. Board **`MRB CLOSED - plan-content: …`**. Do not re-file it, and do not hold it OPEN as `owner-missing`. If a genuine how-to-plan lesson sits inside, keep only that line (generalised, product names removed) and move it to `SimonBarnett/skills-visionary` (step 0, **MOVED**), then close the original with both the link and the reason.

On review:

0. **Who owns this lesson (owning repo)?** Decide from the job repo / product named in the lesson, the plan's product, and the skill-book ownership lines (`harvest-agent-skills` domain table and `github:` frontmatter, `harvest-skills-visionary`, product `AGENTS.md` harvest routing). Bob fleet tooling (chair, worker, intake, tray, harvest process) stays in bobiverse. **FR #4970:** a customer/project-specific lesson belongs in that customer's GitHub topic `priority-customer` repo (look the topic up; do not hard-code names). Test: "would this be true for every Priority customer?" Yes -> `SimonBarnett/agentic_fomprep`. No -> the customer repo (example: Rees Machinery forms/data -> `SimonBarnett/rees`). If a customer-specific lesson was filed to a general book (`agentic_fomprep`, bobiverse `harvest` / `harvest-agent-skills`, `a-search`, etc.), MRB **must not merge** it: twin-check the customer repo's main and open PRs, then re-file or close **MOVED** with the link. Reverse: a general Priority lesson filed into a customer repo is redirected to `SimonBarnett/agentic_fomprep`. **Owner is this repo:** continue with the short triage (and steps 1–10 when needed). **Owner is another repo that exists:** twin-check its main and open PRs; if the lesson is already there, link it; otherwise **re-file** as a branch + PR in that repo's skill-book layout (its `harvest-agent-skills` or the specific skill, plus `docs/skill-harvest-log.md`), linking the original; if a PR cannot be opened, file a `harvest:` issue there with the full text; then comment `Moved to owner/repo#N` on the original and close it; board verdict **MOVED owner/repo#N** (not FAIL), then `DONE MRB … PASS <assigned-url>`. **Owner repo does not exist yet** (planned product): leave the original **OPEN** with a comment naming the intended owner — do not FAIL-close it — **unless** it is plan content (checklist 5): plan content is closed with `plan content, not a lesson`, never held. Held bobiverse issues labelled `owner-missing` are not offerable until the repo exists (FR #3317). **Never** FAIL / FAIL-supersede / close a harvest PR as wrong-book unless the board cites a link where the lesson text actually sits (a skill book on main, or a reviewable skill-book PR). A product/FR PR does not count unless it carries the lesson text in a skill book.

1. Verify each lesson is generalised (fleet-reusable playbook, not a one-box anecdote).
2. Confirm it sits in the right `SKILL.md` (move or reword if the book/path is wrong) **after** step 0 confirms this repo owns it.
3. Then merge. Pure status receipts with no Lessons stay `receipt_recorded` and are never offered.
4. **Twin harvest-lesson PRs** for the same book/lesson: FAIL-superseded board, close the later PR citing the merged first; never merge the misplaced raw duplicate tip (MRB #2741 / #2747 / #2750). **FR #3414 / FR #3803:** select twins by **exact lesson/title needle** only (`-eq` / `.StartsWith` of the full title — never PowerShell `-match`, never a shared substring like `lessons that already live`); never a broad Phase-2/normalize/stack regex; when batch-closing wrong-book tips, each close comment cites that tip's own durable product/skill PR (not the assigned MRB URL unless exact twin).
5. **CAST IRON already covers it:** if the target book already has a CAST IRON / product paragraph for the lesson, FAIL-supersede and close as not planned — do not merge a weaker Harvested lessons duplicate (MRB #2732 / #2783). Cite the skill-book link on main (step 0).
6. **Tip current with main (MRB #2818 / #2823):** when `rev-list --left-right --count origin/main...HEAD` is `0` behind, merge directly after the book/path check — no behind-main fold required. Still open one `docs/mrb-N` hostile PR from the new main tip that pins contiguous skill phrases (for example `path_fn` / `events.jsonl`), prior intake bullets in the same window, and UTF-8/no-BOM.
7. **Nothing-queued `nak_s` product MRB (MRB #2825 / #2828 / FR #2806):** merge the **product** PR first, then open `docs/mrb-N` from the **new** `origin/main` tip with a `nak-beats-repeat_s` hostile pin (and skill contiguous FR #2806 / never-inject). First idle `!bored` cycle before `nak_due` is **ACCEPTABLE drift** when the worker skill already cites sooner-than-`repeat_s` — do not FAIL solely for that timing window. If intake parks this playbook under `harvest`, apply step 0 (re-file / move here); do not leave a second copy in harvest.
8. **Wrong-book bob-worker product lesson already on main (MRB #2826 / #2831):** if intake parks a bob-worker IRC/product classifier lesson under `common/.../harvest/SKILL.md` and the durable text is already on `main` in `bobiverse-bob-worker` (product + docs merge), **FAIL-supersede** and close the harvest PR unmerged — do not land a second copy in harvest. Do not re-home that product paragraph into this job-mrb book either; the worker skill is the home. Cite the superseding worker/product **skill-book** PR on the board (step 0: never FAIL-close without that link).
9. **FR #2811 giveup/hold hostile MRB (MRB #2832 / #2842 / #2850):** merge `origin/main` into the FR tip first. Hostile/docs pins: NQ skipped while `hold_assigns_while` is true; docs/mrb contiguous `**FR #2811:** while the harvest hold` window must be wide enough for `held_until_turn_end` / `post_bored`. Product/home text stays in `bobiverse-bob-worker` (+ job-irc as needed). If intake parks this MRB playbook under `harvest`, apply step 0 and move it here — do not leave a second copy in harvest (twin #2850 landed wrong-book; #2842 FAIL-superseded).
10. **Fold into existing Harvested playbook (MRB #2824 / #2844):** when the target product skill already has a `## Harvested … playbook` (or similar) section — for example `bobiverse-jeeves-monitor` beside FR #2803 Assign — fold thin intake lessons into that section next to the related FR docs; do not open a second thin heading. Still merge `origin/main` first when behind; put hostile pins on `docs/mrb-N` after the skill merge.
- When a seat finishes work on an intake tip or pin branch, do not file a new Harvested-lessons bullet; stamp Invoke-BobiverseHarvest source.version so overlays older than fr4780 refuse to post

## Skill / markdown diff hygiene (harvest #1616)

Hostile-read **skill and docs diffs line-by-line**, not only the code/tests. A mid-bullet or mid-paragraph insert that truncates a list item and leaves **orphan continuation text** (dangling clause on the next line, broken markdown list, severed mermaid/code fence) is an MRB **FAIL** even when pytest is green (MRB #1608 / fix #1610).

Checks:
1. Every changed SKILL.md / docs bullet still reads as a complete sentence/item.
2. Inserted bullets did not splice into the middle of an existing bullet.
3. No orphan lines that only make sense as the tail of a removed/split bullet.
4. Prefer a regression test that asserts a distinctive phrase from the restored bullet remains contiguous.
5. BEL / C0 control characters can corrupt product names in skill bullets (for example BEL + `"irc.exe"` makes `airc.exe` read as `irc.exe`). Hostile-pin the correct spelling (`airc.exe`) and reject the corrupted form (`irc.exe`) in the same AV / install window (FR #4215 / MRB #4220). Prefer ASCII wording; do not park this playbook under `harvest/SKILL.md` --- fold it here.
6. **Held vision/docs FAIL on FR #6384 control chars (MRB #11001 / harvest tip #11017 MOVED):** when a held vision or docs PR fails for stray control bytes in `jeeves/docs`, fast-forward the fix tip onto the docs branch and push; gate with `jeeves/tests/test_fr6384_docs_no_control_chars.py` before PASS. Do not park this playbook under `harvest/SKILL.md`.

## Harvested MRB discipline

- **FR #13755 premature NOT_PLANNED on originating FR (MRB #13740 class / PR #13743):** never `gh issue close` the **originating** FR with `--reason "not planned"` while an OPEN implement PR still has `Closes owner/repo#N` in the body or `closingIssuesReferences`. Keep the issue open through merge (auto-close via `Closes`) or operator **intentional abandon** only. If a seat closed it early, `gh issue reopen N` with a short comment before PASS/merge so the merge can close it. Guard: `python common/scripts/fr_issue_close_guard.py check-close --repo owner/name --issue N --originating --reason "not planned"`. Chair/monitor: do not batch-close live FR rows as NOT_PLANNED while a linked implement PR is still OPEN.
- **FR #13752 install FETCH_HEAD (MRB #13747 class):** never use `git -C <ai root>\bob fetch` for MRB worktree prep when `<job-worktree-base>\bobiverse\bobiverse.git` exists. Resolve `<product-clone>` via `repo_clone_store` / `$env:BOB_REPO_CLONE_bobiverse` (bare job mirror before fleet install). `git -C <bare> fetch origin refs/pull/<n>/head` then `worktree add` from that bare. Pin: `common/tests/test_fr13752_install_fetch_head_bare_clone.py`.
- **FR #14025 install fetch blocked playbook:** complements #13752 with operator steps and PowerShell `Get-BobiverseJobBareClonePath` / `Get-BobiverseJobRepoClonePath`. Pin: `common/tests/test_fr14025_install_fetch_locked_playbook.py`; CLI: `python common/scripts/job_install_clone_playbook.py`.
- **FR #14038 legacy `bobiverse-clone`:** when `git fetch` on the fleet install hits FETCH_HEAD Permission denied, `repo_clone_store` also resolves existing `D:\ai\agentic_irc\worktrees\bobiverse\bobiverse-clone` (and `bobiverse-clone` under `BOB_JOB_WORKTREE_BASE`) before bridge provision. Pin: `common/tests/test_fr14038_legacy_bobiverse_clone.py`.
- **FR #11465 ENOSPC mid-checkout:** when MRB `git worktree add` under `C:\ai\worktrees` dies with `No space left on device`, run Clear then set `BOB_JOB_WORKTREE_BASE` to a roomy drive (e.g. `D:\ai\worktrees`) before retry; GIVEUP `worktree-create-failed:disk` if both bases still fail. Pin: `test_fr11465_mrb_enospc_worktree_playbook.py`; full steps in **Job worktree ENOSPC (FR #11465)** above. Do not park under `harvest/SKILL.md`.
- **Swallowed AttributeError fallbacks (class of MRB #8544 / fix #8547 / tip #8549):** when a helper catches `AttributeError` (or similar) and silently falls back to a default, probe the real API name with a tray-slot or hostile test (example: nonexistent `load_worker_start_model` vs real `load_worker_start_config`). Do not trust the silent default. Durable home is this book, not `harvest/SKILL.md` (wrong-book tip #8548 closed; tip #8549 only parked `docs/intake-harvest/`).
- **Digest #10019 / harvest #10104 (`enablePullRequestAutoMerge` refused):** when `gh pr merge --auto` fails with GraphQL `enablePullRequestAutoMerge` (pull request unstable or not clean enough), post the PASS board with head SHA, comment `merge-on-green pending` on the PR, then DONE at once (FR #3948). Do not run plain `gh pr merge`, do not `gh run watch` / `gh pr checks --watch`, and do not retry auto-merge in a loop; Jeeves `mrb_merge_on_green` merges when checks are green on that SHA. Same hand-off when auto-merge arms on some child PRs but refuses on siblings in one MRB batch (#10070-#10075 class). Do not park this playbook only under `harvest/lessons.md` (promote here).
- **pytest-ascii-bom on inherited `.ps1` (class of #8550/#8551/#8565 / FIX #8543):** when CI `pytest-ascii-bom` fails on a BOM-less `.ps1` with U+2014 (often inherited `Update-BobFleet.ps1`) and `origin/main` is also red on the same gate, push an ASCII-safe one-liner onto the **open tip** (em dash -> ASCII hyphen), then PASS and arm merge-on-green; do not fold for behind-only (FR #4649); do not poll CI (FR #3948). On FIX for an MRB-FAIL tip: same push onto the existing head; do not open a second PR. Do not park this playbook under `harvest/SKILL.md` (wrong-book tips #8550/#8565).
- **pytest-ascii-bom fold when main has the ps1 fix (MRB #10974 / harvest tip in_056f254bc62e4a25 MOVED):** when the tip is red on `pytest-ascii-bom` for an inherited stale `.ps1` but `origin/main` already landed the ASCII fix (class of PR #10737 / `Start-Bob.ps1`), fold `origin/main` (main-fixed gate; not behind-only), resolve intake merge keeping `_finalize` paths intact, then re-run `check_conflict_markers` + tests before PASS. Complements tip-push when main is also red (#8550). Do not park under `harvest/SKILL.md`.
- **FR #9881 soft tip proceed + Prefer (A):** when the only red required check is `pytest-ascii-bom` and `build-jeeves` is green, tip/MRB must not uniquely park FIX-CI (`failure:pytest-ascii-bom` soft rollup; `tip_may_proceed_soft_ascii_bom`). Prefer (A): rewrite via `Write-BobiversePs1AsciiNoBom.ps1` / `bobiverse_ps1_ascii.py write`, and body-files via `Write-BobiverseUtf8NoBom.ps1` / `UTF8Encoding($false)`. Policy: `bob/docs/fr-9881-pytest-ascii-bom-tip-policy.md`.
- **FR #9881 `pr_still_open` FIX enqueue (MRB #10966 / harvest tip #10969 MOVED):** when FR #9881 soft-skips FIX-CI, `enqueue_fix_ci` must pass `pr_still_open=True` so done[] MRB PASS pulls stuck only on `pytest-ascii-bom` still get FIX offers. Hostile: `jeeves/tests/test_fr9881_soft_ascii_bom_tip_proceed.py` (`test_fr9881_fix_ci_skip_reason_soft_allow`); docs/mrb-10966 pin when merged. Do not park this playbook under `harvest/SKILL.md` (harvest CAST IRON).

- **MRB airc / product transport defaults vs FR acceptance (class of MRB #8044 / FR #7999 / FR #8057):** judge default order against the FR literally. Current #7999/#8057 acceptance is WSS first (`wss,tls`); #8052 wrongly flipped to `tls,wss` on a stale line and #8057 restored it. If acceptance says TLS first then WSS, the tip default must be `tls,wss`. FAIL, land one stacked fix, then re-PASS the tip. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #8054).

- **PowerShell -match hostile pins (MRB #11170 / harvest tip #11203 MOVED):** when pytest asserts a PowerShell `-match` needle that contains `[^)]`, pin with literal substring `in` (for example `r"\(D;;[^)]*;;;BA\)" in block`), not Python `re.search(r"\(D;;[^)]*;;;BA\)")` --- in Python `[^)]` is a regex character class, not SDDL text. Hostile: `common/tests/test_fr11051_airc_hide_system_status_guard.py`. Do not park under `harvest/SKILL.md`.

- **FR #11143 locked-bullet regex probe (MRB #11200 / harvest tip #11207 MOVED):** before PASS on `_MRB_SKILL_PLAYBOOK_RE` / `locked bullet` intake tweaks, probe that substring alone against a vision-only harvest lesson so CAST IRON vision edits do not false-positive into `bobiverse-bob-job-mrb` routing. Hostile: `common/tests/test_fr11143_harvest_mrb_diff_vs_main_locked_lesson.py`, `common/tests/test_mrb11207_harvest_no_locked_bullet_intake_playbook.py`. Do not park under `harvest/SKILL.md`.

- **Airc CS-07 / FR #11052 service-net host (harvest tip in_1e609bab85de450e MOVED / MRB #11185):** prefer `airc-service-net.exe` in Install-AircConsole; Pack must run Build-AircServiceNet; CI MZ check on build-airc-service-net; PyInstaller home args acceptable only on the legacy airc.exe path until .NET IRC lands.

- **MRB airc .NET console verb PRs (harvest tip in_4564f0c658654ae9 MOVED / MRB #11183 / #11185):** add shell auth-deny integration parity with STATUS; pytest pin Get-Process vs JOB GET regex before PASS.

- **Per-component CI (FR #7276 / FR #7524 / MRB #7540 / FR #8833):** Plan CI and source live in SimonBarnett/skills-visionary; bobiverse keeps only `bob/agents/plan/README.md` and vendors `PlanAgent.exe` at pack (FR #9354). Pin exactly one workflow owner for in-tree paths; `git add -f` `.github/workflows/*` when the job worktree `.git/info/exclude` ignores `.github/*`. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #7542).

- **Locked Windows atomic replace (class of FR #7518 / MRB #7536):** tip needs retry+backoff on WinError 5/32 plus one crash_report and keep-last-set; unique tmp + stale `*.tmp` cleanup. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #7539).

- **WinPS Get-FileHash missing (FR #7355 / class of MRB #7311):** before FAILING a product PR, check process env `PSModuleAutoLoadingPreference=None`; `Import-Module Microsoft.PowerShell.Utility` can still leave `Get-FileHash` missing. Hash with `Get-BobiverseFileSha256` (`System.Security.Cryptography.SHA256`) and the same fallback on the SeatDisk hardlink path (FR #7550). Do not park a second copy under `harvest/SKILL.md` or `bobiverse-fleet-ops` (moved from harvest tip #7357; harvest tip #7636).
- **FIX with stacked fix PR already open (MRB #6336 / flamingo harvest):** when FIX is offered for an MRB-FAIL tip that already has a stacked fix PR targeting the tip branch, merge that fix PR into the tip; after the fix is on the tip, verify the tip SHA (`gh pr view` / `headRefOid`) and run local pytest on that tree before `DONE FIX` with the assigned product PR URL so chair requeues MRB. Do not park this playbook under `harvest/SKILL.md` or stub `harvest-agent-skills` in customer repos (hours-mcp tip #31 MOVED here).

- **cloud_seats_suppressed_detail hostile pin (MRB #10947 / harvest tip #10967 MOVED):** pin `resolve_bob_cloud_disabled` before `read_bridge_seat_target_detail` in `cloud_seats_suppressed_detail`; `empty_online_disabled` is module-level and must not be treated as an early gate that suppresses cloud alone (see `test_fr10573_cloud_seats_suppressed`, `test_flamingo_cloud_only_pin`). Do not park MRB hostile pins under `harvest/SKILL.md` (harvest CAST IRON).


- **MRB diff shrinks after vision on main (MRB #11106 / harvest tip #11137 MOVED):** once origin/main absorbs most FR vision edits, the tip diff vs main is small; still hostile-read net-new skill/docs lines and pin any new LOCKED acceptance bullets via tests or docs/mrb-N. Do not park under harvest/SKILL.md (harvest CAST IRON).

- **MRB tip stacks ear-nack on merged offer-gate (MRB #10923 / #10926 / FR #10921):** when the assigned tip would stack ear-nack onto acceptance already on main via another clean branch PR, FAIL-supersede the duplicate tip (close unmerged citing the merged PR) and re-verify pytest on origin/main before DONE MRB ... PASS. Do not park this playbook under harvest/SKILL.md (harvest CAST IRON; tip #10933 MOVED here).

- **MRB-ALL batch (class of redqueen MRB-ALL 2026-11-13):** re-list open PRs every batch --- prior self-MRB tips may already be gone; merge every remaining non-self non-draft tip in the same turn. Do not park this playbook under `harvest/SKILL.md` (move/fold here).
- **Stuck PR head after stacked tip fix (FR #7171 / class of #7142 -> #7155):** when a stacked fix merges into the tip branch but `refs/pull/N/head` stays on the old SHA, do not wait for GitHub to reattach --- open a mainland fix PR targeting `main` immediately. Do not park this playbook under `harvest/SKILL.md` (move/fold here).
- **Hostile skill-pin refresh after product FR rewrite (class of FR #6522 / mrb3807 / FR #5190):** when a later FR rewrites a product skill and drops an older FR citation (example: FR #5190 dropped FR #3774 from bobiverse-airc-troubleshooting), update the hostile skill pins to the current behaviour sentences and the new FR instead of restoring the obsolete citation. Do not park this playbook under `harvest/SKILL.md` (move/fold here).
- **Combined startup contract wiring (class of #6291/#6296):** when a tip adds `assert_ear_dispatch_contracts` (or any combined startup contract), MRB must pin that `main()` calls the combined helper --- tip tests that call the helper directly do not prove startup wiring. Do not park this playbook under `harvest/SKILL.md` (move/fold here).

- **Tail module def past a fixed byte slice (class of MRB #2809 / FR #6674 / #10729):** when a hostile pin uses `text[i : i + 1200]` and the tail `def` in a module grows, assertions fall outside the window (example: `start_from_ear` in `ear_cloud_workers.py`). Slice from `def name` through the next module-level `def` or EOF (`src.find("\ndef ", i+1)`). Do not park this playbook under `harvest/SKILL.md` (harvest tip #10740 MOVED here).

- **FR #4925 foreign `gh pr checkout`:** never checkout another repo's PR from the bob install CWD; use a `%TEMP%` worktree/clone. Install remote bobiverse + foreign `--repo` is a refuse/warn (`Assert-BobiverseForeignPrCheckout.ps1`).

- **FR #4906 conflict FIX re-offer:** conflict_blocked resync must call offer_dirty_conflict_fix (not bare enqueue_conflict_fix) so DONE same-SHA conflict FIX re-offers; !assign FIX accepts CONFLICTING/DIRTY even when checks are green.
 (skill records #1223-#1457)

- After a sibling merge leaves your MRB head CONFLICTING: merge `origin/main`, keep both soft-cap and StrictMode `@()` wraps; `Closes` only remaining open FRs when the twin is already closed (harvest #1694).
- Never let an unrelated docs/vendor/product PR `Closes` a `label:skill` harvest issue; strip wrong `Closes`, use `Refs`, close the harvest record separately when lessons are already on main (harvest #1674 / MRB #1660).
- When a harvest tip already closed the product issue, still PASS and merge the product tip. Note the early close as ACCEPTABLE. Reuse the docs/mrb hostile pin.
- When a docs/mrb hostile companion supersets an open product tip: PASS the assigned companion, keep `Closes` on the tip that lands product acceptance, re-arm `--auto`, and do not fold merely-behind MERGEABLE tips (FR #4649); product and companion may both carry auto-merge. (context: a-search MRB #3955 companion of #3953)
- A harvest tip that only restates a product MRB and whose body Closes the product issue is FAIL-superseded. Do not merge it: that merge would close the product issue while the product tip is still open. The durable home is the product tip. Put Refs on the harvest tip, not Closes.
- **Partial FR ACCEPTABLE drift (harvest #1663 / MRB #1645):** SkipTidy autostart PASS when TipForm Restart still tidies is intentional; leave explicit follow-up issues open; run `check_conflict_markers` before merge; fold `origin/main` only under FR #4649.
- **Offer-order fixtures + deferred precompute (MRB #3265 / tip #3269; tip #3273 / fix #3272):** hostile/FR tests for kind+number offer order must use full `owner/repo` pull URLs — bare repo ids can sort correctly in `ordered_unaccepted` while `mrb_row_offerable` skips them. After FR #3205 MRB-first order, fixtures that previously assumed the first offer was FR `#1` must assert against the **offered id** (not a hard-coded FR `#1`); merge the product PR, then one fix/docs PR. **ACCEPTABLE drift:** continuous background precompute may stay deferred when the zero-GitHub `!bored` path already lands via fresh precompute / resync / post-offer rebuild (FR #3205). Do not park this playbook under `harvest/SKILL.md` (move/fold here).
- **Helper already on main / env-only red synth (MRB #3145):** when the assigned FR’s code helper already landed via an earlier merge, **PASS** a remaining docs + dedicated-tests PR that still closes the issue acceptance. CDK/`npx cdk synth` fails on a seat without `aws-cdk` are **environment** — confirm the **same** fail on a clean `origin/main` checkout before treating them as product FAIL. If intake parks this under `harvest`, move it here.
- CONFLICTING/superseded duplicate PR: FAIL board, close the PR, DONE FAIL; never force-merge (harvest #1609). CONFLICTING with open acceptance still uses one fix/rebase PR. Mere CONFLICTING unique heads: merge main, resolve, re-test.
- After DONE PASS, if the fix PR races closed unmerged: open a land PR from the known-good tip onto current main, merge, verify `origin/main` contains the lesson (harvest #1981 / MRB #1847).
- CONFLICTING/superseded duplicate PR: FAIL board, close the PR, DONE FAIL; never force-merge (harvest #1609). CONFLICTING with open acceptance still uses one fix/rebase PR. Mere CONFLICTING unique heads: merge main, resolve, re-test. Harvest-log append races: keep both dated sections (FR #1757 / #1750).
- Skill/docs diffs: mid-bullet insert leaving orphan continuation text is FAIL even when code is green (harvest #1616 / MRB #1608).
- The implementing seat must GIVEUP self-MRB and ask the chair for a different seat; a green local test run is not a non-author MRB. Full wire: **Self-MRB** section above.

- MRB PASS requires the claimed tests, a clean/rebased branch, and the merged PR's `Closes` lines. When an acceptance contract changes, expect a focused fix/nits PR and rerun the hostile tests rather than accepting stale evidence.
- Chair side (FR #1585 / harvest #1613): an open GitHub pull must survive resync even if ledger `mrb_done` was stamped early — `mrb_already_done(pr_exists)` keeps open PRs; resync clears stale stamps.
- After merge: switch to `main`, fast-forward from `origin/main`, sync the installed tree, and restart only the relevant service. Do not treat a harvest/MRB record as a new FR row.
- **Behind-main + nits (harvest #1647 / MRB #1629 / harvest #2740 / FR #4649):** never fold just because the PR is behind; fold only when CONFLICTING/DIRTY or CI failed on a main-fixed issue; put additive hostile tests on `docs/mrb-N`; missing `Duplicates closed:` is a body nit (close harvest twins as not planned); PASS without a fix PR when only body/docs nits remain and tests are green. For Jeeves `!status` / frozen-VERSION style FRs, pin `Client.__init__` `_process_started` and `Build-Jeeves.ps1` `--add-data VERSION` (install-root resolve) on that docs/mrb-N PR (MRB #2733 / FR #2728).
- **Harvest promote MRB (harvest #2296 / MRB #2289):** merge skill PR first → then `docs/mrb-N` hostile-test PR from **new** `origin/main` → verify skill issue closed via `Closes` before DONE PASS.

## Harvest digest (lessons audit 2026-10-06)

Generalised from 372 harvested lessons that never reached this book (audit for FR #2705). The per-lesson table is in `common/docs/harvest-lessons-audit-2026-10-06.md`.

**Digest audit path (MRB #2718 / #2763 / #2765):** harvest-digest skill PRs that cite `common/docs/harvest-lessons-audit-2026-10-06.md` keep that citation when the file exists on the tip/`main`; if it is missing, drop the dead path on `docs/mrb-N` and pin digest bullets with a hostile test module (same pattern as docs/mrb-2717 for job-irc).

**Complementary digests (MRB #2719 / #2765):** FR #2705 job-mrb audit digest bullets that restate Self-MRB/CONFLICTING themes are complementary digests (PASS + pin on `docs/mrb-N`), not FAIL-duplicates; still drop a missing `harvest-lessons-audit-2026-10-06.md` citation on that docs PR.

- **Self-MRB is machine-id when another machine has a free seat (FR #9401 / #9478):** a seat that opened, authored or pushed commits to the PR under review (including a `docs/mrb-N` PR stacked on its own tip) must ACK then GIVEUP with `reason=self-MRB`. NACK only before any work, and never DONE PASS/FAIL. The chair also refuses same-machine siblings while another unpinned machine has a free/idle seat (`free=`); busy-only other-machine does not strand author-machine idle seats. Sole-box fleets still allow siblings. **FR #9480** multi-machine `author_seats` stay exact-seat only. The chair stamps `author_seat`/implementer on DONE and on `edited`/`synchronize` webhooks; a seat that only cited another seat's PR is informational (`FRW`) and does not block review. (42 lessons: harvest #2310, #2247, #2222, #2219, #2217, #2213 +40 more, 5 held intake rows; updated FR #9401 / #9478 / #9490)
- **Re-offered or already-merged MRB:** ACK, then re-verify on `origin/main`: merge commit present, `Closes` closed the issue, claimed and parent tests green, board posted. DONE with the same verdict and the assigned PR URL. Do not merge again or open new worktrees. Additive hostile gates still go on `docs/mrb-N` from the new main tip. Repeated re-offers after DONE are a chair purge gap: comment on the existing issue. (79 lessons: harvest #2220, #2218, #2214, #2205, #2066, #2154 +68 more, 23 held intake rows)
- **CONFLICTING or superseded heads:** compare with main first. If the acceptance already landed through another PR, post a FAIL-superseded board, close the duplicate and DONE citing the assigned URL. Never revive a closed head and never force-merge. If the head is unique, merge `origin/main` keeping both sides (for example both dated `skill-harvest-log` sections and both `Claim` fields), re-test, then merge. Fix PRs branch from `origin/main` after the original merges. When two open PRs fix the same gap, keep the fuller one and FAIL-close the subset. (109 lessons: harvest #2316, #2288, #2271, #2259, #2255, #2249 +101 more, 13 held intake rows, 1 recovered receipt)
- **Pre-merge hygiene gates:** run `check_conflict_markers.py` (or grep `^<<<<<<<`) before every merge. Reject mojibake, C0 controls (a `\x08` that eats the first letter of a book name), new files without a trailing newline, and unreachable code after `return`/`raise`. New `.py`/`.ps1` read by WinPS must be ASCII, or carry a BOM where the encoding gate demands one. Write `gh pr` and board bodies with `--body-file` as UTF-8 without BOM so `Closes` still links. (35 lessons: harvest #2169, #2041, #2038, #2021, #2009, #1856 +17 more, 12 held intake rows)
- **FR #4718 MRB FAIL queues FIX:** when the newest board is FAIL at the live head and no linked fix PR is open, resync and DONE MRB FAIL queue one FIX (not another MRB); stamp the failing seat so it is not re-offered; `!assign FIX` accepts green PRs with that board. Worker seats still open exactly one fix PR when they can. **FR #5142:** the FIX seat pushes that companion commit onto the assigned tip and closes the companion as duplicate so the original PR carries the fix (example: FIX#5138 tip fa47fb8a, companion #5139 closed). **When a FIX companion commit is already on main via the parent PR:** close the companion as duplicate instead of rebasing it. **When the FAIL fix is already on the assigned tip:** re-review that SHA and PASS if hostile pins are green (do not FAIL again for the same finding). (moved from harvest tip #7328; MRB #7305). **FR #4800 carve-out:** harvest-lesson tips closed unmerged with FAIL-supersede / CLOSED / MOVED / not-useful boards must `DONE MRB … PASS`; chair skips FIX enqueue for those tips even if a seat mistakenly posts `DONE FAIL`.
- **Hostile tests:** merge the product PR first, then put additive hostile tests on `docs/mrb-N` from the new main tip, and gate that commit on the pytest exit code. Prefer behavioural tests to string-contains checks: a PR that claims `assign_row` acceptance needs a test that calls `assign_row`. Parse PowerShell Assert scripts as well. Overlapping hostile suites from an earlier docs PR are additive, not a FAIL. (27 lessons: harvest #2264, #1362, #1146, #716, #1051, #590 +3 more, 17 held intake rows, 1 recovered receipt)
- **Verdict boards are not FR work:** issues labelled `mrb-pass` or `mrb-home` (verdict and home boards) get ACK then GIVEUP or DONE with the issue URL, and are never implemented. `mrb-fail` remediation issues have been offerable FR work since #2464. MRB-checklist issues assigned as FR: run the verify suite, comment the evidence and close; an FR seat never merges the target PR. (77 lessons: harvest #2297, #2281, #2162, #1957, #1872, #1713 +92 more, 21 held intake rows, 2 recovered receipts)
- **Prove the claim literally:** routing claims need explicit cases (empty labels, line-text skip, pull-URL repo match). State transitions must fire at the right wire event (`on_offer` at assign, `on_ack` only on ACK, no fan-out of remaining work to every seat). Intentional agent-overlay ordering, such as keep-the-flow first, is not a nit. (3 lessons: harvest #775, #723, #614)

## Harvested lessons
- **fr-9130 MRB fold keeps sentinel (MRB #10906 / #10911):** when fr-9130 already has ctypes SCM sentinel inline, MRB fold keeps the helper and both FR10901/FR10903 test modules. Do not park under `harvest/SKILL.md` (wrong-book tip #10911 closed; moved here).
- MRB on already-merged PR: hostile pin run local-only; cite on board without tip push.
- **Conflict-fix MRB when PR already merged (FR #10888 / intake in_f0488e4435b04221):** the conflict-FIX fold commit merged before the MRB seat arrived --- re-verify on `origin/main` (parent merge SHA plus fix-head on main), hostile-run scoped-prepare pins from that main tip without a conflict-FIX merge worktree, board cites both SHAs, **DONE PASS** without `mrb_merge_gate` merge (class of MRB #981). Do not park this under `harvest-agent-skills` (wrong-book tip landed on priority-mcp PR #984 until bobiverse promotes it).
- **Hot-assign MRB when PR merges mid-review (intake in_377d947b4dcb4637 / MRB #10894):** before DONE on a still-open hot assign, `gh pr view --json state` --- when `MERGED`, skip `mrb_merge_gate` / merge, confirm a sibling seat posted PASS and `Closes` closed the issue, then still ACK and **DONE MRB … PASS @ head SHA**. Do not park under `common/.grok/skills/harvest` (CAST IRON: harvest SKILL forbids harvest-lesson MRB playbooks here).
- **MRB head closed before board (FR #11169):** when `gh pr view --json state` is `CLOSED` (unmerged overlay duplicate / batch close while this seat still holds ACK), do not post MRB PASS and do not run `mrb_merge_gate.py`; **GIVEUP MRB … mrb-head-closed**. `mrb_merge_gate` and worker FINISH prompts refuse merge on non-OPEN heads.
- When many open PRs fail build-jeeves because test_fr8645 wants the ocStopClosed early-return line and origin/main already has that line with green CI, fold origin/main. Do not file a new product FR and do not FAIL every tip.
- DIRTY/CONFLICTING with auto-merge armed: `gh pr view mergedAt` before fold or force-push; GitHub may merge the fold commit while the seat rebases to one commit on main (MRB #10465). Prefer a merge commit onto current main before arming auto-merge when `mergeStateStatus` is DIRTY.
- When mergeStateStatus is DIRTY, fold main before PASS; reconcile Bobiverse-Common function inserts keep-both; hostile string windows must span full def not fixed char count (MRB #10712 widen test_fr10601).
<!-- harvest-tip:intake-in_4597d42f818f4bae -->
- Ear copilot: fold when DIRTY after sibling merges land on same branch before PASS push (FR #11469; hostile test_mrb11458 forbids this under harvest-lessons-eof).
- **DIRTY MRB fold rename + wiring (MRB #11235 / intake in_f5ed666f5fa94cd3 / harvest tip #11239 MOVED):** when main adds wiring tests and the tip renames the overlay marker to `apply_shrink`, fold `origin/main` keep-both: keep main's new tests and the tip's marker rename; hostile pin `apply_shrink` in `test_fr11068_bob_seats_frozen_overlay`. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
- **Hostile wiring pin uses call-site anchor (MRB #11234 / harvest tip #11242 MOVED):** `text.index("_maybe_startworker")` hits the method `def` before the PRIVMSG handler chain; anchor on the call-site substring (for example `if self._maybe_startworker(src, target, body`) and pin order inside that chunk (`test_fr11068_irc_agent_handler_wires_maybe_seats`). Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
- **Stall detector vs offer path (FR #10999 / #11216 / #11217 / intake in_4b23f5fffd0446f1 / harvest tips #11220 and #11224 MOVED):** when `_mrb_idle_block_reason` drops chair author blocks, `stall_detectors._idle_blocked` must still call `nick_is_row_author` before idle-block checks so row authors do not count as healthy-idle escape hatch reviewers. In `detect_self_review_deadlock`, pin `nick_is_row_author` on the idle `return []` path before treating an idle seat as an eligible reviewer (`_idle_blocked` alone is not enough across multi-row cross-giveup heal gates; class MRB #11219). Do not park this playbook under `common/.grok/skills/harvest` (CAST IRON: harvest SKILL forbids harvest-lesson MRB playbooks there).
- **Focus seed MRB pins (MRB #11303 / harvest tip #11305 MOVED):** when hostile-reviewing `ensure_default_medium_focus` focus-seed FRs (FR #11302), pin in the same test module that `discover_repos` unions `focus.repos` (FR #3146), not only the seed helper calls. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_7300ac3100be45f1 -->
- **Hostile MRB pins (MRB #11319 / harvest tip in_7300ac3100be45f1):** orphan docs/mrb-N pins must call the same helper as production (pin `stall_detectors._live_abandoned_mrb_row` with realistic row/live fixtures --- not vacuous `detect_self_review_deadlock` with empty idle).
<!-- harvest-tip:intake-in_ens_f07ebfa62c1a -->
- **mrb_merge_gate exit 2 no-pass-board (MRB #11448 / harvest tip MOVED):** when `mrb_merge_gate.py` exits 2 because no `## MRB board` with `**Verdict:** PASS` is visible yet, post the PASS board with `gh pr comment`, retry the gate once, then merge or `merge-on-green pending`. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_4597d42f818f4bae -->
- **Ear copilot DIRTY fold after sibling merge (FR #11468 / intake in_4597d42f818f4bae / harvest tip #11459 MOVED):** fold when DIRTY after sibling merges land on same branch before PASS push --- merge current `origin/main` when `mergeStateStatus` is DIRTY or CONFLICTING (not merely because the head is behind); run `check_conflict_markers.py` and the relevant fold/hostile tests; PASS only after the verified pushed head. Keep auto-merge / moved-head safeguards. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_24dde3b5a31b -->
- **Cloud FR-to-MRB same instance (FR #10999 / harvest tip / MRB #11490):** after FR DONE on cloud, expect MRB assign to the same instance; seat must GIVEUP self-MRB even when the chair offers it — never DONE PASS/FAIL from the implementer (worker skill duty; chair no longer self-blocks per FR #10999).
<!-- harvest-tip:intake-in_ens_3e1e1202f6e9 -->
- **Late-merged MRB (MRB #13718 / intake in_ens_3e1e1202f6e9):** post PASS board at head SHA; when the product PR is already MERGED, `mrb_merge_gate.py` exit 2 is expected (PR not OPEN) --- skip merge, verify `Closes` closed the issue and run targeted pytest on `origin/main`, then `DONE MRB … PASS` at the head SHA. Distinct from MRB #11448 exit 2 (no PASS board yet). Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_bf4aeb601c37 MOVED from harvest PR #13745 -->
- **MRB pack scripts (MRB #122 / intake in_ens_bf4aeb601c37):** forbid MSI/chair globs (`jeeves-*.msi`), not bare `jeeves-*` when the recipe ships `jeeves-agent-AGENTS.md`. `Pack-JeevesAgentRelease` must not reject AGENTS markdown via a broad chair prefix. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_e384076417dc4a09 -->
- **jeeves-mcp !build pack (intake in_e384076417dc4a09):** hostile MRB on jeeves-mcp !build pack: pytest pins are insufficient - run allowlist/order tests before PASS. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_5213f7b4d72a MOVED from harvest PR #13758 -->
- **Install FETCH_HEAD Permission denied (MRB #13758 / intake in_ens_5213f7b4d72a):** when `git fetch` on the fleet install hits `cannot open .git/FETCH_HEAD: Permission denied`, sparse-clone under `BOB_JOB_WORKTREE_BASE` (or bridge bare clone via `repo_clone_store`) and `git fetch origin pull/<N>/head` (or `refs/pull/<N>/head`) before `worktree add` at `headRefOid`. Complements FR #13581/`BOB_REPO_CLONE_bobiverse` and step-2 pull head fetch. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_48939e0505d7 -->
- **MRB digest with hold label (MRB #13742 / FR #13781 / intake in_ens_48939e0505d7):** when a child MRB sits under a held `fr-digest` parent, post the PASS board and send `DONE MRB ... PASS` but do **not** run `mrb_merge_gate --merge` or arm auto-merge until the operator removes `hold` from the digest parent. If the tip is DIRTY after sibling merges, fold `origin/main` after unhold, not while the digest stays held. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_146f51e84c83 MOVED from harvest PR #13779 -->
- **Parallel WTS rename fold (MRB #13742 / intake in_ens_146f51e84c83 / harvest tip #13779 MOVED):** when main lands WTS export renames (e.g. PR #13743) while an EntryPoint tip pins case-sensitive P/Invoke names, fold keep-both: keep main renames plus tip test_fr13740 exports checks. Linked digest #13738 with label hold blocks merge via mrb_merge_gate even when the product PR Closes the parent FR --- post held not merged, then DONE. Do not park under common/.grok/skills/harvest (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_660156c6dd08 MOVED from harvest PR #13875 -->
- **WTS EntryPoint vs CodeRabbit (MRB #13875 / intake in_ens_660156c6dd08):** when CodeRabbit nits bare P/Invoke `EntryPoint` W/A suffixes but `SeatUserChecks` wts-exports passes on a live Windows seat (`SelectLoggedOnLive` plus test_fr13740 pins), trust exports self-check and seat pytest over the suffix nit. Do not park under common/.grok/skills/harvest (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_bea43795f524 MOVED from harvest PR #13796 -->
- Pin resync enqueue reconcile with inspect.getsource anchor before the force-refresh merge block when offer-gap class #11390 fixes land in gitclaim.
<!-- harvest-tip:intake-in_ens_474fe9882798 MOVED from harvest PR #13804 -->
- **MRB dead-code stub between real defs (MRB #13800 / intake in_ens_474fe9882798):** orphaned docstring-only lines between real `def` bodies (for example a removed `_load_clf` stub in `cmd_trace_stall.py`) are FAIL-class hygiene; deleting a two-line stub is PASS when `test_fr12177_monitor_chair_log_path.py` and `test_fr8580_monitor_shallow_install_root.py` stay green. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_9ab93a5acc23 MOVED from harvest PR #13818 -->
- When an intake FR restates bob-ear seat work already merged without Closes, verify main + HostChecks/pytest pins then DONE with the merged PR URL and close the issue by hand.
<!-- harvest-tip:intake-in_ens_8671be47ddf3 MOVED from harvest PR #13818 -->
- When held fr-digest children are all closed, archive_digest_gate_children_done plus fr_is_superseded blocks implement re-offer while GitHub issue stays on hold.
<!-- harvest-tip:intake-in_ens_e646f6bd2734 -->
- **Cloud MRB prime_cloud_seat_config (FR #13841 / MRB #13844 / intake in_ens_e646f6bd2734 MOVED from harvest PR #13848):** `prime_cloud_seat_config` must call `ensure_cloud_seat_job_worktree_base` before `prime_bobiverse_repo_clone_env`; on install `FETCH_HEAD` contention use `rebind_clone_after_install_fetch_failure`. Pin: `common/tests/test_fr13841_cloud_mrb_install_fetch.py`. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_43c20f7f535b MOVED from harvest PR #13910 -->
- **MRB roster CoreUnregisterChannels (MRB #13904 / intake in_ens_43c20f7f535b):** pin `RosterEngine.cs` `CoreUnregisterChannels` against Python `is_core_unregister_refused` parity before PASS on roster engine FRs (product merge PR #13904). Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_1acfdaaeac10 MOVED from harvest PR #13917 -->
- **Pre-hostile supersede probe (MRB #13909 / intake in_ens_1acfdaaeac10):** before hostile-reviewing an open MRB tip, `gh issue view <n> --json closedByPullRequestsReferences` --- if acceptance merged elsewhere, FAIL-supersede and close the duplicate without fold. Do not park under `common/.grok/skills/harvest` (CAST IRON line 267).
<!-- harvest-tip:intake-in_ens_5199e7f1774f MOVED from harvest PR #13932 -->
- **Priority tray parallel FR fold (MRB #13931 / intake in_ens_5199e7f1774f):** when main lands FR #13927 Common helper before FR #13928 MRB, fold keep-both: full discovery in BobDialogsCommon.ps1 parallel in Resolve-BobTrayPriorityAgentExe; Watch Get-BobTrayPriorityAgentExePath delegates. Do not park under common/.grok/skills/harvest (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_241418cb4a40 MOVED from harvest PR #13945 -->
- **intake.py stale rewrite (MRB #13941 / intake in_ens_241418cb4a40):** before PASS on `common/scripts/intake.py` FRs diff tip `intake.py` against merge-base `main` and FAIL when net deletions include `intake_gitjobs` or other main-only imports. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_5fdbfac37859 MOVED from harvest PR #13993 -->
- **intake.py whole-file regression stat (MRB #13993 / intake in_ens_5fdbfac37859):** before PASS intake.py FRs, `git diff --stat origin/main...HEAD` must not show whole-file regressions on `common/scripts/intake.py` --- restore that file from `origin/main` then apply a minimal patch (class of fix #13944 after MRB #13941). Complements merge-base import check above. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_ee6a2ce9bbce MOVED from harvest PR #13954 -->
- **AircServiceNet irc_ops MRB (MRB #13950 / FR #13942 / intake in_ens_ee6a2ce9bbce MOVED from harvest PR #13954):** legacy Python +o/+h docs are ACCEPTABLE drift when FR scopes AircServiceNet .NET only --- pin +o `OnMode` in `ChannelMemberMapTests`, not full `ChanPrivPrefixes` half-op coverage, when reviewing `HasChanPriv` / `IrcOpsAuth`. Do not park under `common/.grok/skills/harvest` (CAST IRON forbids harvest-lesson MRB playbooks there).
<!-- harvest-tip:intake-in_ens_975c99362fb9 -->
- fr-digest hold: MRB PASS @ head SHA, mrb_merge_gate exit 2 on linked hold label, DONE PASS without auto-merge until digest unhold.
<!-- harvest-tip:intake-in_ens_65a15181c80a MOVED from harvest PR #14070 -->
- **DIRTY MRB shared front-door test module (MRB #14068 / intake in_ens_65a15181c80a):** when folding main into jeeves/tests/test_fr_front_door_downloads.py, keep both origin/main pins and the tip `test_webhook_leads` (and siblings) in one folded file before push. Do not park under `common/.grok/skills/harvest` (CAST IRON line 267).
<!-- harvest-tip:intake-in_ens_59c9e5585594 MOVED from harvest PR #14125 -->
- **DIRTY FIX front-door digest child (MRB #14068 FIX / intake in_ens_59c9e5585594):** on CONFLICTING/DIRTY FIX, merge the origin/main test module wholesale into `jeeves/tests/test_fr_front_door_downloads.py` and keep main's `WEBHOOKS_INDEX` path when downloads `INDEX` already exists on the tip. Complements `in_ens_65a15181c80a` above. Do not park under `common/.grok/skills/harvest` (CAST IRON line 267).
<!-- harvest-tip:intake-in_ens_8f404d62b2bb -->
- **jeeves-mcp stacked MCP fold (MRB #14163 / harvest tip in_ens_8f404d62b2bb MOVED):** when SimonBarnett/jeeves-mcp #152 (systemprofile MCP skip) merges before #151/#150 gates land on the surviving tip, fold `origin/main` and re-merge `LooksLikeAccessDenied` plus the non-fatal GrokMcpBootstrap mcp list/register split (class of fix PR #153). After systemprofile MCP skip lands, re-merge LooksLikeAccessDenied and fatal list/register split before main. Do not park under `common/.grok/skills/harvest` (CAST IRON line 267).
<!-- harvest-tip:intake-in_ens_2353d9facbf7 -->
- Hot-merge MRB: shallow-clone main when install fetch denied; pytest PR tests + conflict markers; board without mrb_merge_gate
<!-- harvest-lessons-eof -->
