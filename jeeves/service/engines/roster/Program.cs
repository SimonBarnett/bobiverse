namespace Jeeves.Engine.Roster;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.FirstOrDefault() != "--self-check") return 0;
        var roster = new RosterEngine();
        roster.OnMode("#flamingo", "+o", "Jeeves");
        roster.Replan("#flamingo");
        Console.WriteLine(roster.SentLines.Contains("MODE #flamingo +o Jeeves") ? "self-opped" : "no-self-op");
        Console.WriteLine(roster.SentLines.Contains("NAMES #flamingo") ? "names" : "no-names");
        roster.OnNames("#walrus", new[] { "@bob-walrus" }, includesSelf: false);
        Console.WriteLine(roster.IsOpped("#walrus") ? "cleared-by-omission" : "kept");
        roster.OnMode("#walrus", "+o", "Jeeves");
        roster.OnNames("#walrus", new[] { "Jeeves" }, includesSelf: true);
        Console.WriteLine(roster.IsOpped("#walrus") ? "still-op" : "cleared-by-names");
        roster.OnMode("#walrus", "-o", "Jeeves");
        Console.WriteLine(roster.IsOpped("#walrus") ? "still" : "cleared-by-mode");
        Console.WriteLine(roster.Unregister("#bobiverse", true, false, DateTime.UtcNow));
        Console.WriteLine(roster.Unregister("wonderland", true, false, DateTime.UtcNow));
        Console.WriteLine(roster.Unregister("shop", false, true, DateTime.UtcNow));
        var t = DateTime.UtcNow;
        Console.WriteLine(roster.Unregister("shop", false, false, t));
        Console.WriteLine(roster.Unregister("shop", false, false, t.AddSeconds(10)));
        Console.WriteLine(roster.SentLines.Contains("ChanServ UNREGISTER #shop") ? "sent-unreg" : "no-unreg");
        return 0;
    }
}
