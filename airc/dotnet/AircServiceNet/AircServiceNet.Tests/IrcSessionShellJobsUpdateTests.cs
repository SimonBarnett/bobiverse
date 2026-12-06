using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class IrcSessionShellJobsUpdateTests
{
    private static (AircServiceOptions options, AircCredentials creds, AircServiceLog log, FakeIrcTransport fake)
        MakeSession()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-net-cs04-" + Guid.NewGuid().ToString("N"));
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
        _ = session.RunUntilEndAsync(ct);
        for (var i = 0; i < 80 && (!session.IsJoined || !session.NamesSynced); i++)
        {
            await Task.Delay(50, ct);
        }
    }

    [Fact]
    public async Task Shell_refused_for_plain_shop_privmsg()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":plainnick!u@h PRIVMSG #testbox :Write-Output ping");
        await Task.Delay(500, cts.Token);

        var reply = fake.Sent.LastOrDefault(l =>
            l.StartsWith("PRIVMSG plainnick", StringComparison.Ordinal));
        Assert.NotNull(reply);
        Assert.Contains("exit=126", reply, StringComparison.Ordinal);
        Assert.Contains("not-op", reply, StringComparison.Ordinal);
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Shop_offer_is_not_a_shell()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":jeeves!u@h PRIVMSG #testbox :redqueen-cursor2: FR SimonBarnett/bobiverse#12193 https://github.com/SimonBarnett/bobiverse/issues/12193");
        await Task.Delay(500, cts.Token);

        Assert.DoesNotContain(fake.Sent, l => l.Contains("12193", StringComparison.Ordinal) || l.StartsWith("PRIVMSG jeeves", StringComparison.Ordinal));
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Shell_runs_powershell_on_shop()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(30));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG #testbox :Write-Output shell-ok");
        for (var i = 0; i < 40; i++)
        {
            await Task.Delay(250, cts.Token);
            var replies = string.Join("\n", fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)));
            if (replies.Contains("DONE", StringComparison.Ordinal) && replies.Contains("shell-ok", StringComparison.Ordinal))
            {
                Assert.Contains("exit=0", replies, StringComparison.Ordinal);
                await cts.CancelAsync();
                return;
            }
        }

        Assert.Fail("expected shell DONE with shell-ok output");
    }

    [Fact]
    public async Task Shell_accepted_for_allowlisted_ping()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG #testbox :id=deadbeef Write-Output ping");
        for (var i = 0; i < 40; i++)
        {
            await Task.Delay(250, cts.Token);
            var sent = fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)).ToList();
            var joined = string.Join("\n", sent);
            if (joined.Contains("DONE id=deadbeef exit=0", StringComparison.Ordinal)
                && joined.Contains(" ping", StringComparison.Ordinal))
            {
                Assert.Contains(sent, l => l.Contains("out id=deadbeef", StringComparison.Ordinal));
                await cts.CancelAsync();
                return;
            }
        }

        Assert.Fail("expected shell ping DONE");
    }

    [Fact]
    public async Task Shell_query_runs_powershell()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(40));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG testbox_console :id=c0ffee01 Write-Output remote-ok");
        var deadline = DateTime.UtcNow.AddSeconds(25);
        while (DateTime.UtcNow < deadline)
        {
            if (fake.Sent.Any(l => l.Contains("DONE id=c0ffee01", StringComparison.Ordinal)))
            {
                break;
            }

            await Task.Delay(200, cts.Token);
        }

        var sent = fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)).ToList();
        Assert.Contains(sent, l => l.Contains("remote-ok", StringComparison.Ordinal));
        Assert.Contains(sent, l => l.Contains("DONE id=c0ffee01 exit=0", StringComparison.Ordinal));
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Version_refused_for_job_unknown()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG #testbox :JOB id=abcd1234");
        await Task.Delay(500, cts.Token);

        var replies = string.Join("\n", fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)));
        Assert.Contains("code=usage JOB", replies, StringComparison.Ordinal);
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Version_accepted_for_op()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG #testbox :id=cafebabe VERSION");
        await Task.Delay(500, cts.Token);

        var sent = fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)).ToList();
        Assert.Contains(sent, l => l.Contains("VERSION machine=testbox", StringComparison.Ordinal));
        Assert.Contains(sent, l => l.Contains("DONE id=cafebabe exit=0", StringComparison.Ordinal));
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Update_refused_for_unknown_product()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG #testbox :UPDATE bogus");
        await Task.Delay(500, cts.Token);

        var replies = string.Join("\n", fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)));
        Assert.Contains("code=usage UPDATE", replies, StringComparison.Ordinal);
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Update_accepted_for_airc_stub()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":opnick!u@h PRIVMSG #testbox :id=11223344 UPDATE airc");
        await Task.Delay(500, cts.Token);

        var sent = fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)).ToList();
        Assert.Contains(sent, l => l.Contains("UPDATE accepted", StringComparison.Ordinal));
        Assert.Contains(sent, l => l.Contains("product=airc", StringComparison.Ordinal));
        Assert.Contains(sent, l => l.Contains("DONE id=11223344 exit=0", StringComparison.Ordinal));
        await cts.CancelAsync();
    }
}