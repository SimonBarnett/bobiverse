using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class IrcSessionHandshakeTests
{
    [Fact]
    public async Task Handshake_order_pass_cap_nick_user_and_join_after_server_echo()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-net-test-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(home);
        try
        {
            File.WriteAllText(Path.Combine(home, "ergo.password"), "server-pass\n");
            File.WriteAllText(Path.Combine(home, "console.password"), "nickserv-guid\n");
            File.WriteAllText(Path.Combine(home, "console.nickserv-ok"), "test\n");

            var options = new AircServiceOptions
            {
                Host = "test.example",
                PreferredPort = 6697,
                PortCandidates = [6697],
                Machine = "testbox",
                ResolvedNick = "testbox_console",
                ShopMode = "registered",
                Home = home,
                LogFile = Path.Combine(home, "console.log"),
            };
            var creds = AircCredentials.Load(options);
            var log = new AircServiceLog(options.LogFile, [creds.ServerPassword, creds.NickServPassword]);
            var fake = new FakeIrcTransport();

            fake.EnqueueServerLine(":ergo CAP * ACK :sasl account-notify extended-join account-tag");
            fake.EnqueueServerLine(":ergo AUTHENTICATE +");
            fake.EnqueueServerLine(":ergo 903 testbox_console");
            fake.EnqueueServerLine(":ergo 001 testbox_console :Welcome");
            fake.EnqueueServerLine(":testbox_console!u@h JOIN #testbox");

            using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            var target = new IrcTransportTarget(IrcTransportKind.Tls, "test.example", 6697);
            await fake.ConnectAsync(target, TimeSpan.FromSeconds(1), TimeSpan.FromSeconds(1), false, cts.Token);

            var session = new IrcSession(options, creds, log, fake, target, cts.Token);
            var run = session.RunUntilEndAsync(cts.Token);
            for (var i = 0; i < 50 && !session.IsJoined; i++)
            {
                await Task.Delay(100, cts.Token);
            }

            await cts.CancelAsync();

            Assert.True(session.IsRegistered);
            Assert.True(session.IsJoined);
            var sent = fake.Sent;
            Assert.Contains(sent, l => l.StartsWith("PASS ", StringComparison.Ordinal));
            Assert.Contains(sent, l => l.StartsWith("CAP REQ", StringComparison.Ordinal));
            Assert.Contains(sent, l => l == "NICK testbox_console");
            Assert.Contains(sent, l => l.StartsWith("USER testbox_console", StringComparison.Ordinal));
            Assert.Contains(sent, l => l == "CAP END");
            Assert.Contains(sent, l => l == "JOIN #testbox");

            var logText = File.ReadAllText(options.LogFile!);
            Assert.Contains("registered nick=testbox_console", logText, StringComparison.Ordinal);
            Assert.Contains("joined channel=#testbox", logText, StringComparison.Ordinal);
            Assert.DoesNotContain("server-pass", logText, StringComparison.Ordinal);
            Assert.DoesNotContain("nickserv-guid", logText, StringComparison.Ordinal);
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