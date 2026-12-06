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
        if (!TryRead(out var source, out var bytes, out var readError))
        {
            return new SeatAuthResult(home, "", readError);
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
        if (!TryRead(out _, out var bytes, out var error))
        {
            throw new InvalidOperationException(error);
        }
        return Encoding.UTF8.GetString(bytes);
    }

    public static string MachinePath()
    {
        if (_chosen.Length > 0)
        {
            return _chosen;
        }
        foreach (var path in Candidates())
        {
            return path;
        }
        return Path.Combine(@"C:\Users\Administrator", ".grok", "auth.json");
    }

    static string _chosen = "";

    static bool TryRead(out string path, out byte[] bytes, out string error)
    {
        path = "";
        bytes = Array.Empty<byte>();
        error = "auth.json is missing";
        var any = false;
        foreach (var candidate in Candidates())
        {
            any = true;
            try
            {
                var got = ReadBytes(candidate);
                if (got.Length == 0)
                {
                    path = candidate;
                    error = "auth.json is empty";
                    return false;
                }
                _chosen = candidate;
                path = candidate;
                bytes = got;
                error = "";
                return true;
            }
            catch (FileNotFoundException)
            {
            }
            catch (DirectoryNotFoundException)
            {
            }
            catch (Exception)
            {
                path = candidate;
                error = "auth.json is not readable";
                return false;
            }
        }
        if (!any)
        {
            error = "auth.json is missing";
        }
        return false;
    }

    static IEnumerable<string> Candidates()
    {
        var bob = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        if (!string.IsNullOrWhiteSpace(bob))
        {
            yield return bob.Trim();
            yield break;
        }
        var named = Environment.GetEnvironmentVariable("GROK_AUTH_PATH");
        if (!string.IsNullOrWhiteSpace(named) && !named.Contains("grok-home", StringComparison.OrdinalIgnoreCase))
        {
            yield return named.Trim();
            yield break;
        }
        var root = Environment.GetEnvironmentVariable("BOB_INSTALL_ROOT");
        if (string.IsNullOrWhiteSpace(root))
        {
            root = @"C:\ai\bob";
        }
        var stamp = Path.Combine(root.Trim(), "run", "grok-auth-path.txt");
        if (File.Exists(stamp))
        {
            string? line = null;
            try
            {
                foreach (var raw in File.ReadAllLines(stamp))
                {
                    var text = raw.Trim().Trim('"');
                    if (text.Length > 0)
                    {
                        line = text;
                        break;
                    }
                }
            }
            catch (IOException)
            {
            }
            if (!string.IsNullOrWhiteSpace(line) && line.IndexOf("systemprofile", StringComparison.OrdinalIgnoreCase) < 0)
            {
                yield return line;
            }
        }
        var user = LastLoggedOnUser();
        if (user.Length > 0)
        {
            yield return Path.Combine(@"C:\Users", user, ".grok", "auth.json");
        }
        yield return Path.Combine(@"C:\Users\Administrator", ".grok", "auth.json");
        yield return Path.Combine(root.Trim(), "home", ".grok", "auth.json");
    }

    static string LastLoggedOnUser()
    {
        try
        {
            var sam = Microsoft.Win32.Registry.GetValue(
                @"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\LogonUI",
                "LastLoggedOnSAMUser",
                "") as string ?? "";
            var user = sam.Trim();
            var slash = user.LastIndexOf('\\');
            if (slash >= 0)
            {
                user = user[(slash + 1)..];
            }
            user = user.Trim().TrimStart('.');
            if (user.Length == 0)
            {
                return "";
            }
            if (user.Equals("SYSTEM", StringComparison.OrdinalIgnoreCase)
                || user.Equals("LOCAL SERVICE", StringComparison.OrdinalIgnoreCase)
                || user.Equals("NETWORK SERVICE", StringComparison.OrdinalIgnoreCase))
            {
                return "";
            }
            return user;
        }
        catch (Exception)
        {
            return "";
        }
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
        catch (FileNotFoundException)
        {
            throw;
        }
        catch (DirectoryNotFoundException)
        {
            throw;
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
