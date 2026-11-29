namespace Bobiverse.WorkerNet;

internal readonly struct AutomaticAgentDecision
{
    internal AutomaticAgentDecision(string kind, string reason)
    {
        Kind = kind;
        Reason = reason;
    }

    internal string Kind { get; }
    internal string Reason { get; }
}

internal static class AgentSelector
{
    /// <summary>grok -&gt; cursor -&gt; opencode -&gt; dialog (FR #3997 parity).</summary>
    internal static AutomaticAgentDecision SelectAutomatic(
        FuelReading fuel,
        bool grokInstalled,
        bool cursorInstalled,
        bool opencodeInstalled,
        bool xaiSigninOk = true)
    {
        if (grokInstalled && FuelRules.GrokHasTokens(fuel) && xaiSigninOk)
        {
            return new AutomaticAgentDecision(
                "grok",
                "grok (weekly pct=" + (fuel.GrokPct?.ToString() ?? "null") + " state=" + fuel.GrokState + ")");
        }

        var whyGrok = "grok: " + (grokInstalled
            ? "exhausted (pct=" + (fuel.GrokPct?.ToString() ?? "null") + " state=" + fuel.GrokState + ")"
            : "agent.exe missing");

        if (cursorInstalled && FuelRules.CursorHasTokens(fuel))
        {
            return new AutomaticAgentDecision(
                "cursor",
                whyGrok + "; cursor tokens remain (high=" + fuel.CursorHigh + " low=" + fuel.CursorLow + ")");
        }

        var whyCur = "cursor: " + (cursorInstalled
            ? "no tokens (high=" + fuel.CursorHigh + " low=" + fuel.CursorLow + ")"
            : "agent.cmd missing");

        if (opencodeInstalled && FuelRules.OpencodeHasTokens(fuel))
        {
            return new AutomaticAgentDecision(
                "opencode",
                whyGrok + "; " + whyCur + "; opencode tokens remain (free=" + fuel.OpencodeFree + " go=" + fuel.OpencodeGo + ")");
        }

        var whyOp = "opencode: " + (opencodeInstalled
            ? "no tokens (free=" + fuel.OpencodeFree + " go=" + fuel.OpencodeGo + ")"
            : "opencode.exe missing");

        if (!grokInstalled)
        {
            return new AutomaticAgentDecision("none", whyGrok + "; " + whyCur + "; " + whyOp);
        }

        return new AutomaticAgentDecision(
            "dialog",
            whyGrok + "; " + whyCur + "; " + whyOp + " -> ask for a session key");
    }
}