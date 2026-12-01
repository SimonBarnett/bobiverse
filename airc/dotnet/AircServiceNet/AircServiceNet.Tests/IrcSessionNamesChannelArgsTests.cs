using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

/// <summary>
/// FR #11193: pin IRC 353/366 channel arg indexing (args[1] or args[2] after =/@/*; not args[0] nick).
/// Harvest must cite this class or IrcSessionShellJobsUpdateTests; WssAgpkSessionTests ships with FR #11055.
/// </summary>
public sealed class IrcSessionNamesChannelArgsTests
{
    private static (AircServiceOptions options, AircCredentials creds, AircServiceLog log, FakeIrcTransport fake)
        MakeSession()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-net-names-" + Guid.NewGuid().ToString("N"));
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

    private static async Task HandshakeJoinedOnlyAsync(
        IrcSession session,
        FakeIrcTransport fake,
        CancellationToken ct)
    {
        fake.EnqueueServerLine(":ergo CAP * ACK :sasl account-notify extended-join account-tag");
        fake.EnqueueServerLine(":ergo AUTHENTICATE +");
        fake.EnqueueServerLine(":ergo 903 testbox_console");
        fake.EnqueueServerLine(":ergo 001 testbox_console :Welcome");
        fake.EnqueueServerLine(":testbox_console!u@h JOIN #testbox");

        var target = new IrcTransportTarget(IrcTransportKind.Tls, "test.example", 6697);
        await fake.ConnectAsync(target, TimeSpan.FromSeconds(1), TimeSpan.FromSeconds(1), false, ct);
        _ = session.RunUntilEndAsync(ct);
        for (var i = 0; i < 80 && !session.IsJoined; i++)
        {
            await Task.Delay(50, ct);
        }
    }

    [Fact]
    public async Task Names_syncs_353_equals_prefix_channel_in_args2_and_366_in_args1()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await HandshakeJoinedOnlyAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":ergo 353 testbox_console = #testbox :plainnick");
        await Task.Delay(200, cts.Token);
        Assert.False(session.NamesSynced);

        fake.EnqueueServerLine(":ergo 366 testbox_console #testbox :End of /NAMES list");
        for (var i = 0; i < 40 && !session.NamesSynced; i++)
        {
            await Task.Delay(50, cts.Token);
        }

        Assert.True(session.NamesSynced);
        await cts.CancelAsync();
    }

    [Fact]
    public async Task Names_ignores_366_when_channel_only_in_args0_nick_position()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(10));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await HandshakeJoinedOnlyAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(":ergo 353 testbox_console = #testbox :plainnick");
        fake.EnqueueServerLine(":ergo 366 #testbox testbox_console :End of /NAMES list");
        await Task.Delay(500, cts.Token);

        Assert.False(session.NamesSynced);
        await cts.CancelAsync();
    }
}