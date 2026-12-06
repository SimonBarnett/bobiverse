using Jeeves.Contracts;
using Jeeves.Engine.Queue;

namespace Jeeves.Engine.Resync;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.FirstOrDefault() != "--self-check") return 0;
        var queue = new QueueEngine { Joined = true };
        queue.Ignore("SimonBarnett/skip");
        queue.Upsert(new JobRow("SimonBarnett/skip", "FR", 1, "t", "unaccepted", "", "any", false, false, false, "", false, false, "a", 0, false, 0, 0, Array.Empty<string>()));
        queue.Upsert(new JobRow("SimonBarnett/keep", "FR", 2, "t", "unaccepted", "", "any", false, false, false, "", false, false, "a", 0, false, 0, 0, Array.Empty<string>()));
        var result = new ResyncEngine(queue).Run();
        Console.WriteLine($"purged={result.Purged}");
        Console.WriteLine($"unaccepted={result.Unaccepted}");
        Console.WriteLine(queue.Rows.Any(r => r.Repo.EndsWith("/skip")) ? "leaked" : "purged-ok");
        var focus = new QueueEngine { Joined = true };
        var repo = "SimonBarnett/bobiverse";
        focus.Upsert(new JobRow(repo, "FR", 7, "t", "unaccepted", "", "any", false, false, false, "", false, false, "a", 0, false, 0, 0, Array.Empty<string>()));
        focus.Upsert(new JobRow(repo, "FR", 8, "t", "unaccepted", "", "any", false, false, false, "", false, false, "a", 0, false, 0, 0, Array.Empty<string>()));
        focus.AddFocus(repo, null, 1);
        focus.AddFocus(repo, 7, 2);
        var before = focus.FocusLines().Count(l => l.StartsWith("item ", StringComparison.Ordinal));
        _ = new ResyncEngine(focus).Run();
        var after = focus.FocusLines().Count(l => l.StartsWith("item ", StringComparison.Ordinal));
        Console.WriteLine(before == 1 && after == 0 ? "focus-prune-ok" : $"focus-prune-bad before={before} after={after}");
        return 0;
    }
}
