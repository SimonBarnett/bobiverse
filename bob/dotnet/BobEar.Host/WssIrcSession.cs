using System.Net.WebSockets;
using System.Text;

namespace BobEar.Host;

public static class TransportPolicy
{
    public static string? Refuse(string url)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri))
        {
            return "bad-url";
        }
        if (!uri.Scheme.Equals("wss", StringComparison.OrdinalIgnoreCase) || uri.Port != 443)
        {
            return "not-wss-443";
        }
        return null;
    }
}

public sealed class NickSessions
{
    readonly Dictionary<string, string> _open = new(StringComparer.OrdinalIgnoreCase);
    public List<string> Dials { get; } = new();

    public bool Open(string nick, string url)
    {
        var why = TransportPolicy.Refuse(url);
        Dials.Add((why is null ? "ok" : "refuse") + " " + nick + " " + url);
        if (why is not null)
        {
            return false;
        }
        if (_open.ContainsKey(nick))
        {
            return true;
        }
        _open[nick] = url;
        return true;
    }

    public void Close(string nick) => _open.Remove(nick);

    public bool IsOpen(string nick) => _open.ContainsKey(nick);

    public int Count => _open.Count;
}

public interface IEarSocket : IAsyncDisposable
{
    Task ConnectAsync(Uri uri, CancellationToken cancellationToken);
    Task SendTextAsync(string line, CancellationToken cancellationToken);
    Task<string?> ReceiveTextAsync(CancellationToken cancellationToken);
}

public sealed class ClientEarSocket : IEarSocket
{
    readonly ClientWebSocket _ws = new();
    readonly byte[] _buf = new byte[16 * 1024];

    public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) =>
        _ws.ConnectAsync(uri, cancellationToken);

    public Task SendTextAsync(string line, CancellationToken cancellationToken)
    {
        var bytes = Encoding.UTF8.GetBytes(line);
        return _ws.SendAsync(bytes, WebSocketMessageType.Text, true, cancellationToken);
    }

    public async Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
    {
        using var ms = new MemoryStream();
        while (true)
        {
            var result = await _ws.ReceiveAsync(_buf, cancellationToken).ConfigureAwait(false);
            if (result.MessageType == WebSocketMessageType.Close)
            {
                return null;
            }
            ms.Write(_buf, 0, result.Count);
            if (result.EndOfMessage)
            {
                break;
            }
        }
        return Encoding.UTF8.GetString(ms.ToArray());
    }

    public async ValueTask DisposeAsync()
    {
        if (_ws.State == WebSocketState.Open || _ws.State == WebSocketState.CloseReceived)
        {
            try
            {
                await _ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "stop", CancellationToken.None)
                    .ConfigureAwait(false);
            }
            catch (Exception)
            {
            }
        }
        _ws.Dispose();
    }
}

public static class EarSecret
{
    public static string? Read(string path)
    {
        if (!File.Exists(path))
        {
            return null;
        }
        var text = File.ReadAllText(path).Trim();
        return text.Length == 0 ? null : text;
    }
}

public sealed class EarDialRequest
{
    public string Url { get; init; } = "wss://wsirc.ntsa.uk/";
    public string Nick { get; init; } = "";
    public string User { get; init; } = "bob";
    public IReadOnlyList<string> Channels { get; init; } = Array.Empty<string>();
    public string? ServerPassword { get; init; }
    public string? SaslUser { get; init; }
    public string? SaslPassword { get; init; }
    public string? OutboxPath { get; init; }
    public string? PosPath { get; init; }
    public bool StopAfterJoin { get; init; }
    public TimeSpan RegistrationTimeout { get; init; } = TimeSpan.FromSeconds(20);
}

