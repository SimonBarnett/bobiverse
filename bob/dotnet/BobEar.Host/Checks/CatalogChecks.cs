namespace BobEar.Host.Checks;

public static class CatalogChecks
{
    public static int Run(string[] args)
    {
        var dir = args.ElementAtOrDefault(0) ?? "";
        var mark = args.ElementAtOrDefault(1) ?? "";
        if (mark.Length > 0)
        {
            Environment.SetEnvironmentVariable("BOB_EAR_LAZY_MARK", mark);
        }
        var catalog = CommandCatalog.Load(dir);
        Console.WriteLine("commands=" + catalog.Commands.Count);
        Console.WriteLine("seats=" + catalog.Seats.Count);
        Console.WriteLine("names=" + string.Join(",", catalog.Commands.Select(part => part.Metadata.CommandName)));
        Console.WriteLine("rejected=" + string.Join(",", catalog.Rejected));
        Console.WriteLine(File.Exists(mark) ? "mark=present" : "mark=absent");
        var reply = catalog.Dispatch(new NoHost(), new BobEar.Contracts.EarRequest("simon", "simon", "!lazy", "#redqueen", false, "redqueen", true));
        Console.WriteLine("reply=" + string.Join("|", reply));
        Console.WriteLine(File.Exists(mark) ? "mark=present" : "mark=absent");
        var unknown = catalog.Dispatch(new NoHost(), new BobEar.Contracts.EarRequest("simon", "simon", "!build", "#redqueen", false, "redqueen", true));
        Console.WriteLine("unknown=" + string.Join("|", unknown));
        return 0;
    }

    sealed class NoHost : BobEar.Contracts.IEarHost
    {
        public string Machine => "redqueen";
        public string InstallRoot => "";
        public string Home => "";
        public int? StoredTarget(string seatType) => null;
        public void WriteTarget(string seatType, int target) { }
        public int? LastPositive(string seatType) => null;
        public void NotePositive(string seatType, int target) { }
        public int Running(string seatType) => 0;
        public IReadOnlyList<string> LiveNicks(string seatType) => Array.Empty<string>();
        public void Drain(IReadOnlyList<string> nicksHighestFirst) { }
        public IReadOnlyList<string> SpawnUpTo(string seatType, int target) => Array.Empty<string>();
        public int? CursorPoolPercent() => null;
        public string CopilotPoolWord() => "unknown";
        public IReadOnlyList<string> LoadedSeatTypeNames() => Array.Empty<string>();
        public IReadOnlyList<BobEar.Contracts.ExportText> CommandExports() => Array.Empty<BobEar.Contracts.ExportText>();
        public IReadOnlyList<BobEar.Contracts.ExportText> SeatExports() => Array.Empty<BobEar.Contracts.ExportText>();
    }
}
