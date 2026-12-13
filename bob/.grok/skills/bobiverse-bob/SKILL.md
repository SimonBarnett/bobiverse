---
name: bobiverse-bob
description: >
  Use and maintain the ircBob ear, tray and shop on a fleet box. Architecture, paths, channels, config, logs, tray, install/upgrade/hotpatch. Use in <ai root>\bob or for the Bob service, tray restart, ear debugging, SASL/NickServ, or /bobiverse-bob.
---

# bobiverse-bob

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

`ircBob` runs `Start-Bob.ps1` -> prefer `scripts\bob-ear.exe` (FR #1481 self-contained ear; **FR #7233** always the installed exe when present, never file-mtime vs `bobreport.py`; log `sha256=` / MANIFEST source / VERSION; python only if the exe is missing or `BOB_EAR_PYTHON=1`) else `python -u irc_agent.py` with `--nick Bob-<machine> --home <home> --channel #bobiverse,#wonderland,#<machine> --host <irc host>` (FR #3834). Pack builds the exe via `Build-BobEar.ps1`; `Install-BobEarExe.ps1` swaps it with `.bak` rollback (**FR #12364:** use `Install-BobEarExe.cmd` or `-ExecutionPolicy Bypass -File` on Restricted hosts; never Set-ExecutionPolicy from install). Frozen ears still load install `bobreport.py` via `prefer_install_scripts_path` (FR #6237).

**CI artifacts (FR #7179 / harvest #7185):** `build-bob-ear.yml` and `build-bob-tray.yml` build the checked-out tip on `push` to `main` and on PRs that touch ear/tray sources (path filters, same shape as `build-bob-worker.yml`). Do not hard-pin `behavior_source_sha` in the workflow; provenance records `source_commit` / `workflow_commit`. Include `common/scripts/gitclaim.py` in ear path filters (`irc_agent` imports it). Deploy-pool-monitor hashes are a deploy note, not a CI gate.

**OpenCode Go as SYSTEM (FR #7177 / harvest #7191):** under LocalSystem, resolve the Go key from `BOB_OPENCODE_GO_API_KEY` and `<InstallRoot>\config\opencode-keys` using `BOB_INSTALL_ROOT` or frozen `scripts\bob-ear.exe` parent when env is unset. Empty recognised usage is kind `empty` (failure). Unknown / no-key windows use null `fetched_at`. Preserve NSSM `BOB_OPENCODE_GO_API_KEY` across Install-Bob recreate (never echo). An unreadable `*.apikey` is `key_unreadable`, not `missing_key`.
(NSSM). The ear is the box's presence on IRC: it keeps the shop channel, reports status to the digest, executes `!recycle`
for its own machine, drains `home\outbox.txt`, and hosts the talk seats. The **TipForm tray** is an interactive companion
(not a service, not a `BobFleet-*` task). Digest POSTs need no secret (roster-gated by Jeeves).

**Digest URL (FR #6142):** canonical GET+docs default is `https://bob.ntsa.uk/bob/v1/report`
(`bob/tray/config/bobiverse.json` `reportUrl`; `Get-BobDigestUrl` / tray helpers). IRC `--host` stays
`irc.ntsa.uk`. POST selectors (`Get-BobDigestReportUrl`) use config/env only --- they do not invent a live host.
Assert: `Assert-BobDigestWebhookLocal.ps1 -ExpectedReportUrl https://bob.ntsa.uk/bob/v1/report` (+ optional `-CheckPublic` GET).

| Piece | Where |
|---|---|
| Install root | `<ai root>\bob` (`scripts\`, `tools\` TipForm, `src\` BobBridge, `assets\bob-systray.ico`, `config\`, `logs\`, `.grok\skills\`, `PIN.txt`, `VERSION`, **`VISION.md`** for MRB/UAT — FR #1615) |
| Ear home | `<ai root>\bob\home` (LocalSystem) else `~\.bobiverse`; `outbox.txt` (+`.pos`), **`inbound-transcript.log`** (always-on scrubbed PRIVMSG: channel/nick/text, FR #2174), `irc.log` (raw wire only with `BOB_IRC_DEBUG=1`), `nickserv.password`, `accounts.json`, `digest.json` |
| Logs | `<ai root>\bob\logs\stdout.log` / `stderr.log` (rotated `ircBob-*` files) |
| IRC | channels `#bobiverse` + `#wonderland` + `#<machine>` (identical on every box; FR #3834); nick `Bob-<machine>`; SASL user `bob-<machine>`; host passed explicitly with `--host` (Start-Bob `-IrcHost`, default `irc.ntsa.uk`). Workers/seats JOIN the shop only (never `#wonderland`). **DIGEST_ID_FOLD:** `ionos`->`win-mpre8vi4u6u`, `dev1`->`ce-priority-dev1` — never JOIN/`--channel` `#ionos` (harvest #2280 / PR #2279) |
| Config | `config\ergo.password` (server PASS; FR #3904 also resolves sibling `airc`/`jeeves` config and seeds a local copy), `home\nickserv.password` (SASL; upgrade migrates from prior BobHome / `.bobiverse` and fails MSI 1603 if missing), `service.password`/`BOBIVERSE_SERVICE_PASSWORD` (DPAPI logon). NSSM AppStdout/AppStderr -> `logs\stdout.log` / `stderr.log` (FR #3904). |
| Tray | `scripts\Start-BobTray.ps1 -> tools\Start-BobFleetTray.ps1`; HKCU `Run\BobiverseTray`; per-user Startup shortcut; quiet MSI uses the ONLOGON `/IT` task `BobiverseTray`. Autostart/shortcuts/ONLOGON default **`-ForceNew -SkipTidy`** (FR #1636 / harvest #1663): replace the prior tray only; leave seats/Grok Bot running. |
| TipForm **Restart** | Menu label **Restart** -> `Restart-BobTrayWatcher` -> `Start-BobFleetTray -ForceNew` (restarts `ircBob` via `Restart-BobTrayService`, then relaunches tray; **this** path still tidies seats). Ear-only: Start Menu **Restart ircBob** / `scripts\Restart-BobEar.ps1` |
| Agents / CLI seats | Tray **Agents** is **Plan**, **Priority**, **Jeeves**, **Ask**, and **Hours** (FR #8713 / #9640; Ask FR #14538 `vendor\ask\AskAgent.exe`, Hours FR #14415 `vendor\hours\HoursAgent.exe`) — product seats, not shop CLI picks. Shop work: **ircBob cloud seats** (FR #10522) and manual desktop `bob-worker.exe` CLI; no **Workers** submenu and no OpenCode keys UI (FR **#11393**); `!startworker` queue still refuses desktop-cli `mode=agent` (FR #11451). **Plan** is one click (vendored `plan\PlanAgent.exe` from skills-visionary, FR #8833/#9354). Menu: `bob-tray.exe` (`BobTray.cs`). Shop guide: `bobiverse-bob-worker`; ear: `docs/bob-ear.md`; Plan pointer `bob/agents/plan/README.md` |

| Start Menu | ONE all-users folder `Bobiverse`: Bobiverse Tray, Restart ircBob (ear-only via `Restart-BobEar.ps1`), Bob Services, Logs, Skill books, Agent guide (all systray icon) |

- **MSI Install-Bob tray (FR #3987 / PR #3993):** during RunInstall, Start-Service ircBob (WaitForStatus 60s soft-fail) runs **before** live TipForm launch; Install-Bob sets `BOBIVERSE_NO_SERVICE_RESTART=1` and interactive `Start-BobTray -SkipServiceRestart` so `Restart-BobTrayService` cannot race the CA. `Invoke-BobTrayServiceControl` skips `START_PENDING`/`STOP_PENDING`. Persistent Startup/HKCU shortcuts may still restart ircBob on logon (intentional).
- **Invoke-Grok temp (FR #7840):** delete the `bob-grok-<guid>` stdout directory in `finally`, including when the process start throws. On the next call, prune empty `bob-grok-<32 hex>` directories older than one hour. Leave `bob-grok-session` and any directory that still has files. Do not park this under harvest/SKILL.md (moved from tip #7862).

## Digest fuel publish (FR #6141..#6150 / FR-010)

Ear-owned fleet fuel merges POST to `https://bob.ntsa.uk/bob/v1/report` via `bobreport.publish_local_peer_fuel` (fingerprint change or heartbeat). TipForm/Status **paint only** (Watch-BobTray does not POST fuel unless capture / `-PostDigestWebhook`).

- **Host:** digest GET/docs default `https://bob.ntsa.uk/bob/v1/report` (FR #6142). IRC `--host` stays `irc.ntsa.uk`.
- **FR #13571 / harvest in_ens_24252b85e13b (net8 ear xAI weekly as LocalSystem):** frozen `bob-ear.exe` must resolve `auth.json` like python `xai_weekly_auth_path` (`common/scripts/bobreport.py`): explicit `BOB_GROK_AUTH_PATH` / `GROK_AUTH_PATH`, then interactive `Users\<seat>\.grok\auth.json` (LastLoggedOnSAMUser, Administrator, seat home; skip paths under `systemprofile`), then `<InstallRoot>\run\grok-auth-path.txt`, then service-home. `File.Exists` as LocalSystem is false when DACL denies SYSTEM — still attempt the stamped path (SeBackupPrivilege + BackupRead for user-only ACL). `FileNotFoundException` subclasses `IOException`; rethrow before mapping generic `IOException` to auth-unreadable. Ship the UTF-16 literal `grok-auth-path.txt` resource in the net8 binary before install swaps the dll. Until the weekly fuel POST succeeds (HTTP 204), digest can keep `online=false` even when `worker_list` shows seats. See `docs/bob-ear.md` (FR #7176). Do not park this playbook under `harvest/SKILL.md`.
- **FR #7365:** log `xai_attempt=ok` only after applying a live weekly reading; stamp `fetched_at` to the fetch clock and write the peer in the same publish. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #7368).
- **OpenCode ids (FR #7366 / #7402):** Jeeves `fleet_pools` owns OpenCode Go / Copilot. Ear merge strips `opencode-free` / `opencode-go` from `machines.<id>.pcent`. Tests must assert those keys absent, not still `== 100`. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #7406).
- **FR #7017:** OpenCode free is catalogue availability, not a quota. Never paint the free row, bar, or summary bit on hover / TipForm / Status (100, null, 0, or stale). Keep Go rolling / weekly / monthly. Do not change fuel detection or `free_model_ids` (dispatch may still use free models).
- **Copilot (FR #7178 / FR #7371):** Jeeves fleet `GET /copilot_internal/user`. Premium `remaining=0` and `overage_permitted=false` is used-up (exhausted / 0% left) even when GitHub sets `unlimited=true` and `percent_remaining=100`. Genuine unlimited keeps `overage_permitted=true`. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #7375).
- **Copilot freshness (FR #6317):** do not treat a genuine unlimited pool as exhausted-until-reset. Age it by fetched_at. Used-up quota (remaining 0 and overage_permitted false) still holds until reset. Do not park this playbook under harvest/SKILL.md (moved from tip #7847).
- **Logos:** Bobiverse-owned badges under `bob/tray/assets/fuel-logos/` (`Get-BobTrayFuelLogoImage` / Status `FuelLogo`); text fallback `Cu` / `xAI` / `OC` / `Gh` when an asset is missing (FR #6149). See that folder `LICENSE.md`.
- **cursor_known:** when a merge payload includes `cursor_known` (mirrors `weekly_known` on peers that set it), false clears Cursor label/pcent/pools (FR #6144). The Python ear `build_peer_fuel_merge_payload` path does not yet emit the flag; chair clearing applies when the flag is present.
- **python (FR #7020 / #7022 / #7035):** ear writes `<home>/run/python-status.json` on SYSTEM resolve miss; `publish_local_peer_fuel` attaches `python=missing` or a source tag into the merge payload (never a filesystem path). Successful resolve calls `bobreport.note_python_resolved` so a later fuel merge does not keep stale `python=missing`.
- Park anti-omnibus: `bob/docs/fr/digest-ear-publish/` (Refs to impl issues; docs PRs must not `Closes` sibling impl FRs).

Refs SimonBarnett/bobiverse#6141 #6142 #6143 #6144 #6145 #6146 #6147 #6148 #6149 (impl). This skill section is FR #6150.

## Listen and send (FR #2174)

- **Listen:** `Get-Content <bob home>\inbound-transcript.log -Tail 40` — always-on rotating transcript (`UTC channel nick text`, secrets redacted). Independent of `BOB_IRC_DEBUG`.
- **Send:** append `PRIVMSG <target> :<text>` to `<bob home>\outbox.txt` (UTF-8 no BOM). Same outbox contract on every machine.
- **Worker filter:** `bob-worker` still only injects FROM Jeeves addressed to that seat; other lines remain visible in the transcript.
- **Recovery:** absent `ircBob` -> Install-Bob / Start-Service; stale `irc_listen.py` -> retire and use ircBob; running without transcript -> `Restart-BobEar.ps1` after deploy.

## Roles

- After Jeeves `!register <machine>` the ear is +o in `#<machine>`, +h in `#bobiverse`, and +o in `#wonderland` (Jeeves grants; FR #3834). Agents (`<machine>-<pid>`) JOIN the shop only — never `#wonderland`.
- The ear nick `Bob-<machine>` is ALSO an authorized principal for Jeeves ops commands (`!focus`, `!ignore`, `!sweep`, `!resync`, `!recycle`).
- Product Sync/ff and self-update run on **ircBob start** only; the tray never updates the tree.

## Install, upgrade, rollback, hotpatch

See `bobiverse-fleet-ops`. Bob specifics: hotpatch = back up `<ai root>\bob`, copy changed `scripts\*`, `Restart-Service ircBob` (or
`Restart-BobEar.ps1`, which announces the departure first). Do not kill seats/agents or the tray to apply a patch. `Start-Bob.ps1`
must pass `--host` or the watcher/tray treats the ear as foreign and kills it (restart loop).

## TipForm worker lines (FR #1553 / harvest #1562)

TipForm paints `run/tray-status.json` (`grok[].workers`). Stale `{nick}: {work}` while seats are busy is usually **not** stuck workers.

Common failure chain:

1. BobCallback down (`http://127.0.0.1:7700/bob/v1/report` HTTP 000) so live digest GET fails.
2. `Get-BobTrayHover` hangs on the WinForms poll thread (peer DNS/UNC) so `Write-BobTrayStatusSnapshot` never runs.
3. Digest `worker_list` lags ACC (orphan doing/offered).

Durable rules (code in `BobTrayDialogs.ps1` / `Watch-BobTray.ps1`, PR #1576):
FR #4136 / #4142 / #7508: `Watch-BobTray` writes `engine.alive` after each startworker queue tick; `HealEngine` restarts when that stamp is stale (>120s) even if the process is still alive; ear NACKs `engine_stale` when `tray.alive` is fresh but `engine.alive` is not. **FR #7508:** leftover stamps older than `engineStartedUtc` become stale after `ColdStartGraceSeconds` (60) so HealEngine retries; `StartEngine` logs every launch attempt; `Reload` ignores pre-start `tray-status.json` and tips `Bob: engine down` (never frozen pools). Needs rebuilt `bob-tray.exe` + tip ear. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #7516).


- Never let `Get-BobTrayHover` block TipForm worker refresh.
- **FR #9178:** after explorer recycle, stale `iconRect` can park tip/menu off-screen (`tip show ok` but invisible). Drop iconRect outside WorkingArea (`cursor-stale-icon`); TipOnScreenCheck + TipRelocateCursor; MenuForceShowAtCursor; Write-BobTrayUiDiag on MouseDown / MenuOpened / after-tip-show.
- Stale `working_on` after DONE with empty queue `accepted` can trip `seats_stuck_doing` (harvest #1712) — false busy; next digest POST clears it.
- `Sync-BobTrayStatusWorkersFromDigest` — report/digest-only sync (bounded timeout) rewrites `grok[].workers` without calling hover.
- Call sync **before** `Update-Hover` on each poll; keep a **non-UI** timer (~10s, `SynchronizingObject=$null`) so worker lines keep moving while hover is stuck.
- When BobCallback is down, still prefer local chair files (`digest.json` + queue ACC) over a hung hover path.
- NAK busy after DONE: digest `machines.workers` map can stay `running`/`working_on` while `worker_list` is idle (harvest #1715); clear both maps → product FR #1714.
- Empty TipForm while digest has activity: peer merge must roll `working_on` from `worker_list` (PR #1495); nick-map/digest readers must accept `.work` / `.job` / `.working_on` (PR #1555).

Troubleshoot: compare TipForm vs `Invoke-JeevesMonitorCheck -Check stuck_accepted` / queue ACC; heal BobCallback with `Start-BobCallbackSupervised.ps1` (single owner). See `bobiverse-bob-troubleshooting`.

## Do not

- Self-REGISTER the shop with ChanServ (Jeeves `!register` only); mint a fresh NickServ GUID for a registered `bob-*` account.
- Double-start the ear when `ircBob` is Running; kill broad `powershell.exe`/`python.exe`; stamp UAT; invent an Ergo PASS.

- tray: FR #7508 EngineAliveStamp leftover must become stale after ColdStartGraceSeconds (60); StartEngine must log engine-launch miss/fail; Reload must ignore snap mtime before engineStartedUtc and tip Bob: engine down. Do not park this playbook under `harvest/SKILL.md` (moved from harvest tip #7516).
- tray: FR #4142 headless engine UI-thread spin --- skip TipForm/Update-Hover UI and NotifyIcon flash/pulse when BOB_TRAY_ENGINE=1; poll re-entrancy Stop/Start + tick-slow logs (>2s); Write-BobIrcStatus on ThreadPool digest timer; engine.alive watchdog (#4136) remains the band-aid for hung ticks
- tray: FR #5032 trayDigestTimer Action must re-dot BobTrayDialogs (and load Write-BobIrcStatus via Get-BobIrc/Common) each tick like trayWorkerSyncTimer, or the engine-mode digest heartbeat never runs and peer weekly freezes; post_digest_out_of_fuel must include weekly=0 and log failures so a seat 402 paints 0% on peers; paint peer fuel older than the heartbeat window (or missing lastSeen) as [stale], never as a confident live %.
- tray: FR #9198 trayDigestTimer Action runspace has no parent BobBridge — Import-Module BobBridge.psd1 when Get-ThisMachineId or Write-BobIrcStatus is missing (same pattern as trayHoverTimer). Dotting Get-BobIrc alone defines Write-BobIrcStatus but not Get-ThisMachineId; bare Get-ThisMachineId then CommandNotFound -> runtime_failure intake at trayDigestTimer.Write-BobIrcStatus. Soft-fail Get-ThisMachineId inside Write-BobIrcStatus as defense in depth.
- tray: FR #5688 Write-BobIrcStatus digest `running`/`jobs`/`repo` count only fleet-backed live grok (`fleetSeat` via bob-worker parent chain). Ignore user-hosted grok (e.g. PriorityAgent.exe) so empty lanes do not publish cwd as repo.
- tray: when retargeting Copilot/agent-start format, update Watch-BobTray unknown placeholder + refresh-unknown detection to fuel_state=unknown (empty reason alone collides with FR #6301 empty-reason contract). Do not park this playbook under `harvest/SKILL.md` (move/fold here).
- TipForm: Non-empty SettingSpec.choices on a non-bool setting render a select; a value outside the list is an extra selected option; bools stay checkboxes; do not invent SCHEMA choices for paths URLs or seconds. Do not park this playbook under harvest/SKILL.md (move/fold here).
- Tray FR #7300: footer SHA lives in Watch-BobTray AND BobDialogsCommon.DeployedSourceShortSha; changing only Python/Watch leaves Status/About on root MANIFEST (exe/scripts dual). Prefer tools/MANIFEST for both. Do not park under harvest/SKILL.md (moved from tip #7314; product tip #7311).
- WinPS 5.1 under pwsh 7 (FR #7315 / PR #7318): never inherit pwsh 7 PSModulePath into powershell.exe; use winps51.env_for_powershell_exe (pin C:\Windows\System32\WindowsPowerShell\v1.0\Modules) or Get-FileHash is CommandNotFound. Do not park under harvest/SKILL.md (moved from tip #7319).
- Tray FR #7299: Format-BobTrayStaleToken is exactly [stale] in red (248,81,73). Format-BobTrayXaiWeeklyRow must treat missing fetched_at as stale (last % + [stale], never default fresh=true); machine UsageRow needs HeadingColor. Do not park under harvest/SKILL.md (moved from tip #7310; product tip #7305).
- Tray FR #6285 / #7498: a stale xAI weekly row keeps the last percent in the heading and sets bar_pct null so the bar stays empty. A fresh row still fills the bar. Do not park under harvest/SKILL.md (moved from tip #7845).
- Tray FR #7378: paint only the [stale] token red (`Add-BobTrayUsageRow` / BobStatus `DrawHeadingWithStaleToken`); never whole-heading `HeadingColor`/`r.Red` or OpenCode rows stay uncoloured. Do not park under harvest/SKILL.md (moved from tip #7388).
- FR #7366 / #7402: after fleet OpenCode is stripped from machine rows, tests must assert `opencode-free` absent (never still equal to 100). Do not park under harvest/SKILL.md (moved from tip #7406).

## Harvested lessons (intake)

<!-- harvest-tip:intake-in_ens_3895617d75ae -->
- Replacing assets/plan-gantt.ico is invisible until Watch-BobTray rebuilds the menu. Recycle with Start-BobTray.ps1 -ForceNew -SkipTidy -SkipServiceRestart so ircBob and worker seats stay up. FR #9205 may leave bob-tray.exe running when it parents TipForm seats; the watcher still logs Plan: GANTT icon from assets/plan-gantt.ico. The skills-visionary plan-v GitHub release does not attach the ico; take it from the tag tree.
- Do not park this playbook under harvest/SKILL.md (moved from harvest tip #10458).
- When flamingo seat is idle but chair offered_to is set, file tray agent-watcher dispatch delivery under BOB-TRAY-UI digest (#9259 / #9403); pair with chair offered_to ghost (#9402).
- Redqueen tray test-install: Install-BobTrayRedqueen.ps1 -WorkflowRunId <green> -Install. Pair with hash-verified bob-worker (#9547 dispatch NACK) + bob-ear; stop ircBob before ear exe swap. Existing seats keep prior bob-worker run-copy until !recycleseat/new Agents click.
<!-- harvest-tip:intake-in_ens_7f7900936345 -->
- Tray hover: Job Start and Job End stamp work_since on the digest worker row. Format-BobTrayWorkerLine shows that age as Nm on the worker line. Do not print the word progress on the tray line. Do not park this playbook under harvest/SKILL.md (MRB #11060).
<!-- harvest-tip:intake-in_a397f047e13a472e -->
- FR #12477: billing 401 after an unexpired xAI bearer, a cursor-only auth slot, or a fresh `session.json` / `active_sessions.json` beside auth.json maps to `billing-unauthorized` (no `error_action` sign-in line). True `grok-login-expired` remains when OAuth refresh is rejected on an expired access token.
<!-- harvest-tip:intake-in_ens_24252b85e13b -->
- Net8 LocalSystem weekly digest: mirror python `xai_weekly_auth_path` (stamped `run/grok-auth-path.txt` after interactive resolve; never skip stamped paths on false `File.Exists`; BackupRead for user-only ACL; weekly POST 204 before `online=true`). Do not park this playbook under `harvest/SKILL.md` (harvest #13571).
<!-- harvest-tip:intake-in_13d152152c3e46ea -->
- Public Bob screenshots live in jeeves/www/irc-ntsa/docs/bob and are served from the chair inetpub docs/bob tree. Merging git does not update the live page until index.html, pool-usage.png, and weights-form.png are copied there.
<!-- harvest-tip:intake-in_fc1dec5d0d7f4f87 -->
- Do not regenerate jeeves/www/irc-ntsa/docs/webhooks with gen_bob_webhook_docs_html.py when the pages carry hand-written intros. Patch the verb badges in place. A full regenerate drops those intros and the builds write examples.
<!-- harvest-lessons-eof -->
