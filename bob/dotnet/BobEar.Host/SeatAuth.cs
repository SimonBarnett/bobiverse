using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using Microsoft.Win32;

namespace BobEar.Host;

public readonly record struct SeatAuthResult(string Home, string AuthPath, string Error);

public static class SeatAuth
{
    internal const string GrokAuthPathStampFileName = "grok-auth-path.txt";

    static readonly HashSet<string> ServiceAccountLeaves = new(StringComparer.OrdinalIgnoreCase)
    {
        "SYSTEM", "LOCAL SERVICE", "NETWORK SERVICE",
    };

    static string? _lastMachineAuthPath;

    public static SeatAuthResult Provision(string seatDir)
    {
        var home = Path.Combine(seatDir, "run", "grok-home");
        Directory.CreateDirectory(home);
        byte[] bytes;
        string source;
        try
        {
            (source, bytes) = ReadMachineBytes();
        }
        catch (InvalidOperationException ex)
        {
            return new SeatAuthResult(home, "", ex.Message);
        }
        if (bytes.Length == 0)
        {
            return new SeatAuthResult(home, "", "auth.json is empty");
        }
        if (LoginExpired(bytes))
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
        catch (IOException ex) when (ex is not FileNotFoundException)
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
        var (_, bytes) = ReadMachineBytes();
        if (bytes.Length == 0)
        {
            throw new InvalidOperationException("auth.json is empty");
        }
        return Encoding.UTF8.GetString(bytes);
    }

    public static string MachinePath()
    {
        var explicitPath = ExplicitOverridePath();
        if (!string.IsNullOrWhiteSpace(explicitPath))
        {
            return explicitPath;
        }
        return _lastMachineAuthPath ?? "";
    }

    internal static IEnumerable<string> MachineAuthCandidates(string installRoot, string bobHome)
    {
        var explicitPath = ExplicitOverridePath();
        if (!string.IsNullOrWhiteSpace(explicitPath))
        {
            yield return explicitPath;
            yield break;
        }
        var stamp = ReadStampAuthPath(installRoot);
        if (!string.IsNullOrWhiteSpace(stamp))
        {
            yield return stamp;
        }
        var weeklyHome = Environment.GetEnvironmentVariable("BOB_GROK_WEEKLY_USER_HOME");
        if (!string.IsNullOrWhiteSpace(weeklyHome))
        {
            yield return Path.Combine(weeklyHome.Trim().TrimEnd('\\', '/'), ".grok", "auth.json");
        }
        else
        {
            var account = LastLoggedOnAccount();
            var interactive = UsersAuthPath(account);
            if (!string.IsNullOrWhiteSpace(interactive))
            {
                yield return interactive;
            }
        }
        yield return Path.Combine(SystemDriveUsers(), "Administrator", ".grok", "auth.json");
        if (!string.IsNullOrWhiteSpace(bobHome))
        {
            yield return Path.Combine(bobHome.Trim().TrimEnd('\\', '/'), ".grok", "auth.json");
        }
    }

    static (string Path, byte[] Bytes) ReadMachineBytes()
    {
        var installRoot = InstallRoot();
        var bobHome = BobHome(installRoot);
        string? lastMissing = null;
        foreach (var candidate in MachineAuthCandidates(installRoot, bobHome))
        {
            try
            {
                var bytes = ReadBytes(candidate);
                _lastMachineAuthPath = candidate;
                return (candidate, bytes);
            }
            catch (FileNotFoundException)
            {
                lastMissing = candidate;
                if (ExplicitOverridePath() != null)
                {
                    throw new InvalidOperationException("auth.json is missing");
                }
                continue;
            }
            catch (DirectoryNotFoundException)
            {
                lastMissing = candidate;
                if (ExplicitOverridePath() != null)
                {
                    throw new InvalidOperationException("auth.json is missing");
                }
                continue;
            }
            catch (InvalidOperationException)
            {
                throw;
            }
            catch (Exception)
            {
                throw new InvalidOperationException("auth.json is not readable");
            }
        }
        _ = lastMissing;
        throw new InvalidOperationException("auth.json is missing");
    }

    static string InstallRoot()
    {
        var root = Environment.GetEnvironmentVariable("BOB_INSTALL_ROOT");
        return string.IsNullOrWhiteSpace(root) ? @"C:\ai\bob" : root.Trim();
    }

    static string BobHome(string installRoot)
    {
        var home = Environment.GetEnvironmentVariable("BOB_HOME");
        return string.IsNullOrWhiteSpace(home) ? Path.Combine(installRoot, "home") : home.Trim();
    }

    static string? ExplicitOverridePath()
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
        return null;
    }

    static string? ReadStampAuthPath(string installRoot)
    {
        var stampFile = Path.Combine(installRoot, "run", GrokAuthPathStampFileName);
        if (!File.Exists(stampFile))
        {
            return null;
        }
        string text;
        try
        {
            text = File.ReadAllText(stampFile, Encoding.UTF8).Trim();
        }
        catch (IOException)
        {
            return null;
        }
        if (text.Length > 0 && text[0] == '\uFEFF')
        {
            text = text[1..].Trim();
        }
        if (text.Length == 0)
        {
            return null;
        }
        var line = text.Split('\n', '\r')[0].Trim().Trim('"');
        if (line.Length == 0 || IsSystemProfilePath(line))
        {
            return null;
        }
        return line;
    }

    static bool IsSystemProfilePath(string path)
    {
        return path.Contains("systemprofile", StringComparison.OrdinalIgnoreCase);
    }

    static string SystemDriveUsers()
    {
        var drive = Environment.GetEnvironmentVariable("SystemDrive");
        if (string.IsNullOrWhiteSpace(drive))
        {
            drive = "C:";
        }
        return Path.Combine(drive.TrimEnd('\\', '/'), "Users");
    }

    static string? UsersAuthPath(string? account)
    {
        if (string.IsNullOrWhiteSpace(account))
        {
            return null;
        }
        var user = account.Trim().Split('\\')[^1].Trim();
        if (user.Length == 0 || ServiceAccountLeaves.Contains(user))
        {
            return null;
        }
        var home = Path.Combine(SystemDriveUsers(), user);
        if (!Directory.Exists(home))
        {
            return null;
        }
        return Path.Combine(home, ".grok", "auth.json");
    }

    static string? LastLoggedOnAccount()
    {
        if (!OperatingSystem.IsWindows())
        {
            return null;
        }
        try
        {
            using var key = Registry.LocalMachine.OpenSubKey(
                @"SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\LogonUI");
            if (key == null)
            {
                return null;
            }
            foreach (var name in new[] { "LastLoggedOnSAMUser", "LastLoggedOnUser" })
            {
                var val = key.GetValue(name) as string;
                if (!string.IsNullOrWhiteSpace(val))
                {
                    return val.Trim();
                }
            }
        }
        catch (Exception)
        {
            return null;
        }
        return null;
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
        if (!OperatingSystem.IsWindows())
        {
            throw new UnauthorizedAccessException("auth.json");
        }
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
                var err = Marshal.GetLastWin32Error();
                if (err is 2 or 3)
                {
                    throw new FileNotFoundException("auth.json", path);
                }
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
                return chunks.ToArray();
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