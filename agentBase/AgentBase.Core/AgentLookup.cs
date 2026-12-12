using Bobiverse.AgentBase;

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

        Bobiverse.AgentBase.BaseAgent? row;
        try
        {
            row = Bobiverse.AgentBase.BaseAgent.Parse(modelsJson, want);
        }
        catch (System.Text.Json.JsonException)
        {
            return Fail(want, "models document is not valid JSON");
        }

        if (row is null)
        {
            return Fail(want, "models webhook has no " + want + " model");
        }

        if (row.Model.Length == 0)
        {
            return Fail(want, "models webhook has no " + want + " model");
        }

        var mcpsOn = row.EnabledMcps is null
            ? Array.Empty<string>()
            : row.EnabledMcps.Where(id => Bobiverse.AgentBase.BaseAgent.McpHosts.ContainsKey(id)).ToArray();

        return new AgentLookupResult(
            row.AgentName,
            row.Cli,
            row.Model,
            row.Context,
            row.Effort,
            mcpsOn,
            "");
    }

    static AgentLookupResult Fail(string agent, string error) =>
        new(agent, "", "", "", "", Array.Empty<string>(), error);
}