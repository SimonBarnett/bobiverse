namespace BobEar.Host.Checks;

public static class FailureChecks
{
    public static int Run(string[] args)
    {
        var home = Path.Combine(Path.GetTempPath(), "bob-ear-fail-" + Guid.NewGuid().ToString("N"));
        var capture = new FailureCapture();
        var posts = 0;
        Console.WriteLine(capture.Capture(home, "FR", "SimonBarnett/bobiverse", 4, "redqueen-cursor1", "cursor", "exit_1", "slug", _ => { posts++; return 200; }) ? "slug=accepted" : "slug=rejected");
        Console.WriteLine(capture.Capture(home, "FR", "SimonBarnett/bobiverse", 4, "redqueen-cursor1", "cursor", "TypeError", "slug2", _ => { posts++; return 200; }) ? "type=accepted" : "type=rejected");
        Console.WriteLine("posts=" + posts);
        var ok = capture.Capture(
            home,
            "FR",
            "SimonBarnett/bobiverse",
            9,
            "redqueen-cursor1",
            "cursor",
            "cursor agent exited 1 after 221s: launch-cursor reported CommandNotFoundException for agent.cmd",
            "cursor-exit",
            body =>
            {
                posts++;
                Console.WriteLine(body.Contains("kind=issue", StringComparison.Ordinal) ? "kind=issue" : "kind=missing");
                Console.WriteLine("agent=" + FailureCapture.UserAgent);
                return 200;
            });
        Console.WriteLine(ok ? "captured=yes" : "captured=no");
        Console.WriteLine("shop=" + string.Join(" / ", capture.Shop));
        var log = File.ReadAllText(Path.Combine(home, "cloud-seats", "redqueen-cursor1", "seat.log"));
        Console.WriteLine(log.Contains("CommandNotFoundException", StringComparison.Ordinal) ? "log=sentence" : "log=slug");
        Console.WriteLine(log.Trim() == "TypeError" ? "log=type-only" : "log=not-type-only");
        var again = capture.Capture(
            home,
            "FR",
            "SimonBarnett/bobiverse",
            9,
            "redqueen-cursor1",
            "cursor",
            "cursor agent exited 1 after 221s: launch-cursor reported CommandNotFoundException for agent.cmd",
            "cursor-exit",
            _ => { posts++; return 200; });
        Console.WriteLine(again ? "deduped=yes" : "deduped=no");
        Console.WriteLine("posts=" + posts);
        Console.WriteLine(File.Exists(Path.Combine(home, "intake-canon", "cursor-exit.comments")) ? "comment=yes" : "comment=no");
        var queued = capture.Capture(
            home,
            "FR",
            "SimonBarnett/bobiverse",
            10,
            "redqueen-cursor1",
            "cursor",
            "worktree add for SimonBarnett/bobiverse exceeded 60s before the agent started",
            "worktree",
            _ => 503);
        var box = Path.Combine(home, "report-outbox", "worktree.json");
        Console.WriteLine(queued && File.Exists(box) ? "queued=yes" : "queued=no");
        Console.WriteLine(capture.Flush(home, "worktree", _ => 200) && !File.Exists(box) ? "flushed=yes" : "flushed=no");
        Console.WriteLine(capture.BlocksBored ? "blocked=yes" : "blocked=no");
        return 0;
    }
}
