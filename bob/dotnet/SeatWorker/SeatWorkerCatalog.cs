using System.Composition.Hosting;

namespace Bobiverse.SeatWorker;

public static class SeatWorkerCatalog
{
    public static CompositionHost Host(params Type[] parts)
    {
        var config = new ContainerConfiguration();
        foreach (var part in parts)
            config.WithPart(part);
        return config.CreateContainer();
    }

    public static ISeatWorker Cloud(CompositionHost host)
    {
        foreach (var worker in host.GetExports<ISeatWorker>())
        {
            if (string.Equals(worker.Name, "cloud", StringComparison.OrdinalIgnoreCase))
                return worker;
        }
        throw new InvalidOperationException("cloud seat worker is not in the catalog");
    }
}
