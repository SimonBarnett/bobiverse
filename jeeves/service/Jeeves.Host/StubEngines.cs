using Jeeves.Contracts;

namespace Jeeves.Host;

public sealed class StubQueue : IQueueEngine
{
    public bool Joined { get; set; }
    public AssignMark? Pending { get; private set; }
    public IReadOnlyList<JobRow> Rows => Array.Empty<JobRow>();
    public IReadOnlyList<string> Ignored => Array.Empty<string>();
    public bool Strict { get; set; }
    public bool BuildJeevesLock { get; set; }
    public OfferDecision OfferBored(SeatView seat) => new(false, "stub", null);
    public string Accept(SeatView seat, string kind, string repo, int number) => "stub";
    public string Finish(SeatView seat, string verb, string kind, string repo, int number, string detail) => "stub";
    public void SetShopMember(string nick, bool present) { }
    public void NoteWorkerList(string nick) { }
    public string TryAssign(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate) => "stub";
    public void Upsert(JobRow row) { }
    public int ClearGiveup(string repo, int number, string? seat) => 0;
    public string Pin(string repo, int number, string machine) => "stub";
    public string Unpin(string repo, int number) => "stub";
    public void Ignore(string repo) { }
    public void Unignore(string repo) { }
    public int PurgeIgnored() => 0;
    public void AddFocus(string repo, int? number, int rank) { }
    public void RemoveFocus(string repo, int? number) { }
    public void ClearFocus() { }
    public IReadOnlyList<string> FocusLines() => Array.Empty<string>();
    public IReadOnlyList<JobRow> List(string? repo, string? kind) => Array.Empty<JobRow>();
    public (int Unaccepted, int Accepted, int Busy) Counts() => (0, 0, 0);
    public IReadOnlyList<string> StuckLines(DateTime utc) => Array.Empty<string>();
}

public sealed class StubAuth : IAuthEngine
{
    public string Classify(string nick, string account) => "none";
    public bool May(string command, string nick, string account) => true;
    public string DeniedLine(string command) => command + ": denied";
    public bool RegisterAllowed(bool opOrHalfop) => opOrHalfop;
}

public sealed class StubResync : IResyncEngine
{
    public (int Unaccepted, int Accepted, int Purged) Run() => (0, 0, 0);
}

public sealed class StubWebhooks : IWebhookEngine
{
    public void Store(string repo, string payload, DateTime utc) { }
    public void Gap(string repo, string detail) { }
    public IReadOnlyList<(string Repo, int AgeSeconds)> Ages(DateTime utc) => Array.Empty<(string, int)>();
}

public sealed class StubRoster : IRosterEngine
{
    public IReadOnlyList<string> Sent { get; } = new[] { "roster:ok" };
    public int MachineCount => 0;
    public string MachineIds => "";
    public string Refresh() => "roster:ok";
    public int Replan(string? channel) => 0;
    public string Register(string target) => "roster:ok";
    public string Unregister(string target, bool confirm, bool dryRun, DateTime utc) => "roster:ok";
    public bool IsOpped(string channel) => false;
    public void OnNames(string channel, IReadOnlyList<string> prefixedNicks, bool includesSelf) { }
    public void OnMode(string channel, string mode, string nick) { }
    public int? SecondsSinceRefresh(DateTime utc) => null;
}

public sealed class HostApi : IHostApi
{
    public string Version { get; init; } = "0";
    public int UptimeSeconds { get; init; }
    public DateTime Started { get; init; } = DateTime.UtcNow;
    public List<string> Logs { get; } = new();
    public List<string> Intakes { get; } = new();
    public List<string> Announcements { get; } = new();
    public IReadOnlyList<IJeevesCommand> Commands { get; init; } = Array.Empty<IJeevesCommand>();
    public IQueueEngine Queue { get; init; } = new StubQueue();
    public IAuthEngine Auth { get; init; } = new StubAuth();
    public IResyncEngine Resync { get; init; } = new StubResync();
    public IWebhookEngine Webhooks { get; init; } = new StubWebhooks();
    public IRosterEngine Roster { get; init; } = new StubRoster();
    public string ChairNick { get; init; } = "Jeeves";
    public string CatalogPath { get; init; } = "";
    public DateTime Utc { get; init; } = DateTime.UtcNow;
    public void Log(string line) => Logs.Add(line);
    public void Intake(string signature, string body) => Intakes.Add(signature + " " + body);
    public void Announce(string line) => Announcements.Add(line);
}
