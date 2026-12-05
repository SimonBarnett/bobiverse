namespace BobEar.Host;

public static class TransportPolicy
{
    public static string? Refuse(string url)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri))
        {
            return "bad-url";
        }
        if (!uri.Scheme.Equals("wss", StringComparison.OrdinalIgnoreCase) || uri.Port != 443)
        {
            return "not-wss-443";
        }
        return null;
    }
}

public sealed class NickSessions
{
    readonly Dictionary<string, string> _open = new(StringComparer.OrdinalIgnoreCase);
    public List<string> Dials { get; } = new();

    public bool Open(string nick, string url)
    {
        var why = TransportPolicy.Refuse(url);
        Dials.Add((why is null ? "ok" : "refuse") + " " + nick + " " + url);
        if (why is not null)
        {
            return false;
        }
        if (_open.ContainsKey(nick))
        {
            return true;
        }
        _open[nick] = url;
        return true;
    }

    public void Close(string nick) => _open.Remove(nick);

    public bool IsOpen(string nick) => _open.ContainsKey(nick);

    public int Count => _open.Count;
}
