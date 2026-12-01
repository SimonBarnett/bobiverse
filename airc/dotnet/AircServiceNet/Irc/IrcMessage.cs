namespace Bobiverse.AircServiceNet.Irc;

public sealed class IrcMessage
{
    public string? Prefix { get; init; }
    public string Command { get; init; } = "";
    public IReadOnlyList<string> Args { get; init; } = Array.Empty<string>();
    public string? Tags { get; init; }

    public static IrcMessage Parse(string raw)
    {
        var s = raw;
        string? tags = null;
        if (s.StartsWith('@'))
        {
            var sp = s.IndexOf(' ');
            if (sp > 0)
            {
                tags = s[1..sp];
                s = s[(sp + 1)..];
            }
        }

        var prefix = (string?)null;
        if (s.StartsWith(':'))
        {
            var sp = s.IndexOf(' ');
            if (sp < 0)
            {
                return new IrcMessage { Prefix = s[1..], Command = "", Tags = tags };
            }

            prefix = s[1..sp];
            s = s[(sp + 1)..];
        }

        var parts = new List<string>();
        while (!string.IsNullOrEmpty(s))
        {
            if (s.StartsWith(':'))
            {
                parts.Add(s[1..]);
                break;
            }

            var sp = s.IndexOf(' ');
            if (sp < 0)
            {
                parts.Add(s);
                break;
            }

            parts.Add(s[..sp]);
            s = s[(sp + 1)..];
        }

        var cmd = parts.Count > 0 ? parts[0] : "";
        var args = parts.Count > 1 ? parts.GetRange(1, parts.Count - 1) : new List<string>();
        return new IrcMessage { Prefix = prefix, Command = cmd, Args = args, Tags = tags };
    }

    public static string NickFromPrefix(string? prefix)
    {
        if (string.IsNullOrEmpty(prefix))
        {
            return "";
        }

        var bang = prefix.IndexOf('!');
        return bang >= 0 ? prefix[..bang] : prefix;
    }
}