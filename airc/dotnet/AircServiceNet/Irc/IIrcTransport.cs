namespace Bobiverse.AircServiceNet.Irc;

public enum IrcReadResult
{
    Line,
    Eof,
    Error,
    Cancelled,
    Timeout,
}

public interface IIrcTransport : IAsyncDisposable
{
    IrcTransportKind Kind { get; }

    Task ConnectAsync(
        IrcTransportTarget target,
        TimeSpan connectTimeout,
        TimeSpan tlsTimeout,
        bool tlsInsecure,
        CancellationToken ct);

    Task WriteLineAsync(string line, CancellationToken ct);

    Task<(IrcReadResult Result, string? Line)> ReadLineAsync(TimeSpan timeout, CancellationToken ct);
}