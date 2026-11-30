using System.Text;
using Bobiverse.AgentIrc.Inbound;

namespace Bobiverse.AgentIrc;

/// <summary>IRC-over-WSS session with host join callback and Send API (FR #9974).</summary>
public sealed class AgentIrcSession : IAsyncDisposable
{
    private readonly AgentIrcSessionOptions _options;
    private readonly IIrcWebSocket _socket;
    private readonly bool _ownsSocket;
    private Func<IReadOnlyList<string>>? _joinChannelProvider;

    public AgentIrcSession(AgentIrcSessionOptions options)
        : this(options, new IrcWebSocketClient(), ownsSocket: true)
    {
    }

    internal AgentIrcSession(AgentIrcSessionOptions options, IIrcWebSocket socket, bool ownsSocket = false)
    {
        _options = options ?? throw new ArgumentNullException(nameof(options));
        _socket = socket ?? throw new ArgumentNullException(nameof(socket));
        _ownsSocket = ownsSocket;
    }

    /// <summary>Host-supplied channel list; AgentIRC does not hard-code shop channels.</summary>
    public Func<IReadOnlyList<string>>? JoinChannelProvider
    {
        get => _joinChannelProvider;
        set => _joinChannelProvider = value;
    }

    public bool IsJoined { get; private set; }

    public bool CanStartCli => IsJoined;

    /// <summary>Live IRC nick (updated from 001 / own NICK).</summary>
    public string LiveNick { get; private set; } = string.Empty;

    public event EventHandler<AgentIrcInboundMessage>? InboundMessage;

    public async Task ConnectWithRetriesAsync(CancellationToken cancellationToken = default)
    {
        Exception? last = null;
        for (var attempt = 1; attempt <= _options.MaxConnectAttempts; attempt++)
        {
            try
            {
                await ConnectOnceAsync(cancellationToken).ConfigureAwait(false);
                return;
            }
            catch (Exception ex) when (ex is not OperationCanceledException)
            {
                last = ex;
                IsJoined = false;
                if (attempt < _options.MaxConnectAttempts)
                {
                    await Task.Delay(_options.RetryDelay, cancellationToken).ConfigureAwait(false);
                }
            }
        }

        throw new InvalidOperationException(
            $"AgentIRC connect failed after {_options.MaxConnectAttempts} attempts.",
            last);
    }

    public async Task SendAsync(string target, string text, CancellationToken cancellationToken = default)
    {
        if (!IsJoined)
        {
            throw new AgentIrcNotJoinedException();
        }

        var line = AgentIrcWire.Privmsg(target, text);
        await SendLineAsync(line, cancellationToken).ConfigureAwait(false);
    }

    public void AppendOutbox(string path, string wireLine)
    {
        ArgumentException.ThrowIfNullOrEmpty(path);
        ArgumentException.ThrowIfNullOrEmpty(wireLine);
        var dir = Path.GetDirectoryName(path);
        if (!string.IsNullOrEmpty(dir))
        {
            Directory.CreateDirectory(dir);
        }

        File.AppendAllText(path, wireLine.TrimEnd('\r', '\n') + Environment.NewLine, new UTF8Encoding(false));
    }

    public void EnsureReadyForCliStart()
    {
        if (!CanStartCli)
        {
            throw new AgentIrcNotJoinedException();
        }
    }

    public async ValueTask DisposeAsync()
    {
        if (_ownsSocket)
        {
            await _socket.DisposeAsync().ConfigureAwait(false);
        }
    }

