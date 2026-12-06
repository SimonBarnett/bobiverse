namespace BobEar.Host;

/// <summary>Who is in this machine's shop, from NAMES plus join and leave.</summary>
public static class ShopRoster
{
    static readonly object Gate = new();
    static readonly HashSet<string> Members = new(StringComparer.OrdinalIgnoreCase);
    static readonly HashSet<string> Building = new(StringComparer.OrdinalIgnoreCase);
    static bool Ready;
    static bool BuildingNames;
    static string Shop = "";

    public static void Reset()
    {
        lock (Gate)
        {
            Members.Clear();
            Building.Clear();
            Ready = false;
            BuildingNames = false;
            Shop = "";
        }
    }

    public static bool TryMembers(string machine, out HashSet<string> members)
    {
        lock (Gate)
        {
            members = new HashSet<string>(Members, StringComparer.OrdinalIgnoreCase);
            return Ready && Shop.Equals(Channel(machine), StringComparison.OrdinalIgnoreCase);
        }
    }

    public static void Note(string machine, string raw)
    {
        var shop = Channel(machine);
        var line = (raw ?? "").Trim();
        if (line.Length == 0)
        {
            return;
        }
        line = Untag(line);
        var parts = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        var cmd = Command(parts);
        var chan = ChannelToken(parts);
        if (cmd == "353" && chan == shop)
        {
            lock (Gate)
            {
                if (!BuildingNames || !Shop.Equals(shop, StringComparison.OrdinalIgnoreCase))
                {
                    Building.Clear();
                    BuildingNames = true;
                    Shop = shop;
                }
                var namesAt = line.IndexOf(" :", StringComparison.Ordinal);
                if (namesAt >= 0)
                {
                    foreach (var token in line[(namesAt + 2)..].Split(' ', StringSplitOptions.RemoveEmptyEntries))
                    {
                        var nick = Clean(token);
                        if (nick.Length > 0)
                        {
                            Building.Add(nick);
                        }
                    }
                }
            }
            return;
        }
        if (cmd == "366" && chan == shop)
        {
            lock (Gate)
            {
                Members.Clear();
                foreach (var nick in Building)
                {
                    Members.Add(nick);
                }
                Building.Clear();
                BuildingNames = false;
                Ready = true;
                Shop = shop;
            }
            return;
        }
        var speaker = Speaker(line);
        if (speaker.Length == 0 || parts.Length < 3)
        {
            return;
        }
        var verb = cmd;
        if (verb == "JOIN" && chan == shop)
        {
            lock (Gate)
            {
                if (Ready && Shop.Equals(shop, StringComparison.OrdinalIgnoreCase))
                {
                    Members.Add(speaker);
                }
            }
            return;
        }
        if ((verb == "PART" || verb == "KICK") && chan == shop)
        {
            var gone = verb == "KICK" && parts.Length >= 4 ? Clean(parts[3]) : speaker;
            lock (Gate)
            {
                if (Ready && Shop.Equals(shop, StringComparison.OrdinalIgnoreCase))
                {
                    Members.Remove(gone);
                }
            }
            return;
        }
        if (verb == "QUIT")
        {
            lock (Gate)
            {
                Members.Remove(speaker);
            }
        }
    }

    public static string Channel(string machine)
    {
        return "#" + (machine ?? "").Trim().ToLowerInvariant();
    }

    static string Untag(string line)
    {
        var text = line.Trim();
        if (text.StartsWith('@'))
        {
            var cut = text.IndexOf(' ');
            if (cut > 0)
            {
                text = text[(cut + 1)..].TrimStart();
            }
        }
        return text;
    }

    static string Command(string[] parts)
    {
        foreach (var token in parts)
        {
            if (token.StartsWith(':'))
            {
                continue;
            }
            return token.ToUpperInvariant();
        }
        return "";
    }

    static string ChannelToken(string[] parts)
    {
        foreach (var token in parts)
        {
            var text = token.TrimStart(':');
            if (text.StartsWith('#'))
            {
                return ChannelOf(text);
            }
        }
        return "";
    }

    static string ChannelOf(string token)
    {
        var text = (token ?? "").Trim().TrimStart(':');
        var cut = text.IndexOfAny(new[] { ' ', ':' });
        if (cut >= 0)
        {
            text = text[..cut];
        }
        return text.ToLowerInvariant();
    }

    static string Speaker(string line)
    {
        if (!line.StartsWith(':'))
        {
            return "";
        }
        var end = line.IndexOf(' ');
        if (end < 2)
        {
            return "";
        }
        var host = line[1..end];
        var bang = host.IndexOf('!');
        return Clean(bang > 0 ? host[..bang] : host);
    }

    static string Clean(string nick)
    {
        return (nick ?? "").Trim().TrimStart('@', '+', '%', '&', '~', ':');
    }
}
