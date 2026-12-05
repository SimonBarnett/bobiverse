namespace BobEar.Host;

public readonly record struct SeatStart(bool Ok, int Pid);

public static class SeatStarter
{
    public const string LauncherBody = """
import os
import sys
from pathlib import Path
install = Path(sys.argv[1])
nick = sys.argv[2]
shop = sys.argv[3]
sys.path.insert(0, str(install / "common" / "scripts"))
sys.path.insert(0, str(install / "bob" / "scripts"))
os.environ.setdefault("BOB_IRC_WS_URL", "wss://wsirc.ntsa.uk")
secret_path = install / "config" / "ergo.password"
try:
    secret = secret_path.read_text(encoding="utf-8").strip()
except OSError:
    secret = ""
if secret:
    os.environ["BOB_IRC_PASSWORD"] = secret
import ear_cloud_workers as ear
model = ear.resolve_cursor_model(os.environ) or ""
build = ear.read_build(install)
def log(line):
    print(line, flush=True)
ear.run_one_seat(
    host="irc.ntsa.uk",
    port=6697,
    nick=nick,
    shop=shop,
    model=model,
    build=build,
    api_key="",
    key_env=dict(os.environ),
    install_root=install,
    irc_pass=os.environ.get("BOB_IRC_PASSWORD", ""),
    log=log,
    suppress_check=lambda: ("", ""),
)
""";

    public static SeatStart TryStart(string installRoot, string machine, string nick, string seatType, Action<string> log)
    {
        if (nick.Contains("-cloud", StringComparison.OrdinalIgnoreCase))
        {
            log("spawn-refuse nick=" + nick);
            return new SeatStart(false, 0);
        }
        var shop = "#" + machine.Trim().ToLowerInvariant();
        if (Environment.GetEnvironmentVariable("BOB_EAR_SPAWN_DRY") == "1")
        {
            log("start-dry=" + nick + " type=" + seatType);
            log(LauncherBody.Contains("run_one_seat(") ? "launcher=run_one_seat" : "launcher=missing");
            log(LauncherBody.Contains("-cloud") ? "launcher-cloud=yes" : "launcher-cloud=no");
            log("args=" + nick + " " + shop);
            return new SeatStart(true, 0);
        }
        if (!seatType.Equals("cursor", StringComparison.OrdinalIgnoreCase))
        {
            log("spawn-skip type=" + seatType);
            return new SeatStart(false, 0);
        }
        var python = Python();
        if (python.Length == 0)
        {
            log("spawn-fail nick=" + nick + " reason=no-python");
            return new SeatStart(false, 0);
        }
        var dir = Path.Combine(installRoot, "home", "seats", nick);
        Directory.CreateDirectory(dir);
        var script = Path.Combine(dir, "start.py");
        File.WriteAllText(script, LauncherBody);
        var logPath = Path.Combine(installRoot, "home", "logs", "seat-" + nick + ".log");
        Directory.CreateDirectory(Path.GetDirectoryName(logPath)!);
        try
        {
            var start = new System.Diagnostics.ProcessStartInfo
            {
                FileName = python,
                WorkingDirectory = dir,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            start.ArgumentList.Add(script);
            start.ArgumentList.Add(installRoot);
            start.ArgumentList.Add(nick);
            start.ArgumentList.Add(shop);
            var scripts = Path.Combine(installRoot, "common", "scripts");
            var bobScripts = Path.Combine(installRoot, "bob", "scripts");
            start.Environment["PYTHONPATH"] = scripts + Path.PathSeparator + bobScripts;
            var process = System.Diagnostics.Process.Start(start);
            if (process == null)
            {
                log("spawn-fail nick=" + nick + " reason=start");
                return new SeatStart(false, 0);
            }
            process.OutputDataReceived += (_, e) => Append(logPath, e.Data);
            process.ErrorDataReceived += (_, e) => Append(logPath, e.Data);
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            if (process.WaitForExit(2000))
            {
                log("spawn-fail nick=" + nick + " reason=exit code=" + process.ExitCode);
                return new SeatStart(false, 0);
            }
            log("start-pid=" + process.Id + " nick=" + nick);
            return new SeatStart(true, process.Id);
        }
        catch (Exception ex)
        {
            log("spawn-fail nick=" + nick + " reason=" + ex.GetType().Name);
            return new SeatStart(false, 0);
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

    static void Append(string path, string? line)
    {
        if (string.IsNullOrWhiteSpace(line))
        {
            return;
        }
        try
        {
            File.AppendAllText(path, line + Environment.NewLine);
        }
        catch (Exception)
        {
        }
    }

    static string Python()
    {
        var known = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Python312", "python.exe");
        if (File.Exists(known))
        {
            return known;
        }
        var path = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var dir in path.Split(Path.PathSeparator))
        {
            var exe = Path.Combine(dir.Trim(), "python.exe");
            if (File.Exists(exe))
            {
                return exe;
            }
        }
        return "";
    }
}
