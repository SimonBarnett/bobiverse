using System.ComponentModel.Composition.Hosting;
using System.Reflection;
using BobEar.Command.Help;
using BobEar.Contracts;

var host = new FakeHost();
if (args.Length > 0 && args[0] == "from-dll")
{
    var dir = args[1];
    using var catalog = new AggregateCatalog();
    foreach (var dll in Directory.GetFiles(dir, "BobEar.Command.*.dll"))
    {
        catalog.Catalogs.Add(new AssemblyCatalog(dll));
    }
    using var container = new CompositionContainer(catalog);
    host.Commands.AddRange(container.GetExports<IEarCommand, ICommandMetadata>()
        .Select(part => new ExportText(part.Metadata.CommandName, part.Metadata.Syntax, part.Metadata.Help)));
}
else
{
    host.Commands.Add(new ExportText("help", "!help | !help <command>", "Lists loaded commands."));
    host.Commands.Add(new ExportText("seats", "!seats | !seats <type> ON | !seats <type> OFF | !seats <type> <n>", "Sets one seat pool."));
    host.Seats.Add(new ExportText("grok", "{machine}-grokNN", "Ear maintains the grok seat."));
    host.Seats.Add(new ExportText("copilot", "{machine}-copilotNN", "Ear maintains the copilot seat."));
    host.Seats.Add(new ExportText("cursor", "{machine}-cursorNN", "Ear maintains the cursor seat."));
    host.Commands.Add(new ExportText("blank", "", ""));
}

var cmd = new HelpCommand();
var mode = args.Length == 0 ? "list" : args[0];
EarRequest Req(string text, string channel = "#redqueen") => new("simon", "simon", text, channel, false, "redqueen", true);

switch (mode)
{
    case "list":
        foreach (var line in cmd.Execute(host, Req("!help"))) Console.WriteLine(line);
        break;
    case "one":
        foreach (var line in cmd.Execute(host, Req("!help !seats"))) Console.WriteLine(line);
        break;
    case "seat":
        foreach (var line in cmd.Execute(host, Req("!help cursor"))) Console.WriteLine(line);
        break;
    case "unknown":
        foreach (var line in cmd.Execute(host, Req("!help build"))) Console.WriteLine(line);
        break;
    case "silent":
        Console.WriteLine("lines=" + cmd.Execute(host, Req("!help", "#bobiverse")).Count);
        break;
    case "pm":
        Console.WriteLine("lines=" + cmd.Execute(host, new EarRequest("simon", "simon", "!help", "simon", true, "redqueen", false)).Count);
        break;
    case "from-dll":
        foreach (var line in cmd.Execute(host, Req("!help"))) Console.WriteLine(line);
        break;
    default:
        return 1;
}
return 0;

sealed class FakeHost : IEarHost
{
    public List<ExportText> Commands = new();
    public List<ExportText> Seats = new();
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
    public IReadOnlyList<string> LoadedSeatTypeNames() => Seats.Select(s => s.Name).ToList();
    public IReadOnlyList<ExportText> CommandExports() => Commands;
    public IReadOnlyList<ExportText> SeatExports() => Seats;
}
