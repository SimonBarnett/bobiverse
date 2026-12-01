namespace Bobiverse.AircServiceNet;

public enum ChanServProbeResult
{
    Unknown,
    Registered,
    Missing,
}

public static class ShopSelector
{
    public const double ChanServProbeSeconds = 8.0;

    public static ChanServProbeResult ParseChanServInfo(string? text, string channel)
    {
        var body = (text ?? "").Trim();
        if (string.IsNullOrEmpty(body))
        {
            return ChanServProbeResult.Unknown;
        }

        var t = body.ToLowerInvariant();
        var ch = (channel ?? "").ToLowerInvariant().TrimStart('#');
        if (t.Contains("is not registered")
            || t.Contains("isn't registered")
            || t.Contains("isnt registered")
            || t.Contains("not registered"))
        {
            return ChanServProbeResult.Missing;
        }

        if (t.Contains("no such channel") && !string.IsNullOrEmpty(ch) && t.Replace("#", "").Contains(ch))
        {
            return ChanServProbeResult.Missing;
        }

        if (t.Contains("registered:") || t.Contains("registered on") || t.Contains("registered at"))
        {
            return ChanServProbeResult.Registered;
        }

        if (t.Contains("is registered"))
        {
            return ChanServProbeResult.Registered;
        }

        if (t.Contains("information on") && !string.IsNullOrEmpty(ch) && t.Replace("#", "").Contains(ch))
        {
            return ChanServProbeResult.Registered;
        }

        if (t.Contains("founder:") && !string.IsNullOrEmpty(ch) && t.Replace("#", "").Contains(ch))
        {
            return ChanServProbeResult.Registered;
        }

        return ChanServProbeResult.Unknown;
    }

    public static string ControlChannelReason(string mode) =>
        string.Equals(mode, "registered", StringComparison.OrdinalIgnoreCase)
            ? "registered-machine"
            : "wonderland-fallback";
}