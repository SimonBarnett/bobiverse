namespace Bobiverse.AircServiceNet;

public sealed class AircServiceOptions
{
    public string Host { get; init; } = "irc.ntsa.uk";
    public int PreferredPort { get; init; } = 993;
    public IReadOnlyList<int> PortCandidates { get; init; } = [993, 6697];
    public string Machine { get; init; } = "unknown";
    public string Nick { get; init; } = "auto";
    public string ResolvedNick { get; init; } = "unknown_console";
    public string ShopMode { get; init; } = "auto";
    public string Home { get; init; } = "";
    public string? PasswordFile { get; init; }
    public string? LogFile { get; init; }
    public bool SasLEnabled { get; init; } = true;
    public TimeSpan CapSaslDeadline { get; init; } = TimeSpan.FromSeconds(15);
    public TimeSpan ConnectTimeout { get; init; } = TimeSpan.FromSeconds(30);
    public TimeSpan TlsHandshakeTimeout { get; init; } = TimeSpan.FromSeconds(30);
    public string TransportOrder { get; init; } = TransportPlan.DefaultTransportOrder;
    public string? WssUrl { get; init; } = TransportPlan.DefaultWssUrl;
    public bool TlsInsecure { get; init; }

    public static AircServiceOptions Resolve(string[]? args)
    {
        var map = ParseArgs(args);
        var host = FirstNonEmpty(map, "host", "AIRC_IRC_HOST") ?? "irc.ntsa.uk";
        var portStr = FirstNonEmpty(map, "port", "AIRC_IRC_PORT");
        var preferred = 993;
        if (int.TryParse(portStr, out var p) && p > 0)
        {
            preferred = p;
        }

        var ports = new List<int> { preferred, 993, 6697 };
        var seen = new HashSet<int>();
        var candidates = new List<int>();
        foreach (var n in ports)
        {
            if (seen.Add(n))
            {
                candidates.Add(n);
            }
        }

        var machine = MachineIdentity.ResolveMachineId(FirstNonEmpty(map, "machine"));
        var nickRaw = FirstNonEmpty(map, "nick") ?? "auto";
        var resolvedNick = MachineIdentity.ResolveNick(machine, nickRaw);
        var shopMode = MachineIdentity.NormalizeShopMode(
            FirstNonEmpty(map, "shop-mode", "AIRC_CONSOLE_SHOP_MODE") ?? "auto");
        var home = FirstNonEmpty(map, "home", "AIRC_CONSOLE_HOME")
            ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".airc-console");
        var passwordFile = FirstNonEmpty(map, "password-file");
        var logFile = FirstNonEmpty(map, "log-file");
        // FR #11631: legacy ImagePath with only --service still opens the fleet console log.
        if (string.IsNullOrWhiteSpace(logFile) && map.ContainsKey("service"))
        {
            logFile = ResolveDefaultFleetConsoleLog();
        }

        var sasl = !map.ContainsKey("no-sasl");
        if (map.TryGetValue("sasl", out var saslVal)
            && (saslVal is null || string.Equals(saslVal, "false", StringComparison.OrdinalIgnoreCase)))
        {
            sasl = false;
        }

        var transport = FirstNonEmpty(map, "transport", "AIRC_IRC_TRANSPORT")
            ?? TransportPlan.DefaultTransportOrder;
        var wsUrl = FirstNonEmpty(map, "ws-url", "AIRC_IRC_WS_URL")
            ?? TransportPlan.DefaultWssUrl;
        var tlsInsecure = map.ContainsKey("tls-insecure")
            || string.Equals(
                Environment.GetEnvironmentVariable("AIRC_TLS_INSECURE"),
                "1",
                StringComparison.Ordinal);

        return new AircServiceOptions
        {
            Host = host.Trim(),
            PreferredPort = preferred,
            PortCandidates = candidates,
            Machine = machine,
            Nick = nickRaw,
            ResolvedNick = resolvedNick,
            ShopMode = shopMode,
            Home = Path.GetFullPath(home),
            PasswordFile = passwordFile,
            LogFile = logFile,
            SasLEnabled = sasl,
            TransportOrder = transport.Trim(),
            WssUrl = wsUrl.Trim(),
            TlsInsecure = tlsInsecure,
        };
    }

    private static Dictionary<string, string?> ParseArgs(string[]? args)
    {
        var map = new Dictionary<string, string?>(StringComparer.OrdinalIgnoreCase);
        if (args is null)
        {
            return map;
        }

        for (var i = 0; i < args.Length; i++)
        {
            var t = args[i];
            if (!t.StartsWith('-'))
            {
                continue;
            }

            var key = t.TrimStart('-').ToLowerInvariant();
            if (key is "no-sasl" or "sasl" or "help" or "version" or "selftest" or "service")
            {
                map[key] = "true";
                continue;
            }

            if (i + 1 < args.Length && !args[i + 1].StartsWith('-'))
            {
                map[key] = args[++i];
            }
            else
            {
                map[key] = "true";
            }
        }

        return map;
    }

    private static string? ResolveDefaultFleetConsoleLog()
    {
        try
        {
            var exeDir = Path.GetDirectoryName(Environment.ProcessPath);
            if (string.IsNullOrEmpty(exeDir))
            {
                return null;
            }

            var installRoot = Path.GetFullPath(Path.Combine(exeDir, "..", ".."));
            return Path.Combine(installRoot, "logs", "airc-console.log");
        }
        catch
        {
            return null;
        }
    }

    private static string? FirstNonEmpty(Dictionary<string, string?> map, params string[] keys)
    {
        foreach (var k in keys)
        {
            if (map.TryGetValue(k, out var v) && !string.IsNullOrWhiteSpace(v))
            {
                return v!.Trim();
            }

            var env = Environment.GetEnvironmentVariable(k.Replace('-', '_').ToUpperInvariant());
            if (!string.IsNullOrWhiteSpace(env))
            {
                return env.Trim();
            }

            if (k == "machine")
            {
                continue;
            }

            if (string.Equals(k, "AIRC_CONSOLE_MACHINE", StringComparison.OrdinalIgnoreCase))
            {
                var a = Environment.GetEnvironmentVariable("AIRC_CONSOLE_MACHINE");
                if (!string.IsNullOrWhiteSpace(a))
                {
                    return a.Trim();
                }
            }

            if (string.Equals(k, "AIRC_CONSOLE_SHOP_MODE", StringComparison.OrdinalIgnoreCase))
            {
                var a = Environment.GetEnvironmentVariable("AIRC_CONSOLE_SHOP_MODE");
                if (!string.IsNullOrWhiteSpace(a))
                {
                    return a.Trim();
                }
            }

            if (string.Equals(k, "AIRC_CONSOLE_HOME", StringComparison.OrdinalIgnoreCase))
            {
                var a = Environment.GetEnvironmentVariable("AIRC_CONSOLE_HOME");
                if (!string.IsNullOrWhiteSpace(a))
                {
                    return a.Trim();
                }
            }

            if (string.Equals(k, "AIRC_IRC_HOST", StringComparison.OrdinalIgnoreCase))
            {
                var a = Environment.GetEnvironmentVariable("AIRC_IRC_HOST");
                if (!string.IsNullOrWhiteSpace(a))
                {
                    return a.Trim();
                }
            }

            if (string.Equals(k, "AIRC_IRC_PORT", StringComparison.OrdinalIgnoreCase))
            {
                var a = Environment.GetEnvironmentVariable("AIRC_IRC_PORT");
                if (!string.IsNullOrWhiteSpace(a))
                {
                    return a.Trim();
                }
            }
        }

        return null;
    }
}