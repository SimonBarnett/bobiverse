// FR #9977: queue listen matches while CLI busy; flush on AgentIRC NotBusy (#9976).
using Bobiverse.AgentIrc;
using Bobiverse.AgentIrc.Inbound;
using Bobiverse.AgentIrc.Listen;

namespace Bobiverse.WorkerNet;

internal sealed class WorkerListenBusyRelay : IDisposable
{
    private readonly ListenStdinRelay _inner;
    private readonly AgentIrcCliBusyTracker _busy;
    private readonly object _gate = new();
    private readonly List<AgentIrcInboundMessage> _pending = new();

    internal WorkerListenBusyRelay(ListenStdinRelay inner, AgentIrcCliBusyTracker busy)
    {
        _inner = inner ?? throw new ArgumentNullException(nameof(inner));
        _busy = busy ?? throw new ArgumentNullException(nameof(busy));
        _busy.NotBusy += FlushQueued;
    }

    internal int PendingCount
    {
        get
        {
            lock (_gate)
            {
                return _pending.Count;
            }
        }
    }

    public void HandleInbound(AgentIrcInboundMessage message)
    {
        ArgumentNullException.ThrowIfNull(message);
        if (_busy.IsBusy)
        {
            lock (_gate)
            {
                if (_busy.IsBusy)
                {
                    _pending.Add(message);
                    return;
                }
            }
        }

        _inner.HandleInbound(message);
    }

    internal void FlushQueued()
    {
        List<AgentIrcInboundMessage> batch;
        lock (_gate)
        {
            if (_pending.Count == 0)
            {
                return;
            }

            batch = _pending.ToList();
            _pending.Clear();
        }

        foreach (var msg in batch)
        {
            _inner.HandleInbound(msg);
        }
    }

    public void Dispose()
    {
        _busy.NotBusy -= FlushQueued;
    }
}