# Jeeves monitoring checks

## CAST IRON sequence — tip PRs → #9830+#9148 → walrus (FR #9847)

While ARM `docs/ARM_JEEVES_PRS_THEN_9830_9148_WALRUS.md` is active:

1. Tip Jeeves PR cohort must merge first.
2. Then digests `#9830` and `#9148` plus recorded children close (Si unholds; normal offer flow).
3. Only then rebuild Jeeves + Slab-install walrus.

Check: `tip_merge_gate` / `Test-JeevesMonitorTipMergeGate.ps1`. Verdicts: `NO_INSTALL` (exit 1, expected during steps 1–2) or `OK_FOR_RECEIPT` (exit 0). Never treat `soft_ok` / fixture / dry_run as receipt evidence. Deduplicate expected `NO_INSTALL` comments on the ARM tracker; intake only for `state_unknown` / `cohort_undefined`.

## Ops / MONITORING rebuild-install trackers (FR #9402 / #9400)

Walrus/jeeves **rebuild + Slab-install** issues (GateIssues / "Instructions for Jeeves MONITORING agent" / "Ops install NOT done" / do-not-`Closes`-while-gates-OPEN) are **ops gate records**, not shop FR work.

- Do **not** stamp `feature-request` on them (intake `kind: issue` or bare ops filing). Chair `issue_skip_fr_reason` returns `ops_monitor_tracker` so they are never offered or `!assign`ed.
- Use label `hold` while gates are open; tool-only PRs use `Refs` / `Toward`, never `Closes`, until install acceptance (FR #9400).
- If a tracker was already offered, labeling `hold` (or the ops body cues) clears `offered_to` / seat-holds. `!stuck` / `!sweep` also release ghost offers (`released_offers`) for held rows and idle seats past offer timeout with no ACK.

## Live `/bob/v1/report` down (FR #10106)

When public `GET https://bob.ntsa.uk/bob/v1/report` returns **502/503/504** (IIS/BobCallback upstream), fleet JSON is unavailable but **IRC shop wire still works**. Monitor checks:

- `probe_live_report` records `report_http_status` (502 is not a silent `None`).
- Token-free checks attach **`inbound_transcript` fallback** (tail of `<bob home>/inbound-transcript.log` for Jeeves `ACK`/`DONE`/`GIVEUP` and disk-class giveups) via `inbound_transcript_fallback` in `tools/monitor/_common.py`.
- **Heal** is still walrus-side (`webhooks_up_with_chair` / BobCallback + IIS); the 30-minute chair `webhook-health` probe announces public targets down on transition (`chair_health.py`).
- **FR #10107:** while the gateway is down, `intervene_assign` **does not** emit blind `!assign` lines from stale local queue rows — use IRC/inbound-transcript instead until `GET /bob/v1/report` is 200 again.
- **FR #10728:** while the gateway is down, `opencode_seats` and `intake_allowlist` **soft-ok** (exit 0, `reason=report_gateway_down` / `intake_gateway_down`) instead of raising HTTPError exit 2 or filing allowlist drift — heal chair-side BobCallback first; do not spam duplicate intake issues on recurring 502 cycles.

## Bored push notify (FR #9879)

`!bored` (and shop `worker ready` / `DONE`) must reach the MONITORING agent as a **push** from the ear inbound transcript — not via the 5–15 minute health loop.

- **Notifier:** `scripts/watch_bored_push_notify.ps1` polls `inbound-transcript.log` every **1s** (override `BOB_INBOUND_TRANSCRIPT` / `BOB_HOME`). Prints `READY nick=…`, `DONE nick=…`, `BORED nick=… (fallback)` and appends the same lines to `%LOCALAPPDATA%\Bobiverse\monitor\bored-push-events.log`.
- **Start path:** `Start-JeevesMonitor.ps1` calls `Ensure-BoredPushNotify.ps1` before `bob-worker --mode monitor`. Ensure starts one Hidden notifier and **kills duplicate PIDs** (keeps the oldest).
- **Agent path:** first turn of `monitor-start` attaches a monitor tool to the notifier stdout or the events log; on each event, dispatch **same turn** (`Invoke-JeevesMonitorInterveneAssign` / ear-relay `!assign` / chair outbox). The scheduled health sleep is **health-only** and must not own assign.
- **Related:** #9882 (chair should offer on ready/DONE; `!bored` is fallback). Until chair owns that, this overlay keeps latency under ~2s.


## cmd-trace stall + chair +o recover (FR #9871 / #9872)

Chair-side recovery for the mute class where **cmd-trace.log freezes** while **GIT/stdout announce continues**, often paired with **lost +o** / ``chanserv-sync timeout`` after ircJeeves restart.

| Check / helper | Role |
|---|---|
| ``tools/monitor/cmd_trace_stall.py`` / ``Test-JeevesMonitorCmdTraceStall.ps1`` | EXIT 1 when cmd-trace age > ``BOB_CMD_TRACE_STALL_S`` (default 120; also reads ``BOB_CMD_TRACE_MUTE_S``) **and** NSSM ``stdout.log`` is still fresh. Writes ``cmd-trace-stall.json`` fingerprint; prefers shop-wire when FR #9878 helpers are present. |
| ``tools/monitor/outbox_pos_stall.py`` / ``Test-JeevesMonitorOutboxPosStall.ps1`` | EXIT 1 when Jeeves ``outbox.txt`` has pending bytes and ``outbox.txt.pos`` has been stale longer than ``BOB_OUTBOX_STALL_S`` while ``ircJeeves`` is Running (FR #14342). Shop-wire writes alone are not feed success without ``.pos`` advance or fresh cmd-trace. |
| ``common/scripts/chair_log_freshness.cmd_trace_stall_snapshot`` | Pure differential (FR #9900 ``progress_ok`` can stay True when only stdout is fresh). |
| ``chair_oper.op_retry_backoff_s`` / ``plan_chan_op_recover`` | Chair ``_ensure_chan_ops``: exponential backoff; dual SAMODE + ChanServ OP after first miss. |
| ``chair_commands.commands_require_chan_op`` | Always ``False`` --- ear/monitor ``!status`` / ``!assign`` stay principal-gated, never wait on chair channel +o. |

**Live install verification** (ircJeeves recycle, real SAMODE stick, live cmd-trace heal) is **``require_machine=walrus``**. Unit tips and monitor path overrides do not need live Ergo. Sibling shop-wire mute fallback: FR #9878 / PR covering that tip.

## MONITORING command access (FR #8827)

The MONITORING agent may run the full Jeeves command matrix (`!ignore` / `!focus` / `!assign` / `!sweep` / `!stuck` / `!resync` / â€¦) **to keep the queue moving**. Chair auth: principal kind `monitor` â€” nick `monitoring` by default (`JEEVES_MONITOR_NICKS`) or a services account in `JEEVES_MONITOR_ACCOUNTS`. Same mutator class as owner/ear; unrelated nicks stay denied.

**How the seat authenticates (no secrets here):**

| Path | When | How |
|---|---|---|
| **Ear relay** | Monitor host has a live `bob-<machine>` ear (usual) | Append `PRIVMSG #bobiverse :!<cmd>` (or `PRIVMSG Jeeves :!<cmd>`) to the ear outbox. Ear principal already has full mutators. |
| **Direct** | Dedicated IRC nick for monitor | Nick in `JEEVES_MONITOR_NICKS` (default `monitoring`) and/or account in `JEEVES_MONITOR_ACCOUNTS` on the chair. SASL/services login is configured on the client host — never paste passwords into docs or intake. |

**FR #9691:** `bob-worker --mode monitor` is deprecated in favor of `--mode jeeves`. `bob-worker --mode monitor` itself still has no IRC shop seat; relay or a separate IRC client supplies the nick. Playbook (when to `!ignore` vs intake): `.grok/skills/bobiverse-jeeves-monitor/SKILL.md`. Related tray UI: BOB-43 (#8681).

## intake_allowlist (FR #3117)

`Test-JeevesMonitorIntakeAllowlist.ps1` / `tools/monitor/intake_allowlist.py` probes live `POST /bob/v1/intake` with do-not-file titles for known products (including `SimonBarnett/a-search` and `SimonBarnett/trutex`).

- Denial is **only** HTTP **403** with JSON `error=repo_not_allowed` â†’ EXIT 1 (live ircJeeves allow rule drifted; usually missing Sync/compose after an allow PR). FR #9100: both the returned-response and raised-`HTTPError` paths use that rule.
- Every other non-2xx (Cloudflare `error code: 1010` / HTML WAF 403, empty route-gate 403, 5xx) â†’ probe error, **not** allowlist drift (FR #8861 / #9100). Do **not** Sync for a probe error.
- Probes send `User-Agent: BobiverseIntakeAllowlist/1.0 (+https://github.com/SimonBarnett/bobiverse)` plus `Content-Type` / `Accept` JSON headers so `bob.ntsa.uk` (Cloudflare) does not bot-block Python-urllib's default UA.
- Also asserts on-disk `common/scripts/intake.py` exposes `repo_allowed` / SimonBarnett owner gate (FR #3135) when the file is present.
- Remediation is scoped: Sync/compose guidance only for confirmed denials; probe-error remediation says Do not Sync.
- Overrides: `BOB_INTAKE_URL`, `BOB_INTAKE_REQUIRED_REPOS` (comma list), `BOB_INTAKE_PY`.

## open_pr_stale_base (FR #8333)

`Test-JeevesMonitorOpenPrStaleBase.ps1` / `tools/monitor/open_pr_stale_base.py` flags open pulls whose `base.ref` is not `main`/`master` (class of #8320 stuck on merged `fr-8310-land`). Set `JEEVES_OPEN_PR_STALE_BASE_FIXTURE` to a JSON pull list for offline/ops probes. Product guard: `github-resync` skips orphan `fix(mrb-N)` tips with an explicit non-default base and warns on other non-default open PRs.

## skill_promote_backlog drafts (FR #8477)

`skill_promote_backlog` also EXIT 1 when a focused repo has draft `via-intake`+`skill` leaflets older than `BOB_DRAFT_SKILL_PROMOTE_AGE_H` (default 6 hours) that were not marked ready. DONE/PASS/FAIL/GIVEUP receipt titles are not leaflets.

Operator fallback: `gh pr ready <n>` and retitle to `lesson(<book>):` so resync can offer MRB. Do not offer the pull while it is still a draft (FR #2604).

## open_pr_mrb_missing (FR #8377 / #9635)

`Test-JeevesMonitorOpenPrMrbMissing.ps1` / `tools/monitor/open_pr_mrb_missing.py` flags open non-draft non-receipt product PRs that have no matching `unaccepted`/`accepted` MRB **or** FIX row (class of #8353: an open, green, mergeable PR that never reached the MRB queue). Set `JEEVES_OPEN_PR_MRB_MISSING_FIXTURE` to a JSON pull list (optionally `{"repo": "owner/name", "pulls": [...]}`) for offline/ops probes.

- Every expected PR with no MRB/FIX row -> EXIT 1 (finding), plus a `queue.json missing` note when the queue file is absent.
- A FIX row (ci-fail / conflict / dirty fold) also covers the PR -- it is being handled, not stranded.
- Shared classification: `common/scripts/gitclaim.py` `open_pr_expects_mrb_or_fix_row` / `list_open_prs_missing_mrb` (drafts, intake harvest receipts, stacked `fix(mrb-N)` tips, `docs/mrb-*` pins and lesson-of-lesson tips are ignored). A `fix(mrb-N)` on `main`/`master` is expected MRB work (FR #8475); the higher-numbered twin of an open parent is not. `lesson(...)` / harvest-lesson tips **are** expected (same as `!resync` / `!assign`).
- **FR #9635 heal (default ON):** when findings exist and `queue.json` is writable, `heal_open_prs_missing_mrb` enqueues the missing MRB rows in the same check cycle; EXIT 0 when the queue covers afterward. Report-only: `--no-heal`. Plan without write: `--heal-dry-run`.
- **FR #14405 resync heal:** focus-repo `!resync` / hourly reconcile also runs the same `heal_open_prs_missing_mrb` path after GitHub fetch (live pulls or catalog fallback rules in `gitclaim.resync_from_github`), then pushes idle offers when rows were added.

## mrb_twin_unaccepted_closes (FR #14570)

`Test-JeevesMonitorMrbTwinUnacceptedCloses.ps1` / `tools/monitor/mrb_twin_unaccepted_closes.py` EXIT 1 when two or more unaccepted non-harvest-lesson MRB rows share the same repo and Closes target (class of #14534). FR #14535 refuses new duplicates at enqueue; `resync_from_github` also runs `collapse_unaccepted_mrb_same_ref` to sweep legacy piles.

- Shared helpers: `gitclaim.list_twin_unaccepted_mrb_same_ref` / `heal_twin_unaccepted_mrb_same_ref` / `collapse_unaccepted_mrb_same_ref`.
- **Heal (default ON):** collapse twin rows in the same check cycle (lowest PR id wins); report-only: `--no-heal`.

## depends_on (FR #8848)

`Test-JeevesMonitorDependsOn.ps1` / `tools/monitor/depends_on.py` exits 1 when an offered or accepted queue row has a `Depends-on:` ref that is still OPEN in the local queue (chair missed BOB-D3). A skipped row (`status=skipped`, `depends_skipped`, or `skip_reason`) exits 0. No Depends-on rows is a soft-ok. Live runs without `--chair-home` stay soft-ok until `common/scripts/depends_on_parse.py` exists or `gitclaim.py` contains `bob_d3_skip_open`. No GitHub token. Distinct from the hold label and from `fr_digest`. BOB-G3: an **unheld** digest (`digest` / `fr-digest` label or body `Kind: fr-digest`) does not count as a blocking OPEN depend.

Chair note for the three gates (digest go-gate vs hold vs Depends-on CLOSED): [fr-digest-vs-hold-vs-depends-on.md](fr-digest-vs-hold-vs-depends-on.md) (BOB-G2 / FR #8838; cites VIS-G3 + BOB-G1 `bob_g1_skip_held_digest`).

## fr_digest (FR #8849)

`Test-JeevesMonitorFrDigest.ps1` / `tools/monitor/fr_digest.py` exits 1 when an offered or accepted child `Depends-on:` a local queue row that is still a **held digest** (BOB-G1 + BOB-G3 Digest flag: `digest` or `fr-digest` label, or `Kind: digest|fr-digest`, plus `hold`). Removing `hold` (unhold) allows the offer (exit 0). A lone `hold` label is not this check. Title alone never makes a digest. Live runs without `--chair-home` stay soft-ok until `common/scripts/fr_digest_gate.py` exists or `gitclaim.py` contains `bob_g1_skip_held_digest`. Run after `depends_on`. No GitHub token.

## digest_ci_gate (FR #9877)

`Test-JeevesMonitorDigestCiGate.ps1` / `tools/monitor/digest_ci_gate.py` is **token-free** and **never soft_ok**.

**CAST IRON:** digest covering / omnibus CI, tip rebuild + walrus install driven by a digest, unhold→drain completion CI, and ready-to-ship stamps for the **batch** wait until **every recorded child** under that digest is **CLOSED**. Child FRs may still open PRs and run per-child CI. Complementary to `tip_merge_gate` (FR #9847 tip PR cohort + digests); this check is **children-only**.

| Verdict | Exit | Meaning |
|---|---|---|
| `BLOCK_DIGEST_CI` | 1 | Any recorded child open/unknown, empty digests cohort, or empty children list for a digest |
| `ALLOW_DIGEST_CI` | 0 | Every recorded child CLOSED (digest itself may still be open; #9552 auto-close may lag) |
| `AUTH_MISSING` | 2 | FR #12039 / #14078: only `state_unknown` from HTTP 401/403 with `auth=none` (including partial cohort reads) — fingerprint `digest_ci_auth_missing`; not a CI block. Prefer `GH_TOKEN` on the monitor host. |

Fixture: `JEEVES_MONITOR_DIGEST_CI_GATE_FIXTURE` JSON `{issues:{N:{state}}}`. Overrides: `JEEVES_MONITOR_DIGEST_CI_GATE_DIGESTS`, `JEEVES_MONITOR_DIGEST_CI_GATE_CHILDREN` (`9830:9831|9832;9148:8775`), `JEEVES_MONITOR_DIGEST_CI_GATE_REPO`. Expected `BLOCK_DIGEST_CI` mid-batch: comment on the digest / one dedup tracker; intake for `state_unknown` / `cohort_undefined` / `children_undefined`. Chair note: [fr-digest-vs-hold-vs-depends-on.md](fr-digest-vs-hold-vs-depends-on.md) §4.

## Digest flag (BOB-G3 / FR #9108)

Chair `gitclaim.digest_issue_reason` / monitor `is_digest_row`: issues-only FR rows with label `digest` or `fr-digest`, or line-anchored `Kind: digest|fr-digest`. Never offered or `!assign`ed as work (stay queued as gate records). `!list` marks `[digest]`. Intake strips those labels from PRs.

## github_resync_focus (FR #3146)

`Test-JeevesMonitorGithubResyncFocus.ps1` / `tools/monitor/github_resync_focus.py` flags when `focus.repos` is non-empty but the offer queue stays empty (`unaccepted=0`) or `discover_repos` misses focus keys.

- Product: `common/scripts/chair_health.py` `discover_repos` **unions** `focus.repos` (short keys like `a-search` â†’ `SimonBarnett/a-search`).
- Ops: write digest-home `resync-repos.txt` with focused full names and run `!resync` (or wait for the 15m cycle after Sync/compose).
- FR #4725: install and chair start seed/merge `DEFAULT_RESYNC_REPOS` into chair + digest `resync-repos.txt` (includes `SimonBarnett/ce-priority`). Pack copy: `jeeves/defaults/resync-repos.txt`.
- FR #11302 / #14416: install and chair start merge `DEFAULT_MEDIUM_FOCUS_REPOS` into `focus.json` at priority 5 (medium): `SimonBarnett/skills-visionary`, `SimonBarnett/jeeves-mcp`, `SimonBarnett/priority-mcp`, `SimonBarnett/plan-mcp`, `SimonBarnett/hours-mcp`. Existing repo priorities are never overwritten.
- Silent `github_resync ok repos=0` with a live focus list is a finding, not ok.

## workers_last_good_orphan (FR #9145)

`Test-JeevesMonitorWorkersLastGoodOrphan.ps1` / `tools/monitor/workers_last_good_orphan.py` is **token-free** and reads only the local `digest.json`. It EXIT 1 when a machine has `workers_stale` true, empty live `workers` / `worker_list`, and a non-empty `workers_last_good` snapshot (ghost seats that still paint on GET `/bob/v1/report`). Missing digest is EXIT 0 (`digest_present=false`). Unreadable or wrong-shape JSON is EXIT 2. Remediation: `POST /bob/v1/report` `worker-remove` for each nick (or `delete-worker` by pid). Related product: last-good TTL `BOB_DIGEST_LAST_GOOD_MAX_S` (default 1800s) on export/restore.

## online_zero_workers (FR #9462)

`Test-JeevesMonitorOnlineZeroWorkers.ps1` / `tools/monitor/online_zero_workers.py` EXIT 1 when an **online** digest/report machine has a known empty `workers` / `worker_list` and fleet `offerable_count > 0`. Payload lists `machine_ids`, fingerprints `stall:online-zero-workers:<machine>`, and per-machine `dedupe_keys` (FR #12116: sha256 of the fingerprint, same as chair `stall_filer` intake). Local `queue.json` uses digest home; missing queue uses one live `/bob/v1/report` (same non-chair path as idle_seats FR #8866).

**Intake (FR #12116):** file at most one open issue per stalled machine: pass `machines[].dedupe_key` to `Report-BobiverseIntakeIssue.ps1 -DedupeKey` (title/body may change each cycle). Older incidents without a key still need manual twin search before filing.

**Remediation:** TipForm -> **Agents** on the empty shop (FR #3180). Do **not** silent auto-start seats from monitor. Digest stuck[] already carries `rule=online_zero_workers` (FR #8429 / MRB #8445); this check makes the gap EXIT 1 on monitor hosts that only read `/report`. TipForm paints a durable `online_zero_workers` alert/caption while the condition holds.


**FR #9827 offer skip:** escalate filings (titles like `<machine> online workers=[] while offerable>0 (TipForm restore)` or fingerprint `stall:online-zero-workers:<machine>`) stay visible on GitHub; chair `issue_skip_fr_reason` returns `tipform_restore_escalate` / `stall_receipt` so they are not assignable FR work (product FRs with `feature-request` like #9462 stay offerable).

### FR #9471 startworker silence / HealEngine storm

When an online shop has `workers=[]` and `!startworker` gets **no** ACK/NACK, the target ear is down or swallowed a decide exception. FR #9471 makes the owning ear NACK `decide failed` instead of staying silent, and HealEngine storm forces one ReloadEngine + `engine.storm` TipForm alert. Keep `online_zero_workers` firing until workers>0 (FR #9462 / #3180 TipForm Agents only).

**FR #9513 / #9522 engine_stale after merge:** a merged tip that adds `engine.wake` / TipForm TakeWake does **not** heal the live host. If `!startworker` still NACKs `engine.alive stale` without `wake requested` / `wake pending`, the ear tip lags â€” recycle ear + TipForm **Reload engine** (or rebuild tray) and keep polling until workers>0; file a residual if NACK persists after tip is on the host.

## ircbob_ear (FR #9144 / #9496 / #9503 / #10561)

`tools/monitor/ircbob_ear.py` is **token-free**. It EXIT 1 when digest machines show `online=false` / status `I am offline`, or `lastSeen` older than 900s (same band as `stale_digest`). On win32 it also reads local `Get-Service ircBob`; when Status is Stopped it tries one `Start-Service` and re-checks (`heal=started|failed`).

**FR #10561 digest path:** unless `--digest-home` or env override is set, the monitor uses seat `~/.bobiverse/digest.json` when that file exists; otherwise it falls back to `<install>/home/digest.json` (payload key `digest_source`: `profile` | `install_root_home` | `explicit` | `env`). Explicit/env selections stay authoritative when missing (no fallback). When both default candidates are absent, **FR #8579 / #10676 non-chair overlay** may soft-OK the missing-digest finding when live `/bob/v1/report` is fresh (local `queue.json` may still be present on walrus overlay hosts) and the service is not a confirmed process fault: overlay is blocked by ENOSPC, confirmed Running-without-child (`ear_child_alive=false`), heal failure, or duplicate child — not by an unknown child probe. Soft-OK is **not** ear-down closure (`!startworker` ACK still required).

**FR #10561 probes:** unknown service state (`error:` from Get-Service) or unknown child probe (`ear_child_alive=null`) produce findings only — no Start/Resume/Restart. `missing` service is report-only (no heal).

**FR #12210 bounded probes:** PowerShell service/child/heal calls use hard timeouts with `taskkill /T` on hang so the script always prints one JSON line within `BOB_IRCBOB_EAR_CHECK_BUDGET_S` (default 75s). Env: `BOB_IRCBOB_EAR_PROBE_TIMEOUT_S`. Ear-child count uses `Get-Process bob-ear` plus filtered `Win32_Process` for `irc_agent.py`, not a full-process CIM walk.

**FR #9496:** when Status is **Running** and the child probe **confirms** no `bob-ear.exe` / `irc_agent.py` child, EXIT 1 with `Running without bob-ear child` and try one `Restart-Service` (`heal=restarted|failed`). Start-Service alone is a no-op while nssm still says Running. Recent `ENOSPC` / errno 28 / "No space left on device" in install `logs/stderr.log` (or stdout) is also a loud finding (`enospc=true`). TipForm `Get-BobTrayIrcBobServiceStatus` returns `Running-no-child` for that false-healthy state so `Resolve-BobTrayDigestFailNote` paints `digest ear-offline:`. `Start-BobFleetTray` never treats service Running alone as ear-up. Never touches Ergo / BobIrcd. Remote WinRM heal is out of scope.

**FR #11707:** when `enospc=true`, run local `Invoke-BobiverseDiskStarvationRemediate` **before** ear heal so `Restart-Service` is not attempted on a full volume (`enospc_remediate` in the JSON payload). Opt out with `BOB_IRCBOB_EAR_ENOSPC_REMEDIATE=0`.

**FR #14264 outbox-stuck-pos-eq-len:** when `ircBob` is Running with a live ear child and digest shows this host online but `home/outbox.txt` is large with `outbox.txt.pos` at EOF (digest online is not IRC speak), EXIT 1 with fingerprint `ear:outbox_stuck_pos_eq_len` and attempt one local `Restart-Service` plus safe outbox rewrite (backup `.stuck-*.bak`, drop `!assign` / seat-error spam, reset pos). Distinct from FR #14187 `outbox-stall` (frozen pos with pending tail). Cloud seats skip new `seat error` PRIVMSGs to the ear outbox while drain is stuck (FR #14187 / #14264).

**FR #9503 ear-down gate:** local heal alone is **not** EXIT 0. On ircBob hosts, `tools/monitor/ear_down_gate.py` also requires digest `machines.<id>.online == true` with fresh `lastSeen` while the bob-ear child is alive (`ear_child_alive is True`; unknown child fails the gate). Product tips that only ship monitor/heal code must use **Refs** `#N` (not `Closes`) on ear-down issues until the gate passes and `!startworker` ACK is confirmed on that shop. Keep living ear-down issues open (class of #9496) until the gate passes; `online_zero_workers` (FR #9462) stays EXIT 1 while the shop is online with `workers=[]`.

## Composed drive-root monitor scripts (FR #8860 / #9007 / #9100 / #9309 / #9350 / #9435)

A non-chair composed install such as `J:\` does not run chair `Start-Jeeves`, so `tools\monitor` can stay on a pre-fix copy after main moves (class of #8585 / #8650 / FR #9007 / FR #9309). `Start-JeevesMonitor.ps1` and `Invoke-JeevesMonitorCheck.ps1` call `Sync-BobiverseFromRepo.ps1 -Product jeeves -InstallRoot <root>` when they can resolve that script (FR #9007). **FR #9309:** prefer `BobInstallRoot\common\scripts\Sync-BobiverseFromRepo.ps1` (tip, with `sync-monitor-force`) over a stale composed flat copy under `J:\scripts` --- the flat Sync from an old MSI/compose lacked the force path, so checks such as `opencode_seats.py` (FR #8583) never landed even though AGENTS listed them. Sync force-copies `tools\monitor` from tip (`sync-monitor-force`) even when the flat files have a newer mtime; FR #9100 skips when source equals destination and warns on a nonzero Sync exit without blocking monitor start. The rest of jeeves `tools\` stays `/XO` (MRB #6162). **FR #9350 / #9435 / #14128:** `Invoke-JeevesMonitorCheck` runs Sync out-of-process with `WaitForExit` (default 25s), tree-`taskkill` on timeout, skips when `tools/monitor` is tip-fresh or `-SkipSync` / `BOB_MONITOR_SKIP_SYNC=1`, and Sync force-copies the invoke wrapper itself onto `InstallRoot/scripts` so drive-root J: does not keep an in-process Sync forever. **FR #14128:** tip-fresh compares `idle_seats.py`, `intervene_assign.py`, and `stale_digest.py` blob SHAs to `origin/main` (not sibling mtime). `install_provenance_lag` measures composed `JEEVES_INSTALL_ROOT` monitor lag the same way; Invoke sets that env from `-InstallRoot` for each check.

UNC installs such as `\\walrus\Jeeves` need `BOBIVERSE_REPO` pointing at a checkout because Sync discovery uses drive prefixes. Drive-root `J:\` resolves bob via `C:\ai\bob` / `D:\ai\bob` (same as Start-JeevesMonitor), not `Split-Path -Parent` of `J:\` (empty).

Operator: `Sync-BobiverseFromRepo.ps1 -InstallRoot J:\ -Product jeeves` with `$env:BOBIVERSE_REPO` set to a tip checkout (or `-InstallRoot C:\ai\bob\jeeves` on a repo-tree host). After Sync, `tools\monitor\opencode_seats.py` and `scripts\Test-JeevesMonitorOpencodeSeats.ps1` must be present.

## empty-offer playbook (FR #2448 / #2446)
**FR #9882 CAST IRON:** chair offers on shop `worker ready` and on `DONE` same-tick; `!bored` is fallback only (see [empty-offer-operator.md](empty-offer-operator.md)). Sibling FR #9879 covers inbound-transcript push notify for monitor overlay.


When seats hear `nothing queued` while `queue.json` still has unaccepted rows:

- Operator playbooks: **[empty-offer-playbook.md](empty-offer-playbook.md)** (FR #2448) and **[empty-offer-operator.md](empty-offer-operator.md)** (FR #2446 heal APIs).
- Log fields: `require_machine` / `ledger` / `out-of-focus`; seat-ledger heal when every live pin-machine seat GIVEUP'd; shop workers on pin machines.
- `queue_flow` auto-heals pin+ledger starvation (FR #2446) and raises a finding after **>10m** of pin-only / empty offerable for idle seats (FR #2448).
- **FR #14207:** on non-chair hosts, missing local `queue.json` soft-passes only the file probe (FR #8579). When the live `/bob/v1/report` still shows idle seats and offerable unaccepted rows, `queue_flow` EXIT 1 (`true starve` from the live estimate) so the check cannot report ok while tasks are waiting.
- **FR #14260:** when the local queue file is absent and live `/bob/v1/report` is stale, `queue_flow` EXIT 1 carries fingerprint `monitor:queue_flow:missing_local_queue_live_unusable` and a stable `dedupe_key` (pass to `Report-BobiverseIntakeIssue.ps1 -DedupeKey`). `ticket_closure` auto-closes open monitor receipts once the live report is fresh again.

## idle_seats (FR #1116 / #8536 / #9461)

`Test-JeevesMonitorIdleSeats.ps1` / `tools/monitor/idle_seats.py` finds idle digest seats only when at least one unaccepted row is **offerable** to a live idle seat (same gates as `offer_focus_top`: needs_human, cooldown, skip labels, machine pin, ledger, UAT/MRB rules).

**FR #9644 CAST IRON:** idle seats + ungated open work is FAIL. `idle_seats` EXIT 1 emits fingerprint `idle_with_open_work` and chair-heals via `push_idle_offers_via_chair_outbox` / `offer_to_idle` (default on; `--no-chair-heal` + `--no-intervene` for report-only). Reaffirms #9628 / #9460. Same-turn MONITORING bridge still owes #9627.

**FR #14142 / #14320 / #14702:** payload carries `dedupe_key` / `dedupe_keys` (sha256 of `idle_with_open_work`, same shape as `online_zero_workers` FR #12116 / chair `stall_filer`). Pass `-DedupeKey` from JSON when filing monitor intake so non-chair cycles comment instead of opening twins; intake also derives that key from the receipt title/body when omitted (FR #14320). While starve persists the keeper stays open; FR #14836 skips repeat intake/webhook comments on that open receipt each monitor cycle (chair heal + `stall_filer` / `ticket_closure` still clear the fingerprint when the detector goes silent); after chair heal closes the receipt, a later starve episode files fresh (`filed_after_heal`) instead of reopening the healed issue. `ticket_closure` runs `idle_with_open_work_receipt.reconcile_open_idle_with_open_work_receipts` each pass. When the detector is silent, chair `stall_filer.maybe_close_healed_idle_with_open_work_intakes` (from `idle_seats`) plus ticket reconcile close open receipts (no repeat intake each cycle). FR #14702: do not clear `stall_filer` fingerprint state merely because chair heal or intervene wrote a line while starve is still active; receipt reconcile treats `EXIT_ERROR` / skipped idle_seats as “still starved”; non-chair chair-heal stages the live-report snapshot even when a stale local `queue.json` exists. FR #14810: receipt probe uses `idle_with_open_starve_still_active` so unusable/missing live `/report` findings do not look healed; `stall_filer` drops fingerprint state only after at least one successful receipt close (not on list/close errors alone). FR #14816: `idle_seats.check` is observational only; `maybe_clear_idle_with_open_receipt_when_verified` runs from `main` after heal/intervene and skips receipt close while `observation_uncertain` (for example missing local `digest.json` on a non-chair host without live-report paint). FR #14821: `idle_with_open_work_receipt` / `ticket_closure` receipt reconcile uses `probe_idle_with_open_starve_for_receipt_reconcile` so chair-local silence cannot close receipts while a fresh live `/bob/v1/report` still shows idle+offerable (avoids premature close and next-cycle ``filed_after_heal`` intake). FR #14823: `idle_seats.main` uses that same probe in `maybe_clear_idle_with_open_receipt_when_verified` before `stall_filer` receipt close. FR #14827: intake reopens a closed `monitor-idle-open-work` keeper (instead of ``filed_after_heal`` or a twin) when the live `idle_with_open_work` probe still reports starve—so a merged implement PR or premature receipt close does not spawn a new issue each monitor cycle while work is still waiting. FR #14831: intake ``_skip_closed_monitor_idle_dedupe_hit`` keeps the explicit ``dedupe_key`` path on that reopen when starve persists; staged non-chair ``offer_to_idle_seats`` chair-heal uses ``assign_outbox_dedupe`` / ``outbox_io`` so repeat monitor ticks do not append duplicate undrained shop-wire lines to the fleet ``chair-outbox.txt``. FR #14925: ``ticket_closure`` passes chair/digest/ops homes into ``reconcile_open_idle_with_open_work_receipts`` (same ``probe_idle_with_open_starve_for_receipt_reconcile`` as ``idle_seats``); after at least one successful receipt close, reconcile clears ``stall_filer`` ``idle_with_open_work`` fingerprint state on the authoritative ops home (retained on list/close errors or while starve is still active). FR #14932: ``probe_idle_with_open_starve_for_receipt_reconcile`` and intake ``monitor_idle_open_work_starve_still_active_for_intake`` use ``non_chair_overlay()`` plus ``require_missing_queue=False`` on the live ``/bob/v1/report`` snapshot so chair-local silence cannot ``filed_after_heal`` a twin while non-chair monitors still see idle+offerable.

**FR #14256:** `health` soft-passes missing local ircJeeves/BobCallback on non-chair hosts when live `/bob/v1/report` is fresh, including FR #9557 empty/stale local `queue.json`. Payload fingerprint `non_chair_health:local_services_missing` + `dedupe_key`; chair `stall_filer.maybe_close_healed_non_chair_health_intakes` closes open `monitor health:` receipts when overlay clears (no repeat intake each cycle).

**FR #14075 (non-chair chair-heal):** when a monitor host has no local `queue.json` and no `JEEVES_MONITOR_DIGEST_HOME`, live-report starve stages queue+digest under `%TEMP%\\bobiverse-live-heal\\` and runs `offer_to_idle_seats` against that snapshot. Delivery requires a remote chair fleet outbox: set `BOB_CHAIR_FLEET_OUTBOX`, or `BOB_CHAIR_HEAL_OUTBOX`, or `BOB_CHAIR_OUTBOX` / `--chair-outbox` pointing at the walrus Jeeves `outbox.txt` (sibling `chair-outbox.txt` is used; FR #14818 passes CLI `--chair-outbox` into fleet resolution before env). Without a remote path the heal marks `skipped=no_chair_fleet_outbox` after staging (no silent `non_chair_no_fleet_home` pushed=0). When live staging is required but fails, heal skips with `live_report_stage_failed` instead of using a stale local `queue.json` (FR #14818).

**FR #10557:** Cursor cloud shop nicks ``<machine>-cloud1`` / ``cloud2`` count as real idle seats (``bobreport.is_shop_starve_nick``) so starve math, ``intervene_assign``, and chair ``offer_to_idle`` cover them without monitor soft-OK.

**FR #9461 (deterministic intervene):** EXIT 1 (idle + offerable) **triggers** ear-relay !assign by default (--intervene, use --no-intervene for report-only). Implementation: `tools/monitor/intervene_assign.py` + `scripts/Invoke-JeevesMonitorInterveneAssign.ps1`. Picks eligible idle shop nicks and MERGEABLE-preferring unaccepted rows, appends UTF-8 no-BOM PRIVMSG #bobiverse :!assign <nick> <repo> <TASK> <n> to the ear outbox (**FR #14047:** LocalSystem ircBob drains only `<install>\home\outbox.txt`, e.g. `C:\ai\bob\home\outbox.txt` on redqueen; never Admin `%USERPROFILE%\.bobiverse\outbox.txt`; override `BOB_EAR_OUTBOX`), paces >=3s, skips self-MRB and needs_human (unless --force-needs-human). **FR #14047:** before enqueue, skip duplicate (nick, repo, TASK, id) when the same line is already undrained in that outbox or `offered_to` that nick is still within `BOB_WORKER_HARVEST_HOLD_S` (default 90s). Never edits queue.json, never touches Ergo, never Start-BobWorker. Optional --truncate-outbox when companion *.pos is at EOF. --intervene-dry-run plans without writing. Sibling chair-side push: FR #9460.

**FR #14047 (assign duplicate blast):** `assign_duplicate_blast` EXIT 1 with fingerprint `assign_duplicate_blast` when chair `cmd-trace.log` / `stdout.log` shows two or more identical `assign: sent <nick>: TASK owner/repo#N` lines for the same job within 60s.

**FR #9878 (ear mute / cmd-trace stale => Jeeves shop-wire):** Prefer ear !assign while chair `cmd-trace.log` is fresh. When cmd-trace is missing or older than `BOB_CMD_TRACE_MUTE_S` (default 120s), or `--shop-wire` is set, MONITORING intervenes as the Jeeves service: append UTF-8 no-BOM shop-wire to the chair outbox (`BOB_CHAIR_OUTBOX` or `%USERPROFILE%\.jeeves\outbox.txt`):

```text
PRIVMSG #<machine> :<nick>: MRB|FIX|FR owner/repo#N <url>
PRIVMSG #bobiverse :assign: sent <nick>: TASK owner/repo#N <url>
```

Helper: `tools/monitor/shop_wire_assign.py` + `scripts/Send-JeevesShopAssign.ps1` + intervene `--prefer-shop-wire-on-mute` (idle_seats default on). Durable tip does **not** need live walrus (path override / fixture). **Live mute incidents** that must write the walrus chair outbox: stamp/honor `require_machine=walrus` (pair with #9871/#9872); do not tip those live ops from redqueen alone. **Intervene chair outbox (FR #14404):** `idle_seats --intervene` passes `BOB_CHAIR_OUTBOX` or `--chair-outbox` into `intervene_from_report`; when neither is set, intervene uses the seat outbox only (ear-relay path).

**FR #8536:** when idle seats exist and `offerable_for_live_seats==0`, the check stays EXIT 0 and sets `healthy_idle_empty_offerable=true` (and `queue_needs_human_only` when every unaccepted row is needs_human). Notes say do not recycle as hung. Digest `queue` also exposes `offerable_count` / `queue_needs_human_only` for TipForm.

## mrb_same_machine_starve (FR #9478)

`Test-JeevesMonitorMrbSameMachineStarve.ps1` / `tools/monitor/mrb_same_machine_starve.py` EXIT 1 when idle same-machine non-author seats are blocked from offerable MRBs and no free cross-machine reviewer can take them (hard #9401 / omitted `free=`). Soft tip free-other-machine allows siblings when other machines are busy-only. Remediation: prefer cross-machine `!assign`; install tip jeeves.exe after Depends-on #9475/#9476. Report-only; never WinRM rebuild from this check.

**FR #8866 (non-chair):** when neither home has `queue.json`, the check fetches one live `/bob/v1/report` (same missing-queue rule as `queue_flow` FR #8579). It does not need a local `digest.json`. Idle seats come from the report after dropping `workers_stale` machines. `offerable_for_live_seats` is an estimate (`offerable_estimate=true`): pending offer, needs_human, cooldown, and an explicit `require_machine` matched to an idle seat machine. Unverified gates (not applied): focus, ignore, ledger, review-author, FR/MRB shape, free-fuel, inferred pins. Idle seat plus estimate > 0 is EXIT 1 and names each nick. No live idle seats is EXIT 0. A missing, stale, or incomplete report is EXIT 1 (`local queue missing; live report unavailable/stale/incomplete`) with `idle_seats=[]`.

**FR #14524:** that unusable-report EXIT 1 carries fingerprint `monitor:idle_seats:missing_local_queue_live_unusable` and a stable `dedupe_key` (pass to `Report-BobiverseIntakeIssue.ps1 -DedupeKey`; intake also derives it from the receipt title/body when omitted). While the outage persists the keeper stays open and intake comments only; `ticket_closure` runs `idle_seats_missing_queue_receipt.reconcile_open_idle_seats_missing_queue_receipts` and closes open receipts when the live report is fresh and structurally usable (same predicate as the check). A later outage files fresh after the healed receipt is closed.

**FR #9557 (empty/stale local ops home):** a present but empty `queue.json` / empty digest on a non-chair host (typical Admin `~/.jeeves` on redqueen while ACC lives on walrus) must not paint false idle/starve. `local_ops_stale_vs_live_report` compares local buckets to a fresh `/bob/v1/report` (`empty_local_queue` / `missing_local_queue` / `missing_local_digest` / `seat_state_mismatch`). When stale and the live report is usable, idle_seats still uses live seats/queue for the non-chair overlay path below (FR #14404); stale-local early return uses `source=live_report_stale_local`, `stale_local_home=<why>`. When stale and the live report is unusable, soft-skip EXIT 0 with `skipped=stale_local_home` (no false starve). Token-free monitors may set `JEEVES_MONITOR_DIGEST_HOME` (UNC/shared chair digest) ahead of seat-local `BOB_DIGEST_HOME`.

**FR #14338 / #14404 (non-chair overlay live authority):** when `non_chair_overlay` metadata is present and the live `/bob/v1/report` is structurally fresh (`require_missing_queue=False` per FR #8579), `idle_seats.check` always routes through live report seats and queue (`source=live_report_non_chair_overlay`), not only when local `queue.json` diverges from live. `_check_live_report` filters stamped-closed assign rows via `intervene_assign.filter_closed_assign_rows`. `report_idle_shop_nicks` / `local_idle_absent_on_live` drop local idle shop nicks absent from the live idle set; busy contradictions still use FR #9849 `local_idle_contradicted_by_live`. When live is unusable but overlay metadata remains, the local fallback path keeps FR #14404 ghost and closed-row filters. Intervene `--chair-outbox` may fall back to `BOB_CHAIR_OUTBOX` when no explicit path is passed.

**FR #9849 (local idle ghosts vs live busy):** when local digest paints shop seats `idle` (and idle+offerable would EXIT 1 / true-starve) but a fresh live `/bob/v1/report` shows those same nicks as doing/accepted, `idle_seats` and `queue_flow` drop the contradicted nicks, annotate `local_stale` + `local_stale_idle_nicks`, and soft-ok when no real idle seats remain. Remaining real idles still EXIT 1. Prevents !assign storms from stale local paint while the live chair is busy.

- Gated-only queue + idle seats â†’ EXIT 0
- Idle seats + offerable row â†’ EXIT 1
- Pin-only empty offer sustained >10m â†’ EXIT 1 (`queue_flow`, FR #2448 / #2446)

## auto_feed (FR #8493)

`tools/monitor/auto_feed.py` treats a missing `auto-feed.json` as configured=false. That stays EXIT 0 when no idle seat has an offerable row. When auto-feed is absent or disabled **and** `idle_seats` would EXIT 1 on the **live chair** host, this check EXIT 1 with the idle and offerable counts and says seats must `!bored` or auto-feed must be enabled. On **non-chair** overlay (FR #14079 / digest #14074) a missing local auto-feed file soft-passes EXIT 0; `idle_seats` still alerts on fleet idle+offerable. The check does not turn auto-feed on.

Open product PRs with no MRB or FIX row stay on `open_pr_mrb_missing` (FR #8377 / #9635). Default heal enqueues them in the same check cycle (`--no-heal` for report-only).

## chair tree without git (FR #8493)

`needs_human_false_positive` calls `gitclaim.heal_false_needs_human_for_infra_soft` every monitor cycle, so a false `needs_human` from `worktree-create-failed:disk`, `holder_bored`, or `busy` does not persist past the next cycle **when that function is in the live chair tree**. A flat `<ai root>\jeeves` with no `.git` does not fast-forward on `Restart-Service ircJeeves`. Install a sparse git worktree or Apply the latest release; a restart alone leaves the previous `gitclaim.py`. Do not hotpatch the live chair from a worker seat.
## Idle-seat eligibility recovery (FR #6256)

See [idle-seat-recovery.md](idle-seat-recovery.md) for the decision table, evidence freshness, and shop-only `!recycleseat` handoff when author-only MRB deadlock is remediable by a fresh session.

