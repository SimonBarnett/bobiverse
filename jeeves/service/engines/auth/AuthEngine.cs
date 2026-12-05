using Jeeves.Contracts;

namespace Jeeves.Engine.Auth;

public sealed class AuthEngine : IAuthEngine
{
    public IReadOnlySet<string> Owners { get; init; } = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    public IReadOnlySet<string> Monitors { get; init; } = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "monitoring" };
    public IReadOnlySet<string> FocusMutators { get; init; } = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

    public string Classify(string nick, string account)
    {
        var acct = (account ?? "").Trim().ToLowerInvariant();
        var name = (nick ?? "").Trim();
        var low = name.ToLowerInvariant();
        if (acct.Length > 0 && Owners.Contains(acct)) return "owner";
        if (low.StartsWith("bob-", StringComparison.Ordinal))
        {
            if (acct.Length > 0 && acct != low && !acct.StartsWith("bob-", StringComparison.Ordinal))
            {
                return "none";
            }
            return "ear";
        }
        if (Monitors.Contains(acct) || Monitors.Contains(low)) return "monitor";
        if (FocusMutators.Contains(acct) || FocusMutators.Contains(low)) return "allowlist";
        return "none";
    }

    public bool May(string command, string nick, string account) => true;

    public string DeniedLine(string command) => command + ": denied (ops or halfops required)";

    public bool RegisterAllowed(bool opOrHalfop) => opOrHalfop;
}
