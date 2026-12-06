using System.Text.Json;

namespace Jeeves.Host;

public sealed class JoinPrivSession
{
    readonly string _me;
    readonly HashSet<string> _machines;
    readonly HashSet<string> _owners;
    readonly Dictionary<string, string> _accounts = new(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string, List<string>> _pending = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _whoisSent = new(StringComparer.OrdinalIgnoreCase);

    public JoinPrivSession(string me, IEnumerable<string> machines, IEnumerable<string> owners)
    {
        _me = me;
        _machines = new HashSet<string>(machines, StringComparer.OrdinalIgnoreCase);
        _owners = new HashSet<string>(owners, StringComparer.OrdinalIgnoreCase);
        if (_owners.Count == 0)
        {
            _owners.Add("simon");
        }
    }

    public static IReadOnlySet<string> OwnerAccounts()
    {
        var env = Environment.GetEnvironmentVariable("BOB_OP_ACCOUNTS");
        if (!string.IsNullOrWhiteSpace(env))
        {
            return SplitAccounts(env);
        }
        var file = @"C:\ai\jeeves\config\op-accounts.txt";
        if (File.Exists(file))
        {
            var filed = SplitAccounts(File.ReadAllText(file).Replace('\n', ',').Replace('\r', ' '));
            if (filed.Count > 0)
            {
                return filed;
            }
        }
        var owner = Environment.GetEnvironmentVariable("JEEVES_OWNER_ACCOUNT");
        if (!string.IsNullOrWhiteSpace(owner))
        {
            return SplitAccounts(owner);
        }
        return new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "simon" };
    }

    readonly List<(string Nick, string Channel, int Rank)> _seen = new();

    public IReadOnlyList<string> Replay(bool samode)
    {
        var sent = new List<string>();
        foreach (var row in _seen.ToArray())
        {
            Consider(sent, row.Nick, row.Channel, row.Rank, samode);
        }
        return sent;
    }

    public IReadOnlyList<string> OnLine(string line, bool samode)
    {
        var sent = new List<string>();
        var cmd = IrcLink.Classify(line);
        if (cmd == "join" && TryJoin(line, out var nick, out var channel))
        {
            Consider(sent, nick, channel, 0, samode);
        }
        else if (cmd == "353" && TryNames(line, out var namesChannel, out var tokens))
        {
            foreach (var token in tokens)
            {
                var parsed = SplitName(token);
                Consider(sent, parsed.Nick, namesChannel, parsed.Rank, samode);
            }
        }
        else if (cmd == "330" && TryAccount(line, out var who, out var account))
        {
            _accounts[who] = account;
            if (_pending.TryGetValue(who, out var channels))
            {
                foreach (var pending in channels.ToArray())
                {
                    Consider(sent, who, pending, RankOf(who, pending), samode);
                }
                _pending.Remove(who);
            }
        }
        return sent;
    }

    void Consider(List<string> sent, string nick, string channel, int rank, bool samode)
    {
        if (nick.Length == 0 || nick.Equals(_me, StringComparison.OrdinalIgnoreCase) || !channel.StartsWith("#", StringComparison.Ordinal))
        {
            return;
        }
        _seen.RemoveAll(row => row.Nick.Equals(nick, StringComparison.OrdinalIgnoreCase) && row.Channel.Equals(channel, StringComparison.OrdinalIgnoreCase));
        _seen.Add((nick, channel, rank));
        _accounts.TryGetValue(nick, out var account);
        foreach (var line in GrantLines(nick, channel, rank, account, samode))
        {
            sent.Add(line);
        }
        if (GrantLines(nick, channel, rank, account, samode).Count == 0 && NeedsWhois(nick, account))
        {
            if (!_pending.TryGetValue(nick, out var channels))
            {
                channels = new List<string>();
                _pending[nick] = channels;
            }
            if (!channels.Contains(channel, StringComparer.OrdinalIgnoreCase))
            {
                channels.Add(channel);
            }
            if (_whoisSent.Add(nick))
            {
                sent.Add("WHOIS " + nick);
            }
        }
    }

