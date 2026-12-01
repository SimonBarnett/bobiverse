using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class ChannelMemberMapTests
{
    [Fact]
    public void Names_sync_and_mode_update_ops()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#acme");
        map.ApplyNames("@simon plain");
        map.MarkSynced();
        Assert.True(map.HasChanPriv("simon"));
        Assert.False(map.HasChanPriv("plain"));
        map.OnMode("#acme", "+o", new[] { "plain" });
        Assert.True(map.HasChanPriv("plain"));
    }
}