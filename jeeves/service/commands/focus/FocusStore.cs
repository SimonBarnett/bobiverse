using System.Text.Json;

namespace Jeeves.Command.Focus;

public static class FocusStore
{
    public static string FilePath()
    {
        var env = Environment.GetEnvironmentVariable("JEEVES_FOCUS_FILE");
        if (!string.IsNullOrWhiteSpace(env))
        {
            return env;
        }
        var home = Environment.GetEnvironmentVariable("BOB_DIGEST_HOME");
        if (!string.IsNullOrWhiteSpace(home))
        {
            return Path.Combine(home, "focus.json");
        }
        return @"C:\Users\Administrator\.bobiverse\focus.json";
    }

    public static IReadOnlyList<string> List()
    {
        var doc = Load();
        var lines = new List<string> { "focus strict: " + (doc.Strict ? "on" : "off") };
        if (doc.Repos.Count == 0)
        {
            lines.Add("focus: (none)");
            return lines;
        }
        lines.Add("focus repos (" + doc.Repos.Count + "):");
        foreach (var repo in doc.Repos.OrderBy(r => r.Priority).ThenBy(r => r.Name, StringComparer.OrdinalIgnoreCase))
        {
            lines.Add("  " + repo.Priority + " (" + repo.Label + ") " + repo.Name);
        }
        return lines;
    }

    public static IReadOnlyList<string> Set(string repo, int priority, string label)
    {
        var doc = Load();
        doc.Repos.RemoveAll(r => r.Name.Equals(repo, StringComparison.OrdinalIgnoreCase));
        doc.Repos.Add(new FocusRepo(repo, priority, label));
        Save(doc);
        return new[] { "focus: " + repo + " priority=" + priority + " (" + label + ")" };
    }

    public static IReadOnlyList<string> SetStrict(bool on)
    {
        var doc = Load();
        doc.Strict = on;
        Save(doc);
        return new[] { "focus strict: " + (on ? "on" : "off") };
    }

    public static (int Priority, string Label)? PriorityOf(string token)
    {
        return token.Trim().ToLowerInvariant() switch
        {
            "hi" or "high" => (1, "high"),
            "mid" or "med" or "medium" => (5, "medium"),
            "lo" or "low" => (9, "low"),
            _ => null,
        };
    }

    static FocusDoc Load()
    {
        var path = FilePath();
        try
        {
            if (!File.Exists(path))
            {
                return new FocusDoc();
            }
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var root = doc.RootElement;
            var parsed = new FocusDoc
            {
                Strict = root.TryGetProperty("strict", out var strict) && strict.ValueKind == JsonValueKind.True,
                ItemSeq = root.TryGetProperty("item_seq", out var seq) && seq.TryGetInt32(out var n) ? n : 0,
                Items = root.TryGetProperty("items", out var items) ? items.GetRawText() : "{}",
            };
            if (root.TryGetProperty("repos", out var repos) && repos.ValueKind == JsonValueKind.Object)
            {
                foreach (var repo in repos.EnumerateObject())
                {
                    var priority = 9;
                    var label = "low";
                    if (repo.Value.ValueKind == JsonValueKind.Object)
                    {
                        if (repo.Value.TryGetProperty("priority", out var pr) && pr.TryGetInt32(out var value))
                        {
                            priority = value;
                        }
                        if (repo.Value.TryGetProperty("label", out var lab))
                        {
                            label = lab.GetString() ?? label;
                        }
                    }
                    parsed.Repos.Add(new FocusRepo(repo.Name, priority, label));
                }
            }
            return parsed;
        }
        catch (IOException)
        {
            return new FocusDoc();
        }
        catch (JsonException)
        {
            return new FocusDoc();
        }
    }

    static void Save(FocusDoc doc)
    {
        var path = FilePath();
        var repos = new Dictionary<string, object>();
        foreach (var repo in doc.Repos.OrderBy(r => r.Name, StringComparer.OrdinalIgnoreCase))
        {
            repos[repo.Name] = new { priority = repo.Priority, label = repo.Label, ts = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ") };
        }
        var payload = new Dictionary<string, object>
        {
            ["v"] = 1,
            ["repos"] = repos,
            ["items"] = JsonSerializer.Deserialize<JsonElement>(string.IsNullOrWhiteSpace(doc.Items) ? "{}" : doc.Items),
            ["item_seq"] = doc.ItemSeq,
            ["strict"] = doc.Strict,
            ["updated"] = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
        };
        var json = JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true });
        var dir = Path.GetDirectoryName(path);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }
        var tmp = path + ".tmp";
        File.WriteAllText(tmp, json + "\n");
        File.Move(tmp, path, true);
    }

    sealed class FocusDoc
    {
        public bool Strict { get; set; }
        public int ItemSeq { get; set; }
        public string Items { get; set; } = "{}";
        public List<FocusRepo> Repos { get; } = new();
    }

    sealed record FocusRepo(string Name, int Priority, string Label);
}
