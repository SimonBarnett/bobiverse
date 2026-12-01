namespace Bobiverse.AircServiceNet.Tests;

public sealed class TransportPlanTests
{
    [Fact]
    public void Default_order_is_single_wss_candidate()
    {
        var options = new AircServiceOptions
        {
            Host = "irc.ntsa.uk",
            PortCandidates = [993, 6697],
            WssUrl = "wss://wsirc.ntsa.uk",
            TransportOrder = "wss",
        };
        var plan = TransportPlan.Resolve(options);
        Assert.Single(plan);
        Assert.Equal(Irc.IrcTransportKind.Wss, plan[0].Kind);
    }

    [Fact]
    public void Tls_token_produces_no_candidates()
    {
        var options = new AircServiceOptions
        {
            Host = "irc.ntsa.uk",
            PortCandidates = [993],
            WssUrl = "wss://wsirc.ntsa.uk",
            TransportOrder = "tls",
        };
        var plan = TransportPlan.Resolve(options);
        Assert.Empty(plan);
    }

    [Fact]
    public void Validate_rejects_tls_token()
    {
        var options = new AircServiceOptions
        {
            TransportOrder = "wss,tls",
            WssUrl = "wss://wsirc.ntsa.uk",
        };
        var err = TransportPlan.ValidateConfiguration(options);
        Assert.NotNull(err);
        Assert.Contains("tls", err, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Validate_rejects_non_443_wss()
    {
        var options = new AircServiceOptions
        {
            TransportOrder = "wss",
            WssUrl = "wss://example.test:8443/",
        };
        var err = TransportPlan.ValidateConfiguration(options);
        Assert.NotNull(err);
        Assert.Contains("443", err, StringComparison.Ordinal);
    }

    [Fact]
    public void Validate_accepts_loopback_ws_for_tests()
    {
        var options = new AircServiceOptions
        {
            TransportOrder = "wss",
            WssUrl = "ws://127.0.0.1:18080/",
        };
        Assert.Null(TransportPlan.ValidateConfiguration(options));
    }
}