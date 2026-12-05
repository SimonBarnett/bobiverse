using System.Composition.Hosting;
using System.Reflection;
using System.Runtime.Loader;
using Jeeves.Contracts;

namespace Jeeves.Host;

public sealed class CommandLoadContext : AssemblyLoadContext
{
    public CommandLoadContext() : base(isCollectible: false) { }

    protected override Assembly? Load(AssemblyName assemblyName)
    {
        if (string.Equals(assemblyName.Name, "Jeeves.Contracts", StringComparison.Ordinal))
        {
            return typeof(IJeevesCommand).Assembly;
        }
        return null;
    }
}

public static class CommandCatalog
{
    public static IReadOnlyList<IJeevesCommand> Load(string directory)
    {
        if (!Directory.Exists(directory))
        {
            return Array.Empty<IJeevesCommand>();
        }
        var dlls = Directory.GetFiles(directory, "*.dll")
            .Where(p => !Path.GetFileName(p).StartsWith("Jeeves.Contracts", StringComparison.OrdinalIgnoreCase))
            .Where(p => !Path.GetFileName(p).EndsWith(".resources.dll", StringComparison.OrdinalIgnoreCase))
            .ToArray();
        if (dlls.Length == 0)
        {
            return Array.Empty<IJeevesCommand>();
        }
        var alc = new CommandLoadContext();
        var assemblies = dlls.Select(alc.LoadFromAssemblyPath).ToArray();
        var config = new ContainerConfiguration().WithAssemblies(assemblies);
        using var container = config.CreateContainer();
        return container.GetExports<IJeevesCommand>().ToArray();
    }
}
