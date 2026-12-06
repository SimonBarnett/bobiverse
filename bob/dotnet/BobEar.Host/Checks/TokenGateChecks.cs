namespace BobEar.Host.Checks;

public static class TokenGateChecks
{
    public static int Run(string[] args)
    {
        var scratch = Path.Combine(Path.GetTempPath(), "bob-ear-tok-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(scratch);

        var zero = Path.Combine(scratch, "zero");
        Directory.CreateDirectory(zero);
        File.WriteAllText(Path.Combine(zero, "digest.json"), """
            {"machines":{"flamingo":{"xai_weekly":{"remaining_pct":0,"fresh":true}}}}
            """);
        Console.WriteLine("has-cursor-zero=" + (SeatPools.HasTokens(zero, "flamingo", "cursor") ? "yes" : "no"));
        Console.WriteLine("has-copilot-zero=" + (SeatPools.HasTokens(zero, "flamingo", "copilot") ? "yes" : "no"));

        var positive = Path.Combine(scratch, "positive");
        Directory.CreateDirectory(positive);
        File.WriteAllText(Path.Combine(positive, "digest.json"), """
            {"machines":{"flamingo":{"xai_weekly":{"remaining_pct":42}}}}
            """);
        Console.WriteLine("has-cursor-pos=" + (SeatPools.HasTokens(positive, "flamingo", "cursor") ? "yes" : "no"));

        var unknown = Path.Combine(scratch, "unknown");
        Directory.CreateDirectory(unknown);
        Console.WriteLine("has-cursor-unknown=" + (SeatPools.HasTokens(unknown, "flamingo", "cursor") ? "yes" : "no"));

        var copExhausted = Path.Combine(scratch, "cop-ex");
        Directory.CreateDirectory(copExhausted);
        File.WriteAllText(Path.Combine(copExhausted, "digest.json"), """
            {"copilot":{"state":"ok","remaining":0}}
            """);
        Console.WriteLine("has-copilot-exhausted=" + (SeatPools.HasTokens(copExhausted, "flamingo", "copilot") ? "yes" : "no"));

        var copOk = Path.Combine(scratch, "cop-ok");
        Directory.CreateDirectory(copOk);
        File.WriteAllText(Path.Combine(copOk, "digest.json"), """
            {"copilot":{"state":"ok","remaining":3}}
            """);
        Console.WriteLine("has-copilot-pos=" + (SeatPools.HasTokens(copOk, "flamingo", "copilot") ? "yes" : "no"));

        var code = EnsureStoredSkip(scratch);
        if (code != 0)
        {
            return code;
        }
        return LiveBillingOverridesLocal(scratch);
    }

    static int EnsureStoredSkip(string scratch)
    {
        var prev = Environment.GetEnvironmentVariable("BOB_EAR_SPAWN_DRY");
        try
        {
            Environment.SetEnvironmentVariable("BOB_EAR_SPAWN_DRY", "1");
            var install = Path.Combine(scratch, "install");
            Directory.CreateDirectory(Path.Combine(install, "config"));
            File.WriteAllText(Path.Combine(install, "config", "seat_target"), "2\n");
            var home = Path.Combine(scratch, "home");
            Directory.CreateDirectory(home);
            File.WriteAllText(Path.Combine(home, "digest.json"), """
                {"machines":{"flamingo":{"xai_weekly":{"remaining_pct":0}}}}
                """);
            var lines = new List<string>();
            var catalog = CommandCatalog.Load(AppContext.BaseDirectory);
            var ear = new LiveEar("flamingo", install, home, catalog, lines.Add);
            ear.EnsureStored();
            Console.WriteLine("stored-after-skip=" + (ear.StoredTarget("cursor") == 2 ? "2" : "changed"));
            Console.WriteLine("running-after-skip=" + ear.Running("cursor"));
            Console.WriteLine("spawn-skip-log=" + (lines.Any(line => line.Contains("spawn-skip type=cursor reason=no tokens", StringComparison.Ordinal)) ? "yes" : "no"));
            ear.EnsureStored();
            var skipLines = lines.Count(line => line.Contains("spawn-skip type=cursor reason=no tokens", StringComparison.Ordinal));
            Console.WriteLine("skip-log-once=" + (skipLines == 1 ? "yes" : "no"));
            return 0;
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_EAR_SPAWN_DRY", prev);
        }
    }

    static int LiveBillingOverridesLocal(string scratch)
    {
        var savedDry = Environment.GetEnvironmentVariable("BOB_EAR_SPAWN_DRY");
        var savedBill = Environment.GetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE");
        var savedCapture = Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE");
        var savedGap = Environment.GetEnvironmentVariable("BOB_EAR_POOL_EVERY_S");
        try
        {
            var install = Path.Combine(scratch, "live-install");
            Directory.CreateDirectory(Path.Combine(install, "config"));
            File.WriteAllText(Path.Combine(install, "config", "seat_target"), "2\n");
            var home = Path.Combine(scratch, "live-home");
            Directory.CreateDirectory(home);
            var digestPath = Path.Combine(home, "digest.json");
            File.WriteAllText(digestPath, """
                {"machines":{"flamingo":{"xai_weekly":{"remaining_pct":0,"fresh":true}}}}
                """);
            var billOk = Path.Combine(scratch, "billing-99.json");
            File.WriteAllText(billOk, """
                {"config":{"creditUsagePercent":1,"currentPeriod":{"end":"2099-01-01T00:00:00Z"}}}
                """);
            var billZero = Path.Combine(scratch, "billing-0.json");
            File.WriteAllText(billZero, """
                {"config":{"creditUsagePercent":100,"currentPeriod":{"end":"2099-01-01T00:00:00Z"}}}
                """);
            var billBad = Path.Combine(scratch, "billing-bad.json");
            File.WriteAllText(billBad, "{not-json");

            Environment.SetEnvironmentVariable("BOB_EAR_SPAWN_DRY", "1");
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
            Environment.SetEnvironmentVariable("BOB_EAR_POOL_EVERY_S", "60");
            SeatDigest.ResetPool();
            SeatDigest.Captured.Clear();

            Console.WriteLine("local-zero-gate=" + (SeatPools.HasTokens(home, "flamingo", "cursor") ? "open" : "closed"));

            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", billOk);
            var poolAt = DateTime.UtcNow;
            Console.WriteLine("publish-live99=" + (SeatDigest.PublishPool("flamingo", poolAt, _ => { }) ? "yes" : "no"));
            Console.WriteLine("live-cursor-pct=" + SeatPools.CursorPercent(home, "flamingo", poolAt));
            Console.WriteLine("local-digest-still-zero=" + (File.ReadAllText(digestPath).Contains("\"remaining_pct\":0", StringComparison.Ordinal) ? "yes" : "no"));

            var lines = new List<string>();
            var catalog = CommandCatalog.Load(AppContext.BaseDirectory);
            var ear = new LiveEar("flamingo", install, home, catalog, lines.Add);
            ear.EnsureStored();
            Console.WriteLine("spawn-after-live99=" + ear.Running("cursor"));
            Console.WriteLine("stored-after-live99=" + (ear.StoredTarget("cursor") == 2 ? "2" : "changed"));
            var dryStarts = lines.Count(line => line.StartsWith("start-dry=flamingo-cursor", StringComparison.Ordinal));
            Console.WriteLine("dry-start-count=" + dryStarts);
            ear.EnsureStored();
            var dryAfterRepeat = lines.Count(line => line.StartsWith("start-dry=flamingo-cursor", StringComparison.Ordinal));
            Console.WriteLine("dry-start-repeat=" + (dryAfterRepeat == dryStarts ? "same" : "extra"));

            File.WriteAllText(digestPath, """
                {"machines":{"flamingo":{"xai_weekly":{"remaining_pct":55}}}}
                """);
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", billZero);
            SeatDigest.ResetPool();
            SeatDigest.PublishPool("flamingo", poolAt.AddMinutes(2), _ => { });
            Console.WriteLine("live-zero-blocks-local=" + (SeatPools.HasTokens(home, "flamingo", "cursor") ? "open" : "closed"));

            SeatDigest.ResetPool();
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", billBad);
            SeatDigest.PublishPool("flamingo", poolAt.AddMinutes(4), _ => { });
            var afterBad = SeatDigest.LiveCursorPercent("flamingo", poolAt.AddMinutes(4));
            Console.WriteLine("malformed-clears-live=" + (afterBad is null ? "yes" : "no"));
            File.WriteAllText(digestPath, """
                {"machines":{"flamingo":{"xai_weekly":{"remaining_pct":0}}}}
                """);
            Console.WriteLine("malformed-falls-local=" + (SeatPools.CursorPercent(home, "flamingo", poolAt.AddMinutes(4)) == 0 ? "zero" : "other"));

            SeatDigest.ResetPool();
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", billOk);
            SeatDigest.PublishPool("flamingo", poolAt.AddMinutes(6), _ => { });
            Console.WriteLine("wrong-machine-live=" + (SeatDigest.LiveCursorPercent("marchhare", poolAt.AddMinutes(6)) is null ? "none" : "set"));

            SeatDigest.ResetPool();
            SeatDigest.PublishPool("flamingo", poolAt.AddMinutes(8), _ => { });
            var expiredAt = poolAt.AddMinutes(8).AddSeconds(121);
            Console.WriteLine("live-expired=" + (SeatDigest.LiveCursorPercent("flamingo", expiredAt) is null ? "yes" : "no"));

            SeatDigest.ResetPool();
            SeatDigest.Captured.Clear();
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", null);
            var savedReport = Environment.GetEnvironmentVariable("BOB_REPORT_URL");
            Environment.SetEnvironmentVariable("BOB_REPORT_URL", "http://127.0.0.1:9/nope");
            try
            {
                SeatDigest.PublishPool("flamingo", poolAt.AddMinutes(10), _ => { });
            }
            finally
            {
                Environment.SetEnvironmentVariable("BOB_REPORT_URL", savedReport);
                Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
            }
            Console.WriteLine("post-fail-keeps-live=" + (SeatDigest.LiveCursorPercent("flamingo", poolAt.AddMinutes(10)) == 99 ? "yes" : "no"));

            var copOk = Path.Combine(scratch, "cop-ok");
            Console.WriteLine("copilot-unchanged=" + (SeatPools.HasTokens(copOk, "flamingo", "copilot") ? "yes" : "no"));
            return 0;
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_EAR_SPAWN_DRY", savedDry);
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", savedBill);
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", savedCapture);
            Environment.SetEnvironmentVariable("BOB_EAR_POOL_EVERY_S", savedGap);
            SeatDigest.ResetPool();
        }
    }
}