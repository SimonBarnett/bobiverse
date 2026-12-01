namespace Bobiverse.AgentIrc.Inbound;

/// <summary>Parse PRIVMSG / NOTICE wire lines (optional IRCv3 tags).</summary>
public static class IrcInboundParser
{
    public static bool TryParse(string? line, out AgentIrcInboundMessage? message)
    {
        message = null;
        if (string.IsNullOrWhiteSpace(line))
        {
            return false;
        }

        var rest = line.TrimEnd('\r', '\n');
        if (rest.StartsWith("@", StringComparison.Ordinal))
        {
            var sp = rest.IndexOf(' ');
            if (sp < 0)
            {
                return false;
            }

            rest = rest[(sp + 1)..].TrimStart();
        }

        if (!rest.StartsWith(":", StringComparison.Ordinal))
        {
            return false;
        }

        var nickEnd = rest.IndexOf('!', StringComparison.Ordinal);
        if (nickEnd < 0)
        {
            nickEnd = rest.IndexOf(' ', StringComparison.Ordinal);
        }

        if (nickEnd < 0)
        {
            return false;
        }

        var nick = rest[1..nickEnd];
        var cmdStart = rest.IndexOf(' ', nickEnd);
        if (cmdStart < 0)
        {
            return false;
        }

        cmdStart++;
        var nextSpace = rest.IndexOf(' ', cmdStart);
        if (nextSpace < 0)
        {
            return false;
        }

        var cmd = rest[cmdStart..nextSpace];
        AgentIrcInboundKind? kind = cmd.ToUpperInvariant() switch
        {
            "PRIVMSG" => AgentIrcInboundKind.Privmsg,
            "NOTICE" => AgentIrcInboundKind.Notice,
            _ => null,
        };

        if (kind is null)
        {
            return false;
        }

        var targetStart = nextSpace + 1;
        var colon = rest.IndexOf(" :", targetStart, StringComparison.Ordinal);
        if (colon < 0)
        {
            return false;
        }

        var target = rest[targetStart..colon].Trim();
        var payload = rest[(colon + 2)..];
        message = new AgentIrcInboundMessage(kind.Value, nick, target, payload);
        return true;
    }

    public static bool TryExtractLiveNickFrom001(string line, out string? nick)
    {
        nick = null;
        if (string.IsNullOrEmpty(line) || !line.Contains(" 001 ", StringComparison.Ordinal))
        {
            return false;
        }

        var parts = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        for (var i = 0; i < parts.Length - 1; i++)
        {
            if (parts[i] == "001")
            {
                nick = parts[i + 1];
                return nick.Length > 0;
            }
        }

        return false;
    }

    public static bool TryExtractNickChange(string line, string? ownNickPrefix, out string? newNick)
    {
        newNick = null;
        if (string.IsNullOrEmpty(line) || !line.Contains(" NICK ", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        if (!string.IsNullOrEmpty(ownNickPrefix) &&
            !line.Contains(ownNickPrefix, StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }

        var idx = line.LastIndexOf(" NICK ", StringComparison.OrdinalIgnoreCase);
        if (idx < 0)
        {
            return false;
        }

        var tail = line[(idx + 6)..].TrimStart();
        if (tail.StartsWith(":", StringComparison.Ordinal))
        {
            newNick = tail[1..].Trim();
            return newNick.Length > 0;
        }

        return false;
    }
}