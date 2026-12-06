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

        return EnsureStoredSkip(scratch);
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
}