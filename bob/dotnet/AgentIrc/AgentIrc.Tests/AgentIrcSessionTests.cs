using System.Text;
using Bobiverse.AgentIrc.Inbound;

namespace Bobiverse.AgentIrc.Tests;

[Trait("Fr", "9974")]
public sealed class AgentIrcSessionTests
{
    [Fact]
    public void Default_wss_uri_is_wsirc_port_443()
    {
        var opt = new AgentIrcSessionOptions();
        Assert.Equal(AgentIrcDefaults.WssUri, opt.WssUri.ToString());
        Assert.Equal(443, opt.WssUri.Port);
        Assert.Equal(Uri.UriSchemeWss, opt.WssUri.Scheme);
    }

    [Fact]
    public async Task Join_callback_channels_only()
    {
        var fake = new FakeIrcWebSocket();
        fake.EnqueueServerFrame(":ergo 001 seat :Welcome");
        fake.EnqueueServerFrame(":seat!u@h JOIN #a");
        fake.EnqueueServerFrame(":seat!u@h JOIN #b");

        var opt = new AgentIrcSessionOptions { Nick = "seat" };
        await using var session = new AgentIrcSession(opt, fake);
        session.JoinChannelProvider = () => new[] { "#a", "#b" };
        await session.ConnectWithRetriesAsync();

        var joinLines = fake.SentFrames.Where(f => f.StartsWith("JOIN ", StringComparison.Ordinal)).ToList();
        Assert.Equal(2, joinLines.Count);
        Assert.Contains("JOIN #a", joinLines);
        Assert.Contains("JOIN #b", joinLines);
        Assert.DoesNotContain(joinLines, j => j.Contains("#marchhare", StringComparison.Ordinal));
        Assert.True(session.IsJoined);
        Assert.True(session.CanStartCli);
    }

    [Fact]
    public async Task Empty_join_list_refuses_connect()
    {
        var fake = new FakeIrcWebSocket();
        var opt = new AgentIrcSessionOptions { Nick = "seat" };
        await using var session = new AgentIrcSession(opt, fake);
        session.JoinChannelProvider = () => Array.Empty<string>();
        await Assert.ThrowsAsync<InvalidOperationException>(() => session.ConnectWithRetriesAsync());
        Assert.False(session.CanStartCli);
    }

    [Fact]
    public async Task Send_api_emits_privmsg_on_wire()
    {
        var fake = new FakeIrcWebSocket();
        fake.EnqueueServerFrame(":ergo 001 bot :Welcome");
        fake.EnqueueServerFrame(":bot!u@h JOIN #chan");

        var opt = new AgentIrcSessionOptions { Nick = "bot" };
        await using var session = new AgentIrcSession(opt, fake);
        session.JoinChannelProvider = () => new[] { "#chan" };
        await session.ConnectWithRetriesAsync();

        await session.SendAsync("#chan", "hello");
        Assert.Contains(fake.SentFrames, f => f == "PRIVMSG #chan :hello");
    }

    [Fact]
    public void Gate_refuses_cli_before_join()
    {
        var opt = new AgentIrcSessionOptions { Nick = "seat" };
        var session = new AgentIrcSession(opt, new FakeIrcWebSocket());
        session.JoinChannelProvider = () => new[] { "#a" };
        Assert.Throws<AgentIrcNotJoinedException>(() => session.EnsureReadyForCliStart());
    }

    [Fact]
    public void Inbound_frame_raises_privmsg_event()
    {
        var opt = new AgentIrcSessionOptions { Nick = "seat" };
        var session = new AgentIrcSession(opt, new FakeIrcWebSocket());
        AgentIrcInboundMessage? caught = null;
        session.InboundMessage += (_, m) => caught = m;
        Assert.True(session.TryHandleInboundFrame(":j!u@h PRIVMSG #x :hello"));
        Assert.NotNull(caught);
        Assert.Equal("hello", caught!.Payload);
    }

    [Fact]
    public async Task Framing_round_trip_nick_join_privmsg()
    {
        var fake = new FakeIrcWebSocket();
        fake.EnqueueServerFrame(":ergo 001 t :Welcome");
        fake.EnqueueServerFrame(":t!u@h JOIN #z");

        var opt = new AgentIrcSessionOptions { Nick = "t", Password = "FAKE_NOT_SECRET" };
        await using var session = new AgentIrcSession(opt, fake);
        session.JoinChannelProvider = () => new[] { "#z" };
        await session.ConnectWithRetriesAsync();
        await session.SendAsync("#z", "ping");

        Assert.Contains(fake.SentFrames, f => f.StartsWith("PASS ", StringComparison.Ordinal));
        Assert.Equal("PASS <redacted>", AgentIrcWire.RedactForLog(fake.SentFrames[0]));
        Assert.Contains(fake.SentFrames, f => f == "NICK t");
        Assert.Contains(fake.SentFrames, f => f.StartsWith("USER ", StringComparison.Ordinal));
        Assert.Contains(fake.SentFrames, f => f == "JOIN #z");
        Assert.Contains(fake.SentFrames, f => f == "PRIVMSG #z :ping");
    }

    [Fact]
    public void Append_outbox_writes_utf8_line()
    {
        var path = Path.Combine(Path.GetTempPath(), $"agentirc-out-{Guid.NewGuid():N}.txt");
        try
        {
            var opt = new AgentIrcSessionOptions();
            var session = new AgentIrcSession(opt, new FakeIrcWebSocket());
            session.AppendOutbox(path, "PRIVMSG #x :hi");
            var bytes = File.ReadAllBytes(path);
            Assert.Equal(Encoding.UTF8.GetBytes("PRIVMSG #x :hi" + Environment.NewLine), bytes);
        }
        finally
        {
            if (File.Exists(path))
            {
                File.Delete(path);
            }
        }
    }
}