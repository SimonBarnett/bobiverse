namespace BobEar.Host.Checks;

public static class ReconnectChecks
{
    public static int Run(string[] args)
    {
        var lines = new List<string>();
        var opened = 0;
        var req = new EarDialRequest
        {
            Url = "wss://wsirc.ntsa.uk/",
            Nick = "Bob-marchhare",
            User = "bob",
            Channels = new[] { "#bobiverse" },
            RegistrationTimeout = TimeSpan.FromMilliseconds(50),
        };
        EarDial.RunForever(
            req,
            () =>
            {
                opened++;
                return new ClosedSocket();
            },
            lines.Add,
            CancellationToken.None,
            TimeSpan.Zero,
            2).GetAwaiter().GetResult();
        var log = string.Join("\n", lines);
        var fails = 0;
        foreach (var line in lines)
        {
            if (line.StartsWith("connect-fail cause=InvalidOperationException", StringComparison.Ordinal))
            {
                fails++;
            }
        }
        var ok = opened == 2
            && fails == 2
            && log.Contains("reconnect attempt=1 in 0s", StringComparison.Ordinal)
            && log.Contains("reconnect stopped", StringComparison.Ordinal);
        Console.WriteLine(ok ? "reconnect=yes" : "reconnect=no");
        Console.WriteLine("opened=" + opened);
        Console.WriteLine("fails=" + fails);
        return ok ? 0 : 1;
    }

    sealed class ClosedSocket : IEarSocket
    {
        public bool IsOpen => false;

        public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) =>
            throw new InvalidOperationException("registration-timeout");

        public Task SendTextAsync(string line, CancellationToken cancellationToken) =>
            Task.CompletedTask;

        public Task<string?> ReceiveTextAsync(CancellationToken cancellationToken) =>
            Task.FromResult<string?>(null);

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }
}
