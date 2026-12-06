namespace BobEar.Host;

public readonly record struct SeatStart(bool Ok, int Pid, SeatSession? Session);

public static class SeatStarter
{
    public static SeatStart TryStart(string installRoot, string machine, string nick, string seatType, Action<string> log, CancellationToken stopping = default)
    {
        if (nick.Contains("-cloud", StringComparison.OrdinalIgnoreCase))
        {
            log("spawn-refuse nick=" + nick);
            return new SeatStart(false, 0, null);
        }
        var shop = "#" + machine.Trim().ToLowerInvariant();
        if (Environment.GetEnvironmentVariable("BOB_EAR_SPAWN_DRY") == "1")
        {
            log("start-dry=" + nick + " type=" + seatType);
            log("launcher=SeatSession");
            log("launcher-cloud=no");
            log("runtime=net8");
            log("args=" + nick + " " + shop);
            return new SeatStart(true, 0, null);
        }
        if (!seatType.Equals("cursor", StringComparison.OrdinalIgnoreCase) && !seatType.Equals("copilot", StringComparison.OrdinalIgnoreCase))
        {
            log("spawn-skip type=" + seatType);
            return new SeatStart(false, 0, null);
        }
        try
        {
            var session = SeatSession.Start(installRoot, machine, nick, log, stopping);
            if (!session.Running)
            {
                session.Dispose();
                log("spawn-fail nick=" + nick + " reason=seat-stopped");
                return new SeatStart(false, 0, null);
            }
            log("seat-runtime=net8 nick=" + nick);
            return new SeatStart(true, 0, session);
        }
        catch (Exception ex)
        {
            log("spawn-fail nick=" + nick + " reason=" + ex.GetType().Name);
            return new SeatStart(false, 0, null);
        }
    }

    public static bool Alive(int pid)
    {
        if (pid <= 0)
        {
            return true;
        }
        try
        {
            var process = System.Diagnostics.Process.GetProcessById(pid);
            return !process.HasExited;
        }
        catch (Exception)
        {
            return false;
        }
    }
}
