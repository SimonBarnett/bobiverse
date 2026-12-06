using System.ComponentModel.Composition;
using System.ComponentModel.Composition.Hosting;
using BobEar.Contracts;

namespace BobEar.Host;

public sealed class CommandCatalog
{
    CompositionContainer? _container;
    SeatMakers? _makers;
    public List<Lazy<IEarCommand, ICommandMetadata>> Commands { get; } = new();
    public List<Lazy<ISeatType, ISeatMetadata>> Seats { get; } = new();
    public List<string> Rejected { get; } = new();

    public static CommandCatalog Load(string directory)
    {
        var found = new CommandCatalog();
        if (!Directory.Exists(directory))
        {
            return found;
        }
        var dlls = Directory.GetFiles(directory, "BobEar.*.dll")
            .Where(path => !Path.GetFileName(path).StartsWith("BobEar.Contracts", StringComparison.OrdinalIgnoreCase))
            .Where(path => !Path.GetFileName(path).StartsWith("BobEar.Host", StringComparison.OrdinalIgnoreCase))
            .Where(path => !path.EndsWith(".resources.dll", StringComparison.OrdinalIgnoreCase))
            .ToArray();
        if (dlls.Length == 0)
        {
            return found;
        }
        var catalog = new AggregateCatalog();
        foreach (var path in dlls)
        {
            try
            {
                catalog.Catalogs.Add(new AssemblyCatalog(path));
            }
            catch (Exception)
            {
                found.Rejected.Add(Path.GetFileNameWithoutExtension(path));
            }
        }
        found._container = new CompositionContainer(catalog);
        var container = found._container;
        found._makers = new SeatMakers();
        container.ComposeParts(found._makers);
        foreach (var part in container.GetExports<IEarCommand, ICommandMetadata>())
        {
            if (!Keep(part.Metadata.CommandName, part.Metadata.Syntax, part.Metadata.Help, found))
            {
                continue;
            }
            if (part.Metadata.CommandName.Equals("bored", StringComparison.OrdinalIgnoreCase))
            {
                found.Rejected.Add("bored");
                continue;
            }
            found.Commands.Add(part);
        }
        foreach (var part in container.GetExports<ISeatType, ISeatMetadata>())
        {
            if (!Keep(part.Metadata.SeatType, part.Metadata.Syntax, part.Metadata.Help, found))
            {
                continue;
            }
            found.Seats.Add(part);
        }
        return found;
    }

    static bool Keep(string name, string syntax, string help, CommandCatalog found)
    {
        if (string.IsNullOrWhiteSpace(name) || string.IsNullOrWhiteSpace(syntax) || string.IsNullOrWhiteSpace(help))
        {
            found.Rejected.Add(string.IsNullOrWhiteSpace(name) ? "(blank)" : name);
            return false;
        }
        return true;
    }

    public IReadOnlyList<string> Dispatch(IEarHost host, EarRequest request)
    {
        var token = (request.Text ?? "").Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries).FirstOrDefault() ?? "";
        var name = token.TrimStart('!');
        var part = Commands.FirstOrDefault(item => item.Metadata.CommandName.Equals(name, StringComparison.OrdinalIgnoreCase));
        if (part == null)
        {
            return Array.Empty<string>();
        }
        return part.Value.Execute(host, request);
    }

    public ComposedSeat? Compose(string seatType)
    {
        var maker = _makers?.Makers.FirstOrDefault(item => item.Metadata.SeatType.Equals(seatType, StringComparison.OrdinalIgnoreCase));
        if (maker == null)
        {
            return null;
        }
        return new ComposedSeat(maker.Metadata.SeatType, maker.CreateExport());
    }
}

public sealed class ComposedSeat : IDisposable
{
    readonly ExportLifetimeContext<ISeatType> _life;

    internal ComposedSeat(string type, ExportLifetimeContext<ISeatType> life)
    {
        Type = type;
        _life = life;
    }

    public string Type { get; }
    public ISeatType Value => _life.Value;

    public void Dispose() => _life.Dispose();
}

sealed class SeatMakers
{
    [ImportMany]
    public IEnumerable<ExportFactory<ISeatType, ISeatMetadata>> Makers { get; set; } = Array.Empty<ExportFactory<ISeatType, ISeatMetadata>>();
}
