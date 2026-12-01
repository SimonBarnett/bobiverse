using System.Text;

namespace Bobiverse.AircServiceNet.Irc;

public sealed class IrcSession
{
    private readonly AircServiceOptions _options;
    private readonly AircCredentials _creds;
    private readonly AircServiceLog _log;
    private readonly IIrcTransport _transport;
    private readonly IrcTransportTarget _transportTarget;
    private readonly CancellationToken _ct;

    private string _nick;
    private bool _namesEndSeen;
    private bool _agpkAnnounced;
    private string? _serverNick;
    private string _channel = MachineIdentity.WonderlandChannel;
    private bool _wantSasl;
    private bool _awaitingAuthPlus;
    private bool _capEnded;
    private string _probeState = "idle"; // idle | waiting | done
    private DateTime _probeDeadlineUtc;
    private DateTime _registeredAtUtc;
    private bool _joinSent;
    private bool _joinedConfirmed;
    private DateTime _pendingJoinDeadlineUtc;

    public bool IsRegistered { get; private set; }
    public bool IsJoined => _joinedConfirmed;
    public string? EndReason { get; private set; }

    public IrcSession(
        AircServiceOptions options,
        AircCredentials creds,
        AircServiceLog log,
        IIrcTransport transport,
        IrcTransportTarget transportTarget,
        CancellationToken ct)
    {
        _options = options;
        _creds = creds;
        _log = log;
        _transport = transport;
        _transportTarget = transportTarget;
        _ct = ct;
        _nick = options.ResolvedNick;
        if (string.Equals(options.ShopMode, "registered", StringComparison.OrdinalIgnoreCase))
        {
            _channel = MachineIdentity.ShopChannel(options.Machine);
        }
        else
        {
            _channel = MachineIdentity.WonderlandChannel;
        }
    }

    public async Task RunUntilEndAsync(CancellationToken ct)
    {
        await SendHandshakeAsync(ct).ConfigureAwait(false);
        while (EndReason is null && !ct.IsCancellationRequested)
        {
            CheckProbeTimer();
            CheckPendingJoinDeadline();
            var (result, line) = await _transport.ReadLineAsync(TimeSpan.FromSeconds(2), ct).ConfigureAwait(false);
            if (result == IrcReadResult.Cancelled)
            {
                return;
            }

            if (result is IrcReadResult.Eof or IrcReadResult.Error)
            {
                EndReason = result.ToString();
                return;
            }

            if (result == IrcReadResult.Timeout)
            {
                continue;
            }

            if (!string.IsNullOrWhiteSpace(line))
            {
                HandleLine(line);
            }
        }
    }

    public async Task SendQuitBestEffortAsync(CancellationToken ct)
    {
        try
        {
            await _transport.WriteLineAsync("QUIT :shutdown", ct).ConfigureAwait(false);
        }
        catch (IOException)
        {
        }
    }

    private async Task SendHandshakeAsync(CancellationToken ct)
    {
        if (!string.IsNullOrEmpty(_creds.ServerPassword))
        {
            await _transport.WriteLineAsync("PASS " + _creds.ServerPassword, ct).ConfigureAwait(false);
        }

        _wantSasl = _options.SasLEnabled
            && _creds.NickServPassword is not null
            && _creds.NickServAccountKnown
            && !_creds.NickServPasswordMinted;

        var caps = "account-notify extended-join account-tag";
        if (_wantSasl)
        {
            caps = "sasl " + caps;
        }

        await _transport.WriteLineAsync("CAP REQ :" + caps, ct).ConfigureAwait(false);
        await _transport.WriteLineAsync("NICK " + _nick, ct).ConfigureAwait(false);
        await _transport.WriteLineAsync($"USER {_nick} 0 * :airc console service", ct).ConfigureAwait(false);

        if (!_wantSasl)
        {
            await _transport.WriteLineAsync("CAP END", ct).ConfigureAwait(false);
            _capEnded = true;
        }

        await NickServBestEffortAsync(ct).ConfigureAwait(false);
    }

    private async Task NickServBestEffortAsync(CancellationToken ct)
    {
        if (string.IsNullOrEmpty(_creds.NickServPassword))
        {
            return;
        }

        await _transport.WriteLineAsync(
            $"PRIVMSG NickServ :IDENTIFY {_nick} {_creds.NickServPassword}", ct).ConfigureAwait(false);
        await _transport.WriteLineAsync(
            $"PRIVMSG NickServ :REGISTER {_creds.NickServPassword} console@{_options.Machine}.local",
            ct).ConfigureAwait(false);
    }

