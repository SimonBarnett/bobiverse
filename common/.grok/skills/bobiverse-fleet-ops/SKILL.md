---
name: bobiverse-fleet-ops
description: >
  Shared Bobiverse operations - fleet model, machine id rules, health checks, install/upgrade/rollback, safe hotpatch, privilege rules, test procedures and the known-failure table. Use for ANY work in a <ai root>\jeeves, <ai root>\bob or <ai root>\airc directory, debugging a service, or /bobiverse-fleet-ops.
---

# bobiverse-fleet-ops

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
> 5. **CAST IRON FR #9906 - Never set GIT_ASKPASS to echo GH_TOKEN / GITHUB_TOKEN.** Prefer GH_TOKEN env or gh credential helper; AskPass echo leaks tokens into terminal logs - rotate if leaked.

Shared by jeeves, bob and airc. Product specifics are in `bobiverse-jeeves*`, `bobiverse-bob*`, `bobiverse-airc*`.

## Where the fleet lives (`<ai root>`)

Never assume `C:\ai`. The root is the `<drive>:\ai` on a **fixed** disk (Win32_LogicalDisk DriveType 3; removable/network/CD ignored): the one already holding `bob`/`jeeves`/`airc`/`ergo`, else the one the services point at, else `<SystemDrive>:\ai` (created only by an installer). Override: env `BOB_AI_ROOT` (MSI: `AIROOT=D:\ai`). Check it with `. <install>\scripts\Bobiverse-Common.ps1; Get-BobiverseAiRoot` (read-only). Verify the REAL tree a service runs from with `nssm get ircBob AppDirectory` / the registry before hotpatching - a clone of the repo elsewhere is not the install.
## Update paths and precedence (t781u/t782u)

