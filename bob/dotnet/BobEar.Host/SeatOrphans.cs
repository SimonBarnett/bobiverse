using System.Diagnostics;

namespace BobEar.Host;

public static class SeatOrphans
{
    public static IReadOnlyList<int> Matching(IEnumerable<(int Pid, string CommandLine)> rows, string nick, int keepPid)
    {
        var needle = @"cloud-seats\" + (nick ?? "").Trim() + @"\run\prompt.txt";
        var hits = new List<int>();
        foreach (var (pid, command) in rows)
        {
            if (pid <= 0 || pid == keepPid)
            {
                continue;
            }
            if ((command ?? "").Contains(needle, StringComparison.OrdinalIgnoreCase))
            {
                hits.Add(pid);
            }
        }
        return hits;
    }

    public static int Terminate(string nick, int keepPid)
    {
        if (!OperatingSystem.IsWindows() || string.IsNullOrWhiteSpace(nick))
        {
            return 0;
        }
        var n = 0;
        foreach (var pid in Matching(ReadAgents(), nick, keepPid))
        {
            try
            {
                using var proc = Process.GetProcessById(pid);
                proc.Kill(entireProcessTree: true);
                n++;
            }
            catch (Exception)
            {
            }
        }
        return n;
    }

    static List<(int Pid, string CommandLine)> ReadAgents()
    {
        var rows = new List<(int, string)>();
        var psi = new ProcessStartInfo
        {
            FileName = "powershell.exe",
            Arguments = "-NoProfile -Command \"Get-CimInstance Win32_Process -Filter \\\"Name = 'agent.exe'\\\" | ForEach-Object { $_.ProcessId.ToString() + [char]9 + (($_.CommandLine) -replace '[\\r\\n]',' ') }\"",
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        using var proc = Process.Start(psi);
        if (proc == null)
        {
            return rows;
        }
        var text = proc.StandardOutput.ReadToEnd();
        proc.WaitForExit(15000);
        foreach (var raw in text.Split('\n'))
        {
            var line = raw.TrimEnd('\r');
            var tab = line.IndexOf('\t');
            if (tab <= 0)
            {
                continue;
            }
            if (int.TryParse(line[..tab], out var pid))
            {
                rows.Add((pid, line[(tab + 1)..]));
            }
        }
        return rows;
    }
}
