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
        var body = text.Trim();
        if (body.Equals("ping", StringComparison.OrdinalIgnoreCase) || body.StartsWith("\u0001PING", StringComparison.OrdinalIgnoreCase))
        {
            return "pong";
        }
        return null;
    }
}
