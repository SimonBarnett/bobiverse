# AGENTS - bob (bobiverse)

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

Product tree: `<ai root>\bob`. Services: **ircBob** (ear nick `Bob-<machine>`) + the TipForm tray companion. This file is also shipped as `CLAUDE.md`, `GROK.md` and
`.cursor/rules/bobiverse-bob.mdc` so any agent (Grok, Claude, Cursor, ...) started in this directory has the same briefing.

## What you are looking at

The Bob ear is this box's presence on IRC (`#bobiverse` + `#wonderland` + `#<machine>`; FR #3834): shop channel, digest reports, local `!recycle`, outbox PRIVMSGs, talk seats. Workers/seats stay shop-only. It is also an authorized principal for Jeeves ops commands. The tray is an interactive companion, not a service.

## Read first (in this order)

- `.grok/skills/bobiverse-bob/SKILL.md` - architecture, paths, config, tray, install/hotpatch
- `.grok/skills/bobiverse-bob-commands/SKILL.md` - what the ear handles; typing as the ear via outbox.txt
- `.grok/skills/bobiverse-bob-troubleshooting/SKILL.md` - restart loops (--host), SASL, outbox BOM, tray
- `.grok/skills/bobiverse-bob-worker/SKILL.md` - shop seats: cloud (ear) and manual desktop CLI `bob-worker.exe` (tray refuses desktop-cli starts); Grok > Cursor > OpenCode > key prompt when desktop CLI runs, ONE window, `!bored`, IRC relay, IRC-loss exit, hang restarts, logs
- `.grok/skills/bobiverse-bob-job-irc/SKILL.md` (+ `-fr`, `-mrb`, `-uat`) - exact ACK / DONE / NACK / GIVEUP lines and the FR / MRB / UAT job processes (with diagrams) a worker follows. MRB seats follow assign-line `coderabbit=`/`review=` stamps (FR #5317/#5865): light triage only when `coderabbit=ready` and `review=light`; full review otherwise (including sensitive paths); then vision/tests/docs.
- `agents/plan/README.md` - Plan agent moved to https://github.com/SimonBarnett/skills-visionary (FR #8833); MSI vendors `plan\PlanAgent.exe`
- `.grok/skills/bobiverse-fleet-ops/SKILL.md` - shared health checks, hotpatch, rollback, privilege rules, tests
- `.grok/skills/harvest/SKILL.md` - harvest + intake

Docs in `docs\`:
- `bob-ear.md` (channels, homes, recycle, talk seats), `post-install.md` (secrets, ObjectName, tray/digest), `jeeves-commands.md` is on the Jeeves box

## Shop worker seats vs tray Agents (FR #11364 / #11451)

- **Shop FR/MRB/UAT seats** on fleet boxes are primarily **ircBob cloud shop seats** (`{machine}-cloud*`, FR #10522). Desktop `bob-worker.exe --mode agent` is **manual CLI** (operator command line) or legacy paths the tray now **refuses** (`mode=agent` desktop-cli, FR #11451) — including the ear's `!startworker` queue into `Start-BobTrayWorkerExe` (tray refuses before copy/start). Queuing `!startworker` is not a started desktop seat when the tray refuses. Each successful desktop start is a **NEW** agent — never `--resume`/`--continue`.
- **Automatic** order when desktop CLI runs: Grok, then Cursor, then OpenCode (FR #3997 / #6120). Explicit `--agent grok|cursor|opencode` refuses when that CLI or fuel is missing instead of substituting another agent.
- Shop worker CWD is `<ai root>\bob\worker` (this file + skills). Full guide: `bobiverse-bob-worker`; cloud and ear paths in `docs/bob-ear.md`.
- **Tray Agents** submenu is **Plan**, **Priority**, **Jeeves**, **Ask**, and **Hours** (FR #8713 / #9640; Ask FR #14538, Hours FR #14415) — product seats, not shop CLI picks. **No Workers submenu** and **no OpenCode keys button** on the tray (FR **#11393**). Plan CWD is `<ai root>\bob\plan` with vendored `PlanAgent.exe` from skills-visionary (FR #8833 / #9354); Ask/Hours launch vendored `vendor\ask\AskAgent.exe` and `vendor\hours\HoursAgent.exe`; pointer `agents/plan/README.md`.

## Hard rules (CAST IRON)

- **Hotpatch safely**: back up the install tree first; copy only the changed files; restart ONLY this product's service;
  never touch Ergo (`<ai root>\ergo`, `ircd.yaml`) or `BobIrcd`; never kill or disturb seats/agents/tray; never print or
  commit secrets (`*.password`, `github.token`, `identity.json`, oper cred, NickServ GUIDs); PowerShell only on Windows
  (never wrap in `powershell -Command`). Full procedure: `bobiverse-fleet-ops`.
- **Machine ids** are lowercase sanitized hostnames (`<machine>`): shop `#<machine>`, ear `Bob-<machine>`, console `<machine>_console`.
- **Do not** rebuild, release, bump `VERSION` or merge unless the owner says so; do not stamp UAT; do not invent an Ergo PASS.
- **Always finish with the harvest step** (rule above) - file every issue/FR/bug and every learned playbook.

## Common ops

```powershell
Get-Service ircBob
Get-Content <ai root>\bob\logs\stdout.log -Tail 40
.\scripts\Restart-BobEar.ps1                 # ear-only: announce departure, restart ircBob (TipForm Restart uses Start-BobFleetTray -ForceNew)
.\scripts\Assert-BobDigestWebhookLocal.ps1 -InstallRoot <ai root>\bob
.\scripts\Invoke-BobiverseHarvest.ps1 -Summary '...' -Lesson '...'   # end of every session
```



## Recipe machine BUILD setup (flamingo) --- FR #6492

Before the first live `!build` on the recipe machine (bobiverse: **flamingo**), provision the SYSTEM `ircBob` service. `!build preflight <owner/repo>` (or `python common/scripts/run_bobiverse_build.py --preflight --repo <owner/repo>`) checks each item without building and prints one `build preflight: <name>=ok|missing ...` line per check (never the token value).

| Setup item | What to provision | Preflight check |
|---|---|---|
| Runner Python | NSSM `AppEnvironmentExtra` `BOBIVERSE_PYTHON=<full path to python.exe>` (SYSTEM has no user PATH) | `runner_python` --- resolved `BOBIVERSE_PYTHON` / interpreter path |
| Runner imports | PyYAML installed into that interpreter (`pip install pyyaml`) so YAML `.bobiverse/build.yml` parses | `runner_imports` --- required import list (includes `yaml`) |
| Suite Python on PATH | Put `Python312` and `Scripts` on the ircBob service PATH so suite cmds that start with bare `python` resolve | `suite_python` --- `python` via PATH |
| GitHub token | `<ai root>\bob\config\github.token` (one line), ACL readable by **SYSTEM** and **Administrators** only; or `GH_TOKEN` on the service | `github_token` --- source tag only (`file:...` / `env:GH_TOKEN`), never the value |

Also checked: `recipe` (parse `.bobiverse/build.yml`), `work_dir` / `cache_dir` (creatable under `BOBIVERSE_BUILD_WORK(_DIR)` or ProgramData Bobiverse build-work; FR #6655 also checks `work_dir_free`), `pack_tools` (`powershell` + `gh` on PATH).

Exit 0 only when every item is ok; otherwise non-zero with the missing item named.

## Do not

- Self-REGISTER the shop with ChanServ (Jeeves `!register` only); mint a fresh NickServ GUID for a registered `bob-*` account
- Start the tray with `Start-Process` from an agent shell (use `Start-BobTray.ps1`); stamp UAT or invent an Ergo PASS


## Install dir = git work tree (t781u/t782u)

`<ai root>\bob` is a sparse git work tree of the bobiverse repo holding only `bob/` + `common/`. Every service start runs Sync-BobiverseFromRepo and Update-BobiverseService out of process with a hard timeout (FR #9508 / PR #9510: default 90s via `BOB_START_SYNC_TIMEOUT_SEC`, clamped 15-300) so a hung git fetch cannot block bob-ear under nssm; on timeout or nonzero exit Start-Bob WARNs and proceeds to bob-ear. Sync is ff-only while on `main`, never touching your edits/commits/branches. Flat runtime files are recomposed from the tree. You can: file intake issues (`scripts\Report-BobiverseIntakeIssue.ps1`), work on the repo right here (`git switch -c fix/x`, edit `bob\...` / `common\...`, commit, `git push -u origin fix/x`, PR) and new commits on `main` arrive on the next service restart. Edit the tracked folders, not the flat copies. Opt out of both sync and self-update: `BOBIVERSE_NO_UPDATE=1`, `home\no-update.guard` / install-root guard, bridge `seat_target=0`, or `run\startworker\empty-online.disabled` (see `Get-BobiverseNoUpdateReason` in `common\scripts\Bobiverse-Common.ps1`, FR #10581). Details: README "The install dir is a git work tree".