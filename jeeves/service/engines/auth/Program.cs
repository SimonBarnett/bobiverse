namespace Jeeves.Engine.Auth;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.FirstOrDefault() != "--self-check") return 0;
        var auth = new AuthEngine { FocusMutators = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "editor" } };
        Console.WriteLine(auth.Classify("Si", "simon"));
        Console.WriteLine(auth.Classify("bob-flamingo", ""));
        Console.WriteLine(auth.Classify("bob-flamingo", "someone"));
        Console.WriteLine(auth.Classify("monitoring", ""));
        Console.WriteLine(auth.May("assign", "bob-flamingo", "") ? "ear-yes" : "ear-no");
        Console.WriteLine(auth.May("assign", "stranger", "") ? "stranger-yes" : "stranger-no");
        Console.WriteLine(auth.May("focus", "editor", "") ? "focus-yes" : "focus-no");
        Console.WriteLine(auth.DeniedLine("assign"));
        Console.WriteLine(auth.RegisterAllowed(false) ? "reg-yes" : "reg-no");
        Console.WriteLine(auth.RegisterAllowed(true) ? "reg-op" : "reg-nope");
        return 0;
    }
}
