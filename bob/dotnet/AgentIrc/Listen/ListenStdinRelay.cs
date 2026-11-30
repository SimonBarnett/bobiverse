using Bobiverse.AgentIrc.Inbound;
using Bobiverse.AgentIrc.Stdin;

namespace Bobiverse.AgentIrc.Listen;

/// <summary>Forwards matching PRIVMSG/NOTICE payloads to CLI stdin (not FROM lines).</summary>
public sealed class ListenStdinRelay
{
    private readonly ListenMatcher _matcher;
    private readonly CliStdinSink _sink;
    private readonly string _liveNick;

    public ListenStdinRelay(ListenMatcher matcher, CliStdinSink sink, string liveNick)
    {
        _matcher = matcher ?? throw new ArgumentNullException(nameof(matcher));
        _sink = sink ?? throw new ArgumentNullException(nameof(sink));
        _liveNick = liveNick ?? string.Empty;
    }

    public void HandleInbound(AgentIrcInboundMessage message)
    {
        ArgumentNullException.ThrowIfNull(message);
        if (message.Payload.Length > 0 && message.Payload[0] == '\x01')
        {
            return;
        }

        if (string.Equals(message.SenderNick, _liveNick, StringComparison.OrdinalIgnoreCase))
        {
            return;
        }

        if (!_matcher.Matches(message.Payload, _liveNick))
        {
            return;
        }

        _sink.WritePayloadLine(message.Payload);
    }

    public void HandleWireLine(string line)
    {
        if (!IrcInboundParser.TryParse(line, out var msg) || msg is null)
        {
            return;
        }

        HandleInbound(msg);
    }
}