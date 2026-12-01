using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

public static partial class StatusVerb
{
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

        OperatorJobId.Split(raw, out jobId, out raw);

        if (!StatusHead().IsMatch(raw))
        {
            return !string.IsNullOrEmpty(jobId);
        }

        isStatus = true;
        if (string.IsNullOrEmpty(jobId))
        {
            jobId = OperatorJobId.EnsureJobId("");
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

    public static string FormatDenyReply(string jobId, string reason) =>
        ControlVerbReplies.FormatAuthDeny(jobId, reason);
}