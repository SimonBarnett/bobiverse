using System.Diagnostics;
using System.Text.RegularExpressions;

namespace BobEar.Host;

public sealed record SeatJob(string Task, string Repo, string Num, string Raw);

public static class SeatWire
{
    static readonly Regex Assign = new(
        @"^(?<nick>[^\s:]+):\s+(?<task>[A-Za-z]+)\s+(?<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?<num>\d+)\b",
        RegexOptions.CultureInvariant);

    static readonly Regex Term = new(
        @"The term '([^']+)' is not recognized as the name of a cmdlet, function, script file, or operable program",
        RegexOptions.CultureInvariant);

    static readonly Regex ErrorId = new(
        @"FullyQualifiedErrorId\s*:\s*(\S+)",
        RegexOptions.CultureInvariant);

    // FR #8049 / #13600: bare HTTP status tokens are not shop messages (tray meter uses the same shapes).
    static readonly Regex BareHttpShopPayload = new(
        @"^(?:provider-http-\d{3}|HTTP\s*\d{3}|\d{3})$",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);

    static readonly Regex AnsiControl = new(
        @"\u001b\[[0-9;?]*[A-Za-z]|\u001b\][^\u0007]*\u0007|\u001b.",
        RegexOptions.Compiled);

    // Grok Build TUI sometimes leaves bare SGR fragments (no ESC prefix) in agent.log.
    static readonly Regex OrphanSgr = new(
        @"(?<!\x1b)\d{1,3}(?:;\d{1,3})*m",
        RegexOptions.Compiled);

