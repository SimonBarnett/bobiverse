namespace Bobiverse.AircServiceNet.Irc;

/// <summary>FR #11799: operator shell (PowerShell default, cmd:, psb64:).</summary>
public static class ShellVerb
{
    public const string UsageAllowed = "PowerShell | cmd: ... | psb64: ...";

    public static bool TryParse(string sanitized, out string jobId)
    {
        jobId = "";
        OperatorJobId.Split(sanitized, out jobId, out var rest);
        if (string.IsNullOrWhiteSpace(rest))
        {
            return false;
        }

        return !JobsVerb.LooksLikeJobVerb(rest);
    }
}