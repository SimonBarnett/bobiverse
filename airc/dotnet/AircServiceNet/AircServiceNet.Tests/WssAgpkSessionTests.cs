using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class WssAgpkSessionTests
{
    [Fact]
    public async Task Wss_handshake_logs_transport_wss_and_sends_agpk_after_names_end()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-wss-test-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(home);
        try
        {
            ConsoleSealIdentity.EnsureIdentity(home);
            var expectedAgpk = ConsoleSealIdentity.AgpkPrivmsgBody(home);
            Assert.NotNull(expectedAgpk);
            Assert.StartsWith("AGPK v1 ", expectedAgpk, StringComparison.Ordinal);

            File.WriteAllText(Path.Combine(home, "ergo.password"), "server-pass\n");
            File.WriteAllText(Path.Combine(home, "console.password"), "nickserv-guid\n");
            File.WriteAllText(Path.Combine(home, "console.nickserv-ok"), "test\n");

            var options = new AircServiceOptions
            {
                Host = "irc.ntsa.uk",
                PreferredPort = 993,
                PortCandidates = [993],
                Machine = "flamingo",
                ResolvedNick = "flamingo_console",
                ShopMode = "wonderland",
                Home = home,
                LogFile = Path.Combine(home, "console.log"),
                TransportOrder = "wss,tls",
                WssUrl = "wss://wsirc.ntsa.uk",
            };
            var creds = AircCredentials.Load(options);
            var log = new AircServiceLog(options.LogFile, [creds.ServerPassword, creds.NickServPassword]);
            var fake = new FakeIrcTransport { Kind = IrcTransportKind.Wss };
            var target = new IrcTransportTarget(IrcTransportKind.Wss, options.WssUrl!, 443);

            fake.EnqueueServerLine(":ergo 001 flamingo_console :Welcome");
            fake.EnqueueServerLine(":flamingo_console!u@h JOIN #wonderland");
            fake.EnqueueServerLine(":ergo 353 flamingo_console = #wonderland :flamingo_console");
            fake.EnqueueServerLine(":ergo 366 flamingo_console #wonderland :End of /NAMES list");

            using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            await fake.ConnectAsync(target, TimeSpan.FromSeconds(1), TimeSpan.FromSeconds(1), false, cts.Token);

            var session = new IrcSession(options, creds, log, fake, target, cts.Token);
            _ = session.RunUntilEndAsync(cts.Token);
            for (var i = 0; i < 40 && !fake.Sent.Any(l => l.StartsWith("PRIVMSG #wonderland :AGPK v1 ", StringComparison.Ordinal)); i++)
            {
                await Task.Delay(50, cts.Token);
            }

            await cts.CancelAsync();

            Assert.Contains(fake.Sent, l => l.StartsWith("PRIVMSG #wonderland :AGPK v1 ", StringComparison.Ordinal));
            var logText = File.ReadAllText(options.LogFile!);
            Assert.Contains("transport=wss", logText, StringComparison.Ordinal);
            Assert.Contains("agpk-announced", logText, StringComparison.Ordinal);
        }
        finally
        {
            try
            {
                Directory.Delete(home, true);
            }
            catch (IOException)
            {
            }
        }
    }
}