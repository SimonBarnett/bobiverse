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

        var hold = new ScriptSocket(new[]
        {
            ":irc CAP * ACK :sasl",
            "AUTHENTICATE +",
            ":irc 903 Bob-redqueen :SASL authentication successful",
            ":irc 001 Bob-redqueen :Welcome",
            ":Bob-redqueen JOIN #bobiverse",
            ":Bob-redqueen JOIN #wonderland",
            ":Bob-redqueen JOIN #redqueen",
        })
        { Hold = true };
        var post = new List<string>();
        var started = DateTime.UtcNow;
        using var stay = new CancellationTokenSource(TimeSpan.FromMilliseconds(700));
        try
        {
            EarDial.RunAsync(new EarDialRequest
            {
                Url = "wss://wsirc.ntsa.uk/",
                Nick = "Bob-redqueen",
                User = "bob",
                Channels = new[] { "#bobiverse", "#wonderland", "#redqueen" },
                ServerPassword = secret,
                SaslUser = "bob-redqueen",
                SaslPassword = secret,
                StopAfterJoin = false,
                RegistrationTimeout = TimeSpan.FromMilliseconds(150),
            }, hold, post.Add, stay.Token).GetAwaiter().GetResult();
        }
        catch (InvalidOperationException ex) when (ex.Message == "socket-closed")
        {
        }
        var stayed = DateTime.UtcNow - started;
        var postLog = string.Join("\n", post);
        Console.WriteLine(postLog.Contains("registration-timeout", StringComparison.Ordinal) || stayed < TimeSpan.FromMilliseconds(400) ? "post-join-timeout=yes" : "post-join-timeout=no");

        var cmdSocket = new ScriptSocket(new[]
        {
            ":irc 001 Bob-redqueen :Welcome",
            ":Bob-redqueen JOIN #redqueen",
            "@account=simon :simon!s@h PRIVMSG #redqueen :!help",
            "@account=simon :simon!s@h PRIVMSG #bobiverse :!help",
            ":simon!s@h PRIVMSG #redqueen :ping",
            ":simon!s@h PRIVMSG #redqueen :ping redqueen",
            ":simon!s@h PRIVMSG #redqueen :ping jeeves",
            ":simon!s@h PRIVMSG #bobiverse :ping",
            ":simon!s@h PRIVMSG Bob-redqueen :ping",
        });
        var heard = new List<string>();
        try
        {
            EarDial.RunAsync(new EarDialRequest
            {
                Url = "wss://wsirc.ntsa.uk/",
                Nick = "Bob-redqueen",
                User = "bob",
                Machine = "redqueen",
                Channels = new[] { "#redqueen" },
                StopAfterJoin = false,
                RegistrationTimeout = TimeSpan.FromSeconds(2),
                OnCommand = request =>
                {
                    heard.Add(request.Account + " " + request.Text);
                    return new[] { "help-ok" };
                },
            }, cmdSocket, _ => { }, CancellationToken.None).GetAwaiter().GetResult();
        }
        catch (InvalidOperationException ex) when (ex.Message == "socket-closed")
        {
        }
        var cmdBodies = cmdSocket.Sent.Select(s => s.EndsWith("\r\n", StringComparison.Ordinal) ? s.Substring(0, s.Length - 2) : s).ToList();
        var shopHelp = heard.Contains("simon !help") && cmdBodies.Contains("PRIVMSG #redqueen :help-ok");
        var otherHelp = cmdBodies.Contains("PRIVMSG #bobiverse :help-ok");
        Console.WriteLine(shopHelp && !otherHelp ? "cmd-reply=yes" : "cmd-reply=no");
        var shopPongs = cmdBodies.FindAll(line => line == "PRIVMSG #redqueen :pong").Count;
        var strayPong = cmdBodies.Any(line => line == "PRIVMSG #bobiverse :pong" || line == "PRIVMSG simon :pong");
        Console.WriteLine(shopPongs == 2 && !strayPong ? "ping-reply=yes" : "ping-reply=no");

        var place = new ScriptSocket(new[]
        {
            ":irc 001 Bob-redqueen :Welcome",
            ":Bob-redqueen JOIN #redqueen",
            ":irc 353 Bob-redqueen = #redqueen :@OpNick Bob-redqueen",
            ":OpNick!u@h PRIVMSG #redqueen :!seats",
            ":Stranger!u@h PRIVMSG #redqueen :!seats",
            ":OpNick!u@h PRIVMSG #bobiverse :!seats",
            ":OpNick!u@h PRIVMSG Bob-redqueen :!seats",
        });
        try
        {
            EarDial.RunAsync(new EarDialRequest
            {
                Url = "wss://wsirc.ntsa.uk/",
                Nick = "Bob-redqueen",
                User = "bob",
                Machine = "redqueen",
                Channels = new[] { "#redqueen" },
                StopAfterJoin = false,
                RegistrationTimeout = TimeSpan.FromSeconds(2),
                OnCommand = request => new[] { request.OpOrHalfOp ? "seats-ok" : "NACK seats: not op" },
            }, place, _ => { }, CancellationToken.None).GetAwaiter().GetResult();
        }
        catch (InvalidOperationException ex) when (ex.Message == "socket-closed")
        {
        }
        var placeBodies = place.Sent.Select(s => s.EndsWith("\r\n", StringComparison.Ordinal) ? s.Substring(0, s.Length - 2) : s).ToList();
        var channelOk = placeBodies.Contains("PRIVMSG #redqueen :seats-ok");
        var channelNack = placeBodies.Contains("PRIVMSG #redqueen :NACK seats: not op");
        var leftShop = placeBodies.Any(line => line.StartsWith("PRIVMSG #bobiverse ", StringComparison.Ordinal) || line.StartsWith("PRIVMSG OpNick ", StringComparison.Ordinal));
        Console.WriteLine(channelOk && channelNack && !leftShop ? "reply-place=yes" : "reply-place=no");
        return 0;
    }

    sealed class ScriptSocket : IEarSocket
    {
        readonly Queue<string> _frames;
        public List<string> Sent { get; } = new();
        public string Connected { get; private set; } = "";
        public bool Hold { get; init; }
        public bool IsOpen => Hold || _frames.Count > 0;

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
                if (!Hold)
                {
                    return Task.FromResult<string?>(null);
                }
                var done = new TaskCompletionSource<string?>();
                cancellationToken.Register(() => done.TrySetResult(null));
                return done.Task;
            }
            return Task.FromResult<string?>(_frames.Dequeue());
        }

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }
}