    static readonly Regex TerminalPullUrl = new(
        @"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);

    public static bool IsBareHttpShopPayload(string? payload)
    {
        var text = (payload ?? "").Trim();
        return text.Length > 0 && BareHttpShopPayload.IsMatch(text);
    }

    static readonly Regex OutboxThinkingPrefix = new(
        @"^thinking\b",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase | RegexOptions.Compiled);

    static readonly Regex OutboxThinkingGlued = new(
        @"(?<=[a-z0-9.])thinking\b",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase | RegexOptions.Compiled);

    static readonly Regex OutboxBareReason = new(
        @"^(reason=|require_machine=|duplicate of #|busy, holding )",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase | RegexOptions.Compiled);

    public static string? OutboxSendRefuseReason(string? line)
    {
        var ln = (line ?? "").Trim();
        if (ln.Length == 0)
        {
            return "empty";
        }
        var payload = (PrivmsgBody(ln) ?? ln).Trim();
        if (OutboxThinkingPrefix.IsMatch(payload) || OutboxThinkingGlued.IsMatch(payload))
        {
            return "agent-thinking";
        }
        var privmsg = ln.StartsWith("PRIVMSG ", StringComparison.OrdinalIgnoreCase);
        var jobWire = payload.StartsWith("ACK ", StringComparison.OrdinalIgnoreCase)
            || payload.StartsWith("DONE ", StringComparison.OrdinalIgnoreCase)
            || payload.StartsWith("NACK ", StringComparison.OrdinalIgnoreCase)
            || payload.StartsWith("GIVEUP ", StringComparison.OrdinalIgnoreCase);
        if (!privmsg)
        {
            if (jobWire || OutboxBareReason.IsMatch(payload))
            {
                return null;
            }
            return payload.Length > 400 ? "overlong bare line" : "non-wire bare line";
        }
        if (!jobWire && !OutboxBareReason.IsMatch(payload))
        {
            return "non-wire privmsg";
        }
        return null;
    }

    public static SeatJob? ParseAssign(string? body, string nick)
    {
        var text = (body ?? "").Trim();
        var match = Assign.Match(text);
        if (!match.Success)
        {
            return null;
        }
        if (!match.Groups["nick"].Value.Equals(nick, StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }
        var task = match.Groups["task"].Value.ToUpperInvariant();
        if (task is not ("FR" or "MRB" or "UAT" or "FIX"))
        {
            return null;
        }
        return new SeatJob(task, match.Groups["repo"].Value, int.Parse(match.Groups["num"].Value).ToString(), text);
    }

    public static string? PrivmsgBody(string line)
    {
        var mark = line.IndexOf("PRIVMSG", StringComparison.OrdinalIgnoreCase);
        if (mark < 0)
        {
            return null;
        }
        var rest = line[(mark + "PRIVMSG".Length)..];
        var colon = rest.IndexOf(':');
        if (colon < 0)
        {
            return null;
        }
        return rest[(colon + 1)..].Trim();
    }

    public static string Helo(string model, string nick, string build) =>
        "HELO model=" + model + " nick=" + nick + " build=" + build;

    public static string Ack(SeatJob job) => "ACK " + job.Task + " " + job.Repo + "#" + job.Num;

    public static string GiveUp(SeatJob job, string reason) =>
        "GIVEUP " + job.Task + " " + job.Repo + "#" + job.Num + " reason=" + reason;

    static readonly Regex JobTerminal = new(
        @"^(?<verb>DONE|NACK|GIVEUP)\s+(?<task>[A-Za-z]+)\s+(?<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?<num>\d+)\b",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);

    /// <summary>Exact task/repo#issue match for cloud seat DONE/NACK/GIVEUP (FR #14438).</summary>
    public static bool MatchesJobTerminal(string? payload, SeatJob job)
    {
        var m = JobTerminal.Match((payload ?? "").Trim());
        if (!m.Success)
        {
            return false;
        }
        return m.Groups["task"].Value.Equals(job.Task, StringComparison.OrdinalIgnoreCase)
            && m.Groups["repo"].Value.Equals(job.Repo, StringComparison.OrdinalIgnoreCase)
            && m.Groups["num"].Value == job.Num;
    }

    public static bool IsCloudMonitoringPayload(string? payload) =>
        (payload ?? "").TrimStart().StartsWith("cloud:", StringComparison.OrdinalIgnoreCase);

    public static string FailureSentence(string? blob)
    {
        var text = blob ?? "";
        var term = Term.Match(text);
        if (term.Success)
        {
            return "The term '" + term.Groups[1].Value + "' is not recognized as a command";
        }
        if (text.Contains("batch file cannot be found", StringComparison.OrdinalIgnoreCase))
        {
            return "The batch file cannot be found";
        }
        var stuck = NotStarted(text);
        if (stuck.Length > 0)
        {
            return stuck;
        }
        var named = ErrorId.Match(text);
        if (named.Success)
        {
            return named.Groups[1].Value;
        }
        foreach (var raw in text.Split('\n'))
        {
            var line = string.Join(" ", raw.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
            if (line.Length == 0 || line.StartsWith('+') || line.StartsWith("---") || line.StartsWith("At ", StringComparison.Ordinal) || line.StartsWith("CategoryInfo", StringComparison.Ordinal))
            {
                continue;
            }
            if (line.StartsWith("0;grok", StringComparison.Ordinal) || line.StartsWith("agent-exit", StringComparison.Ordinal))
            {
                continue;
            }
            if (line.Equals("ok", StringComparison.OrdinalIgnoreCase) || line.Equals("still working", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            if (IsBareHttpShopPayload(line))
            {
                continue;
            }
            return line.Length > 160 ? line[..157] + "..." : line;
        }
        return "";
    }

    public static string NotStarted(string? blob)
    {
        var text = blob ?? "";
        if (text.Contains("Choose a sign-in method", StringComparison.OrdinalIgnoreCase)
            || text.Contains("Sign in with ", StringComparison.OrdinalIgnoreCase))
        {
            return "Choose a sign-in method";
        }
        return "";
    }

    /// <summary>FR #13881: TUI lines (0;grok…) hide session-start cues; scan flattened log.</summary>
    public static string SessionAbortReason(string? blob)
    {
        var flat = FlattenAgentLogBlob(blob);
        if (flat.Length == 0)
        {
            return "";
        }
        if (flat.Contains("Choose a sign-in method", StringComparison.OrdinalIgnoreCase)
            || flat.Contains("Sign in with ", StringComparison.OrdinalIgnoreCase))
        {
            return "";
        }
        if (flat.Contains("Thinking", StringComparison.OrdinalIgnoreCase))
        {
            return "agent exited while still thinking";
        }
        if (flat.Contains("Starting session", StringComparison.OrdinalIgnoreCase)
            || flat.Contains("Welcome to the new Grok Build", StringComparison.OrdinalIgnoreCase)
            || Regex.IsMatch(flat, @"Queued\s+\d+", RegexOptions.CultureInvariant))
        {
            return "agent exited during session start";
        }
        return "";
    }

    /// <summary>FR #14572: TUI session abort is a crash, not a job failure — retry, do not GIVEUP.</summary>
    public static bool IsTransientSessionAbort(string? reason)
    {
        var text = (reason ?? "").Trim();
        return text.Equals("agent exited while still thinking", StringComparison.OrdinalIgnoreCase)
            || text.Equals("agent exited during session start", StringComparison.OrdinalIgnoreCase);
    }

    public static string ExitReason(string? blob, string code)
    {
        var stuck = NotStarted(blob);
        if (stuck.Length > 0)
        {
            return stuck;
        }
        var sessionAbort = SessionAbortReason(blob);
        if (sessionAbort.Length > 0)
        {
            return sessionAbort;
        }
        var sentence = FailureSentence(blob);
        if (sentence.Contains("Thinking", StringComparison.OrdinalIgnoreCase)
            || sentence.Contains("Welcome to the new Grok Build", StringComparison.OrdinalIgnoreCase)
            || sentence.Contains("Grok Build", StringComparison.OrdinalIgnoreCase)
            || sentence.Contains("Starting session", StringComparison.OrdinalIgnoreCase))
        {
            return "agent exited while still thinking";
        }
        if (sentence.Length > 0)
        {
            return sentence;
        }
        if (code.Equals("unknown", StringComparison.OrdinalIgnoreCase))
        {
            return "agent exited before exit code was recorded (agent.exit missing)";
        }
        return "agent exited " + code + " and the log did not say why";
    }

    public static string ReadBuild(string installRoot)
    {
        var actual = EarProductVersion();
        if (actual.Length > 0)
        {
            return actual;
        }
        foreach (var rel in new[] { "VERSION", Path.Combine("bob", "VERSION") })
        {
            var path = Path.Combine(installRoot, rel);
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
        return "unknown";
    }

    public static string EarProductVersion()
    {
        var path = Environment.ProcessPath ?? "";
        if (!Path.GetFileName(path).Equals("bob-ear.exe", StringComparison.OrdinalIgnoreCase))
        {
            var beside = Path.Combine(AppContext.BaseDirectory, "bob-ear.exe");
            if (File.Exists(beside))
            {
                path = beside;
            }
        }
        if (path.Length == 0 || !File.Exists(path))
        {
            return "";
        }
        var info = FileVersionInfo.GetVersionInfo(path);
        var product = (info.ProductVersion ?? "").Trim();
        var plus = product.IndexOf('+');
        if (plus >= 0)
        {
            var rev = SourceRevision(product[(plus + 1)..]);
            if (rev.Length > 0)
            {
                return rev;
            }
            product = product[..plus].Trim();
        }
        if (product.Length > 0)
        {
            return product;
        }
        if (info.FileMajorPart == 0 && info.FileMinorPart == 0 && info.FileBuildPart == 0)
        {
            return "";
        }
        return info.FileMajorPart + "." + info.FileMinorPart + "." + info.FileBuildPart;
    }

    static string SourceRevision(string raw)
    {
        var hex = 0;
        foreach (var c in (raw ?? "").Trim())
        {
            if ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))
            {
                hex++;
                continue;
            }
            break;
        }
        if (hex < 7)
        {
            return "";
        }
        var take = hex < 12 ? hex : 12;
        return raw.Trim()[..take].ToLowerInvariant();
    }

    public static bool IsGrokBuildCli(string? cli) =>
        string.Equals((cli ?? "").Trim(), "Grok Build", StringComparison.OrdinalIgnoreCase);

    /// <summary>Grok Build CLI (agent.exe). Never Cursor agent.cmd or grok.exe.</summary>
    public static string FindGrokBuildExe() => FindAgent();

    public static string FindAgent()
    {
        var fixture = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE");
        if (!string.IsNullOrWhiteSpace(fixture) && File.Exists(fixture))
        {
            return fixture;
        }
        var path = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var dir in path.Split(Path.PathSeparator))
        {
            var exe = Path.Combine(dir.Trim(), "agent.exe");
            if (File.Exists(exe))
            {
                return exe;
            }
        }
        var home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".grok", "bin", "agent.exe");
        if (File.Exists(home))
        {
            return home;
        }
        var admin = Path.Combine(@"C:\Users\Administrator\.grok\bin", "agent.exe");
        return File.Exists(admin) ? admin : "";
    }

    public static string FindCopilot()
    {
        var known = Path.Combine(@"C:\Users\Administrator\AppData\Local\GitHubCopilotCLI", "copilot.exe");
        if (File.Exists(known))
        {
            return known;
        }
        var path = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var dir in path.Split(Path.PathSeparator))
        {
            var exe = Path.Combine(dir.Trim(), "copilot.exe");
            if (File.Exists(exe))
            {
                return exe;
            }
        }
        return "";
    }

    public static string Workspace(string repo, string installRoot)
    {
        var leaf = repo.Split('/').LastOrDefault() ?? "";
        if (leaf.Length == 0)
        {
            return "";
        }
        if (repo.EndsWith("/bobiverse", StringComparison.OrdinalIgnoreCase) && HasGit(installRoot))
        {
            return installRoot;
        }
        var path = Path.Combine(@"C:\ai", leaf);
        if (!Directory.Exists(path))
        {
            return "";
        }
        if (!HasGit(path))
        {
            return "";
        }
        return path;
    }

    static bool HasGit(string path) =>
        Directory.Exists(Path.Combine(path, ".git")) || File.Exists(Path.Combine(path, ".git"));

    public static string FlattenAgentLogBlob(string? blob)
    {
        var text = blob ?? "";
        text = AnsiControl.Replace(text, "");
        text = OrphanSgr.Replace(text, "");
        return text.Replace('\r', ' ');
    }

    static string EnrichTerminalWire(string flat, string payload, int foundAt)
    {
        var line = payload.Trim();
        if (line.Length == 0)
        {
            return line;
        }
        if (TerminalPullUrl.IsMatch(line))
        {
            return line;
        }
        var tail = foundAt >= 0 && foundAt < flat.Length ? flat[foundAt..] : flat;
        if (tail.Length > 2048)
        {
            tail = tail[..2048];
        }
        var url = TerminalPullUrl.Match(tail);
        return url.Success ? line + " " + url.Value : line;
    }

    /// <summary>Shop DONE/GIVEUP the agent printed in agent.log when outbox relay lagged (FR #13706 / #13725 / #13751).</summary>
    public static string? TerminalWireInBlob(string? blob, SeatJob? job)
    {
        if (string.IsNullOrEmpty(blob) || job == null)
        {
            return null;
        }
        var marker = job.Repo + "#" + job.Num;
        var flat = FlattenAgentLogBlob(blob);
        var embedded = Regex.Match(
            flat,
            $@"(?is)(?:PRIVMSG\s+\S+\s*:)?\s*((?:DONE|NACK|GIVEUP)\s+{Regex.Escape(job.Task)}\s+{Regex.Escape(job.Repo)}#{Regex.Escape(job.Num)}\b[^\r\n`]*)",
            RegexOptions.CultureInvariant);
        if (embedded.Success)
        {
            return EnrichTerminalWire(flat, embedded.Groups[1].Value, embedded.Index);
        }
        foreach (var raw in flat.Split('\n'))
        {
            var line = raw.Trim();
            if (line.Length == 0)
            {
                continue;
            }
            var payload = PrivmsgBody(line) ?? line;
            payload = payload.Trim();
            if (!payload.StartsWith("DONE ", StringComparison.OrdinalIgnoreCase)
                && !payload.StartsWith("GIVEUP ", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            if (!payload.Contains(marker, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            if (payload.IndexOf(" " + job.Task + " ", StringComparison.OrdinalIgnoreCase) < 0)
            {
                continue;
            }
            return EnrichTerminalWire(flat, payload, flat.IndexOf(line, StringComparison.Ordinal));
        }
        return null;
    }
}
