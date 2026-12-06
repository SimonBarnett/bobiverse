namespace Jeeves.Host;

/// <summary>
/// IRC session. The only production transport is a websocket on port 443.
/// Reader-stale sample 1 stays Running and leaves the socket open.
/// Sample 2 reconnects in process and JOINs. This type never ends the process.
/// </summary>
public sealed class IrcSession
{
    public string State { get; private set; } = "stopped";
    public bool SocketOpen { get; private set; }
    public bool Joined { get; private set; }
    public List<string> LogLines { get; } = new();
    public int Reconnects { get; private set; }
    public string? TransportRefusal { get; private set; }

    public bool TryOpen(string url)
    {
        TransportRefusal = RefuseTransport(url);
        if (TransportRefusal is not null)
        {
            return false;
        }
        SocketOpen = true;
        State = "Running";
        return true;
    }

    public static string? RefuseTransport(string url)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri))
        {
            return "irc transport must be a websocket uri on port 443";
        }
        if (!string.Equals(uri.Scheme, "wss", StringComparison.OrdinalIgnoreCase))
        {
            return "irc transport must be a websocket on port 443";
        }
        if (uri.Port != 443 && uri.Port != -1)
        {
            return "irc transport port must be 443";
        }
        return null;
    }

    public void OnReaderStale(int sample)
    {
        LogLines.Add($"reader stale sample {sample}");
        if (sample <= 1)
        {
            State = "Running";
            return;
        }
        Reconnects++;
        Joined = false;
        State = "Running";
        SocketOpen = true;
        JoinShops();
    }

    public void JoinShops()
    {
        Joined = true;
        LogLines.Add("JOIN shops");
    }

    public void OnNickTaken()
    {
        State = "nick-taken";
        SocketOpen = false;
    }
}
