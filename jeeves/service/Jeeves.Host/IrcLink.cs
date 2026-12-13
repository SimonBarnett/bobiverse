using System.Net.WebSockets;
using System.Text;
using System.Text.Json;
using Jeeves.Contracts;

namespace Jeeves.Host;

public sealed class PlanHelp : IJeevesCommand
{
    public string Name => "help";
    public string Description => "List commands or one command syntax.";
    public string Syntax => "!help";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request) => new[] { Name + " - " + Description };
}

public sealed class PlanPing : IJeevesCommand
{
    public string Name => "ping";
    public string Description => "Reply pong.";
    public string Syntax => "ping";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        var text = request.Text.Trim().TrimStart('!');
        return text.Equals("ping", StringComparison.OrdinalIgnoreCase) ? new[] { "pong" } : Array.Empty<string>();
    }
}

public sealed class PlanShop : IJeevesCommand
{
    public string Name => "shopwire";
    public string Description => "Shop bored.";
    public string Syntax => "!bored";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (request.Text.StartsWith("DONE ", StringComparison.OrdinalIgnoreCase))
        {
            Console.WriteLine("shop-done");
            return Array.Empty<string>();
        }
        if (request.IsPm || !request.Text.Equals("!bored", StringComparison.OrdinalIgnoreCase))
        {
            return Array.Empty<string>();
        }
        return new[] { request.Nick + ": nothing queued" };
    }
}

public sealed class FleetOps
{
    const string Fleet = "#bobiverse";
    readonly HashSet<string> _ops = new(StringComparer.OrdinalIgnoreCase);
    HashSet<string>? _building;

    public int Count => _ops.Count;

    public bool IsOp(string nick) => _ops.Contains(nick);

    public void Apply(string line)
    {
        var cmd = IrcLink.Classify(line);
        if (cmd == "353" && IsFleet(line))
        {
            _building ??= new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var colon = line.IndexOf(" :", StringComparison.Ordinal);
            if (colon >= 0)
            {
                foreach (var token in line.Substring(colon + 2).Split(' ', StringSplitOptions.RemoveEmptyEntries))
                {
                    var nick = token.TrimStart('@', '%', '+', '~', '&');
                    if (nick.Length == 0)
                    {
                        continue;
                    }
                    var prefix = token.Substring(0, token.Length - nick.Length);
                    if (prefix.IndexOfAny(new[] { '@', '%', '~', '&' }) >= 0)
                    {
                        _building.Add(nick);
                    }
                }
            }
            return;
        }
        if (cmd == "366" && IsFleet(line) && _building is not null)
        {
            _ops.Clear();
            foreach (var nick in _building)
            {
                _ops.Add(nick);
            }
            _building = null;
            return;
        }
        if (!line.Contains(" MODE ", StringComparison.OrdinalIgnoreCase) || !IsFleet(line))
        {
            return;
        }
        var parts = line.Split(' ');
        var channelAt = -1;
        for (var i = 0; i < parts.Length; i++)
        {
            if (parts[i].Equals(Fleet, StringComparison.OrdinalIgnoreCase))
            {
                channelAt = i;
                break;
            }
        }
        if (channelAt < 0 || channelAt + 1 >= parts.Length)
        {
            return;
        }
        var sign = '+';
        var arg = channelAt + 2;
        foreach (var ch in parts[channelAt + 1])
        {
            if (ch == '+' || ch == '-')
            {
                sign = ch;
                continue;
            }
            if ("ohvbqae".IndexOf(ch) < 0)
            {
                continue;
            }
            if (arg >= parts.Length)
            {
                break;
            }
            var who = parts[arg++];
            if (ch is 'o' or 'h')
            {
                if (sign == '+')
                {
                    _ops.Add(who);
                }
                else
                {
                    _ops.Remove(who);
                }
            }
        }
    }

    static bool IsFleet(string line) => line.Contains(Fleet, StringComparison.OrdinalIgnoreCase);
}