    private async Task ConnectOnceAsync(CancellationToken cancellationToken)
    {
        if (_joinChannelProvider is null)
        {
            throw new InvalidOperationException("JoinChannelProvider is required before connect.");
        }

        var channels = _joinChannelProvider.Invoke() ?? Array.Empty<string>();
        if (channels.Count == 0)
        {
            throw new InvalidOperationException("JoinChannelProvider returned no channels.");
        }

        IsJoined = false;
        await _socket.ConnectAsync(_options.WssUri, cancellationToken).ConfigureAwait(false);

        if (!string.IsNullOrEmpty(_options.Password))
        {
            await SendLineAsync(AgentIrcWire.FormatPass(_options.Password), cancellationToken).ConfigureAwait(false);
        }

        if (string.IsNullOrWhiteSpace(_options.Nick))
        {
            throw new InvalidOperationException("Nick is required.");
        }

        await SendLineAsync(AgentIrcWire.FormatNick(_options.Nick), cancellationToken).ConfigureAwait(false);
        await SendLineAsync(
            AgentIrcWire.FormatUser(_options.UserName, _options.RealName),
            cancellationToken).ConfigureAwait(false);

        if (!await WaitForRegistrationAsync(cancellationToken).ConfigureAwait(false))
        {
            throw new InvalidOperationException("IRC registration timed out.");
        }

        foreach (var ch in channels)
        {
            var trimmed = ch.Trim();
            if (string.IsNullOrEmpty(trimmed))
            {
                continue;
            }

            await SendLineAsync(AgentIrcWire.FormatJoin(trimmed), cancellationToken).ConfigureAwait(false);
        }

        if (!await WaitForJoinAsync(_options.Nick, channels, cancellationToken).ConfigureAwait(false))
        {
            throw new InvalidOperationException("IRC JOIN was not acknowledged.");
        }

        IsJoined = true;
        LiveNick = _options.Nick;
    }

    /// <summary>Host pump: track nick + raise PRIVMSG/NOTICE for listen relay.</summary>
    public bool TryHandleInboundFrame(string? frame)
    {
        if (string.IsNullOrWhiteSpace(frame))
        {
            return false;
        }

        if (IrcInboundParser.TryExtractLiveNickFrom001(frame, out var regNick) && regNick is not null)
        {
            LiveNick = regNick;
        }

        if (IrcInboundParser.TryExtractNickChange(frame, _options.Nick, out var newNick) && newNick is not null)
        {
            LiveNick = newNick;
        }

        if (!IrcInboundParser.TryParse(frame, out var msg) || msg is null)
        {
            return false;
        }

        InboundMessage?.Invoke(this, msg);
        return true;
    }

    private async Task SendLineAsync(string line, CancellationToken cancellationToken)
    {
        _ = AgentIrcWire.RedactForLog(line);
        await _socket.SendTextAsync(line, cancellationToken).ConfigureAwait(false);
    }

    private async Task<bool> WaitForRegistrationAsync(CancellationToken cancellationToken)
    {
        var deadline = DateTime.UtcNow.AddSeconds(5);
        while (DateTime.UtcNow < deadline)
        {
            var frame = await _socket.ReceiveTextAsync(cancellationToken).ConfigureAwait(false);
            if (frame is null)
            {
                await Task.Delay(10, cancellationToken).ConfigureAwait(false);
                continue;
            }

            if (frame.Contains(" 001 ", StringComparison.Ordinal) ||
                frame.Contains(" 376 ", StringComparison.Ordinal) ||
                frame.Contains(" NOTICE ", StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }
        }

        return false;
    }

    private async Task<bool> WaitForJoinAsync(
        string nick,
        IReadOnlyList<string> channels,
        CancellationToken cancellationToken)
    {
        var need = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var ch in channels)
        {
            var trimmed = ch.Trim();
            if (!string.IsNullOrEmpty(trimmed))
            {
                need.Add(trimmed);
            }
        }

        if (need.Count == 0)
        {
            return false;
        }

        var deadline = DateTime.UtcNow.AddSeconds(5);
        while (DateTime.UtcNow < deadline && need.Count > 0)
        {
            var frame = await _socket.ReceiveTextAsync(cancellationToken).ConfigureAwait(false);
            if (frame is null)
            {
                await Task.Delay(10, cancellationToken).ConfigureAwait(false);
                continue;
            }

            if (!frame.Contains(" JOIN ", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            foreach (var ch in need.ToArray())
            {
                if (frame.Contains(ch, StringComparison.OrdinalIgnoreCase) &&
                    frame.Contains(nick, StringComparison.OrdinalIgnoreCase))
                {
                    need.Remove(ch);
                }
            }
        }

        return need.Count == 0;
    }
}
