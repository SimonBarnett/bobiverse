using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Assign;
[Export(typeof(IJeevesCommand))]

public sealed class AssignCommand : IJeevesCommand
{
    public string Name => "assign";
    public string Description => "Mark a job for the next bored seat. Names no nick.";
    public string Syntax => "!assign <owner/name> <FR|MRB|UAT|FIX> <number>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (!api.Auth.May("assign", request.Nick, request.Account))
            return new[] { "assign: denied (simon or bob-* ops only)" };
        var bits = request.Text.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length != 4 || !bits[0].Equals("!assign", StringComparison.OrdinalIgnoreCase))
            return new[] { "assign: usage !assign <owner/name> <FR|MRB|UAT|FIX> <number>" };
        if (!bits[1].Contains('/'))
            return new[] { "assign: usage !assign <owner/name> <FR|MRB|UAT|FIX> <number>" };
        var kind = bits[2].ToUpperInvariant();
        if (kind is not ("FR" or "MRB" or "UAT" or "FIX") || !int.TryParse(bits[3], out var number))
            return new[] { "assign: usage !assign <owner/name> <FR|MRB|UAT|FIX> <number>" };
        return new[] { api.Queue.TryAssign(request.Nick, bits[1], kind, number, row => row.DependsOpen ? "Depends-on still open" : null) };
    }
}