public sealed class SelfOps
{
    readonly string _nick;
    readonly HashSet<string> _held = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _seen = new(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> _asked = new(StringComparer.OrdinalIgnoreCase);

    public SelfOps(string nick) => _nick = string.IsNullOrWhiteSpace(nick) ? "Jeeves" : nick.Trim();

    public bool Holds(string channel) => _held.Contains(channel);

    public void Apply(string line)
    {
        var cmd = IrcLink.Classify(line);
        if (cmd == "353" && TryChannel(line, out var namesChannel))
        {
            NoteNames(namesChannel, line);
            return;
        }
        if (cmd == "366" && TryChannel(line, out var endChannel))
        {
            _seen.Add(endChannel);
            return;
        }
        if (!line.Contains(" MODE ", StringComparison.OrdinalIgnoreCase))
        {
            return;
        }
        NoteMode(line);
    }

    public IReadOnlyList<string> Grants(IReadOnlyList<string> channels, bool operOk)
    {
        var need = new List<string>();
        foreach (var channel in channels)
        {
            if (!_seen.Contains(channel) || _held.Contains(channel) || _asked.Contains(channel))
            {
                continue;
            }
            _asked.Add(channel);
            need.Add(channel);
        }
        return OperCred.OpLines(operOk, need, _nick);
    }

    void NoteNames(string channel, string line)
    {
        var colon = line.IndexOf(" :", StringComparison.Ordinal);
        if (colon < 0)
        {
            return;
        }
        foreach (var token in line.Substring(colon + 2).Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            var nick = token.TrimStart('@', '%', '+', '~', '&');
            if (!nick.Equals(_nick, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            var prefix = token.Substring(0, token.Length - nick.Length);
            if (prefix.IndexOfAny(new[] { '@', '~', '&' }) >= 0)
            {
                _held.Add(channel);
                _asked.Add(channel);
            }
            else
            {
                _held.Remove(channel);
            }
        }
    }

    void NoteMode(string line)
    {
        var parts = line.Split(' ');
        var channelAt = -1;
        for (var i = 0; i < parts.Length; i++)
        {
            if (parts[i].StartsWith("#", StringComparison.Ordinal))
            {
                channelAt = i;
                break;
            }
        }
        if (channelAt < 0 || channelAt + 1 >= parts.Length)
        {
            return;
        }
        var channel = parts[channelAt];
        var sign = '+';
        var arg = channelAt + 2;
        foreach (var ch in parts[channelAt + 1])
        {
            if (ch == '+' || ch == '-')
            {
                sign = ch;
                continue;
            }
            if ("ohvbqae".IndexOf(ch) < 0)
            {
                continue;
            }
            if (arg >= parts.Length)
            {
                break;
            }
            var who = parts[arg++];
            if (ch == 'o' && who.Equals(_nick, StringComparison.OrdinalIgnoreCase))
            {
                if (sign == '+')
                {
                    _held.Add(channel);
                    _asked.Add(channel);
                }
                else
                {
                    _held.Remove(channel);
                    _asked.Remove(channel);
                }
            }
        }
    }

    public static string ChannelOf(string line)
    {
        foreach (var part in line.Split(' '))
        {
            if (part.StartsWith("#", StringComparison.Ordinal))
            {
                return part;
            }
        }
        return "";
    }

    static bool TryChannel(string line, out string channel)
    {
        channel = ChannelOf(line);
        return channel.Length > 0;
    }
}

public static class IrcLink
{
    public const string DefaultUrl = "wss://wsirc.ntsa.uk:443/";

    public static ShopMembers? Shop { get; set; }

    public static bool IrcAnnounceReady { get; private set; }

    static void SetIrcAnnounceReady(bool ready) => IrcAnnounceReady = ready;

    public static IReadOnlyList<string> RegistrationLines(string nick)
    {
        return new[]
        {
            "NICK " + nick,
            "USER " + nick + " 0 * :" + nick,
            "CAP END",
        };
    }

    public static IReadOnlyList<string> Whisper(HostApi api, string ircLine, string myNick, Func<string, bool> isOp)
    {
        if (!TryCommand(ircLine, myNick, out var from, out var target, out var text))
        {
            return Array.Empty<string>();
        }
        var pm = !target.StartsWith("#", StringComparison.Ordinal);
        var fleet = target.Equals("#bobiverse", StringComparison.OrdinalIgnoreCase);
        var shopWire = IsShopWire(text);
        var shop = !pm && !fleet && shopWire;
        if (!pm && !fleet && !shop)
        {
            return Array.Empty<string>();
        }
        if (shop && text.Trim().Equals("!bored", StringComparison.OrdinalIgnoreCase) && Shop is not null && Shop.Tracks(target) && !Shop.In(target, from))
        {
            return Array.Empty<string>();
        }
        var back = pm ? from : target;
        var verb = text.Split(' ', StringSplitOptions.RemoveEmptyEntries)[0].TrimStart('!');
        if (!shop && !isOp(from))
        {
            return new[] { "PRIVMSG " + back + " :denied (ops or halfops required)" };
        }
        var cmd = api.Commands.FirstOrDefault(c => c.Name.Equals(verb, StringComparison.OrdinalIgnoreCase));
        if (cmd is null && shopWire)
        {
            cmd = api.Commands.FirstOrDefault(c => c.Name.Equals("shopwire", StringComparison.OrdinalIgnoreCase));
        }
        if (cmd is null)
        {
            return Array.Empty<string>();
        }
        var now = DateTime.UtcNow;
        var uptime = api.UptimeSeconds;
        if (api is HostApi live)
        {
            uptime = (int)Math.Max(0, (now - live.Started).TotalSeconds);
        }
        var clocked = new HostApi
        {
            Commands = api.Commands,
            Queue = api.Queue,
            Auth = api.Auth,
            Resync = api.Resync,
            Webhooks = api.Webhooks,
            Roster = api.Roster,
            Version = api.Version,
            UptimeSeconds = uptime,
            Started = api is HostApi started ? started.Started : now,
            Utc = now,
            ChairNick = myNick,
            CatalogPath = api.CatalogPath,
        };
        IReadOnlyList<string> lines;
        try
        {
            lines = cmd.Execute(clocked, new CommandRequest(
                from,
                "",
                text,
                pm ? "" : target,
                pm,
                shop ? target.TrimStart('#') : ""));
        }
        catch (Exception ex)
        {
            FailurePath.CommandThrew(api, ex);
            return Array.Empty<string>();
        }
        var wires = new List<string>();
        foreach (var line in lines)
        {
            var clean = line.Replace("\r", " ").Replace("\n", " ");
            wires.Add("PRIVMSG " + back + " :" + clean);
        }
        return wires;
    }

    public static bool TryCommand(string line, string myNick, out string nick, out string target, out string text)
    {
        nick = "";
        target = "";
        text = "";
        var raw = line.Trim();
        if (!raw.StartsWith(":", StringComparison.Ordinal))
        {
            return false;
        }
        var bang = raw.IndexOf('!');
        if (bang < 2)
        {
            return false;
        }
        nick = raw.Substring(1, bang - 1);
        if (nick.Equals(myNick, StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        var mark = " PRIVMSG ";
        var at = raw.IndexOf(mark, StringComparison.OrdinalIgnoreCase);
        if (at < 0)
        {
            return false;
        }
        var rest = raw.Substring(at + mark.Length);
        var colon = rest.IndexOf(" :", StringComparison.Ordinal);
        if (colon < 1)
        {
            return false;
        }
        target = rest.Substring(0, colon).Trim();
        text = rest.Substring(colon + 2).Trim();
        return text.StartsWith("!", StringComparison.Ordinal) || IsPing(text) || IsShopWire(text);
    }

    public static bool IsShopWire(string text)
    {
        var body = text.Trim();
        if (body.Equals("!bored", StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }
        var verb = body.Split(' ', StringSplitOptions.RemoveEmptyEntries).FirstOrDefault() ?? "";
        return verb.Equals("ACK", StringComparison.OrdinalIgnoreCase)
            || verb.Equals("DONE", StringComparison.OrdinalIgnoreCase)
            || verb.Equals("NACK", StringComparison.OrdinalIgnoreCase)
            || verb.Equals("GIVEUP", StringComparison.OrdinalIgnoreCase);
    }

    static bool IsPing(string text)
    {
        var body = text.Trim();
        return body.Equals("ping", StringComparison.OrdinalIgnoreCase)
            || body.StartsWith("ping ", StringComparison.OrdinalIgnoreCase)
            || body.StartsWith("ping:", StringComparison.OrdinalIgnoreCase);
    }

    public static string? Reply(string line)
    {
        if (line.StartsWith("PING ", StringComparison.OrdinalIgnoreCase) || string.Equals(line, "PING", StringComparison.OrdinalIgnoreCase))
        {
            var rest = line.Length > 5 ? line.Substring(5) : "";
            return "PONG " + rest;
        }
        return null;
    }

    public static string Classify(string line)
    {
        var cmd = Command(line);
        if (cmd == "433")
        {
            return "nick-taken";
        }
        if (cmd == "001")
        {
            return "welcome";
        }
        if (cmd == "JOIN")
        {
            return "join";
        }
        return cmd.ToLowerInvariant();
    }

    public static IReadOnlyList<string> ChannelsFromRegistry(string json)
    {
        var found = new List<string>();
        using var doc = JsonDocument.Parse(json);
        if (doc.RootElement.TryGetProperty("channels", out var channels) && channels.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in channels.EnumerateArray())
            {
                AddChannel(found, item.GetString());
            }
        }
        if (found.Count == 0 && doc.RootElement.TryGetProperty("machines", out var machines) && machines.ValueKind == JsonValueKind.Array)
        {
            AddChannel(found, "#bobiverse");
            foreach (var item in machines.EnumerateArray())
            {
                var id = (item.GetString() ?? "").Trim().TrimStart('#').ToLowerInvariant();
                if (id.Length > 0 && id.All(c => char.IsLetterOrDigit(c) || c == '-'))
                {
                    AddChannel(found, "#" + id);
                }
            }
        }
        if (found.Count == 0)
        {
            AddChannel(found, "#bobiverse");
        }
        return found;
    }

    public static async Task RunAsync(HostApi api, CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                await RunOnceAsync(api, stoppingToken);
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
            {
                return;
            }
            catch (Exception ex)
            {
                Log("connect-fail cause=" + SafeDetail(ex));
            }
            try
            {
                await Task.Delay(TimeSpan.FromSeconds(15), stoppingToken);
            }
            catch (OperationCanceledException)
            {
                return;
            }
        }
    }

    static async Task RunOnceAsync(HostApi api, CancellationToken stoppingToken)
    {
        var socketOpen = false;
        var welcomed = false;
        try
        {
        var url = Environment.GetEnvironmentVariable("JEEVES_IRC_URL");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = DefaultUrl;
        }
        if (IrcSession.RefuseTransport(url) is string why)
        {
            Log("refuse " + why);
            return;
        }
        var nick = Environment.GetEnvironmentVariable("JEEVES_NICK");
        if (string.IsNullOrWhiteSpace(nick))
        {
            nick = "Jeeves";
        }
        var channels = LoadChannels();
        Log("commands=" + api.Commands.Count);
        OperCred.Cred? oper = null;
        var operState = "nocred";
        try
        {
            oper = OperCred.Load();
            if (oper is not null)
            {
                operState = "pending";
            }
        }
        catch (Exception ex)
        {
            operState = "unreadable";
            Log("oper=unreadable cause=" + ex.GetType().Name);
        }
        using var ws = new ClientWebSocket();
        ws.Options.AddSubProtocol("text.ircv3.net");
        ws.Options.AddSubProtocol("binary.ircv3.net");
        Log("connecting " + SafeUrl(url));
        await ws.ConnectAsync(new Uri(url), stoppingToken);
        socketOpen = true;
        Log("socket-open protocol=" + (ws.SubProtocol ?? "none"));
        var connectPassword = LoadConnectPassword();
        if (!string.IsNullOrEmpty(connectPassword))
        {
            await SendAsync(ws, "PASS " + connectPassword, stoppingToken);
        }
        var secret = LoadSecret();
        var user = Environment.GetEnvironmentVariable("BOB_IRC_SASL_USER");
        if (string.IsNullOrWhiteSpace(user))
        {
            user = nick;
        }
        var phase = string.IsNullOrEmpty(secret) ? "register" : "sasl";
        if (phase == "sasl")
        {
            await SendAsync(ws, "CAP REQ :sasl", stoppingToken);
        }
        else
        {
            foreach (var line in RegistrationLines(nick))
            {
                await SendAsync(ws, line, stoppingToken);
            }
        }
        var fleetOps = new FleetOps();
        var selfOps = new SelfOps(nick);
        var shopMembers = new ShopMembers();
        Shop = shopMembers;
        var privs = new JoinPrivSession(nick, LoadMachines(), JoinPrivSession.OwnerAccounts());
        var buffer = new byte[8192];
        while (ws.State == WebSocketState.Open && !stoppingToken.IsCancellationRequested)
        {
            var text = await ReceiveAsync(ws, buffer, stoppingToken);
            if (text is null)
            {
                Log("socket-closed");
                return;
            }
            Log("rx " + PublicLine(text));
            foreach (var gone in shopMembers.Apply(text))
            {
                if (StatusFacts.DropPending(gone))
                {
                    Log("offer-drop nick=" + gone);
                }
            }
            fleetOps.Apply(text);
            selfOps.Apply(text);
            foreach (var grant in privs.OnLine(text, operState == "ok"))
            {
                await SendAsync(ws, grant, stoppingToken);
                Log("priv-grant " + grant);
            }
            if (IrcLink.Classify(text) == "366" && text.Contains("#bobiverse", StringComparison.OrdinalIgnoreCase))
            {
                Log("fleet-ops=" + fleetOps.Count);
            }
            foreach (var wire in Whisper(api, text, nick, fleetOps.IsOp))
            {
                await SendAsync(ws, wire, stoppingToken);
                Log("cmd-reply lines=1");
            }
            var reply = Reply(text.Trim());
            if (reply is not null)
            {
                await SendAsync(ws, reply, stoppingToken);
                continue;
            }
            if (phase == "sasl")
            {
                var saslCmd = Command(text);
                if (saslCmd == "CAP" && text.Contains(" ACK ", StringComparison.Ordinal) && text.Contains("sasl", StringComparison.OrdinalIgnoreCase))
                {
                    await SendAsync(ws, "AUTHENTICATE PLAIN", stoppingToken);
                    continue;
                }
                if (saslCmd == "AUTHENTICATE")
                {
                    await SendAsync(ws, "AUTHENTICATE " + SaslPlain(user, secret!), stoppingToken);
                    continue;
                }
                if (saslCmd == "CAP" && text.Contains(" NAK ", StringComparison.Ordinal))
                {
                    Log("no-sasl");
                    phase = "register";
                    foreach (var line in RegistrationLines(nick))
                    {
                        await SendAsync(ws, line, stoppingToken);
                    }
                    continue;
                }
                if (saslCmd == "903")
                {
                    Log("sasl-ok");
                    phase = "register";
                    foreach (var line in RegistrationLines(nick))
                    {
                        await SendAsync(ws, line, stoppingToken);
                    }
                    continue;
                }
                if (saslCmd is "902" or "904" or "905" or "906" or "907" or "FAIL")
                {
                    Log("no-sasl");
                    phase = "register";
                    foreach (var line in RegistrationLines(nick))
                    {
                        await SendAsync(ws, line, stoppingToken);
                    }
                    continue;
                }
            }
            var kind = Classify(text);
            if (kind == "464" && !welcomed)
            {
                Log("pass-rejected");
                return;
            }
            if (operState == "pending" && kind is "491" or "481")
            {
                operState = "failed";
                Log("oper=failed");
            }
            if (operState == "pending" && kind == "381")
            {
                operState = "ok";
                Log("oper=ok");
                foreach (var line in selfOps.Grants(channels, true))
                {
                    await SendAsync(ws, line, stoppingToken);
                    Log("self-op " + line);
                }
                foreach (var grant in privs.Replay(true))
                {
                    await SendAsync(ws, grant, stoppingToken);
                    Log("priv-grant " + grant);
                }
            }
            if (text.Contains(" +o ", StringComparison.Ordinal) && text.Contains(nick, StringComparison.OrdinalIgnoreCase))
            {
                Log("op-in " + ModeChannel(text));
            }
            if (kind == "366")
            {
                var listed = SelfOps.ChannelOf(text);
                if (listed.Length > 0 && selfOps.Holds(listed))
                {
                    Log("self-op skip " + listed);
                }
                var useOper = operState == "ok";
                if (useOper || operState == "failed" || oper is null)
                {
                    foreach (var line in selfOps.Grants(channels, useOper))
                    {
                        await SendAsync(ws, line, stoppingToken);
                        Log("self-op " + line);
                    }
                }
            }
            if (kind == "nick-taken")
            {
                Log("nick-taken");
                return;
            }
            if (kind == "welcome" && !welcomed)
            {
                welcomed = true;
                SetIrcAnnounceReady(true);
                foreach (var channel in channels)
                {
                    await SendAsync(ws, "JOIN " + channel, stoppingToken);
                }
                Log("channel-sync registered=" + channels.Count + " joined=" + string.Join(",", channels));
                foreach (var channel in channels)
                {
                    await SendAsync(ws, "NAMES " + channel, stoppingToken);
                }
                if (operState == "pending" && oper is OperCred.Cred cred)
                {
                    Log("oper-sending name=" + cred.Name);
                    await SendAsync(ws, "OPER " + cred.Name + " " + cred.Password, stoppingToken);
                }
            }
        }
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            throw;
        }
        catch (Exception ex)
        {
            var where = socketOpen ? "reader" : "irc";
            FailurePath.ServiceFault(api, where, ex, IrcAnnounceReady);
            throw;
        }
        finally
        {
            SetIrcAnnounceReady(false);
        }
    }

    static async Task SendAsync(ClientWebSocket ws, string line, CancellationToken stoppingToken)
    {
        var bytes = Encoding.UTF8.GetBytes(line);
        await ws.SendAsync(bytes, WebSocketMessageType.Text, true, stoppingToken);
    }

    static async Task<string?> ReceiveAsync(ClientWebSocket ws, byte[] buffer, CancellationToken stoppingToken)
    {
        using var ms = new MemoryStream();
        while (true)
        {
            var result = await ws.ReceiveAsync(buffer, stoppingToken);
            if (result.MessageType == WebSocketMessageType.Close)
            {
                return null;
            }
            ms.Write(buffer, 0, result.Count);
            if (result.EndOfMessage)
            {
                return Encoding.UTF8.GetString(ms.ToArray()).Trim();
            }
        }
    }

    static IReadOnlyList<string> LoadChannels()
    {
        foreach (var path in RegistryPaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    return ChannelsFromRegistry(File.ReadAllText(path));
                }
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
        return new[] { "#bobiverse" };
    }

    static IReadOnlySet<string> LoadMachines()
    {
        foreach (var path in RegistryPaths())
        {
            try
            {
                if (File.Exists(path))
                {
                    return RegistryMachines.FromJson(File.ReadAllText(path));
                }
            }
            catch (IOException)
            {
            }
            catch (JsonException)
            {
            }
        }
        return new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    }

    static IEnumerable<string> RegistryPaths()
    {
        var env = Environment.GetEnvironmentVariable("JEEVES_REGISTRY");
        if (!string.IsNullOrWhiteSpace(env))
        {
            yield return env;
        }
        yield return @"C:\Users\Administrator\.bobiverse\registered-machines.json";
        var home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        if (!string.IsNullOrWhiteSpace(home))
        {
            yield return Path.Combine(home, ".bobiverse", "registered-machines.json");
        }
    }

    static void AddChannel(List<string> found, string? name)
    {
        var channel = (name ?? "").Trim();
        if (channel.Length < 2 || channel[0] != '#' || channel.Any(char.IsWhiteSpace))
        {
            return;
        }
        if (found.Any(existing => string.Equals(existing, channel, StringComparison.OrdinalIgnoreCase)))
        {
            return;
        }
        found.Add(channel);
    }

    static string ModeChannel(string line)
    {
        foreach (var part in line.Split(' '))
        {
            if (part.StartsWith("#", StringComparison.Ordinal))
            {
                return part;
            }
        }
        return "#";
    }

    static string Command(string line)
    {
        var parts = line.Trim().Split(' ');
        var index = line.TrimStart().StartsWith(":", StringComparison.Ordinal) ? 1 : 0;
        return index < parts.Length ? parts[index] : "";
    }

    static string SafeUrl(string url)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var uri))
        {
            return "wss";
        }
        var port = uri.Port == -1 ? 443 : uri.Port;
        return uri.Scheme + "://" + uri.Host + ":" + port + uri.AbsolutePath;
    }

