---
name: bobiverse-jeeves
description: >
  Maintain and debug the Jeeves chair (ircJeeves) and its webhooks on the Ergo host. Architecture, paths, ports, config, logs, background jobs (webhook health, ticket-closure wake, GitHub resync), install/upgrade/hotpatch. Use in <ai root>\jeeves or for Jeeves service, !register, ChanServ, BobCallback, intake, or /bobiverse-jeeves.
---

# bobiverse-jeeves

## Keep the flow of work to the workers going

**Keep the flow of work to the workers going.** You are the **MONITORING** agent for the deterministic Jeeves service (not the chair, not a worker). Report delays via intake, de-duplicated against open issues: idle seat, empty offer queue, NAK/wait gates, GIVEUP loops, stale digest, open issues not offered/queued, self-review (pairing) blocks, stuck accepted rows, Jeeves/IRC/webhooks down. Never `!assign` / `!focus`; never touch Ergo/BobIrcd; no secrets.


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

Foundation: `bobiverse-fleet-ops` (shared ops/hotpatch/health) and `harvest` -> https://github.com/SimonBarnett/bobiverse

## Architecture

One issue per issue: when MRB (or any worker) finds a twin/duplicate issue, close the later one and comment a reference to the first; never leave both open; done issues are closed too.

`ircJeeves` runs `irc_agent.py --chair --nick Jeeves --home <chair home>` (NSSM, `Start-Jeeves.ps1`). Everything is
deterministic and token-less except the optional GitHub token used for filing issues and the hourly / webhook-gap FR/MRB resync (FR #3212; webhooks are the source of truth).

| Piece | Where |
|---|---|
| Install root | `<ai root>\jeeves` (`scripts\`, `config\`, `logs\`, `docs\`, `.grok\skills\`, `assets\`, `VERSION`) |
| Chair home (identity, queue, focus/ignore, traces) | `~\.jeeves`, else `C:\Users\Administrator\.jeeves`, else `<ai root>\jeeves\home-jeeves` (never `C:\Users\Default`) |
| Digest home (`digest.json`, `registered-machines.json`, `chair-outbox.txt`, `webhook-queue`) | `BOB_DIGEST_HOME` = `~\.bobiverse` |
| Ergo (IRC server, separate service `BobIrcd`) | `<ai root>\ergo` - NEVER edit `ircd.yaml`, never restart for non-Ergo work |
| Webhook receiver | task `BobCallback` (SYSTEM) `python scripts\bobcallback.py --home <digest home> --bind 127.0.0.1 --port 7700` |
| Public webhooks | IIS site `irc-ntsa` (`C:\inetpub\irc-ntsa\web.config`, written by `Install-BobWebhooks.ps1`): `/bob/v1/report`, `/digest`, `/git`, `/intake`, `/jira`, `/hours` (FR #3450), `/builds`, `/models` (FR #8835), `/ask` (FR #10031: GET `/bob/v1/ask/health`, POST `/bob/v1/ask` allowlisted by `BOB_ASK_ALLOWLIST`) -> 127.0.0.1:7700 |
| Ports | 6697 TLS (public), 6667 plaintext loopback, 7700 bobcallback loopback |
| Logs | `<ai root>\jeeves\logs\stdout.log` / `stderr.log` (INFO/WARN/ERROR, no timestamps - use the chair `cmd-trace.log` for timed command replies) |
| Chair-home files | `cmd-trace.log` (time/nick/command/reply), `webhook-health.json`, `resync-token-source.log`, `operators.txt`, `identity.json` (DPAPI) |
| Config (`<ai root>\jeeves\config`) | `ergo.password`, `service.password`, `github.token` (optional), `op-accounts.txt`, chair oper cred (DPAPI), `autoupdate.disabled` |

Modules worth knowing: `irc_agent.py` (client + chair), `chair_commands.py` (command registry/auth/help),
`focus_ignore.py`, `gitclaim.py` (queue + `resync_from_github`), `chan_privs.py` (op/halfop grants + hard cap),
`registered_machines.py` (ChanServ roster mirror), `bobreport.py` (digest + chair outbox), `bobcallback.py` (webhooks),
`intake.py` (intake + filing), `bobhours.py` (FR #3450 hours webhook — timesheet source entries; no Priority write; FR #3673 `missing_start` / `user_required` hints + agent field map in `jeeves/docs/webhooks.md`), `chair_health.py` (background jobs), `bob_recycle.py`.

**Registered channels + `#wonderland` (FR #3836):** Jeeves JOINs every ChanServ-registered channel (LIST mirror
`channels` field; paced joins on connect/resync; `INFO channel-sync registered=<n> joined=<list>`). Machine shops
stay the digest roster (`machines`); `#wonderland` is never a machine id. Privilege policy: `bob-<machine>` gets
`+o` in its own shop, `+h` in `#bobiverse`, and `+o` in `#wonderland` (`INFO op-grant nick=… channel=…`). Never op
`*_console` or worker/seat nicks. Simon setup (once): `/msg ChanServ FLAGS #wonderland Jeeves +Oo`. Never touch
`ircd.yaml`. GIT announces remain `#bobiverse`-only; shop behaviour unchanged. Details:
`jeeves/docs/channel-privileges-and-workers.md`.

**Ergo / chair host:** **walrus** (machine id `walrus`). **ionos is deprecated** — Sync/compose, `Restart-Service ircJeeves`, BobIrcd, and chair-only ops run on walrus.

**Living architecture FR (harvest #1989 / FR #1993):** approved chair-host plans (e.g. `jeeves.exe` chair+HTTP one process, self-test/heal) are filed as **one** SimonBarnett/bobiverse FR with `require_machine: walrus` (and `needs-walrus` when stamped; legacy `needs-ionos` / `require_machine: ionos` mean the same chair host until the pin-retarget FR lands). Append WP evidence to **that same FR body** — do not open twin FRs per WP. Product work stays on #1993 until merged.

## Chair background jobs (inside ircJeeves, no extra task)

1. **Webhook health probe, every 30 min** (`chair_health.probe_cycle`): for BOTH `http://127.0.0.1:7700` and
   `https://bob.ntsa.uk` (defaults; FR #5272 / FR #6142; IRC host stays `irc.ntsa.uk`; overrides:
   `JEEVES_PROBE_LOCAL`, `JEEVES_PROBE_PUBLIC`, `BOB_PUBLIC_BASE`) it checks `GET /bob/v1/report` (200),
   `GET /bob/v1/jira` (200), `GET /bob/v1/intake/<id>` (404 counts as up) and a synthetic `POST /bob/v1/git` ping
   (zen `jeeves-health-probe`, answered 204 with no queue entry and no announce). One retry before calling a target down. Each run is logged (`INFO webhook-health ...`); state is
   `webhook-health.json`; `#bobiverse` is told ONLY on up<->down transitions (`WEBHOOK DOWN ...` / `WEBHOOK RECOVERED ...`)
   through `chair-outbox.txt`.
2. **Ticket closure wake** (FR #6391 / #6400 / #6405): event-first from GIT webhooks; poll backup every `TICKET_CLOSURE_S` default 900s (`JEEVES_TICKET_CLOSURE_S`) with per-repo `poll_cursors` + page pagination; no-token WARN + `ticket_closure_token_source`; HTTPS wake with backoff. State: `monitor-ticket-closure.json`. Startup log + `!status` `ticket_closure:` line. Docs: `jeeves/docs/wake-grok-bot-bob.md`.
3. **GitHub resync, hourly + webhook gap** (FR #3212; was 15 min): `gitclaim.resync_from_github` via `chair_health` /
   `github_api_budget` (ETag/304 conditional GETs, hourly call budget, backoff floor). Authenticated with the existing
   Jeeves token from `config\github.token` via `gh_filer`; token handling is unchanged and the value is never logged - only
   the token SOURCE is written once per process to `resync-token-source.log`. **Webhooks update the queue with zero REST** (including `issues`/`pull_request` `labeled`/`unlabeled` label mutations — FR #3275);
   reconcile is the exception path (startup, gap in deliveries, or hourly). It MERGES: open issues -> FR, open PRs -> MRB;
   closed/superseded FR/MRB rows of successfully fetched repos are dropped; accepted jobs, other kinds, failed repos and
   ignored repos are untouched; 403/401/429/5xx never purge. `!bored` is local-state only (budget 0). Repos:
   `JEEVES_RESYNC_REPOS` / `resync-repos.txt` in the chair home, else repos already queued + the token's own repos under the
   allowed owners. `!resync` runs it now; `!status` shows `github_resync:`, `webhooks:`, and `github-api:` remaining.
   **Open-PR MRB vs stale `mrb_done` (FR #1585 / harvest #1613):** premature `mrb_done` must not purge an MRB whose GitHub pull is still **open**. `mrb_already_done(..., pr_exists=)` treats open `pr_exists` as winning (keep/requeue the MRB); resync clears stale `mrb_done` stamps the same way it heals stale `fr_done`. Merged PR #1606.

**Offer order (FR #3205 / #7204):** GitHub label `priority/critical` is offered **first** (oldest `ts`, then lowest number), skipping ineligible seats without blocking the rest. Then, within focus priority, hand out **MRB then UAT then FR**, **lowest issue/PR number** first (not queue `seq` / arrival order). Label changes on webhook/resync update queued rows so the next `!bored` sees the new order. Same-priority repos interleave by kind then number (repo name is the final tie-break — not focus timestamp). A seat that cannot take waiting MRB/UAT rows still gets the next eligible FR (never `nothing queued` while one exists). `rebuild_offer_precompute` (resync / after offer stamp) writes `offer-precompute.json`; when its fingerprint matches the queue, `!bored` uses **zero** live GitHub calls. Production `BORED_GITHUB_CALL_BUDGET = 0` (FR #3212 / MRB #3207): stale precompute still uses that constant (also zero) — local-state only; unknown rows stay offerable and are never purged for budget exhaustion. Tests that need a live GET must opt in with `monkeypatch.setattr(gitclaim, "BORED_GITHUB_CALL_BUDGET", N)`.

## Services and identity

- `ircJeeves` (nick **Jeeves**) and `BobIrcd` (Ergo). Legacy `BobJeeves` (gh-Jeeves) must be removed from the SCM: it fights for the nick.
- **ObjectName must be the install user** (DPAPI) - not LocalSystem. Quiet MSI: `BOBIVERSE_SERVICE_PASSWORD` or
  `config\service.password`, or run **Complete bobiverse service logon** (Start Menu `Bobiverse` folder). LocalSystem + Admin-sealed
  `identity.json` -> `CryptUnprotectData failed` crash loop. Interim: park `identity.json` as `identity.json.admin-dpapi.bak`.
- NSSM must not bake `C:\Users\Default\.jeeves`; `Install-Jeeves` prefers the Admin chair home, else `home-jeeves`.
- `Start-Jeeves.ps1` launches `--chair --nick Jeeves --home .`; never pass an unquoted `#bobiverse` in a PowerShell command line
  (`#` starts a comment and drops the rest of the argv).

## Install, upgrade, rollback, hotpatch

See `bobiverse-fleet-ops`. Jeeves specifics: the installer also registers task `BobCallback`, runs `Install-BobWebhooks.ps1`
(IIS rewrite incl. public `/bob/v1/digest`), provisions the chair oper credential, and builds the single Start Menu folder
`Bobiverse` (Restart ircJeeves, Services, Logs, Skill books, Agent guide, Jeeves command reference - all with the systray icon).
Hotpatch = back up `<ai root>\jeeves`, copy changed `scripts\*`, `Restart-Service ircJeeves` ONLY.
**FR #3190:** do not re-enable retired task `BobAutoFocus` (ops `auto-focus.py` per-item `!focus` spam). Post-upgrade restarts `BobCallback` / `BobAutoFeed` only and runs `Unregister-BobAutoFocus.ps1`. Use repo-level `!focus <Owner/repo>`.
**FR #4969 / #7391:** repos with GitHub topic `priority-customer` sort after non-customer work (`!list` / `!bored`). Tag with `gh repo edit SimonBarnett/<repo> --add-topic priority-customer`. Jeeves refreshes the topic set once per resync (persisted under chair `BOB_HOME` / `.jeeves`, not `BOB_DIGEST_HOME`; write failure logs path and sets digest `health.priority_customer_topics`). Explicit `!focus` still wins.

## Cutover checklist (Ergo host = walrus)

1. Remove SCM `BobJeeves`. 2. Ensure `config\ergo.password`. 3. `Complete-BobiverseServiceLogon.ps1 -Product jeeves` when the password is available.
4. `Restart-Service ircJeeves`. 5. Expect `joined #bobiverse,#... as Jeeves` and `chair-status ... op-in=` all channels.
Do this on **walrus** (not ionos).

## Do not

- Invent an Ergo PASS, stamp UAT, run `BobJeeves` and `ircJeeves` together, or restart `BobIrcd` to "fix" a chair problem.
- Print or commit `github.token`, `service.password`, `ergo.password`, `identity.json`, oper cred.

## Self-test / heal checks are extensible (FR #2522)

`jeeves.exe --self-test` runs the builtins (`imports`, `locks`, `http`, `queue`, `offer`; `health` on request) **plus** every `check_<name>.py` plugin found in `jeeves/checks` (bundled into the exe by `Build-Jeeves.ps1`; `JEEVES_CHECKS_DIR` overrides for tests). A plugin defines `CHECK_NAME` and `run(home, chair_home) -> (detail, findings, errors)`; `INCLUDE_IN_DEFAULT = False` makes it `--check <name>` only. Add/change checks and their pytest only via PR + MRB - never by editing the running exe.

## Harvested lessons (intake)

- Grok and Cursor are always paid fuel. OpenCode is free only when start_model equals the Opencode-Free model saved in models-catalog.json (Weights form, GET /bob/v1/models). Empty or $model OpenCode is paid and may take MRB.
- **FR #9382 CAST IRON:** enqueue/offer/`!assign` UAT #0 only for repos with a release to build (`uat_release.repo_has_release_to_build`: built-in allowlist + `PRODUCT_UAT_RELEASE` + chair `uat_release_repos.txt` / `BOB_UAT_RELEASE_REPOS`). Skip/purge with reason `no-release-to-build`. Customer/plan-only repos (wetherby, obw, ce-priority, …) never get UAT; `!ignore` remains an ops override. Do not park under harvest/SKILL.md.
- **FR #8835:** every `/bob/v1/*` BobCallback route (plus local health/digest and outbound stall/wake) needs a home Webhooks & API card, a `docs/webhooks/*.html` page, and a hub index row. Registry `common/scripts/bob_webhook_docs.py`; inventory `bob_route_inventory.py`; CI `test_fr8835_webhook_docs_route_coverage.py`. Coming ops use `DocEntry.status="coming"`. Publish HTML with static copy of `jeeves/www/irc-ntsa/**` excluding `web.config`, `*.bak`, and `_backup-*` --- never re-run `Install-BobWebhooks.ps1` for content-only (#8803).
- Document every verb the handler accepts, including HEAD on safe reads and explicit 405s, in `jeeves/docs/webhooks.md` and `bob_webhook_docs.py`, then regenerate the static HTML (`python common/scripts/gen_bob_webhook_docs_html.py`). Do not park under `harvest/SKILL.md` (moved from harvest intake `in_ens_cfc6b6eed39b` / MRB #14327).
- **FR #8887:** Install-BobWebhooks backups go under `-BackupRoot\_backup-www-<leaf>` (Install-Jeeves passes install root). Shipped web.config denies `.bak` / `_backup-` / `.bak/`. Never leave publish backups inside the IIS web root.

- **FR #7334 / #7338:** when an offerable MRB stays `no_eligible_reviewer` for >5 minutes, `chair_health` stall-heal calls `maybe_recycle_stuck_no_eligible_reviewer` to `!recycleseat` the idle author with the fewest commits (counts from GitHub via `author_commit_counts`), posts one `#bobiverse` notice, and restarts `no_eligible_since` so the next scan does not recycle another author. Busy seats are never recycled; a fresh nick is not an author.

- FR #6407 / MRB #6410: when retiring a require_machine target, grep all dedicated-body fixture pins (fr1518/fr4610-class) in the same change; retired mid no longer gates and CI goes red
- Jeeves complete_job_by_ref: match DONE on repo+id+task only; never fall back to repo+id alone or a drain-retry DONE FIX will mark the FR #4929 requeued MRB done
- When requeue_reopened_issue puts an FR back in unaccepted, also clear ledger fr_done in the same locked step (pass home); keep the hold when there is no reopen and an open Closes-PR still covers the issue. (context: FR #4695 / tip #4697)

- FR #5510: stuck-job sweep every 10 min — classify open/queue work, release silent/dead-holder accepts (30m), enqueue untracked offerable, digest stuck + !stuck; never touch needs_human/require_machine/self-MRB; no merge/close.
- **FR #6395:** Jeeves freeze CI mirrors build-bob-worker: Build-Jeeves.ps1 -SourceCommit overwrites jeeves_build_meta stub then restores; artifact MANIFEST.json carries source SHA/hash/size/run id for Slab hash-check install (moved from wrong-book tip #6398; product PR #6397).
- Jeeves --chair must exit on the wrong host and on 433; never sit on Jeeves_l; Install-Jeeves must not create ircJeeves off walrus. (FR #6947)
- Public Jeeves UI on bob.ntsa.uk uses /jeeves-prefixed URLs (not site-root /assets or /api/login); GET /jeeves is login, GET /jeeves/ is settings after session cookie Path=/jeeves. bobcallback must forward upstream Set-Cookie + Content-Type when proxying the rest to :7701 (FR #7274 / PR #7277; moved from wrong-book harvest tip #7278).

- FR #7338: author_commit_counts counts a GitHub commit once per seat nick even when author and committer are the same; ignore names that are not seat nicks (parse_seat_nick). Do not park under harvest/SKILL.md (moved from tip #7340; product #7339).
- FR #7377 / #7382: fleet Copilot/OpenCode fetch is a dedicated fixed-rate 60s timer (`_maybe_tick_fleet_pools`) outside chair `busy`, poked by `fleet-pool-watch` so a long outbox drain cannot starve it; fixed-delay `next=now+60` behind resync/merge-on-green stretches gaps past tray 120s stale. Do not park under harvest/SKILL.md (moved from tip #7380).
- **FR #8017:** Pre-ACK NACK with worktree-create-failed (and class:suffix forms) must stamp deterministic_nack_until on the unaccepted row so offer_focus_top skips that seat until GIVEUP_COOLDOWN_S; do not bump giveup_count. Sibling seats stay eligible. Product home is gitclaim/shop_listen (PR #8034). Do not park under harvest/SKILL.md (moved from tip #8039).
- **jeeves-mcp #65 / FR #11863:** When ear `same_closed_job` NACKs `reason=not-run`, `shop_listen` must call `stamp_giveup_seat_on_unaccepted` on the unaccepted row (not only `deterministic_nack_until`) so the seat stops re-offers on `!bored`. Product code: PR #11862. Do not park under harvest/SKILL.md (moved from harvest tip #11864).
- CAST IRON: chair offer/!assign of UAT owner/repo#0 only when the repo has a release to build (configured release helper / product release row). Priority-customer or other repos without a release-build track stay ignored or non-offerable for UAT until ops explicitly enables a release.
- Chair and webhooks are two NSSM services on the IIS chair host. Webhooks: jeeves.exe --http-only --bind 127.0.0.1 --port 7700 (IIS). Chair: jeeves.exe --chair --http 127.0.0.1:7701. The instance mutex must include the role or the second process exits already_running on the same digest home. Delayed automatic for the chair, automatic for webhooks. Do not start the chair unless asked.
- Weights Save PUT IIS HTML 404 means BobModelsWebhook still has the ungrouped method pattern ^GET|HEAD|POST$, which does not match PUT. Set ^(GET|HEAD|POST|PUT)$ so PUT reaches bobcallback. An empty PUT then returns 400, not an IIS HTML page.
- **FR #9992 / digest #9991:** live IIS `web.config` heal on the walrus chair is operator `Install-BobWebhooks.ps1` redeploy, not an FR seat PUT to production. Ship the probe classifier (`jeeves/tools/monitor/models_put_forward.py`, `test_fr9992_models_put_probe_class.py`) and state in the PR that the owner must redeploy IIS before Weights Save unblocks; pytest classifies IIS HTML 404 without calling live PUT from the worker seat.
- The Weights Copilot dropdown reads GET /bob/v1/models clis.Copilot.models from models-valid-combos.json. Seeding models-catalog.json does not fill it. When that file has no copilot key, merge the shipped seed copilot rows into it.
- Seat close: **FR #10156** bob-worker `shutdown()` POSTs `worker-remove` for its nick (opt-out `BOB_WORKER_NO_DIGEST_REMOVE=1`). Chair IRC QUIT/PART still applies when ircJeeves runs; worker remove covers chair-down shops.
- When !resync reports github_resync HttpRequestException and the chair queue counts are 0, read webhooks stderr for UnicodeEncodeError on the CI-red MRB reset print. Those counts are ResyncEngine, not gitlocal. POST /bob/v1/resync without wait still returns 202. Product FR #14684 under Digest #14683.
- Do not ReleaseOffer inside the bored pick loop. Release unpinned in-memory Handed keys only when the first pick is empty, and skip keys that are in offer-pins or whose queue row still has offered_to. Releasing inside the loop hands the same job to both seats. Merged in PR #14664.
- A bare import of depends_on from common/scripts binds jeeves/tools/monitor/depends_on.py after a monitor test inserts tools/monitor on sys.path. Load the sibling depends_on.py with importlib by file path. That shadow failed pytest-jeeves shard 1 and was fixed in PR #14664.
- The live net8 chair logs command replies in logs/net8-irc.log as cmd-reply lines=N. The reply text is not in that file. logs/stdout.log and the chair-home cmd-trace.log can still be the retired Python chair.
