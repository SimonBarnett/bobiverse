using System.Reflection;
using Xunit;

namespace Bobiverse.AgentIrc.Tests;

/// <summary>FR #9973: scaffold produces a class library consumers can reference.</summary>
public sealed class ScaffoldTests
{
    [Fact]
    public void Assembly_name_is_agentirc()
    {
        var asm = typeof(AgentIrcPackage).Assembly;
        Assert.Equal("AgentIrc", asm.GetName().Name);
    }

    [Fact]
    public void Package_metadata_documents_bobiverse_path()
    {
        Assert.Equal("AgentIrc", AgentIrcPackage.AssemblyProductName);
        Assert.Equal("bob/dotnet/AgentIrc", AgentIrcPackage.PackagePath);
        Assert.StartsWith("9973", AgentIrcPackage.ScaffoldFr);
    }
}