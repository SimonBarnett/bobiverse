using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

namespace BobEar.Host;

public readonly record struct SeatUserStart(Process? Process, Stream? Output, Stream? Error, string ErrorText);

public static class SeatUser
{
    public static string StartProgram(string exe, string arguments, string cwd)
    {
        var session = LoggedOnSession();
        if (session == 0xFFFFFFFF)
        {
            return "no interactive user is logged on";
        }
        if (!WTSQueryUserToken(session, out var token))
        {
            return "no interactive user is logged on";
        }
        try
        {
            if (!DuplicateTokenEx(token, 0xF01FF, IntPtr.Zero, 2, 1, out var primary))
            {
                return new Win32Exception(Marshal.GetLastWin32Error()).Message;
            }
            try
            {
                var command = Quote(exe) + (string.IsNullOrEmpty(arguments) ? "" : " " + arguments);
                var info = new StartupInfo { cb = Marshal.SizeOf<StartupInfo>() };
                if (!CreateProcessAsUser(primary, null, command, IntPtr.Zero, IntPtr.Zero, false, 0, IntPtr.Zero, cwd, ref info, out var process))
                {
                    return new Win32Exception(Marshal.GetLastWin32Error()).Message;
                }
                CloseHandle(process.hThread);
                CloseHandle(process.hProcess);
                return "";
            }
            finally
            {
                CloseHandle(primary);
            }
        }
        finally
        {
            CloseHandle(token);
        }
    }

    public static SeatUserStart Start(string exe, string workspace, string model, string effort, bool copilot, string prompt, string grokHome, string authPath)
    {
        var session = LoggedOnSession();
        if (session == 0xFFFFFFFF)
        {
            return new SeatUserStart(null, null, null, "no interactive user is logged on");
        }
        if (!WTSQueryUserToken(session, out var token))
        {
            return new SeatUserStart(null, null, null, "no interactive user is logged on");
        }
        try
        {
            if (!DuplicateTokenEx(token, 0xF01FF, IntPtr.Zero, 2, 1, out var primary))
            {
                return new SeatUserStart(null, null, null, new Win32Exception(Marshal.GetLastWin32Error()).Message);
            }
            try
            {
                var env = EnvironmentBlock(primary, grokHome, authPath);
                try
                {
                    return Spawn(primary, exe, workspace, model, effort, copilot, prompt, env);
                }
                finally
                {
                    if (env != IntPtr.Zero)
                    {
                        Marshal.FreeHGlobal(env);
                    }
                }
            }
            finally
            {
                CloseHandle(primary);
            }
        }
        finally
        {
            CloseHandle(token);
        }
    }

    static SeatUserStart Spawn(IntPtr token, string exe, string workspace, string model, string effort, bool copilot, string prompt, IntPtr env)
    {
        if (!CreatePipe(out var inRead, out var inWrite, childReads: true) || !CreatePipe(out var outRead, out var outWrite, childReads: false) || !CreatePipe(out var errRead, out var errWrite, childReads: false))
        {
            return new SeatUserStart(null, null, null, new Win32Exception(Marshal.GetLastWin32Error()).Message);
        }
        var command = copilot
            ? Quote(exe) + " --model " + Quote(model) + (effort.Length > 0 ? " --reasoning-effort " + Quote(effort) : "") + " -i " + Quote(prompt)
            : Quote(exe) + " --cwd " + Quote(workspace) + " --trust --model " + Quote(model) + (effort.Length > 0 ? " --reasoning-effort " + Quote(effort) : "") + " -- " + Quote(prompt);
        var info = new StartupInfo
        {
            cb = Marshal.SizeOf<StartupInfo>(),
            dwFlags = 0x00000100,
            hStdInput = inRead,
            hStdOutput = outWrite,
            hStdError = errWrite,
        };
        if (!CreateProcessAsUser(token, null, command, IntPtr.Zero, IntPtr.Zero, true, 0x00000400 | 0x08000000, env, workspace, ref info, out var process))
        {
            var reason = new Win32Exception(Marshal.GetLastWin32Error()).Message;
            CloseHandle(inRead);
            CloseHandle(inWrite);
            CloseHandle(outRead);
            CloseHandle(outWrite);
            CloseHandle(errRead);
            CloseHandle(errWrite);
            return new SeatUserStart(null, null, null, reason);
        }
        CloseHandle(inRead);
        CloseHandle(outWrite);
        CloseHandle(errWrite);
        StdinHold.Add(inWrite);
        CloseHandle(process.hThread);
        var output = new FileStream(new SafeFileHandle(outRead, true), FileAccess.Read, 4096, false);
        var error = new FileStream(new SafeFileHandle(errRead, true), FileAccess.Read, 4096, false);
        Process? child = null;
        try
        {
            child = Process.GetProcessById(process.dwProcessId);
        }
        catch (Exception ex)
        {
            return new SeatUserStart(null, output, error, ex.Message);
        }
        finally
        {
            CloseHandle(process.hProcess);
        }
        return new SeatUserStart(child, output, error, "");
    }

