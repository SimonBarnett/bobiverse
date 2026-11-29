namespace Bobiverse.AgentIrc;

/// <summary>
/// FR #9973 scaffold marker. IRC session, listen.txt, and NotBusy APIs land in child FRs (#9974+).
/// </summary>
public static class AgentIrcPackage
{
    /// <summary>Public assembly / PE name (<c>AgentIrc.dll</c>).</summary>
    public const string AssemblyProductName = "AgentIrc";

    /// <summary>Repo-relative source path vendored from bobiverse.</summary>
    public const string PackagePath = "bob/dotnet/AgentIrc";

    /// <summary>Originating scaffold FR (documentation only).</summary>
    public const string ScaffoldFr = "9973";

    /// <summary>Session API FR (documentation only).</summary>
    public const string SessionFr = "9974";
}