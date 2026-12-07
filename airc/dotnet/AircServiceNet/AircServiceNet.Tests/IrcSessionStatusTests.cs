using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class IrcSessionStatusTests
{
    private static (AircServiceOptions options, AircCredentials creds, AircServiceLog log, FakeIrcTransport fake)
        MakeSession()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-net-status-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(home);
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
        return (options, creds, log, fake);
    }

  private static async Task BootstrapJoinedAsync(
        IrcSession session,
        FakeIrcTransport fake,
        CancellationToken ct)
    {
        fake.EnqueueServerLine(":ergo CAP * ACK :sasl account-notify extended-join account-tag");
        fake.EnqueueServerLine(":ergo AUTHENTICATE +");
        fake.EnqueueServerLine(":ergo 903 testbox_console");
        fake.EnqueueServerLine(":ergo 001 testbox_console :Welcome");
        fake.EnqueueServerLine(":testbox_console!u@h JOIN #testbox");
        fake.EnqueueServerLine(":ergo 353 testbox_console = #testbox :@opnick plainnick");
        fake.EnqueueServerLine(":ergo 366 testbox_console #testbox :End of /NAMES list");

        var target = new IrcTransportTarget(IrcTransportKind.Tls, "test.example", 6697);
        await fake.ConnectAsync(target, TimeSpan.FromSeconds(1), TimeSpan.FromSeconds(1), false, ct);
        var run = session.RunUntilEndAsync(ct);
        for (var i = 0; i < 80 && (!session.IsJoined || !session.NamesSynced); i++)
        {
            await Task.Delay(50, ct);
        }
    }

    [Fact]
    public async Task Status_refused_for_plain_shop_privmsg()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":plainnick!u@h PRIVMSG #testbox :STATUS");
        await Task.Delay(500, cts.Token);

        var reply = fake.Sent.LastOrDefault(l =>
            l.StartsWith("PRIVMSG plainnick", StringComparison.Ordinal));
        Assert.NotNull(reply);
        Assert.Contains("exit=126", reply, StringComparison.Ordinal);
        Assert.Contains("not-op", reply, StringComparison.Ordinal);
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Status_accepted_for_op_on_other_channel_plain_on_shop()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":ergo MODE #wonderland +o remoteop");
        fake.EnqueueServerLine(":remoteop!u@h PRIVMSG testbox_console :id=cafebabe STATUS");
        await Task.Delay(500, cts.Token);

        var sent = fake.Sent.Where(l => l.StartsWith("PRIVMSG remoteop", StringComparison.Ordinal)).ToList();
        Assert.Contains(sent, l => l.Contains("out id=cafebabe", StringComparison.Ordinal));
        Assert.Contains(sent, l => l.Contains("DONE id=cafebabe exit=0", StringComparison.Ordinal));
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Status_accepted_for_op_with_out_and_done()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG #testbox :id=deadbeef STATUS");
        await Task.Delay(500, cts.Token);

        var sent = fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)).ToList();
        Assert.Contains(sent, l => l.Contains("out id=deadbeef", StringComparison.Ordinal));
        Assert.Contains(sent, l => l.Contains("STATUS machine=testbox", StringComparison.Ordinal));
        Assert.Contains(sent, l => l.Contains("DONE id=deadbeef exit=0", StringComparison.Ordinal));
        await cts.CancelAsync();
    }
}