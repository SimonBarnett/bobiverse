namespace Bobiverse.AgentBase;

public interface IModelsDocumentFetcher
{
    Task<byte[]> GetModelsDocumentAsync(CancellationToken cancellationToken = default);
}

/// <summary>GET /bob/v1/models (or override URL).</summary>
public sealed class HttpModelsDocumentFetcher : IModelsDocumentFetcher
{
    private readonly HttpClient _client;
    private readonly Uri _modelsUri;

    public HttpModelsDocumentFetcher(HttpClient client, Uri modelsUri)
    {
        _client = client;
        _modelsUri = modelsUri;
    }

    public static Uri DefaultModelsUri()
    {
        var fromEnv = Environment.GetEnvironmentVariable("AGENTBASE_MODELS_URL");
        if (!string.IsNullOrWhiteSpace(fromEnv))
        {
            return new Uri(fromEnv.Trim(), UriKind.Absolute);
        }

        return new Uri("https://bob.ntsa.uk/bob/v1/models", UriKind.Absolute);
    }

    public async Task<byte[]> GetModelsDocumentAsync(CancellationToken cancellationToken = default)
    {
        using var response = await _client.GetAsync(_modelsUri, cancellationToken).ConfigureAwait(false);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadAsByteArrayAsync(cancellationToken).ConfigureAwait(false);
    }
}

public sealed class FixedModelsDocumentFetcher : IModelsDocumentFetcher
{
    private readonly byte[] _payload;

    public FixedModelsDocumentFetcher(byte[] payload)
    {
        _payload = payload;
    }

    public Task<byte[]> GetModelsDocumentAsync(CancellationToken cancellationToken = default)
    {
        return Task.FromResult(_payload);
    }
}