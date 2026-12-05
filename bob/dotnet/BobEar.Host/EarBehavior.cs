namespace BobEar.Host;

public static class EarBehavior
{
    public const int MaxPayload = 450;

    public static bool DropConsoleLine(string target, string text, int maxPayload = MaxPayload)
    {
        if (target.EndsWith("_console", StringComparison.OrdinalIgnoreCase) && text.Length > maxPayload)
        {
            return true;
        }
        return false;
    }

    public static string Scrub(string text)
    {
        var chars = text.Select(c => c < 32 ? ' ' : c).ToArray();
        return new string(chars).Replace("  ", " ").Trim();
    }

    public static string TranscriptLine(DateTime utc, string channel, string nick, string text)
    {
        return utc.ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
            + " " + channel + " " + nick + " " + Scrub(text);
    }

    public static bool IsAircReply(string nick, string text)
    {
        if (!nick.EndsWith("_console", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        var body = text.Trim();
        return body == "out" || body == "err" || body == "DONE" || body.StartsWith("UPDATE ", StringComparison.Ordinal);
    }

    public static string FileHandshake(string line)
    {
        var text = line.Trim();
        if (!text.StartsWith("FILE ", StringComparison.Ordinal))
        {
            return "";
        }
        if (text.StartsWith("FILE v1 ", StringComparison.Ordinal) && text.Length > "FILE v1 ".Length)
        {
            return "accept";
        }
        return "refuse";
    }

    public static bool ShopOpAllowed(string line, string machine)
    {
        var text = line.Trim();
        var head = text.Split(' ', 2)[0].ToUpperInvariant();
        if (head is not ("MODE" or "KICK" or "NAMES"))
        {
            return false;
        }
        var shop = "#" + machine.Trim().ToLowerInvariant();
        return text.Contains(shop, StringComparison.OrdinalIgnoreCase);
    }

    public static string? PingReply(string text)
    {
        var body = (text ?? "").Trim();
        if (body.Equals("ping", StringComparison.OrdinalIgnoreCase) || body.StartsWith("\u0001PING", StringComparison.OrdinalIgnoreCase))
        {
            return "pong";
        }
        return null;
    }

    public static string? ShopPingReply(string text, string nick, string machine)
    {
        var direct = PingReply(text);
        if (direct != null)
        {
            return direct;
        }
        var body = (text ?? "").Trim();
        string rest;
        if (body.StartsWith("ping:", StringComparison.OrdinalIgnoreCase))
        {
            rest = body[5..].Trim();
        }
        else if (body.StartsWith("ping ", StringComparison.OrdinalIgnoreCase))
        {
            rest = body[5..].Trim();
        }
        else
        {
            return null;
        }
        var tok = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries).FirstOrDefault() ?? "";
        if (Matches(nick, tok) || Matches(machine, tok))
        {
            return "pong";
        }
        return null;
    }

    static bool Matches(string nick, string selector)
    {
        var n = (nick ?? "").Trim().ToLowerInvariant();
        var sel = (selector ?? "").Trim().ToLowerInvariant().TrimEnd(',', ':', ';', '!', '?');
        if (n.Length == 0 || sel.Length == 0)
        {
            return false;
        }
        if (sel == n)
        {
            return true;
        }
        if (sel.IndexOfAny(new[] { '*', '?' }) >= 0)
        {
            var pattern = "^" + System.Text.RegularExpressions.Regex.Escape(sel).Replace("\\*", ".*").Replace("\\?", ".") + "$";
            return System.Text.RegularExpressions.Regex.IsMatch(n, pattern);
        }
        if (n.StartsWith(sel, StringComparison.Ordinal))
        {
            return true;
        }
        return sel.Length >= 3 && n.Contains(sel, StringComparison.Ordinal);
    }
}
