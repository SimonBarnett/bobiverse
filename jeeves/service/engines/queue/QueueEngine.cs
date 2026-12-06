using Jeeves.Contracts;

namespace Jeeves.Engine.Queue;

public sealed class MutableRow
{
    public string Repo { get; set; } = "";
    public string Kind { get; set; } = "";
    public int Number { get; set; }
    public string Title { get; set; } = "";
    public string State { get; set; } = "unaccepted";
    public string OfferedTo { get; set; } = "";
    public string RequireMachine { get; set; } = "any";
    public bool OperatorPin { get; set; }
    public bool HardPin { get; set; }
    public bool NeedsHuman { get; set; }
    public string GiveupSeats { get; set; } = "";
    public DateTime? CooldownUntil { get; set; }
    public bool DependsOpen { get; set; }
    public bool DigestHeld { get; set; }
    public string Author { get; set; } = "";
    public int Priority { get; set; }
    public bool PriorityCustomer { get; set; }
    public int OpenIssues { get; set; }
    public int OpenPrs { get; set; }
    public List<string> Labels { get; } = new();
    public bool BuildAllow { get; set; } = true;
    public int ItemRank { get; set; } = -1;
    public bool RepoFocus { get; set; }
    public DateTime? AcceptedAt { get; set; }
    public bool SilentAccepted { get; set; }

    public JobRow ToRow() => new(
        Repo, Kind, Number, Title, State, OfferedTo, RequireMachine, OperatorPin, HardPin,
        NeedsHuman, GiveupSeats, DependsOpen, DigestHeld, Author, Priority, PriorityCustomer,
        OpenIssues, OpenPrs, Labels.ToArray());
}