    static string? LoadConnectPassword()
    {
        var env = Environment.GetEnvironmentVariable("BOB_IRC_PASSWORD");
        if (!string.IsNullOrWhiteSpace(env))
        {
            return env.Trim();
        }
        foreach (var path in new[]
        {
            Environment.GetEnvironmentVariable("JEEVES_IRC_PASSWORD_FILE"),
            @"C:\ai\jeeves\config\ergo.password",
            @"C:\Users\Administrator\.grok\ergo\connect.password",
        })
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
            {
                continue;
            }
            var text = File.ReadAllText(path).Trim();
            if (text.Length > 0)
            {
                return text;
            }
        }
        return null;
    }

    static string? LoadSecret()
    {
        foreach (var name in new[] { "BOB_IRC_SASL_PASSWORD", "BOB_NICKSERV_PASSWORD" })
        {
            var value = Environment.GetEnvironmentVariable(name);
            if (!string.IsNullOrWhiteSpace(value))
            {
                return value.Trim();
            }
        }
        foreach (var path in new[]
        {
            Environment.GetEnvironmentVariable("JEEVES_NICKSERV_FILE"),
            @"C:\ai\jeeves\config\nickserv.password",
            @"C:\Users\Administrator\.jeeves\nickserv.password",
            @"C:\ai\jeeves\home-jeeves\nickserv.password",
        })
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
            {
                continue;
            }
            var text = File.ReadAllText(path).Trim();
            if (text.Length > 0)
            {
                return text;
            }
        }
        return null;
    }

    static string SaslPlain(string user, string secret)
    {
        var raw = Encoding.UTF8.GetBytes("\0" + user + "\0" + secret);
        return Convert.ToBase64String(raw);
    }

    static string SafeDetail(Exception ex)
    {
        var msg = (ex.Message ?? "").Replace("\r", " ").Replace("\n", " ").Trim();
        if (msg.Length > 140)
        {
            msg = msg.Substring(0, 140);
        }
        return ex.GetType().Name + " " + msg;
    }

    static string PublicLine(string line)
    {
        var lower = line.ToLowerInvariant();
        foreach (var word in new[] { "identify", "authenticate", "pass ", "oper " })
        {
            if (lower.Contains(word))
            {
                return "redacted";
            }
        }
        return line.Length > 160 ? line.Substring(0, 160) : line;
    }

    static void Log(string line)
    {
        var row = DateTime.UtcNow.ToString("o") + " " + line;
        Console.WriteLine(row);
        try
        {
            var dir = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "logs"));
            Directory.CreateDirectory(dir);
            File.AppendAllText(Path.Combine(dir, "net8-irc.log"), row + Environment.NewLine);
        }
        catch (IOException)
        {
        }
    }
}
