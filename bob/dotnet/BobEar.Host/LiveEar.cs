using BobEar.Contracts;

namespace BobEar.Host;

public sealed class LiveEar : IEarHost
{
    readonly SeatStore _store;
    readonly CommandCatalog _catalog;

    public LiveEar(string machine, string installRoot, string home, CommandCatalog catalog)
    {
        Machine = machine.Trim().ToLowerInvariant();
        InstallRoot = installRoot;
        Home = home;
        _store = new SeatStore(installRoot);
        _catalog = catalog;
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

    public int Running(string seatType) => 0;

    public IReadOnlyList<string> LiveNicks(string seatType) => Array.Empty<string>();

    public void Drain(IReadOnlyList<string> nicksHighestFirst)
    {
    }

    public IReadOnlyList<string> SpawnUpTo(string seatType, int target) => Array.Empty<string>();

    public int? CursorPoolPercent() => SeatPools.CursorPercent(Home, Machine);

    public string CopilotPoolWord() => SeatPools.CopilotWord(Home);

    public IReadOnlyList<string> LoadedSeatTypeNames() =>
        _catalog.Seats.Select(part => part.Metadata.SeatType).ToList();

    public IReadOnlyList<ExportText> CommandExports() =>
        _catalog.Commands.Select(part => new ExportText(part.Metadata.CommandName, part.Metadata.Syntax, part.Metadata.Help)).ToList();

    public IReadOnlyList<ExportText> SeatExports() =>
        _catalog.Seats.Select(part => new ExportText(part.Metadata.SeatType, part.Metadata.Syntax, part.Metadata.Help)).ToList();
}
