namespace Bobiverse.AircServiceNet.Irc;

public static class ControlVerbReplies
{
    public static string FormatAuthDeny(string jobId, string reason)
    {
        reason = string.IsNullOrWhiteSpace(reason) ? "not-op" : reason.Trim();
        return string.IsNullOrEmpty(jobId)
            ? $"DONE exit=126 {reason}"
            : $"DONE id={jobId} exit=126 {reason}";
    }

    public static string FormatUsage(string jobId, string verb, string allowed)
    {
        var qid = string.IsNullOrWhiteSpace(jobId) ? "00000000" : jobId.Trim().ToLowerInvariant();
        var err = $"err id={qid} seq=1 code=usage {verb} {allowed}";
        return $"{err}\r\nDONE id={qid} exit=2";
    }
}