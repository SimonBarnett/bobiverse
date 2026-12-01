using System.Collections.Concurrent;

namespace Bobiverse.AircServiceNet.Irc;

public sealed class FakeIrcTransport : IIrcTransport
{
    public IrcTransportKind Kind { get; init; } = IrcTransportKind.Tls;

    public string? LastConnectUrl { get; private set; }

    private readonly ConcurrentQueue<string> _inbox = new();
    private readonly List<string> _sent = new();
    private readonly object _gate = new();
    private bool _connected;

    public IReadOnlyList<string> Sent
    {
        get
        {
            lock (_gate)
            {
                return _sent.ToList();
            }
        }
    }

    public void EnqueueServerLine(string line) => _inbox.Enqueue(line);

    public Task ConnectAsync(
        IrcTransportTarget target,
        TimeSpan connectTimeout,
        TimeSpan tlsTimeout,
        bool tlsInsecure,
        CancellationToken ct)
    {
        _ = connectTimeout;
        _ = tlsTimeout;
        _ = tlsInsecure;
        ct.ThrowIfCancellationRequested();
        LastConnectUrl = target.Kind == IrcTransportKind.Wss ? target.HostOrUrl : null;
        _connected = true;
        return Task.CompletedTask;
    }

    public Task WriteLineAsync(string line, CancellationToken ct)
    {
        ct.ThrowIfCancellationRequested();
        if (!_connected)
        {
            throw new InvalidOperationException("fake transport not connected");
        }

        lock (_gate)
        {
            _sent.Add(line);
        }

        return Task.CompletedTask;
    }

    public async Task<(IrcReadResult Result, string? Line)> ReadLineAsync(TimeSpan timeout, CancellationToken ct)
    {
        var deadline = DateTime.UtcNow + timeout;
        while (DateTime.UtcNow < deadline)
        {
            ct.ThrowIfCancellationRequested();
            if (_inbox.TryDequeue(out var line))
            {
                return (IrcReadResult.Line, line);
            }

            await Task.Delay(5, ct).ConfigureAwait(false);
        }

        return (IrcReadResult.Timeout, null);
    }

    public ValueTask DisposeAsync()
    {
        _connected = false;
        return ValueTask.CompletedTask;
    }
}