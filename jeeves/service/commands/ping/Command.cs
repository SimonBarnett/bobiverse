using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Ping;
[Export(typeof(IJeevesCommand))]

public sealed class PingCommand : IJeevesCommand
{
    public string Name => "ping";
    public string Description => "Reply pong.";
    public string Syntax => "ping\nping <glob>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        var text = request.Text.Trim();
        if (text.StartsWith("!", StringComparison.Ordinal))
        {
            text = text[1..].Trim();
        }
        var bits = text.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length == 0 || !bits[0].Equals("ping", StringComparison.OrdinalIgnoreCase)) return Array.Empty<string>();
        if (bits.Length == 1) return new[] { "pong" };
        if (!request.IsPm && !Glob(bits[1], api.ChairNick)) return Array.Empty<string>();
        return new[] { "pong" };
    }
    static bool Glob(string pattern, string nick)
    {
        var rx = "^" + System.Text.RegularExpressions.Regex.Escape(pattern).Replace("\\*", ".*").Replace("\\?", ".") + "$";
        return System.Text.RegularExpressions.Regex.IsMatch(nick, rx, System.Text.RegularExpressions.RegexOptions.IgnoreCase);
    }
}
