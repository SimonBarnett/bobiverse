using AgentBase;

namespace BobEar.Host;

public readonly record struct WeightsRow(string Agent, string Cli, string Model, string Effort, string Error);

public readonly record struct AgentStartRow(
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

public static class SeatModels
{
    public static WeightsRow For(string nickOrType)
    {
        var copilot = nickOrType.Contains("copilot", StringComparison.OrdinalIgnoreCase);
        var agent = copilot ? "Copilot" : "Bob";
        var row = AgentRow(agent);
        if (row.Error.Length > 0)
        {
            return new WeightsRow(agent, "", "", "", row.Error);
        }
        return new WeightsRow(agent, row.Cli, row.Model, row.Effort, "");
    }

    public static AgentStartRow AgentRow(string agentName)
    {
        var result = AgentLookup.Resolve(Read(), agentName);
        if (!result.Ok)
        {
            return new AgentStartRow(agentName, "", "", "", "", Array.Empty<string>(), result.Error);
        }
        return new AgentStartRow(
            result.Agent,
            result.Cli,
            result.Model,
            result.Context,
            result.Effort,
            result.McpsOn,
            "");
    }

    static string Read()
    {
        var fixture = Environment.GetEnvironmentVariable("BOB_MODELS_FIXTURE");
        if (!string.IsNullOrWhiteSpace(fixture))
        {
            return File.ReadAllText(fixture);
        }
        var url = Environment.GetEnvironmentVariable("BOB_MODELS_WEBHOOK_URL");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = "https://bob.ntsa.uk/bob/v1/models";
        }
        using var client = new HttpClient { Timeout = TimeSpan.FromSeconds(15) };
        return client.GetStringAsync(url).GetAwaiter().GetResult();
    }
}