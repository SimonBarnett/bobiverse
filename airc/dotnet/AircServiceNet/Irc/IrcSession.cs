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
    private readonly ChannelMemberMap _memberMap = new();
    private IrcOpsAuth _auth = null!;
    private bool _namesRequested;
    private readonly OperatorShellJobQueue _shellQueue;
    private readonly CredIrcProtocol _cred;

    public bool IsRegistered { get; private set; }
    public bool NamesSynced => _memberMap.Synced;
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

        _memberMap.SetChannel(_channel);
        _auth = new IrcOpsAuth(_memberMap, new[] { _nick, options.ResolvedNick });
        _shellQueue = new OperatorShellJobQueue(
            (n, text) => ReplyToNickAsync(n, text),
            _log,
            _options.Home);
        _cred = new CredIrcProtocol();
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
        catch (InvalidOperationException)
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
            var newNick = msg.Args.Count > 0 ? msg.Args[0] : "";
            if (string.Equals(who, _nick, StringComparison.OrdinalIgnoreCase))
            {
                _serverNick = string.IsNullOrEmpty(newNick) ? who : newNick;
            }

            if (!string.IsNullOrEmpty(who) && !string.IsNullOrEmpty(newNick))
            {
                _memberMap.OnNick(who, newNick);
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
                _ = RequestNamesAsync();
            }

            if (!string.IsNullOrEmpty(chan))
            {
                _memberMap.OnJoin(chan, who);
            }

            return;
        }

        HandleMemberSync(msg);

        if (string.Equals(msg.Command, "PRIVMSG", StringComparison.OrdinalIgnoreCase))
        {
            HandlePrivmsg(msg);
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

        _memberMap.SetChannel(_channel);
        _auth = new IrcOpsAuth(_memberMap, new[] { _nick, _serverNick ?? "", _options.ResolvedNick });
        _namesRequested = false;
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

    private async Task RequestNamesAsync()
    {
        if (_namesRequested || string.IsNullOrEmpty(_channel))
        {
            return;
        }

        _namesRequested = true;
        await _transport.WriteLineAsync("NAMES " + _channel, _ct).ConfigureAwait(false);
    }

    private static bool SameChannel(string? a, string? b)
    {
        static string Norm(string? c) => (c ?? "").Trim().TrimStart('#').ToLowerInvariant();
        var na = Norm(a);
        var nb = Norm(b);
        return !string.IsNullOrEmpty(na) && na == nb;
    }

    private void HandleMemberSync(IrcMessage msg)
    {
        var cmd = msg.Command;
        if (cmd is "353" or "366" or "MODE" or "PART" or "KICK" or "QUIT" or "NICK")
        {
            // handled below
        }
        else
        {
            return;
        }

        string NamesChannel()
        {
            if (msg.Args.Count >= 3 && msg.Args[1] is "=" or "*" or "@")
            {
                return msg.Args[2];
            }

            return msg.Args.Count >= 2 ? msg.Args[1] : "";
        }

        if (cmd == "353")
        {
            var ch = NamesChannel();
            if (string.IsNullOrEmpty(ch))
            {
                return;
            }

            if (SameChannel(ch, _channel) && _memberMap.Synced)
            {
                _memberMap.SetChannel(_channel);
            }

            var names = msg.Args.Count > 0 ? msg.Args[^1] : "";
            _memberMap.ApplyNames(ch, names);
            return;
        }

        if (cmd == "366")
        {
            var ch = NamesNumericChannel(msg);
            if (SameChannel(ch, _channel))
            {
                _memberMap.MarkSynced();
                _log.Info($"names-synced channel={_channel}");
                _namesEndSeen = true;
                _ = TryAnnounceAgpkAsync();
            }

            return;
        }

        if (cmd == "JOIN")
        {
            return;
        }

        if (cmd == "PART")
        {
            var who = IrcMessage.NickFromPrefix(msg.Prefix);
            var ch = msg.Args.Count > 0 ? msg.Args[0] : "";
            if (!string.IsNullOrEmpty(ch))
            {
                _memberMap.OnPart(ch, who);
            }

            return;
        }

        if (cmd == "QUIT")
        {
            _memberMap.OnQuit(IrcMessage.NickFromPrefix(msg.Prefix));
            return;
        }

        if (cmd == "KICK")
        {
            var ch = msg.Args.Count > 0 ? msg.Args[0] : "";
            var knick = msg.Args.Count > 1 ? msg.Args[1] : "";
            if (!string.IsNullOrEmpty(ch) && !string.IsNullOrEmpty(knick))
            {
                _memberMap.OnKick(ch, knick);
            }

            return;
        }

        if (cmd == "NICK")
        {
            var oldNick = IrcMessage.NickFromPrefix(msg.Prefix);
            var newNick = msg.Args.Count > 0 ? msg.Args[0] : "";
            if (!string.IsNullOrEmpty(oldNick) && !string.IsNullOrEmpty(newNick))
            {
                _memberMap.OnNick(oldNick, newNick);
            }

            return;
        }

        if (cmd == "MODE")
        {
            var ch = msg.Args.Count > 0 ? msg.Args[0] : "";
            var modes = msg.Args.Count > 1 ? msg.Args[1] : "";
            var modeArgs = msg.Args.Count > 2 ? msg.Args.Skip(2).ToList() : new List<string>();
            if (!string.IsNullOrEmpty(ch))
            {
                _memberMap.OnMode(ch, modes, modeArgs);
            }
        }
    }

    private void HandlePrivmsg(IrcMessage msg)
    {
        var target = msg.Args.Count > 0 ? msg.Args[0] : "";
        var body = msg.Args.Count > 1 ? msg.Args[^1] : "";
        var nick = IrcMessage.NickFromPrefix(msg.Prefix);
        var consoleNick = (_serverNick ?? _nick).Trim();

        if (!IsControlTarget(target, consoleNick))
        {
            return;
        }

        var cleaned = ConsoleOperatorText.Sanitize(body);
        if (string.IsNullOrEmpty(cleaned))
        {
            return;
        }

        if (!string.Equals(target, consoleNick, StringComparison.OrdinalIgnoreCase) && IsSeatOffer(cleaned))
        {
            return;
        }

        if (!TryBuildOperatorReply(cleaned, nick, out var reply, out var deferReply))
        {
            return;
        }

        if (deferReply)
        {
            return;
        }

        _ = ReplyToNickAsync(nick, reply);
    }

    private bool TryBuildOperatorReply(string cleaned, string nick, out string reply, out bool deferReply)
    {
        reply = "";
        deferReply = false;

        if (StatusVerb.TryParse(cleaned, out var jobId, out var isStatus) && isStatus)
        {
            var reason = _auth.DenyReason(nick);
            if (!string.IsNullOrEmpty(reason))
            {
                _log.Info($"auth-deny nick={nick} reason={reason} verb=STATUS");
                reply = StatusVerb.FormatDenyReply(jobId, reason);
            }
            else
            {
                _log.Info($"auth-allow nick={nick} verb=STATUS");
                reply = StatusVerb.FormatAcceptReply(_options.Machine, jobId);
            }

            return true;
        }

        if (UpdateVerb.TryParseAllowlisted(cleaned, out jobId, out var product, out var version, out var allowlisted))
        {
            var reason = _auth.DenyReason(nick);
            if (!string.IsNullOrEmpty(reason))
            {
                _log.Info($"auth-deny nick={nick} reason={reason} verb=UPDATE");
                reply = ControlVerbReplies.FormatAuthDeny(jobId, reason);
                return true;
            }

            if (allowlisted)
            {
                _log.Info($"auth-allow nick={nick} verb=UPDATE");
                reply = UpdateVerb.FormatAcceptReply(jobId, product, version);
                return true;
            }

            _log.Info($"auth-allow nick={nick} verb=UPDATE usage");
            reply = ControlVerbReplies.FormatUsage(jobId, "UPDATE", UpdateVerb.UsageAllowed);
            return true;
        }

        if (JobsVerb.TryParseVersion(cleaned, out jobId, out var isVersion))
        {
            var reason = _auth.DenyReason(nick);
            if (!string.IsNullOrEmpty(reason))
            {
                _log.Info($"auth-deny nick={nick} reason={reason} verb=VERSION");
                reply = ControlVerbReplies.FormatAuthDeny(jobId, reason);
                return true;
            }

            if (isVersion)
            {
                var ver = AircVersionProbe.ReadAircVersion(_options.Home);
                _log.Info($"auth-allow nick={nick} verb=VERSION");
                reply = JobsVerb.FormatAcceptReply(_options.Machine, ver, jobId);
                return true;
            }

            _log.Info($"auth-allow nick={nick} verb=JOB usage");
            reply = ControlVerbReplies.FormatUsage(jobId, "JOB", JobsVerb.UsageAllowed);
            return true;
        }

        // FR #11808: CRED / CRED-SEAL must never reach the PowerShell shell.
        var credReply = _cred.TryBuildReply(cleaned, nick, _options.Home);
        if (credReply is not null)
        {
            OperatorJobId.Split(cleaned, out jobId, out _);
            var credReason = _auth.DenyReason(nick);
            if (!string.IsNullOrEmpty(credReason))
            {
                _log.Info($"auth-deny nick={nick} reason={credReason} verb=CRED");
                reply = ControlVerbReplies.FormatAuthDeny(jobId, credReason);
            }
            else
            {
                _log.Info($"auth-allow nick={nick} verb=CRED");
                reply = credReply;
            }

            return true;
        }

        if (!ShellVerb.TryParse(cleaned, out jobId))
        {
            return false;
        }

        var shellReason = _auth.DenyReason(nick);
        if (!string.IsNullOrEmpty(shellReason))
        {
            _log.Info($"auth-deny nick={nick} reason={shellReason} verb=shell");
            reply = ControlVerbReplies.FormatAuthDeny(jobId, shellReason);
            return true;
        }

        _log.Info($"auth-allow nick={nick} verb=shell");
        deferReply = _shellQueue.TryStart(nick, cleaned);
        if (!deferReply)
        {
            reply = ControlVerbReplies.FormatUsage(jobId, "shell", ShellVerb.UsageAllowed);
        }

        return true;
    }

    private static bool IsSeatOffer(string text)
    {
        var body = (text ?? "").Trim();
        var colon = body.IndexOf(':');
        if (colon <= 0 || colon > 64)
        {
            return false;
        }
        var rest = body.Substring(colon + 1).TrimStart();
        if (rest.Equals("nothing queued", StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }
        var space = rest.IndexOf(' ');
        if (space <= 0)
        {
            return false;
        }
        var task = rest.Substring(0, space);
        if (!task.Equals("FR", StringComparison.OrdinalIgnoreCase)
            && !task.Equals("MRB", StringComparison.OrdinalIgnoreCase)
            && !task.Equals("FIX", StringComparison.OrdinalIgnoreCase)
            && !task.Equals("UAT", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        var job = rest.Substring(space + 1).TrimStart();
        var hash = job.IndexOf('#');
        return hash > 0 && hash < job.Length - 1 && char.IsDigit(job[hash + 1]);
    }

    private bool IsControlTarget(string target, string consoleNick)
    {
        if (string.Equals(target, consoleNick, StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }

        return SameChannel(target, _channel);
    }

    private async Task ReplyToNickAsync(string nick, string text)
    {
        foreach (var chunk in text.Replace("\r\n", "\n").Split('\n'))
        {
            if (string.IsNullOrEmpty(chunk))
            {
                continue;
            }

            await _transport.WriteLineAsync($"PRIVMSG {nick} :{chunk}", _ct).ConfigureAwait(false);
        }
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
