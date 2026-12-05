using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Help;
[Export(typeof(IJeevesCommand))]

public sealed class HelpCommand : IJeevesCommand
{
    static readonly Dictionary<string,string> Retired = new(StringComparer.OrdinalIgnoreCase)
    {
        ["list"] = "!list -> use !focus",
        ["filter"] = "!filter -> use !focus",
        ["stuck"] = "!stuck -> use !status",
        ["unfocus"] = "!unfocus -> use !focus -",
        ["unignore"] = "!unignore -> use !ignore -",
        ["ignored"] = "!ignored -> use !ignore",
        ["sweep"] = "!sweep -> use !resync",
        ["installtest"] = "!installtest -> use !build installtest",
        ["unpin"] = "!unpin -> use !pin -",
        ["unregister"] = "!unregister -> use !register -",
    };
    static readonly Dictionary<string, DateTime> Last = new(StringComparer.OrdinalIgnoreCase);
    public string Name => "help";
    public string Description => "List commands or one command syntax.";
    public string Syntax => "!help\n!help <command>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (Last.TryGetValue(request.Nick, out var at))
        {
            var wait = 30 - (api.Utc - at).TotalSeconds;
            if (wait > 0) return new[] { $"rate limit: wait {(int)Math.Ceiling(wait)}s before !help again" };
        }
        Last[request.Nick] = api.Utc;
        var parts = request.Text.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length == 1)
        {
            return api.Commands.Select(c => c.Name + " - " + c.Description).DefaultIfEmpty("help - List commands or one command syntax.").ToArray();
        }
        var verb = parts[1].TrimStart('!');
        if (verb.Equals("recycle", StringComparison.OrdinalIgnoreCase) || verb.Equals("startworker", StringComparison.OrdinalIgnoreCase))
            return new[] { "that is a Bob ear command" };
        if (Retired.TryGetValue(verb, out var line)) return new[] { line };
        var cmd = api.Commands.FirstOrDefault(c => c.Name.Equals(verb, StringComparison.OrdinalIgnoreCase));
        if (cmd is null || verb.Equals("help", StringComparison.OrdinalIgnoreCase) && parts.Length > 2)
            return new[] { "unknown command; try !help" };
        if (cmd is null) return new[] { "unknown command; try !help" };
        var syntax = cmd.Syntax.Length > 400 ? cmd.Syntax[..400] : cmd.Syntax;
        return new[] { cmd.Description, syntax };
    }
    public static string? RetiredLine(string verb)
    {
        verb = verb.TrimStart('!');
        if (verb is "recycle" or "startworker") return "that is a Bob ear command";
        return Retired.TryGetValue(verb, out var line) ? line : null;
    }
}
