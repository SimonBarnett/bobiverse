namespace Bobiverse.AircServiceNet.Tests;

public sealed class AircServiceNetHostTests
{
    [Fact]
    public void Service_flags_match_skeleton_contract()
    {
        using var host = new AircServiceNetHost("AircNetCi_test");
        Assert.Equal("AircNetCi_test", host.ServiceName);
        Assert.True(host.CanStop);
        Assert.True(host.CanShutdown);
        Assert.False(host.CanPauseAndContinue);
        Assert.False(host.AutoLog);
    }
}