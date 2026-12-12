# bob tray dialogs and layout (t828u / t829u)

## Where the systray and the agent watcher live (t829u)
The systray (`Watch-BobTray.ps1`, BobBridge module, tools, assets, config) and the agent watcher (`Watch-AgentHealth`) belong to the
ircBob service, so they are **first-class bob sources**, not vendored third-party code:

| Source (git) | Flat staged / installed spelling |
| --- | --- |
| `bob/tray/{tools,src,assets,config,dialogs}` | `<root>\tools`, `src`, `assets`, `config`, `dialogs` |
| `bob/agentwatcher` | `<root>\Watch-AgentHealth` |

Staged and installed trees stay flat. The old spellings (`third_party\bob-tray`, `third_party\Watch-AgentHealth`) still resolve through
`Get-BobiverseRepoPath` / `repo_layout.py`. `Sync-BobTrayFromAgenticBuild.ps1` is retired (needs `-AllowRevendor`): edit the sources in place.

## Compiled dialogs (t828u)
`Acknowledge` and `Status` are small native exes, `tools\bob-about.exe` and `tools\bob-status.exe`; since t832u the systray itself is a third one, `tools\bob-tray.exe`, which hosts both windows in-process.

* **Tech: C# WinForms, compiled by the in-box .NET Framework 4 `csc.exe`** (`scripts\Build-BobDialogs.ps1`, sources `dialogs\*.cs`).
  Why: ~26 KB exes, nothing to unpack at start (a PyInstaller one-file exe extracts ~10 MB to `%TEMP%` on **every** start and tkinter adds
  more), only NGEN'd framework DLLs, no extra toolchain on the build or target machine (csc ships with Windows 10/11).
