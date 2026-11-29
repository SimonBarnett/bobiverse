using System.Collections.Concurrent;

namespace Bobiverse.AgentIrc;

/// <summary>In-memory WebSocket for unit tests (FR #9974).</summary>
internal sealed class FakeIrcWebSocket : IIrcWebSocket
{
    private readonly ConcurrentQueue<string> _inbox = new();
    private readonly List<string> _sent = new();
    private readonly object _gate = new();
    private bool _open;

    public IReadOnlyList<string> SentFrames
    {
        get { lock (_gate) { return _sent.ToList(); } }
    }

    public void EnqueueServerFrame(string ircLine) => _inbox.Enqueue(ircLine);

    public bool IsOpen => _open;

    public Task ConnectAsync(Uri uri, CancellationToken cancellationToken)
    {
        _ = uri;
        _ = cancellationToken;
        _open = true;
        return Task.CompletedTask;
    }

    public Task SendTextAsync(string ircLine, CancellationToken cancellationToken)
    {
        _ = cancellationToken;
        if (!_open)
        {
            throw new InvalidOperationException("fake ws not open");
        }

        lock (_gate)
        {
            _sent.Add(ircLine);
        }

        return Task.CompletedTask;
    }

    public Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
    {
        _ = cancellationToken;
        if (_inbox.TryDequeue(out var line))
        {
            return Task.FromResult<string?>(line);
        }

        return Task.FromResult<string?>(null);
    }

    public ValueTask DisposeAsync()
    {
        _open = false;
        return ValueTask.CompletedTask;
    }
}