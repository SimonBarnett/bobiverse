using System.Composition;
using Bobiverse.AgentBase;
using Bobiverse.SeatWorker;
using Xunit;

namespace SeatWorker.Tests;

[Export(typeof(IBobWeights))]
public sealed class StubWeights : IBobWeights
{
    public BaseAgent? Bob() => BaseAgent.Parse(
        """
        {"agents":[{"agent":"Bob","model":"composer-2.5","context":"","effort":"","mcps":{"plan-mcp":false,"priority-mcp":false,"bob-mcp":true,"jeeves-mcp":false}}]}
        """,
        "Bob");
}

[Export(typeof(ICloudAgents))]
public sealed class StubAgents : ICloudAgents
{
    public CloudLaunch? Seen;
    public string? SeenKey;

    public CloudSnapshot Launch(CloudLaunch launch, string apiKey)
    {
        Seen = launch;
        SeenKey = apiKey;
        return new CloudSnapshot
        {
            AgentId = "bc-test",
            Status = "RUNNING",
            Events = new[] { "status RUNNING", "editing docs/cloud-weekly-probe.txt" },
        };
    }

    public CloudSnapshot Poll(string agentId, string apiKey)
    {
        return new CloudSnapshot
        {
            AgentId = agentId,
            Status = "FINISHED",
            PrUrl = "https://github.com/SimonBarnett/bob-mcp/pull/11",
            Events = new[] { "status RUNNING", "editing docs/cloud-weekly-probe.txt" },
        };
    }
}

public class CloudWorkerTests
{
    [Fact]
    public void Catalog_selects_the_cloud_part()
    {
        using var host = SeatWorkerCatalog.Host(
            typeof(CloudCursorWorker),
            typeof(StubWeights),
            typeof(StubAgents));
        var worker = SeatWorkerCatalog.Cloud(host);
        Assert.Equal("cloud", worker.Name);
    }

    [Fact]
    public void Run_uses_base_agent_and_writes_monitor_lines_and_done()
    {
        var agents = new StubAgents();
        var worker = new CloudCursorWorker(agents, new StubWeights());
        var outbox = Path.Combine(Path.GetTempPath(), "seat-worker-" + Guid.NewGuid().ToString("n") + ".txt");
        worker.Run(new SeatJob
        {
            Task = "FR",
            Repo = "SimonBarnett/bob-mcp",
            Number = "10",
            Prompt = "add the probe file",
            Shop = "#marchhare",
            OutboxPath = outbox,
            ApiKey = "test-key",
        });
        Assert.Equal("composer-2.5", agents.Seen!.Model);
        Assert.Equal(new[] { "bob-mcp" }, agents.Seen.McpServers.Select(s => s.Name).ToArray());
        Assert.Equal("https://bob-mcp.ntsa.uk/mcp", agents.Seen.McpServers[0].Url);
        var text = File.ReadAllText(outbox);
        Assert.Contains("PRIVMSG #marchhare :cloud: status RUNNING", text);
        Assert.Contains("PRIVMSG #marchhare :cloud: editing docs/cloud-weekly-probe.txt", text);
        Assert.Contains("PRIVMSG #marchhare :DONE FR SimonBarnett/bob-mcp#10 https://github.com/SimonBarnett/bob-mcp/pull/11", text);
        Assert.DoesNotContain("test-key", text);
    }

    [Fact]
    public void Missing_key_is_a_nack_and_does_not_launch()
    {
        var agents = new StubAgents();
        var worker = new CloudCursorWorker(agents, new StubWeights());
        var outbox = Path.Combine(Path.GetTempPath(), "seat-worker-" + Guid.NewGuid().ToString("n") + ".txt");
        worker.Run(new SeatJob
        {
            Task = "FR",
            Repo = "SimonBarnett/bob-mcp",
            Number = "10",
            Prompt = "x",
            Shop = "#marchhare",
            OutboxPath = outbox,
            ApiKey = "",
        });
        Assert.Null(agents.Seen);
        var text = File.ReadAllText(outbox);
        Assert.Contains("NACK FR SimonBarnett/bob-mcp#10", text);
        Assert.Contains("reason=no_cloud_key", text);
    }
}
