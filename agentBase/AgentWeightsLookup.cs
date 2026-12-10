using System.Text.Json;

namespace Bobiverse.AgentBase;

public static class AgentWeightsLookup
{
    /// <summary>
    /// Resolve one agent row from a GET /bob/v1/models document.
    /// Empty or unknown <paramref name="agentName"/> yields false; no defaults are invented.
    /// </summary>
    public static bool TryLookup(string agentName, byte[] modelsJsonUtf8, out AgentWeightsRow? row)
    {
        row = null;
        if (string.IsNullOrWhiteSpace(agentName))
        {
            return false;
        }

        var name = agentName.Trim();
        using var doc = JsonDocument.Parse(modelsJsonUtf8);
        return TryLookup(name, doc.RootElement, out row);
    }

    public static bool TryLookup(string agentName, JsonElement modelsRoot, out AgentWeightsRow? row)
    {
        row = null;
        if (string.IsNullOrWhiteSpace(agentName))
        {
            return false;
        }

        var name = agentName.Trim();
        if (!modelsRoot.TryGetProperty("agents", out var agents) || agents.ValueKind != JsonValueKind.Array)
        {
            return false;
        }

        foreach (var item in agents.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object)
            {
                continue;
            }

            if (!item.TryGetProperty("agent", out var agentProp))
            {
                continue;
            }

            var agent = agentProp.GetString();
            if (!string.Equals(agent, name, StringComparison.Ordinal))
            {
                continue;
            }

            row = new AgentWeightsRow(
                agent: name,
                model: ReadStringField(item, "model"),
                context: ReadStringField(item, "context"),
                effort: ReadStringField(item, "effort"),
                mcpsOn: ReadMcpsOn(item));
            return true;
        }

        return false;
    }

    internal static string ReadStringField(JsonElement row, string key)
    {
        if (!row.TryGetProperty(key, out var prop))
        {
            return "";
        }

        return prop.ValueKind switch
        {
            JsonValueKind.String => prop.GetString() ?? "",
            JsonValueKind.Number => prop.GetRawText(),
            JsonValueKind.True => "true",
            JsonValueKind.False => "false",
            _ => "",
        };
    }

    internal static IReadOnlyList<string> ReadMcpsOn(JsonElement row)
    {
        if (!row.TryGetProperty("mcps", out var mcps) || mcps.ValueKind != JsonValueKind.Object)
        {
            return Array.Empty<string>();
        }

        var on = new List<string>();
        foreach (var kv in mcps.EnumerateObject())
        {
            if (kv.Value.ValueKind == JsonValueKind.True)
            {
                on.Add(kv.Name);
            }
        }

        on.Sort(StringComparer.Ordinal);
        return on;
    }
}