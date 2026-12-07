namespace Bobiverse.AircServiceNet.Irc;

/// <summary>irc_ops: +o (@) on any joined channel map; half-op/admin/owner do not count (FR #3401 / #11054 / #13936 / #13942).</summary>
public sealed class IrcOpsAuth
{
    private readonly ChannelMemberMap _members;
    private readonly HashSet<string> _selfNicks;

    public IrcOpsAuth(ChannelMemberMap members, IEnumerable<string> selfNicks)
    {
        _members = members;
        _selfNicks = new HashSet<string>(
            selfNicks.Select(n => (n ?? "").Trim().ToLowerInvariant()),
            StringComparer.OrdinalIgnoreCase);
    }

    public string DenyReason(string nick)
    {
        var n = (nick ?? "").Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(n))
        {
            return "no-nick";
        }

        if (_selfNicks.Contains(n))
        {
            return "self-nick";
        }

        if (!_members.Synced)
        {
            return "channel-state-unknown";
        }

        return _members.HasChanPriv(n) ? "" : "not-op";
    }

    public bool Allow(string nick) => string.IsNullOrEmpty(DenyReason(nick));
}