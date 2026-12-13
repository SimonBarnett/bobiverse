namespace Bobiverse.SeatWorker;

public sealed class SeatJob
{
    public required string Task { get; init; }
    public required string Repo { get; init; }
    public required string Number { get; init; }
    public required string Prompt { get; init; }
    public required string Shop { get; init; }
    public required string OutboxPath { get; init; }
    public string ApiKey { get; init; } = "";
    public string AgentId { get; init; } = "";
}

public interface ISeatWorker
{
    string Name { get; }
    void Run(SeatJob job);
}

public interface IBobWeights
{
    Bobiverse.AgentBase.BaseAgent? Bob();
}

public sealed class McpServer
{
    public McpServer(string name, string url)
    {
        Name = name;
        Url = url;
    }

    public string Name { get; }
    public string Url { get; }
}

public sealed class CloudLaunch
{
    public required string Model { get; init; }
    public required string Repo { get; init; }
    public required string Prompt { get; init; }
    public required IReadOnlyList<McpServer> McpServers { get; init; }
}

public sealed class CloudSnapshot
{
    public string AgentId { get; init; } = "";
    public string Status { get; init; } = "";
    public string PrUrl { get; init; } = "";
    public int Code { get; init; }
    public string ErrorCode { get; init; } = "";
    public IReadOnlyList<string> Events { get; init; } = Array.Empty<string>();
}

public interface ICloudAgents
{
    CloudSnapshot Launch(CloudLaunch launch, string apiKey);
    CloudSnapshot Poll(string agentId, string apiKey);
    IEnumerable<CloudSnapshot> Watch(string agentId, string apiKey);
}
