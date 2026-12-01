# Consuming AgentIrc.dll (JeevesAgent, PriorityAgent, bob-worker-net)

Jeeves and Priority agents must reference **AgentIrc.dll** from bobiverse (`bob/dotnet/AgentIrc`). Do not fork IRC wire code into agent repos. Downstream: [jeeves-mcp#2](https://github.com/SimonBarnett/jeeves-mcp/issues/2), [jeeves-mcp#9](https://github.com/SimonBarnett/jeeves-mcp/issues/9).

## Public API (call order)

1. Build `AgentIrcSessionOptions` (nick, optional password, WSS URI default `wss://wsirc.ntsa.uk/`).
2. Create `AgentIrcSession`.
3. Register **join-channel callback** via `JoinChannelProvider` (host returns shop/monitor channels; the DLL never hard-codes `#<machine>`).
4. `await ConnectWithRetriesAsync()` — completes only after JOIN for every channel from the callback.
5. Optional: `SetListenFile` / `AgentIrcCliHost` (listen → CLI stdin) and `AgentIrcCliBusyTracker` (`NotBusy` edge + 60s heartbeat while idle) per FR #9975 / #9976.
6. `EnsureReadyForCliStart()` or check `CanStartCli` before spawning the CLI.
7. **`await SendAsync(target, text)`** for programmatic PRIVMSG (shop wire, notices).
8. Pump inbound WSS frames through `TryHandleInboundFrame` for listen relay.
9. `await DisposeAsync()` when the seat ends.

## Join callback example

```csharp
await using var session = new AgentIrcSession(new AgentIrcSessionOptions { Nick = "Jeeves-ionos" });
session.JoinChannelProvider = () => new[] { "#ionos", "#shop" };
await session.ConnectWithRetriesAsync(cancellationToken);
session.EnsureReadyForCliStart();
await session.SendAsync("#ionos", "hello");
```

External fixture (FR #9978): `bob/dotnet/AgentIrc/AgentIrc.ConsumerFixture/ConsumerContractHost.cs` shows the same pattern with only public types.

## Send example

```csharp
await session.SendAsync("#marchhare", "ACK FR SimonBarnett/bobiverse#42");
session.AppendOutbox(@"C:\ai\bob\worker\outbox.txt", "ACK FR SimonBarnett/bobiverse#42");
```

`SendAsync` throws `AgentIrcNotJoinedException` when `IsJoined` is false. Passwords never appear in exceptions or logs (`AgentIrcWire.RedactForLog`).

## NotBusy vs idle at CLI start

`AgentIrcCliBusyTracker.NotBusy` fires on each busy→idle edge and once per 60 seconds while still idle. It does **not** fire merely because the CLI started idle; wait for the first busy→idle edge (see FR #9976).

## Reference the DLL

### ProjectReference (development)

```xml
<ProjectReference Include="path\to\bobiverse\bob\dotnet\AgentIrc\AgentIrc.csproj" />
```

### Vendored binary (ship)

Copy `AgentIrc.dll` from a **pinned** bobiverse commit (not `latest` from Pack). Record in your third_party manifest:

| Field | Example |
| --- | --- |
| Source repo | `SimonBarnett/bobiverse` |
| Source commit | `abc123…` (full SHA) |
| Path | `bob/dotnet/AgentIrc/bin/Release/net8.0/AgentIrc.dll` |
| SHA-256 | hash of the copied file |
| License | same as bobiverse |

Follow the ergo vendor pattern in `common/third_party/ergo/README.txt`. `Pack-BobiverseRelease.ps1` resolves moving `latest`; consumer repos must pin an immutable commit.

## CI contract

Consumer hosts should run the same gate as bobiverse:

```bash
dotnet build bob/dotnet/AgentIrc/AgentIrc.ConsumerFixture/AgentIrc.ConsumerFixture.csproj -c Release
dotnet test bob/dotnet/AgentIrc/AgentIrc.Tests/AgentIrc.Tests.csproj -c Release --filter "Category=ConsumerContract"
```

Workflow job: **`build-agentirc`** (ubuntu + windows matrix).

## Related docs

- Library README: `bob/dotnet/AgentIrc/README.md`
- Vision / epic: `bob/docs/feature-request-agentirc-2026-11-25.md`, digest #9972