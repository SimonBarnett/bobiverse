using System.ComponentModel.Composition;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace BobEar.Seat.Cloud;

[PartCreationPolicy(CreationPolicy.NonShared)]
[Export(typeof(CloudSeatOutboxWriter))]
public sealed class CloudSeatOutboxWriter
{
    static readonly HashSet<string> StatusDone = new(StringComparer.OrdinalIgnoreCase)
    {
        "FINISHED", "COMPLETE", "COMPLETED",
    };

    static readonly HashSet<string> StatusFail = new(StringComparer.OrdinalIgnoreCase)
    {
        "ERROR", "FAILED", "EXPIRED", "CANCELLED", "CANCELED",
    };

    static readonly Regex SecretKeys = new(
        @"(?i)(token|password|passwd|secret|api_key|authorization)",
        RegexOptions.Compiled);

    static readonly Regex GitHubPull = new(
        @"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+$",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);

    string _shop = "";
    string _task = "FR";
    string _repo = "";
    string _num = "";
    string _outboxPath = "";
    bool _terminalSent;

    public void BeginJob(string outboxPath, string shop, string task, string repo, string num)
    {
        _outboxPath = outboxPath ?? "";
        _shop = (shop ?? "").Trim();
        _task = (task ?? "FR").Trim().ToUpperInvariant();
        _repo = (repo ?? "").Trim();
        _num = (num ?? "").Trim();
        _terminalSent = false;
    }

    public IReadOnlyList<string> AppendMonitoring(string eventName, string dataJson)
    {
        var payloads = MonitoringPayloads(eventName, dataJson);
        foreach (var payload in payloads)
        {
            AppendOutbox(payload);
        }
        return payloads;
    }

    public string? AppendTerminal(string status, string? pullUrl)
    {
        if (_terminalSent)
        {
            return null;
        }
        var wire = TerminalWire(_task, _repo, _num, status, pullUrl ?? "");
        if (wire.Length == 0)
        {
            return null;
        }
        AppendOutbox(wire);
        _terminalSent = true;
        return wire;
    }

    public static IReadOnlyList<string> MonitoringPayloads(string eventName, string dataJson)
    {
        var kind = (eventName ?? "").Trim().ToLowerInvariant();
        JsonDocument? doc = null;
        try
        {
            doc = string.IsNullOrWhiteSpace(dataJson)
                ? null
                : JsonDocument.Parse(dataJson);
        }
        catch (JsonException)
        {
            doc = null;
        }
        using var _ = doc;
        var root = doc?.RootElement;
        if (kind == "heartbeat" || kind.Length == 0)
        {
            return Array.Empty<string>();
        }
        if (kind == "status")
        {
            var st = JsonString(root, "status");
            return ShopChunks("status " + st.Trim());
        }
        if (kind == "assistant")
        {
            return ShopChunks(JsonString(root, "text"));
        }
        if (kind == "thinking")
        {
            var thought = JsonString(root, "text").Trim();
            return thought.Length == 0 ? Array.Empty<string>() : ShopChunks("thinking " + thought);
        }
        if (kind == "tool_call")
        {
            var name = JsonString(root, "name", "tool").Trim();
            var st = JsonString(root, "status").Trim();
            return ShopChunks($"tool {name} {st}".Trim());
        }
        return Array.Empty<string>();
    }

    public static string TerminalWire(string task, string repo, string num, string status, string pullUrl)
    {
        var st = (status ?? "").Trim().ToUpperInvariant();
        var taskUp = (task ?? "FR").Trim().ToUpperInvariant();
        var repoId = (repo ?? "").Trim();
        var n = (num ?? "").Trim();
        if (StatusDone.Contains(st) && ValidPull(pullUrl))
        {
            return $"DONE {taskUp} {repoId}#{n} {pullUrl.Trim()}";
        }
        if (StatusDone.Contains(st) || StatusFail.Contains(st))
        {
            return $"NACK {taskUp} {repoId}#{n} reason={NackReason(st, pullUrl)}";
        }
        return "";
    }

    public static string NackReason(string status, string pullUrl)
    {
        var st = (status ?? "").Trim().ToUpperInvariant();
        if (StatusDone.Contains(st) && !ValidPull(pullUrl))
        {
            return "cloud_finished_without_pull_url";
        }
        if (st == "ERROR")
        {
            return "cloud_error";
        }
        if (st is "CANCELLED" or "CANCELED")
        {
            return "cloud_cancelled";
        }
        if (st == "FAILED" || StatusFail.Contains(st))
        {
            return "cloud_failed";
        }
        return "cloud_error";
    }

    static bool ValidPull(string? url)
    {
        var u = (url ?? "").Trim();
        return u.Length > 0 && GitHubPull.IsMatch(u);
    }

    static string JsonString(JsonElement? root, string name, string fallback = "")
    {
        if (root is null || root.Value.ValueKind != JsonValueKind.Object)
        {
            return fallback;
        }
        return root.Value.TryGetProperty(name, out var prop) ? prop.GetString() ?? fallback : fallback;
    }

    static IReadOnlyList<string> ShopChunks(string text)
    {
        var flat = string.Join(" ", (text ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        if (flat.Length == 0)
        {
            return Array.Empty<string>();
        }
        if (SecretKeys.IsMatch(flat))
        {
            flat = "redacted";
        }
        var parts = new List<string>();
        while (flat.Length > 0 && parts.Count < 8)
        {
            var take = Math.Min(350, flat.Length);
            parts.Add("cloud: " + flat[..take]);
            flat = flat[take..];
        }
        return parts;
    }

    void AppendOutbox(string payload)
    {
        if (_outboxPath.Length == 0)
        {
            return;
        }
        Directory.CreateDirectory(Path.GetDirectoryName(_outboxPath) ?? ".");
        var prefix = "";
        if (File.Exists(_outboxPath))
        {
            var info = new FileInfo(_outboxPath);
            if (info.Length > 0)
            {
                using var probe = new FileStream(_outboxPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
                probe.Seek(-1, SeekOrigin.End);
                if (probe.ReadByte() != '\n')
                {
                    prefix = "\n";
                }
            }
        }
        var line = prefix + "PRIVMSG " + _shop + " :" + (payload ?? "").Trim() + "\n";
        File.AppendAllText(_outboxPath, line, new System.Text.UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
    }
}