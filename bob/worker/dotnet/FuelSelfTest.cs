namespace Bobiverse.WorkerNet;

/// <summary>Hermetic smoke for published exe (FR #9803).</summary>
internal static class FuelSelfTest
{
    internal static int Run()
    {
        var failures = 0;
        void Check(string name, bool ok, string detail = "")
        {
            if (ok)
            {
                Console.Out.WriteLine("PASS " + name);
            }
            else
            {
                failures++;
                Console.Error.WriteLine("FAIL " + name + (detail.Length > 0 ? ": " + detail : ""));
            }
        }

        var tmp = Path.Combine(Path.GetTempPath(), "bob-net-fuel-selftest-" + Guid.NewGuid().ToString("n"));
        Directory.CreateDirectory(tmp);
        var cache = Path.Combine(tmp, "agent-list-fuel.json");
        try
        {
            var now = 1_700_000_000.0;
            var cached = new FuelReading
            {
                GrokPct = 42,
                GrokState = "available",
                CursorHigh = 10,
                CursorLow = 5,
            };
            Check("cache_save", FuelCache.TrySave(cache, cached, now));
            Check("cache_load", FuelCache.TryLoadFresh(cache, now + 10) is not null);

            var fake = new RecordingFuelRunner();
            var svc = new FuelService(fake, Console.Out.WriteLine);
            var live = svc.AcquireAsync(tmp, cache, now + 100, forceRefresh: true).GetAwaiter().GetResult();
            Check("parallel_invocations", fake.Starts.Count == 3);
            Check("distinct_providers", fake.Starts.Select(s => s.provider).Distinct().Count() == 3);
            Check("grok_known", FuelRules.FuelReadingKnown(live.Fuel, "grok"));
            Check("live_source", live.Source == "live");
            Check("duration_logged", live.TotalDurationMs >= 0);

            var hit = svc.AcquireAsync(tmp, cache, now + 101, forceRefresh: false).GetAwaiter().GetResult();
            Check("cache_hit_same_count", fake.Starts.Count == 3);
            Check("cache_hit_source", hit.Source == "cache");
        }
        finally
        {
            try
            {
                Directory.Delete(tmp, recursive: true);
            }
            catch
            {
                // ignore
            }
        }

        var dec = AgentSelector.SelectAutomatic(
            new FuelReading { GrokPct = 10, GrokState = "available" },
            grokInstalled: true,
            cursorInstalled: true,
            opencodeInstalled: true);
        Check("select_grok", dec.Kind == "grok");

        if (failures == 0)
        {
            Console.Out.WriteLine("bob-worker-net --self-test-fuel: all passed");
            return 0;
        }

        Console.Error.WriteLine("bob-worker-net --self-test-fuel: " + failures + " failure(s)");
        return 1;
    }

    private sealed class RecordingFuelRunner : IFuelPowerShellRunner
    {
        internal readonly List<(string provider, long startMs)> Starts = new();
        private readonly long _t0 = Environment.TickCount64;

        public Task<string> InvokeProviderAsync(
            string installRoot,
            string provider,
            TimeSpan timeout,
            CancellationToken cancel)
        {
            Starts.Add((provider, Environment.TickCount64 - _t0));
            var json = provider switch
            {
                "grok" => """{"grok":{"remaining_pct":40,"state":"available"}}""",
                "cursor" => """{"cursor":{"high":50,"low":10}}""",
                _ => """{"opencode":{"free":5,"go":0}}""",
            };
            return Task.FromResult(json);
        }
    }
}