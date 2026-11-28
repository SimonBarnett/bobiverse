// FR #9808: explicit --agent cursor uses si@ntsa.uk fleet pool; no Grok/OpenCode fallthrough.
namespace Bobiverse.WorkerNet;

internal sealed record AgentDecision(string Kind, string Reason, string? Account = null);

/// <summary>Fleet/private cursor meter row (test-injectable; full digest wiring is FR-D).</summary>
internal sealed class FleetCursorPoolSnapshot
{
    internal int? Remaining { get; init; }
    internal bool Fresh { get; init; }

    internal bool Usable => Fresh && Remaining is not null;
}

internal static class CursorFuel
{
    internal const string SiNtsaAccount = "si@ntsa.uk";

    /// <summary>Parity with Python explicit_cursor_si_decision (FR #8649 / #8719).</summary>
    internal static AgentDecision ExplicitCursorDecision(
        string? cursorCmd,
        FleetCursorPoolSnapshot? fleetPool = null)
    {
        if (string.IsNullOrWhiteSpace(cursorCmd))
        {
            return new AgentDecision("refuse", "explicit cursor: agent.cmd missing");
        }

        if (fleetPool is { Usable: true } && fleetPool.Remaining <= 0)
        {
            return new AgentDecision(
                "refuse",
                $"explicit cursor: MarchHare tokens exhausted ({SiNtsaAccount} remaining=0)",
                SiNtsaAccount);
        }

        var rem = fleetPool is { Usable: true } ? fleetPool.Remaining!.Value.ToString() : "unknown";
        return new AgentDecision(
            "cursor",
            $"explicit cursor (account={SiNtsaAccount} remaining={rem})",
            SiNtsaAccount);
    }

    /// <summary>Explicit cursor must never fall through to another agent kind.</summary>
    internal static AgentDecision ResolveExplicitAgent(string agentId, string? cursorCmd, FleetCursorPoolSnapshot? pool)
    {
        var id = (agentId ?? string.Empty).Trim().ToLowerInvariant();
        if (id == "cursor")
        {
            return ExplicitCursorDecision(cursorCmd, pool);
        }

        if (id is "grok" or "opencode" or "automatic")
        {
            return new AgentDecision("refuse", $"explicit agent {agentId} is not implemented in bob-worker-net yet");
        }

        return new AgentDecision("refuse", $"explicit agent {agentId} is not supported");
    }
}