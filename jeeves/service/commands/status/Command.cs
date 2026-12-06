using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Status;
[Export(typeof(IJeevesCommand))]

public sealed class StatusCommand : IJeevesCommand
{
    public string Name => "status";
    public string Description => "Chair health report.";
    public string Syntax => "!status";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (!request.Text.Trim().Equals("!status", StringComparison.OrdinalIgnoreCase))
            return new[] { "unknown command; try !help" };
        var counts = api.Queue.Counts();
        var age = api.Roster.SecondsSinceRefresh(api.Utc);
        var lines = new List<string>
        {
            $"Jeeves status: version={api.Version} uptime={FormatAge(api.UptimeSeconds)}",
            $"queue: unaccepted={counts.Unaccepted} accepted={counts.Accepted}",
            $"workers: busy={counts.Busy}",
            $"roster: machines={api.Roster.MachineCount} ({api.Roster.MachineIds})",
            "last_resync: roster " + (age is int seconds ? FormatAge(seconds) + " ago" : "n/a"),
            NextLine(api),
        };
        foreach (var hook in api.Webhooks.Ages(api.Utc))
            lines.Add($"webhooks: {hook.Repo} {hook.AgeSeconds}s ago");
        var stuck = api.Queue.StuckLines(api.Utc);
        lines.Add(stuck.Count == 0 ? "stuck: (none)" : "stuck: " + stuck.Count);
        lines.AddRange(stuck);
        return lines;
    }

    internal static string FormatAge(int seconds)
    {
        if (seconds < 0)
        {
            seconds = 0;
        }
        var hours = seconds / 3600;
        var minutes = (seconds % 3600) / 60;
        var remain = seconds % 60;
        return hours + "h " + minutes + "m " + remain + "s";
    }

    static string NextLine(IHostApi api)
    {
        if (api.Queue.Pending is { } pin)
        {
            return "next: " + pin.Kind + " " + pin.Repo + "#" + pin.Number;
        }
        var job = NextJob.Describe();
        return job is null ? "next: (none)" : "next: " + job;
    }
}
