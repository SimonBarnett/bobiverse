using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;

namespace BobEar.Host;

sealed class SeatPty : IDisposable
{
    const uint ExtendedStartup = 0x00080000;
    const uint UnicodeEnvironment = 0x00000400;
    const int HandleFlagInherit = 1;
    static readonly IntPtr PseudoConsoleAttribute = new(0x00020016);
    static readonly Regex Csi = new(@"\u001b\[[0-9;?]*[A-Za-z]|\u001b\][^\u0007]*\u0007|\u001b.", RegexOptions.Compiled);

    readonly IntPtr _console;
    readonly IntPtr _inputWrite;
    readonly IntPtr _outputRead;
    readonly Thread _reader;
    bool _disposed;

    public Process Process { get; }

    SeatPty(Process process, IntPtr console, IntPtr inputWrite, IntPtr outputRead, Thread reader)
    {
        Process = process;
        _console = console;
        _inputWrite = inputWrite;
        _outputRead = outputRead;
        _reader = reader;
    }

    public static SeatPty Start(string exe, IReadOnlyList<string> args, string cwd, string logPath, Action<string>? onLine)
    {
        var input = CreatePipePair();
        var output = CreatePipePair();
        var size = new Coord { X = 120, Y = 40 };
        var hr = CreatePseudoConsole(size, input.Read, output.Write, 0, out var console);
        if (hr != 0)
        {
            throw new InvalidOperationException("pseudoconsole failed " + hr);
        }
        CloseHandle(input.Read);
        CloseHandle(output.Write);
        SetHandleInformation(input.Write, HandleFlagInherit, 0);
        SetHandleInformation(output.Read, HandleFlagInherit, 0);
        var attrSize = IntPtr.Zero;
        InitializeProcThreadAttributeList(IntPtr.Zero, 1, 0, ref attrSize);
        var attr = Marshal.AllocHGlobal(attrSize);
        if (!InitializeProcThreadAttributeList(attr, 1, 0, ref attrSize))
        {
            throw new InvalidOperationException("attribute list failed " + Marshal.GetLastWin32Error());
        }
        var value = Marshal.AllocHGlobal(IntPtr.Size);
        Marshal.WriteIntPtr(value, console);
        if (!UpdateProcThreadAttribute(attr, 0, PseudoConsoleAttribute, value, (IntPtr)IntPtr.Size, IntPtr.Zero, IntPtr.Zero))
        {
            throw new InvalidOperationException("attribute update failed " + Marshal.GetLastWin32Error());
        }
        var si = new StartupInfoEx();
        si.StartupInfo.cb = Marshal.SizeOf<StartupInfoEx>();
        si.AttributeList = attr;
        var cmd = new StringBuilder();
        cmd.Append(Quote(exe));
        foreach (var arg in args)
        {
            cmd.Append(' ');
            cmd.Append(Quote(arg.Replace('\r', ' ').Replace('\n', ' ')));
        }
        var env = EnvironmentBlock();
        var flags = ExtendedStartup | UnicodeEnvironment;
        if (!CreateProcess(exe, cmd, IntPtr.Zero, IntPtr.Zero, true, flags, env, cwd, ref si, out var pi))
        {
            var error = Marshal.GetLastWin32Error();
            Marshal.FreeHGlobal(env);
            throw new InvalidOperationException("agent start failed " + error);
        }
        Marshal.FreeHGlobal(env);
        CloseHandle(pi.Thread);
        var process = Process.GetProcessById((int)pi.ProcessId);
        var gate = new object();
        var reader = new Thread(() => ReadOutput(output.Read, logPath, onLine, gate)) { IsBackground = true };
        reader.Start();
        return new SeatPty(process, console, input.Write, output.Read, reader);
    }

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }
        _disposed = true;
        try
        {
            if (!Process.HasExited)
            {
                Process.Kill(entireProcessTree: true);
            }
        }
        catch (Exception)
        {
        }
        ClosePseudoConsole(_console);
        CloseHandle(_inputWrite);
        _reader.Join(TimeSpan.FromSeconds(2));
        CloseHandle(_outputRead);
    }

    static void ReadOutput(IntPtr handle, string logPath, Action<string>? onLine, object gate)
    {
        var stream = new FileStream(new Microsoft.Win32.SafeHandles.SafeFileHandle(handle, ownsHandle: false), FileAccess.Read);
        var buf = new byte[4096];
        var pending = new StringBuilder();
        var lastSaid = DateTime.MinValue;
        try
        {
            while (true)
            {
                var n = stream.Read(buf, 0, buf.Length);
                if (n <= 0)
                {
                    break;
                }
                var text = Csi.Replace(Encoding.UTF8.GetString(buf, 0, n), "").Replace("\r", "");
                if (text.Length == 0)
                {
                    continue;
                }
                lock (gate)
                {
                    var dir = Path.GetDirectoryName(logPath);
                    if (!string.IsNullOrEmpty(dir))
                    {
                        Directory.CreateDirectory(dir);
                    }
                    File.AppendAllText(logPath, text);
                }
                pending.Append(text);
                var rendered = pending.ToString();
                var cut = rendered.LastIndexOf('\n');
                if (cut < 0)
                {
                    continue;
                }
                var lines = rendered[..cut].Split('\n');
                pending.Clear();
                pending.Append(rendered[(cut + 1)..]);
                string? last = null;
                foreach (var line in lines)
                {
                    var trimmed = line.Trim();
                    if (trimmed.Length > 0)
                    {
                        last = trimmed;
                    }
                }
                if (last != null && onLine != null && DateTime.UtcNow - lastSaid > TimeSpan.FromSeconds(1))
                {
                    lastSaid = DateTime.UtcNow;
                    if (last.Length > 160)
                    {
                        last = last[..157] + "...";
                    }
                    onLine(last);
                }
            }
        }
        catch (Exception)
        {
        }
    }

    static string Quote(string value)
    {
        if (value.Length == 0)
        {
            return "\"\"";
        }
        if (value.IndexOfAny(new[] { ' ', '\t', '"' }) < 0)
        {
            return value;
        }
        return "\"" + value.Replace("\"", "\\\"") + "\"";
    }

    static IntPtr EnvironmentBlock()
    {
        var map = new SortedDictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (System.Collections.DictionaryEntry entry in Environment.GetEnvironmentVariables())
        {
            map[entry.Key?.ToString() ?? ""] = entry.Value?.ToString() ?? "";
        }
        var profile = @"C:\Users\Administrator";
        if (Directory.Exists(profile))
        {
            map["USERPROFILE"] = profile;
            map["HOME"] = profile;
            map["LOCALAPPDATA"] = Path.Combine(profile, "AppData", "Local");
            map["APPDATA"] = Path.Combine(profile, "AppData", "Roaming");
        }
        var block = new StringBuilder();
        foreach (var pair in map)
        {
            if (pair.Key.Length == 0)
            {
                continue;
            }
            block.Append(pair.Key).Append('=').Append(pair.Value).Append('\0');
        }
        block.Append('\0');
        var bytes = Encoding.Unicode.GetBytes(block.ToString());
        var ptr = Marshal.AllocHGlobal(bytes.Length);
        Marshal.Copy(bytes, 0, ptr, bytes.Length);
        return ptr;
    }

    static PipePair CreatePipePair()
    {
        var sa = new SecurityAttributes { Length = Marshal.SizeOf<SecurityAttributes>(), Inherit = true };
        if (!CreatePipe(out var read, out var write, ref sa, 0))
        {
            throw new InvalidOperationException("pipe failed " + Marshal.GetLastWin32Error());
        }
        return new PipePair(read, write);
    }

    readonly record struct PipePair(IntPtr Read, IntPtr Write);

    [StructLayout(LayoutKind.Sequential)]
    struct SecurityAttributes
    {
        public int Length;
        public IntPtr Descriptor;
        public bool Inherit;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct Coord
    {
        public short X;
        public short Y;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct StartupInfo
    {
        public int cb;
        public string? Reserved;
        public string? Desktop;
        public string? Title;
        public int X;
        public int Y;
        public int XSize;
        public int YSize;
        public int XCountChars;
        public int YCountChars;
        public int FillAttribute;
        public int Flags;
        public short ShowWindow;
        public short Reserved2;
        public IntPtr Reserved2Ptr;
        public IntPtr StdInput;
        public IntPtr StdOutput;
        public IntPtr StdError;
    }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct StartupInfoEx
    {
        public StartupInfo StartupInfo;
        public IntPtr AttributeList;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct ProcessInformation
    {
        public IntPtr Process;
        public IntPtr Thread;
        public uint ProcessId;
        public uint ThreadId;
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CreatePipe(out IntPtr read, out IntPtr write, ref SecurityAttributes attributes, uint size);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool SetHandleInformation(IntPtr handle, uint mask, uint flags);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr handle);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern int CreatePseudoConsole(Coord size, IntPtr input, IntPtr output, uint flags, out IntPtr console);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern int ClosePseudoConsole(IntPtr console);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool InitializeProcThreadAttributeList(IntPtr list, int count, uint flags, ref IntPtr size);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool UpdateProcThreadAttribute(IntPtr list, uint flags, IntPtr attribute, IntPtr value, IntPtr size, IntPtr previous, IntPtr returnSize);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool CreateProcess(string application, StringBuilder command, IntPtr processAttributes, IntPtr threadAttributes, bool inherit, uint flags, IntPtr environment, string directory, ref StartupInfoEx startup, out ProcessInformation information);
}
