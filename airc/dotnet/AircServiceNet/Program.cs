using System.Reflection;
using System.ServiceProcess;

namespace Bobiverse.AircServiceNet;

internal static class Program
{
    internal static string SourceCommit =>
        GeneratedSourceCommit.Value
        ?? Environment.GetEnvironmentVariable("AIRC_SERVICE_NET_SOURCE_COMMIT")
        ?? Assembly
            .GetExecutingAssembly()
            .GetCustomAttribute<AssemblyInformationalVersionAttribute>()
            ?.InformationalVersion
        ?? "unknown";

    private static int Main(string[] args)
    {
        if (!ServiceCli.TryParse(args, out var cli, out var parseError))
        {
            Console.Error.WriteLine("airc-service-net: " + parseError);
            ServiceCli.WriteHelp(Console.Error);
            return 64;
        }

        if (cli.Help)
        {
            ServiceCli.WriteHelp(Console.Out);
            return 0;
        }

        if (cli.Version)
        {
            Console.Out.WriteLine(SourceCommit);
            return 0;
        }

        if (cli.SelfTest)
        {
            _ = new AircServiceNetHost(ServiceCli.DefaultServiceName);
            Console.Out.WriteLine("selftest: all passed");
            return 0;
        }

        if (cli.Service)
        {
            ServiceBase.Run(new AircServiceNetHost(cli.ServiceName));
            return 0;
        }

        Console.Error.WriteLine("airc-service-net: no command");
        return 64;
    }
}