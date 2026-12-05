using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Pin;
[Export(typeof(IJeevesCommand))]

public sealed class PinCommand : IJeevesCommand
{
    public string Name => "pin";
    public string Description => "Pin or clear require_machine.";
    public string Syntax => "!pin +<owner/name>#<N> <machine>\n!pin -<owner/name>#<N>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (!api.Auth.May("pin", request.Nick, request.Account))
            return new[] { api.Auth.DeniedLine("pin") };
        var bits = request.Text.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length < 2 || !bits[0].Equals("!pin", StringComparison.OrdinalIgnoreCase))
            return Forms();
        var spec = bits[1];
        if (spec.Length < 2 || (spec[0] != '+' && spec[0] != '-')) return Forms();
        var id = spec[1..];
        var hash = id.LastIndexOf('#');
        if (hash < 1 || !id.Contains('/')) return Forms();
        var repo = id[..hash];
        if (!int.TryParse(id[(hash + 1)..], out var number)) return Forms();
        if (spec[0] == '+')
        {
            if (bits.Length != 3) return Forms();
            return new[] { api.Queue.Pin(repo, number, bits[2]) };
        }
        return new[] { api.Queue.Unpin(repo, number) };
    }
    static string[] Forms() => new[] { "use !pin +owner/name#N machine or !pin -owner/name#N" };
}
