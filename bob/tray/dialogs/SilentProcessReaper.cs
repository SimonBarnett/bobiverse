using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Management;
using System.Text;
using System.Net;
using System.Security.Cryptography;
using System.Text.RegularExpressions;

namespace BobDialogs
{
    /// <summary>FR #10487: reap wedged git/python/powershell/dotnet from bob-tray (no new PowerShell host).</summary>
    internal static class SilentProcessReaper
    {
        internal const double TickIntervalSec = 30.0;
        internal const double SilentSec = 180.0;

        static readonly HashSet<string> WatchNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "git.exe", "python.exe", "pythonw.exe", "powershell.exe", "dotnet.exe",
            "VBCSCompiler.exe", "MSBuild.exe", "TextTransform.exe",
        };

        static readonly HashSet<string> SpareNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "bob-tray.exe", "bob-ear.exe",
        };

        static readonly Regex RedirectRx = new Regex(@"(?:^|\s)(?:\d+)?>{1,2}\s*([^\s&]+)", RegexOptions.Compiled);

        /// <summary>
        /// FR #12250 / PR #12240 parity: fleet starters and agent-host shells that sit idle on purpose.
        /// Matches common/scripts/silent_process_watchdog.py resident_waiter().
        /// </summary>
        static readonly Regex ResidentWaiterRx = new Regex(
            @"(?i)(?:Start-Bob\.ps1"
            + @"|ps-script-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.ps1"
            + @"|_Watch-GrokTalk\.ps1|Watch-Halloy\.ps1|arm-next-tick\.ps1|watch_bored_push_notify\.ps1"
            + @"|launch-cursor\.ps1|cursor-agent\.ps1|Invoke-JeevesMonitorCheck\.ps1|Update-BobTrayDigestPools)",
            RegexOptions.Compiled);

        static bool ResidentWaiter(string cmdline)
        {
            return !string.IsNullOrEmpty(cmdline) && ResidentWaiterRx.IsMatch(cmdline);
        }

        /// <summary>FR #11874: cloud shop seat launchers have no log redirect while agent.cmd starts.</summary>
        static bool CloudSeatLaunchExempt(string cmdline)
        {
            string low = (cmdline ?? "").ToLowerInvariant().Replace('/', '\\');
            if (low.IndexOf("cloud-seats", StringComparison.Ordinal) < 0)
                return false;
            return low.IndexOf("run.ps1", StringComparison.Ordinal) >= 0
                || low.IndexOf("launch-cursor.ps1", StringComparison.Ordinal) >= 0;
        }

        /// <summary>FR #12654: ircBob cloud shop seats under cloud-worktrees can run quiet for minutes.</summary>
        static bool CloudWorktreeShopSeatExempt(string cmdline)
        {
            if (string.IsNullOrEmpty(cmdline))
                return false;
            string low = cmdline.ToLowerInvariant().Replace('/', '\\');
            if (low.IndexOf("cloud-worktrees", StringComparison.Ordinal) < 0)
                return false;
            if (low.IndexOf("--workspace", StringComparison.Ordinal) >= 0
                || low.IndexOf("cursor-agent", StringComparison.Ordinal) >= 0
                || low.IndexOf("launch-cursor.ps1", StringComparison.Ordinal) >= 0)
                return true;
            return false;
        }

        static readonly string[] ServiceWrapperScripts =
        {
            "start-bob.ps1",
            "start-jeeves.ps1",
            "start-aircconsole.ps1",
            "start-aircconsole-fleet.ps1",
            "start-bobcallbacksupervised.ps1",
            "start-bobfleettray.ps1",
        };

        /// <summary>FR #11987 / #11992 / #11953: NSSM Start-* and fleet tray wrappers; quiet during sync.</summary>
        static bool BobiverseServiceLaunchExempt(string cmdline)
        {
            if (string.IsNullOrEmpty(cmdline))
                return false;
            string low = cmdline.ToLowerInvariant().Replace('/', '\\');
            foreach (string name in ServiceWrapperScripts)
            {
                if (low.Contains(name))
                    return true;
            }
            return false;
        }

        /// <summary>FR #12044 / #12053 / #13770: monitor keepers sit quiet on purpose.</summary>
        static bool BobiverseMonitorSleeperExempt(string cmdline)
        {
            if (string.IsNullOrEmpty(cmdline))
                return false;
            string low = cmdline.ToLowerInvariant().Replace('/', '\\');
            return low.IndexOf("arm-next-tick.ps1", StringComparison.Ordinal) >= 0
                || low.IndexOf("jeeves-monitor-keep.ps1", StringComparison.Ordinal) >= 0;
        }

        /// <summary>FR #12597: Roslyn VBCSCompiler server sits idle between compiles.</summary>
        static bool RoslynVbcsCompilerServerExempt(string cmdline, string exeName)
        {
            if (string.Equals(exeName, "vbcscompiler.exe", StringComparison.OrdinalIgnoreCase))
                return true;
            if (string.IsNullOrEmpty(cmdline))
                return false;
            string low = cmdline.ToLowerInvariant().Replace('/', '\\');
            return low.IndexOf("vbcscompiler.dll", StringComparison.Ordinal) >= 0;
        }

        static bool SilentReapExempt(string cmdline)
        {
            return CloudSeatLaunchExempt(cmdline)
                || CloudWorktreeShopSeatExempt(cmdline)
                || BobiverseServiceLaunchExempt(cmdline)
                || BobiverseMonitorSleeperExempt(cmdline);
        }
        /// <summary>FR #11717: WMI sometimes returns null CommandLine — do not reap on image name only.</summary>
        static bool CmdlineDegraded(string cmdline, string exeName)
        {
            string c = (cmdline ?? "").Trim();
            string n = (exeName ?? "").Trim();
            if (c.Length == 0 || n.Length == 0)
                return true;
            return string.Equals(c, n, StringComparison.OrdinalIgnoreCase);
        }

        sealed class Track
        {
            internal long Cpu;
            internal long Io;
            internal long? LogSize;
            internal double QuietSince;
        }

        static readonly Dictionary<int, Track> State = new Dictionary<int, Track>();
        static double _lastTickUtc;

        internal static void Tick()
        {
            double now = (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds;
            if (_lastTickUtc > 0 && (now - _lastTickUtc) < TickIntervalSec)
                return;
            _lastTickUtc = now;
            var spare = new HashSet<int> { Process.GetCurrentProcess().Id };
            try
            {
                using (var q = new ManagementObjectSearcher(
                    "SELECT ProcessId, Name, CommandLine, CreationDate FROM Win32_Process"))
                {
                    q.Options.Timeout = TimeSpan.FromSeconds(5);
                    var seen = new HashSet<int>();
                    foreach (ManagementObject mo in q.Get())
                    {
                        string name = (mo["Name"] ?? "").ToString();
                        if (SpareNames.Contains(name))
                        {
                            int sid;
                            if (int.TryParse((mo["ProcessId"] ?? "0").ToString(), out sid))
                                spare.Add(sid);
                            continue;
                        }
                        if (!WatchNames.Contains(name))
                            continue;
                        int pid;
                        if (!int.TryParse((mo["ProcessId"] ?? "0").ToString(), out pid) || pid <= 4)
                            continue;
                        if (spare.Contains(pid))
                            continue;
                        seen.Add(pid);
                        string cmd = (mo["CommandLine"] ?? name).ToString();
                        if (ResidentWaiter(cmd))
                        {
                            State.Remove(pid);
                            continue;
                        }
                        if (SilentReapExempt(cmd))
                        {
                            State.Remove(pid);
                            continue;
                        }
                        if (RoslynVbcsCompilerServerExempt(cmd, name))
                        {
                            State.Remove(pid);
                            continue;
                        }
                        Activity a;
                        if (!TryReadActivity(pid, out a))
                            continue;
                        long? logSize = TryLogSize(cmd);
                        Track tr;
                        if (!State.TryGetValue(pid, out tr))
                        {
                            State[pid] = new Track
                            {
                                Cpu = a.Cpu,
                                Io = a.Io,
                                LogSize = logSize,
                                QuietSince = now,
                            };
                            continue;
                        }
                        bool moved = a.Cpu != tr.Cpu || a.Io != tr.Io;
                        if (logSize.HasValue && tr.LogSize.HasValue && logSize != tr.LogSize)
                            moved = true;
                        if (moved)
                        {
                            tr.Cpu = a.Cpu;
                            tr.Io = a.Io;
                            tr.LogSize = logSize;
                            tr.QuietSince = now;
                            continue;
                        }
                        if (now - tr.QuietSince < SilentSec)
                            continue;
                        if (CmdlineDegraded(cmd, name) && string.IsNullOrEmpty(GuessLogPath(cmd)))
                            continue;
                        string tail = "";
                        string logPath = GuessLogPath(cmd);
                        if (!string.IsNullOrEmpty(logPath) && File.Exists(logPath))
                        {
                            try
                            {
                                byte[] data = File.ReadAllBytes(logPath);
                                int start = Math.Max(0, data.Length - 4000);
                                tail = Encoding.UTF8.GetString(data, start, data.Length - start);
                            }
                            catch { }
                        }
                        tail = CrashHook.Redact(tail);
                        string redCmd = CrashHook.Redact(cmd.Length > 500 ? cmd.Substring(0, 500) : cmd);
                        if (KillTree(pid))
                        {
                            string body =
                                "what: silent process reaped by running watchdog (FR #10487)\r\n" +
                                "where: machine=`" + (Environment.MachineName ?? "unknown").ToLowerInvariant() + "` pid=`" + pid + "` exe=`" + name + "`\r\n" +
                                "cmdline: " + redCmd + "\r\n" +
                                "log: " + (logPath ?? "-") + "\r\n--- log tail ---\r\n" + tail +
                                "\r\n---\r\n_via-intake FR=#10487 silent-process-watchdog_\r\n";
                            TryPostIntake(pid, body);
                            TrayLifecycle.Write(
                                "silent-process-reap",
                                "pid", pid.ToString(CultureInfo.InvariantCulture),
                                "exe", name,
                                "tail", tail.Length > 200 ? tail.Substring(tail.Length - 200) : tail,
                                "via", "bob-tray-fr10487");
                            State.Remove(pid);
                        }
                    }
                    var stale = new List<int>();
                    foreach (var kv in State)
                        if (!seen.Contains(kv.Key))
                            stale.Add(kv.Key);
                    foreach (int p in stale)
                        State.Remove(p);
                }
            }
            catch { }
        }

        struct Activity
        {
            internal long Cpu;
            internal long Io;
        }

        static bool TryReadActivity(int pid, out Activity a)
        {
            a = default(Activity);
            try
            {
                using (var p = Process.GetProcessById(pid))
                {
                    p.Refresh();
                    long cpu = (long)(p.TotalProcessorTime.TotalMilliseconds * 10000L);
                    // IO counters unavailable on all SKUs; CPU alone is enough for progress checks.
                    a = new Activity { Cpu = cpu, Io = 0 };
                    return true;
                }
            }
            catch
            {
                return false;
            }
        }

        static long? TryLogSize(string cmdline)
        {
            string path = GuessLogPath(cmdline);
            if (string.IsNullOrEmpty(path) || !File.Exists(path))
                return null;
            try
            {
                return new FileInfo(path).Length;
            }
            catch
            {
                return null;
            }
        }

        static string GuessLogPath(string cmdline)
        {
            if (string.IsNullOrEmpty(cmdline))
                return "";
            Match m = RedirectRx.Match(cmdline);
            if (!m.Success)
                return "";
            string raw = m.Groups[1].Value.Trim().Trim('"');
            if (raw.Equals("nul", StringComparison.OrdinalIgnoreCase))
                return "";
            return raw;
        }

        static void TryPostIntake(int pid, string body)
        {
            try
            {
                CrashReportPolicy policy = CrashHook.LoadCrashReportPolicy();
                if (!policy.Send)
                    return;
                string url = (Environment.GetEnvironmentVariable("BOB_INTAKE_URL") ?? "https://bob.ntsa.uk/bob/v1/intake").Trim();
                string mid = (Environment.MachineName ?? "unknown").ToLowerInvariant();
                byte[] sigBytes = Encoding.UTF8.GetBytes("silent-reap|" + mid + "|" + pid);
                string sig;
                using (var sha = SHA256.Create())
                    sig = BitConverter.ToString(sha.ComputeHash(sigBytes)).Replace("-", "").ToLowerInvariant().Substring(0, 16);
                string title = ("reap: silent " + pid + " (" + mid + ")").Substring(0, Math.Min(200, ("reap: silent " + pid + " (" + mid + ")").Length));
                string escBody = body.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\r", "\\r").Replace("\n", "\\n");
                string json =
                    "{\"kind\":\"issue\",\"repo\":\"SimonBarnett/bobiverse\",\"title\":\"" + title.Replace("\"", "\\\"") + "\"," +
                    "\"body\":\"" + escBody + "\",\"idempotency_key\":\"silent-" + sig + "\",\"dedupe_key\":\"" + sig + "\"," +
                    "\"machine\":\"" + mid + "\",\"agent\":\"silent-process-watchdog:bob-tray\"}";
                var req = (HttpWebRequest)WebRequest.Create(url);
                req.Method = "POST";
                req.ContentType = "application/json; charset=utf-8";
                req.UserAgent = "bobiverse-silent-watchdog";
                req.Timeout = 8000;
                string key = (Environment.GetEnvironmentVariable("BOB_INTAKE_KEY") ?? "").Trim();
                if (key.Length > 0)
                    req.Headers["X-Bob-Intake-Key"] = key;
                byte[] data = Encoding.UTF8.GetBytes(json);
                using (var stream = req.GetRequestStream())
                    stream.Write(data, 0, data.Length);
                using (var resp = (HttpWebResponse)req.GetResponse())
                {
                    // best-effort
                }
            }
            catch { }
        }

        static bool KillTree(int pid)
        {
            try
            {
                string sys = Environment.GetFolderPath(Environment.SpecialFolder.System);
                string taskkill = Path.Combine(sys, "taskkill.exe");
                var psi = new ProcessStartInfo(taskkill, "/PID " + pid + " /T /F")
                {
                    CreateNoWindow = true,
                    UseShellExecute = false,
                };
                using (var proc = Process.Start(psi))
                {
                    if (proc == null)
                        return false;
                    proc.WaitForExit(30000);
                    return proc.ExitCode == 0;
                }
            }
            catch
            {
                return false;
            }
        }
    }
}