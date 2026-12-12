using Bobiverse.SeatWorker.Contracts;

namespace Bobiverse.SeatWorker.Host;

public static class Program
{
    public const int ExitUsage = 1;
    public const int ExitNoWorker = 3;
    public const int ExitNoCloudHost = 5;

    public static int Main(string[] args)
    {
        if (args.Length > 0 && args[0] == "--self-check")
        {
            return SelfCheck(args.Skip(1).ToArray());
        }

        string workerKind = "";
        string installRoot = "";
        string seatDir = "";
        string jobConfig = "";
        for (int i = 0; i < args.Length; i++)
        {
            string a = args[i];
            if (a == "--worker" && i + 1 < args.Length)
            {
                workerKind = args[++i];
            }
            else if (a == "--install-root" && i + 1 < args.Length)
            {
                installRoot = args[++i];
            }
            else if (a == "--seat-dir" && i + 1 < args.Length)
            {
                seatDir = args[++i];
            }
            else if (a == "--job-config" && i + 1 < args.Length)
            {
                jobConfig = args[++i];
            }
        }

        if (string.IsNullOrWhiteSpace(workerKind)
            || string.IsNullOrWhiteSpace(installRoot)
            || string.IsNullOrWhiteSpace(seatDir)
            || string.IsNullOrWhiteSpace(jobConfig))
        {
            Console.Error.WriteLine("usage: seat-worker-host --worker <kind> --install-root <path> --seat-dir <path> --job-config <path>");
            return ExitUsage;
        }

        string workersDir = Path.Combine(AppContext.BaseDirectory, "workers");
        var catalog = WorkerCatalog.Load(workersDir);
        ISeatWorker? worker = catalog.Resolve(workerKind);
        if (worker is null)
        {
            Console.Error.WriteLine("no_worker kind=" + workerKind);
            return ExitNoWorker;
        }

        var context = new SeatWorkerContext
        {
            InstallRoot = installRoot,
            SeatDir = seatDir,
            JobConfigPath = jobConfig,
        };
        return worker.Run(context);
    }

    static int SelfCheck(string[] args)
    {
        string mode = args.Length > 0 ? args[0] : "";
        if (mode == "catalog")
        {
            string dir = args.Length > 1 ? args[1] : Path.Combine(AppContext.BaseDirectory, "workers");
            var catalog = WorkerCatalog.Load(dir);
            Console.WriteLine("workers=" + catalog.Workers.Count);
            foreach (var w in catalog.Workers)
            {
                Console.WriteLine(w.Metadata.WorkerKind ?? "");
            }

            return 0;
        }

        Console.Error.WriteLine("unknown self-check");
        return ExitUsage;
    }
}