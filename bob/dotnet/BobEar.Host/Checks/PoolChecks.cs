namespace BobEar.Host.Checks;

public static class PoolChecks
{
    public static int Run(string[] args)
    {
        var home = args.Length > 0 ? args[0] : Path.Combine(Path.GetTempPath(), "bob-ear-pools-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(home);
        File.WriteAllText(Path.Combine(home, "digest.json"), """
            {"machines":{"marchhare":{"xai_weekly":{"remaining_pct":97}}},"copilot":{"state":"ok","unlimited":true,"remaining":0,"percent_remaining":100,"used":1030,"max_recorded_usage":2343}}
            """);
        Console.WriteLine("cursor=" + SeatPools.CursorPercent(home, "marchhare"));
        Console.WriteLine("copilot=" + SeatPools.CopilotWord(home));
        File.WriteAllText(Path.Combine(home, "digest.json"), """
            {"machines":{"marchhare":{"xai":{"remaining_pct":true}}},"copilot":{"state":"exhausted","unlimited":false,"remaining":0,"percent_remaining":0}}
            """);
        Console.WriteLine("bool-cursor=" + (SeatPools.CursorPercent(home, "marchhare") is null ? "none" : "set"));
        Console.WriteLine("exhausted=" + SeatPools.CopilotWord(home));
        var empty = home + "-empty";
        Directory.CreateDirectory(empty);
        Console.WriteLine("missing-cursor=" + (SeatPools.CursorPercent(empty, "marchhare") is null ? "none" : "set"));
        Console.WriteLine("missing-copilot=" + SeatPools.CopilotWord(empty));
        File.WriteAllText(Path.Combine(empty, "copilot-observation.json"), """
            {"state":"ok","unlimited":true,"remaining":12,"percent_remaining":100,"max_recorded_usage":40}
            """);
        Console.WriteLine("observed=" + SeatPools.CopilotWord(empty));
        return 0;
    }
}
