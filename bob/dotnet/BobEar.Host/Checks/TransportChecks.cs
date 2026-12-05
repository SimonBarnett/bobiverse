namespace BobEar.Host.Checks;

public static class TransportChecks
{
    public static int Run(string[] args)
    {
        foreach (var url in new[] { "irc://irc.example:6667/", "ircs://irc.example:6697/", "wss://irc.example:6697/", "wss://wsirc.ntsa.uk/" })
        {
            var sessions = new NickSessions();
            sessions.Open("Bob-redqueen", url);
            Console.WriteLine(sessions.Dials[0]);
        }
        var table = new NickSessions();
        table.Open("Bob-redqueen", "wss://wsirc.ntsa.uk/");
        table.Open("redqueen-cursor1", "wss://wsirc.ntsa.uk/");
        table.Open("redqueen-cursor1", "wss://wsirc.ntsa.uk/");
        Console.WriteLine("count=" + table.Count);
        table.Close("redqueen-cursor1");
        Console.WriteLine(table.IsOpen("redqueen-cursor1") ? "seat=open" : "seat=closed");
        Console.WriteLine(table.IsOpen("Bob-redqueen") ? "ear=open" : "ear=closed");
        table.Open("redqueen-cursor1", "wss://wsirc.ntsa.uk/");
        Console.WriteLine("count=" + table.Count);
        var src = File.ReadAllText(HostChecks.FindSource("WssIrcSession.cs"));
        Console.WriteLine(src.Contains("6667", StringComparison.Ordinal) ? "cleartext-constant=listed" : "cleartext-constant=absent");
        Console.WriteLine(src.Contains("new TcpClient", StringComparison.Ordinal) ? "tcp=yes" : "tcp=no");
        Console.WriteLine(src.Contains("SslStream", StringComparison.Ordinal) ? "direct-tls=yes" : "direct-tls=no");
        return 0;
    }
}
