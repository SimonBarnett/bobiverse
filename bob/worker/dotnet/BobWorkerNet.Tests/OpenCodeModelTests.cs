using Bobiverse.WorkerNet;
using Xunit;

namespace Bobiverse.WorkerNet.Tests;

public sealed class OpenCodeModelTests
{
    [Fact]
    public void Resolve_start_model_from_env()
    {
        var env = new Dictionary<string, string> { ["BOB_OPENCODE_MODEL"] = "  opencode/claude  " };
        Assert.Equal("opencode/claude", OpenCodeModelResolve.ResolveStartModel(env));
    }

    [Fact]
    public void Seat_fuel_pool_classifies_go_and_free()
    {
        Assert.Equal("opencode_go", OpenCodeModelResolve.SeatFuelPool("opencode-go/x"));
        Assert.Equal("opencode_go", OpenCodeModelResolve.SeatFuelPool("opencode/pro/plan"));
        Assert.Equal("opencode_free", OpenCodeModelResolve.SeatFuelPool("opencode/minimax"));
        Assert.Equal("opencode", OpenCodeModelResolve.SeatFuelPool(""));
    }
}