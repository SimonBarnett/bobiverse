using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

public static partial class StatusVerb
{
    [GeneratedRegex(@"(?i)^id=([0-9a-f]{8})\s+(.*)$", RegexOptions.Compiled)]
    private static partial Regex LeadingId();

    [GeneratedRegex(@"(?i)^status\b", RegexOptions.Compiled)]
    private static partial Regex StatusHead();

    public static bool TryParse(string sanitized, out string jobId, out bool isStatus)
    {
        jobId = "";
        isStatus = false;
        var raw = (sanitized ?? "").Trim();
        if (string.IsNullOrEmpty(raw))
        {
            return false;
        }

        var m = LeadingId().Match(raw);
        if (m.Success)
        {
            jobId = (m.Groups[1].Value ?? "").ToLowerInvariant();
            raw = (m.Groups[2].Value ?? "").Trim();
        }

        if (!StatusHead().IsMatch(raw))
        {
            return !string.IsNullOrEmpty(jobId);
        }

        isStatus = true;
        if (string.IsNullOrEmpty(jobId))
        {
            jobId = Guid.NewGuid().ToString("N")[..8];
        }

        return true;
    }

    public static string FormatStatusLine(string machine) =>
        $"STATUS machine={machine} airc=Running bob=- airc_ver=- jeeves=-";

    public static string FormatAcceptReply(string machine, string jobId)
    {
        var line = FormatStatusLine(machine);
        return $"out id={jobId} seq=1 {line}\r\nDONE id={jobId} exit=0";
    }

    public static string FormatDenyReply(string jobId, string reason)
    {
        reason = string.IsNullOrWhiteSpace(reason) ? "not-op" : reason.Trim();
        return string.IsNullOrEmpty(jobId)
            ? $"DONE exit=126 {reason}"
            : $"DONE id={jobId} exit=126 {reason}";
    }
}