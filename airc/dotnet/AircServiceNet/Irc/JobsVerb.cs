using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>FR #11058: JOB-class read verb (VERSION allowlist only).</summary>
public static partial class JobsVerb
{
    public const string UsageAllowed = "VERSION";

    [GeneratedRegex(@"(?i)^VERSION(?:\s+(.*))?$", RegexOptions.Compiled)]
    private static partial Regex VersionHead();

    [GeneratedRegex(
        @"(?i)^(STATUS|VERSION|PUT|CHUNK|PUTEND|RUN|GETCHUNK|GET|JOB|CANCEL)(\s+.*)?$",
        RegexOptions.Compiled)]
    private static partial Regex JobVerbLine();

    public static bool LooksLikeJobVerb(string rest) => JobVerbLine().IsMatch((rest ?? "").Trim());

    public static bool TryParseVersion(string sanitized, out string jobId, out bool isVersion)
    {
        OperatorJobId.Split(sanitized, out jobId, out var rest);
        isVersion = VersionHead().IsMatch(rest ?? "");
        if (isVersion && string.IsNullOrEmpty(jobId))
        {
            jobId = OperatorJobId.EnsureJobId("");
        }

        return LooksLikeJobVerb(rest ?? "");
    }

    public static string FormatVersionLine(string machine, string aircVer) =>
        $"VERSION machine={machine} airc_ver={aircVer}";

    public static string FormatAcceptReply(string machine, string aircVer, string jobId)
    {
        var line = FormatVersionLine(machine, aircVer);
        return $"out id={jobId} seq=1 {line}\r\nDONE id={jobId} exit=0";
    }
}