using Jeeves.Contracts;

namespace Jeeves.Host;

public static class FailurePath
{
    static readonly Dictionary<string, int> Seen = new(StringComparer.Ordinal);
    static readonly object Gate = new();

    public static void CommandThrew(IHostApi api, Exception ex)
    {
        var sig = "command:" + ex.GetType().Name + ":" + ex.Message;
        Note(api, sig, ex.Message, announce: true);
    }

    public static void ServiceFault(IHostApi api, string where, Exception ex, bool ircUp)
    {
        Note(api, "service:" + where + ":" + ex.GetType().Name, ex.Message, ircUp);
    }

    public static void ServiceStop(IHostApi api, bool ircUp)
    {
        Note(api, "service-stop", "service stop", ircUp);
    }

    static void Note(IHostApi api, string signature, string body, bool announce)
    {
        api.Log(signature + " " + body);
        int n;
        lock (Gate)
        {
            Seen.TryGetValue(signature, out n);
            Seen[signature] = n + 1;
        }
        if (n == 0)
        {
            api.Intake(signature, body);
        }
        if (announce)
        {
            api.Announce(signature);
        }
    }
}
