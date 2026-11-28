// FR #9805: ACK/DONE/NACK/GIVEUP/!bored wire helpers (parity with Python outbox regexes).
using System.Text.RegularExpressions;

namespace Bobiverse.WorkerNet;

internal static partial class OutboxWire
{
    private static readonly Regex AckRx = MyRegexAck();
    private static readonly Regex DoneRx = MyRegexDone();
    private static readonly Regex FreeRx = MyRegexFree();
    private static readonly Regex BoredRx = MyRegexBored();
    private static readonly Regex PrivMsgRx = MyRegexPrivMsg();

    internal static bool IsAck(string payload) => AckRx.IsMatch(payload ?? "");
    internal static bool IsDone(string payload) => DoneRx.IsMatch(payload ?? "");
    internal static bool IsFree(string payload) => FreeRx.IsMatch(payload ?? "");
    internal static bool IsBored(string payload) => BoredRx.IsMatch(payload ?? "");

    internal static bool TryParsePrivMsg(string line, out string target, out string payload)
    {
        target = "";
        payload = "";
        var ln = (line ?? "").Trim();
        if (ln.Length == 0)
        {
            return false;
        }

        var m = PrivMsgRx.Match(ln);
        if (m.Success)
        {
            target = m.Groups[1].Value.Trim();
            payload = m.Groups[2].Value.Trim();
            return true;
        }

        target = "";
        payload = ln;
        return true;
    }

    internal static string? JobKey(string payload)
    {
        var p = (payload ?? "").Trim();
        if (p.Length == 0)
        {
            return null;
        }

        var parts = p.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length < 2)
        {
            return null;
        }

        var verb = parts[0];
        if (!verb.Equals("ACK", StringComparison.OrdinalIgnoreCase)
            && !verb.Equals("DONE", StringComparison.OrdinalIgnoreCase)
            && !verb.Equals("NACK", StringComparison.OrdinalIgnoreCase)
            && !verb.Equals("GIVEUP", StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }

        return parts[1].Trim();
    }

    [GeneratedRegex(@"(?i)^ACK\b")]
    private static partial Regex MyRegexAck();

    [GeneratedRegex(@"(?i)^DONE\b")]
    private static partial Regex MyRegexDone();

    [GeneratedRegex(@"(?i)^(NACK|GIVEUP)\b")]
    private static partial Regex MyRegexFree();

    [GeneratedRegex(@"(?i)^!bored\b")]
    private static partial Regex MyRegexBored();

    [GeneratedRegex(@"(?i)^PRIVMSG\s+(\S+)\s*:?(.*)$")]
    private static partial Regex MyRegexPrivMsg();
}