namespace Bobiverse.AgentIrc;

internal static class AgentIrcWire
{
    internal static string Privmsg(string target, string text) => $"PRIVMSG {target} :{text}";

    internal static string FormatPass(string password) => $"PASS {password}";

    internal static string FormatNick(string nick) => $"NICK {nick}";

    internal static string FormatUser(string user, string realName) => $"USER {user} 0 * :{realName}";

    internal static string FormatJoin(string channel) => $"JOIN {channel}";

    /// <summary>Safe log representation; never prints PASS payloads.</summary>
    internal static string RedactForLog(string ircLine)
    {
        if (ircLine.StartsWith("PASS ", StringComparison.OrdinalIgnoreCase))
        {
            return "PASS <redacted>";
        }

        return ircLine;
    }
}