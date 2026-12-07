using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class IrcOpsAuthAnyChannelTests
{
    [Fact]
    public void Allow_when_op_on_non_control_channel_only()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#marchhare");
        map.ApplyNames("#marchhare", "operator");
        map.OnMode("#wonderland", "+o", new[] { "operator" });
        map.MarkSynced();
        var auth = new IrcOpsAuth(map, new[] { "marchhare_console" });
        Assert.True(auth.Allow("operator"));
        Assert.Equal("", auth.DenyReason("operator"));
    }

    [Fact]
    public void Deny_when_no_priv_on_any_channel()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#marchhare");
        map.ApplyNames("#marchhare", "plain");
        map.ApplyNames("#wonderland", "plain");
        map.MarkSynced();
        var auth = new IrcOpsAuth(map, new[] { "marchhare_console" });
        Assert.False(auth.Allow("plain"));
        Assert.Equal("not-op", auth.DenyReason("plain"));
    }

    [Fact]
    public void Deny_halfop_on_shop_without_op_anywhere()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#marchhare");
        map.ApplyNames("#marchhare", "%helper");
        map.MarkSynced();
        var auth = new IrcOpsAuth(map, new[] { "marchhare_console" });
        Assert.False(auth.Allow("helper"));
        Assert.Equal("not-op", auth.DenyReason("helper"));
    }
}