namespace Bobiverse.AircServiceNet.Irc;

public enum IrcTransportKind
{
    Tls,
    Wss,
}

public sealed record IrcTransportTarget(IrcTransportKind Kind, string HostOrUrl, int Port);