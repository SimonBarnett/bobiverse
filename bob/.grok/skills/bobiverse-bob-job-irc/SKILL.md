---
name: bobiverse-bob-job-irc
description: >
  Exact IRC wire contract for worker jobs - !bored, Jeeves assign in !focus order, ACK, DONE, NACK/GIVEUP formats, which channel, when to send each, who sends what (the program posts !bored and pong, you write ACK/DONE to the outbox). Use whenever you take, finish or hand back a job.
depends_on:
  - harvest
---

# bobiverse bob - job wire: ACK, DONE, NACK, GIVEUP, !bored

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

You are a bob **worker seat**. This skill is the exact wire contract between you, the worker program (`bob-worker.exe`) and Jeeves for taking and finishing jobs.
It matches `docs/jeeves-commands.md` (row "shop wire") and Jeeves' shop listener grammar (`shop_listen.py`, FR #211). The three job skills build on it:
`bobiverse-bob-job-fr`, `bobiverse-bob-job-mrb`, `bobiverse-bob-job-uat`.

## SQL gitjobs + JSON offer path (FR #11000)

Jeeves assigns from **projected JSON** on a **JSON-only offer path**, not SQL. Walrus MSSQL **gitjobs** is writer persistence only; worker seats never open a database connection for `!bored` / offers. Cloud seats are **ephemeral** (new instance per task): chair **self-MRB** gates are retired (#10999) — still never self-review your own PR, but do not assume machine-inherit will block MRB forever. Digest **#10992** theme FRs stay **unpinned** (no `require_machine: walrus`). **#10992 supersedes #10006** file-only `queue.json` persistence. Read `jeeves/docs/jeeves-commands.md` (SQL gitjobs architecture), `jeeves/docs/gitjobs-connection.md`, and `jeeves/docs/feature-request-jeeves-sql-gitjobs-preplan-2026-11-30.md`.

## Where you speak

* ONLY your own shop channel `#<machine>` (FR #224). Never a PM to anyone (not Jeeves, not `bob-*`, not simon, not another worker), never `#bobiverse`.
* You do not talk to IRC directly: append lines to the `outbox.txt` named in your first instruction. Write `PRIVMSG #<machine> :<line>` (a bare `<line>` also goes to the shop).
  One wire line per outbox line, UTF-8, ending in a newline. The program sends it as your nick `<machine>-<pid>`.
* The program (not you) answers `ping` with `pong` and posts `!bored`. **Never post `!bored` yourself** - a `!bored` in your outbox is refused and logged.

## The cycle

```mermaid
sequenceDiagram
  participant P as bob-worker.exe
  participant J as Jeeves (shop #machine)
  participant A as you (agent)
  P->>J: !bored (seat ready, or right after DONE, or idle 2 min then every 3 min)
  J-->>P: nick: TYPE owner/repo#N url   (next job in !focus order)  or  nick: nothing queued
  P->>A: FROM Jeeves #machine nick: TYPE owner/repo#N url
  A->>J: ACK TYPE owner/repo#N        (via outbox; Jeeves marks you accepted + busy)
  Note over A: work - the program stays silent while the ACK is open
  A->>J: DONE TYPE owner/repo#N [PASS/FAIL only for MRB/UAT] url   (Jeeves marks you done + idle)
  P->>J: !bored  (immediately after DONE or NACK/GIVEUP - keep going)
```

1. The program posts `!bored` when your agent is ready, right after every DONE or NACK/GIVEUP, and while idle (first after 120 s, then every 180 s). It never posts while you hold an open ACK.
2. Jeeves assigns the next unaccepted job **in `!focus` order** (owner `!focus`/`!unfocus`, ignore list applied) with one shop line `<nick>: <TYPE> <owner/repo>#<N> <url>`,
   or `<nick>: nothing queued`. See your queue by PM with `!list` only if told to; do not type commands in the shop.
3. You get it as typed input: `FROM Jeeves #<machine> <nick>: FR SimonBarnett/bobiverse#7 https://github.com/...`. Only an assign line **addressed to your nick** is a job; a line for another nick is not yours.
4. **ACK first** (below), then work, then **DONE** (below). Jeeves: ACK -> accepted + busy; DONE -> done + idle. The first seat to ACK a row owns it; a sibling no-ops.

## ACK - exact format

```text
ACK <TYPE> <owner/repo>#<N> [short title]
```

* `TYPE` = the word Jeeves assigned: `FR`, `MRB` or `UAT` (the grammar also knows `PR`, `FIX`, `BUILD`). `owner/repo#N` exactly as assigned.
* Starts at column 0, **no nick prefix**, case-insensitive verb, one line.
* Send it **immediately** when you decide to take the job - before you read code or run anything. An un-ACKed seat looks idle: the program would post `!bored` and Jeeves could hand you a second job.
* Example: `PRIVMSG #marchhare :ACK FR SimonBarnett/bobiverse#7 restore !help`

## DONE - exact format

```text
DONE FR  <owner/repo>#<N> <pr-url>
DONE MRB <owner/repo>#<N> PASS|FAIL <pr-url> [cr_findings=<n> confirmed=<n> fp=<n>]
DONE UAT <owner/repo>#<N> PASS|FAIL [<url>]
```

* `TYPE` and `owner/repo#N` = the **assigned** values, even if the work turned into something else.
* **FR never carries PASS/FAIL** (FR #2419). Wire is `DONE FR owner/repo#N <pr-url>` only. FR #6387: the worker appends measured `model=` / `tokens_in=` / `tokens_out=` / `tokens_cached=` (or `tokens=unknown`) after the URL; models must not invent counts. A mistaken `DONE FR ... PASS <url>` is **ignored** by `shop_listen.parse_shop_job_line` (PASS/FAIL stripped; URL kept) so ACC still completes - do not rely on that; emit the FR form without PASS.
* MRB: exactly one `PASS` or `FAIL` + the PR url. Optional FR #5317 `cr_findings=<n> confirmed=<n> fp=<n>` may follow that url (shop_listen keeps the url). UAT: `PASS` or `FAIL` (url optional: the release url on PASS - a PASS means no gaps, docs updated and the release created - or the UAT evidence comment / gap FRs on FAIL; a FAIL means an FR per gap and NO release).
* **FR / MRB: verify before DONE (t826u)** - FR: the PR body has `Closes <owner>/<repo>#N` and `closingIssuesReferences` lists N; MRB: the originating issue is closed (by the merge, or by you with a comment) or, if not merged yet, linked. Never DONE with an unlinked, still-open issue.
* **Ready for review (FR #8371)** - the FR PR must be ready for review, never draft, before DONE: `gh pr ready <url>` after `gh pr create` (see `bobiverse-bob-job-fr`).
* **Duplicates first (t857u)** - before FR DONE the PR body has `Duplicates closed:` (each duplicate FR/issue of what the PR fixes already commented `Duplicate of #N / fixed by PR #M` and closed as not planned; real extra issues get a `Closes <owner>/<repo>#D` line). MRB re-checks it before PASS. See `bobiverse-bob-job-fr` / `bobiverse-bob-job-mrb`.
* **One line, nothing after the url** except the optional MRB `cr_*` counters (FR #5317). Fix-PR numbers, SHAs, caveats and follow-ups go on a SEPARATE outbox line or a GitHub comment.
* **FR #108:** capture the URL printed by `gh pr create` into a variable, then write DONE with that exact URL. Do not invent `pull/N` before create returns (see `bobiverse-bob-job-fr`).
* Send it only when the work is really finished (PR opened / verdict posted and merged / UAT stamped or failed). Send it **after** the evidence is in place, never before.
* Examples:
  `PRIVMSG #marchhare :DONE FR SimonBarnett/bobiverse#7 https://github.com/SimonBarnett/bobiverse/pull/9`
  `PRIVMSG #marchhare :DONE MRB SimonBarnett/bobiverse#9 PASS https://github.com/SimonBarnett/bobiverse/pull/9`
  `PRIVMSG #marchhare :DONE UAT SimonBarnett/bobiverse#7 PASS`

**Always append the DONE/NACK/GIVEUP line - never check the outbox first.** The worker drains `outbox.txt` every 0.5 s, so it is almost always empty; a "skip if already there" guard (on WinPS 5.1 `(Get-Content -Raw) -notmatch` on an empty file is a falsy empty array) silently drops the line. Send it as **its own short command** (just the outbox append / share-safe helper), right after the verdict/PR URL is known and **before** harvest/prune/cleanup - never chained inside a long board/merge/harvest tool call that can be cut off. If unsure whether it went out, append it again: a duplicate DONE is harmless, a missing one strands the seat (#2875). Proof of send is `outbox: sent …` in worker.log, not the outbox file.

When bob-worker says the turn ended ACKed but no DONE/NACK/GIVEUP, re-append the same DONE only when this seat already posted the board, the head SHA is unchanged, and the tip is 0 behind. If the head moved or the tip is behind, re-verify. A drained outbox is not a missing board.

**FR #4363:** when the drain races (`Stream was not readable`), use the share-safe FileShare.ReadWrite helper (retry) as its own short command:

```powershell
& ..\scripts\Add-BobiverseOutboxLine.ps1 -Path $outbox -Line 'PRIVMSG #<machine> :DONE FR owner/repo#N https://github.com/owner/repo/pull/M'
```


## CANCEL - issue closed while you hold the ACK (FR #4851)

Jeeves may send a shop stop when the assigned issue (or its covering PR) is closed while your ACK is still open:

```text
<nick>: CANCEL FR owner/repo#N (closed by <user>)
```

Treat it as a hard stop: abandon the job without opening or pushing a PR, append `NACK FR owner/repo#N` (reason on a separate line), and end the turn. The program then posts `!bored` as usual. Belt-and-braces: `bobiverse-bob-job-fr` also requires checking the issue is still open before `gh pr create`.

## NACK / GIVEUP - handing a job back

```text
NACK <TYPE> <owner/repo>#<N>
GIVEUP <TYPE> <owner/repo>#<N>
```

Same grammar, same effect: Jeeves returns the row to the unaccepted queue and marks you idle. **FR #6857:** a GIVEUP/NACK for a job already in `done[]` is ignored (`already-done`); it does not reopen PASS/FAIL. Emit GIVEUP only for the ACKed id you are handing back. Convention: `NACK` = you decline **before** doing any work (wrong repo,
no access, not your kind of job, duplicate); `GIVEUP` = you abandon **after** an ACK (blocked, out of time/tokens, the task is impossible). Put the reason on the next shop line. Never go silent on an ACKed job - a seat that ends is returned to the queue by Jeeves on QUIT, but a NACK/GIVEUP is faster and tells the next worker why.

**CAST IRON - A NACK MUST SAY WHY.** In the same turn as the shop NACK, file the explanation to SimonBarnett/bobiverse through the intake webhook:

```powershell
.\scripts\Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/bobiverse -Kind issue -Title "NACK TYPE owner/repo#N" -Body "why: job, seat nick, what was refused, and why"
```

A NACK with no intake explanation is incomplete. Do not put a token, password, or secret in the filing. The shop line is still only `NACK <TYPE> <owner/repo>#<N>` plus the reason on the next line.

If the turn ends after ACK and the FR has no pull request, GIVEUP that job. Do not invent a DONE URL. DONE FR needs the real pull URL from gh pr create (FR #108).

**FR #2811:** after a successful shop-listen GIVEUP/NACK, Jeeves may push the seat's next eligible job at once (same `offer_focus_top` gates; no `nothing queued` chatter if empty). The worker holds that assign until `turn_ended` (FR #2802) or the harvest-hold fallback, then injects it — finish CAST IRON harvest in the same turn before the next ACK. The program still posts `!bored` (`reason=free`) when the hold ends and no held assign was flushed.

**Receipt rule:** a DONE/NACK/GIVEUP/SKIP/self-MRB/twin/duplicate/merged or FR/MRB/UAT `#N` worker-status receipt is not a new issue. Never file the `harvest:` receipt itself as `kind: issue`/`fr`; only file a separate genuine defect or gap.

## Rules

* ACK before work, DONE after work, one line each, assigned TYPE and id, nothing after the url, own shop only, never a PM, never `!bored`.
* No chatter while you hold a job and none after DONE: finish the turn. The next job arrives by itself.
* An outbox line starting `ACK`/`DONE`/`NACK`/`GIVEUP` is what the program uses to know you are busy or idle - do not write those words at the start of ordinary chat lines.
* Self-MRB or merging your own FR PR is forbidden. If Jeeves assigns MRB on a PR this seat opened: after ACK use GIVEUP MRB owner/repo#N plus a self-MRB reason line (or NACK before any work). Details: bobiverse-bob-job-mrb Self-MRB section.
* **Machine pin (harvest #1688 / FR #8653):** check the **effective** pin on the queue row / issue (labels, `jeeves.exe:` title cue, operator stamp — not a bobiverse body `require_machine:` line alone, FR #9637) before a wrong-machine GIVEUP. When the effective pin excludes your seat, ACK then **GIVEUP** with `require_machine=<mid>` only when earned; file intake when the chair offered a real pin to the wrong shop. **Duplicate / closed-umbrella FR:** GIVEUP `duplicate of #N` with the canonical URL — no machine reason (FR #10227 class #10119). Details: `bobiverse-bob-job-fr` Machine pin.
* **CAST IRON needs-walrus → Jeeves agent (FR #9669):** a worker GIVEUP `needs-walrus` / `require_machine=walrus` is the hand-off — the **Jeeves agent** owns the walrus host action (Slab/Si-yes), not another flamingo/redqueen re-offer loop. Mixed code+walrus FRs must already be split (code child without pin; walrus child with `needs-walrus` + `Depends-on` code). Pure code/docs never carry `needs-walrus` (#9637).
* File every problem with the contract (a job that never assigns, a parse miss, a wrong queue order) through intake - CAST IRON rule at the top.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| No assign after `!bored` | Jeeves says `nothing queued`: often focus + `require_machine` gates — unaccepted can be large while offerable-to-live-seats is tiny (harvest #2285 / #2243). Also: repo ignored, or `!focus strict` excludes it. Ask the owner; PM `!status` / `!list` is read-only. |
| Assign came, ACK ignored | line had a nick prefix, wrong TYPE, or the id differs from the assign - copy it exactly. Check `cmd-trace.log` on the chair if you can. |
| MRB PR CONFLICTING / already fixed on main | Twin merged elsewhere | FAIL board, close duplicate PR, DONE FAIL; do not force-merge (bobiverse-bob-job-mrb CONFLICTING section). **Harvest-lesson FAIL-supersede / CLOSED / MOVED (FR #4800):** close unmerged, `DONE MRB … PASS` so chair does not enqueue FIX. |
| Two assigns at once | you forgot the ACK (looked idle). ACK the first, `NACK` the second. |
| `!bored` never posts | open ACK without DONE/NACK/GIVEUP (busy), agent not ready/restarting, or IRC lost (the seat ends). See `bobiverse-bob-worker`. |
| FR DONE with `PASS` then re-assign | Wrong FR wire (PASS is MRB/UAT-only). Chair **strips** PASS/FAIL on FR DONE and keeps the PR url (FR #2419). Prefer `DONE FR owner/repo#N <url>` with no PASS. |

## Harvest digest (lessons audit 2026-10-06)

Generalised from 196 harvested lessons that never reached this book (audit for FR #2705). The per-lesson table is in `common/docs/harvest-lessons-audit-2026-10-06.md`.

- **`needs-mrb1` is a dead, hallucinated label:** never create, stamp or gate on it; `needs-human` is the only human gate (FR #1526). Older harvest lessons that say "needs-mrb1 => ACK then GIVEUP" are obsolete. If the label turns up, strip it and treat the row as normal work. (74 lessons: harvest #2233, #2196, #2018, #2011, #1852, #1846 +76 more)
- **Umbrellas, living FRs and loops:** evergreen umbrellas (for example agentic_fomprep#3/#7/#8/#9/#11/#20) and living architecture FRs (Refs-only, for example #1993) are not implement jobs. ACK then GIVEUP with a reason, or DONE the covering URL, and never `Closes` a living FR. Child FRs wait while the parent foundation PR is open; a parent with open child PRs gets an issue-comment matrix, not another PR. On a re-offer loop, do not file a new CRITICAL every cycle: comment once on the existing drain/needs_human issue. (70 lessons: harvest #2304, #2294, #2238, #2191, #2188, #1844 +116 more, 17 held intake rows)
- **Live multi-machine IRC privilege matrices:** acceptance that needs ops/+h/not-op (or similar) proof on several fleet boxes is `needs-human`. ACK then GIVEUP with `reason=needs_human`; leave an issue comment checklist for the human; never invent remote results. (Class of #4016; MOVED from harvest tip #4062.)
- **Host-pinned work (FR #8653):** when acceptance needs a specific host (walrus chair recycle/deploy/callback/NSSM or release pack+install smoke; CE-PRIORITY-DEV1 for WP0 or Priority live proof), ACK then GIVEUP from any other host with `reason=require_machine=<host>`. File intake only when the chair offered the row without the pin, and comment on the existing offer-gap issue instead of filing a twin. Chair-host `require_machine` cues and `!pin ionos` fold to `walrus` before offer; do not retarget `DIGEST_ID_FOLD` `ionos`->`win-mpre8vi4u6u` (that alias is the renamed box id, not the live chair). Never GIVEUP on `walrus` only because a legacy cue still says `ionos`. (52 lessons: harvest #2320, #2313, #2311, #2282, #2212, #2171 +41 more, 8 held intake rows; updated by PR #8658 / tip #8659 MOVED)
- **Harvest FAIL-supersede DONE PASS (FR #4800 / #5720):** when light triage closes a `harvest-lesson` tip unmerged (FAIL-supersede / not-useful / Duplicate / MOVED), wire is `DONE MRB … PASS <url>`. `DONE FAIL` makes Jeeves enqueue FIX (FR #4718); chair skips mrb-fail FIX **and** conflict-FIX for closed harvest disposition tips as a backstop.
- **FIX after MRB FAIL (FR #5142):** when the offer is `FIX` for a FAIL board (or a companion `fix(mrb-N)` PR), push the fix commit onto the assigned original tip so that PR carries the change, then close the companion as duplicate. Do not DONE only the companion while the assigned head is unchanged.
- **FIX CI after MRB PASS (FR #4585):** when Jeeves parks a PASSed+auto-merge PR with a red required check, it offers `FIX owner/repo#N` (one per shared failure signature). ACK then fix CI on that tip or on main when the break is shared; push; DONE with the PR URL. Never re-open MRB while the head SHA is unchanged.
- **Re-ACK after DONE (FR #4642):** Jeeves ignores a later ACK of a job this seat already DONE, and logs duplicate-after-done, unless an offer was stamped after that DONE. On !bored, a hold for a job already in that seat DONE ledger is cleared instead of NAK busy. The worker puts its last DONE line back on the outbox when the busy NAK names that same job.
- **!bored after an assign repeats that job.** !bored means the cloud agent is free and wants work. Replay the same job only when that !bored follows an assign (a pending offer, or an accepted row after ACK). A first !bored with no assign asks for the next new job. A seat error is the seat's own NACK with a reason; the ear files one intake ticket with a redacted log tail. Do not answer a post-assign !bored with NAK busy. An empty queue stays "nothing queued".

## Job worktree env + PowerShell 5.1 (FR #6341)

* Use $env:BOB_JOB_WORKTREE_BASE (always set by bob-worker) and $env:BOB_JOB_WORKTREE when present for the exact job checkout. Do not probe C:\ai\worktrees vs D:\ai\worktrees by hand.
* Live seat identity is in <worker>\.bobiverse-seat (rewritten at seat start with nick/pid). Prefer $env:BOB_NICK for the wire nick.
* Shell is Windows PowerShell 5.1: Get-ChildItem -Depth N, never -MaxDepth.
