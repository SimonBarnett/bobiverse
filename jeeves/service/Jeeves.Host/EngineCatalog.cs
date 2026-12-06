using System.Reflection;
using System.Runtime.Loader;
using Jeeves.Contracts;

namespace Jeeves.Host;

public sealed class PluginLoadContext : AssemblyLoadContext
{
    readonly string _directory;

    public PluginLoadContext(string directory) : base(isCollectible: false)
    {
        _directory = directory;
    }

    protected override Assembly? Load(AssemblyName assemblyName)
    {
        if (string.Equals(assemblyName.Name, "Jeeves.Contracts", StringComparison.Ordinal))
        {
            return typeof(IHostApi).Assembly;
        }
        var path = Path.Combine(_directory, assemblyName.Name + ".dll");
        if (File.Exists(path))
        {
            return LoadFromAssemblyPath(path);
        }
        return null;
    }
}

public sealed class EngineSet
{
    public IQueueEngine? Queue { get; set; }
    public IAuthEngine? Auth { get; set; }
    public IResyncEngine? Resync { get; set; }
    public IWebhookEngine? Webhooks { get; set; }
    public IRosterEngine? Roster { get; set; }
}

public static class EngineCatalog
{
    public static EngineSet Load(string directory)
    {
        var set = new EngineSet();
        if (!Directory.Exists(directory))
        {
            return set;
        }
        var dlls = Directory.GetFiles(directory, "Jeeves.Engine.*.dll");
        if (dlls.Length == 0)
        {
            return set;
        }
        var alc = new PluginLoadContext(directory);
        var types = new List<Type>();
        foreach (var dll in dlls)
        {
            try
            {
                var asm = alc.LoadFromAssemblyPath(dll);
                types.AddRange(asm.GetExportedTypes());
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("engine load " + Path.GetFileName(dll) + ": " + ex.GetType().Name);
            }
        }
        var pending = new List<Type>();
        foreach (var type in types)
        {
            if (type.IsAbstract || type.IsInterface || type.GetConstructor(Type.EmptyTypes) is null)
            {
                pending.Add(type);
                continue;
            }
            Assign(set, Activator.CreateInstance(type));
        }
        foreach (var type in pending)
        {
            var ctor = type.GetConstructors().FirstOrDefault(c => c.GetParameters().Length == 1);
            if (ctor is null)
            {
                continue;
            }
            var argType = ctor.GetParameters()[0].ParameterType;
            var arg = Live(set).FirstOrDefault(argType.IsInstanceOfType);
            if (arg is null)
            {
                continue;
            }
            try
            {
                Assign(set, ctor.Invoke(new[] { arg }));
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("engine ctor " + type.Name + ": " + ex.GetType().Name);
            }
        }
        return set;
    }

    static IEnumerable<object> Live(EngineSet set)
    {
        if (set.Queue is not null) yield return set.Queue;
        if (set.Auth is not null) yield return set.Auth;
        if (set.Webhooks is not null) yield return set.Webhooks;
        if (set.Roster is not null) yield return set.Roster;
    }

    static void Assign(EngineSet set, object? instance)
    {
        switch (instance)
        {
            case IQueueEngine queue when set.Queue is null:
                set.Queue = queue;
                break;
            case IAuthEngine auth when set.Auth is null:
                set.Auth = auth;
                break;
            case IResyncEngine resync when set.Resync is null:
                set.Resync = resync;
                break;
            case IWebhookEngine hooks when set.Webhooks is null:
                set.Webhooks = hooks;
                break;
            case IRosterEngine roster when set.Roster is null:
                set.Roster = roster;
                break;
        }
    }
}

public static class ChairRuntime
{
    public static HostApi Compose()
    {
        var root = AppContext.BaseDirectory;
        var commandsDir = Environment.GetEnvironmentVariable("JEEVES_COMMANDS") ?? Path.Combine(root, "commands");
        var enginesDir = Environment.GetEnvironmentVariable("JEEVES_ENGINES") ?? Path.Combine(root, "engines");
        IReadOnlyList<IJeevesCommand> commands;
        try
        {
            commands = CommandCatalog.Load(commandsDir);
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine("command load: " + ex.GetType().Name);
            commands = Array.Empty<IJeevesCommand>();
        }
        var engines = EngineCatalog.Load(enginesDir);
        var started = DateTime.UtcNow;
        return new HostApi
        {
            Commands = commands,
            Queue = StatusFacts.WithDiskCounts(engines.Queue ?? new StubQueue()),
            Auth = engines.Auth ?? new StubAuth(),
            Resync = engines.Resync ?? new StubResync(),
            Webhooks = engines.Webhooks ?? new StubWebhooks(),
            Roster = StatusFacts.WithDiskAge(engines.Roster ?? new StubRoster()),
            Version = StatusFacts.ReadVersion(),
            Started = started,
            Utc = started,
            CatalogPath = Summary(commands.Count, engines),
        };
    }

    public static string Summary(int commands, EngineSet engines) =>
        "commands=" + commands
        + " queue=" + (engines.Queue is null ? "stub" : "live")
        + " auth=" + (engines.Auth is null ? "stub" : "live")
        + " resync=" + (engines.Resync is null ? "stub" : "live")
        + " webhooks=" + (engines.Webhooks is null ? "stub" : "live")
        + " roster=" + (engines.Roster is null ? "stub" : "live");
}