public sealed class QueueEngine : IQueueEngine
{
    readonly List<MutableRow> _rows = new();
    readonly HashSet<string> _ignored = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _shop = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _workerList = new(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string, int> _doing = new(StringComparer.OrdinalIgnoreCase);
    public bool Joined { get; set; }
    public AssignMark? Pending { get; private set; }
    public string LastSkipNotice { get; private set; } = "";
    public bool Strict { get; set; }
    public bool BuildJeevesLock { get; set; }
    public IReadOnlyList<JobRow> Rows => _rows.Select(r => r.ToRow()).ToArray();
    public IReadOnlyList<string> Ignored => _ignored.OrderBy(s => s).ToArray();

    public void Upsert(JobRow row)
    {
        var hit = Find(row.Repo, row.Kind, row.Number);
        if (hit is null)
        {
            hit = new MutableRow();
            _rows.Add(hit);
        }
        hit.Repo = row.Repo;
        hit.Kind = row.Kind;
        hit.Number = row.Number;
        hit.Title = row.Title;
        hit.State = row.State;
        hit.OfferedTo = row.OfferedTo;
        hit.RequireMachine = string.IsNullOrWhiteSpace(row.RequireMachine) ? "any" : row.RequireMachine;
        hit.OperatorPin = row.OperatorPin;
        hit.HardPin = row.HardPin;
        hit.NeedsHuman = row.NeedsHuman;
        hit.GiveupSeats = row.GiveupSeats;
        hit.DependsOpen = row.DependsOpen;
        hit.DigestHeld = row.DigestHeld;
        hit.Author = row.Author;
        hit.Priority = row.Priority;
        hit.PriorityCustomer = row.PriorityCustomer;
        hit.OpenIssues = row.OpenIssues;
        hit.OpenPrs = row.OpenPrs;
        hit.Labels.Clear();
        hit.Labels.AddRange(row.Labels);
    }

    public void SetShopMember(string nick, bool present)
    {
        if (present) _shop.Add(nick);
        else _shop.Remove(nick);
    }

    public void NoteWorkerList(string nick) => _workerList.Add(nick);

    public string TryAssign(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate)
    {
        var row = Find(repo, kind, number);
        if (row is null)
        {
            return "assign: refused - not offerable";
        }
        var reason = GateWithoutNick(row) ?? gate(row.ToRow());
        if (reason is not null)
        {
            return "assign: refused - " + reason;
        }
        Pending = new AssignMark(repo, kind, number, assigner);
        return $"assign: next bored gets {kind} {repo}#{number}";
    }

    public OfferDecision OfferBored(SeatView seat)
    {
        if (!Joined)
        {
            return new OfferDecision(false, "join-hold", null);
        }
        if (!_shop.Contains(seat.Nick))
        {
            ClearOffered(seat.Nick);
            if (Pending is not null)
            {
                return SkipMark("nick not in shop");
            }
            return new OfferDecision(false, "", null);
        }
        if (Pending is AssignMark mark)
        {
            var row = Find(mark.Repo, mark.Kind, mark.Number);
            var seatReason = SeatGate(row, seat);
            if (seatReason is not null)
            {
                return SkipMark(seatReason);
            }
            var other = row is null ? "not offerable" : GateWithoutNick(row);
            if (other is not null)
            {
                return SkipMark(other);
            }
            return Stamp(row!, seat);
        }
        if (!string.Equals(seat.State, "idle", StringComparison.OrdinalIgnoreCase) || seat.OutOfFuel)
        {
            return new OfferDecision(false, "", null);
        }
        var next = _rows.Where(r => Eligible(r, seat)).OrderBy(r => Rank(r)).FirstOrDefault();
        if (next is null)
        {
            return new OfferDecision(false, "", null);
        }
        return Stamp(next, seat);
    }

    public string Accept(SeatView seat, string kind, string repo, int number)
    {
        var row = Find(repo, kind, number);
        if (row is null || !string.Equals(row.OfferedTo, seat.Nick, StringComparison.OrdinalIgnoreCase))
        {
            return "ACK mismatch";
        }
        row.State = "accepted";
        row.OfferedTo = "";
        row.AcceptedAt = DateTime.UtcNow;
        _doing[seat.Nick] = 1;
        return "ACK";
    }

    public string Finish(SeatView seat, string verb, string kind, string repo, int number, string detail)
    {
        var row = Find(repo, kind, number);
        if (row is null)
        {
            return verb + " unknown";
        }
        if (verb == "GIVEUP")
        {
            row.State = "unaccepted";
            row.GiveupSeats = string.IsNullOrEmpty(row.GiveupSeats) ? seat.Nick : row.GiveupSeats + "," + seat.Nick;
            row.OfferedTo = "";
        }
        else if (verb == "NACK")
        {
            row.State = "unaccepted";
            row.NeedsHuman = detail.Contains("needs_human", StringComparison.OrdinalIgnoreCase);
            row.OfferedTo = "";
        }
        else
        {
            row.State = "done";
            row.OfferedTo = "";
        }
        _doing.Remove(seat.Nick);
        return verb;
    }

    public int ClearGiveup(string repo, int number, string? seat)
    {
        var n = 0;
        foreach (var row in _rows.Where(r => Same(r, repo, number)))
        {
            if (seat is null || row.GiveupSeats.Split(',').Contains(seat, StringComparer.OrdinalIgnoreCase))
            {
                row.GiveupSeats = "";
                row.NeedsHuman = false;
                row.CooldownUntil = null;
                n++;
            }
        }
        return n;
    }

    public string Pin(string repo, int number, string machine)
    {
        if (!IsMachine(machine))
        {
            return "pin: refused - not a machine";
        }
        var n = 0;
        foreach (var row in _rows.Where(r => Same(r, repo, number)))
        {
            row.RequireMachine = machine;
            row.OperatorPin = true;
            n++;
        }
        return $"pin: {repo}#{number} require_machine={machine} queue_rows={n}";
    }

    public string Unpin(string repo, int number)
    {
        var n = 0;
        foreach (var row in _rows.Where(r => Same(r, repo, number)))
        {
            if (row.Labels.Any(l => l.StartsWith("needs-", StringComparison.OrdinalIgnoreCase))
                || row.Labels.Any(l => l.StartsWith("require_machine:", StringComparison.OrdinalIgnoreCase)))
            {
                var left = string.Join(",", row.Labels.Where(l => l.StartsWith("needs-", StringComparison.OrdinalIgnoreCase)));
                return $"unpin: refused - needs-* still present ({left})";
            }
            if (row.HardPin)
            {
                n++;
                continue;
            }
            row.RequireMachine = "any";
            row.OperatorPin = true;
            n++;
        }
        return $"unpin: {repo}#{number} require_machine=any queue_rows={n}";
    }

    public void Ignore(string repo) => _ignored.Add(repo);
    public void Unignore(string repo) => _ignored.Remove(repo);

    public int PurgeIgnored()
    {
        var doomed = _rows.Where(r => _ignored.Contains(r.Repo)).ToList();
        foreach (var row in doomed) _rows.Remove(row);
        return doomed.Count;
    }

    public void AddFocus(string repo, int? number, int rank)
    {
        foreach (var row in _rows.Where(r => r.Repo.Equals(repo, StringComparison.OrdinalIgnoreCase)))
        {
            if (number is null)
            {
                row.RepoFocus = true;
            }
            else if (row.Number == number)
            {
                row.ItemRank = rank;
            }
        }
    }

    public void RemoveFocus(string repo, int? number)
    {
        foreach (var row in _rows.Where(r => r.Repo.Equals(repo, StringComparison.OrdinalIgnoreCase)))
        {
            if (number is null || row.Number == number)
            {
                row.RepoFocus = false;
                if (number is not null) row.ItemRank = -1;
            }
        }
    }

    /// <summary>Drop item focus when repo-level focus already covers the repo (FR #1520 / #13585).</summary>
    public int PruneRedundantItemFocus()
    {
        var repoFocused = _rows
            .Where(r => r.RepoFocus)
            .Select(r => r.Repo)
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .ToHashSet(StringComparer.OrdinalIgnoreCase);
        var pruned = 0;
        foreach (var row in _rows.Where(r => r.ItemRank >= 0 && repoFocused.Contains(r.Repo)).ToList())
        {
            RemoveFocus(row.Repo, row.Number);
            pruned++;
        }
        return pruned;
    }

    public void ClearFocus()
    {
        foreach (var row in _rows)
        {
            row.RepoFocus = false;
            row.ItemRank = -1;
        }
        Strict = false;
    }

    public IReadOnlyList<string> FocusLines()
    {
        var lines = new List<string>
        {
            "strict: " + (Strict ? "on" : "off"),
            "build-jeeves: " + (BuildJeevesLock ? "on" : "off"),
        };
        lines.AddRange(_rows.Where(r => r.ItemRank >= 0).Select(r => $"item {r.Repo}#{r.Number}"));
        lines.AddRange(_rows.Where(r => r.RepoFocus).Select(r => r.Repo).Distinct());
        return lines;
    }

    public IReadOnlyList<JobRow> List(string? repo, string? kind) =>
        _rows.Where(r => !_ignored.Contains(r.Repo))
            .Where(r => repo is null || repo == "all" || r.Repo.Equals(repo, StringComparison.OrdinalIgnoreCase))
            .Where(r => kind is null || r.Kind.Equals(kind, StringComparison.OrdinalIgnoreCase))
            .Where(r => r.State is "unaccepted" or "offered")
            .OrderBy(Rank)
            .Select(r => r.ToRow())
            .ToArray();

    public (int Unaccepted, int Accepted, int Busy) Counts() => (
        _rows.Count(r => r.State is "unaccepted" or "offered"),
        _rows.Count(r => r.State == "accepted"),
        _doing.Count);

    public IReadOnlyList<string> StuckLines(DateTime utc)
    {
        var lines = new List<string>();
        foreach (var row in _rows)
        {
            if (row.State == "accepted" && row.SilentAccepted && row.AcceptedAt is DateTime at && utc - at > TimeSpan.FromMinutes(10))
            {
                lines.Add($"silent {row.Kind} {row.Repo}#{row.Number}");
            }
            if (row.DigestHeld)
            {
                lines.Add($"held {row.Kind} {row.Repo}#{row.Number}");
            }
        }
        return lines;
    }

    OfferDecision SkipMark(string reason)
    {
        var who = Pending?.Assigner ?? "";
        Pending = null;
        LastSkipNotice = $"assign: skipped - {reason}";
        return new OfferDecision(false, $"pm:{who} {LastSkipNotice}", null);
    }

    OfferDecision Stamp(MutableRow row, SeatView seat)
    {
        row.State = "offered";
        row.OfferedTo = seat.Nick;
        return new OfferDecision(true, "", row.ToRow());
    }

    void ClearOffered(string nick)
    {
        foreach (var row in _rows.Where(r => r.OfferedTo.Equals(nick, StringComparison.OrdinalIgnoreCase)))
        {
            row.OfferedTo = "";
            if (row.State == "offered") row.State = "unaccepted";
        }
    }

    bool Eligible(MutableRow row, SeatView seat) =>
        GateWithoutNick(row) is null && SeatGate(row, seat) is null && string.IsNullOrEmpty(row.OfferedTo);

    string? SeatGate(MutableRow? row, SeatView seat)
    {
        if (!_shop.Contains(seat.Nick)) return "nick not in shop";
        if (!string.Equals(seat.State, "idle", StringComparison.OrdinalIgnoreCase)) return "seat not idle";
        if (row is null) return "not offerable";
        if (!string.Equals(row.RequireMachine, "any", StringComparison.OrdinalIgnoreCase)
            && !string.Equals(row.RequireMachine, seat.Machine, StringComparison.OrdinalIgnoreCase))
        {
            return "require_machine";
        }
        return null;
    }

    string? GateWithoutNick(MutableRow row)
    {
        if (_ignored.Contains(row.Repo)) return "repo ignored";
        if (!string.IsNullOrEmpty(row.GiveupSeats)) return "give-up";
        if (row.CooldownUntil is DateTime until && until > DateTime.UtcNow) return "cooldown";
        if (row.NeedsHuman) return "needs_human";
        if (row.DependsOpen) return "Depends-on still open";
        if (row.DigestHeld) return "fr-digest held";
        if (row.State is not ("unaccepted" or "offered")) return "not offerable";
        if (row.Kind == "UAT" && row.Number == 0 && (row.OpenIssues > 0 || row.OpenPrs > 0)) return "uat not clear";
        if (Strict && row.ItemRank < 0 && !row.RepoFocus) return "outside focus";
        if (BuildJeevesLock && !row.BuildAllow) return "dispatch-lock";
        return null;
    }

    static int Rank(MutableRow row)
    {
        var item = row.ItemRank >= 0 ? row.ItemRank : 1000;
        var repo = row.RepoFocus ? 0 : 1;
        var customer = row.PriorityCustomer && row.ItemRank < 0 && !row.RepoFocus ? 1 : 0;
        return (item * 10) + (repo * 5) + customer - (row.Priority * 2);
    }

    MutableRow? Find(string repo, string kind, int number) =>
        _rows.FirstOrDefault(r => r.Repo.Equals(repo, StringComparison.OrdinalIgnoreCase)
            && r.Kind.Equals(kind, StringComparison.OrdinalIgnoreCase)
            && r.Number == number);

    static bool Same(MutableRow row, string repo, int number) =>
        row.Repo.Equals(repo, StringComparison.OrdinalIgnoreCase) && row.Number == number;

    public static bool IsMachine(string token) =>
        token.Length is >= 2 and <= 15
        && token.All(c => char.IsLetterOrDigit(c) || c == '-')
        && token is not "any" and not "retired";
}