    List<string> GrantLines(string nick, string channel, int rank, string? account, bool samode)
    {
        var lines = new List<string>();
        var verb = samode ? "SAMODE" : "MODE";
        var ear = EarMachine(nick);
        if (ear is not null)
        {
            if ((channel.Equals("#" + ear, StringComparison.OrdinalIgnoreCase) || channel.Equals("#wonderland", StringComparison.OrdinalIgnoreCase)) && rank < 3)
            {
                lines.Add(verb + " " + channel + " +o " + nick);
            }
            else if (channel.Equals("#bobiverse", StringComparison.OrdinalIgnoreCase) && rank < 2)
            {
                lines.Add(verb + " " + channel + " +h " + nick);
            }
            return lines;
        }
        if (!string.IsNullOrEmpty(account) && _owners.Contains(account) && rank < 3)
        {
            lines.Add(verb + " " + channel + " +o " + nick);
        }
        return lines;
    }

    int RankOf(string nick, string channel)
    {
        foreach (var row in _seen)
        {
            if (row.Nick.Equals(nick, StringComparison.OrdinalIgnoreCase) && row.Channel.Equals(channel, StringComparison.OrdinalIgnoreCase))
            {
                return row.Rank;
            }
        }
        return 0;
    }

    bool NeedsWhois(string nick, string? account)
    {
        if (EarMachine(nick) is not null || !string.IsNullOrEmpty(account))
        {
            return false;
        }
        return _owners.Contains(nick);
    }

    string? EarMachine(string nick)
    {
        if (!nick.StartsWith("bob-", StringComparison.OrdinalIgnoreCase))
        {
            return null;
        }
        var mid = nick.Substring(4);
        if (mid.Length == 0 || mid.IndexOf('_') >= 0)
        {
            return null;
        }
        return _machines.Contains(mid) ? mid : null;
    }

    static bool TryJoin(string line, out string nick, out string channel)
    {
        nick = "";
        channel = "";
        var bang = line.IndexOf('!');
        if (!line.StartsWith(":", StringComparison.Ordinal) || bang < 2)
        {
            return false;
        }
        nick = line.Substring(1, bang - 1);
        var at = line.IndexOf(" JOIN ", StringComparison.OrdinalIgnoreCase);
        if (at < 0)
        {
            return false;
        }
        channel = line.Substring(at + 6).Trim().TrimStart(':').Split(' ')[0];
        return channel.StartsWith("#", StringComparison.Ordinal);
    }

    static bool TryNames(string line, out string channel, out string[] tokens)
    {
        channel = "";
        tokens = Array.Empty<string>();
        var colon = line.IndexOf(" :", StringComparison.Ordinal);
        if (colon < 0)
        {
            return false;
        }
        foreach (var part in line.Substring(0, colon).Split(' '))
        {
            if (part.StartsWith("#", StringComparison.Ordinal))
            {
                channel = part;
                break;
            }
        }
        if (channel.Length == 0)
        {
            return false;
        }
        tokens = line.Substring(colon + 2).Split(' ', StringSplitOptions.RemoveEmptyEntries);
        return true;
    }

    static bool TryAccount(string line, out string nick, out string account)
    {
        nick = "";
        account = "";
        var parts = line.Split(' ');
        if (parts.Length < 5 || !parts[1].Equals("330", StringComparison.Ordinal))
        {
            return false;
        }
        nick = parts[3];
        account = parts[4];
        return nick.Length > 0 && account.Length > 0;
    }

    static (string Nick, int Rank) SplitName(string token)
    {
        var rank = 0;
        var i = 0;
        while (i < token.Length && "@%+~&".IndexOf(token[i]) >= 0)
        {
            rank = Math.Max(rank, token[i] switch
            {
                '~' or '&' or '@' => 3,
                '%' => 2,
                '+' => 1,
                _ => 0,
            });
            i++;
        }
        return (token.Substring(i), rank);
    }

    static IReadOnlySet<string> SplitAccounts(string raw)
    {
        var set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var part in raw.Split(new[] { ',', ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries))
        {
            var name = part.Trim();
            if (name.Length > 0 && !name.StartsWith("#", StringComparison.Ordinal))
            {
                set.Add(name);
            }
        }
        return set;
    }
}

public static class RegistryMachines
{
    public static IReadOnlySet<string> FromJson(string json)
    {
        var set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using var doc = JsonDocument.Parse(json);
        if (doc.RootElement.TryGetProperty("machines", out var machines) && machines.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in machines.EnumerateArray())
            {
                var id = (item.GetString() ?? "").Trim().TrimStart('#').ToLowerInvariant();
                if (id.Length > 0)
                {
                    set.Add(id);
                }
            }
        }
        return set;
    }
}
