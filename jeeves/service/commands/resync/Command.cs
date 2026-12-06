using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Resync;
[Export(typeof(IJeevesCommand))]

public sealed class ResyncCommand : IJeevesCommand
{
    public string Name => "resync";
    public string Description => "Local queue resync and grant replan.";
    public string Syntax => "!resync\n!resync #<channel>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (!api.Auth.May("resync", request.Nick, request.Account))
            return new[] { api.Auth.DeniedLine("resync") };
        var text = request.Text.Trim();
        if (!text.StartsWith("!resync", StringComparison.OrdinalIgnoreCase))
            return new[] { "use !resync or !resync #channel" };
        var rest = text.Length == 7 ? "" : text[7..].Trim();
        string? channel = null;
        if (rest.Length > 0)
        {
            if (!rest.StartsWith('#')) return new[] { "use !resync or !resync #channel" };
            channel = rest;
        }
        api.Roster.Refresh();
        var ran = api.Resync.Run();
        var github = ResyncWebhook.TryQueueGithubResync();
        var grants = api.Roster.Replan(channel);
        var where = channel ?? "#shops";
        var githubLine = github
            ? "GitHub FR/MRB re-sync queued (webhooks); "
            : "GitHub FR/MRB re-sync not queued (webhooks unreachable); ";
        return new[]
        {
            $"resync: roster refresh requested; {githubLine}"
                + $"queue unaccepted={ran.Unaccepted} accepted={ran.Accepted} purged_ignored={ran.Purged}",
            $"sweep: {where} re-planned; {grants} grant/revoke sent",
        };
    }
}
