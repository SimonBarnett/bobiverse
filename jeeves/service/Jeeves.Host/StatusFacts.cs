using System.Net.Http;
using System.Text.Json;
using System.Text.Json.Nodes;
using Jeeves.Contracts;

namespace Jeeves.Host;

public static class StatusFacts
{
    public static string ReadVersion()
    {
        var running = RunningProductVersion();
        if (running.Length > 0)
        {
            return running;
        }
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

    static string RunningProductVersion()
    {
        foreach (var path in new[] { Environment.ProcessPath, typeof(StatusFacts).Assembly.Location })
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
            {
                continue;
            }
            if (!Path.GetFileName(path).StartsWith("jeeves-service", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            var product = System.Diagnostics.FileVersionInfo.GetVersionInfo(path).ProductVersion;
            if (!string.IsNullOrWhiteSpace(product))
            {
                return product.Trim();
            }
        }
        return "";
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

    public static JobRow? NextUnaccepted(HashSet<string>? skip = null)
    {
        string? queue = null;
        foreach (var path in BoredQueuePaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    queue = File.ReadAllText(path);
                    break;
                }
            }
            catch (IOException)
            {
            }
        }
        if (queue is null)
        {
            return null;
        }
        string? focus = null;
        foreach (var path in BoredFocusPaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    focus = File.ReadAllText(path);
                    break;
                }
            }
            catch (IOException)
            {
            }
        }
        return PickUnaccepted(queue, focus, skip);
    }

    public static JobRow? RowOfferedToNick(string nick)
    {
        if (string.IsNullOrWhiteSpace(nick))
        {
            return null;
        }
        var finished = DoneKeys();
        var (_, focus) = ReadFocusMap();
        string? queue = null;
        foreach (var path in BoredQueuePaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    queue = File.ReadAllText(path);
                    break;
                }
            }
            catch (IOException)
            {
            }
        }
        if (queue is null)
        {
            return null;
        }
        try
        {
            using var doc = JsonDocument.Parse(queue);
            if (!doc.RootElement.TryGetProperty("unaccepted", out var rows) || rows.ValueKind != JsonValueKind.Array)
            {
                return null;
            }
            foreach (var row in rows.EnumerateArray())
            {
                var offered = BoredText(row, "offered_to");
                if (!offered.Equals(nick, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                var repo = BoredText(row, "repo");
                var task = BoredText(row, "task");
                if (task.Length == 0)
                {
                    task = BoredText(row, "kind");
                }
                if (repo.Length == 0 || task.Length == 0 || !int.TryParse(BoredText(row, "id").Trim().TrimStart('#'), out var number))
                {
                    continue;
                }
                var key = JobKey(repo, task, number.ToString());
                if (key.Length > 0 && (finished.Contains(key) || SkipKeys(nick).Contains(key)))
                {
                    continue;
                }
                if (BoredDigestHeld(row))
                {
                    continue;
                }
                var priority = focus.TryGetValue(repo, out var pri) ? pri : 10000;
                return new JobRow(repo, task.ToUpperInvariant(), number, "", "unaccepted", "", "any", false, false, false, "", false, false, "", priority, false, 0, 0, Array.Empty<string>());
            }
        }
        catch (JsonException)
        {
            return null;
        }
        return null;
    }

    static JobRow? RowHeldByNick(string nick)
    {
        if (string.IsNullOrWhiteSpace(nick))
        {
            return null;
        }
        var finished = DoneKeys();
        lock (OfferGate)
        {
            foreach (var pair in HandedOwner)
            {
                if (!pair.Value.Equals(nick, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                if (finished.Contains(pair.Key))
                {
                    continue;
                }
                if (!TryParseJobKey(pair.Key, out var repo, out var kind, out var number))
                {
                    continue;
                }
                if (QueueOfferedTo(repo, kind, number).Length == 0)
                {
                    ReleaseOffer(repo, kind, number);
                    continue;
                }
                return new JobRow(repo, kind, number, "", "unaccepted", "", "any", false, false, false, "", false, false, "", 0, false, 0, 0, Array.Empty<string>());
            }
        }
        return null;
    }

    public static JobRow? NextFromWork(HashSet<string>? skip = null)
    {
        var json = ReadWorkJson();
        if (json is null)
        {
            return null;
        }
        var finished = DoneKeys();
        var (strict, focus) = ReadFocusMap();
        try
        {
            using var doc = JsonDocument.Parse(json);
            if (!doc.RootElement.TryGetProperty("work", out var work) || work.ValueKind != JsonValueKind.Array)
            {
                return null;
            }
            JobRow? outside = null;
            var sawInFocus = false;
            foreach (var row in work.EnumerateArray())
            {
                var repo = BoredText(row, "repo");
                var task = BoredText(row, "task");
                if (task.Length == 0)
                {
                    task = BoredText(row, "kind");
                }
                var issue = BoredText(row, "issue_id");
                if (issue.Length == 0)
                {
                    issue = BoredText(row, "id");
                }
                if (repo.Length == 0 || task.Length == 0 || !int.TryParse(issue.Trim().TrimStart('#'), out var number))
                {
                    continue;
                }
                if (BoredDigestHeld(row))
                {
                    continue;
                }
                var inFocus = !strict || focus.ContainsKey(repo);
                if (inFocus)
                {
                    sawInFocus = true;
                }
                var key = JobKey(repo, task, number.ToString());
                var offeredTo = BoredText(row, "offered_to");
                if (offeredTo.Length > 0)
                {
                    continue;
                }
                if (finished.Contains(key) || (skip != null && skip.Contains(key)))
                {
                    continue;
                }
                if (AlreadyWithSeat(key))
                {
                    continue;
                }
                var hit = new JobRow(repo, task.ToUpperInvariant(), number, "", "unaccepted", "", "any", false, false, false, "", false, false, "", focus.TryGetValue(repo, out var pri) ? pri : 0, false, 0, 0, Array.Empty<string>());
                if (inFocus)
                {
                    return hit;
                }
                outside ??= hit;
            }
            // FR #13683: offer outside focus only when the work list has no in-focus row.
            // A claimed in-focus row must not fall through to another repo (bored-reply again=).
            if (!sawInFocus && outside is not null)
            {
                return outside;
            }
        }
        catch (JsonException)
        {
            return null;
        }
        return null;
    }

    static readonly HashSet<string> Handed = new(StringComparer.OrdinalIgnoreCase);

    static readonly Dictionary<string, string> HandedOwner = new(StringComparer.OrdinalIgnoreCase);

    static readonly object OfferGate = new();

    public static bool HoldOffer(string repo, string kind, int number, string nick)
    {
        var key = JobKey(repo, kind, number.ToString());
        if (key.Length == 0)
        {
            return false;
        }
        if (!PostOfferPin(kind, repo, number, nick))
        {
            return false;
        }
        lock (OfferGate)
        {
            Handed.Add(key);
            if (!string.IsNullOrWhiteSpace(nick))
            {
                HandedOwner[key] = nick.Trim();
            }
            WritePin(key, true);
            StampQueueOffer(kind, repo, number, nick);
        }
        return true;
    }

    public static void NotePending(string nick, string repo, string kind, int number)
    {
        if (string.IsNullOrWhiteSpace(nick))
        {
            return;
        }
        lock (Pending)
        {
            Pending[nick] = (repo, kind, number);
        }
    }

    static readonly Dictionary<string, (string Repo, string Kind, int Number)> Pending = new(StringComparer.OrdinalIgnoreCase);

    public static void ClearPending(string nick)
    {
        if (string.IsNullOrWhiteSpace(nick))
        {
            return;
        }
        lock (Pending)
        {
            Pending.Remove(nick);
        }
    }

    public static bool DropPending(string nick)
    {
        if (string.IsNullOrWhiteSpace(nick))
        {
            return false;
        }
        var dropped = false;
        (string Repo, string Kind, int Number) row;
        lock (Pending)
        {
            if (Pending.Remove(nick, out row))
            {
                dropped = true;
                ReleaseOffer(row.Repo, row.Kind, row.Number);
            }
        }
        if (ReleaseHandedForDepartedNick(nick))
        {
            dropped = true;
        }
        return dropped;
    }

    static bool ReleaseHandedForDepartedNick(string nick)
    {
        var finished = DoneKeys();
        List<(string Repo, string Kind, int Number)> release;
        lock (OfferGate)
        {
            release = new List<(string Repo, string Kind, int Number)>();
            foreach (var pair in HandedOwner)
            {
                if (!pair.Value.Equals(nick, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                if (!TryParseJobKey(pair.Key, out var repo, out var kind, out var number))
                {
                    continue;
                }
                if (finished.Contains(pair.Key))
                {
                    continue;
                }
                release.Add((repo, kind, number));
            }
        }
        if (release.Count == 0)
        {
            return false;
        }
        foreach (var row in release)
        {
            ReleaseOffer(row.Repo, row.Kind, row.Number);
        }
        return true;
    }

    static readonly Dictionary<string, HashSet<string>> FinishedByNick = new(StringComparer.OrdinalIgnoreCase);

    internal static bool IsAlreadyFinishedNackReason(string? detail)
    {
        if (string.IsNullOrWhiteSpace(detail))
        {
            return false;
        }
        var text = detail.Trim().ToLowerInvariant().Replace('_', ' ');
        if (text.StartsWith("reason=", StringComparison.Ordinal))
        {
            text = text["reason=".Length..].Trim();
        }
        var token = text.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries).FirstOrDefault() ?? "";
        if (token == "already-finished" || token.StartsWith("already-finished", StringComparison.Ordinal))
        {
            return true;
        }
        return text.Contains("already finished", StringComparison.Ordinal);
    }

    public static HashSet<string> SkipKeys(string nick)
    {
        var copy = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if (string.IsNullOrWhiteSpace(nick))
        {
            return copy;
        }
        lock (OfferGate)
        {
            if (FinishedByNick.TryGetValue(nick, out var set))
            {
                foreach (var key in set)
                {
                    copy.Add(key);
                }
            }
        }
        return copy;
    }

    public static void KeepIssued(string repo, string kind, int number, string nick)
    {
        var key = JobKey(repo, kind, number.ToString());
        if (key.Length > 0 && !string.IsNullOrWhiteSpace(nick))
        {
            lock (OfferGate)
            {
                if (!FinishedByNick.TryGetValue(nick, out var set))
                {
                    set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    FinishedByNick[nick] = set;
                }
                set.Add(key);
            }
        }
        ReleaseOffer(repo, kind, number);
    }

    public static void ReleaseOffer(string repo, string kind, int number)
    {
        var key = JobKey(repo, kind, number.ToString());
        lock (OfferGate)
        {
            Handed.Remove(key);
            HandedOwner.Remove(key);
            WritePin(key, false);
            StampQueueOffer(kind, repo, number, "");
            PostOfferPin(kind, repo, number, "");
        }
    }

    static HashSet<string> PinKeys()
    {
        var keys = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var path = PinPath();
        if (path is null || !File.Exists(path))
        {
            return keys;
        }
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            if (doc.RootElement.ValueKind != JsonValueKind.Array)
            {
                return keys;
            }
            foreach (var item in doc.RootElement.EnumerateArray())
            {
                var text = item.GetString();
                if (!string.IsNullOrWhiteSpace(text))
                {
                    keys.Add(text);
                }
            }
        }
        catch (IOException)
        {
        }
        catch (JsonException)
        {
        }
        return keys;
    }

    static void WritePin(string key, bool held)
    {
        if (key.Length == 0)
        {
            return;
        }
        var path = PinPath();
        if (path is null)
        {
            return;
        }
        var keys = PinKeys();
        if (held)
        {
            keys.Add(key);
        }
        else
        {
            keys.Remove(key);
        }
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            var tmp = path + ".tmp";
            File.WriteAllText(tmp, JsonSerializer.Serialize(keys.OrderBy(item => item, StringComparer.OrdinalIgnoreCase)));
            File.Move(tmp, path, true);
        }
        catch (IOException)
        {
        }
    }

    static string? PinPath()
    {
        foreach (var path in BoredQueuePaths())
        {
            var dir = Path.GetDirectoryName(path);
            if (!string.IsNullOrWhiteSpace(dir))
            {
                return Path.Combine(dir, "offer-pins.json");
            }
        }
        return null;
    }

    static void StampQueueOffer(string kind, string repo, int number, string nick)
    {
        foreach (var path in BoredQueuePaths())
        {
            try
            {
                if (!File.Exists(path))
                {
                    continue;
                }
                if (JsonNode.Parse(File.ReadAllText(path)) is not JsonObject node || node["unaccepted"] is not JsonArray open)
                {
                    return;
                }
                foreach (var item in open)
                {
                    if (item is not JsonObject row || !SameJob(row, kind, repo, number))
                    {
                        continue;
                    }
                    if (nick.Length == 0)
                    {
                        row.Remove("offered_to");
                    }
                    else
                    {
                        row["offered_to"] = nick;
                    }
                    var tmp = path + ".tmp";
                    File.WriteAllText(tmp, node.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
                    File.Move(tmp, path, true);
                    return;
                }
                return;
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
    }

    static bool PostOfferPin(string kind, string repo, int number, string nick)
    {
        if (string.IsNullOrWhiteSpace(nick))
        {
            return true;
        }
        if (!string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("JEEVES_WORK_FILE")))
        {
            return true;
        }
        var url = Environment.GetEnvironmentVariable("JEEVES_GITLOCAL_URL");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = "http://127.0.0.1:7700/gitlocal";
        }
        try
        {
            var body = JsonSerializer.Serialize(new
            {
                bucket = "unaccepted",
                repo,
                task = kind.ToUpperInvariant(),
                issue_id = "#" + number,
                offered_to = nick,
            });
            using var client = new HttpClient { Timeout = TimeSpan.FromSeconds(3) };
            using var content = new StringContent(body, System.Text.Encoding.UTF8, "application/json");
            using var request = new HttpRequestMessage(HttpMethod.Patch, url) { Content = content };
            using var response = client.Send(request);
            return (int)response.StatusCode == 200;
        }
        catch (Exception)
        {
            return false;
        }
    }

    static void DropGitjobs(string kind, string repo, int number)
    {
        if (!string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("JEEVES_WORK_FILE")))
        {
            return;
        }
        var url = Environment.GetEnvironmentVariable("JEEVES_GITLOCAL_URL");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = "http://127.0.0.1:7700/gitlocal";
        }
        var task = kind.ToUpperInvariant();
        var issue = "#" + number;
        try
        {
            using var client = new HttpClient { Timeout = TimeSpan.FromSeconds(3) };
            var drop = JsonSerializer.Serialize(new { bucket = "unaccepted", repo, task, issue_id = issue });
            using var dropContent = new StringContent(drop, System.Text.Encoding.UTF8, "application/json");
            using var dropRequest = new HttpRequestMessage(HttpMethod.Delete, url) { Content = dropContent };
            client.Send(dropRequest);
            var done = JsonSerializer.Serialize(new { bucket = "done", repo, task, issue_id = issue, result = "NACK" });
            using var doneContent = new StringContent(done, System.Text.Encoding.UTF8, "application/json");
            using var doneRequest = new HttpRequestMessage(HttpMethod.Post, url) { Content = doneContent };
            client.Send(doneRequest);
        }
        catch (Exception)
        {
        }
    }

    static string? ReadWorkJson()
    {
        var file = Environment.GetEnvironmentVariable("JEEVES_WORK_FILE");
        if (!string.IsNullOrWhiteSpace(file))
        {
            try
            {
                if (!File.Exists(file))
                {
                    Console.Error.WriteLine("gitlocal/work read failed: file missing");
                    return null;
                }
                return File.ReadAllText(file);
            }
            catch (IOException ex)
            {
                Console.Error.WriteLine("gitlocal/work read failed: " + ex.GetType().Name);
                return null;
            }
        }
        var url = Environment.GetEnvironmentVariable("JEEVES_WORK_URL");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = "http://127.0.0.1:7700/gitlocal/work";
        }
        try
        {
            using var client = new HttpClient { Timeout = TimeSpan.FromSeconds(5) };
            return client.GetStringAsync(url).GetAwaiter().GetResult();
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("gitlocal/work read failed: " + ex.GetType().Name);
            return null;
        }
    }

    static HashSet<string> DoneKeys()
    {
        var finished = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var path in BoredQueuePaths())
        {
            try
            {
                if (!File.Exists(path))
                {
                    continue;
                }
                using var doc = JsonDocument.Parse(File.ReadAllText(path));
                if (!doc.RootElement.TryGetProperty("done", out var doneRows) || doneRows.ValueKind != JsonValueKind.Array)
                {
                    break;
                }
                foreach (var row in doneRows.EnumerateArray())
                {
                    var task = BoredText(row, "task");
                    if (task.Length == 0)
                    {
                        task = BoredText(row, "kind");
                    }
                    var key = JobKey(BoredText(row, "repo"), task, BoredText(row, "id"));
                    if (key.Length > 0)
                    {
                        finished.Add(key);
                    }
                }
                break;
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
        return finished;
    }

    static (bool Strict, Dictionary<string, int> Focus) ReadFocusMap()
    {
        var focus = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        foreach (var path in BoredFocusPaths())
        {
            try
            {
                if (!File.Exists(path))
                {
                    continue;
                }
                using var focusDoc = JsonDocument.Parse(File.ReadAllText(path));
                var strict = focusDoc.RootElement.TryGetProperty("strict", out var flag) && flag.ValueKind == JsonValueKind.True;
                if (focusDoc.RootElement.TryGetProperty("repos", out var repos) && repos.ValueKind == JsonValueKind.Object)
                {
                    foreach (var repo in repos.EnumerateObject())
                    {
                        var priority = 9;
                        if (repo.Value.ValueKind == JsonValueKind.Object
                            && repo.Value.TryGetProperty("priority", out var pr)
                            && pr.TryGetInt32(out var value))
                        {
                            priority = value;
                        }
                        focus[repo.Name] = priority;
                    }
                }
                return (strict, focus);
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
        return (false, focus);
    }

    public static JobRow? PickUnaccepted(string queueJson, string? focusJson, HashSet<string>? skip = null)
    {
        var focus = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        var strict = false;
        if (!string.IsNullOrWhiteSpace(focusJson))
        {
            using var focusDoc = JsonDocument.Parse(focusJson);
            strict = focusDoc.RootElement.TryGetProperty("strict", out var flag) && flag.ValueKind == JsonValueKind.True;
            if (focusDoc.RootElement.TryGetProperty("repos", out var repos) && repos.ValueKind == JsonValueKind.Object)
            {
                foreach (var repo in repos.EnumerateObject())
                {
                    var priority = 9;
                    if (repo.Value.ValueKind == JsonValueKind.Object
                        && repo.Value.TryGetProperty("priority", out var pr)
                        && pr.TryGetInt32(out var value))
                    {
                        priority = value;
                    }
                    focus[repo.Name] = priority;
                }
            }
        }
        using var doc = JsonDocument.Parse(queueJson);
        if (!doc.RootElement.TryGetProperty("unaccepted", out var rows) || rows.ValueKind != JsonValueKind.Array)
        {
            return null;
        }
        var finished = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if (doc.RootElement.TryGetProperty("done", out var doneRows) && doneRows.ValueKind == JsonValueKind.Array)
        {
            foreach (var row in doneRows.EnumerateArray())
            {
                var key = JobKey(BoredText(row, "repo"), BoredText(row, "task").Length == 0 ? BoredText(row, "kind") : BoredText(row, "task"), BoredText(row, "id"));
                if (key.Length > 0)
                {
                    finished.Add(key);
                }
            }
        }
        if (skip != null)
        {
            foreach (var key in skip)
            {
                finished.Add(key);
            }
        }
        var picked = PickBest(rows, finished, focus, strict);
        if (picked is null && strict)
        {
            picked = PickBest(rows, finished, focus, false);
        }
        return picked;
    }

    static JobRow? PickBest(JsonElement rows, HashSet<string> finished, Dictionary<string, int> focus, bool honorStrict)
    {
        string? bestRepo = null;
        string? bestTask = null;
        var bestNumber = 0;
        var bestKey = (Priority: int.MaxValue, Task: int.MaxValue, Number: int.MaxValue, Repo: "");
        foreach (var row in rows.EnumerateArray())
        {
            var repo = BoredText(row, "repo");
            var task = BoredText(row, "task");
            if (task.Length == 0)
            {
                task = BoredText(row, "kind");
            }
            if (repo.Length == 0 || task.Length == 0 || !int.TryParse(BoredText(row, "id").Trim().TrimStart('#'), out var number))
            {
                continue;
            }
            if (BoredDigestHeld(row))
            {
                continue;
            }
            var handedKey = JobKey(repo, task, number.ToString());
            if (finished.Contains(handedKey))
            {
                continue;
            }
            var offeredTo = BoredText(row, "offered_to");
            if (offeredTo.Length > 0)
            {
                continue;
            }
            if (AlreadyWithSeat(handedKey))
            {
                continue;
            }
            if (honorStrict && !focus.ContainsKey(repo))
            {
                continue;
            }
            var priority = focus.TryGetValue(repo, out var pri) ? pri : 10000;
            var key = (priority, BoredRank(task), number, repo);
            if (bestRepo is null || BoredCompare(key, bestKey) < 0)
            {
                bestRepo = repo;
                bestTask = task.ToUpperInvariant();
                bestNumber = number;
                bestKey = key;
            }
        }
        return bestRepo is null
            ? null
            : new JobRow(bestRepo, bestTask!, bestNumber, "", "unaccepted", "", "any", false, false, false, "", false, false, "", bestKey.Priority, false, 0, 0, Array.Empty<string>());
    }

    static int BoredCompare((int Priority, int Task, int Number, string Repo) left, (int Priority, int Task, int Number, string Repo) right)
    {
        var priority = left.Priority.CompareTo(right.Priority);
        if (priority != 0)
        {
            return priority;
        }
        var task = left.Task.CompareTo(right.Task);
        if (task != 0)
        {
            return task;
        }
        var number = left.Number.CompareTo(right.Number);
        return number != 0 ? number : string.Compare(left.Repo, right.Repo, StringComparison.OrdinalIgnoreCase);
    }

    static int BoredRank(string task) => task.ToUpperInvariant() switch
    {
        "MRB" => 0,
        "UAT" => 1,
        "FIX" => 2,
        "FR" => 3,
        _ => 4,
    };

    static bool IsBoredDigestTitle(string title) =>
        title.StartsWith("Digest:", StringComparison.OrdinalIgnoreCase)
        && title.Substring("Digest:".Length).Trim().Length > 0;

    static bool IsBoredHeldLabels(JsonElement row)
    {
        if (!row.TryGetProperty("labels", out var labels) || labels.ValueKind != JsonValueKind.Array)
        {
            return false;
        }
        foreach (var label in labels.EnumerateArray())
        {
            var name = label.ValueKind == JsonValueKind.String
                ? (label.GetString() ?? "")
                : (label.ValueKind == JsonValueKind.Object && label.TryGetProperty("name", out var named)
                    ? (named.GetString() ?? "")
                    : "");
            if (name.Equals("hold", StringComparison.OrdinalIgnoreCase)
                || name.Equals("on-hold", StringComparison.OrdinalIgnoreCase)
                || name.Equals("fr-digest", StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
        }
        return false;
    }

    static bool RowAllowsNoteDone(JsonObject row, string kind, string result)
    {
        var task = NodeText(row["task"]);
        if (task.Length == 0)
        {
            task = NodeText(row["kind"]);
        }
        var state = NodeText(row["state"]).Trim().ToLowerInvariant();
        var res = (result ?? "").Trim().ToUpperInvariant();
        if (task.Equals("MRB", StringComparison.OrdinalIgnoreCase)
            || kind.Equals("MRB", StringComparison.OrdinalIgnoreCase))
        {
            // FR #9885 / #14048: open pulls stay offerable until MERGED (python chair owns PASS in done[]).
            return state is "closed" or "merged" || res is "MERGED" or "CLOSED";
        }
        if (task.Equals("FR", StringComparison.OrdinalIgnoreCase)
            || kind.Equals("FR", StringComparison.OrdinalIgnoreCase))
        {
            // FR #14048: FR leaves the offer queue only when the GitHub issue is CLOSED.
            return state == "closed" || res is "MERGED" or "CLOSED";
        }
        return state is "closed" or "merged" or "done" || res.Length > 0;
    }

    public static bool NoteDone(string kind, string repo, int number, string result = "")
    {
        foreach (var path in BoredQueuePaths())
        {
            try
            {
                if (!File.Exists(path))
                {
                    continue;
                }
                if (JsonNode.Parse(File.ReadAllText(path)) is not JsonObject node)
                {
                    return false;
                }
                if (node["done"] is not JsonArray done)
                {
                    done = new JsonArray();
                    node["done"] = done;
                }
                var moved = false;
                foreach (var bucket in new[] { "unaccepted", "accepted" })
                {
                    if (node[bucket] is not JsonArray rows)
                    {
                        continue;
                    }
                    for (var i = rows.Count - 1; i >= 0; i--)
                    {
                        if (rows[i] is not JsonObject row || !SameJob(row, kind, repo, number))
                        {
                            continue;
                        }
                        if (!RowAllowsNoteDone(row, kind, result))
                        {
                            continue;
                        }
                        rows.RemoveAt(i);
                        row["state"] = "done";
                        if (!string.IsNullOrEmpty(result))
                        {
                            row["result"] = result;
                        }
                        done.Add(row);
                        moved = true;
                    }
                }
                if (!moved)
                {
                    return false;
                }
                var tmp = path + ".tmp";
                File.WriteAllText(tmp, node.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
                File.Move(tmp, path, true);
                return true;
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
        return false;
    }

    static bool SameJob(JsonObject row, string kind, string repo, int number)
    {
        var rowRepo = NodeText(row["repo"]);
        var rowTask = NodeText(row["task"]);
        if (rowTask.Length == 0)
        {
            rowTask = NodeText(row["kind"]);
        }
        return rowRepo.Equals(repo, StringComparison.OrdinalIgnoreCase)
            && rowTask.Equals(kind, StringComparison.OrdinalIgnoreCase)
            && int.TryParse(NodeText(row["id"]).Trim().TrimStart('#'), out var id)
            && id == number;
    }

    static string NodeText(JsonNode? node) =>
        node is JsonValue value && value.TryGetValue<string>(out var text) ? text : "";

    static string JobKey(string repo, string task, string id)
    {
        if (repo.Length == 0 || task.Length == 0 || !int.TryParse(id.Trim().TrimStart('#'), out var number))
        {
            return "";
        }
        return repo + "|" + task.ToUpperInvariant() + "|" + number;
    }

    static bool TryParseJobKey(string key, out string repo, out string kind, out int number)
    {
        repo = "";
        kind = "";
        number = 0;
        var parts = key.Split('|');
        if (parts.Length != 3 || parts[0].Length == 0 || parts[1].Length == 0 || !int.TryParse(parts[2], out number))
        {
            return false;
        }
        repo = parts[0];
        kind = parts[1];
        return true;
    }

    static string BoredText(JsonElement row, string name) =>
        row.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "";

    static bool ReleaseUnpinnedHanded()
    {
        var keys = new List<string>();
        lock (OfferGate)
        {
            foreach (var key in Handed)
            {
                keys.Add(key);
            }
        }
        var pins = PinKeys();
        var released = false;
        foreach (var key in keys)
        {
            if (pins.Contains(key))
            {
                continue;
            }
            if (!TryParseJobKey(key, out var repo, out var kind, out var number))
            {
                continue;
            }
            if (QueueOfferedTo(repo, kind, number).Length > 0)
            {
                continue;
            }
            ReleaseOffer(repo, kind, number);
            released = true;
        }
        return released;
    }

    static bool AlreadyWithSeat(string key)
    {
        if (key.Length == 0)
        {
            return false;
        }
        lock (OfferGate)
        {
            return Handed.Contains(key);
        }
    }

    static string QueueOfferedTo(string repo, string kind, int number)
    {
        string? queue = null;
        foreach (var path in BoredQueuePaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    queue = File.ReadAllText(path);
                    break;
                }
            }
            catch (IOException)
            {
            }
        }
        if (queue is null)
        {
            return "";
        }
        try
        {
            using var doc = JsonDocument.Parse(queue);
            if (!doc.RootElement.TryGetProperty("unaccepted", out var rows) || rows.ValueKind != JsonValueKind.Array)
            {
                return "";
            }
            foreach (var row in rows.EnumerateArray())
            {
                var rowRepo = BoredText(row, "repo");
                var rowTask = BoredText(row, "task");
                if (rowTask.Length == 0)
                {
                    rowTask = BoredText(row, "kind");
                }
                if (!rowRepo.Equals(repo, StringComparison.OrdinalIgnoreCase)
                    || !rowTask.Equals(kind, StringComparison.OrdinalIgnoreCase)
                    || !int.TryParse(BoredText(row, "id").Trim().TrimStart('#'), out var id)
                    || id != number)
                {
                    continue;
                }
                return BoredText(row, "offered_to");
            }
        }
        catch (JsonException)
        {
        }
        return "";
    }

    static HashSet<string> BoredLabelSet(JsonElement row)
    {
        var labels = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if (!row.TryGetProperty("labels", out var raw) || raw.ValueKind != JsonValueKind.Array)
        {
            return labels;
        }
        foreach (var item in raw.EnumerateArray())
        {
            if (item.ValueKind == JsonValueKind.String)
            {
                var text = item.GetString();
                if (!string.IsNullOrWhiteSpace(text))
                {
                    labels.Add(text.Trim());
                }
            }
        }
        return labels;
    }

    static bool BoredDigestHeld(JsonElement row)
    {
        var title = BoredText(row, "title").Trim();
        if (IsBoredDigestTitle(title))
        {
            return true;
        }
        var labels = BoredLabelSet(row);
        if (!labels.Contains("hold") && !labels.Contains("on-hold"))
        {
            return false;
        }
        if (labels.Contains("fr-digest") || labels.Contains("digest"))
        {
            return true;
        }
        var task = BoredText(row, "task");
        if (task.Length == 0)
        {
            task = BoredText(row, "kind");
        }
        return task.Equals("FR", StringComparison.OrdinalIgnoreCase) && IsBoredDigestTitle(title);
    }

    static IEnumerable<string> BoredQueuePaths()
    {
        var file = Environment.GetEnvironmentVariable("JEEVES_QUEUE_FILE");
        if (!string.IsNullOrWhiteSpace(file))
        {
            yield return file;
            yield break;
        }
        foreach (var path in QueuePaths())
        {
            yield return path;
        }
    }

    static IEnumerable<string> BoredFocusPaths()
    {
        var file = Environment.GetEnvironmentVariable("JEEVES_FOCUS_FILE");
        if (!string.IsNullOrWhiteSpace(file))
        {
            yield return file;
            yield break;
        }
        var home = Environment.GetEnvironmentVariable("BOB_DIGEST_HOME");
        if (!string.IsNullOrWhiteSpace(home))
        {
            yield return Path.Combine(home, "focus.json");
        }
        yield return @"C:\Users\Administrator\.bobiverse\focus.json";
    }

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
        readonly List<(string Target, bool Shop, string Repo, string Kind, int Number)> _aimed = new();
        public DiskQueue(IQueueEngine inner) => _inner = inner;
        public (int Unaccepted, int Accepted, int Busy) Counts()
        {
            var live = _inner.Counts();
            var disk = ReadQueue();
            return disk is { } hit ? (hit.Unaccepted, hit.Accepted, live.Busy) : live;
        }
        public OfferDecision OfferBored(SeatView seat)
        {
            lock (OfferGate)
            {
                var own = RowOfferedToNick(seat.Nick) ?? RowHeldByNick(seat.Nick);
                if (own is not null)
                {
                    KeepIssued(own.Repo, own.Kind, own.Number, seat.Nick);
                }
                var aimed = TakeAimed(seat);
                if (aimed is { } hit && HoldOffer(hit.Repo, hit.Kind, hit.Number, seat.Nick))
                {
                    NotePending(seat.Nick, hit.Repo, hit.Kind, hit.Number);
                    return new OfferDecision(true, "assign", new JobRow(hit.Repo, hit.Kind, hit.Number, "", "unaccepted", "", "any", false, false, false, "", false, false, "", 0, false, 0, 0, Array.Empty<string>()));
                }
                var skip = SkipKeys(seat.Nick);
                for (var attempt = 0; attempt < 8; attempt++)
                {
                    var fromWork = true;
                    var row = NextFromWork(skip);
                    if (row is null)
                    {
                        fromWork = false;
                        row = NextUnaccepted(skip);
                    }
                    if (row is null)
                    {
                        if (attempt == 0 && ReleaseUnpinnedHanded())
                        {
                            continue;
                        }
                        return new OfferDecision(false, "work", null);
                    }
                    if (!HoldOffer(row.Repo, row.Kind, row.Number, seat.Nick))
                    {
                        skip.Add(JobKey(row.Repo, row.Kind, row.Number.ToString()));
                        continue;
                    }
                    NotePending(seat.Nick, row.Repo, row.Kind, row.Number);
                    return new OfferDecision(true, fromWork ? "work" : "queue", row);
                }
                return new OfferDecision(false, "claim", null);
            }
        }
        public string Accept(SeatView seat, string kind, string repo, int number)
        {
            return _inner.Accept(seat, kind, repo, number);
        }
        public string Finish(SeatView seat, string verb, string kind, string repo, int number, string detail)
        {
            ClearPending(seat.Nick);
            var nack = verb.Equals("NACK", StringComparison.OrdinalIgnoreCase);
            var alreadyFinished = nack && IsAlreadyFinishedNackReason(detail);
            // FR #14048: never move open MRB/FR rows to done[] from NACK / already-finished / DONE alone.
            if (verb.Equals("DONE", StringComparison.OrdinalIgnoreCase))
            {
                NoteDone(kind, repo, number, "");
            }
            if (nack && !alreadyFinished)
            {
                DropGitjobs(kind, repo, number);
            }
            if (alreadyFinished
                || verb.Equals("DONE", StringComparison.OrdinalIgnoreCase)
                || nack
                || verb.Equals("GIVEUP", StringComparison.OrdinalIgnoreCase))
            {
                KeepIssued(repo, kind, number, seat.Nick);
            }
            return _inner.Finish(seat, verb, kind, repo, number, detail);
        }
        public void SetShopMember(string nick, bool present) => _inner.SetShopMember(nick, present);
        public void NoteWorkerList(string nick) => _inner.NoteWorkerList(nick);
        public bool Joined { get => _inner.Joined; set => _inner.Joined = value; }
        public AssignMark? Pending => _inner.Pending;
        public string TryAssign(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate) => _inner.TryAssign(assigner, repo, kind, number, gate);
        public string TryAssignTo(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate, string target)
        {
            var line = _inner.TryAssign(assigner, repo, kind, number, gate);
            if (line.Contains("not offerable", StringComparison.Ordinal))
            {
                if (DiskAimedOk(repo, kind, number, out var why))
                    line = "assign: next bored gets " + kind + " " + repo + "#" + number;
                else
                    return "assign: refused - " + (why.Length == 0 ? "not offerable" : why);
            }
            if (!line.StartsWith("assign: next bored gets ", StringComparison.Ordinal))
                return line;
            if (!string.IsNullOrWhiteSpace(target))
            {
                var shop = target.StartsWith('#');
                var key = shop ? target.Trim().TrimStart('#') : target.Trim();
                lock (OfferGate)
                {
                    _aimed.RemoveAll(a => a.Shop == shop && a.Target.Equals(key, StringComparison.OrdinalIgnoreCase));
                    _aimed.Add((key, shop, repo, kind, number));
                }
            }
            return line;
        }
        (string Repo, string Kind, int Number)? TakeAimed(SeatView seat)
        {
            var exact = _aimed.FindIndex(a => !a.Shop && a.Target.Equals(seat.Nick, StringComparison.OrdinalIgnoreCase));
            var index = exact;
            if (index < 0)
            {
                index = _aimed.FindIndex(a => a.Shop && (seat.Machine.Equals(a.Target, StringComparison.OrdinalIgnoreCase) || seat.Nick.StartsWith(a.Target + "-", StringComparison.OrdinalIgnoreCase)));
            }
            if (index < 0)
                return null;
            var hit = _aimed[index];
            _aimed.RemoveAt(index);
            return (hit.Repo, hit.Kind, hit.Number);
        }
        static bool DiskAimedOk(string repo, string kind, int number, out string why)
        {
            why = "";
            foreach (var path in BoredQueuePaths())
            {
                if (!File.Exists(path))
                    continue;
                using var doc = JsonDocument.Parse(File.ReadAllText(path));
                if (!doc.RootElement.TryGetProperty("unaccepted", out var rows) || rows.ValueKind != JsonValueKind.Array)
                    return false;
                foreach (var row in rows.EnumerateArray())
                {
                    var rowRepo = BoredText(row, "repo");
                    var task = BoredText(row, "task");
                    if (task.Length == 0)
                        task = BoredText(row, "kind");
                    if (!rowRepo.Equals(repo, StringComparison.OrdinalIgnoreCase) || !task.Equals(kind, StringComparison.OrdinalIgnoreCase))
                        continue;
                    if (!int.TryParse(BoredText(row, "id").Trim().TrimStart('#'), out var id) || id != number)
                        continue;
                    if (BoredDigestHeld(row))
                    {
                        why = "digest held";
                        return false;
                    }
                    var offered = BoredText(row, "offered_to");
                    if (offered.Length > 0)
                    {
                        why = "already offered to " + offered;
                        return false;
                    }
                    return true;
                }
                why = "not offerable";
                return false;
            }
            why = "not offerable";
            return false;
        }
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
        new[] { "version=" + api.Version + " uptime=" + ProbeAge(api.UptimeSeconds) };

    static string ProbeAge(int seconds)
    {
        if (seconds < 0)
        {
            seconds = 0;
        }
        return (seconds / 3600) + "h " + ((seconds % 3600) / 60) + "m " + (seconds % 60) + "s";
    }
}
