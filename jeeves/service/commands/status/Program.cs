using Jeeves.Contracts;
namespace Jeeves.Command.Status;

using Jeeves.Contracts;
sealed class FakeApi : IHostApi
{
    public string Version { get; set; } = "1.2.3";
    public int UptimeSeconds { get; set; } = 9;
    public List<string> Logs { get; } = new();
    public List<string> Intakes { get; } = new();
    public List<string> Announces { get; } = new();
    public List<string> Replies { get; } = new();
    public IReadOnlyList<IJeevesCommand> Commands { get; set; } = Array.Empty<IJeevesCommand>();
    public IQueueEngine Queue { get; set; } = new FakeQueue();
    public IAuthEngine Auth { get; set; } = new FakeAuth();
    public IResyncEngine Resync { get; set; } = new FakeResync();
    public IWebhookEngine Webhooks { get; set; } = new FakeHooks();
    public IRosterEngine Roster { get; set; } = new FakeRoster();
    public string ChairNick { get; set; } = "Jeeves";
    public string CatalogPath { get; set; } = "";
    public DateTime Utc { get; set; } = DateTime.UtcNow;
    public bool Op { get; set; }
    public void Log(string line) => Logs.Add(line);
    public void Intake(string signature, string body) => Intakes.Add(signature);
    public void Announce(string line) => Announces.Add(line);
}
sealed class FakeAuth : IAuthEngine
{
    public bool Allow { get; set; } = true;
    public string Classify(string nick, string account) => Allow ? "owner" : "none";
    public bool May(string command, string nick, string account) => Allow || command is "help" or "status" or "ping";
    public string DeniedLine(string command) => command + ": denied (ops or halfops required)";
    public bool RegisterAllowed(bool opOrHalfop) => opOrHalfop;
}
sealed class FakeResync : IResyncEngine
{
    public int Purged { get; set; } = 2;
    public (int Unaccepted, int Accepted, int Purged) Run() => (4, 1, Purged);
}
sealed class FakeHooks : IWebhookEngine
{
    public List<(string Repo, int AgeSeconds)> Items { get; } = new() { ("SimonBarnett/bobiverse", 12) };
    public void Store(string repo, string payload, DateTime utc) {}
    public void Gap(string repo, string detail) {}
    public IReadOnlyList<(string Repo, int AgeSeconds)> Ages(DateTime utc) => Items;
}
sealed class FakeRoster : IRosterEngine
{
    public List<string> SentLines { get; } = new();
    public IReadOnlyList<string> Sent => SentLines;
    public int MachineCount => 1;
    public string MachineIds => "walrus";
    public bool Dry { get; set; }
    public string Refresh() { SentLines.Add("LIST"); return "roster"; }
    public int Replan(string? channel) { SentLines.Add("REPLAN " + (channel ?? "all")); return 3; }
    public string Register(string target) { SentLines.Add("REGISTER " + target); return "ACK registered #" + target.TrimStart('#'); }
    public string Unregister(string target, bool confirm, bool dryRun, DateTime utc)
    {
        if (dryRun) return "dry-run #" + target.TrimStart('#') + " consoles none seen";
        if (!confirm) return "plan";
        SentLines.Add("UNREGISTER " + target);
        return "UNREGISTERED";
    }
    public bool IsOpped(string channel) => false;
    public void OnNames(string channel, IReadOnlyList<string> prefixedNicks, bool includesSelf) {}
    public void OnMode(string channel, string mode, string nick) {}
    public int? SecondsSinceRefresh(DateTime utc) => 8;
}
sealed class FakeQueue : IQueueEngine
{
    public bool Joined { get; set; } = true;
    public AssignMark? Pending { get; private set; }
    public List<JobRow> Items { get; } = new();
    public List<string> IgnoredSet { get; } = new();
    public bool Strict { get; set; }
    public bool BuildJeevesLock { get; set; }
    public int Cleared { get; private set; }
    public string LastPin { get; private set; } = "";
    public IReadOnlyList<JobRow> Rows => Items;
    public IReadOnlyList<string> Ignored => IgnoredSet;
    public OfferDecision OfferBored(SeatView seat)
    {
        if (Pending is AssignMark mark)
        {
            if (!seat.InShop) { Pending = null; return new OfferDecision(false, "pm:" + mark.Assigner + " assign: skipped - nick not in shop", null); }
            var row = Items.FirstOrDefault(r => r.Number == mark.Number);
            Pending = null;
            return new OfferDecision(true, "", row);
        }
        if (Items.Count == 0) return new OfferDecision(false, "", null);
        return new OfferDecision(true, "", Items[0]);
    }
    public string Accept(SeatView seat, string kind, string repo, int number) => "ACK";
    public string Finish(SeatView seat, string verb, string kind, string repo, int number, string detail) => verb;
    public void SetShopMember(string nick, bool present) {}
    public void NoteWorkerList(string nick) {}
    public string TryAssign(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate)
    {
        var row = Items.FirstOrDefault(r => r.Repo == repo && r.Number == number);
        if (row is null) return "assign: refused - not offerable";
        var why = gate(row);
        if (why is not null) return "assign: refused - " + why;
        Pending = new AssignMark(repo, kind, number, assigner);
        return $"assign: next bored gets {kind} {repo}#{number}";
    }
    public void Upsert(JobRow row) => Items.Add(row);
    public int ClearGiveup(string repo, int number, string? seat) { Cleared++; return 1; }
    public string Pin(string repo, int number, string machine)
    {
        if (machine is "retired" or "nope") return "pin: refused - not a machine";
        LastPin = machine;
        return $"pin: {repo}#{number} require_machine={machine} queue_rows=1";
    }
    public string Unpin(string repo, int number)
    {
        var row = Items.FirstOrDefault(r => r.Number == number);
        if (row is not null && row.Labels.Any(l => l.StartsWith("needs-")))
            return "unpin: refused - needs-* still present (" + row.Labels[0] + ")";
        if (row is not null && row.HardPin) return $"unpin: {repo}#{number} require_machine=any queue_rows=1";
        return $"unpin: {repo}#{number} require_machine=any queue_rows=1";
    }
    public void Ignore(string repo) { if (!IgnoredSet.Contains(repo)) IgnoredSet.Add(repo); }
    public void Unignore(string repo) => IgnoredSet.Remove(repo);
    public int PurgeIgnored() => 1;
    public void AddFocus(string repo, int? number, int rank) {}
    public void RemoveFocus(string repo, int? number) {}
    public void ClearFocus() {}
    public IReadOnlyList<string> FocusLines() => new[] { "strict: " + (Strict ? "on" : "off"), "build-jeeves: off" };
    public IReadOnlyList<JobRow> List(string? repo, string? kind) => Items;
    public (int Unaccepted, int Accepted, int Busy) Counts() => (Items.Count, 0, 0);
    public IReadOnlyList<string> StuckLines(DateTime utc) => Items.Count == 0 ? Array.Empty<string>() : new[] { "silent FR SimonBarnett/bobiverse#1" };
}

public static class Program {
static CommandRequest Req(string text) => new("si","simon", text, "#bobiverse", true, "walrus");
public static int Main(string[] args) {
if (args.FirstOrDefault() != "--self-check") return 0;

var api = new FakeApi();
var dir = Path.Combine(Path.GetTempPath(), "jeeves-status-" + Guid.NewGuid().ToString("n"));
Directory.CreateDirectory(dir);
var queue = Path.Combine(dir, "queue.json");
var focus = Path.Combine(dir, "focus.json");
File.WriteAllText(queue, "{\"unaccepted\":[{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#2\"},{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"MRB\",\"id\":\"#9\"},{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"MRB\",\"id\":\"#3\"},{\"repo\":\"SimonBarnett/other\",\"task\":\"MRB\",\"id\":\"#1\"}]}");
File.WriteAllText(focus, "{\"strict\":true,\"repos\":{\"SimonBarnett/bobiverse\":{\"priority\":1,\"label\":\"high\"}}}");
Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", queue);
Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", focus);
foreach (var line in new StatusCommand().Execute(api, Req("!status"))) Console.WriteLine(line);
Console.WriteLine("age=" + StatusCommand.FormatAge(7388));

return 0; } }
