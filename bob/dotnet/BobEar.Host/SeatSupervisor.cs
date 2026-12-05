namespace BobEar.Host;

public sealed class SeatSlot
{
    public string Nick { get; init; } = "";
    public string Type { get; init; } = "";
    public bool Ack { get; set; }
    public string Job { get; set; } = "";
    public DateTime? NextBored { get; set; }
    public bool Sent { get; set; }
}

public sealed class SeatSupervisor
{
    public List<string> Bored { get; } = new();
    public List<string> Started { get; } = new();
    public HashSet<string> BlockedJobs { get; } = new(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string, SeatSlot> _slots = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _drained = new(StringComparer.OrdinalIgnoreCase);

    public static string NextNick(string machine, string type, IEnumerable<string> live)
    {
        var prefix = machine + "-" + type;
        var used = new HashSet<int>();
        foreach (var nick in live)
        {
            if (nick.Contains("-cloud", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            if (!nick.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            if (int.TryParse(nick[prefix.Length..], out var index))
            {
                used.Add(index);
            }
        }
        var next = 1;
        while (used.Contains(next))
        {
            next++;
        }
        return prefix + next;
    }

    public static IReadOnlyList<string> Highest(IEnumerable<string> live, string machine, string type, int keep)
    {
        var prefix = machine + "-" + type;
        var mine = live
            .Where(nick => nick.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            .Where(nick => !nick.Contains("-cloud", StringComparison.OrdinalIgnoreCase))
            .Select(nick => (nick, index: int.TryParse(nick[prefix.Length..], out var n) ? n : 0))
            .OrderByDescending(row => row.index)
            .Select(row => row.nick)
            .ToList();
        if (mine.Count <= keep)
        {
            return Array.Empty<string>();
        }
        return mine.Take(mine.Count - keep).ToList();
    }

    public void Ready(string nick, DateTime utc)
    {
        var slot = Slot(nick);
        if (slot.Ack)
        {
            return;
        }
        Say(slot, utc, reset: true);
    }

    public void Ack(string nick, string job)
    {
        var slot = Slot(nick);
        slot.Ack = true;
        slot.Job = job;
    }

    public void Finish(string nick, bool reachedChannel, DateTime utc)
    {
        var slot = Slot(nick);
        if (!reachedChannel)
        {
            return;
        }
        slot.Ack = false;
        slot.Job = "";
        Say(slot, utc, reset: true);
    }

    public void Tick(DateTime utc)
    {
        foreach (var slot in _slots.Values)
        {
            if (slot.Ack || slot.NextBored is null || utc < slot.NextBored)
            {
                continue;
            }
            Say(slot, utc, reset: false);
        }
    }

    public void Block(string job) => BlockedJobs.Add(job);

    public IReadOnlyList<string> Spawn(string root, string machine, string type, int target, IEnumerable<string> live)
    {
        var mine = live.Where(nick => nick.StartsWith(machine + "-" + type, StringComparison.OrdinalIgnoreCase)
            && !nick.Contains("-cloud", StringComparison.OrdinalIgnoreCase)).ToList();
        var open = mine.Where(nick => !_drained.Contains(nick)).ToList();
        var created = new List<string>();
        while (open.Count + created.Count < target)
        {
            var nick = NextNick(machine, type, open.Concat(created));
            created.Add(nick);
            Started.Add(nick + " identity=interactive-user");
        }
        if (Directory.Exists(Path.Combine(root, "run", "startworker")))
        {
            throw new InvalidOperationException("seat start must not queue startworker");
        }
        return created;
    }

    public void NoteDrained(IEnumerable<string> nicks)
    {
        foreach (var nick in nicks)
        {
            _drained.Add(nick);
        }
    }

    public void ClearDrainAtOrBelow(string machine, string type, int max)
    {
        var prefix = machine + "-" + type;
        _drained.RemoveWhere(nick =>
        {
            if (!nick.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
            {
                return false;
            }
            return int.TryParse(nick[prefix.Length..], out var index) && index <= max;
        });
    }

    void Say(SeatSlot slot, DateTime utc, bool reset)
    {
        if (slot.Ack)
        {
            return;
        }
        if (BlockedJobs.Contains(slot.Job) && slot.Job.Length > 0)
        {
            return;
        }
        Bored.Add(slot.Nick + " !bored");
        slot.Sent = true;
        slot.NextBored = utc.AddSeconds(reset || !slot.Sent ? 120 : 180);
        if (!reset && slot.Sent)
        {
            slot.NextBored = utc.AddSeconds(180);
        }
        if (reset)
        {
            slot.NextBored = utc.AddSeconds(120);
        }
    }

    SeatSlot Slot(string nick) 
    {
        if (!_slots.TryGetValue(nick, out var slot))
        {
            slot = new SeatSlot { Nick = nick, Type = nick.Contains("-copilot", StringComparison.OrdinalIgnoreCase) ? "copilot" : "cursor" };
            _slots[nick] = slot;
        }
        return slot;
    }
}
