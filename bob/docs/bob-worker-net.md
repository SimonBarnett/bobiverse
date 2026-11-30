# bob-worker-net (.NET 8, FR #9800 / #9801 / #9802 / #9803 / #9804 / #9805 / #9806 / #9808 / #9809 / #9977 / #10401)

Phase 0 scaffold (digest **#9794**) plus Phase 1 fuel (digest **#9795** / FR **#9803**), FR-E IrcSeat JOIN gate (digest **#9796**), and Phase 3 Grok/Cursor spawn (digest **#9797** / epic **#9793**): a console host compiled with the **.NET 8 SDK**, not the in-box Framework 4 `csc.exe` used by tray dialogs. Airc min-spec / no-SDK does **not** apply.

## Layout

| Path | Role |
| --- | --- |
| `bob/worker/dotnet/BobWorkerNet.csproj` | SDK-style `net8.0`, self-contained win-x64 publish; **`ProjectReference`** to `bob/dotnet/AgentIrc` (FR **#9977**) |
| `bob/worker/dotnet/WorkerAgentIrcComposition.cs` | FR **#9977**: `AgentIrcSession` + `AgentIrcCliHost`; host join callback; CLI argv passthrough |
| `bob/worker/dotnet/WorkerJoinChannels.cs` | FR **#9977**: `JoinChannelProvider` returns shop `#<machine>` |
| `bob/worker/dotnet/OutboxDrainAgentIrc.cs` | FR **#9977**: outbox drain via `AgentIrcSession.SendAsync` |
| `bob/worker/dotnet/WorkerListenBusyRelay.cs` | FR **#9977**: queue listen matches while busy; flush on `NotBusy` (AgentIRC **#9976**) |
| `bob/worker/dotnet/AgentArgvPassthrough.cs` | FR **#9977**: strip host flags; preserve agent CLI argv |
| `bob/tests/test_fr9977_bob_worker_agentirc_ci.py` | FR **#9977** CI/source pins |
| `bob/worker/dotnet/Program.cs` | `--version` / `--help` / self-tests; usage exit 64; crash hook |
| `bob/worker/dotnet/IrcSeat.cs` | PASS/NICK/USER -> 001 -> JOIN `#machine`; `CanStartAgent` / `StartAgentGate` |
| `bob/worker/dotnet/SslStreamIrcTransport.cs` | Production `TcpClient` + `SslStream` TLS transport |
| `bob/worker/dotnet/FakeIrcTransport.cs` | In-memory transport for hermetic CI / `--self-test-irc` |
| `bob/worker/dotnet/IIrcTransport.cs` | Injectable byte transport |
| `bob/worker/dotnet/ErgoPassword.cs` | Same search paths as Python `find_ergo_password` (never log secret) |
| `bob/worker/dotnet/AssertFresh.cs` | FR #9806: refuse `--resume` / `-r` / `--continue` / `-c` / session attach flags |
| `bob/worker/dotnet/GrokSpawn.cs` | FR #9806: build argv + spawn with creation flags 0 (inherit console) |
| `bob/worker/dotnet/StartupProgress.cs` | FR #9802: named steps + stdout spinner; `duration_ms=` on Stop |
| `bob/worker/dotnet/Fuel*.cs`, `AgentSelector.cs` | FR #9803: `agent-list-fuel.json` cache, bounded parallel `Get-BobAgentFuel.ps1`, Automatic order |
| `bob/worker/dotnet/CursorPaths.cs` | FR #9808: resolve `agent.cmd` / `cursor-agent.cmd` (never `agent.exe`) |
| `bob/worker/dotnet/CursorFuel.cs` | FR #9808: explicit `--agent cursor` si@ntsa.uk pool gate; refuse without fallthrough |
| `bob/worker/dotnet/CursorSpawn.cs` | FR #9808: PowerShell launcher + prompt file; `--trust --force --workspace` |
| `bob/worker/dotnet/OpenCodePaths.cs` | FR #9809: resolve `opencode.exe` (+ optional auth.json probe) |
| `bob/worker/dotnet/OpenCodeModelResolve.cs` | FR #9809: `BOB_OPENCODE_MODEL` + seat fuel pool |
| `bob/worker/dotnet/OpenCodeFuel.cs` | FR #9809: explicit `opencode` fuel gate; no fallthrough |
| `bob/worker/dotnet/OpenCodeSpawn.cs` | FR #9809: `launch-opencode.ps1` + `opencode run` via PowerShell |
| `bob/worker/dotnet/BobWorkerNet.Tests/` | FR #9802 / #9803 / #9808 / #9809: xUnit pins |
| `bob/worker/dotnet/GeneratedSourceCommit.cs` | Placeholder overwritten by the build script before publish |
| `bob/scripts/Build-BobWorkerNet.ps1` | Invokes `dotnet publish`; embeds source commit; restores placeholder |
| `.github/workflows/build-bob-worker-net.yml` | CI: setup-dotnet -> `dotnet test BobWorkerNet.Tests` -> publish -> PE + self-tests -> artifact |
| `bob/tests/test_fr10401_workflow_oauth_scope_playbook.py` | FR #10401: OAuth workflow scope playbook + dotnet test CI pins |
| `bob/tests/test_fr9800_bob_worker_net_build_ci.py` | Phase 0 pins (dotnet not csc) |
| `bob/tests/test_fr9803_worker_net_fuel.py` | FR #9803 fuel layer pins |
| `bob/tests/test_fr9803_worker_net_ci.py` | FR #9803 CI workflow pins |
| `bob/tests/test_fr9804_irc_seat_join_gate.py` | Source pins for IrcSeat JOIN gate |
| `bob/tests/test_fr9806_grok_spawn_one_console.py` | Phase 3 pins (assert_fresh + one console) |
| `bob/worker/dotnet/OutboxDrain.cs` | FR #9805: atomic drain, refuse agent `!bored` |
| `bob/worker/dotnet/BusyBookkeeping.cs` | Minimal ACK-open busy parity for program `!bored` |
| `bob/worker/dotnet/BoredPoster.cs` | Program posts `!bored` (never the agent) |
| `bob/worker/dotnet/SeatRunPaths.cs` | Run-dir `outbox.txt` path |
| `bob/tests/test_fr9802_startup_progress_spinner.py` | FR #9802 spinner + duration_ms + dotnet test pins |
| `bob/tests/test_fr9805_outbox_bored.py` | FR #9805 pins |
| `bob/tests/test_fr9808_cursor_spawn_fuel.py` | FR #9808 Cursor fuel + spawn pins |
| `bob/tests/test_fr9809_opencode_spawn_fuel.py` | FR #9809 OpenCode fuel + spawn pins |

## FR #9802: StartupProgress spinner

* Named `Start(step)` writes `\rstartup-step {step} ... {frame}` with a rotating frame on stdout until `Stop()`.
* `Stop()` clears the spinner line, then logs `startup-step {step} duration_ms={n}` (new line).
* `BOB_WORKER_STARTUP_PROGRESS=0` disables spinner and logging (opt-out).
* `Stop()` before agent spawn (FR #9806) remains required so the TUI owns the console.

## FR #9803: fuel cache + bounded reads

* Cache file: `%LOCALAPPDATA%\Bobiverse\worker\state\agent-list-fuel.json` (45 s TTL, 64 KiB cap); override with `BOB_AGENT_LIST_FUEL_CACHE`.
* Cold path: three parallel `powershell.exe -File tools\Get-BobAgentFuel.ps1 -Provider {cursor|grok|opencode}` calls, **8 s** each; merge per-provider readings; log `startup-step fuel source=cache|live duration_ms=…` and per-provider durations (no raw helper output).
* Automatic selection: Grok -> Cursor -> OpenCode (`AgentSelector`); seat loop wiring is a later phase.

## CLI

* `bob-worker-net.exe --version` - prints the embedded source commit SHA and exits **0**.
* `bob-worker-net.exe --help` - short usage; exits 0.
* `bob-worker-net.exe --self-test-irc` - hermetic mock contract (FR #9804): JOIN required before `StartAgentGate` opens; Ergo path candidates; never needs live Ergo.
* `bob-worker-net.exe --selftest-spawn` - FR #9806: assert_fresh cases + spinner Stop + inherit-console `cmd /c exit 0` smoke; exits **0** on pass.
* `bob-worker-net.exe --self-test-outbox` - FR #9805: hermetic outbox drain, refuse agent `!bored`, program `!bored` when not busy; exits **0** on pass.
* `bob-worker-net.exe --self-test-fuel` - FR #9803: hermetic cache + parallel fake-runner smoke; exits **0** on pass.
* `bob-worker-net.exe --selftest-cursor` - FR #9808: explicit cursor fuel gate + launcher argv smoke; exits **0** on pass.
* `bob-worker-net.exe --selftest-opencode` - FR #9809: explicit opencode fuel + model pool + launcher argv smoke; exits **0** on pass.
* `bob-worker-net.exe --self-test-agentirc` - FR **#9977**: hermetic AgentIrc.dll composition (join callback, `SendAsync` ACK, argv passthrough, stdin relay, no clipboard); exits **0** on pass.
* `--mode` `agent|plan|monitor|maintenance|jeeves`, `--install-root`, `--machine-id`, `--agent` `grok|cursor|opencode`, `--echo` (FR #9801). Same names the tray passes to `bob-worker.exe`. The published file stays **`bob-worker-net.exe`** until cutover.
* `--list-agents` prints one JSON object and exits **0**. It does not read fuel. Shape: `agents` (rows with `id`, `label`, `available`, `installed`, `fuel_state`, `reason`), `refresh` false, `stub` true.
* `--dry-run` prints one JSON object and exits **0**: `mode`, `agent`, `install_root`, `machine_id`, `echo`, `started` false, `stub` true. It starts nothing.
* Unknown mode, unknown agent, or unknown flag: stderr `bob-worker-net: unknown ...` and exit **64**.
* A known `--mode` without `--dry-run` or `--list-agents` parses, then exits **64** because the seat loop is a later phase.

Crash hook: `AppDomain.UnhandledException` writes a short line to stderr and, when `BOB_WORKER_RUN_DIR` is set, to `bob-worker-net-crash.txt` under that directory.

## IrcSeat JOIN gate (FR #9804)

* Connect order: optional `PASS` (Ergo secret) -> `NICK`/`USER` -> wait `001` -> `JOIN #machine` -> confirm own JOIN.
* `IrcSeat.CanStartAgent` / `StartAgentGate.IsOpen` stay **false** until registered **and** joined; `EnsureOpen` throws if spawn is attempted early.
* `ConnectWithRetries` mirrors Python `connect_with_retries` (backoff then fail-closed).
* Ergo PASS from `BOB_IRC_PASSWORD` or the same on-disk candidates as Python (`install/home|config/ergo.password`, `%USERPROFILE%\.bobiverse\ergo.password`, `.grok/ergo/connect.password`).
* Production transport is `SslStreamIrcTransport` (TLS to `irc.ntsa.uk:6697` by default). Tests inject `FakeIrcTransport`.

## FR #9806: Grok spawn always-new, one console

Parity with Python `bob_worker.assert_fresh` / `default_spawn` (t765u / t771u):

1. **assert_fresh** - `AssertFresh.Assert` refuses resume/continue/attach flags on argv and in launcher script bodies.
2. **New session** - `GrokSpawn.BuildArgv` uses `-s <uuid>` (never `--resume`).
3. **One window** - child process inherits the worker console (`creationFlags = 0`; no `CREATE_NEW_CONSOLE`, no `CREATE_NO_WINDOW`).
4. **Stop spinner before spawn** - `StartupProgress.Stop()` clears the startup line so the agent TUI owns the console.

## FR #9808: Cursor explicit spawn

1. **Resolve** - `CursorPaths.ResolveCursorCmd` checks `%LOCALAPPDATA%\cursor-agent\agent.cmd` then PATH `agent.cmd` / `cursor-agent.cmd`.
2. **Fuel** - explicit `cursor` uses the **si@ntsa.uk** fleet pool snapshot (FR #8649 parity); missing cmd or `remaining=0` when fresh **refuse**; never fall through to Grok/OpenCode.
3. **Launch** - prompt in `prompt.txt`; `launch-cursor.ps1` runs `agent.cmd --trust --force --approve-mcps --workspace <cwd>` (plan mode uses `--plan`).
4. **Spawn** - `CursorSpawn.Start` stops `StartupProgress` then inherits console via PowerShell child (`creationFlags = 0` path).

## FR #9809: OpenCode explicit spawn

1. **Model** - `OpenCodeModelResolve.ResolveStartModel` reads `BOB_OPENCODE_MODEL`; `SeatFuelPool` maps to `opencode_go` / `opencode_free`.
2. **Fuel** - `OpenCodeFuel.ExplicitOpenCodeDecision` refuses missing exe, known-empty pools, Go without `auth.json`; no Grok/Cursor fallthrough.
3. **Spawn** - `OpenCodeSpawn` writes launcher files; `opencode run --dir --model` via `powershell -File` (no resume flags).

## FR #10401: workflow OAuth scope (FR seats vs MRB)

OAuth seat credentials used by worker FR seats often lack the GitHub **`workflow`** scope. A `git push` that changes `.github/workflows/build-bob-worker-net.yml` is rejected remotely even when the branch tip is otherwise valid (live class: FR #9802 / `fr-9802` on marchhare, intake #10401).

Playbook:

1. **FR implement seat** - land product code, pytest pins, and docs under `bob/` / `common/`; **do not** commit workflow YAML on the FR branch when push is blocked.
2. **Same PR body** - note that MRB (or an owner token with `workflow` scope) must add or refresh the workflow step on the PR tip before merge.
3. **MRB merge** - PR #10403 added `dotnet test BobWorkerNet.Tests` to `build-bob-worker-net.yml` on main, closing the gap filed as #10401.

## Local build

```powershell
& bob/scripts/Build-BobWorkerNet.ps1
& bob/worker/dotnet/bin/Release/net8.0/win-x64/publish/bob-worker-net.exe --version
& bob/worker/dotnet/bin/Release/net8.0/win-x64/publish/bob-worker-net.exe --self-test-irc
& bob/worker/dotnet/bin/Release/net8.0/win-x64/publish/bob-worker-net.exe --selftest-spawn
& bob/worker/dotnet/bin/Release/net8.0/win-x64/publish/bob-worker-net.exe --self-test-outbox
& bob/worker/dotnet/bin/Release/net8.0/win-x64/publish/bob-worker-net.exe --self-test-fuel
& bob/worker/dotnet/bin/Release/net8.0/win-x64/publish/bob-worker-net.exe --selftest-cursor
& bob/worker/dotnet/bin/Release/net8.0/win-x64/publish/bob-worker-net.exe --selftest-opencode
```

## Outbox + program !bored (FR #9805)

* Outbox path: `<run_dir>/outbox.txt` under `%LOCALAPPDATA%\Bobiverse\worker\run\...` (see `SeatRunPaths.OutboxFilePath`).
* `OutboxDrain.DrainOnce` atomically moves `outbox.txt` aside, sends `PRIVMSG` lines via `IrcSeat.Say`, refuses agent-written `!bored`, and recreates an empty outbox.
* `BusyBookkeeping` tracks open ACK and minimal refuse tags before IRC send.
* `BoredPoster.TryPostProgramBored` is the only path that posts `!bored` (blocked while ACK is open).

## Out of scope

FR-H #9807 relay inject, seat-loop automatic fuel wiring, MSI, retiring PyInstaller worker. Full harvest hold / done-miss parity is later phase FRs.
