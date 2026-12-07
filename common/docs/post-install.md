# Post-install notes (bobiverse MSI)

## After `msiexec /i *-*.msi`
0. **Where is `<ai root>`?** For **bob/jeeves** MSIs it is the `<drive>:\ai` found on the fixed disks (env `BOB_AI_ROOT` / `msiexec ... AIROOT=D:\ai` override), `<SystemDrive>:\ai` only when no fixed disk has one. See README "The `<drive>:\ai` root". Never assume `C:\ai`. **airc MSI (FR #10030)** installs into the **MSI folder** by default instead.

0b. **UI msiexec verbose log (FR #2564) — required for 1603 triage**  
   Always pass `/l*v` to a known path under ProgramData when running a UI or elevated double-click install:

   ```text
   msiexec /i bob-0.1.24.msi /l*v "%ProgramData%\Bobiverse\logs\msi-bob-0124.log"
   ```

   **airc drop-folder (FR #10030):** copy `airc-*.msi` into a folder; that folder becomes the install root on a **true** fresh install (not `<ai root>\airc`). **MajorUpgrade** skips `FindAircInstallDir` when `WIX_UPGRADE_DETECTED` is set so fleet upgrades keep the registered `INSTALLDIR` (e.g. `<ai root>\airc`; FR #14040). Default verbose log beside the MSI:

   ```text
   msiexec /i D:\drop\airc-0.1.24.msi /qn /l*v "D:\drop\airc-install.log"
   ```

   Custom-action / file-in-use detail for exit **1603** lives in that log. Independently, `Install-*.ps1` also appends to `%ProgramData%\Bobiverse\logs\install-<product>.log` (and `recover-<product>.log` on rollback).  
   **Prefer sanctioned self-update** (`Restart-Service` ircBob/Airc so `Update-BobiverseService` Apply runs) over a parallel UI msiexec while Apply holds `Global\bobiverse-update-msi`. A failed UI upgrade schedules a WiX **rollback** CA that best-effort `Start-Service`s the product service so seats are not left wiped.

1. **ObjectName password (ircBob / ircJeeves)**  
   Services must run as the fleet **user** (DPAPI), not LocalSystem.  
   - Interactive `Install-*.ps1 -PromptServicePassword` prompts for the Windows password.  
   - Silent / MSI `/qn`: set machine env `BOBIVERSE_SERVICE_PASSWORD` before install, **or** drop `<ai root>\<product>\config\service.password` (one line), **or** run Desktop **Complete bobiverse service logon**.  
   - Quiet MSI never calls `Get-Credential` (issue #6).  
   - Password is saved as DPAPI `config\service.cred` for reinstalls.

2. **Ergo server PASS**  
   **FR #4216 (airc):** airc release MSIs **embed** `config\ergo.password` (pack requires `AIRC_PACK_ERGO_PASSWORD` / packer `~\.grok\ergo\connect.password` / repo `config\ergo.password`). `Install-Airc` fails closed if the file is still missing after layout.  
   **Issue #4 (bob / jeeves):** public bob and jeeves MSIs **do not** embed the Ergo PASS. Before `msiexec`, place one line at `<ai root>\<product>\config\ergo.password` or `~\.grok\ergo\connect.password`, or use `BOB_IRC_PASSWORD` / `-ErgoPasswordFile` (FR #3756). Private/offline packs may use `Pack-BobiverseRelease.ps1 -EmbedErgoPassword`.  
   **FR #3904:** bob also resolves a sibling `<ai root>\airc\config\ergo.password` or `<ai root>\jeeves\config\ergo.password` and seeds a local copy under `<ai root>\bob\config\` when found.

3. **NickServ / SASL (Bob ear)**  
   Reserved `Bob-*` / `bob-*` nicks need SASL (issue #8 / #11).  
   `Start-Bob.ps1` loads `home\nickserv.password` into `BOB_IRC_SASL_USER=bob-{machine}` + `BOB_IRC_SASL_PASSWORD`.  
   When those env vars are set, `irc_agent` authenticates **before** NICK so Ergo accepts the reserved nick.  
   Do **not** mint a fresh GUID for an account that already exists on the network — restore the real password or oper-`SAREGISTER` / `RESETPASS`.  
   **FR #3904:** an upgrade migrates `nickserv.password` from the prior BobHome / `%USERPROFILE%\.bobiverse` / `Administrator\.bobiverse` into `<ai root>\bob\home` and **fails the MSI (1603)** if it cannot.  
   If stdout shows `INFO no-sasl reason=…`, `INFO NICKNAME_RESERVED`, or abort `NICKNAME_RESERVED`, fix NickServ credentials — not `!register` (that is ChanServ shops).  
   Fleet `Bob-*` ears no longer silently fall back to `Bob-…_l`. A `NICKNAME_RESERVED` stall is logged (FR #3904 / #5352, not a crash hook) and is visible in `<ai root>\bob\logs\stdout.log` (NSSM AppStdout is set by Install-Bob).

4. **LocalSystem fallback**  
   If ObjectName stays LocalSystem, NSSM **omits** `-BobHome` so `Start-Bob` uses `<ai root>\bob\home` (issue #7). Prefer completing service logon.

5. **Self-copy**  
   MSI already stages `<ai root>\<product>`. Install scripts skip copying onto themselves (issue #2).

6. **Ear CLI**  
   `Start-Bob.ps1` uses `--channel "#bobiverse,#wonderland,#<machine>"` (issue #3 / FR #3834).

7. **Python deps**  
   Install runs `pip install cryptography` into the selected Python.

8. **Airc shop channel**  
   With `shop-mode=auto`, Airc probes ChanServ `INFO #{machine}`. Ergo replies `Channel #x is registered` â€” that counts as registered (join `#{machine}` as `{machine}_console`).

8b. **Airc ConsoleHome under quiet MSI / LocalSystem**  
   Quiet MSI runs install as LocalSystem. Do **not** use `C:\Users\Default\.airc` â€” that orphans the NickServ GUID from the Admin home and leaves `{machine}_console` reserved with a password the service no longer has (`sasl-fail 904` / `433` loop).  
   `Install-Airc` prefers `C:\Users\Administrator\.airc` when present, else `<ai root>\airc\home`.  
   `Start-AircConsole` / `airc_console_service.py` default **SASL on** so reserved `{machine}_console` authenticates before NICK.

8c. **Reclaim `{machine}_console` after a wrong GUID (oper)**  
   If the service log shows `sasl-fail 904` then `nick-in-use 433` for `{machine}_console`:
   1. Read the GUID on the box: `Get-Content C:\Users\Administrator\.airc\console.password` (or `<ai root>\airc\home\console.password`).
   2. As an Ergo oper with `accreg`: `/OPER â€¦` then `/msg NickServ PASSWD {machine}_console <guid>`.
   3. `Restart-Service Airc` and confirm `joined #{machine} as {machine}_console` without a `433` loop.  
   `ERASE` also works (`/msg NickServ ERASE {machine}_console` then confirm with the code) but requires the same oper cap; without `/OPER`, NickServ replies `Command restricted` (easy to miss in Halloy Notices).
   **FR #4388:** tip airc does this reclaim automatically once when SASL 904 heal finds no alternate GUID, using `<ai root>\airc\config\oper.cred`, sibling `jeeves\config\oper.cred`, `BOB_OPER_FILE` / `BOB_OPER_PASSWORD`, or a discovered `ergo-oper*.txt`. Provision oper credentials on fleet boxes that need unattended reclaim; otherwise the manual steps above still apply.

9. **Bootstrap tools (issue #10 / FR #1825)**  
   Quiet MSI runs install as LocalSystem. `Install-BootstrapTools.ps1` resolves well-known per-user paths for `gh` / Python / Node before winget. Node prefers a pinned **nodejs.org** x64 MSI (`ALLUSERS=1`) because per-user WindowsApps `winget` is unusable under SYSTEM. Missing `gh` / `git` / `python` / `node` soft-fail with `WARN tool-missing …` so the product MSI does not 1603; install machine-wide prerequisites afterward if a tool is required at runtime. Optional **.NET 8 SDK** (`Microsoft.DotNet.SDK.8`, FR #10716 / FR #11226) is the same soft-fail pattern when AgentIrc or jeeves-mcp launcher `dotnet test` is needed on a cloud MRB seat (pytest CI pins apply when the SDK is absent).

10. **Airc vs airc-console UpgradeCode (issue #12)**  
    bobiverse `airc` MSI uses UpgradeCode `B7E3C9A1-4F2D-4E8B-9C11-A1BC00A1C001`, distinct from agentic_irc `airc-console`. They can coexist (`<ai root>\airc` / service `Airc` vs `<ai root>\airc-console` / `AircConsole`). Prefer one console per box.

## Verify Bob

```powershell
Get-Service ircBob
Get-Content <ai root>\bob\logs\stdout.log -Tail 40
# or:
Get-Content <ai root>\bob\home\irc.log -Tail 40 -ErrorAction SilentlyContinue
Get-Content $env:USERPROFILE\.bobiverse\irc.log -Tail 40 -ErrorAction SilentlyContinue
```

Expect:

- `INFO SASL user=bob-<machine> from …\nickserv.password` (when file present)
- `INFO connecting irc.ntsa.uk:6697`
- `INFO joined #bobiverse,#wonderland,#<machine> as Bob-<machine>` (FR #3834)
- NSSM AppStdout/AppStderr under `<ai root>\bob\logs\` (FR #3904; default since Install-Bob)

If you see `INFO no-sasl` then `INFO NICKNAME_RESERVED` / `NO 001`, fix NickServ SASL credentials before retrying. Check `logs\stdout.log` first — the failure used to be invisible when AppStdout was unset (FR #3904).

## Verify Airc

Remote control protocol (current + FR): [airc-remote-control.md](./airc-remote-control.md).

```powershell
Get-Service Airc,AircConsole
# NSSM AppStdout path, or:
Get-Content $env:USERPROFILE\.airc\*.log -Tail 40 -ErrorAction SilentlyContinue
```

Expect `chanserv-info status=registered` and `joined #<machine> as <machine>_console` when the shop is ChanServ-registered.

`Install-Airc` **removes** leftover agentic_irc `AircConsole` from the SCM so only bobiverse `Airc` remains (on-disk `<ai root>\airc-console` tree may remain).

## Verify Jeeves (Ergo host = walrus)

**Live Ergo + ircJeeves host is walrus.** ionos is deprecated for chair/IRCd.


```powershell
Get-Service ircJeeves,BobJeeves,BobIrcd
Get-Content <ai root>\jeeves\logs\stdout.log -Tail 40 -ErrorAction SilentlyContinue
Get-Content <ai root>\jeeves\logs\stderr.log -Tail 40 -ErrorAction SilentlyContinue
Get-Content $env:USERPROFILE\.jeeves\irc.log -Tail 40 -ErrorAction SilentlyContinue
```

Expect:

- Legacy **`BobJeeves` absent** from SCM (Install-Jeeves removes it â€” both chairs fight for nick `Jeeves`; `<ai root>\ergo` tree may remain)
- `ircJeeves` Running; ObjectName = fleet user when `service.password` / `BOBIVERSE_SERVICE_PASSWORD` was supplied
- Log: `joined #bobiverse,#â€¦ as Jeeves`
- Scheduled task **`BobAutoFocus` absent** (FR #3190): the interim ops `auto-focus.py` PT2M per-item `!focus` spammer is retired. Post-upgrade restarts only `BobCallback` / `BobAutoFeed`; leftovers are unregistered via `Unregister-BobAutoFocus.ps1`. Use repo-level `!focus <Owner/repo>` only.
- **Skill-dag MCP (FR #9136):** `<InstallRoot>\scripts\skill_dag_mcp.py` (+ index/bound) present; `<InstallRoot>\.cursor\mcp.json` points at that script with `--root <InstallRoot>\.grok\skills` (never `C:\ai\bob\...`). Smoke: `python <InstallRoot>\scripts\skill_dag_mcp.py --root <InstallRoot>\.grok\skills --once status` returns `node_count>0` when skills are installed.

### LocalSystem / DPAPI pitfalls

Quiet MSI runs as LocalSystem. If ObjectName stays LocalSystem:

- Do **not** use `C:\Users\Default\.jeeves` (Install-Jeeves avoids Default; prefers Admin chair or `<ai root>\jeeves\home-jeeves`).
- Admin-sealed `identity.json` cannot be opened â†’ `CryptUnprotectData failed` crash-loop.
  - Fix properly: `Complete-BobiverseServiceLogon.ps1 -Product jeeves` with `<ai root>\jeeves\config\service.password`.
  - Interim: rename `identity.json` â†’ `identity.json.admin-dpapi.bak` so LocalSystem mints a fresh identity (SEAL key changes).

Never pass unquoted `#channel` in PowerShell AppParameters / one-liners â€” `#` starts a comment. `Start-Jeeves` omits `--channel`; `irc_agent --chair` defaults the seed channel.

### Remote ops via airc

From a fleet bob ear outbox (UTF-8 no BOM):

```text
PRIVMSG {machine}_console :sc query ircJeeves
```

Keep commands short; stage longer fixes with `irm` + `powershell -File`.

## Tray (ircBob companion TipForm)

From **0.1.7** the bob MSI ships the full TipForm systray (`tools\Watch-BobTray.ps1` + BobBridge under `<ai root>\bob`), launched by `scripts\Start-BobTray.ps1` → `tools\Start-BobFleetTray.ps1` as an **interactive companion** to the `ircBob` Windows service (Desktop / Start Menu / per-user Startup + HKCU `Run\BobiverseTray`). It is **not** a `BobFleet-*` scheduled task — disable any leftover `BobFleet-<MachineId>` task after upgrade.

From FR #1636 / #1642: ONLOGON `BobiverseTray` and Start Menu / Startup shortcuts use `-ForceNew -SkipTidy` (replace prior tray only; seats stay up). TipForm **Restart** still tidies. Lifecycle lines append to `%LOCALAPPDATA%\Bobiverse\tray-lifecycle.log`. Scheduled task `BobiverseTrayWatchdog` runs `Ensure-BobTrayRunning.ps1` every minute and relaunches with `-ForceNew -SkipTidy` after unexpected tray death; intentional TipForm **Exit** writes `tray-watchdog.suppress` so the watchdog does not fight the operator. Opt out: `BOBIVERSE_TRAY_WATCHDOG=0`. Re-register with `Start-BobTrayInteractive.ps1 -RegisterOnly` after upgrade. FR #2585: a second `bob-tray.exe` for the same root logs `already-running` (not `unexpected`) so the watchdog/crash hook do not treat a healthy single-instance bail as a crash; rebuild `bob-tray.exe` via `Build-BobDialogs.ps1` after pull. FR #3180 (supersedes FR #2601 auto seat-heal): worker seat starts are **manual only** for the normal case -- tray Agent/Plan click, an explicit `!startworker`, or a human running `bob-worker`. TipForm Watchdog keeps `HealEngine` for the hidden PS engine and may log `seat-exit` / `not restarted` when a seat drops; it does not top up a shop that already has one live agent. **FR #8429 carve-out:** when the live agent-seat union count is 0, seats are not off, no `req-*.json` is pending, and the 60s `empty-fill.txt` stamp has expired, the tray start-worker tick queues up to the hard cap of 2 automatic agent requests (`empty-online fill`). A shop with one live seat is still not auto-healed. `Ensure-BobWorkerSeats.ps1` stays report-only. **FR #9205:** while TipForm is clickfalse-park Watch-only on RedQueen, do not Stop-Process bob-tray (or kill Watch) if that PID parents live OpenCode seats --- strip the staged exe file instead (Ensure uses seat-protect kill). **FR #9142 / #9023 / #9240 / #9346:** create `<ai root>\bob\run\startworker\empty-online.disabled` to stop every tray auto seat-start path without `seat_target=0` (empty-online fill, under-cap fill, `kind=auto` startworker reqs, recycle restore). TipForm Agents / Workers clicks and explicit `!startworker` still work. **FR #9346:** the shared guard is fail-closed (unknown/default/other triggers refuse like auto-start/recycle restore); rebuild `bob-tray.exe` so TipForm shares the gate. An auto attempt while the kill switch is present is refused (`empty-online-disabled` / log `refused: empty-online.disabled blocks auto trigger=...`) and raises a deduplicated intake issue (stamp `unrequested-start.intake`, 6h). When grok weekly remaining is known 0 and OpenCode free is not viable, the tray logs `empty-online skip: no-fuel` instead of writing `kind=auto` Grok reqs. Stuck sweep rule `online_zero_workers` flags an online machine with zero workers while ungated unaccepted work is greater than 0. **FR #9280 (tray-status vs tray.alive):** `bob-tray.exe` writes `tray.alive` on a System.Threading.Timer; the PS engine (`Watch-BobTray`) writes `tray-status.json`. TipForm `HealEngine` compares them: if status is stale (≥120s / 8× the ~15s write interval) while `tray.alive` is fresh (≤30s), or the card stays on the startup seed `starting` for ≥180s after engine start, it files a deduplicated intake (`starting-stuck` / `status-vs-alive`) and does a bounded restart of the **status-writer engine only** (never starts, stops, or retargets a worker seat). Heartbeat (`Update-BobTrayStatusHeartbeat`) refuses to refresh mtime while short/title is still `starting`, so a stuck seed cannot hide behind a fresh stamp. At tray-up the engine paints `Bob: engine up` (or TipForm paints `Bob: status stalled` after the stuck window). Headless eval: `bob-tray.exe --status-writer-eval [--engine-started-ago-s N]`. Rebuild `bob-tray.exe` after pull (`Build-BobDialogs.ps1`).

- **Durable start (0.1.8+):** `Start-BobFleetTray` starts the seat wrapper with **WMI `Win32_Process.Create`** so TipForm survives agent/console job-object teardown. Do not rely on `Start-Process -PassThru` from a Grok Build shell.
- **Public webhook base (FR #5272):** HTTP webhooks (report / intake / git / jira / hours) default to `https://bob.ntsa.uk`. Override with env `BOB_PUBLIC_BASE` (origin only) or the full-URL envs `BOB_DIGEST_URL` / `BOB_INTAKE_URL` / tray `reportUrl`. IRC stays on `irc.ntsa.uk` (TLS 993/6697). Existing installs pick up the new default on upgrade when they still use the packaged default URL.
- **Digest webhook:** TipForm calls `Write-BobIrcStatus` about every 30s and POSTs usage to `reportUrl` (`https://bob.ntsa.uk/bob/v1/report` from `config\bobiverse.json`). No password/secret is used: the digest accepts the POST because this machine id is on the roster Jeeves publishes (ChanServ mirror).
- **Restart** on the TipForm menu (label **Restart**, not "Restart ircBob") calls `Restart-BobTrayWatcher` → `Start-BobFleetTray -ForceNew` (**with tidy**: stops seats / Grok Bot), which restarts `ircBob` via `Restart-BobTrayService` / `Invoke-BobTrayServiceControl.ps1` and relaunches TipForm in the interactive session. Do not confuse this with raw `nssm restart ircBob`.
- **FR #1636:** ONLOGON task `BobiverseTray`, Startup / Start Menu **Start Systray** / **Bobiverse Tray** shortcuts, and HKCU `Run\BobiverseTray` use `-ForceNew -SkipTidy` — they replace the prior tray only and **keep** agent seats and Grok Bot. Use TipForm **Restart** when you intentionally want a full tidy. Tray start lines append to `%LOCALAPPDATA%\Bobiverse\tray-lifecycle.log`.

- **Ear-only recycle:** Desktop / Start Menu **Restart ircBob** / `scripts\Restart-BobEar.ps1` announces departure then `Restart-Service ircBob` (no tray relaunch by itself).
- Product updates on **service** start only: `scripts\Sync-BobiverseFromRepo.ps1` fast-forwards the bobiverse clone (`<ai root>\bobiverse` or `BOBIVERSE_REPO`) and syncs into `<ai root>\<product>`; MSI `Check-BobiverseUpdate.ps1` is the fallback when no clone exists. Skip with `BOBIVERSE_NO_UPDATE=1`, operator `home\no-update.guard` / install-root guard, bridge `seat_target=0`, `run\startworker\empty-online.disabled`, or `config\autoupdate.disabled` (FR #6259 / #10581 / #13196: Start-Bob/Start-Jeeves/Start-AircConsole and Sync share `Get-BobiverseNoUpdateReason`; Process+Machine env is trimmed; file guards work under ircBob LocalSystem without Machine-scope env). Release-only opt-out remains `BOB_AUTOUPDATE=0`.
- TipForm systray is a **watcher**: ordinary tray Start does **not** Sync/ff; TipForm **Restart** recycles the ear (so Start-Bob Sync/ff runs) and brings the tray back. Quiet MSI registers logon task `BobiverseTray` (`Start-BobTrayInteractive.ps1`) so TipForm is not started in session 0.
- Vendored pin: `<ai root>\bob\PIN.txt` (agentic_build SHA used at pack time). TipForm footer shows `bob {VERSION}`.

Smoke (optional): `scripts\Assert-BobDigestWebhookLocal.ps1 -InstallRoot <ai root>\bob`.

## Start Menu (single folder)

Every installer (Bob, Jeeves, Airc) maintains ONE all-users folder, `Start Menu\Programs\Bobiverse`
(`C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Bobiverse`), and removes older top-level duplicates
(`Bob Systray*`, `Bobiverse Tray*`, `Bob Fleet*`, `Restart ircBob`, `Bob Services`, `Complete bobiverse service logon*`,
a `Bob Systray` folder, per-user `Bobiverse` folders) on every install/upgrade. Every shortcut uses `assets\bob-systray.ico`.
Per product: Bob Services; Bobiverse Tray (bob); Restart ircBob / ircJeeves / Airc; Complete bobiverse service logon (<product>,
only while the service has no ObjectName); Logs (<product>); Skill books (<product>); Agent guide (<product>);
Jeeves command reference (jeeves). Inventory test: `tests/test_start_menu_020.py`.

## Agent-start layer

Each installed service dir (`<ai root>\bob`, `<ai root>\jeeves`, `<ai root>\airc`) gets `AGENTS.md`, `CLAUDE.md`, `GROK.md`,
`.cursor\rules\bobiverse-<product>.mdc` and `.grok\skills\bobiverse-<product>*` + `bobiverse-fleet-ops` + `harvest*`.
All start with the CAST IRON RULE: harvest skills and file every issue/FR/bug to the intake webhook
(`scripts\Report-BobiverseIntakeIssue.ps1`, `scripts\Invoke-BobiverseHarvest.ps1`). The installers deploy them
(`Install-BobiverseAgentLayer`) and the self-updater / `Sync-BobiverseFromRepo.ps1` refresh them. Tests: `tests/test_agent_layer_020.py`.

## MSI RunInstall properties (#70)

Public msiexec properties are forwarded into the deferred `RunInstall` custom action (no MSI transform required):

- **jeeves**: `OPERFILE=`, `OPERNAME=`, `OPACCOUNTS=`, `SKIPERGO=1`, `SKIPCOPY=1`, `BOBIVERSE_SKIP_TOOLS=1` (FR #3290)
- **bob**: `MACHINEID=`, `IRCHOST=`, `SKIPCOPY=1`, `BOBIVERSE_SKIP_TOOLS=1` (FR #3290)
- **airc**: `MACHINEID=`, `AIRC_SHELL=off|operators`, `AIRC_JOBS=off|on`, `AIRC_UPDATE=off|on`, `AIRC_EXTENSION=off|on` (FR #5295; client/workstation default off), `AIRC_REQUIRE_ACCOUNT=1`, `AIRC_ACCOUNTS=simon,other` (FR #3287), `AIRC_SYNC_FROM_REPO=0|1`, `AIRC_SELF_UPDATE=0|1` (FR #3289), `AIRC_INSTALL_TOOLS=1` (FR #3290), `AIRC_PROFILE=fleet|workstation`, `AIRC_AGENT_LAYER=0|1`, `AIRC_PURGE=1` on uninstall (FR #3292)

Example: `msiexec /i jeeves-0.1.19.msi /qn OPERFILE=C:\secure\oper.txt SKIPERGO=1`

**Same-version reinstall / repair (FR #3762):** Pack schedules `SetInstallCmd` / `RunInstall` (and rollback recover) with condition `NOT REMOVE~="ALL"`, so a second `msiexec /i <same-version>.msi /qn ...` on an already-registered product still re-runs `Install-*.cmd` (Windows Installer maintenance mode no longer skips the CA). Full uninstall (`REMOVE=ALL`) still skips RunInstall. Operators may also use explicit repair: `msiexec /fa <msi>` or `msiexec /i <msi> REINSTALL=ALL REINSTALLMODE=vamus /qn ...`. After a failed first install that left the product in ARP with no healthy service, re-run `/i` (or `/fa`) rather than requiring `/x` then `/i` only because RunInstall was skipped.

airc status-only workstation (no remote shell):  
`msiexec /i airc-x.y.z.msi /qn AIRC_SHELL=off AIRC_REQUIRE_ACCOUNT=1 AIRC_ACCOUNTS=simon`  
Fleet fresh default is `operators` (FR #4030 / 1.0.0; was `off`). Omit `AIRC_SHELL` on upgrade to keep/migrate to `operators` unless `shell_source=explicit`. **FR #4390:** `airc.json` key `shell` takes values `off`|`operators` only — install/UAT expect `"shell": "operators"` after migrate-from-fresh-off, never `"shell": "shell"`. Settings land in `AppParameters`, `config\airc.json`, and `config\airc-install.json` (FR #1552 preserve).


Fleet airc authorisation (FR #3401 / #3639): live IRC channel status only. A sender holding ops (+o) or half-ops (+h) (or higher) in the one control channel the console joined is authorised; everyone else gets `DONE exit=126 not-op`. There is no `operators.txt`, no `config\fleet-operators.txt` roster and no nick allow-list on any profile (fleet, workstation or client), and the retired `AIRC_OPERATORS` MSI property is ignored. Fleet and workstation consoles take commands by DM only and stay silent in their control channel; `AIRC_PROFILE=client` also accepts commands in the control channel. Auth refuses until NAMES/366 has synced the channel, and the console never authorises its own nick.

Locked workstation (no GitHub `main` pull as SYSTEM, optional no MSI self-update):  
`msiexec /i airc-x.y.z.msi /qn AIRC_PROFILE=workstation` (preferred; FR #3393) or legacy `AIRC_SYNC_FROM_REPO=0 AIRC_SELF_UPDATE=0`.  
Fleet fresh MSI defaults `sync_from_repo=false` and `self_update=true` in `config\airc.json`. **Workstation profile** defaults `self_update=false` (no SYSTEM GitHub release MSI channel), plus `shell=off`, `jobs=off`, `update=off`, `require_account=true`, and crash-report off, unless each property is set explicitly. Service start logs `INFO sync-from-repo=off (config)` / `INFO self-update=off (config)`. Opt-in fleet git sync: `AIRC_SYNC_FROM_REPO=1` or set `"sync_from_repo": true`. Env overrides: `BOBIVERSE_SYNC_FROM_REPO`, `BOBIVERSE_SELF_UPDATE`, `BOBIVERSE_NO_UPDATE=1`. Install also locks the install tree ACL (SYSTEM + Administrators full; Users read/execute only) via `Protect-BobiverseInstallTree` (FR #3289 / #3393).

Agent-free airc workstation (no git/gh/Python/Node from bootstrap):  
`msiexec /i airc-x.y.z.msi /qn` — when `airc.exe` is present, `Install-Airc` **skips** `Install-BootstrapTools` by default and logs `INFO bootstrap-tools skipped (airc exe; AIRC_INSTALL_TOOLS not set)`. Opt in with `AIRC_INSTALL_TOOLS=1` or `Install-Airc.ps1 -WithTools`. bob/jeeves opt **out** with `BOBIVERSE_SKIP_TOOLS=1`. Tools actually installed are recorded in `%ProgramData%\Bobiverse\installed-tools.json` (FR #3290).

Workstation profile (no agent briefings/skills; no self-update; purge uninstall):  
`msiexec /i airc-x.y.z.msi /qn AIRC_PROFILE=workstation` (or `AIRC_AGENT_LAYER=0`) skips `Install-BobiverseAgentLayer` / skill copy. **FR #3687 / #3740:** Pack puts `AGENTS.md` / `CLAUDE.md` / `GROK.md` / `.cursor` / `.grok` and fleet agent scripts into WiX `AgentLayerFeature` / `BobiverseAircAgentLayerFiles` with `Condition Level="0"` when `AIRC_PROFILE ~= "client"|"workstation"` or `AIRC_AGENT_LAYER = "0"`, so msiexec never lays those files even if `Install-Airc.ps1` fails. Heat emits `ComponentRef` under the group — `Move-BobiverseAircMsiAgentLayerComponents` moves those refs (fail closed if 0). Script-side `Remove-BobiverseAircWorkstationAgentPayload` (FR #3392) remains defence-in-depth only. Never writes the installing user's `%USERPROFILE%\.grok\skills`. Writes `config\airc.json` with `self_update=false`, `shell=off`, `jobs=off`, `update=off`, `require_account=true` (FR #3393). Manifest: `%ProgramData%\Bobiverse\airc-install-manifest.json`. Uninstall: fleet default still **keeps** ConsoleHome (FR #1566/#1599); workstation default purges secrets/homes, `ProgramData\Bobiverse\logs\install-airc.log`, and the LocalSystem crash spool, or pass `msiexec /x ... AIRC_PURGE=1` (FR #3292 / #3392).

**PowerShell minimum (FR #3684):** airc MSI and the client install/service scripts require **Windows PowerShell 4.0** or newer (`#Requires -Version 4.0` on the client allow-list scripts; packer/build scripts may still require 5.1). The airc MSI `LaunchCondition` reads `HKLM\SOFTWARE\Microsoft\PowerShell\3\PowerShellEngine\PowerShellVersion` and refuses install below 4.0 with a clear message (so a box older than 4.0 never lays files then fails silently). Server 2012 R2 ships 4.0 — that is the supported workstation floor (walrus).

Client profile (minimal full remote control; FR #3401 / #3514 / #3582 / #3687 / #3764 / #3774 / #5190):  
`msiexec /i airc-x.y.z.msi /qn AIRC_PROFILE=client` (place `config\ergo.password` beforehand). **FR #3687:** the same MSI `AgentLayerFeature` gate excludes agent briefings/skills/launchers at Feature level (`Report-BobiverseIntakeIssue.ps1` stays on `MainFeature` for install-failure intake). One property then installs **airc.exe + service only** via `Remove-BobiverseAircClientExtraPayload` **allow-list** (FR #3514 / #5288 (Priority module default on: keep `airc\priority-worker` + `scripts\airc_priority.py` on client and fleet; not a separate Feature) — keep `airc\airc.exe`, `third_party\nssm`, `config\` for install-generated secrets only, `logs\`, `VERSION`/`BUILD.json`, and install/uninstall/start/recover + `Report-BobiverseIntakeIssue.ps1` / console host scripts; delete docs/src/assets and the Jeeves/Bob/common union leftovers; **FR #3582** also deletes `config\fleet-operators.txt` because client never reads the fleet roster). Workstation still uses the narrower `Remove-BobiverseAircWorkstationAgentPayload` deny-list (FR #3392). Enables **full** shell/pipe/jobs, turns **off** `sync_from_repo` and `self_update` (FR #3462: ignore prior fleet `airc.json` true unless MSI/CLI sets them), and keeps **crash reports ON** (explicit `BOBIVERSE_CRASH_REPORT=off` still suppresses). **FR #3764:** capabilities log `update=on` means the **ops-gated remote UPDATE** IRC verb is allowed (FR #3401); it is **not** automatic self-update. Client start still logs `self-update=off` / `sync-from-repo=off`. **No `operators.txt` / no nick allow-list.** Auth is live IRC channel status: sender must hold **ops (+o / `@`) or half-ops (+h / `%`)** (or higher `+a`/`+q`) in the selected control channel; otherwise `DONE exit=126 not-op` and `auth-deny nick= reason=not-op` (command body never logged). Commands may arrive in the control channel or as a DM. Control channel selection on every connect: ChanServ INFO `#<machinename>` — if registered, join it (`reason=registered-machine`); else join `#wonderland` (`reason=wonderland-fallback`; FR #3834 — never `#<domain|workgroup>`). Log: `INFO control-channel=#name reason=registered-machine|wonderland-fallback`. **FR #3774 / FR #5190:** optional presence-only JOINs via `config\airc.json` `presence_channels` (Install-Airc client default `[]` --- no auto-join `#bobiverse`). Opt in with `["#bobiverse"]` or env `AIRC_PRESENCE_CHANNELS=#bobiverse`. Traffic in presence channels is never executed; NAMES/MODE auth stays on the control channel only. Fleet `AIRC_PROFILE` behaviour is unchanged.

ACL fail-closed (FR #3394 / #3516 / #3554 / #3581 / #3652 / #3678 / #3716): `Install-Airc` calls `Ensure-BobiverseProgramDataRoot -FailClosed -ProtectMode LogsOnly` before MSI logs/manifest writes, locks the install-root directory early (no `-Recurse`), then one Full `Protect-BobiverseInstallTree -Recurse -Force -FailClosed` **before** `Start-Service Airc` (Install-AircConsole runs with `-NoStart` first). Protect failure fails the install. **FR #3678 / #3716:** skip `takeown /R` and the per-item Get-Acl walk when the root already matches the protected target unless `-Force` (Install-Airc post-copy uses `-Force` so new children still lock; plain re-protect of an already-locked tree stays seconds, not ~20 s per 1k items). MSI / intake log writes use `-ProtectMode LogsOnly` (root + `logs\` only; **FR #3581:** `takeown /A /R` only when `-Recurse`, so LogsOnly never walks GB-scale `update\`). Purge uninstall refuses manifest paths outside `install_root` / `console_home` / `ProgramData\Bobiverse` (and known systemprofile / Default-user airc homes) via `Test-BobiverseAircPurgePathAllowed`.

Crash-report opt-out on install failures (FR #3395): when `config\crash-report.json` has `enabled=false` / `mode=local-only` (or `BOBIVERSE_CRASH_REPORT=0|local-only`), an `Install-AircConsole` failure is written only to `ProgramData\Bobiverse\logs\install-airc.log` — it does **not** call public intake. When intake is allowed, `Report-BobiverseIntakeIssue` is called with `-Repo SimonBarnett/bobiverse`.

**Install-Airc.cmd exit + outer fail report (FR #3685 / #3741):** Pack `SetInstallCmd` runs `"[System64Folder]cmd.exe" /d /c call "[INSTALLDIR]scripts\Install-Airc.cmd" ...` (QuietExec requires a quoted first exe token; bare `cmd.exe` => 0x80070057 / 1603) so CAQuietExec sees the real `.cmd` exit (`Return="check"` => msiexec **1603** on failure). The `.cmd` captures `EC=%ERRORLEVEL%` after `Install-Airc.ps1`, always appends start/FAIL/ok lines to `%ProgramData%\Bobiverse\logs\install-airc.log`, and on nonzero exit calls `Report-AircInstallCmdFailure.ps1` (no `#Requires`; PS 4.0-safe log + redact + intake) unless `install-airc-fail-reported.flag` was set by `Send-BobiverseAircInstallFailureIntake` inside the ps1. Honour `BOBIVERSE_CRASH_REPORT=off`. Client allow-list keeps the outer reporter script.

Empty properties expand to empty strings and are ignored by `Install-*.ps1`.

## Upgrade and Ergo / BobIrcd (#70 / FR #3899)

MSI packs mark `third_party\nssm\win64\nssm.exe` as **Permanent** with a **stable per-product component GUID** (no `NeverOverwrite` — FR #3899: `NeverOverwrite` + `MajorUpgrade` afterInstallInitialize skipped FileCopy after the old component FileRemove, so airc upgrades from pre-stable-GUID builds left `nssm missing` / msiexec 1603). Jeeves still marks `ergo\ergo.exe` **Permanent + NeverOverwrite**. `Install-Jeeves` also runs `Repair-BobiverseErgoHardlink` when `<ai root>\ergo\ergo.exe` still shares a hard link with the pack copy (no service stop). `Install-AircConsole` re-runs `Fetch-Nssm` into the install tree when the bundled path is missing.

Complete service logon after quiet MSI: Desktop / Start Menu **Complete bobiverse service logon**, or set `BOBIVERSE_SERVICE_PASSWORD` / `config\service.password` before install (see ObjectName above).

## Flat scripts after git ff (FR #269)

After a manual `git pull --ff-only` on the install work tree, run `Sync-BobiverseFromRepo.ps1 -Product bob -ComposeOnly` (or the matching product) so `scripts\` matches `common\scripts` / `<product>\scripts` without restarting the service. Service start already ff+recomposes; `-ComposeOnly` is the no-bounce hook. Scripts compose no longer uses robocopy `/XO` (git checkout mtimes can be older than the flat copy).

## Unborn / empty install HEAD (FR #2944)

If `git -C <ai root>\<product> status` reports **No commits yet** on `master` (or any branch) while `origin/main` fetches fine, the install `.git` was left after init without a successful first checkout. `Sync-BobiverseWorkTree` heals that on the next service start (or a manual Sync): it checks out `origin/main` with the sparse `product/` + `common/` set and logs `worktree-heal-unborn`. Config, home, and secrets stay untouched. Tests: `common/tests/test_worktree_sync_020.py::test_fr2944_unborn_empty_master_heals_to_main`.

## Self-update asset URL allowlist (FR #5410)

Check rejects foreign hosts (`asset-url-rejected`) but must accept GitHub `browser_download_url` values with `?`/`#` query, `objects.githubusercontent.com` CDN URLs, and assets-API URLs by rebuilding `github.com/{repo}/releases/download/{tag}/{name}` (3- or 4-part tags). `evil.example` stays rejected. Rejected local paths are not rebuilt into `releases/download`.

## Self-update Apply URL repair (FR #5357)

`Invoke-Apply` rebuilds empty or `api.github.com/.../releases/assets/<id>` plan URLs from `tag` + `msiName` via `Repair-PlanAssetUrl` (same allowlist as Check). Rejected local paths and foreign hosts are not rebuilt into `releases/download`. `Get-Asset` tries `curl.exe` first (Retries=4), then WinPS `Invoke-WebRequest`, so a half-open TLS stall is not the first path.

## Self-update latest 404 fallback (FR #5353)

Bare Check hits `GET /repos/.../releases/latest` first (FR #5280). When that 404s (prerelease-only / `--latest=false` catalog), it lists `/releases?per_page=30` and picks the newest semver tag that has `{product}-N.N.N.msi` (non-prerelease preferred). Transient 403/429/network get short retries. Four-part MSI names in that list picker are follow-up #5429 (Check itself already accepts 3- or 4-part via FR #5354).

## Self-update backup / loop-guard (FR #2563)

`Update-BobiverseService.ps1` Apply backs up the install tree with robocopy before msiexec. Exit codes 0–7 are success; on ≥8 it logs failing paths, retries once, and excludes volatile dirs/files (`.pytest_cache`, `peers.json`, `*.lock`). A backup-only failure records `lastResult=backup-failed` **without** burning `MaxAttempts`, and `Ensure-ServiceRunning` restarts the service so seats/ear are not left Stopped. If a tag is already at `blocked-loop-guard`, operator escape is `-ForceCheck` (IRC UPDATE path): it clears that tag’s failure count and reschedules. Clear state manually only when needed: delete the tag key under `<StateDir>\state.json` `failures`, or wait for a newer release.

## Updater tip overlay when ff blocked (FR #2581)

Dirty install worktrees (local hotpatches) can block `git merge --ff-only`, so Sync still robocopies a **stale** `Update-BobiverseService.ps1` even after `git fetch` refreshed `origin/main`. After scripts compose, `Sync-BobiverseFromRepo` calls `Sync-BobiverseUpdaterFromOrigin` to overlay `origin/<branch>:common/scripts/Update-BobiverseService.ps1` into flat `scripts\` and `common\scripts\`. That keeps #2563 soft-fail on disk without waiting for a clean ff. Manual one-shot: dot-source `Bobiverse-Common.ps1` and run `Sync-BobiverseUpdaterFromOrigin -InstallRoot <ai root>\bob`.

## Harvest tip overlay when ff blocked (FR #4297)

The same dirty-ff class leaves flat `scripts\Invoke-BobiverseHarvest.ps1` and `Report-BobiverseIntakeIssue.ps1` behind tip (e.g. pre-#4288 `-ExistingPrUrl` skip). After scripts compose, `Sync-BobiverseFromRepo` also calls `Sync-BobiverseHarvestScriptsFromOrigin` to overlay those tip blobs into flat `scripts\` and `common\scripts\`. Shared helper: `Sync-BobiverseScriptTipFromOrigin`. FR #5480: `intake.py` overlay is optional --- a missing `origin/<branch>:common/scripts/intake.py` is skip, not Sync FAIL; the two harvest `.ps1` overlays stay required. Seats should prefer `<ai root>\bob\common\scripts\Invoke-BobiverseHarvest.ps1` when present; after a merge that only lands under `common/`, run Sync `-ComposeOnly` or restart the product service so the tip overlay / robocopy refreshes flat copies. Manual one-shot: `Sync-BobiverseHarvestScriptsFromOrigin -InstallRoot <ai root>\bob`.

The same dirty-ff class leaves flat `scripts\gitclaim.py` behind tip (e.g. pre-#4606 MRB exact-seat / no dead-author inherit). After scripts compose, `Sync-BobiverseFromRepo` also calls `Sync-BobiverseGitclaimFromOrigin` to overlay that tip blob into flat `scripts\` and `common\scripts\`. Frozen `jeeves.exe` still embeds its build-time copy until rebuild; this heals the compose/dev path. Manual one-shot: `Sync-BobiverseGitclaimFromOrigin -InstallRoot <ai root>\bob`.


## MSI payload wins over stale install-tree git (FR #2982)

When `<ai root>\<product>` is also a sparse git work tree that is **dirty or behind** `origin/main`, RunInstall must not copy that checkout over the MSI heat payload. `Install-Bob` / `Install-Jeeves` / `Install-Airc` treat a forwarded `-MsiProductVersion` (x.y.z) as **SkipCopy** (scripts, tray `tools\`, skills). `Sync-BobiverseFromRepo` logs `sync-skip-stale-worktree` and keeps installed flat files when ff/fetch did not leave the work tree at tip; the FR #2581 tip updater overlay still runs. FR #2948 covered `VERSION` only; this covers the rest. Operator recompose after a successful manual ff: `-ComposeOnly`.
