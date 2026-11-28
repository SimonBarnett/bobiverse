// FR #9808: resolve Cursor agent.cmd (never agent.exe — Grok owns that name).
namespace Bobiverse.WorkerNet;

internal static class CursorPaths
{
    internal static string? ResolveCursorCmd(IReadOnlyDictionary<string, string>? env = null)
    {
        env ??= Environment.GetEnvironmentVariables()
            .Cast<System.Collections.DictionaryEntry>()
            .ToDictionary(
                e => (string)e.Key!,
                e => e.Value?.ToString() ?? string.Empty,
                StringComparer.OrdinalIgnoreCase);

        if (env.TryGetValue("LOCALAPPDATA", out var la) && la.Length > 0)
        {
            var p = Path.Combine(la, "cursor-agent", "agent.cmd");
            if (File.Exists(p))
            {
                return p;
            }
        }

        foreach (var name in new[] { "agent.cmd", "cursor-agent.cmd" })
        {
            var w = FindOnPath(name, env);
            if (w is not null)
            {
                return w;
            }
        }

        return null;
    }

    private static string? FindOnPath(string fileName, IReadOnlyDictionary<string, string> env)
    {
        if (!env.TryGetValue("PATH", out var path) || path.Length == 0)
        {
            path = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
        }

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