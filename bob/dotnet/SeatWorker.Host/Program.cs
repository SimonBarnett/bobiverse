using Bobiverse.SeatWorker;

var map = Parse(args);
var host = SeatWorkerCatalog.Host(
    typeof(CloudCursorWorker),
    typeof(WebBobWeights),
    typeof(HttpCloudAgents));
var worker = SeatWorkerCatalog.Cloud(host);
worker.Run(new SeatJob
{
    Task = map["task"],
    Repo = map["repo"],
    Number = map["num"],
    Prompt = File.Exists(map["prompt"]) ? File.ReadAllText(map["prompt"]) : "",
    Shop = map["shop"],
    OutboxPath = map["outbox"],
    ApiKey = ReadKey(map["key"]),
    AgentId = map.TryGetValue("agent", out var agentId) ? agentId : "",
});

static Dictionary<string, string> Parse(string[] argv)
{
    var map = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    for (var i = 0; i < argv.Length - 1; i += 2)
    {
        var key = argv[i].TrimStart('-');
        map[key] = argv[i + 1];
    }
    foreach (var name in new[] { "task", "repo", "num", "prompt", "shop", "outbox", "key" })
    {
        if (!map.ContainsKey(name) || map[name].Length == 0)
            throw new ArgumentException("missing --" + name);
    }
    return map;
}

static string ReadKey(string path)
{
    try
    {
        return File.Exists(path) ? File.ReadAllText(path).Trim() : "";
    }
    catch (UnauthorizedAccessException)
    {
        return "";
    }
    catch (IOException)
    {
        return "";
    }
}
