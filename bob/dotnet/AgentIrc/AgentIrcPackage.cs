namespace Bobiverse.AgentIrc;

/// <summary>
/// AgentIRC package marker. FR #9973 scaffold; FR #9974 WSS session + Send/outbox APIs; FR #9976 NotBusy tracker; listen in #9975.
/// </summary>
public static class AgentIrcPackage
{
    /// <summary>Public assembly / PE name (<c>AgentIrc.dll</c>).</summary>
    public const string AssemblyProductName = "AgentIrc";

    /// <summary>Repo-relative source path vendored from bobiverse.</summary>
    public const string PackagePath = "bob/dotnet/AgentIrc";

    /// <summary>Originating scaffold FR (documentation only).</summary>
    public const string ScaffoldFr = "9973";
}