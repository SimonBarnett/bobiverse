using System.Text.RegularExpressions;

namespace Bobiverse.AgentIrc.Listen;

public static class ListenNickSubstitutor
{
    public const string NickToken = "{nick}";

    public static string SubstituteNick(string pattern, string liveNick)
    {
        ArgumentNullException.ThrowIfNull(pattern);
        var nick = liveNick ?? string.Empty;
        return pattern.Replace(NickToken, Regex.Escape(nick), StringComparison.Ordinal);
    }
}