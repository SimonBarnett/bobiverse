using Bobiverse.SeatWorker.Contracts;
using Bobiverse.SeatWorker.Host;

namespace SeatWorker.Host.Tests;

public class CompositionTests
{
    [Fact]
    public void Catalog_loads_cloud_cursor_export()
    {
        string workers = FindWorkersDir();
        var catalog = WorkerCatalog.Load(workers);
        Assert.Contains(catalog.Workers, w =>
            string.Equals(w.Metadata.WorkerKind, "cloud-cursor", StringComparison.OrdinalIgnoreCase));
        ISeatWorker? worker = catalog.Resolve("cloud-cursor");
        Assert.NotNull(worker);
        Assert.IsType<Bobiverse.SeatWorker.CloudCursor.CloudCursorWorker>(worker);
    }

    static string FindWorkersDir()
    {
        string baseDir = AppContext.BaseDirectory;
        for (int i = 0; i < 8; i++)
        {
            string candidate = Path.GetFullPath(Path.Combine(baseDir, "workers"));
            if (Directory.Exists(candidate)
                && Directory.GetFiles(candidate, "Bobiverse.SeatWorker.CloudCursor.dll").Length > 0)
            {
                return candidate;
            }

            baseDir = Path.GetFullPath(Path.Combine(baseDir, ".."));
        }

        throw new InvalidOperationException("workers dir with CloudCursor dll not found");
    }
}