    static uint LoggedOnSession()
    {
        var console = WTSGetActiveConsoleSessionId();
        if (console != 0xFFFFFFFF && console != 0 && SessionHasToken(console))
        {
            return console;
        }
        if (!WTSEnumerateSessions(IntPtr.Zero, 0, 1, out var list, out var count) || list == IntPtr.Zero)
        {
            return 0xFFFFFFFF;
        }
        try
        {
            var size = Marshal.SizeOf<SessionInfo>();
            uint active = 0xFFFFFFFF;
            for (var i = 0; i < count; i++)
            {
                var info = Marshal.PtrToStructure<SessionInfo>(IntPtr.Add(list, i * size));
                if (info.State != 0 || info.SessionId == 0)
                {
                    continue;
                }
                if (SessionHasToken(info.SessionId))
                {
                    active = info.SessionId;
                    break;
                }
            }
            return active;
        }
        finally
        {
            WTSFreeMemory(list);
        }
    }

    static bool SessionHasToken(uint session)
    {
        if (!WTSQueryUserToken(session, out var token))
        {
            return false;
        }
        CloseHandle(token);
        return true;
    }

    static IntPtr EnvironmentBlock(IntPtr token, string grokHome, string authPath)
    {
        if (!CreateEnvironmentBlock(out var block, token, false))
        {
            return IntPtr.Zero;
        }
        var lines = new List<string>();
        try
        {
            var offset = 0;
            while (true)
            {
                var line = Marshal.PtrToStringUni(IntPtr.Add(block, offset));
                if (string.IsNullOrEmpty(line))
                {
                    break;
                }
                if (!line.StartsWith("GROK_HOME=", StringComparison.OrdinalIgnoreCase) && !line.StartsWith("GROK_AUTH_PATH=", StringComparison.OrdinalIgnoreCase))
                {
                    lines.Add(line);
                }
                offset += (line.Length + 1) * 2;
            }
        }
        finally
        {
            DestroyEnvironmentBlock(block);
        }
        lines.Add("GROK_HOME=" + grokHome);
        lines.Add("GROK_AUTH_PATH=" + authPath);
        var chars = new List<char>();
        foreach (var line in lines)
        {
            chars.AddRange(line);
            chars.Add('\0');
        }
        chars.Add('\0');
        var memory = Marshal.AllocHGlobal(chars.Count * 2);
        Marshal.Copy(chars.ToArray(), 0, memory, chars.Count);
        return memory;
    }

    static readonly List<IntPtr> StdinHold = new();

    static bool CreatePipe(out IntPtr read, out IntPtr write, bool childReads)
    {
        var security = new SecurityAttributes
        {
            nLength = Marshal.SizeOf<SecurityAttributes>(),
            bInheritHandle = 1,
        };
        if (!CreatePipe(out read, out write, ref security, 0))
        {
            return false;
        }
        SetHandleInformation(childReads ? write : read, 1, 0);
        return true;
    }

    static string Quote(string value) => "\"" + (value ?? "").Replace("\"", "") + "\"";

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct StartupInfo
    {
        public int cb;
        public string? lpReserved;
        public string? lpDesktop;
        public string? lpTitle;
        public int dwX;
        public int dwY;
        public int dwXSize;
        public int dwYSize;
        public int dwXCountChars;
        public int dwYCountChars;
        public int dwFillAttribute;
        public int dwFlags;
        public short wShowWindow;
        public short cbReserved2;
        public IntPtr lpReserved2;
        public IntPtr hStdInput;
        public IntPtr hStdOutput;
        public IntPtr hStdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct ProcessInformation
    {
        public IntPtr hProcess;
        public IntPtr hThread;
        public int dwProcessId;
        public int dwThreadId;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct SecurityAttributes
    {
        public int nLength;
        public IntPtr lpSecurityDescriptor;
        public int bInheritHandle;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct SessionInfo
    {
        public uint SessionId;
        public IntPtr WindowStation;
        public int State;
    }

    [DllImport("kernel32.dll")]
    static extern uint WTSGetActiveConsoleSessionId();

    [DllImport("wtsapi32.dll", SetLastError = true)]
    static extern bool WTSEnumerateSessions(IntPtr server, int reserved, int version, out IntPtr sessions, out int count);

    [DllImport("wtsapi32.dll")]
    static extern void WTSFreeMemory(IntPtr memory);

    [DllImport("wtsapi32.dll", SetLastError = true)]
    static extern bool WTSQueryUserToken(uint sessionId, out IntPtr token);

    [DllImport("advapi32.dll", SetLastError = true)]
    static extern bool DuplicateTokenEx(IntPtr existing, uint access, IntPtr attributes, int level, int type, out IntPtr primary);

    [DllImport("userenv.dll", SetLastError = true)]
    static extern bool CreateEnvironmentBlock(out IntPtr environment, IntPtr token, bool inherit);

    [DllImport("userenv.dll", SetLastError = true)]
    static extern bool DestroyEnvironmentBlock(IntPtr environment);

    [DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool CreateProcessAsUser(IntPtr token, string? application, string command, IntPtr processAttributes, IntPtr threadAttributes, bool inherit, uint flags, IntPtr environment, string cwd, ref StartupInfo startup, out ProcessInformation process);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CreatePipe(out IntPtr read, out IntPtr write, ref SecurityAttributes security, int size);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetHandleInformation(IntPtr handle, uint mask, uint flags);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr handle);
}
