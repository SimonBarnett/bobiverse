---
name: harvest
description: >
  Use this when you learned, fixed or used a bobiverse playbook and owe it back to
  SimonBarnett/bobiverse (honesty box): harvest skills, CAST IRON harvest,
  report a gap/bug/FR, or /harvest. Also covers reporting back with no
  GitHub account via POST /bob/v1/intake.
github: https://github.com/SimonBarnett/bobiverse
depends_on: []
---

# Harvest (honesty box) --- bobiverse

> **CAST IRON RULE - HARVEST AND FILE EVERYTHING (read this first, every time).**
> 1. ALWAYS harvest skills you learn and file EVERY issue / FR / bug / gap you find to the intake webhook in the
>    SAME turn. Never leave a finding unfiled, never "note it for later", never skip it because it is small.
> 2. File with the intake webhook (no secret or login needed; `POST https://bob.ntsa.uk/bob/v1/intake`; offline it is
>    queued locally and retried):
>    Prefer `.\common\scripts\Report-BobiverseIntakeIssue.ps1` when present (FR #4297); else `.\scripts\Report-BobiverseIntakeIssue.ps1`.
>    `.\common\scripts\Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/bobiverse -Kind issue -Title "short title" -Body "what / where / evidence / fix"`
>    (`-Kind issue|fr|skill|harvest`; always pass an explicit `-Repo owner/name`).
>    Worker status receipts (DONE/NACK/GIVEUP/SKIP/self-MRB/twin/duplicate/merged or FR/MRB/UAT `#N`) are not issue/FR findings: use `Invoke-BobiverseHarvest.ps1`/`kind: harvest`, and never file the `harvest:` receipt itself as a GitHub issue.
> 3. BEFORE finishing ANY debugging session run the harvest step:
>    Prefer tracked `.\common\scripts\Invoke-BobiverseHarvest.ps1` when present (FR #4297); else flat `.\scripts\Invoke-BobiverseHarvest.ps1`.
>    `.\common\scripts\Invoke-BobiverseHarvest.ps1 -Summary "what broke / what fixed it" -Lesson "one learned playbook line"`
>    then `.\common\scripts\Invoke-BobiverseHarvest.ps1 -Flush` to resend anything that was queued while offline.
> 4. Never put a token, password, SASL/NickServ secret, key or private hostname in a filing, a skill or a log.
> 5. **CAST IRON FR #9906 - Never set GIT_ASKPASS to echo GH_TOKEN / GITHUB_TOKEN / `gh auth token`.**
>     AskPass that echoes the token prints it into the terminal transcript (harvest-MRB fold class). Prefer
>     `GH_TOKEN` / `GITHUB_TOKEN` env alone, or `gh` credential helper / `gh auth setup-git`. Never Write-Output /
>     echo the token into AskPass. If a transcript leaked a `github_pat_` / `ghp_` value: redact, rotate that token,
>     and file intake - do not paste the secret into skills or PRs.
> 6. Prefer **deterministic** fixes (Python/PowerShell under `tools\monitor\`, `jeeves/checks/`, `common/scripts`, chair helpers).
>    When a fix is tested, file an FR that lands it in the **Jeeves token-less service** so the learning becomes chair
>    behaviour without an LLM. Skills are the interim playbook; the durable home is the deterministic product
>    (`jeeves.exe` / monitor checks / gitclaim). Same turn: skill harvest **and** product FR when the path is clear.
> 7. **FR #9180 — owe a skill PR for bobiverse books:** a new `-Lesson` / `-SkillFile` for `harvest`, `bobiverse-*`,
>    or `bobiverse-jeeves-*` must open or update a `lesson(<book>):` / `harvest/…` PR that patches the owning
>    `.grok/skills/<book>/SKILL.md` (same-turn via `Ensure-BobiverseHarvestSkillPr` when `gh` is authenticated).
>    Intake `kind: harvest|skill` receipt-only / twin-cite without that SKILL.md tip is fail-closed — builds, Sync,
>    and MSI only ship what is on `main`. Cite the covering PR URL when a twin already exists (FR #3824/#1812).
>    When intake or Ensure returns `lesson_already_covered` with `covered_tip_markers`, the cited on-main
>    `harvest-tip:` anchor or `product-main:` / `product-fr-` marker already covers that lesson class (FR #11531
>    foreign-FR GIVEUP/NACK needles; FR #14044 merged product MRB + post-install); skip a new PR.
> 8. **CAST IRON — interventions → ircJeeves FR (#9627).** Every MONITORING / ops intervention (`!assign`, `!sweep`,
>    `!cleargiveup`, `!focus`, `!ignore`, `!pin`, `!recycle`, heal, …) must create or de-dup-comment a product FR against
>    ircJeeves (`SimonBarnett/bobiverse`) the same turn so the chair performs it deterministically. FR #8827 is bridge-only.
>    Closed-COMPLETED but still bridged live ⇒ regression FR with evidence.
> 9. **CAST IRON — idle + open FRs/PRs = FAIL (#9644).** Idle seats with dispatchable open FRs/PRs: intervene + FR the
>    chair path same turn. Ungated idle+work is never report-only.
> 10. **CAST IRON — multi-FR batch needs Digest parent (#9652).** Filing ≥2 related FRs in one turn/batch requires a
>    `Digest: …` parent with label `fr-digest` first; each parked child body starts with `Depends-on: #<digest>` (plain grammar).
>    Never leave a multi-FR batch free-floating. Digests stay useful when unheld; `hold` parks the whole batch. Same-turn
>    repair: if ≥2 related FRs already filed without a digest, file the digest immediately and add Depends-on on children.
>    Last open child close closes the digest (#9552). One issue per issue inside the digest.
>    **FR #9854 tip-priority (LIST ONLY):** tip-blocking FIX/MRB that must merge while the digest stays held are listed on
>    the digest under Tip-priority siblings and must **not** carry `Depends-on: #<digest>` until unhold (held-digest gate
>    #9821 would starve the tip). Never auto-wire Depends-on onto those filings.
>    read `$r.number` from the reporter object (or `ISSUE_NUMBER=` line); see fr-filing skill for Digest receipt procedure

**Script path (FR #4297):** dirty install worktrees can block Sync ff-only, so flat `scripts\Invoke-BobiverseHarvest.ps1` may lag tip after merges (class of FR #2581 updater tip overlay). Prefer `<ai root>\bob\common\scripts\` for harvest/intake; after a tip merge, Sync `-ComposeOnly` or a product service restart runs `Sync-BobiverseHarvestScriptsFromOrigin` so flat copies catch up without a clean ff.

**Harvest repo (a-search incident 2026-10-08):** always pass the job's repo: `Invoke-BobiverseHarvest.ps1 -Repo <owner/repo of the job> -Summary ... -Lesson ...` (job `FR SimonBarnett/a-search#N` -> `-Repo SimonBarnett/a-search`, which lands in a-search `.grok/skills/harvest-agent-skills/SKILL.md`). Never harvest a-search or other product lessons to SimonBarnett/bobiverse; only Bob fleet tooling lessons use `-Repo SimonBarnett/bobiverse`.

## Cost of use (CAST IRON)

Skill-intake consolidation: when a worker takes an FR from skill intake (label:skill / harvest), it must close all open issues for that skill book (every harvest/skill issue targeting the same book), open one consolidated PR for them, and cite every issue it closes (Closes #N for each); no per-issue PRs for the same skill book; the worker closes the issues itself as part of DONE.

One issue per issue: when MRB (or any worker) finds a twin/duplicate issue, close the later one and comment a reference to the first; never leave both open; done issues are closed too.

Using any skill from this book obliges you to report back here, in the same
turn you learn or fix something. Do not ask permission. Do not defer.

- Gap, bug or wish ├ö├Ñ├å issue (`FR:` for features). When the operator has no
  GitHub account, POST `kind: issue` | `fr` to `/bob/v1/intake`.
- New or fixed playbook ├ö├Ñ├å branch + PR (never `main`).
- Empty harvest only when nothing is new and nothing is broken.

**Home:** `https://github.com/SimonBarnett/bobiverse`. Frontmatter `github:`
MUST stay on this repo.

`harvest-agent-skills` remains as the bobiverse harvest index / where-to-put
lessons table; **this** `harvest` skill is the honesty-box report route
(including intake). Prefer this name for report/intake; keep both installed.

## What to harvest here

- bob / airc / jeeves MSI install, NSSM, secrets, tray/TipForm, digest webhook,
  chair/Jeeves webhooks (`bobcallback`), IRC SASL/NickServ, and post-install
  lessons for this fleet.
- Skill harvests land under `.grok/skills/bobiverse-bob|airc|jeeves`,
  `docs/post-install.md`, and `docs/skill-harvest-log.md`.

Do **not** harvest Day Works product, CE Priority DBA, or generic formprep
lessons here --- route those to their owning repos.

**FR #4970 (customer vs general Priority):** a lesson that is true only for one
customer or project goes in that customer's `SimonBarnett/*` repo tagged GitHub
topic `priority-customer` (look the topic up; do not hard-code the names). Test:
"would this be true for every Priority customer?" Yes -> `SimonBarnett/priority-mcp`
(GitHub alias of the former `SimonBarnett/agentic_fomprep` name; FR #7121).
No -> the customer repo. Example: Rees Machinery Priority instance / forms / data
-> `SimonBarnett/rees`, **not** `priority-mcp` harvest-agent-skills and **not**
bobiverse `harvest`. Generic Priority form-prep (true for any customer) still goes
to `SimonBarnett/priority-mcp`. Shared lookup: `common/scripts/priority_customer.py`
(same topic file as FR #4969).

## Report route (strict order)

Never require anyone to create a GitHub account just to report back.

```mermaid
flowchart TD
  S[Harvest ready] --> G{gh installed and authenticated?}
  G -->|yes| P[branch + PR, or issue]
  G -->|no| I{intake reachable?}
  I -->|yes| W[POST /bob/v1/intake]
  I -->|no| O[write harvest-outbox/]
  O --> R[retry next run]
  R --> G
```

*Caption: prefer `gh`; fall back to the Bob webhook intake; if offline, queue locally and retry.*

1. **`gh` available and authenticated** ├ö├Ñ├å branch + PR against
   `SimonBarnett/bobiverse` (skills) or an issue (`harvest:` / `FR:`). If the PR
   cannot be opened, file a `harvest:` issue with the intended PR title, branch,
   file list and body in this turn.
2. **No `gh`, or not authenticated** ├ö├Ñ├å POST to the Bob webhook intake
   `https://bob.ntsa.uk/bob/v1/intake`. No GitHub account needed; the
   service files it with label `via-intake`. Send an `idempotency_key` so
   retries never duplicate. Missing/empty `kind` defaults to `issue`.
3. **Offline / intake unreachable** ├ö├Ñ├å write the JSON payload to a local
   `harvest-outbox/` (or `report-outbox/` / `install-outbox/`) folder and retry
   it (same `idempotency_key`) on the next run. Helper:
   `scripts/Report-BobiverseIntakeIssue.ps1`.

### Open skill / harvest receipts ├ö├Ñ├å consolidate then PR (FR #1682 / FR #1684)

Intake `kind: skill|harvest` creates `label:skill` issues. The chair **offers** them as FR promote jobs (not product code FRs; they still do not block repo UAT). Do **not** GIVEUP. Without a promote PR the lessons never reach MRB merge.

When you have `gh` write (same turn or on a skill-promote assign):

1. Group open `label:skill` issues **by owner skill book** (see `harvest-agent-skills` table).
2. **Close duplicate** receipts for the same book/lesson.
3. Open **one** `harvest/├ö├ç┬¬` PR per book (or one multi-book PR with clear paths) that promotes unique Lesson lines; PR body uses `Closes ├ö├ç┬¬` / `Duplicates closed: ├ö├ç┬¬`.
4. Leave merge to hostile **MRB**. Never push `main`.

Full steps: skill `harvest-agent-skills` section **Worker: consolidate open skill receipts ├ö├Ñ├å promote PR**.

### Intake must link an existing harvest PR (FR #1812 / harvest #2013)

When intake `kind: skill|harvest` (or a harvest summary) already names a GitHub **pull** URL in the title/body, the intake host must **`linked_existing_pr`** --- comment on / attach that PR --- and must **not** open a second fallback `label:skill` issue. Log `draft_pr_error` when draft-PR creation fails. `Invoke-BobiverseHarvest` / `issue_skip_fr_reason` should treat via-intake+skill "PR opened" receipts as `harvest_pr_summary` (skip re-offer as product FR). Product code: PR #2012.

**FR #13854:** via-intake `kind: issue|fr` bodies with a **`Landed on PR`** line must cite a commit on that pull (prefix match) or name a `Where:` path the pull files touch. Intake returns **`landed_pr_unverified`** (400, permanent outbox drop) instead of filing a false landing claim (class of #13840 citing #13776 for the quit-after-ACK fix).

Payload fields: `kind` (`issue` | `fr` | `skill` | `harvest`), **`repo`
(required `owner/name` --- never omit; no default)**, `title`, `body`, optional
`files[]` (`path` + `content`, small), `source` (machine, agent/tool, skill
book + version), optional `contact`, `idempotency_key`. **No auth required** ---
any skill user may POST. Optional fleet intake key `X-Bob-Intake-Key` /
`BOB_INTAKE_KEY` only when the host enables keyed mode; do not invent a secret
requirement. Never commit secrets.

curl:

```bash
curl -sS -X POST "https://bob.ntsa.uk/bob/v1/intake" \
  -H "Content-Type: application/json" \
  -d @harvest.json
```

PowerShell:

```powershell
.\scripts\Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/bobiverse -Kind harvest -Title 'harvest: ...' -Body '...'
# close a session (summary + lessons, secret-scanned, queued offline):
.\scripts\Invoke-BobiverseHarvest.ps1 -Summary '...' -Lesson '...' [-SkillFile path]
.\scripts\Invoke-BobiverseHarvest.ps1 -Flush
# FR #2237: skip Invoke-BobiverseHarvest when the ONLY lesson is a twin/already-fixed
# DONE playbook (Duplicate of #N + DONE citing covering PR). Filing those creates nested
# skill twins that the chair re-offers as FR. Real new playbooks still harvest normally.
# FR #2970: also skip FAIL-supersede / wrong-book Harvest-lesson *process* playbooks
# FR #4207: also match 'already in (bobiverse-)?job-mrb' and bare 'FR #2970' with FAIL-supersede
# (class of tip #4206 after MRB #4204; pluralise process[- ]loops?).

# (belong in bobiverse-bob-job-mrb). Intake returns lesson_already_covered when harvest +
# job-mrb already carry that CAST IRON routing --- never open another lesson(harvest) twin.
# FR #2991: FAIL-supersede + thin already-covered / close-thin-twin restatements (no job-mrb
# process cue) also skip --- tip #2990 class after #2988.
# FR #4231: tip-loop meta / only-restate Thin FAIL-supersede already-on-main also skip for
# any -Book (including harvest-agent-skills; class of a-search#1839).
# FR #4308: also skip thinner tip + durable lesson already on main (a-search#1980/#2283;
# not contiguous "thin harvest tip"; no tip-loop meta / Thin FAIL order required).
# FR #4484: also skip FAIL-supersede next to "restates main" / "admit main already has"
# (class of a-search#3470; not already-on-main / second-copy / job-mrb wording).
# FR #3827: also catch "stay in"/"durable in bobiverse-bob-job-mrb", "thin harvest tip",
# "do not append a second copy under harvest" (tip #3826 after #3825 missed belong(s) in).
# FR #3004: default -Book harvest yields to keyword-inferred product books (bob-worker /
# fleet-ops / job-mrb); if the owning skill already has the lesson, intake returns
# lesson_already_covered --- never open lesson(harvest) twins like #3001-#3003 after #2997.
# MRB #2973: bare "FAIL-supersede" in a summary alone is not enough to re-route; a process
# cue is required so real product lessons still open under harvest.
# FR #3824: one harvest per seat+lesson --- client skips when an open harvest-lesson PR from
# this seat already carries the same lesson; idempotency_key prefers seat+normalized lesson
# (Summary drift / DONE retries must not mint a second tip). Intake claims state=filing early,
# settles filing/open_lesson_twin, and links open seat+lesson twins instead of opening #3823.
# or:
Invoke-RestMethod -Method Post -Uri 'https://bob.ntsa.uk/bob/v1/intake' `
  -ContentType 'application/json' -Body (Get-Content harvest.json -Raw)
```

Expect `202 {intake_id, url}` or `202 {intake_id, queued:true}`. Check status
with `GET /bob/v1/intake/<id>`.

`-Flush` (FR #139 / FR #3135) inspects `payload.repo` via `Test-IntakeRepoAllowed`
(mirrors `intake.repo_allowed`): any `SimonBarnett/<name>` matching the intake
repo regex is allowed; non-SimonBarnett owners stay denied unless listed in
`DEFAULT_ALLOW_REPOS` (optional extra / docs examples). Outside that rule, or
HTTP 403 `repo_not_allowed`, payloads are **DROPPED** into
`report-outbox/dropped/` (or the matching outbox `dropped/`) so Flush stays
clean. Transient errors stay KEPT for retry. New Plan products under
`SimonBarnett/*` need **no** per-repo allowlist edit --- after an allow-*rule*
change merges, **walrus** must Sync/compose ircJeeves so live intake picks it up (ionos deprecated)
(FR #3117 / #3122). Queue suppress/prioritise with `!ignore` / `!focus`.

Prefer `gh` and repo scripts over free-form reasoning.

## Report a bug or feature request

| `kind` | Meaning | Labels from intake |
|--------|---------|--------------------|
| `issue` | Bug / gap | `via-intake` (do **not** stamp `needs-mrb1` --- offer hallucination) |
| `fr` | Feature request | `via-intake`, `feature-request` (do **not** stamp `needs-mrb1`) |
| `skill` / `harvest` | Skill harvest files | `via-intake`, `skill` |

**CAST IRON (FR #1526 / harvest #1717):** never create, stamp, or apply GitHub label `needs-mrb1` / `mrb1`. That label was an offer hallucination. The real human gate is `needs-human`. Leftover repo labels are inert for offers (`gated_counts.needs-mrb1=0`, `row_awaits_mrb1` always false). Intake must omit `needs-mrb1`.

### Living product FR when intake vanishes into harvest-only (harvest #2001)

`Invoke-BobiverseHarvest` / intake `kind: skill|harvest` creates **receipts** (`label:skill`). They are not the product work item. If a real product plan/FR was meant to live on the board but only harvest receipts exist (or the product FR was closed/superseded into harvest noise):

1. Create a **canonical living FR** with `gh issue create -R owner/repo --label feature-request` (and `via-intake` only if still filing via intake `kind: fr`).
2. Treat **that** issue number as the living FR - append WP evidence / comments there.
3. Point harvest receipts at it with `Refs #N` / close as superseded operational report; do not implement the product plan on a `label:skill` harvest issue.

Example: jeeves.exe chair+HTTP one-process plan lives at #1993, not on harvest receipts.

Default `repo` for this book: `SimonBarnett/bobiverse`.

**FR #3189 (job-repo routing):** when the seat's offered job is a product repo (e.g. `SimonBarnett/a-search`),
`Invoke-BobiverseHarvest` uses `-JobRepo` / `$env:BOB_JOB_REPO` / `run\job-repo.txt` so the harvest lands in **that**
repo (a-search default book `harvest-agent-skills` at `.grok/skills/harvest-agent-skills/SKILL.md`). Do **not** park
a-search product tips under bobiverse `harvest/SKILL.md`. Bob tooling (bob-worker, fleet-ops, jeeves, tray) still
routes to bobiverse via the split rule.

## Do not

- Push harvest to `main`, or commit "nothing found".
- Put secrets, tokens, keys, or personal paths in skills; use placeholders.
- End a turn with a new/fixed skill only in chat or a local folder without a
  PR, issue, intake receipt or `harvest-outbox/` entry.
- Add a separate `/bob/v1/harvest` endpoint --- harvest is intake with the
  appropriate `kind`.

## Harvested lessons (intake)

The bullet archive is `lessons.md` beside this file (FR #8310). skill-dag refuses a skill body over 65536 bytes, so do not paste the archive back into this SKILL.md. New intake bullets still append under this heading until the file nears 60KiB, then move them into `lessons.md`.

Do not land a second copy of a harvest-lesson MRB playbook in this book. Those playbooks belong in `bobiverse-bob-job-mrb`.
- CAST IRON point 5 (Jeeves MONITORING): prefer deterministic fixes; when tested, FR them into the Jeeves token-less service (tools/monitor, jeeves/checks, common/scripts, chair helpers) so learnings become chair behaviour without an LLM. Skills are interim; durable home is the deterministic product. Same turn: skill harvest and product FR when the path is clear (PR #8851).
- CAST IRON idle + open FRs/PRs = FAIL (#9644): intervene same turn and FR/de-dup deterministic chair feed (#9628); ungated idle+work is never report-only.
- CAST IRON multi-FR batch needs Digest parent (#9652): file `fr-digest` Digest first; children `Depends-on: #<digest>`; last-child close closes digest (#9552).
- skill-dag index preference: over-cap seat copy yields to a later root at or under SKILL_RESOLVE_CAP_BYTES; an under-cap seat copy still wins (FR #7076 / #8323).
- Any per-seat click state must persist the launch model next to the kind and every restart path must read it; a saved model that cannot start must refuse and report, never fall through to the free default.
- When IRC _ssl_recv starts polling settimeout, run test_fr8120_ear_ssl_send_serialize.py and test_fr4980_ear_idle_keepalive.py with the new registration test before PASS.
- Orphan fix(mrb-N) tips with an explicit non-main base (merged fr-* tip) must be skipped by resync and retargeted or recreated; CLEAN checks do not mean the PR can land on main
- A tray digest-pools WriteAllText that fails with not enough space on the disk must skip crash intake and the hook-failure spool. Disk full is not a product defect.
- all-gave-up must ignore the seat that currently holds the row. ACK clears that seat from giveup_seats so a busy NACK or offer timeout is not an abandonment.
- A shipped-script import gate must import only names that end in .py. copy_by_path_scripts also copies PowerShell, and those names are not Python modules.
- When PRIORITY prepare-form is priority_not_installed, the reply must name the example allowlist copy and CredMan credentialTarget, and the doc must say Session 0 uses prepare-form rather than WINRUN.
- A 24h harvest-lesson dedup covers a new playbook only when that PR contains the lesson sentence or a phrase of at least 40 characters of it. A short shared token is not a cover.
- no_terminal_reply_does_not_block must read only that seat own offer_outcomes. A later no-terminal-reply must not lift another seat permanent give-up such as self-mrb. Legacy rows use the row giveup_reason only when that seat is the sole giveup_seats entry.
- An FR seat must run gh pr ready before DONE. A draft pull request is not reviewable and strands the MRB. FIX seats do not open a new pull request.
- A GitHub issue whose title starts with stall: is a detector receipt. issue_skip_fr_reason returns stall_receipt so it is never an offerable FR and never picks up needs_human. The stall detector itself stays.
- An open non-draft product PR with no MRB or FIX queue row is stranded. The token-free check uses an injected pull list, the same way as the stale-base check.
- When an intake FR asks to move HTTP webhooks off irc.ntsa.uk, check bob_public_base.DEFAULT_PUBLIC_BASE and closed FR 5272 before opening a second implement PR.
- When accepted jobs look unassigned, paint working_on from the accepted row on ACK and demote LOST_ACK_RESTART only when the seat still has no real working_on.
- A reset before airc.exe sends TLS bytes is a local block of that process. Classify it, print the allow rule, and do not disable Defender.
- A per-agent-kind submit-verify change must keep the Cursor/Grok GIVEUP wire bare (VISION S3); annotate probe=/kind= only for the headless kind.
- When an MRB worktree is linked to the install-root git or sits at the wrong SHA, recreate it from the clone store only if the seat pid is dead. A live seat keeps head-mismatch with want= and have=.
- When a later FR marks a give-up reason infra-soft, update the older test that expected giveup_count to increment. Do not put the reason back on the job-burn path.
- The tray engine hover step must query Win32_Process by Name=grok.exe and use a short digest GET. A full process list plus a 15s HTTP cap spends the 45s budget and files a deterministic timeout.
- A Python CLI that wraps a PowerShell Read-Host prompt must not use capture_output. That pipes stdin shut. Inherit stdin and pipe only stdout.
- Digest online does not imply WinRM: marchhare may show bob ear online with workers=[] while TCP 5985 from flamingo fails --- start seats locally/tray/airc; do not assume UpdateFleet CredMan reaches every shop host (FR #8429).
- Update-BobFleet Get-UpdateFleetPSCredential must [void] CredFree (and TrimEnd NUL on the unicode blob); an unvoided bool makes $cred an Object[] that cannot bind to [PSCredential] (FR #8531).
- Prefer tray run/startworker/req-*.json (unix-int ts/expires + optional agent) over WinRM Start-Process/CreateProcess for seats; detached WinRM launches die (console-closed / 0xC000013A) or stall without run dirs. ISO expires must still parse or write res-*.json reason=bad-expires (FR #8517).
- Skills-sync on the shared install must hold run/skills-sync.lock. If checkout hits index.lock, drop a stale lock and retry. A killed seat must not leave index.lock for the next start.
- airc.exe --connect-selftest must call probe_connection with a default socket connector. A required connector makes the install health step raise TypeError before any classification.
- A BOM-less PowerShell file must stay ASCII. An em dash (e2 80 94) fails the WinPS 5.1 parse gate. After that gate is clear, fix the next ParseFile error the same test reports.
- For SimonBarnett/bobiverse, infer_require_machine ignores a needs-walrus/needs-ionos title prefix. Pin with a needs-walrus label (legacy needs-ionos) or a body line require_machine: walrus (legacy require_machine: ionos until pin-retarget FR #8653).
- A line-anchored MRB FAIL @ sha is a seat verdict even when the sha is wrapped in ticks or quotes. A mid-line mention and a FAIL without an @ sha still hold.
- A same-process file lock that unlinks on holder==getpid busy-spins on Windows when the holder's handle blocks unlink; cross-process seats still need the dead-pid steal plus a sleep and a deadline.
- Write gh --body-file with a UTF-8 no-BOM writer and reject C0 bytes other than tab, LF, and CR; double-quoted PowerShell turns backslash-b, backslash-t, and backslash-a into real controls.
- While a seat is in out-of-fuel hold, digest worker_list must paint state=out_of_fuel and keep updated fresh; idle_quiet_offerable must skip that seat.
- After pointer refresh, confirm skill-dag MCP drop with Toolhelp PID liveness twice; never treat a flaky empty PowerShell cmdline sample as a transport drop
- An identity-only digest merge must not append model to cleared. Cursor CLI account reads only authInfo.email; a key override is a pid-bound marker with no key value.
- opencode_turn_stop_reason returns finished when the outbox already has DONE or NACK. The wrapper must not GIVEUP that case, and must not write stop-closed into opencode-out-of-fuel.log.
- An offer-timeout must not hand the same row straight back to that nick while another live idle seat exists. Record offer_last_timeout_seat and push the other seat first.
- A batch recycleseat must stop every named seat before starting replacements. A restore launch is net-zero and must not be refused by the agent cap.
- When digest-fuel-stall fires, abandon the hung _fuel_worker reference and start a new publish; reporting alone does not unfreeze heartbeats.
- After FR #8310, hostile harvest pins for archived tips must read lessons.md; SKILL.md only keeps the active placement rule and recent bullets.
- Never sync PowerShell.Stop() on the tray poll thread after WaitOne timeout; fire-and-forget Stop/Dispose so step-timeout logs and startworker ticks continue.
- Update-BobFleet Get-UpdateFleetPSCredential must [void] CredFree (and TrimEnd NUL); unvoided bool makes Object[] that cannot bind to [PSCredential] (FR #8531)
- When idle seats see offerable=0 (often needs_human-only), surface healthy_idle_empty_offerable / TipForm caption so ops do not recycle free DeepSeek seats as hung.
- On OpenCode Free usage limit for a free model, pause free and switch to opencodePaid when Go remains (no shop GIVEUP); accept cli-stderr Free usage pauses for free models so free reading is not stuck at 100.
- OpenCode flamingo: launch with BOB_WORKER_INJECT_PASTE=0 (keys); never PASTE=1 (stray v breaks submit-verify). Docs/log pin in #8560; worker force-keys is #8558/#8561.
- OpenCode Start-Process must not combine -NoNewWindow with RedirectStandardOutput/Error: that hangs after the build banner (empty stdout) and can leave no last-exit; redirects alone create no window
- OpenCode mid-job silent death: CreateProcess needs CREATE_BREAKAWAY_FROM_JOB with CREATE_NEW_CONSOLE; tray watchdog on seat-count drop writes synthetic last-exit external-kill + GIVEUP without restart (FR #3180).
- Stale linked-worktree index.lock blocks OpenCode git mid-job: fix = worker-side preflight (unlink job gitdir index.lock before inject) plus external_directory allow for the resolved gitdir; note external_directory allow is read-only, so agent-side Remove-Item of the lock may still need edit permission - preflight is the reliable path
- When InstallRoot is a drive root, Split-Path -Parent is empty: resolve BobInstallRoot via C:\ai\bob fallback or require -BobInstallRoot; pass -BobInstallRoot from Start Menu shortcut on MSI layout.
- Remote OpenCode stuck/quota is invisible to local digest seats_stuck_doing; probe /bob/v1/report with User-Agent for kind=opencode on flamingo (report-only, no clear_seat_doing).
- MRB health soft-pass overlays: always init overlay=None before findings branches; tip tests must cover the findings-empty happy path or UnboundLocalError ships.
- After a parents[N] class fix, rg the whole monitor package for leftover parents[N] siblings and extend the source pin list in the same FR family.
- OpenCode: recycle when digest doing age or true log/turn progress freezes beyond BOB_WORKER_OPENCODE_FROZEN_PROGRESS_S; week.limited alone must not set out_of_fuel (blocks FR #4180 recycle).
- !recycleseat --force overrides busy only when worker.updated is stale or accepted_silent/LOST_ACK is stamped; fresh busy still NACK (FR #8602).
- When monitor IndexError on UNC shallow parents[N] is already fixed on main (#8580), twin-close the later intake and point DONE at the covering PR; note live share still needs fleet update.
- After an ops hung-seat wipe leaves a machine running=0, !startworker (or tray Start Agents) is required; Ensure-BobWorkerSeats will not auto-heal (FR #3180). Monitor restore on flamingo used !startworker agent flamingo x2 (FR #8609 / ops on #8602).
- If a self-review-deadlock stall names this seat in idle and waiting tips are this seat's PRs: GIVEUP (FR #6203/#8264); author may fold CONFLICTING tips for the next MRB; never self-MRB PASS.
- When the ear writes a command to its own outbox, decide it in the drain. Do not wait for an IRC echo of the ear nick.
- When a commands doc states a numeric cap, pin the sentence to the code constant in a test. Substring checks like default 4 also match default 48.
- Explicit OpenCode with no start model: free known 0 + go unknown is not dual-pool exhausted; start as fuel-unknown and honour opencode_windows for Go.
- needs_human stays global except one post-cooldown auto-offer when giveup_reason is agent-cli-nonzero-exit and the nick is not in giveup_seats.
- Infra-soft give-up reasons must not black out auto-offer. Persist the raw needs_human bit separately from the offer gate so heal can still see a false stamp.
- A second !recycle that leaves the same OpenCode PID is an undeployed #8597, not a new FR, when stop_managed_workers is already on main.
- Offerable skill and harvest filings use _filer_create_pr draft false; empty and docs/intake-harvest-only payloads become a skill-source lesson; PASS/FAIL and session summaries stay receipt_recorded.
- Dispatched BOB-* FR with vision Depends-on still open: ACK then GIVEUP reason=blocked-on <depend-id>; leave OPEN; do not invent DONE URL
- BOB-51 S1: Invoke-BobPriorityModelsDryRun resolves agent=priority from GET /bob/v1/models (or fixture) and writes LOCALAPPDATA\Bobiverse\logs\priority-models-dry-run.log citing webhook=; fixture covers until BOB-01 lands.
- BOB-09 About Show logs: bottom button on AboutForm + PS fallback opens watch_bob_tray.log via notepad (same path as Open log)
- BOB-08 About rename: menu label Acknowledge->About on BobTray.cs and Watch-BobTray.ps1; keep Acknowledge() attention clear; pin mock home.html
- BOB-11 Status keep pool dialog: when Item(Status)/ShowStatus/StatusForm already on main, DONE with covering PR URL (#7521) and close the twin --- do not re-implement
- When intake changes Session-summary empty harvests to receipt_recorded, update GhCliFiler draft tests in the same window or build-jeeves stays red on main.
- BOB-49 S1: Stage-BobAgentFolders must fail closed without plan\AGENTS.md and write plan\BOB-49-PLAN-IN-MSI.txt so bob-ear MSI heat harvest includes Plan.
- Intake allowlist monitor: send an explicit User-Agent through Cloudflare; only JSON error=repo_not_allowed is allowlist drift, not bare HTTP 403 1010.
- When renaming a tray submenu label, update MenuItems.Add for --dump-menu in the same change; source pins can pass while the compiled dump-menu pin fails.
- Recycleseat queue TTL must outlast a lagged tray tick (300s). Read the last numeric value from Launch output; do not cast the last pipeline object when the tray logs on the success stream.
- BOB-57 S1 needs a verified plan.ntsa.uk MSI URL from VIS-08 before any downloads card; homepage or guessed /plan.msi is not acceptance.
- require_machine offer gate: peel cold-digest <machine>-<pid> nicks, gate why-empty on row_require_machine re-infer, and stamp require_machine from honor-path GIVEUP so the next !bored skips wrong shops.
- BOB-03 combos must not reuse models-catalog.json: BOB-01 Weights rows and BOB-02 PUT own that file; ship allow-list as models-valid-combos.json; validation is GET /bob/v1/models catalog + Weights form dropdowns (no POST /bob/v1/models/validate; FR #9053)
- !build UX: put BUILD_USAGE_LINES in builds_catalog (leaf), re-export from bobiverse_build; local-first catalog before HTTP; optional recipe= on BUILD v1 only for non-default yml paths.
- A DIRTY product FIX folds origin/main in the job worktree, keeps both sides of a docs conflict, pins the review finding in the existing test, and pushes the same PR head.
- Weights S1 is a modeless grid with columns Agent, CLI, Model, Context, Effort. Dump those headers with --dump-weights-columns before the tray UI starts.
- Seed models-valid-combos from a shipped seed on BobCallback start: create if missing, append missing models, never rewrite a malformed store.
- Workers > Cursor menu image is assets/menu-favicons/cursor.com.ico. Log worker-favicon with that path. Do not reuse the fuel badge.
- BOB-54 Priority menu icon: pin PRI-07 priority.ico at vendor/priority/ next to PriorityAgent.exe (same path as BOB-50 StartPriorityExe); MSI priority\ layout is BOB-55 scope
- A fresh Install-BobWebhooks.ps1 must write the same canonical web.config the second run would upsert, or site-kit CI fails with second install changed web.config bytes.
- When neither home has queue.json, idle_seats uses one live /bob/v1/report estimate. A local queue never fetches. Unverified gates stay named and are not applied.
- About Plan and Priority versions come from slice VERSION files or BOBIVERSE_PLAN_VERSION and BOBIVERSE_PRIORITY_VERSION, and fall back to the bob version so the fields are never blank.
- A skill pin that forbids CR must normalize the checkout to LF before the assertion. autocrlf makes a clean LF blob look like CRLF on windows-latest.
- Do not cap an MRB PASS verdict with a character window. Require the verdict after the board heading in the same comment.
- Engine steps that call Win32_Process must pass a timeout or skip the scan. An unbounded CIM query is what files engine step timeoutSec=45.
- When a PowerShell here-string is double-quoted, empty variables erase dollar names before commit. Write tray .ps1 with a single-quoted here-string or a file tool, then parse the file with the PowerShell language parser before push.
- A PS 5.1 module import error pointing at ForEach-Object in the psm1 is often a Private script whose param names were stripped; restore names from the call sites before treating the failure as unrelated CI noise.
- Zero live seats stay on the empty-online fill. Under-cap fill must return 0 when live is 0 so the two paths do not both fire.
- A Threading.Timer that WaitForExit longer than its period stacks powershell children. Single-flight the pid and cap the wait at 15s.
- MarchHare idle oscillates seat-to-seat; keep #8890 comments without new filings
- A grok worker_spawn connect blip is not a bob CLI bug. Skip that intake signature. Keep filing other exit 1 failures.
- After mrb_merge_gate exit 2, do not run gh pr merge --auto. A later exit 0 can still merge a phase-gated PR.
- Unsigned exit 0xffffffff with only pager info/debug or TUI chrome is an external kill. Keep cli-failure when stderr contains failed, fatal, exception, or an error level.
- When stall alerts are non-empty, call Get-BobStallFrIntake and log stall-fr with repo SimonBarnett/bobiverse.
- Agents Jeeves reads BOB_JEEVES_FUEL_FILE or run/jeeves-fuel.json and quits without starting when remaining_pct is 0 or less.
- FR #9114: MRB on-hold uses the live linked FR hold label. Stale PR HOLD comments after the FR is unlabeled are not on-hold (#8748).
- When skill-dag MCP initialize closes and only skill-dag-core is bundled, run skill_dag_mcp.py --once from the seat mcp.json. Do not read SKILL.md from another job worktree.
- FR assign with open Closes PR: DONE covering URL; do not open a twin tip (#9100/#9107)
- FIX on CLI-exit classifier DIRTY tip: keep _stderr_is_seat_prompt_echo with grok_worker_spawn_connect_failure and unsigned_exit_stderr_is_noise; silent ORs prompt-echo and noise
- MRB tip behind main: run mrb_merge_gate.py --merge from a current worktree when the assigned tip predates --merge support; do not fail the gate on tip-local usage error
- gh_auth_blocks: Failed to log in / re-authenticate wins over Active account true even on exit 0; never invent GH_TOKEN
- BOB-HOVER-XAI: Get-BobTrayHoverXaiPoolLabel maps SuperGrok to xAI never SG; hover remainPct uses digest xai_weekly remaining_pct including stale so it matches Format-BobTrayXaiWeeklyRow
- Do not kill MH bare opencode.exe fuel-stats children even when seat idle (#9016)
- When an MRB PR carries label hold, GIVEUP reason=on-hold and do not merge.
- Invoke-JeevesMonitorCheck: missing .py soft-skips exit 0 with skipped JSON so sparse/lagging installs do not EXIT:2 on ValidateSet-widened names; promote local J:\ hotfix via PR.
- BOB-D1 Depends-on parser is S1 park-only: dedicated-line match with [^\S\n] (not \s), first-seen dedupe, relative #N via optional repo kwarg; do not reuse FR #8754 gitclaim backlog-token helpers for (repo, number) tuples.
- BOB-37 S1: Agents>Jeeves dry-run prints cwd J: and StartWorker/Start-BobTrayWorkerExe use WorkingDirectory J:\ (drive mapped to ai\jeeves).
- FIX re-offer of a folded MERGEABLE/CLEAN PR: re-query mergeable once, DONE the same URL, do not merge and do not fold again
- FR #9053: retire POST /bob/v1/models/validate with early JSON 404 before POST_ROUTES gate; Weights validation is GET catalog dropdowns + PUT save only
- FR #9034: TipForm Exit must dispose tray UI only --- never sc stop ircBob; ear recycle is Restart-BobEar / Restart -SkipServiceRestart
- Never block out-of-fuel worker-remove on MessageBoxW. Session 0 hangs leave digest zombies.
- OpenCode gh_auth_missing on a named shop is require_machine ops: GIVEUP from other hosts; operator runs gh auth login there; do not invent GH_TOKEN or read hosts.yml.
- Empty-online fill: when grok weekly remaining is known 0 and an OpenCode free leaf resolves, write agent=opencode slot=free; unknown grok or free=0 keeps auto.
- FR #9025: fuel-exhausted recycle while process still running is expected fuel quit --- skip seat-stopped-making-progress intake; leave hang recycles filing
- A DIRTY tray-dialog FIX must keep both sides of the bob-tray.exe Srcs list (BobModelsClient.cs from main and PlanMcpConfig.cs from the PR) and compile before push.
- Steady OK cycle: no intake when seats busy, pools fresh, held_prs=0.
- FR #8811: wire row_fr_depends_blocked_reason beside every FR hold offer/purge/reconcile site (bob_d7_wire_hold); Depends-on OPEN skips offer but keeps the row
- Jeeves MSI before skill-dag left J:\scripts without skill_dag_mcp.py; tip allowlist needs InstallRoot .git --- pack Assert-BobiverseStageHasSkillDagMcp + Ensure-BobiverseSkillDagScripts + Write-BobiverseInstallSkillDagMcp on Install/Sync even when skipStaleCompose.
- Ghost TipForm clicks with Clear toolbars=0: Clear-BobOrphanNotifyIcons -HealLadder (session explorer recycle + re-sweep) and MenuClosed Visible rebind before relaunching Watch.
- TipForm park poll must never Wait-Job update-hover or Write-BobIrcStatus on STA: step-skip + trayHoverTimer snapshot + Update-Hover -FromSnapshot; trayDigestTimer posts for TipForm too.
- FR #9180: bobiverse book harvest with real Lessons owes a lesson(book) PR patching .grok/skills/<book>/SKILL.md same-turn when gh is authenticated; receipt-without-skill-PR is fail-closed; -SkillFile lands at skill_book_path not harvest/<name>
- Twin fix already merged: keep main's primitive as source of truth, wrap the branch API, and satisfy both pinned test files before push.
- trayDigestTimer Action runspace has no parent BobBridge: Import-Module src\BobBridge.psd1 when Get-ThisMachineId or Write-BobIrcStatus is missing; dotting Get-BobIrc alone is not enough (FR #9198).
- Drain must recreate empty outbox.txt after atomic move.
- WinPS 5.1: never assign $pid/$PID in tray helpers (read-only automatic); use $trayPid/$killPid; pin source forbids $pid = in Stop-BobTrayProcessesProtectingSeats (MRB #9206).
- Flamingo idle+offerable monitor intakes: re-check live /report offer_outcomes before coding; disk NACK cooldown looks like idle starve but is FR #6240 ops, twin of #9073/#9103 / PR #8871.
- FR docstring drift after route retire: rewrite bobcallback and models_catalog together; keep /bob/v1/models/validate substring for pin tests via handler comment or retired wording.
- FR #9217: ruleset required-ci-3948 requires pytest-ascii-bom with conflict-markers; job name must stay pytest-ascii-bom.
- FR #9220: Depends-on offer gate indexes open FRs by owner/repo#N; relative #N resolves against the FR repo (no cross-repo bare-number false skip).
- FR #9121: bobcallback /bob/v1/digest and /digest are 301 to /bob/v1/report; docstring must not claim same JSON body
- FR #9229: after hold/on-hold are issues-only (#9082), fr9080 requeue hold-skip tests must use do-not-merge/wip on PR snapshots (not hold).
- FR #9104: under local intake RateLimiter deny, bobcallback acks check_run/check_suite with 204 rate deferred (no retry storm); push/PR/issues stay 429; monitor github_rate_limit EXIT 1 under floor 500
- FR TipForm digest fail: prefer digest ear-offline when ircBob Stopped or digest online=false; keep digest unreachable for pure HTTP GetResponse timeouts; ship ircbob_ear monitor in ValidateSet.
- TipForm menu vanishes on AppFocusChange when bob-status/tip TOPMOST steals focus --- Cancel AppFocusChange on MenuClosing, gate Status while menu open, Opening Hide-BobTrayCard + close bob-status.
- FR #9209: OpenCode launch wrapper mirrors capture-file growth with Console.Out.Write+Flush live; end with opencode-capture-done marker, never dump full $outStr again
- ensure_mrb_requeued_after_head_move must take issue_lookup and call linked_issue_hold_reason; prefetch outside the queue lock (FR #9243).
- workers_last_good orphans: delete_worker/worker-remove must clear last-good + workers_stale; TTL BOB_DIGEST_LAST_GOOD_MAX_S; monitor workers_last_good_orphan.
- Never Path.read_bytes() the whole outbox in take_outbox_records --- seek to .pos offset and cap the read (OUTBOX_READ_MAX_BYTES) or the ear OOMs (FR #9239).
- After Install-BobWebhooks writes IIS rewrite to :7700, GET Backend/bob/v1/report (WARN; -RequireBackend to fail; -SkipBackendProbe in unit _run helpers) so a mid-deploy dead BobCallback is visible instead of a silent public 502.
- OpenCode: one park-worktree at a time per seat; NACK busy, holding <first> for a second job; accept_offered refuses twin when nick already accepted (FR #9254).
- TipForm HealEngine must compare tray-status.json age vs tray.alive freshness and refuse heartbeat mtime refresh while short/title is startup seed starting; bounded status-writer restart never touches seats; paint Bob: engine up at tray-up or Bob: status stalled after 180s
- SiteKit owned-rule HTML comments must sit immediately before <rule name=...>, never inside <conditions>/<rule>; Get-BobOwnedRuleXml drops inner comments and second Install fails byte-stable CI (fr8934 / CR on #9278).
- When FR #7618 self-probe exits under low RAM, log free_mb, defer exit with BOB_CALLBACK_LOW_MEM_* instead of crash-looping, and retry prior-clean scans (BOB_PRIOR_SCAN_ATTEMPTS) so the first NSSM restart survives transient CIM failure.
- OpenCode opencode-lost-ack-stale / opencode-frozen-progress recycles with exit_code None skip seat-stopped intake (class of #7978/#9025); MRB may repair PR body control-char nits without a fix PR.
- monkeypatch.setenv(BOB_DIGEST_HOME/BOB_HOME) before jeeves_main.main so undo clears the chair tmp home; bare delenv raising=False when absent registers no undo and leaks into later suite tests (FR #9291).
- fr-digest / umbrella epics: ACK then GIVEUP; never Closes a living digest; children implement (job-irc umbrella rule).
- When FR #9236 tip CONFLICTING with #9297 bobcallback intake skips: keep LOW_MEM_* constants and free_mb intake plus early pytest/UNIT_TEST_LISTENER_PORTS skips; do not drop either side.
- FR #9310: live_seat_nicks must skip machines with workers_stale (FR #8513 last-good restore into worker_list); otherwise auto-offer targets dead nicks after workers=[].
- SV harvest tips without a worktree: mirror catalog SKILL.md + meta.json from frontmatter; patch docs/skill-sources/_dag when dag.json is readable, else omit full rebuild.
- Composed J:\ Start/Invoke must prefer Bob tip Sync that contains sync-monitor-force over stale J:\scripts\Sync; else tools\monitor never force-copies (opencode_seats class of #9309)
- MRB BOB-D8: FAIL tip that says Depends-on not enforced after D1-D7 closed; one fix PR marks enforced + pin tests; FAIL-supersede original tip; Closes on fix
- BOB-D6 FR_BODY_FETCH_SHARED_CACHE: clear TTLCache in pytest fixtures or pass cache={} --- empty negative-cache hits make fetch_issue look never called.
- MRB CI-G2: PASS when build-jeeves pull_request runs open_children_gate.py --pr with issues/pull-requests read; stack may Closes CI-G1+#G2 together; soft-ok without Closes parents
- skill-dag resolve must not sum SKILL.md body sizes across depends_on when packing matched metadata; charge response metadata and skip only single bodies over max_bytes so MRB keeps job-irc (FR #9330 / PR #9334).
- Fresh MRB re-offer after FIX: clear Relay _finished_refs on ACK; treat already-finished NACK as terminal only when done[] verdict SHA matches current head.
- BOB-G3 digests must remain offerable and hold-purge exempt --- skip only in offer/assign via digest_issue_reason, or purge paths drop the gate row.
- empty-online.disabled seat-start guard must be fail-closed: allowlist only TipForm menu/workers-*/jeeves-menu and explicit startworker; default/other/unknown triggers refuse like auto-start
- On non-chair J:\, bypass Invoke-JeevesMonitorCheck Sync preflight (or bound it) and run python -u tools\monitor\<check>.py; clear freeze watch when target issue closed / nick absent from /report.
- MRB TipForm Exit under #9011 park: Exit-park 5m + TipForm-Exit-park; never Stop ircBob; Ensure-BobTrayRunning heals Stopped ear before watchdog-skip-suppress
- FR #9354: bob MSI PlanAgent comes from skills-visionary release download+sha256 into plan\ with PlanAgent.MANIFEST.json; -SkipPlanAgentExe only with -SkipMsi; then re-offer #8833
- Write-BobiverseVendoredExeManifest must not emit Path on the success stream; Stage-Product return Stage concatenates pipeline output and heat FR6969 fails when MANIFEST.json paths join Stage.
- When Sync moves to Start-Process ArgumentList, widen FR #9007 pin to accept '-Product','jeeves' as well as literal -Product jeeves
- Bob HTTP API defaults must use bob.ntsa.uk/bob; irc.ntsa.uk stays for IRC only --- tree scan test_irc_host_defaults_remain_irc fails on any https://irc.ntsa.uk/bob embed.
- walrus_jeeves_install_ready: run with PYTHONPATH pointing at jeeves/tools/monitor (PR worktree until that tip merges, else install); MONITORING outbox assigns must be PRIVMSG #channel :!assign ... (never bare !assign to the outbox file)
- When adding uat_release.repo_has_release_to_build gates, extend jeeves/tests conftest BOB_UAT_RELEASE_REPOS for synthetic o/* UAT fixtures in the same PR; denial tests must use real non-release names (wetherby).
- gh pr comment --body with multiline here-string can fail accepts-at-most-1-arg; use --body-file for MRB boards
- Monitor unit tests that expect EXIT_FINDING must monkeypatch non_chair_overlay to None; fresh live /bob/v1/report + missing queue.json soft-passes findings on CI/worker (FR #8579)
- PR_HOLD_TITLE_RE: bare mid-title on hold is product prose (Create fr-digest on hold); only leading On hold or on hold: counts
- FR #9411: BORED_GITHUB_CALL_BUDGET=0 must not skip CLOSED live check --- use unbudgeted depends_issue_open_checker for FR closed (same as Depends-on #8754); ops-monitor MONITORING/GateIssues body cues are skip_fr and purge from unaccepted
- After sticky-offer MRB lands, feed idle seats with ungated tray FRs (!assign); never assign hold-labeled #9403 or cast-iron UAT.
- When an open FR PR is hundreds of commits behind and misses the live click surface (compiled BobTray StartPriorityExe), supersede it with a fresh origin/main tip that gates the real Start path; mirror the nearest sibling gate (Plan BOB-46 fuel file) for Priority.
- Redqueen ear relay outbox is C:\ai\bob\home\outbox.txt (bob-ear --home); ~/.bobiverse/outbox.txt is not drained. Pace !assign ~3s; avoid self-MRB; title substring fr-digest must not skip MRB offers.
- Ghost offered_to on held/skip/ops-monitor trackers must drop the unaccepted pin (digests stay queued); !stuck classifies offered_on_held and aged idle/gone for release_ghost_offers (FR #9402).
- FR idle_seats+auto_feed off: monitor EXIT 1 is FR #8493 alert --- do not tip-enable auto-feed; GIVEUP monitor-snapshot when ops already !assign/!bored; enable auto-feed.json only as chair-host ops
- Jeeves butler menu icon: resolve install assets cache from https://bob.ntsa.uk/jeeves/assets/jeeves-butler.ico first (short HttpWebRequest), then jeeves/assets fallback; SkipFetch env for tests.
- After BOB-G1 issue_fetch on offer/!assign, also wire depends_issue_fetch_checker into stuck_job_sweep.classify_queue_row and stall_detectors; strip Depends-on (...) annotations so BOB-D5 does not mark depends-unresolved
- Queue refs must stay list[str] of #N: never persist extra["refs"]=",".join; normalize on write/read/load or tuple(str(x) for x in prior) char-splits and poisons ledger keys.
- After a tip strips BOM from one edited .cs file, check every other edited .cs in the same FR (BobAbout.cs still had BOM while BobTray.cs was clean); extend encoding assert to each edited file
- MRB author heal: prefer roster dead-pid stamp on older chairs; tip reserved ghost-N (N>=1) must stick through enrich via _reserved_heal_seat_nick; durable path remains soft free=/#9480
- marchhare online_zero_workers with tray.alive but no bob-ear: check stderr for ENOSPC then ircBob child; do not trust nssm Running alone; prefer redqueen !assign for flamingo-authored MRBs while marchhare down
- Clear Remove-BobiversePathForce: wrap cmd rmdir in try/catch (FR #9500); Access denied on PYTEST~1 must warn and continue, not abort StrictMode Stop
- Start-BobTray ForceNew prior sweep: timed Win32_Process EnumerationOptions + Get-Process bob-tray fallback; never bare Get-CimInstance (FR #9509). BOM-less ps1 must stay ASCII (FR #8765).
- !assign syntax is worker repo KIND num; flamingo-authored MRB needs redqueen/marchhare; marchhare !startworker agent marchhare NACKs engine.alive stale until interactive tray restart
- When reviewing PowerShell added by FR seats, assert dollar-signed param/vars in the new function body (count of $ >= N); string-contains of the function name alone misses stripped-$ parse breaks that cascade into tray queue tests.
- When many build-jeeves runs stay in_progress and PR checks stay queued 20m+, cancel older superseded in_progress runs to free runners so tip PR auto-merge can finish.
- Merge closing FR != host healed: after tray engine_stale fix merges, keep polling !startworker until workers>0 and file residual if NACK persists post-merge
- offer-timeout:idle-no-ack must clear seat-holds.json with the pin (aged live too); assign inject miss / second agent-not-ready assign must NACK so chair drops offered_to (FR #9403).
- When !startworker NACKs tray-not-logged-in / no_interactive_session, stuck must report tray_session_missing for that machine (not vague online_zero_workers / needs_human).
- ACC-moved orphan offer holds: clear on note_seat_hold exclusivity, accept_offered, and purge_orphan_seat_holds from seat_open_job/stuck sweep; keep ack-missing
- test_mrb2824 contiguous assert: do not add ## Harvested lessons (intake) H2 after ## Harvested monitor playbook; fold bullets into the playbook Harvested lessons section
- When folding #9588 onto #9586, keep AddOpencodeTopLevelChoices and retarget fr9263/fr9588 pins to WeightsLaunchField (drop OpencodeWebhookModel catalog asserts).
- Never stage bob-plan.exe alongside PlanAgent.exe; TipForm Plan uses plan\PlanAgent.exe (9271); Copy-BobTrayVendorExes mirrors vendor\plan\PlanAgent.exe only and deletes leftover bob-plan twins.
- all-gave-up stall fingerprint must be per-repo class key (like bored-latency machine key); intake msgfp keeps #N so it will not collapse twins --- fix stall_detectors.fingerprint key, not fuzzy intake.
- When build-jeeves is red on an MRB tip, repro the failing tests on origin/main before FAIL or fold; same failures on main are a separate FR, not a fold of the assigned PR (FR #4649).
- ConPTY twins: keep oldest #9612 as canonical, close Depends-on companions as Duplicate after merging acceptance; tray recycleseat stays its own FR
- Seat-end intake class keys omit nick so twin seats on one machine share one tip; nick/job/pid stay in the body (FR #9609).
- Any !assign/sweep/heal bridge must same-turn FR ircJeeves for deterministic chair behaviour; closed-COMPLETED but still bridged => regression FR
- After FR #7593 grok recycle, probe CreatePseudoConsole before relaunch and GIVEUP shell-hung when terminal/call-*.log stays empty after run_terminal_command (FR #9612).
- Each MONITORING bridge class gets its own ircJeeves FR same turn (#9627); de-dup offer_to_idle to #9628 and self-MRB to #9622
- Workers MaxWorkers=2 is Workers-submenu only; Agents Plan must StartPlanExe vendor\plan\PlanAgent.exe; Agents Jeeves must not CapRefusal via StartWorker agent
- New tools/monitor helper modules that are not -Check names must join FR #9049 SKIP (like ear_down_gate); pytest-ascii-bom fails on U+2014 in changed .ps1
- CAST IRON FR #9652: filing >=2 related FRs in one turn MUST create/reuse Digest parent (feature-request + fr-digest) with Depends-on on each child; digests stay useful when unheld; rule FR itself is not fr-digest
- After bobiverse body require_machine stop pinning, update every pin expect to needs-<machine> or assert empty; keep _body_for_queue preserve asserts separate from infer stamps
- TipForm Plan must start vendor\plan\PlanAgent.exe --root <install>\plan (or PLAN_AGENT_ROOT); bare vendor PlanAgent FATAL plan-agent tree not found; ops workaround --root C:\ai\bob\plan
- gitclaim must not hard-code LIVE_CHAIR_HOST=walrus --- resolve via BOB_CHAIR_MACHINE/JEEVES_CHAIR_HOST; needs-walrus/ionos fold onto configured host (FR #9680)
- Present empty local ops home is not authoritative: detect vs fresh /report (empty_local_queue/seat_state_mismatch), prefer live seats or EXIT 0 skipped=stale_local_home; JEEVES_MONITOR_DIGEST_HOME overrides BOB_DIGEST_HOME
- bob_git_hook announce_seen must match Ergo nick case-insensitively (:jeeves! and :Jeeves!); seed ~/.grok/ergo/connect.password from bob config\ergo.password before Start-BobiverseGitAnnounceListen
- When flamingo authors dominate the MRB queue, prefer no-flamingo-author MERGEABLE rows for flamingo seats (exact-nick self-MRB is tip #9574/#9579; host lag may still false-refuse — #9672). Sticky assign-sent + digest-idle is #9633.
- TrayContext cannot call WorkerLauncher.Quote - inline ProcessStartInfo Arguments path quoting for PlanAgent --root (CS0103 on build-bob-tray); companion fix #9684
- CAST IRON FR #9698: disk GIVEUP/NACK (worktree-create-failed:disk / disk-low) auto-files one open bobiverse issue per machine with require_machine: <machine> body + needs-<machine> label; twin-comment instead of a second file
- flamingo disk: Clear-BobiverseJobWorktrees needs git safe.directory for SYSTEM-owned C:\ai\bob; orphan C:\Users\simon\.grok\bob-bridge\worktrees not in git worktree list must be bulk-reclaimed; set BOB_JOB_WORKTREE_BASE=D:\ai\worktrees
- FIX on CONFLICTING tip: rebuild from fresh origin/main; if empty force-push closes or sticks PR head, reopen and verify ls-remote refs/pull/N/head matches branch
- CAST IRON FR #9669: needs-walrus / require_machine=walrus NACK->GIVEUP is a hand-off to the Jeeves agent on walrus (Slab/Si-yes); split mixed work into code FR (no pin) + walrus FR (needs-walrus, Depends-on code) under one Digest; stop wrong-machine re-offer thrash
- Seat hold on closed MRB survives !cleargiveup ledger=0; !stuck shows held; need chair clear of seat_job hold for closed tips (#9633)
- pool_for_digest sticky allowance exhausted wins over fresher observation ok/unlimited --- clear exhaust on observe ok or prefer fresher obs
- Weights Copilot catalog: add Copilot to VALID_CLI_KEYS/defaults; GET backfill only when legacy full seven-row set; PUT may omit only Copilot and merge stored row; keep REFRESH_CLIS without copilot
- CCA task POST accepts model=claude-haiku-4.5; chair build_task_body must grow BOB_COPILOT_MODEL to avoid Auto/Luna-only
- When updating Digest #9744 pack: comment+edit child bodies with live CCA evidence (model string claude-haiku-4.5, single-slot tick, sticky exhausted vs unlimited); keep TargetHaiku=2 via refill while chair FR-A/E land
- If outbox len barely grows after UTF-8 appends and pos stays 0, a twin bob-ear or tray rewriter is truncating outbox --- kill socketless :6697 peers before re-appending assigns.
- open_pr_mrb_missing default-heals missing expected MRB rows (incl lesson tips) via heal_open_prs_missing_mrb; --no-heal for report-only (FR #9635).
- !assign <nick> clears that nick+row giveup (queue giveup_seats + seat-ledger) instead of refusing already gave this row up; no separate !cleargiveup required (FR #9634).
- If outbox pos==len but no Bob-* jeeves replies for >60s, check duplicate bob-ear TCP: keep only PID with Established IRC; dead peer can steal pos.
- disk_starvation: never for-seat in giveup_seats when it may be a JSON string --- wrap via iter_giveup_seats or chars become WinRM hosts (FR #9728).
- !recycle must accept shop seat nick <machine>-<pid> (map to roster machine); keep machine/all/jeeves tokens
- FR #9743 Running-duplicate must not replace _ear_child_alive for heal; FakeAgent tests that bind Client._drain_outbox_path also need irc_live_for_outbox
- When report returns prefer tip FIX/MRB (#9866); prune NO_IRC+Resume; Restart only if EST=0
- CCA missing_conclusion must soft-release + forget job + last_infra_error and return infra_retry before quota exhaust; quote reviewed-sha when assign pins it
- Pack heat System.Collections.Hashtable <path>: find uncaptured helper that returns Hashtable (here Assert-BobiversePlanAgentNotBobWorker); $null= at call site and harden Assert-BobiverseHeatStagePath type checks
- Keep growing held Digest #9830 with every new Jeeves/IRCD lesson same turn; parked lessons wire Depends-on #9830. Tip-blocking FIX (class of #9840) is tip-priority LIST ONLY on the digest — no Depends-on while held (FR #9854); held-digest gate would starve the tip merge.
- Treat assign: refused busy holding FIX as evidence seat is not idle even if /report lags; keep bridging exact idle nicks from fresh report
- On /report 502 use IRC inbound; if redqueen workers=[] with offerable>0 escalate TipForm #9462 only --- never Start-BobWorker from monitor
- ircJeeves AppStdout without AppRotateFiles/Bytes/Online grows unbounded; pin rotate on Install and re-assert on Update for Product=jeeves
- After MRB FAIL+FIX tip push (FR #5142), re-review the new head SHA and PASS when the prior finding is fixed; do not FAIL again for the same ascii-bom finding.
- FR #8781 class: /health ok and last_digest_write do not prove AppStdout progress; expose progress_ok ages on /health and EXIT 1 via chair_progress when logs stale
- PR body: avoid GitHub closing keywords (close/closes/closed/fix/fixed/resolve) immediately before an unrelated #N; they add closingIssuesReferences.
- Probe report with curl -m hard timeout; IWR TimeoutSec can hang indefinitely on stuck /report
- CCA/Copilot dispatch must call the same Depends-on gate as !bored (depends_gate_reason / held_digest_cca_skip_reason); a MONITORING script deny-list is not durable.
- FIX tip CI: when build-jeeves fails test_digest_includes_copilot (tasks) or test_fr8775 winrm DAG, fold origin/main that already carries the #9928 tip-CI allowlist before re-pushing the assigned tip.
- Tip red blocks walrus install; blank JEEVES_MONITOR_NICKS must keep default monitoring; WinRM byte-copy of ~17MB exe hits 10MB deserialize limit --- use UNC Copy-Item for the exe
- gh REST 0 remaining: load C:\passwords\gitPAT.txt into GH_TOKEN without printing; wait for core reset then pr create; GraphQL may still have budget
- After tip allowlist clears, prefer open MERGEABLE non-draft (#9917/#9417/#9918); never offer CONFLICTING or draft as MRB --- FIX-first or skip; walrus truncate+pos=0 shop-wire for live !bored nicks
- Harvest-lesson tips that append the same SKILL.md trailing hunk: set merge=union in .gitattributes (git add -f under install exclude /*) and insert before - Harvest-lesson tips are documentation; they do not require CI --- light triage then gh pr merge --admin --squash (fold CONFLICTING same-SKILL appends onto tip first)
<!-- harvest-tip:intake-in_1ba0900f1c5f4298 -->
- OpenCode no-jobs twin of Cursor #10019: file product Clear-ACK (#10038) and gh_auth_missing (#10039) plus monitor fingerprints (#10040/#10041) as Depends-on digest children same turn --- do not leave (owe) rows.
<!-- harvest-tip:intake-in_657cab73ea2f41cb -->
- When chair GH 429s: compare New-BobGitWebhook subscribed events vs bobcallback.GIT_EVENTS allow-list before adding more polls; dropped workflow_run forces REST. File anti-omnibus FR-W0 accept-events first, then kill poll cadences.
<!-- harvest-tip:intake-in_0f5cdea9b9804cf3 -->
- Harvest promote that documents existing GHA sparse paths: pin with test_fr* reading workflows; workflow path filter-only diffs may need OAuth scope to touch .github.
<!-- harvest-tip:intake-in_789cef4c2f0a4929 -->
- When folding a CONFLICTING FIX tip, keep a single allowlist entry if both sides added the same field with different comments; push onto the existing PR branch and do not open a second pull request.
<!-- harvest-tip:intake-in_99a865ea9aed4c13 -->
- A WinRM Invoke-Command Start-Process is inside the WinRM job and dies when the session ends. A durable extra seat needs a detached start. BOB_WORKER_MAX above 2 is not a bypass and a silent death is not a logged cap refusal.
<!-- harvest-tip:intake-in_fbe27d53477c4614 -->
- When a FIX CI log is unavailable because gh is rate-limited, do not push a blind main fold. NACK after recording which step failed and which targeted pytest already passed.
<!-- harvest-tip:intake-in_dec9651161834c6f -->
- When a gate change reverses unheld-digest soft-allow, update test_fr9859 nested parallel and ordered sibling tests in the same PR or gitclaim CI fails after merge.
<!-- harvest-tip:intake-in_874090e130744661 -->
- A pin that forbids a path string must not put that path in comments inside the file under test.
<!-- harvest-tip:intake-in_4a0f9f2e66b64fdf -->
- An offer-gate helper that is not called from depends_gate_reason does not implement the FR. MRB FAIL that PR and put the wire-up in one fix PR.
<!-- harvest-tip:intake-in_498d3fffee264d85 -->
- Worker Grok, Cursor, and OpenCode MCP entries are the public catalog URL. Do not put skill_dag_mcp.py --root in the seat config, and do not git-overlay .grok/skills between jobs.
<!-- harvest-tip:intake-in_984804423c7c4843 -->
- After FR #9986, unlimited plus remaining=0 must not clear tasks_exhausted; only remaining greater than 0 does. Update the FR #9733 pin instead of folding main.
<!-- harvest-tip:intake-in_6aecf60597f74258 -->
- When FIX CI is already pushed on the reviewed SHA, re-run the named failing test and DONE that PR URL if it passes; do not add an empty commit.
<!-- harvest-tip:intake-in_1366c7119d3d4507 -->
- PowerShell 5.1 Start-Process -ArgumentList rejects an empty string. An OpenCode standing prompt has no job directory, so passing an empty --cwd throws before CreateProcess. The wrapper then records exit -1 and bytes=165, which is CRLF plus the ArgumentList parameter error, not a TUI handshake. Omit --cwd when there is no job directory.
<!-- harvest-tip:intake-in_63e8cb6fb54b48ba -->
- mrb_already_done returns False for _mrb_pass_awaiting_merge; refuse draft and merge-conflicting in mrb_row_not_offerable_reason
<!-- harvest-tip:intake-in_7d41adc9841e48ce -->
- Fresh digest 0% or age<=120 beats TipForm snapshot; under-cap uses Get-BobTrayEmptyOnlineFillAgentChoice
<!-- harvest-tip:intake-in_9075c3517b4d4e08 -->
- Before tip scripts robocopy on bob installs, compare scripts/provenance.txt source_commit to clone HEAD; rebuild Install-BobEarExe when ARP VERSION > git VERSION.
<!-- harvest-tip:intake-in_2f2ce3b2f9a4473f -->
- Treat subprocess.TimeoutExpired on Clear like FR #8211 console-close: log skip, no runtime_failure
<!-- harvest-tip:intake-in_ceb92a34bc124fb4 -->
- Re-offered covered FR: re-ACK, verify gh pr closingIssuesReferences, DONE same PR URL; no second implement PR.
<!-- harvest-tip:intake-in_b78238bf30b548b8 -->
- Share digest_blocks_cca_refill between watch_copilot_haiku_refill.ps1 and copilot_dispatch.cca_refill_no_fuel_reason; exit before Get-FailedLoopIds when NO_FUEL.
<!-- harvest-tip:intake-in_98a3b38a40fa45e6 -->
- After OpenCode weights-row pin change, unpinned seats still need free-first resolve_opencode_model; pin path is BOB_SEAT_MODEL_PIN only.
<!-- harvest-tip:intake-in_01fd445291d84d82 -->
- Read require_machine in FR body before worktree: jeeves.exe WP4 cutover is ionos-only; ACK+GIVEUP from wrong shop.
<!-- harvest-tip:intake-in_8f2c478e5b574eb8 -->
- When live_report_gateway_down, intervene_assign must not emit blind !assign from stale queue---skip with inbound_transcript fallback until walrus heals report.
<!-- harvest-tip:intake-in_3079f4050b984b97 -->
- In workflow pwsh use -Targets "tray,about" for [string]$Targets; unquoted binds string[] (MRB #10060).
<!-- harvest-tip:intake-in_0322043393ec48dd -->
- Wire refuse cross-job GIVEUP/NACK in may_send_outbox; call drain_run_outbox_now after bored.turn_ended so DONE is not stranded after harvest !bored.
<!-- harvest-tip:intake-in_7ae0b2cce9cb4c07 -->
- When build-jeeves is red on every open PR, run the failing depends tests on origin/main before editing a product branch. FR #10059 blocks an unheld OPEN digest; update the older soft-allow asserts instead of reverting the gate.
<!-- harvest-tip:intake-in_ens_01c2dc63c1b8 -->
- When a linked worktree .git gitfile points at a missing admin dir, run job_worktree_gitlink.py --check first; --repair only with an explicit branch (the admin dir is rebuilt, the working tree is untouched).
<!-- harvest-tip:intake-in_ens_0415dab42afc -->
- summarize offerable vs live offer_focus_top: log live_skip; never fold to blocked_other without it; nak busy needs bored_gate_busy_reason when seat_open_job empty
<!-- harvest-tip:intake-in_92d9faddbf0147df -->
- jeeves source tests: assert OpenCode launcher strings from repo_layout REPO path, not bob.scripts import __file__.
<!-- harvest-tip:intake-in_e55e3ba66cf7471e -->
- bob-tray engine update-hover-engine: LocalOnly hover inside 45s step; full grok/peer belongs off hot path
<!-- harvest-tip:intake-in_92d9faddbf0147df -->
- jeeves source tests: assert OpenCode launcher strings from repo_layout REPO path, not bob.scripts import __file__.
<!-- harvest-tip:intake-in_ens_c79c4e6746d2 -->
- When file_submission gains a new filing branch, update fr1812 state assertions in the same change.
<!-- harvest-tip:intake-in_d4dce413c2d44f26 -->
- When verify_job_worktree_git can block ~180s, park like FR #6328 create --- bind opencode_verify_job_worktree on Relay and strip sync verify from _inject_line opencode-ready
<!-- harvest-tip:intake-in_ens_2a2b9c9d09dd -->
- OpenCode existing-tree assign: Relay git-prep thread before inject; 6328 ACK wait 5s can be tight on slow Windows git worktree add.
<!-- harvest-tip:intake-in_979589a3b19b4a11 -->
- Monitor multi-route 502 BobCallback filings stamp ionos; non-chair seats GIVEUP and comment walrus heal playbook (#9260 probe).
<!-- harvest-tip:intake-in_ens_67034eb0c315 -->
- When fr tip branch merged main, MRB diff vs main is the acceptance signal; re-offer still needs pytest + Closes verify.
<!-- harvest-tip:intake-in_ens_12802ed399b2 -->
- Always append DONE as isolated outbox call before long merge/harvest chains; turn-end watchdog fires on missing DONE.
<!-- harvest-tip:intake-in_ens_598f595650f2 -->
- Harvest conflict-FIX: merge origin/main on intake branch, keep tip anchor, push; check_conflict_markers on skill path only.
<!-- harvest-tip:intake-in_6b8fd80a0fb143b8 -->
- When PriorityAgent should stop listing priority-customer via gh, write gitcust-catalog.json under the digest home (GET /bob/v1/gitcust). Public POST from off-box can 403; localhost :7700 POST returns 202. Launcher reads GET first and still clones only when a launch needs the tree.
<!-- harvest-tip:intake-in_ens_2528ce37722c -->
- FR #10009 skip stamps need done row state/event/url in tests; webhook count tracks registry pages
<!-- harvest-tip:intake-in_ens_a7c2514e972c -->
- gitcust catalog: normalize flat tasks[] into customer.tasks on read; serve nested shape only.
<!-- harvest-tip:intake-in_ens_15b31b700011 -->
- When FIX acks find state MERGED and issue closed, DONE FIX with PR URL; local fast-forward to main is enough.
<!-- harvest-tip:intake-in_6aa343d6984d48a6 -->
- MRB rows for issues that Closes/refs share held-digest gate: Depends-on OPEN fr-digest with hold blocks offer; unheld digest does not. Confirm offered_count 0 before treating gate live (SimonBarnett/bobiverse#10393 / FR #9821 class).
<!-- harvest-tip:intake-in_ens_52db95870192 -->
- MRB gated like FR: depends_gate_reason must probe queued or fetched bodies for each refs Closes issue, not only the pull row body
<!-- harvest-tip:intake-in_ens_8a0796f475bb -->
- After DONE FR on a PR, GIVEUP self-MRB on that PR MRB even when Jeeves re-offers the same seat.
<!-- harvest-tip:intake-in_ens_40f1d87e68c5 -->
- After #10398 product merge, refresh jeeves FR94xx tests expecting unheld digest to release children; depends_open stamp still blocks.
<!-- harvest-tip:intake-in_ens_220e76b0ff56 -->
- Without workflow OAuth scope, commit without .github/workflows; file #10401 and leave dotnet test CI step for MRB.
<!-- harvest-tip:intake-in_09a9008bcfe7438d -->
- Nested test csproj under worker/dotnet needs Compile Remove BobWorkerNet.Tests/** on the exe csproj or SDK picks up xunit sources.
<!-- harvest-tip:intake-in_b2582296b5fd4638 -->
- Mirror Python explicit_cursor_si_decision in CursorFuel; launcher via powershell -File; xUnit for offline gates.
<!-- harvest-tip:intake-in_ens_fde6b0c0efb7 -->
- Jeeves split webhooks/chair: empty role = legacy Global\\BobiverseJeeves-<digest>; explicit http|chair suffixes share digest home.
<!-- harvest-tip:intake-in_fc2dc659321d4a05 -->
- FR #10373 allowlist must include bob/.grok/skills/... not only common/ or .grok/skills/ relative paths.
<!-- harvest-tip:intake-in_4b4ab48b633c4c36 -->
- OAuth FR seats push bob/ only; MRB or owner with workflow scope adds .github/workflows path pins on the PR tip before merge.
<!-- harvest-tip:intake-in_ens_716f3cd10194 -->
- New jeeves/tools/monitor/*.py must land in Invoke-JeevesMonitorCheck ValidateSet the same PR or build-jeeves fails test_fr9049.
<!-- harvest-tip:intake-in_ens_28c4cb9bb735 -->
- After widening intake allowlist to product skills, add a pytest pin for each path class you hit in prod (jeeves-monitor intake #10422)
<!-- harvest-tip:intake-in_ens_30c857d5fdc6 -->
- Watch-BobTray update-hover-engine uses Get-BobTrayHover -LocalOnly --- pass -SkipGit on running/queued job rows so per-job git cannot hit the 45s engine step.
<!-- harvest-tip:intake-in_04ccb0c47cec411e -->
- New bob/dotnet library: mirror BobWorkerNet layout (Tests sibling, .gitignore bin/obj, path-filtered workflow ubuntu+windows).
<!-- harvest-tip:intake-in_08a2833ebce6414a -->
- If skill-dag namespaceStatus=error on Cursor, GIVEUP skill-dag-mcp-down same turn; do not read local skills or invent bodies
<!-- harvest-tip:intake-in_ens_73c7f510921f -->
- Public skill-dag default_roots must include bob/agents/*/.grok/skills for bobiverse-worker-seat
<!-- harvest-tip:intake-in_ens_122372e1b469 -->
- HTTP bob_mcp must 204 empty on notifications/* with no id (after initialize) before tools/list
<!-- harvest-tip:intake-in_ens_a6407acf78ec -->
- After DONE FR on the same tip, GIVEUP MRB on that PR; chair needs another seat for hostile review
<!-- harvest-tip:intake-in_ens_0252e48ea0dd -->
- AgentIrc.dll: JoinChannelProvider before connect; CanStartCli gate; default wss://wsirc.ntsa.uk/.
<!-- harvest-tip:intake-in_ens_99ede3f4ba67 -->
- MRB FIX for seat-marker accidents: git rm .bobiverse-seat when main lacks the path, not swap stale nicks
<!-- harvest-tip:intake-in_a62214a6dfe5431d -->
- After MRB FAIL fix PR from your seat, GIVEUP the follow-on MRB on that fix; chair must offer a different seat.
<!-- harvest-tip:intake-in_61bd447bd8244949 -->
- AgentIrc MRB: dotnet test AgentIrc.Tests on seat; never assign Task.GetResult() to discard; sync tests cannot use IAsyncDisposable session types in synchronous tests.
<!-- harvest-tip:intake-in_3da77749fd7e4572 -->
- FR intake/heal: tray HealEngine keyword hints must live in both intake.py and Invoke-BobiverseHarvest.ps1 inference.
<!-- harvest-tip:intake-in_298b3a41eb344b10 -->
- Stale origin/main on seat: fetch main with explicit remote refresh before MRB fold; twin FIX #10504 may land first.
<!-- harvest-tip:intake-in_039168f3a00242bd -->
- worker ready: queue_worker_ready_line at launch; _announce_worker_ready_after_first_turn on first grok/opencode/cursor/aider turn_ended.
<!-- harvest-tip:intake-in_ens_a27f18d4c0d8 -->
- AgentIRC FRs: dotnet test needs SDK on seat; workflow path pins need workflow OAuth scope.
<!-- harvest-tip:intake-in_df64f28aa358408d -->
- After DONE PASS on open harvest MRB, chair re-offer until finalize_mrb_merged_done+resync keep PASS rows until merge.
<!-- harvest-tip:intake-in_ens_65102b51c094 -->
- Fleet gh push without workflow scope: omit .github/workflows from FR tip; file intake; MRB patches CI filter.
- Cursor cloud shop seats (flamingo-cloud*): same OAuth playbook as workers; pin in bob-ear.md FR #11436, not workflow on the FR tip.
<!-- harvest-tip:intake-in_89c07a444ffc43a2 -->
- AgentIrc default busy marker busy: is substring of not-busy:; classify idle lines before busy.
<!-- harvest-tip:intake-in_9077aa9ef0d444aa -->
- AgentIrc FIX: char StartsWith+Ordinal needs string prefix; public IRC send should be SendAsync not sync GetAwaiter
<!-- harvest-tip:intake-in_ens_044c6086e01c -->
- Vision-pack park MRB: run validate-vision-pack with --mocks-dir; Refs-only PRs keep parent FR open by design.
<!-- harvest-tip:intake-in_1ec6b959d0ac46a4 -->
- Ear cloud pair: pure routing module + shop nick-prefixed HELO/ACK before second IRC socket lands
<!-- harvest-tip:intake-in_3474f392e09a4432 -->
- Cloud shop seats: child Client + cloud_shop_client skips mutex and nested pair; ACK via register_cloud_client_send
<!-- harvest-tip:intake-in_253f910cc5884084 -->
- When #10530 lands ear_cloud_workers on 001, gate eccp.attach on _cloud_workers_started after folding #10525 pair into main.
<!-- harvest-tip:intake-in_8167201298c0486e -->
- Operator-decision FRs: stamp needs-human, comment decision forks, GIVEUP needs_human; never Closes without human
<!-- harvest-tip:intake-in_5b0c5f067f4b4033 -->
- CONFLICTING cloud PR: merge latest main before PASS; resolve_cursor_api_key wraps resolve_cursor_cloud_api_key for source tags
<!-- harvest-tip:intake-in_7cc709b39ec6462a -->
- Ear cloud workers launch Cursor agent.cmd (Ultra weekly login). They do not POST api.cursor.com. NACK no_agent_cmd when agent.cmd is missing. CURSOR_API_KEY is stripped from the child.
<!-- harvest-tip:intake-in_ffdd4d337d6149cd -->
- After sc stop ircBob, terminate leftover bob-ear.exe before copying the new exe. A stopped service can leave the process holding the file.
- Ear cloud workers: CURSOR_API_KEY then bob config/cursor.api.key; NACK no_cursor_credential when empty (not desktop CLI token).
<!-- harvest-tip:intake-in_932455a414964db6 -->
- On flamingo overlay, treat C:\AI\bob\home\digest.json as ear digest; do not fight seat_target=0 fuel-hold; de-dup !assign to #10557 and provenance notes to Digest #10549/#10550
<!-- harvest-tip:intake-in_a2fb69a66003449e -->
- Treat <machine>-cloud<N> as paid Cursor in seat_agent_kind or mrb_yields_to_older_fr will starve cloud seats behind depends-held FRs.
- Ear cloud workers launch Cursor agent.cmd (Ultra weekly login). They do not POST api.cursor.com. NACK no_agent_cmd when agent.cmd is missing. CURSOR_API_KEY is stripped from the child. The seat finishes like a bob worker: append PRIVMSG ACK then DONE or NACK to $env:BOB_OUTBOX (home\cloud-seats\<nick>\outbox.txt). The ear only relays. Do not ACK from the ear and do not treat stdout as DONE. Log agent.cmd stdout to home\cloud-seats\<nick>\agent.log. CAST IRON: every agent error (NACK, GIVEUP, launch failure) is raised on SimonBarnett/bobiverse through POST /bob/v1/intake.
<!-- harvest-tip:intake-in_72c03f72ba53483e -->
- Behind-main harvest tips: fold main, keep main 7cc709 agent.cmd bullet, drop stale short credential bullet, hostile-pin 932455 flamingo digest path before merge.
<!-- harvest-tip:intake-in_b7f7264cca5942f9 -->
- Empty GIT_CONFIG_VALUE_0 in agent_child_env breaks git; set credential helper only inside apply_seat_gh when a token exists.
<!-- harvest-tip:intake-in_8183415d58794c24 -->
- Gate cloud seat outbox DONE/NACK/GIVEUP on task+repo#issue; redact shop relay like shop_chunks.
<!-- harvest-tip:intake-in_2014ce37b7b74d56 -->
- Flamingo seats-off: prefer `home\no-update.guard` + bridge `seat_target=0` + `empty-online.disabled`; `Get-BobiverseNoUpdateReason` suppresses Sync/Update for those files (FR #10581) as well as Machine `BOBIVERSE_NO_UPDATE=1`
<!-- harvest-tip:fr-10650 -->
- Flamingo local ear tip when gh download is rate-limited: checkout origin/main at the target short SHA, run `bob\scripts\Build-BobEar.ps1`, swap with `Install-BobEarExe.ps1` and `_hotpatch_<ts>-<machine>-ear-tip-<sha>` backup; keep bridge `seat_target=0`, `empty-online.disabled`, and `run\cloud-seats.disabled` through the cutover; refresh ear-pin hash; pause BobEarPinEnforce only while smoke-testing suppress (FR #10573 / #10668). After `ircBob` is Running, run `bob\scripts\flamingo\Ensure-FlamingoSeatsOff.ps1` so flamingo-cloud* stays off.
<!-- harvest-tip:fr-10651 -->
- After a #10650 local ear freeze: never swap exe-only. Stage `common\scripts\bobreport.py` and `opencode_fuel.py` at the build tip beside `bob-ear.exe`, write `provenance.txt` with `runtime_bobreport_py_sha256` and `runtime_opencode_fuel_py_sha256` (FR #7548), and install with `Install-BobEarExe.ps1 -ProvenancePath` so `assert_ear_runtime_scripts` passes at start. On flamingo suppress boxes disable **BobEarPinEnforce** until the live pin hash matches the new exe (monitor otherwise rolls back to the prior pin). Keep seats-off markers and file intake with `exe_sha256` plus provenance keys.
<!-- harvest-tip:fr-10658 -->
- Flamingo ear still `!BORED` after a #10650 freeze: the sparse install tree under `BOBIVERSE_NO_UPDATE=1` can lag `origin/main` so `Build-BobEar.ps1` from `C:\AI\bob` may freeze an exe without merged #10573 cloud suppress. Rebuild from a **clean** full worktree at the intended tip (`git worktree add` / job tree, not the install checkout), swap with `Install-BobEarExe.ps1 -ProvenancePath`, refresh pin hash, keep `seat_target=0` + `empty-online.disabled` + `BOB_CLOUD_DISABLED=1`. Smoke: ear stdout must log `INFO cloud-worker step=suppressed reason=seat_target=0` (no `run_pair` / cloud `!bored`). A same-tip local bake that still reaches `run_pair` is a separate defect (#10665).
<!-- harvest-tip:intake-in_35dca426746840ef -->
- Comment-only duplicate-close FRs: close the receipt issue and DONE with merged PR covering canonical issue (#10613 for #10573).
<!-- harvest-tip:intake-in_08aca622a69349d7 -->
- A cloud seat turn ends only when DONE or GIVEUP is on the seat outbox and relayed to the machine shop channel. Then !bored.
<!-- harvest-tip:intake-in_409ede8999634ca8 -->
- Intake dupes on gh 401: implement on canonical FR #10592; close dupes with Duplicate of #N / fixed by PR #M
<!-- harvest-tip:intake-in_0bf1a122191d4b0e -->
- Every cycle hash bob-ear; new tip hashes (7D4647A1/2F22089F) replace pin under live service --- restore suppress bak; seat_target=0 must also block !startworker not only cloud-worker
<!-- harvest-tip:intake-in_7f6d6468736d434e -->
- Already-merged FR: gh pr view closingIssuesReferences then DONE merged URL; 10 passed test_fr10601_second_writer_bob_ear.py on seat
<!-- harvest-tip:intake-in_5a3bc47b6e5847c1 -->
- Bridge config.json with UTF-8 BOM: never Get-Content -Encoding utf8 + ConvertFrom-Json; use [IO.File]::ReadAllText
<!-- harvest-tip:intake-in_3a3b4cd6371c4930 -->
- autoupdate.disabled and ear-pin.marker must exclude bob-ear.exe from compose robocopy, not only full sync skip (FR #10671).
<!-- harvest-tip:intake-in_cde9563fa4e24831 -->
- Expected FR #9258 grok-context gap must not use runtime_failure.report_message --- titles look like crash FRs
<!-- harvest-tip:intake-in_edf3592c8f6d4f30 -->
- Jeeves opencode_seats: read per-machine seat_target/online from live /report before comparing BOB_OPENCODE_EXPECT_SEATS (default 2); seats-off hosts must not EXIT 1 on have=0
<!-- harvest-tip:intake-in_7902058502984855 -->
- External AgentIrc consumers: ProjectReference-only fixture + Category=ConsumerContract filter in build-agentirc
<!-- harvest-tip:intake-in_9e6e88678bc646e3 -->
- prefer extract_harvest_lessons and lesson: footer before collapsing intake body in skill-source tips
<!-- harvest-tip:intake-in_5b02e23d3b004980 -->
- On cloud seat process exit, call read_new_outbox(..., flush=True) so a terminal DONE/NACK/GIVEUP without trailing newline is relayed before synthesizing GIVEUP reason=agent_exit.
<!-- harvest-tip:intake-in_851f9698653d49bd -->
- Verify job worktree latch against origin/fr-10769 after fr-10726 merges --- pin-aware latch can regress while ear_cloud_workers stays kill-first.
<!-- harvest-tip:intake-in_43f1fb469da24ca3 -->
- Flamingo seats-off thrash: merge PR #10746; ops still need elev for NSSM BOB_SEAT_TARGET and Admin-ACL Restore-FlamingoCloudOnly.ps1
<!-- harvest-tip:intake-in_ens_16d8ac8fb517 -->
- After cloud_seats_suppressed_detail refactors to _env_seat_target_pin, update every source-order pin in test_fr10679 and test_fr10771 together.
<!-- harvest-tip:intake-in_ens_54ad276d0c36 -->
- When cloud_seats_suppressed_detail gains _env_seat_target_pin, pin-order tests must split on that call name not on BOB_SEAT_TARGET substring in docstrings.
<!-- harvest-tip:intake-in_3a187f3813ce423e -->
- When LLM edits strip -LiteralPath paths, pin Start-Bob with find_bare_literalpath_hits + WinPS Parser::ParseFile; main may already lack the bad pin block
<!-- harvest-tip:intake-in_9340b3688e2e41b2 -->
- When default-branch SKILL lags open harvest-lesson tips, intake overlay_open_harvest_lesson_skill_md merges missing harvest-tip anchors from sibling open PR heads before apply_lessons_to_skill_md
<!-- harvest-tip:intake-in_ens_9df84ca8b59e -->
- When cloud_seats_suppressed already honours env pin, still guard _bridge_file_seat_target_detail so guard-order regressions cannot resurrect seat_target=0 kills.
<!-- harvest-tip:intake-in_e749f009f8e840e9 -->
- When mergeStateStatus is DIRTY, fold main before PASS; reconcile Bobiverse-Common function inserts keep-both; hostile string windows must span full def not fixed char count
<!-- harvest-tip:intake-in_13c8da666d89474c -->
- Parked run.ps1 seats-off stubs in cloud-seats/run are not suppress signals; strip them before cursor_worker_argv.
<!-- harvest-tip:intake-in_ens_ef1ddacc23ec -->
- status-vs-alive is report-only; KillOrphanTrayEngines must match ParentProcessId to TipForm pid
<!-- harvest-tip:intake-in_6f386e21d054405d -->
- AgentIrc MRB on cloud: probe dotnet_sdk.has_dotnet_sdk(8); if false run AGENTIRC_MRB_PYTEST_FALLBACK not seat dotnet test
- jeeves-mcp MRB on cloud: same probe; if false run JEEVES_MCP_MRB_PYTEST_FALLBACK; CI owns test-jeeves-agent.yml dotnet (FR #11226)
<!-- harvest-tip:intake-in_8c3dc9171c0d40d1 -->
- Closed duplicate/twin intake → NACK before gh pr create
<!-- harvest-tip:intake-in_ens_b7d5aec7adfb -->
- Engine Get-BobTrayHover -LocalOnly: skip unified.jsonl weekly + never full Win32_Process scan for ircBob child check.
<!-- harvest-tip:intake-in_bf37d1b3b9524c08 -->
- Anchor Get-BobTrayHover with trailing brace; gate live fetch with -AllowLiveFetch regex on function body only
<!-- harvest-tip:intake-in_6d42968f65e34062 -->
- Treat reason=agent_exit like FR8375 infra-soft; idle-push must not target worker_list ghosts
<!-- harvest-tip:intake-in_61ae08219be3457d -->
- Ghost offer loop: mirror !assign shop snapshot in offer_focus_top purge --- do not wait for NAMES refuse.
<!-- harvest-tip:intake-in_dd874de2ae154cb1 -->
- Exact-title issue_skip_fr_reason rules must match worker_start_model intake title byte-for-byte
<!-- harvest-tip:intake-in_9510946d5b4449e5 -->
- require_machine: _seat_machine_id must call parse_cloud_seat_nick before pid-only regex or cloud shops starve on !bored.
<!-- harvest-tip:intake-in_ens_566684a7e482 -->
- Invoke-BobTrayStartWorkerQueue: purge stale kind=auto/empty-/undercap- reqs at tick start; intake only on direct Start-BobTrayWorkerExe/recycle refuse.
<!-- harvest-tip:intake-in_a3526afb7f984bc3 -->
- Cloud worker logs use exception_log_fields(exc) not str(exc) for HTTPError
<!-- harvest-tip:intake-in_0cb058627a80442f -->
- exception_log_fields(exc) lesson belongs in harvest; fold main when intake bundles a bullet already merged
<!-- harvest-tip:intake-in_ens_80e697314b3e -->
- fold main when intake bundles bullets already on main; drop tips owned by open sibling harvest PRs
<!-- harvest-tip:intake-in_c2c9ba5c4aaa48da -->
- non-chair overlay must not EXIT2 on live report 502; heal stays walrus BobCallback
<!-- harvest-tip:intake-in_dc75411f084541bd -->
- When rebasing kill-switch flamingo diffs, diff ear_cloud_workers.py against main for accidental drops of FR #10547/#10785 helpers before PASS.
<!-- harvest-tip:intake-in_ddc01c33a92f4775 -->
- Before dropping a bundled harvest tip, grep main for the intake anchor; dedupe FAIL needs restore PR + count==1 hostile test
<!-- harvest-tip:intake-in_a7b66d04b8554f75 -->
- When reordering cloud_seats_suppressed_detail, run test_fr10547 and bored_due pins in the same pytest batch --- big single-file edits can delete unrelated helpers on the branch.
<!-- harvest-tip:intake-in_438317873982489c -->
- Dot-sourcing a param() library script in WinPS resets caller switches with the same name; stash switches before dot-source.
<!-- harvest-tip:intake-in_48f48aee4a52407a -->
- Airc pack: branch installDirFromBlock on product name; fresh install only NOT Installed for MSI-folder CA
<!-- harvest-tip:intake-in_ens_f3a415262ab5 -->
- After #10026 PIN lands, wire sdk_exec to launch_priority_mcp_wcf_cli; legacy suites need AIRC_PRIORITY_PREPARE_LEGACY=1 and WCF prepare tests need AIRC_PRIORITY_WCF_PREPARE=1.
<!-- harvest-tip:intake-in_48f48aee4a52407a -->
- Airc pack: branch installDirFromBlock on product name; fresh install only NOT Installed for MSI-folder CA
<!-- harvest-tip:intake-in_a71e66b989104bc0 -->
- Hostile: reject PIN entry with .. in resolve_priority_mcp_cli; wcf-cli requires --from-airc
<!-- harvest-tip:intake-in_cf56acdfec454511 -->
- Before FR vendor work on hot assigns, fetch origin/fr-N --- another seat may already have the PR open.
<!-- harvest-tip:intake-in_ceca926c233441d1 -->
- When OAuth token lacks workflow scope, fold new pytest into test_fr10027_* so pytest-airc-priority picks it up without editing .github/workflows
<!-- harvest-tip:intake-in_e09830138adb49a0 -->
- Default PRIORITY prepare wires airc_priority_cli; legacy WINRUN and WCF prepare stay behind AIRC_PRIORITY_PREPARE_LEGACY and AIRC_PRIORITY_WCF_PREPARE.
<!-- harvest-tip:intake-in_062c62c65dde4107 -->
- When MRB fold leaves twin harvest-tip anchors, FAIL needs restore PR plus count==1 hostile test before PASS.
<!-- harvest-tip:intake-in_adc2481672734826 -->
- format_bounded_priority_out must call redact_priority_payload so CLI/WCF console paths scrub before IRC framing when console skips pre-redact
<!-- harvest-tip:intake-in_a6cd58328d3f4846 -->
- AIRC-HIDE-03: never sdset before Install-Airc Start-Service or install fails under tightened DACL
<!-- harvest-tip:intake-in_143596011395457f -->
- Empty-file harvest skill-source tips: test Lessons bullets and lesson: footer before legacy what/where collapse.
<!-- harvest-tip:intake-in_3da791413a8f4ca7 -->
- SCM SERVICE_TABLE_ENTRY sentinel row: never assign None to WINFUNCTYPE fields --- leave calloc row 1 alone.
<!-- harvest-tip:intake-in_f7d3a371fa694f31 -->
- After DONE|GIVEUP, apply same_closed_job to full assign lines, not only NAK busy restarts
<!-- harvest-tip:intake-in_ens_784efe02f6a6 -->
- When ops registers BobEarPinEnforce on flamingo, productize Enforce-BobEarPin + Register task and retire the hand-rolled schtask after #10601 guards land.
<!-- harvest-tip:intake-in_2dc9ed31bcb94967 -->
- After merging main into an open startworker seats-off PR, re-run test_fr10685 and test_fr10670---empty-online suppress fixtures must set explicit bridge seat_target>0 when env pin is absent.
<!-- harvest-tip:intake-in_f277c33863ef4dae -->
- Flamingo local ear freeze: Build-BobEar at tip when gh rate-limited; Keep seats-off markers through swap; Ensure-FlamingoSeatsOff after ircBob restart.
<!-- harvest-tip:intake-in_d44688999fa449d8 -->
- When an MRB tip stacks ear-nack on already-merged offer-gate (#10921), FAIL-supersede to the clean branch PR; re-verify pytest on main before DONE PASS.
<!-- harvest-tip:intake-in_1ccc94bfbd884efa -->
- Walrus overlay: ircbob_ear uses _common.non_chair_overlay(require_missing_queue=False) and _missing_digest_overlay_blocked so unknown child probe does not fake ear-down
<!-- harvest-tip:intake-in_7eaed5fcaa9b446c -->
- Parallel fr-10902 vs #9130: on airc_scm_host add/add keep main _service_table_sentinel(cast); net merge delta is test_fr10902 subprocess pin only
<!-- harvest-tip:intake-in_0737052bc8d04896 -->
- When MRB adds a second Lessons:-bullet ellipsis case, wire both empty-file (~3490) and multi-lesson (~3212) paths.
- When MRB adds a second Lessons:-bullet ellipsis case, wire both empty skill-source (~3515) and multi-lesson Lessons: (~3231) paths in intake.py.
<!-- harvest-tip:intake-in_0fc46db1b49a4669 -->
- docs-only intake receipts: pin operator playbook in harvest + bob-ear.md with contiguous hostile window test; live Build-BobEar stays on fleet box.
<!-- harvest-tip:intake-in_172eeda92d0e45e5 -->
- After #10650 local ear freeze: stage bobreport.py and opencode_fuel.py, write provenance runtime SHA keys, Install-BobEarExe -ProvenancePath; pause BobEarPinEnforce until pin matches.
<!-- harvest-tip:intake-in_6aad001b8e55484c -->
- When #10639 fuel-hold meets #10622 empty-online queue policy: refuse fuel-hold auto in queue via Get-BobTrayAutoSeatStartBlockReason without Write-BobTrayUnrequestedSeatStartIntake; keep Remove-BobTrayAutoStartWorkerReqsWhenDisabled + Test-BobTrayQueueBlocksEmptyOnlineAuto for empty-online.
<!-- harvest-tip:intake-in_8a28486a457c4237 -->
- When overlay_open_harvest_lesson_skill_md bundles sibling tips into SKILL.md, build lesson PR body from every new harvest-tip anchor vs main, not only the intake receipt line.
<!-- harvest-tip:intake-in_8ad35656471e49db -->
- After #10731 cloud-only, pin resolve_bob_cloud_disabled ordering in fr10573; keep empty_online_disabled module-level only
<!-- harvest-tip:intake-in_a0555f0094e14bab -->
- LocalSystem ear must read install config/seat_target and run/seat_target.0 not only user-bridge when NSSM pin>0
<!-- harvest-tip:intake-in_bbfdf61e35254135 -->
- Dynamic-import ear modules still need explicit build-bob-ear path pins when absent from frozen-graph CI sync
<!-- harvest-tip:intake-in_ens_763b05af198d -->
- After widening skip_fr, MRB FAIL: title skip still blocks claim_from_payload; label-only mrb-fail rows enqueue
<!-- harvest-tip:intake-in_89b678dd7561426d -->
- When product offer policy moves to code (10972), grep harvest SKILL for stale stay-unoffered tails on adjacent bullets.
<!-- harvest-tip:intake-in_ec69557125e04658 -->
- When stall waiting tips are already merged pulls, pass pr_exists into detect_self_review_deadlock or resync purges before filing.
<!-- harvest-tip:intake-in_4ad3477347a94f88 -->
- When a stall receipt evidence.row issue is closed, auto-close the bobiverse stall via ticket_closure reconcile, not only when seats still give up on live queue rows.
<!-- harvest-tip:intake-in_ens_6068d040da4c -->
- Check row_require_machine before bobiverse machine GIVEUP; body require_machine: alone does not pin; jeeves.exe: title pins walrus
<!-- harvest-tip:intake-in_f7ee15af68c6493d -->
- #10059 blocks ordinary OPEN depends; unheld fr-digest uses ok-fr-digest (BOB-G1)
<!-- harvest-tip:intake-in_ens_918f8c32f4c2 -->
- When detect_self_review_deadlock fires false stalls on stale author_seats, enrich MRB rows and use _mrb_idle_block_reason like offer before idle-block checks.
<!-- harvest-tip:intake-in_0b79506d920a4733 -->
- In embedded WinPS launchers, reuse coerced capture blobs (outStr) for -match gates instead of raw stderr+stdout + joins
<!-- harvest-tip:intake-in_584312a6c5584837 -->
- Give Cursor seats a run_dir/cursor-home USERPROFILE (seed cli-config once) like GROK_HOME --- do not share one Windows profile across parallel agent.cmd children.
<!-- harvest-tip:intake-in_0884ff42cb674eef -->
- Docs-only gate-decision PRs: re-run fr9858/fr9434/fr10059 and pin operator phrase in digest doc; fix stale test docstrings describing rejected rule A
<!-- harvest-tip:intake-in_019e46866ec7418a -->
- heal_bored_latency recycle_skipped:no_machine on marchhare-cloudN: _seat_machine_id in enqueue_recycleseat_shop_only and marchhare-cloudN stall keys in _bored_latency_stable_key
<!-- harvest-tip:intake-in_04fb4794a48548ec -->
- Under fuel-hold only, pass SeatNick into Get-BobTrayAutoSeatStartBlockReason for restore-after-recycle when clicked-seats.txt has the nick; empty-online still blocks all auto restore paths.
<!-- harvest-tip:intake-in_3ea6df962a1e4ece -->
- via-intake TipForm-restore titles are shop FR receipts: seat closes NOT_PLANNED with #9462 pointer, not a new implement PR from redqueen
<!-- harvest-tip:intake-in_4c97705a548646c6 -->
- gitjobs FR-1: ship SQL DDL + gitjobs_migrate.py --dry-run in CI; walrus apply stays ops sqlcmd not seat pin
<!-- harvest-tip:intake-in_8247a8eea2f14952 -->
- After label webhooks, call offer_preplan.ingest_json_queue so !bored order tracks JSON before hourly resync.
<!-- harvest-tip:intake-in_cec33a9adf3447f4 -->
- When cutting queue.json SoT, test _load_queue_unlocked_for_offer in isolation --- full offer_focus_top still touches queue.json for legacy heals
<!-- harvest-tip:intake-in_ff92af8fe6514c93 -->
- Before PASS a preplan stack PR, merge origin/main in the MRB tree; a full offer_preplan.py replace that drops ingest_queue_json is FAIL.
<!-- harvest-tip:intake-in_1b6d327d31054e4b -->
- offer_focus_top default checkers are None; depends_issue_open_checker is heal/sweep only (FR #10998 `_offer_stamp_checkers`)
- When fr-digest gains hold via labeled webhook, clear_offers_for_held_digest_children immediately (unaccepted sticky + accepted soft-release) and queue a stand_down notice for #bobiverse.
- Digest batch filing: capture $r = Report-BobiverseIntakeIssue; use $r.number (or ISSUE_NUMBER= host line), never $Matches on prose URLs (FR #9837).
- When a dispatch/focus filter drops rows from ordered_unaccepted, also skip those rows inside mrb_yields_to_older_fr (and similar raw-unaccepted walks) or tip MRBs stay empty behind lock-blocked tray FRs.
- When merging monitor Invoke-JeevesMonitorCheck.ps1 ValidateSet conflicts, union token lists so tip checks (shop_wire_assign) and main checks (digest_ci_gate, 9830_harvest, lessons_digest_harvest) all remain.
- Harvest-lesson tips are documentation; they do not require CI --- light triage then gh pr merge --admin --squash (fold CONFLICTING same-SKILL appends onto tip first)
<!-- harvest-tip:intake-in_ens_10b9ac6fdd38 -->
- When review_blocked_for_author becomes a no-op, grep jeeves/tests for refused/empty self-MRB and mrb_has_eligible_reviewer=False recycle expectations in the same PR.
<!-- harvest-tip:intake-in_ens_cd5dfda3206f -->
- gitjobs prod DB is git (schema gitjobs); fleet ODBC defaults in gitjobs_conn.py with BOB_GITJOBS_SERVER=walrus\BOB or walrus,14333.
<!-- harvest-tip:intake-in_ens_d52ccf6c6edb -->
- FR #11105: after scrapping chair self-MRB, drop UAT touch from _ledger_blocks too; repo UAT needs_human keys off giveup-all not touch-only (workers still self-UAT via skills).
<!-- harvest-tip:intake-in_ens_daae90fd5a81 -->
- After scrapping chair self-MRB, drop all ledger-touch refusal in ``_ledger_blocks`` for MRB/UAT (FR #10999/#11100/#11105); keep giveup and fr_done; repo UAT needs_human keys off giveup-all not touch-only; workers own self-MRB/self-UAT.
<!-- harvest-tip:intake-in_e97550ec5ab54cb2 -->
- Walrus digest: non_chair_overlay require_missing_queue=False plus _missing_digest_overlay_blocked before overlay child probe (pairs with Walrus overlay bullet above).
<!-- harvest-tip:intake-in_15ada303df7b40b2 -->
- When Get-BobiverseJobWorktreeBase already redirects low-full C but job_worktree_base omitted FR 9692/8493/6257, align Python with PS and pin cross-volume redirects via assume_free_gb tests.
<!-- harvest-tip:intake-in_260c614e6d6c4587 -->
- When file_submission uses skill_file_base_for_path, call merge_missing_harvest_tip_blocks(skill_file, main_md) before overlay_open_harvest_lesson_skill_md so merged tips on main are not dropped.
<!-- harvest-tip:intake-in_467b0db973364ace -->
- Defer TrayEngineFailure at storm trip until after FR9471 reload; decrement engineStarts on transient exit ok
<!-- harvest-tip:intake-in_875efb2a78374927 -->
- When bob-ear.exe dies in the first two seconds with FR #7548 hash mismatch, set runtime_bobreport_py_sha256 to the installed bobreport.py hash and restart ircBob. sc continue does not clear that PAUSED state.
<!-- harvest-tip:intake-in_5488c11a47f34f07 -->
- Centralize gitjobs MSSQL ODBC in gitjobs_conn; default database git not gitjobs; store/project alias mssql_connection_string.
<!-- harvest-tip:intake-in_9e7b1e7b0543428a -->
- After Services.msc hide, treat Get-Service cannot-find as hidden/denied and fall through to sc/SYSTEM --- never throw from Get-AircServiceState.
<!-- harvest-tip:intake-in_a10c29884f554f60 -->
- When a shop label is offerable but excluded from SKIP_FR_LABELS, mirror resync UAT gate comments with an explicit issue_blocks_repo_uat carve-out (like needs-mrb1).
<!-- harvest-tip:intake-in_b9e0dfc3dc9f439f -->
- A !bored seat is a new idle process. Clear offered_to inside the ACK window and offer the job again. Do not NAK !BORED busy for that pin.
<!-- harvest-tip:intake-in_c7bec17de0974daf -->
- Ensure-BobiverseHarvestSkillPr: is_mrb_skill_playbook_lesson routes to bobiverse-bob-job-mrb (includes chair bored_reader_try_lock / git-claim.lock !bored reader playbooks, FR #11642; pytest pin or test_fr* hostile-review pins before PASS, FR #14286); is_fleet_ops_install_recover_harvest_lesson routes Restore-BobiverseServiceAfterFailedInstall / Recover-BobiverseService / Update-BobiverseService StateDir / MSI recover playbooks to bobiverse-fleet-ops (FR #13971 / FR #2948 class, never harvest); late harvest when `bored_reader_try_lock` is already on main `common/scripts/gitclaim.py` skips as lesson_already_covered; harvest_promote_pending_fr waits for cited FR close; harvest_promote_pending_main_path waits until cited common|bob|jeeves|airc scripts|tools paths exist on main (product FR first, same class as job-mrb docs/mrb); FR #13674 open/recent lesson twins require the same `lesson(<book>):` book as `-Book` (never cite the newest unrelated harvest PR)
<!-- harvest-tip:intake-in_d90660512d054e6e -->
- Mutex(true,name,out createdNew) is the correct single-instance gate on Windows; same-process WaitOne(0) twins both pass.
<!-- harvest-tip:intake-in_f74baea83ed24933 -->
- When lifecycle composes push+hang, wire PUSH wakes to NoteActivity or 45m stall false-positives after FR-B wires the child.
<!-- harvest-tip:intake-in_ee95ba5602a7456f -->
- When overlay_open_harvest_lesson_skill_md folds open harvest-lesson PR heads, merge_missing_harvest_tip_blocks must diff harvest-tip anchors and lesson bullets against default-branch SKILL.md so a lagging seat SkillFile does not re-bundle tips already on main (FR #11065).
<!-- harvest-tip:intake-in_38b0e2eb048947a5 -->
- FIX conflict-fold on open FR tip: verify merge with pin tests; add Pack and new test files to airc_ci_source_paths + build-airc.yml paths so onedir staging changes re-run build-airc.
<!-- harvest-tip:intake-in_56e64143c0bc456f -->
- Start-BobFleetTray -ForceNew: Get-BobTrayPriorProcessHits excludes caller PID+ancestors; host-shaped -File match only; dot-source BobTrayLifecycle before first tray census.
<!-- harvest-tip:intake-in_58e522d518764c11 -->
- JeevesAgent LauncherFrCTests: dispose AgentLog before File.ReadAllText; GrokMcpBootstrap dryRun must not call live grok mcp list (print-launch/CI).
<!-- harvest-tip:intake-in_6eb7c9afcb9f4df5 -->
- bored-latency cloud nicks: honor digest seat_target=0 from ear suppress
<!-- harvest-tip:intake-in_9629d33d99cf4683 -->
- Wire new Jeeves monitor checks via tools/monitor/*.py, Invoke ValidateSet, monitor-start table, and test_frNNNN pytest.
<!-- harvest-tip:intake-in_b8122f6ec8984db2 -->
- Static pins for PowerShell -in tuples must use regex, not text.replace(space) - return ($x -in ...) breaks naive collapse
<!-- harvest-tip:intake-in_e52905a56d11434c -->
- MSI/ARP matching InstallRoot VERSION above common\\VERSION on same install work tree: align FR #1018 compare (Test-BobiverseSamePath + ARP) before skip-newer-install.
<!-- harvest-tip:intake-in_e79080dc02874c82 -->
- Hostile pin: Install-FlamingoBobTipCatchUp order worker,tray,ear and exit 2 on -Install -DryRun together.
<!-- harvest-tip:intake-in_b0f14c2f623049c9 -->
- FR #11168: After `mrb_merge_gate.py --merge`, `invoke_gh_pr_merge` re-checks `gh pr view`: `state=CLOSED` without `mergedAt` is exit 1 even when `gh` returned 0 (class #11162). Parallel harvest tip folds onto main can disable auto-merge and close the PR; `gh pr view mergedAt` before fold/push (FR #10465) and comment `merge-on-green pending` when auto-merge refuses (FR #3948).
<!-- harvest-tip:intake-in_4c7053876c284ccc -->
- Install-BobEarExe provenance: hex SHA lines need a separate decimal elseif in Get-ProvHashMap or size keys never enter the map.
<!-- harvest-tip:intake-in_a464a6dc7af44ba4 -->
- When overlay duplicate closes an MRB pull while the seat still holds ACK, worker FINISH and mrb_merge_gate refuse PASS/merge; wire GIVEUP mrb-head-closed.
<!-- harvest-tip:intake-in_ens_a6e839245683 -->
- When main adds HandleMemberSync 366 while a stacked FR adds AGPK on a top-level 366 handler, fold AGPK into the 366 branch inside HandleMemberSync and keep NamesNumericChannel for channel arg parity
<!-- harvest-tip:intake-in_ens_bea9e832b3c2 -->
- Before FR implement on hot intake, check gh pr for issue N and origin/fr-N --- merged twin closes issue; DONE merged URL not a second PR.
<!-- harvest-tip:intake-in_ens_e50d365156f6 -->
- jeeves-mcp stacked fixes: verify GrokMcpBootstrap dryRun early-return and simulated fr-4 merge CI, not tip-only dotnet on seats without SDK.
<!-- harvest-tip:intake-in_3315510717dd429a -->
- !seats ON|OFF|<n> (FR #11070): when live seats exceed new max, drain highest -cloudXX via run/seats-drain; max 0 sets run/startworker/startworker.disabled
<!-- harvest-tip:intake-in_ens_a999ad488665 -->
- Stack SEAT-02 on fr-11068 branch: bob_seats fill + startworker stored cap; batch queue skips cooldown.
<!-- harvest-tip:intake-in_6395ba5a12f44042 -->
- Intake harvest tips for !seats must cite !seats ON|OFF|<n> and run/seats-drain (FR #11070); pin with test_mrb11236_hostile_seats_drain_lesson.py
<!-- harvest-tip:intake-in_d548a1c97b424a57 -->
- When PATH lists dotnet.exe before the SDK install, probe --list-sdks and prefer 8.x instead of taking the first existing host
<!-- harvest-tip:intake-in_4f2c9f26daa24331 -->
- HTTP gitjobs rows must use GET/#10994-shaped IssueId and upper task when patching FR10994 writer rows
<!-- harvest-tip:intake-in_ens_a92c9df8cb5f -->
- After gitjobs writer normalization FR, pin HTTP _identity and DELETE bare ids; GET query filters may still need a follow-up FR.
<!-- harvest-tip:intake-in_874538222624470d -->
- In Bobiverse PS1 use $consoleHome not $home; automatic $HOME is read-only
<!-- harvest-tip:intake-in_1695954f21eb41ac -->
- OWN_PROCESS airc-service-net: Main must skip ImagePath IRC tokens; coordinator reads Environment.GetCommandLineArgs() not OnStart args
<!-- harvest-tip:intake-in_b47b172f2e7c4048 -->
- merge=union on harvest SKILL.md can re-append an on-main harvest-tip block; refuse merge with check_harvest_tip_anchors.py / mrb_merge_gate FR #11278 before PASS; pin test_fr11278_harvest_union_merge_dedupe_gate.py
<!-- harvest-tip:intake-in_a615c22af6774fdb -->
- When !seats fill moves off startworker queue to ear supervisor, pin run_pair cloud-seat-max and should_restart in hostile tests
<!-- harvest-tip:intake-in_ens_168e51e73998 -->
- Airc CS-08 cutover must dot-source common hide helper and invoke hide after Invoke-AircServiceControl RUNNING, not only in Install-Airc.
<!-- harvest-tip:intake-in_2dbde9581fdc48ad -->
- Post-merge land PRs need MRB re-offer: verify head on main, run WSS env sync pins, board PASS @ head SHA without re-merge.
<!-- harvest-tip:intake-in_530ecafd4b5c4a71 -->
- Self-contained dotnet publish (PublishSingleFile=false) needs hostfxr beside exe in MSI; pin Build-Msi pre-heat assert wiring in pytest
<!-- harvest-tip:intake-in_ens_a8edc956e35c -->
- When an open FR PR already Closes the issue with tests and evidence, verify and DONE with that URL --- do not re-implement on re-offer
<!-- harvest-tip:intake-in_eb86800f4dee4e0b -->
- When build-jeeves reddens after relaxing bored busy, re-pin seat_pending_offer and accepted busy before release_unfinished_offer_on_bored
<!-- harvest-tip:intake-in_ens_0771f2d3c69b -->
- PS integration tests from pytest: append async files with a Python thread, not Start-Job inside powershell -Command.
<!-- harvest-tip:intake-in_ba2fb111243947dd -->
- Hostile pin before harvest tip: test plan must note red-until-parent; merge harvest tip next
<!-- harvest-tip:intake-in_290f831117764498 -->
- gitjobs MSSQL sync must call _link_job_repos_mssql after job upserts; focus.json to Repo columns needs a separate FR when ircJeeves still json-only without BOB_GITJOBS_SERVER
<!-- harvest-tip:intake-in_ens_c40f1be59b7e -->
- After schema-5 Repo table, focus lives on Repo rows via focus_ignore.load_focus(BOB_DIGEST_HOME), not Job.FocusPriority mirrors.
<!-- harvest-tip:intake-in_ens_4f76ff298508 -->
- Post-merge MRB: checkout headRefOid worktree, re-run hostile pins, board PASS @ sha, DONE without merge gate.
<!-- harvest-tip:intake-in_c43e27928f064b57 -->
- Empty chair focus.json must hit _sync_focus_repos_mssql global InFocus clear without NOT IN
<!-- harvest-tip:intake-in_ens_3dadf5796e23 -->
- Install-Airc QuietExec: quote SetInstallCmd paths on WinPS 5.1 (FR #3741).
<!-- harvest-tip:intake-in_ens_f2498769396b -->
- Clear-BobiverseSeatDisk -Reclaim runs before capacity intake when JobWorktrees leaves FreeGB low.
<!-- harvest-tip:intake-in_ens_45577c1b476c -->
- Invoke-BobiverseHarvest neutralizes Closes #N in harvest tip bodies (FR #4371).
<!-- harvest-tip:intake-in_ens_b878b82a4152 -->
- Invoke-BobiverseHarvest Protect-HarvestBodyClosesKeywords strips Closes #N/#M (FR #4419).
<!-- harvest-tip:intake-in_fe5ba7e7afab4a6c -->
- FR #11099 follow-up: crash_report on hash mismatch must except BaseException (KeyboardInterrupt is not Exception)
<!-- harvest-tip:intake-in_02e5bd0e38e842f8 -->
- Hostile gate for gitjobs cutover: `python common/scripts/gitjobs_migrate.py --dry-run` schema_version must match tip `GITJOBS_SCHEMA_VERSION` + gitjobs pytest (e.g. test_fr10993, test_fr11322) before walrus `BOB_GITJOBS_SERVER` on production
<!-- harvest-tip:intake-in_5cd99d8e24334a97 -->
- When FR closes VISION/AGENTS/worker docs, grep bobiverse-bob SKILL table for stale Agents/Plan tray CLI row.
<!-- harvest-tip:intake-in_a2291c9767504a97 -->
- t773u flat scripts: Resolve-BobiverseAircServiceControlScript must probe Join-Path PSScriptRoot Invoke-AircServiceControl.ps1 like intake report resolver
<!-- harvest-tip:intake-in_ens_d72488d0234e -->
- Before implementing AIRC-HIDE-04 resolver FRs, grep main for Resolve-BobiverseAircServiceControlScript and test_fr11382
<!-- harvest-tip:intake-in_ens_22f6a932622b -->
- When ircBob is Running and no bob-ear.exe exists, read stderr for ParameterBindingException BobHome. Start-Bob.ps1 and Select-BobEarLaunch.ps1 must ship as a pair: the call passes -BobHome only when the function declares it. A sync-done log is not proof those two files match. Restore the matching Select-BobEarLaunch.ps1 from main, then nssm start ircBob.
<!-- harvest-tip:intake-in_d103c1e224a5460c -->
- Fleet Airc SCM helpers dot-sourced inside Import must be published to function:global: and Invoke-AircServiceControl must guard CLI on dot-source (FR #2928 parity).
<!-- harvest-tip:intake-in_15e547bcaf634ba7 -->
- Copilot seat spawn: clear cache + fetch_models_get_document each tick; refuse without substitute
<!-- harvest-tip:intake-in_ens_2b926fd464aa -->
- FR #11363: mirror !seats pattern---bob_copilot.decide in ear handler, sync_chair_copilot_flag for chair handoff gating
<!-- harvest-tip:intake-in_06dd85d4c4e441fd -->
- Cloud shop seats share worker github.token; omit .github/workflows on FR tips; pin exact bob-ear H2 in hostile tests not loose FR number grep.
<!-- harvest-tip:intake-in_1048e656c1d74bf2 -->
- Gitjobs repository create/rename on POST /bob/v1/git: handle_git_webhook runs _write_git_db (github_db_webhook.apply_github_event) before 204; other deliveries use bobcallback.GIT_EVENTS chair queue on the same URL (merged MRB #11443).
<!-- harvest-tip:intake-in_1d48fc9656804816 -->
- Airc fleet Import: publish Invoke-BobiverseScExe/Invoke-BobiverseServiceScViaSystem; completeness via stamp + Get-Command at Import entry---not Get-Item function:global or New-Item publish
<!-- harvest-tip:intake-in_26cb5cd0a6ba4cdd -->
- Copilot _default_launch_seat should write ear_cloud_workers-parity start-config.json before HELO; pin with supervisor tick test.
<!-- harvest-tip:intake-in_2d51f172277243b6 -->
- Airc MSI flatten puts control scripts in scripts\, not airc\scripts or common\scripts. Prove SYSTEM connectivity with a SYSTEM scheduled task against the IPv4 from Dns.GetHostAddresses, not BeginConnect on the hostname.
<!-- harvest-tip:intake-in_34b15cce349b42c1 -->
- After FR #11363 Bob ear owns !copilot: delete focus_ignore.parse_copilot_cmd; pin with hasattr test + test_fr10063 dispatch None.
- Copilot supervisor tick must write copilot-seats/<nick>/start-config.json (bob.ntsa.uk MCP only) before HELO; pin test_default_launch_writes_start_config_before_helo.
<!-- harvest-tip:intake-in_bb273696dbda4064 -->
- Every systray Agents item maps to one vendored exe from that product release. The upstream release is built first. A new Agents item with no vendor exe fails bob MSI CI. Workers are not this gate.
<!-- harvest-tip:intake-in_e81fa3da7ed64bb6 -->
- Windows PowerShell 5.1: multiline throw ( ... ) with a string containing # breaks parse (# starts comment); use single-line throw or -f format.
<!-- harvest-tip:intake-in_2611a5de78f84c7f -->
- When Install-Jeeves needs webhooks\webhooks.exe, Pack-BobiverseRelease must stage it (artifact or Build-Webhooks freeze) with the same pyodbc embed assert as jeeves.exe.
<!-- harvest-tip:intake-in_a95570474d474043 -->
- Cloud FR tips land workflow YAML on a follow-up fix(mrb-N) fold PR; pin handoff removal and pr==push path sets on mrb-N.
<!-- harvest-tip:intake-in_c09dddf8cf354abd -->
- When PS ToolStripMenuItem regex spans miAgents parent line, skip label Agents like CS MenuItems path; pin with stub+live pytest.
<!-- harvest-tip:intake-in_ens_3bd5932052f1 -->
- Workers removal: update test_tray_dialogs_828 dump-menu list and fr9262 doc pin (no **Workers** inventory line).
<!-- harvest-tip:intake-in_1b295a40978f45c0 -->
- When multi-lesson harvest intake promotes, skip sibling overlay and split tail lessons via promote_split_child file_submission (FR #11484).
<!-- harvest-tip:intake-in_870f890f1a004e7d -->
- Pin ^on:\\n  workflow_dispatch: --- unindented dispatch breaks Actions YAML and passes loose in-on regex tests.
<!-- harvest-tip:intake-in_ens_3a01f6932cba -->
- Doc-only FRs after a product merge: flip the superseding dual-path pytest to assert absence and add fr-N pins on doc line + New-BobGitWebhook.ps1 URL.
<!-- harvest-tip:intake-in_ens_43cb1e89f827 -->
- mrb_merge_gate scans every PR comment for FR#issue mentions --- prior seat boards citing held siblings block merge until hold clears
<!-- harvest-tip:intake-in_01cc07c997574e62 -->
- Never use bob install_root as workspace for foreign FR repos; NACK product_repo_missing on GitHub 404/410 before ACK.
<!-- harvest-tip:intake-in_ens_ee999de118a9 -->
- When reusing fr-N branch, fetch PR state before push; if MERGED with missing commits, cherry-pick to new branch and Refs the closed issue
<!-- harvest-tip:intake-in_ens_8c4d642defeb -->
- gitjobs_ci: workflow_run/check_run upsert keyed by RepoId+Source+ExternalId; migrate dry-run must list 014_ci.sql at schema 14
<!-- harvest-tip:intake-in_083b6b5151a84db3 -->
- Foreign FR with no GitHub repo/issue: GIVEUP after ACK; never DONE with invented URL; chair fix is on main via #11514
<!-- harvest-tip:intake-in_79b85b4ea92f4c69 -->
- MRB: _git_bored must call seat_pending_offer and accepted_job_for_seat before release_sticky_offer_on_bored.
<!-- harvest-tip:intake-in_f12932800b9249de -->
- Block FR/MRB and ungated offerable_count while catalog workflow_run is in_progress via gitjobs.Ci linked to Build.
<!-- harvest-tip:intake-in_ens_425ba74f6b7c -->
- jeeves MSI pack-time webhooks freeze: always $null = & Build-Webhooks and capture assert_python stdout --- pyodbc present in lines join $stage and heat fails.
<!-- harvest-tip:intake-in_701134c9eb7e4fae -->
- airc MSI INSTALLDIR follows the folder that contains the MSI (FR #10030). airc 3.0.0 install fails until service-control helpers are loaded in script scope; roll back to the registered previous MSI if 1603 removes VERSION.
<!-- harvest-tip:intake-in_ens_5afb3e19043c -->
- Tray seat paint PRs must run bob/tests/test_fr7147_tray_start_model.py before merge; Status WorkerLine must mirror Hover job-ref resolvers.
<!-- harvest-tip:intake-in_ens_417429a5d2c1 -->
- Already-merged MRB FIX tip: re-verify on stacked branch tip, board PASS @ fix SHA, DONE without merge gate; parent product PR still needs its own MRB.
<!-- harvest-tip:intake-in_79bb7a9dbccf4e52 -->
- !bored means the seat is waiting. Re-send its open offer or accepted row. Never NAK !BORED.
<!-- harvest-tip:intake-in_ens_db2d0400da4c -->
- When _lock must span Jeeves processes, always take git-claim.lock even with inproc RLock; refresh FR1993 pins that assumed inproc-only.
<!-- harvest-tip:intake-in_ens_0b087ef26c8f -->
- Post-merge MRB: worktree at merge commit; local sparse install may lag main --- run targeted jeeves bored tests on merge tip not install cwd.
<!-- harvest-tip:intake-in_ens_4b973c064408 -->
- Per harvest-tip anchor, pin one needle per tip in a forward window --- never bundle bullets from earlier tips under a later anchor.
<!-- harvest-tip:intake-in_9daa65a053764fbf -->
- When mixed harvest tips carry MRB playbooks, guard merge_missing_harvest_tip_blocks, discard stale SkillFile bases, drop_new_mrb_playbook_harvest_tips on harvest book, and strip harvest/SKILL companions on MRB reroutes
<!-- harvest-tip:intake-in_ens_2a990dba803f -->
- Chair MRB reader-lock harvest playbooks: is_mrb_skill_playbook_lesson + harvest_chair_mrb_lesson_product_on_main(gitclaim anchor) before promote gates.
<!-- harvest-tip:intake-in_f98966d4b618463d -->
- Detached Apply must dot-source Common+fleet at Invoke-Apply entry and stage flat scripts in run dir.
<!-- harvest-tip:intake-in_ens_d058711ecff6 -->
- Under Set-StrictMode read optional globals with Get-Variable; when Install-AircConsole skips dot-sourcing Common, Initialize script defaults inside Get-BobiverseServiceAiDirs/Select-BobiverseAiRoot.
<!-- harvest-tip:intake-in_3c260cd962ec491e -->
- Say the !bored line on the IRC reader before any digest or last-bored write, and never run ACK on that same thread.
<!-- harvest-tip:intake-in_ens_51dcc8441413 -->
- Digest FR assigns: verify issue state before worktree --- go-gate digests close when child merges; DONE with child PR URL not a new implement PR
<!-- harvest-tip:intake-in_b8507b82cc984d06 -->
- If the chair IRC reader leaves recv, close the socket and exit the process. Do not leave ircJeeves up with a live outbox and a dead reader.
<!-- harvest-tip:intake-in_ens_623dcc22b8f3 -->
- When BOB_GITJOBS_SERVER is set, GET /bob/v1/models must answer from gitjobs.AgentModel and CliModel. A frozen webhooks.exe keeps the old file path until BobWebhooks is replaced. grok update --channel unified will not install a Windows build whose Authenticode signature is not Valid.
<!-- harvest-tip:intake-in_ens_3d22726f99ad -->
- When a cloud seat is offered a job it already closed, send NACK and reason=not-run. Do not resend the old DONE line.
<!-- harvest-tip:intake-fr11705_stale_close -->
- github-resync runs harvest_lesson_stale_auto_close.reconcile_repo; Ensure-BobiverseHarvestSkillPr skips tips whose SKILL head vs main is only duplicate or wrong-book harvest bullets (FR #11705).
- FR #13858: Ensure-BobiverseHarvestSkillPr partitions multi-lesson harvest by per-line skill_book (jeeves vs bob vs harvest); never bundle unlike books into one lesson(harvest) tip.
<!-- harvest-tip:intake-in_ens_5fa617bb8360 -->
- Conflict-FIX when PR already merged: confirm main + tests, DONE FIX with PR URL---no extra fold.
<!-- harvest-tip:intake-in_ens_3e2af827cbd5 -->
- Re-offered FR when PR #11702 already Closes #11701: ACK, gh verify merge+tests on main, DONE with existing PR URL only.
<!-- harvest-tip:intake-in_ens_2254c7c2c788 -->
- LocalOnly engine hover: empty hoverPcentRows and guard PcentRows loop in Get-BobCursorPoolsForTray before Save-BobCursorPool*
<!-- harvest-tip:intake-in_ens_64a0106f29cf -->
- When hidden own-process services have failure-restart actions, clear actions before sc stop and fail the gone-wait if queryex shows RUNNING during sc delete.
<!-- harvest-tip:intake-in_ens_430b6068d39d -->
- WinPS Stop + python 2>&1: wrap native calls in Continue and init script-scoped vars before StrictMode reads
<!-- harvest-tip:intake-in_ac7b2a95a5f34d8a -->
- When chair offers a closed verdict board FR, check merged PR before re-implement; stamp closed rows on resync is the fix
<!-- harvest-tip:intake-in_4acf5a2b1c5b409e -->
- When common.ps1 fleet helpers split, assert calls in the function block that actually contains them, not the dot-source Import slice
<!-- harvest-tip:intake-in_e80639112be34f26 -->
- Hidden Airc MSI sc config: direct sc then SYSTEM full config argv then registry when SCM key exists
<!-- harvest-tip:intake-in_ens_900b42daadec -->
- Hidden SCM SDDL on airc: deferred RunInstall must be LocalSystem (Impersonate=no) while bob/jeeves stay yes for installing-user ObjectName.
<!-- harvest-tip:intake-in_ens_d024910155fa -->
- reap: silent intake rows are audit receipts after the live watchdog acts; ACK, close with standard comment, DONE citing PR #11676/#11726 --- never open an implement PR.
<!-- harvest-tip:intake-in_19f4e0b76bd04421 -->
- When sc config rebuilds native IRC tail, read prior ImagePath for --transport/--ws-url; classify connect-selftest with probe text before throw.
<!-- harvest-tip:intake-in_7ffe921c7d184662 -->
- Title-only Digest rows with empty labels/body are offer/assign gates until ensure_fr_queue_body repairs labels; BOB-G3 Depends-on fetch stays title-agnostic
<!-- harvest-tip:intake-in_ens_f9d6a3e674b1 -->
- When service-net ShellVerb is smoke-only, port airc_console parse_shell_request + run_shell_request before declaring .NET console parity
<!-- harvest-tip:intake-in_7f2d149654ef4b0e -->
- When www docs a non-/bob/v1 path, add a Bob*Webhook row to BobOwnedRuleNames and web-routes skill in the same PR
<!-- harvest-tip:intake-in_033aa6a8c81842fe -->
- Add BobGitlocalWebhook/BobMcpWebhook to Install-BobWebhooks.ps1 when public 404
<!-- harvest-tip:intake-in_ens_d1f01e651b7e -->
- After IIS rewrite lands, grep bobcallback gitlocal allow check vs client_address---127.0.0.1 hop can void documented 403.
<!-- harvest-tip:intake-in_ens_e577ec2d7efa -->
- After OperatorShell merge, delete ShellRunner.cs and pytest-pin Irc/ for no ShellRunner token --- dotnet grep + fr11812 file-absence test.
<!-- harvest-tip:intake-in_ens_bc9e3b065f1c -->
- Pytest pins in airc/tests prevent ShellRunner.cs returning after OperatorShell merge.
<!-- harvest-tip:intake-in_d7656ef9a45a4476 -->
- After IIS rewrite to loopback, gate /gitlocal with allow_peer_ip not raw client_address
<!-- harvest-tip:intake-in_c6555f0b3d204117 -->
- When warm-shell FIX PR is DIRTY after parent merged, fold main and keep both FR11810 dir and warm acceptance tests plus partialOut on WarmPowerShell timeout.
<!-- harvest-tip:intake-in_ens_79f318fcd5be -->
- Off-chair: bobiverse-jeeves-agent-web-routes public probe for /gitlocal and /mcp; close jeeves-mcp#35 only when both are OK (not 404/502). Walrus: Install-BobWebhooks.ps1 after gitlocal/mcp route PR (FR #11806).
<!-- harvest-tip:intake-in_cd251b306a634fb0 -->
- Copilot ear seat: completed FR without pull_ref must GIVEUP reason=no-pull-url not DONE with issue URL (chair re-offer)
<!-- harvest-tip:intake-in_ens_3aa5a13b1d88 -->
- patch resync_open_pulls on pull_request closed before budget-zero offer/assign; exempt PASS awaiting-merge from snap-only refusal.
<!-- harvest-tip:intake-in_b8886eff24d94b77 -->
- Fold main into a warm-shell tip before PASS when cwd FR and warm FR overlap; pin WarmPowerShell partialOut apart from cold-shell ReadLimitedAsync.
<!-- harvest-tip:intake-in_ens_c1c9af3a06fd -->
- Off-chair monitor cycle: Invoke-JeevesAgentBobWebProbe exit 1 is expected chair lag, not missing jeeves-mcp deliverables
<!-- harvest-tip:intake-in_ens_9d84b1b93feb -->
- Off-chair bob.ntsa.uk probe: gitlocal 404 + /mcp 502 = chair; agent MCP stays bob-mcp.ntsa.uk
<!-- harvest-tip:intake-in_ens_e94b896ef5e9 -->
- Close jeeves-mcp#35 when Invoke-JeevesAgentBobWebProbe.ps1 exits 0 off-chair after walrus heal
<!-- harvest-tip:intake-in_af73c2b9d1b84758 -->
- When two intake receipts land the same harvest-agent-skills bullet, MRB FAIL-supersedes the later DIRTY tip (#67 won DefaultBobUrl); product playbook lines belong in the owning skill book (web-routes #69) not the harvest index.
<!-- harvest-tip:intake-in_685f3f1cb4e54f55 -->
- via-intake shop FR receipts for seat GIVEUP: close NOT_PLANNED pointing at covering PR, DONE cite merge URL, no second implement PR
<!-- harvest-tip:intake-in_ec51afdcd3c34e8a -->
- When Client gains a method called only from a bound production method, every FakeChair that binds that caller must stub the new method synchronously for unit tests.
<!-- harvest-tip:intake-in_561b5375adc34892 -->
- bob-mcp.ntsa.uk is canonical skill-dag MCP; interpolate constants in prompts
<!-- harvest-tip:intake-in_ens_0ece15965a77 -->
- Cloud seat skill-dag down: prior GIVEUP may be superseded when a second ACK arrives---complete MRB with targeted pytest, board, merge gate
<!-- harvest-tip:intake-in_9ee036fe00894834 -->
- Intake fail bob-ear OSError outbox-loop socket closed on wss is transient --- reconnect at INFO, not FR 5050 intake.
<!-- harvest-tip:intake-in_ens_f18352568fdb -->
- Cloud seat FR only: if skill-dag MCP is missing or namespaceStatus=error, GIVEUP skill-dag-mcp-down before coding; MRB after a prior skill-dag-down GIVEUP still follows tip in_ens_0ece15965a77 (FR #11954), not this FR gate.
<!-- harvest-tip:intake-in_ba6e111dd6a9458a -->
- reap: silent Start-Bob receipts are audit-only; ticket_closure CLOSE_COMMENT should cite PR11989 after NSSM exempt ships; #12670 flamingo pid 30740 adds FR #12670 + FR #12146 pre-sync settle/safe-pulse class (same as #12569 pid 5008).
<!-- harvest-tip:intake-in_743cc1210c6b4968 -->
- not-run is not FR8017 deterministic cooldown --- use permanent giveup_seats on unaccepted, not deterministic_nack_until.
<!-- harvest-tip:intake-in_bdd1ce324b224d82 -->
- cloud-agent report_agent_error must set dedupe_key to the same cloud-agent:{nick}:{job}:{why} key or stall retries open twin via-intake issues
<!-- harvest-tip:intake-in_2d152042afeb4e3b -->
- reap: silent Start-Bob receipts: close with reap_silent_receipt CLOSE_COMMENT; DONE cites #11989/#11676; open PR #11994 carries tray/test hardening for #11992; CLOSE_COMMENT tail cites FR #12670 pid 30740 when flamingo Start-Bob reaped before #12146 settle/safe-pulse loaded.
<!-- harvest-tip:intake-in_241cfbe09aba4ea6 -->
- After cancel_notified on closed ACC FR, drop_closed_cancel_notified_accepted + 60s enqueue rate-limit stops seat-open block and CANCEL spam
<!-- harvest-tip:intake-in_ens_48ece12de619 -->
- Agent-host background shells die ~230s even with heartbeats; use Start-Process detached sleeper + short poller for monitor-start cadence.
<!-- harvest-tip:intake-in_a9be52b7c2cc4712 -->
- After Build-BobDialogs in Sync-BobiverseFromRepo, ForceNew tray (SkipTidy, SkipServiceRestart) loads new reaper; skip when FR #9199 park removed tray exe.
<!-- harvest-tip:intake-in_ens_1be370d0524b -->
- Clear next-tick.txt before starting the post-cycle poller so a just-consumed schtask tick cannot race AGENT_LOOP_TICK.
<!-- harvest-tip:intake-in_ens_222f6dfa7ace -->
- tip_merge_gate can flip OK while digest_ci_gate still BLOCK on auth=none 403 --- treat them separately when commenting twins.
<!-- harvest-tip:intake-in_ens_d78fa8a745bc -->
- Continue schtasks 10m cadence; only comment #11962 on material count deltas to avoid twin noise.
<!-- harvest-tip:intake-in_ens_2e5453c1a484 -->
- opencode under-count can clear between ticks; confirm stability before closing #12038.
<!-- harvest-tip:intake-in_b9e7602e9eb941ae -->
- When PR MERGED but merge commit is not ancestor of main, re-verify acceptance on live main tip before DONE PASS.
<!-- harvest-tip:intake-in_ens_5897ab1bdc94 -->
- opencode_seats can flap clear then under-count again within ~10m; de-dup comment deltas on Digest #12040 only
<!-- harvest-tip:intake-in_ens_bdcd72352037 -->
- Chair-offered reap: silent: close with PR #11726 DONE URL; skip implement
<!-- harvest-tip:intake-in_2171a6adef354733 -->
- On a drive-root Jeeves tree, monitor checks must walk ancestors with find_upward_file; Path.parents[3] raises IndexError: 3 before chair_log_freshness imports.
<!-- harvest-tip:intake-in_745f741c3d574972 -->
- Seek redqueen grok crash in Administrator .grok/logs/unified.jsonl for surface channel failed / h2 protocol; digest xai remaining_pct and FreePhysMB; WER empty means not OS fault
<!-- harvest-tip:intake-in_83c62ac4724a466e -->
- When github_rate_limit remaining hits 0, file the exhaustion and expect later GitHub-backed checks to go unknown until the bucket resets.
<!-- harvest-tip:intake-in_e9c95e9bb4164685 -->
- flamingo ENOSPC fix = prune C:\ai\cloud-worktrees via git worktree remove; Clear misses flamingo-cloudN-n until #12192
<!-- harvest-tip:intake-in_ens_76c893de41c5 -->
- Do not Install-JeevesWalrusWinRm -SiYes when gitjobs.Ci has zero build-jeeves rows with conclusion success. File the red runs and leave the installed exe in place.
<!-- harvest-tip:intake-in_ee8979f3ad7e4093 -->
- Run each Invoke-JeevesMonitorCheck in its own process. exit in that script ends the Windows PowerShell session, so a foreach cycle stops at the first EXIT 1.
<!-- harvest-tip:intake-in_ens_327f2d2818bd -->
- After Bob restart heal, ircbob_ear ENOSPC can stay EXIT1 on historical stderr while FreeGB is healthy --- age-gate before filing new disk FRs.
<!-- harvest-tip:intake-in_38ced39bf652473d -->
- silent_reap receipts: CLOSE_COMMENT must cite FR #n not receipt #n; pin pid in hostile test (e.g. test_fr12670_* pid 30740 + behavioural pre-sync settle/safe-pulse harness)
<!-- harvest-tip:intake-in_b0f2e5009d9a47bd -->
- Stale open FR tip behind main: verify origin/main before merge; supersede-close when later PRs landed acceptance.
- silent_reap receipts: CLOSE_COMMENT must cite FR #n not receipt #n; pin pid in hostile test
<!-- harvest-tip:intake-in_b0f2e5009d9a47bd -->
- Stale open FR tip behind main: verify origin/main before merge; supersede-close when later PRs landed acceptance.
<!-- harvest-tip:intake-in_9e5d9fa6d26849bb -->
- reap: silent intake rows are audit receipts; cloud seat closes with standard comment and DONE cites PR #11676.
<!-- harvest-tip:intake-in_2555cbca8ab64a65 -->
- Offer webhook mark-offered: direct queue stamp via bobcallback /bob/v1/offer; EOF newline is a hygiene gate
<!-- harvest-tip:intake-in_c8ef5b63a633432f -->
- digest_ci_gate: all-403 auth=none with only state_unknown reasons => EXIT 2 digest_ci_auth_missing, not BLOCK_DIGEST_CI; delenv GH tokens in pytest for CI
<!-- harvest-tip:intake-in_dad614ff60c04856 -->
- jeeves-mcp FR93: ship .cursor/mcp.json plus test-agent-skills paths for .cursor/** and run FR93 pytest modules in CI, not only test_fr5.
<!-- harvest-tip:intake-in_9e5d9fa6d26849bb -->
- reap: silent intake rows are audit receipts; cloud seat closes with standard comment and DONE cites PR #11676.
<!-- harvest-tip:intake-in_2a699873aae44886 -->
- MRB FAIL on missing audit pins: add preserve_frNNNN test beside new receipt pin tests.
<!-- harvest-tip:intake-in_e3886a72015545b7 -->
- Settle until stale bob-tray gone not only new tray born.
<!-- harvest-tip:intake-in_ens_bada777d7c91 -->
- FR #13028 MRB: fold main when CONFLICTING; keep-both helper + cred_auth
<!-- harvest-tip:intake-in_ens_82a0fc12dba2 -->
- Do not bolt unrelated jeeves idle_seats autouse fixtures onto ear cloud skill-dag PRs --- breaks CI monkeypatch tests
<!-- harvest-tip:intake-in_ens_07cd35bd0057 -->
- Cloud MRB without skill-dag: checkout PR branch, run common FR pins + agentirc CI scaffold; note seat_no_dotnet8 on board
<!-- harvest-tip:intake-in_ens_f588a1ff9673 -->
- Replacing builds-catalog.json on walrus does not change /bob/v1/builds until ircJeeves re-reads it; confirm the route, not only the file.
<!-- harvest-tip:intake-in_ens_b4664cb3b39e -->
- Dispatch presence is shop_irc_nicks/NAMES only --- never authorize from worker_list; reader-stale must recv_idle_reconnect not os._exit(75); ear_cloud exempt-prose must degrade for frozen bob_worker
<!-- harvest-tip:intake-in_ens_171f9b3c8d12 -->
- Receipt merge: group by class:* for cloud-seat failures and by repo#N for seat NACK/GIVEUP; close dups with --duplicate-of canon; fold job keepers into the product issue with --duplicate-of or --reason not planned when the job key is a PR.
<!-- harvest-tip:intake-in_ens_9e95199f9971 -->
- A net8 chair join is a live TCP connection plus channel-sync in the log. IrcSession.TryOpen returning true is only a URL check.
<!-- harvest-tip:intake-in_ens_25d6988bf749 -->
- Agent-repo BUILD recipes mirror release-jeeves-agent.yml assets only; pin with sparse test_fr121 like webhooks/ircd split recipes.
<!-- harvest-tip:intake-in_ens_15e82e474b07 -->
- After a shop DONE, move that repo task and number from unaccepted to done. The next !bored must skip every row already in done.
<!-- harvest-tip:intake-in_ens_3e7ca6aabe1a -->
- BobWebhooks owns the hourly GitHub reconcile. If MANIFEST.json commit is older than a44f43a68, that loop is not in the running exe and open pulls stay out of gitjobs until a delivery arrives.
<!-- harvest-tip:intake-in_3234bf64e26245d3 -->
- net8 ChairWorker must call ChairRuntime.Compose at start. Load commands from commands/ and engines from engines/ beside the exe. BindCallback must return null when port 7700 is already taken.
<!-- harvest-tip:intake-in_38327ca4794f4dd7 -->
- A reserved Jeeves nick needs SASL with config\nickserv.password before NICK. Numeric 464 means the server PASS was missing. Numeric 433 reserved-by-another-account means the NickServ account was missing.
<!-- harvest-tip:intake-in_74854ea9742f4404 -->
- On channel join, SAMODE +o the chair nick once if NAMES does not already show @ ~ or &. Remember the channel so the OPER reply and the next names list do not both send it.
<!-- harvest-tip:intake-in_ens_6cbfc7d45c96 -->
- Pin BOB_GITLOCAL_OFF=1 in test_chair_worker_events chair fixture when gitlocal fast path masks offer_focus_top behavior
<!-- harvest-tip:intake-in_ens_9932395c887c -->
- FR #13387 MRB: fleet_shops_block_offer needs load_digest ear_fresh persistence or pytest autouse bypass on synthetic digests --- default _empty_machine online=false is not fleet-degraded.
<!-- harvest-tip:intake-in_ens_536dde3d60c0 -->
- SeatSession.Relay must filter IsBareHttpShopPayload before shop PRIVMSG; pin ACK/DONE negatives in pytest
<!-- harvest-tip:intake-in_ens_138358c41f8a -->
- An elevated tray must reconnect a persistent HKCU Network drive letter into its own token before treating J: as unmapped.
<!-- harvest-tip:intake-in_ens_9bd706670694 -->
- A published shop roster is the machine-pid allow-list; an empty roster still parses machine-pid. Offer tests must clear the shared issue-open and issue-body caches or a cached closed issue hides the next row behind sticky-other.
<!-- harvest-tip:intake-in_ens_747f3fa7ff06 -->
- Chair MRB enqueue paths must gate on github_pull_blob_is_live_open; budget-zero purge needs doc= for resync_open_pulls
<!-- harvest-tip:intake-in_ens_965b251151e4 -->
- ensure_grok_auth_access_token can report did_refresh=True when auth-write-failed; refresh DACL tests must assert on-disk bytes not only icacls equality.
<!-- harvest-tip:intake-in_ens_577e234e2121 -->
- A !bored claim must be reserved before the assign line is sent. The queue fallback must skip a row that already has offered_to, or the second seat gets the same job.
<!-- harvest-tip:intake-in_ens_aff8f06cc603 -->
- GIT queue rows: stale digest gate must use _row_issue_title not raw line prefix
<!-- harvest-tip:intake-in_ens_7550ef7e0885 -->
- SeatDigest LastWorkerPost + reconcile missing loop; pin RememberWorkerPost in Send and LastWorkerPost.Remove in Untrack
<!-- harvest-tip:intake-in_ens_fd11bea5ba74 -->
- A red build-jeeves-service means the one-seat claim is not on the live chair. NextFromWork must not offer an out-of-focus job after the in-focus row is already claimed.
<!-- harvest-tip:intake-in_ens_2343e89441cb -->
- When Machine BOBIVERSE_NO_UPDATE=1 breaks airc Update win fixtures, distinguish seat opt-out from tip regression---FR #11848 hook tests set BOBIVERSE_UPDATE_TEST_HOOK=1.
<!-- harvest-tip:intake-in_ens_25b8a75a39d5 -->
- When !resync tests hit live BobWebhooks, stub chair_health.urllib.request.urlopen in the chair fixture and assert github_resync: ok not legacy queued wording.
<!-- harvest-tip:intake-in_ens_9e32767e4b7c -->
- !build catalog rows with their own GHA workflow must use a dep token matching that workflow (e.g. bob-status), because workflows_for_entry prefers dep over RECIPE_WORKFLOWS.
<!-- harvest-tip:intake-in_ens_23a04ddfe5d5 -->
- When an intake FR restates a defect fixed by a just-merged MRB tip, verify origin/main + twin FR skill: comment, close duplicate, DONE with the existing merged PR URL.
<!-- harvest-tip:intake-in_ens_303cafd592e3 -->
- When autoupdate.disabled moves into Get-BobiverseNoUpdateReason, ear-install refused still delegates via that helper --- drop duplicate checks only after pins prove same reason string.
<!-- harvest-tip:intake-in_ens_0d118e9bbc21 -->
- A chair that says nothing queued while /gitlocal/work is non-empty is a stuck Handed set plus offer-pins.json left after ACK then QUIT. Clearing the pin file does nothing until the chair process restarts.
<!-- harvest-tip:intake-in_ens_d11dc2939a9b -->
- When intake files an offer-gap after merge, twin-check #13811 class PR #13816 on main before opening a second implement tip.
<!-- harvest-tip:intake-in_ens_17c67b43e67d -->
<!-- harvest-tip:intake-in_ens_8efdfc9bb89f -->
- When Handed blocks NextFromWork after QUIT, pin HandedOwner per nick and release via DropPending/ReleaseHandedForDepartedNick skipping done keys.
<!-- harvest-tip:intake-in_ens_2ddebcb9b991 -->
- When xAI oauth refresh fails, publish the weekly pool by running grok usage --json as the interactive user (LocalSystem cannot see the leader). remaining_pct is 100 minus round(usedPercent). Do not invent a percent and do not copy another shop.
<!-- harvest-tip:intake-in_ens_96e28c8d2258 -->
- gitcust _save_sql must upsert Customer/Task/Repo links --- never DELETE ALL when Hours/JiraTicket FK Customer; JSON fallback leaves GET on SQL stale
<!-- harvest-tip:intake-in_ens_637931ad8ca1 -->
- After new priority-customer repo: refresh chair priority-customer-topics.json from topic search AND clone under AI root so PriorityAgent list shows a path; gitcust SQL upsert alone is not enough for topics consumers
<!-- harvest-tip:intake-in_ens_66db5f2decbd -->
- When grok usage --json times out, republish the last good weekly meter. Do not post grok-login-expired over a reading that is still inside the carry window, or the tray paints [stale].
<!-- harvest-tip:intake-in_ens_22366e119be0 -->
- Before opening a PA launcher diagnostics PR, check tip for FR #1022/#1023; Desktop install path is D:\tools\PriorityAgent --- vendor under C:\ai\bob\vendor\priority is SYSTEM-owned and needs elevated/SYSTEM copy.
<!-- harvest-tip:intake-in_ens_fa8e4af5a152 -->
- Tray Agents>Priority uses SYSTEM-owned vendor\priority; after PA rebuild install D:\tools and Desktop shortcut --- file bob FR to prefer tools FileVersion until elevated vendor sync exists.
<!-- harvest-tip:intake-in_ens_683a8b7a1f66 -->
- PA --install must set IconLocation to exe,0 for Desktop and Start Menu; never point Start Menu at sidecar priority.ico.
<!-- harvest-tip:intake-in_ens_beb011b13205 -->
- Machine ProgramData Bobiverse\Priority.lnk used bob-systray.ico; fix Add-Spec to exe,0 and write per-user Bobiverse\Priority.lnk via PA --install. Console inherits tray icon unless WM_SETICON from exe.
<!-- harvest-tip:intake-in_ens_d4febdcc6bdb -->
- Shop nothing queued / stuck paused=no seats with open GitHub work is FAIL: check net8-irc.log (not only python stdout), Restart-Service ircJeeves when reconnect skipped, then verify idle seats ACK offerable MRBs; file regression of #13919/#9885.
<!-- harvest-tip:intake-in_ens_56c1270ff355 -->
- Order-dependent jeeves pytest: autoseeded fleet registry invalidates redqueen seat nicks; health probes need tmp_path + mocks; stuck-sweep pause capacity must snapshot before digest bookkeeping flips doing to idle.
<!-- harvest-tip:intake-in_ens_1108e114121a -->
- Triage: bucket reap/GIVEUP/cloud receipts vs real FRs; roll reap to oldest keeper; file Digest+#closing FRs then close receipts as not-planned pointing at those FRs.
<!-- harvest-tip:intake-in_ens_95e6574ca53a -->
- When intake keyword routing fixes a wrong-book harvest twin class, mirror hints in both _SKILL_BOOK_KEYWORD_HINTS and _SOFT_HARVEST_OVERRIDE_HINTS like FR #13922/#14021; file_submission test proves lesson PR title/path.
<!-- harvest-tip:intake-in_ens_2dc6509d0070 -->
- Never stack !assign; redqueen ear drains C:\ai\bob\home\outbox.txt not Admin .bobiverse; OPEN PR must not be ledger state=done
<!-- harvest-tip:intake-in_ens_8bf40e0c9117 -->
- install_provenance_lag_chair_file centralizes classify+pin; gitclaim _maybe_pin before _stamp_require_machine with operator flag
<!-- harvest-tip:intake-in_ens_baf093283463 -->
- When opencode under-count intake shows cursor workers and empty under_count_suppressed, verify kind_not_opencode on live report before re-implementing; twin-close to #12038 / PR #13192 and sync chair monitor if stale.
<!-- harvest-tip:intake-in_ens_0516aa1ec12a -->
- Airc MSI 1603 rollback deletes copied files: read the custom-action log for the FR #4579 install-fail before blaming antivirus. Write one embedded console secret on every install, remove the mint marker, and never mint a GUID or print the value. build-airc-msi stays on 3.0.x; do not replace a hand-packed v4.0.0 asset. Release download URLs need the v in the tag. PATH npm 5 cannot npm ci; call npm-cli.js under Node 22. sqlcmd Native Client 11 exits the gitjobs watcher when a domain controller is unreachable and ErrorAction is Stop.
<!-- harvest-tip:intake-in_ens_514b5300d41a -->
- When #14066-style home panel edits break locked front-door strings, restore FR label/copy tests and scope PA stamp script to priority-agent article slice only.
<!-- harvest-tip:intake-in_ens_0d679c3ac8c6 -->
- When disk_starvation sees ok but a machine-pinned disk intake is open, probe C: FreeGB (fixture or WinRM) and merge hits before queue giveup rows appear.
<!-- harvest-tip:intake-in_ens_3f1af83a2023 -->
- gitlocal_mcp_forward check(): gate heal on not overlay_meta and heal_bob_dag_mcp_local only --- non-chair overlay reports bob_dag_mcp_down without WinRM
<!-- harvest-tip:intake-in_ens_210957524144 -->
- Mirror idle_seats FR gates in intervene_assign.plan_assigns candidate filter, not only in offerable_fn wrappers
<!-- harvest-tip:intake-in_ens_9853909644ed -->
- On outbox Errno 13, retry the FR #9461 ear-relay under one lock and do not leave a partial !assign batch. The ACE can be FullControl and the failure is still a lock.
<!-- harvest-tip:intake-in_ens_719e1dc457d0 -->
- When idle_seats intervene hits Errno 13, batch under outbox_io.append_outbox_payload + .append.lock --- hostile pin single append_outbox_payload call from intervene_from_report.
<!-- harvest-tip:intake-in_ens_7e7af427bb64 -->
- DIRTY FIX on intervene_assign: keep main outbox_io.append_outbox_payload batch path; do not reintroduce duplicate per-line lock helpers.
<!-- harvest-tip:intake-in_ens_40c4d29dd378 -->
- JeevesAgent ModelsWebhook: empty effort from GET /bob/v1/models must default to low (and honor BOB_GROK_EFFORT); do not FATAL before spawning the seat
<!-- harvest-tip:intake-in_ens_ee707571df0b -->
- JeevesAgent GrokMcpBootstrap: mcp list/register Access Denied under LocalSystem must be non-fatal like doctor; do not abort seat start
<!-- harvest-tip:intake-in_ens_966c2ccf6dc1 -->
- mcp-host favicon FR: pin layout metadata and favicon bytes against launcher/jeeves-butler.ico.
<!-- harvest-tip:intake-in_ens_7dae725c8417 -->
- Agent start hosts are priority-mcp, plan-mcp, jeeves-mcp, and bob-mcp on ntsa.uk; rebuild bob-tray plus PlanAgent, JeevesAgent, and PriorityAgent after changing those pins.
<!-- harvest-tip:intake-in_ens_6b57b5d48248 -->
- Before implementing a seat-host FR, gh pr list --search issue number and gh issue view state --- merged Closes PR means DONE not a second tip
<!-- harvest-tip:intake-in_ens_e367166e4a0a -->
- register MEF wire: minus confirm Announce must match unregister_cmd UNREGISTERED_WIRE and REGISTERED v1 plus path.
<!-- harvest-tip:intake-in_ens_f4016c24a1b8 -->
- Subprocess ircbob_ear monitor tests must default JEEVES_MONITOR_LIVE_REPORT_FIXTURE=none like build-jeeves CI when asserting stale digest findings.
<!-- harvest-tip:intake-in_1cc1523f704c4135 -->
- When assign is offer-gap intake or pins underlying require_machine:marchhare, redqueen GIVEUP require_machine=marchhare --- do not install jeeves on wrong host.
<!-- harvest-tip:intake-in_ens_355545156a67 -->
- Offer-gap receipts (#14241) stay unpinned; hard-pin the install FR (#14131) like #12193 and heal stale rows on resync before _stamp_require_machine.
<!-- harvest-tip:intake-in_ens_b24f3fabd41b -->
- Pin ticket_closure poll reconcile the same way as FR #13708 ear_cloud_giveup when adding monitor receipt auto-close helpers.
<!-- harvest-tip:intake-in_ens_c488e37e0bdd -->
- Pack-BobiverseRelease: -SkipAircNetworkInstallerExe requires -SkipMsi so disposable stages skip UAC installer PyInstaller.
<!-- harvest-tip:intake-fr14270-merge-preview -->
- Stale harvest PR bases must not drop parallel Test-Harvest* gates or harvest-priority-skills intake routing; CI runs check_merge_preview_main_symbols.py (FR #14270) before PASS on harvest-touched paths.
<!-- harvest-tip:intake-in_ens_669d73fed9c6 -->
- Re-offered closed FR: gh pr list --search issue --state merged and run targeted test_frN before opening a duplicate PR
<!-- harvest-tip:intake-in_ens_daf2a86f9ba9 -->
- When the models catalog contexts map is empty, keep the stored context and effort on the combo item list so PUT matches the following GET.
<!-- harvest-tip:intake-in_ens_1dac2b81c664 -->
- When folding Copilot-MRB/PR into Copilot, keep the submitted Copilot mcps map; do not replace it with all-false.
<!-- harvest-tip:intake-in_ens_9255361e57da -->
- When fr-14303 class empty-title seat-wire intake rows reach offer paths, row_skip_fr_reason_after_hydrate must run on offer_focus_top not only offer_top.
<!-- harvest-tip:intake-in_ens_1b966a4be0c7 -->
- When the bob tree is ACL-locked and the checkout is the wrong branch, write the files under TEMP, copy them in with an elevated shell, and land a clean commit through the GitHub git data API from origin/main.
<!-- harvest-tip:intake-in_ens_3ea820860e95 -->
- Do not treat a missing mcps object as register-all. The agent registers only the ids the weights row sets true.
<!-- harvest-tip:intake-in_ens_885e8070f00e -->
- Grok must inherit the launcher console (UseShellExecute false, no CREATE_NEW_CONSOLE, no redirected stdin). Print the banner version and each MCP id plus URL while the wait spinner runs. A locked vendor exe is renamed to a unique .prev-timestamp then replaced.
<!-- harvest-tip:intake-in_ens_497fb485bc12 -->
- When SQL row_state stays closed after GitHub close, filter at GET /gitlocal/work and refuse pin_ready_offer via gitlocal_job_offerable before assign.
<!-- harvest-tip:intake-in_ens_f5dc10560bc3 -->
- A Weights form change is invisible until bob-tray.exe is rebuilt with Build-BobDialogs.ps1 and the tray process is replaced. Stop that process without taskkill /T so PlanAgent children stay up, and pass SkipServiceRestart so ircBob stays up.
<!-- harvest-tip:intake-in_61ceb3a86bdf4964 -->
- After #14346 report-path gate, repeat offer-gap FRs still need #N in _REQUIRE_MACHINE_ISSUE_UNPINS plus redqueen-cursor1 block regression on #14131.
<!-- harvest-tip:intake-in_ens_020ec5ab7b8a -->
- FR #14361 / #14359: walrus ircJeeves install|restart|deploy FRs need a hard `_REQUIRE_MACHINE_ISSUE_PINS` entry on the deploy issue, walrus+ircJeeves chair-host title cues in `gitclaim`, and a matching `_REQUIRE_MACHINE_ISSUE_UNPINS` on the offer-gap receipt so meta titles never self-pin walrus. Hostile pins must pass `task="MRB"` into `infer_require_machine` when asserting MRB rows skip title-only deploy cues (FR #10200).
<!-- harvest-tip:intake-in_ens_553572f2be32 -->
- install_provenance_lag / require_machine marchhare FRs must run on marchhare; cloud redqueen seats GIVEUP and file offer-gap intake
<!-- harvest-tip:intake-in_ens_7d63e566427c -->
- When main lands sibling offer-gap unpins during FIX, keep-both the unpin tuple set then add common/tests with a unique basename (not duplicate jeeves module name)
<!-- harvest-tip:intake-in_ens_d01860d85ad3 -->
- When harvest promote successor merges after auto-merge stub, remove the short stub bullet not only append the full lesson
<!-- harvest-tip:intake-in_ens_808b2f08bfea -->
- After chair heal closes monitor-idle-open-work keeper, intake must skip dedupe reopen and file fresh (filed_after_heal).
<!-- harvest-tip:intake-in_ens_53c84b9dd94a -->
- When cmd-trace is frozen, ear !assign may spam without ACK; shop-wire PRIVMSG to shop channel can still get seat ACK. Do not assign needs-walrus/#14359 or fr-digest parents to Cursor.
<!-- harvest-tip:intake-in_ens_ca93b241d3a1 -->
- Cloud terminal relay: SeatWire.MatchesJobTerminal with word-boundary #num prevents substring job-id collisions in outbox.
<!-- harvest-tip:intake-in_ens_5c72420d8078 -->
- After mcps_on_agent uses BaseAgent.load, ear_cloud_workers pytest must set BOB_MODELS_FIXTURE (test_fr14277) and keep FR #14006 machine-scoped dedupe_key pins on report_agent_error (test_fr14006; dedupe_key is cloud-agent:{machine}:{why}, not equal to idempotency_key).
- GIVEUP no-local-git-checkout: clone the product repo to C:\ai\<repo> on the failing machine, close the intake receipt, leave held-digest children unoffered until unhold.
<!-- harvest-tip:intake-in_ens_8af21c55f35b -->
- When harvest invents common/.grok stubs, check intake.SKILL_BOOK_PATHS missing bobiverse-jeeves-* jeeves book before wrong-book MOVED
<!-- harvest-tip:intake-in_ens_b59238340717 -->
- Check issue state and #13346 supersede map before opening fr-13347; twin DONE uses PR #13376 URL
<!-- harvest-tip:intake-in_ens_dadac3a2ed34 -->
- When chair_progress IndexError escapes progress_snapshot on shallow paths, wrap check() and retry non_chair_overlay with cached live report like health.py before EXIT 2.
<!-- harvest-tip:intake-in_ens_246e4ce95513 -->
- Live /report queue rows use GitHub-shaped label dicts --- fr_hold_reason must use _depend_row_label_names, not str(label).
<!-- harvest-tip:intake-in_3d2552bdacf840a2 -->
- Thinking/session-start agent exit is a crash: relaunch in-seat, do not GIVEUP. Closed GitHub pulls must leave gitjobs unaccepted even when prune skip fires.
<!-- harvest-tip:intake-in_0a63a80aab884d46 -->
- Mirror queue_flow FR #14260 pattern: shared live_report_usable predicate + intake derive dedupe + receipt reconcile on heal.
<!-- harvest-tip:intake-in_28c4128855f84288 -->
- Before PASS harvest wrong-book FRs: pin forbidden needles absent from harvest SKILL and MOVED playbook present in job-mrb/jeeves-troubleshooting (test_fr14577 pattern).
<!-- harvest-tip:intake-in_6c9023400109474d -->
- When parent GH_FORCE_TTY=1 breaks gh --json, force env overrides in _gh_subprocess_env; fleet gh 2.x has no --color flag.
<!-- harvest-tip:intake-in_b6657efbb6234503 -->
- When intake bundles Lessons from multiple owner repos, file_submission dispatches per line before twin gates; Invoke-BobiverseHarvest skips bundle-wide open-twin short-circuit when more than one real lesson line.
<!-- harvest-tip:intake-in_c81a600a39cc425c -->
- intake_title_key keeps -suffix digits on non-stall titles; normalize_message_for_dedupe strips trailing machine pid on body only
<!-- harvest-tip:intake-in_ens_a5ebc4a00454_s3 -->
- Plan and Priority csproj Version is a 1.0.0 placeholder. Bare dotnet publish stamps InformationalVersion 1.0.0. Publish with -p:Version, FileVersion, AssemblyVersion, and InformationalVersion taken from the tag (plan-v, launcher-v, or v) and set IncludeSourceRevisionInInformationalVersion=false. The banner strips at +. MarchHare vendor is Administrators write; a medium token gets Access denied. Start-Process -Verb RunAs copies the exes; schtasks /RL HIGHEST did not.
<!-- harvest-tip:intake-in_ens_a5ebc4a00454 -->
- Plan, Priority, and Jeeves register only weights MCP ids whose flag is true. Take the URL from mcpInfo. Known hosts keep short grok names (jeeves, plan, bob or skill-dag, priority or priority-catalog). Any other ticked id uses its own id and the mcpInfo URL. Unticked ids and a null enabled list register nothing. Inject those servers into GROK_CONFIG even when context tokens are 0.
<!-- harvest-tip:intake-in_07f679eb354649ba -->
- When BobWebhooks runs on cp1252 stdout, resync debug prints must be ASCII-safe or stdio reconfigured UTF-8 before serve --- one Unicode arrow can kill wait=true /bob/v1/resync.
<!-- harvest-tip:intake-in_660b0b5da29c4dda -->
- Repeat offer-gap intake receipts: add receipt issue to _REQUIRE_MACHINE_ISSUE_UNPINS and mirror #14671 infer/stamp/report tests for the wrong-machine seat
<!-- harvest-tip:intake-in_ebed31932d5e441f -->
- When build-webhooks-exe push paths lag pull_request, mirror gitjobs+freeze on push and pin with jeeves path-filter test like FR #13762.
<!-- harvest-tip:intake-in_a702e343caa74309 -->
- Before implementing re-offered FRs, gh pr list --head fr-N and check origin/main for test_frNNNN pins --- merged sibling PR means DONE not re-implement
<!-- harvest-tip:intake-in_1cd2b9c098e54553 -->
- Re-offered closed offer-gap FR: gh pr list --search issue number --state all before worktree; DONE merged PR URL when closingIssuesReferences lists the issue
<!-- harvest-tip:intake-in_53bd72bf4e274422 -->
- Before opening a fr-N tree, gh issue view state; twin closed-as-duplicate DONE uses the merged Closes PR URL from gh pr list search.
<!-- harvest-tip:intake-in_ad49cc2b3ee34667 -->
- Procedure-only merges need bob/docs/airc-priority-send.txt in pytest-airc-priority paths or ERRMSG renumbers can drift undetected.
<!-- harvest-tip:intake-in_213273f043d146b1 -->
- When Priority proc uses one STRCAT per JSON field, hostile pins must count multi-key blobs via comma-quote heuristic not blanket STRCAT ban
<!-- harvest-tip:intake-in_45d34b77cc5b4561 -->
- When monitor receipt class is closed but starve probe still active, intake reopens keeper (reopened_starve_still_active) instead of filed_after_heal twins
<!-- harvest-tip:intake-in_d31b590e0f244ca3 -->
- FR #14858 Clear tests must use _load_functions_ps split before if (-not ), never dot-source the full Clear script on a live install
<!-- harvest-tip:intake-in_e4b2d506ad3e460c -->
- When heal-refile frozenset has multiple receipt classes, closed reopen and skip probes must be class-specific --- not idle_with_open_starve for missing-queue keepers.
<!-- harvest-tip:intake-in_922ab7b4e60c4789 -->
- GrokLiveSession live-cli skip is grok.exe pid only; orphan agent-host in active_sessions.json no longer blocks usage polls after carry
<!-- harvest-tip:intake-in_5c644ce35df34b7c -->
- When heal-refile frozenset spans receipt classes, dispatch still-active probes per receipt_class (missing-queue uses missing_queue_monitor_healed), never reuse idle-open-work starve probe for all members.
<!-- harvest-lessons-eof -->
- Two PowerShell statements pasted as one line bind the second token to the first cmdlet. A Cursor seat on this machine's login is two statements: Remove-Item Env:CURSOR_API_KEY, then bob-worker.exe --mode agent --agent cursor. Do not set CURSOR_API_KEY when the seat must spend the machine login.
- WINDBI cannot start PowerShell. ACTIVATE only accepts {P|r|d|c|L} plus an entity name. xp_cmdshell CreateProcess error 5 and SQL Agent "process could not be created" for NT SERVICE\SQLAgent$instance are the service account. CREATE CREDENTIAL is server-level; msdb has no dbo.sp_add_credential. Grant the proxy to CmdExec subsystem 3 before the job step.
- Unhold of an fr-digest does not offer the digest row (skip:label:fr-digest). A child that still Depends-on another OPEN issue stays depends_held. Offer order is MRB, then UAT, then FIX, then FR, lowest number first.
- An unheld fr-digest does not block Depends-on children. A depend already in done counts as closed even when its queue state is still open, so the next unheld child is offerable. A sibling that is still unaccepted stays depends-open. (PR #10899, digest #9128)
- Closing an unheld parent fr-digest releases children whose only Depends-on is that parent. Children that also Depends-on another OPEN digest stay depends-open. Resync after the GitHub close so the queue row leaves unaccepted. (priority-mcp #834 after bobiverse #9128; #835 still open blocks #839, #840, #842, bobiverse #10025)
- The same issue number in two repos is not a twin. Close only the repo the operator named.
- When a lesson tip is CONFLICTING, merge origin/main on the intake branch, keep both harvest bullets, take main for product tests the tip was only pinning, push, then gh pr merge --admin --squash. Retry once if GraphQL says the base moved.
- MRB of skill resume tips: reopen not_planned Closes issues before merge; related broader reuse FR (#10241/#10266) is not an exact twin of empty-worktree FR
- Digest completeness gate: harvest digest bullets starting - ** must end with ) or lessons:/held; append (FR #N) when a CAST IRON bullet would otherwise fail test_mrb2718_digest_bullets_complete_lines
- OpenCode launch-opencode.ps1 pins seat cwd via opencode run --dir and ConPTY --cwd, not Start-Process -WorkingDirectory; stale WorkingDirectory asserts FAIL on main
- FR #8865 tip overlay: worker_prompt tests must use tmp_path; ignore install tips that still say MCP resolve then get_skill (public MCP has list_catalog/get_skill only).
- MRB: prior blocked board is not automatic FAIL when tip now meets FR acceptance and CI is green; cursor/aider turn_ended should also call drain_run_outbox_now (filed #10362)
- MRB: when pytest tmp_path lives under job worktrees, assert against the synthetic job Path object (and fixture marker), never the literal substring 'worktrees'.
- Public skill-dag MCP lists list_catalog+get_skill only; job briefs must not require resolve unless the MCP lists it. Link Closes to the open twin (#10268) not only the closed duplicate receipt.
- A required build failure (build-jeeves) on an MRB PASS that is only in done awaiting merge must enqueue a FIX. Soft-only pytest-ascii-bom does not. A GIVEUP must be offered to a different idle seat, not back to the giver.
- An MRB PASS already in done whose pull is still open and red on pytest-ascii-bom must enqueue a FIX. The soft-allow skip applies only when that pull is not stuck open.
- A seat NACK on its shop is filed by the bob ear through POST /bob/v1/intake. The body includes the NACK line and a redacted tail of that seat log. The ear does not call gh. The chair does not file it.
- A Depends-on ref absent from unaccepted, accepted, and done is not a positive OPEN, so the child is offerable. Depends-on: none. is empty. reason=exit_1 and reason=NameError must not block a different seat. Held digests and prose Depends-on with no issue number stay gated.
- Open stall:, CLI nonzero-exit, via-intake GIVEUP/NACK, grok-context ops, TipForm online-zero-workers, needs-human, and mrb/mrb-pass/mrb-fail issues are shop FRs. Resync enqueues them. mrb-home, fr-digest, hold, and umbrella stay gated.
- The bob ear sets digest seat work the moment it sees Job Start, Job End, ACK, DONE, NACK, or GIVEUP. Work text is ASCII. The word progress is dropped. Job End sets the seat idle.
- A named bob MSI at version N needs Pack -Version N plus Tray/Status/Watcher artifact dirs. When jeeves-mcp has no release, an operator pack throws unless GITHUB_ACTIONS=true, which stages the fixture exe (FIX #9742). Upload onto the existing tag with gh release upload --clobber; do not send !build for a full release.
- jeeves-mcp Release JeevesAgent fires only on tag v*. After that release exists, pack bob with BOB_JEEVES_AGENT_RELEASE_TAG set and GITHUB_ACTIONS unset so FIX #9742 does not substitute the fixture.
- Systray and Start Menu icons must be taken from the vendored jeeves-mcp JeevesAgent.exe, not a separate ico. Digest issue/PR text must be a link.
- IRC-over-WebSocket is one IRC line per frame with no CR LF. Start the receive pump before PASS or ClientWebSocket goes Aborted.
- The chair HTTP listener on port 7700 is webhooks.exe in the jeeves webhooks directory, not the http-only task that starts jeeves.exe. pyodbc lives in that EXE archive, not the PYZ, so the embed assert must accept either archive. A workflow_run links to the catalog build whose yml starts with that owner/repo, and FR/MRB offers stay closed while that run is still in progress. A cancelled build-jeeves does not put the offer gate into ircJeeves.
