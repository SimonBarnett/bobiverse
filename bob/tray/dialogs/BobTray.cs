// t832u: the systray as a compiled exe (bob-tray.exe). Icon, context menu, click handling, hover text, flashing and the Status / About
// windows (hosted in-process) all run natively, so the menu opens at once and nothing waits on PowerShell.
// The slow DATA work (digest webhook, Cursor/Grok usage, stall alerts, IRC watcher, !startworker queue) stays in the existing
// PowerShell tray script, started HIDDEN by this exe in "engine" mode (BOB_TRAY_ENGINE=1: it owns no icon and no window). It publishes
// <root>\run\tray-status.json every poll; this exe reads it every 2 s and tells the engine what to do through <root>\run\tray-cmd.txt
// (ack | exit | restart; operator/ear -> host: reload FR #5111), which the engine picks up within 2 s.
// FR #2697: this host also writes run\startworker\tray.alive every 2 s on a System.Threading.Timer so a blocked PS UI
// poll cannot starve the ear's !startworker heartbeat check.
// FR #4136: HealEngine also restarts when engine.alive (written by the PS queue tick) is stale while the process
// is still alive; tray.alive carries engine_last_tick for the ear's engine_stale NACK.
// FR #9011: never block the WinForms pump with digest WaitForExit or WMI heal — dead NotifyIcon clicks while process stays up.
using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Management;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Reflection;
using System.Text;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace BobDialogs
{
    // FR #8719 / BOB-23: MarchHare Cursor tokens from fleet-cursor-private.json (si@ntsa.uk).
    // Never Get-BobTrayCursorFuelRemaining / local Spending — fail-when is "gates on local box only".
    internal static class MarchHareCursorGate
    {
        public const string PrivateFileName = "fleet-cursor-private.json";

        public static bool IsExhausted(string installRoot)
        {
            string[] roots = CandidateRoots(installRoot);
            for (int i = 0; i < roots.Length; i++)
            {
                string root = roots[i];
                if (string.IsNullOrEmpty(root)) continue;
                string path = Path.Combine(root, PrivateFileName);
                if (!File.Exists(path)) continue;
                try
                {
                    string text = File.ReadAllText(path, Encoding.UTF8);
                    if (text.Length > 0 && text[0] == '\uFEFF') text = text.Substring(1);
                    Dictionary<string, object> doc = Common.Dict(Common.ParseJson(text));
                    if (doc == null) continue;
                    if (!Common.Bool(doc, "fresh")) continue;
                    if (!doc.ContainsKey("remaining") || doc["remaining"] == null) continue;
                    int rem = Common.Int(doc, "remaining", -1);
                    if (rem < 0) continue;
                    return rem <= 0;
                }
                catch { }
            }
            return false;
        }

        public static string DumpStatusJson(string installRoot)
        {
            bool exhausted = IsExhausted(installRoot);
            Dictionary<string, object> doc = new Dictionary<string, object>();
            doc["ok"] = true;
            doc["exhausted"] = exhausted;
            doc["gate"] = "marchhare-cursor";
            doc["source"] = PrivateFileName;
            return new System.Web.Script.Serialization.JavaScriptSerializer().Serialize(doc);
        }

        static string[] CandidateRoots(string installRoot)
        {
            string digest = (Environment.GetEnvironmentVariable("BOB_DIGEST_HOME") ?? "").Trim();
            string home = (Environment.GetEnvironmentVariable("BOB_HOME") ?? "").Trim();
            string root = installRoot ?? "";
            return new string[] {
                root,
                digest,
                home,
                root.Length > 0 ? Path.Combine(root, "home") : ""
            };
        }
    }

    internal static class WorkerLauncher
    {
        [StructLayout(LayoutKind.Sequential)]
        struct PROCESS_BASIC_INFORMATION { public IntPtr ExitStatus, PebBaseAddress, AffinityMask, BasePriority, UniqueProcessId, InheritedFromUniqueProcessId; }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct STARTUPINFO
        {
            public int cb; public string lpReserved, lpDesktop, lpTitle; public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
            public short wShowWindow, cbReserved2; public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }

        [DllImport("ntdll.dll")] static extern int NtQueryInformationProcess(IntPtr h, int cls, ref PROCESS_BASIC_INFORMATION pbi, int len, out int ret);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern bool CreateProcessW(string app, StringBuilder cmd, IntPtr pa, IntPtr ta, bool inherit, int flags, IntPtr env, string cwd, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

        // FR #6429: CREATE_NEW_CONSOLE | CREATE_UNICODE_ENVIRONMENT when passing a child-only env block.
        // FR #8568: CREATE_BREAKAWAY_FROM_JOB so monitor/shell job teardown cannot wipe seats.
        const int CreateNewConsole = 0x00000010;
        const int CreateUnicodeEnvironment = 0x00000400;
        const int CreateBreakawayFromJob = 0x01000000;
        // FR #9097: Access Denied when the parent job forbids breakaway (compiled-menu path).
        const int ErrorAccessDenied = 5;

        public const int MaxWorkers = 2;   // t815u / FR #2667: hard Workers AGENT-seat cap (plan/maintenance/jeeves uncapped)
        // FR #6429: tray OpenCode free/paid slot defaults (overridden by models.opencodeFree / opencodePaid).
        public const string DefaultOpencodeFreeModel = "opencode/deepseek-v4.1-flash-free";
        public const string DefaultOpencodePaidModel = "opencode-go/deepseek-v4-pro";
        // FR #8695 / BOB-53: compiled default. Optional tray/config priorityMcpUrl must still be https://mcp.ntsa.uk.
        public const string DefaultPriorityMcpUrl = "https://mcp.ntsa.uk/mcp";

        static readonly Regex SeatName = new Regex("^bob-worker(-[0-9a-f]+)?$", RegexOptions.IgnoreCase);
        // FR #9640: jeeves = Agents > Jeeves (agent-like IRC, outside Workers MaxWorkers=2).
        static readonly Regex ModeArg = new Regex(@"--mode[=\s]+(agent|plan|monitor|maintenance|jeeves)\b", RegexOptions.IgnoreCase);

        // FR #3180: LaunchCalls counts WorkerLauncher.Launch invocations (headless --watchdog-ticks harness).
        public static int LaunchCalls = 0;

        // FR #3180: seat starts are manual only. Kept as always-false so old callers / docs refs compile-safe.
        public static bool SeatHealEnabled()
        {
            return false;
        }

        public static int SeatsMissing()
        {
            int n = Seats();
            return n < MaxWorkers ? MaxWorkers - n : 0;
        }

        static int ParentOf(Process p)
        {
            try
            {
                PROCESS_BASIC_INFORMATION pbi = new PROCESS_BASIC_INFORMATION(); int ret;
                if (NtQueryInformationProcess(p.Handle, 0, ref pbi, Marshal.SizeOf(pbi), out ret) == 0) return pbi.InheritedFromUniqueProcessId.ToInt32();
            }
            catch { }
            return -1;
        }

        static string ModeFromCommandLine(string cl)
        {
            // FR #3181: missing/unreadable cmdline is unknown (never count as agent).
            if (string.IsNullOrEmpty(cl)) return "unknown";
            Match m = ModeArg.Match(cl);
            return m.Success ? m.Groups[1].Value.ToLowerInvariant() : "unknown";
        }

        // FR #3181 / FR #4307 / FR #4458: agent roots, plus IRC markers not under one of those roots.
        public static int Seats()
        {
            List<int> ids = new List<int>();
            List<int> parents = new List<int>();
            List<string> seatModes = new List<string>();
            LoadBobWorkerRows(ids, parents, seatModes);
            HashSet<int> roots = new HashSet<int>();
            Dictionary<int, int> parentOf = new Dictionary<int, int>();
            for (int i = 0; i < ids.Count; i++)
            {
                parentOf[ids[i]] = parents[i];
                if (ids.Contains(parents[i])) continue;
                if (string.Equals(seatModes[i], "agent", StringComparison.OrdinalIgnoreCase))
                    roots.Add(ids[i]);
            }
            HashSet<int> identities = new HashSet<int>(roots);
            foreach (int pid in IrcAgentSeatPids())
            {
                if (PidUnderAgentRoot(pid, parentOf, roots)) continue;
                identities.Add(pid);
            }
            return identities.Count;
        }

        static bool PidUnderAgentRoot(int pid, Dictionary<int, int> parentOf, HashSet<int> roots)
        {
            HashSet<int> seen = new HashSet<int>();
            int cur = pid;
            while (cur > 0 && seen.Add(cur))
            {
                if (roots.Contains(cur)) return true;
                int pp;
                if (!parentOf.TryGetValue(cur, out pp)) return false;
                cur = pp;
            }
            return false;
        }

        static void LoadBobWorkerRows(List<int> ids, List<int> parents, List<string> seatModes)
        {
            try
            {
                using (ManagementObjectSearcher q = new ManagementObjectSearcher(
                    "SELECT ProcessId, ParentProcessId, Name, CommandLine FROM Win32_Process WHERE Name LIKE 'bob-worker%'"))
                {
                    foreach (ManagementObject mo in q.Get())
                    {
                        try
                        {
                            string name = Convert.ToString(mo["Name"] ?? "");
                            string baseName = Path.GetFileNameWithoutExtension(name);
                            if (!SeatName.IsMatch(baseName)) continue;
                            ids.Add(Convert.ToInt32(mo["ProcessId"]));
                            parents.Add(Convert.ToInt32(mo["ParentProcessId"]));
                            seatModes.Add(ModeFromCommandLine(Convert.ToString(mo["CommandLine"] ?? "")));
                        }
                        catch { }
                    }
                }
            }
            catch { }
        }

        static IEnumerable<int> IrcAgentSeatPids()
        {
            List<int> list = new List<int>();
            try
            {
                string dir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "Bobiverse", "worker", "run", "seats");
                if (!Directory.Exists(dir)) return list;
                foreach (string f in Directory.GetFiles(dir, "*.irc.json"))
                {
                    try
                    {
                        string text = File.ReadAllText(f);
                        Match modeM = Regex.Match(text, "\"mode\"\\s*:\\s*\"([^\"]+)\"");
                        if (modeM.Success && !string.Equals(modeM.Groups[1].Value, "agent", StringComparison.OrdinalIgnoreCase))
                            continue;
                        int pid = 0;
                        Match m = Regex.Match(text, "\"pid\"\\s*:\\s*(\\d+)");
                        if (m.Success) int.TryParse(m.Groups[1].Value, out pid);
                        if (pid <= 0) { try { File.Delete(f); } catch { } continue; }
                        try { Process.GetProcessById(pid); list.Add(pid); }
                        catch { try { File.Delete(f); } catch { } }
                    }
                    catch { }
                }
            }
            catch { }
            return list;
        }

        static IEnumerable<int> LiveAgentRootPids()
        {
            List<int> ids = new List<int>();
            List<int> parents = new List<int>();
            List<string> seatModes = new List<string>();
            LoadBobWorkerRows(ids, parents, seatModes);
            for (int i = 0; i < ids.Count; i++)
            {
                if (ids.Contains(parents[i])) continue;
                if (string.Equals(seatModes[i], "agent", StringComparison.OrdinalIgnoreCase))
                    yield return ids[i];
            }
        }

        public static int SeatsForModes(params string[] modes)
        {
            HashSet<string> wanted = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if (modes == null || modes.Length == 0) wanted.Add("agent");
            else foreach (string m in modes) if (!string.IsNullOrEmpty(m)) wanted.Add(m.Trim().ToLowerInvariant());

            List<int> ids = new List<int>();
            List<int> parents = new List<int>();
            List<string> seatModes = new List<string>();
            try
            {
                using (ManagementObjectSearcher q = new ManagementObjectSearcher(
                    "SELECT ProcessId, ParentProcessId, Name, CommandLine FROM Win32_Process WHERE Name LIKE 'bob-worker%'"))
                {
                    foreach (ManagementObject mo in q.Get())
                    {
                        try
                        {
                            string name = Convert.ToString(mo["Name"] ?? "");
                            string baseName = Path.GetFileNameWithoutExtension(name);
                            if (!SeatName.IsMatch(baseName)) continue;
                            int pid = Convert.ToInt32(mo["ProcessId"]);
                            int ppid = Convert.ToInt32(mo["ParentProcessId"]);
                            string mode = ModeFromCommandLine(Convert.ToString(mo["CommandLine"] ?? ""));
                            ids.Add(pid);
                            parents.Add(ppid);
                            seatModes.Add(mode);
                        }
                        catch { }
                    }
                }
            }
            catch
            {
                // FR #3181: WMI/CommandLine failure → unknown (do not count as agent for the hard cap).
                foreach (Process p in Process.GetProcesses())
                {
                    try
                    {
                        if (!SeatName.IsMatch(p.ProcessName)) continue;
                        ids.Add(p.Id);
                        parents.Add(ParentOf(p));
                        seatModes.Add("unknown");
                    }
                    catch { }
                }
            }
            int n = 0;
            for (int i = 0; i < ids.Count; i++)
            {
                if (ids.Contains(parents[i])) continue;
                if (wanted.Contains(seatModes[i])) n++;
            }
            return n;
        }

        public static string CapRefusal(string mode = "agent")
        {
            // FR #9640 / FR #11364: agent-seat cap only. Agents > Plan/Priority (vendored) and Agents > Jeeves
            // (--mode jeeves) never hit this cap; Seats() counts agent roots only.
            if (!string.Equals(mode ?? "agent", "agent", StringComparison.OrdinalIgnoreCase))
                return "";
            int n = Seats();
            return n >= MaxWorkers ? "Max " + MaxWorkers + " workers (" + n + " agent seats). Close a worker window first." : "";
        }

        // FR #1643: true when another process still has the hashed bob-worker-*.exe open (seat holds the run copy).
        static bool IsWorkerExeInUse(string path)
        {
            try
            {
                using (FileStream fs = new FileStream(path, FileMode.Open, FileAccess.ReadWrite, FileShare.None))
                    return false;
            }
            catch (IOException) { return true; }
            catch (UnauthorizedAccessException) { return true; }
            catch { return true; }
        }

        static string Quote(string a) { return Regex.IsMatch(a, "[\\s\"]") ? "\"" + a.Replace("\"", "\\\"") + "\"" : a; }

        // FR #2421: prefer bob-worker --describe-launch JSON (same plan as Watch-BobTray / CLI).
        static bool IsExplicitAgent(string agent)
        {
            if (string.IsNullOrEmpty(agent)) return false;
            string a = agent.Trim().ToLowerInvariant();
            return a == "grok" || a == "cursor" || a == "opencode";
        }

        static bool TryDescribeLaunch(string installExe, string root, string mode, string machine, string agent, out string run, out List<string> argv, out string wd, out string title)
        {
            run = ""; argv = null; wd = ""; title = "";
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = installExe;
                StringBuilder args = new StringBuilder();
                args.Append("--describe-launch --mode ").Append(Quote(mode));
                args.Append(" --install-root ").Append(Quote(root));
                if (machine.Length > 0) args.Append(" --machine-id ").Append(Quote(machine));
                if (IsExplicitAgent(agent)) args.Append(" --agent ").Append(Quote(agent.Trim().ToLowerInvariant()));
                psi.Arguments = args.ToString();
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                psi.CreateNoWindow = true;
                using (Process p = Process.Start(psi))
                {
                    if (p == null) return false;
                    // FR #2430: drain stderr while reading stdout — redirecting both without
                    // draining stderr can fill the pipe and deadlock until the 8s kill.
                    string stderr = "";
                    System.Threading.Thread errThread = new System.Threading.Thread(() =>
                    {
                        try { stderr = p.StandardError.ReadToEnd(); } catch { }
                    });
                    errThread.IsBackground = true;
                    errThread.Start();
                    string json = p.StandardOutput.ReadToEnd();
                    errThread.Join(8000);
                    if (!p.WaitForExit(8000)) { try { p.Kill(); } catch { } return false; }
                    if (p.ExitCode != 0 || string.IsNullOrWhiteSpace(json)) return false;
                    Dictionary<string, object> d = Common.Dict(Common.ParseJson(json.Trim()));
                    if (d == null) return false;
                    run = Common.Str(d, "run_exe");
                    wd = Common.Str(d, "cwd");
                    title = Common.Str(d, "title");
                    IList raw = Common.List(d.ContainsKey("argv") ? d["argv"] : null);
                    if (raw == null || raw.Count == 0 || run.Length == 0) return false;
                    argv = new List<string>();
                    foreach (object o in raw) argv.Add(Convert.ToString(o, System.Globalization.CultureInfo.InvariantCulture));
                    return argv.Count > 0;
                }
            }
            catch { return false; }
        }

        // FR #7669 / #10560: bridge config.json seat_target 0 (same contract as Test-BobTraySeatsOff). Read each call.
        public static bool SeatsOff()
        {
            try
            {
                string home = Environment.GetEnvironmentVariable("BOB_BRIDGE_HOME");
                if (string.IsNullOrWhiteSpace(home))
                {
                    string profile = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                    home = Path.Combine(profile, ".grok", "bob-bridge");
                }
                string cfg = Path.Combine(home, "config.json");
                if (!File.Exists(cfg)) return false;
                string text = File.ReadAllText(cfg);
                return System.Text.RegularExpressions.Regex.IsMatch(
                    text, "\"seat_target\"\\s*:\\s*0(\\D|$)");
            }
            catch { return false; }
        }

        // FR #9142 / #9240 / #9346: <root>\run\startworker\empty-online.disabled kill switch.
        public static bool EmptyOnlineDisabled(string root)
        {
            try
            {
                if (string.IsNullOrEmpty(root)) return false;
                string p = Path.Combine(root, "run", "startworker", "empty-online.disabled");
                return File.Exists(p);
            }
            catch { return false; }
        }

        // FR #9346: TipForm click / explicit !startworker only. Fail-closed otherwise.
        public static bool SeatStartTriggerIsManual(string trigger)
        {
            string t = (trigger ?? "").Trim().ToLowerInvariant();
            if (t.Length == 0) return false;
            if (t == "menu" || t == "jeeves-menu" || t == "startworker") return true;
            if (t.StartsWith("workers-")) return true;
            return false;
        }

        // FR #9240 / #9346: same contract as Test-BobTrayEmptyOnlineBlocksAutoStart (PS shared guard).
        public static bool EmptyOnlineBlocksAutoStart(string root, string trigger)
        {
            if (!EmptyOnlineDisabled(root)) return false;
            return !SeatStartTriggerIsManual(trigger);
        }

        // Same contract as Start-BobTrayWorkerExe: fresh agent every click, run-copy of the exe so a seat never locks the install,
        // its own visible console (CREATE_NEW_CONSOLE). Returns the pid, or 0 with `error` set.
        public static int Launch(string root, string mode, string machine, out string error)
        {
            return Launch(root, mode, machine, "", out error);
        }

        // agent is "" or "auto" for Grok then Cursor then OpenCode. grok/cursor/opencode never substitute.
        public static int Launch(string root, string mode, string machine, string agent, out string error)
        {
            return Launch(root, mode, machine, agent, null, out error);
        }

        // FR #6429: childEnv is applied only to the new seat process (never the tray / tray-env.json).
        public static int Launch(string root, string mode, string machine, string agent, IDictionary childEnv, out string error)
        {
            return Launch(root, mode, machine, agent, childEnv, out error, "");
        }

        // FR #8679 / BOB-37: cwdOverride (e.g. J:\ for Agents > Jeeves) wins over describe-launch cwd.
        public static int Launch(string root, string mode, string machine, string agent, IDictionary childEnv, out string error, string cwdOverride)
        {
            return Launch(root, mode, machine, agent, childEnv, out error, cwdOverride, "menu");
        }

        // FR #9346: trigger shares the PS empty-online.disabled guard (TipForm clicks pass menu / workers-* / jeeves-menu).
        public static int Launch(string root, string mode, string machine, string agent, IDictionary childEnv, out string error, string cwdOverride, string trigger)
        {
            error = "";
            // Shop seats are cloud clients inside bob-ear. Never launch a desktop CLI worker.
            if (string.Equals(mode, "agent", StringComparison.OrdinalIgnoreCase))
            {
                error = "Desktop CLI seats are not started by the tray. Cloud seats run inside bob-ear.";
                return 0;
            }
            if (string.Equals(mode, "agent", StringComparison.OrdinalIgnoreCase) && SeatsOff())
            {
                error = "Seats are off on this machine (seat target 0).";
                return 0;
            }
            if (string.Equals(mode, "agent", StringComparison.OrdinalIgnoreCase) && EmptyOnlineBlocksAutoStart(root, trigger))
            {
                error = "empty-online.disabled blocks auto trigger=" + ((trigger ?? "").Trim().Length > 0 ? trigger.Trim() : "other");
                return 0;
            }
            LaunchCalls++;
            string refusal = CapRefusal(mode);
            if (refusal.Length > 0) { error = refusal; return 0; }
            string exe = Path.Combine(root, "worker\\bob-worker.exe");
            if (!File.Exists(exe)) { error = "bob-worker.exe is missing:\n" + exe + "\n\nReinstall or upgrade the bob MSI."; return 0; }

            string run = "";
            List<string> argv = null;
            string wd = "";
            string title = "";
            bool fromPlan = TryDescribeLaunch(exe, root, mode, machine, agent, out run, out argv, out wd, out title);

            if (!fromPlan)
            {
                // Fallback: local hash/argv (must stay aligned with describe_worker_exe_launch).
                string hash;
                using (SHA256 sha = SHA256.Create()) using (FileStream fs = new FileStream(exe, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                    hash = BitConverter.ToString(sha.ComputeHash(fs)).Replace("-", "").Substring(0, 12).ToLowerInvariant();
                string bin = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "Bobiverse\\worker\\bin");
                Directory.CreateDirectory(bin);
                run = Path.Combine(bin, "bob-worker-" + hash + ".exe");
                argv = new List<string>(new string[] { "--mode", mode, "--install-root", root });
                if (machine.Length > 0) { argv.Add("--machine-id"); argv.Add(machine); }
                if (IsExplicitAgent(agent)) { argv.Add("--agent"); argv.Add(agent.Trim().ToLowerInvariant()); }
                wd = Path.Combine(root, mode == "plan" ? "plan" : "worker");
                title = "Bob " + mode + " - starting (closing this window ends the agent)";
            }

            string binDir = Path.GetDirectoryName(run) ?? Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "Bobiverse\\worker\\bin");
            Directory.CreateDirectory(binDir);
            if (!File.Exists(run))
            {
                File.Copy(exe, run, true);
            }
            // FR #1643: defer delete while a live seat still holds the hashed run exe (in use / locked).
            foreach (string old in Directory.GetFiles(binDir, "bob-worker-*.exe"))
            {
                if (string.Equals(old, run, StringComparison.OrdinalIgnoreCase)) continue;
                if (IsWorkerExeInUse(old)) continue;
                try { File.Delete(old); } catch { }
            }

            if (!string.IsNullOrEmpty(cwdOverride))
            {
                wd = cwdOverride;
            }
            else if (string.IsNullOrEmpty(wd) || !Directory.Exists(wd))
            {
                wd = Path.Combine(root, mode == "plan" ? "plan" : "worker");
                if (!Directory.Exists(wd)) wd = root;
            }
            if (string.IsNullOrEmpty(title)) title = "Bob " + mode + " - starting (closing this window ends the agent)";

            StringBuilder cmd = new StringBuilder(Quote(run));
            foreach (string a in argv) cmd.Append(' ').Append(Quote(a));
            STARTUPINFO si = new STARTUPINFO(); si.cb = Marshal.SizeOf(si);
            si.lpTitle = title;
            PROCESS_INFORMATION pi;
            IntPtr envBlock = IntPtr.Zero;
            // FR #8568: prefer breakaway from the parent job object (CREATE_NEW_CONSOLE alone is not enough).
            // FR #9097: on Access Denied (5) retry without breakaway (seat stays in parent job / kill-on-close).
            int flags = CreateNewConsole | CreateBreakawayFromJob;
            try
            {
                if (childEnv != null && childEnv.Count > 0)
                {
                    envBlock = BuildChildEnvironmentBlock(childEnv);
                    flags |= CreateUnicodeEnvironment;
                }
                if (!CreateProcessW(run, cmd, IntPtr.Zero, IntPtr.Zero, false, flags, envBlock, wd, ref si, out pi))
                {
                    int err = Marshal.GetLastWin32Error();
                    if (err != ErrorAccessDenied)
                    {
                        error = "start failed: " + new Win32Exception(err).Message;
                        return 0;
                    }
                    // Fresh buffers: CreateProcessW can mutate the command line / STARTUPINFO.
                    cmd = new StringBuilder(Quote(run));
                    foreach (string a in argv) cmd.Append(' ').Append(Quote(a));
                    si = new STARTUPINFO(); si.cb = Marshal.SizeOf(si);
                    si.lpTitle = title;
                    int retryFlags = CreateNewConsole;
                    if (envBlock != IntPtr.Zero) retryFlags |= CreateUnicodeEnvironment;
                    if (!CreateProcessW(run, cmd, IntPtr.Zero, IntPtr.Zero, false, retryFlags, envBlock, wd, ref si, out pi))
                    {
                        error = "start failed: " + new Win32Exception(Marshal.GetLastWin32Error()).Message;
                        return 0;
                    }
                }
            }
            finally
            {
                if (envBlock != IntPtr.Zero) Marshal.FreeHGlobal(envBlock);
            }
            CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
            RememberClickedSeat(root, machine, pi.dwProcessId, agent, ResolveClickedSeatModel(root, agent, childEnv));
            return pi.dwProcessId;
        }

        // FR #8321: the model this click launches with, same precedence as the worker:
        // child override, env pin, tray workerStartModels, then OpenCode free default.
        public static string ResolveClickedSeatModel(string root, string agent, IDictionary childEnv)
        {
            try
            {
                if (!IsExplicitAgent(agent)) return "";
                string kind = agent.Trim().ToLowerInvariant();
                string key = kind == "grok" ? "BOB_GROK_MODEL"
                    : kind == "cursor" ? "BOB_CURSOR_MODEL"
                    : kind == "opencode" ? "BOB_OPENCODE_MODEL" : "";
                if (key.Length == 0) return "";
                if (childEnv != null)
                {
                    foreach (DictionaryEntry e in childEnv)
                    {
                        string k = Convert.ToString(e.Key);
                        if (!string.Equals(k, key, StringComparison.OrdinalIgnoreCase) &&
                            !string.Equals(k, "BOB_WORKER_MODEL", StringComparison.OrdinalIgnoreCase)) continue;
                        string v = Convert.ToString(e.Value);
                        if (IsConcreteModel(v)) return v.Trim();
                    }
                }
                string ev = Environment.GetEnvironmentVariable(key);
                if (!IsConcreteModel(ev)) ev = Environment.GetEnvironmentVariable("BOB_WORKER_MODEL");
                if (IsConcreteModel(ev)) return ev.Trim();
                string tray = ReadWorkerStartModel(root, kind);
                if (IsConcreteModel(tray)) return tray.Trim();
                if (kind == "opencode") return ResolveOpencodeSlotModel(root, "free");
                return "";
            }
            catch { return ""; }
        }

        static bool IsConcreteModel(string model)
        {
            string v = (model ?? "").Trim();
            return v.Length > 0 && v.IndexOf('$') < 0 && v.IndexOfAny(new char[] { '\t', '\r', '\n' }) < 0;
        }

        static string ReadWorkerStartModel(string root, string kind)
        {
            string got = "";
            foreach (string path in OpencodeModelsConfigPaths(root))
            {
                try
                {
                    if (!File.Exists(path)) continue;
                    Dictionary<string, object> doc = Common.Dict(Common.ParseJson(File.ReadAllText(path, Encoding.UTF8)));
                    if (doc == null) continue;
                    Dictionary<string, object> models = Common.Dict(doc.ContainsKey("workerStartModels") ? doc["workerStartModels"] : null);
                    if (models == null) continue;
                    string v = Common.Str(models, kind);
                    if (v.Length > 0) got = v;
                }
                catch { }
            }
            return got;
        }

        // FR #7692 / FR #8321: a named tray click is the seat identity; remember its model too.
        public static void RememberClickedSeat(string root, string machine, int pid, string agent, string model)
        {
            try
            {
                if (pid <= 0 || string.IsNullOrEmpty(root) || string.IsNullOrEmpty(machine)) return;
                if (!IsExplicitAgent(agent)) return;
                string kind = agent.Trim().ToLowerInvariant();
                string mid = machine.Trim().ToLowerInvariant();
                string nick = mid + "-" + pid.ToString();
                string path = Path.Combine(root, "run", "clicked-seats.txt");
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                string m = (model ?? "").Trim().Replace("\t", "").Replace("\r", "").Replace("\n", "");
                List<string> keep = new List<string>();
                if (File.Exists(path))
                {
                    foreach (string line in File.ReadAllLines(path))
                    {
                        string[] parts = (line ?? "").Split('\t');
                        if (parts.Length < 2) continue;
                        if (string.Equals(parts[0].Trim(), nick, StringComparison.OrdinalIgnoreCase)) continue;
                        keep.Add(line);
                    }
                }
                keep.Add(nick + "\t" + kind + "\t" + mid + "\t" + m);
                File.WriteAllLines(path, keep.ToArray(), new UTF8Encoding(false));
            }
            catch { }
        }

        // FR #6429: Unicode environment block for CreateProcessW (inherit + overrides; child-only).
        static IntPtr BuildChildEnvironmentBlock(IDictionary overrides)
        {
            SortedDictionary<string, string> env = new SortedDictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (DictionaryEntry e in Environment.GetEnvironmentVariables())
                env[Convert.ToString(e.Key)] = Convert.ToString(e.Value);
            if (overrides != null)
            {
                foreach (DictionaryEntry e in overrides)
                {
                    string k = Convert.ToString(e.Key);
                    if (string.IsNullOrEmpty(k)) continue;
                    if (e.Value == null) env.Remove(k);
                    else env[k] = Convert.ToString(e.Value);
                }
            }
            StringBuilder sb = new StringBuilder();
            foreach (KeyValuePair<string, string> kv in env)
                sb.Append(kv.Key).Append('=').Append(kv.Value ?? "").Append('\0');
            sb.Append('\0');
            return Marshal.StringToHGlobalUni(sb.ToString());
        }

        public static string ResolveOpencodeSlotModel(string root, string slot)
        {
            string freeDef = DefaultOpencodeFreeModel;
            string paidDef = DefaultOpencodePaidModel;
            string free = freeDef;
            string paid = paidDef;
            TryReadOpencodeModels(root, ref free, ref paid);
            if (string.Equals(slot, "paid", StringComparison.OrdinalIgnoreCase))
                return string.IsNullOrWhiteSpace(paid) ? paidDef : paid.Trim();
            return string.IsNullOrWhiteSpace(free) ? freeDef : free.Trim();
        }

        static void TryReadOpencodeModels(string root, ref string free, ref string paid)
        {
            foreach (string path in OpencodeModelsConfigPaths(root))
            {
                try
                {
                    if (!File.Exists(path)) continue;
                    Dictionary<string, object> doc = Common.Dict(Common.ParseJson(File.ReadAllText(path, Encoding.UTF8)));
                    if (doc == null) continue;
                    Dictionary<string, object> models = Common.Dict(doc.ContainsKey("models") ? doc["models"] : null);
                    if (models == null) continue;
                    string f = Common.Str(models, "opencodeFree");
                    string p = Common.Str(models, "opencodePaid");
                    if (f.Length > 0) free = f;
                    if (p.Length > 0) paid = p;
                }
                catch { }
            }
        }

        static IEnumerable<string> OpencodeModelsConfigPaths(string root)
        {
            // FR #6429 / MRB #6432: ship defaults first, then LOCALAPPDATA tray-models.json last
            // so configured overrides win (TryReadOpencodeModels applies later paths over earlier).
            if (!string.IsNullOrEmpty(root))
            {
                yield return Path.Combine(root, "tray", "config", "default.json");
                yield return Path.Combine(root, "bob", "tray", "config", "default.json");
                yield return Path.Combine(root, "config", "default.json");
            }
            string local = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "Bobiverse", "tray-models.json");
            yield return local;
        }

        // FR #7187: persist workerStartEffort next to workerStartModels in tray-models.json.
        public static string TrayModelsJsonPath()
        {
            return Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "Bobiverse", "tray-models.json");
        }

        public static void RememberOpencodeSlotLaunch(string slot, int pid, string model)
        {
            try
            {
                string dir = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "Bobiverse");
                Directory.CreateDirectory(dir);
                string path = Path.Combine(dir, "opencode-slot-launches.json");
                Dictionary<string, object> doc = new Dictionary<string, object>(StringComparer.OrdinalIgnoreCase);
                if (File.Exists(path))
                {
                    try { doc = Common.Dict(Common.ParseJson(File.ReadAllText(path, Encoding.UTF8))) ?? doc; }
                    catch { }
                }
                string key = string.Equals(slot, "paid", StringComparison.OrdinalIgnoreCase) ? "paid" : "free";
                doc[key] = new Dictionary<string, object> {
                    { "pid", pid },
                    { "model", model ?? "" },
                    { "ts", DateTime.UtcNow.ToString("o") }
                };
                File.WriteAllText(path, SimpleJsonObject(doc), new UTF8Encoding(false));
            }
            catch { }
        }

        public static bool OpencodeSlotRunning(string slot, out string model)
        {
            model = "";
            try
            {
                string path = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "Bobiverse", "opencode-slot-launches.json");
                if (!File.Exists(path)) return false;
                Dictionary<string, object> doc = Common.Dict(Common.ParseJson(File.ReadAllText(path, Encoding.UTF8)));
                if (doc == null) return false;
                string key = string.Equals(slot, "paid", StringComparison.OrdinalIgnoreCase) ? "paid" : "free";
                Dictionary<string, object> row = Common.Dict(doc.ContainsKey(key) ? doc[key] : null);
                if (row == null) return false;
                int pid = 0;
                try { pid = Convert.ToInt32(row.ContainsKey("pid") ? row["pid"] : 0); } catch { return false; }
                if (pid <= 0) return false;
                model = Common.Str(row, "model");
                try { Process.GetProcessById(pid); return true; }
                catch { return false; }
            }
            catch { return false; }
        }

        static string SimpleJsonObject(Dictionary<string, object> doc)
        {
            // Tiny writer for slot state only (no secrets). Prefer ASCII keys.
            StringBuilder sb = new StringBuilder();
            sb.Append('{');
            bool first = true;
            foreach (KeyValuePair<string, object> kv in doc)
            {
                if (!first) sb.Append(',');
                first = false;
                sb.Append('"').Append(kv.Key.Replace("\\", "\\\\").Replace("\"", "\\\"")).Append("\":");
                Dictionary<string, object> nested = kv.Value as Dictionary<string, object>;
                if (nested != null)
                {
                    sb.Append('{');
                    bool nf = true;
                    foreach (KeyValuePair<string, object> n in nested)
                    {
                        if (!nf) sb.Append(',');
                        nf = false;
                        sb.Append('"').Append(n.Key.Replace("\\", "\\\\").Replace("\"", "\\\"")).Append("\":");
                        if (n.Value is int || n.Value is long) sb.Append(Convert.ToString(n.Value, System.Globalization.CultureInfo.InvariantCulture));
                        else sb.Append('"').Append(Convert.ToString(n.Value).Replace("\\", "\\\\").Replace("\"", "\\\"")).Append('"');
                    }
                    sb.Append('}');
                }
                else sb.Append('"').Append(Convert.ToString(kv.Value).Replace("\\", "\\\\").Replace("\"", "\\\"")).Append('"');
            }
            sb.Append('}');
            return sb.ToString();
        }

        // FR #7189: ClassifyAgentProbe. Timeout/error never means "old exe".
        public const string RebuildListReason = "this bob-worker.exe has no --list-agents; rebuild to choose an agent";
        public const string WorkerMissingReason = "bob-worker.exe not found";

        public static string ClassifyAgentProbe(int exitCode, string stdout, string stderr, bool timedOut, bool startFailed, bool workerMissing)
        {
            if (workerMissing) return "WorkerMissing";
            string err = (stderr ?? "").ToLowerInvariant();
            if (exitCode == 2 && err.IndexOf("unrecognized arguments", StringComparison.Ordinal) >= 0 && err.IndexOf("--list-agents", StringComparison.Ordinal) >= 0)
                return "Unsupported";
            if (timedOut) return "Timeout";
            if (startFailed) return "StartFailed";
            if (exitCode != 0) return "Failed";
            string payload = AgentListPayload(stdout);
            if (payload.Length == 0) return "Malformed";
            try
            {
                Dictionary<string, object> doc = Common.Dict(Common.ParseJson(payload));
                if (doc == null || !doc.ContainsKey("agents")) return "Malformed";
                IList raw = Common.List(doc["agents"]);
                if (raw == null) return "Malformed";
                bool hasAuto = false, hasGrok = false, hasCursor = false, hasOc = false;
                foreach (object o in raw)
                {
                    Dictionary<string, object> row = Common.Dict(o);
                    if (row == null) continue;
                    string id = Common.Str(row, "id");
                    if (id == "auto") hasAuto = true;
                    else if (id == "grok") hasGrok = true;
                    else if (id == "cursor") hasCursor = true;
                    else if (id == "opencode") hasOc = true;
                }
                if (!(hasAuto && hasGrok && hasCursor && hasOc)) return "Malformed";
            }
            catch { return "Malformed"; }
            return "Ok";
        }

        static string AgentListPayload(string json)
        {
            string payload = "";
            foreach (string line in (json ?? "").Replace("\r", "").Split('\n'))
            {
                string t = line.Trim();
                if (t.StartsWith("{") && t.IndexOf("\"agents\"") >= 0) payload = t;
            }
            return payload;
        }

        // Menu probe. The UI thread never waits. A slow fuel read is not exhaustion:
        // lookup-timeout keeps the installed rows clickable and the launch path checks for real.
        public static string TryListAgents(string root, int timeoutMs, out string error)
        {
            return TryListAgents(root, timeoutMs, false, out error);
        }

        public static string TryListAgents(string root, int timeoutMs, bool refresh, out string error)
        {
            error = "";
            string exe = Path.Combine(root ?? "", "worker\\bob-worker.exe");
            if (!File.Exists(exe)) { error = WorkerMissingReason; return ""; }
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.Arguments = "--list-agents --install-root " + Quote(root) + (refresh ? " --refresh-fuel" : "");
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                psi.CreateNoWindow = true;
                using (Process p = Process.Start(psi))
                {
                    if (p == null) { error = "list-agents did not start"; return ""; }
                    string stdout = "";
                    string stderr = "";
                    System.Threading.Thread tOut = new System.Threading.Thread(delegate() { try { stdout = p.StandardOutput.ReadToEnd(); } catch { } });
                    System.Threading.Thread tErr = new System.Threading.Thread(delegate() { try { stderr = p.StandardError.ReadToEnd(); } catch { } });
                    tOut.IsBackground = true; tErr.IsBackground = true;
                    tOut.Start(); tErr.Start();
                    if (!p.WaitForExit(timeoutMs))
                    {
                        try { p.Kill(); } catch { }
                        try { p.WaitForExit(2000); } catch { }
                        error = "lookup-timeout";
                        return "";
                    }
                    try { tOut.Join(2000); } catch { }
                    try { tErr.Join(2000); } catch { }
                    string kind = ClassifyAgentProbe(p.ExitCode, stdout, stderr, false, false, false);
                    if (kind == "Unsupported")
                    {
                        error = RebuildListReason;
                        return "";
                    }
                    if (kind != "Ok")
                    {
                        error = kind == "Failed" ? "list-agents failed" : "lookup-timeout";
                        if (kind == "Malformed") error = "list-agents failed";
                        return "";
                    }
                    return AgentListPayload(stdout);
                }
            }
            catch
            {
                error = "list-agents failed";
                return "";
            }
        }
    }

    // Systray is the bob.ntsa.uk favicon, staged as assets\bob-systray.ico.
    // Agents > Jeeves uses the icon embedded in vendor\jeeves\JeevesAgent.exe.
    internal static class TrayVendorIcon
    {
        public static Icon Load(string root)
        {
            if (string.IsNullOrEmpty(root)) return RobotIcon.Make(Color.Transparent);
            string icoPath = Path.Combine(root, "assets", "bob-systray.ico");
            if (File.Exists(icoPath))
            {
                try { return new Icon(icoPath, 16, 16); }
                catch { }
            }
            return RobotIcon.Make(Color.Transparent);
        }

        public static void WritePixelBytes(string root, string outPath, int size)
        {
            if (size < 1) size = 16;
            using (Icon icon = Load(root))
            using (Bitmap bmp = new Bitmap(size, size, PixelFormat.Format32bppArgb))
            {
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.Clear(Color.Transparent);
                    g.DrawIcon(icon, new Rectangle(0, 0, size, size));
                }
                Rectangle rect = new Rectangle(0, 0, size, size);
                BitmapData data = bmp.LockBits(rect, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
                try
                {
                    int len = Math.Abs(data.Stride) * size;
                    byte[] bytes = new byte[len];
                    Marshal.Copy(data.Scan0, bytes, 0, len);
                    File.WriteAllBytes(outPath, bytes);
                }
                finally { bmp.UnlockBits(data); }
            }
        }
    }

    internal static class RobotIcon
    {
        [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);

        // Font Awesome Free solid robot (CC BY 4.0) drawn at tray size, same drawing as the PowerShell tray's New-FaRobotIcon.
        public static Icon Make(Color badge)
        {
            using (Bitmap bmp = new Bitmap(16, 16))
            using (Graphics g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias; g.PixelOffsetMode = PixelOffsetMode.HighQuality; g.Clear(Color.Transparent);
                using (SolidBrush fg = new SolidBrush(Color.FromArgb(232, 236, 241))) using (SolidBrush eye = new SolidBrush(Color.FromArgb(28, 33, 40)))
                using (Pen ant = new Pen(Color.FromArgb(232, 236, 241), 1.2f))
                {
                    g.DrawLine(ant, 8.0f, 1.2f, 8.0f, 4.0f);
                    g.FillEllipse(fg, 7.0f, 0.4f, 2.0f, 2.0f);
                    using (GraphicsPath body = new GraphicsPath())
                    {
                        float x = 3.2f, y = 4.2f, w = 9.6f, h = 10.4f, d = 3.2f;
                        body.AddArc(x, y, d, d, 180, 90); body.AddArc(x + w - d, y, d, d, 270, 90); body.AddArc(x + w - d, y + h - d, d, d, 0, 90); body.AddArc(x, y + h - d, d, d, 90, 90);
                        body.CloseFigure(); g.FillPath(fg, body);
                    }
                    g.FillRectangle(fg, 1.6f, 7.2f, 1.8f, 4.4f); g.FillRectangle(fg, 12.6f, 7.2f, 1.8f, 4.4f);
                    g.FillEllipse(eye, 5.1f, 7.0f, 2.2f, 2.2f); g.FillEllipse(eye, 8.7f, 7.0f, 2.2f, 2.2f);
                    if (badge.A > 0) using (SolidBrush br = new SolidBrush(badge)) g.FillEllipse(br, 10.2f, 10.2f, 5.2f, 5.2f);
                }
                IntPtr h2 = bmp.GetHicon();
                Icon clone = (Icon)Icon.FromHandle(h2).Clone();
                DestroyIcon(h2);
                return clone;
            }
        }
    }

    // What the tray shows, decided from the engine's snapshot (pure: also used by --dump-state for tests).
    internal class TrayState
    {
        public string Short = "", Alert = "none";
        public bool Attention, Pulse;
        public long AttentionSeq;

        public static TrayState Parse(string json)
        {
            TrayState s = new TrayState();
            Dictionary<string, object> d = Common.Dict(Common.ParseJson(json));
            if (d == null) return s;
            s.Short = Common.Str(d, "short"); s.Alert = Common.Str(d, "alert"); if (s.Alert.Length == 0) s.Alert = "none";
            s.Attention = Common.Bool(d, "attention"); s.Pulse = Common.Bool(d, "pulse"); s.AttentionSeq = Common.Int(d, "attention_seq", 0);
            return s;
        }

        // Tooltip text: NotifyIcon.Text holds at most 63 chars.
        public string Tip(bool acked)
        {
            string t = Short.Length > 0 ? Short : "Bob";
            if (Attention && !acked) t = "! " + t;
            return t.Length > 63 ? t.Substring(0, 63) : t;
        }
    }

    internal class TrayContext : ApplicationContext
    {
        readonly string root, machine, runDir, snapFile, cmdFile;
        readonly bool noEngine;
        readonly NotifyIcon notify = new NotifyIcon();
        readonly ContextMenuStrip menu = new ContextMenuStrip();
        readonly Icon idle, alertA, alertB, context;
        readonly System.Windows.Forms.Timer flash = new System.Windows.Forms.Timer(), poll = new System.Windows.Forms.Timer(), watchdog = new System.Windows.Forms.Timer();
        System.Threading.Timer aliveTimer;
        System.Threading.Timer digestPoolsTimer; // FR #7510: digest pool refresh independent of engine
        int digestPoolsBusy; // FR #9011: one WaitForExit at a time on the pool timer
        int watchdogBusy; // FR #9011: WMI/heal off the WinForms pump
        int digestPoolsPid; // FR #8971: one pools child; a slow GET must not stack processes
        readonly string aliveDir, aliveFile;
        TrayState state = new TrayState();
        DateTime lastWrite = DateTime.MinValue; long lastLen = -1;
        bool flashOn, acked, exiting;
        string exitReason = "";
        long ackedSeq = -1;
        Process engine;
        int engineStarts; DateTime engineWindow = DateTime.Now;
        DateTime engineStartedUtc = DateTime.MinValue;  // FR #4136: grace before engine.alive required
        bool engineFailureArmed;  // FR #7505: one open exception report per machine until recovery
        string lastEngineExitCode = "";
        DateTime lastDigestFetchFailReportUtc = DateTime.MinValue; // FR #7580: one CrashHook per failure window
        DateTime lastRecycleForceReloadUtc = DateTime.MinValue; // FR #9618: pending recycleseat + stale engine
        int lastSeatCount = -1;   // FR #3180: observe drops; never auto-launch
        StatusForm statusForm; AboutForm aboutForm; WeightsForm weightsForm;
        public readonly List<string> MenuItems = new List<string>();
        public string ExitReason { get { return exitReason ?? ""; } }

        public TrayContext(string root, string machine, bool noEngine, string[] args)
        {
            this.root = root; this.machine = machine; this.noEngine = noEngine;
            Icon trayIcon = TrayVendorIcon.Load(root);
            idle = trayIcon;
            alertA = trayIcon;
            alertB = trayIcon;
            context = trayIcon;
            runDir = Path.Combine(root, "run"); Directory.CreateDirectory(runDir);
            snapFile = Path.Combine(runDir, "tray-status.json"); cmdFile = Path.Combine(runDir, "tray-cmd.txt");
            // FR #2697: host-owned heartbeat path (ear reads tray.alive; must not depend on the PS UI thread).
            aliveDir = Path.Combine(runDir, "startworker"); aliveFile = Path.Combine(aliveDir, "tray.alive");
            Directory.CreateDirectory(aliveDir);

            ToolStripMenuItem miStatus = Item("Status", delegate { ShowStatus(); });
            miStatus.Font = new Font(miStatus.Font, FontStyle.Bold);   // bold = the default action
            // FR #8713 / BOB-06 + FR #11364: Status → Agents{Plan,Priority,Jeeves} → Weights → About → Exit (shop seats from ear).
            ToolStripMenuItem miAgents = new ToolStripMenuItem("Agents");
            MenuItems.Add("Agents");
            ToolStripMenuItem miPlan = new ToolStripMenuItem("Plan");
            // FR #8689 / BOB-48 + FR #9267: Plan GANTT from install assets\ (repo bob\tray\assets\ fallback).
            TryApplyTrayMenuIcon(miPlan, root, "plan-gantt.ico", "plan");
            // FR #9271 / BOB-TRAY-UI-10: flat Agents > Plan click starts Plan seat (no submenu).
            miPlan.Click += delegate {
                // FR #8692 / BOB-46: this box with no tokens shows a dialog and quits. It does not start Plan.
                string fuel = PlanFuelPath();
                if (PlanFuelEmpty(fuel))
                {
                    TrayLifecycle.Write("plan", "action", "no tokens", "quit", "1", "path", fuel);
                    MessageBox.Show("Plan: this box has no tokens. The Plan seat will quit instead of starting without fuel.", "Plan - no tokens", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                StartPlanExe();
            };
            miAgents.DropDownItems.Add(miPlan);
            MenuItems.Add("Plan");
            ToolStripMenuItem miPriority = new ToolStripMenuItem("Priority");
            // FR #9269 / BOB-TRAY-UI-08 + BOB-54 + FR #9267: vendor\priority, then assets\priority.ico.
            string priorityIco = Path.Combine(root, "vendor", "priority", "priority.ico");
            if (!File.Exists(priorityIco))
                priorityIco = ResolveTrayMenuIconPath(root, "priority.ico");
            if (File.Exists(priorityIco))
            {
                try
                {
                    using (Icon ico = new Icon(priorityIco)) { miPriority.Image = ico.ToBitmap(); }
                    TrayLifecycle.Write("priority", "action", "priority-icon", "path", priorityIco);
                }
                catch (Exception ex)
                {
                    TrayLifecycle.Write("priority", "action", "priority-icon failed", "error", ex.Message);
                }
            }
            else
            {
                TrayLifecycle.Write("priority", "action", "menu-icon MISSING", "path", priorityIco, "file", "priority.ico");
            }
            // FR #9269 / BOB-TRAY-UI-08: flat Priority click starts PriorityAgent (no Start/Configure MCP submenu).
            MenuItems.Add("Priority");
            miPriority.Click += delegate {
                // FR #8698 / BOB-52: this box with no tokens shows a dialog and quits. It does not start Priority.
                string fuel = PriorityFuelPath();
                if (PriorityFuelEmpty(fuel))
                {
                    TrayLifecycle.Write("priority", "action", "no tokens", "quit", "1", "path", fuel);
                    MessageBox.Show("Priority: this box has no tokens. PriorityAgent will quit instead of starting without fuel.", "Priority - no tokens", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                StartPriorityExe();
            };
            miAgents.DropDownItems.Add(miPriority);
            ToolStripMenuItem miJeeves = new ToolStripMenuItem("Jeeves");
            // JeevesAgent.exe has no associated icon. Use the butler mark.
            TryApplyTrayMenuIcon(miJeeves, root, "jeeves-butler.ico", "jeeves");
            miJeeves.Click += delegate {
                // FR #8686 / BOB-36: require J: before Jeeves starts. Missing map shows a dialog and quits the start.
                if (!JeevesJDrivePresent(@"J:\"))
                {
                    TrayLifecycle.Write("jeeves", "action", "J: map missing", "quit", "1");
                    MessageBox.Show("J: is not mapped. Jeeves will not start.", "Bob - Jeeves", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                if (JeevesNoTokenGate.ShouldQuit(root, Environment.GetEnvironmentVariable("BOB_JEEVES_FUEL_FILE")))
                {
                    try
                    {
                        MessageBox.Show(JeevesNoTokenGate.Body, JeevesNoTokenGate.Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    }
                    catch { }
                    TrayLifecycle.Write("jeeves", "action", "dialog-quit", "reason", "no-tokens");
                    return;
                }
                string jModel = WeightsLaunchField("Jeeves", "model");
                string jContext = WeightsLaunchField("Jeeves", "context");
                string jEffort = WeightsLaunchField("Jeeves", "effort");
                TrayLifecycle.Write(
                    "jeeves-models", "webhook", "model", jModel, "context", jContext, "effort", jEffort, "source", "models-webhook");
                if (jModel.Length == 0)
                {
                    try
                    {
                        MessageBox.Show(
                            "Weights has no Jeeves model (GET /bob/v1/models). Save Weights, then try again.",
                            "Bob - Jeeves",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Warning);
                    }
                    catch { }
                    TrayLifecycle.Write("jeeves", "action", "refuse", "reason", "weights-model-missing");
                    return;
                }
                if (jContext.Length > 0)
                    TrayLifecycle.Write("jeeves-models", "context-not-passed", "unsupported-by-cli", "context", jContext);

                // FR #8683 / BOB-39: lazy skill DAG on J: skills (resolve/get_skill; not eager full load).
                TrayLifecycle.Write("jeeves-dag", "lazy", JeevesLazyDag.DryRunLine());
                // FR #8682 / BOB-38: skill-dag MCP root is J:\.grok\skills (config/log shows J: path).
                TrayLifecycle.Write("jeeves-mcp", "path", JeevesJMcp.DryRunLine());
                // FR #8679 / BOB-37: cwd is J: (mapped to Ergo ai\jeeves). Dry-run prints cwd J:.
                TrayLifecycle.Write("jeeves", "cwd", "cwd J:");
                StartJeevesExe();
            };
            miAgents.DropDownItems.Add(miJeeves);
            MenuItems.Add("Jeeves");
            menu.Items.Add(miAgents);
            // Seats start from the bob ear service. No Workers submenu.
            Item("Weights", delegate { ShowWeights(); });
            Item("About", delegate { Acknowledge(); ShowAbout(); });
            // FR #9261 / BOB-TRAY-UI-01: no top-level Seats: or Open log (About Show logs opens the tray log).
            // FR #9264 / BOB-TRAY-UI-04: OpenCode keys live on About (no top-level menu item).
            menu.Items.Add(new ToolStripSeparator()); MenuItems.Add("-");
            // FR #8706 / BOB-07 (operator 2026-11-24): Exit > Restart / Reload Engine / --- / Exit.
            // Restart = host relaunch (Restart); Reload Engine = engine-only (ReloadEngine); leaf Exit = ExitTray.
            // Parent Exit has no Click handler (opens submenu only).
            ToolStripMenuItem miExitMenu = new ToolStripMenuItem("Exit");
            MenuItems.Add("Exit");
            ToolStripMenuItem miRestart = new ToolStripMenuItem("Restart");
            miRestart.Click += delegate { Restart(); };
            miExitMenu.DropDownItems.Add(miRestart);
            MenuItems.Add("Restart");
            ToolStripMenuItem miReloadEngine = new ToolStripMenuItem("Reload Engine");
            miReloadEngine.Click += delegate { ReloadEngine(); };
            miExitMenu.DropDownItems.Add(miReloadEngine);
            MenuItems.Add("Reload Engine");
            miExitMenu.DropDownItems.Add(new ToolStripSeparator());
            MenuItems.Add("-");
            ToolStripMenuItem miExitLeaf = new ToolStripMenuItem("Exit");
            miExitLeaf.Click += delegate { ExitTray(); };
            miExitMenu.DropDownItems.Add(miExitLeaf);
            MenuItems.Add("Exit");
            menu.Items.Add(miExitMenu);
            notify.ContextMenuStrip = menu;
            notify.Icon = idle; notify.Text = "Bob";
            notify.MouseClick += delegate (object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) { Acknowledge(); ShowStatus(); } };
            notify.MouseDoubleClick += delegate (object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) ShowStatus(); };

            flash.Interval = 450; flash.Tick += delegate { Flash(); };
            poll.Interval = 2000; poll.Tick += delegate { Reload(); };
            // FR #9011: Forms.Timer only queues; WMI/heal runs on ThreadPool so NotifyIcon stays clickable.
            watchdog.Interval = 15000; watchdog.Tick += delegate { QueueWatchdog(); };

            IntPtr pre = menu.Handle;                    // build the native menu now: the first right-click is as fast as the tenth
            Reload();
            notify.Icon = idle;
            notify.Visible = true;
            TrayLifecycle.Write("systray-icon", "path", Path.Combine(root, "assets", "bob-systray.ico"), "source", "https://bob.ntsa.uk/favicon.ico", "ok", idle != null ? "1" : "0");
            if (!noEngine) StartEngine();
            WriteTrayAlive();
            aliveTimer = new System.Threading.Timer(delegate { WriteTrayAlive(); }, null, 2000, 2000);
            // FR #7510: poll digest every 60s into run\tray-digest-pools.json whether the engine is alive or not.
            // FR #9011: never WaitForExit on the WinForms ctor/UI thread (dead NotifyIcon clicks).
            digestPoolsTimer = new System.Threading.Timer(delegate { RefreshDigestPools(); }, null, 0, 60000);
            flash.Start(); poll.Start(); watchdog.Start();

            string timing = Common.Arg(args, "--timing-out");
            if (timing.Length > 0)
            {
                // cold start + menu-open measurement: ms to icon-visible, then ms to the menu's Opened event (shown off-screen), then exit
                int tVisible = (int)(DateTime.Now - Common.StartedAt).TotalMilliseconds;
                DateTime m0 = DateTime.Now;
                bool wrote = false;
                menu.Opened += delegate
                {
                    if (wrote) return; wrote = true;
                    int tMenu = (int)(DateTime.Now - m0).TotalMilliseconds;
                    try { File.WriteAllText(timing, tVisible + "," + tMenu); } catch { }
                    ExitThread();
                };
                // opened from the message loop (a Show inside the constructor would run before Application.Run)
                Timer t1 = new Timer(); t1.Interval = 10;
                t1.Tick += delegate { t1.Stop(); m0 = DateTime.Now; menu.Show(new Point(-3000, -3000)); };
                t1.Start();
                Timer t2 = new Timer(); t2.Interval = 15000;
                t2.Tick += delegate { t2.Stop(); if (!wrote) { wrote = true; try { File.WriteAllText(timing, tVisible + ",-1"); } catch { } ExitThread(); } };
                t2.Start();
            }
        }

        ToolStripMenuItem Item(string text, EventHandler h)
        {
            ToolStripMenuItem mi = new ToolStripMenuItem(text); mi.Click += h; menu.Items.Add(mi); MenuItems.Add(text); return mi;
        }

        // FR #8706 / BOB-07: --dump-menu walks the real ContextMenuStrip tree (paths like Exit > Restart).
        // Do not open DropDowns (that starts background refreshes). Separators emit as "-".
        public List<string> DumpMenuTree()
        {
            List<string> lines = new List<string>();
            WalkMenuItems(menu.Items, "", lines);
            return lines;
        }

        static void WalkMenuItems(ToolStripItemCollection items, string prefix, List<string> lines)
        {
            if (items == null) return;
            foreach (ToolStripItem it in items)
            {
                string label = (it is ToolStripSeparator) ? "-" : (it.Text ?? "");
                string path = prefix.Length == 0 ? label : (prefix + " > " + label);
                lines.Add(path);
                ToolStripMenuItem mi = it as ToolStripMenuItem;
                if (mi != null && mi.HasDropDownItems)
                    WalkMenuItems(mi.DropDownItems, path, lines);
            }
        }

        // ---- engine (hidden PowerShell: all slow data work) ----
        // FR #7505: log every relaunch attempt + result; report fail via tray_engine_report.
        // FR #7508: log every launch attempt / miss / fail; never silent-return.
        void StartEngine()
        {
            try
            {
                // FR #5177: commands belong to the previous engine, not its replacement.
                try { File.Delete(cmdFile); } catch { }
                string wrap = Path.Combine(root, "tools\\_Watch-BobTray-" + machine + ".ps1");
                string script = File.Exists(wrap) ? wrap : Path.Combine(root, "tools\\Watch-BobTray.ps1");
                if (!File.Exists(script))
                {
                    TrayLifecycle.Write("engine-launch-miss", "script", script ?? "", "via", "bob-tray");
                    engine = null; engineStartedUtc = DateTime.MinValue; lastEngineExitCode = "miss";
                    TrayEngineFailure.Report(root, "relaunch-fail", machine, snapFile, lastEngineExitCode, "missing engine script");
                    engineFailureArmed = true;
                    return;
                }
                string ps = Path.Combine(Environment.GetEnvironmentVariable("SystemRoot") ?? "C:\\Windows", "System32\\WindowsPowerShell\\v1.0\\powershell.exe");
                ProcessStartInfo psi = new ProcessStartInfo(ps, "-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File \"" + script + "\"");
                psi.UseShellExecute = false; psi.CreateNoWindow = true; psi.WorkingDirectory = root;
                psi.EnvironmentVariables["BOB_TRAY_ENGINE"] = "1";
                psi.EnvironmentVariables["BOB_TRAY_EXE_PID"] = Process.GetCurrentProcess().Id.ToString();
                if (machine.Length > 0) psi.EnvironmentVariables["BOB_MACHINE_ID"] = machine;
                TrayLifecycle.Write("engine-launch", "script", script, "ps", ps, "via", "bob-tray");
                engine = Process.Start(psi);
                if (engine == null)
                {
                    TrayLifecycle.Write("engine-launch-fail", "why", "Process.Start returned null", "script", script);
                    engineStartedUtc = DateTime.MinValue; lastEngineExitCode = "null";
                    TrayEngineFailure.Report(root, "relaunch-fail", machine, snapFile, lastEngineExitCode, "Process.Start returned null");
                    engineFailureArmed = true;
                    return;
                }
                engineStartedUtc = DateTime.UtcNow;
                lastEngineExitCode = "";
                // FR #7508: drop any tip painted from a pre-start tray-status.json (frozen pools).
                if (lastWrite < engineStartedUtc)
                {
                    lastWrite = DateTime.MinValue; lastLen = -1;
                    state = new TrayState();
                }
                TrayLifecycle.Write("engine-launch-ok", "pid", engine.Id.ToString(), "script", script);
            }
            catch (Exception ex)
            {
                engine = null; engineStartedUtc = DateTime.MinValue; lastEngineExitCode = "error";
                TrayLifecycle.Write("engine-launch-error", "err", ex.GetType().Name + ": " + ex.Message);
                TrayEngineFailure.Report(root, "relaunch-fail", machine, snapFile, lastEngineExitCode, ex.GetType().Name + ": " + ex.Message);
                engineFailureArmed = true;
            }
        }

        // FR #3180: public for headless --watchdog-ticks harness (tests).
        void QueueWatchdog()
        {
            if (exiting) return;
            if (System.Threading.Interlocked.Exchange(ref watchdogBusy, 1) == 1) return;
            System.Threading.ThreadPool.QueueUserWorkItem(delegate
            {
                try { Watchdog(); }
                finally { System.Threading.Interlocked.Exchange(ref watchdogBusy, 0); }
            });
        }

        public void Watchdog()
        {
            if (exiting) return;
            if (!noEngine)
            {
                // FR #9618: ThreadPool path - UI poll may be hung while tray.alive still ticks.
                try { ConsumeHostReloadTriggers(); } catch { }
                try { HealEngine(); } catch { }
                try { HealPendingRecycleSeatWhenEngineStale(); } catch { }
            }
            try { ObserveWorkerSeats(); } catch { }
            try { HealIrcBobIfIdle(); } catch { }
            try { DetectDuplicateBobEar(); } catch { }
            // FR #10487: reap silent wedged tool processes (Win32 only — never spawn PowerShell).
            try { SilentProcessReaper.Tick(); } catch { }
        }

        // FR #5195: if ircBob is Stopped and no update is in progress, start it (do not heal worker seats).
        void HealIrcBobIfIdle()
        {
            if (exiting) return;
            if (IrcBobUpdateInProgress()) return;
            try
            {
                using (ManagementObjectSearcher q = new ManagementObjectSearcher(
                    "SELECT State FROM Win32_Service WHERE Name='ircBob'"))
                {
                    foreach (ManagementObject mo in q.Get())
                    {
                        string st = (mo["State"] ?? "").ToString();
                        if (st == "Running" || st == "Start Pending") return;
                        if (st == "Stopped")
                        {
                            TrayLifecycle.Write("ircbob-heal", "why", "stopped-idle", "via", "bob-tray-watchdog");
                            Detached(Path.Combine(Environment.GetEnvironmentVariable("SystemRoot") ?? "C:\\Windows", "System32\\sc.exe"), "start ircBob");
                        }
                        return;
                    }
                }
            }
            catch { }
        }

        // FR #9743: detect duplicate bob-ear / irc_agent children (disconnected twin
        // can advance outbox.pos). Log once per quiet spell; ear.lock refuses a second start.
        int _dupEarLastLogTick;
        void DetectDuplicateBobEar()
        {
            if (exiting) return;
            try
            {
                int n = 0;
                using (ManagementObjectSearcher q = new ManagementObjectSearcher(
                    "SELECT ProcessId, Name, CommandLine FROM Win32_Process"))
                {
                    foreach (ManagementObject mo in q.Get())
                    {
                        string name = (mo["Name"] ?? "").ToString();
                        string cmd = (mo["CommandLine"] ?? "").ToString();
                        bool hit =
                            (name.IndexOf("bob-ear", StringComparison.OrdinalIgnoreCase) >= 0) ||
                            (cmd.IndexOf("bob-ear.exe", StringComparison.OrdinalIgnoreCase) >= 0) ||
                            (cmd.IndexOf("irc_agent.py", StringComparison.OrdinalIgnoreCase) >= 0 &&
                             cmd.IndexOf("bobiverse", StringComparison.OrdinalIgnoreCase) >= 0);
                        if (hit) n++;
                    }
                }
                if (n <= 1) return;
                int now = Environment.TickCount;
                // ~5 min quiet spell between lifecycle lines
                if (_dupEarLastLogTick != 0 && unchecked(now - _dupEarLastLogTick) < 300000) return;
                _dupEarLastLogTick = now;
                TrayLifecycle.Write(
                    "ircbob-duplicate-ear",
                    "count", n.ToString(),
                    "via", "bob-tray-watchdog-fr9743");
            }
            catch { }
        }

        bool IrcBobUpdateInProgress()
        {
            try
            {
                string pd = Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData);
                string path = Path.Combine(pd, "bobiverse", "update", "bob", "state.json");
                if (!File.Exists(path)) return false;
                string json = File.ReadAllText(path);
                Match m = Regex.Match(json, "\"atUtc\"\\s*:\\s*\"([^\"]+)\"");
                if (!m.Success) return false;
                DateTime at;
                if (!DateTime.TryParse(m.Groups[1].Value, System.Globalization.CultureInfo.InvariantCulture,
                    System.Globalization.DateTimeStyles.RoundtripKind, out at))
                    return false;
                double min = (DateTime.UtcNow - at.ToUniversalTime()).TotalMinutes;
                if (min < 0) return false;
                return min < 15;
            }
            catch { return false; }
        }

        void HealEngine()
        {
            // FR #4136: also restart when the process is alive but the engine.alive stamp is stale
            // (hung UI thread still owns the queue; tray.alive is written by this exe and stays fresh).
            // FR #4317 + FR #7508 + FR #7564: IsStale ignores pre-start leftover / missing stamps only
            // within ColdStartGraceSeconds (== MaxAgeSeconds, 120) measured from this engine launch;
            // after that leftover/missing stamps are stale so HealEngine can restart once. Judge age
            // from the new engine's own heartbeat only (never the prior leftover mtime as live age).
            // FR #7505: report engine exit / tray-status stale >= 120s / failed relaunch to bobiverse.
            bool exited = true;
            try { exited = engine == null || engine.HasExited; } catch { exited = true; }
            if (exited)
            {
                try
                {
                    if (engine != null && engine.HasExited) lastEngineExitCode = engine.ExitCode.ToString();
                }
                catch { lastEngineExitCode = "exited"; }
            }
            bool stale = false;
            double ageS = -1;
            if (!exited)
            {
                stale = EngineAliveStamp.IsStale(aliveDir, DateTime.UtcNow, EngineAliveStamp.MaxAgeSeconds, engineStartedUtc, out ageS);
            }
            // FR #9280: compare tray-status.json vs tray.alive; detect indefinite "starting".
            // Never starts/stops/retargets worker seats — only the PS status-writer engine.
            string writerReason = TrayStatusWriterWatch.EvaluateReason(
                snapFile, aliveFile, engineStartedUtc, DateTime.UtcNow, TrayEngineFailure.StatusStaleSeconds);
            bool statusStale = writerReason.Length > 0
                || TrayStatusAge.IsStale(snapFile, engineStartedUtc, TrayEngineFailure.StatusStaleSeconds);
            // FR #10823: status-vs-alive is report-only (harvest); never KillEngineTree for that alone.
            bool statusKillStale = statusStale && writerReason != "status-vs-alive";
            if (!exited && !stale && !statusStale)
            {
                if (engineFailureArmed)
                {
                    TrayEngineFailure.Report(root, "recovery", machine, snapFile, "", "");
                    engineFailureArmed = false;
                    TrayLifecycle.Write("engine-recovery", "via", "bob-tray-watchdog");
                }
                return;
            }
            // FR #10457: defer tray_engine_report until relaunch fails or storm stops healing.
            string failKind = "dead";
            string failDetail = "engine.alive stale";
            if (exited)
            {
                failKind = "dead";
                failDetail = "engine process exited";
            }
            else if (writerReason == "starting-stuck")
            {
                failKind = "starting-stuck";
                failDetail = "status card stuck on starting";
            }
            else if (writerReason == "status-vs-alive")
            {
                failKind = "status-vs-alive";
                failDetail = "tray-status.json stale while tray.alive fresh";
            }
            else if (statusStale)
            {
                failKind = "status-stale";
                failDetail = "tray-status.json stale >= 120s";
            }
            else
            {
                failKind = "dead";
                failDetail = "engine.alive stale";
            }
            if ((DateTime.Now - engineWindow).TotalMinutes > 5) { engineWindow = DateTime.Now; engineStarts = 0; }
            if (++engineStarts > 3)
            {
                // FR #7564 / #7505: stop relaunching; FR #11076 defers dead intake until after forced reload.
                if (stale || exited || statusStale)
                {
                    TrayLifecycle.Write("engine-restart-storm", "age", ageS.ToString("0.0"), "max", EngineAliveStamp.MaxAgeSeconds.ToString("0"), "pid", SafeEnginePid());
                    TrayLifecycle.Write("engine-relaunch", "result", "storm-limit", "via", "bob-tray-watchdog");
                    bool stormRecovered = false;
                    if (engineStarts == 4)
                    {
                        try
                        {
                            CrashHook.Report(
                                "bob-tray",
                                new InvalidOperationException(
                                    "engine-restart-storm age=" + ageS.ToString("0.0")
                                    + " max=" + EngineAliveStamp.MaxAgeSeconds.ToString("0")
                                    + " pid=" + SafeEnginePid()));
                        }
                        catch { }
                        // FR #9471: one forced ReloadEngine after storm trip so !startworker can
                        // recover (engine.alive ticks again). Write engine.storm for TipForm/Watch.
                        try
                        {
                            string stormPath = Path.Combine(aliveDir, "engine.storm");
                            File.WriteAllText(stormPath, DateTime.UtcNow.ToString("o") + " pid=" + SafeEnginePid());
                            TrayLifecycle.Write("engine-storm", "path", stormPath, "via", "bob-tray-watchdog");
                        }
                        catch { }
                        try
                        {
                            TrayLifecycle.Write("engine-relaunch", "result", "storm-forced-reload", "via", "FR#9471");
                            ReloadEngine();
                            try { stormRecovered = engine != null && !engine.HasExited; } catch { stormRecovered = false; }
                        }
                        catch { }
                    }
                    if (!stormRecovered)
                    {
                        TrayEngineFailure.Report(root, failKind, machine, snapFile, lastEngineExitCode, failDetail);
                        engineFailureArmed = true;
                    }
                }
                return;       // no restart storm
            }
            if (stale || statusKillStale)
            {
                if (stale)
                    TrayLifecycle.Write("engine-stale", "age", ageS.ToString("0.0"), "max", EngineAliveStamp.MaxAgeSeconds.ToString("0"), "pid", SafeEnginePid());
                KillEngineTree();
            }
            // FR #10762: status-vs-alive is report-only (no KillEngineTree / StartEngine churn).
            if (!exited && !stale && writerReason == "status-vs-alive")
            {
                TrayLifecycle.Write("engine-status-vs-alive", "result", "report-only", "via", "bob-tray-watchdog");
                TrayEngineFailure.Report(root, failKind, machine, snapFile, lastEngineExitCode, failDetail);
                engineFailureArmed = true;
                return;
            }
            TrayLifecycle.Write("engine-relaunch", "result", "attempt", "exited", exited ? "1" : "0", "statusStale", statusStale ? "1" : "0", "via", "bob-tray-watchdog");
            StartEngine();
            bool up = false;
            try { up = engine != null && !engine.HasExited; } catch { up = false; }
            TrayLifecycle.Write("engine-relaunch", "result", up ? "ok" : "fail", "pid", SafeEnginePid(), "via", "bob-tray-watchdog");
            if (!up)
            {
                TrayEngineFailure.Report(root, "relaunch-fail", machine, snapFile, lastEngineExitCode, "StartEngine left engine down");
                engineFailureArmed = true;
            }
            else if (exited)
            {
                // FR #10457: transient engine exit with successful same-tick relaunch (ForceNew class).
                // FR #11076: do not let rapid transient exits burn the in-memory storm latch.
                if (engineStarts > 0) engineStarts--;
            }
            else
            {
                // Still unhealthy after relaunch (stale/stuck) — report once.
                TrayEngineFailure.Report(root, failKind, machine, snapFile, lastEngineExitCode, failDetail);
                engineFailureArmed = true;
            }
        }

        string SafeEnginePid()
        {
            try { return engine != null ? engine.Id.ToString() : ""; } catch { return ""; }
        }

        // FR #5111 / FR #9522 / FR #9618: tray-cmd reload + engine.wake. Shared by UI poll and
        // ThreadPool Watchdog so a hung WinForms pump still consumes operator/ear reload.
        void ConsumeHostReloadTriggers()
        {
            if (exiting || noEngine) return;
            bool needReload = TrayHostCmd.TakeReload(cmdFile);
            if (TrayHostCmd.TakeWake(Path.Combine(aliveDir, "engine.wake"))) needReload = true;
            if (needReload) ReloadEngine();
        }

        // FR #9618: recycleseat req-*.json is drained only by the PS engine tick. When the engine
        // stamp is stale (or the process exited) and reqs are waiting, force ReloadEngine so the
        // next tick can consume them. Cooldown = MaxAgeSeconds to avoid a kill loop.
        bool PendingRecycleSeatReqs()
        {
            try
            {
                string dir = Path.Combine(runDir, "recycleseat");
                if (!Directory.Exists(dir)) return false;
                string[] files = Directory.GetFiles(dir, "req-*.json");
                return files != null && files.Length > 0;
            }
            catch { return false; }
        }

        void HealPendingRecycleSeatWhenEngineStale()
        {
            if (exiting || noEngine) return;
            if (!PendingRecycleSeatReqs()) return;
            bool exited = true;
            try { exited = engine == null || engine.HasExited; } catch { exited = true; }
            double ageS = -1;
            bool stale = false;
            if (!exited)
                stale = EngineAliveStamp.IsStale(aliveDir, DateTime.UtcNow, EngineAliveStamp.MaxAgeSeconds, engineStartedUtc, out ageS);
            if (!exited && !stale) return;
            if (lastRecycleForceReloadUtc != DateTime.MinValue
                && (DateTime.UtcNow - lastRecycleForceReloadUtc).TotalSeconds < EngineAliveStamp.MaxAgeSeconds)
                return;
            lastRecycleForceReloadUtc = DateTime.UtcNow;
            TrayLifecycle.Write(
                "engine-reload",
                "via", "fr9618-recycleseat-stale",
                "age", ageS.ToString("0.0"),
                "pid", SafeEnginePid());
            ReloadEngine();
        }

        // FR #5111: operator/ear writes reload to tray-cmd.txt; host (elevated) recycles engine only.
        public void ReloadEngine()
        {
            if (exiting || noEngine) return;
            TrayLifecycle.Write("engine-reload", "via", "bob-tray-reload", "pid", SafeEnginePid());
            // FR #9526: ear/operator reload must clear HealEngine storm latch (in-memory engineStarts
            // + engine.storm). Otherwise tip stays stuck after reload when prior storm gated relaunch.
            engineStarts = 0;
            engineWindow = DateTime.Now;
            try
            {
                string stormPath = Path.Combine(aliveDir, "engine.storm");
                if (File.Exists(stormPath)) File.Delete(stormPath);
            }
            catch { }
            KillEngineTree();
            StartEngine();
            bool up = false;
            try { up = engine != null && !engine.HasExited; } catch { up = false; }
            TrayLifecycle.Write("engine-reload", "result", up ? "ok" : "fail", "pid", SafeEnginePid(), "via", "bob-tray-reload-fr9526");
            if (!up)
                TrayEngineFailure.Report(root, "relaunch-fail", machine, snapFile, lastEngineExitCode, "ReloadEngine StartEngine left engine down");
        }

        void KillEngineTree()
        {
            int pid = 0;
            try { if (engine != null && !engine.HasExited) pid = engine.Id; } catch { pid = 0; }
            if (pid > 0)
            {
                try
                {
                    ProcessStartInfo tk = new ProcessStartInfo(
                        Path.Combine(Environment.GetEnvironmentVariable("SystemRoot") ?? "C:\\Windows", "System32\\taskkill.exe"),
                        "/PID " + pid + " /T /F");
                    tk.UseShellExecute = false; tk.CreateNoWindow = true;
                    Process.Start(tk);
                }
                catch { }
                try { if (engine != null && !engine.HasExited) engine.Kill(); } catch { }
            }
            engine = null;
            // FR #9526: sweep orphan Watch-BobTray engines TipForm no longer tracks.
            try { KillOrphanTrayEngines(); } catch { }
            try
            {
                string alive = Path.Combine(aliveDir, EngineAliveStamp.FileName);
                if (File.Exists(alive)) File.Delete(alive);
            }
            catch { }
        }

        // FR #9526: taskkill orphan engine powershells whose command line cites Watch-BobTray.
        // FR #10762: only when ParentProcessId is this TipForm — never sweep sibling trays/ears.
        void KillOrphanTrayEngines()
        {
            int tipPid = Process.GetCurrentProcess().Id;
            try
            {
                using (ManagementObjectSearcher q = new ManagementObjectSearcher(
                    "SELECT ProcessId,ParentProcessId,CommandLine FROM Win32_Process WHERE Name='powershell.exe' OR Name='pwsh.exe'"))
                {
                    foreach (ManagementObject mo in q.Get())
                    {
                        string cl = "";
                        try { cl = (mo["CommandLine"] as string) ?? ""; } catch { cl = ""; }
                        if (cl.Length == 0) continue;
                        if (cl.IndexOf("Watch-BobTray", StringComparison.OrdinalIgnoreCase) < 0
                            && cl.IndexOf("BOB_TRAY_ENGINE", StringComparison.OrdinalIgnoreCase) < 0)
                            continue;
                        int ppid = 0;
                        try { ppid = Convert.ToInt32(mo["ParentProcessId"]); } catch { ppid = 0; }
                        if (ppid != tipPid) continue;
                        int opid = 0;
                        try { opid = Convert.ToInt32(mo["ProcessId"]); } catch { opid = 0; }
                        if (opid <= 0) continue;
                        try
                        {
                            int tracked = 0;
                            try { if (engine != null && !engine.HasExited) tracked = engine.Id; } catch { tracked = 0; }
                            if (tracked > 0 && opid == tracked) continue;
                        }
                        catch { }
                        try
                        {
                            ProcessStartInfo tk = new ProcessStartInfo(
                                Path.Combine(Environment.GetEnvironmentVariable("SystemRoot") ?? "C:\\Windows", "System32\\taskkill.exe"),
                                "/PID " + opid + " /T /F");
                            tk.UseShellExecute = false; tk.CreateNoWindow = true;
                            Process.Start(tk);
                            TrayLifecycle.Write("engine-orphan-kill", "pid", opid.ToString(), "via", "fr9526");
                        }
                        catch { }
                    }
                }
            }
            catch { }
        }

        void ObserveWorkerSeats()
        {
            int n = WorkerLauncher.Seats();
            try { HandleDisappearedWorkerRuns(); } catch { }
            if (lastSeatCount < 0) { lastSeatCount = n; return; }
            if (n < lastSeatCount)
            {
                TrayLifecycle.Write(
                    "seat-exit",
                    "action", "not restarted",
                    "was", lastSeatCount.ToString(),
                    "now", n.ToString(),
                    "via", "bob-tray-watchdog-fr9226");
            }
            lastSeatCount = n;
        }

        // FR #8568 / #9226: dead worker-<mid>-<pid>-* run dirs with no last-exit.json get a synthetic
        // exit + GIVEUP (console-closed when worker.log says so). Never restarts seats.
        void HandleDisappearedWorkerRuns()
        {
            string local = Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? "";
            if (string.IsNullOrEmpty(local)) return;
            string runRoot = Path.Combine(local, "Bobiverse", "worker", "run");
            if (!Directory.Exists(runRoot)) return;
            string mid = (machine ?? "").Trim().ToLowerInvariant();
            foreach (string dir in Directory.GetDirectories(runRoot, "worker-*"))
            {
                try
                {
                    string name = Path.GetFileName(dir) ?? "";
                    // worker-<machine>-<pid>-<hash>
                    string[] parts = name.Split('-');
                    if (parts.Length < 4) continue;
                    if (!string.Equals(parts[0], "worker", StringComparison.OrdinalIgnoreCase)) continue;
                    string pidTok = parts[parts.Length - 2];
                    int pid;
                    if (!int.TryParse(pidTok, out pid) || pid <= 0) continue;
                    // machine id may contain hyphens: worker-{mid}-{pid}-{hash}
                    string hash = parts[parts.Length - 1];
                    string midPart = name.Substring("worker-".Length);
                    int pidAt = midPart.LastIndexOf("-" + pidTok + "-", StringComparison.OrdinalIgnoreCase);
                    if (pidAt <= 0) continue;
                    string runMid = midPart.Substring(0, pidAt).ToLowerInvariant();
                    if (mid.Length > 0 && !string.Equals(runMid, mid, StringComparison.OrdinalIgnoreCase))
                        continue;
                    try
                    {
                        using (Process.GetProcessById(pid)) { continue; } // still alive
                    }
                    catch (ArgumentException) { /* dead */ }
                    catch { continue; }
                    string lastExit = Path.Combine(dir, "last-exit.json");
                    if (File.Exists(lastExit)) continue;
                    string jobKey = "";
                    string lastFromPath = Path.Combine(dir, "last-from.txt");
                    if (File.Exists(lastFromPath))
                    {
                        string lf = File.ReadAllText(lastFromPath);
                        jobKey = ExtractAssignJobKey(lf);
                    }
                    string reason = "external-kill";
                    string exitCodeJson = "null";
                    string exitCodeField = "";
                    try
                    {
                        string wl = Path.Combine(dir, "worker.log");
                        if (File.Exists(wl))
                        {
                            string tail = ReadWorkerLogTail(wl, 65536);
                            if (!string.IsNullOrEmpty(tail) &&
                                (tail.IndexOf("console-closed", StringComparison.OrdinalIgnoreCase) >= 0
                                 || tail.IndexOf("console-close exit", StringComparison.OrdinalIgnoreCase) >= 0
                                 || tail.IndexOf("0xC000013A", StringComparison.OrdinalIgnoreCase) >= 0
                                 || tail.IndexOf("3221225786", StringComparison.OrdinalIgnoreCase) >= 0))
                            {
                                reason = "console-closed";
                                exitCodeJson = "3221225786";
                                exitCodeField = "3221225786";
                            }
                        }
                    }
                    catch { }
                    string nick = runMid + "-" + pid;
                    string payload = "{\"reason\":" + JsonString(reason) + ",\"exit_code\":" + exitCodeJson
                        + ",\"raw_code\":" + exitCodeJson + ",\"job_key\":"
                        + JsonString(jobKey) + ",\"machine\":" + JsonString(runMid)
                        + ",\"nick\":" + JsonString(nick)
                        + ",\"kind\":\"\",\"agent_pid\":" + pid
                        + ",\"synthetic\":true,\"via\":\"fr-9226-disappeared-seat\"}\n";
                    File.WriteAllText(lastExit, payload, new UTF8Encoding(false));
                    TrayLifecycle.Write(
                        "seat-disappeared",
                        "pid", pid.ToString(),
                        "nick", nick,
                        "run", name,
                        "job", string.IsNullOrEmpty(jobKey) ? "(none)" : jobKey,
                        "reason", reason,
                        "exit_code", exitCodeField,
                        "via", "bob-tray-watchdog-fr9226");
                    if (string.IsNullOrEmpty(jobKey)) continue;
                    string outbox = Path.Combine(dir, "outbox.txt");
                    string existing = File.Exists(outbox) ? File.ReadAllText(outbox) : "";
                    if (existing.IndexOf("GIVEUP " + jobKey, StringComparison.OrdinalIgnoreCase) >= 0
                        || existing.IndexOf("DONE " + jobKey, StringComparison.OrdinalIgnoreCase) >= 0
                        || existing.IndexOf("NACK " + jobKey, StringComparison.OrdinalIgnoreCase) >= 0)
                        continue;
                    string channel = runMid.Length > 0 ? runMid : "shop";
                    string line = "PRIVMSG #" + channel + " :GIVEUP " + jobKey + " " + reason + "\r\n";
                    File.AppendAllText(outbox, line, new UTF8Encoding(false));
                }
                catch { }
            }
        }

        static string ReadWorkerLogTail(string path, int maxBytes)
        {
            using (var fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            {
                long len = fs.Length;
                if (len <= 0) return "";
                int take = (int)Math.Min(len, maxBytes);
                fs.Seek(-take, SeekOrigin.End);
                byte[] buf = new byte[take];
                int read = fs.Read(buf, 0, take);
                return Encoding.UTF8.GetString(buf, 0, read);
            }
        }

        static string JsonString(string s)
        {
            if (s == null) s = "";
            return "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"") + "\"";
        }

        // Mirror bob_worker.assign_job_key for tray-side disappear handling (FR #8568).
        static string ExtractAssignJobKey(string line)
        {
            if (string.IsNullOrEmpty(line)) return "";
            string body = line;
            string[] toks = line.Split((char[])null, 4, StringSplitOptions.RemoveEmptyEntries);
            if (toks.Length >= 4 && string.Equals(toks[0], "FROM", StringComparison.OrdinalIgnoreCase))
                body = toks[3];
            System.Text.RegularExpressions.Match m = System.Text.RegularExpressions.Regex.Match(
                body,
                @"\b(FR|MRB|UAT|FIX)\s+([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+)\b",
                System.Text.RegularExpressions.RegexOptions.IgnoreCase);
            if (!m.Success) return "";
            return m.Groups[1].Value.ToUpperInvariant() + " " + m.Groups[2].Value;
        }

        void Command(string cmd)
        {
            try { File.AppendAllText(cmdFile, cmd + "\r\n"); } catch { }
        }

        // ---- state from the snapshot ----
        // FR #7508: never paint tray-status.json written before this engine start; tip "Bob: engine down" when no fresh snap.
        void Reload()
        {
            try
            {
                // FR #5111 / #9522 / #9618: shared helper (also ThreadPool Watchdog).
                ConsumeHostReloadTriggers();
            }
            catch { }
            try
            {
                if (File.Exists(snapFile))
                {
                    FileInfo fi = new FileInfo(snapFile);
                    // Ignore pre-start snapshots (frozen pool numbers from a prior engine).
                    bool preStart = engineStartedUtc != DateTime.MinValue && fi.LastWriteTimeUtc < engineStartedUtc;
                    if (!preStart && (fi.LastWriteTimeUtc != lastWrite || fi.Length != lastLen))
                    {
                        string json;
                        using (FileStream fs = new FileStream(snapFile, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                        using (StreamReader sr = new StreamReader(fs, Encoding.UTF8, true)) json = sr.ReadToEnd();
                        TrayState s = TrayState.Parse(json);
                        if (s.AttentionSeq != state.AttentionSeq) acked = false;
                        lastWrite = fi.LastWriteTimeUtc; lastLen = fi.Length; state = s;
                    }
                }
            }
            catch { }
            try
            {
                if (!noEngine)
                {
                    bool haveFresh = lastWrite != DateTime.MinValue
                        && (engineStartedUtc == DateTime.MinValue || lastWrite >= engineStartedUtc);
                    if (!haveFresh)
                    {
                        bool engineLive = false;
                        try { engineLive = engine != null && !engine.HasExited; } catch { engineLive = false; }
                        double since = engineStartedUtc == DateTime.MinValue
                            ? double.MaxValue
                            : (DateTime.UtcNow - engineStartedUtc).TotalSeconds;
                        if (!engineLive || since > EngineAliveStamp.ColdStartGraceSeconds)
                        {
                            if (state.Short != "Bob: engine down")
                            {
                                state = new TrayState();
                                state.Short = "Bob: engine down";
                            }
                        }
                    }
                    // FR #9280: never leave the card on startup seed "starting" indefinitely.
                    else if (TrayStatusAge.IsStartingSeed(state.Short) && engineStartedUtc != DateTime.MinValue)
                    {
                        double sinceStart = (DateTime.UtcNow - engineStartedUtc).TotalSeconds;
                        if (sinceStart >= TrayStatusWriterWatch.StartingStuckSeconds
                            && state.Short != "Bob: status stalled")
                        {
                            state.Short = "Bob: status stalled";
                        }
                    }
                }
            }
            catch { }
            ApplyIcon();
        }

        bool Flashing { get { return state.Attention && !acked && ackedSeq != state.AttentionSeq; } }

        void ApplyIcon()
        {
            try
            {
                notify.Text = state.Tip(!Flashing);
                if (!Flashing) notify.Icon = state.Pulse ? context : idle;
            }
            catch { }
        }

        void Flash()
        {
            if (!Flashing) return;
            flashOn = !flashOn;
            notify.Icon = flashOn ? alertA : alertB;
        }

        void Acknowledge()
        {
            acked = true; ackedSeq = state.AttentionSeq;
            Command("ack");
            ApplyIcon();
        }

        // ---- actions ----
        void ShowStatus()
        {
            try
            {
                if (statusForm != null && !statusForm.IsDisposed) { statusForm.Activate(); statusForm.BringToFront(); return; }
                statusForm = new StatusForm(root);
                statusForm.FormClosed += delegate { statusForm = null; };
                statusForm.Show();
            }
            catch { }
        }

        void ShowAbout()
        {
            try
            {
                if (aboutForm != null && !aboutForm.IsDisposed) { aboutForm.Activate(); aboutForm.BringToFront(); return; }
                // FR #9264: wire OpenCode keys button to the same set/select/remove UI as former top menu.
                aboutForm = new AboutForm(root, ShowOpencodeKeysFromAbout);
                aboutForm.FormClosed += delegate { aboutForm = null; };
                aboutForm.Show();
            }
            catch { }
        }

        // FR #9264 / BOB-TRAY-UI-04: same SeedOpencodeKeyChoices UI, shown from About.
        void ShowOpencodeKeysFromAbout(Control anchor)
        {
            try
            {
                ContextMenuStrip cms = new ContextMenuStrip();
                SeedOpencodeKeyChoices(cms.Items, false);
                if (anchor != null && !anchor.IsDisposed)
                    cms.Show(anchor, new Point(0, anchor.Height));
                else
                    cms.Show(Cursor.Position);
            }
            catch { }
        }

        // FR #8715 / BOB-12: Weights grid form (modeless; BOB-13 binds webhook).
        void ShowWeights()
        {
            try
            {
                TrayLifecycle.Write("weights", "via", "bob-tray-Weights");
                if (weightsForm != null && !weightsForm.IsDisposed) { weightsForm.Activate(); weightsForm.BringToFront(); return; }
                weightsForm = new WeightsForm(root);
                weightsForm.FormClosed += delegate { weightsForm = null; };
                weightsForm.Show();
            }
            catch { }
        }

        void ApplyEngineEnv()
        {
            // The worker must start with the environment the engine (the old tray) had: run\tray-env.json, written by the engine at start.
            try
            {
                string f = Path.Combine(runDir, "tray-env.json");
                if (!File.Exists(f)) return;
                Dictionary<string, object> d = Common.Dict(Common.ParseJson(File.ReadAllText(f, Encoding.UTF8)));
                if (d == null) return;
                foreach (KeyValuePair<string, object> kv in d)
                    if (Regex.IsMatch(kv.Key, "^(BOB_|AGENTIC_|BOBIVERSE_)[A-Z0-9_]+$")) Environment.SetEnvironmentVariable(kv.Key, Convert.ToString(kv.Value));
            }
            catch { }
        }

        void SeedAgentChoices(ToolStripMenuItem parent, bool record)
        {
            parent.DropDownItems.Clear();
            // FR #6301: start entries carry no fuel/quota state text.
            // FR #9588: OpenCode Free / OpenCode Paid are top-level Workers siblings (was FR #9263 submenu).
            // FR #9262 / BOB-TRAY-UI-02: Workers has no Automatic/auto row; starts are Grok/Cursor/OpenCode Free|Paid.
            AddAgentChoice(parent, "grok", "Grok", true, record);
            AddAgentChoice(parent, "cursor", "Cursor", true, record);
            AddOpencodeTopLevelChoices(parent, true, record);
        }

        // FR #9270 / BOB-TRAY-UI-09: Jeeves butler from bob.ntsa.uk (cache) or jeeves/assets fallback.
        internal const string JeevesButlerUrl = "https://bob.ntsa.uk/jeeves/assets/jeeves-butler.ico";

        internal static string JeevesButlerCachePath(string installRoot)
        {
            return Path.Combine(installRoot ?? "", "assets", "jeeves-butler.ico");
        }

        internal static string JeevesButlerFallbackPath(string installRoot)
        {
            string rootPath = installRoot ?? "";
            // FR #9587: prefer vendored tray asset beside Plan GANTT, then jeeves/assets.
            string trayAsset = Path.Combine(rootPath, "bob", "tray", "assets", "jeeves-butler.ico");
            if (File.Exists(trayAsset)) return trayAsset;
            string trayFlat = Path.Combine(rootPath, "assets", "jeeves-butler.ico");
            // cache path is the same flat assets file; fallback still lists it for callers.
            string fallback = Path.Combine(rootPath, "jeeves", "assets", "jeeves-butler.ico");
            if (File.Exists(fallback)) return fallback;
            try
            {
                DirectoryInfo parent = Directory.GetParent(rootPath);
                if (parent != null)
                {
                    string altTray = Path.Combine(parent.FullName, "bob", "tray", "assets", "jeeves-butler.ico");
                    if (File.Exists(altTray)) return altTray;
                    string alt = Path.Combine(parent.FullName, "jeeves", "assets", "jeeves-butler.ico");
                    if (File.Exists(alt)) return alt;
                }
            }
            catch { }
            if (File.Exists(trayFlat)) return trayFlat;
            return fallback;
        }

        static bool IsIcoMagic(byte[] bytes)
        {
            return bytes != null && bytes.Length >= 4
                && bytes[0] == 0 && bytes[1] == 0 && bytes[2] == 1 && bytes[3] == 0;
        }

        static bool TryCacheJeevesButler(string cachePath, string url, int timeoutMs)
        {
            if (string.IsNullOrEmpty(cachePath) || string.IsNullOrEmpty(url)) return false;
            try
            {
                string dir = Path.GetDirectoryName(cachePath);
                if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir)) Directory.CreateDirectory(dir);
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
                req.Method = "GET";
                req.Timeout = timeoutMs;
                req.ReadWriteTimeout = timeoutMs;
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                using (Stream stream = resp.GetResponseStream())
                using (MemoryStream ms = new MemoryStream())
                {
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = stream.Read(buf, 0, buf.Length)) > 0) ms.Write(buf, 0, n);
                    byte[] bytes = ms.ToArray();
                    if (!IsIcoMagic(bytes)) return false;
                    string tmp = cachePath + ".tmp";
                    File.WriteAllBytes(tmp, bytes);
                    if (File.Exists(cachePath)) File.Delete(cachePath);
                    File.Move(tmp, cachePath);
                    return true;
                }
            }
            catch { return false; }
        }

        internal static string ResolveJeevesButlerIcon(string installRoot)
        {
            string cache = JeevesButlerCachePath(installRoot);
            string fallback = JeevesButlerFallbackPath(installRoot);
            try
            {
                if (File.Exists(cache))
                {
                    byte[] head = new byte[4];
                    using (FileStream fs = File.OpenRead(cache))
                    {
                        if (fs.Read(head, 0, 4) == 4 && IsIcoMagic(head)) return cache;
                    }
                }
            }
            catch { }

            string skip = Environment.GetEnvironmentVariable("BOB_JEEVES_BUTLER_SKIP_FETCH") ?? "";
            string url = Environment.GetEnvironmentVariable("BOB_JEEVES_BUTLER_URL");
            if (string.IsNullOrWhiteSpace(url)) url = JeevesButlerUrl;
            if (!string.Equals(skip.Trim(), "1", StringComparison.OrdinalIgnoreCase))
            {
                if (TryCacheJeevesButler(cache, url.Trim(), 3000) && File.Exists(cache)) return cache;
            }
            if (File.Exists(fallback)) return fallback;
            return "";
        }

        // FR #8717 / BOB-24: Workers > Cursor uses the cursor.com favicon.
        internal static string WorkerFaviconPath(string installRoot, string id)
        {
            if (!string.Equals(id ?? "", "cursor", StringComparison.OrdinalIgnoreCase)) return "";
            return Path.Combine(installRoot ?? "", "assets", "menu-favicons", "cursor.com.ico");
        }

        // FR #9267 / BOB-TRAY-UI-07: install sync lays tray glyphs at <install>\assets\;
        // repo checkout keeps bob\tray\assets\. Prefer install path (same as Plan / Watch-BobTray).
        internal static string ResolveTrayMenuIconPath(string installRoot, string fileName)
        {
            string name = (fileName ?? "").Trim();
            if (name.Length == 0) return "";
            string rootPath = installRoot ?? "";
            string install = Path.Combine(rootPath, "assets", name);
            if (File.Exists(install)) return install;
            string repo = Path.Combine(rootPath, "bob", "tray", "assets", name);
            if (File.Exists(repo)) return repo;
            return install;
        }

        // plan-gantt.ico from skills-visionary is PNG-compressed inside the ICO.
        // Icon.ToBitmap treats those bytes as a DIB and paints garbage.
        internal static Bitmap BitmapFromMenuIco(string path, int size)
        {
            byte[] bytes = File.ReadAllBytes(path);
            if (bytes.Length < 22 || bytes[0] != 0 || bytes[1] != 0 || bytes[2] != 1 || bytes[3] != 0)
            {
                using (Icon ico = new Icon(path, size, size))
                    return new Bitmap(ico.ToBitmap());
            }
            int count = bytes[4] | (bytes[5] << 8);
            int best = -1;
            int bestScore = int.MaxValue;
            for (int i = 0; i < count; i++)
            {
                int entry = 6 + (i * 16);
                if (entry + 16 > bytes.Length) break;
                int w = bytes[entry] == 0 ? 256 : bytes[entry];
                int score = w >= size ? (w - size) : (1000 + (size - w));
                if (score < bestScore) { bestScore = score; best = i; }
            }
            if (best >= 0)
            {
                int entry = 6 + (best * 16);
                int len = BitConverter.ToInt32(bytes, entry + 8);
                int off = BitConverter.ToInt32(bytes, entry + 12);
                if (len > 8 && off >= 0 && off + len <= bytes.Length
                    && bytes[off] == 0x89 && bytes[off + 1] == 0x50 && bytes[off + 2] == 0x4E && bytes[off + 3] == 0x47)
                {
                    using (MemoryStream ms = new MemoryStream(bytes, off, len))
                    using (Image src = Image.FromStream(ms))
                    {
                        Bitmap bmp = new Bitmap(size, size, System.Drawing.Imaging.PixelFormat.Format32bppArgb);
                        using (Graphics g = Graphics.FromImage(bmp))
                        {
                            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                            g.Clear(Color.Transparent);
                            g.DrawImage(src, new Rectangle(0, 0, size, size));
                        }
                        return bmp;
                    }
                }
            }
            using (Icon ico = new Icon(path, size, size))
                return new Bitmap(ico.ToBitmap());
        }

        internal static bool TryApplyTrayMenuIcon(ToolStripMenuItem mi, string installRoot, string fileName, string logKey)
        {
            if (mi == null) return false;
            string p = ResolveTrayMenuIconPath(installRoot, fileName);
            bool ok = false;
            try
            {
                if (p.Length > 0 && File.Exists(p))
                {
                    mi.Image = BitmapFromMenuIco(p, 16);
                    ok = mi.Image != null;
                }
            }
            catch (Exception ex)
            {
                TrayLifecycle.Write(logKey, "action", "menu-icon failed", "path", p, "error", ex.Message);
                ok = false;
            }
            if (ok)
                TrayLifecycle.Write(logKey, "action", "menu-icon", "path", p, "ok", "1");
            else
                TrayLifecycle.Write(logKey, "action", "menu-icon MISSING", "path", p, "file", fileName ?? "", "ok", "0");
            return ok;
        }

        void ApplyWorkerFavicon(ToolStripMenuItem mi, string id)
        {
            string p = WorkerFaviconPath(root, id);
            if (p.Length == 0 || mi == null) return;
            bool ok = false;
            try
            {
                if (File.Exists(p))
                {
                    using (Icon ico = new Icon(p, 16, 16))
                        mi.Image = ico.ToBitmap();
                    ok = mi.Image != null;
                }
            }
            catch { ok = false; }
            TrayLifecycle.Write("worker-favicon", "id", id, "path", p, "ok", ok ? "1" : "0");
        }

        void AddAgentChoice(ToolStripMenuItem parent, string id, string text, bool enabled, bool record)
        {
            ToolStripMenuItem mi = new ToolStripMenuItem(text);
            mi.Tag = id;
            mi.Enabled = enabled;
            if (string.Equals(id, "grok", StringComparison.OrdinalIgnoreCase))
            {
                // FR #8723 / BOB-19 + FR #9267: grok.com favicon from install assets\.
                TrayLifecycle.Write("workers-grok", "action", "grok favicon", "source", "https://grok.com/images/favicon.ico");
                TryApplyTrayMenuIcon(mi, root, "grok-favicon.ico", "workers-grok");
            }
            mi.Click += OnAgentChoiceClick;
            ApplyWorkerFavicon(mi, id);
            parent.DropDownItems.Add(mi);
            if (record) MenuItems.Add(text);
        }

        void AddOpencodeTopLevelChoices(ToolStripMenuItem parent, bool enabled, bool record)
        {
            // FR #9588: Workers siblings OpenCode Free / OpenCode Paid (not nested under Open Code).
            // Tags stay opencode|free / opencode|paid; Weights model at click (FR #8732); child-only BOB_OPENCODE_MODEL (FR #6429).
            string freeModel = WorkerLauncher.ResolveOpencodeSlotModel(root, "free");
            string paidModel = WorkerLauncher.ResolveOpencodeSlotModel(root, "paid");
            // FR #9586: tip labels prefer live GET /bob/v1/models (catalog file is fallback only).
            string whFree = WeightsLaunchField("Opencode-Free", "model");
            string whPaid = WeightsLaunchField("Opencode", "model");
            if (whFree.Length > 0) freeModel = whFree;
            if (whPaid.Length > 0) paidModel = whPaid;
            string freeRun; bool freeAlive = WorkerLauncher.OpencodeSlotRunning("free", out freeRun);
            string paidRun; bool paidAlive = WorkerLauncher.OpencodeSlotRunning("paid", out paidRun);
            string freeText = "OpenCode Free";
            if (freeAlive) freeText += " [running]";
            string paidText = "OpenCode Paid";
            if (paidAlive) paidText += " [running]";
            AddAgentChoice(parent, "opencode|free", freeText, enabled, record);
            AddAgentChoice(parent, "opencode|paid", paidText, enabled, record);
            // FR #8728 / BOB-31 + FR #9267: opencode.ai favicon on both top-level rows.
            TrayLifecycle.Write("workers-opencode", "action", "opencode favicon", "source", "https://opencode.ai/favicon-v3.ico");
            try
            {
                int n = parent.DropDownItems.Count;
                if (n >= 2)
                {
                    ToolStripMenuItem freeMi = parent.DropDownItems[n - 2] as ToolStripMenuItem;
                    ToolStripMenuItem paidMi = parent.DropDownItems[n - 1] as ToolStripMenuItem;
                    if (freeMi != null)
                    {
                        freeMi.ToolTipText = freeModel;
                        TryApplyTrayMenuIcon(freeMi, root, "opencode-favicon.ico", "workers-opencode");
                    }
                    if (paidMi != null)
                    {
                        paidMi.ToolTipText = paidModel;
                        TryApplyTrayMenuIcon(paidMi, root, "opencode-favicon.ico", "workers-opencode");
                    }
                }
            }
            catch { }
            TrayLifecycle.Write("workers-opencode", "action", "top-level Free|Paid", "free", freeModel, "paid", paidModel);
        }


        // FR #8725 / BOB-17 + FR #8732 / BOB-30 + FR #9586: Weights SoT is live GET /bob/v1/models.
        // BOB_MODELS_CATALOG remains a fixture/offline fallback inside BobModelsClient.ResolveAgentLaunchRow.
        string ModelsCatalogPath()
        {
            string env = Environment.GetEnvironmentVariable("BOB_MODELS_CATALOG");
            if (!string.IsNullOrWhiteSpace(env)) return env.Trim();
            return Path.Combine(root, "home", "models-catalog.json");
        }

        Dictionary<string, string> WeightsLaunchRow(string agentName)
        {
            try
            {
                // Prefer catalog path as fixture when tests set BOB_MODELS_CATALOG before GET.
                string catalog = ModelsCatalogPath();
                if (!string.IsNullOrWhiteSpace(catalog) && File.Exists(catalog)
                    && !string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("BOB_MODELS_CATALOG")))
                {
                    Environment.SetEnvironmentVariable("BOB_MODELS_CATALOG", catalog);
                }
                return BobModelsClient.ResolveAgentLaunchRow(root, agentName);
            }
            catch
            {
                return null;
            }
        }

        string WeightsLaunchField(string agentName, string field)
        {
            Dictionary<string, string> row = WeightsLaunchRow(agentName);
            if (row == null) return "";
            string v;
            if (!row.TryGetValue(field, out v) || v == null) return "";
            return v.Trim();
        }

        void ApplyWeightsLaunchEnv(Hashtable env, string agentName, string modelKey)
        {
            if (env == null) return;
            Dictionary<string, string> row = WeightsLaunchRow(agentName);
            if (row == null) return;
            string model = "";
            string context = "";
            string effort = "";
            row.TryGetValue("model", out model);
            row.TryGetValue("context", out context);
            row.TryGetValue("effort", out effort);
            model = (model ?? "").Trim();
            context = (context ?? "").Trim();
            effort = (effort ?? "").Trim();
            if (model.Length > 0 && !string.IsNullOrWhiteSpace(modelKey))
                env[modelKey] = model;
            if (effort.Length > 0)
            {
                env["BOB_WORKER_START_EFFORT"] = effort;
                env["BOB_GROK_EFFORT"] = effort;
            }
            if (context.Length > 0)
            {
                env["BOB_WORKER_START_CONTEXT"] = context;
                env["BOB_GROK_CONTEXT"] = context;
            }
        }

        // grok 2.0.7 has --model and --reasoning-effort, and no context argv.
        // model.<id>.context_window in GROK_CONFIG is the per-process window (256 -> 256000).
        static string GrokContextTokens(string label)
        {
            string s = (label ?? "").Trim();
            if (s.Length == 0) return "";
            int n;
            if (!int.TryParse(s, out n) || n <= 0) return "";
            if (n < 1000) return (n * 1000).ToString();
            return n.ToString();
        }

        static void ApplyGrokLaunchConfig(ProcessStartInfo psi, string model, string context, string effort)
        {
            if (psi == null) return;
            string tokens = GrokContextTokens(context);
            string mid = (model ?? "").Trim().Replace("\\", "").Replace("\"", "");
            string eff = (effort ?? "").Trim().ToLowerInvariant().Replace("\"", "");
            if (mid.Length == 0 || (tokens.Length == 0 && eff.Length == 0)) return;
            StringBuilder sb = new StringBuilder();
            sb.Append("{");
            if (tokens.Length > 0)
            {
                sb.Append("\"model\":{\"");
                sb.Append(mid);
                sb.Append("\":{\"context_window\":");
                sb.Append(tokens);
                sb.Append("}}");
            }
            if (tokens.Length > 0) sb.Append(",");
            sb.Append("\"models\":{\"default\":\"");
            sb.Append(mid);
            sb.Append("\"");
            if (eff == "low" || eff == "medium" || eff == "high")
            {
                sb.Append(",\"default_reasoning_effort\":\"");
                sb.Append(eff);
                sb.Append("\"");
            }
            sb.Append("}");
            sb.Append("}");
            try { psi.EnvironmentVariables["GROK_CONFIG"] = sb.ToString(); } catch { }
        }

        void OnAgentChoiceClick(object sender, EventArgs e)
        {
            ToolStripMenuItem mi = sender as ToolStripMenuItem;
            string id = mi == null || mi.Tag == null ? "" : Convert.ToString(mi.Tag);
            if (id.Length == 0) return;
            // FR #6429: opencode|free / opencode|paid start with a per-child BOB_OPENCODE_MODEL.
            // Never Environment.SetEnvironmentVariable on the tray process for the slot model.
            string slot = "";
            int pipe = id.IndexOf('|');
            if (pipe > 0)
            {
                slot = id.Substring(pipe + 1).Trim().ToLowerInvariant();
                id = id.Substring(0, pipe);
            }
            if (string.Equals(id, "auto", StringComparison.OrdinalIgnoreCase)) StartWorker("agent", "", null, "");
            else if (string.Equals(id, "grok", StringComparison.OrdinalIgnoreCase))
            {
                // FR #8726 / BOB-18: empty local Grok fuel shows a dialog and does not start.
                if (GrokNoTokenGate.ShouldQuit(root, Environment.GetEnvironmentVariable("BOB_GROK_FUEL_FILE")))
                {
                    try
                    {
                        MessageBox.Show(GrokNoTokenGate.Body, GrokNoTokenGate.Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    }
                    catch { }
                    TrayLifecycle.Write("workers-grok", "action", "dialog-quit", "reason", "no-tokens");
                    return;
                }
                // FR #8727 / BOB-16: Workers > Grok starts the Grok CLI seat and logs it.
                TrayLifecycle.Write("workers-grok", "action", "grok CLI start", "agent", "grok");
                // FR #8725 / BOB-17 + FR #9586: live GET /bob/v1/models Weights row (model/context/effort).
                string model = WeightsLaunchField("Grok", "model");
                string context = WeightsLaunchField("Grok", "context");
                string effort = WeightsLaunchField("Grok", "effort");
                TrayLifecycle.Write(
                    "workers-grok",
                    "action",
                    "webhook model",
                    "model",
                    model,
                    "context",
                    context,
                    "effort",
                    effort,
                    "source",
                    "models-webhook",
                    "agent",
                    "Grok");
                if (model.Length == 0)
                {
                    try
                    {
                        MessageBox.Show(
                            "Weights has no Grok model (GET /bob/v1/models). Save Weights, then try again.",
                            "Bobiverse",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Warning);
                    }
                    catch { }
                    TrayLifecycle.Write("workers-grok", "action", "refuse", "reason", "weights-model-missing");
                    return;
                }
                if (context.Length > 0)
                    TrayLifecycle.Write("workers-grok", "context-not-passed", "unsupported-by-cli", "context", context);
                Hashtable grokEnv = new Hashtable(StringComparer.OrdinalIgnoreCase);
                ApplyWeightsLaunchEnv(grokEnv, "Grok", "BOB_GROK_MODEL");
                StartWorker("agent", "grok", grokEnv, "");
            }
            else if (string.Equals(id, "opencode", StringComparison.OrdinalIgnoreCase) && (slot.Length == 0 || slot == "free" || slot == "paid"))
            {
                // The free link and the paid link are the choice. Do not flip the slot from fuel.
                if (slot != "free" && slot != "paid") return;
                // FR #8732 / BOB-30 + FR #9586: free uses Opencode-Free; paid uses Opencode — live GET.
                string rowAgent = slot == "free" ? "Opencode-Free" : "Opencode";
                string webhook = WeightsLaunchField(rowAgent, "model");
                string context = WeightsLaunchField(rowAgent, "context");
                string effort = WeightsLaunchField(rowAgent, "effort");
                TrayLifecycle.Write(
                    "workers-opencode",
                    "action",
                    "webhook model",
                    "model",
                    webhook,
                    "context",
                    context,
                    "effort",
                    effort,
                    "source",
                    "models-webhook",
                    "agent",
                    rowAgent,
                    "slot",
                    slot);
                if (webhook.Length == 0)
                {
                    TrayLifecycle.Write("workers-opencode", "action", "refuse", "reason", "weights-model-missing", "slot", slot);
                    return;
                }
                string model = webhook;
                Hashtable env = new Hashtable(StringComparer.OrdinalIgnoreCase);
                ApplyWeightsLaunchEnv(env, rowAgent, "BOB_OPENCODE_MODEL");
                if (model.Length > 0) env["BOB_OPENCODE_MODEL"] = model;
                // FR #8735 / BOB-26: Workers > Open Code starts the OpenCode CLI seat and logs it.
                // FR #8734 / BOB-29: the tray log names the model this click starts.
                TrayLifecycle.Write("workers-opencode", "action", "model", "model", model, "slot", slot, "source", "models-webhook");
                TrayLifecycle.Write("workers-opencode", "action", "opencode CLI start", "agent", "opencode", "slot", slot);
                StartWorker("agent", "opencode", env, slot);
            }
            else if (string.Equals(id, "cursor", StringComparison.OrdinalIgnoreCase))
            {
                // FR #9586: Cursor Weights row from live GET.
                string model = WeightsLaunchField("Cursor", "model");
                if (model.Length == 0)
                {
                    TrayLifecycle.Write("workers-cursor", "action", "refuse", "reason", "weights-model-missing");
                    return;
                }
                TrayLifecycle.Write(
                    "workers-cursor",
                    "action",
                    "webhook model",
                    "model",
                    model,
                    "source",
                    "models-webhook",
                    "agent",
                    "Cursor");
                Hashtable env = new Hashtable(StringComparer.OrdinalIgnoreCase);
                ApplyWeightsLaunchEnv(env, "Cursor", "BOB_CURSOR_MODEL");
                StartWorker("agent", "cursor", env.Count > 0 ? env : null, "");
            }
            else StartWorker("agent", id, null, "");
        }

        int agentListBusy;
        string lastGoodAgentJson = "";

        void BeginRefreshAgentChoices(ToolStripMenuItem parent)
        {
            if (System.Threading.Interlocked.Exchange(ref agentListBusy, 1) == 1) return;
            string rootCopy = root;
            System.Threading.ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    string err;
                    // Fast list (cache or unknown). One child. A second open while this runs is ignored.
                    string json = WorkerLauncher.TryListAgents(rootCopy, 30000, false, out err);
                    PostAgentList(parent, json, err);
                    bool wantRefresh = false;
                    try
                    {
                        Dictionary<string, object> doc = Common.Dict(Common.ParseJson(json));
                        if (doc != null && Common.Bool(doc, "refresh")) wantRefresh = true;
                    }
                    catch { }
                    if (wantRefresh)
                    {
                        string err2;
                        string json2 = WorkerLauncher.TryListAgents(rootCopy, 60000, true, out err2);
                        if (json2.Length > 0) PostAgentList(parent, json2, err2);
                    }
                }
                finally { System.Threading.Interlocked.Exchange(ref agentListBusy, 0); }
            });
        }

        void PostAgentList(ToolStripMenuItem parent, string json, string err)
        {
            try
            {
                if (!menu.IsHandleCreated) return;
                menu.BeginInvoke((MethodInvoker)delegate { ApplyAgentList(parent, json, err); });
            }
            catch { }
        }

        void ApplyAgentList(ToolStripMenuItem parent, string json, string err)
        {
            List<Dictionary<string, object>> rows = ParseAgentRows(json);
            if (rows == null || rows.Count == 0)
            {
                rows = ParseAgentRows(lastGoodAgentJson);
            }
            if (rows != null && rows.Count > 0)
                lastGoodAgentJson = json != null && json.Length > 0 ? json : lastGoodAgentJson;
            if (rows == null || rows.Count == 0)
            {
                parent.DropDownItems.Clear();
                // FR #7189: timeout/error keeps rows enabled. Only Unsupported / missing exe greys.
                // FR #9262 / BOB-TRAY-UI-02: no Automatic/auto fallback row.
                bool grey = (err ?? "").IndexOf("no --list-agents", StringComparison.OrdinalIgnoreCase) >= 0
                    || (err ?? "").IndexOf("bob-worker.exe not found", StringComparison.OrdinalIgnoreCase) >= 0
                    || (err ?? "") == WorkerLauncher.RebuildListReason
                    || (err ?? "") == WorkerLauncher.WorkerMissingReason;
                string reason = grey ? ((err ?? "").Length > 0 ? err : WorkerLauncher.RebuildListReason) : "";
                AddAgentChoice(parent, "grok", grey ? "Grok - " + reason : "Grok", !grey, false);
                AddAgentChoice(parent, "cursor", grey ? "Cursor - " + reason : "Cursor", !grey, false);
                AddOpencodeTopLevelChoices(parent, !grey, false);
                return;
            }
            parent.DropDownItems.Clear();
            foreach (Dictionary<string, object> row in rows)
            {
                string id = Common.Str(row, "id");
                string label = Common.Str(row, "label");
                if (label.Length == 0) label = id;
                bool available = Common.Bool(row, "available");
                string reason = Common.Str(row, "reason");
                if (!available && reason.Length > 0 && id != "auto") label = label + " - " + reason;
                if (id.Length == 0) continue;
                // FR #9262 / BOB-TRAY-UI-02: list-agents may still emit auto for engine fill; menu skips it.
                if (string.Equals(id, "auto", StringComparison.OrdinalIgnoreCase)) continue;
                if (string.Equals(id, "opencode", StringComparison.OrdinalIgnoreCase))
                {
                    AddOpencodeTopLevelChoices(parent, available, false);
                    continue;
                }
                AddAgentChoice(parent, id, label, available, false);
            }
        }

        static List<Dictionary<string, object>> ParseAgentRows(string json)
        {
            if (string.IsNullOrWhiteSpace(json)) return null;
            Dictionary<string, object> doc;
            try { doc = Common.Dict(Common.ParseJson(json.Trim())); }
            catch { return null; }
            if (doc == null || !doc.ContainsKey("agents")) return null;
            IList raw = Common.List(doc["agents"]);
            if (raw == null) return null;
            List<Dictionary<string, object>> rows = new List<Dictionary<string, object>>();
            foreach (object o in raw)
            {
                Dictionary<string, object> row = Common.Dict(o);
                if (row != null) rows.Add(row);
            }
            return rows;
        }

        // FR #8695 / BOB-53: off the UI thread, same as agent refresh.
        void BeginConfigurePriorityMcp()
        {
            string install = root;
            System.Threading.ThreadPool.QueueUserWorkItem(delegate
            {
                PriorityMcp.Result result = PriorityMcp.Configure(install, null, true);
                try
                {
                    MessageBox.Show(PriorityMcp.Summary(result), "Priority MCP", MessageBoxButtons.OK,
                        result.state == "wrong" || result.state == "list-failed" || result.state == "grok-missing" || result.doctor == "failed"
                            ? MessageBoxIcon.Warning : MessageBoxIcon.Information);
                }
                catch { }
            });
        }

        // FR #8686 / BOB-36: Jeeves requires a J: map. The click passes J:\. Tests can call the same check with a fixture path.
        bool JeevesJDrivePresent(string driveRoot)
        {
            if (string.IsNullOrEmpty(driveRoot)) return false;
            return Directory.Exists(driveRoot);
        }

        // FR #8699 / BOB-50: Agents > Priority starts vendor\priority\PriorityAgent.exe.
        void StartPriorityExe()
        {
            string exe = Path.Combine(root, "vendor\\priority\\PriorityAgent.exe");
            string model = WeightsLaunchField("Priority", "model");
            string context = WeightsLaunchField("Priority", "context");
            string effort = WeightsLaunchField("Priority", "effort");
            TrayLifecycle.Write(
                "priority-models", "webhook", "model", model, "context", context, "effort", effort, "source", "models-webhook");
            if (model.Length == 0)
            {
                try
                {
                    MessageBox.Show(
                        "Weights has no Priority model (GET /bob/v1/models). Save Weights, then try again.",
                        "Priority - model",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                }
                catch { }
                TrayLifecycle.Write("priority", "action", "refuse", "reason", "weights-model-missing");
                return;
            }
            if (context.Length > 0)
                TrayLifecycle.Write("priority-models", "context-not-passed", "unsupported-by-cli", "context", context);
            TrayLifecycle.Write("priority", "via", "bob-tray-Priority", "action", "start exe", "path", exe);
            if (!File.Exists(exe)) return;
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.WorkingDirectory = Path.GetDirectoryName(exe);
                psi.UseShellExecute = false;
                string priArgs = "--model " + model;
                if (context.Length > 0) priArgs += " --context " + context;
                if (effort.Length > 0) priArgs += " --effort " + effort;
                psi.Arguments = priArgs;
                ApplyGrokLaunchConfig(psi, model, context, effort);
                Process.Start(psi);
            }
            catch (Exception ex)
            {
                TrayLifecycle.Write("priority", "action", "start exe failed", "error", ex.Message);
            }
        }

        // FR #9689 / #11433: Agents > Jeeves starts vendor\jeeves\JeevesAgent.exe (jeeves-mcp release).
        void StartJeevesExe()
        {
            string exe = Path.Combine(root, "vendor", "jeeves", "JeevesAgent.exe");
            string jeevesCwd = @"J:\";
            string model = WeightsLaunchField("Jeeves", "model");
            string context = WeightsLaunchField("Jeeves", "context");
            string effort = WeightsLaunchField("Jeeves", "effort");
            TrayLifecycle.Write(
                "jeeves-models", "webhook", "model", model, "context", context, "effort", effort, "source", "models-webhook");
            if (model.Length == 0)
            {
                try
                {
                    MessageBox.Show(
                        "Weights has no Jeeves model (GET /bob/v1/models). Save Weights, then try again.",
                        "Bob - Jeeves",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                }
                catch { }
                TrayLifecycle.Write("jeeves", "action", "refuse", "reason", "weights-model-missing");
                return;
            }
            if (context.Length > 0)
                TrayLifecycle.Write("jeeves-models", "context-not-passed", "unsupported-by-cli", "context", context);
            TrayLifecycle.Write("jeeves-dag", "lazy", JeevesLazyDag.DryRunLine());
            TrayLifecycle.Write("jeeves-mcp", "path", JeevesJMcp.DryRunLine());
            TrayLifecycle.Write("jeeves", "cwd", "cwd J:");
            TrayLifecycle.Write("jeeves", "via", "bob-tray-Jeeves", "action", "start exe", "path", exe);
            if (!File.Exists(exe))
            {
                TrayLifecycle.Write("jeeves", "action", "start exe missing", "path", exe);
                try
                {
                    MessageBox.Show(
                        "JeevesAgent.exe not found at:\r\n" + exe + "\r\n\r\nInstall or repair the bob MSI (FR #9689 / jeeves-mcp).",
                        "Jeeves - missing exe",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                }
                catch { }
                return;
            }
            try
            {
                // FR #12024: vendored JeevesAgent expects --root J:\ only (jeeves-mcp skill seat).
                string jeevesRoot = jeevesCwd;
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.WorkingDirectory = jeevesCwd;
                psi.UseShellExecute = false;
                psi.Arguments = "--root " + jeevesRoot;
                ApplyGrokLaunchConfig(psi, model, context, effort);
                TrayLifecycle.Write("jeeves", "action", "start exe", "path", exe, "mcp", "jeeves+plan+bob");
                try { psi.EnvironmentVariables[JeevesJMcp.EnvName] = JeevesJMcp.SkillsRoot; } catch { }
                try { psi.EnvironmentVariables["JEEVES_AGENT_ROOT"] = jeevesRoot; } catch { }
                try
                {
                    Hashtable wenv = new Hashtable();
                    ApplyWeightsLaunchEnv(wenv, "Jeeves", "BOB_GROK_MODEL");
                    foreach (DictionaryEntry de in wenv)
                    {
                        if (de.Key == null || de.Value == null) continue;
                        psi.EnvironmentVariables[de.Key.ToString()] = de.Value.ToString();
                    }
                }
                catch { }
                Process.Start(psi);
            }
            catch (Exception ex)
            {
                TrayLifecycle.Write("jeeves", "action", "start exe failed", "error", ex.Message);
            }
        }

        // FR #8692 / BOB-46: fuel file for this box. BOB_PLAN_FUEL_FILE overrides the local default.
        string PlanFuelPath()
        {
            string env = Environment.GetEnvironmentVariable("BOB_PLAN_FUEL_FILE");
            if (!string.IsNullOrWhiteSpace(env)) return env.Trim();
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return Path.Combine(local, "Bobiverse", "plan-fuel.json");
        }

        bool PlanFuelEmpty(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path)) return false;
            Dictionary<string, object> doc;
            try { doc = Common.Dict(Common.ParseJson(File.ReadAllText(path, Encoding.UTF8))); }
            catch { return false; }
            if (doc == null) return false;
            if (doc.ContainsKey("status") && doc["status"] != null)
            {
                string st = ("" + doc["status"]).Trim().ToLowerInvariant();
                if (st == "empty" || st == "exhausted" || st == "out-of-fuel" || st == "out_of_fuel") return true;
            }
            foreach (string key in new string[] { "remaining_pct", "remaining", "tokens_remaining" })
            {
                if (!doc.ContainsKey(key) || doc[key] == null || ("" + doc[key]).Trim().Length == 0) continue;
                int n;
                if (int.TryParse(("" + doc[key]).Trim(), out n)) return n <= 0;
            }
            return false;
        }

        // FR #8698 / BOB-52: fuel file for this box. BOB_PRIORITY_FUEL_FILE overrides the local default.
        // Missing / unreadable file = unknown fuel = allow start (PriorityAgent applies its own check).
        string PriorityFuelPath()
        {
            string env = Environment.GetEnvironmentVariable("BOB_PRIORITY_FUEL_FILE");
            if (!string.IsNullOrWhiteSpace(env)) return env.Trim();
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return Path.Combine(local, "Bobiverse", "priority-fuel.json");
        }

        bool PriorityFuelEmpty(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path)) return false;
            Dictionary<string, object> doc;
            try { doc = Common.Dict(Common.ParseJson(File.ReadAllText(path, Encoding.UTF8))); }
            catch { return false; }
            if (doc == null) return false;
            if (doc.ContainsKey("status") && doc["status"] != null)
            {
                string st = ("" + doc["status"]).Trim().ToLowerInvariant();
                if (st == "empty" || st == "exhausted" || st == "out-of-fuel" || st == "out_of_fuel") return true;
            }
            foreach (string key in new string[] { "remaining_pct", "remaining", "tokens_remaining" })
            {
                if (!doc.ContainsKey(key) || doc[key] == null || ("" + doc[key]).Trim().Length == 0) continue;
                int n;
                if (int.TryParse(("" + doc[key]).Trim(), out n)) return n <= 0;
            }
            return false;
        }

        // FR #8693 / BOB-44 + FR #9271 / BOB-TRAY-UI-10 + FR #9605 / #9641: Agents > Plan starts
        // vendor\plan\PlanAgent.exe (Pack/Sync mirror). Not bob-worker --mode plan / bob-plan.exe.
        // FR #9661: pass --root <install>\plan (+ PLAN_AGENT_ROOT); vendor exe FATAL without the plan seat tree.
        void StartPlanExe()
        {
            string exe = Path.Combine(root, "vendor", "plan", "PlanAgent.exe");
            string planRoot = Path.Combine(root, "plan");
            string agentsMd = Path.Combine(planRoot, "AGENTS.md");
            string model = WeightsLaunchField("Plan", "model");
            string context = WeightsLaunchField("Plan", "context");
            string effort = WeightsLaunchField("Plan", "effort");
            TrayLifecycle.Write(
                "plan-models", "webhook", "model", model, "context", context, "effort", effort, "source", "models-webhook");
            if (model.Length == 0)
            {
                try
                {
                    MessageBox.Show(
                        "Weights has no Plan model (GET /bob/v1/models). Save Weights, then try again.",
                        "Plan - model",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                }
                catch { }
                TrayLifecycle.Write("plan", "action", "refuse", "reason", "weights-model-missing");
                return;
            }
            if (context.Length > 0)
                TrayLifecycle.Write("plan-models", "context-not-passed", "unsupported-by-cli", "context", context);
            string mcpPath = PlanMcpConfig.WriteConfig(root);
            TrayLifecycle.Write("plan-mcp", "url", PlanMcpConfig.Url, "config", mcpPath);
            TrayLifecycle.Write("plan", "via", "bob-tray-Plan", "action", "start exe", "path", exe, "root", planRoot);
            if (!File.Exists(exe))
            {
                TrayLifecycle.Write("plan", "action", "start exe missing", "path", exe);
                try { MessageBox.Show("PlanAgent.exe not found at:\r\n" + exe + "\r\n\r\nInstall or repair the bob MSI (BOB-49 / skills-visionary PlanAgent).", "Plan - missing exe", MessageBoxButtons.OK, MessageBoxIcon.Warning); } catch { }
                return;
            }
            if (!File.Exists(agentsMd))
            {
                TrayLifecycle.Write("plan", "action", "start plan root missing", "path", agentsMd);
                try { MessageBox.Show("Plan seat tree not found at:\r\n" + agentsMd + "\r\n\r\nInstall or repair the bob MSI (plan\\AGENTS.md + .grok\\skills).", "Plan - missing AGENTS.md", MessageBoxButtons.OK, MessageBoxIcon.Warning); } catch { }
                return;
            }
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.WorkingDirectory = Path.GetDirectoryName(exe);
                psi.UseShellExecute = false;
                string planArgs = "--root \"" + planRoot.Replace("\"", "") + "\" --model " + model;
                if (context.Length > 0) planArgs += " --context " + context;
                if (effort.Length > 0) planArgs += " --effort " + effort;
                psi.Arguments = planArgs;
                ApplyGrokLaunchConfig(psi, model, context, effort);
                try { psi.EnvironmentVariables["PLAN_AGENT_ROOT"] = planRoot; } catch { }
                Process.Start(psi);
            }
            catch (Exception ex)
            {
                TrayLifecycle.Write("plan", "action", "start exe failed", "error", ex.Message);
                try { MessageBox.Show("Failed to start PlanAgent.exe:\r\n" + ex.Message, "Plan - start failed", MessageBoxButtons.OK, MessageBoxIcon.Warning); } catch { }
            }
        }

        void StartWorker(string mode, string agent)
        {
            StartWorker(mode, agent, null, "", "", "menu");
        }

        void StartWorker(string mode, string agent, IDictionary childEnv, string opencodeSlot)
        {
            StartWorker(mode, agent, childEnv, opencodeSlot, "", TipFormSeatTrigger(agent, opencodeSlot));
        }

        void StartWorker(string mode, string agent, IDictionary childEnv, string opencodeSlot, string cwdOverride)
        {
            StartWorker(mode, agent, childEnv, opencodeSlot, cwdOverride, TipFormSeatTrigger(agent, opencodeSlot, cwdOverride));
        }

        // FR #9346: TipForm click triggers stay on the manual allowlist of the shared empty-online guard.
        static string TipFormSeatTrigger(string agent, string opencodeSlot)
        {
            return TipFormSeatTrigger(agent, opencodeSlot, "");
        }

        static string TipFormSeatTrigger(string agent, string opencodeSlot, string cwdOverride)
        {
            if (!string.IsNullOrEmpty(cwdOverride) && string.Equals(cwdOverride, @"J:\", StringComparison.OrdinalIgnoreCase))
                return "jeeves-menu";
            string a = (agent ?? "").Trim().ToLowerInvariant();
            if (a == "grok") return "workers-grok";
            if (a == "cursor") return "workers-cursor";
            if (a == "opencode" || opencodeSlot == "free" || opencodeSlot == "paid") return "workers-opencode";
            if (a.Length == 0 || a == "auto") return "menu";
            return "menu";
        }

        void StartWorker(string mode, string agent, IDictionary childEnv, string opencodeSlot, string cwdOverride, string trigger)
        {
            ApplyEngineEnv();
            string err; string mid = machine.Length > 0 ? machine : Common.MachineId();
            // FR #8719 / BOB-23: Workers > Cursor — MarchHare fleet meter gate (not local box fuel).
            if (string.Equals(mode, "agent", StringComparison.OrdinalIgnoreCase)
                && string.Equals((agent ?? "").Trim(), "cursor", StringComparison.OrdinalIgnoreCase)
                && MarchHareCursorGate.IsExhausted(root))
            {
                try
                {
                    MessageBox.Show(
                        "MarchHare has no Cursor tokens remaining.\r\nNot starting a Cursor seat (fleet si@ntsa.uk meter).",
                        "Bobiverse — MarchHare Cursor tokens",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                }
                catch { }
                TrayLifecycle.Write("marchhare-cursor-gate", "remaining", "0", "action", "dialog-quit");
                return;
            }
            // FR #8733 / BOB-28: Workers > Open Code — dialog + quit when free and paid are both exhausted.
            if (string.Equals(mode, "agent", StringComparison.OrdinalIgnoreCase)
                && string.Equals((agent ?? "").Trim(), "opencode", StringComparison.OrdinalIgnoreCase)
                && OpenCodePaidExhaustedGate.ShouldQuit(root, Environment.GetEnvironmentVariable("BOB_OPENCODE_FUEL_FILE")))
            {
                try
                {
                    MessageBox.Show(
                        OpenCodePaidExhaustedGate.Body,
                        OpenCodePaidExhaustedGate.Title,
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Warning);
                }
                catch { }
                TrayLifecycle.Write("workers-opencode", "action", "dialog-quit", "reason", "paid-exhausted");
                return;
            }
            // FR #6429: childEnv carries BOB_OPENCODE_MODEL for one seat only (never tray process / tray-env.json).
            // FR #9346: TipForm clicks pass a manual trigger so empty-online.disabled does not block Si.
            int pid = WorkerLauncher.Launch(root, mode, mid, agent ?? "", childEnv, out err, cwdOverride ?? "", trigger ?? "menu");
            if (pid == 0 && err.Length > 0)
            {
                string shown = err;
                bool opencodeLaunch = (opencodeSlot == "free" || opencodeSlot == "paid")
                    || string.Equals(agent, "opencode", StringComparison.OrdinalIgnoreCase);
                bool modelUnavailable = opencodeLaunch && IsOpencodeModelUnavailableMessage(err);
                if (modelUnavailable)
                    shown = "OpenCode model unavailable (check region Global for paid V4 Pro, or that the model id exists). " + err;
                try { MessageBox.Show(shown, "Bobiverse", MessageBoxButtons.OK, err.StartsWith("start failed") || err.StartsWith("bob-worker.exe") || modelUnavailable ? MessageBoxIcon.Warning : MessageBoxIcon.Information); } catch { }
                return;
            }
            if (pid > 0 && (opencodeSlot == "free" || opencodeSlot == "paid") && childEnv != null && childEnv.Contains("BOB_OPENCODE_MODEL"))
                WorkerLauncher.RememberOpencodeSlotLaunch(opencodeSlot, pid, Convert.ToString(childEnv["BOB_OPENCODE_MODEL"]));
        }

        static bool IsOpencodeModelUnavailableMessage(string err)
        {
            if (string.IsNullOrEmpty(err)) return false;
            string e = err.ToLowerInvariant();
            // MRB #6432: do not match bare "region" (false positives on AWS region timeouts).
            return e.IndexOf("not available in your region", StringComparison.Ordinal) >= 0
                || e.IndexOf("unavailable in your region", StringComparison.Ordinal) >= 0
                || e.IndexOf("model unavailable", StringComparison.Ordinal) >= 0
                || e.IndexOf("model not found", StringComparison.Ordinal) >= 0
                || e.IndexOf("provider_model", StringComparison.Ordinal) >= 0;
        }


        // FR #6309 / #9264: seed Set/Select/Remove into a dropdown or About ContextMenuStrip.
        void SeedOpencodeKeyChoices(ToolStripMenuItem parent, bool record)
        {
            SeedOpencodeKeyChoices(parent.DropDownItems, record);
        }

        void SeedOpencodeKeyChoices(ToolStripItemCollection items, bool record)
        {
            items.Clear();
            ToolStripMenuItem set = new ToolStripMenuItem("Set key...");
            set.Click += delegate { SetOpencodeKeyInteractive(); };
            items.Add(set);
            if (record) MenuItems.Add("Set key...");
            string[] labels = OpencodeKeysStore.ListLabels(root);
            string selected = OpencodeKeysStore.ReadSelected(root);
            foreach (string lab in labels)
            {
                string mark = string.Equals(lab, selected, StringComparison.OrdinalIgnoreCase) ? " (selected)" : "";
                ToolStripMenuItem mi = new ToolStripMenuItem("Select " + lab + mark);
                string capture = lab;
                mi.Click += delegate { SelectOpencodeKey(capture); };
                items.Add(mi);
            }
            ToolStripMenuItem rem = new ToolStripMenuItem("Remove key...");
            rem.Click += delegate { RemoveOpencodeKeyInteractive(); };
            items.Add(rem);
            if (record) MenuItems.Add("Remove key...");
        }

        void SetOpencodeKeyInteractive()
        {
            using (OpencodeKeyDialog dlg = new OpencodeKeyDialog(""))
            {
                if (dlg.ShowDialog() != DialogResult.OK) return;
                string err;
                if (!OpencodeKeysStore.Write(root, dlg.LabelValue, dlg.KeyValue, true, out err))
                {
                    try { MessageBox.Show(err.Length > 0 ? err : "write failed", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Warning); } catch { }
                    return;
                }
                try { MessageBox.Show("Saved labelled OpenCode key '" + dlg.LabelValue + "' (selected).", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Information); } catch { }
            }
        }

        void SelectOpencodeKey(string label)
        {
            string err;
            if (!OpencodeKeysStore.Select(root, label, out err))
            {
                try { MessageBox.Show(err.Length > 0 ? err : "select failed", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Warning); } catch { }
                return;
            }
            try { MessageBox.Show("Selected OpenCode key '" + label + "'.", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Information); } catch { }
        }

        void RemoveOpencodeKeyInteractive()
        {
            string[] labels = OpencodeKeysStore.ListLabels(root);
            if (labels.Length == 0)
            {
                try { MessageBox.Show("No labelled OpenCode keys on this box.", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Information); } catch { }
                return;
            }
            string pick = labels[0];
            if (labels.Length > 1)
            {
                using (OpencodeKeyPickDialog dlg = new OpencodeKeyPickDialog(labels, OpencodeKeysStore.ReadSelected(root)))
                {
                    if (dlg.ShowDialog() != DialogResult.OK) return;
                    pick = dlg.LabelValue;
                }
            }
            else
            {
                DialogResult dr = DialogResult.Cancel;
                try { dr = MessageBox.Show("Remove OpenCode key '" + pick + "'?", "OpenCode keys", MessageBoxButtons.OKCancel, MessageBoxIcon.Warning); } catch { }
                if (dr != DialogResult.OK) return;
            }
            string err;
            if (!OpencodeKeysStore.Remove(root, pick, out err))
            {
                try { MessageBox.Show(err.Length > 0 ? err : "remove failed", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Warning); } catch { }
                return;
            }
            try { MessageBox.Show("Removed OpenCode key '" + pick + "'.", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Information); } catch { }
        }

        void OpenLog()
        {
            try
            {
                string p = Path.Combine(Environment.GetEnvironmentVariable("USERPROFILE") ?? "", ".grok\\long-running-background-tasks\\watch_bob_tray.log");
                if (File.Exists(p)) Process.Start("notepad.exe", "\"" + p + "\"");
            }
            catch { }
        }

        void Detached(string file, string args)
        {
            try { ProcessStartInfo psi = new ProcessStartInfo(file, args); psi.UseShellExecute = false; psi.CreateNoWindow = true; Process.Start(psi); } catch { }
        }

        void CloseWindows()
        {
            try { if (statusForm != null && !statusForm.IsDisposed) statusForm.Close(); } catch { }
            try { if (aboutForm != null && !aboutForm.IsDisposed) aboutForm.Close(); } catch { }
            try { if (weightsForm != null && !weightsForm.IsDisposed) weightsForm.Close(); } catch { }
        }

        // FR #9034: TipForm Exit is tray-only - dispose UI and ask the engine to leave; never stop ircBob.
        void ExitTray()
        {
            if (exiting) return;
            exiting = true;
            exitReason = "Exit";
            TrayLifecycle.Write("exit", "reason", "Exit", "via", "bob-tray-Exit", "ircBob", "left-running");
            TrayLifecycle.SuppressWatchdog("Exit");
            CloseWindows();
            notify.Visible = false;
            Command("exit");
            FinishAfterEngine(4000);
        }

        void Restart()
        {
            if (exiting) return;
            exiting = true;
            exitReason = "Restart";
            TrayLifecycle.Write("exit", "reason", "Restart", "via", "bob-tray-Restart");
            CloseWindows();
            notify.Visible = false;
            Command("restart");   // the engine logs out IRC, then runs Start-BobFleetTray -ForceNew -SkipServiceRestart
            // FR #5177: allow the 30s outbox drain + 10s IRC shutdown + command poll and bootstrap.
            FinishAfterEngine(60000);
        }

        void FinishAfterEngine(int waitMs)
        {
            flash.Stop(); poll.Stop(); watchdog.Stop();
            StopAliveTimer();
            StopDigestPoolsTimer();
            ThreadPoolWait(waitMs);
            ExitThread();
        }

        // FR #7510 / #7580: host-owned digest pool refresh (powershell -File); never requires the PS engine.
        // On digest fetch failure the helper keeps last rows and writes tray-digest-fetch-fail.json;
        // CrashHook.Report once per 30 min (ties FR #7505).
        // FR #9011: ThreadPool/timer only; Interlocked skip when a prior WaitForExit is still running.
        void RefreshDigestPools()
        {
            // While the pool dialog's websocket is up, this slower GET must not overwrite a newer frame.
            if (!DigestPoolLive.AllowSlowerPoll()) return;
            if (System.Threading.Interlocked.Exchange(ref digestPoolsBusy, 1) == 1) return;
            try
            {
                string script = Path.Combine(root, "tools\\Update-BobTrayDigestPools.ps1");
                if (!File.Exists(script))
                {
                    string alt = Path.Combine(root, "tray\\tools\\Update-BobTrayDigestPools.ps1");
                    if (File.Exists(alt)) script = alt;
                    else return;
                }
                int already = System.Threading.Interlocked.CompareExchange(ref digestPoolsPid, 0, 0);
                if (already > 0)
                {
                    try
                    {
                        Process prior = Process.GetProcessById(already);
                        if (prior != null && !prior.HasExited) return;
                    }
                    catch { }
                }
                string ps = Path.Combine(Environment.GetEnvironmentVariable("SystemRoot") ?? "C:\\Windows", "System32\\WindowsPowerShell\\v1.0\\powershell.exe");
                ProcessStartInfo psi = new ProcessStartInfo(ps, "-NoProfile -ExecutionPolicy Bypass -File \"" + script + "\" -Root \"" + root + "\"");
                psi.UseShellExecute = false; psi.CreateNoWindow = true; psi.WorkingDirectory = root;
                using (Process p = Process.Start(psi))
                {
                    if (p != null)
                    {
                        System.Threading.Interlocked.Exchange(ref digestPoolsPid, p.Id);
                        // FR #8971: 15s hard cap. A slow digest must not stall the tray or stack children.
                        if (!p.WaitForExit(15000))
                        {
                            try { p.Kill(); } catch { }
                            try
                            {
                                ProcessStartInfo kill = new ProcessStartInfo("taskkill.exe", "/T /F /PID " + p.Id);
                                kill.CreateNoWindow = true; kill.UseShellExecute = false;
                                using (Process killer = Process.Start(kill))
                                {
                                    if (killer != null) killer.WaitForExit(3000);
                                }
                            }
                            catch { }
                        }
                        System.Threading.Interlocked.Exchange(ref digestPoolsPid, 0);
                    }
                }
                MaybeReportDigestFetchFail();
            }
            catch { }
            finally { System.Threading.Interlocked.Exchange(ref digestPoolsBusy, 0); }
        }

        void MaybeReportDigestFetchFail()
        {
            try
            {
                string failPath = Path.Combine(runDir, "tray-digest-fetch-fail.json");
                string poolsPath = Path.Combine(runDir, "tray-digest-pools.json");
                bool failed = File.Exists(failPath);
                if (!failed && File.Exists(poolsPath))
                {
                    try
                    {
                        string raw = File.ReadAllText(poolsPath);
                        if (raw.IndexOf("\"digest_ok\":false", StringComparison.OrdinalIgnoreCase) >= 0
                            || raw.IndexOf("\"digest_ok\": false", StringComparison.OrdinalIgnoreCase) >= 0)
                            failed = true;
                    }
                    catch { }
                }
                if (!failed) return;
                if ((DateTime.UtcNow - lastDigestFetchFailReportUtc).TotalMinutes < 30) return;
                lastDigestFetchFailReportUtc = DateTime.UtcNow;
                string detail = "digest-fetch-failed";
                try
                {
                    if (File.Exists(failPath))
                    {
                        string fr = File.ReadAllText(failPath);
                        if (fr.Length > 180) fr = fr.Substring(0, 180);
                        detail = "digest-fetch-failed " + fr.Replace("\r", " ").Replace("\n", " ");
                    }
                }
                catch { }
                CrashHook.Report("bob-tray", new InvalidOperationException(detail));
                TrayLifecycle.Write("digest-fetch-failed");
            }
            catch { }
        }

        void StopDigestPoolsTimer()
        {
            try { if (digestPoolsTimer != null) { digestPoolsTimer.Dispose(); digestPoolsTimer = null; } } catch { }
        }

        void ThreadPoolWait(int ms)
        {
            DateTime end = DateTime.Now.AddMilliseconds(ms);
            while (DateTime.Now < end)
            {
                try { if (engine == null || engine.HasExited) return; } catch { return; }
                System.Threading.Thread.Sleep(100);
            }
            try { if (engine != null && !engine.HasExited) engine.Kill(); } catch { }
        }

        // FR #2697: Threading.Timer callback — never shares the WinForms message pump with the PS engine poll.
        // FR #5145 / #5346: FileShare.ReadWrite|Delete + OpenOrCreate — PS trayAliveTimer may write the same path.
        // Sharing miss is not a crash; next timer tick retries (no intake).
        void WriteTrayAlive()
        {
            try
            {
                // FR #5346
                Directory.CreateDirectory(aliveDir);
                string tick = EngineAliveStamp.ReadStampIso(aliveDir);
                string line = DateTime.UtcNow.ToString("o") + " pid=" + Process.GetCurrentProcess().Id;
                if (tick.Length > 0) line += " engine_last_tick=" + tick;
                byte[] bytes = Encoding.ASCII.GetBytes(line);
                for (int attempt = 0; attempt < 12; attempt++)
                {
                    try
                    {
                        using (FileStream fs = new FileStream(
                            aliveFile, FileMode.OpenOrCreate, FileAccess.Write,
                            FileShare.ReadWrite | FileShare.Delete))
                        {
                            fs.SetLength(0);
                            fs.Write(bytes, 0, bytes.Length);
                            fs.Flush();
                        }
                        return;
                    }
                    catch (IOException)
                    {
                        if (attempt >= 11) return;
                        System.Threading.Thread.Sleep(40 * (attempt + 1));
                    }
                }
            }
            catch { }
        }

        void StopAliveTimer()
        {
            try { if (aliveTimer != null) { aliveTimer.Dispose(); aliveTimer = null; } } catch { }
            try { if (File.Exists(aliveFile)) File.Delete(aliveFile); } catch { }
        }

        protected override void ExitThreadCore()
        {
            StopAliveTimer();
            StopDigestPoolsTimer();
            try { notify.Visible = false; notify.Dispose(); } catch { }
            base.ExitThreadCore();
        }
    }


    // FR #4136: engine.alive written by the PS engine after each startworker queue tick.
    internal static class EngineAliveStamp
    {
        public const double MaxAgeSeconds = 120;   // ~3x 30s refresh; watchdog ticks every 15s
        // FR #7508 / FR #7564: cold-start grace == MaxAgeSeconds so a busy machine can write its
        // first engine.alive heartbeat before HealEngine judges missing/leftover stamps stale.
        public const double ColdStartGraceSeconds = MaxAgeSeconds;
        public const string FileName = "engine.alive";

        public static string PathFor(string startworkerDir)
        {
            return Path.Combine(startworkerDir ?? "", FileName);
        }

        public static string ReadStampIso(string startworkerDir)
        {
            try
            {
                string p = PathFor(startworkerDir);
                if (!File.Exists(p)) return "";
                string raw = (File.ReadAllText(p, Encoding.ASCII) ?? "").Trim();
                if (raw.Length == 0) return File.GetLastWriteTimeUtc(p).ToString("o");
                // first token is ISO timestamp
                int sp = raw.IndexOf(' ');
                return sp > 0 ? raw.Substring(0, sp) : raw;
            }
            catch { return ""; }
        }

        /// <summary>True when the engine process should be killed and restarted for a stale/missing stamp.</summary>
        public static bool IsStale(string startworkerDir, DateTime utcNow, double maxAgeS, DateTime engineStartedUtc, out double ageSeconds)
        {
            ageSeconds = -1;
            if (maxAgeS <= 0) maxAgeS = MaxAgeSeconds;
            string p = PathFor(startworkerDir);
            try
            {
                if (File.Exists(p))
                {
                    DateTime m = File.GetLastWriteTimeUtc(p);
                    // FR #4317: a stamp older than this engine start is a leftover (prior instance or
                    // PS without the writer). Treating it as live age caused HealEngine kill storms
                    // every storm-window reset (~5 min) while the stamp stayed frozen.
                    // FR #7508 / #7564: within ColdStartGraceSeconds (== MaxAgeSeconds) ignore leftover;
                    // after grace treat as stale so a never-writing engine is retried once.
                    if (engineStartedUtc != DateTime.MinValue && m < engineStartedUtc)
                    {
                        ageSeconds = (utcNow - engineStartedUtc).TotalSeconds;
                        return ageSeconds > ColdStartGraceSeconds;
                    }
                    ageSeconds = (utcNow - m).TotalSeconds;
                    return ageSeconds > maxAgeS;
                }
            }
            catch { }
            // No stamp yet: grace until cold-start window elapses (FR #7564: == MaxAgeSeconds), then stale.
            if (engineStartedUtc == DateTime.MinValue) return false;
            ageSeconds = (utcNow - engineStartedUtc).TotalSeconds;
            return ageSeconds > ColdStartGraceSeconds;
        }
    }

    // FR #5111: host-side verbs in tray-cmd.txt (engine must leave these lines).
    // FR #9522: engine.wake (run/startworker) is a second ReloadEngine trigger beside tray-cmd reload.
    internal static class TrayHostCmd
    {
        public const double WakeMaxAgeSeconds = 600;

        public static bool TakeReload(string cmdFile)
        {
            if (string.IsNullOrEmpty(cmdFile) || !File.Exists(cmdFile)) return false;
            string[] lines;
            try { lines = File.ReadAllLines(cmdFile); }
            catch { return false; }
            List<string> keep = new List<string>();
            bool took = false;
            foreach (string raw in lines)
            {
                string cmd = (raw ?? "").Trim().ToLowerInvariant();
                if (cmd == "reload") took = true;
                else if (cmd.Length > 0) keep.Add(raw);
            }
            try
            {
                if (keep.Count == 0) File.Delete(cmdFile);
                else File.WriteAllLines(cmdFile, keep.ToArray());
            }
            catch { }
            return took;
        }

        // FR #9522: ear wrote engine.wake after engine_stale; TipForm host reloads engine and deletes the stamp.
        public static bool TakeWake(string wakeFile)
        {
            if (string.IsNullOrEmpty(wakeFile) || !File.Exists(wakeFile)) return false;
            try
            {
                DateTime m = File.GetLastWriteTimeUtc(wakeFile);
                double age = (DateTime.UtcNow - m).TotalSeconds;
                if (age < 0) age = 0;
                if (age > WakeMaxAgeSeconds)
                {
                    try { File.Delete(wakeFile); } catch { }
                    return false;
                }
                File.Delete(wakeFile);
                return true;
            }
            catch { return false; }
        }
    }

    internal static class TrayProgram
    {
        [STAThread]
        static int Main(string[] args)
        {
            CrashHook.Install("bob-tray");
            string root = Common.Root(args);
            string machine = Common.Arg(args, "--machine");
            if (machine.Length == 0) machine = (Environment.GetEnvironmentVariable("BOB_MACHINE_ID") ?? "").Trim();
            if (machine.Length == 0) machine = Common.MachineId();
            // FR #11416: headless NotifyIcon pixel dump for pack gate (no UI).
            string dumpNotifyIcon = Common.Arg(args, "--dump-notify-icon");
            if (dumpNotifyIcon.Length > 0)
            {
                int iconSize = 16;
                string szArg = Common.Arg(args, "--dump-notify-icon-size");
                int parsed;
                if (szArg.Length > 0 && int.TryParse(szArg, out parsed) && parsed > 0) iconSize = parsed;
                TrayVendorIcon.WritePixelBytes(root, dumpNotifyIcon, iconSize);
                return 0;
            }
            // Headless helpers (tests / support): no icon, no lock.
            string dumpState = Common.Arg(args, "--dump-state");
            if (dumpState.Length > 0)
            {
                TrayState s = TrayState.Parse(File.ReadAllText(dumpState, Encoding.UTF8));
                File.WriteAllText(Common.Arg(args, "--text-out"), "tip=" + s.Tip(false) + "\r\ntip_acked=" + s.Tip(true) + "\r\nattention=" + s.Attention + "\r\nseq=" + s.AttentionSeq + "\r\npulse=" + s.Pulse + "\r\nalert=" + s.Alert + "\r\n", new UTF8Encoding(false));
                return 0;
            }
            // FR #4136: headless stamp eval for tests (no icon / no engine).
            // FR #5111: headless consume of reload lines (no icon / no engine / no ircBob).
            if (Common.Flag(args, "--consume-reload"))
            {
                string cmdPath = Path.Combine(root, "run", "tray-cmd.txt");
                bool took = TrayHostCmd.TakeReload(cmdPath);
                string tout = Common.Arg(args, "--text-out");
                string body = "reload=" + (took ? "1" : "0") + " host=" + Process.GetCurrentProcess().Id + " service=0 seats_untouched=1\r\n";
                if (tout.Length > 0) File.WriteAllText(tout, body, new UTF8Encoding(false));
                else Console.Write(body);
                return 0;
            }
            // FR #9522: headless consume of engine.wake (TipForm ReloadEngine path without icon).
            if (Common.Flag(args, "--consume-wake"))
            {
                string wakePath = Path.Combine(root, "run", "startworker", "engine.wake");
                bool took = TrayHostCmd.TakeWake(wakePath);
                string tout = Common.Arg(args, "--text-out");
                string body = "wake=" + (took ? "1" : "0") + " host=" + Process.GetCurrentProcess().Id + " seats_untouched=1\r\n";
                if (tout.Length > 0) File.WriteAllText(tout, body, new UTF8Encoding(false));
                else Console.Write(body);
                return 0;
            }
            if (Common.Flag(args, "--watchdog-eval"))
            {
                string swDir = Path.Combine(root, "run", "startworker");
                double age;
                DateTime started = DateTime.UtcNow.AddSeconds(-EngineAliveStamp.MaxAgeSeconds - 1);
                string startedArg = Common.Arg(args, "--engine-started-ago-s");
                if (startedArg.Length > 0)
                {
                    double ago;
                    if (double.TryParse(startedArg, out ago)) started = DateTime.UtcNow.AddSeconds(-ago);
                }
                bool stale = EngineAliveStamp.IsStale(swDir, DateTime.UtcNow, EngineAliveStamp.MaxAgeSeconds, started, out age);
                string tout = Common.Arg(args, "--text-out");
                string body = "stale=" + (stale ? "1" : "0") + " age=" + age.ToString("0.0") + " max=" + EngineAliveStamp.MaxAgeSeconds.ToString("0") + "\r\n";
                if (tout.Length > 0) File.WriteAllText(tout, body, new UTF8Encoding(false));
                else Console.Write(body);
                return stale ? 2 : 0;
            }
            // FR #7676: leftover tray-status.json must not look stale during the start grace.
            if (Common.Flag(args, "--status-age-eval"))
            {
                string snap = Path.Combine(root, "run", "tray-status.json");
                DateTime started = DateTime.UtcNow;
                string startedArg = Common.Arg(args, "--engine-started-ago-s");
                double ago;
                if (startedArg.Length > 0 && double.TryParse(startedArg, out ago))
                    started = DateTime.UtcNow.AddSeconds(-ago);
                bool statusStale = TrayStatusAge.IsStale(snap, started, TrayEngineFailure.StatusStaleSeconds);
                string tout = Common.Arg(args, "--text-out");
                string body = "statusStale=" + (statusStale ? "1" : "0") + " max=" + TrayEngineFailure.StatusStaleSeconds.ToString("0") + "\r\n";
                if (tout.Length > 0) File.WriteAllText(tout, body, new UTF8Encoding(false));
                else Console.Write(body);
                return statusStale ? 2 : 0;
            }
            // FR #9280: headless status-writer watchdog eval (starting-stuck / status-vs-alive).
            // Local name writerEvalReason avoids CS0136 with Main's process-exit `reason` below.
            if (Common.Flag(args, "--status-writer-eval"))
            {
                string snap = Path.Combine(root, "run", "tray-status.json");
                string alive = Path.Combine(root, "run", "startworker", "tray.alive");
                DateTime started = DateTime.UtcNow;
                string startedArg = Common.Arg(args, "--engine-started-ago-s");
                double ago;
                if (startedArg.Length > 0 && double.TryParse(startedArg, out ago))
                    started = DateTime.UtcNow.AddSeconds(-ago);
                string writerEvalReason = TrayStatusWriterWatch.EvaluateReason(
                    snap, alive, started, DateTime.UtcNow, TrayEngineFailure.StatusStaleSeconds);
                string tout = Common.Arg(args, "--text-out");
                string body = "reason=" + (writerEvalReason.Length > 0 ? writerEvalReason : "ok") + "\r\n";
                if (tout.Length > 0) File.WriteAllText(tout, body, new UTF8Encoding(false));
                else Console.Write(body);
                return writerEvalReason.Length > 0 ? 2 : 0;
            }
            if (Common.Flag(args, "--seats")) { File.WriteAllText(Common.Arg(args, "--text-out"), WorkerLauncher.Seats().ToString() + "\r\n" + WorkerLauncher.CapRefusal(), new UTF8Encoding(false)); return 0; }
            // FR #3180: headless watchdog harness — N ticks must launch 0 seats (manual-only).
            string ticksArg = Common.Arg(args, "--watchdog-ticks");
            if (ticksArg.Length > 0)
            {
                int ticks;
                if (!int.TryParse(ticksArg, out ticks) || ticks < 0) ticks = 0;
                int before = WorkerLauncher.LaunchCalls;
                TrayContext harness = new TrayContext(root, machine, true, args);
                for (int i = 0; i < ticks; i++) harness.Watchdog();
                string textOut = Common.Arg(args, "--text-out");
                string report = "seats=" + WorkerLauncher.Seats() + "\r\nlaunches=" + (WorkerLauncher.LaunchCalls - before) + "\r\nticks=" + ticks + "\r\n";
                if (textOut.Length > 0) File.WriteAllText(textOut, report, new UTF8Encoding(false));
                else Console.Out.Write(report);
                return 0;
            }
            // FR #6309: headless OpenCode key store helpers (tests; never print key material).
            if (Common.Flag(args, "--opencode-key-write") || Common.Flag(args, "--opencode-key-select") || Common.Flag(args, "--opencode-key-remove"))
            {
                string label = Common.Arg(args, "--label");
                string keyFile = Common.Arg(args, "--key-file");
                string err = "";
                bool ok = false;
                string op = "";
                if (Common.Flag(args, "--opencode-key-write"))
                {
                    op = "write";
                    string key = "";
                    if (keyFile.Length > 0 && File.Exists(keyFile))
                        key = (File.ReadAllText(keyFile, Encoding.UTF8) ?? "").Trim();
                    ok = OpencodeKeysStore.Write(root, label, key, true, out err);
                }
                else if (Common.Flag(args, "--opencode-key-select"))
                {
                    op = "select";
                    ok = OpencodeKeysStore.Select(root, label, out err);
                }
                else
                {
                    op = "remove";
                    ok = OpencodeKeysStore.Remove(root, label, out err);
                }
                string body = (ok ? "ok=" + op : "err=" + op) + " label=" + label + (err.Length > 0 ? " detail=" + err : "") + "\r\n";
                string tout = Common.Arg(args, "--text-out");
                if (tout.Length > 0) File.WriteAllText(tout, body, new UTF8Encoding(false));
                else Console.Write(body);
                return ok ? 0 : 2;
            }
            // FR #8695 / BOB-53: headless Priority MCP configure (no dialog).
            string priorityMcpOut = Common.Arg(args, "--priority-mcp-configure");
            if (priorityMcpOut.Length > 0)
            {
                PriorityMcp.Configure(root, priorityMcpOut, false);
                return 0;
            }
            bool timing = Common.Arg(args, "--timing-out").Length > 0;
            string dumpMenu = Common.Arg(args, "--dump-menu");
            // FR #8715 / BOB-12: exit-before-UI column dump for S1 tests.
            // FR #8717 / BOB-24: exit-before-UI path of the Workers > Cursor favicon.
            string dumpFav = Common.Arg(args, "--dump-worker-favicon");
            if (dumpFav.Length > 0)
            {
                File.WriteAllText(dumpFav, TrayContext.WorkerFaviconPath(root, "cursor") + "\r\n", new UTF8Encoding(false));
                return 0;
            }
            string dumpWeightsCols = Common.Arg(args, "--dump-weights-columns");
            if (dumpWeightsCols.Length > 0)
            {
                File.WriteAllText(dumpWeightsCols, WeightsForm.DumpColumnHeaders(), new UTF8Encoding(false));
                return 0;
            }
            // FR #9266 / BOB-TRAY-UI-06: exit-before-UI Refresh models control evidence.
            string dumpWeightsRefresh = Common.Arg(args, "--dump-weights-refresh");
            if (dumpWeightsRefresh.Length > 0)
            {
                File.WriteAllText(dumpWeightsRefresh, WeightsForm.DumpRefreshButton(), new UTF8Encoding(false));
                return 0;
            }
            // FR #9589: headless local CLI discover (fake BOB_*_EXE for tests).
            string dumpWeightsDiscover = Common.Arg(args, "--dump-weights-discover");
            if (dumpWeightsDiscover.Length > 0)
            {
                BobModelsDiscoverResult disc = BobModelsClient.DiscoverLocalModels();
                File.WriteAllText(dumpWeightsDiscover, WeightsForm.DumpDiscoverSummary(disc), new UTF8Encoding(false));
                int total = disc != null ? disc.TotalCount : 0;
                TrayLifecycle.Write(
                    "weights_refresh_discover",
                    "total", total.ToString(),
                    "grok", disc != null && disc.Reasons.ContainsKey("grok") ? disc.Reasons["grok"] : "",
                    "cursor", disc != null && disc.Reasons.ContainsKey("cursor") ? disc.Reasons["cursor"] : "",
                    "opencode", disc != null && disc.Reasons.ContainsKey("opencode") ? disc.Reasons["opencode"] : "");
                return total > 0 ? 0 : 2;
            }
            // FR #8716 / BOB-14: dump webhook ``clis`` allow-list (valid-only dropdown evidence).
            string dumpWeightsValid = Common.Arg(args, "--dump-weights-valid");
            if (dumpWeightsValid.Length > 0)
            {
                BobModelsResult catalog = BobModelsClient.Get(root);
                Dictionary<string, List<BobModelsComboRow>> clis =
                    catalog != null ? catalog.Clis : null;
                File.WriteAllText(dumpWeightsValid, WeightsForm.DumpValidOptions(clis), new UTF8Encoding(false));
                TrayLifecycle.Write(
                    "weights_valid_dump",
                    "host", catalog != null ? (catalog.UrlHost ?? "") : "",
                    "status", catalog != null ? catalog.Status.ToString() : "0",
                    "clis", clis != null ? clis.Count.ToString() : "0",
                    "ok", catalog != null && catalog.Ok ? "1" : "0");
                return catalog != null && catalog.Ok && clis != null && clis.Count > 0 ? 0 : 2;
            }
            // FR #8714 / BOB-13: headless Weights GET/PUT against /bob/v1/models (exit before UI).
            string weightsGetOut = Common.Arg(args, "--weights-get");
            if (weightsGetOut.Length > 0)
            {
                BobModelsResult got = BobModelsClient.Get(root);
                File.WriteAllText(weightsGetOut, BobModelsClient.ResultToJson(got), new UTF8Encoding(false));
                TrayLifecycle.Write(
                    "weights_get",
                    "host", got != null ? (got.UrlHost ?? "") : "",
                    "status", got != null ? got.Status.ToString() : "0",
                    "rows", got != null && got.Rows != null ? got.Rows.Count.ToString() : "0",
                    "bodyHash", got != null ? (got.BodyHash ?? "") : "",
                    "ok", got != null && got.Ok ? "1" : "0");
                return got != null && got.Ok ? 0 : 2;
            }
            string weightsSaveIn = Common.Arg(args, "--weights-save");
            if (weightsSaveIn.Length > 0)
            {
                string outPath = Common.Arg(args, "--text-out");
                if (outPath.Length == 0) outPath = weightsSaveIn + ".result.json";
                if (!File.Exists(weightsSaveIn))
                {
                    File.WriteAllText(outPath, "{\"ok\":false,\"error\":\"missing input\"}", new UTF8Encoding(false));
                    return 2;
                }
                string inText = File.ReadAllText(weightsSaveIn, Encoding.UTF8);
                if (inText.Length > 0 && inText[0] == '\uFEFF') inText = inText.Substring(1);
                List<Dictionary<string, string>> rows = BobModelsClient.ParseAgents(inText);
                BobModelsResult put = BobModelsClient.Save(root, rows);
                File.WriteAllText(outPath, BobModelsClient.ResultToJson(put), new UTF8Encoding(false));
                TrayLifecycle.Write(
                    "weights_save",
                    "method", put != null ? (put.Method ?? "PUT") : "PUT",
                    "status", put != null ? put.Status.ToString() : "0",
                    "bodyHash", put != null ? (put.BodyHash ?? "") : "",
                    "ok", put != null && put.Ok ? "1" : "0");
                if (put != null && put.Ok)
                {
                    BobModelsResult again = BobModelsClient.Get(root);
                    bool match = again != null && again.Ok && BobModelsClient.RowsMatch(rows, again.Rows);
                    TrayLifecycle.Write("weights_reload_match", "match", match ? "true" : "false");
                }
                return put != null && put.Ok ? 0 : 2;
            }
            // FR #8719 / BOB-23: headless MarchHare Cursor gate probe (exit before UI).
            string marchhareGateOut = Common.Arg(args, "--check-marchhare-cursor-gate");
            if (marchhareGateOut.Length > 0)
            {
                bool exhausted = MarchHareCursorGate.IsExhausted(root);
                File.WriteAllText(marchhareGateOut, MarchHareCursorGate.DumpStatusJson(root), new UTF8Encoding(false));
                return exhausted ? 2 : 0;
            }
            // FR #8733 / BOB-28: headless free+paid exhausted check (fixture free=0 paid=0).
            string ocPaidGateOut = Common.Arg(args, "--check-opencode-paid-exhausted");
            if (ocPaidGateOut.Length > 0)
            {
                string fuelEnv = Environment.GetEnvironmentVariable("BOB_OPENCODE_FUEL_FILE");
                bool exhausted = OpenCodePaidExhaustedGate.ShouldQuit(root, fuelEnv);
                File.WriteAllText(ocPaidGateOut, OpenCodePaidExhaustedGate.DumpStatusJson(root, fuelEnv), new UTF8Encoding(false));
                return exhausted ? 2 : 0;
            }
            // FR #2585: second instance must log already-running (never unexpected) and must not tray-up.
            if (!timing && dumpMenu.Length == 0 && !Common.Single(Common.TrayMutexKey(root), ""))
            {
                TrayLifecycle.Write("process-exit", "reason", "already-running", "via", "bob-tray.exe", "machine", machine);
                return 0;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Environment.SetEnvironmentVariable("BOB_MACHINE_ID", machine);
            Environment.SetEnvironmentVariable("BOB_AI_ROOT", Environment.GetEnvironmentVariable("BOB_AI_ROOT") ?? (string.Equals(Path.GetFileName(root.TrimEnd('\\')), "bob", StringComparison.OrdinalIgnoreCase) ? Path.GetDirectoryName(root.TrimEnd('\\')) : ""));
            TrayContext ctx = new TrayContext(root, machine, Common.Flag(args, "--no-engine") || timing || dumpMenu.Length > 0, args);
            // FR #8706: dump real tree paths (Exit > Restart), not the flat MenuItems recording.
            if (dumpMenu.Length > 0) { File.WriteAllText(dumpMenu, string.Join("\r\n", ctx.DumpMenuTree().ToArray()), new UTF8Encoding(false)); return 0; }
            TrayLifecycle.Write("tray-up", "via", "bob-tray.exe", "machine", machine);
            Application.Run(ctx);
            string reason = string.IsNullOrEmpty(ctx.ExitReason) ? "unexpected" : ctx.ExitReason;
            TrayLifecycle.Write("process-exit", "reason", reason, "via", "bob-tray.exe");
            return 0;
        }
    }


    // FR #6309: labelled OpenCode Go keys under config\opencode-keys (SYSTEM+Administrators ACL).
    internal static class OpencodeKeysStore
    {
        static readonly Regex LabelRe = new Regex(@"^[A-Za-z0-9][A-Za-z0-9._@+-]{0,63}$", RegexOptions.CultureInvariant);

        public static string KeysDir(string root)
        {
            return Path.Combine(root ?? "", "config", "opencode-keys");
        }

        public static bool ValidLabel(string label)
        {
            return !string.IsNullOrEmpty(label) && LabelRe.IsMatch(label);
        }

        public static string[] ListLabels(string root)
        {
            // Optional menu must not take down TipForm start (UnauthorizedAccess / IO).
            try
            {
                string dir = KeysDir(root);
                if (!Directory.Exists(dir)) return new string[0];
                List<string> labs = new List<string>();
                foreach (string f in Directory.GetFiles(dir, "*.apikey"))
                {
                    string name = Path.GetFileNameWithoutExtension(f) ?? "";
                    if (ValidLabel(name)) labs.Add(name);
                }
                labs.Sort(StringComparer.OrdinalIgnoreCase);
                return labs.ToArray();
            }
            catch
            {
                return new string[0];
            }
        }

        public static string ReadSelected(string root)
        {
            try
            {
                string p = Path.Combine(KeysDir(root), "selected.txt");
                if (!File.Exists(p)) return "";
                return (File.ReadAllText(p, Encoding.UTF8) ?? "").Trim();
            }
            catch { return ""; }
        }

        public static bool Write(string root, string label, string key, bool select, out string err)
        {
            err = "";
            if (!ValidLabel(label)) { err = "invalid label"; return false; }
            if (string.IsNullOrEmpty(key) || key.Trim().Length == 0) { err = "empty key"; return false; }
            key = key.Trim();
            try
            {
                string dir = KeysDir(root);
                Directory.CreateDirectory(dir);
                string dest = Path.Combine(dir, label + ".apikey");
                File.WriteAllText(dest, key, new UTF8Encoding(false));
                key = null;
                TightenAcl(dest);
                if (select)
                {
                    string sel = Path.Combine(dir, "selected.txt");
                    File.WriteAllText(sel, label + "\n", new UTF8Encoding(false));
                    TightenAcl(sel);
                }
                TightenAcl(dir);
                return true;
            }
            catch (Exception ex) { err = ex.GetType().Name; return false; }
        }

        public static bool Select(string root, string label, out string err)
        {
            err = "";
            if (!ValidLabel(label)) { err = "invalid label"; return false; }
            string dest = Path.Combine(KeysDir(root), label + ".apikey");
            if (!File.Exists(dest)) { err = "missing label"; return false; }
            try
            {
                string dir = KeysDir(root);
                Directory.CreateDirectory(dir);
                string sel = Path.Combine(dir, "selected.txt");
                File.WriteAllText(sel, label + "\n", new UTF8Encoding(false));
                TightenAcl(sel);
                return true;
            }
            catch (Exception ex) { err = ex.GetType().Name; return false; }
        }

        public static bool Remove(string root, string label, out string err)
        {
            err = "";
            if (!ValidLabel(label)) { err = "invalid label"; return false; }
            try
            {
                string dir = KeysDir(root);
                string dest = Path.Combine(dir, label + ".apikey");
                if (File.Exists(dest)) File.Delete(dest);
                string selected = ReadSelected(root);
                if (string.Equals(selected, label, StringComparison.OrdinalIgnoreCase))
                {
                    string[] left = ListLabels(root);
                    string selPath = Path.Combine(dir, "selected.txt");
                    if (left.Length == 0)
                    {
                        if (File.Exists(selPath)) File.Delete(selPath);
                    }
                    else
                    {
                        File.WriteAllText(selPath, left[0] + "\n", new UTF8Encoding(false));
                        TightenAcl(selPath);
                    }
                }
                return true;
            }
            catch (Exception ex) { err = ex.GetType().Name; return false; }
        }

        static void TightenAcl(string path)
        {
            try
            {
                // SYSTEM + Administrators + current user (UAC-filtered admins still need explicit grant).
                string me = Environment.UserDomainName + "\\" + Environment.UserName;
                string args = string.Format("\"{0}\" /inheritance:r /grant:r \"NT AUTHORITY\\SYSTEM:(F)\" \"BUILTIN\\Administrators:(F)\" \"{1}\":(F)", path, me);
                ProcessStartInfo psi = new ProcessStartInfo(
                    Path.Combine(Environment.GetEnvironmentVariable("SystemRoot") ?? "C:\\Windows", "System32\\icacls.exe"),
                    args);
                psi.UseShellExecute = false; psi.CreateNoWindow = true;
                using (Process p = Process.Start(psi))
                {
                    if (p != null) p.WaitForExit(15000);
                }
            }
            catch { }
        }
    }

    internal class OpencodeKeyDialog : Form
    {
        readonly TextBox labelBox;
        readonly TextBox keyBox;
        public string LabelValue { get { return (labelBox.Text ?? "").Trim(); } }
        public string KeyValue { get { return keyBox.Text ?? ""; } }

        public OpencodeKeyDialog(string initialLabel)
        {
            Text = "OpenCode Go API key";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(420, 160);
            MaximizeBox = false; MinimizeBox = false; ShowInTaskbar = false;
            Font = new Font("Segoe UI", 9f);
            Label l1 = new Label(); l1.Text = "Label"; l1.Location = new Point(16, 18); l1.AutoSize = true;
            labelBox = new TextBox(); labelBox.Location = new Point(100, 14); labelBox.Width = 290; labelBox.Text = initialLabel ?? "";
            Label l2 = new Label(); l2.Text = "API key"; l2.Location = new Point(16, 54); l2.AutoSize = true;
            keyBox = new TextBox(); keyBox.Location = new Point(100, 50); keyBox.Width = 290; keyBox.PasswordChar = '*'; keyBox.UseSystemPasswordChar = true;
            Button ok = new Button(); ok.Text = "Save"; ok.Location = new Point(220, 100); ok.DialogResult = DialogResult.None;
            Button cancel = new Button(); cancel.Text = "Cancel"; cancel.Location = new Point(310, 100); cancel.DialogResult = DialogResult.Cancel;
            ok.Click += delegate
            {
                if (!OpencodeKeysStore.ValidLabel(LabelValue))
                {
                    MessageBox.Show(this, "Label must be 1-64 chars: letter/digit then . _ @ + -", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                if ((KeyValue ?? "").Trim().Length == 0)
                {
                    MessageBox.Show(this, "Key is required.", "OpenCode keys", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                    return;
                }
                DialogResult = DialogResult.OK;
                Close();
            };
            Controls.AddRange(new Control[] { l1, labelBox, l2, keyBox, ok, cancel });
            AcceptButton = ok; CancelButton = cancel;
        }
    }

    internal class OpencodeKeyPickDialog : Form
    {
        readonly ComboBox box;
        public string LabelValue { get { return (box.SelectedItem == null ? "" : Convert.ToString(box.SelectedItem)) ?? ""; } }

        public OpencodeKeyPickDialog(string[] labels, string selected)
        {
            Text = "Remove OpenCode key";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(360, 120);
            MaximizeBox = false; MinimizeBox = false; ShowInTaskbar = false;
            Font = new Font("Segoe UI", 9f);
            Label l = new Label(); l.Text = "Label to remove"; l.Location = new Point(16, 18); l.AutoSize = true;
            box = new ComboBox(); box.DropDownStyle = ComboBoxStyle.DropDownList; box.Location = new Point(16, 42); box.Width = 320;
            foreach (string lab in labels) box.Items.Add(lab);
            if (!string.IsNullOrEmpty(selected) && box.Items.Contains(selected)) box.SelectedItem = selected;
            else if (box.Items.Count > 0) box.SelectedIndex = 0;
            Button ok = new Button(); ok.Text = "Remove"; ok.Location = new Point(160, 78); ok.DialogResult = DialogResult.OK;
            Button cancel = new Button(); cancel.Text = "Cancel"; cancel.Location = new Point(250, 78); cancel.DialogResult = DialogResult.Cancel;
            Controls.AddRange(new Control[] { l, box, ok, cancel });
            AcceptButton = ok; CancelButton = cancel;
        }
    }


    // FR #7505: tray-status.json age (2 minutes) for exception reporting + heal.
    internal static class TrayStatusAge
    {
        public static bool IsStale(string snapFile, DateTime engineStartedUtc, double staleSeconds)
        {
            try
            {
                if (string.IsNullOrEmpty(snapFile) || !File.Exists(snapFile))
                {
                    if (engineStartedUtc == DateTime.MinValue) return false;
                    return (DateTime.UtcNow - engineStartedUtc).TotalSeconds >= staleSeconds;
                }
                DateTime written = File.GetLastWriteTimeUtc(snapFile);
                // FR #7676: a tray-status.json from before this engine start is a leftover.
                // Treating it as live age killed a heartbeating engine (alive age 14.8s, max 120)
                // on every watchdog tick and filed engine-restart-storm.
                if (engineStartedUtc != DateTime.MinValue && written < engineStartedUtc)
                    return (DateTime.UtcNow - engineStartedUtc).TotalSeconds >= staleSeconds;
                double age = (DateTime.UtcNow - written).TotalSeconds;
                return age >= staleSeconds;
            }
            catch { return false; }
        }

        // FR #9280: read short/title from tray-status.json (startup seed uses short=starting).
        public static string ReadShortOrTitle(string snapFile)
        {
            try
            {
                if (string.IsNullOrEmpty(snapFile) || !File.Exists(snapFile)) return "";
                string json;
                using (FileStream fs = new FileStream(snapFile, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                using (StreamReader sr = new StreamReader(fs, Encoding.UTF8, true)) json = sr.ReadToEnd();
                Dictionary<string, object> d = Common.Dict(Common.ParseJson(json));
                if (d == null) return "";
                string shortText = Common.Str(d, "short");
                if (!string.IsNullOrEmpty(shortText)) return shortText;
                return Common.Str(d, "title");
            }
            catch { return ""; }
        }

        public static bool IsStartingSeed(string shortOrTitle)
        {
            return string.Equals((shortOrTitle ?? "").Trim(), "starting", StringComparison.OrdinalIgnoreCase);
        }
    }

    // FR #9280: status writer health vs tray.alive (never touches worker seats).
    internal static class TrayStatusWriterWatch
    {
        public const double AliveFreshSeconds = 30;
        public const double StartingStuckSeconds = 180;
        public const double StatusWriteIntervalSeconds = 15;
        public const double StatusStaleMultiples = 8; // 8 * 15s = 120s

        public static bool AliveIsFresh(string aliveFile, DateTime utcNow, double freshSeconds)
        {
            try
            {
                if (string.IsNullOrEmpty(aliveFile) || !File.Exists(aliveFile)) return false;
                double age = (utcNow - File.GetLastWriteTimeUtc(aliveFile)).TotalSeconds;
                return age >= 0 && age <= freshSeconds;
            }
            catch { return false; }
        }

        // Returns empty, "starting-stuck", "status-vs-alive", or "status-stale".
        public static string EvaluateReason(
            string snapFile,
            string aliveFile,
            DateTime engineStartedUtc,
            DateTime utcNow,
            double statusStaleSeconds)
        {
            try
            {
                if (engineStartedUtc == DateTime.MinValue) return "";
                double sinceStart = (utcNow - engineStartedUtc).TotalSeconds;
                if (sinceStart < 0) sinceStart = 0;
                string label = TrayStatusAge.ReadShortOrTitle(snapFile);
                if (TrayStatusAge.IsStartingSeed(label) && sinceStart >= StartingStuckSeconds)
                    return "starting-stuck";
                double staleAfter = Math.Max(statusStaleSeconds, StatusWriteIntervalSeconds * StatusStaleMultiples);
                bool statusStale = TrayStatusAge.IsStale(snapFile, engineStartedUtc, staleAfter);
                if (!statusStale) return "";
                if (AliveIsFresh(aliveFile, utcNow, AliveFreshSeconds))
                    return "status-vs-alive";
                return "status-stale";
            }
            catch { return ""; }
        }
    }

    // FR #7505: shell tray_engine_report.py (dedupe one open issue per machine + comments).
    internal static class TrayEngineFailure
    {
        public const double StatusStaleSeconds = 120;

        public static void Report(string root, string kind, string machine, string snapFile, string exitCode, string error)
        {
            try
            {
                string script = FindScript(root);
                if (script == null) return;
                string py = FindPython();
                if (py == null) return;
                StringBuilder args = new StringBuilder();
                args.Append("\"").Append(script).Append("\" ").Append(kind ?? "dead");
                if (!string.IsNullOrEmpty(machine)) args.Append(" --machine \"").Append(machine.Replace("\"", "")).Append("\"");
                if (!string.IsNullOrEmpty(snapFile)) args.Append(" --snap \"").Append(snapFile.Replace("\"", "")).Append("\"");
                if (!string.IsNullOrEmpty(exitCode)) args.Append(" --exit-code \"").Append(exitCode.Replace("\"", "")).Append("\"");
                if (!string.IsNullOrEmpty(error))
                {
                    string e = error.Replace("\"", "'");
                    if (e.Length > 200) e = e.Substring(0, 200);
                    args.Append(" --error \"").Append(e).Append("\"");
                }
                ProcessStartInfo psi = new ProcessStartInfo(py, args.ToString());
                psi.UseShellExecute = false; psi.CreateNoWindow = true;
                psi.WorkingDirectory = Path.GetDirectoryName(script) ?? root;
                Process.Start(psi);
            }
            catch { }
        }

        static string FindScript(string root)
        {
            try
            {
                string[] cands = new string[] {
                    Path.Combine(root ?? "", "common", "scripts", "tray_engine_report.py"),
                    Path.Combine(root ?? "", "scripts", "tray_engine_report.py"),
                    Path.Combine(Path.GetDirectoryName((root ?? "").TrimEnd('\\')) ?? "", "common", "scripts", "tray_engine_report.py")
                };
                foreach (string c in cands) if (!string.IsNullOrEmpty(c) && File.Exists(c)) return c;
            }
            catch { }
            return null;
        }

        static string FindPython()
        {
            try
            {
                foreach (string name in new string[] { "python.exe", "py.exe" })
                {
                    try
                    {
                        ProcessStartInfo wh = new ProcessStartInfo(
                            Path.Combine(Environment.GetEnvironmentVariable("SystemRoot") ?? "C:\\Windows", "System32\\where.exe"),
                            name);
                        wh.UseShellExecute = false; wh.CreateNoWindow = true;
                        wh.RedirectStandardOutput = true;
                        using (Process p = Process.Start(wh))
                        {
                            if (p == null) continue;
                            string line = (p.StandardOutput.ReadLine() ?? "").Trim();
                            p.WaitForExit(3000);
                            if (line.Length > 0 && File.Exists(line)) return line;
                        }
                    }
                    catch { }
                }
            }
            catch { }
            return null;
        }
    }

    // FR #8695 / BOB-53: register Grok user-level priority-catalog at https://mcp.ntsa.uk/mcp.
    // A wrong URL or stdio entry is reported and left in place.
    internal static class PriorityMcp
    {
        public const string Name = "priority-catalog";

        public class Result
        {
            public string name = Name;
            public string url = WorkerLauncher.DefaultPriorityMcpUrl;
            public string state = "absent";
            public string doctor = "skipped";
            public string doctorMessage = "";
            public string current = "";
            public string version = "";
            public string ts = "";
        }

        public static string Summary(Result result)
        {
            string text = "state=" + result.state + " url=" + result.url + " doctor=" + result.doctor;
            if (result.state == "wrong" && result.current.Length > 0)
                text += "\r\ncurrent=" + result.current;
            if (result.doctorMessage.Length > 0)
                text += "\r\ndoctorMessage=" + result.doctorMessage;
            return text;
        }

        public static Result Configure(string root, string snapshotPath, bool logLifecycle)
        {
            Result result = new Result();
            result.ts = DateTime.UtcNow.ToString("o");
            result.version = ReadTrayVersion(root);
            result.url = ResolveUrl(root);
            string grok = ResolveGrok();
            if (grok.Length == 0)
            {
                result.state = "grok-missing";
                result.doctor = "skipped";
                Finish(root, snapshotPath, result, logLifecycle);
                return result;
            }
            string listOut;
            int listCode = Run(grok, "mcp list", out listOut);
            if (listCode != 0)
            {
                result.state = "list-failed";
                result.doctor = "skipped";
                Finish(root, snapshotPath, result, logLifecycle);
                return result;
            }
            bool found;
            string current = FindCatalog(listOut, out found);
            if (!found)
            {
                string addOut;
                int addCode = Run(grok, "mcp add --transport http " + Name + " " + result.url, out addOut);
                if (addCode != 0)
                {
                    result.state = "absent";
                    result.doctor = "skipped";
                    Finish(root, snapshotPath, result, logLifecycle);
                    return result;
                }
                result.state = "added";
            }
            else if (IsExpected(current, result.url))
            {
                result.state = "kept";
                result.current = Short(current);
            }
            else
            {
                result.state = "wrong";
                result.current = Short(current);
                result.doctor = "skipped";
                Finish(root, snapshotPath, result, logLifecycle);
                return result;
            }
            string doctorOut;
            int doctorCode = Run(grok, "mcp doctor " + Name, out doctorOut);
            result.doctorMessage = Short(doctorOut);
            bool ok = doctorCode == 0
                && doctorOut.IndexOf("handshake OK", StringComparison.OrdinalIgnoreCase) >= 0
                && doctorOut.IndexOf("handshake failed", StringComparison.OrdinalIgnoreCase) < 0;
            result.doctor = ok ? "ok" : "failed";
            Finish(root, snapshotPath, result, logLifecycle);
            return result;
        }

        static void Finish(string root, string snapshotPath, Result result, bool logLifecycle)
        {
            string path = snapshotPath;
            if (string.IsNullOrEmpty(path) && !string.IsNullOrEmpty(root))
                path = Path.Combine(root, "run", "tray-priority-mcp.json");
            WriteSnapshot(path, result);
            if (logLifecycle)
            {
                TrayLifecycle.Write("priority-mcp",
                    "name", result.name,
                    "url", result.url,
                    "state", result.state,
                    "doctor", result.doctor,
                    "version", result.version);
            }
        }

        public static void WriteSnapshot(string path, Result result)
        {
            if (string.IsNullOrEmpty(path)) return;
            try
            {
                string dir = Path.GetDirectoryName(path);
                if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
                StringBuilder sb = new StringBuilder();
                sb.Append("{\r\n");
                sb.Append("  \"name\": \"").Append(Json(result.name)).Append("\",\r\n");
                sb.Append("  \"url\": \"").Append(Json(result.url)).Append("\",\r\n");
                sb.Append("  \"state\": \"").Append(Json(result.state)).Append("\",\r\n");
                sb.Append("  \"doctor\": \"").Append(Json(result.doctor)).Append("\",\r\n");
                sb.Append("  \"doctorMessage\": \"").Append(Json(result.doctorMessage)).Append("\",\r\n");
                sb.Append("  \"ts\": \"").Append(Json(result.ts)).Append("\",\r\n");
                sb.Append("  \"version\": \"").Append(Json(result.version)).Append("\"\r\n");
                sb.Append("}\r\n");
                File.WriteAllText(path, sb.ToString(), new UTF8Encoding(false));
            }
            catch { }
        }

        static string Json(string s)
        {
            if (s == null) return "";
            return s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\r", " ").Replace("\n", " ");
        }

        static string Short(string s)
        {
            if (s == null) return "";
            string t = s.Replace("\r", " ").Replace("\n", " ").Trim();
            if (t.Length > 160) t = t.Substring(0, 160);
            return t;
        }

        public static string ResolveUrl(string root)
        {
            string fallback = WorkerLauncher.DefaultPriorityMcpUrl;
            foreach (string path in ShippedConfigPaths(root))
            {
                try
                {
                    if (!File.Exists(path)) continue;
                    Dictionary<string, object> doc = Common.Dict(Common.ParseJson(File.ReadAllText(path, Encoding.UTF8)));
                    if (doc == null || !doc.ContainsKey("priorityMcpUrl")) continue;
                    string raw = Common.Str(doc, "priorityMcpUrl").Trim();
                    if (raw.Length == 0) continue;
                    if (AcceptUrl(raw)) return raw;
                    TrayLifecycle.Write("priority-mcp", "action", "reject url", "reason", "not https mcp.ntsa.uk");
                }
                catch { }
            }
            return fallback;
        }

        public static bool AcceptUrl(string raw)
        {
            Uri uri;
            if (!Uri.TryCreate(raw ?? "", UriKind.Absolute, out uri)) return false;
            if (!string.Equals(uri.Scheme, "https", StringComparison.OrdinalIgnoreCase)) return false;
            if (!string.Equals(uri.Host, "mcp.ntsa.uk", StringComparison.OrdinalIgnoreCase)) return false;
            if (!string.IsNullOrEmpty(uri.UserInfo)) return false;
            if (!uri.IsDefaultPort && uri.Port != 443) return false;
            return true;
        }

        static IEnumerable<string> ShippedConfigPaths(string root)
        {
            if (string.IsNullOrEmpty(root)) yield break;
            yield return Path.Combine(root, "tray", "config", "default.json");
            yield return Path.Combine(root, "bob", "tray", "config", "default.json");
            yield return Path.Combine(root, "config", "default.json");
        }

        public static string ResolveGrok()
        {
            string home = Environment.GetEnvironmentVariable("USERPROFILE") ?? "";
            if (home.Length > 0)
            {
                string preferred = Path.Combine(home, ".grok", "bin", "grok.exe");
                if (File.Exists(preferred)) return preferred;
            }
            string path = Environment.GetEnvironmentVariable("PATH") ?? "";
            string[] names = new string[] { "grok.exe", "grok.cmd", "grok.bat" };
            foreach (string dir in path.Split(';'))
            {
                string folder = (dir ?? "").Trim();
                if (folder.Length == 0) continue;
                for (int i = 0; i < names.Length; i++)
                {
                    string candidate = Path.Combine(folder, names[i]);
                    if (File.Exists(candidate)) return candidate;
                }
            }
            return "";
        }

        static bool IsExpected(string current, string url)
        {
            if (string.IsNullOrEmpty(current)) return false;
            if (current.IndexOf("stdio", StringComparison.OrdinalIgnoreCase) >= 0) return false;
            return current.IndexOf(url, StringComparison.OrdinalIgnoreCase) >= 0;
        }

        static string FindCatalog(string output, out bool found)
        {
            found = false;
            string text = output ?? "";
            string[] lines = text.Replace("\r", "").Split('\n');
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                const string prefix = "priority-catalog:";
                if (line.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                {
                    found = true;
                    return line.Substring(prefix.Length).Trim();
                }
            }
            return "";
        }

        static int Run(string exe, string arguments, out string output)
        {
            output = "";
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = exe;
                psi.Arguments = arguments;
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                psi.CreateNoWindow = true;
                Process proc = Process.Start(psi);
                if (proc == null) return -1;
                string stdout = proc.StandardOutput.ReadToEnd();
                string stderr = proc.StandardError.ReadToEnd();
                if (!proc.WaitForExit(30000))
                {
                    try { proc.Kill(); } catch { }
                    output = stdout + "\n" + stderr;
                    return -1;
                }
                output = stdout + "\n" + stderr;
                return proc.ExitCode;
            }
            catch
            {
                return -1;
            }
        }

        static string ReadTrayVersion(string root)
        {
            try
            {
                if (!string.IsNullOrEmpty(root))
                {
                    string versionFile = Path.Combine(root, "VERSION");
                    if (File.Exists(versionFile))
                    {
                        string line = (File.ReadAllText(versionFile, Encoding.UTF8) ?? "").Trim();
                        int nl = line.IndexOfAny(new char[] { '\r', '\n' });
                        if (nl >= 0) line = line.Substring(0, nl).Trim();
                        if (line.Length > 0 && line.Length < 80) return line;
                    }
                }
            }
            catch { }
            try
            {
                string loc = Assembly.GetExecutingAssembly().Location;
                if (!string.IsNullOrEmpty(loc))
                {
                    FileVersionInfo info = FileVersionInfo.GetVersionInfo(loc);
                    if (info != null && !string.IsNullOrEmpty(info.FileVersion)) return info.FileVersion;
                }
            }
            catch { }
            return "unknown";
        }
    }

    // FR #1642: append JSON lines to %LOCALAPPDATA%\Bobiverse\tray-lifecycle.log; suppress intentional Exit.
    internal static class TrayLifecycle
    {
        static string Dir()
        {
            string d = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Path.GetTempPath(), "Bobiverse");
            Directory.CreateDirectory(d);
            return d;
        }

        static string Esc(string s)
        {
            if (s == null) return "";
            return s.Replace("\\", "\\\\").Replace("\"", "\\\"");
        }

        public static void Write(string ev, params string[] kv)
        {
            try
            {
                StringBuilder sb = new StringBuilder();
                sb.Append("{\"ts\":\"").Append(DateTime.UtcNow.ToString("o")).Append("\",\"event\":\"").Append(Esc(ev)).Append("\",\"pid\":").Append(Process.GetCurrentProcess().Id);
                sb.Append(",\"user\":\"").Append(Esc(Environment.UserName)).Append("\"");
                for (int i = 0; i + 1 < kv.Length; i += 2)
                    sb.Append(",\"").Append(Esc(kv[i])).Append("\":\"").Append(Esc(kv[i + 1])).Append("\"");
                sb.Append("}");
                File.AppendAllText(Path.Combine(Dir(), "tray-lifecycle.log"), sb.ToString() + "\r\n", new UTF8Encoding(false));
            }
            catch { }
        }

        public static void SuppressWatchdog(string reason)
        {
            try
            {
                DateTime until = DateTime.UtcNow.AddMinutes(1440);
                string json = "{\"ts\":\"" + DateTime.UtcNow.ToString("o") + "\",\"reason\":\"" + Esc(reason) + "\",\"pid\":" + Process.GetCurrentProcess().Id + ",\"ttl_minutes\":1440,\"until\":\"" + until.ToString("o") + "\"}";
                File.WriteAllText(Path.Combine(Dir(), "tray-watchdog.suppress"), json, new UTF8Encoding(false));
                Write("watchdog-suppress", "reason", reason, "ttlMinutes", "1440");
            }
            catch { }
        }
    }
}