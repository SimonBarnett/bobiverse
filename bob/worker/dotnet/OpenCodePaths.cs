// FR #9809: resolve opencode.exe (WinGet Links, Programs tree, PATH).
namespace Bobiverse.WorkerNet;

internal static class OpenCodePaths
{
    internal static string? ResolveOpenCodeCmd(IReadOnlyDictionary<string, string>? env = null)
    {
        env ??= Environment.GetEnvironmentVariables()
            .Cast<System.Collections.DictionaryEntry>()
            .ToDictionary(
                e => (string)e.Key!,
                e => e.Value?.ToString() ?? string.Empty,
                StringComparer.OrdinalIgnoreCase);

        var explicitPath = (env.GetValueOrDefault("BOB_OPENCODE_EXE") ?? "").Trim();
        if (explicitPath.Length > 0 && File.Exists(explicitPath))
        {
            return Path.GetFullPath(explicitPath);
        }

        if (env.TryGetValue("LOCALAPPDATA", out var local) && local.Length > 0)
        {
            var direct = Path.Combine(local, "Programs", "opencode", "opencode.exe");
            if (File.Exists(direct))
            {
                return direct;
            }

            var link = Path.Combine(local, "Microsoft", "WinGet", "Links", "opencode.exe");
            if (File.Exists(link))
            {
                return link;
            }
        }

        var seatHome = (env.GetValueOrDefault("BOB_OPENCODE_SEAT_HOME") ?? "").Trim();
        if (seatHome.Length > 0)
        {
            var seatLocal = Path.Combine(seatHome, "AppData", "Local");
            var p = Path.Combine(seatLocal, "Programs", "opencode", "opencode.exe");
            if (File.Exists(p))
            {
                return p;
            }
        }

        return FindOnPath("opencode.exe", env);
    }

    internal static bool AuthJsonPresent(IReadOnlyDictionary<string, string>? env = null)
    {
        env ??= Environment.GetEnvironmentVariables()
            .Cast<System.Collections.DictionaryEntry>()
            .ToDictionary(
                e => (string)e.Key!,
                e => e.Value?.ToString() ?? string.Empty,
                StringComparer.OrdinalIgnoreCase);

        var home = (env.GetValueOrDefault("USERPROFILE") ?? env.GetValueOrDefault("HOME") ?? "").Trim();
        if (home.Length == 0)
        {
            return false;
        }

        return File.Exists(Path.Combine(home, ".local", "share", "opencode", "auth.json"));
    }

    private static string? FindOnPath(string fileName, IReadOnlyDictionary<string, string> env)
    {
        var path = env.GetValueOrDefault("PATH") ?? Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var dir in path.Split(';', StringSplitOptions.RemoveEmptyEntries))
        {
            var candidate = Path.Combine(dir.Trim(), fileName);
            if (File.Exists(candidate))
            {
                return Path.GetFullPath(candidate);
            }
        }

        return null;
    }
}