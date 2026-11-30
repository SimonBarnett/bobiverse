using Bobiverse.AgentIrc;
using Bobiverse.AgentIrc.Inbound;
using Bobiverse.AgentIrc.Listen;
using Bobiverse.AgentIrc.Stdin;
using Xunit;

namespace Bobiverse.WorkerNet.Tests;

[Trait("Fr", "9977")]
public sealed class AgentIrcCompositionTests
{
    [Fact]
    public void JoinChannels_returns_shop_hash_machine()
    {
        var ch = WorkerJoinChannels.ChannelsForWorkerSeat("marchhare-cloud2");
        Assert.Single(ch);
        Assert.Equal("#marchhare-cloud2", ch[0]);
    }

    [Fact]
    public void ArgvPassthrough_strips_host_flags()
    {
        var argv = new[]
        {
            "bob-worker-net.exe", "--mode", "agent", "--machine-id", "x", "--dry-run",
            "cursor-agent.cmd", "--trust", "--force",
        };
        var passthrough = AgentArgvPassthrough.StripHostReserved(argv);
        Assert.Equal(3, passthrough.Count);
        Assert.Equal("cursor-agent.cmd", passthrough[0]);
        Assert.Equal("--trust", passthrough[1]);
        Assert.Equal("--force", passthrough[2]);
    }

    [Fact]
    public async Task SendAsync_emits_privmsg_on_fake_socket()
    {
        var fake = new FakeIrcWebSocket();
        fake.EnqueueServerFrame(":ergo 001 seat :Welcome");
        fake.EnqueueServerFrame(":seat!u@h JOIN #z");
        var comp = WorkerAgentIrcComposition.Create("z", "seat", socket: fake, ownsSocket: false);
        await comp.Session.ConnectWithRetriesAsync();
        await comp.Session.SendAsync("#z", "ACK FR SimonBarnett/bobiverse#9977");
        Assert.Contains(fake.SentFrames, l => l.Contains("PRIVMSG #z", StringComparison.OrdinalIgnoreCase));
        await comp.Session.DisposeAsync();
    }

    [Fact]
    public void WorkerListenBusyRelay_flushes_on_not_busy_edge()
    {
        using var sw = new StringWriter();
        var sink = new CliStdinSink(sw);
        var rules = new ListenLoadResult { Rules = new[] { new ListenRule(1, "^hi$") } };
        var matcher = new ListenMatcher(rules.Rules);
        var inner = new ListenStdinRelay(matcher, sink, "seat");
        var tracker = new AgentIrcCliBusyTracker();
        using var relay = new WorkerListenBusyRelay(inner, tracker);
        tracker.ProcessStreamLine("busy:");
        relay.HandleInbound(new AgentIrcInboundMessage(AgentIrcInboundKind.Privmsg, "a", "#z", "hi"));
        Assert.Equal(1, relay.PendingCount);
        tracker.ProcessStreamLine("not-busy:");
        Assert.Contains("hi", sw.ToString(), StringComparison.Ordinal);
        Assert.Equal(0, relay.PendingCount);
    }

    [Fact]
    public void Composition_builds_redirected_stdin_startinfo()
    {
        var comp = WorkerAgentIrcComposition.Create("m", "n");
        comp.Session.JoinChannelProvider = () => WorkerJoinChannels.ChannelsForWorkerSeat("m");
        var fake = new FakeIrcWebSocket();
        fake.EnqueueServerFrame(":ergo 001 n :Welcome");
        fake.EnqueueServerFrame(":n!u@h JOIN #m");
        var session = new AgentIrcSession(new AgentIrcSessionOptions { Nick = "n" }, fake, ownsSocket: false);
        session.JoinChannelProvider = () => WorkerJoinChannels.ChannelsForWorkerSeat("m");
        session.ConnectWithRetriesAsync().GetAwaiter().GetResult();
        comp.CliHost.Session = session;
        var psi = comp.BuildCliProcessStartInfo(
            "cmd.exe",
            new[] { "bob-worker-net.exe", "--mode", "agent", "/c", "exit", "0" });
        Assert.True(psi.RedirectStandardInput);
        Assert.Contains("/c", psi.Arguments);
        Assert.DoesNotContain("--mode", psi.Arguments);
        session.DisposeAsync().AsTask().GetAwaiter().GetResult();
    }
}