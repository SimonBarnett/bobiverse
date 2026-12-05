using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Cleargiveup;
[Export(typeof(IJeevesCommand))]

public sealed class CleargiveupCommand : IJeevesCommand
{
    public string Name => "cleargiveup";
    public string Description => "Clear give-up, cooldown, and needs_human.";
    public string Syntax => "!cleargiveup <owner/name>#<N>\n!cleargiveup <owner/name>#<N> <seat>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (!api.Auth.May("cleargiveup", request.Nick, request.Account))
            return new[] { api.Auth.DeniedLine("cleargiveup") };
        var bits = request.Text.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length is < 2 or > 3 || !bits[0].Equals("!cleargiveup", StringComparison.OrdinalIgnoreCase) || !bits[1].Contains('#') || !bits[1].Contains('/'))
            return new[] { "use !cleargiveup owner/name#N [seat]" };
        var hash = bits[1].LastIndexOf('#');
        var repo = bits[1][..hash];
        var number = int.Parse(bits[1][(hash + 1)..]);
        var seat = bits.Length == 3 ? bits[2] : null;
        var n = api.Queue.ClearGiveup(repo, number, seat);
        return new[] { $"cleargiveup: {repo}#{number} cleared {n}" + (seat is null ? "" : " seat " + seat) };
    }
}
