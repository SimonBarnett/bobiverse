using Bobiverse.AircServiceNet.Irc;
using System.Text.Json;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class IrcSessionCredTests
{
    private static (AircServiceOptions options, AircCredentials creds, AircServiceLog log, FakeIrcTransport fake)
        MakeSession()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-net-cred-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(home);
        Directory.CreateDirectory(Path.Combine(home, "config"));
        File.WriteAllText(Path.Combine(home, "ergo.password"), "server-pass\n");
        File.WriteAllText(Path.Combine(home, "console.password"), "nickserv-guid\n");
        File.WriteAllText(Path.Combine(home, "console.nickserv-ok"), "test\n");
        var target = "PriorityAirc/SealProbe";
        File.WriteAllText(
            Path.Combine(home, "config", "priority-instances.json"),
            JsonSerializer.Serialize(new
            {
                instances = new[]
                {
                    new { id = "probe", credentialTarget = target },
                },
            }));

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
    public async Task Cred_persist_via_irc_returns_hello_not_powershell()
    {
        var (options, creds, log, fake) = MakeSession();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        var target = new IrcTransportTarget(IrcTransportKind.Tls, options.Host, options.PreferredPort);
        var session = new IrcSession(options, creds, log, fake, target, cts.Token);
        await BootstrapJoinedAsync(session, fake, cts.Token);

        fake.EnqueueServerLine(
            ":opnick!u@h PRIVMSG testbox_console :id=d05d95ad CRED persist target=PriorityAirc/SealProbe via=irc");
        await Task.Delay(800, cts.Token);

        var sent = string.Join("\n", fake.Sent.Where(l => l.StartsWith("PRIVMSG opnick", StringComparison.Ordinal)));
        Assert.Contains("CRED-HELLO", sent, StringComparison.Ordinal);
        Assert.Contains("DONE id=d05d95ad exit=0 cred-hello", sent, StringComparison.Ordinal);
        Assert.DoesNotContain("Preparing modules", sent, StringComparison.Ordinal);
        Assert.DoesNotContain("CLIXML", sent, StringComparison.Ordinal);
        await cts.CancelAsync();
    }

    [Fact]
    public void Cred_roundtrip_persist_with_injected_writer()
    {
        var wrote = false;
        var cred = new CredIrcProtocol((tgt, user, pw) =>
        {
            wrote = true;
            Assert.Equal("PriorityAirc/SealProbe", tgt);
            Assert.Equal("tabu", user);
            Assert.Equal("FAKE_pw_11808", pw);
            return tgt;
        });
        var home = Path.Combine(Path.GetTempPath(), "airc-cred-unit-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(Path.Combine(home, "config"));
        File.WriteAllText(
            Path.Combine(home, "config", "priority-instances.json"),
            """{"instances":[{"credentialTarget":"PriorityAirc/SealProbe"}]}""");
        var helloReply = cred.TryBuildReply(
            "id=deadbeef CRED persist target=PriorityAirc/SealProbe via=irc",
            "opnick",
            home);
        Assert.NotNull(helloReply);
        Assert.Contains("CRED-HELLO", helloReply, StringComparison.Ordinal);
        var m = System.Text.RegularExpressions.Regex.Match(
            helloReply,
            "token=([0-9a-f]+)",
            System.Text.RegularExpressions.RegexOptions.IgnoreCase);
        Assert.True(m.Success);
        var token = m.Groups[1].Value;
        var fields = cred.GetSessionPublicFields(token);
        Assert.NotNull(fields);
        var blob = CredIrcProtocol.SealSingleChunkForTest(fields!, "tabu", "FAKE_pw_11808");
        var ct = Convert.ToBase64String(blob).TrimEnd('=').Replace('+', '-').Replace('/', '_');
        var sealReply = cred.TryBuildReply(
            $"id=deadbeef CRED-SEAL token={token} seq=1/1 ct={ct}",
            "opnick",
            home);
        Assert.NotNull(sealReply);
        Assert.Contains("cred-persisted", sealReply, StringComparison.Ordinal);
        Assert.True(wrote);
    }
}