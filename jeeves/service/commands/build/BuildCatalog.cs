using System.Net.Http;
using System.Text.Json;

namespace Jeeves.Command.Build;

public static class BuildCatalog
{
    public static IReadOnlyList<string> Lines()
    {
        var rows = Load();
        if (rows.Count == 0)
        {
            return new[] { "build: catalog empty (edit builds-catalog.json on chair home)" };
        }
        var lines = new List<string> { "build catalog:" };
        for (var i = 0; i < rows.Count; i++)
        {
            var row = rows[i];
            var ver = row.Version.Length == 0 ? "next:?" : row.Version;
            var refr = row.Ref.Length == 0 ? "HEAD" : row.Ref;
            lines.Add("  " + (i + 1) + ") " + row.Name + "  " + row.Repo + "  install=" + row.Install + "  version=" + ver + "  ref=" + refr);
        }
        lines.Add("build: !build | !build <n> [version] [ref] | !build tests-only|dry-run <n> [version] [ref]");
        lines.Add("build: !build preflight|status|cancel <n> | !build status | !build help  (version default: next patch)");
        return lines;
    }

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
                rows.Add(new Row(name, repo, Text(item, "install"), Text(item, "version"), Text(item, "ref")));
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

    public sealed record Row(string Name, string Repo, string Install, string Version, string Ref);
}
