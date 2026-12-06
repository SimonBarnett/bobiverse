using System.Net.Http;
using System.Text;

namespace Jeeves.Command.Resync;

/// <summary>FR #13568: ask BobWebhooks to run authenticated github-resync (chair does not call GitHub).</summary>
public static class ResyncWebhook
{
    public static bool TryQueueGithubResync()
    {
        var url = (
            Environment.GetEnvironmentVariable("BOB_WEBHOOKS_RESYNC_URL")
            ?? "http://127.0.0.1:7700/bob/v1/resync"
        ).Trim();
        if (url.Length == 0)
        {
            return false;
        }
        try
        {
            using var client = new HttpClient { Timeout = TimeSpan.FromSeconds(4) };
            using var content = new StringContent("{}", Encoding.UTF8, "application/json");
            using var resp = client.PostAsync(url, content).GetAwaiter().GetResult();
            return (int)resp.StatusCode is >= 200 and < 300;
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or InvalidOperationException or AggregateException)
        {
            return false;
        }
    }
}