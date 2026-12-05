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
            var version = Assembly.GetExecutingAssembly().GetName().Version;
            Console.WriteLine(version == null ? "0.0.0" : version.ToString(3));
            return 0;
        }
        if (args.Length > 0 && args[0] == "--self-check")
        {
            return SelfCheck(args.Skip(1).ToArray());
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
    protected override Task ExecuteAsync(CancellationToken stoppingToken) => Task.Delay(Timeout.Infinite, stoppingToken);
}
