---
name: bobiverse-bob-worker
description: >
  How to start and operate a bob shop worker: ircBob cloud shop seats (FR #10522) and manual desktop bob-worker.exe CLI; tray refuses mode=agent desktop-cli starts (FR #11451); !startworker may queue but tray path does not launch desktop CLI; automatic Grok -> Cursor -> OpenCode when desktop CLI runs; CWD <ai root>\bob\worker, always-new agent, IRC relay, logs. Tray Agents is Plan/Priority/Jeeves/Ask/Hours (Ask FR #14538, Hours FR #14415); no Workers submenu (FR #11393). Use when starting, debugging or changing the worker.
---

# bobiverse bob - worker agent (bob-worker.exe)

> **CAST IRON RULE - HARVEST AND FILE EVERYTHING (read this first, every time).**
> 1. ALWAYS harvest skills you learn and file EVERY issue / FR / bug / gap you find to the intake webhook in the
>    SAME turn. Never leave a finding unfiled, never "note it for later", never skip it because it is small.
> 2. File with the intake webhook (no secret or login needed; `POST https://bob.ntsa.uk/bob/v1/intake`; offline it is
>    queued locally and retried):
>    `.\scripts\Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/bobiverse -Kind issue -Title "short title" -Body "what / where / evidence / fix"`
>    (`-Kind issue|fr|skill|harvest`; always pass an explicit `-Repo owner/name`).
>    **Workers > Cursor harvest (FR #8718):** tray, worker, and Cursor-start lessons from that seat use `-Repo SimonBarnett/bobiverse`. Do not file them on a-search.
> 3. BEFORE finishing ANY debugging session run the harvest step:
>    `.\scripts\Invoke-BobiverseHarvest.ps1 -Summary "what broke / what fixed it" -Lesson "one learned playbook line"`
>    then `.\scripts\Invoke-BobiverseHarvest.ps1 -Flush` to resend anything that was queued while offline.
> 4. Never put a token, password, SASL/NickServ secret, key or private hostname in a filing, a skill or a log.
>
> **Workers > OpenCode harvest (FR #8731):** tray, worker, and OpenCode-start lessons from that seat use `-Repo SimonBarnett/bobiverse`. Do not file them on a-search.
> **Workers > Grok harvest (FR #8724):** tray, worker, and Grok-start lessons from that seat use `-Repo SimonBarnett/bobiverse`. Do not file them on a-search.
>
> **CAST IRON RULE - A NACK MUST SAY WHY.**
> A NACK is not done until the reason is filed to SimonBarnett/bobiverse through the intake webhook, in the same turn:
> `.\scripts\Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/bobiverse -Kind issue -Title "NACK TYPE owner/repo#N" -Body "why"`
> The shop line stays `NACK <TYPE> <owner/repo>#<N>` with the reason on the next line. The intake body is the explanation: job id, seat nick, what was refused, and why. Do not put a token, password, or secret in the filing. A NACK with no intake explanation is incomplete. Wire detail: `bobiverse-bob-job-irc`.

Everything about starting and running a **worker agent** from the bob install (`<ai root>\bob`). The worker is one compiled program,
`<ai root>\bob\worker\bob-worker.exe`, that starts ONE agent, keeps ITS OWN IRC connection and feeds IRC messages into that agent.

## Start it (three ways)

1. **ircBob cloud shop seats** (normal shop path on cloud-enabled boxes, FR #10522). The ear supervises `{machine}-cloud1/2` with program-owned ACK/DONE relay; see `docs/bob-ear.md` (cloud suppress / seats-off signals). The ear may still **queue** `!startworker` / empty-online fill for the tray launcher path — that queue is **not** a successful desktop seat when TipForm refuses `mode=agent` (FR #11451 / desktop-cli). Those queue paths call `Start-BobTrayWorkerExe`, which refuses before copy/start. **Agents** is Plan / Priority / Jeeves / Ask / Hours (FR #8713 / #9640; Ask FR #14538 `vendor\ask\AskAgent.exe`, Hours FR #14415 `vendor\hours\HoursAgent.exe`); no **Workers** submenu (FR **#11393**).
2. **Command line** (PowerShell, operator desktop CLI; the binary cloud seats and manual starts share):
   `& <ai root>\bob\worker\bob-worker.exe --mode agent --install-root <ai root>\bob --machine-id <machine>`
   (`--machine-id` defaults to `BOB_MACHINE_ID`, then the computer name; add `--echo` to also print the log; `--no-tls` is for tests only). Optional `--agent grok|cursor|opencode` matches an explicit seat; omit `--agent` for Automatic.
3. **Selection preview, starts nothing**: `& <ai root>\bob\worker\bob-worker.exe --mode agent --dry-run` prints JSON
   (`decision`, `reason`, the fuel readings, the cwd). Use `--list-agents` for the CLI seat list JSON (no start).

`--mode plan` is the plan variant. MSI vendors `plan\PlanAgent.exe` from skills-visionary (FR #8833 / #9354). How-to-plan content lives at https://github.com/SimonBarnett/skills-visionary (`bob/agents/plan/README.md`). Tray **Agents > Plan** / `bob-worker.exe --mode plan --install-root <ai root>\bob` starts a NEW plan seat against `<root>\plan` (log: `%LOCALAPPDATA%\Bobiverse\worker\logs\bob-worker-plan.log`). Missing `plan\` → exit 64.

## ALWAYS a NEW agent (CAST IRON, t765u)

Every launch - tray click, command line, or the automatic restart after a hang - starts a **fresh agent**: new session id, and (per click) its own single window. Hang-restart **reuses** the same `run_dir` / `BOB_OUTBOX` (FR #6157 / FR #6917) so the FROM `[outbox:]` footer stays valid. A new tray click still gets a new pid uuid run folder. The exe never passes `--resume`, `--continue`, `-r` or `-c`, never attaches to or reuses an existing window or process
(`assert_fresh()` refuses such a command line). A second click makes a second, independent agent with its own IRC nick. If the assigned outbox path vanished, recreate **that** path (ensure_outbox / Add-BobiverseOutboxLine); never pick a newer sibling `worker-*` folder.

## ONE window per worker (t771u)

`bob-worker.exe` is a console program and **its console window is the agent's window**. The agent (Cursor TUI or Grok TUI) is started as a child that *inherits that console*
- there is no second console, no separate watcher window, no hidden helper window. The IRC connection, the relay, `!bored` and the health checks run as threads of the same exe. One shop seat start = one `bob-worker.exe` = one window. **Plan** is tray **Agents > Plan** (`--mode plan`, no IRC).
* **Ending the exe ends the agent**: closing the window, `Ctrl+Break`-ing the exe, or killing it ends the agent tree it started (a kill-on-close job object covers a hard kill of the exe, so no orphan agent). **FR #3456:** IRC loss keeps the agent during reconnect grace; only grace exhausted (or `BOB_WORKER_IRC_RECONNECT_GRACE_S=0`) ends the tree with exit 3.
* **External kill parent log (FR #1643 / harvest #1678):** after `proc.wait()` the OS parent is usually gone - capture the create-parent cmdline at `start_agent` time and log it on unexpected exit (`terminated-by-external-kill`). Do not expect `parent_of` after wait to still resolve.
* **The agent ending ends the exe** (exit 0; IRC QUIT).
* Ctrl+C is the agent's own key (the exe ignores it). The relay types into this same console's input, so you can also type in the window yourself.
* The Grok key prompt (when no tokens remain) appears **inside this same window**, input hidden - no dialog.

## Which agent starts

Automatic order, used when a **desktop CLI** seat starts without `--agent` or `--agent` is omitted on the command line (cloud seats choose the agent via ear config; tray **does not** start desktop CLI today):

1. **Grok** `agent.exe` (`%USERPROFILE%\.grok\bin\agent.exe`) when the local weekly reading (`unified.jsonl`, Grok 1.0.41 may report no % but a verified
   local login + current weekly period = available) shows tokens, **or when the Grok reading is unknown** (FR #3997: unknown counts as available for seat start; mid-job still uses explicit exhausted only, FR #3923).
2. else **Cursor** `agent.cmd` (`%LOCALAPPDATA%\cursor-agent\agent.cmd`) when the **high-cost-models OR the auto (low-cost) pool** has more than 0 % left.
3. else **OpenCode** `opencode.exe` when free or Go fuel has more than 0 % left (FR #6120). Model resolution (FR #6363): operator BOB_OPENCODE_MODEL captured at process start, else model from OpenCode config (OPENCODE_CONFIG or ~/.config/opencode/opencode.json(c)), else fuel-based opencode_default_model(); paused/known-capped candidates fall through; log opencode model=<id> source=env|config|fuel skipped=.... Explicit *-free ids (e.g. opencode/deepseek-v4.1-flash-free) are usable when configured.
4. else a **prompt in the worker window** asks for an `XAI_API_KEY` for this start only (hidden input): kept in memory, handed to the child's environment, never written to disk, never printed or
   logged. Cancel = nothing starts (exit 4).

Seat kind is chosen by the ear / operator (`--agent grok|cursor|opencode` or Automatic). A missing command, or OpenCode with no real usable fuel (Go-only also needs `auth.json` present, body never read), refuses and does not start another agent. Preview: `bob-worker.exe --list-agents --install-root <ai root>\bob`. One explicit seat: `bob-worker.exe --mode agent --agent opencode --install-root <ai root>\bob --machine-id <machine>`. Fuel helper on disk is `scripts\opencode_fuel.py`.

An unknown **Grok** reading is available for seat start (FR #3997). An unknown **Cursor** pool reading is "not available" (falls through). An unknown **OpenCode** reading is also "not available". Readings come from `<ai root>\bob\tools\Get-BobAgentFuel.ps1` (the tray's own local readers:
`Get-BobCursorAgentWeeklyRemaining` via `Get-CursorAgentUsage.py`, `Get-BobWeeklyRemaining`, `Get-BobGrokAvailability`, `Get-BobOpencodeFuel.ps1`; no digest GET).

## What the worker agent gets

* **CWD `<ai root>\bob\worker`** and a first instruction to read the skills in `<ai root>\bob\worker\.grok\skills` and `<ai root>\bob\worker\AGENTS.md`
  (`bobiverse-worker-seat`, `bobiverse-bob-worker`, `harvest`; the CAST IRON harvest rule is at the top of each).
* Grok: `agent.exe --no-auto-update --no-alt-screen --cwd <worker> --disallowed-tools ask_user_question -s <new-uuid> --rules <text> <prompt>`
  (FR #3623: headless agent seats must never block on interactive `ask_user_question`; plan/monitor/maintenance omit the deny).
  Cursor: a generated launcher reads the prompt from a file (IRC text never lands on a command line) and runs `agent.cmd --trust --force --workspace <worker> -- $prompt`.

## IRC (owned by the exe, not by the agent)

**FR #1002:** after numeric `001`, the seat must `JOIN #<machine>` and wait for the JOIN echo (`irc: JOIN` / `irc: joined` in worker.log) before `!bored`. A nick that is registered but has no WHOIS 319 channels is deaf to shop assigns.


* Nick `<machine>-<pid>` (the exe's own pid, the talk-seat rule in `talk_seat_pid.py`); joins **only `#<machine>`**; speaks only there (FR #224: never PRIVMSG a nick or `#bobiverse`).
  Registration: TLS to `irc.ntsa.uk:6697` with the Ergo server PASS (found like the ear's: `home\ergo.password`, `config\ergo.password`, `BOB_IRC_PASSWORD`); SASL only if
  `BOB_IRC_SASL_USER`/`BOB_IRC_SASL_PASSWORD` are already in the environment. The seat does NOT use the ear's NickServ account.
* **Event-driven relay**: a blocking socket read thread receives a line and injects it into the agent's console input from that same thread (WriteConsoleInput into the
  shared worker console) - no poll, no timer. The agent sees `FROM <nick> <target> <text>` as typed input. Ordering/limits: max 8 injections per 30 s, extra messages are
  coalesced into one `FROM (flood-coalesced N messages) ...`; identical consecutive lines are dropped; `POINT/DIGEST/AGPK/SEAL`, `is busy.`, `password=`, `XAI_API_KEY` lines are
  never relayed; messages arriving during the 6 s agent start-up are held and injected the moment it is ready. PMs are relayed only from `Jeeves`.
* **NACK of a second assign (FR #1732):** free-rx / harvest hold only for NACK/GIVEUP/DONE that match the open ACK job id; concurrent NACK while another ACK is open keeps the seat busy.
* **Inject paste (FR #2498 / #1601)**: FR #3894 clipboard races: paste the FROM line via clipboard+Ctrl+V. `OpenClipboard` retries (~20 x 25ms) so rdpclip races do not silently fail. FR #3996: declare x64-safe ctypes restype/argtypes for GlobalAlloc/Lock/SetClipboardData (default C int truncates HGLOBAL on x64). FR #4115: set then **read back** CF_UNICODETEXT (`clipboard_set_verified`); mismatch/fail falls back to **one batched** KEY_EVENT write (`path=keys reason=clipboard_fallback`) — still **never** the per-char KEY_EVENT #2498 drip. Log `relay: clipboard readback ok|mismatch|fail` and `step=<alloc|lock|set> last_error=` on set failure. Opt out: `BOB_WORKER_INJECT_PASTE=0` forces KEY_EVENT batch only. Cursor seats (merged #4462): when the env is unset, `_start_cursor_turn_watcher` sets `BOB_WORKER_INJECT_PASTE=0` so the job is one batched KEY_EVENT (cursor-agent treats Ctrl+V as a literal v). An explicit value still wins. FR #4464: start_agent applies that same default for kind=cursor even when should_start_cursor_turn_watcher is false (BOB_WORKER_CURSOR_TURN_WATCH=0 or bored-on-turn-end off). FR #6158 / FR-OC-INJECT: kind=opencode gets the same unset->keys default at start_agent (ReadLine paste is unreliable; set BOB_WORKER_INJECT_PASTE=1 to force clipboard). Path logs include `kind=<agent>` (e.g. `relay: inject path=keys kind=opencode`). OpenCode submit-verify probes `run_dir/opencode-turns.jsonl` `turn_started` (FR #6157 markers); FAILED re-injects once then `GIVEUP ... submit-verify failed` (receipt ACK does not block; skip re-inject while turn_open). Logs `relay: inject path=paste|keys|fail`. Then wait BOB_WORKER_SUBMIT_GAP_S (default 0.20s) and Enter twice so the TUI submits. FR #4115: restore the prior clipboard after `BOB_WORKER_CLIPBOARD_RESTORE_S` (default 8s) **only if** it still holds our text (early restore caused Grok "Couldn't read clipboard text"). Live seats need a rebuilt bob-worker.exe (Build-BobWorker / MSI) - source-only patches do not update the frozen PyInstaller binary.
* **Submit verify (FR #2696 / #2791 / #4115)**: after paste+Enter, probe grok `events.jsonl` `turn_started` / `unified.jsonl` `prompt.enqueue` for this session/pid; if no submit within `BOB_WORKER_SUBMIT_VERIFY_S` (default 3s), send **Enter only** (never re-paste **inside** the verify loop) up to `BOB_WORKER_SUBMIT_VERIFY_RETRIES` (default 3) with backoffs 3/5/8s. Logs `relay: submit-verify ok|retry=n|FAILED`. Stop early only on submit probe / turn_open (FR #4732 Cursor / FR #4889 Grok) or, when no probe exists, on an open ACK for the **injected** job (`assign_job_ref` / `ack_job_ref`); receipt ACK-on-receipt and unrelated open ACKs must not skip retries. Opt out: `BOB_WORKER_SUBMIT_VERIFY=0`. Async so the IRC relay thread is not blocked. **FR #4115 after FAILED:** for a job assign, re-paste the full assign **once**; if that also fails (or reinject cannot start), append `NACK <TYPE> owner/repo#N inject failed` to the run-dir outbox and clear local ack-miss / last_unacked so Jeeves re-offers. Ack-miss remind re-injects the pending assign line (not only a generic outbox reminder). **FR #7180:** default is ready when signed in (seat `GROK_HOME/auth.json` non-empty JSON for Grok; OpenCode auth file when present; Cursor treated signed-in) --- announce `worker ready` and enable `!bored` without waiting for a first turn (waiting deadlocks: a turn starts only after a job, and a job arrives only after `!bored`). Unsigned Grok posts `worker needs sign-in kind=grok` and never ready/`!bored`; digest `post_digest_seat_kind` sets `assignable=false` / `error=needs-sign-in`. Opt-in `BOB_WORKER_STARTUP_WAIT_READY=1` restores FR #4115/#4123 hold-until-first-`turn_ended` (cap `BOB_WORKER_STARTUP_READY_CAP_S`, default 900s; at the cap without `turn_ended`, hang-recycle instead of enabling inject). Needs rebuilt `bob-worker.exe`.
* **ACK on receipt / one held assign (FR #4115):** the program writes `ACK <TYPE> owner/repo#N` to the seat outbox as soon as a Jeeves assign is received (before inject, and for the first assign held mid-turn), so slow paste cannot look like a lost offer. When several assigns were held, `release_held_assigns` injects only the first and appends `NACK <TYPE> owner/repo#N busy, holding <first>` for the rest (no agent turn). Jeeves `ACK status=missing` records a seat hold (`note_seat_hold`) so the seat stays busy after a chair restart.
* **Prompt not accepted (FR #4115):** Grok's own 120s prompt-accept timeout shows "Prompt not accepted, text restored" / "did not accept your prompt within" / "text is back in the input box". `PromptNotAcceptedWatcher` (Windows, grok only) polls the shared console every 5s via `read_console_screen_text`; on match presses Enter with bounded backoff (default 15/30/60s, `BOB_WORKER_PROMPT_RETRY_BACKOFFS`) up to 3 tries. If still showing, give up once: NACK pending assign `inject failed` via InjectRecovery (same #4115 path). Turn started/ended calls `note_activity` so stale toast in scrollback is ignored. Opt out: `BOB_WORKER_PROMPT_RETRY=0`. Logs `relay: prompt-not-accepted detected|Enter retry n/3|cleared|resolved|giving up`. Needs rebuilt `bob-worker.exe`.
* **Stale build notice (FR #2782 / FR #3180 / FR #7834)**: a hotpatch only replaces `<root>\worker\bob-worker.exe`; a running seat keeps its `bob-worker-<sha12>.exe` run copy. At the idle `!bored` point (never mid-job) the exe compares sha12 of the install exe with its own name and, if different (install settled 60s), logs `worker: stale build (...) - keep running and taking work`, announces on the shop, publishes digest `stale_build` (`running`, `installed`, `since`), and reports one exception for that seat and build. It still sends `!bored` and takes work. It does **not** NAK its own `!bored` and does **not** exit `8`. Desktop seat starts are manual CLI (or cloud ear seats); FR #8429 empty-online fill may queue tray requests but the tray refuses desktop-cli agent starts (FR #11451). Opt out of detection: `BOB_WORKER_STALE_BUILD_RECYCLE=0`. **FR #3010:** a seat already silent from FR #2996 (stale `_release_gen`, never reaches idle `!bored` / `post_bored`) will **not** reach this notice after a hotpatch - stop that seat's tree by PID (no open job) and start a new desktop seat via command line (cloud seats restart via ear policy).

* **Liveness answered by the exe**: server `PING`->`PONG` at once, CTCP PING/VERSION, and the fleet `ping` / `ping <selector>` in `#<machine>` -> `pong` (selector matches the
  nick or the machine id; prefix/substring/`*`/`?`). Pings are never forwarded to the agent (no wake, no flood).
* **Reply path (FR #2380)**: the agent appends `PRIVMSG #<machine> :text` (or plain text) lines to `$env:BOB_OUTBOX` (bob-worker sets it on every agent child) or the path in the first instruction / each injected `FROM ... [outbox: <path>]` footer
  (`%LOCALAPPDATA%\Bobiverse\worker\run\worker-<machine>-<pid>-<id>\outbox.txt`). Recreate that assigned path if it vanished (FR #6917). **Never** the ear's `home\outbox.txt`. Never glob the newest `worker-*` sibling. Lines for any other target are refused.

## If IRC is lost: reconnect with grace (FR #3456)

On IRC loss the seat **keeps the agent** and tries to reconnect with backoff for
`BOB_WORKER_IRC_RECONNECT_GRACE_S` (default **600** seconds / 10 minutes). Same nick, shop
`#<machine>` only. Outbox ACK/DONE lines that fail to send are **held and flushed** after
reconnect; the seat also re-sends ACK for the open job so Jeeves keeps the assignment.

When grace is exhausted the seat exits cleanly with code 3 (`EXIT_IRC_LOST`). Jeeves FR #3400
releases any orphaned accepted row on PART/QUIT. Set `BOB_WORKER_IRC_RECONNECT_GRACE_S=0` for
the legacy behaviour (kill agent tree immediately, no reconnect).

**FR #2601 seat-heal:** clean `irc-lost` (exit 3) does not fire the crash hook. TipForm
`bob-tray.exe` Watchdog tops **agent** seats back up to the hard cap of 2 after a final exit.
Opt out heal: `BOBIVERSE_WORKER_SEAT_HEAL=0`.

## Agent health (while connected)

Sampled every 5 s over the agent's own process tree. **Hung** means: input was injected and the tree then shows no CPU/IO activity at all for 300 s ("no output / heartbeat"; the "not responding window" rule only applies if the agent owns a GUI window). An idle agent that is just waiting for input is NOT hung. A hung agent is killed (its tree) and replaced
by a **NEW agent** (never a resume) after a backoff of 5 s, then 15 s, then 45 s; at most 3 restarts per incident - the 4th hang ends the seat (exit 5). The restart list is monotonic per incident (FR #4180): entries are cleared only when the *last* restart is older than the window, so mid-chain ages cannot reset the counter to 2/3 forever. Every restart is logged
(`HUNG (<reason>); restart n/3 after Ns backoff`), and the message that was in flight is re-delivered to the new agent. **FR #4180:** while the seat is in the out-of-fuel hold, HangDetector and ack-miss must not recycle or respawn.

**FR #8249 progress heartbeat:** digest `last_progress` is posted by a dedicated `progress-heartbeat` thread (not the health loop) for as long as the ACK is open and the seat wrapper is alive. Turn ends, FINISH re-injects and failed-turn retries must not stop it. Skip-reason log lines attribute a missed POST. A heartbeat is liveness for the silent-seat sweep, not proof of useful work.

**FR #3623 ask_user pending:** a Grok `ask_user_question` that stays open (events.jsonl `tool_started` without `tool_completed`) leaves the process alive with ACK held, so HangDetector never fires. Agent launches deny that tool; if it still appears, after `BOB_WORKER_ASK_USER_PENDING_S` (default 60 s) the seat logs `stuck: ask_user pending <s>s`, sends Enter once (auto-answer), then after `BOB_WORKER_ASK_USER_ENTER_GRACE_S` (default 15 s) recycles with reason `ask-user-pending` (NEW agent; prior ACK void / job re-offered via re-deliver). Needs rebuilt `bob-worker.exe`.

**FR #10481 Cursor waiting-for-interaction:** a Cursor agent that calls `AskQuestion` (or asks the operator in transcript text) while ACK is open keeps the CLI alive with no DONE — HangDetector does not fire. After `BOB_WORKER_CURSOR_INTERACTION_PENDING_S` (default 60 s) the health loop logs `stuck: cursor waiting-for-interaction`, posts `GIVEUP <TYPE> owner/repo#N waiting-for-interaction` (FR #4784), clears the local ACK, and recycles with reason `waiting-for-interaction` (NEW agent; job re-offered via re-deliver). Agent rules forbid interactive ask tools; do not wait on a person — NACK/GIVEUP in the same turn. Needs rebuilt `bob-worker.exe`.

## `!bored`, ACK and DONE (the program posts `!bored`, you write ACK/DONE)

The exe posts `PRIVMSG #<machine> :!bored` itself - **never the model** - (FR #100 / #1611 / #2802 / #2811 / #2834 / #2875): when the agent is ready (seat start), after DONE/NACK/GIVEUP **once the harvest hold ends**, and while idle (first after 120 s of quiet, then every 180 s). **FR #2802 (grok):** a session `events.jsonl` turn watcher releases the hold on `turn_ended` (and idle turn end posts reason `turn`); `harvest_hold_s` (default 90 s, `BOB_WORKER_HARVEST_HOLD_S`; outbox activity extends it) is the **fallback** when no turn-end signal arrives. Opt out: `BOB_WORKER_BORED_ON_TURN_END=0`. **FR #7265:** every seat kind (Grok, Cursor, OpenCode, Aider) sends `!bored` as soon as the turn ends with no open job — skip the harvest clock when no turn is open (FR #9364: never armed or already ended) and flush parked assigns; `harvest_hold_s` fallback only while a turn is open (log `bored: fallback timer, no turn_ended seen`); each send logs `kind=` and `trigger=`. Aider uses `ProcIdleTurnWatcher` (`BOB_WORKER_AIDER_TURN_WATCH=0` disables). **FR #6157 (opencode):** the launch wrapper appends `turn_started`/`turn_ended` to `run_dir/opencode-turns.jsonl`; Supervisor reuses `GrokTurnWatcher` on that file so BoredEmitter gets the same harvest-hold / done-miss / startup wait-ready path (opt out `BOB_WORKER_OPENCODE_TURN_WATCH=0`). **FR #2834:** if a turn is still open after DONE (watcher saw `turn_started`, no `turn_ended` yet), keep holding past `harvest_hold_s` until `turn_ended` or `BOB_WORKER_TURN_HOLD_MAX_S` (default 600 s; logs `bored: turn hold max`); this also delays FR #2782 stale-build recycle at `post_bored`. **FR #2875:** `turn_ended` with the job ACKed but no DONE/NACK/GIVEUP arms done-miss (log `done-miss armed`); after `BOB_WORKER_DONE_MISS_GRACE_S` (default 20 s) inject one bob-worker reminder (do not check the drained outbox); if the reminder turn also ends with ACK still open, or `BOB_WORKER_DONE_MISS_REPLY_S` (default 180 s, FR #7352) elapses with no DONE/NACK/GIVEUP (no second turn required), clear ACK, post `GIVEUP <TYPE> owner/repo#N no-terminal-reply` (FR #4784) then `!bored` reason `done-miss` (never invent a DONE verdict; local ACK clear alone leaves Jeeves `nak busy`). **FR #2996:** that done-miss release must set `_release_gen = _turn_gen` (same as a normal turn-end release) so later `nak`/`idle` `!bored` are not gated forever; `_run` also clamps past-due waits to 0.5s so a stale gate cannot `wait(0)`-spin a CPU core. **FR #3012 / #3019:** mid-job `402 Payment Required` / `usage balance exhausted` / Cursor `NEEDS_AUTH` is out-of-fuel (not done-miss) — the exe GIVEUPs the open ACK with `out-of-fuel`, reports on the shop + digest, and holds quiet until fuel returns (Cursor: fuel-reading poll + optional log override). **FR #4180:** while that out-of-fuel hold is active, ack-miss / HangDetector must not remind, recycle, or respawn a NEW agent, and Relay must not inject assigns — each arriving assign is `NACK … out-of-fuel` with no paste; the hang-restart counter is monotonic per incident (do not drop mid-chain entries just because one aged past the window) so 3/3 is reachable; unknown/failed fuel readings still do not count as exhausted (FR #3923). **FR #2811:** while the harvest hold is active (including the open-turn extension), Relay parks incoming Jeeves assigns (`held_until_turn_end`) instead of pasting mid-harvest; deliver on `turn_ended` or via `post_bored` flush at the harvest fallback (flush arms inject-pending and suppresses that tick's `!bored`). **FR #4456:** that park still ACKs the assign on receipt (FR #4115). If the later inject has no submit probe, the first ack-miss reminder re-injects it with forced submit-verify and the next health tick recycles the seat instead of waiting `recycle_s`. **FR #4259:** ignore a repeat DONE after `!bored` already fired for that payload, or after turn_ended already cleared harvest; when harvest wait expires with no open turn and no pending done/free fire, flush held assigns (`_flush_held_on_harvest_expiry`) *before* the busy check so a parked assign cannot block `!bored` forever. Never while busy: open `ACK` (younger than 45 min), inject-pending assign work until ACK/grace (`BOB_WORKER_ASSIGN_GRACE_S`, default 600 s), harvest hold, held assign with no pending done/free fire, or the agent starting/restarting/hung. Jeeves `nothing queued` resets the idle clock but does **not** arm inject-pending (MRB #1617); it **does** start the t817u `nak_s` timer (default 120 s, `reason=nak`) so the seat re-asks sooner than `repeat_s` 180 s (FR #2806) — still never injected (FR #2554). Outbox drain applies ACK/DONE/NACK/GIVEUP busy bookkeeping even when `irc.say` fails (FR #161), and logs `bored: free-rx matched (...)` / `bored: harvest hold` / `bored: turn ended ... hold released` / `relay: held assign until turn end`. Monitor/intake: idle+ungated during this hold is **not** starve (harvest #1665) - wait for `!bored`. At most one `!bored` per second. It stops for good on IRC loss/shutdown.
A `!bored` written by the agent into `outbox.txt` is refused. Jeeves answers by assigning in `!focus` order; you ACK; DONE/NACK/GIVEUP mark the seat idle. Exact lines: skill
`bobiverse-bob-job-irc`; per job type: `bobiverse-bob-job-fr`, `bobiverse-bob-job-mrb`, `bobiverse-bob-job-uat`.

## Exit codes

`0` agent closed / window closed - `2` IRC unreachable at start - `3` IRC lost - `4` no agent possible or key prompt cancelled - `5` hang-restart limit - `6` launch failed - `64` bad usage (worker folder missing).

## Logs

* `%LOCALAPPDATA%\Bobiverse\worker\logs\bob-worker-agent.log` (start-up selection) and `...\run\worker-<machine>-<pid>-<id>\worker.log` (everything the seat did: IRC, injections, restarts).
* **Grok console (FR #7916):** stdin, stdout and stderr must inherit the seat console. Piping or teeing stderr prevents Grok's TUI from rendering. Keep `--no-alt-screen`; use the per-seat `grok-home\logs\unified.jsonl` and session `events.jsonl` for existing diagnostics, not stderr redirection. The blank-TUI guard requires an input frame and prompt, not just letters in the cwd header.
* **Cursor profile (FR #10323):** `kind=cursor` child launches set `USERPROFILE`/`HOME`/`LOCALAPPDATA`/`APPDATA` to `run_dir\cursor-home\` so parallel seats do not EPERM-race on shared `cli-config.json`. The seat home seeds `cli-config.json` once from the machine profile; later seat-local edits are kept across recycle. Ear digest `cursor_account` still reads the interactive profile (FR #7907). Needs rebuilt `bob-worker.exe`.
* The tray log (`Open log`) records `worker: started ...` / `plan: started ...`.
* Never paste a key; the logs never contain one. Crash/spool redact (FR #2411 / FR #2668 / FR #2679) covers `password=`/`token=`/`XAI_API_KEY=`, Bearer/Basic, NickServ IDENTIFY/REGISTER, IRC PASS, URL userinfo, and quoted JSON keys/values (including multi-word `"password": "a b c"`) — keep fake values only in tests.
* **Test fixtures (FR #3304):** never write realistic secret literals in tests (contiguous JWT headers, `Bearer` + JWT, `password=` hunter-style values). Build secret-shaped strings at runtime from parts (a-search: `tests/fixtures/fakeSecrets.js`) or use obvious placeholders (`FAKE_`, `EXAMPLE`, `xxxx`, AWS doc `AKIA…EXAMPLE`). Prefer fixing fixtures over force-pushing history to clear GitGuardian false positives.

## Upgrade / uninstall / seats

The MSI installs `worker\bob-worker.exe`, `worker\AGENTS.md`, `worker\.grok\skills\*`, `plan\...`; the self-updater and `Sync-BobiverseFromRepo.ps1` refresh them. Running seats use the
per-user run copy, so replacing the installed exe never kills or locks a seat; an uninstall leaves running seats alone (they end when their IRC link or window ends). Tray bin refresh **defers** delete of a hashed run-copy while exclusive-open shows it locked by a live seat (FR #1643 / #1678) - that defer is correct, not a stuck cleanup bug.

## Hard cap: IRC-joined agent seats only (FR #3181 / #2522 / #2667)

The hard max of **2** applies only to **agent** seats. Cap count is live agent `bob-worker` process roots plus IRC-joined agent markers in `%LOCALAPPDATA%\Bobiverse\worker\run\seats\<nick>.irc.json` whose pid is still alive and is **not** the onefile child (or other descendant) of one of those roots (FR #3181 / FR #4307 / MRB #4311 / FR #4458). Plan, maintenance, monitor, and seats still at the key dialog (or still connecting) never count and are never refused. Markers alone undercount after tray restart when `run\seats` is empty; process roots alone miss an IRC-marked seat whose cmdline is unknown — keep that disjoint marker as its own seat, never `Math.Max` of the two raw counts, and never count the marker child and the bootloader root as two seats. Readers: `worker_irc_seats.count_cap_agent_seats`, tray `Get-BobTrayWorkerCapRefusal` / `BobTray.Seats`, `startworker.decide`, `bob_worker.worker_cap_refusal`. Missing/unreadable `--mode` is **unknown**, never agent. Enforcement needs rebuilt `bob-worker.exe` + `bob-tray.exe` (not a safe live hotpatch).

## Hard cap recycle / seat roots (FR #2556 / t815u)

A PyInstaller onefile `bob-worker.exe` (or hashed `bob-worker-<hash>.exe`) is **bootloader + same-named child = ONE seat**. Process-root helpers still use `ParentProcessId` filters for heal/reclaim. When reclaiming over the hard max, **never** `Sort-Object ProcessId | Select -Skip N | Stop-Process` on a flat PID list — that destroys whole seats (MarchHare killed seat 38244/40460 after FR #2554 hotpatch). Use `worker_seat_roots` / `worker_seat_tree_pids` / `excess_worker_seat_roots` in `bob_worker.py`, and tray `Stop-BobWorkerSeatTrees` (`taskkill /T` on each seat root so OpenCode grandchildren die with the seat; FR #8597). Machine `!recycle` / `execute_local_recycle` must call `stop_managed_workers` before watch/tray restart. Cap *enforcement* for new agent starts is IRC markers (FR #3181), not process roots alone.

## Install-root job git (FR #4843)

* **Install-root job git (FR #4843 / FR #4988):** never git checkout/commit in --install-root. Seats must `git worktree add` to `Get-BobiverseJobWorktreePath` (`<data drive>\ai\worktrees\<repo>\<job>`; never a drive root). At agent start bob-worker logs install-root: WARN FR #4843 when the install checkout is not on main. Helper: common/scripts/bob_install_root_guard.py (refuse_job_git, install_root_branch_warning). **FR #13550 / #13581:** fleet `.git` is often SYSTEM-only on cloud seats (`FETCH_HEAD` / `refs/heads/*.lock` Permission denied); use `$env:BOB_REPO_CLONE_bobiverse` when set for `git fetch` / `worktree add` (resolved via `common/scripts/repo_clone_store.py`; bridge `repos\<leaf>.git` or `BOB_JOB_WORKTREE_BASE\_repo-clones\<leaf>`). **FR #13841:** ircBob cloud children pin `$env:BOB_JOB_WORKTREE_BASE` in `prime_cloud_seat_config` (same `<data drive>\ai\worktrees` rule as desktop `seat_env_extra`) so MRB `refs/pull/N/head` fetches prefer `<base>\bobiverse\bobiverse.git` and rebound off the install when `FETCH_HEAD` is busy with service sync (pairs with FR #13697 install fetch mutex). **FR #14069 / #14168 / #14475:** when the resolved base under `C:\ai\worktrees` is ACL-blocked for the service account, `ensure_writable_job_worktree_base` (cloud `prime_cloud_seat_config` and desktop `seat_env_extra`) probes writable mkdir on `<data drive>\ai\worktrees` and `BOB_BRIDGE_HOME\worktrees`, then `%LOCALAPPDATA%\Bobiverse\job-worktrees` (user TEMP last resort). **FR #14475:** a writable `BOB_JOB_WORKTREE_BASE` on C: still rescans when that volume is below `BOB_JOB_WORKTREE_MIN_FREE_GB` (default 2) so full `git worktree add` does not ENOSPC mid-checkout (FR #11465 class); operators may pin `BOB_JOB_WORKTREE_BASE` on the `ircBob` service (e.g. `D:\ai\agentic_irc\worktrees`).
* **OpenCode Windows (FR #6240 / #8247):** search with `Get-ChildItem` and `Select-String`, not `grep`/`head`. `BOB_HOME` may be empty. ACK/DONE use `$env:BOB_OUTBOX` only. If `gh auth status` is not logged in, stop; the next step is `gh auth login`. Do not read `hosts.yml` or search for tokens. Headless `opencode run` auto-rejects undeclared `external_directory` paths and has no `--interactive` flag. Do not pass `--auto`. Generated `opencode.json` must allow read-only skill roots and the fleet script roots the skills name (`<ai root>\bob\bob\scripts`, `<ai root>\bob\common\scripts`; FR #7909 / #8064) and must deny `C:\passwords`. A later rewrite must keep those allows. Do not broaden allows to user secrets (including `%TEMP%`). FR #8247: job runs bind scratch to `<worktree>\.bob\tmp` and set TEMP/TMP/TMPDIR/BOB_OPENCODE_SCRATCH there; an `external_directory` reject gets one corrective naming that path, then `GIVEUP … external-dir-loop` after `BOB_OPENCODE_EXTERNAL_DIR_LOOP_MAX` (default 2). An interactive TUI Allow is not evidence that a later `opencode run` will allow the outbox. A job is one `FROM` message. The standing prompt's example id is not a job. `--dir` is the directory bound to that message, and only when the folder exists. A missing folder is NACKed before ACK. A drive root, including a path that canonicalizes to one, is refused. A denial stays a denial. See `bob/docs/opencode-windows-readiness.md`.

## Seat marker + job worktree env (FR #6341)

* At agent start, bob-worker **atomically rewrites** <ai root>\bob\worker\.bobiverse-seat with the live nick and pid (replaces any stale file from an older session).
* Every agent child inherits **$env:BOB_JOB_WORKTREE_BASE** (resolved like Get-BobiverseJobWorktreeBase / FR #4988; directory created if missing). When OpenCode has prepared a job tree, **$env:BOB_JOB_WORKTREE** is the exact path. Seats must use these env vars and **never search drives** for ai\worktrees.
* **FR #14025:** when install-root `git fetch` hits FETCH_HEAD/index.lock Permission denied (ircBob/SYSTEM), run **`python common/scripts/job_install_clone_playbook.py`**; use **`Get-BobiverseJobBareClonePath`** (`<base>\<leaf>\<leaf>.git`, FR #13752) or **`Get-BobiverseJobRepoClonePath`** (`<base>\_repo-clones\<leaf>`) and set **`BOB_REPO_CLONE_<leaf>`**; fetch and worktree-add from that clone, never `<ai root>\bob`.
* **FR #14139:** when `git worktree add` fails on install `.git/refs/heads` or `index.lock` (even after the writability probe passed), the worker **rebinds** to `<BOB_JOB_WORKTREE_BASE>\<leaf>\<leaf>.git` (or provisions it), pins **`BOB_REPO_CLONE_<leaf>`**, and retries. If `git push` still cannot update the branch ref, use **`gh api`** on `repos/.../git/refs` per step 5 in **`job_install_clone_playbook.py`** — do not fight the fleet install.
* **FR #14038 legacy bare `bobiverse-clone`:** `repo_clone_store.resolve_repo_clone` also probes `D:\ai\agentic_irc\worktrees\bobiverse\bobiverse-clone` (and `C:\…`) when the marchhare-class operator mirror already exists; cloud MRB/FR seats pin `BOB_REPO_CLONE_bobiverse` off the install without fetching the fleet sparse tree.
* Seats run **Windows PowerShell 5.1**: use Get-ChildItem -Depth, not -MaxDepth (that parameter is PowerShell 7+).
* Outbox path rules from FR #6333 are unchanged (BOB_OUTBOX run-dir vs OpenCode <worktree>\.bob\outbox.txt).

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Click does nothing | `Open log` -> `worker: exe missing` = bob MSI older than this feature; reinstall. `--dry-run` shows what would start. |
| Key prompt appears although you have tokens | the reading is unknown/stale: run `tools\Get-BobAgentFuel.ps1 -InstallRoot <ai root>\bob` and read the JSON (`null` = unknown). |
| Exit 2, no agent | Ergo PASS missing/wrong or `irc.ntsa.uk:6697` unreachable; check `worker.log` (`IRC refused (464)` = bad PASS, `433` = nick clash - start again). |
| Exit 3 (IRC lost) | Grace exhausted after reconnect attempts, or `BOB_WORKER_IRC_RECONNECT_GRACE_S=0` (legacy immediate exit). Check Ergo/network/`worker.log` for `reconnect grace` / `grace exhausted`. Start a new **desktop CLI** seat via operator command line (tray / `!startworker` queue refuses desktop-cli FR #11451; cloud seats restart via ear). Check `tray-lifecycle.log` for `seat-exit` / `not restarted` (FR #3180); rebuild `bob-worker.exe` after pull for FR #3456. |
| Two windows appear for one click | should never happen: report it (intake). The agent must be a child of the exe's console; look for `CREATE_NEW_CONSOLE` in `worker.log` / a second `bob-worker.exe`. |
| `!bored` never posts | open ACK without DONE/NACK/GIVEUP (busy), agent restarting, or IRC lost. Look for `bored -> shop` / `bored: free-rx matched` / `bored: not sent` in `worker.log`. After a `done-miss` release, if the seat stays silent and burns a core, suspect stale `_release_gen` (FR #2996) — needs rebuilt `bob-worker.exe` **and** a new seat: that silent state never reaches idle `!bored`, so FR #2782 stale-build recycle at `post_bored` never fires; after the hotpatch, stop the seat tree by PID (no open job) and start a new seat manually (FR #3010 / FR #3180). Mid-job `402 Payment Required` / `usage balance exhausted` is **out-of-fuel** (FR #3012): the exe must `GIVEUP … out-of-fuel` at once, report on the shop + digest, and stay quiet (no done-miss, no `!bored`) until fuel returns — never treat 402 as a missed DONE. |
| Seat done-miss / ack-stale then endless `nak busy` | Local ACK cleared but no shop GIVEUP (FR #4784). Look for `seat-release: posted GIVEUP` / `seat-release: GIVEUP posted` before `bored -> shop reason=done-miss|ack-stale`. Rebuild bob-worker.exe; until then hand GIVEUP the accepted job. |
| Seat ACKed then went quiet after Grok 402 / out of credits | Out-of-fuel (FR #3012). Look for `out-of-fuel: detected` / `out-of-fuel: posted GIVEUP` in `worker.log`. Rebuild `bob-worker.exe` with the FR #3012 watcher; until then force-stop the seat tree and start a new seat manually after fuel returns (FR #3180). |
| After out-of-fuel GIVEUP, ack-miss keeps respawning NEW Grok agents / restart counter stuck at 2/3 | FR #4180: out-of-fuel hold must suppress ack-miss remind/recycle and HangDetector respawn; Relay `NACK … out-of-fuel` without inject; restart list clears only when the *last* restart is older than the window (monotonic per incident). Look for `ack-miss: suppressed (out-of-fuel` / `HUNG (...) ignored - out-of-fuel hold` / `relay: refused assign (out-of-fuel)`. Needs rebuilt `bob-worker.exe`. |
| Cursor seat ACKed then stuck after pool hit 0 / NEEDS_AUTH | Out-of-fuel parity (FR #3019): same GIVEUP/quiet/digest contract as grok. Cursor uses mid-job fuel-reading poll (no unified.jsonl); optional `BOB_WORKER_OUT_OF_FUEL_LOG` for a log tail. Look for `out-of-fuel: watcher started (kind=cursor` / `mid-job fuel reading exhausted`. |
| Both Grok seats GIVEUP mid-job while credits remain (`creditUsagePercent` low) | Mid-job fuel poll treated **unknown**/timeout as exhausted (FR #3923). Need rebuilt exe: unknown Fuel must not GIVEUP; require 2 consecutive explicit `pct=0`/`state=exhausted` (or Cursor pool zeros). Look for `out-of-fuel: mid-job reading … known=False` / `streak=` in `worker.log`. |
| Messages do not reach the agent | agent not ready yet (6 s) or `inject failed` in `worker.log`; raw-mode TUIs may need the window to exist - never minimise-kill the console. |
| `relay: injected` in `worker.log` but TUI waits for Enter | First-assign race on a fresh grok TUI (paste lands after Enter) or stale exe. Look for `relay: submit-verify retry=` / `FAILED` (FR #2696). Press Enter once to unblock this line; durable fix = rebuild exe with submit-verify + start a **new** shop seat (harvest #1605 / FR #2696). |
| Agent restarted repeatedly | `HUNG` lines in `worker.log`; after 3 restarts in 30 min the seat ends (exit 5). |
| Seat died mid-job; need who killed it | Look for external-kill / create-parent log from FR #1643. Parent after `wait()` is empty by design - spawn-time cache is the evidence (harvest #1678). |
| Second seat dies after hotpatch recycle (no `shutting down` in worker.log) | Flat PID Skip-N kill (FR #2556). Reclaim with `excess_worker_seat_roots` + `Stop-BobWorkerSeatTrees`, never `Select -Skip N | Stop-Process`. |
| Wrong agent chosen | Automatic follows fuel order; use `--agent` or the ear's explicit kind; fix fuel readings, do not edit the exe. |
| Grok toast "Prompt not accepted" / prompt sits unsent after inject | Grok 120s accept timeout under load (FR #4115). Look for `relay: prompt-not-accepted` Enter retries then NACK inject failed. Rebuild bob-worker.exe; opt out `BOB_WORKER_PROMPT_RETRY=0`. |

File every problem you find: CAST IRON rule at the top.


## PyInstaller pack verify (FR #2406)

Build-BobWorker / MSI ships a one-file PyInstaller bob-worker.exe. Do **not** fail a pack/UAT solely because outer-PE ASCII Select-String misses _OUT_FREE_RX / free-rx / reason=free — those live in the compressed PYZ (bob_worker.pyc). Verify with pyinstxtractor on the exe, or run bob/tests/test_bob_worker_bored_020.py free-rx tests / a scratch outbox GIVEUP and check worker.log for bored: free-rx matched and bored -> shop reason=free. Source-only edits do not update a running tray hashed copy; rebuild + new seat for live proof.

## Skill harvest backlog (FR #1682 / FR #1684) - consolidate by book, then PR

Harvest receipt rule: any receipt whose title or body says DONE, twin, duplicate, filed, or merged is closed by the worker/MRB as soon as it is filed; a receipt is never left open.

Chair **offers** `label:skill` / `harvest:` / `skill:` intake receipts as FR promote jobs (FR #1682). They are not product code FRs; do **not** GIVEUP. Workers consolidate by skill book and open one promote PR so MRB can merge lessons into `.grok/skills`.

When assigned a skill-promote job, or when you have `gh` write and open skill receipts for books you own:

1. Group open skill issues **by owner skill book** (`harvest-agent-skills` table).
2. **Close duplicate** receipts for the same book/lesson.
3. Open **one** `harvest/...` PR per book (or one multi-book PR with clear paths); body lists `Closes ...` and `Duplicates closed: ...`.
4. DONE with PR URL; another seat **MRB** merges. Never push `main`. Never one PR per harvest receipt.

Details: skills `harvest` + `harvest-agent-skills` (Worker: consolidate open skill receipts -> promote PR). Job wiring: `bobiverse-bob-job-fr`.

## Harvested reliability rules (closed skill records #1201-#1460)
- **OpenCode fleet script external_directory (FR #8064 / MRB #8078):** when OpenCode auto-rejects `external_directory` for a fleet script root the skills name, put that root in the generated `opencode.json` allow list (read-only). Do not allow the passwords folder. A later rewrite must keep those allows. Do not park a second copy under `harvest/SKILL.md` (moved from harvest tip #8078).

Skill-intake consolidation: when a worker takes an FR from skill intake (label:skill / harvest), it must close all open issues for that skill book (every harvest/skill issue targeting the same book), open one consolidated PR for them, and cite every issue it closes (Closes #N for each); no per-issue PRs for the same skill book; the worker closes the issues itself as part of DONE.

One issue per issue: when MRB (or any worker) finds a twin/duplicate issue, close the later one and comment a reference to the first; never leave both open; done issues are closed too.

- Treat `outbox.txt` as a durable hand-off: create its parent/file before a drain, append atomically, and never delete the file merely because one drain reached EOF. A later worker/relay must be able to recreate and append safely. See #1201 and the related harvest records.
- `IrcSeat.say()` must report a dead writer as failure and trigger the normal lost-IRC path; never log a successful send when `_write_loop` has already died. Confirm `001` + shop JOIN before posting `!bored`. See the worker-liveness lessons around #1018 and #1201.
- When diagnosing a silent seat, distinguish TCP/WHOIS presence from a confirmed JOIN and inspect the worker's own log/outbox; a registered nick without a shop JOIN is not assignable work.

## Harvest digest (lessons audit 2026-10-06)

Generalised from 21 harvested lessons that never reached this book (audit for FR #2705). The per-lesson table is in `common/docs/harvest-lessons-audit-2026-10-06.md`.

- **Seat inject and submit:** WriteConsoleInput success does not mean submitted. Use a submit gap (default 0.20s) plus a verified second Enter. Clipboard paste must read back before Ctrl+V and restore the operator clipboard later only if still ours (FR #4115; default 8s). **FR #7180:** signed-in seats ready/`!bored` immediately (no first-turn wait). Opt-in `BOB_WORKER_STARTUP_WAIT_READY=1` holds inject/`!bored` until first grok `turn_ended` (FR #2884 / #4115/#4123; `startup_grace_s` / `startup_min_s` on that path). Treat inject as busy until ACK, and after DONE hold `!bored` for `harvest_hold_s` (90s, extended while the outbox has content). On an assign ACK miss, remind with the pending assign line first, then recycle. Drains recreate an empty `outbox.txt`. Nothing-queued replies and outbox drains must log, so silence is never mistaken for a deaf seat. Inside submit-verify, retry Enter only; after FAILED, FR #4115 re-pastes the assign once. **FR #5159 / #4510:** Grok and Cursor both ACK-on-receipt, so receipt ACK must not skip recovery (`block_on_receipt_ack=false`); after a second fail send `GIVEUP <TYPE> owner/repo#N submit-verify failed` (not sit on the ACK). Clear the input; never GIVEUP while a turn is open. Other kinds still NACK `inject failed`. A receipt ACK is not a running turn. Cursor seats (FR #4510 / #4732): verify stops on turn_open or probe (not receipt ACK alone), and after FAILED polls turn_running for BOB_WORKER_SUBMIT_VERIFY_GIVEUP_GRACE_S (default 20s) before GIVEUP. Run verify asynchronously so the IRC relay is not blocked. (9 lessons: harvest #1618, #930, #1008, #1077, #1029, #1022 +3 more, 3 held intake rows)
- **Tray and launch parity:** tray, TipForm, CLI and remote starts share one `bob-worker --describe-launch` plan (argv/cwd/BOB_*), with `prepare_seat_child_env` scrubbing `CURSOR_*`/`SAND_*` after the overlay. Normalize `--root` so the single-instance mutex matches. Recycle and cap-kill by seat roots (`recycle_to_cap`), never by PID order. Watchdog relaunch uses `-ForceNew -SkipTidy` and respects the operator-exit suppress file. Tray readers accept `.work`, `.job` and `.working_on`. Start-Bob prefers the freshly staged bob-ear.exe. `describe_worker_exe_launch` whitelists the maintenance/monitor modes (with `--work-root`) and raises on unknown modes, never silently mapping them to agent. The tray heartbeat (`tray.alive`) runs on a thread timer, never on a WinForms timer that shares the UI thread with the poll. (8 lessons: harvest #1669, #809, #2674, #2709, #2703, 3 held intake rows)
- **Fleet identity:** the fleet id is the registered fleet machine name; ionos's Windows COMPUTERNAME is WIN-MPRE8VI4U6U, which folds to ionos. Seat nicks are `machine-pid`, and `canonical_worker_nick` must parse them without the registry. The assign wire uses the full IRC nick, never a digest display alias. Unit tests must register machine ids, or seat parsing returns None. (4 lessons: harvest #1296, #1067, #1069, 1 held intake row)

## Intake lesson archive

Intake bullets for this book are the second lesson, `lessons.md`, beside this file. `get_skill` returns this file only. OpenCode drops a tool result over 50 KiB, so this file stays the operating manual and new intake bullets append in `lessons.md`. Do not paste that archive back into this file.

## Harvested lessons (intake)

<!-- harvest-tip:intake-in_74aef7c4163b48a8 -->
- Cursor composer does not attach an approved project HTTP MCP unless the agent process is started with --approve-mcps. agent mcp list ready is not evidence the seat can call the server.
<!-- harvest-tip:intake-in_ens_7e1fd149e274 -->
- Hostile bob-worker-net MRB: pytest pins + build-bob-worker-net green; agent !bored refuse in OutboxDrain is CAST IRON.
<!-- harvest-tip:intake-in_ens_527d18c9d56a -->
- In bob-worker-net C# interpolations use ModelTag or null-coalesce, not Python or syntax.
<!-- harvest-tip:intake-in_ens_d863bea18b0b -->
- Chair down: bob-worker must POST worker-remove on shutdown; do not rely on chan_workers IRC alone.
<!-- harvest-tip:intake-in_ens_e3e89950559b -->
- On Cursor boot wait and retry skill-dag list_catalog; if worker-seat missing use bobiverse-bob-worker from catalog
<!-- harvest-tip:intake-in_ens_4b2a3f928bdb -->
- Local worker hotpatch: Install-BobWorkerHotpatch.ps1 from CI artifact; never copy bob-worker.exe without provenance.txt.
- Worker hotpatch copies exe, sha256 and provenance.txt together. Seats keep the hashed copy under LocalAppData until the next start.
<!-- harvest-tip:intake-in_ens_99026e89f7d4 -->
- Harvest MRB on CONFLICTING lesson tip: merge main keep-both; FR workflow-scope doc in bob-worker.md.
<!-- harvest-tip:intake-in_233e08be21964678 -->
- When removing a tray submenu, update ctor-level menu contract tests in the same PR, not only absence asserts in the menu block.
<!-- harvest-tip:intake-in_ens_7f4d63f25fc3 MOVED from harvest PR #13757/#13758 -->
- **Jeeves seat child (intake in_ens_7f4d63f25fc3 / FR #125):** default Jeeves shop seat child is `agent-host.exe` beside `grok`; use the `grok` CLI only for MCP bootstrap, not as the long-running seat process.
<!-- harvest-tip:intake-in_e61cb47a30e14a12 -->
- Linux Watch-AgentHealth launcher crash (FR #14881): pin resolve_powershell and exit 127 before subprocess; hostile assert subprocess.call is not reached when resolve returns None.
<!-- harvest-tip:intake-in_08d2c4cb0b4a4aee MOVED from harvest PR #14918 -->
- append_seat_outbox must use outbox_program_append_refuse_reason (thinking/multiline only), not full outbox_append_refuse_reason --- cloud: monitoring still appends (FR #14438); drain gate stays separate.
<!-- harvest-lessons-eof -->
