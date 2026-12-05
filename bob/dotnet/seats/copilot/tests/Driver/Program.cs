using System.ComponentModel.Composition;
using BobEar.Contracts;
using BobEar.Seat.Copilot;

var seat = new CopilotSeat();
var host = new Fake();
var mode = args.FirstOrDefault() ?? "off";
if (mode == "meta")
{
    var rows = typeof(CopilotSeat).GetCustomAttributes(false).OfType<ExportMetadataAttribute>().ToDictionary(a => a.Name, a => a.Value?.ToString() ?? "");
    Console.WriteLine(rows["Syntax"]);
    Console.WriteLine(rows["Help"].Length > 0 ? "help=yes" : "help=no");
    Console.WriteLine("identity=" + CopilotSeat.Identity);
    return 0;
}
if (mode == "off")
{
    host.Cursor = 2;
    seat.OnFuelEmpty(host);
    Console.WriteLine("copilot=" + host.Copilot);
    Console.WriteLine("cursor=" + host.Cursor);
    return 0;
}
host.Word = mode == "empty" ? "Not Available" : "Available";
var result = seat.Preflight(host, new CopilotStart("copilot", "D:/work", mode != "empty", mode != "miss"));
Console.WriteLine(result.Ok ? "ok" : "miss");
Console.WriteLine(result.Sentence);
Console.WriteLine("writes=" + host.Writes);
return 0;

sealed class Fake : IEarHost
{
    public int Cursor = 2;
    public int Copilot = 1;
    public int Writes;
    public string Word = "Available";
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
    public IReadOnlyList<string> LiveNicks(string seatType) => Array.Empty<string>();
    public void Drain(IReadOnlyList<string> nicksHighestFirst) { }
    public IReadOnlyList<string> SpawnUpTo(string seatType, int target) => Array.Empty<string>();
    public int? CursorPoolPercent() => 10;
    public string CopilotPoolWord() => Word;
    public IReadOnlyList<string> LoadedSeatTypeNames() => new[] { "copilot" };
    public IReadOnlyList<ExportText> CommandExports() => Array.Empty<ExportText>();
    public IReadOnlyList<ExportText> SeatExports() => Array.Empty<ExportText>();
}