Per service start: (1) repo fast-forward of the install work tree (sparse `<product>/` + `common/`, ff-only on `main`, local edits/commits/branches untouched, never blocks the start), flat runtime recomposed; `BOBIVERSE_REPO` = explicit external clone instead; (2) then the MSI release self-update, only when a release is newer than the VERSION now installed.
**FR #7008:** when `Sync-BobiverseWorkTree` ff-only fails after the in-tree park attempt, overlay `common/scripts/Bobiverse-Common.ps1` from `origin/<branch>` (`Sync-BobiverseScriptTipFromOrigin`), re-dot, re-run park helpers, retry ff-only once; never log parked file bodies. First landing of that Common still needs MSI or another write of the new file; later dirty-ff catch-up does not. `BOBIVERSE_NO_UPDATE=1` disables both; `BOB_AUTOUPDATE=0` only the release check. Look at `git -C <install> status -sb` and `Sync-BobiverseFromRepo.ps1 -Product <p> -DryRun` (read-only) before assuming what a box runs. Details: README "The install dir is a git work tree". Linked FR worktrees share `.git/info/exclude` (`/*`); new files outside un-ignored trees need **`git add -f`** (FR #132 / `bobiverse-bob-job-fr`). `BOBIVERSE_NO_UPDATE=1` disables both; `BOB_AUTOUPDATE=0` only the release check. Look at `git -C <install> status -sb` and `Sync-BobiverseFromRepo.ps1 -Product <p> -DryRun` (read-only) before assuming what a box runs. Details: README "The install dir is a git work tree". Linked FR worktrees share `.git/info/exclude` (`/*`); new files outside un-ignored trees need **`git add -f`** (FR #132 / `bobiverse-bob-job-fr`).
**ARP VERSION truth (FR #1565 / harvest #1589):** after MSI, Windows ARP `DisplayVersion` is the installed VERSION truth. `Sync-BobiverseFromRepo` must heal `<InstallRoot>\VERSION` to match ARP and must **not** let a newer git/clone `VERSION` stamp clobber the MSI identity on start-up sync. Unit tests use `-ArpVersionOverride none` (or the script's equivalent) so live ARP does not poison CI. Merged PR #1577 + docs #1587.
## Fleet model (what talks to what)

- **Ergo** IRC server (service `BobIrcd`, tree `<ai root>\ergo`, TLS :6697 public, plaintext :6667 loopback). Runs on exactly one box — **walrus** (machine id `walrus`). **ionos is deprecated** as the Ergo/chair host.
  NEVER edit `ircd.yaml`, never restart `BobIrcd` as part of a fix for something else.
- **Jeeves** chair (service `ircJeeves`, nick `Jeeves`, `irc_agent.py --chair`): channel privileges, roster, queue, commands,
  digest, webhooks — also on **walrus**. **Bob ear** (service `ircBob`, nick `Bob-<machine>`, SASL account `bob-<machine>`): one per box, JOINs
  `#bobiverse` + `#<machine>`. **Airc** console (service `Airc`, nick `<machine>_console`): remote shell over PRIVMSG.
- **bobcallback** (scheduled task `BobCallback`, SYSTEM, `127.0.0.1:7700`): receives `/bob/v1/report|digest|git|intake|jira` locally. Public IIS front-door GET for the digest JSON is **`/bob/v1/report` only** (FR #149); `https://bob.ntsa.uk/bob/v1/digest` is 404.
  Public URL `https://bob.ntsa.uk/bob/v1/...` is an IIS URL-Rewrite site (`irc-ntsa`) in front of it.
- **BobAutoFocus retired (FR #3190):** do not re-enable the interim scheduled task that ran `<ai root>\ops\auto-focus.py` every 2 minutes and appended per-item `!focus` lines. Jeeves MSI post-upgrade restarts only `BobCallback` / `BobAutoFeed`, then calls `Unregister-BobAutoFocus.ps1` for leftovers. Repo-level `!focus <Owner/repo>` is the only focus path. `jeeves/tools/monitor/auto_focus.py` is a read-only MONITORING health check, not that ops spammer.
- **Digest** (`digest.json` + `registered-machines.json` roster + `chair-outbox.txt`) lives in the digest home
  (`BOB_DIGEST_HOME`, default `~\.bobiverse`). Roster = ChanServ-registered `#<machine>` shop channels, mirrored every ~2 min.
- All logic is deterministic Python/PowerShell. **No LLM and no secret is needed to run any of it.**

## Machine id naming rules

- `<machine>` = lowercase sanitized hostname (letters, digits, `-`), or `BOB_MACHINE_ID`. Examples of the SHAPE: `my-box-01`.
- Shop channel `#<machine>`; ear nick `Bob-<machine>` (account `bob-<machine>`, matched case-insensitively);
  console nick `<machine>_console`; worker agent nick `<machine>-<pid>`.
- The roster, `!recycle <machine>`, `!register <machine>` and report ops all use the same id. A typo is "unknown machine".

## Health checks (run in this order, read-only)

```powershell
Get-Service ircJeeves,ircBob,Airc,BobIrcd -ErrorAction SilentlyContinue | Format-Table Name,Status
Get-Content <InstallRoot>\VERSION                                   # installed version
Get-Content <InstallRoot>\logs\stdout.log -Tail 60                  # service log (stderr.log beside it)
Get-ScheduledTask BobCallback | Get-ScheduledTaskInfo               # webhook receiver (jeeves box)
(Invoke-WebRequest http://127.0.0.1:7700/bob/v1/report -UseBasicParsing).StatusCode      # 200 = receiver up
(Invoke-WebRequest https://bob.ntsa.uk/bob/v1/report -UseBasicParsing).StatusCode        # 200 = public path up
```

- IRC connection: stdout shows `joined #bobiverse,... as <nick>`; `chair-status oper=ok chanserv-list=ok op-in=...`.
- Digest/roster: `<digest home>\digest.json` age; `registered-machines.json` lists the machines; chair `!status`.
- Webhook health: chair home `webhook-health.json` (probed every 30 min, announced in #bobiverse only on up<->down).
- GitHub queue: chair `!status` shows `github_resync:` (every 15 min, Jeeves token); `!resync` forces it.
- **C:\\passwords seat access (FR #10881):** priority-mcp live prepare proofs (FR #848) and other CredMan-backed jobs need the **running seat principal** to list `C:\\passwords` (often `NT AUTHORITY\\SYSTEM` for `ircBob` / cloud seats). Before a live proof on redqueen or any box, run `common\\scripts\\Assert-BobiversePasswordsSeatAccess.ps1` in the **same** account the job uses. When it fails: grant that principal Read (& List) on `C:\\passwords` **or** run the proof under an interactive profile that already has CredMan + passwords (see `SimonBarnett/priority-mcp` `v2/tests/live-prepare-proof-fr848/README.md`). OpenCode seats still **deny** `C:\\passwords` in `opencode.json`; that rule is for agent file tools, not this host ACL preflight.

## Install / upgrade / self-update / rollback

- Install = MSI (`jeeves-<ver>.msi`, `bob-<ver>.msi`, `airc-<ver>.msi`). The MSI lays the tree (scripts, `.grok\skills`,
  AGENTS.md ...) and a custom action runs `Install-<Product>.ps1` (NSSM service, Start Menu folder, skills).
- **Agent-folder skill sync (FR #1704 / PR #1709):** `Sync-BobiverseAgentFolders` must regex-rewrite only bare `.\scripts\` with a negative lookbehind `(?<!\.)` so `..\scripts\` is never turned into `...\scripts\`. Plain `.Replace('.\scripts\', '..\scripts\')` triples the dot and breaks installed worker skill paths (e.g. Clear-BobiverseJobWorktrees). Pack scripts: a **double-encoded UTF-8 BOM** (`EF BB BF` mis-read as Latin-1 then re-saved → bytes `c3 af c2 bb c2 bf`) makes WinPS 5.1 refuse `Pack-BobiverseRelease.ps1` — strip to a single UTF-8 BOM or none per file contract (harvest #1711).
- Self-update: on every service start `Update-BobiverseService.ps1` asks GitHub releases/latest (no token), verifies the
  `.sha256`, stops ONLY that service, backs up the tree (`<ProgramData>\bobiverse\update\<product>\backup`), runs the MSI, refreshes
  skills, starts. Any failure = automatic rollback + loop guard. Log: `...\update\<product>\update.log`.
  Opt out: `BOBIVERSE_NO_UPDATE=1` or `<InstallRoot>\config\autoupdate.disabled`.
- **Get-Asset download (FR #1545 / PR #1561):** MSI asset fetch must **fail-closed**. `Get-Asset` uses `Invoke-WebRequest -TimeoutSec` (default 120), retries, then `curl.exe --max-time` fallback. A hang on a half-open GitHub TLS socket (0-byte OutFile) used to hold the update mutex forever — throw so Apply can `Set-Failure download-failed` and release the mutex. Prefer named splat vars (e.g. `$launchArgs`); **never** splat PowerShell automatic `$args` in wrappers (MRB nits PR #1588).
- Rollback by hand: stop the one service, restore the newest backup `tree\` over `<InstallRoot>`, re-run
  `Install-<Product>.ps1 -SkipCopy`, start. Never touch `ergo\`.

## Hotpatch safely (the only approved way to test a fix on a live box)

1. **Back up first**: `Copy-Item <InstallRoot> <InstallRoot>-backup-<yyyyMMdd-HHmmss> -Recurse`.
2. Copy only the changed `scripts\*.py|*.ps1` over the live files (keep BOM/CRLF; compile-check Python, parse-check PowerShell).
3. **Restart ONLY that service** (`Restart-Service ircJeeves`). Never `BobIrcd`/Ergo, never edit `ircd.yaml`, never kill or
   restart seats/agents, never `Stop-Process` broad names (`powershell`, `python`).
4. Verify in the log, then run the command/behaviour tests below. Record what you changed (path + hash).
5. PowerShell only on Windows boxes; never wrap a command in `powershell -Command`; never print a secret.
6. **CAST IRON (FR #147):** never dump `nssm get <svc> AppEnvironmentExtra` raw. That block holds `AGENTIC_IRC_PASSWORD` / Ergo PASS and will land in the agent transcript. Print **key names only** (split each line on the first `=`):
   ```powershell
   $nssm = (Get-Command nssm -EA SilentlyContinue).Source
   foreach ($line in @(& $nssm get ircBob AppEnvironmentExtra 2>$null)) {
     if ($line -match '^([^=]+)=') { $Matches[1] }
   }
   ```
   Safe to query: `AppDirectory`, `Application`, `AppParameters`, `AppStdout`, `AppStderr` (no secrets).
7. Do not rebuild/release/bump the version unless the owner says so.

## Channel privilege rules (enforced by the chair, `chan_privs.py`)

- Jeeves: +o everywhere. Ear `bob-<machine>`: +o in `#<machine>`, +h in `#bobiverse`. Simon: +o only while logged in to a
  NickServ account in `BOB_OP_ACCOUNTS` (a nick alone earns nothing). Re-applied on JOIN, MODE drift and a 60 s NAMES reconcile.
- Grants are hard-capped: max 3 per (channel, nick, mode) per 10 minutes, then one WARN. A grant that keeps being removed
  by someone else logs `removed by <actor> (not Jeeves)` - look for ChanServ AMODE / founder auto-modes, not a Jeeves bug.
- Repeated `GRANT +h` with fresh JOINs = the nick keeps reconnecting (see troubleshooting: ear restart loop), not a chair loop.

## Test procedures

- Unit/regression: `$env:PYTHONPATH="$PWD\scripts"; python -m pytest tests -q -p no:cacheprovider` (repo checkout only).
- Live command test as the bob ear: append `PRIVMSG #bobiverse :!help` (UTF-8, NO BOM, newline-terminated) to the ear's
  `home\outbox.txt` and read the chair's `cmd-trace.log` (time, nick, command, reply). Use dry-run forms (`!recycle dry-run`);
  never send a real `!recycle`, `!bored` or claim a job while testing.
- Webhooks: `GET /bob/v1/report` 200; `GET /bob/v1/jira` 200; `GET /bob/v1/intake/<id>` 404 = up; synthetic `ping` to
  `POST /bob/v1/git` (zen `jeeves-health-probe`) 204 with no announce.

## Known failures and fixes (learned in production)

| Symptom | Cause | Fix |
|---|---|---|
| `sasl-fail 904` / `433` loop, nick reserved | NickServ account password lost / wrong GUID | Oper `NickServ PASSWD <account> <the password file's value>` then restart that service; never mint a new password for a registered account |
| Installed skill paths show `...\scripts\` (triple dot) | `Sync-BobiverseAgentFolders` used plain Replace on `.\scripts\` | Rewrite only bare `.\scripts\` with `(?<!\.)` lookbehind (FR #1704 / PR #1709) |
| Plan `AGENTS.md` CAST IRON still shows `-Repo SimonBarnett/bobiverse` examples after #3506/#3510 | Install plan\ tree not ff/synced from tip (class of #3667) | `Sync-BobiverseFromRepo -Product bob` (or Sync-BobiverseAgentFolders) so plan CAST IRON uses skills-visionary; Sync soft-WARNs `WARN FR #3667` when dest still stale. Do not re-edit #3510 source text. |
| `Pack-BobiverseRelease.ps1` refused by WinPS 5.1 / weird first-char parse | Double-encoded UTF-8 BOM (`c3afc2bbc2bf`) | Re-save as UTF-8 (single BOM or no BOM per contract); do not Latin-1 round-trip BOM files |
| Config/JSON/ps1 "unexpected character" | UTF-8 BOM in a file that must have none (outbox, intake JSON) or missing BOM in a ps1 with non-ASCII | Outbox/JSON: write UTF-8 NO BOM. Read JSON with `utf-8-sig`. Keep BOM on existing `.ps1` |
| Ear restarts every 30-60 s, `+h`/`+o` re-granted each time | Watcher/tray kills an ear whose command line lacks `--host` | `Start-Bob.ps1 -IrcHost` passes `--host`; the MSI bakes `-IrcHost` into the NSSM service |
| Service points at an old tree after MSI | NSSM `Application` still the old path | Re-run `Install-<Product>.ps1` (or `nssm set <svc> Application ...`) |
| Ergo bounces on upgrade | `ergo.exe` hard-linked to the MSI payload | Component is Permanent+NeverOverwrite; installer runs `Repair-BobiverseErgoHardlink` (copy, rename aside, move into place; no stop) |
| Webhook 500/PermissionError, `digest.json*.tmp` | Digest writers collide / SYSTEM vs user ACL | Atomic write with unique tmp names + orphan cleanup is built in; fix ACL on the digest home for SYSTEM + the service user; do not delete `digest.json` |
| Roster empty / machine "not on the roster" | ChanServ `LIST` denied (oper lacks `chanreg`) or shop not `!register`ed | Check `chair-status chanserv-list=`; `!register <machine>`; `!resync` |
| `CryptUnprotectData failed` | Service runs as LocalSystem with an Admin-sealed identity | Set the service logon (`Complete-BobiverseServiceLogon.ps1`) |
| Unverified-WHOIS log line every minute | Verification pending for a nick | Throttled to once per 30 min; a persistent one means the nick has no NickServ account |
| Tray missing / duplicated | Old installers / session-0 start | One Start Menu folder `Bobiverse`; tray starts only in an interactive session (ONLOGON task / Startup shortcut) |
| `PropertyNotFoundException` / StrictMode `.Count` on `Sort-Object`/`Where-Object` | Pipeline of one item is a **scalar**, not an array | Wrap with `@(...)` before `.Count` / index ops (FR #1664 / PR #1672 / harvest #1689). Leave separate FreeGB capacity FRs open when they are distinct from the StrictMode bug |
| Agent transcript shows Ergo/SASL password after `nssm get` | `AppEnvironmentExtra` dumped raw (FR #147) | Print env **key names only** (split on first `=`); never paste AppEnvironmentExtra values into logs, filings, or chat |
| Self-update Apply hung / 0-byte MSI / mutex stuck | `Get-Asset` stalled on GitHub download without timeout | FR #1545: IWR TimeoutSec + curl `--max-time` fallback; throw → `download-failed` + mutex release (PR #1561). Check `...\update\<product>\update.log` |
| `Update-BobiverseService -Mode Check` -> `no-matching-asset` | GitHub release tag lacks `<product>-<ver>.msi` (+ `.sha256`), or the list fallback used a 3-part-only MSI regex and skipped a 4-part tag | Pack `-Product all`, `gh release upload` both files, `Assert-BobiverseReleaseAssets.ps1 -Tag <tag>` (FR #2354). List picker and Check share the 3- or 4-part MSI regex (FR #5412 / #5429). |
| `Update-BobiverseService -Mode Check` -> `asset-tag-mismatch` | Latest release `tag_name` version does not match the version parsed from the matched `<product>-<ver>.msi` on that tag | Verify the published `.sha256` and install that MSI directly; Check will not Apply until tag and asset versions align (FR #5412). Same home as FR #2948: **fleet-ops**, never `harvest`. |
| Wrapper splat behaves oddly / wrong args | Script used automatic `$args` for splatting | Rename to an explicit array (e.g. `$launchArgs`) before `@splat` (PR #1588) |
| InstallRoot `VERSION` jumps after sync / disagrees with ARP | Sync copied a newer clone `VERSION` over the MSI stamp | ARP `DisplayVersion` wins; Sync heals InstallRoot to ARP and skips clone clobber (FR #1565 / #1589 / PR #1577) |
| Quiet MSI **1603** / `Assert-BobiverseInstallVersion` after RunInstall (FR #2948) | Install tree is a sparse work tree; `Copy-BobiverseVersion` resolved `src\VERSION` → stale `common\VERSION` when `RepoRoot==InstallRoot` and overwrote the MSI-laid `VERSION` | Forward `-MsiProductVersion` into `Copy-BobiverseVersion` (MSI wins); same-tree keep laid `VERSION` when it differs from git common. Product #2950. Do **not** park this playbook under `harvest` (MRB #2963 FAIL). |
| `build-bob-tray` / `build-bob-status` sparse CI resolves `repo\dialogs` (harvest #10103) | Sparse checkout omitted `common/VERSION`; `Test-BobiverseSplitRepo` stayed false and `Get-BobiverseRepoPath` kept legacy `third_party\bob-tray\dialogs` under repo root | GHA sparse-checkout must list `common/VERSION` whenever the job dots `Bobiverse-Common.ps1` and calls `Get-BobiverseRepoPath`. `Build-BobDialogs.ps1` keeps a `bob\tray\dialogs` belt. Pin: `bob/tests/test_fr10103_harvest_tray_sparse_common_version.py`. |
| `gh pr checkout --repo other` from bob install CWD (FR #4925) | Creates local `intake/...` on the install sparse tree and leaves bobiverse off `main` | Never checkout a foreign repo from `<ai root>\bob`; use `%TEMP%` worktree/clone. `Assert-BobiverseForeignPrCheckout.ps1 -Repo owner/name` exit 2 when remotes disagree. |
| Quiet MSI upgrade loses heat-laid scripts/tools/skills (FR #2982) | Install tree dirty/behind; RunInstall copied stale git checkout over MSI payload; Sync composed again when VERSION already matched | When `-MsiProductVersion` is set, **SkipCopy** so heat-laid scripts/tools/skills win; `Sync-BobiverseFromRepo` must `sync-skip-stale-worktree` when ff/fetch did not tip the tree — VERSION equality alone is not enough (PR #2983). Same home as FR #2948: **fleet-ops**, never `harvest`. |
| Pack `-Version N` while `common\VERSION` lags / installed VERSION stays old after MSI (FR #3686) | Stage copied stale `common\VERSION`; heat left hand-touched VERSION in place on upgrade | Pack stamps stage `VERSION` / `src\VERSION` from pack `$Version` (MSI ProductVersion), `Assert-BobiverseStageVersionAligned` vs `BUILD.json.version`, heat `RemoveFile On=install` on VERSION components (PR #3690). Same home as FR #2948: **fleet-ops**, never `harvest`. |
| Job worktrees land at `D:\` root (FR #4988) | Agents used `%TEMP%` / drive-root leaves (`D:\bobiverse-fr-N`) | `Get-BobiverseJobWorktreePath` / `Get-BobiverseJobWorktreeBase`: default `<data drive>\ai\worktrees\<repo>\<job>`; override `BOB_JOB_WORKTREE_BASE` or `BOB_BRIDGE_HOME\worktrees`; never a drive root. Clear reclaims under that base and keeps dirty/unpushed trees. |
| `git fetch` on `<ai root>\bob` / FETCH_HEAD Permission denied (FR #14025 / #14038) | `ircBob` (LocalSystem) holds install `.git` metadata; Administrator seats cannot write FETCH_HEAD or index.lock | Do **not** fetch from the install sparse tree. Set `BOB_JOB_WORKTREE_BASE`; provision bare `Get-BobiverseJobBareClonePath` (`<base>\bobiverse\bobiverse.git`, FR #13752) or full `Get-BobiverseJobRepoClonePath` (`<base>\_repo-clones\bobiverse`); export `BOB_REPO_CLONE_bobiverse`; fetch and `git worktree add` from that clone. Legacy operator mirror `D:\ai\agentic_irc\worktrees\bobiverse\bobiverse-clone` is auto-resolved when present (FR #14038). Operator: `python common/scripts/job_install_clone_playbook.py`. |
| Clear reports FreeGB under MinFreeGB / removed=0 while D: holds many job trees (FR #3698) | FreeGB is measured on the **RepoRoot drive** (often C:); protected D: trees never raise C: free space. Also: a live bob-worker pid in leftover `.bobiverse-seat` markers used to shield every marked tree even when CommandLine did not cite that path; leaf matchers missed `job-fr-bobiverse-N` | `Clear-BobiverseJobWorktrees`: live pid protects only when process CommandLine cites the worktree; expand job leaf patterns; print **WARN FR #3698** when RepoRoot FreeGB stays low (other-volume skips called out). Free TEMP/agent caches on the install drive; do not invent a hand-delete list of `C:\ai\*` (FR #2727). FR #4945: product sibling leaves (`a-search-wt-fr-N`, `a-search-fr-N`, `a-search-mrb-N`, `a-search-fix-N`, same shape for bobiverse/airc) are job trees when that product install is `-RepoRoot` (e.g. `C:\ai\a-search`); orphan `%TEMP%\a-search-*` (and airc/jeeves) reclaim on low disk / `-Force` like bobiverse-* --- except build/recipe `*-ref-\d` leaves (FR #5022, e.g. `a-search-ref-4003`). FR #5022 also guards Clear prelude `Join-Path $PSScriptRoot` so empty `$PSScriptRoot` under test `Invoke-Expression` does not throw. |
| `git worktree remove` **Filename too long** on a-search `cdk.out*` (FR #3717) | Deep CDK / Lambda asset hashes under `cdk.out` exceed Win32 MAX_PATH; git deregisters then leaves the directory; `Remove-Item -Recurse` fails the same way | Clear pre-rmdirs `cdk.out*` with `cmd rmdir /s /q` before `git worktree remove`, then cmd-rmdir leftovers. Manual own-tree prune: same pre-rmdir (see `bobiverse-bob-job-fr`). |
| Sync skips flat compose on a clean agent branch (FR #3622) | FR #2982 `$skipStaleCompose` treated every non-`already up to date`/`fast-forwarded` reason as MSI-stale, including clean `not main; fetched only` | Tip-ok also includes clean off-main `fetched only, work tree untouched` (no `; dirty`). WorkTree reason appends `; dirty` when porcelain is non-empty so dirty off-main still skips. Clean agent branch still composes into flat scripts (FR 020). |
| Install worktree stuck on `fr-*` / blocks main ff + SeatDisk compose (FR #4895) | Seat checked out a feature branch on the **install root** (not a linked job worktree); hotpatch left porcelain dirty so FR #1157 clean return-to-main never fired | Never leave install root off `main`; FR/MRB work only in linked `D:\...\job-*` trees. Sync: if dirty vs HEAD but work tree already equals `origin/main`, `git switch -f main` then ff (FR #4895); unique dirty still left alone. Opt out: `BOBIVERSE_KEEP_BRANCH=1`. |
| Install detached mid-rebase; sync fetch-only, flat scripts stale (FR #11873) | `Sync-BobiverseWorkTree` treated any `rebase-merge` as protected work so service start never ff'd main / composed `chair_health` | Sync quits stale install rebases when porcelain is clean (seat marker alone ok), no live/fresh `.bobiverse-seat`, and `BOBIVERSE_KEEP_BRANCH` is off; then existing FR #1157 return-to-main runs. Dirty or live-seat rebases still skip. |
| Quiet MSI **1603** / `node still missing after winget` under LocalSystem | Per-user WindowsApps `winget` alias unusable as SYSTEM; Node/git/python hard-failed | FR #1825: prefer pinned **nodejs.org** x64 MSI (`ALLUSERS=1` + sha256); soft-fail missing tools with `WARN tool-missing` so product MSI continues (PR #2019). Install machine-wide prereqs afterward if needed at runtime |
| Quiet MSI **1603** / `python.exe not found` on bob 1.0.3 to 1.0.7 self-update (FR #5150) | `Install-BootstrapTools` soft-failed python; `Resolve-BobiversePython` then threw and RunInstall 1603 even though `scripts\bob-ear.exe` was laid. Non-elevated UI msiexec is Error 1730 | `-AllowMissing` + skip python deps when `bob-ear.exe` / `jeeves.exe` present; Privileged launch condition on bob/jeeves MSIs (same as airc FR #4013). Self-update already runs as SYSTEM. |
| Quiet MSI **1603** / CAQuietExec64 `0x80070057` invalid command line (FR #3741) | FR #3685 `SetInstallCmd` started with unquoted `cmd.exe /d /c call`; WiX QuietExec requires a quoted first executable token | Pack `Value="&quot;[System64Folder]cmd.exe&quot; /d /c call &quot;[INSTALLDIR]scripts\...&quot;..."`; keep `/d /c call` exit propagation. Re-Pack before shipping. |
| UI MSI **1603** / ircBob left **Stopped** / seats gone after failed upgrade (FR #2564) | UI msiexec without `/l*v`; RunInstall removed the service then failed; no rollback start | Always `msiexec /i ... /l*v "%ProgramData%\Bobiverse\logs\msi-<product>-....log"`; read `install-*.log` / `recover-*.log` under the same folder; prefer self-update (`Restart-Service`) over parallel UI msiexec while Apply holds the mutex. Pack schedules RollbackRecover -> `Recover-BobiverseService`; Install scripts assert MSI ProductVersion vs VERSION and best-effort Start-Service on catch |
| Self-update Apply aborts at **robocopy >=8** / tag **blocked-loop-guard** / service left Stopped (FR #2563) | Backup threw on locked `.pytest_cache` / `peers.json`; MaxAttempts burned; no operator escape | Backup excludes volatile paths, retries once, logs failing paths; backup-only fails -> `backup-failed` **without** MaxAttempts burn + `Ensure-ServiceRunning`; `-ForceCheck` clears the tag (PR #2565). Prefer Restart-Service Apply over parallel UI msiexec |
| `gh` / git / harvest: **remote name could not be resolved** for `github.com` / `api.github.com` / `irc.ntsa.uk` (FR #4345) | Default NIC DNS (e.g. LAN-only `192.168.x.x`) fails while public resolvers still answer; temporary `hosts` pins paper over it | `common\scripts\Assert-BobiverseDns.ps1` (probe + JSON). Elevated Admin shell: `-RepairDnsServers` appends `8.8.8.8`/`1.1.1.1` after the existing first hop (`needsElevation=true` at Medium IL); then `-ClearStaleHostsPins`. Prefer reliable resolvers fleet-wide; avoid permanent hosts pins |
| Flamingo Grok seats + chair both hit GitHub rate limit; identical `reset` across MH/flamingo (FR #9104) | Fleet shares one SimonBarnett **user OAuth** 5 000/hr bucket; `check_run` storms + concurrent seat `gh` burn it | Product: bobcallback returns **204** `rate deferred` for `check_run`/`check_suite` under local intake rate (push/PR stay 429). Monitor: `Test-JeevesMonitorGithubRateLimit.ps1` EXIT1 when core remaining &lt; 500 + `machine`. Seat: backoff non-essential `gh` (see `gh-cli-windows`). Ops: per-machine PAT / App token — never commit tokens; do not raise `seat_target` |
| HTTPS `git push` asks for credentials / seat sets `GIT_ASKPASS` to echo `GH_TOKEN` (FR #9906) | AskPass that echoes the token prints `github_pat_` / `ghp_` into the agent terminal transcript | Never set GIT_ASKPASS to echo GH_TOKEN/GITHUB_TOKEN/`gh auth token`. Prefer GH_TOKEN env alone or `gh auth setup-git` / credential helper. Redact + rotate any leaked token; never paste it into skills/PRs |

## Harvested fleet-operation rules (skill records #1215-#1460)

- Honor `require_machine` pins literally: a DEV1/walrus (chair/Ergo host; ionos deprecated) operation must be assigned to that capable seat, never to a convenient but incapable worker. Hard pins beat `any`; do not derive a pin from an ambiguous title.
- On live Windows hosts, restart only the affected BobCallback task or `ircJeeves` service. Never restart BobIrcd/Ergo as a shortcut, and preserve queue/outbox evidence while recovering a callback or worker.
- For upgrades and resync, verify the installed VERSION, clean/main worktree, fetch result, service/task state, and endpoint health; record an ALERT when fetch/ff/worktree state is stale.
- After MSI, treat ARP `DisplayVersion` as VERSION truth for Sync heal; never let a newer repo/clone VERSION overwrite the MSI stamp (FR #1565 / harvest #1589).
- After FR #3289 `sync_from_repo` default-off, Sync-BobiverseFromRepo pytest that asserts heal/copy must set `BOBIVERSE_SYNC_FROM_REPO=1` (or config `sync_from_repo:true`) or the suite hits `sync-skip sync_from_repo=off`.
- MSI RunInstall (FR #2948): `Copy-BobiverseVersion` must honour `-MsiProductVersion` and must not clobber `InstallRoot\VERSION` with stale `common\VERSION` when `RepoRoot==InstallRoot` (PR #2950).
- MSI RunInstall (FR #2982): when `-MsiProductVersion` is set, SkipCopy so heat-laid scripts/tools/skills win; Sync must `sync-skip-stale-worktree` when ff/fetch did not tip the install tree — VERSION equality alone is not enough (PR #2983). FR #3622: clean agent-branch `fetched only` still composes; only dirty/ff-blocked/fetch-fail skip.
- Pack stage VERSION (FR #3686 / PR #3690): when packing with `-Version N` while `common\VERSION` lags, stamp stage `VERSION` / `src\VERSION` from N, `Assert-BobiverseStageVersionAligned` against `BUILD.json.version`, and heat `RemoveFile On=install` so a hand-touched older VERSION is overwritten. Never park this under `harvest`.
- Quiet MSI bootstrap under SYSTEM: do not rely on per-user WindowsApps winget; prefer pinned nodejs.org MSI for Node and soft-fail git/python/node so install does not 1603 (FR #1825 / harvest #2020 / PR #2019).
- UI MSI upgrades (FR #2564): require `/l*v` under `%ProgramData%\Bobiverse\logs`; never leave ircBob/Airc Stopped after a failed RunInstall — rollback recover + Install catch Start-Service; assert InstallRoot VERSION matches MSI ProductVersion.
- Self-update backup (FR #2563): robocopy >=8 soft-fails without MaxAttempts burn; Ensure-ServiceRunning; -ForceCheck clears blocked-loop-guard (PR #2565).
- DNS (FR #4345): when default resolve fails for github.com / irc.ntsa.uk but 8.8.8.8 answers, run `Assert-BobiverseDns.ps1 -RepairDnsServers` then `-ClearStaleHostsPins`; do not leave permanent hosts pins.

## Harvest digest (lessons audit 2026-10-06)

Generalised from 32 harvested lessons that never reached this book (audit for FR #2705). The per-lesson table is in `common/docs/harvest-lessons-audit-2026-10-06.md`.

- **WinPS 5.1 / StrictMode:** never read optional properties bare (`$ex.Response`, `$r.url`); gate them through `PSObject.Properties`. Wrap with `@()` before `.Count`. Stringify git stderr before Out-Host and check `$LASTEXITCODE`. Keep CA/MSI scripts ASCII and never bind a parameter named `$Home`. `Set-Content -Encoding utf8` writes a BOM, so use `UTF8Encoding($false)`. Start-Process needs distinct stdout/stderr redirect paths and an unquoted `--root` in ArgumentList. Drain stderr concurrently with stdout. Never splat the automatic `$args`. (15 lessons: harvest #2159, #2047, #2006, 13 held intake rows)
- **MSI / NSSM / release:** scripts on main do not change shipped MSIs: re-Pack, replace the release assets, run Assert-BobiverseReleaseAssets, then Apply. Graceful services need an explicit `AppExit 0=Restart`. Stamp VERSION only after ARP matches. Uninstall needs a deferred RunUninstall before RemoveFiles and must keep the ConsoleHome secrets. Upgrades read the existing NSSM AppParameters before defaults. WiX deferred CAs need Secure public properties expanded in the immediate SetInstallCmd. A dirty install tree blocks ff, so overlay the origin updater after the scripts compose. (9 lessons: harvest #1639, #1499, #1492, #1489, #1478, #112 +2 more, 1 held intake row)
- **Crash reporting:** probes use `exe=probe`, `do-not-file` or `probe-shape-only` markers so intake and the spool flush skip them (C# CrashHook mirrors `should_skip_report`). Real crashes spool under LOCALAPPDATA and are never dropped. `crash:` RETEST receipts are closed citing the covering PR, not implemented. Product `main()` under pytest must not install the crash hook. **Opt-out (FR #3291 / C# parity FR #3328):** env `BOB_CRASH_REPORT=0|local-only|no-log-tail`, `<InstallRoot>\config\crash-report.json` (`enabled`/`mode`/`include_log_tail`), MSI `BOBIVERSE_CRASH_REPORT=0` (kept across upgrades). When off/local-only: spool only, no intake/`gh` — Python `crash_report` and C# `CrashHook` (`bob-about`/`bob-status`/`bob-tray`) both honour the same policy. Airc `shell=off` defaults crash-report off. **FR #3452:** `local_only` / `error=local_only` spool stamps are dropped on later `flush_spool`/`FlushSpool` even when send is re-enabled — never POST opt-out payloads to intake (false-positive twins #3452/#3453). Tests that deliberately raise under opt-out must isolate `BOB_CRASH_SPOOL`. (8 lessons + FR #3291 + FR #3328 + FR #3452)

## Harvested lessons (intake)

- bobiverse #4340: even when hard-unpinned from require_machine=walrus (legacy pin text may still say ionos), flamingo must GIVEUP needs_human for live C:\ai\jeeves install hotpatch; leave OPEN for walrus/chair-host ops
- When SeatDisk FreeGB stays under MinFreeGB after reclaim, check install git branch: ff-only-on-main means a leftover fr-* branch leaves flat scripts pre-#4883; hotpatch from origin/main:common/scripts/Clear-BobiverseSeatDisk.ps1 then -Reclaim before filing capacity.
- FR #5154: if user Temp still dominates the CRITICAL report, SeatDisk third-pass uses KeepTempHoursLow on known leftover dir names (pip-build/pytest) --- never vscode/Outlook trees and never a hand-delete of C:\ai\* (FR #2727).
- Write reload to run/tray-cmd.txt so elevated bob-tray.exe KillEngineTree+StartEngine; never taskkill the High-integrity engine from a Medium shell
- HOTPATCH overlays commit and hotpatched= only; never overwrite VERSION built= from BUILD.json.
- PowerShell $t and $T are one variable; hotpatch verify must use distinct names. HSwap overlay must prune files removed from the pack (sdk\priority-web-sdk).
- Tray C# heading changes need CI Build-BobDialogs.ps1 on windows-latest; source-only merge leaves live tools\bob-tray.exe stale --- assert UTF-16LE xAI weekly in the PE and upload sha256 provenance for Slab hotpatch
- Heading-bound README pins must skip ATX detection inside fenced code; a # PowerShell comment is not a markdown heading.
- A 2470 behind-count ALERT test must dirty a non-allowlist path; park-all-dirty makes ff succeed and drops the ALERT.
- MRB tray CI: Stage-BobTrayHotpatchArtifact must ship src/tools/assets with per-file SHA-256; new BOM-less ps1 scripts must stay ASCII (no ellipsis)
- SYSTEM git sync (FR #7301 / PR #7306): pass -c safe.directory=<that install path> (never a star glob); on ff-only diverge write logs/sync-diverged.json for that HEAD and skip fetch/ff until HEAD changes; never force-reset local work. (moved from harvest tip #7307)
- Self-update Check must gate on BUILD.json commit vs release SHA (compare ahead/identical only); never replace a newer hotpatch; log skipped-hotpatch-newer with both SHAs
- airc FORM-PREPARE menu = FORMPREP; Session-0 path FORMPREPDRCT2; ENAME is the form name; type resolve reads T$EXEC only so older hosts without EXECPREPLOCK.UPD still work
- When a tip script change must reach frozen bob-ear.exe without rebuild, add the module to FROZEN_SCRIPT_OVERLAY with a tip marker; leave it out of EAR_RUNTIME_DISK_SCRIPTS so provenance does not block hotpatch (FR #8613). `ear_cloud_workers` (FR #10665 / marker `cloud_seats_suppressed_detail`) is the allowlist path for flamingo cloud seats-off suppress without an ear rebuild.
- One-account fleet = one 5k/hr OAuth bucket; under local webhook rate deny ack check_run/check_suite with 204 (rate deferred) not 429; monitor core.remaining vs BACKOFF_FLOOR with machine id; separate budgets are ops PATs/App tokens never committed.
- FR #8861 reopen: when intake_allowlist reports repo_not_allowed, first prove default-UA is CF 1010 vs JSON; if main already has the probe UA (#8875) and live allows with UA, DONE the covering PR and refresh the local monitor copy --- do not Sync/compose chase a false drift
- Tip tray hotpatch on a remote shop: Install-BobTrayHotpatch can fail when BobTrayLifecycle uses try/catch as a hashtable value (WinPS 5.1); fix parse before ForceNew; interactive TipForm start may still need the console (schtasks /IT 267011); living host FRs use Refs not Closes.
<!-- harvest-tip:intake-in_64d865bc6b044096 -->
- Tray Plan/Priority links need tip bob-tray.exe (Agents>Plan/Priority) plus vendor\plan\PlanAgent.exe (skills-visionary plan-v* release, sha verified) and vendor\priority\PriorityAgent.exe; ForceNew Start-BobTray -SkipServiceRestart; --dump-menu takes an output path
<!-- harvest-tip:intake-in_ens_2abab6d5a634 -->
- On marchhare, when ARP bob VERSION exceeds git tip VERSION Sync skip-newer-install blocks compose; overlaying tip flat scripts beside an older frozen bob-ear.exe can exit-2 crash-loop --- tip skills/common first, rebuild/Install-BobEarExe (or newer bob MSI) before tip scripts robocopy, keep ROLLBACK.ps1
<!-- harvest-tip:intake-in_ens_85afb9689875 -->
- When the shop install is dirty and behind main, copy only clean runtime scripts with git checkout origin/main -- those paths, then git reset HEAD so the bytes stay and local skill edits stay. Restart only ircBob. A frozen bob-worker.exe does not load bob_worker.py until rebuild.
<!-- harvest-tip:intake-in_f1e23e89cb564dfb -->
- Stop BobWebhooks then ircJeeves before replacing the shared chair binary. Copy jeeves.exe over the UNC admin share, require sha256 3b57f06eeb221090ca2694c0818127593a287321eb2f9df4c6f0a6f1081206c1 to match MANIFEST, then start BobWebhooks and ircJeeves. Rollback script _hotpatch_20261128-recurse-8ce4ee12 restores hash 91092340.
<!-- harvest-tip:intake-in_ens_975d62fd1321 -->
- When hotpatching walrus jeeves.exe, stop and start both ircJeeves and BobWebhooks; BobWebhooks is the --http-only holder of the same exe.
<!-- harvest-tip:intake-in_bdbd4feed4a146ab -->
- Embed walrus exe holder stop/start in Install-JeevesWalrusWinRm rollback generator + live WinRM; test_fr10535 pins sc.exe stop/start counts
<!-- harvest-tip:intake-in_29daac4818674944 -->
- Pin drift to side suppress builds must be restored to CAST IRON 4DEFF025; cloud !BORED returns on tip --- suppress must land on pinned tip not replace it.
<!-- harvest-tip:intake-in_5577ae9e69c14132 -->
- A bob-ear hotpatch must copy provenance.txt into scripts with the exe. FR #11099: Install-BobEarExe and Sync align runtime_* provenance keys with bobreport.py/opencode_fuel.py; hash drift logs and keeps ircBob up (no exit 2 under NSSM throttle).
<!-- harvest-tip:intake-in_8a58bb5bb3f84749 -->
- When the Latest release tag is vX.Y.Z but the asset is product-N.N.N.msi with a different N, Update-BobiverseService logs asset-tag-mismatch and will not Apply. Verify the published .sha256 and install that MSI; do not wait on Check.
<!-- harvest-tip:intake-in_547b6bb7e80c42d4 -->
- ear-pin.marker restore_source uses bob-ear.exe.bak or scripts\bob-ear.exe.bak --- doubled scripts\ prefix creates wrong restore target if a stray scripts\scripts\ tree exists.
<!-- harvest-tip:intake-in_5f4f0ff6c40e48f1 -->
- Copilot task prompts start with https://bob-mcp.ntsa.uk/mcp list_catalog/get_skill; re-check pool remaining immediately before each of the two slots; !copilot must be in is_focus_family.
<!-- harvest-tip:intake-in_ens_83f04f9679b5 -->
- A !seats ear hotpatch is bob-ear.exe on the machine that runs ircBob. Walrus chairs ircJeeves only; do not look for ircBob there.
<!-- harvest-tip:intake-in_3f7f835dc36a42e0 -->
- Intake fleet-ops lessons and harvest-tip markers must sit before the harvest-lessons-eof sentinel (FR #9915); tips after eof are invisible to intake overlay.
<!-- harvest-tip:intake-in_ens_c57afce53f7a -->
- Grok seat with config.toml but no skill-dag namespace must GIVEUP per cloud seat contract; MRB on skill-dag FRs needs agent restart or hotpatched ensure_cloud_grok_skill_dag_mcp on live launcher path
<!-- harvest-tip:intake-in_ens_bf974b0a405c -->
- Walrus install for shop_listen/bobreport script fixes: hotpatch flat scripts + ROLLBACK then Install-JeevesWalrusWinRm -SiYes for matching tip exe; verify removeprefix(cursor) after swap
<!-- harvest-tip:intake-in_ens_d73cb4a29a3f -->
- When build-jeeves cancels before upload, install the local dist\jeeves.exe (jeeves-build\dist\jeeves.exe), not jeeves-build-out\jeeves.exe. Chair health is :7701; :7700 is webhooks.exe. Stop only ircJeeves.
<!-- harvest-tip:intake-fr-12364 -->
- Restricted/RemoteSigned hosts: ear hotpatch via Install-BobEarExe.cmd or powershell -NoProfile -ExecutionPolicy Bypass -File Install-BobEarExe.ps1 from a staged copy; never direct .ps1 or Set-ExecutionPolicy from install.
<!-- harvest-tip:intake-in_d2225c9ad6314cc2 -->
- bob-ear 4.0.0 publishes self-contained win-x64 with PublishSingleFile false so the MEF plugin dlls sit beside bob-ear.exe. The host project must not ProjectReference those plugins. Copy-Item -LiteralPath does not expand a star; stage the artifact folder with -Path.
- gh pr checks exit 8 means the checks are still pending, not failed. Stacked covering PRs that contain the earlier commits must be merged with merge commits; a squash makes the next pull request replay the same tree.
- From PowerShell, gh api graphql strips quotes around string literals. Pass owner and name as GraphQL variables.
- MarchHare unelevated Administrator cannot write the bob install root and schtasks /Create /RU SYSTEM returns Access is denied. Removing NSSM ircBob and installing bob-ear 4.0.0 must run elevated. Do not report the service changed.
- bob-ear 4.0.0 EarWorker calls EarDial.RunForever so registration-timeout, socket-closed, and sasl-fail log reconnect attempt=, back off 1s-60s, and open a new WSS until the service stops (PR #13974). Install-BobEarNetService.ps1 still throws on a live SCM change (FR #13451).
<!-- harvest-tip:intake-in_278f2349fbe64cf6 -->
- bob-ear WSS SASL: send AUTHENTICATE PLAIN after CAP ACK, then the payload, then CAP END, and only then NICK. A probe=001 without SASL does not prove the live nick joined. If the join is not logged, recreate the previous service with sc create, reg import, and sc start. reg import after sc delete alone leaves SCM at 1060.
<!-- harvest-tip:intake-in_ens_660393eb9e9a -->
- !seats is allowed only when the caller has ops in the ear shop. A shop command is answered in that channel, and a private command is answered by private message.
<!-- harvest-tip:intake-in_d80c74f0778d4841 -->
- A bare !seats sends one reply line per loaded seat type. Do not join those statuses with a pipe, because each command reply is one PRIVMSG.
<!-- harvest-tip:intake-in_3065e9b63baf4cb6 -->
- On !seats, Copilot shows remaining tokens and that count as a percent of max_recorded_usage. unlimited is only the shared company pool, so remaining 0 stays 0 left even when percent_remaining is 100.
<!-- harvest-tip:issue-13498 -->
- !help is answered only in the ear's own shop channel. A private !help and a !help in any other channel get no reply.
- The ear answers only a command it loaded, and only in its own shop channel. An unknown ! verb, a private message, and #bobiverse get no reply.
- A bare ping in the ear shop, or ping addressed to the ear nick or machine, gets pong in that shop. A ping in #bobiverse or in a private message stays silent.
<!-- harvest-tip:intake-in_ens_b4ca1b97a51f -->
- GHA PowerShell CI calling Build-BobEarNet.ps1 with probe args must splat a hashtable (@BuildArgs), not a string array (@Argv), or params bind positionally to Version.
<!-- harvest-tip:intake-in_ens_0c3da75e9205 -->
- build-webhooks-exe pin tests must not glob test_*webhook* (pulls monitor heal); freeze gitcust into webhooks.exe; gitcust _save_sql upserts under Hours FK
<!-- harvest-tip:intake-in_ens_fa2ea47cd97f -->
- When heal reports service absent and no updater backup, pass StateDir into Restore-BobiverseServiceAfterFailedInstall and reregister from InstallRoot before intake. Same home as FR #13967 / install recovery (FR #2948 class: fleet-ops, never harvest).
<!-- harvest-tip:intake-in_ens_2ad6e60678d3 -->
- Hotpatch ear-net 4.0.0-netseat only with a self-contained publish whose runtimeconfig includedFrameworks version matches the folder (8.0.31).
- Net8 ear host dll hotpatch: stage and copy bob-ear.deps.json + bob-ear.runtimeconfig.json with bob-ear.dll (Build-BobEarNet -ExistingEarExe / Install-BobEarNetHostHotpatch.ps1; FR #14542). Dll-only swaps leave stale deps and cloud seats fail agentBase load.
<!-- harvest-tip:intake-in_ens_a5ebc4a00454_s2 -->
- Vendor agent exes live under `<ai root>\bob\vendor\jeeves`, `vendor\plan`, and `vendor\priority`, reachable via the `\\<machine>\vendor` admin share. When an exe is locked, `Move-Item` it to `.held-<stamp>` then copy the replacement; if the move fails, write `.new` beside the target. Remote WinRM and `taskkill /S` often hit RPC unavailable — use the UNC share instead. The Weights tray UI is `tools\bob-tray.exe`, not a vendor exe; the running tray keeps the held image until `Start-BobTray.ps1 -ForceNew`.
<!-- harvest-lessons-eof -->
