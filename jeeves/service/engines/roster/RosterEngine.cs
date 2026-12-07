using Jeeves.Contracts;

namespace Jeeves.Engine.Roster;

public sealed class RosterEngine : IRosterEngine
{
    static readonly HashSet<string> CoreUnregisterChannels = new(StringComparer.OrdinalIgnoreCase)
    {
        "#bobiverse",
        "#wonderland",
    };

    readonly HashSet<string> _opped = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _registered = new(StringComparer.OrdinalIgnoreCase) { "#bobiverse" };
    readonly HashSet<string> _tombstone = new(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string, DateTime> _pending = new(StringComparer.OrdinalIgnoreCase);
    readonly List<string> _machines = new() { "flamingo", "marchhare", "redqueen" };
    public List<string> SentLines { get; } = new();
    public IReadOnlyList<string> Sent => SentLines;
    public int MachineCount => _machines.Count;
    public string MachineIds => string.Join(",", _machines);
    public DateTime? RefreshedAt { get; private set; }
    public string SelfNick { get; init; } = "Jeeves";

    public string Refresh()
    {
        RefreshedAt = DateTime.UtcNow;
        SentLines.Add("ChanServ LIST");
        return "roster: " + MachineCount;
    }

    public int Replan(string? channel)
    {
        var targets = channel is null ? _registered.Where(c => !_tombstone.Contains(c)).ToArray() : new[] { channel };
        var n = 0;
        foreach (var chan in targets)
        {
            SentLines.Add("NAMES " + chan);
            if (!_opped.Contains(chan))
            {
                SentLines.Add($"MODE {chan} +o {SelfNick}");
            }
            foreach (var machine in _machines)
            {
                SentLines.Add($"MODE {chan} +h bob-{machine}");
                SentLines.Add($"MODE {chan} +o bob-{machine}");
                n += 2;
            }
        }
        return n;
    }

    public string Register(string target)
    {
        var chan = Chan(target);
        SentLines.Add("ChanServ REGISTER " + chan);
        _registered.Add(chan);
        _tombstone.Remove(chan);
        if (!_machines.Contains(MachineOf(target)))
        {
            _machines.Add(MachineOf(target));
        }
        return "ACK registered " + chan;
    }

    public string Unregister(string target, bool confirm, bool dryRun, DateTime utc)
    {
        var chan = Chan(target);
        if (CoreUnregisterChannels.Contains(chan))
        {
            return "unregister: refused core " + chan;
        }
        var consoles = _machines.Select(m => m + "_console").ToArray();
        if (dryRun)
        {
            return "dry-run " + chan + " consoles " + (consoles.Length == 0 ? "none seen" : string.Join(",", consoles));
        }
        var pending = _pending.TryGetValue(chan, out var at) && utc - at <= TimeSpan.FromSeconds(60);
        if (!confirm && !pending)
        {
            _pending[chan] = utc;
            return "plan " + chan + " repeat or confirm";
        }
        SentLines.Add("ChanServ UNREGISTER " + chan);
        SentLines.Add("PART " + chan);
        _registered.Remove(chan);
        _tombstone.Add(chan);
        _pending.Remove(chan);
        _machines.RemoveAll(m => Chan(m).Equals(chan, StringComparison.OrdinalIgnoreCase));
        return "UNREGISTERED " + chan;
    }

    public bool IsOpped(string channel) => _opped.Contains(channel);

    public void OnNames(string channel, IReadOnlyList<string> prefixedNicks, bool includesSelf)
    {
        if (!includesSelf)
        {
            return;
        }
        var self = prefixedNicks.FirstOrDefault(n => n.TrimStart('@', '+', '%').Equals(SelfNick, StringComparison.OrdinalIgnoreCase));
        if (self is null)
        {
            return;
        }
        if (self.StartsWith('@')) _opped.Add(channel);
        else _opped.Remove(channel);
    }

    public void OnMode(string channel, string mode, string nick)
    {
        if (!nick.Equals(SelfNick, StringComparison.OrdinalIgnoreCase)) return;
        if (mode == "-o") _opped.Remove(channel);
        if (mode == "+o") _opped.Add(channel);
    }

    public int? SecondsSinceRefresh(DateTime utc) =>
        RefreshedAt is DateTime at ? (int)(utc - at).TotalSeconds : null;

    public static string Chan(string target) =>
        target.StartsWith('#') ? target : "#" + target;

    static string MachineOf(string target) =>
        target.TrimStart('#');
}
