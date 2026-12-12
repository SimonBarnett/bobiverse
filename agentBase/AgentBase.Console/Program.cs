using System.Text.Json;
using AgentBase;

var agentName = args.Length > 0 ? args[0] : "";
var json = ReadModels();
var result = AgentLookup.Resolve(json, agentName);
var payload = new Dictionary<string, object?>
{
    ["agent"] = result.Agent,
    ["cli"] = result.Cli,
    ["model"] = result.Model,
    ["context"] = result.Context,
    ["effort"] = result.Effort,
    ["mcpsOn"] = result.McpsOn,
    ["mcpUrls"] = result.McpUrls,
    ["error"] = result.Error,
};
Console.WriteLine(JsonSerializer.Serialize(payload));
Environment.Exit(result.Ok ? 0 : 2);

static string ReadModels()
{
    var fixture = Environment.GetEnvironmentVariable("BOB_MODELS_FIXTURE");
    if (!string.IsNullOrWhiteSpace(fixture))
    {
        return File.ReadAllText(fixture.Trim());
    }
    var url = Environment.GetEnvironmentVariable("BOB_MODELS_WEBHOOK_URL");
    if (string.IsNullOrWhiteSpace(url))
    {
        url = "https://bob.ntsa.uk/bob/v1/models";
    }
    using var client = new HttpClient { Timeout = TimeSpan.FromSeconds(15) };
    return client.GetStringAsync(url).GetAwaiter().GetResult();
}