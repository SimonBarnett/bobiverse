namespace Jeeves.Engine.Webhooks;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.FirstOrDefault() != "--self-check") return 0;
        var hook = new WebhookEngine();
        var t0 = new DateTime(2026, 12, 5, 12, 0, 0, DateTimeKind.Utc);
        hook.Store("SimonBarnett/bobiverse", "{}", t0);
        hook.Gap("SimonBarnett/bobiverse", "missing close");
        var ages = hook.Ages(t0.AddSeconds(90));
        Console.WriteLine(ages[0].Repo + " " + ages[0].AgeSeconds);
        Console.WriteLine(hook.Logs[0]);
        Console.WriteLine(hook.Intakes[0]);
        return 0;
    }
}
