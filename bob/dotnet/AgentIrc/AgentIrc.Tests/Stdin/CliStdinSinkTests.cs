using System.Text;
using Bobiverse.AgentIrc.Inbound;
using Bobiverse.AgentIrc.Listen;
using Bobiverse.AgentIrc.Stdin;

namespace Bobiverse.AgentIrc.Tests.Stdin;

[Trait("Category", "Stdin")]
[Trait("Fr", "9975")]
public sealed class CliStdinSinkTests
{
    [Fact]
    public void Sanitize_strips_control_chars()
    {
        var clean = CliStdinSink.SanitizePayload("a\rb\nc\0d");
        Assert.Equal("abcd", clean);
    }

    [Fact]
    public void Relay_forwards_matching_payload_only()
    {
        var sb = new StringBuilder();
        using var writer = new StringWriter(sb);
        using var sink = new CliStdinSink(writer);
        var matcher = new ListenMatcher(new[] { new ListenRule(1, "^ping$") });
        var relay = new ListenStdinRelay(matcher, sink, "seat");

        relay.HandleInbound(new AgentIrcInboundMessage(AgentIrcInboundKind.Privmsg, "other", "#chan", "ping"));
        relay.HandleInbound(new AgentIrcInboundMessage(AgentIrcInboundKind.Privmsg, "seat", "#chan", "ping"));
        relay.HandleInbound(new AgentIrcInboundMessage(AgentIrcInboundKind.Privmsg, "other", "#chan", "\x01VERSION\x01"));

        Assert.Equal("ping" + Environment.NewLine, sb.ToString());
    }

    [Fact]
    public void Relay_forwards_matching_notice_payload()
    {
        var sb = new StringBuilder();
        using var writer = new StringWriter(sb);
        using var sink = new CliStdinSink(writer);
        var matcher = new ListenMatcher(new[] { new ListenRule(1, "^note$") });
        var relay = new ListenStdinRelay(matcher, sink, "seat");

        relay.HandleInbound(new AgentIrcInboundMessage(AgentIrcInboundKind.Notice, "server", "seat", "note"));

        Assert.Equal("note" + Environment.NewLine, sb.ToString());
    }

    [Fact]
    public void Closed_sink_does_not_throw_on_write()
    {
        var writer = new StringWriter();
        var sink = new CliStdinSink(writer);
        sink.Dispose();
        sink.WritePayloadLine("after");
        Assert.True(sink.IsClosed);
    }
}