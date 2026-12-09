using System.Diagnostics;
using System.Net.Http;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Jeeves.Command.Build;

public static class BuildCatalog
{
    static readonly Regex CodeName = new(@"^(?<code>\d+(?:\.\d+)*)\s+(?<name>.+)$", RegexOptions.Compiled);
    static readonly HashSet<string> Building = new(StringComparer.OrdinalIgnoreCase)
    {
        "queued", "in_progress", "waiting", "requested", "pending"
    };

    public static IReadOnlyList<string> Lines()
    {
        var rows = Load();
        if (rows.Count == 0)
        {
            return new[] { "build: catalog empty (edit builds-catalog.json on chair home)" };
        }
        var lines = new List<string> { "build catalog:" };
        var versions = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var tips = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        var runs = new Dictionary<string, List<CiRun>>(StringComparer.OrdinalIgnoreCase);
        foreach (var row in rows)
        {
            var (code, name) = CodeAndName(row);
            var indent = code.Length == 0 ? "" : new string(' ', 2 * code.Count(ch => ch == '.'));
            var label = code.Length == 0 ? name : indent + code + " " + name;
            var ver = row.Version.Length == 0 ? CurrentVersion(row.Repo, versions) : row.Version;
            var state = TreeState(row, tips, runs);
            lines.Add("  " + label + "  " + row.Repo + "  version=" + ver + "  " + state);
        }
        lines.Add("build: !build | !build <n> [version] [ref] | !build tests-only|dry-run <n> [version] [ref]");
        lines.Add("build: !build preflight|status|cancel <n> | !build status | !build help  (version default: next patch)");
        return lines;
    }

    static (string Code, string Name) CodeAndName(Row row)
    {
        var code = row.Code;
        var name = row.Name;
        if (code.Length == 0)
        {
            var coded = CodeName.Match(name);
            if (coded.Success)
            {
                code = coded.Groups["code"].Value;
                name = coded.Groups["name"].Value;
            }
        }
        return (code, name);
    }

    static bool SkipLookup() =>
        string.Equals(Environment.GetEnvironmentVariable("JEEVES_BUILD_LIST_SKIP_LOOKUP"), "1", StringComparison.Ordinal);

    static string CurrentVersion(string repo, Dictionary<string, string> cache)
    {
        if (cache.TryGetValue(repo, out var cached))
        {
            return cached;
        }
        var found = "?";
        if (!SkipLookup() && repo.Contains('/'))
        {
            var json = Gh("api", "repos/" + repo + "/tags?per_page=100");
            found = HighestTag(json) ?? "?";
        }
        cache[repo] = found;
        return found;
    }

