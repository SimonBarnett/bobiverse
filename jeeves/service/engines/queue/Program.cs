using Jeeves.Contracts;

namespace Jeeves.Engine.Queue;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.Length == 0 || args[0] != "--self-check") return 0;
        var q = new QueueEngine { Joined = true };
        q.SetShopMember("flamingo-1", true);
        q.NoteWorkerList("ghost");
        q.Upsert(Sample("SimonBarnett/bobiverse", "FR", 1));
        var absent = q.OfferBored(new SeatView("ghost", "flamingo", "idle", false, false, ""));
        Console.WriteLine(absent.Sent ? "sent" : "silent");
        Console.WriteLine(q.Rows.All(r => r.OfferedTo == "") ? "cleared" : "still-offered");
        var ok = q.OfferBored(new SeatView("flamingo-1", "flamingo", "idle", true, false, ""));
        Console.WriteLine(ok.Sent ? "offered" : "not-offered");
        q.Joined = false;
        q.Upsert(Sample("SimonBarnett/bobiverse", "FR", 2));
        var held = q.OfferBored(new SeatView("flamingo-1", "flamingo", "idle", true, false, ""));
        Console.WriteLine(held.Reason);
        q.Joined = true;
        var blocked = new QueueEngine { Joined = true };
        blocked.SetShopMember("flamingo-1", true);
        blocked.Upsert(Sample("SimonBarnett/bobiverse", "FR", 3, depends: true));
        var refused = blocked.TryAssign("Simon", "SimonBarnett/bobiverse", "FR", 3, _ => null);
        Console.WriteLine(refused);
        blocked.Upsert(Sample("SimonBarnett/bobiverse", "FR", 4));
        Console.WriteLine(blocked.TryAssign("Simon", "SimonBarnett/bobiverse", "FR", 4, _ => null));
        var skip = blocked.OfferBored(new SeatView("nope", "flamingo", "idle", false, false, ""));
        Console.WriteLine(skip.Reason);
        Console.WriteLine(blocked.Pending is null ? "mark-cleared" : "mark-left");
        var again = blocked.OfferBored(new SeatView("flamingo-1", "flamingo", "idle", true, false, ""));
        Console.WriteLine(again.Sent ? "later-offer" : "later-silent");
        return 0;
    }

    static JobRow Sample(string repo, string kind, int n, bool depends = false) => new(
        repo, kind, n, "t", "unaccepted", "", "any", false, false, false, "", depends, false,
        "author", 0, false, 0, 0, Array.Empty<string>());
}
