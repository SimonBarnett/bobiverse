// FR #9977: strip host-reserved flags; preserve agent CLI argv.
namespace Bobiverse.WorkerNet;

internal static class AgentArgvPassthrough
{
    private static readonly HashSet<string> HostFlags = new(StringComparer.OrdinalIgnoreCase)
    {
        "--version", "--help", "-h", "--mode", "--install-root", "--machine-id", "--agent",
        "--list-agents", "--dry-run", "--echo",
        "--self-test-irc", "--selftest-spawn", "--self-test-outbox", "--selftest-cursor",
        "--selftest-opencode", "--self-test-fuel", "--self-test-agentirc",
    };

    private static readonly HashSet<string> HostFlagsWithValue = new(StringComparer.OrdinalIgnoreCase)
    {
        "--mode", "--install-root", "--machine-id", "--agent",
    };

    internal static List<string> StripHostReserved(IReadOnlyList<string> args)
    {
        var passthrough = new List<string>();
        for (var i = 0; i < args.Count; i++)
        {
            var a = args[i] ?? "";
            if (HostFlags.Contains(a))
            {
                if (HostFlagsWithValue.Contains(a) && i + 1 < args.Count)
                {
                    i++;
                }

                continue;
            }

            passthrough.Add(a);
        }

        return passthrough;
    }
}