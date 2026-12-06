using System.Net.Http;
using System.Text;
using System.Text.Json;

namespace Jeeves.Command.Resync;

/// <summary>FR #13568 / #13744: ask BobWebhooks to run authenticated github-resync.</summary>
public readonly record struct GithubResyncAsk(
    bool PostOk,
    int? HttpStatus,
    int Added,
    int RepoCount,
    string? Error,
    string? Note)
{
    public static string FormatIrcLine(GithubResyncAsk ask)
    {
        if (!ask.PostOk)
        {
            var err = ask.Error ?? $"http_{ask.HttpStatus?.ToString() ?? "fail"}";
            return $"github_resync: failed ({err})";
        }
        if (ask.Error is { Length: > 0 } && ask.Added == 0)
        {
            return $"github_resync: failed error={ask.Error}";
        }
        var line = $"github_resync: ok added={ask.Added} repos={ask.RepoCount}";
        if (!string.IsNullOrWhiteSpace(ask.Note))
        {
            line += $" note={ask.Note}";
        }
        return line;
    }
}

public static class ResyncWebhook
{
    public static GithubResyncAsk AskGithubResync(bool wait = true)
    {
        var url = (
            Environment.GetEnvironmentVariable("BOB_WEBHOOKS_RESYNC_URL")
            ?? "http://127.0.0.1:7700/bob/v1/resync"
        ).Trim();
        if (url.Length == 0)
        {
            return new GithubResyncAsk(false, null, 0, 0, "no-url", null);
        }
        var timeout = wait ? TimeSpan.FromSeconds(120) : TimeSpan.FromSeconds(4);
        try
        {
            using var client = new HttpClient { Timeout = timeout };
            var payload = wait ? "{\"wait\":true}" : "{}";
            using var content = new StringContent(payload, Encoding.UTF8, "application/json");
            using var resp = client.PostAsync(url, content).GetAwaiter().GetResult();
            var status = (int)resp.StatusCode;
            var postOk = status is >= 200 and < 300;
            var body = resp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
            if (!postOk)
            {
                return new GithubResyncAsk(false, status, 0, 0, $"http_{status}", null);
            }
            if (string.IsNullOrWhiteSpace(body))
            {
                return new GithubResyncAsk(true, status, 0, 0, "empty-body", null);
            }
            try
            {
                using var doc = JsonDocument.Parse(body);
                var root = doc.RootElement;
                var ok = !root.TryGetProperty("ok", out var okEl) || okEl.ValueKind != JsonValueKind.False;
                string? error = root.TryGetProperty("error", out var errEl) && errEl.ValueKind == JsonValueKind.String
                    ? errEl.GetString()
                    : null;
                var added = root.TryGetProperty("added", out var addEl) && addEl.TryGetInt32(out var n) ? n : 0;
                var repoCount = 0;
                if (root.TryGetProperty("repos", out var reposEl) && reposEl.ValueKind == JsonValueKind.Array)
                {
                    repoCount = reposEl.GetArrayLength();
                }
                string? note = root.TryGetProperty("note", out var noteEl) && noteEl.ValueKind == JsonValueKind.String
                    ? noteEl.GetString()
                    : null;
                if (!ok && error is { Length: > 0 })
                {
                    return new GithubResyncAsk(true, status, added, repoCount, error, note);
                }
                return new GithubResyncAsk(true, status, added, repoCount, error, note);
            }
            catch (JsonException)
            {
                return new GithubResyncAsk(true, status, 0, 0, "invalid-json", null);
            }
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or InvalidOperationException or AggregateException)
        {
            return new GithubResyncAsk(false, null, 0, 0, $"{ex.GetType().Name}: {ex.Message}", null);
        }
    }

    [Obsolete("Use AskGithubResync")]
    public static bool TryQueueGithubResync() => AskGithubResync(wait: false).PostOk;
}