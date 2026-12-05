using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Focus;
[Export(typeof(IJeevesCommand))]

public sealed class FocusCommand : IJeevesCommand
{
    public string Name => "focus";
    public string Description => "Queue list, add focus, or remove focus.";
    public string Syntax => "!focus\n!focus all\n!focus <owner/name>\n!focus fr|mrb|uat\n!focus +\n!focus +<n|high|medium|low> <owner/name>\n!focus +<n|high|medium|low> <owner/name>#<N>\n!focus +strict on|off\n!focus +build-jeeves on|off\n!focus -<owner/name>\n!focus -<owner/name>#<N>\n!focus -all";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        var text = request.Text.Trim();
        if (!text.StartsWith("!focus", StringComparison.OrdinalIgnoreCase))
            return new[] { "unknown command; try !help" };
        var rest = text.Length == 6 ? "" : text[6..].Trim();
        if (rest.Length == 0 || rest.Equals("all", StringComparison.OrdinalIgnoreCase) || IsFilter(rest))
            return List(api, rest);
        if (rest == "+") return api.Queue.FocusLines();
        if (rest.StartsWith("+strict", StringComparison.OrdinalIgnoreCase))
        {
            api.Queue.Strict = rest.EndsWith("on", StringComparison.OrdinalIgnoreCase);
            return new[] { "focus: strict " + (api.Queue.Strict ? "on" : "off") };
        }
        if (rest.StartsWith("+build-jeeves", StringComparison.OrdinalIgnoreCase))
        {
            api.Queue.BuildJeevesLock = rest.EndsWith("on", StringComparison.OrdinalIgnoreCase);
            return new[] { "focus: build-jeeves " + (api.Queue.BuildJeevesLock ? "on" : "off") };
        }
        if (rest.StartsWith("+"))
        {
            var bits = rest[1..].Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (bits.Length != 2) return Forms();
            var rank = bits[0] switch { "high" => 1, "medium" => 2, "low" => 3, _ => int.TryParse(bits[0], out var n) ? n : -1 };
            if (rank < 0 || !bits[1].Contains('/')) return Forms();
            int? number = null; var repo = bits[1];
            var hash = repo.LastIndexOf('#');
            if (hash > 0) { number = int.Parse(repo[(hash + 1)..]); repo = repo[..hash]; }
            api.Queue.AddFocus(repo, number, rank);
            return new[] { "focus: added " + bits[1] };
        }
        if (rest.StartsWith("-"))
        {
            var target = rest[1..].Trim();
            if (target.Equals("all", StringComparison.OrdinalIgnoreCase)) { api.Queue.ClearFocus(); return new[] { "focus: cleared" }; }
            if (!target.Contains('/')) return Forms();
            int? number = null; var repo = target;
            var hash = repo.LastIndexOf('#');
            if (hash > 0) { number = int.Parse(repo[(hash + 1)..]); repo = repo[..hash]; }
            api.Queue.RemoveFocus(repo, number);
            return new[] { "focus: removed " + target };
        }
        if (rest.Contains('/')) return List(api, rest);
        return Forms();
    }
    static bool IsFilter(string rest) => rest.Equals("fr", StringComparison.OrdinalIgnoreCase) || rest.Equals("mrb", StringComparison.OrdinalIgnoreCase) || rest.Equals("uat", StringComparison.OrdinalIgnoreCase);
    static IReadOnlyList<string> List(IHostApi api, string rest)
    {
        string? repo = null; string? kind = null;
        if (IsFilter(rest)) kind = rest.ToUpperInvariant();
        else if (rest.Contains('/')) repo = rest;
        else if (rest.Equals("all", StringComparison.OrdinalIgnoreCase) || rest.Length == 0) repo = "all";
        var rows = api.Queue.List(repo, kind);
        var lines = new List<string> { $"{rows.Count} unaccepted (showing {rows.Count})" };
        lines.AddRange(rows.Select(r => $"{r.Kind} {r.Repo}#{r.Number}"));
        return lines;
    }
    static string[] Forms() => new[] { "use !focus, !focus +, or !focus -" };
}