    private void HandleLine(string raw)
    {
        var msg = IrcMessage.Parse(raw);
        if (string.Equals(msg.Command, "PING", StringComparison.OrdinalIgnoreCase))
        {
            _ = _transport.WriteLineAsync("PONG " + (msg.Args.Count > 0 ? msg.Args[0] : ""), _ct);
            return;
        }

        if (string.Equals(msg.Command, "AUTHENTICATE", StringComparison.OrdinalIgnoreCase)
            && _awaitingAuthPlus)
        {
            _ = SendSaslPlainAsync();
            return;
        }

        if (string.Equals(msg.Command, "CAP", StringComparison.OrdinalIgnoreCase))
        {
            HandleCap(msg);
            return;
        }

        if (msg.Command is "900" or "903")
        {
            _creds.MarkNickServOk(msg.Command);
            _ = CapEndAsync();
            return;
        }

        if (msg.Command is "904" or "905" or "906" or "907")
        {
            _ = CapEndAsync();
            return;
        }

        if (string.Equals(msg.Command, "001", StringComparison.Ordinal))
        {
            _serverNick = msg.Args.Count > 0 ? msg.Args[0] : _nick;
            IsRegistered = true;
            _registeredAtUtc = DateTime.UtcNow;
            if (_transportTarget.Kind == IrcTransportKind.Wss)
            {
                _log.InfoTransportWss(_transportTarget.HostOrUrl, _serverNick);
            }
            else
            {
                _log.InfoTransportTls(_transportTarget.HostOrUrl, _transportTarget.Port, _serverNick);
            }

            AfterWelcome();
            return;
        }

        if (string.Equals(msg.Command, "433", StringComparison.Ordinal))
        {
            EndReason = "nick-in-use";
            return;
        }

        if (string.Equals(msg.Command, "ERROR", StringComparison.OrdinalIgnoreCase)
            || msg.Command is "464" or "465")
        {
            var trailer = msg.Args.Count > 0 ? msg.Args[^1] : "";
            EndReason = "irc-" + msg.Command + ":" + _log.SanitizeServerText(trailer);
            return;
        }

        if (string.Equals(msg.Command, "NICK", StringComparison.OrdinalIgnoreCase))
        {
            var who = IrcMessage.NickFromPrefix(msg.Prefix);
            if (string.Equals(who, _nick, StringComparison.OrdinalIgnoreCase))
            {
                _serverNick = msg.Args.Count > 0 ? msg.Args[0] : who;
            }
            return;
        }

        if (string.Equals(msg.Command, "NOTICE", StringComparison.OrdinalIgnoreCase))
        {
            HandleNotice(msg);
            return;
        }

        if (string.Equals(msg.Command, "JOIN", StringComparison.OrdinalIgnoreCase))
        {
            var who = IrcMessage.NickFromPrefix(msg.Prefix);
            var chan = msg.Args.Count > 0 ? msg.Args[0] : "";
            if (string.Equals(who, _serverNick ?? _nick, StringComparison.OrdinalIgnoreCase)
                && string.Equals(chan, _channel, StringComparison.OrdinalIgnoreCase))
            {
                _joinedConfirmed = true;
                _log.InfoJoined(chan, who);
                _ = _transport.WriteLineAsync("NAMES " + _channel, _ct);
            }

            return;
        }

        if (string.Equals(msg.Command, "366", StringComparison.Ordinal))
        {
            var chan = NamesNumericChannel(msg);
            if (string.Equals(chan, _channel, StringComparison.OrdinalIgnoreCase))
            {
                _namesEndSeen = true;
                _ = TryAnnounceAgpkAsync();
            }

            return;
        }

        if (msg.Command is "PART" or "KICK")
        {
            var who = IrcMessage.NickFromPrefix(msg.Prefix);
            if (string.Equals(who, _serverNick ?? _nick, StringComparison.OrdinalIgnoreCase))
            {
                _joinedConfirmed = false;
                _joinSent = false;
                _log.Info("lost-control reason=" + msg.Command);
                _ = JoinChannelAsync();
            }
        }
    }

    private void HandleCap(IrcMessage msg)
    {
        var joined = string.Join(" ", msg.Args).ToLowerInvariant();
        if (joined.Contains("ack") && joined.Contains("sasl") && _wantSasl)
        {
            _awaitingAuthPlus = true;
            _ = _transport.WriteLineAsync("AUTHENTICATE PLAIN", _ct);
            return;
        }

        if (joined.Contains("nak") || (joined.Contains("ack") && !joined.Contains("sasl") && _wantSasl))
        {
            _ = CapEndAsync();
        }
    }

    private async Task SendSaslPlainAsync()
    {
        if (string.IsNullOrEmpty(_creds.NickServPassword))
        {
            await CapEndAsync().ConfigureAwait(false);
            return;
        }

        var raw = $"{_nick}\0{_nick}\0{_creds.NickServPassword}";
        var b64 = Convert.ToBase64String(Encoding.UTF8.GetBytes(raw));
        const int chunkSize = 400;
        for (var i = 0; i < b64.Length; i += chunkSize)
        {
            var len = Math.Min(chunkSize, b64.Length - i);
            var chunk = b64.Substring(i, len);
            await _transport.WriteLineAsync("AUTHENTICATE " + chunk, _ct).ConfigureAwait(false);
            if (len == chunkSize && i + len == b64.Length)
            {
                await _transport.WriteLineAsync("AUTHENTICATE +", _ct).ConfigureAwait(false);
            }
        }

        _awaitingAuthPlus = false;
    }