* **About**: ntsa badge (embedded), "by Simon Barnett", `bob <version>  machine: <id>`, then `plan <version>` and `priority <version>` (FR #8675 / BOB-10); FR #8677 **Show logs** button opens `watch_bob_tray.log`; FR #9264 **OpenCode keys** button opens set/select/remove (TipForm); then one block of install inventory
  (version, BUILD.json date, commit, path, service state - the same text as the old `Format-BobInstallInfo`). The window opens first; the install
  scan (services, BUILD.json, git only when BUILD.json has no commit) runs on a worker thread and fills the box.
* **Status** (FR #4938 / #5179 / #6214 / #6285 / **#7243** / **#7326** / **#7510** / **#7580** / **#11403**): **xAI weekly** is one line per IRC shop channel (`machines.<m>.xai` / `xai_weekly`) with that machine's Grok/Cursor pool and its workers under it. Fleet paints OpenCode Go only in the tray (**FR #11403**: Copilot stays on the digest and in snapshots, not TipForm/Status/hover paint). There is no fleet Cursor, Grok chat, or OpenCode Free meter. Stale is `[stale]` (FR #7299), never "(older than 2 min)". Missing fetched readings use `unknown (reason)` (FR #7242). Each machine's
  workers as `{irc nick}: {doing|idle}` from the digest, `alert: <kind>`, version footer. **FR #11418:** digest worker and Copilot task rows that carry `owner/repo[#n](https://github.com/...)` (or bare `FR owner/repo#n`) paint as hyperlinks in TipForm and `bob-status.exe`; activation opens the browser on that issue or pull URL; rows with no number stay plain. Non-pool fields come from `<root>\run\tray-status.json`; **pool %** (grok / OpenCode / Copilot / `digest_pools`) prefer `<root>\run\tray-digest-pools.json` (FR #7510), which `bob-tray.exe` refreshes every 60s from `https://bob.ntsa.uk/bob/v1/report` via `tools\Update-BobTrayDigestPools.ps1` whether the PS engine is alive or not. **FR #9011:** that refresh (and the 15s WMI/heal watchdog) runs on `System.Threading.Timer` / ThreadPool with an Interlocked busy gate — never `WaitForExit` or WMI on the WinForms message pump — so NotifyIcon left/right-click stays live while `digest-fetch-failed` may still log. **FR #7602:** that GET (and `Read-BobReportDigestHttp`) uses `Invoke-BobDigestHttpGet` (`HttpWebRequest` Timeout + ReadWriteTimeout) so a hung or half-closed socket fails within the budget under PS 5.1. **FR #7580:** TipForm/Status paint those pool rows **as the digest publishes them** (no local age/`fetched_at` staleness in the tray); `[stale]` only when the digest meter says so. A digest fetch failure keeps the last rows, sets `digest_ok=false`, and `CrashHook.Report`s once per failure window. The Status exe never touches the network and re-reads both files every 2 s. Parked until X / Esc; drag by the title.
  Snapshot JSON still carries `copilot_pool` / `copilot_line` / `copilot_task_lines` for consumers (**FR #11403** does not paint them).
* **Single instance**: a named mutex per dialog; a second launch only brings the first window forward and exits.
* **Tray**: `Start-BobTrayDialog` (`tools\BobTrayDialogs.ps1`) is a plain `Start-Process` - the tray UI thread never waits on a dialog or on the
  install scan (the old in-process About blocked it for seconds). If an exe is missing the tray falls back to the old PowerShell dialogs.
* **Packaging**: `Pack-BobiverseRelease.ps1` builds the exes into `stage\tools` (and ships `dialogs\`); `Sync-BobiverseFromRepo.ps1` mirrors
  `dialogs\` and compiles into `<install>\tools` when an exe is missing or older than its sources (a running dialog is replaced by rename);
  `Install-Bob.ps1` builds them on a repo install.
* **Switches** (support/tests): `bob-about.exe --text-out f` (headless install text), `bob-about.exe --versions-out f` (bob/plan/priority lines; FR #8675), `bob-status.exe --check snapshot.json --text-out f`,
  both `--png-out f` (render and exit) and `--timing-out f` (ms from process start to the first shown window), `--root <install root>`.

## Compiled systray (t832u)
The PowerShell tray was slow to start and slow to open its menu, so **`tools\bob-tray.exe`** (same C# / csc.exe tech, ~50 KB, same build script)
now owns everything the user touches: the notify icon and its robot images (idle, alert A/B, context), the right-click menu (native menu handle
pre-created, so the first right-click is as fast as the tenth), click / double-click handling, the flashing, and the hover text.
It runs the Status and About windows in-process (no second process to start).

* **Menu** (FR #8713 / BOB-06; FR #9261 / BOB-TRAY-UI-01; FR #11364 / FR #11451): **Status** (bold, the default), **Agents** (Plan, Priority, Jeeves), **Workers** (Grok, Cursor, Open Code — refuse desktop-cli `mode=agent` before copy/start, FR #11451), **Weights**, **About**, **Exit**. Held FR **#11393** removes **Workers** and the OpenCode-keys dialog. Shop seats are **ircBob cloud** (`docs/bob-ear.md`) and/or manual desktop CLI; ear `!startworker` may queue tray requests but queuing is not a desktop start when refused. No top-level Seats: toggle or Open-log item (FR #9261 / #9487); tray log is **About → Show logs** (FR #8677 / BOB-09). Left click = acknowledge + Status;
  double click = Status.
* **Weights** (FR #8715 / BOB-12 grid; FR #8714 / BOB-13 webhook; FR #9585; FR #14274 / #14275): modeless form with columns Agent, CLI, Model, Context, Effort. Rows are Plan, Priority, Jeeves, Ask, Hours, Bob, and Copilot. Ask and Hours are Grok Build rows; agentBase loads each row's model, context, effort, and MCP ticks. Selecting an agent shows that agent's MCP ticks (`plan-mcp`, `priority-mcp`, `bob-mcp`, `jeeves-mcp`). **Add MCP** asks for an id and appends it to that list, off for every agent, until Save. Save writes those ticks and shows Saved when the reload matches.

![Weights form: agent grid and the selected agent's MCP list](evidence/weights-mcp-form-2026-12-11.png)

![TipForm Bobiverse MARCHHARE](evidence/tipform-marchhare-2026-12-11.png)

Data source is **only** `GET`/`PUT /bob/v1/models` via `BobModelsClient` (URL order: `BOB_MODELS_URL`, then `modelsUrl` in `bobiverse.json` / `bobiverse.local.json`, then digest/report origin + `/bob/v1/models`). Save **PUT**s the full agents matrix, then re-GETs and shows Saved or Mismatch. On non-2xx the form keeps edits, shows clear status, and writes **no** `tray-models.json`. Headless: `bob-tray.exe --weights-get <out.json>` / `--weights-save <in.json>`. Lifecycle: `weights_get`, `weights_save`, `weights_reload_match` in `%LOCALAPPDATA%\Bobiverse\tray-lifecycle.log` (host/status/hashes only). Evidence: `bob/docs/evidence/bob13-weights-webhook-roundtrip-2026-11-22.md`. **If Save returns IIS HTML 404** while GET works: walrus `BobModelsWebhook` is still on the old method filter — re-run `jeeves/scripts/Install-BobWebhooks.ps1` so the rule forwards `GET|HEAD|POST|PUT` (FR #9273 / #9585); monitor check `models_put_forward` watches for that class.
* **Agents** (product seats) and **Workers** (shop CLI rows): tray **Agents** launches vendored Plan/Priority and Jeeves via `BobTray.cs`. **Workers** still seeds Grok/Cursor/Open Code (FR #8713) but **Start-BobTrayWorkerExe** / `BobTray.Launch` refuse `mode=agent` desktop-cli starts (FR #11451); held FR **#11393** removes the submenu. **ircBob** cloud shop seats carry normal shop FR/MRB traffic (`docs/bob-ear.md`). Desktop CLI uses operator command line when needed. The 2-worker cap is the union of live IRC agent seat markers and live agent `bob-worker` roots (FR #3181 / #4307). Rebuild `bob-tray.exe` and `bob-worker.exe` together (`scripts\Build-BobDialogs.ps1`, `scripts\Build-BobWorker.ps1`). Shop behaviour: `bobiverse-bob-worker`, `docs/bob-ear.md`.
* **The engine** - the data collection (digest, Grok / Cursor pools, alerts, BobBridge) is still PowerShell. `bob-tray.exe` starts
  `tools\_Watch-BobTray-<machine>.ps1` hidden with `BOB_TRAY_ENGINE=1` and `BOB_TRAY_EXE_PID`; in that mode the script never shows an icon.
  Exe and engine talk only through files in `<root>\run`: `tray-status.json` (engine -> exe: `short` hover text, `alert`, `attention`,
  `attention_seq`, `pulse`, plus the dashboard model), `tray-env.json` (engine -> exe: the `BOB_*`/`AGENTIC_*`/`BOBIVERSE_*` environment for workers),
  `tray-cmd.txt` (exe -> engine: `ack`, `exit`, `restart`; operator/ear -> host: `reload` FR #5111). The engine leaves when the exe is gone; the exe restarts a dead engine (max 3 per 5 min).
* **Exit** (FR #9034) closes the windows, hides the icon, and ends the tray/engine only — **never** stops the ircBob ear service. **Restart** hides the icon and has the engine
  re-launch the tray **without** restarting ircBob (FR #5111 `-SkipServiceRestart`). Ear recycle is **Restart-BobEar**, not TipForm Exit. `Start-BobFleetTray.ps1` launches `bob-tray.exe` when it exists (ForceNew, tidy unchanged; ircBob restart-on-start only when not skipped) and
  kills the old PowerShell tray; without the exe it starts the PowerShell tray as before, which stays a complete fallback.
  Restart allows up to 60 seconds for the graceful IRC logout and bootstrap (FR #5177). Commands are claimed before callbacks,
  and engine startup discards stale commands so an interrupted restart cannot replay.
* **Reload engine** (FR #5111 / FR #9526 / FR #9618): clears HealEngine storm latch + sweeps orphan Watch-BobTray engines, then host-only recycle. Write `reload` to `<root>\run\tray-cmd.txt` (or menu **Reload engine**). The elevated `bob-tray.exe` runs `KillEngineTree` + `StartEngine` only --- no `taskkill` from Medium integrity, no host exit, no seat kill, no `sc stop ircBob`. Engine must leave `reload` lines for the host. **FR #9618:** ThreadPool `Watchdog` also consumes `tray-cmd` reload / `engine.wake` (so a hung WinForms poll still reloads) and, when `run/recycleseat/req-*.json` is pending while `engine.alive` is stale, forces `ReloadEngine` on a MaxAge cooldown so recycle can drain after the engine ticks again.
* **FR #8706 / BOB-07 Exit submenu (operator 2026-11-24):** top-level **Exit** opens a submenu: **Restart** (host relaunch), **Reload Engine** (engine-only), separator, **Exit** (leave TipForm/host). No top-level Restart / Reload engine / Exit leaves.
* **Restart or Reload engine?** Use **Restart** after installing a new `bob-tray.exe` (C# host) or a new worker that seats should start on: it logs out of IRC cleanly, drains the outbox, and relaunches the tray host without restarting ircBob (up to about 60 s). Use **Reload engine** only after hot-patching the PowerShell engine scripts (`Watch-BobTray.ps1` and helpers); it keeps the same host process, so it never loads a new `bob-tray.exe`.

## Hot-patch the tray (FR #5111)

1. Stage patched files into the live install (`bob\tray\tools\Watch-BobTray.ps1`, helpers; rebuild `bob-tray.exe` only if the C# host changed: `scripts\Build-BobDialogs.ps1`).
2. Write `reload` (one line) to `<install>\run\tray-cmd.txt`, or use **Reload engine** on the tray icon's right-click menu.
3. Verify one `powershell.exe` engine under one `bob-tray.exe` host (`BOB_TRAY_ENGINE=1`). ircBob / seat pids stay put.
4. Confirm digest / `engine.alive` ticks after the new engine start.
* **Single instance**: one machine-wide mutex per normalized install root (`Global\Bobiverse_Tray_<root>`, FR #2585: trim quotes/trailing slash + `GetFullPath` so argv variants share one mutex). `bob-tray.exe` holds it for the life of the icon. The PowerShell tray takes the same mutex before it shows a NotifyIcon, and leaves if the exe already holds it. A second host logs `process-exit reason=already-running` (never `unexpected`) and does not write `tray-up`.
* **Switches** (tests): `--root`, `--machine`, `--no-engine`, `--dump-menu f`, `--dump-state f --text-out f`, `--seats --text-out f`, `--timing-out f`
  (ms to icon visible, ms to the menu's Opened event).

### Status window shows the dashboard only (t832u)
The plain-text block under the title (the old hover / tooltip `jobs_text`: fuel lines, "GitHub issue post: ready", "out of tokens, open with key")
was drawn by mistake. It is gone from the exe and from the snapshot (`jobs_text` is no longer written): per-machine Grok pool
rows with workers `{irc nick}: {doing|idle}`, digest-driven extra pool families (FR #7243: Grok chat / OpenCode free / Cursor), one Copilot pool tile, alert and version (FR #4938: no obsolete Cursor spending-group section; FR #5032: no
"Grok accounts" heading).

**Digest-only fleet Cursor/xAI weekly (FR #6267, partly superseded by FR #6285).** When a public digest is present, **peer** machine rows take remaining % only from that machine's digest record. Peer peek, peCache, and seat-min sharing must not paint a non-digest value (class of MarchHare showing `ntsa (43%)` while digest was 74%). Account label prefers digest `cursor_pools.account` (or `nick`) over hardcoded `bob-seats.json` labels such as `ntsa`. Missing digest weekly on a peer paints unknown — never silent local/bridge fallback and never unknown-as-zero. Offline pin: `bob/tests/test_fr6267_tray_digest_only_weekly.py`.

**FR #6285 (supersedes FR #6267 local-row guidance for xAI weekly display):** every TipForm/Status **xAI weekly** row (including this host) is painted only from digest `machines.<m>.xai_weekly` (`remaining_pct`, `fresh`/`age_s`/`error`, `period_end`, `account`). Never local `unified.jsonl` / `Get-BobWeeklyRemaining` for display — with or without a digest. Null meter or no digest => `unknown` plus the digest reason. **FR #7242:** skip-class errors (`system-profile-skipped`, `no_token`, …) and `weekly_known=false` never paint `0% left` (that is reserved for a real remaining of 0). Last-good % stays with `[stale]`. **FR #7299:** missing `fetched_at` (and omitted `fresh`) is stale; mark is exactly `[stale]` (not age prose); TipForm paints that heading red RGB 248,81,73. Section heading is exactly **xAI weekly** (never Cursor AccountLabel/AccountName). Local weekly may still feed worker fuel selection and seat period cache; it must not paint TipForm/Status rows.

**FR #6314 / FR #7345 / FR #7464 (expired Grok CLI sign-in):** when digest `xai_weekly.error` is `grok-login-expired` or `xai_auth` is `expired`, TipForm/Status paints the **xAI weekly** channel row red (`[stale]`, RGB 248,81,73) with `xAI sign-in expired, sign in once on <machine>` (not a per-seat alert). Last-good `%` stays. **FR #8049:** provider-http / bare HTTP status codes (including 503) are never painted in the pool row. A single transient 503 keeps the last good `%` and period end unchanged; past the stale window the row is `<last%> left [stale] ...` (red `[stale]` after the %). The ear logs the failure with `error_source` naming the endpoint (xAI `cli-chat-proxy:/v1/billing?format=credits`) and does not overwrite the pool with an error reading. The ear refreshes a near/expired access token via the CLI OAuth refresh grant when a `refresh_token` is present (FR #7464) and only reports this expired class when refresh is rejected; a later successful read sets `xai_auth=ok` and clears the error without a restart. Worker seats never launch Grok into an interactive sign-in prompt (Cursor if fuel, else exit `xai-auth-expired`).

**FR #9764 status CI (`build-bob-status.yml`):** separate job `build-bob-status` sparse-checkouts `bob/tray/dialogs/**`, `bob/tray/assets/**`, `bob/scripts/Build-BobDialogs.ps1`, `common/scripts/Bobiverse-Common.ps1`, and `common/VERSION` (split-repo detection). It runs `Build-BobDialogs.ps1 -Targets status` and uploads artifact `bob-status` (`bob-status.exe` plus sha256). A smoke check requires UTF-16LE `xAI weekly` in that PE and rejects `Cursor / xAI weekly`. Path filters are the workflow file, those dialog/asset trees, the build script, and `bob/tests/test_fr9764_status_build_ci.py`.

**FR #10099 / Digest #9762 implement order:** status sparse CI depends on the same `Build-BobDialogs.ps1 -Targets` work as tray CI (#9763). Open FR #9764 against the **tray FR branch** until tray merges to `main`; use `Closes SimonBarnett/bobiverse#9764` only when the PR base is `main` (non-default bases need MRB hand-close or merge-on-green after rebase).

**FR #9766 Pack:** `Pack-BobiverseRelease.ps1` stages `bob-tray.exe` and `bob-about.exe` from `-TrayArtifactDir` (or `BOB_TRAY_ARTIFACT`), `bob-status.exe` from `-StatusArtifactDir` (or `BOB_STATUS_ARTIFACT`), and `Watch-AgentHealth.exe` from `-WatcherArtifactDir` (or `BOB_WATCHER_ARTIFACT`). The release path must not rebuild those exes. A missing file throws `missing <exe>`.

**FR #6285 / #7179 / #7248 / #9763 / FR #10103 CI (`build-bob-tray.yml`):** GitHub Actions on `windows-latest` sparse-checkouts `bob/tray`, `bob/scripts/Build-BobDialogs.ps1`, `Stage-BobTrayHotpatchArtifact.ps1`, `Write-BobTrayDeployedIdentity.ps1`, `bob_tray_version.py`, `common/scripts/Bobiverse-Common.ps1`, and **`common/VERSION`** (`Test-BobiverseSplitRepo` + `Get-BobiverseRepoPath` legacy aliases). Without `common/VERSION`, sparse CI looked like a flat tree and `Build-BobDialogs.ps1` resolved `third_party\bob-tray\dialogs` under repo root instead of `bob\tray\dialogs` (harvest #10103). It compiles only `bob-tray.exe` and `bob-about.exe` via `Build-BobDialogs.ps1 -Targets "tray,about"` (the tray artifact does not require `bob-status.exe`; status CI is separate). Triggers: `push` to `main` and `pull_request` whenever `bob/tray/**`, `bob/scripts/Build-BobDialogs.ps1`, `.github/workflows/build-bob-tray.yml`, `bob/tests/test_fr6285_tray_build_ci.py`, or `bob/tests/test_fr10103_harvest_tray_sparse_common_version.py` changes (plus `workflow_dispatch`). **FR #7248:** `Stage-BobTrayHotpatchArtifact.ps1` packs those exes **and** the tray display tree (`src\` BobBridge including `Get-BobTrayHover.ps1`, `tools\Watch-BobTray.ps1` and siblings, `assets\`) into the `bob-tray` artifact. `MANIFEST.json` `files` maps each relative path to SHA-256. A smoke check fails if the PE lacks UTF-16LE `xAI weekly` or still embeds `Cursor / xAI weekly` (throw text includes `missing UTF-16LE heading` / `still embeds stale heading`).

**FR #10100 (GHA pwsh):** `Build-BobDialogs.ps1` declares `[string]$Targets`. In workflow `pwsh` steps, always quote comma lists (`-Targets "tray,about"`). Unquoted `tray,about` binds as a string array and fails CI (class MRB #10060).

**WinPS 5.1 Lifecycle parse (FR #9526):** Get-BobTrayPriorProcessHits Get-Process fallback must assign \ before the pscustomobject hashtable. A 	ry/catch as a hashtable value is a ParserError on Windows PowerShell 5.1 and blocks Install-BobTrayHotpatch / Start-BobFleetTray -ForceNew after the tip lands.

**Slab tray hotpatch (FR #7248, no MSI):** download the `bob-tray` artifact. Back up `<install>\tools`, `<install>\src`, `<install>\assets`. Run `Install-BobTrayHotpatch.ps1 -InstallRoot <ai root>\bob -ArtifactDir <unzipped artifact>` (or copy those three folders plus `tools\MANIFEST.json`). **FR #7300:** the installer never writes install-root `MANIFEST.json` — tray identity is `tools\MANIFEST.json` only. Restart the tray with `Start-BobTray.ps1 -ForceNew -SkipTidy -SkipServiceRestart` from an **interactive** session (replaces the prior tray UI only; does **not** restart ircBob). TipForm **Restart** still runs tidy and restarts the ear service. **FR #10559:** do **not** use `-WhatIf` on `Start-BobFleetTray -ForceNew` as a dry run — ForceNew stops run before `-WhatIf` returns. From a Grok/Cursor agent shell, prefer the public launcher above; if the fleet script must run, use WMI `Win32_Process.Create` so the launcher is not parented under the agent job object (see `post-install.md`). Rollback: copy the backup folders back. Hash-check files against `MANIFEST.json` `files`. Copying only `bob-tray.exe` does **not** update TipForm display (Watch-BobTray / Get-BobTrayHover stay old).

## About Plan / Priority versions (FR #8675 / BOB-10)

About (compiled + TipForm fallback) shows non-empty `plan <version>` and `priority <version>` under the bob line.

- **Plan:** first line of `<bob root>\plan\VERSION`, optional short SHA from `plan\BUILD.json` `commit` (7-40 hex). If the stamp is missing, use the bob product version with ` (via bob)`; else `unknown`. Pack/Install/Sync stamp via `Write-BobiversePlanIdentity`.
- **Priority:** first AI-root folder named `priority-agent` or `priority-mcp` (safe default). Read `VERSION`, else `PriorityAgent.exe` ProductVersion. Else `not installed`.
- Headless: `bob-about.exe --versions-out <file>` writes bob/plan/priority lines (CRLF, no BOM). Does not change `--text-out`.
- Readers: `Common.PlanVersion` / `Common.PriorityVersion`; `Get-BobTrayPlanVersion` / `Get-BobTrayPriorityVersion`; `Get-BobComponentVersions`.

## Tray version label (FR #6924 / **FR #7247**)

TipForm, About, and Status show **`bob <MSI VERSION> (<shortsha>)`** when a deployed identity file is present, else **`bob <MSI VERSION>`**. **FR #7300:** the short SHA is the tray component (`tools\MANIFEST.json`); the footer does not paint a differing install-root MANIFEST next to it.

- **Numeric part** comes only from install-root `VERSION` (or `BOBIVERSE_BOB_VERSION`). That file stays the MSI ProductVersion / ARP DisplayVersion (FR #1565 / #2948). Sync and hotpatches must **not** move `VERSION` off the MSI number.
- **Exe short SHA** (what `tools\bob-tray.exe` was built from): `tools\MANIFEST.json` (`source_commit` / `workflow_commit` / `commit` / …) then `tools\provenance.txt`. This is the CI `bob-tray` artifact layout (exes + `MANIFEST.json` in one folder). Copying only the PE into `tools\` without that MANIFEST leaves the exe SHA unknown.
- **Tray footer SHA (FR #7300):** `tools\MANIFEST.json` (tray component). Install-root `MANIFEST.json` is used only when `tools\` has no identity. Hotpatch must not overwrite the root MANIFEST.
- The label is read when the UI is shown (not cached once at process start). Same SHA on both sides collapses to one 7-hex token (FR #6924).
- **Writers:** `bob/scripts/Write-BobTrayDeployedIdentity.ps1` writes **both** install-root and `tools\` `MANIFEST.json` + `provenance.txt` (also called from `Build-BobDialogs.ps1`, `Sync-BobiverseFromRepo.ps1` for bob, `Pack-BobiverseRelease.ps1`, and `build-bob-tray.yml`).
- **Slab CI tray hotpatch (no MSI):** download the `bob-tray` artifact for the desired main SHA. Copy `bob-tray.exe` (and status/about if replacing those) into `<install>\tools\`. Copy `MANIFEST.json` and `provenance.txt` into **`<install>\tools\`** only (FR #7300: never overwrite install-root `MANIFEST.json` for a tray hotpatch). Restart the tray (`Start-BobFleetTray -ForceNew` / TipForm Restart). Footer must show that artifact's 7-hex. Hash-check the PE against `bob-tray.exe.sha256`.
- Readers: `Common.BobVersion` (`BobDialogsCommon.cs`) and `Get-BobTrayProductVersionLabel` (`Watch-BobTray.ps1`) must agree. Offline pins: `bob/tests/test_fr6924_tray_version_label.py`, `bob/tests/test_fr7247_tray_footer_running_build.py`.



## Copilot freshness (FR #6148) + historical-max % (FR #6215)

- `Format-BobCopilotPoolLine` / `Get-BobCopilotFreshness` treat `fetched_at` older than **120 seconds** (FR #7250; or missing/unparseable/far-future) as stale. No `updated HH:mm` stamp.
- A future `resume_at` (dispatch cooldown) does **not** force fresh: age is always from `fetched_at`.
- Stale paint: `Copilot - <value> [stale]` only (never `older than 2 min`). **FR #7299 / #7378:** only the exact `[stale]` token is red (RGB 248,81,73) on TipForm `Add-BobTrayUsageRow` and `BobStatus` UsageRow — OpenCode / Copilot / xAI / extra pools; the rest of the heading keeps normal fg. Keep last remaining %; missing/unparseable `fetched_at` is stale. Unlimited Copilot never paints `0%`. **FR #9781:** GitHub `unlimited=true` (even with `remaining=0` / `overage_permitted=false`) paints as unlimited / full bar; digest `state=ok`. Finite exhausted stays `0% left`. Meter stays left-aligned (FR #6317).
- **FR #6215:** known `reset_at` still paints a countdown using the same `Format-BobResetLabel` convention as other pools (even when stale). Past/missing reset stays omitted.
- **FR #6215:** when `used` and `max_recorded_usage` are known, remaining % is derived from historical max (high-water mark bumped when usage exceeds it --- **not** a contractual quota). Missing/zero denominator paints `unknown`.
- Snapshot fields: `copilot_line`, `copilot_stale_line`, `copilot_fresh_until` (unix seconds), `copilot_bar` (`known`/`pct`/`r`/`g`/`b`), plus digest `max_recorded_usage`. **FR #11403:** TipForm/Status/hover do not paint Copilot; helpers remain for snapshot/dispatch consumers.

## FR #6371 pool tile updated time (and stale)

**FR #7250:** TipForm/Status **do not** paint `updated HH:mm`. The tray re-reads service pool data every **`Get-BobTrayPoolPollSec` = 60** seconds. A reading older than **`Get-BobPoolStaleAfterSec` = 120** seconds (override `BOB_TRAY_POOL_STALE_S`) paints **stale** with the service reason when present — never a remaining % that looks current (FR #7242). Helpers: `Get-BobPoolReadingFreshness`, `Get-BobPoolStaleAfterSec`. Reset countdowns still paint on fresh rows. Tray paint only --- the ear/service stays the sole source of pool data. Offline pins: `bob/tests/test_fr7250_tray_pool_poll_stale.py`, `bob/tests/test_fr6371_tray_pool_updated.py`.

## FR #6301 tray fuel rows and agent starts

OpenCode Go window lines and the Copilot meter use remaining percent: `<title> - <x>% left - <reset>` (OpenCode: `go <window> - <x>% left - <reset>`). Bars paint remaining % green to red. Copilot title is exactly `Copilot` (no included-unlimited prose). 100% used / exhausted paints `0% left`. **FR #7299:** `unlimited=true` paints `Copilot - unlimited` (never `0%` and never `unknown` for that flag). **FR #7371:** demote to used-up / `0% left` only when `remaining=0` and `overage_permitted=false`. Missing historical-max denominator (FR #6215) can still paint `unknown` when the pool is not flagged unlimited. Reset labels come from real digest/API data (`Nd Hh` above 24h, else `Hh Mm`); never invent rem-est text. Stale rows omit the remaining % (FR #7250).

## FR #6317 Copilot layout like OpenCode rows

Superseded for tray **paint** by **FR #11403** (formatters and snapshot fields remain). Former layout: family header plus one left-aligned UsageRow `Copilot - <current text>` with a remaining-% bar.

**Digest-only OpenCode paint:** `Get-BobTrayHover` must not read or overlay `run\opencode-fuel.json` for Status/hover. Digest-known `opencode_windows` always win. When every window error is `no key set`, show that instead of n/a.

**Agent starts (FR #11364 / #11451 / #11393):** tray **Workers** (Grok / Cursor / Open Code) remains until held FR **#11393** removes the submenu; **Start-BobTrayWorkerExe** refuses desktop-cli `mode=agent` before copy/start (FR #11451). Shop traffic is primarily **ircBob cloud** seats; ear `!startworker` may queue tray requests but queuing is not a desktop start when refused. The bullets below describe fuel/OpenCode model wiring for Workers rows and the ear queue path. Agents menu entries (Automatic / Grok / Cursor) were single-entry starts. Enabled rows carry no fuel or quota reason text (FR #7189: fuel never greys a start option). Disabled rows show a specific reason (`not installed`, missing exe, or no `--list-agents`). **FR #6429 / FR #9263 / FR #9588:** Workers shows top-level **OpenCode Free** and **OpenCode Paid** (no Open Code parent submenu; no model picker in the label). Model id comes from the Weights / models webhook (`Opencode-Free` / `Opencode`) at click; tray defaults remain `tray/config/default.json` `models.opencodeFree` (`opencode/deepseek-v4.1-flash-free`) and `models.opencodePaid` (`opencode-go/deepseek-v4-pro`), overridable via `%LOCALAPPDATA%\Bobiverse\tray-models.json`. Launch sets `BOB_OPENCODE_MODEL` on the **child seat process only** (CreateProcessW Unicode env block); the tray process and `run\tray-env.json` are never rewritten with the slot model, and `opencode.jsonc` is not edited. Paid V4 Pro needs OpenCode region **Global**; region/model-unavailable errors must surface clearly (no silent substitute). **FR #7196:** generated `opencode.json` grants **read-only** `external_directory` allow on skill-dag roots only; permission/tool-call text must not look like a model miss; a cheap `opencode models` probe that shows a true provider/region miss posts `needs model: <model> unavailable (<reason>)` (never ready/ACK); mid-job true unavailable writes `GIVEUP`. Hard agent-seat cap remains 2 (FR #2667 / #3181). **FR #8321:** every named start also writes the launched model to `run\clicked-seats.txt` (`nick<TAB>kind<TAB>machine<TAB>model`; legacy 2/3-column lines still parse), and the stop-before-start recycleseat path launches that recorded kind + model with `BOB_<KIND>_MODEL`/`BOB_SEAT_MODEL_PIN` on the child only. A paid seat restarts paid, a free seat restarts free; when the saved model is paused/capped the seat refuses and reports instead of switching. A batch recycle serializes stop+start (all stops before any start) and a restore launch is `-Restore`, bypassing the 2-seat cap (FR #8403).

**Labelled OpenCode keys (Part D):** ear reads `config\opencode-keys\<label>.apikey` (SYSTEM+Administrators ACL) via `Write-BobOpencodeGoApiKey.ps1` or hand-copy; publishes `opencode_account` and `no key set` when absent. TipForm masked set/select menu lands in FR #6309.

Offline pins: `bob/tests/test_fr6301_tray_fuel_agent_starts.py`, `bob/tests/test_fr6429_opencode_tray_submenu.py`, `common/tests/test_fr6301_opencode_keys.py`, `bob/tests/test_mrb6303_docs_pins.py`.

## FR #8698 / BOB-52 Priority no-token gate

**Agents > Priority** (flat click; FR #9269) reads this box's Priority fuel file (`BOB_PRIORITY_FUEL_FILE`, else `%LOCALAPPDATA%\Bobiverse\priority-fuel.json`). When remaining is known zero / status empty: MessageBox dialog, quit the start, tray stays up. Missing or unreadable fuel does not block (unknown passes the gate). Same order as Plan BOB-46. Evidence: `bob/docs/bob-52-priority-no-token-evidence.md`.

## FR #8695 / BOB-53 Priority MCP (mcp.ntsa.uk)

**FR #9269 / BOB-TRAY-UI-08:** Agents > Priority is a flat click that starts `vendor\priority\PriorityAgent.exe` (BOB-50); the Start / Configure MCP submenu is gone. Headless `bob-tray.exe --priority-mcp-configure` still registers Grok user-level server `priority-catalog` at `https://mcp.ntsa.uk/mcp` (same registration PriorityAgent adds); wrong hosts are refused.

- Compiled default `https://mcp.ntsa.uk/mcp`. Optional shipped `tray/config/default.json` key `priorityMcpUrl` is accepted only for scheme `https` and host `mcp.ntsa.uk`. Any other value is rejected and the constant is used. There is no `%LOCALAPPDATA%` override for this key.
- Workflow: `grok mcp list`, `grok mcp add --transport http priority-catalog <url>` only when the entry is absent, then `grok mcp doctor priority-catalog`. A different URL or a `stdio` entry sets `state=wrong` and is not overwritten. `list` failure is `state=list-failed`. A missing `grok` is `state=grok-missing`.
- Doctor is `ok` only when the exit code is 0, the output contains `handshake OK`, and it does not contain `handshake failed`.
- Evidence file: `<root>\run\tray-priority-mcp.json` (`name`, `url`, `state`, `doctor`, `doctorMessage`, `ts`, `version`). One lifecycle line `priority-mcp` carries the same fields and no environment dump. Headless: `bob-tray.exe --priority-mcp-configure <out.json>` (no message box). FR #9269 removed the Configure MCP menu action.
- Grok resolution: `%USERPROFILE%\.grok\bin\grok.exe`, then `grok.exe` / `grok.cmd` / `grok.bat` on `PATH`.

## FR #6309 TipForm OpenCode keys menu

**FR #9264 / BOB-TRAY-UI-04:** OpenCode keys are no longer a top-level tray menu item. About has an **OpenCode keys** button that opens the same Set key / select / Remove key UI (masked PasswordChar dialog; `config\opencode-keys\*.apikey`). Standalone `bob-about.exe` hides the button (no TipForm store). Writes use SYSTEM+Administrators ACL (same as `Write-BobOpencodeGoApiKey.ps1`). Headless test flags: `--opencode-key-write|--opencode-key-select|--opencode-key-remove`. Removing the last key clears digest `opencode_account` via fuel merge `cleared[]`.

## OpenCode windows (FR #6147)

Status snapshot carries `opencode_line`, `opencode_window_lines` and `opencode_bars` for **free** plus Go **rolling / weekly / monthly**. A digest with `opencode_windows=null` (the MarchHare card that showed only `[OC] OpenCode n/a`) still writes those four rows. Unknown bars are empty tracks (`known=false`); they are never filled as 100%. Stale clears the painted percent. Unstarted rolling (`Starts on first use`, no reset) is only used after a completed stats read. A missing helper result stays `unknown`.

There is no OpenCode remaining-quota API. Free percent is 100 only when `opencode models` lists an uncapped free model; otherwise free stays null. Weekly and monthly percents are local `opencode stats --models --days 7|30` cost versus the hardcoded caps, not a provider balance. The 5-hour rolling window and any reset countdown are **not** in `opencode stats`. Reset text is shown only when a record already has `reset_label`.

The ear must not wait on the helper: `Get-BobOpencodeFuel.ps1` runs three `opencode` calls (up to 25s each). `bobreport.py` starts it in the background and polls. A 120s deadline stops that powershell **and its opencode children** (`taskkill /T`), not the parent alone.

`free catalogue` means `opencode models` listed an uncapped free model. It is not a remaining-quota bar. Per-model `7d local $` amounts are `opencode stats --models` cost for the process that ran the CLI, not a provider balance. A service-identity stats table with 0 sessions, 0 messages and no model rows is empty local history: windows stay `unknown`, not `unstarted`, and that document must not replace a cache that already has user sessions or `local_costs`. Rolling with no 5-hour sample is `not measured` (no `0% used`). A fresh local cache is not blanked by a stale digest flag. Cost-versus-cap percents that are still shown are labelled `est`.

**Frozen ear bootstrap.** Allowlisted overlays from `scripts\` are `bobreport` (marker `opencode_install_root`) and `opencode_fuel` (marker `GO_ZEN_USAGE_USER_AGENT`, FR #6263). Every other ear import, including `gitclaim`, comes from the exe embed. An old `scripts\gitclaim.py` is left in place and is not imported. Do not delete scripts to force the embed, and do not copy the rest of `scripts\` over the embed.

**Go zen acquisition (FR #6263 / FR #6996).** Service-owned fetch uses User-Agent `Bobiverse-bobreport/1.0` (same class as digest FR #6144). Key from `BOB_OPENCODE_GO_API_KEY`, `<InstallRoot>\config\opencode-go.apikey` / `config\opencode-keys\`, then the seat user's `%USERPROFILE%\.local\share\opencode\auth.json` (LocalSystem uses backup-semantics read; never logs the value). `opencode.exe` is resolved from `BOB_OPENCODE_EXE`, process WinGet Links, then the interactive user's `AppData\Local\Microsoft\WinGet\Links\opencode.exe` (`BOB_OPENCODE_SEAT_HOME` / console user) so MSI upgrades do not report "not installed" when OpenCode is only on the user PATH. Missing binary with no auth file publishes window error `not installed`; present binary without a Go key stays `no key set`. Publish diag includes `opencode_acquisition=` / `opencode_source=` / `exe_source=` (kinds: json, auth_error, entitlement_error, blocked_1010, rate_limited, unavailable, missing_key, not_installed). Unknown windows stay unknown. Slab-only live verify after merge.

**OpenCode windows on public digest (FR #6265).** Emitter retention of `opencode_windows` with HTTP 204 is not enough: the hub must run a `jeeves.exe` / bobreport built from FR #6147 (`a40d3bbe`) or later so `opencode_windows` is in `_MERGE_PEER_FIELDS` and tray export. Artifact `5f0ac20a` (PR #6212) keeps `pcent.opencode-go` and drops windows. Offline pin: `common/tests/test_fr6265_opencode_windows_full_chain.py`. Slab owns hub rebuild/deploy and live three-window tray verify; null emitter `reset_label` must stay null.

Install the rebuilt `scripts\bob-ear.exe`, pinned `scripts\bobreport.py` (this head), `tools\Get-BobOpencodeFuel.ps1`, and `scripts\opencode_fuel.py`. If the on-disk `bobreport.py` is an older file without `opencode_install_root`, the embed publisher is used and the old file stays. Cache is `<BOB_INSTALL_ROOT>\run\opencode-fuel.json`. Tray sources at `014b9af` are unchanged. The reader call tolerates a `gitclaim` that has no `shop_line_resets_bored_clock`.


**FR #7147 (digest start_model on seat list).** TipForm/Status worker lines read digest workers[].kind, start_model, and model_mismatch (ear-owned; tray never invents model ids). Format: {nick}: [{kind}/{start_model}!] {idle|work} — bang only when mismatch. Missing fields keep the legacy {nick}: {idle|work} shape. No secrets. The route from that Status nick to the chosen OpenCode model is in `bob-worker.md` (FR #8734 / BOB-29). Tray log access is **About → Show logs** (FR #8677 / BOB-09; FR #9261 / #9487 removed top-level Open log), which opens `watch_bob_tray.log`, not `logs\seat-<nick>.log`.

* **FR #9471 HealEngine storm:** after 3 relaunch attempts / 5 min, host writes `run/startworker/engine.storm`, CrashHook once, then one forced **Reload engine** so `!startworker` can leave `engine_stale` silence. TipForm shows `engine_restart_storm` while the stamp is fresh; operator may also use menu **Reload engine**.
* **FR #9513 / #9522 engine.wake:** on `engine_stale` NACK the ear writes `run/startworker/engine.wake` and queues `reload` in `tray-cmd.txt`. TipForm host **TakeWake** (FR #9522) consumes `engine.wake` beside **TakeReload** and calls **ReloadEngine** once. TipForm paints `engine_stale_wake` while the stamp remains. **Merge closing an FR ≠ host healed** — recycle the ear (new `startworker` tip) and **Reload engine** / rebuild tray on the shop until `!startworker` ACKs and workers>0; a NACK that still lacks `wake requested` / `wake pending` means the ear tip lags.

## FR #9750 Copilot task lines

`Format-BobCopilotTaskLines` exports `copilot_task_lines` on hover/snapshot (**FR #11403**: tray does not paint them). Jobs are not painted under `machines.*` / no synthetic `machines.copilot` seat.

## FR #11403 Remove Copilot from systray digest paint

TipForm (`Rebuild-BobTrayTiles`), compiled Status (`BobStatus.cs` Render), and hover body/jobs omit Copilot pool bars and `digest.copilot.tasks`. Digest export, `tray-status.json`, and `tray-digest-pools.json` keep Copilot fields. Seat dispatch unchanged (#11362). Offline pin: `bob/tests/test_fr11403_tray_no_copilot_paint.py`.
