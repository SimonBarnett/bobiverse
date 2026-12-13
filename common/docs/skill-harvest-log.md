# Skill harvest log


## 2026-12-09 - Airc nick silent while the service is still running

| Field | Value |
|-------|-------|
| Lesson | A Running Airc process that has dropped IRC is not healed by sc start (1056). Hide SDDL can make even an elevated token OpenService 5. SYSTEM stop, wait for STOPPED, then start, then an echo DONE, is the recovery. Ship a SYSTEM watchdog binary (FR #14171). Do not delete the schtask before reading Last Result. |
| Evidence | apidev_console silent from 2026-12-08 17:04 until 2026-12-09 09:33 after stop/start. Ear outbox caught up the whole time. |
| Refs | Refs SimonBarnett/bobiverse#14171 |

## 2026-12-08 - BUILD v1 remote recipe when chair has no local build.yml

| Field | Value |
|-------|-------|
| Lesson | Packaged chair without local build.yml: BUILD v1 accept must call load_recipe_for_build_v1_route (route ref=/recipe=) not load_recipe_from_candidates only. |
| Evidence | MRB #14100 / FR #14092; intake in_ens_4b4f23d4ac29 |
| Refs | Closes SimonBarnett/bobiverse#14101 |

## 2026-12-08 - Airc MSI 1603 custom-action log + gitjobs sqlcmd DC

| Field | Value |
|-------|-------|
| Lesson | Airc MSI 1603 rollback: read custom-action log before AV blame; embedded console secret once per install; build-airc-msi 3.0.x; release URL tag needs v; Node 22 npm-cli.js not PATH npm 5 npm ci; gitjobs watcher sqlcmd dies on unreachable DC with ErrorAction Stop. |
| Evidence | FR #14094 intake in_ens_0516aa1ec12a; session airc 4.0.0 MSI rollback + gitjobs watcher |
| Refs | Closes SimonBarnett/bobiverse#14094 |

## 2026-11-28 - GHA pwsh quote Build-BobDialogs -Targets

| Field | Value |
|-------|-------|
| Lesson | GitHub Actions pwsh: quote comma lists for `[string]$Targets` on Build-BobDialogs (`-Targets "tray,about"`). |
| Evidence | MRB #10060 build-bob-tray failure; intake harvest #10100 |
| Refs | Closes SimonBarnett/bobiverse#10100 |

## 2026-11-28 - Digest #9762 tray/status CI PR bases

| Field | Value |
|-------|-------|
| Lesson | Status sparse CI (#9764) shares Build-BobDialogs -Targets with tray (#9763); stack status PR on the tray branch until tray merges; Closes auto-links only when PR base is main. |
| Evidence | Digest #9762 children #10060/#10061/#10064; intake harvest #10099 |
| Refs | Closes SimonBarnett/bobiverse#10099

## 2026-11-23 - FR #9344 monitor D3 release + paid OC pin + airc not-op

| Field | Value |
|-------|-------|
| Lesson | Until BOB-G1: unhold digest alone leaves Depends-on OPEN blocked under live D3 (close digest / clear Depends-on). TipForm OpenCode free unless BOB_OPENCODE_MODEL paid pin; free OC = FR/FIX only. Cross-machine ear airc -> exit=126 not-op (same-machine ear or RDP/WinRM). |
| Evidence | MarchHare monitor session; assign refused depends-on open #9147 then ok after close; airc-replies.jsonl DONE exit=126 not-op. |
| Refs | Closes SimonBarnett/bobiverse#9344; books bobiverse-jeeves-monitor / bobiverse-bob-worker / bobiverse-airc-commands |
## 2026-11-21 — Ergo/chair host cutover: walrus (ionos deprecated)

| Field | Value |
|-------|-------|
| Lesson | Living docs/skills: Ergo (`BobIrcd`) + `ircJeeves` + BobCallback chair-host ops run on **walrus**; **ionos is deprecated**. Sync/compose, Restart-Service ircJeeves, intake allowlist heal, and chair `require_machine` guidance name walrus. Product `gitclaim` pin/cue tables and DIGEST_ID_FOLD still need a code FR to retarget ionos→walrus. |
| Evidence | Operator: ionos deprecated; ergo and jeeves now on walrus. Updated jeeves/common docs + skills. |
| Refs | Closes product pin-retarget tracking via #8653 |

## 2026-10-05 — FR #2575 / MRB #2576 STATUS out id= StdOut

| Field | Value |
|-------|-------|
| Lesson | STATUS must emit `out id= seq=` before DONE so Invoke-AircRemote ConvertFrom fills StdOut; bare STATUS + DONE alone leaves Wait green with empty Out. |
| Evidence | PR #2576; test_fr2575_status_out_id_frame; hostile test_mrb2576_hostile_status_stdout |
| Refs | SimonBarnett/bobiverse#2575 SimonBarnett/bobiverse#2576 |
## 2026-10-05 — FR #2570 airc STATUS Heard: strip + DONE id=

| Field | Value |
|-------|-------|
| Lesson | Console must sanitize bobtalk/Halloy `@nick … Heard:` before verb/shell; STATUS pins `id=` and emits `DONE id=… exit=0` for ReplyFile Wait; never point `-ReplyFile` at a non-ear `.jsonl`. |
| Evidence | FR #2570; sanitize_console_operator_text; parse_job_verb id= prefix; Invoke-AircRemote Status branch |
| Refs | SimonBarnett/bobiverse#2570 |
## 2026-10-05 - FR #2564 MSI UI 1603 / rollback recover

| Field | Value |
|-------|-------|
| Lesson | UI msiexec must use `/l*v` under `%ProgramData%\Bobiverse\logs`; Install CA logs there too; on RunInstall failure WiX RollbackRecover + Install catch best-effort Start-Service so ircBob/Airc are not left Stopped; assert MSI ProductVersion vs InstallRoot VERSION. Prefer self-update over parallel UI msiexec while Apply holds the mutex. |
| Evidence | FR #2564; Recover-BobiverseService; Pack RollbackRecover; post-install.md; fleet-ops known-failure row |
| Refs | SimonBarnett/bobiverse#2564 |

## 2026-10-05 - FR #2563 / MRB #2565 self-update backup soft-fail

| Field | Value |
|-------|-------|
| Lesson | Apply backup robocopy >=8 must not burn MaxAttempts: exclude volatile paths, retry+log errors, record `backup-failed` with `-NoCount`, `Ensure-ServiceRunning` after pre-msi abort; `-ForceCheck` clears blocked-loop-guard. |
| Evidence | PR #2565; post-install Self-update backup section; hostile test_mrb2565_hostile_backup_softfail.py |
| Refs | SimonBarnett/bobiverse#2563 SimonBarnett/bobiverse#2565 |


## 2026-10-04 - Airc MSI AppParameters identity preserve (harvest #1583)

| Lesson | Fix / book |
|---|---|
| MSI upgrade invents ConsoleHome | Read live AppParameters, then airc-install.json, before profile defaults (FR #1552 / PR #1570) |

Books: `airc/.grok/skills/bobiverse-airc/SKILL.md`, `airc/.grok/skills/bobiverse-airc-troubleshooting/SKILL.md`.

## 2026-10-05 FR #2447 / #2511 airc MSI re-pack after HomePath

- Script fixes on main do not update shipped MSIs; Quiet Apply runs the packaged copy until Pack + Assert + upload.
- After Install-AircConsole ASCII/$HomePath (#2501), re-pack airc, replace GitHub release assets, Assert-BobiverseReleaseAssets, then Apply (clear loop-guard if prior msiexec-timeout on the broken CA).
- Pack offline: seed `common/third_party/nssm` and `wix` from a known-good install when nssm.cc/WiX zip fetch fails.

## 2026-10-05 — FR #2448 empty-offer operator playbook

| Field | Value |
|-------|-------|
| Lesson | When seats hear nothing queued but unaccepted pins remain, read chair-log format_empty_offer_detail (require_machine/ledger/out-of-focus); check shop workers on the pin machine; clear seat-ledger giveup once; file unpinned work. queue_flow finds pin-only empty offer for idle seats after >10m (FR #2448; root-cause #2446). |
| Evidence | FR #2448; docs empty-offer-playbook.md; queue_flow starve watch |
| Refs | SimonBarnett/bobiverse#2448 SimonBarnett/bobiverse#2446 |

## 2026-10-05 — MRB #2442 Build-BobWatcher separate stdout/stderr

| Field | Value |
|-------|-------|
| Lesson | Start-Process rejects identical RedirectStandardOutput and RedirectStandardError paths; PyInstaller builders must use separate stdout/stderr log files (Build-BobWatcher now matches Build-BobWorker/Build-Jeeves). |
| Evidence | FR #2441 / PR #2442; live Watch-AgentHealth.exe build on MRB #2442; hostile docs |
| Refs | SimonBarnett/bobiverse#2441 SimonBarnett/bobiverse#2442 |

## 2026-10-05 — MRB #2438 C# CrashHook skip probe/do-not-file

| Field | Value |
|-------|-------|
| Lesson | C# CrashHook must mirror Python crash_report.should_skip_report: skip exe probe/crash-probe/crash_probe and message/body/title with do-not-file or probe-shape-only before intake or spool; FlushSpool must drop matching payloads. |
| Evidence | FR #2436 / PR #2438; hostile MRB #2438 docs |
| Refs | SimonBarnett/bobiverse#2436 SimonBarnett/bobiverse#2438 SimonBarnett/bobiverse#2431 |

## 2026-10-05 — MRB #2426 FR DONE PASS strip + MRB FAIL url

| Field | Value |
|-------|-------|
| Lesson | FR DONE must be url-only (no PASS/FAIL); shop_listen strips mistaken PASS/FAIL on FR and keeps the PR url so ACC clears. MRB/UAT FAIL with a URL as the next token must set result=FAIL and url=<url>, not glue the URL into result. |
| Evidence | FR #2419 / PR #2426; fix/hostile MRB #2426 |
| Refs | SimonBarnett/bobiverse#2419 SimonBarnett/bobiverse#2426 |

## 2026-10-05 — MRB #2416 crash hook spool on dedupe-comment fail

| Field | Value |
|-------|-------|
| Lesson | Unhandled exe crashes must file or spool: when an open crash-sig twin exists but gh comment fails, spool under LOCALAPPDATA/Bobiverse/crash-spool (or BOB_CRASH_SPOOL) and flush on next install — never drop the report. |
| Evidence | FR #2411 / PR #2416; fix PR #2422; hostile MRB #2416 docs |
| Refs | SimonBarnett/bobiverse#2411 SimonBarnett/bobiverse#2416 SimonBarnett/bobiverse#2422 |

## 2026-10-05 — MRB #2415 jeeves maintenance agent after heal

| Field | Value |
|-------|-------|
| Lesson | After jeeves.exe --heal still exits non-zero, start ONE bob-worker --mode maintenance in first fixed-disk \\ai\\jeeves (or BOB_AI_ROOT); single-instance lock + 30m cooldown; log every spawn/skip; dry-run logs would_spawn without lock/cooldown stamp; dead lock PID must clear before re-spawn; opt out --no-maintenance-agent. |
| Evidence | FR #2412 / PR #2415; hostile MRB #2415 docs follow-up |
| Refs | SimonBarnett/bobiverse#2412 SimonBarnett/bobiverse#2415 |


## 2026-10-05 — MRB #2410 harvest-log C0 strip

| Field | Value |
|-------|-------|
| Lesson | skill-harvest-log.md must stay free of C0 controls (especially backspace) that eat the leading letter on Books book ids; gate with no-C0 + book-name lint tests and drop duplicate consecutive Books lines after repair. |
| Evidence | FR #2408 / PR #2410; hostile MRB #2410 docs follow-up |
| Refs | SimonBarnett/bobiverse#2408 SimonBarnett/bobiverse#2410 |


## 2026-10-05 — skill #2406 PyInstaller UAT static check

| Field | Value |
|-------|-------|
| Lesson | One-file PyInstaller exes false-fail outer-PE Select-String for free-rx/_OUT_FREE_RX; extract bob_worker.pyc or run BoredEmitter free-rx tests / outbox GIVEUP. Literal reason=free is composed at runtime. |
| Evidence | FR #232 ionos MSI verify; skill promote #2406 |
| Refs | SimonBarnett/bobiverse#2406 SimonBarnett/bobiverse#232 |


## 2026-10-05 — MRB #2403 frozen airc.exe Sync/Update

| Field | Value |
|-------|-------|
| Lesson | Hostile tests for kick_frozen_service_start_hooks must assert airc\\airc.exe install-root resolution, BOBIVERSE_NO_UPDATE skip, and Sync-then-Update arg parity with Start-AircConsole -ServiceMode — string-contains alone is not enough. |
| Evidence | MRB #2403 on PR #2403; follow-up docs PR |
| Refs | SimonBarnett/bobiverse#2403 SimonBarnett/bobiverse#2401 |


## 2026-10-05 — MRB #2386 ack-miss nothing-queued clear

| Field | Value |
|-------|-------|
| Lesson | AssignAckMiss.note_inject must parse FROM body before is_nothing_queued (full FROM lines never match); clear on idle so a withdrawn assign does not remind/recycle. |
| Evidence | Hostile MRB #2386 on PR #2386; tip left elif is_nothing_queued: pass |
| Refs | SimonBarnett/bobiverse#2386 SimonBarnett/bobiverse#2383 |


## 2026-10-05 - Merged fix(mrb-N) must not re-offer as MRB (MRB #2376 / FR #2375)

| Lesson | Fix |
|--------|-----|
| After FAIL+fix, merged self-authored `fix(mrb-N)` stayed ACC / unaccepted and was re-offered (author GIVEUP self-MRB) | `mrb_row_offerable` rejects fix titles; closed+merged webhook moves ACC→done `MERGED` and stamps `mrb_done` |
## 2026-10-05 - !bored stale busy after lost DONE (FR #2369 / MRB #2371+#2373)

| Lesson | Fix |
|--------|-----|
| Digest `doing` after lost DONE made `bored_gate` nak-busy forever (6h fleet stall) | `release_stale_busy` on busy: drop ACC older than `BUSY_STALE_S` (or absent), clear digest doing, stamp `STALE_BUSY`; recent ACC still busy |
## 2026-10-05 - Airc NSSM DisplayName / Default home (FR #2355)

| Lesson | Fix |
|--------|-----|
| Live DisplayName stayed literal #{machine}; AppParameters ConsoleHome under Users\Default survived upgrades via FR #1552 identity restore | Expand DisplayName with MachineId (FR #1546); remap Default ConsoleHome to <install>\home after prior-identity restore; identity-reconcile must not restore Default homes |
## 2026-10-05 - Scratch --home must not merge agentic-irc (MRB #2357 / FR #2350)

| Lesson | Fix |
|--------|-----|
| bob-ear `--home` scratch under `%TEMP%` still merged `~/.agentic-irc-bobiverse` (queue/secrets/*.legacy) | `home_allows_legacy_migrate` gates auto-migrate to canonical basenames; opt-in `BOB_MIGRATE_LEGACY`; opt-out `BOB_HOME_NO_MIGRATE`; `old_homes=` still intentional |
## 2026-10-05 - Release must ship airc+jeeves MSI too (FR #2354)

| Lesson | Fix |
|--------|-----|
| VERSION bump / UAT release uploaded only `bob-<ver>.msi`; airc Check returned `no-matching-asset` while InstallRoot VERSION already at the tag | Always `Pack-BobiverseRelease -Product all` and upload each product `.msi` + `.msi.sha256`; gate with `Assert-BobiverseReleaseAssets.ps1` before DONE |
## 2026-10-05 - Queue body[:500] must keep require_machine pins (MRB #2319 / FR #2312)

| Lesson | Fix |
|--------|-----|
| Enqueue stored `body[:500]`, dropping a trailing dedicated `require_machine:` / `=` pin (e.g. #1714 past char 500), so `require_machine` stayed null and non-matching seats got the offer | `gitclaim._body_for_queue` appends missing pin lines after the truncate window; hard-pin `bobiverse#1714` -> ionos; stamp on append. Hostile: equals-form, blank-line, row-only refresh, ce-priority pin |
## 2026-10-04 - Skills-only promote from worktree (harvest #2318)

| Lesson | Fix |
|--------|-----|
| Promote Jeeves maintenance skills while install main tip is dirty with local gitclaim/callback experiments | Worktree from `origin/main`; skills/docs only; leave dirty product scripts uncommitted on the install tip. Sibling playbook PR #2317 |

Books: harvest-agent-skills.

## 2026-10-04 - Jeeves silent to operator / unverified WHOIS (harvest #2179)

| Lesson | Fix |
|--------|-----|
| Operator sees Jeeves "not responding" while shop still assigns | Check `chan-privs` for unverified WHOIS on the operator nick; `Restart-Service ircJeeves` to refresh; do not restart BobIrcd; leave worker seats alone |

Books: bobiverse-jeeves-troubleshooting.

## 2026-10-04 - Harvest promote MRB merge order (harvest #2296)

| Lesson | Fix |
|--------|-----|
| MRB of a harvest promote: merge skill PR first, then one `docs/mrb-N` hostile-test PR from new main; verify `Closes` closed the skill issue before DONE PASS | Documented in bobiverse-bob-job-mrb. Example: #2289 then docs #2295 |

Books: bobiverse-bob-job-mrb.

## 2026-10-04 - nothing queued = focus + require_machine gate (harvest #2285)

| Lesson | Fix |
|--------|-----|
| Jeeves `nothing queued` / empty hand-out while dozens of unaccepted FRs exist | Count focus-repo unaccepted vs offerable-to-live-seats after `require_machine` / author-seat gates; file often full, offer set tiny under strict focus. Extends #2243. Documented in bobiverse-jeeves-monitor + bob-job-irc |

Books: bobiverse-jeeves-monitor, bobiverse-bob-job-irc.

## 2026-10-04 - Ear channel_list DIGEST_ID_FOLD (harvest #2280 / MRB #2262 / #2279)

| Lesson | Fix |
|--------|-----|
| Ear channel_list helpers must fold DIGEST_ID_FOLD aliases (ionos->win-mpre8vi4u6u, dev1->ce-priority-dev1) so Start-Bob / tests never target #ionos | inbound_transcript.canonical_machine_id via bobreport.fold_machine_id; FLEET_EAR_MACHINES uses canonical ids. Product fix PR #2279 |

Books: bobiverse-bob, bob/docs/bob-ear.md, inbound_transcript.

## 2026-10-04 - CONFLICTING fix PR re-merge before REST (harvest #2274)

| Lesson | Fix |
|--------|-----|
| Harvest/MRB fix PRs CONFLICTING on `skill-harvest-log.md`: one fix PR from `origin/main` keep-both; if that fix PR itself conflicts with newer main before merge, merge `origin/main` keep-both into the fix tip **again** before REST/`gh pr merge` | Documented in `bobiverse-bob-job-mrb` + `harvest-agent-skills`. Example: MRB #2241 → #2272 (`64e09e1` keep-both then merge) |

Books: bobiverse-bob-job-mrb, harvest-agent-skills.

## 2026-10-04 - twin-DONE harvest loop skip (FR #2237)

| Lesson | Fix |
|--------|-----|
| Harvest of twin/already-fixed DONE sessions re-files skill twins that Jeeves re-offers as FR (nested stack) | `Invoke-BobiverseHarvest` skips twin-DONE-only summaries (like FR #936 GIVEUP loop); harvest skill documents skip |

## 2026-10-04 - jeeves.exe chair+HTTP foundation (FR #1993)

| Lesson | Fix |
|--------|-----|
| Dual BobCallback/chair processes fight git-claim.lock / digest.lock | WP0 spec `jeeves/docs/jeeves-exe-self-heal.md`; WP1 `jeeves_main` + in-proc RLock + instance mutex; append WP2+ on living #1993 with Refs only (never Closes / never twin WPs) |

Books: `jeeves_main`, `jeeves_locks`, bobiverse-jeeves. Living FR: #1993.


## 2026-10-04 - Hand-out empty under focus (harvest #2243)

| Lesson | Fix |
|--------|-----|
| !bored / hand-out empty while many ungated FRs exist outside focus | Count focus-repo unaccepted MRB/FR first; outside-focus ungated rows do not offer under strict focus; re-enqueue open PRs as MRB; clear digest busy only for merged PRs not in accepted (keep seats busy #1967) |

Books: `bobiverse-jeeves-monitor`.


## 2026-10-04 - Living ionos architecture FR (harvest #1989 / FR #1993)

| Lesson | Fix |
|--------|-----|
| Approved chair+HTTP / self-test plans for ionos | One bobiverse FR with require_machine: ionos; append WP evidence to the same body; do not twin FRs |

Books: bobiverse-jeeves. Living FR: #1993.

## 2026-10-04 - BobCallback report probe >=20s (harvest #2057 / FR #1993)

| Lesson | Fix |
|--------|-----|
| curl/IWR max-time 4s false-alarms under digest.lock while LISTEN+longer probe is 200 | Use --max-time / -TimeoutSec >= 20 for /bob/v1/report; Watch-BobWebhooks.ps1 = 20s |

Books: bobiverse-jeeves-monitor, bobiverse-jeeves-troubleshooting. Living architecture FR #1993.

## 2026-10-04 - Intake linked_existing_pr (FR #1812 / harvest #2013)

| Lesson | Fix |
|--------|-----|
| Harvest/skill intake with a pull URL must not open a second skill issue | linked_existing_pr + draft_pr_error logging; skip_fr harvest_pr_summary for via-intake+skill PR-opened receipts. Product PR #2012 |

Books: harvest, harvest-agent-skills.

## 2026-10-04 - living FR re-file when intake is harvest-only (harvest #2001)

| Lesson | Fix |
|--------|-----|
| If intake FR vanishes into harvest-only receipts, re-file with gh issue create --label feature-request and treat that number as the living FR | Documented in harvest + harvest-agent-skills. Example living FR: #1993 jeeves.exe. |

## 2026-10-04 - Quiet MSI Node soft-fail under SYSTEM (FR #1825 / harvest #2020)

| Lesson | Fix |
|--------|-----|
| Per-user WindowsApps winget fails under LocalSystem; node hard-fail -> msiexec 1603 | Prefer pinned nodejs.org x64 MSI (ALLUSERS=1); soft-fail git/python/node with WARN; product PR #2019 |

Books: bobiverse-fleet-ops, common/docs/post-install.md.

## 2026-10-04 - intake/BobCallback/ARR 502 ops pin ionos (FR #1899)

| Lesson | Fix / book |
|---|---|
| Chair offered intake 502 / BobCallback / ARR reverse-proxy FRs to flamingo | Stamp require_machine=ionos from title/body cues (intake+502, BobCallback+:7700, ARR/reverse-proxy+/bob/v1) |

Books: `common/scripts/gitclaim.py`. Related body-line pin: FR #1824.
Pre-bobiverse harvest diaries (agentic_build / agentic_irc / bob-design-uat) remain under `docs/archive/*/docs/skill-harvest-log.md` for provenance. Do not treat those paths or product names as live. This file is the live bobiverse index (FR #806).


## 2026-10-04 - Keep seats busy / no casual clear_seat_doing (harvest #1967)

| Lesson | Fix |
|--------|-----|
| Operator: stop clearing digest busy on working seats; only clear true stale busy (accepted empty + orphan blocking !bored) | CAST IRON in bobiverse-jeeves-monitor + monitor-start report-only defaults; seats_stuck_doing remediation requires --force-orphan-busy |

## 2026-10-04 - seats_stuck_doing false busy after DONE (harvest #1712)

| Lesson | Fix / book |
|---|---|
| digest doing + accepted empty after DONE | Stale working_on; do not !assign or kill seat |
| Remediation | Report-only by default (see #1967 keep seats busy); force-orphan clear only when accepted empty |

Books: `bobiverse-jeeves-monitor`, TipForm note in `bobiverse-bob`. Twin #1713.

## 2026-10-04 - skill-harvest-log rebase keep-both (FR #1757 / #1750)

| Lesson | Fix |
|--------|-----|
| Harvest PRs that touch skill-harvest-log.md must rebase onto main before MRB merge when parallel promotes landed; one fix PR must keep both dated sections | Documented in harvest-agent-skills + bobiverse-bob-job-mrb. Evidence: MRB #1741 FAIL-fixed via #1750 (TipForm + ionos-pin sections both kept). |

## 2026-10-04 - job-uat drop needs-mrb1 GIVEUP gate (FR #1830)

| Lesson | Fix |
|--------|-----|
| Harvested UAT gates must not teach ACK/GIVEUP wait-for-needs-mrb1 | bobiverse-bob-job-uat: CAST IRON ban; human gate is needs-human only (with #1717/#1526). |

## 2026-10-04 - Harvest intake links existing PR (FR #1812)

| Lesson | Fix |
|--------|-----|
| kind=harvest/skill with no files but body/title cites pull/N filed a second skill issue (filed_issue_fallback) and queued duplicate FR work | intake links existing PR (`linked_existing_pr`); log draft_pr_error; skip_fr `harvest_pr_summary` for via-intake+skill PR-opened receipts; harvest `-ExistingPrUrl` |
## 2026-10-04 - Body-line require_machine pin (FR #1824 / #1843)

| Lesson | Fix |
|--------|-----|
| Dedicated body line `require_machine: ionos` was ignored (FR #1508 blocked inline evidence); flamingo got ionos-only offers | Honor MULTILINE `^require_machine[:=]` pin lines in body cues; keep inline evidence unpinned |

## 2026-10-04 - Fix-PR race after DONE PASS (harvest #1981 / MRB #1847)

| Lesson | Fix |
|--------|-----|
| Fix PR can race CONFLICTING and close unmerged after DONE PASS | Immediately open a land PR from the known-good tip onto current main; merge; verify origin/main has the lesson before ending |

Books: bobiverse-bob-job-mrb. Example land: PR #1979 after #1977 race.

## 2026-10-04 - BobCallback multi-supervisor refuse (FR #1767 / #1831)

| Lesson | Fix |
|--------|-----|
| Two Start-BobCallbackSupervised parents fight digest.lock → public INTAKE 502 | Wrapper refuses second parent; Start-Jeeves/Register count parents and prefer schtasks /Run; health treats Ready without LISTEN as finding |

## 2026-10-04 - Honor require_machine stamps with ACK/GIVEUP (harvest #1688)

| Lesson | Fix |
|--------|-----|
| Chair offered require_machine=ionos work to marchhare/flamingo; seats must not attempt it | ACK then GIVEUP with require_machine=<mid> in the reason; file intake for wrong-shop offers (class of #1687). Documented in bob-job-fr + bob-job-irc. |

## 2026-10-04 - Agent-folder path rewrite lookbehind + Pack BOM (FR #1704 / harvest #1711)

| Lesson | Fix |
|--------|-----|
| Sync-BobiverseAgentFolders must regex-rewrite only bare .\scripts\ ((?<!\.) lookbehind); plain Replace triples dots in ..\scripts\. Double-encoded UTF-8 BOM makes WinPS 5.1 refuse Pack-BobiverseRelease.ps1 | Documented in `bobiverse-fleet-ops`. Product: PR #1709 / nits #1710 |

## 2026-10-04 - Never Closes skill harvest from unrelated PR (harvest #1674)

| Lesson | Fix |
|--------|-----|
| Never Closes a label:skill harvest issue from an unrelated docs/vendor PR; use Refs and close the harvest record separately when lessons are already on main | Documented in job-fr, job-mrb, harvest-agent-skills. MRB #1660 FAIL-fixed via #1670 |
## 2026-10-04 - tray SkipTidy autostart + ACCEPTABLE partial-FR drift (harvest #1663)

| Lesson | Fix / book |
|---|---|
| ONLOGON/shortcuts kill seats | Autostart uses -ForceNew -SkipTidy; TipForm Restart still tidies (FR #1636 / PR #1645) |
| Partial FR with follow-ups | ACCEPTABLE drift for MRB PASS when follow-up issues are explicit |

Books: `bobiverse-bob`, troubleshooting, `bobiverse-bob-job-mrb`. Twin #1681 (watchdog SkipTidy).
## 2026-10-04 - Post-DONE harvest_hold is not starve (harvest #1665)

| Lesson | Fix |
|--------|-----|
| idle+ungated during BoredEmitter harvest_hold (~90s after DONE) is not true starve; expect !bored after hold; suppress orphan/giveup/queue_flow false alarms | Documented in `bobiverse-jeeves-monitor` + `bobiverse-bob-worker`. Related false-starve gates: FR #1622/#1625/#1652 / PR #1654 |

## 2026-10-04 - Conflict-marker CAST IRON before merge (FR #1634 / harvest #1657)

| Lesson | Fix |
|--------|-----|
| Run check_conflict_markers.py before every gh pr merge; never fold just because the PR is behind (FR #4649: fold only when CONFLICTING/DIRTY or CI failed on a main-fixed issue); close harvest twins as not planned; Duplicates closed body nit OK without a fix PR when tests green | Documented in `bobiverse-bob-job-mrb` + FR pointer. Product/CI: PR #1640. Overlaps harvest #1647 behind-main/nits notes. |

## 2026-10-04 - MRB behind-main + body/docs nits (harvest #1647)

| Lesson | Fix / book |
|---|---|
| PR head behind main | Never fold just because the PR is behind (FR #4649). Fold only when CONFLICTING/DIRTY or CI failed on a main-fixed issue |
| Additive hostile tests | Land on docs/mrb-N, never push onto PR under review |
| Body/docs-only nits + green tests | PASS without separate fix PR; close harvest twins as not planned |

Book: `bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md`.

## 2026-10-04 - Get-Asset fail-closed + Airc Fleet ServiceMode (FR #1545 / harvest #1590)

| Lesson | Fix |
|--------|-----|
| Never splat via PowerShell automatic $args in wrappers; Get-Asset must fail-closed (timeout/curl) so Apply can Set-Failure download-failed and release the mutex | Documented in `bobiverse-fleet-ops` + `bobiverse-airc`. Product: PR #1561 / nits #1588 |

## 2026-10-04 - Skill diff orphan continuation FAIL (harvest #1616)

| Lesson | Fix |
|--------|-----|
| Hostile-read skill diffs line-by-line: a mid-bullet insert that leaves orphan continuation text is an MRB FAIL even when code is green | Documented in bobiverse-bob-job-mrb. Product restore: PR #1610 after #1608 |

## 2026-10-04 - CONFLICTING/superseded MRB FAIL (harvest #1609)

| Lesson | Fix |
|--------|-----|
| MRB of CONFLICTING PR when twin FR already closed by another merge: FAIL board, close the duplicate PR, DONE FAIL; do not force-merge. CONFLICTING with open acceptance still uses one fix/rebase PR. | Documented in bobiverse-bob-job-mrb + troubleshooting row in bobiverse-bob-job-irc. Absorbs #1756/#1736/#1730 twins. |

## 2026-10-04 - FR #1546 / PR #1560 Airc ReplyFile + console logs (harvest #1567)

| Lesson | Fix |
|--------|-----|
| `Invoke-AircRemote -ReplyFile` needs ear capture of `*_console` Query lines to `home/airc-replies.jsonl` plus helper poll until DONE; NSSM AppStdout under install logs with timestamps and keepalive rate-limit | Promoted into `airc/.grok/skills/bobiverse-airc`, `bobiverse-airc-troubleshooting`, and `bob/.grok/skills/bobiverse-bob-commands` (code already on main via PR #1560) |

## 2026-10-04 - StrictMode @() before .Count (FR #1664 / harvest #1689)

| Lesson | Fix |
|--------|-----|
| PowerShell StrictMode: Sort-Object/Where-Object of one item is a scalar - wrap with @() before .Count; leave separate FreeGB capacity FRs open | Documented in `bobiverse-fleet-ops` + `bobiverse-bob-job-fr`. Product: PR #1672. Related soft-cap conflict playbook: harvest #1694 |
## 2026-10-04 - Never stamp needs-mrb1 (harvest #1717 / FR #1526)

| Lesson | Fix |
|--------|-----|
| CAST IRON: do not create, stamp, or apply needs-mrb1/mrb1. needs-human is the real human gate. Leftover label on the repo is inert for offers | Updated harvest + job-fr + jeeves-monitor. Product already on main via PR #1526 |

## 2026-10-04 - Self-MRB GIVEUP wire (harvest #1603)

| Lesson | Fix |
|--------|-----|
| Never self-MRB a PR this seat opened; GIVEUP with self-MRB reason so another seat can hostile-review (and rebase if DIRTY) | Documented wire in bobiverse-bob-job-mrb + bobiverse-bob-job-irc. NACK only if spotted before ACK/work. |

## 2026-10-04 - TipForm stale worker lines (FR #1553 / harvest #1562)

| Lesson | Fix |
|--------|-----|
| TipForm looks stuck while seats are busy: BobCallback flaps + Get-BobTrayHover hung WinForms poll + lagging worker_list | Sync workers from digest/report on a non-UI timer; never block refresh on hover; roll working_on from worker_list; heal callback with Start-BobCallbackSupervised. Documented in bobiverse-bob + troubleshooting. Product: PR #1576 / #1495 / #1555 |

## 2026-10-04 - Monitor StartPending/idle+ungated -> require_machine=ionos (FR #1550 / harvest #1580)

| Lesson | Fix |
|--------|-----|
| Monitor filings about ircJeeves StartPending or idle seats + ungated offerable were offered to marchhare | gitclaim title/body cues stamp require_machine=ionos (PR #1574). Document in jeeves-monitor + bob-job-fr; put cue words in intake titles. |

## 2026-10-04 - Skill-offer idle_seats expected + callback timeout recover (harvest #1705)

| Lesson | Fix |
|--------|-----|
| BobCallback curl timeout with LISTEN can recover 200 without restart; skill flood in ungated_offerable after FR #1682 is expected until consolidate PRs land; exclude w-mh-* from idle_seats | Folded into jeeves-monitor + troubleshooting (with #1568 heal cluster). |
## 2026-10-04 - MRB #1696 docs: skill offers are promote FRs (not SKIP_FR/GIVEUP)

| Lesson | Fix |
|--------|-----|
| Stale skills still said chair SKIP_FR / GIVEUP if offered skill intakes, causing live ACK/GIVEUP loops after FR #1682 hotpatch | Rewrite job-fr, bob-worker, harvest, harvest-agent-skills, jeeves-commands, jeeves-monitor: offers are intentional promote FRs; consolidate-by-book; do not GIVEUP |
## 2026-10-04 - FR #1684 skill consolidate -> promote PR

| Lesson | Fix |
|--------|-----|
| Open `label:skill` / `harvest:` receipts must become promote PRs (FR #1682 offers them; do not GIVEUP) | Worker consolidates by owner skill book, closes duplicate receipts, opens one `harvest/...` PR; MRB merges. Documented in `harvest-agent-skills`, `harvest`, `bobiverse-bob-worker`, `bobiverse-bob-job-fr` |

## 2026-10-03 - FR #806 archive-richer hand-merge

| Lesson | Fix |
|--------|-----|
| Ten "archive richer" docs flagged in ARCHIVED_REPOS after #802 | Merged useful honesty-box / chair / design-uat / Ergo describe-only content into live files; left verbatim archive copies untouched; dropped stale archived-repo homes and old pack tool names |

## 2026-09-29 — WIN-MPRE8VI4U6U airc/bob/jeeves cutover

Harvested into `.grok/skills/bobiverse-{jeeves,bob,airc}` + `docs/post-install.md` + install scripts:

| Lesson | Fix |
|--------|-----|
| `Start-Jeeves` / `--channel` + PowerShell `#` comment | `irc_agent.py`: `--channel` optional when `--chair` |
| MSI LocalSystem ChairHome → `C:\Users\Default\…` | `Install-Jeeves`: prefer Admin chair or `home-jeeves` |
| Legacy `BobJeeves` + `ircJeeves` both Running | `Disable-BobiverseLegacyBobJeeves` on install |
| `CryptUnprotectData` with LocalSystem + Admin identity | post-install + skill: ObjectName / park identity interim |
| Crash-loop stderr flooding airc console | NSSM AppStdout/AppStderr → `C:\ai\jeeves\logs\` |
| Leftover `AircConsole` beside bobiverse `Airc` | `Install-Airc` **removes** `AircConsole` from SCM |
| Legacy `BobJeeves` left Stopped/Disabled in services.msc | `Remove-BobiverseLegacyService` deletes SCM entry (tree kept) |
| Remote ops via bob outbox PRIVMSG to `*_console` | bobiverse-bob / bobiverse-airc skills |
| Duplicate MSI tray vs Watch-BobTray | already 0.1.5 (#14); documented again |

VERSION → **0.1.6** (pack when shipping).

## 2026-09-30 — DEV1 TipForm companion durable start

Harvested into .grok/skills/bobiverse-bob + docs/post-install.md + tray launcher:

| Lesson | Fix |
|--------|-----|
| Tray logs `tray up` then dies when started from Grok agent shell | `Start-BobFleetTray` uses WMI `Win32_Process.Create` (job-object breakaway) |
| Broad seat-wrapper `match Watch-BobTray` kills diagnosing shells | Kill filter requires `-File …Watch-BobTray.ps1` / `_Watch-BobTray-*.ps1` |
| Product is service + companion, not BobFleet task | HKCU `Run\BobiverseTray`; disable `BobFleet-<id>` |
| LocalSystem skipped update-check | `Start-Bob` no longer forces `BOBIVERSE_NO_UPDATE`; `Check-BobiverseUpdate` resolves `gh` + Releases API |
| TipForm recycle JIT `PipelineStoppedException` | CatchException before Controls; swallow on ticks (agentic_build Watch-BobTray) |
| Version visible on card | TipForm footer `bob {ver}` |

VERSION → **0.1.8** (pack when shipping).

## 2026-09-30 — Jeeves webhooks + digest roster + start ff-only (0.1.9)

| Lesson | Fix |
|--------|-----|
| Digest machines must be ChanServ shops only | `bobreport` roster gate + prune unregistered; period roll replaces lesser pcent |
| Intake/jira on ionos | `bobcallback` `/bob/v1/intake` + `/bob/v1/jira`; durable `webhook_queue`; announce `#bobiverse` |
| Harvest without GitHub | shared `.grok/skills/harvest` in every MSI; intake `kind` default `issue` |
| Product MSI books split | Pack stages per-product docs/skills/AGENTS; jeeves has no bob seat/TipForm |
| Start-time update | `Sync-BobiverseFromRepo` ff-only clone → sync install tree; MSI update is fallback |
| Install start failures | `Report-BobiverseIntakeIssue` from Install-Jeeves/Bob/Airc |

VERSION → **0.1.9**.
## 2026-09-30 — TipForm Restart→ircBob; tray never Sync/ff (0.1.10)

| Lesson | Fix |
|--------|-----|
| Tray + service both looked like updaters | Tray Start skips product update; Sync/ff only on Start-Bob |
| TipForm Restart only relaunched UI | TipForm **Restart** → `Start-BobFleetTray -ForceNew` (restarts ircBob + tray); ear-only remains `Restart-BobEar.ps1` (FR #154) |
| Quiet MSI TipForm in session 0 (invisible) | Start-BobTrayInteractive ONLOGON /IT; no session-0 Start-Process |
| Jeeves missing from #win-mpre… | ChanServ !register required for chair_channels |

VERSION → **0.1.10**.

## 2026-10-02 - chair commands, Start Menu, agent-start layer (PR #83)

| Lesson | Fix |
|---|---|
| `+h` re-granted every 30-60 s | Not a ChanServ fight: the ear was killed by the watcher (no `--host` on its command line) and rejoined. Service now bakes `-IrcHost`; chan_privs hard cap 3 grants / 10 min |
| `!recycle` had no authorization | `chair_commands.py` owner/ear auth, 120 s cooldown, `dry-run` |
| Start Menu had scattered duplicates | One `Programs\Bobiverse` folder, `Install-BobiverseStartMenu` dedupes, systray icon everywhere |
| ergo.exe hardlink broken by upgrade (#70) | Component Permanent+NeverOverwrite, `Repair-BobiverseErgoHardlink` |
| Agents did not know to file what they learned | CAST IRON RULE in AGENTS/skills, `Invoke-BobiverseHarvest.ps1` |

## 2026-10-02 - Bobiverse 0.1.20 release (PRs #83, #146, #152, #196)

| Release area | Included work |
|---|---|
| Chair parity and fleet operations (#83) | Restored gh-Jeeves commands, ear authorization, ChanServ privilege caps, explicit IRC host handling, Ergo hardlink-safe MSI upgrades, Start Menu integration, and the agent-start/harvest layer. |
| Worker status (#146) | Shows short worker status on assign/ACK and returns seats to idle on DONE/NACK/GIVEUP. |
| Remote workers (#152) | Adds authorized `!startworker`, a two-worker-per-machine cap, Jeeves-only worker input, NACK cooldown/re-bore behavior, and the UAT release flow. |
| Combined release (#196) | Consolidates the remaining 0.1.20 fixes and documentation across intake, chair/outbox, relay persistence, digest/reporting, airc remote control and durable jobs, tray packaging, sparse checkout, NSSM safety, and cursor-pool stamping. |

VERSION -> **0.1.20** (packaged MSIs and release archives).

## 2026-10-04 - CONFLICTING/superseded MRB FAIL (harvest #1609)

| Lesson | Fix |
|--------|-----|
| MRB of CONFLICTING PR when twin FR already closed by another merge: FAIL board, close the duplicate PR, DONE FAIL; do not force-merge. CONFLICTING with open acceptance still uses one fix/rebase PR. | Documented in bobiverse-bob-job-mrb + troubleshooting row in bobiverse-bob-job-irc. Absorbs #1756/#1736/#1730 twins. |

## 2026-10-04 - FR #1546 / PR #1560 Airc ReplyFile + console logs (harvest #1567)

| Lesson | Fix |
|--------|-----|
| `Invoke-AircRemote -ReplyFile` needs ear capture of `*_console` Query lines to `home/airc-replies.jsonl` plus helper poll until DONE; NSSM AppStdout under install logs with timestamps and keepalive rate-limit | Promoted into `airc/.grok/skills/bobiverse-airc`, `bobiverse-airc-troubleshooting`, and `bob/.grok/skills/bobiverse-bob-commands` (code already on main via PR #1560) |

## 2026-10-04 - Self-MRB GIVEUP wire (harvest #1603)

| Lesson | Fix |
|--------|-----|
| Never self-MRB a PR this seat opened; GIVEUP with self-MRB reason so another seat can hostile-review (and rebase if DIRTY) | Documented wire in bobiverse-bob-job-mrb + bobiverse-bob-job-irc. NACK only if spotted before ACK/work. |

## 2026-10-04 - TipForm stale worker lines (FR #1553 / harvest #1562)

| Lesson | Fix |
|--------|-----|
| TipForm looks stuck while seats are busy: BobCallback flaps + Get-BobTrayHover hung WinForms poll + lagging worker_list | Sync workers from digest/report on a non-UI timer; never block refresh on hover; roll working_on from worker_list; heal callback with Start-BobCallbackSupervised. Documented in bobiverse-bob + troubleshooting. Product: PR #1576 / #1495 / #1555 |

## 2026-10-04 - Monitor StartPending/idle+ungated -> require_machine=ionos (FR #1550 / harvest #1580)

| Lesson | Fix |
|--------|-----|
| Monitor filings about ircJeeves StartPending or idle seats + ungated offerable were offered to marchhare | gitclaim title/body cues stamp require_machine=ionos (PR #1574). Document in jeeves-monitor + bob-job-fr; put cue words in intake titles. |

## 2026-10-04 - Skill-offer idle_seats expected + callback timeout recover (harvest #1705)

| Lesson | Fix |
|--------|-----|
| BobCallback curl timeout with LISTEN can recover 200 without restart; skill flood in ungated_offerable after FR #1682 is expected until consolidate PRs land; exclude w-mh-* from idle_seats | Folded into jeeves-monitor + troubleshooting (with #1568 heal cluster). |

## 2026-10-04 - bob product vision path (harvest #1632 / FR #1615)

| Lesson | Fix / book |
|---|---|
| bob MRB/UAT vision-first | Read `bob/VISION.md`; fleet umbrella stays `common/docs/vision.md` |

Books: `bobiverse-bob-job-mrb`, `bobiverse-bob-job-uat`, `bobiverse-bob`. Twin #1639.

## 2026-10-04 - external-kill parent cache + deferred bin delete (harvest #1678)

| Lesson | Fix / book |
|---|---|
| parent_of after proc.wait() empty | Capture create-parent at start_agent (FR #1643 / PR #1658) |
| Locked hashed bob-worker bin | Defer delete via exclusive-open; not a cleanup bug |

Books: bobiverse-bob-worker, bobiverse-bob-troubleshooting.

## 2026-10-04 - MRB enqueue when resync blocked (harvest #1927)

| Lesson | Fix |
|--------|-----|
| When open PRs are missing from the MRB queue because git-claim.lock / token 403 blocked resync: enqueue_unaccepted via gh pr list; clear_seat_doing stale busy | Documented in jeeves-troubleshooting + jeeves-monitor. Product root #1811 → #1993. |

## 2026-10-04 - nothing queued under strict focus + ledger giveup (harvest #2309 / #2314)

| Lesson | Fix / book |
|--------|------------|
| `nothing queued` / `bored empty` while queue.json has dozens of unaccepted rows | Diff unaccepted vs in-focus vs `offer_focus_top` per nick: strict OOF, self-MRB, same-machine `review_blocked`, `require_machine`, and `seat-ledger.json` giveups. |
| Clearing only queue `giveup_seats`/`needs_human` leaves seat empty | Also clear that seat under durable `seat-ledger.json` giveup keys. |
| Immediate ACK then GIVEUP after ledger clear | Do **not** re-clear ledger — that feeds a GIVEUP loop; leave stamp and file the loop. |
| Sticky MRB `offered_to` rebroadcast with no ACK | Other-machine non-ACK blocks same-machine siblings via `review_blocked`; report/recycle that seat. |

Books: `bobiverse-jeeves-monitor`, `bobiverse-jeeves-troubleshooting`. Issues: #2309, #2314; living FR #1993 append.

## 2026-10-05 - bob-worker inject paste opt-out (MRB #2510 / FR #2508)

| Lesson | Fix / book |
|--------|------------|
| Playbook documented `BOB_WORKER_INJECT_PASTE=0` but tip had no env gate after paste inject landed | Honor opt-out in `_inject_prefer_paste`; skip clipboard+Ctrl+V and use KEY_EVENT batch only; unit + hostile gates |
| Skill inject-paste bullet had a C0 backspace that ate the leading letter of the worker exe name | Strip the C0 control byte and restore the full worker exe name; gate no-C0 on the bullet |

Books: worker operating skill (tray Agent / inject path). Tip PR #2510; hostile docs this entry.

## 2026-10-05 - legacy Watch-AgentHealth vs bob-worker seats (MRB #2528 / FR #2523)

| Lesson | Fix / book |
|--------|------------|
| Legacy Watch-AgentHealth Desktop/tray seats still started beside the tray Agent product and stole shop offers past the 2-seat intent | Refuse Watch-AgentHealth shop start when worker exe is installed; skip Desktop install; tray Start/Invoke gates; Measure seats counts only worker exe processes |
| Escape hatch for rare dual-product boxes | `-AllowAlongsideBobWorker` on Watch-AgentHealth only |

Books: bob tray / agentwatcher / Install-Bob. Tip PR #2528; hostile docs this entry.

## 2026-10-05 - crash_report pytest WinError 448 skip (MRB #2538 / FR #2535)

| Lesson | Fix / book |
|--------|------------|
| Product mains under pytest installed crash_report as jeeves; sessionfinish WinError 448 on pytest-current filed as product crash | Skip OSError 448 / untrusted-mount when path mentions pytest-of- or pytest-current; no-op install for shipped exe names while PYTEST_CURRENT_TEST is set (override BOB_CRASH_ALLOW_UNDER_PYTEST=1) |

Books: crash_report (common). Tip PR #2538; hostile docs this entry.
## 2026-10-05 — MRB #2557 seat-root recycle (FR #2556)

| Field | Value |
|-------|-------|
| Lesson | Onefile bob-worker = bootloader+child = one seat; recycle/cap-kill must use worker_seat_roots / excess_worker_seat_roots + Stop-BobWorkerSeatTrees — never Sort ProcessId | Select -Skip N | Stop-Process (kills whole seats). |
| Evidence | FR #2556 / PR #2557; hostile docs/mrb-2557; MarchHare 38244/40460 external kill after #2554 hotpatch |
| Refs | SimonBarnett/bobiverse#2556 SimonBarnett/bobiverse#2557 |

## 2026-10-06 - TipForm seat-heal after irc-lost (MRB #2602 / FR #2601)

| Lesson | Fix / book |
|--------|------------|
| Clean bob-worker irc-lost (exit=3) ends the seat with no crash hook; TipForm used to leave the shop under the hard cap of 2 | Watchdog splits HealEngine + HealWorkerSeats; tops agent seats only; CapRefusal still gates; lifecycle seat-heal; Ensure-BobWorkerSeats.ps1 Measure -Procs twin; opt out BOBIVERSE_WORKER_SEAT_HEAL=0 |
| TipForm heal needs rebuilt bob-tray.exe | Build-BobDialogs.ps1 after pull; source-only tree does not update the frozen tray binary |

Books: bobiverse-bob-worker, post-install. Tip PR #2602; hostile docs/mrb-2602 this entry. Refs: SimonBarnett/bobiverse#2601 SimonBarnett/bobiverse#2602

## 2026-10-06 - MRB exact-seat + DONE FR pull URL (MRB #2607 / FR #2604)

| Lesson | Fix / book |
|--------|------------|
| DONE FR enqueued MRB without pull URL so mrb_row_offerable stayed false (0 offerable while open PR sat) | shop_listen.complete_job_by_ref stamps url from DONE /pull/ or builds github.com/{repo}/pull/{id} |
| Same-machine sibling blocked whenever another machine looked live stranded MRB when only one box had seats | review_blocked_for_author: MRB exact-seat only; UAT keeps sibling-when-other-free (FR #2487) |
| Draft harvest receipts must not become MRB jobs | resync skips draft open PRs, prints skip line, returns skipped_draft; drafts still count as open for UAT/repo_clear |

Books: bobiverse-bob-job-mrb, chair gitclaim/shop_listen. Tip PR #2607; hostile docs this entry. Refs: SimonBarnett/bobiverse#2604 SimonBarnett/bobiverse#2607

## 2026-10-06 - fr77 ergo exclude via $xd array (MRB #2613 / FR #2611)

| Lesson | Fix / book |
|--------|------------|
| airc/tests fr77 gate still asserted literal "/XD ergo" after FR #2563 moved robocopy excludes into $xd = @('ergo', ...) + foreach /XD | Assert 'ergo' inside $xd array and foreach /XD loop; keep SkipErgo; do not weaken no-Ergo CAST IRON |
| PR bodies saying "closed #N" for already-closed history auto-link closingIssuesReferences | Prefer "prior #N" / avoid GitHub closing keywords next to unrelated issue numbers |

Books: airc fr77 / Update-BobiverseService. Tip PR #2613; hostile docs this entry. Refs: SimonBarnett/bobiverse#2611 SimonBarnett/bobiverse#2613

## 2026-10-06 - DONE FR must survive resync while implement PR open (MRB #2621 / FR #2617)

| Lesson | Fix / book |
|--------|------------|
| github-resync stripped still-open DONE FR rows (FR #1150 still_open purge), removing evidence for fr_superseded_by_done_pr so a sibling !bored got the same FR again | Keep DONE FR + /pull/ URL in done[] while that PR is in open_pulls_map (or PR repo not fetched); still drop when implement PR is gone (FR #2389) |
| Live: #2612 re-offered to marchhare-39912 ~1 min after 9524 DONE + open PR #2615 | Same keep-done path; sibling should get MRB not FR |

Books: bobiverse-bob-job-fr, chair gitclaim resync. Tip PR #2621; hostile docs this entry. Refs: SimonBarnett/bobiverse#2617 SimonBarnett/bobiverse#2621

## 2026-10-06 - airc long Command stall after seq=1 (FR #2612)

| Lesson | Fix / book |
|--------|------------|
| Live MarchHare 80-line Command got only seq=1 then Wait timeout; airc-console.log showed probe interrupted -> stop then process restart mid-emit | Outbound Query queue survives in-process force_reconnect and drains after handshake; graceful stop flushes DONE exit=1 for in-flight shell ids; overlapping shell on same Query returns busy DONE |
| FLOOD_S 0.35s per line makes large outputs slow | Raise Invoke-AircRemote -TimeoutSec; avoid Restart-Service Airc during live ReplyFile Wait |

Books: bobiverse-airc, bobiverse-airc-troubleshooting. Tip PR #2615; hostile docs/mrb-2615 this entry. Refs: SimonBarnett/bobiverse#2612 SimonBarnett/bobiverse#2615

## 2026-10-06 - citing DONE FR must keep true implementer (MRB #2628 / FR #2623)

| Lesson | Fix / book |
|--------|------------|
| DONE FR that only cites another seat's open PR overwrote author_seat/implementer_seat and stranded MRB on a two-seat shop | resolve_done_fr_implementer_seat + _append_unaccepted keep existing implementer stamps; FRW ledger role stays non-blocking (t860u) |

Books: chair gitclaim/shop_listen. Tip PR #2628; hostile docs this entry. Refs: SimonBarnett/bobiverse#2623 SimonBarnett/bobiverse#2628

## 2026-10-06 - airc concurrent shell queue (MRB #2634 / FR #2632)

| Lesson | Fix / book |
|--------|------------|
| After #2615 busy fail-closed, overlapping Invoke-AircRemote Commands left one caller exit=1 with no retry | ShellJobRunner per-Query pending queue (SHELL_PENDING_MAX=8); overflow still busy DONE; Invoke-AircRemote retries busy exit=1 |
| Product PR touched airc-remote-control.md with UTF-8 BOM | Strip BOM on docs/mrb hostile tip before merge |

Books: bobiverse-airc, bobiverse-airc-troubleshooting. Product PR #2634; hostile docs this entry. Refs: SimonBarnett/bobiverse#2632 SimonBarnett/bobiverse#2634

## 2026-10-06 - chair assign myth / harvest log restore (FR #2633 / #1581 #1613 #1715)

| Lesson | Fix / book |
|--------|------------|
| Large open GitHub counts are not proof the chair stopped assigning | Diagnose `ungated_offerable` / `!bored` / pins first (harvest #1581) |
| Open-PR MRB must survive resync despite stale mrb_done | Keep open PRs enqueueable; clear_seat_doing for stale busy (harvest #1613 / #1585) |
| NAK busy can key off digest `workers` map while `worker_list` is idle | clear_orphan must idle both maps → product FR #1714 (harvest #1715) |
| Harvest-log mojibake (`→` stored as cp1252 garbage) broke UTF-8 gates | Rewrite rows as real UTF-8 arrows/dashes; no BOM |

Books: bobiverse-jeeves-monitor, bobiverse-bob, bobiverse-bob-job-mrb. Tip PR for FR #2633.


## 2026-10-10 — docs/mrb-3869 (FR #3863 / PR #3869)

Hostile pins for airc upgrade SASL: reused `console.password` without `console.nickserv-ok` must try SASL; minted-this-run still skips (FR #3763). Contiguous source/skill phrases in `test_mrb3869_hostile_upgrade_sasl.py`.

## 2026-10-10 — docs/mrb-3873 (FR #3868 / PR #3873)

Hostile pins: `CHAIR_REQUIRED_CHANNELS` is only `#bobiverse`; ChanServ sync never invents `#wonderland`; never PART fleet channel; ear outbox send/404 logging. Docstring nits corrected.

## 2026-10-10 - docs/mrb-3871 (FR #3867 / PR #3871)

Hostile pins for lost-ACK digest reconcile: repo-scoped promote (same numeric id across repos), drop unaccepted twin when already accepted (no double-offer), full owner/repo parse form, troubleshooting skill + irc_agent session wire. Small heal: already-accepted path drops the unaccepted twin and persists the write. Also rewrote main tip cp1252 em-dashes in the 3869 harvest headings to UTF-8 so harvest-log UTF-8 gates stay green.

Books: bobiverse-jeeves-troubleshooting, gitclaim. Product PR #3871; hostile docs this entry. Refs: SimonBarnett/bobiverse#3867 SimonBarnett/bobiverse#3871

## 2026-10-10 - docs/mrb-3881 (FR #3880 / PR #3881)

Hostile pins for product docs UTF-8 gate: product docs trees decode as UTF-8; no lone cp1252 0x97; skill-harvest-log no BOM; gate test module itself UTF-8/no-BOM; PRODUCT_DOCS covers common/bob/jeeves/airc.

Books: harvest, skill-harvest-log. Product PR #3881; hostile docs this entry. Refs: SimonBarnett/bobiverse#3880 SimonBarnett/bobiverse#3881

## 2026-10-10 - docs/mrb-3882 (harvest tip #3882 / FR #3880)

Hostile pin: contiguous harvest lesson for product docs UTF-8 / repo_layout.REPO / lone cp1252 0x97. Twin tip #3884 closed as duplicate.

Books: harvest. Tip PR #3882; hostile docs this entry. Refs: SimonBarnett/bobiverse#3880 SimonBarnett/bobiverse#3882
## 2026-10-10 - docs/mrb-3886 (harvest tip #3886)

Hostile pin: contiguous harvest lesson for real trailing newline byte on skill-harvest-log appends (literal backslash-n fails endswith gates). Tip #3886 merged first.

Books: harvest. Tip PR #3886; hostile docs this entry. Refs: SimonBarnett/bobiverse#3886

## 2026-10-17 - fold only when CONFLICTING or main-fixed CI (FR #4649)

Seat rule: never fold just because the PR is behind. Fold origin/main only when the PR is CONFLICTING / DIRTY, or CI failed on something already fixed on main. Repos with no required up-to-date check PASS at the current head SHA and arm auto-merge. Supersedes the 2026-10-04 behind-main rows above.

Books: bobiverse-bob-job-mrb, bob/agents/worker/AGENTS.md. Refs: SimonBarnett/bobiverse#4649

## 2026-10-27 - MOVED harvest #5096 to bobiverse-jeeves

Jeeves complete_job_by_ref matches DONE on repo+id+task only (never repo+id fallback). Intake parked this under harvest/SKILL.md; home is jeeves bobiverse-jeeves harvested lessons.

Books: bobiverse-jeeves. Refs: SimonBarnett/bobiverse#5096 SimonBarnett/bobiverse#5095

## 2026-12-09 - harvest lesson #14199 (bobiverse-jeeves-monitor)

| Lesson | Fix / book |
|--------|------------|
| opencode_seats under-count with monitor never Start-BobWorker | Report-only: TipForm Agents starts seats; file one bobiverse FR/day per seen key after de-dup; never Start-BobWorker from monitor |

Books: bobiverse-jeeves-monitor. Tip FR #14199. Refs: SimonBarnett/bobiverse#14199; closed twins #14076 #12038 #10690 #9377 #9351

## 2026-11-24 FR #9637 bobiverse body require_machine no longer pins

For `SimonBarnett/bobiverse`, `infer_require_machine` ignores dedicated body `require_machine:` / `=` lines (and other title/body text cues). Pins require `needs-<machine>` / `require_machine:<machine>` labels, hard issue pins, or operator `!pin`. Body lines remain as ops notes. Supersedes earlier FR #4512 wording that dedicated body lines still pinned bobiverse (see also lines that document soft-cue vs dedicated-line for bobiverse).

## 2026-11-28 FR #10227 redqueen GIVEUP receipt for #10119 (intake in_6387992aa94b4a9d)

redqueen GIVEUP on FR #10119 cited body `require_machine: ionos`; bobiverse body lines do not pin (FR #9637). The live #10119 title `jeeves.exe:` pins walrus (FR #10327, PR #10336). False GIVEUP `require_machine=ionos` stamped an operator pin (FR #8768). Worker skill: check effective pin before machine GIVEUP; close #10119 as duplicate of #1993 (WP shipped); tests in `jeeves/tests/test_fr10327_jeeves_exe_title_pins.py`.

Books: bobiverse-bob-job-fr. Refs: SimonBarnett/bobiverse#10227 #10119 #1993 #10327

## 2026-11-28 - harvest #10103 (build-bob-tray sparse VERSION)

Sparse GHA checkout for tray/status CI must include `common/VERSION` when scripts call `Get-BobiverseRepoPath`; without it `Test-BobiverseSplitRepo` is false and `Build-BobDialogs.ps1` looked under legacy flat `dialogs` paths.
Books: bobiverse-fleet-ops, bob-tray-dialogs. Refs: SimonBarnett/bobiverse#10103

## 2026-11-28 digest #10019 MRB auto-merge refuse (harvest #10104)

Digest #10019 MRB batch: child PRs #10067-#10075. When `gh pr merge --auto` fails with GraphQL `enablePullRequestAutoMerge` (unstable / not clean), comment `merge-on-green pending` with the PASS head SHA and finish the MRB without polling CI (FR #3948). Jeeves merge-on-green owns the merge.
Books: bobiverse-bob-job-mrb. Refs: SimonBarnett/bobiverse#10019 SimonBarnett/bobiverse#10104
## 2026-11-28 digest #9991 IIS web.config heal (FR #9992 harvest #10101)
Digest #9991 children landed in product PRs #10083-#10090. Live IIS `web.config` forward (BobModelsWebhook PUT) is walrus operator redeploy via `Install-BobWebhooks.ps1`, not FR-seat production PUT. Workers ship the `models_put_forward` probe classifier and pytest; PR body tells owner to redeploy.
Books: bobiverse-jeeves. Refs: SimonBarnett/bobiverse#9991 SimonBarnett/bobiverse#9992 SimonBarnett/bobiverse#10101
## 2026-11-28 - harvest #10102 (Digest #10078)
Public Bob skill MCP (`https://bob-mcp.ntsa.uk/mcp`) matches plan.ntsa.uk: GET describes tools; POST `tools/call` `list_catalog` and `get_skill`; seat `Copy-BobProjectSkills` hydrates `~/.grok/skills` over HTTPS — no git clone of the skill book. Product stack #10092 catalog builder, #10093 POST /mcp, #10094 seat HTTPS loader.
Books: bobiverse-worker-seat, bobiverse-bob-worker. Refs: SimonBarnett/bobiverse#10092 SimonBarnett/bobiverse#10093 SimonBarnett/bobiverse#10094 SimonBarnett/bobiverse#10102

## 2026-11-28 FR #10106 /report 502 monitor transcript fallback

Public `GET /bob/v1/report` 502 drops fleet digest JSON; monitor uses `probe_live_report` (HTTP status visible) and tails `inbound-transcript.log` for shop ACK/DONE/GIVEUP while walrus heals BobCallback/IIS. Chair `webhook-health` still announces public down.

Books: bobiverse-jeeves-monitor, inbound_transcript. Refs: SimonBarnett/bobiverse#10106

## 2026-11-28 FR #10107 skip blind intervene_assign when report gateway down

While `GET /bob/v1/report` returns 502, `intervene_assign` exits OK with `skipped: report_gateway_down` (no stale local-queue `!assign`); optional `BOB_MONITOR_SKIP_OPENCODE_SEATS` and `skip_opencode_seats` avoid OpenCode seats when partial queue data remains. Walrus still heals BobCallback/IIS; twin #9246 same title.

Books: bobiverse-jeeves-monitor, intervene_assign. Refs: SimonBarnett/bobiverse#10107 SimonBarnett/bobiverse#10106

## 2026-11-30 - wrong-book conflict-fix MRB lesson (FR #10888 / harvest in_f0488)

Conflict-fix MRB when PR already merged: re-verify origin/main, hostile-run scoped-prepare pins, board cites fix-head SHA plus parent merge on main, DONE PASS without merge gate. Landed wrong-book on priority-mcp harvest-agent-skills PR #984; durable home bobiverse-bob-job-mrb.

Books: bobiverse-bob-job-mrb. Refs: SimonBarnett/bobiverse#10888

## 2026-12-06 - digest shop missing after worker-work 204 (FR #13766)

Frozen chair webhooks.exe predating bobreport pool-merge worker_list floor can drop digest rows on ear POST merge; compare exe to main before blaming job_type; ear reconcile does not re-upsert IRC-present nicks absent from digest.

Books: bobiverse-bob-troubleshooting. Refs: Closes SimonBarnett/bobiverse#13766; lessons #13757/#13758 absorbed by PR #13761.

## 2026-12-06 - MRB pack MSI globs not bare jeeves-* (FR #13745 / MRB #122)

Pack-JeevesAgentRelease and similar MRB pack guards must forbid chair MSI assets with `jeeves-*.msi`, not a bare `jeeves-*` prefix that rejects `jeeves-agent-AGENTS.md`. MOVED from harvest intake in_ens_bf4aeb601c37 to bobiverse-bob-job-mrb.

Books: bobiverse-bob-job-mrb. Refs: SimonBarnett/bobiverse#13745

## 2026-12-01 FR #11193 harvest cite IrcSessionNamesChannelArgsTests

Closed harvest bundle PR #11188 cited nonexistent `WssAgpkSessionTests` for IRC 353/366 channel arg indexing. On main pin `IrcSessionNamesChannelArgsTests` (or `IrcSessionShellJobsUpdateTests` bootstrap); reserve `WssAgpkSessionTests` for FR #11055 tip.

Books: bobiverse-airc. Refs: SimonBarnett/bobiverse#11193

## 2026-12-07 harvest #13849 intake offer-gap + HandedOwner lessons

Intake in_ens_17c67b43e67d: twin-check merged #13811-class fixes before filing post-merge offer-gap FRs; HandedOwner QUIT release via ReleaseHandedForDepartedNick. Cloud MRB prime_cloud_seat_config lesson MOVED to bobiverse-bob-job-mrb (FR #13841), not harvest.

Books: harvest. Refs: SimonBarnett/bobiverse#13849 SimonBarnett/bobiverse#13811 SimonBarnett/bobiverse#13843

## 2026-12-06 harvest #13571 net8 ear LocalSystem xAI weekly auth

Flamingo digest stayed `online=false` while seat workers were listed because net8 `bob-ear.exe` could not read grok auth under LocalSystem; align with python `xai_weekly_auth_path`, false Exists + BackupRead, weekly POST 204.

Books: bobiverse-bob. Refs: SimonBarnett/bobiverse#13571 intake in_ens_24252b85e13b

## 2026-12-07 harvest #13980 nothing queued while open work (zombie ircJeeves)

Shop nothing queued with paused=no seats and open GitHub work is FAIL: read net8-irc.log (not only python stdout), Restart-Service ircJeeves when reconnect skipped, verify idle seats ACK offerable MRBs; file regression of #13919/#9885.

Books: harvest. Refs: SimonBarnett/bobiverse#13980 intake in_ens_d4febdcc6bdb

## 2026-12-11 harvest #14365 walrus ircJeeves deploy machine pin

Walrus chair ircJeeves install/restart/deploy FRs: hard-pin the deploy issue, add walrus+ircJeeves title cues, hard-unpin offer-gap receipts; hostile tests pass task=MRB into infer_require_machine for title-skip (FR #10200).

Books: harvest. Refs: SimonBarnett/bobiverse#14365 SimonBarnett/bobiverse#14363 SimonBarnett/bobiverse#14359 SimonBarnett/bobiverse#14361 intake in_ens_020ec5ab7b8a

## 2026-12-12 harvest #14453 mcps_on_agent test pins + GIVEUP checkout

mcps_on_agent + BaseAgent.load: ear_cloud_workers tests need BOB_MODELS_FIXTURE (test_fr14277) and FR #14006 machine-scoped dedupe_key pins (test_fr14006; not equal to idempotency_key). GIVEUP no-local-git-checkout: clone C:\ai\<repo> on the failing machine, close intake receipt, held-digest children stay unoffered until unhold.

Books: harvest. Refs: Closes SimonBarnett/bobiverse#14453 intake in_ens_5c72420d8078

## 2026-12-13 harvest #14621 MRB child fold + live gh probe skip

MRB #14618: MOVED post-merge child PR fold/hold playbook to bobiverse-bob-job-mrb; harvest documents BOB_FR14568_LIVE_PROBE_PR pytest.skip when probe PR merged (FR #14607).

Books: harvest, bobiverse-bob-job-mrb. Refs: SimonBarnett/bobiverse#14621 intake in_d709a9f5504d4fb2 intake in_4a8563d5f61b42f7 SimonBarnett/bobiverse#14607 PR #14618

