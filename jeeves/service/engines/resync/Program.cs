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
        return 0;
    }
}
