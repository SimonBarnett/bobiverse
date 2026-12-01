namespace Bobiverse.AircServiceNet.Tests;

public sealed class MachineIdentityTests
{
    [Theory]
    [InlineData("WIN MPRE!", "win-mpre")]
    [InlineData("__foo__", "foo")]
    [InlineData("", "unknown")]
    public void SanitizeId_matches_python(string raw, string want)
    {
        Assert.Equal(want, MachineIdentity.SanitizeId(raw));
    }

    [Fact]
    public void Parse_chanserv_vectors_match_python_selftest()
    {
        Assert.Equal(
            ChanServProbeResult.Missing,
            ShopSelector.ParseChanServInfo("Channel #ionos is not registered.", "#ionos"));
        Assert.Equal(
            ChanServProbeResult.Registered,
            ShopSelector.ParseChanServInfo("Information on channel #ionos:\nRegistered: yes", "#ionos"));
        Assert.Equal(
            ChanServProbeResult.Registered,
            ShopSelector.ParseChanServInfo("Channel #marchhare is registered", "#marchhare"));
    }

    [Fact]
    public void Console_nick_auto_suffix()
    {
        Assert.Equal("redqueen_console", MachineIdentity.ResolveNick("redqueen", "auto"));
    }
}