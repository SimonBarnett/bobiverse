using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Assign;
[Export(typeof(IJeevesCommand))]

public sealed class AssignCommand : IJeevesCommand
{
    public string Name => "assign";
    public string Description => "Mark a job for the next bored seat, or for one shop or seat.";
    public string Syntax => "!assign [seat|#shop] <owner/name> <FR|MRB|UAT|FIX> <number>";
    const string Usage = "assign: usage !assign [seat|#shop] <owner/name> <FR|MRB|UAT|FIX> <number>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (!api.Auth.May("assign", request.Nick, request.Account))
            return new[] { api.Auth.DeniedLine("assign") };
        var bits = request.Text.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length is < 4 or > 5 || !bits[0].Equals("!assign", StringComparison.OrdinalIgnoreCase))
            return new[] { Usage };
        var aimed = bits.Length == 5;
        if (aimed && (bits[1].Contains('/') || bits[1].Length == 0))
            return new[] { Usage };
        var repoAt = aimed ? 2 : 1;
        if (!bits[repoAt].Contains('/'))
            return new[] { Usage };
        var kind = bits[repoAt + 1].ToUpperInvariant();
        if (kind is not ("FR" or "MRB" or "UAT" or "FIX") || !int.TryParse(bits[repoAt + 2], out var number))
            return new[] { Usage };
        var target = aimed ? bits[1] : "";
        var line = api.Queue.TryAssignTo(request.Nick, bits[repoAt], kind, number, row => row.DependsOpen ? "Depends-on still open" : null, target);
        if (target.Length > 0 && line.StartsWith("assign: next bored gets ", StringComparison.Ordinal))
            line = "assign: " + target + " " + line["assign: ".Length..];
        return new[] { line };
    }
}
