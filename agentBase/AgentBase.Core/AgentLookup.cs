using System.Text.Json;

namespace AgentBase;

public sealed record AgentLookupResult(
    string Agent,
    string Cli,
    string Model,
    string Context,
    string Effort,
    IReadOnlyList<string> McpsOn,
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
            return new AgentLookupResult(want, cli, model, context, effort, mcpsOn, "");
        }
    }

    static AgentLookupResult Fail(string agent, string error) =>
        new(agent, "", "", "", "", Array.Empty<string>(), error);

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

        var catalogIds = CatalogIds(root);
        if (catalogIds.Count == 0)
        {
            catalogIds = DefaultCatalogIds();
        }

        var on = new List<string>();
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

    static List<string> DefaultCatalogIds() =>
        new() { "bob", "plan", "priority", "jeeves" };
}