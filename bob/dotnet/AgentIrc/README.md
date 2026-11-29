# AgentIrc.dll (FR #9973 scaffold, FR #9974 session)

.NET 8 **class library** at `bob/dotnet/AgentIrc`. Shared IRC host for bob-worker and Jeeves/Priority agents (digest **#9972**). **FR #9974** adds WSS session APIs (primary transport `wss://wsirc.ntsa.uk/` on 443); listen/NotBusy land in later FRs.

## Identity

| Field | Value |
| --- | --- |
| Assembly name | `AgentIrc` → output **`AgentIrc.dll`** |
| Root namespace | `Bobiverse.AgentIrc` |
| NuGet package id (metadata) | `Bobiverse.AgentIrc` (not published yet) |
| Target framework | `net8.0` |

Airc Framework 4 / no-SDK floor does **not** apply.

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

## FR #9974 session API (summary)

- `AgentIrcSession.ConnectWithRetries` — WSS connect + NICK/USER + JOIN via **host** `AgentIrcChannelJoinCallback` (no hard-coded shop channels).
- `Send(target, text)` — programmatic PRIVMSG; `AgentIrcOutbox.AppendLine` for file append.
- `CanStartCli` / `ValidateCliStart()` — fail closed until JOIN completes.
- Default URI: `AgentIrcDefaults.DefaultWebSocketUri` → `wss://wsirc.ntsa.uk/` (443). PASS/NickServ never logged.

## CI

`.github/workflows/build-agentirc.yml` runs on changes under `bob/dotnet/AgentIrc/**` (path-filtered). Pins: `test_fr9973_*`, `test_fr9974_*`.

## Vision

`bob/docs/feature-request-agentirc-2026-11-25.md`, digest **#9972**.