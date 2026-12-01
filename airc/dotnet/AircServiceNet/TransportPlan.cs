using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet;

/// <summary>FR #11445: Airc dials IRC only via WebSocket on 443 (single WSS candidate).</summary>
public static class TransportPlan
{
    private static readonly HashSet<string> Allowed = new(StringComparer.OrdinalIgnoreCase) { "wss" };

    public static IReadOnlyList<IrcTransportTarget> Resolve(AircServiceOptions options)
    {
        var tokens = ParseTokens(options.TransportOrder);
        var candidates = new List<IrcTransportTarget>();
        foreach (var tok in tokens)
        {
            if (!string.Equals(tok, "wss", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            var url = (options.WssUrl ?? "").Trim();
            if (string.IsNullOrEmpty(url))
            {
                continue;
            }

            candidates.Add(new IrcTransportTarget(IrcTransportKind.Wss, url, 443));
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

    /// <summary>Return a configuration error string, or null when valid.</summary>
    public static string? ValidateConfiguration(AircServiceOptions options)
    {
        var raw = (options.TransportOrder ?? "").Trim();
        if (string.IsNullOrEmpty(raw))
        {
            return "AIRC_IRC_TRANSPORT is empty (expected wss)";
        }

        var tokens = ParseTokens(raw);
        if (tokens.Count == 0)
        {
            return "AIRC_IRC_TRANSPORT has no valid token (expected wss)";
        }

        foreach (var part in raw.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            var t = part.ToLowerInvariant();
            if (!Allowed.Contains(t))
            {
                return $"invalid AIRC_IRC_TRANSPORT token '{part}' (expected wss only; raw TLS removed FR #11445)";
            }
        }

        if (!tokens.Any(t => string.Equals(t, "wss", StringComparison.OrdinalIgnoreCase)))
        {
            return "AIRC_IRC_TRANSPORT must include wss";
        }

        var url = (options.WssUrl ?? "").Trim();
        if (string.IsNullOrEmpty(url))
        {
            return "AIRC_IRC_WS_URL is empty (WSS required)";
        }

        return ValidateWssUrl(url);
    }

    internal static string? ValidateWssUrl(string url)
    {
        if (!Uri.TryCreate(url.Trim(), UriKind.Absolute, out var uri))
        {
            return "invalid AIRC_IRC_WS_URL";
        }

        var scheme = uri.Scheme.ToLowerInvariant();
        if (scheme is not ("wss" or "ws"))
        {
            return "invalid AIRC_IRC_WS_URL: scheme must be wss or ws";
        }

        if (!string.IsNullOrEmpty(uri.UserInfo))
        {
            return "invalid AIRC_IRC_WS_URL: userinfo is not allowed";
        }

        var host = (uri.Host ?? "").Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(host))
        {
            return "invalid AIRC_IRC_WS_URL: missing host";
        }

        var port = uri.IsDefaultPort ? (scheme == "wss" ? 443 : 80) : uri.Port;
        var loopback = host is "127.0.0.1" or "::1" or "localhost";
        if (scheme == "ws" && !loopback)
        {
            return "invalid AIRC_IRC_WS_URL: ws:// is only allowed on loopback";
        }

        if (scheme == "wss" && !loopback && port != 443)
        {
            return "invalid AIRC_IRC_WS_URL: production WSS must use port 443";
        }

        return null;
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

    public const string DefaultTransportOrder = "wss";
    public const string DefaultWssUrl = "wss://wsirc.ntsa.uk";
}