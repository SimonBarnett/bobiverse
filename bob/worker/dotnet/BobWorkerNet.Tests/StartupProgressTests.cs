using Bobiverse.WorkerNet;
using Xunit;

namespace Bobiverse.WorkerNet.Tests;

public sealed class StartupProgressTests
{
    private sealed class FakeClock
    {
        public long Now { get; set; }

        public long NowMs() => Now;
    }

    [Fact]
    public void OptOut_env_zero_writes_nothing()
    {
        var prev = Environment.GetEnvironmentVariable("BOB_WORKER_STARTUP_PROGRESS");
        try
        {
            Environment.SetEnvironmentVariable("BOB_WORKER_STARTUP_PROGRESS", "0");
            var sw = new StringWriter();
            using (var p = new StartupProgress(sw, () => 0, startTimer: false))
            {
                p.Start("init");
                p.Tick();
                p.Stop();
            }

            Assert.Equal(string.Empty, sw.ToString());
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_WORKER_STARTUP_PROGRESS", prev);
        }
    }

    [Fact]
    public void Stop_clears_spinner_line_then_logs_duration_ms()
    {
        var clock = new FakeClock { Now = 1_000 };
        var sw = new StringWriter();
        Environment.SetEnvironmentVariable("BOB_WORKER_STARTUP_PROGRESS", "1");
        try
        {
            using var p = new StartupProgress(sw, clock.NowMs, startTimer: false);
            p.Start("fuel-cache");
            p.Tick();
            var mid = sw.ToString();
            Assert.Contains("startup-step fuel-cache", mid);
            Assert.Contains('|', mid);

            clock.Now = 1_042;
            p.Stop();
            var done = sw.ToString();
            Assert.Contains("\r" + new string(' ', 80) + "\r", done);
            Assert.Contains("startup-step fuel-cache duration_ms=42", done, StringComparison.Ordinal);
            Assert.DoesNotContain("duration_ms=", mid, StringComparison.Ordinal);
            Assert.False(p.IsActive);
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_WORKER_STARTUP_PROGRESS", null);
        }
    }

    [Fact]
    public void Stop_before_spawn_hook_clears_active_spinner()
    {
        var sw = new StringWriter();
        Environment.SetEnvironmentVariable("BOB_WORKER_STARTUP_PROGRESS", null);
        using (var p = new StartupProgress(sw, () => 0, startTimer: false))
        {
            p.Start("spawn-ready");
            Assert.True(p.IsActive);
            p.Tick();
            Assert.Contains('\r', sw.ToString());
            p.Stop();
            Assert.False(p.IsActive);
            Assert.Contains("duration_ms=", sw.ToString(), StringComparison.Ordinal);
        }
    }
}