namespace Bobiverse.WorkerNet.Tests;

public sealed class FuelCacheTests
{
    [Theory]
    [InlineData(0)]
    [InlineData(45)]
    public void Fresh_boundary_loads(double age)
    {
        var dir = NewTempDir();
        var path = Path.Combine(dir, "agent-list-fuel.json");
        var ts = 1_700_000_000.0;
        FuelCache.TrySave(path, new FuelReading { GrokPct = 1, GrokState = "available" }, ts);
        Assert.NotNull(FuelCache.TryLoadFresh(path, ts + age));
    }

    [Fact]
    public void Stale_at_46_seconds_is_rejected()
    {
        var path = Path.Combine(NewTempDir(), "agent-list-fuel.json");
        var ts = 1_700_000_000.0;
        FuelCache.TrySave(path, new FuelReading { GrokPct = 1, GrokState = "available" }, ts);
        Assert.Null(FuelCache.TryLoadFresh(path, ts + 46));
    }

    [Fact]
    public void Non_finite_timestamp_rejected()
    {
        var path = Path.Combine(NewTempDir(), "agent-list-fuel.json");
        File.WriteAllText(path, """{"ts":"NaN","grok_pct":5,"grok_state":"available"}""");
        Assert.Null(FuelCache.TryLoadFresh(path, 1_700_000_010.0));
    }

    [Fact]
    public void Oversized_file_rejected()
    {
        var path = Path.Combine(NewTempDir(), "agent-list-fuel.json");
        File.WriteAllBytes(path, new byte[FuelCache.MaxBytes + 1]);
        Assert.Null(FuelCache.TryLoadFresh(path, 1_700_000_010.0));
    }

    [Fact]
    public void Unknown_only_snapshot_does_not_save()
    {
        var path = Path.Combine(NewTempDir(), "agent-list-fuel.json");
        Assert.False(FuelCache.TrySave(path, FuelReading.Empty, 1_700_000_000.0));
        Assert.False(File.Exists(path));
    }

    private static string NewTempDir()
    {
        var p = Path.Combine(Path.GetTempPath(), "bob-net-cache-test-" + Guid.NewGuid().ToString("n"));
        Directory.CreateDirectory(p);
        return p;
    }
}