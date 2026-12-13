using System.Net;
using System.Text.Json;

namespace Jeeves.Host;

public static class ChairBoot
{
    public static Action<int> Exit = Environment.Exit;
    public static Func<string> MachineName = () => Environment.MachineName;
    static Mutex? _mutex;

    public static int? ModeGate(string[] args)
    {
        if (!args.Any(a => string.Equals(a, "--mode", StringComparison.OrdinalIgnoreCase)))
        {
            return 2;
        }
        return null;
    }

    public static int? HostGate()
    {
        var configured = Environment.GetEnvironmentVariable("JEEVES_CHAIR_HOST");
        if (string.IsNullOrWhiteSpace(configured))
        {
            configured = "walrus";
        }
        if (!string.Equals(MachineName(), configured, StringComparison.OrdinalIgnoreCase))
        {
            return 4;
        }
        return null;
    }

    public static int? MutexGate()
    {
        _mutex = new Mutex(initiallyOwned: true, "Local\\JeevesChair", out var created);
        if (!created)
        {
            return 5;
        }
        return null;
    }

    public static void ApplyAppliance(string path)
    {
        if (!File.Exists(path))
        {
            return;
        }
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        foreach (var prop in doc.RootElement.EnumerateObject())
        {
            var existing = Environment.GetEnvironmentVariable(prop.Name);
            if (!string.IsNullOrEmpty(existing))
            {
                continue;
            }
            Environment.SetEnvironmentVariable(prop.Name, prop.Value.ToString());
        }
    }

    public static Exception? CallbackBindError { get; private set; }

    public static HttpListener? BindCallback(int port = 7700)
    {
        CallbackBindError = null;
        try
        {
            var listener = new HttpListener();
            listener.Prefixes.Add($"http://127.0.0.1:{port}/");
            listener.Start();
            return listener;
        }
        catch (HttpListenerException ex)
        {
            CallbackBindError = ex;
            return null;
        }
    }
}
