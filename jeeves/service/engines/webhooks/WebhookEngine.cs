using Jeeves.Contracts;

namespace Jeeves.Engine.Webhooks;

public sealed class WebhookEngine : IWebhookEngine
{
    readonly Dictionary<string, (DateTime At, string Payload)> _store = new(StringComparer.OrdinalIgnoreCase);
    public List<string> Logs { get; } = new();
    public List<string> Intakes { get; } = new();

    public void Store(string repo, string payload, DateTime utc) => _store[repo] = (utc, payload);

    public void Gap(string repo, string detail)
    {
        Logs.Add($"webhook gap {repo} {detail}");
        Intakes.Add("webhook-gap:" + repo);
    }

    public IReadOnlyList<(string Repo, int AgeSeconds)> Ages(DateTime utc) =>
        _store.Select(kv => (kv.Key, (int)(utc - kv.Value.At).TotalSeconds))
            .OrderByDescending(x => x.Item2)
            .ToArray();
}
