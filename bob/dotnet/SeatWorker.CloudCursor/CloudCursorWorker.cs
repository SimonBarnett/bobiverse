using System.ComponentModel.Composition;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using Bobiverse.SeatWorker.Contracts;

namespace Bobiverse.SeatWorker.CloudCursor;

[Export(typeof(ISeatWorker))]
[ExportMetadata("WorkerKind", "cloud-cursor")]
public sealed class CloudCursorWorker : ISeatWorker
{
    public const string ApiAgentsUrl = "https://api.cursor.com/v1/agents";
    public const int ExitNoCloudKey = 2;
    public const int ExitApiFailure = 4;

    static readonly JsonSerializerOptions JsonOpts = new() { PropertyNameCaseInsensitive = true };

    public int Run(SeatWorkerContext context)
    {
        string key = ReadApiKey(context.InstallRoot);
        if (string.IsNullOrWhiteSpace(key))
        {
            context.Err.WriteLine("no_cloud_key");
            return ExitNoCloudKey;
        }

        JobConfig? job = ReadJobConfig(context.JobConfigPath);
        if (job is null)
        {
            context.Err.WriteLine("job_config_invalid");
            return ExitApiFailure;
        }

        string promptText = ReadPrompt(job);
        if (string.IsNullOrWhiteSpace(promptText))
        {
            context.Err.WriteLine("prompt_missing");
            return ExitApiFailure;
        }

        var payload = BuildPayload(job, promptText);
        string body = JsonSerializer.Serialize(payload, JsonOpts);
        using var client = NewHttpClient(key);
        HttpResponseMessage response;
        try
        {
            response = client.PostAsync(
                ApiAgentsUrl,
                new StringContent(body, Encoding.UTF8, "application/json")).GetAwaiter().GetResult();
        }
        catch (Exception ex)
        {
            context.Err.WriteLine("post_failed " + ex.GetType().Name);
            return ExitApiFailure;
        }

        using (response)
        {
            string raw = response.Content.ReadAsStringAsync().GetAwaiter().GetResult();
            if (!response.IsSuccessStatusCode)
            {
                context.Err.WriteLine("post_http " + (int)response.StatusCode);
                return ExitApiFailure;
            }

            WriteLaunchArtifact(context, raw);
            string id = AgentIdFromLaunch(raw);
            if (string.IsNullOrWhiteSpace(id))
            {
                context.Err.WriteLine("agent_id_missing");
                return ExitApiFailure;
            }

            context.Out.WriteLine("cloud-agent-id=" + id);
            return 0;
        }
    }

    public static string ReadApiKey(string installRoot)
    {
        foreach (string rel in new[] { "config/cursor.api.key", "bob/config/cursor.api.key" })
        {
            string path = Path.Combine(installRoot, rel.Replace('/', Path.DirectorySeparatorChar));
            if (!File.Exists(path))
            {
                continue;
            }

            foreach (string line in File.ReadAllLines(path))
            {
                string got = line.Trim();
                if (got.Length > 0)
                {
                    return got;
                }
            }
        }

        return "";
    }

    static JobConfig? ReadJobConfig(string path)
    {
        if (!File.Exists(path))
        {
            return null;
        }

        try
        {
            string json = File.ReadAllText(path);
            return JsonSerializer.Deserialize<JobConfig>(json, JsonOpts);
        }
        catch
        {
            return null;
        }
    }

    static string ReadPrompt(JobConfig job)
    {
        string path = job.PromptPath ?? "";
        if (string.IsNullOrWhiteSpace(path))
        {
            return "";
        }

        if (!File.Exists(path))
        {
            return "";
        }

        return File.ReadAllText(path);
    }

    static object BuildPayload(JobConfig job, string promptText)
    {
        string repo = (job.Repo ?? "").Trim();
        string model = (job.Model ?? "").Trim();
        var mcp = new List<Dictionary<string, string>>();
        if (job.McpServers is { Count: > 0 })
        {
            foreach (var row in job.McpServers)
            {
                string name = (row.Name ?? "").Trim();
                string url = (row.Url ?? "").Trim();
                if (name.Length > 0 && url.Length > 0)
                {
                    mcp.Add(new Dictionary<string, string> { ["name"] = name, ["url"] = url });
                }
            }
        }

        string prefix =
            "You MUST load Bob skills from the skill-dag MCP at https://bob-mcp.ntsa.uk/mcp. "
            + "Do not git clone a skill book.\n";
        return new Dictionary<string, object>
        {
            ["prompt"] = new Dictionary<string, string> { ["text"] = prefix + promptText },
            ["model"] = new Dictionary<string, string> { ["id"] = model },
            ["repos"] = new[]
            {
                new Dictionary<string, string>
                {
                    ["url"] = "https://github.com/" + repo,
                    ["startingRef"] = "main",
                },
            },
            ["mcpServers"] = mcp,
        };
    }

    static void WriteLaunchArtifact(SeatWorkerContext context, string raw)
    {
        string runDir = Path.Combine(context.SeatDir, "run");
        Directory.CreateDirectory(runDir);
        string path = Path.Combine(runDir, "cloud-launch.json");
        File.WriteAllText(path, raw, Encoding.UTF8);
    }

    public static string AgentIdFromLaunch(string raw)
    {
        try
        {
            using var doc = JsonDocument.Parse(raw);
            JsonElement root = doc.RootElement;
            if (root.TryGetProperty("agent", out JsonElement agent) && agent.ValueKind == JsonValueKind.Object)
            {
                string id = Str(agent, "id");
                if (id.Length > 0)
                {
                    return id;
                }
            }

            return Str(root, "id");
        }
        catch
        {
            return "";
        }
    }

    static string Str(JsonElement row, string name)
    {
        if (!row.TryGetProperty(name, out JsonElement v) || v.ValueKind != JsonValueKind.String)
        {
            return "";
        }

        return (v.GetString() ?? "").Trim();
    }

    static HttpClient NewHttpClient(string apiKey)
    {
        var client = new HttpClient { Timeout = TimeSpan.FromSeconds(90) };
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);
        client.DefaultRequestHeaders.UserAgent.ParseAdd("bob-seat-worker-cloud-cursor");
        return client;
    }

    sealed class JobConfig
    {
        public string? Task { get; set; }
        public string? Repo { get; set; }
        public string? Num { get; set; }
        public string? Model { get; set; }
        public string? PromptPath { get; set; }
        public List<McpRow>? McpServers { get; set; }
    }

    sealed class McpRow
    {
        public string? Name { get; set; }
        public string? Url { get; set; }
    }
}