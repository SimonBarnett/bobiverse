// t828u: shared helpers for the two fast dialog exes (bob-about.exe, bob-status.exe). C# 5 (csc.exe of .NET Framework 4, always present on Windows).
// Cold start target: well under 1 s. No PowerShell, no Python, no network: data is read from files the tray / installs already wrote.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace BobDialogs
{
    internal static class Native
    {
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string title);
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
    }

    internal static class Common
    {
        static Mutex keep;
        public static readonly DateTime StartedAt = SafeStart();

        static DateTime SafeStart()
        {
            try { return Process.GetCurrentProcess().StartTime; } catch { return DateTime.Now; }
        }

        // Single instance per dialog: the first process owns the mutex; a second launch only brings the first window forward.
        public static bool Single(string key, string windowTitle, bool globalScope = false)
        {
            return SingleNamed(key, windowTitle, globalScope);
        }

        // Systray: one icon per machine. Global so an elevated host and a user host cannot both paint.
        public static bool TraySingle(string key)
        {
            return SingleNamed(key, "", true);
        }

        static bool SingleNamed(string key, string windowTitle, bool global)
        {
            bool created = false;
            string[] names = global
                ? new string[] { "Global\\Bobiverse_" + key, "Local\\Bobiverse_" + key }
                : new string[] { "Local\\Bobiverse_" + key };
            foreach (string name in names)
            {
                try
                {
                    keep = new Mutex(true, name, out created);
                    if (created) return true;
                    try { keep.Dispose(); } catch { }
                    keep = null;
                    break;
                }
                catch (UnauthorizedAccessException) { }
                catch (WaitHandleCannotBeOpenedException) { }
            }
            if (created) return true;
            if (windowTitle.Length == 0) return false;
            try
            {
                IntPtr h = Native.FindWindow(null, windowTitle);
                if (h != IntPtr.Zero)
                {
                    if (Native.IsIconic(h)) Native.ShowWindow(h, 9);
                    Native.SetForegroundWindow(h);
                }
            }
            catch { }
            return false;
        }

        // FR #9165: drop the single-instance mutex when the dialog never got a visible HWND
        // so a windowless zombie cannot block TipForm left-click Status forever.
        public static void AbandonSingle()
        {
            if (keep == null) return;
            try { keep.Close(); } catch { }
            keep = null;
        }

        // FR #9166: ReleaseMutex + Dispose (stronger than Close alone) so TipForm left-click
        // recovers when a windowless holder kept the mutex.
        public static void ReleaseSingle()
        {
            try
            {
                if (keep == null) return;
                try { keep.ReleaseMutex(); } catch { }
                try { keep.Dispose(); } catch { }
                keep = null;
            }
            catch { }
        }

        public static string Arg(string[] args, string name)
        {
            for (int i = 0; i + 1 < args.Length; i++) if (string.Equals(args[i], name, StringComparison.OrdinalIgnoreCase)) return args[i + 1];
            return "";
        }

        public static bool Flag(string[] args, string name)
        {
            foreach (string a in args) if (string.Equals(a, name, StringComparison.OrdinalIgnoreCase)) return true;
            return false;
        }

        // Install root: --root, else the parent of the exe's tools\ folder (flat install), else the exe folder.
        // FR #2585: normalize so single-instance mutex matches across quoted/trailing-slash argv variants.
        public static string NormalizeRoot(string r)
        {
            if (string.IsNullOrEmpty(r)) return "";
            string s = r.Trim().Trim('"').Trim('\'');
            try { s = Path.GetFullPath(s); } catch { }
            return s.TrimEnd('\\', '/');
        }

        public static string TrayMutexKey(string root)
        {
            // Keep path casing from GetFullPath so a tip build matches a live pre-FR#2585 tray mutex.
            string n = NormalizeRoot(root);
            if (n.Length == 0) n = "default";
            return "Tray_" + n.Replace('\\', '_').Replace('/', '_').Replace(':', '_');
        }

        public static string Root(string[] args)
        {
            string r = Arg(args, "--root");
            if (r.Length > 0) return NormalizeRoot(r);
            string dir = NormalizeRoot(AppDomain.CurrentDomain.BaseDirectory);
            if (string.Equals(Path.GetFileName(dir), "tools", StringComparison.OrdinalIgnoreCase)) return Path.GetDirectoryName(dir) ?? dir;
            return dir;
        }

        public static string MachineId()
        {
            string m = (Environment.GetEnvironmentVariable("BOB_MACHINE_ID") ?? "").Trim();
            return m.Length > 0 ? m : Environment.MachineName.ToLowerInvariant();
        }

        // FR #6924: MSI VERSION (+ optional deployed short SHA). Identity order:
        // MANIFEST.json > provenance.txt > tools\provenance.txt > HOTPATCH.json > BUILD.json.
        public static string BobVersion(string root)
        {
            string v = (Environment.GetEnvironmentVariable("BOBIVERSE_BOB_VERSION") ?? "").Trim();
            if (v.Length == 0)
            {
                string ai = (Environment.GetEnvironmentVariable("BOB_AI_ROOT") ?? "").Trim();
                string[] cands = new string[] { Path.Combine(root, "VERSION"), Path.Combine(root, "src\\VERSION"),
                    ai.Length > 0 ? Path.Combine(ai, "bob\\VERSION") : "" };
                foreach (string c in cands)
                {
                    if (c.Length == 0) continue;
                    string t = FirstLine(c);
                    if (t.Length > 0) { v = t; break; }
                }
            }
            if (v.Length == 0) v = "unknown";
            string sha = DeployedSourceShortSha(root);
            return sha.Length > 0 ? (v + " (" + sha + ")") : v;
        }

        // FR #8675 / BOB-10: Plan and Priority build versions for About header.
        // Priority Agent folders (safe default confirmed by public downloads + UAT product map):
        // priority-agent, priority-mcp under AI roots.
        static readonly string[] PriorityFolderNames = new string[] { "priority-agent", "priority-mcp" };

        public static string PlanVersion(string root)
        {
            string v = FirstLine(Path.Combine(root, "plan\\VERSION"));
            if (v.Length > 0)
            {
                string sha = ShortShaToken(ReadJsonCommit(Path.Combine(root, "plan\\BUILD.json")));
                return sha.Length > 0 ? (v + " (" + sha + ")") : v;
            }
            string bob = BobVersion(root);
            if (bob.Length > 0 && bob != "unknown") return bob + " (via bob)";
            return "unknown";
        }

        // FR #13927 + FR #13928: env override, --print-newest-install, tools discovery, version pick, vendor fallback.
        public static string ResolvePriorityAgentExe(string root)
        {
            string rootFull = Path.GetFullPath(root ?? "");
            string vendor = Path.Combine(rootFull, "vendor", "priority", "PriorityAgent.exe");
            string ov = Environment.GetEnvironmentVariable("PRIORITY_AGENT_EXE");
            if (!string.IsNullOrWhiteSpace(ov) && File.Exists(ov.Trim()))
                return Path.GetFullPath(ov.Trim());
            string[] candidates = CollectPriorityAgentInstallCandidates(rootFull);
            string probe = "";
            for (int i = 0; i < candidates.Length; i++)
            {
                if (File.Exists(candidates[i])) { probe = candidates[i]; break; }
            }
            if (probe.Length > 0)
            {
                string fromCli = TryPriorityPrintNewestInstall(probe);
                if (fromCli != null) return fromCli;
            }
            string picked = PickNewestPriorityAgentExe(candidates);
            if (picked != null) return picked;
            return File.Exists(vendor) ? vendor : vendor;
        }

        static string[] CollectPriorityAgentInstallCandidates(string installRoot)
        {
            List<string> list = new List<string>();
            Action<string> add = delegate(string path)
            {
                if (string.IsNullOrWhiteSpace(path)) return;
                string full = "";
                try { full = Path.GetFullPath(path.Trim()); } catch { return; }
                for (int i = 0; i < list.Count; i++)
                {
                    if (list[i].Equals(full, StringComparison.OrdinalIgnoreCase)) return;
                }
                list.Add(full);
            };
            add(Environment.GetEnvironmentVariable("PRIORITY_AGENT_EXE"));
            string toolsRoot = Environment.GetEnvironmentVariable("PRIORITY_AGENT_TOOLS_ROOT");
            if (string.IsNullOrWhiteSpace(toolsRoot)) toolsRoot = @"D:\tools";
            toolsRoot = toolsRoot.Trim();
            add(Path.Combine(toolsRoot, "PriorityAgent", "PriorityAgent.exe"));
            try
            {
                if (Directory.Exists(toolsRoot))
                {
                    foreach (string dir in Directory.EnumerateDirectories(toolsRoot, "PriorityAgent*", SearchOption.TopDirectoryOnly))
                        add(Path.Combine(dir, "PriorityAgent.exe"));
                }
            }
            catch { }
            add(Path.Combine(@"C:\tools", "PriorityAgent", "PriorityAgent.exe"));
            try
            {
                string cTools = @"C:\tools";
                if (Directory.Exists(cTools))
                {
                    foreach (string dir in Directory.EnumerateDirectories(cTools, "PriorityAgent*", SearchOption.TopDirectoryOnly))
                        add(Path.Combine(dir, "PriorityAgent.exe"));
                }
            }
            catch { }
            add(Path.Combine(installRoot, "vendor", "priority", "PriorityAgent.exe"));
            return list.ToArray();
        }

        static Version TryReadPriorityProductVersion(string exePath)
        {
            if (string.IsNullOrWhiteSpace(exePath) || !File.Exists(exePath)) return null;
            try
            {
                FileVersionInfo fvi = FileVersionInfo.GetVersionInfo(exePath);
                string raw = (fvi.ProductVersion ?? fvi.FileVersion ?? "").Trim();
                if (raw.Length == 0) return null;
                raw = raw.Split('+')[0].Trim();
                string[] parts = raw.Split(new char[] { '.' }, StringSplitOptions.RemoveEmptyEntries);
                if (parts.Length < 2) return null;
                int major = int.Parse(parts[0]);
                int minor = int.Parse(parts[1]);
                int build = 0;
                int rev = 0;
                if (parts.Length > 2)
                    int.TryParse(parts[2], out build);
                if (parts.Length > 3)
                    int.TryParse(parts[3], out rev);
                return new Version(major, minor, build, rev);
            }
            catch { return null; }
        }

        static string PickNewestPriorityAgentExe(string[] candidates)
        {
            string bestPath = null;
            Version bestVer = null;
            for (int i = 0; i < candidates.Length; i++)
            {
                string path = candidates[i];
                if (!File.Exists(path)) continue;
                Version ver = TryReadPriorityProductVersion(path);
                if (ver == null)
                {
                    if (bestPath == null) bestPath = path;
                    continue;
                }
                if (bestVer == null || ver > bestVer)
                {
                    bestVer = ver;
                    bestPath = path;
                }
            }
            return bestPath;
        }

        static string TryPriorityPrintNewestInstall(string probeExe)
        {
            if (string.IsNullOrWhiteSpace(probeExe) || !File.Exists(probeExe)) return null;
            try
            {
                ProcessStartInfo psi = new ProcessStartInfo();
                psi.FileName = probeExe;
                psi.Arguments = "--print-newest-install";
                psi.UseShellExecute = false;
                psi.RedirectStandardOutput = true;
                psi.RedirectStandardError = true;
                psi.CreateNoWindow = true;
                using (Process p = Process.Start(psi))
                {
                    if (p == null) return null;
                    string stdout = p.StandardOutput.ReadToEnd();
                    if (!p.WaitForExit(15000)) { try { p.Kill(); } catch { } return null; }
                    if (p.ExitCode != 0) return null;
                    string line = (stdout ?? "").Trim();
                    if (line.Length == 0) return null;
                    int nl = line.IndexOfAny(new char[] { '\r', '\n' });
                    if (nl >= 0) line = line.Substring(0, nl).Trim();
                    if (!File.Exists(line)) return null;
                    return Path.GetFullPath(line);
                }
            }
            catch { return null; }
        }

        public static string PriorityVersion(string root)
        {
            foreach (string dir in PriorityCandidateDirs(root))
            {
                string v = FirstLine(Path.Combine(dir, "VERSION"));
                if (v.Length > 0) return v;
                foreach (string exeName in new string[] { "PriorityAgent.exe", "priority-agent.exe" })
                {
                    string ep = Path.Combine(dir, exeName);
                    if (!File.Exists(ep)) continue;
                    try
                    {
                        string pv = (FileVersionInfo.GetVersionInfo(ep).ProductVersion ?? "").Trim();
                        if (pv.Length > 0) return pv;
                    }
                    catch { }
                }
            }
            return "not installed";
        }

        static System.Collections.Generic.IEnumerable<string> PriorityCandidateDirs(string root)
        {
            var seen = new System.Collections.Generic.HashSet<string>(System.StringComparer.OrdinalIgnoreCase);
            foreach (string ai in AiRootCandidates(root))
            {
                foreach (string name in PriorityFolderNames)
                {
                    string d = Path.Combine(ai, name);
                    if (seen.Add(d)) yield return d;
                }
            }
        }

        static System.Collections.Generic.IEnumerable<string> AiRootCandidates(string root)
        {
            // C# 5 / csc .NET 4: no yield inside try/catch — resolve parent first.
            // When BOB_AI_ROOT is set, search only that root (tests + operator pin).
            string env = (Environment.GetEnvironmentVariable("BOB_AI_ROOT") ?? "").Trim();
            if (env.Length > 0)
            {
                yield return env;
                yield break;
            }
            string parent = "";
            try { parent = Path.GetDirectoryName(root) ?? ""; } catch { parent = ""; }
            if (!string.IsNullOrEmpty(parent)) yield return parent;
            yield return @"C:\ai";
            yield return @"D:\ai";
        }

        static string ReadJsonCommit(string path)
        {
            try
            {
                if (!File.Exists(path)) return "";
                string raw = File.ReadAllText(path);
                int k = raw.IndexOf("commit", StringComparison.OrdinalIgnoreCase);
                if (k < 0) return "";
                int colon = raw.IndexOf(':', k);
                if (colon < 0) return "";
                int q1 = raw.IndexOf('"', colon + 1);
                if (q1 < 0) return "";
                int q2 = raw.IndexOf('"', q1 + 1);
                if (q2 < 0) return "";
                return raw.Substring(q1 + 1, q2 - q1 - 1).Trim();
            }
            catch { return ""; }
        }


        public static string ExeSourceShortSha(string root)
        {
            if (string.IsNullOrEmpty(root)) return "";
            string tools = Path.Combine(root, "tools");
            if (string.Equals(Path.GetFileName(root), "tools", StringComparison.OrdinalIgnoreCase))
                tools = root;
            string got = ShortShaFromJsonFile(Path.Combine(tools, "MANIFEST.json"));
            if (got.Length > 0) return got;
            return ShortShaFromProvenance(Path.Combine(tools, "provenance.txt"));
        }

        public static string ScriptsSourceShortSha(string root)
        {
            if (string.IsNullOrEmpty(root)) return "";
            string got = ShortShaFromJsonFile(Path.Combine(root, "MANIFEST.json"));
            if (got.Length > 0) return got;
            got = ShortShaFromProvenance(Path.Combine(root, "provenance.txt"));
            if (got.Length > 0) return got;
            got = ShortShaFromJsonFile(Path.Combine(root, "HOTPATCH.json"));
            if (got.Length > 0) return got;
            return ShortShaFromJsonFile(Path.Combine(root, "BUILD.json"));
        }

        // FR #7300: tray footer is the tray component SHA (tools\\MANIFEST).
        // Do not paint a differing install-root MANIFEST next to it.
        public static string DeployedSourceShortSha(string root)
        {
            string exe = ExeSourceShortSha(root);
            if (exe.Length > 0) return exe;
            return ScriptsSourceShortSha(root);
        }

        static string ShortShaToken(string raw)
        {
            if (string.IsNullOrEmpty(raw)) return "";
            string s = raw.Trim();
            if (s.Length < 7 || s.Length > 40) return "";
            for (int i = 0; i < s.Length; i++)
            {
                char c = s[i];
                bool ok = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
                if (!ok) return "";
            }
            return s.Substring(0, 7).ToLowerInvariant();
        }

        static string ShortShaFromJsonFile(string path)
        {
            try
            {
                if (!File.Exists(path)) return "";
                string text = File.ReadAllText(path, Encoding.UTF8);
                Dictionary<string, object> d = Dict(ParseJson(text));
                if (d == null) return "";
                string[] keys = new string[] { "source_commit", "workflow_commit", "commit", "hotpatch_commit", "sha" };
                foreach (string k in keys)
                {
                    object o;
                    if (!d.TryGetValue(k, out o) || o == null) continue;
                    string got = ShortShaToken(Convert.ToString(o));
                    if (got.Length > 0) return got;
                }
            }
            catch { }
            return "";
        }

        static string ShortShaFromProvenance(string path)
        {
            try
            {
                if (!File.Exists(path)) return "";
                string[] lines = File.ReadAllLines(path, Encoding.UTF8);
                string source = "", workflow = "", commit = "";
                foreach (string line in lines)
                {
                    if (string.IsNullOrEmpty(line)) continue;
                    int eq = line.IndexOf('=');
                    if (eq <= 0) continue;
                    string k = line.Substring(0, eq).Trim().ToLowerInvariant();
                    string v = ShortShaToken(line.Substring(eq + 1));
                    if (v.Length == 0) continue;
                    if (k == "source_commit" && source.Length == 0) source = v;
                    else if (k == "workflow_commit" && workflow.Length == 0) workflow = v;
                    else if (k == "commit" && commit.Length == 0) commit = v;
                }
                if (source.Length > 0) return source;
                if (workflow.Length > 0) return workflow;
                return commit;
            }
            catch { return ""; }
        }

        public static string FirstLine(string path)
        {
            try
            {
                if (!File.Exists(path)) return "";
                using (StreamReader sr = new StreamReader(path, Encoding.UTF8, true))
                    return (sr.ReadLine() ?? "").Trim();
            }
            catch { return ""; }
        }

        // ---- tiny JSON helpers (JavaScriptSerializer ships with .NET Framework) ----
        public static object ParseJson(string text)
        {
            JavaScriptSerializer js = new JavaScriptSerializer();
            js.MaxJsonLength = int.MaxValue;
            return js.DeserializeObject(text);
        }

        public static Dictionary<string, object> Dict(object o) { return o as Dictionary<string, object>; }

        public static IList List(object o) { return o as IList; }

        public static string[] StrArray(object v)
        {
            if (v == null) return new string[0];
            string[] sa = v as string[];
            if (sa != null) return sa;
            IList listObj = v as IList;
            if (listObj != null)
            {
                var list = new System.Collections.Generic.List<string>();
                foreach (object o in listObj)
                {
                    if (o == null) continue;
                    string s = Convert.ToString(o, System.Globalization.CultureInfo.InvariantCulture);
                    if (!string.IsNullOrWhiteSpace(s)) list.Add(s.Trim());
                }
                return list.ToArray();
            }
            string one = Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture);
            if (string.IsNullOrWhiteSpace(one)) return new string[0];
            return new[] { one.Trim() };
        }

        public static string Str(Dictionary<string, object> d, string key)
        {
            object v;
            if (d == null || !d.TryGetValue(key, out v) || v == null) return "";
            return Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture);
        }

        public static bool Bool(Dictionary<string, object> d, string key)
        {
            object v;
            if (d == null || !d.TryGetValue(key, out v) || v == null) return false;
            if (v is bool) return (bool)v;
            string s = Convert.ToString(v, System.Globalization.CultureInfo.InvariantCulture).ToLowerInvariant();
            return s == "true" || s == "1";
        }

        public static long Long(Dictionary<string, object> d, string key, long dflt)
        {
            if (d == null || !d.ContainsKey(key) || d[key] == null) return dflt;
            try { return Convert.ToInt64(d[key]); } catch { return dflt; }
        }

        public static int Int(Dictionary<string, object> d, string key, int dflt)
        {
            object v;
            if (d == null || !d.TryGetValue(key, out v) || v == null) return dflt;
            try { return (int)Math.Round(Convert.ToDouble(v, System.Globalization.CultureInfo.InvariantCulture)); } catch { return dflt; }
        }

        // ---- shared look ----
        public static Image Logo(string root)
        {
            try
            {
                Assembly a = Assembly.GetExecutingAssembly();
                using (Stream s = a.GetManifestResourceStream("ntsa-gut-logo.png"))
                {
                    if (s != null) { using (MemoryStream ms = new MemoryStream()) { s.CopyTo(ms); ms.Position = 0; return Image.FromStream(ms); } }
                }
            }
            catch { }
            try
            {
                string p = Path.Combine(root, "assets\\ntsa-gut-logo.png");
                if (File.Exists(p)) { byte[] b = File.ReadAllBytes(p); return Image.FromStream(new MemoryStream(b)); }
            }
            catch { }
            return null;
        }


        // FR #6149: Bobiverse-owned fuel-family badges (assets\fuel-logos\<family>.png).
        public static string FuelLogoFallback(string family)
        {
            string f = (family ?? "").Trim().ToLowerInvariant();
            if (f == "cursor" || f == "cu") return "Cu";
            if (f == "xai" || f == "grok" || f == "grok-chat" || f == "grok_chat" || f == "x-ai") return "xAI";
            if (f == "opencode" || f == "oc") return "OC";
            if (f == "copilot" || f == "gh" || f == "github") return "Gh";
            if (f.Length == 0) return "?";
            return f.Length <= 3 ? f.ToUpperInvariant() : f.Substring(0, 3).ToUpperInvariant();
        }

        public static Image FuelLogo(string root, string family)
        {
            string key = null;
            string f = (family ?? "").Trim().ToLowerInvariant();
            if (f == "cursor" || f == "cu") key = "cursor";
            else if (f == "xai" || f == "grok" || f == "grok-chat" || f == "grok_chat" || f == "x-ai") key = "xai";
            else if (f == "opencode" || f == "oc") key = "opencode";
            else if (f == "copilot" || f == "gh" || f == "github") key = "copilot";
            if (key == null) return null;
            try
            {
                string p = Path.Combine(root ?? "", "assets", "fuel-logos", key + ".png");
                if (File.Exists(p))
                {
                    byte[] b = File.ReadAllBytes(p);
                    return Image.FromStream(new MemoryStream(b));
                }
            }
            catch { }
            return null;
        }

        public static Icon AppIcon()
        {
            try { return Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { return null; }
        }

        internal struct DigestTextSegment
        {
            public string Text;
            public string Url;
        }

        static readonly Regex DigestBareJobRe = new Regex(
            @"(?:\b(FR|MRB|UAT|FIX)\s+)?\b([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)\b",
            RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);
        static readonly Regex DigestMdLinkRe = new Regex(
            @"\[([^\]]+)\]\((https://github.com/[^)\s]+)\)",
            RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);

        // FR #11418: tray may open only explicit github.com issue/pull URLs.
        public static bool IsAllowedGithubUrl(string url)
        {
            if (string.IsNullOrEmpty(url)) return false;
            url = url.Trim();
            if (!url.StartsWith("https://github.com/", StringComparison.OrdinalIgnoreCase)) return false;
            return url.IndexOf("/issues/", StringComparison.OrdinalIgnoreCase) > 0
                || url.IndexOf("/pull/", StringComparison.OrdinalIgnoreCase) > 0;
        }

        public static void TryOpenGithubUrl(string url)
        {
            if (!IsAllowedGithubUrl(url)) return;
            try
            {
                Process.Start(new ProcessStartInfo { FileName = url.Trim(), UseShellExecute = true });
            }
            catch { }
        }

        static void AddBareJobSegments(string tail, List<DigestTextSegment> segs)
        {
            if (string.IsNullOrEmpty(tail)) return;
            int pos = 0;
            while (pos < tail.Length)
            {
                Match m = DigestBareJobRe.Match(tail, pos);
                if (!m.Success)
                {
                    segs.Add(new DigestTextSegment { Text = tail.Substring(pos), Url = "" });
                    return;
                }
                string task = (m.Groups[1].Value ?? "").ToUpperInvariant();
                string repo = m.Groups[2].Value;
                string num = m.Groups[3].Value;
                int repoAt = m.Groups[2].Index;
                if (repoAt > pos) segs.Add(new DigestTextSegment { Text = tail.Substring(pos, repoAt - pos), Url = "" });
                string path = (task == "MRB" || task == "FIX") ? "pull" : "issues";
                string gh = "https://github.com/" + repo + "/" + path + "/" + num;
                segs.Add(new DigestTextSegment { Text = repo + "#" + num, Url = gh });
                pos = m.Index + m.Length;
            }
        }

        public static List<DigestTextSegment> ParseDigestTextSegments(string line)
        {
            List<DigestTextSegment> segs = new List<DigestTextSegment>();
            line = line ?? "";
            if (line.Length == 0) return segs;
            int i = 0;
            foreach (Match m in DigestMdLinkRe.Matches(line))
            {
                if (m.Index > i) AddBareJobSegments(line.Substring(i, m.Index - i), segs);
                string url = (m.Groups[2].Value ?? "").Trim();
                if (IsAllowedGithubUrl(url))
                {
                    Match repoM = Regex.Match(url, @"https://github\.com/([^/]+)/([^/]+)/(?:issues|pull)/(\d+)", RegexOptions.IgnoreCase);
                    if (repoM.Success)
                    {
                        string repo = repoM.Groups[1].Value + "/" + repoM.Groups[2].Value;
                        string num = repoM.Groups[3].Value;
                        string shown = repo + "#" + num;
                        if (segs.Count > 0 && string.IsNullOrEmpty(segs[segs.Count - 1].Url))
                        {
                            string plain = segs[segs.Count - 1].Text ?? "";
                            if (plain.EndsWith(repo, StringComparison.OrdinalIgnoreCase))
                                segs[segs.Count - 1] = new DigestTextSegment { Text = plain.Substring(0, plain.Length - repo.Length), Url = "" };
                        }
                        segs.Add(new DigestTextSegment { Text = shown, Url = url });
                    }
                }
                else segs.Add(new DigestTextSegment { Text = m.Value, Url = "" });
                i = m.Index + m.Length;
            }
            if (i < line.Length) AddBareJobSegments(line.Substring(i), segs);
            if (segs.Count == 0) segs.Add(new DigestTextSegment { Text = line, Url = "" });
            return segs;
        }

        // `--timing-out <file>`: write the milliseconds from process start to the first shown window, then exit (cold-start measurement).
        public static void TimingHook(Form f, string[] args)
        {
            string png = Arg(args, "--png-out");
            if (png.Length > 0)
            {
                // `--png-out <file>`: render the window (after the background data has landed), save it and exit (visual checks, docs).
                f.Shown += delegate
                {
                    System.Windows.Forms.Timer t = new System.Windows.Forms.Timer();
                    t.Interval = 1500;
                    t.Tick += delegate
                    {
                        t.Stop();
                        try { using (Bitmap bmp = new Bitmap(f.Width, f.Height)) { f.DrawToBitmap(bmp, new Rectangle(0, 0, f.Width, f.Height)); bmp.Save(png, System.Drawing.Imaging.ImageFormat.Png); } } catch { }
                        f.Close();
                    };
                    t.Start();
                };
            }
            string file = Arg(args, "--timing-out");
            if (file.Length == 0) return;
            f.Shown += delegate
            {
                try { File.WriteAllText(file, ((int)(DateTime.Now - StartedAt).TotalMilliseconds).ToString()); } catch { }
                f.BeginInvoke(new MethodInvoker(delegate { f.Close(); }));
            };
        }
    }
}