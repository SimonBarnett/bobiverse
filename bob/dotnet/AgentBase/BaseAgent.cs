using System.Text.Json;

namespace Bobiverse.AgentBase;

/// <summary>
/// One weights row. Load matches agentName to the agent field (else id) on GET /bob/v1/models.
/// </summary>
public sealed class BaseAgent
{
    public const string DefaultModelsUrl = "https://bob.ntsa.uk/bob/v1/models";

    public static readonly IReadOnlyDictionary<string, string> McpHosts =
        new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
        {
            ["plan-mcp"] = "https://plan-mcp.ntsa.uk/mcp",
            ["priority-mcp"] = "https://priority-mcp.ntsa.uk/mcp",
            ["bob-mcp"] = "https://bob-mcp.ntsa.uk/mcp",
            ["jeeves-mcp"] = "https://jeeves-mcp.ntsa.uk/mcp",
        };

    public string AgentName { get; }
    public string Cli { get; }
    public string Model { get; }
    public string Context { get; }
    public string Effort { get; }
    /// <summary>Published MCP ids whose weights value is true. Null when the row has no mcps object.</summary>
    public IReadOnlyList<string>? EnabledMcps { get; }
    /// <summary>MCP id to URL from mcpInfo on the models row. Empty when the endpoint sent no URL.</summary>
    public IReadOnlyDictionary<string, string> McpUrls { get; }

    BaseAgent(
        string agentName,
        string cli,
        string model,
        string context,
        string effort,
        IReadOnlyList<string>? enabledMcps,
        IReadOnlyDictionary<string, string> mcpUrls)
    {
        AgentName = agentName;
        Cli = cli;
        Model = model;
        Context = context;
        Effort = effort;
        EnabledMcps = enabledMcps;
        McpUrls = mcpUrls;
    }

    public static BaseAgent? Load(string agentName, HttpClient? http = null, string? modelsUrl = null)
    {
        string url = string.IsNullOrWhiteSpace(modelsUrl) ? ResolveUrl() : modelsUrl.Trim();
        HttpClient client = http ?? NewClient();
        bool owned = http == null;
        try
        {
            string body = client.GetStringAsync(url).GetAwaiter().GetResult();
            return Parse(body, agentName);
        }
        finally
        {
            if (owned) client.Dispose();
        }
    }

    public static BaseAgent? Parse(string json, string agentName)
    {
        using var doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;
        if (!root.TryGetProperty("agents", out JsonElement agents) || agents.ValueKind != JsonValueKind.Array)
            return null;
        foreach (JsonElement row in agents.EnumerateArray())
        {
            string name = Str(row, "agent");
            if (name.Length == 0) name = Str(row, "id");
            if (!name.Equals(agentName ?? "", StringComparison.OrdinalIgnoreCase)) continue;
            return new BaseAgent(
                name,
                Str(row, "cli"),
                Str(row, "model"),
                Str(row, "context"),
                Str(row, "effort"),
                Mcps(row),
                McpUrlsFrom(row));
        }
        return null;
    }

    static HttpClient NewClient()
    {
        var client = new HttpClient { Timeout = TimeSpan.FromSeconds(8) };
        client.DefaultRequestHeaders.UserAgent.ParseAdd("bob-agentbase");
        return client;
    }

    public static string ResolveUrl()
    {
        string env = (Environment.GetEnvironmentVariable("BOB_MODELS_URL") ?? "").Trim();
        if (env.Length > 0) return env;
        string digest = (Environment.GetEnvironmentVariable("BOB_DIGEST_URL") ?? "").Trim();
        if (digest.Length == 0)
            digest = (Environment.GetEnvironmentVariable("BOB_DIGEST_REPORT_URL") ?? "").Trim();
        if (digest.Length == 0) return DefaultModelsUrl;
        try
        {
            return new Uri(digest).GetLeftPart(UriPartial.Authority).TrimEnd('/') + "/bob/v1/models";
        }
        catch
        {
            return DefaultModelsUrl;
        }
    }

    /// <summary>URL published for this MCP id on the models row. Empty when the endpoint omitted it.</summary>
    public string UrlFor(string id)
    {
        if (string.IsNullOrWhiteSpace(id)) return "";
        return McpUrls.TryGetValue(id, out string? url) ? url : "";
    }

    public string HostsSentence()
    {
        if (EnabledMcps == null) return "";
        var parts = new List<string>();
        foreach (string id in EnabledMcps)
        {
            string url = UrlFor(id);
            if (url.Length > 0)
                parts.Add(id + " at " + url);
        }
        return string.Join(", ", parts);
    }

    static IReadOnlyList<string>? Mcps(JsonElement row)
    {
        if (!row.TryGetProperty("mcps", out JsonElement mcps) || mcps.ValueKind != JsonValueKind.Object)
            return null;
        var on = new List<string>();
        foreach (JsonProperty prop in mcps.EnumerateObject())
        {
            bool enabled = prop.Value.ValueKind switch
            {
                JsonValueKind.True => true,
                JsonValueKind.False => false,
                JsonValueKind.String => IsTrue(prop.Value.GetString()),
                _ => false,
            };
            if (enabled) on.Add(prop.Name);
        }
        return on;
    }

    static IReadOnlyDictionary<string, string> McpUrlsFrom(JsonElement row)
    {
        var urls = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        if (!row.TryGetProperty("mcpInfo", out JsonElement info) || info.ValueKind != JsonValueKind.Object)
            return urls;
        foreach (JsonProperty prop in info.EnumerateObject())
        {
            if (prop.Value.ValueKind != JsonValueKind.Object) continue;
            if (!prop.Value.TryGetProperty("url", out JsonElement urlEl) || urlEl.ValueKind != JsonValueKind.String)
                continue;
            string url = (urlEl.GetString() ?? "").Trim();
            if (url.Length == 0) continue;
            if (!url.StartsWith("https://", StringComparison.OrdinalIgnoreCase)
                && !url.StartsWith("http://", StringComparison.OrdinalIgnoreCase))
                continue;
            urls[prop.Name] = url;
        }
        return urls;
    }

    static bool IsTrue(string? value)
    {
        string v = (value ?? "").Trim();
        return v.Equals("true", StringComparison.OrdinalIgnoreCase)
            || v.Equals("1", StringComparison.OrdinalIgnoreCase)
            || v.Equals("yes", StringComparison.OrdinalIgnoreCase)
            || v.Equals("on", StringComparison.OrdinalIgnoreCase);
    }

    static string Str(JsonElement row, string name)
    {
        if (!row.TryGetProperty(name, out JsonElement v) || v.ValueKind != JsonValueKind.String)
            return "";
        return (v.GetString() ?? "").Trim();
    }
}
