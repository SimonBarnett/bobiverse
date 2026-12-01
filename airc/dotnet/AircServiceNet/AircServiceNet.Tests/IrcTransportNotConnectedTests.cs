using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class IrcTransportNotConnectedTests
{
    [Fact]
    public async Task Tls_write_before_connect_is_silent_not_exception()
    {
        var transport = new IrcTlsTransport();
        var ex = await Record.ExceptionAsync(
            () => transport.WriteLineAsync("NICK test", CancellationToken.None));
        Assert.Null(ex);
        Assert.False(transport.IsConnected);
        await transport.DisposeAsync();
    }

    [Fact]
    public async Task Wss_write_before_connect_is_silent_not_exception()
    {
        var transport = new IrcWssTransport();
        var ex = await Record.ExceptionAsync(
            () => transport.WriteLineAsync("NICK test", CancellationToken.None));
        Assert.Null(ex);
        Assert.False(transport.IsConnected);
        await transport.DisposeAsync();
    }

    [Fact]
    public void Connection_worker_suppresses_not_connected_probe_log()
    {
        Assert.True(IrcConnectionWorker.IsBenignTransportCandidateFailureForTests(
            new InvalidOperationException("not connected")));
        Assert.False(IrcConnectionWorker.IsBenignTransportCandidateFailureForTests(
            new InvalidOperationException("IRC line exceeds 512 bytes")));
    }
}