namespace Jeeves.Engine.Auth;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.FirstOrDefault() != "--self-check") return 0;
        var auth = new AuthEngine();
        Console.WriteLine(auth.Classify("bob-flamingo", ""));
        Console.WriteLine(auth.Classify("bob-flamingo", "someone"));
        Console.WriteLine(auth.Classify("monitoring", ""));
        Console.WriteLine(auth.May("build", "anyone", "") ? "stranger-yes" : "stranger-no");
        Console.WriteLine(auth.DeniedLine("build"));
        Console.WriteLine(auth.RegisterAllowed(false) ? "reg-yes" : "reg-no");
        Console.WriteLine(auth.RegisterAllowed(true) ? "reg-op" : "reg-nope");
        return 0;
    }
}
