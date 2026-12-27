using System.Diagnostics;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace BobEar.Host;

/// <summary>FR #14887: detect interactive Grok CLI sessions so pool polls skip grok usage --json.</summary>
public static class GrokLiveSession
{
    const string SkipReason = "live-cli-session";
    static readonly Regex PartialSessionPid = new("\"pid\"\\s*:\\s*(\\d+)", RegexOptions.CultureInvariant | RegexOptions.Compiled);

    /// <summary>True when a live Grok CLI session would be disrupted by grok usage --json.</summary>
    public static bool InteractiveCliSessionLive(out string reason)
    {
        reason = "";
        var forced = Environment.GetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE");
        if (forced == "1")
        {
            reason = SkipReason;
            return true;
        }
        if (forced == "0")
        {
            return false;
        }
        if (AnyListedSessionProcessLive())
        {
            reason = SkipReason;
            return true;
        }
        try
        {
            if (Process.GetProcessesByName("agent-host").Length > 0)
            {
                reason = SkipReason;
                return true;
            }
        }
        catch (Exception)
        {
        }
        return false;
    }

    static bool AnyListedSessionProcessLive()
    {
        var path = ActiveSessionsPath();
        if (path == null || !File.Exists(path))
        {
            return false;
        }
        string json;
        try
        {
            json = File.ReadAllText(path);
        }
        catch (Exception)
        {
            return false;
        }
        try
        {
            using var doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Array)
            {
                return false;
            }
            foreach (var row in doc.RootElement.EnumerateArray())
            {
                if (!row.TryGetProperty("pid", out var pidEl))
                {
                    continue;
                }
                if (!TryPid(pidEl, out var pid) || pid <= 0)
                {
                    continue;
                }
                if (IsLiveGrokCliPid(pid))
                {
                    return true;
                }
            }
        }
        catch (JsonException)
        {
            // FR #14895: a partly written active_sessions.json must not allow grok usage --json.
            if (AnyLivePidInPartialSessionsJson(json))
            {
                return true;
            }
            if (json.Contains("\"pid\"", StringComparison.Ordinal))
            {
                return true;
            }
            return false;
        }
        catch (Exception)
        {
            return false;
        }
        return false;
    }

    static bool AnyLivePidInPartialSessionsJson(string json)
    {
        foreach (Match match in PartialSessionPid.Matches(json))
        {
            if (!int.TryParse(match.Groups[1].Value, out var pid) || pid <= 0)
            {
                continue;
            }
            if (IsLiveGrokCliPid(pid))
            {
                return true;
            }
        }
        return false;
    }

    static string? ActiveSessionsPath()
    {
        var fixture = Environment.GetEnvironmentVariable("BOB_EAR_GROK_ACTIVE_SESSIONS_FIXTURE");
        if (!string.IsNullOrWhiteSpace(fixture))
        {
            return fixture.Trim();
        }
        var dir = InteractiveGrokDir();
        return dir == null ? null : Path.Combine(dir, "active_sessions.json");
    }

    static string? InteractiveGrokDir()
    {
        var weeklyHome = Environment.GetEnvironmentVariable("BOB_GROK_WEEKLY_USER_HOME");
        if (!string.IsNullOrWhiteSpace(weeklyHome))
        {
            return Path.Combine(weeklyHome.Trim().TrimEnd('\\', '/'), ".grok");
        }
        var authPath = SeatAuth.MachinePath();
        if (!string.IsNullOrWhiteSpace(authPath))
        {
            return Path.GetDirectoryName(authPath);
        }
        return null;
    }

    static bool TryPid(JsonElement el, out int pid)
    {
        pid = 0;
        if (el.ValueKind == JsonValueKind.Number && el.TryGetInt32(out pid))
        {
            return true;
        }
        if (el.ValueKind == JsonValueKind.String && int.TryParse(el.GetString(), out pid))
        {
            return true;
        }
        return false;
    }

    static bool IsLiveGrokCliPid(int pid)
    {
        var treat = Environment.GetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE");
        if (!string.IsNullOrWhiteSpace(treat)
            && int.TryParse(treat.Trim(), out var forced)
            && forced == pid)
        {
            return true;
        }
        try
        {
            using var proc = Process.GetProcessById(pid);
            var name = proc.ProcessName;
            if (name.Equals("grok", StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
            if (name.Equals("agent-host", StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
        }
        catch (Exception)
        {
        }
        return false;
    }
}