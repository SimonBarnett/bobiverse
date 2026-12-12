namespace BobEar.Host;

public static class AgentMcpSeed
{
    static readonly Dictionary<string, string> CatalogToRuntime = new(StringComparer.OrdinalIgnoreCase)
    {
        ["bob"] = "skill-dag",
        ["bob-mcp"] = "skill-dag",
        ["plan"] = "plan",
        ["plan-mcp"] = "plan",
        ["priority"] = "priority",
        ["priority-mcp"] = "priority",
        ["jeeves"] = "jeeves",
        ["jeeves-mcp"] = "jeeves",
    };

    static readonly Dictionary<string, string> RemoteUrls = new(StringComparer.OrdinalIgnoreCase)
    {
        ["plan"] = "https://plan-mcp.ntsa.uk/mcp",
        ["priority"] = "https://priority-mcp.ntsa.uk/mcp",
        ["jeeves"] = "https://jeeves-mcp.ntsa.uk/mcp",
    };

    public static void WriteGrokHomeMcps(string grokHome, IReadOnlyList<string> catalogOn)
    {
        if (string.IsNullOrWhiteSpace(grokHome))
        {
            return;
        }
        Directory.CreateDirectory(grokHome);
        var cfg = Path.Combine(grokHome, "config.toml");
        var text = File.Exists(cfg)
            ? File.ReadAllText(cfg)
            : "[ui]\npermission_mode = \"always-approve\"\n";
        var enabled = RuntimeNames(catalogOn);
        if (enabled.Contains("skill-dag"))
        {
            text = UpsertHttpMcp(text, "skill-dag", "https://bob-mcp.ntsa.uk/mcp");
        }
        else
        {
            text = RemoveMcpBlock(text, "skill-dag");
        }
        foreach (var pair in RemoteUrls)
        {
            text = enabled.Contains(pair.Key)
                ? UpsertHttpMcp(text, pair.Key, pair.Value)
                : RemoveMcpBlock(text, pair.Key);
        }
        File.WriteAllText(cfg, text);
    }

    static HashSet<string> RuntimeNames(IReadOnlyList<string> catalogOn)
    {
        var set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var id in catalogOn)
        {
            if (CatalogToRuntime.TryGetValue(id, out var name))
            {
                set.Add(name);
            }
        }
        return set;
    }

    static string UpsertHttpMcp(string text, string name, string url)
    {
        var block =
            $"[mcp_servers.{name}]\n" +
            "type = \"http\"\n" +
            $"url = \"{url}\"\n" +
            "enabled = true\n";
        var header = "[mcp_servers." + name + "]";
        var lines = (text ?? "").Split('\n').ToList();
        var start = lines.FindIndex(l => l.Trim().Equals(header, StringComparison.Ordinal));
        if (start >= 0)
        {
            var end = start + 1;
            while (end < lines.Count && !lines[end].TrimStart().StartsWith("["))
            {
                end++;
            }
            lines.RemoveRange(start, end - start);
            lines.Insert(start, block.TrimEnd());
            return string.Join("\n", lines).TrimEnd() + "\n";
        }
        var outText = text ?? "";
        if (outText.Length > 0 && !outText.EndsWith('\n'))
        {
            outText += "\n";
        }
        return outText + block;
    }

    static string RemoveMcpBlock(string text, string name)
    {
        var header = "[mcp_servers." + name + "]";
        var lines = (text ?? "").Split('\n');
        var outLines = new List<string>();
        var skip = false;
        foreach (var raw in lines)
        {
            var line = raw.TrimEnd('\r');
            if (line.Trim().Equals(header, StringComparison.Ordinal))
            {
                skip = true;
                continue;
            }
            if (skip && line.TrimStart().StartsWith("["))
            {
                skip = false;
            }
            if (skip)
            {
                continue;
            }
            outLines.Add(line);
        }
        return string.Join("\n", outLines).TrimEnd() + "\n";
    }
}