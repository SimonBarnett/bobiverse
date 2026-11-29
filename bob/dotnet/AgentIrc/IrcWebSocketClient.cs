using System.Net.WebSockets;
using System.Text;

namespace Bobiverse.AgentIrc;

/// <summary>Live ClientWebSocket transport (FR #9974).</summary>
internal sealed class IrcWebSocketClient : IIrcWebSocket
{
    private readonly ClientWebSocket _ws = new();
    private readonly byte[] _recvBuf = new byte[16 * 1024];

    public bool IsOpen => _ws.State == WebSocketState.Open;

    public async Task ConnectAsync(Uri uri, CancellationToken cancellationToken)
    {
        await _ws.ConnectAsync(uri, cancellationToken).ConfigureAwait(false);
    }

    public async Task SendTextAsync(string ircLine, CancellationToken cancellationToken)
    {
        var bytes = Encoding.UTF8.GetBytes(ircLine);
        await _ws.SendAsync(bytes, WebSocketMessageType.Text, true, cancellationToken).ConfigureAwait(false);
    }

    public async Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
    {
        var seg = new ArraySegment<byte>(_recvBuf);
        var result = await _ws.ReceiveAsync(seg, cancellationToken).ConfigureAwait(false);
        if (result.MessageType == WebSocketMessageType.Close)
        {
            return null;
        }

        return Encoding.UTF8.GetString(_recvBuf, 0, result.Count);
    }

    public async ValueTask DisposeAsync()
    {
        if (_ws.State == WebSocketState.Open || _ws.State == WebSocketState.CloseReceived)
        {
            try
            {
                await _ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "dispose", CancellationToken.None)
                    .ConfigureAwait(false);
            }
            catch
            {
                // best-effort
            }
        }

        _ws.Dispose();
    }
}