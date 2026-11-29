using Bobiverse.WorkerNet;
using Xunit;

namespace Bobiverse.WorkerNet.Tests;

public sealed class OpenCodeFuelTests
{
    private const string FakeExe = @"C:\opencode\opencode.exe";

    [Fact]
    public void Missing_exe_refuses()
    {
        var d = OpenCodeFuel.ExplicitOpenCodeDecision(null, new OpenCodeFuelSnapshot(), "opencode/x", true);
        Assert.Equal("refuse", d.Kind);
        Assert.Contains("opencode.exe missing", d.Reason);
    }

    [Fact]
    public void Known_zero_pools_refuse()
    {
        var fuel = new OpenCodeFuelSnapshot { FreePercent = 0, GoPercent = 0 };
        var d = OpenCodeFuel.ExplicitOpenCodeDecision(FakeExe, fuel, "opencode/minimax", authPresent: true);
        Assert.Equal("refuse", d.Kind);
        Assert.Contains("no usable fuel", d.Reason);
    }

    [Fact]
    public void Unknown_fuel_still_allows_opencode()
    {
        var d = OpenCodeFuel.ExplicitOpenCodeDecision(FakeExe, new OpenCodeFuelSnapshot(), "opencode/x", false);
        Assert.Equal("opencode", d.Kind);
        Assert.Contains("fuel unknown", d.Reason);
    }

    [Fact]
    public void Go_pool_without_auth_refuses()
    {
        var fuel = new OpenCodeFuelSnapshot { GoPercent = 50 };
        var d = OpenCodeFuel.ExplicitOpenCodeDecision(FakeExe, fuel, "opencode-go/paid", authPresent: false);
        Assert.Equal("refuse", d.Kind);
        Assert.Contains("auth.json absent", d.Reason);
    }

    [Fact]
    public void Explicit_grok_refuses_no_fallthrough()
    {
        var d = OpenCodeFuel.ResolveExplicitAgent("grok", FakeExe, new OpenCodeFuelSnapshot(), "opencode/x", true);
        Assert.Equal("refuse", d.Kind);
        Assert.Contains("not implemented", d.Reason);
    }

    [Fact]
    public void Free_exhausted_can_try_paid()
    {
        var fuel = new OpenCodeFuelSnapshot { FreePercent = 0, GoPercent = 40 };
        var d = OpenCodeFuel.ExplicitOpenCodeDecision(FakeExe, fuel, "opencode/minimax", authPresent: true);
        Assert.Equal("opencode", d.Kind);
        Assert.Contains("free exhausted", d.Reason);
    }
}