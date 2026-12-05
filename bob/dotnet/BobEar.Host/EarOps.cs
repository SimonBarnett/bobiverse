namespace BobEar.Host;

public sealed class EarOps
{
    readonly Dictionary<string, HashSet<string>> _ops = new(StringComparer.OrdinalIgnoreCase);

    public bool IsOp(string channel, string nick)
    {
        if (string.IsNullOrWhiteSpace(channel) || string.IsNullOrWhiteSpace(nick))
        {
            return false;
        }
        return _ops.TryGetValue(channel, out var set) && set.Contains(nick);
    }

    public void Note(string raw)
    {
        var line = raw.Trim();
        if (line.Contains(" 353 ", StringComparison.Ordinal))
        {
            NoteNames(line);
            return;
        }
        var modeAt = line.IndexOf(" MODE ", StringComparison.OrdinalIgnoreCase);
        if (modeAt >= 0)
        {
            NoteMode(line[(modeAt + " MODE ".Length)..]);
        }
    }

    void NoteNames(string line)
    {
        var colon = line.IndexOf(" :", StringComparison.Ordinal);
        if (colon < 0)
        {
            return;
        }
        var channel = line[..colon].Split(' ', StringSplitOptions.RemoveEmptyEntries).LastOrDefault(token => token.StartsWith("#", StringComparison.Ordinal));
        if (channel == null)
        {
            return;
        }
        var set = Set(channel);
        foreach (var token in line[(colon + 2)..].Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            var (nick, op) = SplitPrefix(token);
            if (nick.Length == 0)
            {
                continue;
            }
            if (op)
            {
                set.Add(nick);
            }
            else
            {
                set.Remove(nick);
            }
        }
    }

    void NoteMode(string rest)
    {
        var parts = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length < 2 || !parts[0].StartsWith("#", StringComparison.Ordinal))
        {
            return;
        }
        var set = Set(parts[0]);
        var modes = parts[1];
        var adding = true;
        var arg = 2;
        foreach (var ch in modes)
        {
            if (ch == '+')
            {
                adding = true;
                continue;
            }
            if (ch == '-')
            {
                adding = false;
                continue;
            }
            if (ch is not ('o' or 'h' or 'q' or 'a' or 'v'))
            {
                continue;
            }
            if (arg >= parts.Length)
            {
                break;
            }
            var nick = parts[arg++];
            if (adding && ch is 'o' or 'h' or 'q' or 'a')
            {
                set.Add(nick);
            }
            else if (!adding && ch is 'o' or 'h' or 'q' or 'a')
            {
                set.Remove(nick);
            }
        }
    }

    HashSet<string> Set(string channel)
    {
        if (!_ops.TryGetValue(channel, out var set))
        {
            set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            _ops[channel] = set;
        }
        return set;
    }

    static (string Nick, bool Op) SplitPrefix(string token)
    {
        var i = 0;
        var op = false;
        while (i < token.Length && "@%+~&".Contains(token[i]))
        {
            if (token[i] is '@' or '%' or '~' or '&')
            {
                op = true;
            }
            i++;
        }
        return (token[i..], op);
    }
}
