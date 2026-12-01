using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet;

public static class MachineIdentity
{
    public const int IrcNickMax = 30;
    private static readonly Regex ChannelSafe = new(@"[^A-Za-z0-9_-]+", RegexOptions.Compiled);

    public static string SanitizeId(string? raw)
    {
        var cleaned = ChannelSafe.Replace((raw ?? "").Trim(), "-").Trim('-', '_');
        return (string.IsNullOrEmpty(cleaned) ? "unknown" : cleaned).ToLowerInvariant();
    }

    public static string ResolveMachineId(string? cliMachine)
    {
        if (!string.IsNullOrWhiteSpace(cliMachine))
        {
            return SanitizeId(cliMachine);
        }

        var envAirc = Environment.GetEnvironmentVariable("AIRC_CONSOLE_MACHINE");
        if (!string.IsNullOrWhiteSpace(envAirc))
        {
            return SanitizeId(envAirc);
        }

        var envBob = Environment.GetEnvironmentVariable("BOB_MACHINE_ID");
        if (!string.IsNullOrWhiteSpace(envBob))
        {
            return SanitizeId(envBob);
        }

        var host = Environment.GetEnvironmentVariable("COMPUTERNAME");
        if (!string.IsNullOrWhiteSpace(host))
        {
            return SanitizeId(host);
        }

        host = Environment.GetEnvironmentVariable("HOSTNAME");
        if (!string.IsNullOrWhiteSpace(host))
        {
            return SanitizeId(host);
        }

        return "unknown";
    }

    public static string FitNick(string stem, string suffix = "")
    {
        stem = (stem ?? "unknown").Trim('-', '_');
        if (string.IsNullOrEmpty(stem))
        {
            stem = "unknown";
        }

        suffix ??= "";
        var maxStem = IrcNickMax - suffix.Length;
        if (maxStem < 1)
        {
            return (stem + suffix)[..Math.Min(IrcNickMax, (stem + suffix).Length)];
        }

        return (stem[..Math.Min(stem.Length, maxStem)] + suffix)[..Math.Min(IrcNickMax, stem.Length + suffix.Length)];
    }

    public static string MachineConsoleNick(string machine) => FitNick(machine, "_console");

    public static string ResolveNick(string machine, string? explicitNick)
    {
        if (!string.IsNullOrWhiteSpace(explicitNick)
            && !string.Equals(explicitNick.Trim(), "auto", StringComparison.OrdinalIgnoreCase))
        {
            return explicitNick.Trim()[..Math.Min(IrcNickMax, explicitNick.Trim().Length)];
        }

        return MachineConsoleNick(machine);
    }

    public static string ShopChannel(string machine) => "#" + machine.TrimStart('#');

    public const string WonderlandChannel = "#wonderland";

    public static string NormalizeShopMode(string? mode)
    {
        var m = (mode ?? "auto").Trim().ToLowerInvariant();
        if (m == "domain-lobby")
        {
            return "wonderland";
        }

        return m is "auto" or "registered" or "wonderland" ? m : "auto";
    }
}