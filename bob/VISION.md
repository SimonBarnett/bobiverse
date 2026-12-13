# Vision: bob (ear, tray, worker)

Product folder: `bob/` in `SimonBarnett/bobiverse`. Fleet umbrella: `common/docs/vision.md`.
This file is the **bob-product** vision for MRB/UAT vision-first judgement (FR #1615).

## Objective

Every fleet Windows box runs a maintained **ircBob** ear plus TipForm tray and **bob-worker** seats so shop work (FR/MRB/UAT) flows on `#{machine}` without manual Enter, self-REGISTER, or secret leakage.

LOCKED

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Ear present | `ircBob` Running; nick `Bob-{mid}` on `#bobiverse` + `#{mid}` | `Get-Service ircBob`; `bob/home/irc.log` JOIN lines | Service stopped or shop not joined |
| S2 | One-window worker | Shop work on `#{machine}` flows through **ircBob** **cloud shop seats** (`{machine}-cloud*`, FR #10522) and/or operator-started desktop `bob-worker.exe` (manual CLI). TipForm / `Start-BobTrayWorkerExe` **refuse** `mode=agent` desktop CLI before copy/start (FR #11451 / desktop-cli). The ear may still **queue** `!startworker` / empty-online fill for the tray path — a queued request is not a started desktop seat. Tray has **no Workers submenu** and **no OpenCode keys UI** (FR #11393); **Agents** is Plan / Priority / Jeeves / Ask / Hours (FR #8713 / #9640; Ask FR #14538, Hours FR #14415). When desktop CLI runs: one exe = one console = one agent; Automatic selects Grok then Cursor then OpenCode (FR #3997 / #6120). | `pytest bob/tests/test_bob_worker_020.py` one-window cases; `test_tray_no_desktop_cli.py`; `test_fr11393_tray_no_workers_opencode.py`; `test_fr14641_tray_agents_docs_ask_hours.py`; `test_fr14648_vision_worker_skill_tray_agents.py`; `test_fr11372_ear_owned_cli_seat_docs.py` | Second console / orphan agent; tray starts desktop CLI or OpenCode from the systray |
| S3 | Inject submits | Jeeves `FROM` lines auto-submit in the TUI (no manual Enter) | `inject_console` gap ≥ 0.20s + double Enter; submit-verify probe + Enter-only retry never re-paste **inside the verify loop** (FR #2696); after `submit-verify FAILED`, re-paste the assign **once** then `NACK ... inject failed` (FR #4115); Cursor seats re-paste once then `GIVEUP <TYPE> owner/repo#N submit-verify failed`, clear the input, and do not GIVEUP while a turn is open (FR #4510; a receipt ACK is not a running turn); before GIVEUP poll turn_running for a short grace and stop verify on turn_open|probe not receipt ACK (FR #4732); stop early only when open ACK matches the injected job (`assign_job_ref` / `ack_job_ref`, FR #2791); `test_fr1601_inject_submit_gap.py` + `test_fr2696_inject_submit_verify.py` + `test_fr2791_submit_verify_stop_matches_job.py` + `test_fr4115_inject_recovery.py` + `test_fr4510_cursor_submit_verify_giveup.py` + `test_fr4732_submit_verify_false_giveup.py + `test_fr4889_grok_submit_verify_receipt_ack.py` (FR #4889 grok: never stop on receipt ACK; probe before stop)` | Line sits waiting for Enter (`relay: injected` but agent idle; no `submit-verify ok` / retries exhausted); unrelated open ACK skips retries (`stop/ACK` at 0.0s); lost paste after FAILED with no re-paste / no `NACK ... inject failed` |
| S4 | Shop wire | Program posts `!bored` after DONE/NACK/GIVEUP when the agent turn has ended (FR #1611 / #2802 / #7265 / #9364: grok/cursor/opencode/aider `turn_ended`; skip harvest clock when no turn is open and flush parked assigns; `harvest_hold_s` fallback only while a turn is open); agent writes ACK/DONE only to `#{mid}` outbox | `bobiverse-bob-job-irc`; worker.log `bored -> shop` / `skip harvest hold` / `fallback timer, no turn_ended seen` / `turn ended`; `test_fr2802_bored_on_turn_end.py` + `test_fr7265_bored_on_turn_end_all_kinds.py` + `test_fr9364_skip_harvest_no_open_turn.py` | Model posts `!bored` or PRIVMSG nick/`#bobiverse`; wait full `harvest_hold_s` when no turn is open |
| S5 | CAST IRON harvest | Every gap/skill filed same turn via intake | `Report-BobiverseIntakeIssue.ps1`; AGENTS.md / skills lead with harvest rule | Findings left unfiled |

LOCKED

## Shape

Primary (one): service

Hybrid note: Windows service **ircBob** is the product core; TipForm systray and `bob-worker.exe` consoles are the operator/agent surfaces (not a website).

LOCKED

## Stack

Default: Python `irc_agent` / `bob_worker.py` (PyInstaller `bob-worker.exe`), PowerShell tray (`Start-BobFleetTray`), NSSM `ircBob`, WiX bob MSI, private Ergo `irc.ntsa.uk`.

Why: Matches live fleet install trees under `<ai root>\bob` and the composed flat runtime.

Why-not: Cloud-only agents or public Libera — shops and digests are Ergo + Jeeves.
Digest go-gates (FR #9877): child FRs may run per-child CI; digest-level covering CI / batch `!build` / install receipt wait until all digest children are CLOSED (`digest_ci_gate`).

LOCKED

## Architecture

```
TipForm tray
  ├─ Restart → ircBob recycle (+ Sync/ff on start)
  ├─ Agents → Plan / Priority / Jeeves / Ask / Hours product seats (FR #8713; Ask #14538, Hours #14415)
  └─ Status, Weights, About, Exit (no Workers submenu; FR #11393)

ircBob ear
  ├─ cloud shop seats `{machine}-cloud1/2` when enabled (FR #10522); may queue `!startworker` / empty-online fill — tray path does not start desktop CLI (FR #11451)
  ├─ Nick Bob-{machine}; JOIN #bobiverse + #wonderland + #{machine} (FR #3834)
  ├─ digest report, recycle, outbox PRIVMSG (incl. airc)
  └─ never self-REGISTER shop (Jeeves !register only)

bob-worker.exe (one window)
  ├─ IRC seat nick {machine}-{pid} → JOIN #{machine} only
  ├─ agent selection: Grok → Cursor → OpenCode → key dialog (FR #3997 / #6120)
  ├─ relay: paste/WriteConsoleInput FROM lines (submit gap + Enter×2 + submit-verify Enter-only retry never re-paste inside verify loop FR #2696; post-FAILED re-paste once then NACK inject failed FR #4115; Cursor re-paste once then GIVEUP submit-verify failed FR #4510; Cursor turn_open|probe stop + pre-GIVEUP grace FR #4732; job-matched ACK stop FR #2791)
  ├─ outbox.txt ← agent ACK/DONE/NACK/GIVEUP / PRIVMSG #{machine}
  └─ program posts !bored; never the model
```

Trust: no secrets in filings/logs; Ergo PASS / NickServ / tokens stay in home/config files. Worker speaks only on its shop channel.

LOCKED

## Screens

Tray is the bob UI surface. HTML mocks document tip states for visual UAT later (`design-uat`).

| id | file | state |
|----|------|-------|
| M1 | bob/mocks/home.html | primary — tip with worker lines |
| M2 | bob/mocks/empty.html | empty — idle / no workers |
| M3 | bob/mocks/error.html | error — digest/hover stale |

## LOCKED

- Product path `/bobiverse/bob`; install `<ai root>\bob`
- Ear nick `Bob-{machinename}`; worker nick `{machine}-{pid}`
- Always-new agent (no `--resume` / `--continue`); one window per seat
- Event-driven inject/relay; submit gap (`BOB_WORKER_SUBMIT_GAP_S`, default 0.20s) + second Enter; submit-verify probe + Enter-only retry never re-paste inside the verify loop (FR #2696, `BOB_WORKER_SUBMIT_VERIFY*`); after submit-verify FAILED, re-paste once then `NACK ... inject failed` (FR #4115); Cursor re-paste once then `GIVEUP <TYPE> owner/repo#N submit-verify failed` and clear the input, never while a turn is open (FR #4510); Cursor pre-GIVEUP turn grace + turn_open|probe stop (FR #4732); stop early only on matching-job ACK (FR #2791)
- Shop wire: program `!bored` when the agent turn ends with no open job (FR #1611 / #2802 / #7265 / #9364 all seat kinds; skip harvest when no turn is open; harvest_hold_s fallback only while a turn is open); agent ACK/DONE/NACK/GIVEUP on `#{machine}` only
- CAST IRON harvest + intake every session (before the program's next `!bored`); never print secrets
- Hotpatch: never touch Ergo / `BobIrcd`; restart only the product service concerned

## UNKNOWN

- Exact Cursor/Grok TUI paste-mode timing across all host console types (Windows Terminal vs conhost) beyond FR #1601 defaults; first-paste race mitigated by FR #2696 submit-verify on grok plus FR #4115 post-FAILED re-paste-once; Cursor submit-verify FAILED re-pastes once then GIVEUP submit-verify failed (FR #4510); false GIVEUP after landed paste mitigated by turn grace / turn_open|probe stop (FR #4732)
- Future HTML status site (tray remains primary UI)
