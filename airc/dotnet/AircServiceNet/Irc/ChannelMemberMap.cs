namespace Bobiverse.AircServiceNet.Irc;

/// <summary>Live NAMES/MODE/JOIN/PART map for the control channel (FR #3401 / #11054).</summary>
public sealed class ChannelMemberMap
{
    private static readonly HashSet<char> ChanPrivPrefixes = new() { '@', '%', '&', '~' };

    private readonly Dictionary<string, string> _members = new(StringComparer.OrdinalIgnoreCase);

    public string Channel { get; private set; } = "";
    public bool Synced { get; private set; }

    public void SetChannel(string channel)
    {
        Clear();
        Channel = (channel ?? "").Trim();
    }

    public void Clear()
    {
        _members.Clear();
        Synced = false;
    }

    public void ApplyNames(string namesBlob)
    {
        foreach (var tok in (namesBlob ?? "").Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            var prefixes = "";
            var nick = tok;
            while (nick.Length > 0 && "@%&~+".Contains(nick[0]))
            {
                if (ChanPrivPrefixes.Contains(nick[0]))
                {
                    prefixes += nick[0];
                }

                nick = nick[1..];
            }

            if (!string.IsNullOrEmpty(nick))
            {
                _members[nick.ToLowerInvariant()] = prefixes;
            }
        }
    }

    public void MarkSynced() => Synced = true;

    public bool HasChanPriv(string nick)
    {
        var p = _members.GetValueOrDefault((nick ?? "").Trim().ToLowerInvariant(), "");
        return p.Any(c => ChanPrivPrefixes.Contains(c));
    }

    public void OnJoin(string nick, string prefixes = "")
    {
        var n = (nick ?? "").Trim();
        if (string.IsNullOrEmpty(n))
        {
            return;
        }

        var cleaned = new string((prefixes ?? "").Where(c => ChanPrivPrefixes.Contains(c)).ToArray());
        _members[n.ToLowerInvariant()] = cleaned;
    }

    public void OnPart(string nick) => _members.Remove((nick ?? "").Trim().ToLowerInvariant());

    public void OnKick(string nick) => OnPart(nick);

    public void OnQuit(string nick) => OnPart(nick);

    public void OnNick(string oldNick, string newNick)
    {
        var o = (oldNick ?? "").Trim().ToLowerInvariant();
        var n = (newNick ?? "").Trim();
        if (string.IsNullOrEmpty(o) || string.IsNullOrEmpty(n))
        {
            return;
        }

        if (_members.Remove(o, out var prefs))
        {
            _members[n.ToLowerInvariant()] = prefs;
        }
    }

    public void OnMode(string channel, string modes, IReadOnlyList<string> modeArgs)
    {
        var mine = NormalizeChan(Channel);
        var ch = NormalizeChan(channel);
        if (!string.IsNullOrEmpty(mine) && !string.IsNullOrEmpty(ch) && ch != mine)
        {
            return;
        }

        var args = modeArgs.ToList();
        var argI = 0;
        var sign = '+';
        foreach (var chM in modes ?? "")
        {
            if (chM is '+' or '-')
            {
                sign = chM;
                continue;
            }

            if (!"ohvaqOHVAQ".Contains(chM))
            {
                continue;
            }

            if (argI >= args.Count)
            {
                break;
            }

            var nick = (args[argI] ?? "").Trim();
            argI++;
            if (string.IsNullOrEmpty(nick))
            {
                continue;
            }

            var key = nick.ToLowerInvariant();
            _members.TryGetValue(key, out var cur);
            cur ??= "";
            var opChar = char.ToLowerInvariant(chM) switch
            {
                'o' => '@',
                'h' => '%',
                'v' => '+',
                'a' => '&',
                'q' => '~',
                _ => '\0',
            };

            if (opChar == '\0')
            {
                continue;
            }

            if (sign == '+')
            {
                if (!cur.Contains(opChar))
                {
                    cur += opChar;
                }
            }
            else if (opChar is '@' or '%' or '&' or '~')
            {
                cur = cur.Replace(opChar.ToString(), "");
            }

            _members[key] = cur;
        }
    }

    private static string NormalizeChan(string? ch) =>
        (ch ?? "").Trim().TrimStart('#').ToLowerInvariant();
}