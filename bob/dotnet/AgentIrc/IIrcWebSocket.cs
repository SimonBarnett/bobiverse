namespace Bobiverse.AgentIrc;

/// <summary>IRC-over-WebSocket transport (one IRC wire line per text frame).</summary>
internal interface IIrcWebSocket : IAsyncDisposable
{
    Task ConnectAsync(Uri uri, CancellationToken cancellationToken);

    Task SendTextAsync(string ircLine, CancellationToken cancellationToken);

    Task<string?> ReceiveTextAsync(CancellationToken cancellationToken);

    bool IsOpen { get; }
}