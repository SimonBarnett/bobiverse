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

    public IEnumerable<CloudSnapshot> Watch(string agentId, string apiKey)
    {
        yield return new CloudSnapshot
        {
            AgentId = agentId,
            Code = 200,
            Events = new[] { "thinking looking at the queue" },
        };
        yield return Poll(agentId, apiKey);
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
        Assert.Contains("PRIVMSG #marchhare :status RUNNING", text);
        Assert.Contains("PRIVMSG #marchhare :thinking looking at the queue", text);
        Assert.Contains("PRIVMSG #marchhare :editing docs/cloud-weekly-probe.txt", text);
        Assert.Contains("PRIVMSG #marchhare :DONE FR SimonBarnett/bob-mcp#10 https://github.com/SimonBarnett/bob-mcp/pull/11", text);
        Assert.DoesNotContain("test-key", text);
    }

    [Fact]
    public void Repeated_shop_lines_are_shown_once()
    {
        var talk = new CloudCursorWorker.ShopTalk();
        var shown = new List<string>();
        foreach (var line in new[]
        {
            "tool read_file running",
            "tool read_file running",
            "tool read_file completed",
            "tool read_file completed",
            "thinking I",
            "thinking need",
            "thinking to.",
        })
            shown.AddRange(talk.Push(line));
        Assert.Equal(new[] { "thinking I need to." }, shown);
    }

    [Fact]
    public void Thinking_words_stay_together_until_a_sentence()
    {
        var lines = HttpCloudAgents.SpokenLines("thinking", new[] { "The", " opening", " a pull request.", " Next" });
        Assert.Equal(new[] { "thinking The opening a pull request." }, lines);
        var stuck = HttpCloudAgents.SpokenLines("thinking", new[] { "I", "need", "to." });
        Assert.Equal(new[] { "thinking I need to." }, stuck);
        Assert.Equal(
            "https://github.com/SimonBarnett/hours-mcp/pull/59",
            HttpCloudAgents.PullUrl("Reviewed [PR](https://github.com/SimonBarnett/hours-mcp/pull/59) against `main`"));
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

    [Fact]
    public void Http_error_is_giveup_with_the_status_code()
    {
        var worker = new CloudCursorWorker(new ErrorAgents(), new StubWeights());
        var outbox = Path.Combine(Path.GetTempPath(), "seat-worker-" + Guid.NewGuid().ToString("n") + ".txt");
        worker.Run(new SeatJob
        {
            Task = "FR",
            Repo = "SimonBarnett/bob-mcp",
            Number = "10",
            Prompt = "x",
            Shop = "#marchhare",
            OutboxPath = outbox,
            ApiKey = "test-key",
        });
        var text = File.ReadAllText(outbox);
        Assert.Contains("GIVEUP FR SimonBarnett/bob-mcp#10 reason=http-403", text);
    }

    [Theory]
    [InlineData("""{"error":{"code":"usage_limit_exceeded","message":"prepaid balance used up"}}""", "usage_limit_exceeded")]
    [InlineData("""{"error":{"code":"validation_error","message":"cannot verify branch main"}}""", "validation_error")]
    [InlineData("not-json", "")]
    public void ApiErrorCode_reads_nested_error_code_not_body(string json, string expected)
    {
        Assert.Equal(expected, HttpCloudAgents.ApiErrorCode(json));
    }

    [Fact]
    public void Http_error_includes_api_error_code_in_giveup_reason()
    {
        var worker = new CloudCursorWorker(new ErrorAgentsWithCode(), new StubWeights());
        var outbox = Path.Combine(Path.GetTempPath(), "seat-worker-" + Guid.NewGuid().ToString("n") + ".txt");
        worker.Run(new SeatJob
        {
            Task = "FR",
            Repo = "SimonBarnett/bob-mcp",
            Number = "10",
            Prompt = "x",
            Shop = "#flamingo",
            OutboxPath = outbox,
            ApiKey = "test-key",
        });
        var text = File.ReadAllText(outbox);
        Assert.Contains("GIVEUP FR SimonBarnett/bob-mcp#10 reason=http-400:usage_limit_exceeded", text);
        Assert.DoesNotContain("prepaid", text, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void HttpGiveUpReason_colon_survives_giveup_sanitizer()
    {
        Assert.Equal("http-400:validation_error", CloudCursorWorker.HttpGiveUpReason(400, "validation_error"));
    }

    [Fact]
    public void Finished_run_without_pull_is_still_done_on_2xx()
    {
        var worker = new CloudCursorWorker(new FinishedNoPrAgents(), new StubWeights());
        var outbox = Path.Combine(Path.GetTempPath(), "seat-worker-" + Guid.NewGuid().ToString("n") + ".txt");
        worker.Run(new SeatJob
        {
            Task = "MRB",
            Repo = "SimonBarnett/bobiverse",
            Number = "14497",
            Prompt = "x",
            Shop = "#marchhare",
            OutboxPath = outbox,
            ApiKey = "test-key",
        });
        var text = File.ReadAllText(outbox);
        Assert.Contains("DONE MRB SimonBarnett/bobiverse#14497", text);
        Assert.DoesNotContain("GIVEUP", text);
    }

    [Fact]
    public void Finished_run_pr_wins_over_a_later_cancel()
    {
        var agent = new CloudSnapshot { AgentId = "bc", Status = "IDLE", Code = 200 };
        var json = """{"items":[{"id":"run-1","status":"FINISHED","git":{"branches":[{"prUrl":"https://github.com/SimonBarnett/bobiverse/pull/14503"}]}},{"id":"run-2","status":"CANCELLED","git":{"branches":[{"prUrl":"https://github.com/SimonBarnett/bobiverse/pull/14503"}]}}]}""";
        var snap = HttpCloudAgents.ApplyRuns(agent, json);
        Assert.Equal("FINISHED", snap.Status);
        Assert.Equal("https://github.com/SimonBarnett/bobiverse/pull/14503", snap.PrUrl);
    }
}

public sealed class ErrorAgentsWithCode : ICloudAgents
{
    public CloudSnapshot Launch(CloudLaunch launch, string apiKey) =>
        new() { Code = 400, Status = "HTTP", ErrorCode = "usage_limit_exceeded", AgentId = "" };

    public CloudSnapshot Poll(string agentId, string apiKey) =>
        new() { Code = 400, Status = "HTTP", AgentId = agentId };

    public IEnumerable<CloudSnapshot> Watch(string agentId, string apiKey)
    {
        yield return Poll(agentId, apiKey);
    }
}

public sealed class ErrorAgents : ICloudAgents
{
    public CloudSnapshot Launch(CloudLaunch launch, string apiKey) =>
        new() { Code = 403, Status = "HTTP", AgentId = "bc-denied" };

    public CloudSnapshot Poll(string agentId, string apiKey) =>
        new() { Code = 403, Status = "HTTP", AgentId = agentId };

    public IEnumerable<CloudSnapshot> Watch(string agentId, string apiKey)
    {
        yield return Poll(agentId, apiKey);
    }
}

public sealed class FinishedNoPrAgents : ICloudAgents
{
    public CloudSnapshot Launch(CloudLaunch launch, string apiKey) =>
        new() { AgentId = "bc-empty", Status = "RUNNING", Code = 200 };

    public CloudSnapshot Poll(string agentId, string apiKey) =>
        new() { AgentId = agentId, Status = "FINISHED", Code = 200, PrUrl = "" };

    public IEnumerable<CloudSnapshot> Watch(string agentId, string apiKey)
    {
        yield return Poll(agentId, apiKey);
    }
}
