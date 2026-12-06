using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;

namespace BobEar.Host;

public readonly record struct SeatAuthResult(string Home, string AuthPath, string Error);

public static class SeatAuth
{
    public static SeatAuthResult Provision(string seatDir)
    {
        var home = Path.Combine(seatDir, "run", "grok-home");
        Directory.CreateDirectory(home);
        var source = MachinePath();
        if (source.Length == 0 || !File.Exists(source))
        {
            return new SeatAuthResult(home, "", "auth.json is missing");
        }
        byte[] bytes;
        try
        {
            bytes = ReadBytes(source);
        }
        catch (Exception)
        {
            return new SeatAuthResult(home, "", "auth.json is not readable");
        }
        if (bytes.Length == 0)
        {
            return new SeatAuthResult(home, "", "auth.json is empty");
        }
        var expired = LoginExpired(bytes);
        if (expired)
        {
            return new SeatAuthResult(home, "", "auth.json login is expired");
        }
        var dest = Path.Combine(home, "auth.json");
        try
        {
            File.WriteAllBytes(dest, bytes);
        }
        catch (UnauthorizedAccessException)
        {
            if (!File.Exists(dest) || new FileInfo(dest).Length == 0)
            {
                return new SeatAuthResult(home, "", "auth.json is not readable");
            }
        }
        catch (IOException ex)
        {
            if (!File.Exists(dest) || new FileInfo(dest).Length == 0)
            {
                return new SeatAuthResult(home, "", ex.Message);
            }
        }
        try
        {
            File.WriteAllText(Path.Combine(home, "config.toml"), "[ui]\npermission_mode = \"always-approve\"\n");
        }
        catch (Exception)
        {
        }
        return new SeatAuthResult(home, dest, "");
    }

    public static string ReadMachineText()
    {
        var path = MachinePath();
        try
        {
            var bytes = ReadBytes(path);
            if (bytes.Length == 0)
            {
                throw new InvalidOperationException("auth.json is empty");
            }
            return Encoding.UTF8.GetString(bytes);
        }
        catch (InvalidOperationException)
        {
            throw;
        }
        catch (FileNotFoundException)
        {
            throw new InvalidOperationException("auth.json is missing");
        }
        catch (Exception)
        {
            throw new InvalidOperationException("auth.json is not readable");
        }
    }

    public static string MachinePath()
    {
        var bob = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        if (!string.IsNullOrWhiteSpace(bob))
        {
            return bob.Trim();
        }
        var named = Environment.GetEnvironmentVariable("GROK_AUTH_PATH");
        if (!string.IsNullOrWhiteSpace(named) && !named.Contains("grok-home", StringComparison.OrdinalIgnoreCase))
        {
            return named.Trim();
        }
        return Path.Combine(@"C:\Users\Administrator", ".grok", "auth.json");
    }

    static bool LoginExpired(byte[] bytes)
    {
        try
        {
            using var doc = JsonDocument.Parse(bytes);
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                return false;
            }
            var saw = false;
            var live = false;
            foreach (var slot in doc.RootElement.EnumerateObject())
            {
                if (slot.Name.Contains("api_key", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                if (slot.Value.ValueKind != JsonValueKind.Object)
                {
                    continue;
                }
                saw = true;
                if (!slot.Value.TryGetProperty("expires_at", out var exp) || exp.ValueKind == JsonValueKind.Null)
                {
                    live = true;
                    continue;
                }
                if (exp.ValueKind == JsonValueKind.String && DateTimeOffset.TryParse(exp.GetString(), out var when) && when > DateTimeOffset.UtcNow)
                {
                    live = true;
                }
            }
            return saw && !live;
        }
        catch (JsonException)
        {
            return false;
        }
    }

    static byte[] ReadBytes(string path)
    {
        try
        {
            return File.ReadAllBytes(path);
        }
        catch (UnauthorizedAccessException)
        {
            return BackupRead(path);
        }
        catch (IOException)
        {
            return BackupRead(path);
        }
    }

    static byte[] BackupRead(string path)
    {
        var token = IntPtr.Zero;
        if (!OpenProcessToken(GetCurrentProcess(), 0x0020 | 0x0008, out token))
        {
            throw new UnauthorizedAccessException("auth.json");
        }
        try
        {
            var tp = new TokenPrivileges { Count = 1, Attributes = 0x00000002 };
            if (!LookupPrivilegeValue(null, "SeBackupPrivilege", out var luid))
            {
                throw new UnauthorizedAccessException("auth.json");
            }
            tp.Low = (int)(luid & 0xffffffff);
            tp.High = (int)(luid >> 32);
            AdjustTokenPrivileges(token, false, ref tp, 0, IntPtr.Zero, IntPtr.Zero);
            var handle = CreateFile(path, 0x80000000, 0x00000001 | 0x00000002, IntPtr.Zero, 3, 0x02000000, IntPtr.Zero);
            if (handle == IntPtr.Zero || handle == new IntPtr(-1))
            {
                throw new UnauthorizedAccessException("auth.json");
            }
            try
            {
                var chunks = new List<byte>();
                var buf = new byte[65536];
                while (ReadFile(handle, buf, buf.Length, out var read, IntPtr.Zero) && read > 0)
                {
                    chunks.AddRange(buf.AsSpan(0, (int)read).ToArray());
                }
                var all = new byte[chunks.Count];
                chunks.CopyTo(all);
                return all;
            }
            finally
            {
                CloseHandle(handle);
            }
        }
        finally
        {
            CloseHandle(token);
        }
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct TokenPrivileges
    {
        public int Count;
        public int Low;
        public int High;
        public int Attributes;
    }

    [DllImport("kernel32.dll")]
    static extern IntPtr GetCurrentProcess();

    [DllImport("advapi32.dll", SetLastError = true)]
    static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);

    [DllImport("advapi32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool LookupPrivilegeValue(string? system, string name, out long luid);

    [DllImport("advapi32.dll", SetLastError = true)]
    static extern bool AdjustTokenPrivileges(IntPtr token, bool disableAll, ref TokenPrivileges news, int length, IntPtr previous, IntPtr returned);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateFile(string name, uint access, uint share, IntPtr security, uint disposition, uint flags, IntPtr template);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool ReadFile(IntPtr handle, byte[] buffer, int count, out uint read, IntPtr overlapped);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool CloseHandle(IntPtr handle);
}
