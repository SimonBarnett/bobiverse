using System.Reflection;
using BobEar.Contracts;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

namespace BobEar.Host;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.Length > 0 && args[0] == "--version")
        {
            var version = SeatWire.EarProductVersion();
            Console.WriteLine(version.Length == 0 ? "0.0.0" : version);
            return 0;
        }
        if (args.Length > 0 && args[0] == "--self-check")
        {
            return SelfCheck(args.Skip(1).ToArray());
        }
        if (args.Length > 0 && args[0] == "--probe")
        {
            return EarProbe.Run();
        }

        var builder = Microsoft.Extensions.Hosting.Host.CreateApplicationBuilder(args);
        builder.Services.AddWindowsService(options => options.ServiceName = EarBoot.ServiceName);
        builder.Services.AddHostedService<EarWorker>();
        builder.Build().Run();
        return 0;
    }

    public static int SelfCheck(string[] args)
    {
        if (args.Length == 0)
        {
            Console.Error.WriteLine("unknown");
            return 1;
        }
        var type = Type.GetType("BobEar.Host.Checks." + args[0], throwOnError: false);
        var run = type?.GetMethod("Run", BindingFlags.Public | BindingFlags.Static);
        if (run == null)
        {
            Console.Error.WriteLine("unknown " + args[0]);
            return 1;
        }
        return (int)run.Invoke(null, new object[] { args.Skip(1).ToArray() })!;
    }
}

public static class EarBoot
{
    public const string ServiceName = "ircBob";

    public static string EarNick(string machine) => "Bob-" + machine.Trim().ToLowerInvariant();

    public static IReadOnlyList<string> Channels(string machine)
    {
        var id = machine.Trim().ToLowerInvariant();
        return new[] { "#bobiverse", "#wonderland", "#" + id };
    }
}

public sealed class EarWorker : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var machine = Environment.GetEnvironmentVariable("BOB_MACHINE");
        if (string.IsNullOrWhiteSpace(machine))
        {
            machine = Environment.MachineName;
        }
        var root = Environment.GetEnvironmentVariable("BOB_INSTALL_ROOT");
        if (string.IsNullOrWhiteSpace(root))
        {
            root = @"C:\ai\bob";
        }
        var home = Environment.GetEnvironmentVariable("BOB_HOME");
        if (string.IsNullOrWhiteSpace(home))
        {
            home = Path.Combine(root, "home");
        }
        var url = Environment.GetEnvironmentVariable("BOB_EAR_WSS");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = "wss://wsirc.ntsa.uk/";
        }
        if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("BOB_EAR_LOG")))
        {
            Environment.SetEnvironmentVariable("BOB_EAR_LOG", Path.Combine(home, "logs", "ear-net.log"));
        }
        var catalog = CommandCatalog.Load(AppContext.BaseDirectory);
        var live = new LiveEar(machine, root, home, catalog, Log);
        live.UseStop(stoppingToken);
        live.EnsureStored();
        var lastPrune = DateTime.MinValue;
        _ = Task.Run(async () =>
        {
            while (!stoppingToken.IsCancellationRequested)
            {
                try
                {
                    live.EnsureStored();
                    SeatDigest.PublishPool(live.Machine, null, Log);
                    SeatDigest.Reconcile(live.Machine, Log);
                    EarOwnedTasks.Tick(
                        root,
                        live.Machine,
                        DateTime.UtcNow,
                        ref lastPrune,
                        () => System.Diagnostics.Process.GetProcessesByName("bob-tray").Length > 0,
                        () => EarOwnedTasks.StartTray(root, live.Machine),
                        () => EarOwnedTasks.StartPrune(root));
                }
                catch (Exception)
                {
                }
                try
                {
                    await Task.Delay(TimeSpan.FromSeconds(5), stoppingToken).ConfigureAwait(false);
                }
                catch (OperationCanceledException)
                {
                    return;
                }
            }
        });
        var req = new EarDialRequest
        {
            Url = url,
            Nick = EarBoot.EarNick(machine),
            User = "bob",
            Machine = live.Machine,
            Channels = EarBoot.Channels(machine),
            ServerPassword = EarSecret.Read(Path.Combine(root, "config", "ergo.password")),
            SaslUser = "bob-" + machine.Trim().ToLowerInvariant(),
            SaslPassword = EarSecret.Read(Path.Combine(home, "nickserv.password")),
            OutboxPath = Path.Combine(home, "outbox.txt"),
            PosPath = Path.Combine(home, "outbox.txt.pos"),
            CommandCount = catalog.Commands.Count,
            SeatCount = catalog.Seats.Count,
            OnCommand = live.Dispatch,
        };
        await using var socket = new ClientEarSocket();
        await EarDial.RunAsync(req, socket, Log, stoppingToken).ConfigureAwait(false);
    }

    static void Log(string line)
    {
        Console.WriteLine(line);
        var path = Environment.GetEnvironmentVariable("BOB_EAR_LOG");
        if (string.IsNullOrWhiteSpace(path))
        {
            return;
        }
        try
        {
            var dir = Path.GetDirectoryName(path);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }
            File.AppendAllText(path, line + Environment.NewLine);
        }
        catch (Exception)
        {
        }
    }
}
