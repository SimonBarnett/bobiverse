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
    Task ConnectAsync(string host, int port, TimeSpan connectTimeout, TimeSpan tlsTimeout, CancellationToken ct);

    Task WriteLineAsync(string line, CancellationToken ct);

    Task<(IrcReadResult Result, string? Line)> ReadLineAsync(TimeSpan timeout, CancellationToken ct);
}