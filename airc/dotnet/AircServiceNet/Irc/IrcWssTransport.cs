using System.Net.WebSockets;
using System.Text;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>IRC-over-WebSocket (FR #11055 / Python FR #7999).</summary>
public sealed class IrcWssTransport : IIrcTransport
{
    public IrcTransportKind Kind => IrcTransportKind.Wss;

    private readonly IrcLineCodec _codec = new();
    private readonly byte[] _readBuf = new byte[16 * 1024];
    private ClientWebSocket? _ws;
    private volatile bool _connected;
    private string _wsLabel = "wss";

    public bool IsConnected => _connected;

    public string ConnectedLabel => _wsLabel;

    public async Task ConnectAsync(
        IrcTransportTarget target,
        TimeSpan connectTimeout,
        TimeSpan tlsTimeout,
        bool tlsInsecure,
        CancellationToken ct)
    {
        _ = tlsTimeout;
        if (target.Kind != IrcTransportKind.Wss)
        {
            throw new ArgumentException("wss transport required", nameof(target));
        }

        var raw = target.HostOrUrl.Trim();
        if (!Uri.TryCreate(raw, UriKind.Absolute, out var uri)
            || uri.Scheme is not ("wss" or "ws"))
        {
            throw new ArgumentException("invalid wss url", nameof(target));
        }

        _connected = false;
        try
        {
            _wsLabel = uri.Scheme + "://" + uri.Host;
            _ws = new ClientWebSocket();
            if (tlsInsecure)
            {
                _ws.Options.RemoteCertificateValidationCallback = static (_, _, _, _) => true;
            }

            using var connectCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            connectCts.CancelAfter(connectTimeout);
            await _ws.ConnectAsync(uri, connectCts.Token).ConfigureAwait(false);
            if (_ws.State != WebSocketState.Open)
            {
                throw new IOException("wss socket not open after connect");
            }

            _connected = true;
        }
        catch
        {
            await DisposeAsync().ConfigureAwait(false);
            throw;
        }
    }

    public Task WriteLineAsync(string line, CancellationToken ct)
    {
        if (!_connected || _ws is null || _ws.State != WebSocketState.Open)
        {
            return Task.CompletedTask;
        }

        return WriteLineCoreAsync(line, ct);
    }

    private async Task WriteLineCoreAsync(string line, CancellationToken ct)
    {
        if (!_connected || _ws is null || _ws.State != WebSocketState.Open)
        {
            return;
        }

        var bytes = IrcLineCodec.EncodeOutgoing(line);
        await _ws.SendAsync(bytes, WebSocketMessageType.Text, true, ct).ConfigureAwait(false);
    }

    public async Task<(IrcReadResult Result, string? Line)> ReadLineAsync(TimeSpan timeout, CancellationToken ct)
    {
        if (_ws is null)
        {
            return (IrcReadResult.Error, null);
        }

        var deadline = DateTime.UtcNow + timeout;
        while (DateTime.UtcNow < deadline)
        {
            ct.ThrowIfCancellationRequested();
            if (_codec.TryReadLine(out var line))
            {
                return (IrcReadResult.Line, line);
            }

            if (_ws.State is WebSocketState.CloseSent or WebSocketState.CloseReceived or WebSocketState.Aborted)
            {
                return (IrcReadResult.Eof, null);
            }

            using var readCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            var remaining = deadline - DateTime.UtcNow;
            if (remaining <= TimeSpan.Zero)
            {
                break;
            }

            readCts.CancelAfter(remaining);
            try
            {
                var seg = new ArraySegment<byte>(_readBuf);
                var result = await _ws.ReceiveAsync(seg, readCts.Token).ConfigureAwait(false);
                if (result.MessageType == WebSocketMessageType.Close)
                {
                    return (IrcReadResult.Eof, null);
                }

                _codec.AppendBytes(_readBuf.AsSpan(0, result.Count));
            }
            catch (OperationCanceledException) when (!ct.IsCancellationRequested)
            {
                continue;
            }
            catch (WebSocketException)
            {
                return (IrcReadResult.Error, null);
            }
        }

        return (IrcReadResult.Timeout, null);
    }

    public async ValueTask DisposeAsync()
    {
        _connected = false;
        if (_ws is null)
        {
            return;
        }

        try
        {
            if (_ws.State == WebSocketState.Open || _ws.State == WebSocketState.CloseReceived)
            {
                await _ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "dispose", CancellationToken.None)
                    .ConfigureAwait(false);
            }
        }
        catch
        {
            // best-effort
        }

        _ws.Dispose();
        _ws = null;
    }
}