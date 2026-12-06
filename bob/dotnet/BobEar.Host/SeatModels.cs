using System.Text.Json;

namespace BobEar.Host;

public readonly record struct WeightsRow(string Agent, string Cli, string Model, string Effort, string Error);

public static class SeatModels
{
    public static WeightsRow For(string nickOrType)
    {
        var copilot = nickOrType.Contains("copilot", StringComparison.OrdinalIgnoreCase);
        var agent = copilot ? "Copilot" : "Bob";
        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(Read());
        }
        catch (Exception)
        {
            return new WeightsRow(agent, "", "", "", "models webhook is not reachable");
        }
        using (doc)
        {
            if (!doc.RootElement.TryGetProperty("agents", out var agents))
            {
                return new WeightsRow(agent, "", "", "", "models webhook has no " + agent + " model");
            }
            if (agents.ValueKind == JsonValueKind.Array)
            {
                foreach (var row in agents.EnumerateArray())
                {
                    var found = Match(row, agent);
                    if (found != null)
                    {
                        return found.Value;
                    }
                }
            }
            else if (agents.ValueKind == JsonValueKind.Object)
            {
                foreach (var row in agents.EnumerateObject())
                {
                    var found = Match(row.Value, agent);
                    if (found != null)
                    {
                        return found.Value;
                    }
                }
            }
        }
        return new WeightsRow(agent, "", "", "", "models webhook has no " + agent + " model");
    }

    static WeightsRow? Match(JsonElement row, string agent)
    {
        if (row.ValueKind != JsonValueKind.Object)
        {
            return null;
        }
        var name = Text(row, "agent");
        if (!name.Equals(agent, StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }
        var model = Text(row, "model");
        if (model.Length == 0)
        {
            return new WeightsRow(agent, "", "", "", "models webhook has no " + agent + " model");
        }
        return new WeightsRow(agent, Text(row, "cli"), model, Text(row, "effort"), "");
    }

    static string Text(JsonElement row, string name)
    {
        if (!row.TryGetProperty(name, out var value) || value.ValueKind != JsonValueKind.String)
        {
            return "";
        }
        return (value.GetString() ?? "").Trim();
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
