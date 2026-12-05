namespace BobEar.Host.Checks;

public static class DialChecks
{
    public static int Run()
    {
        const string secret = "super-secret-value";
        var lines = new List<string>();
        var socket = new ScriptSocket(new[]
        {
            ":irc CAP * ACK :sasl",
            "AUTHENTICATE +",
            ":irc 903 Bob-redqueen :SASL authentication successful",
            ":irc 001 Bob-redqueen :Welcome",
            ":Bob-redqueen JOIN #bobiverse",
            ":Bob-redqueen JOIN #wonderland",
            ":Bob-redqueen JOIN #redqueen",
        });
        var req = new EarDialRequest
        {
            Url = "wss://wsirc.ntsa.uk/",
            Nick = "Bob-redqueen",
            User = "bob",
            Channels = new[] { "#bobiverse", "#wonderland", "#redqueen" },
            ServerPassword = secret,
            SaslUser = "bob-redqueen",
            SaslPassword = secret,
            StopAfterJoin = true,
            RegistrationTimeout = TimeSpan.FromSeconds(2),
        };
        EarDial.RunAsync(req, socket, lines.Add, CancellationToken.None).GetAwaiter().GetResult();
        var log = string.Join("\n", lines);
        Console.WriteLine(log);
        Console.WriteLine(log.Contains(secret, StringComparison.Ordinal) ? "secret-in-log=yes" : "secret-in-log=no");
        Console.WriteLine(socket.Sent.Any(s => s.StartsWith("PASS ", StringComparison.Ordinal) && s.Contains(secret, StringComparison.Ordinal)) ? "pass-sent=yes" : "pass-sent=no");
        var bodies = socket.Sent.Select(s => s.EndsWith("\r\n", StringComparison.Ordinal) ? s.Substring(0, s.Length - 2) : s).ToList();
        Console.WriteLine(bodies.Any(s => s.StartsWith("AUTHENTICATE ", StringComparison.Ordinal) && s != "AUTHENTICATE PLAIN" && !s.Contains(secret, StringComparison.Ordinal)) ? "sasl-sent=yes" : "sasl-sent=no");
        var plainAt = bodies.FindIndex(s => s == "AUTHENTICATE PLAIN");
        var capEndAt = bodies.FindIndex(s => s == "CAP END");
        var nickAt = bodies.FindIndex(s => s.StartsWith("NICK ", StringComparison.Ordinal));
        Console.WriteLine(plainAt >= 0 && capEndAt > plainAt && nickAt > capEndAt ? "nick-after-sasl=yes" : "nick-after-sasl=no");
        var crlf = socket.Sent.Count > 0 && socket.Sent.All(s => s.EndsWith("\r\n", StringComparison.Ordinal) && !s.Substring(0, s.Length - 2).Contains('\r') && !s.Substring(0, s.Length - 2).Contains('\n'));
        Console.WriteLine(crlf ? "crlf=yes" : "crlf=no");
        Console.WriteLine("connect=" + socket.Connected);
        return 0;
    }

    sealed class ScriptSocket : IEarSocket
    {
        readonly Queue<string> _frames;
        public List<string> Sent { get; } = new();
        public string Connected { get; private set; } = "";

        public ScriptSocket(IEnumerable<string> frames) => _frames = new Queue<string>(frames);

        public Task ConnectAsync(Uri uri, CancellationToken cancellationToken)
        {
            Connected = uri.ToString();
            return Task.CompletedTask;
        }

        public Task SendTextAsync(string line, CancellationToken cancellationToken)
        {
            Sent.Add(line);
            return Task.CompletedTask;
        }

        public Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
        {
            if (_frames.Count == 0)
            {
                return Task.FromResult<string?>(null);
            }
            return Task.FromResult<string?>(_frames.Dequeue());
        }

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }
}
