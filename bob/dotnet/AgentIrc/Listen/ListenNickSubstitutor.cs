using System.Text.RegularExpressions;

namespace Bobiverse.AgentIrc.Listen;

public static class ListenNickSubstitutor
{
    public const string NickToken = "{nick}";

    public static string SubstituteNick(string pattern, string liveNick)
    {
        ArgumentNullException.ThrowIfNull(pattern);
        var nick = liveNick ?? string.Empty;
        // Regex.Escape does not escape ']' — nicks like [bob] must stay literal in the compiled pattern.
        var escaped = Regex.Escape(nick).Replace("]", "\\]", StringComparison.Ordinal);
        return pattern.Replace(NickToken, escaped, StringComparison.Ordinal);
    }
}