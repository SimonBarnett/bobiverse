using System.Text.Json;

namespace Jeeves.Command.Status;

public static class NextJob
{
    public static string? Describe()
    {
        var queue = Read(QueuePath());
        if (queue is null)
        {
            return null;
        }
        return Pick(queue, Read(FocusPath()));
    }

    public static string? Pick(string queueJson, string? focusJson)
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
        string? bestRepo = null;
        string? bestTask = null;
        var bestNumber = 0;
        var bestKey = (Priority: int.MaxValue, Task: int.MaxValue, Number: int.MaxValue, Repo: "");
        foreach (var row in rows.EnumerateArray())
        {
            var repo = Text(row, "repo");
            var task = Text(row, "task");
            if (task.Length == 0)
            {
                task = Text(row, "kind");
            }
            if (repo.Length == 0 || task.Length == 0 || !TryNumber(Text(row, "id"), out var number))
            {
                continue;
            }
            if (strict && !focus.ContainsKey(repo))
            {
                continue;
            }
            var priority = focus.TryGetValue(repo, out var pri) ? pri : 10000;
            var key = (priority, TaskRank(task), number, repo);
            if (bestRepo is null || Compare(key, bestKey) < 0)
            {
                bestRepo = repo;
                bestTask = task.ToUpperInvariant();
                bestNumber = number;
                bestKey = key;
            }
        }
        return bestRepo is null ? null : bestTask + " " + bestRepo + "#" + bestNumber;
    }

    static int Compare((int Priority, int Task, int Number, string Repo) left, (int Priority, int Task, int Number, string Repo) right)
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

    static int TaskRank(string task) => task.ToUpperInvariant() switch
    {
        "MRB" => 0,
        "UAT" => 1,
        "FIX" => 2,
        "FR" => 3,
        _ => 4,
    };

    static bool TryNumber(string id, out int number)
    {
        var raw = id.Trim().TrimStart('#');
        return int.TryParse(raw, out number) && number >= 0;
    }

    static string Text(JsonElement row, string name) =>
        row.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "";

    static string? Read(string path)
    {
        try
        {
            return File.Exists(path) ? File.ReadAllText(path) : null;
        }
        catch (IOException)
        {
            return null;
        }
    }

    static string QueuePath()
    {
        var env = Environment.GetEnvironmentVariable("JEEVES_QUEUE_FILE");
        if (!string.IsNullOrWhiteSpace(env))
        {
            return env;
        }
        var home = Environment.GetEnvironmentVariable("BOB_DIGEST_HOME");
        if (!string.IsNullOrWhiteSpace(home))
        {
            return Path.Combine(home, "queue.json");
        }
        return @"C:\Users\Administrator\.bobiverse\queue.json";
    }

    static string FocusPath()
    {
        var env = Environment.GetEnvironmentVariable("JEEVES_FOCUS_FILE");
        if (!string.IsNullOrWhiteSpace(env))
        {
            return env;
        }
        var home = Environment.GetEnvironmentVariable("BOB_DIGEST_HOME");
        if (!string.IsNullOrWhiteSpace(home))
        {
            return Path.Combine(home, "focus.json");
        }
        return @"C:\Users\Administrator\.bobiverse\focus.json";
    }
}
