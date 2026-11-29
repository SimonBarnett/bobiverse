// FR #9809: explicit opencode fuel gate; never fall through to grok/cursor.
namespace Bobiverse.WorkerNet;

internal sealed class OpenCodeFuelSnapshot
{
    internal int? FreePercent { get; init; }
    internal int? GoPercent { get; init; }
    internal bool FreeKnown => FreePercent is not null;
    internal bool GoKnown => GoPercent is not null;

    internal bool PoolKnown(string pool) =>
        pool switch
        {
            "opencode_free" => FreeKnown,
            "opencode_go" => GoKnown,
            _ => FreeKnown || GoKnown,
        };

    internal bool PoolHasTokens(string pool)
    {
        return pool switch
        {
            "opencode_go" => GoPercent is > 0,
            "opencode_free" => FreePercent is > 0,
            _ => (FreePercent is > 0) || (GoPercent is > 0),
        };
    }
}

internal static class OpenCodeFuel
{
    internal static AgentDecision ExplicitOpenCodeDecision(
        string? opencodeCmd,
        OpenCodeFuelSnapshot fuel,
        string startModel,
        bool authPresent)
    {
        if (string.IsNullOrWhiteSpace(opencodeCmd))
        {
            return new AgentDecision("refuse", "explicit opencode: opencode.exe missing");
        }

        var pool = OpenCodeModelResolve.SeatFuelPool(startModel);
        if (!fuel.PoolKnown(pool))
        {
            return new AgentDecision(
                "opencode",
                $"explicit opencode: fuel unknown, starting (model={(string.IsNullOrEmpty(startModel) ? "-" : startModel)} pool={pool})");
        }

        if (!fuel.PoolHasTokens(pool))
        {
            if (pool == "opencode_free" && fuel.FreePercent == 0
                && (fuel.GoPercent is > 0 || fuel.GoPercent is null))
            {
                return new AgentDecision(
                    "opencode",
                    $"explicit opencode: free exhausted, trying paid (model={(string.IsNullOrEmpty(startModel) ? "-" : startModel)} free={fuel.FreePercent} go={fuel.GoPercent})");
            }

            return new AgentDecision(
                "refuse",
                $"explicit opencode: no usable fuel (model={(string.IsNullOrEmpty(startModel) ? "-" : startModel)} pool={pool} free={fuel.FreePercent} go={fuel.GoPercent})");
        }

        var goPool = pool == "opencode_go";
        if (goPool && !authPresent)
        {
            return new AgentDecision("refuse", "explicit opencode: auth.json absent (body not read)");
        }

        if (string.IsNullOrEmpty(startModel) && fuel.FreePercent is not > 0 && !authPresent
            && fuel.GoPercent is > 0)
        {
            return new AgentDecision("refuse", "explicit opencode: auth.json absent (body not read)");
        }

        return new AgentDecision(
            "opencode",
            $"explicit opencode (model={(string.IsNullOrEmpty(startModel) ? "-" : startModel)} pool={pool} free={fuel.FreePercent} go={fuel.GoPercent})");
    }

    internal static AgentDecision ResolveExplicitAgent(
        string agentId,
        string? opencodeCmd,
        OpenCodeFuelSnapshot fuel,
        string startModel,
        bool authPresent)
    {
        var id = (agentId ?? string.Empty).Trim().ToLowerInvariant();
        if (id == "opencode")
        {
            return ExplicitOpenCodeDecision(opencodeCmd, fuel, startModel, authPresent);
        }

        if (id is "grok" or "cursor")
        {
            return new AgentDecision("refuse", $"explicit agent {agentId} is not implemented in bob-worker-net yet");
        }

        return new AgentDecision("refuse", $"explicit agent {agentId} is not supported");
    }
}