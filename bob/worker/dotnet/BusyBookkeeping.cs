// FR #9805: minimal busy parity for outbox drain + program !bored.
namespace Bobiverse.WorkerNet;

internal sealed class BusyBookkeeping
{
    private readonly Action<string> _log;
    private bool _ackOpen;
    private string? _ackJobKey;
    private readonly HashSet<string> _finished = new(StringComparer.OrdinalIgnoreCase);

    internal BusyBookkeeping(Action<string>? log = null) =>
        _log = log ?? (_ => { });

    internal bool AckOpen => _ackOpen;
    internal string? AckJobKey => _ackJobKey;
    internal bool BlocksProgramBored => _ackOpen;

    internal string? AckRefuseReason(string payload)
    {
        if (!OutboxWire.IsAck(payload))
        {
            return null;
        }

        var job = OutboxWire.JobKey(payload);
        if (job is not null && _finished.Contains(job))
        {
            return "finished-job ACK replay";
        }

        if (job is not null && _ackOpen && string.Equals(_ackJobKey, job, StringComparison.OrdinalIgnoreCase))
        {
            return "duplicate ACK";
        }

        if (job is not null && _ackOpen && _ackJobKey is not null
            && !string.Equals(_ackJobKey, job, StringComparison.OrdinalIgnoreCase))
        {
            return $"busy holding {_ackJobKey}";
        }

        return null;
    }

    internal bool ShouldForward(string payload) => AckRefuseReason(payload) is null;

    internal void OnPayload(string payload)
    {
        var p = (payload ?? "").Trim();
        if (OutboxWire.IsAck(p))
        {
            var job = OutboxWire.JobKey(p);
            if (job is not null && _finished.Contains(job))
            {
                _log($"bored: ignore stale ACK for {job} (already terminal)");
                return;
            }

            _ackOpen = true;
            _ackJobKey = job;
            return;
        }

        if (OutboxWire.IsDone(p) || OutboxWire.IsFree(p))
        {
            var job = OutboxWire.JobKey(p);
            if (job is not null)
            {
                _finished.Add(job);
            }

            if (_ackOpen && job is not null && _ackJobKey is not null
                && !string.Equals(job, _ackJobKey, StringComparison.OrdinalIgnoreCase))
            {
                _log($"bored: cross-job terminal for {job} while ACK open on {_ackJobKey}");
                return;
            }

            _ackOpen = false;
            _ackJobKey = null;
        }
    }
}