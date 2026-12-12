using System.ComponentModel.Composition;
using System.ComponentModel.Composition.Hosting;
using Bobiverse.SeatWorker.Contracts;

namespace Bobiverse.SeatWorker.Host;

public sealed class WorkerCatalog
{
    readonly CompositionContainer? _container;
    public List<Lazy<ISeatWorker, ISeatWorkerMetadata>> Workers { get; } = new();

    WorkerCatalog(CompositionContainer container)
    {
        _container = container;
        foreach (var part in container.GetExports<ISeatWorker, ISeatWorkerMetadata>())
        {
            Workers.Add(part);
        }
    }

    public static WorkerCatalog Load(string workersDir)
    {
        if (!Directory.Exists(workersDir))
        {
            return new WorkerCatalog(new CompositionContainer());
        }

        var dlls = Directory.GetFiles(workersDir, "Bobiverse.SeatWorker.*.dll")
            .Where(p => !p.EndsWith(".resources.dll", StringComparison.OrdinalIgnoreCase))
            .Where(p => !Path.GetFileName(p).StartsWith("Bobiverse.SeatWorker.Contracts", StringComparison.OrdinalIgnoreCase))
            .Where(p => !Path.GetFileName(p).StartsWith("Bobiverse.SeatWorker.Host", StringComparison.OrdinalIgnoreCase))
            .ToArray();
        if (dlls.Length == 0)
        {
            return new WorkerCatalog(new CompositionContainer());
        }

        var catalog = new AggregateCatalog();
        foreach (string path in dlls)
        {
            try
            {
                catalog.Catalogs.Add(new AssemblyCatalog(path));
            }
            catch
            {
                // skip bad assembly
            }
        }

        return new WorkerCatalog(new CompositionContainer(catalog));
    }

    public ISeatWorker? Resolve(string workerKind)
    {
        string want = (workerKind ?? "").Trim();
        foreach (var lazy in Workers)
        {
            string kind = lazy.Metadata.WorkerKind ?? "";
            if (kind.Equals(want, StringComparison.OrdinalIgnoreCase))
            {
                return lazy.Value;
            }
        }

        return null;
    }
}