    private async Task CapEndAsync()
    {
        if (_capEnded)
        {
            return;
        }

        await _transport.WriteLineAsync("CAP END", _ct).ConfigureAwait(false);
        _capEnded = true;
    }

    private void AfterWelcome()
    {
        var mode = _options.ShopMode;
        if (string.Equals(mode, "registered", StringComparison.OrdinalIgnoreCase))
        {
            ApplyShopMode("registered");
            return;
        }

        if (string.Equals(mode, "wonderland", StringComparison.OrdinalIgnoreCase))
        {
            ApplyShopMode("wonderland");
            return;
        }

        _probeState = "waiting";
        _probeDeadlineUtc = DateTime.UtcNow.AddSeconds(ShopSelector.ChanServProbeSeconds);
        _log.Info("chanserv-probe " + MachineIdentity.ShopChannel(_options.Machine));
        _ = _transport.WriteLineAsync(
            "PRIVMSG ChanServ :INFO " + MachineIdentity.ShopChannel(_options.Machine), _ct);
    }

    private void HandleNotice(IrcMessage msg)
    {
        var src = IrcMessage.NickFromPrefix(msg.Prefix).ToLowerInvariant();
        if (_probeState != "waiting" || src is not ("chanserv" or "cs"))
        {
            return;
        }

        var trailing = msg.Args.Count > 0 ? msg.Args[^1] : "";
        var shop = MachineIdentity.ShopChannel(_options.Machine);
        var status = ShopSelector.ParseChanServInfo(trailing, shop);
        _log.InfoChanServ(status.ToString().ToLowerInvariant());
        if (status == ChanServProbeResult.Unknown)
        {
            return;
        }

        ApplyShopMode(status == ChanServProbeResult.Registered ? "registered" : "wonderland");
    }

    private void ApplyShopMode(string mode)
    {
        _probeState = "done";
        if (string.Equals(mode, "registered", StringComparison.OrdinalIgnoreCase))
        {
            _channel = MachineIdentity.ShopChannel(_options.Machine);
            _nick = MachineIdentity.MachineConsoleNick(_options.Machine);
            _log.InfoControlChannel(_channel, ShopSelector.ControlChannelReason("registered"));
        }
        else
        {
            _channel = MachineIdentity.WonderlandChannel;
            _log.InfoControlChannel(_channel, ShopSelector.ControlChannelReason("wonderland"));
        }

        _ = JoinChannelAsync();
    }

    private async Task JoinChannelAsync()
    {
        if (_joinSent)
        {
            return;
        }

        if (string.Equals(_options.ShopMode, "registered", StringComparison.OrdinalIgnoreCase)
            || _channel == MachineIdentity.ShopChannel(_options.Machine))
        {
            if (_serverNick is null
                || !string.Equals(_serverNick, _nick, StringComparison.OrdinalIgnoreCase))
            {
                _pendingJoinDeadlineUtc = DateTime.UtcNow.AddSeconds(10);
                return;
            }
        }

        _pendingJoinDeadlineUtc = DateTime.MinValue;
        await _transport.WriteLineAsync("JOIN " + _channel, _ct).ConfigureAwait(false);
        _joinSent = true;
        _log.InfoJoinSent(_channel);
    }

    private async Task TryAnnounceAgpkAsync()
    {
        if (_agpkAnnounced || !_namesEndSeen)
        {
            return;
        }

        var body = ConsoleSealIdentity.AgpkPrivmsgBody(_options.Home);
        if (string.IsNullOrEmpty(body))
        {
            return;
        }

        await _transport.WriteLineAsync(
            $"PRIVMSG {_channel} :{body}",
            _ct).ConfigureAwait(false);
        _agpkAnnounced = true;
        _log.InfoAgpkAnnounced(_channel);
    }

    private void CheckProbeTimer()
    {
        if (_probeState != "waiting" || DateTime.UtcNow < _probeDeadlineUtc)
        {
            return;
        }

        _log.Info("chanserv-probe timeout -> wonderland");
        ApplyShopMode("wonderland");
    }

    private void CheckPendingJoinDeadline()
    {
        if (_pendingJoinDeadlineUtc == DateTime.MinValue || DateTime.UtcNow < _pendingJoinDeadlineUtc)
        {
            return;
        }

        _pendingJoinDeadlineUtc = DateTime.MinValue;
        EndReason = "nick-not-confirmed";
    }

    /// <summary>353: nick = #chan :nicks | 366: nick #chan :End (parity with Python <c>_names_channel</c>).</summary>
    internal static string NamesNumericChannel(IrcMessage msg)
    {
        if (msg.Args.Count >= 3
            && (msg.Args[1] == "=" || msg.Args[1] == "*" || msg.Args[1] == "@"))
        {
            return msg.Args[2];
        }

        if (msg.Args.Count >= 2)
        {
            return msg.Args[1];
        }

        return msg.Args.Count > 0 ? msg.Args[0] : "";
    }
}
