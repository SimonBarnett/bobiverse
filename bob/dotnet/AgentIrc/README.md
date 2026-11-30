# AgentIrc.dll (FR #9973 scaffold)

.NET 8 **class library** at `bob/dotnet/AgentIrc`. Shared IRC host for bob-worker and Jeeves/Priority agents (digest **#9972**). **FR #9974** adds `AgentIrcSession` (WSS `wss://wsirc.ntsa.uk/`, host join callback, `SendAsync`, outbox append, CLI start gate). **FR #9975** adds `listen.txt` regex match with `{nick}` substitution and line-oriented CLI stdin forwarding (no clipboard / SendKeys). **FR #9976** adds `AgentIrcCliBusyTracker` (marker busy/idle, NotBusy edge + 1/min).

## Identity

| Field | Value |
| --- | --- |
| Assembly name | `AgentIrc` → output **`AgentIrc.dll`** |
| Root namespace | `Bobiverse.AgentIrc` |
| NuGet package id (metadata) | `Bobiverse.AgentIrc` (not published yet) |
| Target framework | `net8.0` |

Airc Framework 4 / no-SDK floor does **not** apply.

## FR #9974 session API (summary)

| API | Role |
| --- | --- |
| `AgentIrcSession.ConnectWithRetriesAsync` | WSS connect + JOIN channels from `JoinChannelProvider` |
| `JoinChannelProvider` | Host callback; DLL never hard-codes shop channels |
| `SendAsync(target, text)` | `PRIVMSG` on the live session |
| `AppendOutbox(path, line)` | Append one wire line (UTF-8, no BOM) |
| `EnsureReadyForCliStart` / `CanStartCli` | Fail closed before CLI spawn |

Default URI: `wss://wsirc.ntsa.uk/` (port **443**). Tests use `FakeIrcWebSocket` (IRC lines in WebSocket text frames).

## FR #9975 listen.txt → CLI stdin

| Piece | Role |
| --- | --- |
| `ListenRuleLoader` | UTF-8 `listen.txt` (default in host base dir); `#` comments; 1-based line numbers |
| `{nick}` token | Replaced with `Regex.Escape(liveNick)` before compile |
| `ListenMatcher` | `RegexOptions.CultureInvariant`; 2s match timeout; invalid lines skipped with diagnostics |
| `ListenStdinRelay` | PRIVMSG/NOTICE **trailing payload** only; drops own-nick echoes and CTCP (`\x01…`) |
| `CliStdinSink` | Sanitized single lines to redirected child stdin (UTF-8 no BOM) |
| `AgentIrcCliHost` | `UseShellExecute=false`, `RedirectStandardInput=true`; JOIN gate via `AgentIrcSession` |

Hosts pump inbound WS frames through `AgentIrcSession.TryHandleInboundFrame` and forward matches via `ListenStdinRelay` after the CLI child is started. This amends the stdin inject story from bobiverse **#9807** (no clipboard).

## FR #9976 NotBusy (summary)

| API | Role |
| --- | --- |
| `AgentIrcBusyMarkers` | Configurable busy / not-busy substrings on CLI stdout/stderr |
| `AgentIrcCliBusyTracker.ProcessStreamLine` | Marker-driven state; raises `NotBusy` on busy→not-busy edge |
| `NotBusy` event | Immediate edge fire; then once per 60s while still not busy; timer cancels on busy |

Primary busy detection is **marker-driven state change**; the 60s cadence repeats `NotBusy` only while idle.

## Build (local)

```powershell
dotnet build bob/dotnet/AgentIrc/AgentIrc.csproj -c Release
dotnet test bob/dotnet/AgentIrc/AgentIrc.Tests/AgentIrc.Tests.csproj -c Release
```

Release build writes `bob/dotnet/AgentIrc/bin/Release/net8.0/AgentIrc.dll`.

## Vendor / consumer layout (planned)

| Consumer | How it references AgentIrc | Owner FR |
| --- | --- | --- |
| bob-worker-net | `ProjectReference` → `bob/dotnet/AgentIrc/AgentIrc.csproj` (FR **#9977** wired) | #9977 / epic #9793 |
| JeevesAgent / PriorityAgent | same bobiverse vendor path in agent repos | #9978 / jeeves-mcp#2 |

Consumer guide: `bob/docs/agentirc-consumer.md`. Fixture: `AgentIrc.ConsumerFixture/`.

**#9977** wires **bob-worker-net** (`WorkerAgentIrcComposition`, `--self-test-agentirc`). **#9978** (Jeeves/Priority) remains open. Agents should follow the consumer doc for join callback + `SendAsync` where they are not yet on the worker composition path. Scaffold proves the library builds on **Windows and Linux** CI agents.

## CI

`.github/workflows/build-agentirc.yml` runs on changes under `bob/dotnet/AgentIrc/**` (path-filtered). Pins: `bob/tests/test_fr9973_agentirc_scaffold_ci.py` … `test_fr9978_agentirc_consumer_ci.py`. CI filters: `Category=Listen|Category=Stdin|Category=ConsumerContract`.

## Vision

`bob/docs/feature-request-agentirc-2026-11-25.md`, digest **#9972**.