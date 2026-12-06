using System.Runtime.InteropServices;

namespace BobEar.Host;

public readonly record struct SeatUserSessionRow(uint SessionId, int State);

public static class SeatUserSession
{
    public const uint Missing = 0xFFFFFFFF;
    public const int StateActive = 0;

    public static uint Select(uint consoleSessionId, IReadOnlyList<SeatUserSessionRow> enumerated, Func<uint, bool> sessionHasToken)
    {
        if (consoleSessionId != Missing && consoleSessionId != 0 && sessionHasToken(consoleSessionId))
        {
            return consoleSessionId;
        }
        foreach (var row in enumerated)
        {
            if (row.State != StateActive || row.SessionId == 0)
            {
                continue;
            }
            if (sessionHasToken(row.SessionId))
            {
                return row.SessionId;
            }
        }
        return Missing;
    }

    internal static uint SelectLoggedOnLive()
    {
        var console = WtsGetActiveConsoleSessionId();
        if (!WtsEnumerateSessions(IntPtr.Zero, 0, 1, out var list, out var count) || list == IntPtr.Zero)
        {
            return Select(console, Array.Empty<SeatUserSessionRow>(), SessionHasTokenLive);
        }
        try
        {
            var rows = new List<SeatUserSessionRow>(count);
            var size = Marshal.SizeOf<WtsSessionInfo>();
            for (var i = 0; i < count; i++)
            {
                var info = Marshal.PtrToStructure<WtsSessionInfo>(IntPtr.Add(list, i * size));
                rows.Add(new SeatUserSessionRow(info.SessionId, info.State));
            }
            return Select(console, rows, SessionHasTokenLive);
        }
        finally
        {
            WtsFreeMemory(list);
        }
    }

    static bool SessionHasTokenLive(uint session)
    {
        if (!WtsQueryUserToken(session, out var token))
        {
            return false;
        }
        CloseHandle(token);
        return true;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct WtsSessionInfo
    {
        public uint SessionId;
        public IntPtr WindowStation;
        public int State;
    }

    [DllImport("kernel32.dll", EntryPoint = "WTSGetActiveConsoleSessionId")]
    static extern uint WtsGetActiveConsoleSessionId();

    [DllImport("wtsapi32.dll", SetLastError = true, EntryPoint = "WTSEnumerateSessions")]
    static extern bool WtsEnumerateSessions(IntPtr server, int reserved, int version, out IntPtr sessions, out int count);

    [DllImport("wtsapi32.dll", EntryPoint = "WTSFreeMemory")]
    static extern void WtsFreeMemory(IntPtr memory);

    [DllImport("wtsapi32.dll", SetLastError = true, EntryPoint = "WTSQueryUserToken")]
    static extern bool WtsQueryUserToken(uint sessionId, out IntPtr token);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr handle);
}