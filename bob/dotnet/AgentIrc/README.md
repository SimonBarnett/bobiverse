# AgentIrc.dll (FR #9973 scaffold)

.NET 8 **class library** at `bob/dotnet/AgentIrc`. Shared IRC host for bob-worker and Jeeves/Priority agents (digest **#9972**). **FR #9974** adds `AgentIrcSession` (WSS `wss://wsirc.ntsa.uk/`, host join callback, `Send`, outbox append, CLI start gate). **FR #9976** adds `AgentIrcCliBusyTracker` (marker busy/idle, NotBusy edge + 1/min). listen.txt lands in **#9975+**.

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
| `AgentIrcSession.ConnectWithRetriesAsync` | WSS connect + register + JOIN channels from `JoinChannelProvider` |
| `JoinChannelProvider` | Host callback; DLL never hard-codes shop channels |
| `Send(target, text)` | `PRIVMSG` on the live session |
| `AppendOutbox(path, line)` | Append one wire line (UTF-8, no BOM) |
| `EnsureReadyForCliStart` / `CanStartCli` | Fail closed before CLI spawn |

Default URI: `wss://wsirc.ntsa.uk/` (port **443**). Tests use `FakeIrcWebSocket` (IRC lines in WebSocket text frames).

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
| bob-worker-net | `ProjectReference` or copied `AgentIrc.dll` beside publish output | #9977 / epic #9793 |
| JeevesAgent / PriorityAgent | same bobiverse vendor path in agent repos | #9978 / jeeves-mcp#2 |

Until **#9977** / **#9978**, consumers do not wire the DLL in product hosts. Scaffold proves the library builds on **Windows and Linux** CI agents.

## CI

`.github/workflows/build-agentirc.yml` runs on changes under `bob/dotnet/AgentIrc/**` (path-filtered). Pins: `bob/tests/test_fr9973_agentirc_scaffold_ci.py`, `bob/tests/test_fr9974_agentirc_session_ci.py`.

## Vision

`bob/docs/feature-request-agentirc-2026-11-25.md`, digest **#9972**.