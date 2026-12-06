using BobEar.Contracts;

namespace BobEar.Host;

public sealed class HeldSeat : IDisposable
{
    public HeldSeat(string nick, ComposedSeat part, int pid, SeatSession? session)
    {
        Nick = nick;
        Part = part;
        Pid = pid;
        Session = session;
    }

    public string Nick { get; }
    public ComposedSeat Part { get; }
    public int Pid { get; }
    public SeatSession? Session { get; }
    public bool Alive => Session != null ? Session.Running : SeatStarter.Alive(Pid);
    public void Dispose()
    {
        Session?.Dispose();
        Part.Dispose();
    }
}

public sealed class LiveEar : IEarHost
{
    readonly SeatStore _store;
    readonly CommandCatalog _catalog;
    readonly Action<string> _log;
    readonly List<HeldSeat> _held = new();
    readonly HashSet<string> _toldNoTokens = new(StringComparer.OrdinalIgnoreCase);
    CancellationToken _stopping;

    public LiveEar(string machine, string installRoot, string home, CommandCatalog catalog, Action<string>? log = null)
    {
        Machine = machine.Trim().ToLowerInvariant();
        InstallRoot = installRoot;
        Home = home;
        _store = new SeatStore(installRoot);
        _catalog = catalog;
        _log = log ?? (_ => { });
    }

    public string Machine { get; }
    public string InstallRoot { get; }
    public string Home { get; }

    public IReadOnlyList<string> Dispatch(EarRequest request) => _catalog.Dispatch(this, request);

    public int? StoredTarget(string seatType) => _store.Read(seatType);

    public void WriteTarget(string seatType, int target) => _store.Write(seatType, target);

    public int? LastPositive(string seatType) => _store.LastPositive(seatType);

    public void NotePositive(string seatType, int target)
    {
        if (target > 0)
        {
            _store.Write(seatType, target);
        }
    }

    public void UseStop(CancellationToken stopping) => _stopping = stopping;

    public void EnsureStored()
    {
        foreach (var type in LoadedSeatTypeNames())
        {
            if (!SeatPools.HasTokens(Home, Machine, type))
            {
                var live = LiveNicks(type).ToList();
                if (live.Count > 0)
                {
                    _log("spawn-skip type=" + type + " reason=no tokens");
                    Drain(live);
                }
                else if (_toldNoTokens.Add(type))
                {
                    _log("spawn-skip type=" + type + " reason=no tokens");
                }
                continue;
            }
            _toldNoTokens.Remove(type);
            var target = StoredTarget(type) ?? 0;
            if (target > 0)
            {
                SpawnUpTo(type, target);
            }
        }
    }

    public int Running(string seatType)
    {
        Prune();
        return _held.Count(row => row.Part.Type.Equals(seatType, StringComparison.OrdinalIgnoreCase));
    }

    public IReadOnlyList<string> LiveNicks(string seatType)
    {
        Prune();
        return _held.Where(row => row.Part.Type.Equals(seatType, StringComparison.OrdinalIgnoreCase)).Select(row => row.Nick).ToList();
    }

    public void Drain(IReadOnlyList<string> nicksHighestFirst)
    {
        foreach (var nick in nicksHighestFirst)
        {
            var held = _held.FirstOrDefault(row => row.Nick.Equals(nick, StringComparison.OrdinalIgnoreCase));
            if (held == null)
            {
                continue;
            }
            if (held.Session is { Busy: true } session)
            {
                session.Retire();
                _log("drain-wait nick=" + nick);
                continue;
            }
            _held.Remove(held);
            held.Dispose();
            _log("drain=" + nick);
        }
    }

    public IReadOnlyList<string> SpawnUpTo(string seatType, int target)
    {
        var meta = _catalog.Seats.FirstOrDefault(part => part.Metadata.SeatType.Equals(seatType, StringComparison.OrdinalIgnoreCase));
        if (meta == null || target <= 0)
        {
            return Array.Empty<string>();
        }
        var created = new List<string>();
        var live = LiveNicks(meta.Metadata.SeatType).ToList();
        while (live.Count + created.Count < target)
        {
            var nick = SeatNicks.Next(Machine, meta.Metadata.SeatType, meta.Metadata.Syntax, live.Concat(created));
            if (nick == null)
            {
                break;
            }
            var part = _catalog.Compose(meta.Metadata.SeatType);
            if (part == null)
            {
                break;
            }
            var started = SeatStarter.TryStart(InstallRoot, Machine, nick, meta.Metadata.SeatType, _log, _stopping);
            if (!started.Ok)
            {
                part.Dispose();
                break;
            }
            _held.Add(new HeldSeat(nick, part, started.Pid, started.Session));
            created.Add(nick);
            _log("spawn=" + nick + " type=" + part.Type + " part=" + part.Value.GetType().Name + " id=" + System.Runtime.CompilerServices.RuntimeHelpers.GetHashCode(part.Value));
        }
        return created;
    }

    void Prune()
    {
        for (var i = _held.Count - 1; i >= 0; i--)
        {
            if (_held[i].Alive)
            {
                continue;
            }
            _log("spawn-dead nick=" + _held[i].Nick);
            _held[i].Dispose();
            _held.RemoveAt(i);
        }
    }

    public int? CursorPoolPercent() => SeatPools.CursorPercent(Home, Machine);

    public string CopilotPoolWord() => SeatPools.CopilotWord(Home);

    public IReadOnlyList<string> LoadedSeatTypeNames() =>
        _catalog.Seats.Select(part => part.Metadata.SeatType).ToList();

    public IReadOnlyList<ExportText> CommandExports() =>
        _catalog.Commands.Select(part => new ExportText(part.Metadata.CommandName, part.Metadata.Syntax, part.Metadata.Help)).ToList();

    public IReadOnlyList<ExportText> SeatExports() =>
        _catalog.Seats.Select(part => new ExportText(part.Metadata.SeatType, part.Metadata.Syntax, part.Metadata.Help)).ToList();
}

public static class SeatNicks
{
    public static string? Next(string machine, string seatType, string syntax, IEnumerable<string> live)
    {
        if (string.IsNullOrWhiteSpace(machine) || string.IsNullOrWhiteSpace(seatType) || string.IsNullOrWhiteSpace(syntax))
        {
            return null;
        }
        if (syntax.IndexOf(seatType, StringComparison.OrdinalIgnoreCase) < 0 || !syntax.Contains("{machine}", StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }
        var prefix = syntax.Replace("{machine}", machine.Trim().ToLowerInvariant(), StringComparison.OrdinalIgnoreCase);
        if (!prefix.EndsWith("NN", StringComparison.Ordinal))
        {
            return null;
        }
        prefix = prefix[..^2];
        var used = new HashSet<int>();
        foreach (var nick in live)
        {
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
        return prefix + next.ToString(System.Globalization.CultureInfo.InvariantCulture);
    }
}
