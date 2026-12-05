namespace BobEar.Host;

public static class ReasonShape
{
    static readonly string[] Banned =
    {
        "exit_1", "error_1", "TypeError", "AttributeError", "TimeoutExpired", "HTTPError",
        "ConnectionError", "no_shop_done", "worktree_timeout", "no_workspace", "no_agent_cmd",
        "models_empty", "agent_stall",
    };

    public static bool IsSentence(string? reason)
    {
        var text = (reason ?? "").Trim();
        if (Banned.Contains(text, StringComparer.Ordinal))
        {
            return false;
        }
        return text.Split(' ', StringSplitOptions.RemoveEmptyEntries).Length >= 3;
    }
}

public sealed class FailureCapture
{
    public const string UserAgent = "bob-ear-intake";
    public List<string> Shop { get; } = new();
    public bool BlocksBored { get; private set; }

    public bool Capture(string home, string kind, string repo, int number, string nick, string seatType, string sentence, string classKey, Func<string, int> post)
    {
        if (!ReasonShape.IsSentence(sentence))
        {
            BlocksBored = true;
            return false;
        }
        Directory.CreateDirectory(home);
        var logDir = Path.Combine(home, "cloud-seats", nick);
        Directory.CreateDirectory(logDir);
        var logPath = Path.Combine(logDir, "seat.log");
        File.AppendAllText(logPath, sentence + "\n");
        Shop.Add("GIVEUP " + kind + " " + repo + "#" + number);
        Shop.Add("reason=" + sentence);
        var canonDir = Path.Combine(home, "intake-canon");
        Directory.CreateDirectory(canonDir);
        var canon = Path.Combine(canonDir, classKey + ".json");
        if (File.Exists(canon))
        {
            File.AppendAllText(Path.Combine(canonDir, classKey + ".comments"), sentence + "\n");
            BlocksBored = false;
            return true;
        }
        var body = "kind=issue nick=" + nick + " job=" + repo + "#" + number + " seat=" + seatType + " sentence=" + sentence;
        var status = post(body);
        if (status is >= 200 and < 300)
        {
            File.WriteAllText(canon, body + "\n");
            BlocksBored = false;
            return File.ReadAllText(logPath).Contains(sentence, StringComparison.Ordinal) && Shop.Any(line => line == "reason=" + sentence);
        }
        if (status is 403 or 429 or >= 500)
        {
            var box = Path.Combine(home, "report-outbox");
            Directory.CreateDirectory(box);
            var file = Path.Combine(box, classKey + ".json");
            File.WriteAllText(file, body + "\n");
            BlocksBored = false;
            return true;
        }
        BlocksBored = true;
        return false;
    }

    public bool Flush(string home, string classKey, Func<string, int> post)
    {
        var file = Path.Combine(home, "report-outbox", classKey + ".json");
        if (!File.Exists(file))
        {
            return false;
        }
        var body = File.ReadAllText(file);
        var status = post(body);
        if (status is >= 200 and < 300)
        {
            File.Delete(file);
            var canon = Path.Combine(home, "intake-canon", classKey + ".json");
            Directory.CreateDirectory(Path.GetDirectoryName(canon)!);
            if (!File.Exists(canon))
            {
                File.WriteAllText(canon, body);
            }
            return true;
        }
        return false;
    }
}
