using System.Composition;
using System.Text;
using Bobiverse.AgentBase;

namespace Bobiverse.SeatWorker;

/// <summary>
/// Cursor cloud agent for a shop seat. Weights come from BaseAgent.
/// The remote agent never sees the outbox. This part writes the shop line from the API result:
/// HTTP 2xx on a finished run is DONE; any other HTTP status is GIVEUP with that code.
/// </summary>
[Export(typeof(ISeatWorker))]
public sealed class CloudCursorWorker : ISeatWorker
{
    readonly ICloudAgents _agents;
    readonly IBobWeights _weights;

    [ImportingConstructor]
    public CloudCursorWorker(ICloudAgents agents, IBobWeights weights)
    {
        _agents = agents;
        _weights = weights;
    }

    public string Name => "cloud";

    public static IReadOnlyList<McpServer> ServersFor(BaseAgent row)
    {
        if (row.EnabledMcps == null) return Array.Empty<McpServer>();
        var servers = new List<McpServer>();
        foreach (string id in row.EnabledMcps)
        {
            if (BaseAgent.McpHosts.TryGetValue(id, out string? url))
                servers.Add(new McpServer(id, url));
        }
        return servers;
    }

    public void Run(SeatJob job)
    {
        if (string.IsNullOrWhiteSpace(job.ApiKey))
        {
            Write(job, Nack(job));
            Write(job, "reason=no_cloud_key");
            return;
        }
        CloudSnapshot snap;
        if (!string.IsNullOrWhiteSpace(job.AgentId))
        {
            snap = new CloudSnapshot { AgentId = job.AgentId.Trim(), Status = "RUNNING", Code = 200 };
        }
        else
        {
            BaseAgent? row = _weights.Bob();
            if (row == null || string.IsNullOrWhiteSpace(row.Model))
            {
                Write(job, Nack(job));
                Write(job, "reason=no_model");
                return;
            }
            snap = _agents.Launch(new CloudLaunch
            {
                Model = row.Model,
                Repo = job.Repo,
                Prompt = job.Prompt,
                McpServers = ServersFor(row),
            }, job.ApiKey);
        }
        if (snap.Code >= 400)
        {
            GiveUp(job, HttpGiveUpReason(snap.Code, snap.ErrorCode));
            return;
        }
        var seen = 0;
        seen = Relay(_talk, job, snap.Events, seen);
        var status = snap.Status;
        var pr = snap.PrUrl;
        var id = snap.AgentId;
        var code = snap.Code;
        var httpError = snap.ErrorCode;
        Beat(status);
        if (!string.IsNullOrWhiteSpace(id))
        {
            foreach (var step in _agents.Watch(id, job.ApiKey))
            {
                Relay(_talk, job, step.Events, 0);
                if (!string.IsNullOrWhiteSpace(step.Status)) status = step.Status;
                if (step.Code > 0) code = step.Code;
                if (!string.IsNullOrWhiteSpace(step.ErrorCode)) httpError = step.ErrorCode;
                if (!string.IsNullOrWhiteSpace(step.PrUrl)) pr = step.PrUrl;
                Beat(string.IsNullOrWhiteSpace(step.Status) ? status : step.Status);
                if (code >= 400 || !StillGoing(status)) break;
            }
        }
        if (code >= 400)
        {
            Flush(job);
            GiveUp(job, HttpGiveUpReason(code, httpError));
            return;
        }
        Flush(job);
        if (IsDone(status))
        {
            var line = $"DONE {job.Task.ToUpperInvariant()} {job.Repo}#{job.Number}";
            if (pr.Contains("/pull/", StringComparison.OrdinalIgnoreCase)) line += " " + pr;
            Write(job, line);
            return;
        }
        Flush(job);
        var reason = string.IsNullOrWhiteSpace(status) ? "no_status" : status.Trim().ToUpperInvariant();
        GiveUp(job, reason);
    }

    static void Beat(string status)
    {
        var line = "status " + (string.IsNullOrWhiteSpace(status) ? "unknown" : status.Trim());
        Console.Out.WriteLine(line);
        Console.Out.Flush();
    }

    readonly ShopTalk _talk = new();

