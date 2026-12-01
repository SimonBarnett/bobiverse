namespace Bobiverse.AircServiceNet.Tests;

public sealed class TransportPlanTests
{
    [Fact]
    public void Default_order_is_wss_before_tls_ports()
    {
        var options = new AircServiceOptions
        {
            Host = "irc.ntsa.uk",
            PortCandidates = [993, 6697],
            WssUrl = "wss://wsirc.ntsa.uk",
            TransportOrder = "wss,tls",
        };
        var plan = TransportPlan.Resolve(options);
        Assert.True(plan.Count >= 3);
        Assert.Equal(Irc.IrcTransportKind.Wss, plan[0].Kind);
        Assert.Equal(Irc.IrcTransportKind.Tls, plan[1].Kind);
    }

    [Fact]
    public void Empty_wss_url_skips_wss_candidate()
    {
        var options = new AircServiceOptions
        {
            Host = "irc.ntsa.uk",
            PortCandidates = [993],
            WssUrl = "",
            TransportOrder = "wss,tls",
        };
        var plan = TransportPlan.Resolve(options);
        Assert.All(plan, c => Assert.Equal(Irc.IrcTransportKind.Tls, c.Kind));
    }
}