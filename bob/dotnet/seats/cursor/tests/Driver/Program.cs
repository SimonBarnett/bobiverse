using System.ComponentModel.Composition;
using BobEar.Contracts;
using BobEar.Seat.Cursor;

var seat = new CursorSeat();
var host = new Fake();
var mode = args.FirstOrDefault() ?? "ok";
if (mode == "meta")
{
    var rows = typeof(CursorSeat).GetCustomAttributes(false).OfType<ExportMetadataAttribute>().ToDictionary(a => a.Name, a => a.Value?.ToString() ?? "");
    Console.WriteLine(rows["SeatType"]);
    Console.WriteLine(rows["Syntax"]);
    Console.WriteLine(rows["Help"].Length > 0 ? "help=yes" : "help=no");
    Console.WriteLine("identity=" + CursorSeat.Identity);
    return 0;
}
if (mode == "fuel")
{
    host.Cursor = 2;
    host.Copilot = 1;
    seat.OnFuelEmpty(host);
    Console.WriteLine("cursor=" + host.Cursor);
    Console.WriteLine("copilot=" + host.Copilot);
    Console.WriteLine("started=no");
    return 0;
}
CursorStart start = mode switch
{
    "missing" => new("", false, true, "D:/work", true, 221),
    "workspace" => new("agent.cmd", false, true, "", true, 1),
    "models" => new("agent.cmd", true, true, "D:/work", true, 1),
    "skill" => new("agent.cmd", false, true, "D:/work", false, 1),
    _ => new("agent.cmd", false, true, "D:/work", true, 1),
};
var result = seat.Preflight(host, start);
Console.WriteLine(result.Ok ? "ok" : "miss");
Console.WriteLine(result.Sentence);
Console.WriteLine("writes=" + host.Writes);
Console.WriteLine("started=" + (result.Ok ? "yes" : "no"));
return 0;

sealed class Fake : IEarHost
{
    public int Cursor = 2;
    public int Copilot = 1;
    public int Writes;
    public string Machine => "redqueen";
    public string InstallRoot => "";
    public string Home => "";
    public int? StoredTarget(string seatType) => seatType == "cursor" ? Cursor : Copilot;
    public void WriteTarget(string seatType, int target)
    {
        Writes++;
        if (seatType == "cursor") Cursor = target;
        else Copilot = target;
    }
    public int? LastPositive(string seatType) => null;
    public void NotePositive(string seatType, int target) { }
    public int Running(string seatType) => 0;
    public IReadOnlyList<string> LiveNicks(string seatType) => new[] { "redqueen-cursor1", "redqueen-cloud1" };
    public void Drain(IReadOnlyList<string> nicksHighestFirst) { }
    public IReadOnlyList<string> SpawnUpTo(string seatType, int target) => Array.Empty<string>();
    public int? CursorPoolPercent() => 0;
    public string CopilotPoolWord() => "Available";
    public IReadOnlyList<string> LoadedSeatTypeNames() => new[] { "cursor" };
    public IReadOnlyList<ExportText> CommandExports() => Array.Empty<ExportText>();
    public IReadOnlyList<ExportText> SeatExports() => Array.Empty<ExportText>();
}
