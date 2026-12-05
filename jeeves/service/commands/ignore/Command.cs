using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Ignore;
[Export(typeof(IJeevesCommand))]

public sealed class IgnoreCommand : IJeevesCommand
{
    public string Name => "ignore";
    public string Description => "List, add, or remove an ignored repo.";
    public string Syntax => "!ignore\n!ignore +<owner/name>\n!ignore -<owner/name>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        var text = request.Text.Trim();
        if (text.Equals("!ignore", StringComparison.OrdinalIgnoreCase))
        {
            if (api.Queue.Ignored.Count == 0) return new[] { "ignored: (none)" };
            var lines = new List<string> { $"ignored ({api.Queue.Ignored.Count}):" };
            lines.AddRange(api.Queue.Ignored);
            return lines;
        }
        var rest = text.StartsWith("!ignore", StringComparison.OrdinalIgnoreCase) ? text[7..].Trim() : "";
        if (rest.Length < 2 || (rest[0] != '+' && rest[0] != '-')) return Forms();
        var repo = rest[1..].Trim();
        if (!repo.Contains('/') || repo.Contains(' ')) return Forms();
        if (!api.Auth.May("ignore", request.Nick, request.Account)) return new[] { api.Auth.DeniedLine("ignore") };
        if (rest[0] == '+')
        {
            var already = api.Queue.Ignored.Contains(repo);
            api.Queue.Ignore(repo);
            var purged = api.Queue.PurgeIgnored();
            return new[] { already ? $"ignore: already ignoring {repo} (purged {purged} queued)" : $"ignore: now ignoring {repo} (purged {purged} queued)" };
        }
        api.Queue.Unignore(repo);
        return new[] { $"unignore: resumed {repo} (new events only)" };
    }
    static string[] Forms() => new[] { "use !ignore, !ignore +owner/name, or !ignore -owner/name" };
}