    static string? HighestTag(string? json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            return null;
        }
        try
        {
            using var doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Array)
            {
                return null;
            }
            int[]? best = null;
            foreach (var item in doc.RootElement.EnumerateArray())
            {
                if (!item.TryGetProperty("name", out var nameEl))
                {
                    continue;
                }
                var name = nameEl.GetString() ?? "";
                if (name.Length < 2 || name[0] != 'v')
                {
                    continue;
                }
                var bits = name.Substring(1).Split('.');
                var nums = new int[bits.Length];
                var ok = bits.Length > 0;
                for (var i = 0; i < bits.Length; i++)
                {
                    if (!int.TryParse(bits[i], out nums[i]))
                    {
                        ok = false;
                        break;
                    }
                }
                if (!ok)
                {
                    continue;
                }
                if (best == null || CompareVer(nums, best) > 0)
                {
                    best = nums;
                }
            }
            return best == null ? null : string.Join(".", best);
        }
        catch (JsonException)
        {
            return null;
        }
    }

    static int CompareVer(int[] a, int[] b)
    {
        var n = Math.Max(a.Length, b.Length);
        for (var i = 0; i < n; i++)
        {
            var av = i < a.Length ? a[i] : 0;
            var bv = i < b.Length ? b[i] : 0;
            if (av != bv)
            {
                return av.CompareTo(bv);
            }
        }
        return a.Length.CompareTo(b.Length);
    }

    static string TreeState(Row row, Dictionary<string, string> tips, Dictionary<string, List<CiRun>> runs)
    {
        if (SkipLookup())
        {
            return "DIRTY";
        }
        var wf = WorkflowStem(row.Yml);
        var list = Runs(row.Repo, runs);
        var mine = list.Where(r => wf.Length > 0 && r.Workflow.Equals(wf, StringComparison.OrdinalIgnoreCase)).ToList();
        if (mine.Any(r => Building.Contains(r.Status)))
        {
            return "BUILDING";
        }
        var tip = Tip(row.Repo, row.Ref.Length == 0 ? "main" : row.Ref, tips);
        var latest = mine.FirstOrDefault();
        if (latest != null && tip.Length > 0 && latest.Sha.Equals(tip, StringComparison.OrdinalIgnoreCase))
        {
            return "CLEAN";
        }
        return "DIRTY";
    }

    static string WorkflowStem(string yml)
    {
        var path = yml;
        var colon = path.IndexOf(':');
        if (colon >= 0)
        {
            path = path.Substring(colon + 1);
        }
        var name = Path.GetFileNameWithoutExtension(path);
        return name ?? "";
    }

    static string Tip(string repo, string refName, Dictionary<string, string> cache)
    {
        var key = repo + "@" + refName;
        if (cache.TryGetValue(key, out var cached))
        {
            return cached;
        }
        var sha = "";
        var json = Gh("api", "repos/" + repo + "/commits/" + refName);
        if (!string.IsNullOrWhiteSpace(json))
        {
            try
            {
                using var doc = JsonDocument.Parse(json);
                if (doc.RootElement.TryGetProperty("sha", out var shaEl))
                {
                    sha = shaEl.GetString() ?? "";
                }
            }
            catch (JsonException)
            {
                sha = "";
            }
        }
        cache[key] = sha;
        return sha;
    }

    static List<CiRun> Runs(string repo, Dictionary<string, List<CiRun>> cache)
    {
        if (cache.TryGetValue(repo, out var cached))
        {
            return cached;
        }
        var list = new List<CiRun>();
        var json = Gh("run", "list", "-R", repo, "-L", "40", "--json", "workflowName,status,headSha");
        if (!string.IsNullOrWhiteSpace(json))
        {
            try
            {
                using var doc = JsonDocument.Parse(json);
                if (doc.RootElement.ValueKind == JsonValueKind.Array)
                {
                    foreach (var item in doc.RootElement.EnumerateArray())
                    {
                        list.Add(new CiRun(
                            Text(item, "workflowName"),
                            Text(item, "status"),
                            Text(item, "headSha")));
                    }
                }
            }
            catch (JsonException)
            {
                list.Clear();
            }
        }
        cache[repo] = list;
        return list;
    }

    static string? Gh(params string[] args)
    {
        try
        {
            var psi = new ProcessStartInfo("gh")
            {
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            foreach (var arg in args)
            {
                psi.ArgumentList.Add(arg);
            }
            using var proc = Process.Start(psi);
            if (proc == null)
            {
                return null;
            }
            if (!proc.WaitForExit(8000))
            {
                try { proc.Kill(true); } catch (Exception) { }
                return null;
            }
            return proc.ExitCode == 0 ? proc.StandardOutput.ReadToEnd() : null;
        }
        catch (Exception)
        {
            return null;
        }
    }

    sealed record CiRun(string Workflow, string Status, string Sha);

    public static IReadOnlyList<Row> Load()
    {
        var file = Environment.GetEnvironmentVariable("JEEVES_BUILDS_FILE");
        if (!string.IsNullOrWhiteSpace(file))
        {
            return Parse(ReadFile(file));
        }
        var body = Get(Url());
        var rows = Parse(body);
        if (rows.Count > 0)
        {
            return rows;
        }
        return Parse(ReadFile(LocalPath()));
    }

    public static IReadOnlyList<Row> Parse(string? json)
    {
        if (string.IsNullOrWhiteSpace(json))
        {
            return Array.Empty<Row>();
        }
        try
        {
            using var doc = JsonDocument.Parse(json);
            if (doc.RootElement.ValueKind != JsonValueKind.Array)
            {
                return Array.Empty<Row>();
            }
            var rows = new List<Row>();
            foreach (var item in doc.RootElement.EnumerateArray())
            {
                if (item.ValueKind != JsonValueKind.Object)
                {
                    continue;
                }
                var yml = Text(item, "yml");
                var repo = yml;
                var colon = yml.IndexOf(':');
                if (colon > 0)
                {
                    repo = yml.Substring(0, colon);
                }
                var name = Text(item, "name");
                if (name.Length == 0 || repo.Length == 0)
                {
                    continue;
                }
                rows.Add(new Row(
                    name,
                    repo,
                    Text(item, "install"),
                    Text(item, "version"),
                    Text(item, "ref"),
                    yml,
                    Text(item, "code")));
            }
            return rows;
        }
        catch (JsonException)
        {
            return Array.Empty<Row>();
        }
    }

    static string Url()
    {
        var env = Environment.GetEnvironmentVariable("JEEVES_BUILDS_URL");
        return string.IsNullOrWhiteSpace(env) ? "http://127.0.0.1:7700/bob/v1/builds" : env.Trim();
    }

    static string LocalPath()
    {
        var home = Environment.GetEnvironmentVariable("BOB_DIGEST_HOME");
        if (!string.IsNullOrWhiteSpace(home))
        {
            return Path.Combine(home, "builds-catalog.json");
        }
        return @"C:\Users\Administrator\.bobiverse\builds-catalog.json";
    }

    static string? Get(string url)
    {
        try
        {
            using var client = new HttpClient { Timeout = TimeSpan.FromSeconds(8) };
            return client.GetStringAsync(url).GetAwaiter().GetResult();
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or InvalidOperationException or AggregateException)
        {
            return null;
        }
    }

    static string? ReadFile(string path)
    {
        try
        {
            return File.Exists(path) ? File.ReadAllText(path) : null;
        }
        catch (IOException)
        {
            return null;
        }
    }

    static string Text(JsonElement item, string name) =>
        item.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() ?? "" : "";

    public sealed record Row(string Name, string Repo, string Install, string Version, string Ref, string Yml, string Code);
}
