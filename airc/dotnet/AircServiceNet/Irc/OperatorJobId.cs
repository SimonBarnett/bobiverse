using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>FR #2570: optional leading id=&lt;8 hex&gt; before console verbs.</summary>
public static partial class OperatorJobId
{
    [GeneratedRegex(@"(?i)^id=([0-9a-f]{8})\s+(.*)$", RegexOptions.Compiled)]
    private static partial Regex LeadingId();

    public static void Split(string sanitized, out string jobId, out string rest)
    {
        jobId = "";
        rest = (sanitized ?? "").Trim();
        if (string.IsNullOrEmpty(rest))
        {
            return;
        }

        var m = LeadingId().Match(rest);
        if (!m.Success)
        {
            return;
        }

        jobId = (m.Groups[1].Value ?? "").ToLowerInvariant();
        rest = (m.Groups[2].Value ?? "").Trim();
    }

    public static string EnsureJobId(string jobId) =>
        string.IsNullOrWhiteSpace(jobId) ? Guid.NewGuid().ToString("N")[..8] : jobId.Trim().ToLowerInvariant();
}