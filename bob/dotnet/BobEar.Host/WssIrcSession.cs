using System.Net.WebSockets;
using System.Text;
using BobEar.Contracts;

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
    bool IsOpen { get; }
    Task ConnectAsync(Uri uri, CancellationToken cancellationToken);
    Task SendTextAsync(string line, CancellationToken cancellationToken);
    Task<string?> ReceiveTextAsync(CancellationToken cancellationToken);
}

public sealed class ClientEarSocket : IEarSocket
{
    readonly ClientWebSocket _ws = new();
    readonly byte[] _buf = new byte[16 * 1024];

    public bool IsOpen => _ws.State == WebSocketState.Open;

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
                try
                {
                    _ws.Abort();
                }
                catch (Exception)
                {
                }
            }
        }
        else
        {
            try
            {
                _ws.Abort();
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
    public const int OutboxPollSeconds = 1;

    public string Url { get; init; } = "wss://wsirc.ntsa.uk/";
    public string Nick { get; init; } = "";
    public string User { get; init; } = "bob";
    public IReadOnlyList<string> Channels { get; init; } = Array.Empty<string>();
    public string? ServerPassword { get; init; }
    public string? SaslUser { get; init; }
    public string? SaslPassword { get; init; }
    public string? Home { get; init; }
    public string? OutboxPath { get; init; }
    public string? PosPath { get; init; }
    public bool StopAfterJoin { get; init; }
    public bool StopAfterRegister { get; init; }
    public TimeSpan RegistrationTimeout { get; init; } = TimeSpan.FromSeconds(20);
    public string Machine { get; init; } = "";
    public int CommandCount { get; init; }
    public int SeatCount { get; init; }
    public Func<EarRequest, IReadOnlyList<string>>? OnCommand { get; init; }
}

public static class EarWire
{
    public static string Frame(string line)
    {
        var text = line.TrimEnd('\r', '\n');
        return text + "\r\n";
    }
}

public static class EarDial
{
    public static async Task RunForever(
        EarDialRequest req,
        Func<IEarSocket> openSocket,
        Action<string> log,
        CancellationToken cancellationToken,
        TimeSpan? retryDelay = null,
        int maxAttempts = 0)
    {
        var backoff = retryDelay ?? TimeSpan.FromSeconds(1);
        var attempt = 0;
        while (!cancellationToken.IsCancellationRequested)
        {
            attempt++;
            if (maxAttempts > 0 && attempt > maxAttempts)
            {
                log("reconnect stopped");
                return;
            }
            var socket = openSocket();
            try
            {
                await RunAsync(req, socket, log, cancellationToken).ConfigureAwait(false);
                if (retryDelay is null)
                {
                    backoff = TimeSpan.FromSeconds(1);
                }
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                return;
            }
            catch (Exception ex)
            {
                var detail = ex.Message.Replace("\r", " ").Replace("\n", " ");
                if (detail.Length > 160)
                {
                    detail = detail.Substring(0, 160);
                }
                log("connect-fail cause=" + ex.GetType().Name + " detail=" + detail);
            }
            finally
            {
                await socket.DisposeAsync().ConfigureAwait(false);
            }
            if (cancellationToken.IsCancellationRequested)
            {
                return;
            }
            if (maxAttempts > 0 && attempt >= maxAttempts)
            {
                log("reconnect stopped");
                return;
            }
            var seconds = (int)Math.Max(0, backoff.TotalSeconds);
            log("reconnect attempt=" + attempt + " in " + seconds + "s");
            try
            {
                await Task.Delay(backoff, cancellationToken).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                return;
            }
            if (retryDelay is null)
            {
                var next = backoff + backoff;
                backoff = next > TimeSpan.FromSeconds(60) ? TimeSpan.FromSeconds(60) : next;
            }
        }
    }

    public static async Task RunAsync(EarDialRequest req, IEarSocket socket, Action<string> log, CancellationToken cancellationToken)
    {
        var why = TransportPolicy.Refuse(req.Url);
        if (why is not null)
        {
            throw new InvalidOperationException(why);
        }
        var uri = new Uri(req.Url);
        await socket.ConnectAsync(uri, cancellationToken).ConfigureAwait(false);
        var home = req.Home;
        if (string.IsNullOrWhiteSpace(home) && !string.IsNullOrWhiteSpace(req.OutboxPath))
        {
            home = Path.GetDirectoryName(req.OutboxPath);
        }
        var sendLock = new SemaphoreSlim(1, 1);
        CancellationTokenSource? outboxCts = null;
        Task? outboxLoopTask = null;
        var joinedForOutbox = 0;
        async Task Send(string line)
        {
            await sendLock.WaitAsync(cancellationToken).ConfigureAwait(false);
            try
            {
                await socket.SendTextAsync(EarWire.Frame(line), cancellationToken).ConfigureAwait(false);
            }
            finally
            {
                sendLock.Release();
            }
        }
        void DrainOutbox()
        {
            if (string.IsNullOrEmpty(req.OutboxPath) || string.IsNullOrEmpty(req.PosPath) || !socket.IsOpen)
            {
                return;
            }
            sendLock.Wait(cancellationToken);
            try
            {
                var options = new OutboxDrainOptions { Home = home, EarNick = req.Nick };
                var result = OutboxPump.Drain(req.OutboxPath, req.PosPath, (target, body) =>
                {
                    var wire = target.Length == 0 ? body : "PRIVMSG " + target + " :" + body;
                    socket.SendTextAsync(EarWire.Frame(wire), cancellationToken).GetAwaiter().GetResult();
                }, options);
                if (result.Sent > 0 || result.Dropped > 0)
                {
                    log("outbox sent=" + result.Sent + " dropped=" + result.Dropped);
                }
            }
            finally
            {
                sendLock.Release();
            }
        }
        void StartOutboxLoop()
        {
            if (outboxLoopTask != null)
            {
                return;
            }
            outboxCts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
            var loopToken = outboxCts.Token;
            outboxLoopTask = Task.Run(async () =>
            {
                while (!loopToken.IsCancellationRequested)
                {
                    try
                    {
                        if (Volatile.Read(ref joinedForOutbox) != 0)
                        {
                            DrainOutbox();
                        }
                    }
                    catch (OperationCanceledException) when (loopToken.IsCancellationRequested)
                    {
                        break;
                    }
                    catch (Exception ex)
                    {
                        log("ERROR outbox-loop " + ex.GetType().Name);
                    }
                    try
                    {
                        await Task.Delay(TimeSpan.FromSeconds(EarDialRequest.OutboxPollSeconds), loopToken).ConfigureAwait(false);
                    }
                    catch (OperationCanceledException)
                    {
                        break;
                    }
                }
            }, loopToken);
        }
        try
        {
        var nickSent = false;
        async Task SendNick()
        {
            if (nickSent)
            {
                return;
            }
            await Send("NICK " + req.Nick).ConfigureAwait(false);
            log("NICK " + req.Nick);
            await Send("USER " + req.User + " 0 * :bob-ear").ConfigureAwait(false);
            nickSent = true;
        }
        log("dial=" + uri.Scheme + "://" + uri.Host + uri.AbsolutePath);
        log("commands=" + req.CommandCount + " seats=" + req.SeatCount);
        if (!string.IsNullOrEmpty(req.ServerPassword))
        {
            await Send("PASS " + req.ServerPassword).ConfigureAwait(false);
            log("PASS <redacted>");
        }
        else
        {
            log("server-pass=missing");
        }
        var sasl = !string.IsNullOrEmpty(req.SaslUser) && !string.IsNullOrEmpty(req.SaslPassword);
        if (sasl)
        {
            await Send("CAP REQ :sasl account-tag").ConfigureAwait(false);
            log("sasl=present");
        }
        else
        {
            log("sasl=missing");
            await SendNick().ConfigureAwait(false);
        }

        var sentPlain = false;
        var sentPayload = false;
        var sentCapEnd = false;
        var registered = false;
        var joinsSent = false;
        var announced = false;
        var ops = new EarOps();
        var need = new HashSet<string>(req.Channels.Where(c => !string.IsNullOrWhiteSpace(c)), StringComparer.OrdinalIgnoreCase);
        var deadline = DateTime.UtcNow + req.RegistrationTimeout;
        while (!cancellationToken.IsCancellationRequested)
        {
            if (!registered && DateTime.UtcNow >= deadline)
            {
                log("registration-timeout");
                throw new InvalidOperationException("registration-timeout");
            }
            string? chunk;
            var receiveToken = cancellationToken;
            CancellationTokenSource? wait = null;
            if (!registered)
            {
                wait = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
                var remaining = deadline - DateTime.UtcNow;
                if (remaining < TimeSpan.Zero)
                {
                    remaining = TimeSpan.Zero;
                }
                wait.CancelAfter(remaining);
                receiveToken = wait.Token;
            }
            try
            {
                try
                {
                    chunk = await socket.ReceiveTextAsync(receiveToken).ConfigureAwait(false);
                }
                catch (OperationCanceledException) when (!registered && !cancellationToken.IsCancellationRequested)
                {
                    log("registration-timeout");
                    throw new InvalidOperationException("registration-timeout");
                }
            }
            finally
            {
                wait?.Dispose();
            }
            if (chunk is null)
            {
                if (req.StopAfterJoin && announced)
                {
                    return;
                }
                log("socket-closed");
                throw new InvalidOperationException("socket-closed");
            }
            foreach (var line in chunk.Replace("\r", "").Split('\n'))
            {
                if (line.Length == 0)
                {
                    continue;
                }
                ops.Note(line);
                ShopRoster.Note(req.Machine, line);
                if (line.Contains(" 353 ", StringComparison.Ordinal) || line.Contains(" 366 ", StringComparison.Ordinal))
                {
                    log(line.Contains(" 353 ", StringComparison.Ordinal) ? "irc 353" : "irc 366");
                }
                if (line.StartsWith("PING", StringComparison.OrdinalIgnoreCase))
                {
                    var token = line.Length > 5 ? line[5..] : "";
                    await Send("PONG " + token).ConfigureAwait(false);
                    continue;
                }
                if (announced && EarInbound.TryPrivmsg(line, req.Nick, out var spoken))
                {
                    if (spoken.IsPm && EarBehavior.IsAircReply(spoken.Nick, spoken.Text))
                    {
                        try
                        {
                            AircReplies.Append(home, spoken.Nick, spoken.Text);
                        }
                        catch (Exception)
                        {
                            log("WARN airc-replies append failed");
                        }
                        continue;
                    }
                    var pong = EarBehavior.ShopPingReply(spoken.Text, req.Nick, req.Machine);
                    if (pong != null)
                    {
                        if (!spoken.IsPm && EarChannels.IsShop(spoken.Channel, req.Machine))
                        {
                            await Send("PRIVMSG " + spoken.Channel + " :" + pong).ConfigureAwait(false);
                            log("ping-reply=1");
                        }
                        continue;
                    }
                }
                if (announced && req.OnCommand != null && EarInbound.TryHeard(line, req.Nick, out var heard))
                {
                    if (heard.IsPm || !EarChannels.IsShop(heard.Channel, req.Machine))
                    {
                        continue;
                    }
                    var shop = "#" + req.Machine.Trim().TrimStart('#');
                    var op = !string.IsNullOrWhiteSpace(req.Machine) && ops.IsOp(shop, heard.Nick);
                    var request = new EarRequest(heard.Nick, heard.Account, heard.Text, heard.IsPm ? heard.Nick : heard.Channel, heard.IsPm, req.Machine, op);
                    IReadOnlyList<string> replies;
                    try
                    {
                        replies = req.OnCommand(request);
                    }
                    catch (Exception)
                    {
                        log("cmd-fail");
                        continue;
                    }
                    var target = heard.IsPm ? heard.Nick : heard.Channel;
                    var sent = 0;
                    foreach (var reply in replies)
                    {
                        if (string.IsNullOrWhiteSpace(reply))
                        {
                            continue;
                        }
                        var text = reply.Replace('\r', ' ').Replace('\n', ' ');
                        await Send("PRIVMSG " + target + " :" + text).ConfigureAwait(false);
                        sent++;
                    }
                    if (sent > 0)
                    {
                        log("cmd-reply=" + sent);
                    }
                    continue;
                }
                if (sasl && !sentPlain && line.Contains(" ACK ", StringComparison.OrdinalIgnoreCase) && line.Contains("sasl", StringComparison.OrdinalIgnoreCase))
                {
                    await Send("AUTHENTICATE PLAIN").ConfigureAwait(false);
                    log("authenticate-plain=yes");
                    sentPlain = true;
                    continue;
                }
                if (sasl && !sentPayload && line.Contains("AUTHENTICATE +", StringComparison.Ordinal))
                {
                    var raw = "\0" + req.SaslUser + "\0" + req.SaslPassword;
                    var b64 = Convert.ToBase64String(Encoding.UTF8.GetBytes(raw));
                    await Send("AUTHENTICATE " + b64).ConfigureAwait(false);
                    log("AUTHENTICATE <redacted>");
                    sentPayload = true;
                    continue;
                }
                if (sasl && !sentCapEnd && (line.Contains(" 903 ", StringComparison.Ordinal) || line.Contains(" 904 ", StringComparison.Ordinal) || line.Contains(" 906 ", StringComparison.Ordinal)))
                {
                    await Send("CAP END").ConfigureAwait(false);
                    sentCapEnd = true;
                    if (line.Contains(" 903 ", StringComparison.Ordinal))
                    {
                        log("cap-end=yes");
                        await SendNick().ConfigureAwait(false);
                    }
                    else
                    {
                        log("sasl-fail");
                        throw new InvalidOperationException("sasl-fail");
                    }
                    continue;
                }
                if (!registered && line.Contains(" 001 ", StringComparison.Ordinal))
                {
                    registered = true;
                    if (req.StopAfterRegister)
                    {
                        log("probe=001");
                        await Send("QUIT :probe").ConfigureAwait(false);
                        return;
                    }
                    foreach (var ch in need.ToArray())
                    {
                        await Send("JOIN " + ch).ConfigureAwait(false);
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
                        if (!string.IsNullOrWhiteSpace(req.Machine))
                        {
                            var shop = "#" + req.Machine.Trim().TrimStart('#');
                            log("names-ask " + shop);
                            await Send("NAMES " + shop).ConfigureAwait(false);
                        }
                        Interlocked.Exchange(ref joinedForOutbox, 1);
                        StartOutboxLoop();
                    }
                    DrainOutbox();
                    if (req.StopAfterJoin)
                    {
                        return;
                    }
                }
            }
        }
        }
        finally
        {
            if (outboxCts != null)
            {
                try
                {
                    outboxCts.Cancel();
                }
                catch (Exception)
                {
                }
                outboxCts.Dispose();
            }
            if (outboxLoopTask != null)
            {
                try
                {
                    await outboxLoopTask.ConfigureAwait(false);
                }
                catch (Exception)
                {
                }
            }
            sendLock.Dispose();
        }
    }
}

public readonly record struct EarHeard(string Nick, string Account, string Text, string Channel, bool IsPm);

public static class EarInbound
{
    public static bool TryHeard(string raw, string earNick, out EarHeard heard) =>
        TryPrivmsg(raw, earNick, true, out heard);

    public static bool TryPrivmsg(string raw, string earNick, out EarHeard heard) =>
        TryPrivmsg(raw, earNick, false, out heard);

    static bool TryPrivmsg(string raw, string earNick, bool requireBang, out EarHeard heard)
    {
        heard = default;
        var line = raw.Trim();
        var account = "";
        if (line.StartsWith("@", StringComparison.Ordinal))
        {
            var split = line.IndexOf(' ');
            if (split < 0)
            {
                return false;
            }
            foreach (var tag in line[1..split].Split(';'))
            {
                var eq = tag.IndexOf('=');
                if (eq > 0 && tag[..eq].Equals("account", StringComparison.OrdinalIgnoreCase))
                {
                    account = tag[(eq + 1)..];
                }
            }
            line = line[(split + 1)..].TrimStart();
        }
        if (!line.StartsWith(":", StringComparison.Ordinal))
        {
            return false;
        }
        var prefixEnd = line.IndexOf(' ');
        if (prefixEnd < 0)
        {
            return false;
        }
        var prefix = line[1..prefixEnd];
        var bang = prefix.IndexOf('!');
        var nick = bang >= 0 ? prefix[..bang] : prefix;
        if (nick.Equals(earNick, StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        line = line[(prefixEnd + 1)..].TrimStart();
        if (!line.StartsWith("PRIVMSG ", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        line = line["PRIVMSG ".Length..];
        var colon = line.IndexOf(" :", StringComparison.Ordinal);
        if (colon < 0)
        {
            return false;
        }
        var target = line[..colon].Trim();
        var text = line[(colon + 2)..].Trim();
        if (requireBang && !text.StartsWith("!", StringComparison.Ordinal))
        {
            return false;
        }
        var isPm = !target.StartsWith("#", StringComparison.Ordinal);
        heard = new EarHeard(nick, account, text, isPm ? nick : target, isPm);
        return true;
    }
}

public static class EarProbe
{
    public static int Run() => RunAsync().GetAwaiter().GetResult();

    static async Task<int> RunAsync()
    {
        var root = Environment.GetEnvironmentVariable("BOB_INSTALL_ROOT");
        if (string.IsNullOrWhiteSpace(root))
        {
            root = @"C:\ai\bob";
        }
        var url = Environment.GetEnvironmentVariable("BOB_EAR_WSS");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = "wss://wsirc.ntsa.uk/";
        }
        var nick = "ep" + (Environment.ProcessId % 100000).ToString("D5");
        var req = new EarDialRequest
        {
            Url = url,
            Nick = nick,
            User = "probe",
            Channels = Array.Empty<string>(),
            ServerPassword = EarSecret.Read(Path.Combine(root, "config", "ergo.password")),
            StopAfterRegister = true,
            RegistrationTimeout = TimeSpan.FromSeconds(15),
        };
        await using var socket = new ClientEarSocket();
        try
        {
            await EarDial.RunAsync(req, socket, Console.WriteLine, CancellationToken.None).ConfigureAwait(false);
            return 0;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine(ex.Message);
            return 1;
        }
    }
}