    static int Relay(ShopTalk talk, SeatJob job, IReadOnlyList<string> events, int seen)
    {
        for (var i = seen; i < events.Count; i++)
        {
            foreach (var line in talk.Push((events[i] ?? "").Trim()))
                Say(job, line);
        }
        return events.Count;
    }

    void Flush(SeatJob job)
    {
        foreach (var line in _talk.Flush())
            Say(job, line);
    }

    static void Say(SeatJob job, string line)
    {
        Write(job, line);
        Console.Out.WriteLine(line);
        Console.Out.Flush();
    }

    public sealed class ShopTalk
    {
        string _last = "";
        readonly StringBuilder _hold = new();

        public IReadOnlyList<string> Push(string line)
        {
            var found = new List<string>();
            if (line.Length == 0) return found;
            if (line.StartsWith("tool ", StringComparison.Ordinal))
                return found;
            if (line.StartsWith("thinking ", StringComparison.Ordinal) || _hold.Length > 0 && !line.StartsWith("status ", StringComparison.Ordinal) && !line.StartsWith("error ", StringComparison.Ordinal))
            {
                var chunk = line.StartsWith("thinking ", StringComparison.Ordinal) ? line["thinking ".Length..] : line;
                if (_hold.Length == 0)
                    _hold.Append(line.StartsWith("thinking ", StringComparison.Ordinal) ? "thinking " + chunk.TrimStart() : chunk.TrimStart());
                else
                    HttpCloudAgents.AppendDelta(_hold, chunk.Trim());
                if (!Ends(_hold)) return found;
                Emit(_hold.ToString(), found);
                _hold.Clear();
                return found;
            }
            Emit(line, found);
            return found;
        }

        public IReadOnlyList<string> Flush()
        {
            var found = new List<string>();
            if (_hold.Length == 0) return found;
            Emit(_hold.ToString(), found);
            _hold.Clear();
            return found;
        }

        void Emit(string line, List<string> found)
        {
            var text = string.Join(' ', line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
            if (text.Length == 0 || text == _last) return;
            _last = text;
            found.Add(text);
        }

        static bool Ends(StringBuilder text)
        {
            for (var i = text.Length - 1; i >= 0; i--)
            {
                if (char.IsWhiteSpace(text[i])) continue;
                return text[i] is '.' or '!' or '?';
            }
            return false;
        }
    }

    static bool StillGoing(string status)
    {
        var st = (status ?? "").Trim().ToUpperInvariant();
        return st is "" or "RUNNING" or "ACTIVE" or "CREATING" or "IDLE";
    }

    static bool Terminal(string status)
    {
        var st = (status ?? "").Trim().ToUpperInvariant();
        return st is "FINISHED" or "COMPLETE" or "COMPLETED" or "ERROR" or "FAILED" or "EXPIRED" or "CANCELLED" or "CANCELED" or "HTTP";
    }

    static bool IsDone(string status)
    {
        var st = (status ?? "").Trim().ToUpperInvariant();
        return st is "FINISHED" or "COMPLETE" or "COMPLETED";
    }

    static string Nack(SeatJob job) => $"NACK {job.Task.ToUpperInvariant()} {job.Repo}#{job.Number}";

    public static string HttpGiveUpReason(int statusCode, string? errorCode)
    {
        var reason = "http-" + statusCode;
        if (!string.IsNullOrWhiteSpace(errorCode))
            reason += ":" + errorCode.Trim();
        return reason;
    }

    static void GiveUp(SeatJob job, string reason)
    {
        var clean = new string((reason ?? "").Where(ch => char.IsLetterOrDigit(ch) || ch is '-' or '_' or ':').ToArray());
        if (clean.Length == 0) clean = "error";
        Write(job, $"GIVEUP {job.Task.ToUpperInvariant()} {job.Repo}#{job.Number} reason={clean}");
    }

    public static void Write(SeatJob job, string payload)
    {
        var text = (payload ?? "").Trim();
        if (text.Length == 0) return;
        var path = job.OutboxPath;
        var dir = Path.GetDirectoryName(path);
        if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
        var prefix = "";
        if (File.Exists(path))
        {
            var raw = File.ReadAllBytes(path);
            if (raw.Length > 0 && raw[^1] != (byte)'\n' && raw[^1] != (byte)'\r')
                prefix = "\n";
        }
        File.AppendAllText(path, prefix + $"PRIVMSG {job.Shop} :{text}\n");
    }
}