public static class EarDial
{
    public static async Task RunAsync(EarDialRequest req, IEarSocket socket, Action<string> log, CancellationToken cancellationToken)
    {
        var why = TransportPolicy.Refuse(req.Url);
        if (why is not null)
        {
            throw new InvalidOperationException(why);
        }
        var uri = new Uri(req.Url);
        await socket.ConnectAsync(uri, cancellationToken).ConfigureAwait(false);
        log("dial=" + uri.Scheme + "://" + uri.Host + uri.AbsolutePath);
        if (!string.IsNullOrEmpty(req.ServerPassword))
        {
            await socket.SendTextAsync("PASS " + req.ServerPassword, cancellationToken).ConfigureAwait(false);
            log("PASS <redacted>");
        }
        else
        {
            log("server-pass=missing");
        }
        var sasl = !string.IsNullOrEmpty(req.SaslUser) && !string.IsNullOrEmpty(req.SaslPassword);
        if (sasl)
        {
            await socket.SendTextAsync("CAP REQ :sasl", cancellationToken).ConfigureAwait(false);
            log("sasl=present");
        }
        else
        {
            log("sasl=missing");
        }
        await socket.SendTextAsync("NICK " + req.Nick, cancellationToken).ConfigureAwait(false);
        log("NICK " + req.Nick);
        await socket.SendTextAsync("USER " + req.User + " 0 * :bob-ear", cancellationToken).ConfigureAwait(false);

        var sentPayload = false;
        var sentCapEnd = false;
        var registered = false;
        var joinsSent = false;
        var announced = false;
        var need = new HashSet<string>(req.Channels.Where(c => !string.IsNullOrWhiteSpace(c)), StringComparer.OrdinalIgnoreCase);
        var deadline = DateTime.UtcNow + req.RegistrationTimeout;
        while (!cancellationToken.IsCancellationRequested)
        {
            if (!registered && DateTime.UtcNow > deadline)
            {
                throw new InvalidOperationException("registration-timeout");
            }
            var chunk = await socket.ReceiveTextAsync(cancellationToken).ConfigureAwait(false);
            if (chunk is null)
            {
                if (req.StopAfterJoin && announced)
                {
                    return;
                }
                throw new InvalidOperationException("socket-closed");
            }
            foreach (var line in chunk.Replace("\r", "").Split('\n'))
            {
                if (line.Length == 0)
                {
                    continue;
                }
                if (line.StartsWith("PING", StringComparison.OrdinalIgnoreCase))
                {
                    var token = line.Length > 5 ? line[5..] : "";
                    await socket.SendTextAsync("PONG " + token, cancellationToken).ConfigureAwait(false);
                    continue;
                }
                if (sasl && !sentPayload && line.Contains("AUTHENTICATE +", StringComparison.Ordinal))
                {
                    var raw = "\0" + req.SaslUser + "\0" + req.SaslPassword;
                    var b64 = Convert.ToBase64String(Encoding.UTF8.GetBytes(raw));
                    await socket.SendTextAsync("AUTHENTICATE " + b64, cancellationToken).ConfigureAwait(false);
                    log("AUTHENTICATE <redacted>");
                    sentPayload = true;
                    continue;
                }
                if (sasl && !sentCapEnd && (line.Contains(" 903 ", StringComparison.Ordinal) || line.Contains(" 904 ", StringComparison.Ordinal) || line.Contains(" 906 ", StringComparison.Ordinal)))
                {
                    await socket.SendTextAsync("CAP END", cancellationToken).ConfigureAwait(false);
                    log("cap-end=yes");
                    sentCapEnd = true;
                    continue;
                }
                if (!registered && line.Contains(" 001 ", StringComparison.Ordinal))
                {
                    registered = true;
                    foreach (var ch in need.ToArray())
                    {
                        await socket.SendTextAsync("JOIN " + ch, cancellationToken).ConfigureAwait(false);
                    }
                    joinsSent = true;
                    log("join=" + need.Count);
                }
                if (joinsSent && line.Contains(" JOIN ", StringComparison.OrdinalIgnoreCase) && line.Contains(req.Nick, StringComparison.OrdinalIgnoreCase))
                {
                    foreach (var ch in need.ToArray())
                    {
                        if (line.Contains(ch, StringComparison.OrdinalIgnoreCase))
                        {
                            need.Remove(ch);
                        }
                    }
                }
                if (registered && need.Count == 0)
                {
                    if (!announced)
                    {
                        log("joined=yes");
                        announced = true;
                    }
                    Drain(req, socket, log, cancellationToken);
                    if (req.StopAfterJoin)
                    {
                        return;
                    }
                }
            }
        }
    }

    static void Drain(EarDialRequest req, IEarSocket socket, Action<string> log, CancellationToken cancellationToken)
    {
        if (string.IsNullOrEmpty(req.OutboxPath) || string.IsNullOrEmpty(req.PosPath))
        {
            return;
        }
        var result = OutboxPump.Drain(req.OutboxPath, req.PosPath, (target, body) =>
        {
            var line = target.Length == 0 ? body : "PRIVMSG " + target + " :" + body;
            socket.SendTextAsync(line, cancellationToken).GetAwaiter().GetResult();
        });
        if (result.Sent > 0 || result.Dropped > 0)
        {
            log("outbox sent=" + result.Sent + " dropped=" + result.Dropped);
        }
    }
}
