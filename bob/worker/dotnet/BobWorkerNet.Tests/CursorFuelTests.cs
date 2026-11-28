using Bobiverse.WorkerNet;
using Xunit;

namespace Bobiverse.WorkerNet.Tests;

public sealed class CursorFuelTests
{
    private const string FakeCmd = @"C:\cursor\agent.cmd";

    [Fact]
    public void Missing_cmd_refuses()
    {
        var d = CursorFuel.ExplicitCursorDecision(null, null);
        Assert.Equal("refuse", d.Kind);
        Assert.Contains("agent.cmd missing", d.Reason);
    }

    [Fact]
    public void Si_pool_zero_refuses()
    {
        var pool = new FleetCursorPoolSnapshot { Fresh = true, Remaining = 0 };
        var d = CursorFuel.ExplicitCursorDecision(FakeCmd, pool);
        Assert.Equal("refuse", d.Kind);
        Assert.Contains("remaining=0", d.Reason);
        Assert.Equal(CursorFuel.SiNtsaAccount, d.Account);
    }

    [Fact]
    public void Unknown_pool_still_allows_cursor()
    {
        var d = CursorFuel.ExplicitCursorDecision(FakeCmd, null);
        Assert.Equal("cursor", d.Kind);
        Assert.Contains("remaining=unknown", d.Reason);
    }

    [Fact]
    public void Explicit_grok_refuses_no_fallthrough()
    {
        var d = CursorFuel.ResolveExplicitAgent("grok", FakeCmd, null);
        Assert.Equal("refuse", d.Kind);
        Assert.Contains("not implemented", d.Reason);
    }
}