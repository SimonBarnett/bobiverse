// FR #9805: the exe posts !bored — never the agent.
namespace Bobiverse.WorkerNet;

internal static class BoredPoster
{
    internal static bool TryPostProgramBored(IrcSeat seat, BusyBookkeeping busy, Action<string>? log = null)
    {
        log ??= _ => { };
        if (seat is null || !seat.CanStartAgent)
        {
            return false;
        }

        if (busy.BlocksProgramBored)
        {
            log("bored: held — ACK open");
            return false;
        }

        if (!seat.SayShop("!bored"))
        {
            return false;
        }

        log("bored -> shop");
        return true;
    }
}