using System.Composition;
using Bobiverse.AgentBase;

namespace Bobiverse.SeatWorker;

/// <summary>
/// Cursor cloud agent for a shop seat. Weights come from BaseAgent.
/// The remote agent never sees the outbox; this part writes monitoring lines and DONE or NACK.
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
        BaseAgent? row = _weights.Bob();
        if (row == null || string.IsNullOrWhiteSpace(row.Model))
        {
            Write(job, Nack(job));
            Write(job, "reason=no_model");
            return;
        }
        var launch = new CloudLaunch
        {
            Model = row.Model,
            Repo = job.Repo,
            Prompt = job.Prompt,
            McpServers = ServersFor(row),
        };
        CloudSnapshot snap = _agents.Launch(launch, job.ApiKey);
        var seen = 0;
        seen = Relay(job, snap.Events, seen);
        var status = snap.Status;
        var pr = snap.PrUrl;
        var id = snap.AgentId;
        for (var i = 0; i < 60 && !Terminal(status); i++)
        {
            if (string.IsNullOrWhiteSpace(id)) break;
            snap = _agents.Poll(id, job.ApiKey);
            seen = Relay(job, snap.Events, seen);
            status = snap.Status;
            if (!string.IsNullOrWhiteSpace(snap.PrUrl)) pr = snap.PrUrl;
        }
        if (IsDone(status) && pr.Contains("/pull/", StringComparison.OrdinalIgnoreCase))
            Write(job, $"DONE {job.Task.ToUpperInvariant()} {job.Repo}#{job.Number} {pr}");
        else
        {
            Write(job, Nack(job));
            Write(job, "reason=" + (string.IsNullOrWhiteSpace(status) ? "no_pull" : status.ToLowerInvariant()));
        }
    }

    static int Relay(SeatJob job, IReadOnlyList<string> events, int seen)
    {
        for (var i = seen; i < events.Count; i++)
        {
            var line = (events[i] ?? "").Trim();
            if (line.Length == 0) continue;
            Write(job, "cloud: " + line);
        }
        return events.Count;
    }

    static bool Terminal(string status)
    {
        var st = (status ?? "").Trim().ToUpperInvariant();
        return st is "FINISHED" or "COMPLETE" or "COMPLETED" or "ERROR" or "FAILED" or "EXPIRED" or "CANCELLED" or "CANCELED";
    }

    static bool IsDone(string status)
    {
        var st = (status ?? "").Trim().ToUpperInvariant();
        return st is "FINISHED" or "COMPLETE" or "COMPLETED";
    }

    static string Nack(SeatJob job) => $"NACK {job.Task.ToUpperInvariant()} {job.Repo}#{job.Number}";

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
