namespace Bobiverse.WorkerNet;

/// <summary>Knownness and Automatic eligibility (parity with bob_worker.py).</summary>
internal static class FuelRules
{
    internal static bool FuelReadingKnown(FuelReading f, string kind)
    {
        var k = (kind ?? "").Trim().ToLowerInvariant();
        if (k == "grok")
        {
            if (f.GrokPct is not null)
            {
                return true;
            }

            var st = (f.GrokState ?? "unknown").Trim().ToLowerInvariant();
            return st != "unknown";
        }

        if (k == "cursor")
        {
            if (f.CursorHigh is not null || f.CursorLow is not null)
            {
                return true;
            }

            if (f.OnDemandUsedCents is not null || f.OnDemandLimitCents is not null || f.OnDemandRemainingPct is not null)
            {
                return true;
            }

            var st = (f.OverspendState ?? "unknown").Trim().ToLowerInvariant();
            return st is not ("" or "unknown");
        }

        if (k == "opencode")
        {
            return f.OpencodeFree is not null || f.OpencodeGo is not null;
        }

        return false;
    }

    internal static bool AnyKnown(FuelReading f) =>
        FuelReadingKnown(f, "grok") || FuelReadingKnown(f, "cursor") || FuelReadingKnown(f, "opencode");

    internal static bool CursorOnDemandAtLimit(FuelReading f)
    {
        var st = (f.OverspendState ?? "").Trim().ToLowerInvariant();
        if (st == "at-limit")
        {
            return true;
        }

        if (f.OnDemandUsedCents is not null && f.OnDemandLimitCents is not null &&
            f.OnDemandLimitCents > 0 && f.OnDemandUsedCents >= f.OnDemandLimitCents)
        {
            return true;
        }

        return false;
    }

    internal static bool CursorHasTokens(FuelReading f)
    {
        if (CursorOnDemandAtLimit(f))
        {
            return false;
        }

        return (f.CursorHigh is > 0) || (f.CursorLow is > 0);
    }

    internal static bool GrokHasTokens(FuelReading f)
    {
        if (f.GrokPct is not null)
        {
            return f.GrokPct > 0;
        }

        var st = (f.GrokState ?? "unknown").Trim().ToLowerInvariant();
        return st is not ("exhausted" or "empty" or "none" or "unavailable");
    }

    internal static bool OpencodeHasTokens(FuelReading f) =>
        (f.OpencodeFree is > 0) || (f.OpencodeGo is > 0);
}