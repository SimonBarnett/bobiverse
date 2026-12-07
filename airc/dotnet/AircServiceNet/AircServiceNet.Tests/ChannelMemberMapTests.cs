using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class ChannelMemberMapTests
{
    [Fact]
    public void Names_sync_and_mode_update_ops()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#acme");
        map.ApplyNames("#acme", "@simon plain");
        map.MarkSynced();
        Assert.True(map.HasChanPriv("simon"));
        Assert.False(map.HasChanPriv("plain"));
        map.OnMode("#acme", "+o", new[] { "plain" });
        Assert.True(map.HasChanPriv("plain"));
    }

    [Fact]
    public void Op_on_other_channel_grants_auth_when_plain_on_shop()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#shop");
        map.ApplyNames("#shop", "plainnick");
        map.ApplyNames("#other", "@plainnick");
        map.MarkSynced();
        Assert.True(map.HasChanPriv("plainnick"));
    }

    [Fact]
    public void Voice_only_on_all_joined_channels_denies()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#shop");
        map.ApplyNames("#shop", "+voiced");
        map.ApplyNames("#other", "+voiced");
        map.MarkSynced();
        Assert.False(map.HasChanPriv("voiced"));
    }

    [Fact]
    public void Halfop_on_shop_without_op_anywhere_denies()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#shop");
        map.ApplyNames("#shop", "%halfonly");
        map.ApplyNames("#other", "halfonly");
        map.MarkSynced();
        Assert.False(map.HasChanPriv("halfonly"));
    }

    [Fact]
    public void Admin_and_owner_without_op_denies()
    {
        var map = new ChannelMemberMap();
        map.SetChannel("#shop");
        map.ApplyNames("#shop", "&admin ~owner");
        map.MarkSynced();
        Assert.False(map.HasChanPriv("admin"));
        Assert.False(map.HasChanPriv("owner"));
    }
}