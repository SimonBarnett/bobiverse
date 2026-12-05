namespace BobEar.Host.Checks;

public static class BoredChecks
{
    public static int Run(string[] args)
    {
        var t0 = DateTime.Parse("2026-12-05T15:00:00Z").ToUniversalTime();
        var seats = new SeatSupervisor();
        Console.WriteLine("next=" + SeatSupervisor.NextNick("redqueen", "cursor", new[] { "redqueen-cursor1", "redqueen-cloud2", "redqueen-cursor3" }));
        var drain = SeatSupervisor.Highest(new[] { "redqueen-cursor1", "redqueen-cursor2", "redqueen-cursor10", "redqueen-cloud9" }, "redqueen", "cursor", 1);
        Console.WriteLine("drain=" + string.Join(",", drain));
        seats.Ready("redqueen-cursor1", t0);
        Console.WriteLine("bored=" + string.Join("|", seats.Bored));
        seats.Ack("redqueen-cursor1", "SimonBarnett/bobiverse#1");
        seats.Tick(t0.AddSeconds(180));
        Console.WriteLine("while-ack=" + seats.Bored.Count);
        seats.Finish("redqueen-cursor1", reachedChannel: false, t0.AddSeconds(10));
        Console.WriteLine("missed-finish=" + seats.Bored.Count);
        seats.Finish("redqueen-cursor1", reachedChannel: true, t0.AddMinutes(5));
        Console.WriteLine("after-done=" + seats.Bored.Count);
        var idle = seats.Bored.Count;
        seats.Tick(t0.AddMinutes(5).AddSeconds(119));
        Console.WriteLine("before-cadence=" + seats.Bored.Count);
        seats.Tick(t0.AddMinutes(5).AddSeconds(120));
        Console.WriteLine("first-cadence=" + seats.Bored.Count);
        seats.Tick(t0.AddMinutes(5).AddSeconds(120 + 180));
        Console.WriteLine("next-cadence=" + seats.Bored.Count);
        Console.WriteLine("idle-was=" + idle);
        var root = Path.Combine(Path.GetTempPath(), "bob-ear-spawn-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var spawned = seats.Spawn(root, "redqueen", "cursor", 1, Array.Empty<string>());
        Console.WriteLine("spawned=" + string.Join(",", spawned));
        Console.WriteLine(File.Exists(Path.Combine(root, "run", "startworker", "req-1.json")) ? "queued=yes" : "queued=no");
        Console.WriteLine(seats.Started[0]);
        return 0;
    }
}
