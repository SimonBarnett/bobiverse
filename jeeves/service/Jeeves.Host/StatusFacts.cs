using System.Text.Json;
using Jeeves.Contracts;

namespace Jeeves.Host;

public static class StatusFacts
{
    public static string ReadVersion()
    {
        foreach (var key in new[] { "JEEVES_VERSION", "BOBIVERSE_VERSION", "BOB_VERSION" })
        {
            var env = Environment.GetEnvironmentVariable(key);
            if (!string.IsNullOrWhiteSpace(env))
            {
                return env.Trim().Split('\n')[0].Trim();
            }
        }
        foreach (var path in new[]
        {
            @"C:\ai\jeeves\VERSION",
            Path.Combine(AppContext.BaseDirectory, "VERSION"),
        })
        {
            try
            {
                if (!File.Exists(path))
                {
                    continue;
                }
                var line = File.ReadLines(path).FirstOrDefault();
                if (!string.IsNullOrWhiteSpace(line))
                {
                    return line.Trim();
                }
            }
            catch (IOException)
            {
            }
        }
        return "0";
    }

    public static (int Unaccepted, int Accepted) ParseQueue(string json)
    {
        using var doc = JsonDocument.Parse(json);
        return (Length(doc.RootElement, "unaccepted"), Length(doc.RootElement, "accepted"));
    }

    public static (int Unaccepted, int Accepted)? ReadQueue()
    {
        foreach (var path in QueuePaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    return ParseQueue(File.ReadAllText(path));
                }
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
        return null;
    }

    public static int? ParseRosterAge(string json, DateTime utc)
    {
        using var doc = JsonDocument.Parse(json);
        if (!doc.RootElement.TryGetProperty("refreshed_ts", out var ts) || ts.ValueKind != JsonValueKind.Number)
        {
            return null;
        }
        if (!ts.TryGetDouble(out var unix))
        {
            return null;
        }
        var at = DateTimeOffset.FromUnixTimeMilliseconds((long)(unix * 1000)).UtcDateTime;
        var age = (int)(utc - at).TotalSeconds;
        return age < 0 ? 0 : age;
    }

    public static int? ReadRosterAge(DateTime utc)
    {
        foreach (var path in RegistryPaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    return ParseRosterAge(File.ReadAllText(path), utc);
                }
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
        return null;
    }

    public static IQueueEngine WithDiskCounts(IQueueEngine inner) => new DiskQueue(inner);

    public static IRosterEngine WithDiskAge(IRosterEngine inner) => new DiskRoster(inner);

    static int Length(JsonElement root, string name) =>
        root.TryGetProperty(name, out var arr) && arr.ValueKind == JsonValueKind.Array ? arr.GetArrayLength() : 0;

    static IEnumerable<string> QueuePaths()
    {
        var env = Environment.GetEnvironmentVariable("BOB_DIGEST_HOME");
        if (!string.IsNullOrWhiteSpace(env))
        {
            yield return Path.Combine(env, "queue.json");
        }
        yield return @"C:\Users\Administrator\.bobiverse\queue.json";
        yield return @"C:\Users\Administrator\.jeeves\queue.json";
    }

    static IEnumerable<string> RegistryPaths()
    {
        var env = Environment.GetEnvironmentVariable("JEEVES_REGISTRY");
        if (!string.IsNullOrWhiteSpace(env))
        {
            yield return env;
        }
        yield return @"C:\Users\Administrator\.bobiverse\registered-machines.json";
        yield return @"C:\Users\Administrator\.jeeves\registered-machines.json";
    }

    sealed class DiskQueue : IQueueEngine
    {
        readonly IQueueEngine _inner;
        public DiskQueue(IQueueEngine inner) => _inner = inner;
        public (int Unaccepted, int Accepted, int Busy) Counts()
        {
            var live = _inner.Counts();
            var disk = ReadQueue();
            return disk is { } hit ? (hit.Unaccepted, hit.Accepted, live.Busy) : live;
        }
        public OfferDecision OfferBored(SeatView seat) => _inner.OfferBored(seat);
        public string Accept(SeatView seat, string kind, string repo, int number) => _inner.Accept(seat, kind, repo, number);
        public string Finish(SeatView seat, string verb, string kind, string repo, int number, string detail) => _inner.Finish(seat, verb, kind, repo, number, detail);
        public void SetShopMember(string nick, bool present) => _inner.SetShopMember(nick, present);
        public void NoteWorkerList(string nick) => _inner.NoteWorkerList(nick);
        public bool Joined { get => _inner.Joined; set => _inner.Joined = value; }
        public AssignMark? Pending => _inner.Pending;
        public string TryAssign(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate) => _inner.TryAssign(assigner, repo, kind, number, gate);
        public IReadOnlyList<JobRow> Rows => _inner.Rows;
        public void Upsert(JobRow row) => _inner.Upsert(row);
        public int ClearGiveup(string repo, int number, string? seat) => _inner.ClearGiveup(repo, number, seat);
        public string Pin(string repo, int number, string machine) => _inner.Pin(repo, number, machine);
        public string Unpin(string repo, int number) => _inner.Unpin(repo, number);
        public void Ignore(string repo) => _inner.Ignore(repo);
        public void Unignore(string repo) => _inner.Unignore(repo);
        public IReadOnlyList<string> Ignored => _inner.Ignored;
        public int PurgeIgnored() => _inner.PurgeIgnored();
        public bool Strict { get => _inner.Strict; set => _inner.Strict = value; }
        public bool BuildJeevesLock { get => _inner.BuildJeevesLock; set => _inner.BuildJeevesLock = value; }
        public void AddFocus(string repo, int? number, int rank) => _inner.AddFocus(repo, number, rank);
        public void RemoveFocus(string repo, int? number) => _inner.RemoveFocus(repo, number);
        public void ClearFocus() => _inner.ClearFocus();
        public IReadOnlyList<string> FocusLines() => _inner.FocusLines();
        public IReadOnlyList<JobRow> List(string? repo, string? kind) => _inner.List(repo, kind);
        public IReadOnlyList<string> StuckLines(DateTime utc) => _inner.StuckLines(utc);
    }

    sealed class DiskRoster : IRosterEngine
    {
        readonly IRosterEngine _inner;
        public DiskRoster(IRosterEngine inner) => _inner = inner;
        public int? SecondsSinceRefresh(DateTime utc) => ReadRosterAge(utc) ?? _inner.SecondsSinceRefresh(utc);
        public string Refresh() => _inner.Refresh();
        public int Replan(string? channel) => _inner.Replan(channel);
        public string Register(string target) => _inner.Register(target);
        public string Unregister(string target, bool confirm, bool dryRun, DateTime utc) => _inner.Unregister(target, confirm, dryRun, utc);
        public bool IsOpped(string channel) => _inner.IsOpped(channel);
        public void OnNames(string channel, IReadOnlyList<string> prefixedNicks, bool includesSelf) => _inner.OnNames(channel, prefixedNicks, includesSelf);
        public void OnMode(string channel, string mode, string nick) => _inner.OnMode(channel, mode, nick);
        public IReadOnlyList<string> Sent => _inner.Sent;
        public int MachineCount => _inner.MachineCount;
        public string MachineIds => _inner.MachineIds;
    }
}

public sealed class ProbeStatus : IJeevesCommand
{
    public string Name => "status";
    public string Description => "probe";
    public string Syntax => "!status";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request) =>
        new[] { "version=" + api.Version + " uptime_s=" + api.UptimeSeconds };
}
