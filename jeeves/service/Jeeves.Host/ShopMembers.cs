namespace Jeeves.Host;

public sealed class ShopMembers
{
    readonly Dictionary<string, HashSet<string>> _live = new(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string, HashSet<string>> _building = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _known = new(StringComparer.OrdinalIgnoreCase);

    public bool Tracks(string channel) => _known.Contains(Key(channel));

    public bool In(string channel, string nick)
    {
        if (!Tracks(channel) || string.IsNullOrWhiteSpace(nick))
        {
            return false;
        }
        return _live.TryGetValue(Key(channel), out var set) && set.Contains(nick);
    }

    public IReadOnlyList<string> Apply(string line)
    {
        var left = new List<string>();
        var raw = (line ?? "").Trim();
        if (raw.Length == 0)
        {
            return left;
        }
        var cmd = Token(raw, raw.StartsWith(":", StringComparison.Ordinal) ? 1 : 0);
        if (cmd.Equals("JOIN", StringComparison.OrdinalIgnoreCase))
        {
            var nick = PrefixNick(raw);
            var channel = JoinChannel(raw);
            if (nick.Length > 0 && channel.Length > 0)
            {
                Room(channel).Add(nick);
                _known.Add(Key(channel));
            }
            return left;
        }
        if (cmd.Equals("PART", StringComparison.OrdinalIgnoreCase))
        {
            var nick = PrefixNick(raw);
            var channel = Token(raw, 2);
            if (nick.Length > 0 && channel.StartsWith("#", StringComparison.Ordinal))
            {
                if (Room(channel).Remove(nick))
                {
                    left.Add(nick);
                }
                _known.Add(Key(channel));
            }
            return left;
        }
        if (cmd.Equals("QUIT", StringComparison.OrdinalIgnoreCase))
        {
            var nick = PrefixNick(raw);
            if (nick.Length > 0)
            {
                foreach (var set in _live.Values)
                {
                    set.Remove(nick);
                }
                left.Add(nick);
            }
            return left;
        }
        if (cmd.Equals("KICK", StringComparison.OrdinalIgnoreCase))
        {
            var channel = Token(raw, 2);
            var nick = Token(raw, 3);
            if (nick.Length > 0 && channel.StartsWith("#", StringComparison.Ordinal) && Room(channel).Remove(nick))
            {
                left.Add(nick);
                _known.Add(Key(channel));
            }
            return left;
        }
        if (cmd.Equals("NICK", StringComparison.OrdinalIgnoreCase))
        {
            var oldNick = PrefixNick(raw);
            var newNick = Token(raw, 2).TrimStart(':');
            if (oldNick.Length > 0 && newNick.Length > 0)
            {
                foreach (var set in _live.Values)
                {
                    if (set.Remove(oldNick))
                    {
                        set.Add(newNick);
                    }
                }
            }
            return left;
        }
        if (cmd == "353")
        {
            var channel = NamesChannel(raw);
            if (channel.Length == 0)
            {
                return left;
            }
            if (!_building.TryGetValue(Key(channel), out var build))
            {
                build = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                _building[Key(channel)] = build;
            }
            var colon = raw.IndexOf(" :", StringComparison.Ordinal);
            if (colon >= 0)
            {
                foreach (var token in raw.Substring(colon + 2).Split(' ', StringSplitOptions.RemoveEmptyEntries))
                {
                    var nick = token.TrimStart('@', '%', '+', '~', '&');
                    if (nick.Length > 0)
                    {
                        build.Add(nick);
                    }
                }
            }
            return left;
        }
        if (cmd == "366")
        {
            var channel = NamesChannel(raw);
            if (channel.Length == 0)
            {
                return left;
            }
            var key = Key(channel);
            _building.TryGetValue(key, out var build);
            _live[key] = build ?? new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            _building.Remove(key);
            _known.Add(key);
        }
        return left;
    }

    HashSet<string> Room(string channel)
    {
        var key = Key(channel);
        if (!_live.TryGetValue(key, out var set))
        {
            set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            _live[key] = set;
        }
        return set;
    }

    static string Key(string channel) => (channel ?? "").Trim().TrimStart('#').ToLowerInvariant();

    static string PrefixNick(string line)
    {
        if (!line.StartsWith(":", StringComparison.Ordinal))
        {
            return "";
        }
        var end = line.IndexOfAny(new[] { '!', ' ' });
        if (end < 2)
        {
            return "";
        }
        return line.Substring(1, end - 1);
    }

    static string JoinChannel(string line)
    {
        var at = line.IndexOf(" JOIN ", StringComparison.OrdinalIgnoreCase);
        if (at < 0)
        {
            return "";
        }
        var rest = line.Substring(at + 6).Trim();
        var token = rest.Split(' ')[0].TrimStart(':');
        return token.StartsWith("#", StringComparison.Ordinal) ? token : "";
    }

    static string NamesChannel(string line)
    {
        var parts = line.Split(' ');
        for (var i = 0; i < parts.Length; i++)
        {
            if (parts[i] is "=" or "*" or "@" && i + 1 < parts.Length && parts[i + 1].StartsWith("#", StringComparison.Ordinal))
            {
                return parts[i + 1];
            }
        }
        foreach (var part in parts)
        {
            if (part.StartsWith("#", StringComparison.Ordinal))
            {
                return part;
            }
        }
        return "";
    }

    static string Token(string line, int index)
    {
        var parts = line.Split(' ');
        return index < parts.Length ? parts[index] : "";
    }
}
