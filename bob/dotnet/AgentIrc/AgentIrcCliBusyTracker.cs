namespace Bobiverse.AgentIrc;

/// <summary>
/// Marker-driven CLI busy state. Raises <see cref="NotBusy"/> on busy→not-busy edges and
/// once per minute while still not busy (FR #9976).
/// </summary>
public sealed class AgentIrcCliBusyTracker : IDisposable
{
    private readonly AgentIrcBusyMarkers _markers;
    private readonly TimeProvider _timeProvider;
    private readonly TimeSpan _heartbeatInterval;
    private readonly object _gate = new();
    private bool _busy = true;
    private ITimer? _heartbeatTimer;

    public AgentIrcCliBusyTracker(
        AgentIrcBusyMarkers? markers = null,
        TimeProvider? timeProvider = null,
        TimeSpan? heartbeatInterval = null)
    {
        _markers = markers ?? new AgentIrcBusyMarkers();
        _timeProvider = timeProvider ?? TimeProvider.System;
        _heartbeatInterval = heartbeatInterval ?? TimeSpan.FromMinutes(1);
    }

    /// <summary>Primary busy detection is marker-driven; heartbeat only repeats NotBusy while idle.</summary>
    public bool IsBusy
    {
        get
        {
            lock (_gate)
            {
                return _busy;
            }
        }
    }

    public event Action? NotBusy;

    public void ProcessStreamLine(string? line)
    {
        if (string.IsNullOrWhiteSpace(line))
        {
            return;
        }

        lock (_gate)
        {
            // Not-busy before busy: default busy marker "busy:" is a substring of "not-busy:".
            if (_markers.IsNotBusyLine(line))
            {
                EnterNotBusyLocked(raiseEdge: _busy);
                return;
            }

            if (_markers.IsBusyLine(line))
            {
                EnterBusyLocked();
            }
        }
    }

    private void EnterBusyLocked()
    {
        _busy = true;
        StopHeartbeatLocked();
    }

    private void EnterNotBusyLocked(bool raiseEdge)
    {
        _busy = false;
        if (raiseEdge)
        {
            RaiseNotBusy();
        }

        RestartHeartbeatLocked();
    }

    private void RestartHeartbeatLocked()
    {
        StopHeartbeatLocked();
        _heartbeatTimer = _timeProvider.CreateTimer(
            static state =>
            {
                var self = (AgentIrcCliBusyTracker)state!;
                self.OnHeartbeat();
            },
            this,
            _heartbeatInterval,
            Timeout.InfiniteTimeSpan);
    }

    private void OnHeartbeat()
    {
        lock (_gate)
        {
            if (_busy)
            {
                return;
            }

            RaiseNotBusy();
            RestartHeartbeatLocked();
        }
    }

    private void StopHeartbeatLocked()
    {
        _heartbeatTimer?.Dispose();
        _heartbeatTimer = null;
    }

    private void RaiseNotBusy()
    {
        NotBusy?.Invoke();
    }

    public void Dispose()
    {
        lock (_gate)
        {
            StopHeartbeatLocked();
        }
    }
}