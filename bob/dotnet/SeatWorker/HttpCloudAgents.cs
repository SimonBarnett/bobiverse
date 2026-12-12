using System.Composition;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

namespace Bobiverse.SeatWorker;

[Export(typeof(ICloudAgents))]
public sealed class HttpCloudAgents : ICloudAgents
{
    public const string Endpoint = "https://api.cursor.com/v1/agents";

    public CloudSnapshot Launch(CloudLaunch launch, string apiKey)
    {
        var mcp = launch.McpServers.Select(s => new { name = s.Name, url = s.Url }).ToArray();
        var body = new
        {
            prompt = new { text = launch.Prompt },
            model = new { id = launch.Model },
            repos = new[] { new { url = "https://github.com/" + launch.Repo, startingRef = "main" } },
            mcpServers = mcp,
        };
        return Post(Endpoint, body, apiKey);
    }

    public CloudSnapshot Poll(string agentId, string apiKey)
    {
        Thread.Sleep(TimeSpan.FromSeconds(10));
        using var http = Client(apiKey);
        using var resp = http.GetAsync(Endpoint + "/" + agentId).GetAwaiter().GetResult();
        var json = resp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
        resp.EnsureSuccessStatusCode();
        return Read(json, agentId);
    }

    CloudSnapshot Post(string url, object body, string apiKey)
    {
        using var http = Client(apiKey);
        var json = JsonSerializer.Serialize(body);
        using var content = new StringContent(json, Encoding.UTF8, "application/json");
        using var resp = http.PostAsync(url, content).GetAwaiter().GetResult();
        var text = resp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
        resp.EnsureSuccessStatusCode();
        return Read(text, "");
    }

    static HttpClient Client(string apiKey)
    {
        var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
        http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);
        return http;
    }

    static CloudSnapshot Read(string json, string fallbackId)
    {
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        var agent = root.TryGetProperty("agent", out var a) ? a : root;
        var id = Text(agent, "id");
        if (id.Length == 0) id = fallbackId;
        var status = Text(agent, "status");
        if (root.TryGetProperty("run", out var run))
        {
            var runStatus = Text(run, "status");
            if (runStatus.Length > 0) status = runStatus;
        }
        return new CloudSnapshot
        {
            AgentId = id,
            Status = status,
            PrUrl = FindPr(root),
            Events = status.Length == 0 ? Array.Empty<string>() : new[] { "status " + status },
        };
    }

    static string FindPr(JsonElement root)
    {
        var raw = root.GetRawText();
        var at = raw.IndexOf("https://github.com/", StringComparison.OrdinalIgnoreCase);
        while (at >= 0)
        {
            var end = at;
            while (end < raw.Length && raw[end] != '"' && raw[end] != '\\') end++;
            var url = raw[at..end];
            if (url.Contains("/pull/", StringComparison.Ordinal)) return url;
            at = raw.IndexOf("https://github.com/", end, StringComparison.OrdinalIgnoreCase);
        }
        return "";
    }

    static string Text(JsonElement el, string name)
    {
        if (!el.TryGetProperty(name, out var v) || v.ValueKind != JsonValueKind.String) return "";
        return (v.GetString() ?? "").Trim();
    }
}
