using Jeeves.Contracts;

namespace Jeeves.Engine.Auth;

public sealed class AuthEngine : IAuthEngine
{
    public IReadOnlySet<string> Owners { get; init; } = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "simon" };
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

    public bool May(string command, string nick, string account)
    {
        var kind = Classify(nick, account);
        var ops = kind is "owner" or "ear" or "monitor";
        return command switch
        {
            "help" or "status" or "ping" or "focus-read" or "ignore-read" => true,
            "focus" => ops || kind == "allowlist",
            "register" => false,
            _ => ops,
        };
    }

    public string DeniedLine(string command) => command switch
    {
        "ignore" => "ignore: denied (simon or bob-* ops only)",
        "focus" => "focus: denied (owner account required)",
        "resync" => "resync: denied (simon or bob-* ops only)",
        "build" => "build: denied (simon or bob-* ops only)",
        "assign" => "assign: denied (simon or bob-* ops only)",
        "cleargiveup" => "cleargiveup: denied (simon or bob-* ops only)",
        "pin" => "pin: denied (simon or bob-* ops only)",
        _ => command + ": denied",
    };

    public bool RegisterAllowed(bool opOrHalfop) => opOrHalfop;
}
