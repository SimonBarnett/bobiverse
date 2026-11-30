namespace Bobiverse.AgentIrc.Inbound;

public enum AgentIrcInboundKind
{
    Privmsg,
    Notice,
}

public sealed record AgentIrcInboundMessage(
    AgentIrcInboundKind Kind,
    string SenderNick,
    string Target,
    string Payload);