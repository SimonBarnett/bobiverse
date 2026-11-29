namespace Bobiverse.WorkerNet.Tests;

public sealed class FuelServiceTests
{
    [Fact]
    public async Task Cache_hit_skips_provider_spawn()
    {
        var dir = NewTempDir();
        var cache = Path.Combine(dir, "agent-list-fuel.json");
        var now = 1_700_000_000.0;
        FuelCache.TrySave(
            cache,
            new FuelReading { GrokPct = 12, GrokState = "available", CursorHigh = 1 },
            now);

        var fake = new FakeFuelPowerShellRunner();
        var svc = new FuelService(fake);
        var result = await svc.AcquireAsync(dir, cache, now + 5, forceRefresh: false);

        Assert.Equal("cache", result.Source);
        Assert.Equal(0, fake.InvocationCount);
        Assert.Equal(12, result.Fuel.GrokPct);
    }

    [Fact]
    public async Task Cold_read_runs_three_providers_in_parallel()
    {
        var dir = NewTempDir();
        var cache = Path.Combine(dir, "agent-list-fuel.json");
        var fake = new FakeFuelPowerShellRunner(
            new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            {
                ["grok"] = """{"grok":{"remaining_pct":30,"state":"available"}}""",
                ["cursor"] = """{"cursor":{"high":40,"low":5}}""",
                ["opencode"] = """{"opencode":{"free":2,"go":1}}""",
            },
            new Dictionary<string, TimeSpan>(StringComparer.OrdinalIgnoreCase)
            {
                ["grok"] = TimeSpan.FromMilliseconds(80),
                ["cursor"] = TimeSpan.FromMilliseconds(80),
                ["opencode"] = TimeSpan.FromMilliseconds(80),
            });

        var logs = new List<string>();
        var svc = new FuelService(fake, logs.Add);
        var result = await svc.AcquireAsync(dir, cache, 1_700_000_100.0, forceRefresh: true);

        Assert.Equal(3, fake.InvocationCount);
        Assert.Contains(fake.StartOffsets, s => s.provider == "grok");
        Assert.Contains(fake.StartOffsets, s => s.provider == "cursor");
        Assert.Contains(fake.StartOffsets, s => s.provider == "opencode");
        var spread = fake.StartOffsets.Max(s => s.startOffsetMs) - fake.StartOffsets.Min(s => s.startOffsetMs);
        Assert.True(spread < 200, "providers should start concurrently");
        Assert.Equal(30, result.Fuel.GrokPct);
        Assert.Equal(40, result.Fuel.CursorHigh);
        Assert.Equal(2, result.Fuel.OpencodeFree);
        Assert.Contains(logs, l => l.Contains("startup-step fuel source=live", StringComparison.Ordinal));
        Assert.True(result.TotalDurationMs >= 50);
    }

    [Fact]
    public async Task Cursor_timeout_preserves_grok_and_opencode()
    {
        var dir = NewTempDir();
        var cache = Path.Combine(dir, "agent-list-fuel.json");
        var fake = new FakeFuelPowerShellRunner(
            new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase)
            {
                ["grok"] = """{"grok":{"remaining_pct":55,"state":"available"}}""",
                ["opencode"] = """{"opencode":{"free":9,"go":0}}""",
            },
            new Dictionary<string, TimeSpan>(StringComparer.OrdinalIgnoreCase)
            {
                ["cursor"] = TimeSpan.FromSeconds(30),
            });

        var svc = new FuelService(fake);
        var result = await svc.AcquireAsync(dir, cache, 1_700_000_200.0, forceRefresh: true);

        Assert.Equal(55, result.Fuel.GrokPct);
        Assert.Equal(9, result.Fuel.OpencodeFree);
        Assert.Null(result.Fuel.CursorHigh);
        Assert.False(FuelRules.FuelReadingKnown(result.Fuel, "cursor"));
        Assert.True(FuelRules.FuelReadingKnown(result.Fuel, "grok"));
    }

    private static string NewTempDir()
    {
        var p = Path.Combine(Path.GetTempPath(), "bob-net-fuel-test-" + Guid.NewGuid().ToString("n"));
        Directory.CreateDirectory(p);
        return p;
    }
}