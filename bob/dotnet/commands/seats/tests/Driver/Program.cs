using BobEar.Command.Seats;
using BobEar.Contracts;

var host = new FakeHost();
var cmd = new SeatsCommand();
var mode = args.Length == 0 ? "list" : args[0];
EarRequest Req(string text, string channel = "#redqueen", string nick = "simon", string account = "simon", bool op = true) =>
    new(nick, account, text, channel, false, "redqueen", op);

switch (mode)
{
    case "list":
        host.Types.Add("cursor");
        host.Types.Add("copilot");
        host.Targets["cursor"] = 2;
        host.Targets["copilot"] = 1;
        host.RunningCounts["cursor"] = 1;
        host.RunningCounts["copilot"] = 0;
        host.CursorPct = 40;
        host.CopilotWord = "Available";
        Print(cmd.Execute(host, Req("!seats")));
        break;
    case "must":
        host.Types.Add("cursor");
        host.CursorPct = 97;
        host.CopilotWord = "0 left 0% of 2343";
        Print(cmd.Execute(host, Req("!seats")));
        break;
    case "set":
        host.Types.Add("cursor");
        host.Types.Add("copilot");
        host.Live["cursor"] = new List<string> { "redqueen-cursor1", "redqueen-cursor2", "redqueen-cursor10" };
        Print(cmd.Execute(host, Req("!seats cursor 1")));
        Console.WriteLine("drained=" + string.Join(",", host.Drained));
        Console.WriteLine("copilot=" + host.Targets.GetValueOrDefault("copilot"));
        Print(cmd.Execute(host, Req("!seats copilot OFF")));
        Console.WriteLine("copilot=" + host.Targets.GetValueOrDefault("copilot"));
        Console.WriteLine("cursor=" + host.Targets.GetValueOrDefault("cursor"));
        break;
    case "old":
        host.Types.Add("cursor");
        Print(cmd.Execute(host, Req("!seats ON")));
        Print(cmd.Execute(host, Req("!copilot ON")));
        Console.WriteLine("writes=" + host.Writes);
        break;
    case "silent":
        host.Types.Add("cursor");
        var lines = cmd.Execute(host, Req("!seats cursor 1", "#bobiverse"));
        Console.WriteLine("lines=" + lines.Count);
        Console.WriteLine("writes=" + host.Writes);
        break;
    case "auth":
        host.Types.Add("cursor");
        Print(cmd.Execute(host, Req("!seats cursor 1", nick: "stranger", account: "simon", op: false)));
        Print(cmd.Execute(host, Req("!seats cursor 1", nick: "op", account: "", op: true)));
        Print(cmd.Execute(host, new EarRequest("op", "", "!seats", "op", true, "redqueen", true)));
        Print(cmd.Execute(host, new EarRequest("stranger", "simon", "!seats", "stranger", true, "redqueen", false)));
        Console.WriteLine("writes=" + host.Writes);
        break;
    case "unknown":
        host.Types.Add("cursor");
        Print(cmd.Execute(host, Req("!seats grok 1")));
        Console.WriteLine("writes=" + host.Writes);
        break;
    case "on":
        host.Types.Add("cursor");
        host.Last["cursor"] = 5;
        host.Targets["cursor"] = 0;
        Print(cmd.Execute(host, Req("!seats cursor ON")));
        Console.WriteLine("cursor=" + host.Targets["cursor"]);
        break;
    case "meta":
        var syntax = typeof(SeatsCommand).GetCustomAttributes(false)
            .OfType<System.ComponentModel.Composition.ExportMetadataAttribute>()
            .ToDictionary(a => a.Name, a => a.Value?.ToString() ?? "");
        Console.WriteLine(syntax["Syntax"]);
        Console.WriteLine(syntax["Help"].Length > 0 ? "help=yes" : "help=no");
        break;
    default:
        return 1;
}
return 0;

static void Print(IReadOnlyList<string> lines)
{
    foreach (var line in lines)
    {
        Console.WriteLine(line);
    }
}

sealed class FakeHost : IEarHost
{
    public List<string> Types = new();
    public Dictionary<string, int> Targets = new();
    public Dictionary<string, int> Last = new();
    public Dictionary<string, int> RunningCounts = new();
    public Dictionary<string, List<string>> Live = new();
    public List<string> Drained = new();
    public int Writes;
    public int? CursorPct = 10;
    public string CopilotWord = "Available";
    public string Machine => "redqueen";
    public string InstallRoot => "";
    public string Home => "";
    public int? StoredTarget(string seatType) => Targets.TryGetValue(seatType, out var n) ? n : null;
    public void WriteTarget(string seatType, int target) { Targets[seatType] = target; Writes++; }
    public int? LastPositive(string seatType) => Last.TryGetValue(seatType, out var n) ? n : null;
    public void NotePositive(string seatType, int target) => Last[seatType] = target;
    public int Running(string seatType) => RunningCounts.GetValueOrDefault(seatType);
    public IReadOnlyList<string> LiveNicks(string seatType) => Live.TryGetValue(seatType, out var list) ? list : Array.Empty<string>();
    public void Drain(IReadOnlyList<string> nicksHighestFirst) => Drained.AddRange(nicksHighestFirst);
    public IReadOnlyList<string> SpawnUpTo(string seatType, int target) => Array.Empty<string>();
    public int? CursorPoolPercent() => CursorPct;
    public string CopilotPoolWord() => CopilotWord;
    public IReadOnlyList<string> LoadedSeatTypeNames() => Types;
    public IReadOnlyList<ExportText> CommandExports() => Array.Empty<ExportText>();
    public IReadOnlyList<ExportText> SeatExports() => Array.Empty<ExportText>();
}
