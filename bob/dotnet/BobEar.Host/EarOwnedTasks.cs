using System.Diagnostics;

namespace BobEar.Host;

public static class EarOwnedTasks
{
    public static readonly TimeSpan PruneEvery = TimeSpan.FromHours(1);

    public static bool PruneDue(DateTime lastUtc, DateTime nowUtc)
    {
        return lastUtc == DateTime.MinValue || nowUtc - lastUtc >= PruneEvery;
    }

    public static string PruneFile(string installRoot)
    {
        return Path.Combine(installRoot, "common", "scripts", "Clear-BobiverseJobWorktrees.ps1");
    }

    public static string TrayExe(string installRoot)
    {
        return Path.Combine(installRoot, "tools", "bob-tray.exe");
    }

    public static void Tick(string installRoot, string machine, DateTime nowUtc, ref DateTime lastPruneUtc, Func<bool> trayRunning, Action startTray, Action prune)
    {
        if (!trayRunning())
        {
            startTray();
        }
        if (!PruneDue(lastPruneUtc, nowUtc))
        {
            return;
        }
        lastPruneUtc = nowUtc;
        prune();
    }

    public static void StartTray(string installRoot, string machine)
    {
        var exe = TrayExe(installRoot);
        if (!File.Exists(exe))
        {
            return;
        }
        if (Process.GetProcessesByName("bob-tray").Length > 0)
        {
            return;
        }
        var id = (machine ?? "").Trim().ToLowerInvariant();
        var args = "--root " + Quote(installRoot) + " --machine " + Quote(id);
        SeatUser.StartProgram(exe, args, installRoot);
    }

    public static void StartPrune(string installRoot)
    {
        var script = PruneFile(installRoot);
        if (!File.Exists(script))
        {
            return;
        }
        if (CommandLinesContain(Path.GetFileName(script)))
        {
            return;
        }
        var args = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File " + Quote(script)
            + " -RepoRoot " + Quote(installRoot)
            + " -PruneClosedJobs -DiscoverRepoRoots -MaxExtraJobTrees -1 -SkipSeatDisk";
        Process.Start(new ProcessStartInfo
        {
            FileName = "powershell.exe",
            Arguments = args,
            UseShellExecute = false,
            CreateNoWindow = true,
        });
    }

    static bool CommandLinesContain(string needle)
    {
        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = "powershell.exe",
                Arguments = "-NoProfile -Command \"Get-CimInstance Win32_Process -Filter \\\"Name = 'powershell.exe'\\\" | ForEach-Object { $_.CommandLine }\"",
                RedirectStandardOutput = true,
                UseShellExecute = false,
                CreateNoWindow = true,
            };
            using var proc = Process.Start(psi);
            if (proc == null)
            {
                return false;
            }
            var text = proc.StandardOutput.ReadToEnd();
            proc.WaitForExit(8000);
            return text.Contains(needle, StringComparison.OrdinalIgnoreCase);
        }
        catch (Exception)
        {
            return false;
        }
    }

    static string Quote(string text)
    {
        return "\"" + (text ?? "").Replace("\"", "") + "\"";
    }
}
