using System.Text.Json;

namespace AgentBase;

public sealed record AgentLookupResult(
    string Agent,
    string Cli,
    string Model,
    string Context,
    string Effort,
    IReadOnlyList<string> McpsOn,
    IReadOnlyDictionary<string, string> McpUrls,
    string Error)
{
    public bool Ok => Error.Length == 0;
}

public static class AgentLookup
{
    public static AgentLookupResult Resolve(string modelsJson, string agentName)
    {
        var want = (agentName ?? "").Trim();
        if (want.Length == 0)
        {
            return Fail("", "agentName is empty");
        }

        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(modelsJson);
        }
        catch (JsonException)
        {
            return Fail(want, "models document is not valid JSON");
        }

        using (doc)
        {
            if (!doc.RootElement.TryGetProperty("agents", out var agents))
            {
                return Fail(want, "models webhook has no " + want + " model");
            }

            JsonElement? row = null;
            if (agents.ValueKind == JsonValueKind.Array)
            {
                foreach (var item in agents.EnumerateArray())
                {
                    if (NameMatch(item, want))
                    {
                        row = item;
                        break;
                    }
                }
            }
            else if (agents.ValueKind == JsonValueKind.Object)
            {
                foreach (var item in agents.EnumerateObject())
                {
                    if (NameMatch(item.Value, want))
                    {
                        row = item.Value;
                        break;
                    }
                }
            }

            if (row is null)
            {
                return Fail(want, "models webhook has no " + want + " model");
            }

            var model = Text(row.Value, "model");
            if (model.Length == 0)
            {
                return Fail(want, "models webhook has no " + want + " model");
            }

            var cli = Text(row.Value, "cli");
            var context = Text(row.Value, "context");
            var effort = Text(row.Value, "effort");
            var mcpsOn = McpsMarkedOn(doc.RootElement, row.Value);
            var mcpUrls = McpUrlsFrom(row.Value, mcpsOn);
            return new AgentLookupResult(want, cli, model, context, effort, mcpsOn, mcpUrls, "");
        }
    }

    static AgentLookupResult Fail(string agent, string error) =>
        new(agent, "", "", "", "", Array.Empty<string>(), EmptyUrls, error);

    static readonly IReadOnlyDictionary<string, string> EmptyUrls =
        new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);

    static bool NameMatch(JsonElement row, string agent)
    {
        if (row.ValueKind != JsonValueKind.Object)
        {
            return false;
        }
        return Text(row, "agent").Equals(agent, StringComparison.OrdinalIgnoreCase);
    }

    static string Text(JsonElement row, string name)
    {
        if (!row.TryGetProperty(name, out var value) || value.ValueKind != JsonValueKind.String)
        {
            return "";
        }
        return (value.GetString() ?? "").Trim();
    }

    static IReadOnlyList<string> McpsMarkedOn(JsonElement root, JsonElement agentRow)
    {
        if (!agentRow.TryGetProperty("mcps", out var mcps) || mcps.ValueKind != JsonValueKind.Object)
        {
            if (Text(agentRow, "agent").Equals("Bob", StringComparison.OrdinalIgnoreCase))
            {
                return new[] { "bob" };
            }
            return Array.Empty<string>();
        }

        var on = new List<string>();
        var catalogIds = CatalogIds(root);
        if (catalogIds.Count == 0)
        {
            foreach (var kv in mcps.EnumerateObject())
            {
                if (IsOn(kv.Value))
                {
                    on.Add(kv.Name);
                }
            }
            return on;
        }

        foreach (var id in catalogIds)
        {
            if (!mcps.TryGetProperty(id, out var flag))
            {
                continue;
            }
            if (IsOn(flag))
            {
                on.Add(id);
            }
        }
        return on;
    }

    static IReadOnlyDictionary<string, string> McpUrlsFrom(JsonElement agentRow, IReadOnlyList<string> on)
    {
        var urls = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        if (!agentRow.TryGetProperty("mcpInfo", out var info) || info.ValueKind != JsonValueKind.Object)
        {
            return urls;
        }
        foreach (var id in on)
        {
            if (!info.TryGetProperty(id, out var meta) || meta.ValueKind != JsonValueKind.Object)
            {
                continue;
            }
            if (!meta.TryGetProperty("url", out var urlEl) || urlEl.ValueKind != JsonValueKind.String)
            {
                continue;
            }
            var url = (urlEl.GetString() ?? "").Trim();
            if (url.StartsWith("https://", StringComparison.OrdinalIgnoreCase)
                || url.StartsWith("http://", StringComparison.OrdinalIgnoreCase))
            {
                urls[id] = url;
            }
        }
        return urls;
    }

    static bool IsOn(JsonElement flag)
    {
        if (flag.ValueKind == JsonValueKind.String)
        {
            return string.Equals(flag.GetString(), "on", StringComparison.OrdinalIgnoreCase);
        }
        if (flag.ValueKind == JsonValueKind.True)
        {
            return true;
        }
        return false;
    }

    static List<string> CatalogIds(JsonElement root)
    {
        var ids = new List<string>();
        if (!root.TryGetProperty("mcpCatalog", out var catalog))
        {
            return ids;
        }
        if (catalog.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in catalog.EnumerateArray())
            {
                if (item.ValueKind == JsonValueKind.Object && item.TryGetProperty("id", out var idEl)
                    && idEl.ValueKind == JsonValueKind.String)
                {
                    var id = (idEl.GetString() ?? "").Trim();
                    if (id.Length > 0)
                    {
                        ids.Add(id);
                    }
                }
            }
        }
        return ids;
    }
}