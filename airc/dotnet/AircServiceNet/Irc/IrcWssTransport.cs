using System.Collections.Concurrent;
using System.Net.WebSockets;
using System.Text;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>IRC-over-WebSocket (FR #11055 / #11445 IRCv3 subprotocol + message framing).</summary>
public sealed class IrcWssTransport : IIrcTransport
{
    private static readonly string[] OfferedSubprotocols = ["text.ircv3.net", "binary.ircv3.net"];

    public IrcTransportKind Kind => IrcTransportKind.Wss;

    private readonly ConcurrentQueue<string> _lines = new();
    private readonly SemaphoreSlim _lineSignal = new(0);
    private readonly byte[] _readBuf = new byte[16 * 1024];
    private ClientWebSocket? _ws;
    private volatile bool _connected;
    private string _wsLabel = "wss";
    private WebSocketMessageType _messageType = WebSocketMessageType.Text;
    private CancellationTokenSource? _receiveCts;
    private Task? _receiveTask;
    private readonly object _sendGate = new();

    public bool IsConnected => _connected;

    public string ConnectedLabel => _wsLabel;

    public string? NegotiatedSubprotocol { get; private set; }

    public WebSocketState SocketState => _ws?.State ?? WebSocketState.None;

    public WebSocketCloseStatus? LastCloseStatus { get; private set; }

    public string? LastDiagnostic { get; private set; }

    public async Task ConnectAsync(
        IrcTransportTarget target,
        TimeSpan connectTimeout,
        TimeSpan tlsTimeout,
        bool tlsInsecure,
        CancellationToken ct)
    {
        _ = tlsTimeout;
        ClearDiagnostics();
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
            foreach (var proto in OfferedSubprotocols)
            {
                _ws.Options.AddSubProtocol(proto);
            }

            if (tlsInsecure)
            {
                _ws.Options.RemoteCertificateValidationCallback = static (_, _, _, _) => true;
            }

            using var connectCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            connectCts.CancelAfter(connectTimeout);
            await _ws.ConnectAsync(uri, connectCts.Token).ConfigureAwait(false);
            if (_ws.State != WebSocketState.Open)
            {
                RecordDiagnostic("connect", $"ws-state-{_ws.State}");
                throw new IOException("wss socket not open after connect");
            }

            NegotiatedSubprotocol = string.IsNullOrEmpty(_ws.SubProtocol) ? null : _ws.SubProtocol;
            if (NegotiatedSubprotocol is null)
            {
                RecordDiagnostic("handshake", "no-subprotocol");
                throw new IOException("wss handshake: no IRCv3 subprotocol negotiated");
            }

            if (string.Equals(NegotiatedSubprotocol, "binary.ircv3.net", StringComparison.Ordinal))
            {
                _messageType = WebSocketMessageType.Binary;
            }
            else if (string.Equals(NegotiatedSubprotocol, "text.ircv3.net", StringComparison.Ordinal))
            {
                _messageType = WebSocketMessageType.Text;
            }
            else
            {
                RecordDiagnostic("handshake", "bad-subprotocol");
                throw new IOException("wss handshake: unexpected subprotocol");
            }

            RecordDiagnostic(
                "connected",
                $"subprotocol={NegotiatedSubprotocol} state={_ws.State}");
            _receiveCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            _receiveTask = Task.Run(() => ReceiveLoopAsync(_receiveCts.Token), CancellationToken.None);
            _connected = true;
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            if (_ws is not null)
            {
                if (_ws.CloseStatus.HasValue)
                {
                    LastCloseStatus = _ws.CloseStatus;
                }

                var state = _ws.State;
                var err = ex is WebSocketException wse ? wse.WebSocketErrorCode.ToString() : ex.GetType().Name;
                RecordDiagnostic("connect-failed", $"ws-state-{state} err={err}");
            }

            await DisposeAsync().ConfigureAwait(false);
            throw;
        }
    }

    public Task WriteLineAsync(string line, CancellationToken ct)
    {
        if (!_connected || _ws is null || _ws.State != WebSocketState.Open)
        {
            throw new InvalidOperationException("not connected");
        }

        return WriteLineCoreAsync(line, ct);
    }

    private async Task WriteLineCoreAsync(string line, CancellationToken ct)
    {
        var bytes = IrcLineCodec.EncodeWebSocketOutgoing(line);
        lock (_sendGate)
        {
            if (!_connected || _ws is null || _ws.State != WebSocketState.Open)
            {
                throw new InvalidOperationException("not connected");
            }
        }

        try
        {
            await _ws.SendAsync(bytes, _messageType, true, ct).ConfigureAwait(false);
        }
        catch (WebSocketException ex)
        {
            RecordDiagnostic("write", $"ws-state-{_ws.State} err={ex.WebSocketErrorCode}");
            throw;
        }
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
            if (_lines.TryDequeue(out var ready))
            {
                return (IrcReadResult.Line, ready);
            }

            if (_ws.State is WebSocketState.CloseSent or WebSocketState.CloseReceived or WebSocketState.Aborted)
            {
                LastCloseStatus = _ws.CloseStatus;
                RecordDiagnostic("read", $"ws-state-{_ws.State} close={LastCloseStatus}");
                return (IrcReadResult.Eof, null);
            }

            var remaining = deadline - DateTime.UtcNow;
            if (remaining <= TimeSpan.Zero)
            {
                break;
            }

            try
            {
                var waitMs = (int)Math.Min(int.MaxValue, Math.Ceiling(remaining.TotalMilliseconds));
                if (!await _lineSignal.WaitAsync(waitMs, ct).ConfigureAwait(false))
                {
                    continue;
                }
            }
            catch (OperationCanceledException) when (!ct.IsCancellationRequested)
            {
                continue;
            }
        }

        return (IrcReadResult.Timeout, null);
    }

    private async Task ReceiveLoopAsync(CancellationToken ct)
    {
        if (_ws is null)
        {
            return;
        }

        var frag = new ArraySegment<byte>(_readBuf);
        try
        {
            while (!ct.IsCancellationRequested && _ws.State == WebSocketState.Open)
            {
                var result = await _ws.ReceiveAsync(frag, ct).ConfigureAwait(false);
                if (result.MessageType == WebSocketMessageType.Close)
                {
                    LastCloseStatus = _ws.CloseStatus;
                    RecordDiagnostic("receive", $"close frame status={LastCloseStatus}");
                    break;
                }

                if (result.Count <= 0)
                {
                    if (result.EndOfMessage)
                    {
                        continue;
                    }
                }

                var msgType = result.MessageType;
                var assembled = new MemoryStream();
                assembled.Write(_readBuf, 0, result.Count);
                while (!result.EndOfMessage)
                {
                    result = await _ws.ReceiveAsync(frag, ct).ConfigureAwait(false);
                    if (result.MessageType == WebSocketMessageType.Close)
                    {
                        LastCloseStatus = _ws.CloseStatus;
                        return;
                    }

                    assembled.Write(_readBuf, 0, result.Count);
                    msgType = result.MessageType;
                }

                if (assembled.Length > IrcLineCodec.MaxSendBytes)
                {
                    RecordDiagnostic("receive", "oversize-message");
                    continue;
                }

                var payload = assembled.ToArray();
                var line = IrcLineCodec.DecodeWebSocketMessage(payload);
                if (line.Length == 0)
                {
                    continue;
                }

                _lines.Enqueue(line);
                _lineSignal.Release();
                _ = msgType;
            }
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested)
        {
            return;
        }
        catch (WebSocketException ex)
        {
            RecordDiagnostic("receive", $"ws-state-{_ws.State} err={ex.WebSocketErrorCode}");
        }
        catch (ObjectDisposedException)
        {
            return;
        }
        finally
        {
            _connected = false;
        }
    }

    public async ValueTask DisposeAsync()
    {
        _connected = false;
        if (_receiveCts is not null)
        {
            try
            {
                _receiveCts.Cancel();
            }
            catch (ObjectDisposedException)
            {
            }
        }

        if (_receiveTask is not null)
        {
            try
            {
                await _receiveTask.ConfigureAwait(false);
            }
            catch
            {
                // best-effort
            }
        }

        _receiveCts?.Dispose();
        _receiveCts = null;
        _receiveTask = null;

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

    private void RecordDiagnostic(string phase, string detail)
    {
        LastDiagnostic = $"wss {phase}: {detail}";
    }

    private void ClearDiagnostics()
    {
        LastDiagnostic = null;
        LastCloseStatus = null;
        NegotiatedSubprotocol = null;
        while (_lines.TryDequeue(out _))
        {
        }

        while (_lineSignal.CurrentCount > 0)
        {
            _lineSignal.Wait(0);
        }
    }
}