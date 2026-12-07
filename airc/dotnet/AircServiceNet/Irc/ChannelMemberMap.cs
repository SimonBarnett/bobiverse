namespace Bobiverse.AircServiceNet.Irc;

/// <summary>Live NAMES/MODE/JOIN/PART map per joined channel (FR #3401 / #11054 / #13936 / #13942).</summary>
public sealed class ChannelMemberMap
{
    private static readonly HashSet<char> ChanPrivPrefixes = new() { '@', '%', '&', '~' };
    private const char OpPrefix = '@';

    private readonly Dictionary<string, Dictionary<string, string>> _byChannel =
        new(StringComparer.OrdinalIgnoreCase);

    public string Channel { get; private set; } = "";

    /// <summary>True after NAMES/366 completed for the control channel.</summary>
    public bool Synced { get; private set; }

    public void SetChannel(string channel)
    {
        Channel = (channel ?? "").Trim();
        var key = NormalizeChan(Channel);
        if (!string.IsNullOrEmpty(key))
        {
            _byChannel[key] = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        }

        Synced = false;
    }

    public void Clear()
    {
        _byChannel.Clear();
        Synced = false;
    }

    public void ApplyNames(string channel, string namesBlob)
    {
        var members = MembersFor(channel);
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
                members[nick.ToLowerInvariant()] = prefixes;
            }
        }
    }

    public void MarkSynced() => Synced = true;

    /// <summary>True when <paramref name="nick"/> has +o (@) on any tracked channel (FR #13942).</summary>
    public bool HasChanPriv(string nick)
    {
        var key = (nick ?? "").Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(key))
        {
            return false;
        }

        foreach (var members in _byChannel.Values)
        {
            var p = members.GetValueOrDefault(key, "");
            if (p.Contains(OpPrefix))
            {
                return true;
            }
        }

        return false;
    }

    public void OnJoin(string channel, string nick, string prefixes = "")
    {
        var n = (nick ?? "").Trim();
        if (string.IsNullOrEmpty(n))
        {
            return;
        }

        var cleaned = new string((prefixes ?? "").Where(c => ChanPrivPrefixes.Contains(c)).ToArray());
        MembersFor(channel)[n.ToLowerInvariant()] = cleaned;
    }

    public void OnPart(string channel, string nick) =>
        MembersFor(channel).Remove((nick ?? "").Trim().ToLowerInvariant());

    public void OnKick(string channel, string nick) => OnPart(channel, nick);

    public void OnQuit(string nick)
    {
        var key = (nick ?? "").Trim().ToLowerInvariant();
        foreach (var members in _byChannel.Values)
        {
            members.Remove(key);
        }
    }

    public void OnNick(string oldNick, string newNick)
    {
        var o = (oldNick ?? "").Trim().ToLowerInvariant();
        var n = (newNick ?? "").Trim();
        if (string.IsNullOrEmpty(o) || string.IsNullOrEmpty(n))
        {
            return;
        }

        foreach (var members in _byChannel.Values)
        {
            if (members.Remove(o, out var prefs))
            {
                members[n.ToLowerInvariant()] = prefs;
            }
        }
    }

    public void OnMode(string channel, string modes, IReadOnlyList<string> modeArgs)
    {
        var members = MembersFor(channel);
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

            var nickKey = nick.ToLowerInvariant();
            members.TryGetValue(nickKey, out var cur);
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

            members[nickKey] = cur;
        }
    }

    private Dictionary<string, string> MembersFor(string channel)
    {
        var key = NormalizeChan(channel);
        if (string.IsNullOrEmpty(key))
        {
            return new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        }

        if (!_byChannel.TryGetValue(key, out var members))
        {
            members = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            _byChannel[key] = members;
        }

        return members;
    }

    private static string NormalizeChan(string? ch) =>
        (ch ?? "").Trim().TrimStart('#').ToLowerInvariant();
}