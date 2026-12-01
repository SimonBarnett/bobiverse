using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet;

/// <summary>FR #11055: ordered wss/tls candidates (parity with Python <c>resolve_irc_transports</c>).</summary>
public static class TransportPlan
{
    private static readonly HashSet<string> Allowed = new(StringComparer.OrdinalIgnoreCase) { "wss", "tls" };

    public static IReadOnlyList<IrcTransportTarget> Resolve(AircServiceOptions options)
    {
        var tokens = ParseTokens(options.TransportOrder);
        var candidates = new List<IrcTransportTarget>();
        foreach (var tok in tokens)
        {
            if (string.Equals(tok, "tls", StringComparison.OrdinalIgnoreCase))
            {
                foreach (var port in options.PortCandidates)
                {
                    candidates.Add(new IrcTransportTarget(IrcTransportKind.Tls, options.Host, port));
                }
            }
            else if (string.Equals(tok, "wss", StringComparison.OrdinalIgnoreCase))
            {
                var url = (options.WssUrl ?? "").Trim();
                if (string.IsNullOrEmpty(url))
                {
                    continue;
                }

                candidates.Add(new IrcTransportTarget(IrcTransportKind.Wss, url, 443));
            }
        }

        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var uniq = new List<IrcTransportTarget>();
        foreach (var c in candidates)
        {
            var key = c.Kind + ":" + c.HostOrUrl + ":" + c.Port;
            if (seen.Add(key))
            {
                uniq.Add(c);
            }
        }

        return uniq;
    }

    internal static IReadOnlyList<string> ParseTokens(string? raw)
    {
        var text = (raw ?? DefaultTransportOrder).Trim();
        if (string.IsNullOrEmpty(text))
        {
            return Array.Empty<string>();
        }

        var list = new List<string>();
        foreach (var part in text.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            var t = part.ToLowerInvariant();
            if (Allowed.Contains(t))
            {
                list.Add(t);
            }
        }

        return list;
    }

    public const string DefaultTransportOrder = "wss,tls";
    public const string DefaultWssUrl = "wss://wsirc.ntsa.uk";
}