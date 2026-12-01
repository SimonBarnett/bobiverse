using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>FR #11058: allowlisted shell smoke only (full runner is Python cutover).</summary>
public static partial class ShellVerb
{
    public const string AllowlistedBody = "Write-Output ping";
    public const string UsageAllowed = "Write-Output ping";

    [GeneratedRegex(@"(?i)^\s*Write-Output\s+ping\s*$", RegexOptions.Compiled)]
    private static partial Regex AllowlistedPing();

    public static bool TryParse(string sanitized, out string jobId, out bool isAllowlisted)
    {
        OperatorJobId.Split(sanitized, out jobId, out var rest);
        isAllowlisted = !string.IsNullOrWhiteSpace(rest) && AllowlistedPing().IsMatch(rest);
        if (isAllowlisted && string.IsNullOrEmpty(jobId))
        {
            jobId = OperatorJobId.EnsureJobId("");
        }

        return !string.IsNullOrWhiteSpace(rest);
    }

    public static string FormatAcceptReply(string jobId) =>
        $"out id={jobId} seq=1 ping\r\nDONE id={jobId} exit=0";
}