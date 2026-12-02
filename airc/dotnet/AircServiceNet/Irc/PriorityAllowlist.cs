using System.Text.Json;

namespace Bobiverse.AircServiceNet.Irc;

internal static class PriorityAllowlist
{
    public static IReadOnlySet<string> CredentialTargets(string? installHome)
    {
        var set = new HashSet<string>(StringComparer.Ordinal);
        if (string.IsNullOrWhiteSpace(installHome))
        {
            return set;
        }

        var path = Path.Combine(installHome, "config", "priority-instances.json");
        if (!File.Exists(path))
        {
            return set;
        }

        try
        {
            var json = File.ReadAllText(path);
            using var doc = JsonDocument.Parse(json);
            if (!doc.RootElement.TryGetProperty("instances", out var instances)
                || instances.ValueKind != JsonValueKind.Array)
            {
                return set;
            }

            foreach (var row in instances.EnumerateArray())
            {
                if (row.TryGetProperty("credentialTarget", out var ct)
                    && ct.ValueKind == JsonValueKind.String)
                {
                    var t = (ct.GetString() ?? "").Trim();
                    if (t.Length > 0)
                    {
                        set.Add(t);
                    }
                }
            }
        }
        catch
        {
            return set;
        }

        return set;
    }
}