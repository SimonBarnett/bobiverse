using Bobiverse.AgentBase;

if (args.Length == 0 || string.IsNullOrWhiteSpace(args[0]))
{
    Console.Error.WriteLine("usage: agentbase-cli <agentName>");
    Environment.Exit(2);
}

var agentName = args[0];
byte[] payload = await LoadModelsPayloadAsync(args).ConfigureAwait(false);

AgentWeightsRow? row;
var found = AgentWeightsLookup.TryLookup(agentName, payload, out row);
if (!found)
{
    Console.WriteLine(AgentWeightsJson.SerializeLookupResult(null));
    Environment.Exit(1);
}

Console.WriteLine(AgentWeightsJson.SerializeLookupResult(row));
Environment.Exit(0);

static async Task<byte[]> LoadModelsPayloadAsync(string[] cliArgs)
{
    if (cliArgs.Length >= 3 && string.Equals(cliArgs[1], "--fixture", StringComparison.OrdinalIgnoreCase))
    {
        var path = cliArgs[2];
        if (!File.Exists(path))
        {
            Console.Error.WriteLine($"fixture not found: {path}");
            Environment.Exit(3);
        }

        return await File.ReadAllBytesAsync(path).ConfigureAwait(false);
    }

    using var handler = new HttpClientHandler();
    using var client = new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(30) };
    var fetcher = new HttpModelsDocumentFetcher(client, HttpModelsDocumentFetcher.DefaultModelsUri());
    try
    {
        return await fetcher.GetModelsDocumentAsync().ConfigureAwait(false);
    }
    catch (Exception ex)
    {
        Console.Error.WriteLine($"GET models failed: {ex.Message}");
        Environment.Exit(4);
        return [];
    }
}