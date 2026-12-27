using System.Diagnostics;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace BobEar.Host;

public sealed class SeatSession : IDisposable
{
    readonly CancellationTokenSource _stop;
    readonly object _gate = new();
    Process? _agent;
    bool _agentOwned = true;
    WeightsRow _weights;
    SeatJob? _job;
    Task? _task;
    string _screen = "";
    int _running = 1;
    int _busy;
    int _retire;
    long _logBytes = -1;
    DateTime _logMovedUtc = DateTime.MinValue;
    int _transientAbortTries;
    const int TransientAbortMax = 3;
    static readonly TimeSpan StdoutQuiet = TimeSpan.FromMinutes(3);
    static readonly HttpClient IntakeHttp = new() { Timeout = TimeSpan.FromSeconds(8) };

    public bool Busy => Volatile.Read(ref _busy) == 1;

    public void Retire() => Volatile.Write(ref _retire, 1);

    bool StoppingSeat => Volatile.Read(ref _retire) == 1;

    SeatSession(CancellationTokenSource stop) => _stop = stop;

    public bool Running => Volatile.Read(ref _running) == 1;

    public static SeatSession Start(string installRoot, string machine, string nick, Action<string> log, CancellationToken stopping)
    {
        var session = new SeatSession(CancellationTokenSource.CreateLinkedTokenSource(stopping));
        session._task = Task.Run(() => session.Loop(installRoot, machine, nick, log, null, session._stop.Token));
        return session;
    }

    public static Task Exercise(IEarSocket socket, string installRoot, string machine, string nick, Action<string> log, CancellationToken cancellationToken)
    {
        var session = new SeatSession(new CancellationTokenSource());
        return session.Loop(installRoot, machine, nick, log, socket, cancellationToken);
    }

    public static SeatSession Begin(IEarSocket socket, string installRoot, string machine, string nick, Action<string> log, CancellationToken cancellationToken)
    {
        var session = new SeatSession(CancellationTokenSource.CreateLinkedTokenSource(cancellationToken));
        session._task = Task.Run(() => session.Loop(installRoot, machine, nick, log, socket, session._stop.Token));
        return session;
    }

    public void Dispose()
    {
        Volatile.Write(ref _running, 0);
        try
        {
            _stop.Cancel();
        }
        catch (ObjectDisposedException)
        {
        }
        lock (_gate)
        {
            try
            {
                if (_agent is { HasExited: false })
                {
                    _agent.Kill(entireProcessTree: true);
                }
            }
            catch (Exception)
            {
            }
        }
        try
        {
            _task?.Wait(TimeSpan.FromSeconds(2));
        }
        catch (Exception)
        {
        }
        _stop.Dispose();
    }

    async Task Loop(string installRoot, string machine, string nick, Action<string> log, IEarSocket? injected, CancellationToken cancellationToken)
    {
        var shop = "#" + machine.Trim().TrimStart('#').ToLowerInvariant();
        var url = Environment.GetEnvironmentVariable("BOB_EAR_WSS");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = "wss://wsirc.ntsa.uk/";
        }
        SeatJob? pendingHandback = null;
        var pendingHandbackReason = "";
        while (!cancellationToken.IsCancellationRequested)
        {
        var owned = injected == null;
        IEarSocket socket = injected ?? new ClientEarSocket();
        using var attempt = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        var attemptToken = attempt.Token;
        try
        {
            var keep = 0;
            lock (_gate)
            {
                keep = _agent?.Id ?? 0;
            }
            var orphans = SeatOrphans.Terminate(nick, keep);
            if (orphans > 0)
            {
                Say(installRoot, nick, log, "orphan-kill nick=" + nick + " count=" + orphans);
            }
            var why = TransportPolicy.Refuse(url);
            if (why is not null)
            {
                Say(installRoot, nick, log, "seat-fail nick=" + nick + " reason=" + why);
                return;
            }
            await socket.ConnectAsync(new Uri(url), attemptToken).ConfigureAwait(false);
            var lastRx = DateTime.UtcNow;
            var sendGate = new SemaphoreSlim(1, 1);
            async Task Send(string line)
            {
                await sendGate.WaitAsync(attemptToken).ConfigureAwait(false);
                try
                {
                    var sent = socket.SendTextAsync(EarWire.Frame(line), attemptToken);
                    var done = await Task.WhenAny(sent, Task.Delay(TimeSpan.FromSeconds(2), attemptToken)).ConfigureAwait(false);
                    if (done != sent)
                    {
                        throw new InvalidOperationException("irc send stalled");
                    }
                    await sent.ConfigureAwait(false);
                }
                finally
                {
                    sendGate.Release();
                }
            }
            var password = EarSecret.Read(Path.Combine(installRoot, "config", "ergo.password"));
            if (!string.IsNullOrEmpty(password))
            {
                await Send("PASS " + password).ConfigureAwait(false);
                Say(installRoot, nick, log, "PASS <redacted>");
            }
            await Send("NICK " + nick).ConfigureAwait(false);
            await Send("USER " + nick + " 0 * :bob-ear").ConfigureAwait(false);
            Say(installRoot, nick, log, "seat-runtime=net8 nick=" + nick);
            var weights = SeatModels.For(nick);
            if (weights.Error.Length > 0)
            {
                throw new InvalidOperationException(weights.Error);
            }
            _weights = weights;
            Say(installRoot, nick, log, "models agent=" + weights.Agent + " cli=" + weights.Cli + " model=" + weights.Model);
            var copilotSeat = weights.Agent.Equals("Copilot", StringComparison.OrdinalIgnoreCase);
            if (!copilotSeat)
            {
                if (!SeatWire.IsGrokBuildCli(weights.Cli))
                {
                    var got = weights.Cli.Length > 0 ? weights.Cli : "empty";
                    throw new InvalidOperationException("Bob row cli must be Grok Build, not " + got);
                }
                var skipAgentProbe = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT") == "1"
                    || Environment.GetEnvironmentVariable("BOB_EAR_SEAT_HOLD") == "1"
                    || !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("BOB_EAR_SEAT_USER_ERROR"));
                if (!skipAgentProbe)
                {
                    var grokBuildExe = SeatWire.FindGrokBuildExe();
                    if (grokBuildExe.Length == 0)
                    {
                        throw new InvalidOperationException("Grok Build CLI is missing");
                    }
                    Say(installRoot, nick, log, "start agent=Bob cli=Grok Build exe=" + grokBuildExe);
                }
            }
            var model = weights.Model;
            var build = SeatWire.ReadBuild(installRoot);
            var registered = false;
            var joined = false;
            var working = false;
            SeatJob? closed = null;
            var closedWhy = "";
            var nackSent = false;
            var nextBored = DateTime.MaxValue;
            var deadline = DateTime.UtcNow.AddMinutes(1);
            Task<string?>? pending = null;
            Task<string?>? poll = null;
            async Task AskBored(string why)
            {
                if (StoppingSeat)
                {
                    return;
                }
                await Send("PRIVMSG " + shop + " :!bored").ConfigureAwait(false);
                Say(installRoot, nick, log, "!BORED nick=" + nick + " why=" + why);
                nextBored = DateTime.UtcNow + BoredGap();
            }
            async Task DropTransport(string why)
            {
                if (_job != null)
                {
                    var flushed = Relay(installRoot, shop, nick, _job, line => Send(line), log);
                    if (flushed.Length > 0 && flushed.Contains(_job.Repo + "#" + _job.Num, StringComparison.OrdinalIgnoreCase))
                    {
                        StopAgentOnTransport();
                        working = false;
                        closed = _job;
                        closedWhy = flushed;
                        nackSent = false;
                        _job = null;
                        Volatile.Write(ref _busy, 0);
                        poll = null;
                    }
                    else
                    {
                        var logPath = Path.Combine(installRoot, "home", "cloud-seats", nick, "agent.log");
                        var quietLog = SeatWire.TerminalWireInBlob(CurrentRun(logPath), _job);
                        if (quietLog != null
                            && quietLog.StartsWith("DONE ", StringComparison.OrdinalIgnoreCase))
                        {
                            await Send("PRIVMSG " + shop + " :" + quietLog).ConfigureAwait(false);
                            Say(installRoot, nick, log, "transport-log-done nick=" + nick + " text=" + (quietLog.Length > 120 ? quietLog[..120] : quietLog));
                            StopAgentOnTransport();
                            working = false;
                            closed = _job;
                            closedWhy = "";
                            nackSent = false;
                            _job = null;
                            Volatile.Write(ref _busy, 0);
                            poll = null;
                        }
                        else
                        {
                            pendingHandback = _job;
                            pendingHandbackReason = why;
                            StopAgentOnTransport();
                            working = false;
                            _job = null;
                            Volatile.Write(ref _busy, 0);
                            poll = null;
                        }
                    }
                }
                Say(installRoot, nick, log, "seat-fail nick=" + nick + " reason=" + why);
                attempt.Cancel();
            }

            void StopAgentOnTransport()
            {
                Process? agent;
                lock (_gate)
                {
                    agent = _agent;
                    _agent = null;
                }
                if (agent != null)
                {
                    StopAgent(agent);
                }
            }

            while (!attemptToken.IsCancellationRequested)
            {
                if (!registered && DateTime.UtcNow >= deadline)
                {
                    Say(installRoot, nick, log, "seat-fail nick=" + nick + " reason=registration-timeout");
                    return;
                }
                var transportWhy = TransportWhy(socket, lastRx);
                if (transportWhy != null)
                {
                    await DropTransport(transportWhy).ConfigureAwait(false);
                    throw new InvalidOperationException("irc transport lost");
                }
                pending ??= socket.ReceiveTextAsync(attemptToken);
                var tick = await Task.WhenAny(pending, Task.Delay(TimeSpan.FromSeconds(1), attemptToken)).ConfigureAwait(false);
                if (tick != pending)
                {
                    if (joined && !working && StoppingSeat)
                    {
                        Say(installRoot, nick, log, "drain nick=" + nick + " reason=idle");
                        Volatile.Write(ref _running, 0);
                        return;
                    }
                    if (joined && !working && DateTime.UtcNow >= nextBored)
                    {
                        await AskBored("idle").ConfigureAwait(false);
                    }
                }
                else
                {
                string? chunk;
                try
                {
                    chunk = await pending.ConfigureAwait(false);
                    pending = null;
                }
                catch (OperationCanceledException)
                {
                    return;
                }
                if (chunk is null)
                {
                    await DropTransport("The IRC WebSocket closed.").ConfigureAwait(false);
                    if (owned)
                    {
                        throw new InvalidOperationException("irc closed");
                    }
                    return;
                }
                lastRx = DateTime.UtcNow;
                foreach (var raw in chunk.Replace("\r", "").Split('\n'))
                {
                    if (raw.Length == 0)
                    {
                        continue;
                    }
                    lastRx = DateTime.UtcNow;
                    if (raw.StartsWith("PING", StringComparison.OrdinalIgnoreCase))
                    {
                        var token = raw.Length > 5 ? raw[5..] : "";
                        await Send("PONG " + token).ConfigureAwait(false);
                        continue;
                    }
                    if (raw.Contains(" 001 ", StringComparison.Ordinal) && !registered)
                    {
                        registered = true;
                        await Send("JOIN " + shop).ConfigureAwait(false);
                        await Send("PRIVMSG " + shop + " :" + SeatWire.Helo(model, nick, build)).ConfigureAwait(false);
                        Say(installRoot, nick, log, "HELO nick=" + nick + " model=" + model + " build=" + build);
                    }
                    if (registered && !joined && raw.Contains(" JOIN ", StringComparison.OrdinalIgnoreCase) && raw.Contains(nick, StringComparison.OrdinalIgnoreCase))
                    {
                        joined = true;
                        SeatDigest.Start(machine, nick, model, SeatDigest.Kind(nick), line => Say(installRoot, nick, log, line));
                        if (pendingHandback != null)
                        {
                            var handback = pendingHandback;
                            var handbackWhy = pendingHandbackReason;
                            pendingHandback = null;
                            pendingHandbackReason = "";
                            await Send("PRIVMSG " + shop + " :" + SeatWire.GiveUp(handback, handbackWhy)).ConfigureAwait(false);
                            Say(installRoot, nick, log, "GIVEUP nick=" + nick + " job=" + handback.Repo + "#" + handback.Num + " reason=" + handbackWhy);
                            ReportGiveUp(installRoot, nick, handback, handbackWhy, log);
                            closed = handback;
                            closedWhy = handbackWhy;
                            nackSent = false;
                            SeatDigest.Idle(machine, nick, model, SeatDigest.Kind(nick), line => Say(installRoot, nick, log, line));
                            if (StoppingSeat)
                            {
                                Say(installRoot, nick, log, "drain nick=" + nick + " reason=transport-handback");
                                Volatile.Write(ref _running, 0);
                                return;
                            }
                            await AskBored("after-transport-giveup").ConfigureAwait(false);
                        }
                        else if (AgentStillRunning())
                        {
                            working = true;
                            Say(installRoot, nick, log, "rejoin nick=" + nick + " job=still-running");
                        }
                        else
                        {
                            await AskBored("join").ConfigureAwait(false);
                        }
                    }
                    var body = SeatWire.PrivmsgBody(raw);
                    var job = body is null ? null : SeatWire.ParseAssign(body, nick);
                    if (job == null || !joined)
                    {
                        continue;
                    }
                    if (working)
                    {
                        continue;
                    }
                    if (closed != null && closed.Task == job.Task && closed.Repo.Equals(job.Repo, StringComparison.OrdinalIgnoreCase) && closed.Num == job.Num)
                    {
                        nackSent = true;
                        var again = closedWhy.Length > 0 ? closedWhy : "already finished " + job.Repo + "#" + job.Num;
                        await Send("PRIVMSG " + shop + " :NACK " + job.Task + " " + job.Repo + "#" + job.Num + " reason=" + again).ConfigureAwait(false);
                        Say(installRoot, nick, log, "NACK nick=" + nick + " job=" + job.Repo + "#" + job.Num + " reason=" + again);
                        await AskBored("after-nack").ConfigureAwait(false);
                        continue;
                    }
                    if (StoppingSeat)
                    {
                        await Send("PRIVMSG " + shop + " :NACK " + job.Task + " " + job.Repo + "#" + job.Num + " reason=seat is stopping").ConfigureAwait(false);
                        Say(installRoot, nick, log, "NACK nick=" + nick + " job=" + job.Repo + "#" + job.Num + " reason=seat is stopping");
                        Volatile.Write(ref _running, 0);
                        return;
                    }
                    nextBored = DateTime.MaxValue;
                    var seatKind = SeatDigest.Kind(nick);
                    SeatDigest.Idle(machine, nick, model, seatKind, line => Say(installRoot, nick, log, line));
                    await Send("PRIVMSG " + shop + " :" + SeatWire.Ack(job)).ConfigureAwait(false);
                    Say(installRoot, nick, log, "ACK nick=" + nick + " job=" + job.Repo + "#" + job.Num);
                    SeatDigest.Doing(machine, nick, model, seatKind, job.Repo + "#" + job.Num, job.Task, line => Say(installRoot, nick, log, line));
                    Volatile.Write(ref _busy, 1);
                    _transientAbortTries = 0;
                    string reason;
                    try
                    {
                        reason = Launch(installRoot, shop, nick, model, job, log);
                    }
                    catch (Exception ex)
                    {
                        reason = ex.Message;
                    }
                    if (reason.Length > 0)
                    {
                        Volatile.Write(ref _busy, 0);
                        await Send("PRIVMSG " + shop + " :" + SeatWire.GiveUp(job, reason)).ConfigureAwait(false);
                        Say(installRoot, nick, log, "GIVEUP nick=" + nick + " job=" + job.Repo + "#" + job.Num + " reason=" + reason);
                        ReportGiveUp(installRoot, nick, job, reason, log);
                        closed = job;
                        closedWhy = reason;
                        nackSent = false;
                        SeatDigest.Idle(machine, nick, model, SeatDigest.Kind(nick), line => Say(installRoot, nick, log, line));
                        if (StoppingSeat)
                        {
                            Say(installRoot, nick, log, "drain nick=" + nick + " reason=task finished");
                            Volatile.Write(ref _running, 0);
                            return;
                        }
                        await AskBored("after-giveup").ConfigureAwait(false);
                    }
                    else
                    {
                        working = true;
                    }
                }
                }
                if (working && poll == null)
                {
                    poll = Task.Run(() => PollAgent(installRoot, shop, nick, log, Send).GetAwaiter().GetResult());
                }
                if (poll != null && poll.IsCompleted)
                {
                    string? finish;
                    try
                    {
                        finish = poll.GetAwaiter().GetResult();
                    }
                    catch (Exception ex)
                    {
                        poll = null;
                        Say(installRoot, nick, log, "seat-fail nick=" + nick + " reason=" + Safe(ex));
                        if (owned)
                        {
                            throw;
                        }
                        return;
                    }
                    poll = null;
                    if (finish != null && _job != null)
                    {
                        working = false;
                        Volatile.Write(ref _busy, 0);
                        if (finish.Length > 0)
                        {
                            await Send("PRIVMSG " + shop + " :" + SeatWire.GiveUp(_job, finish)).ConfigureAwait(false);
                            Say(installRoot, nick, log, "GIVEUP nick=" + nick + " job=" + _job.Repo + "#" + _job.Num + " reason=" + finish);
                            ReportGiveUp(installRoot, nick, _job, finish, log);
                        }
                        closed = _job;
                        closedWhy = finish.Length > 0 ? finish : "already finished " + _job.Repo + "#" + _job.Num;
                        nackSent = false;
                        _job = null;
                        SeatDigest.Idle(machine, nick, model, SeatDigest.Kind(nick), line => Say(installRoot, nick, log, line));
                        if (StoppingSeat)
                        {
                            Say(installRoot, nick, log, "drain nick=" + nick + " reason=task finished");
                            Volatile.Write(ref _running, 0);
                            return;
                        }
                        await AskBored("after-finish").ConfigureAwait(false);
                    }
                }
            }
        }
        catch (OperationCanceledException)
        {
            return;
        }
        catch (Exception ex)
        {
            Say(installRoot, nick, log, "seat-fail nick=" + nick + " reason=" + Safe(ex));
            if (!owned)
            {
                return;
            }
        }
        finally
        {
            try
            {
                if (!owned || Volatile.Read(ref _running) == 0)
                {
                    SeatDigest.Remove(machine, nick, line => Say(installRoot, nick, log, line));
                }
            }
            catch (Exception)
            {
            }
            try
            {
                await socket.DisposeAsync().ConfigureAwait(false);
            }
            catch (Exception)
            {
            }
        }
        if (!owned)
        {
            break;
        }
        try
        {
            await Task.Delay(TimeSpan.FromSeconds(20), cancellationToken).ConfigureAwait(false);
        }
        catch (OperationCanceledException)
        {
            return;
        }
        }
        Volatile.Write(ref _running, 0);
    }

    static TimeSpan BoredGap()
    {
        var raw = Environment.GetEnvironmentVariable("BOB_EAR_BORED_EVERY_S");
        if (int.TryParse(raw, out var seconds) && seconds >= 1 && seconds <= 3600)
        {
            return TimeSpan.FromSeconds(seconds);
        }
        return TimeSpan.FromMinutes(1);
    }

    static TimeSpan RecvIdleSpan()
    {
        var raw = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_RECV_IDLE_S");
        if (int.TryParse(raw, out var seconds) && seconds >= 30 && seconds <= 600)
        {
            return TimeSpan.FromSeconds(seconds);
        }
        return TimeSpan.FromSeconds(150);
    }

    static string? TransportWhy(IEarSocket socket, DateTime lastRx)
    {
        if (!socket.IsOpen)
        {
            return "The IRC WebSocket closed.";
        }
        var idle = DateTime.UtcNow - lastRx;
        var limit = RecvIdleSpan();
        if (idle >= limit)
        {
            return "No inbound IRC messages arrived for " + ((int)limit.TotalSeconds).ToString() + " seconds.";
        }
        return null;
    }

    static string Safe(Exception ex)
    {
        var text = (ex.Message ?? "").Replace('\r', ' ').Replace('\n', ' ').Trim();
        if (text.Length == 0 || text.Contains("PASS ", StringComparison.Ordinal) || text.Contains("AUTHENTICATE", StringComparison.Ordinal))
        {
            return ex.GetType().Name;
        }
        return text.Length > 160 ? text[..157] + "..." : text;
    }


    string StartCloudHost(string installRoot, string shop, string nick, SeatJob job, string seatDir, string outbox, string logPath, Action<string> log)
    {
        var hostExe = CloudHostExe(installRoot);
        if (hostExe.Length == 0)
        {
            return "seat-worker-host.exe missing";
        }
        var promptPath = Path.Combine(seatDir, "run", "cloud-prompt.txt");
        File.WriteAllText(promptPath, job.Raw + "\nThis job is " + job.Task + " " + job.Repo + "#" + job.Num + ". Open a pull request against main. Do not merge. Use the MCP servers attached to this agent. Do not write IRC, DONE, NACK, or an outbox file. The seat program posts the result.");
        var start = new ProcessStartInfo
        {
            FileName = hostExe,
            WorkingDirectory = seatDir,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        foreach (var arg in new[] { "--task", job.Task, "--repo", job.Repo, "--num", job.Num, "--prompt", promptPath, "--shop", shop, "--outbox", outbox, "--key", CloudKeyFile(installRoot) })
        {
            start.ArgumentList.Add(arg);
        }
        var process = Process.Start(start);
        if (process == null)
        {
            return "seat-worker-host.exe did not start";
        }
        lock (_gate)
        {
            _agent = process;
            _agentOwned = true;
            _logBytes = -1;
            _logMovedUtc = DateTime.UtcNow;
        }
        void OnLine(string line) => Say(installRoot, nick, log, "agent-out nick=" + nick + " text=" + line);
        Append(logPath, "--- " + DateTime.Now.ToString("HH:mm:ss") + " pid=" + process.Id + " job=" + job.Repo + "#" + job.Num + " cloud-host ---");
        new Thread(() => CopyAgent(process.StandardOutput.BaseStream, logPath, OnLine)) { IsBackground = true }.Start();
        new Thread(() => CopyAgent(process.StandardError.BaseStream, logPath, OnLine)) { IsBackground = true }.Start();
        Say(installRoot, nick, log, "route nick=" + nick + " launcher=seat-worker-host job=" + job.Repo + "#" + job.Num + " agent-log=" + logPath);
        return "";
    }

    static string CloudHostExe(string installRoot)
    {
        foreach (var rel in new[]
        {
            Path.Combine("bob", "dotnet", "SeatWorker.Host", "bin", "Release", "net8.0", "seat-worker-host.exe"),
            Path.Combine("bob", "dotnet", "SeatWorker.Host", "bin", "Debug", "net8.0", "seat-worker-host.exe"),
        })
        {
            var path = Path.Combine(installRoot, rel);
            if (File.Exists(path))
            {
                return path;
            }
        }
        return "";
    }

    static string CloudKeyFile(string installRoot)
    {
        foreach (var rel in new[] { Path.Combine("config", "cursor.api.key"), Path.Combine("bob", "config", "cursor.api.key") })
        {
            var path = Path.Combine(installRoot, rel);
            if (File.Exists(path))
            {
                return path;
            }
        }
        return Path.Combine(installRoot, "config", "cursor.api.key");
    }

    string Launch(string installRoot, string shop, string nick, string model, SeatJob job, Action<string> log)
    {
        _job = job;
        if (Environment.GetEnvironmentVariable("BOB_EAR_SEAT_HOLD") == "1")
        {
            return "";
        }
        if (Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT") == "1")
        {
            return "agent launch is held";
        }
        var forcedUser = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_USER_ERROR");
        if (!string.IsNullOrEmpty(forcedUser))
        {
            return forcedUser;
        }
        var copilot = _weights.Agent.Equals("Copilot", StringComparison.OrdinalIgnoreCase);
        var seatDirEarly = Path.Combine(installRoot, "home", "cloud-seats", nick);
        Directory.CreateDirectory(Path.Combine(seatDirEarly, "run"));
        var outboxEarly = Path.Combine(seatDirEarly, "outbox.txt");
        var existingEarly = File.Exists(outboxEarly) ? new FileInfo(outboxEarly).Length : 0;
        File.WriteAllText(outboxEarly + ".seatpos", existingEarly.ToString());
        var runOutboxEarly = Path.Combine(seatDirEarly, "run", "outbox.txt");
        var runExistingEarly = File.Exists(runOutboxEarly) ? new FileInfo(runOutboxEarly).Length : 0;
        File.WriteAllText(runOutboxEarly + ".seatpos", runExistingEarly.ToString());
        var workspace = SeatWire.Workspace(job.Repo, installRoot);
        if (workspace.Length == 0)
        {
            return "no local git checkout for " + job.Repo;
        }
        if (!copilot && !SeatWire.IsGrokBuildCli(_weights.Cli))
        {
            var got = _weights.Cli.Length > 0 ? _weights.Cli : "empty";
            return "Bob row cli must be Grok Build, not " + got;
        }
        var agent = copilot ? SeatWire.FindCopilot() : SeatWire.FindGrokBuildExe();
        if (agent.Length == 0)
        {
            return copilot ? "copilot.exe is not on PATH" : "Grok Build CLI is missing";
        }
        var seatDir = Path.Combine(installRoot, "home", "cloud-seats", nick);
        Directory.CreateDirectory(Path.Combine(seatDir, "run"));
        var outbox = Path.Combine(seatDir, "outbox.txt");
        var existing = File.Exists(outbox) ? new FileInfo(outbox).Length : 0;
        File.WriteAllText(outbox + ".seatpos", existing.ToString());
        var runOutbox = Path.Combine(seatDir, "run", "outbox.txt");
        var runExisting = File.Exists(runOutbox) ? new FileInfo(runOutbox).Length : 0;
        File.WriteAllText(runOutbox + ".seatpos", runExisting.ToString());
        var outboxHelper = Path.Combine(installRoot, "scripts", "Add-BobiverseOutboxLine.ps1");
        var prompt = job.Raw + "\nYou are " + nick + ". The program already sent ACK " + job.Task + " " + job.Repo + "#" + job.Num + ". Do not send ACK. Never append thinking, assistant prose, or chat summaries to the outbox. Append exactly one shop-wire line via " + outboxHelper + " -Path " + outbox + " -Line \"PRIVMSG " + shop + " :DONE " + job.Task + " " + job.Repo + "#" + job.Num + " <pr-url>\" (or GIVEUP with reason=). Use the skill-dag MCP at https://bob-mcp.ntsa.uk/mcp.";
        File.WriteAllText(Path.Combine(seatDir, "run", "prompt.txt"), prompt);
        var auth = SeatAuth.Provision(seatDir);
        if (auth.Error.Length > 0)
        {
            return auth.Error;
        }
        var startRow = SeatModels.AgentRow(_weights.Agent);
        if (startRow.Ok)
        {
            AgentMcpSeed.WriteGrokHomeMcps(auth.Home, startRow.McpsOn);
        }
        var logPath = Path.Combine(seatDir, "agent.log");
        RunTool("schtasks", "/Delete", "/TN", "bob-seat-" + nick, "/F");
        var ask = "Read and carry out the job in " + Path.Combine(seatDir, "run", "prompt.txt") + ". Do not send ACK.";
        var replaced = SeatOrphans.Terminate(nick, 0);
        if (replaced > 0)
        {
            Say(installRoot, nick, log, "orphan-kill nick=" + nick + " count=" + replaced + " where=launch");
        }
        var launched = SeatUser.Start(agent, workspace, model, _weights.Effort, copilot, ask, auth.Home, auth.AuthPath);
        if (launched.ErrorText.Length > 0 || launched.Process == null)
        {
            return launched.ErrorText.Length > 0 ? launched.ErrorText : "agent.exe did not start";
        }
        lock (_gate)
        {
            _agent = launched.Process;
            _agentOwned = false;
            _logBytes = -1;
            _logMovedUtc = DateTime.UtcNow;
        }
        void OnLine(string line) => Say(installRoot, nick, log, "agent-out nick=" + nick + " text=" + line);
        Append(logPath, "--- " + DateTime.Now.ToString("HH:mm:ss") + " pid=" + launched.Process.Id + " job=" + job.Repo + "#" + job.Num + " ---");
        if (launched.Output != null)
        {
            var output = launched.Output;
            new Thread(() => CopyAgent(output, logPath, OnLine)) { IsBackground = true }.Start();
        }
        if (launched.Error != null)
        {
            var error = launched.Error;
            new Thread(() => CopyAgent(error, logPath, OnLine)) { IsBackground = true }.Start();
        }
        Say(installRoot, nick, log, "route nick=" + nick + " launcher=" + Path.GetFileName(agent) + " model=" + model + " job=" + job.Repo + "#" + job.Num + " grok-auth=seat agent-log=" + logPath);
        return "";
    }

    readonly record struct Launched(Process? Process, string User, string Error);

    Launched LaunchAsUser(string seatDir, string agent, string workspace, string model, SeatAuthResult auth, string logPath, string installRoot, string nick, Action<string> log)
    {
        var user = Environment.GetEnvironmentVariable("BOB_CLOUD_USER");
        if (string.IsNullOrWhiteSpace(user))
        {
            user = "Administrator";
        }
        user = user.Trim();
        var profile = Path.Combine(@"C:\Users", user.Contains('\\') ? user.Split('\\')[^1] : user);
        if (!Directory.Exists(profile))
        {
            profile = @"C:\Users\Administrator";
        }
        var run = Path.Combine(seatDir, "run");
        var script = Path.Combine(run, "agent-launch.ps1");
        var pidFile = Path.Combine(run, "agent.pid");
        var exitFile = Path.Combine(run, "agent.exit");
        var promptFile = Path.Combine(run, "prompt.txt");
        try
        {
            if (File.Exists(pidFile) && int.TryParse(File.ReadAllText(pidFile).Trim(), out var old) && old > 0)
            {
                try
                {
                    Process.GetProcessById(old).Kill(entireProcessTree: true);
                }
                catch (Exception)
                {
                }
            }
        }
        catch (Exception)
        {
        }
        try
        {
            File.Delete(pidFile);
            File.Delete(exitFile);
        }
        catch (Exception)
        {
        }
        var ask = "Read and carry out the job in " + promptFile + ". Do not send ACK.";
        File.WriteAllText(script, AgentScript(agent, workspace, model, ask, profile, auth, logPath, pidFile, exitFile));
        var task = "bob-seat-" + Path.GetFileName(seatDir);
        var tr = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"" + script + "\"";
        var created = RunTool("schtasks", "/Create", "/F", "/TN", task, "/TR", tr, "/SC", "ONCE", "/ST", "23:59", "/RU", user, "/IT");
        Say(installRoot, nick, log, "task-create nick=" + nick + " " + OneLine(created.Text));
        if (created.Code != 0)
        {
            var why = OneLine(created.Text);
            return new Launched(null, user, why.Length > 0 ? why : "agent.exe did not start");
        }
        RunTool(
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            "$t = Get-ScheduledTask -TaskName '" + task + "'; $t.Settings.DisallowStartIfOnBatteries = $false; $t.Settings.StopIfGoingOnBatteries = $false; Set-ScheduledTask -InputObject $t | Out-Null");
        var ran = RunTool("schtasks", "/Run", "/TN", task);
        Say(installRoot, nick, log, "task-run nick=" + nick + " " + OneLine(ran.Text));
        if (ran.Code != 0)
        {
            var why = OneLine(ran.Text);
            return new Launched(null, user, why.Length > 0 ? why : "agent.exe did not start");
        }
        for (var i = 0; i < 80; i++)
        {
            if (File.Exists(pidFile) && int.TryParse(File.ReadAllText(pidFile).Trim(), out var pid) && pid > 0)
            {
                try
                {
                    return new Launched(Process.GetProcessById(pid), user, "");
                }
                catch (Exception ex)
                {
                    return new Launched(null, user, ex.Message);
                }
            }
            if (File.Exists(exitFile))
            {
                var why = SeatWire.FailureSentence(CurrentRun(logPath));
                return new Launched(null, user, why.Length > 0 ? why : "agent.exe did not start");
            }
            Thread.Sleep(250);
        }
        var detail = RunTool("schtasks", "/Query", "/TN", task, "/V", "/FO", "LIST");
        var whyNot = OneLine(detail.Text);
        var result = "";
        foreach (var raw in detail.Text.Split('\n'))
        {
            var line = raw.Trim();
            if (line.StartsWith("Last Result:", StringComparison.OrdinalIgnoreCase))
            {
                result = line;
            }
        }
        return new Launched(null, user, result.Length > 0 ? "agent.exe did not start " + result : (whyNot.Length > 0 ? whyNot : "agent.exe did not start"));
    }

    static string AgentScript(string agent, string workspace, string model, string ask, string profile, SeatAuthResult auth, string logPath, string pidFile, string exitFile)
    {
        string Q(string value) => value.Replace("'", "''");
        return "$ErrorActionPreference = 'Stop'\n"
            + "$env:USERPROFILE = '" + Q(profile) + "'\n"
            + "$env:HOME = '" + Q(profile) + "'\n"
            + "$env:LOCALAPPDATA = '" + Q(Path.Combine(profile, "AppData", "Local")) + "'\n"
            + "$env:APPDATA = '" + Q(Path.Combine(profile, "AppData", "Roaming")) + "'\n"
            + "$env:GROK_HOME = '" + Q(auth.Home) + "'\n"
            + "$env:GROK_AUTH_PATH = '" + Q(auth.AuthPath) + "'\n"
            + "$env:GIT_TERMINAL_PROMPT = '0'\n"
            + "$env:GCM_INTERACTIVE = 'Never'\n"
            + "$p = New-Object System.Diagnostics.Process\n"
            + "$p.StartInfo.FileName = '" + Q(agent) + "'\n"
            + "$p.StartInfo.WorkingDirectory = '" + Q(workspace) + "'\n"
            + "$p.StartInfo.UseShellExecute = $false\n"
            + "$p.StartInfo.CreateNoWindow = $true\n"
            + "$p.StartInfo.RedirectStandardOutput = $true\n"
            + "$p.StartInfo.RedirectStandardError = $true\n"
            + "$p.StartInfo.Arguments = '--cwd \"" + workspace.Replace("\"", "") + "\" --trust --model \"" + model.Replace("\"", "") + "\" -- \"" + ask.Replace("\"", "") + "\"'\n"
            + "try {\n"
            + "$p.Start() | Out-Null\n"
            + "[IO.File]::WriteAllText('" + Q(pidFile) + "', [string]$p.Id)\n"
            + "$log = '" + Q(logPath) + "'\n"
            + "$err = $p.StandardError.BaseStream\n"
            + "$out = $p.StandardOutput.BaseStream\n"
            + "$rs = [runspacefactory]::CreateRunspace(); $rs.Open(); $ps = [powershell]::Create(); $ps.Runspace = $rs\n"
            + "$null = $ps.AddScript({ param($stream, $path) $b = New-Object byte[] 4096; while (($n = $stream.Read($b, 0, $b.Length)) -gt 0) { [IO.File]::AppendAllText($path, [Text.Encoding]::UTF8.GetString($b, 0, $n)) } }).AddArgument($out).AddArgument($log)\n"
            + "$handle = $ps.BeginInvoke()\n"
            + "$b = New-Object byte[] 4096\n"
            + "while (($n = $err.Read($b, 0, $b.Length)) -gt 0) { [IO.File]::AppendAllText($log, [Text.Encoding]::UTF8.GetString($b, 0, $n)) }\n"
            + "$p.WaitForExit()\n"
            + "$ps.EndInvoke($handle) | Out-Null\n"
            + "[IO.File]::WriteAllText('" + Q(exitFile) + "', [string]$p.ExitCode)\n"
            + "} catch {\n"
            + "[IO.File]::AppendAllText('" + Q(logPath) + "', $_.Exception.Message)\n"
            + "exit 1\n"
            + "}\n";
    }

    readonly record struct ToolResult(int Code, string Text);

    static string OneLine(string? text)
    {
        var line = string.Join(" ", (text ?? "").Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        return line.Length > 160 ? line[..157] + "..." : line;
    }

    static ToolResult RunTool(string file, params string[] args)
    {
        var start = new ProcessStartInfo
        {
            FileName = file,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        foreach (var arg in args)
        {
            start.ArgumentList.Add(arg);
        }
        var process = Process.Start(start);
        if (process == null)
        {
            return new ToolResult(1, file + " did not start");
        }
        var text = process.StandardOutput.ReadToEnd() + "\n" + process.StandardError.ReadToEnd();
        process.WaitForExit(20000);
        return new ToolResult(process.ExitCode, text);
    }

    bool AgentStillRunning()
    {
        Process? agent;
        lock (_gate)
        {
            agent = _agent;
        }
        if (agent == null)
        {
            return false;
        }
        try
        {
            Process.GetProcessById(agent.Id);
            return true;
        }
        catch (Exception)
        {
            return false;
        }
    }

    Task<string?> PollAgent(string installRoot, string shop, string nick, Action<string> log, Func<string, Task> send)
    {
        Process? agent;
        lock (_gate)
        {
            agent = _agent;
        }
        if (agent == null)
        {
            if (Environment.GetEnvironmentVariable("BOB_EAR_SEAT_HOLD") == "1")
            {
                return Task.FromResult<string?>(Environment.GetEnvironmentVariable("BOB_EAR_SEAT_RELEASE") == "1" ? "" : null);
            }
            return Task.FromResult<string?>(null);
        }
        var terminal = Relay(installRoot, shop, nick, _job, send, log);
        if (terminal.Length > 0)
        {
            Say(installRoot, nick, log, "outbox nick=" + nick + " text=" + (terminal.Length > 120 ? terminal[..120] : terminal));
            lock (_gate)
            {
                _agent = null;
            }
            try
            {
                if (!agent.HasExited)
                {
                    agent.Kill(entireProcessTree: true);
                }
            }
            catch (Exception)
            {
            }
            return Task.FromResult<string?>("");
        }
        var logPath = Path.Combine(installRoot, "home", "cloud-seats", nick, "agent.log");
        var running = CurrentRun(logPath);
        var stuck = SeatWire.NotStarted(running);
        if (stuck.Length > 0)
        {
            StopAgent(agent);
            lock (_gate)
            {
                _agent = null;
            }
            return Task.FromResult<string?>(stuck);
        }
        if (!agent.HasExited)
        {
            if (StdoutStopped(logPath))
            {
                var quietOutbox = Relay(installRoot, shop, nick, _job, send, log);
                if (quietOutbox.Length > 0)
                {
                    Say(installRoot, nick, log, "stdout-stopped-outbox nick=" + nick + " text=" + (quietOutbox.Length > 120 ? quietOutbox[..120] : quietOutbox));
                    StopAgent(agent);
                    lock (_gate)
                    {
                        _agent = null;
                    }
                    return Task.FromResult<string?>("");
                }
                var quietLog = SeatWire.TerminalWireInBlob(CurrentRun(logPath), _job);
                if (quietLog != null)
                {
                    send("PRIVMSG " + shop + " :" + quietLog).GetAwaiter().GetResult();
                    Say(installRoot, nick, log, "stdout-stopped-log nick=" + nick + " text=" + (quietLog.Length > 120 ? quietLog[..120] : quietLog));
                    StopAgent(agent);
                    lock (_gate)
                    {
                        _agent = null;
                    }
                    return Task.FromResult<string?>("");
                }
                StopAgent(agent);
                lock (_gate)
                {
                    _agent = null;
                }
                Append(logPath, "agent-stop reason=stdout_stopped");
                return Task.FromResult<string?>("stdout_stopped");
            }
            return Task.FromResult<string?>(null);
        }
        var code = ExitCode(agent, installRoot, nick);
        Append(logPath, "agent-exit code=" + code);
        var blob = CurrentRun(logPath);
        var sentence = SeatWire.ExitReason(blob, code);
        lock (_gate)
        {
            _agent = null;
        }
        if (SeatWire.IsTransientSessionAbort(sentence)
            && _job != null
            && !StoppingSeat
            && _transientAbortTries < TransientAbortMax)
        {
            _transientAbortTries++;
            Append(logPath, "agent-retry reason=" + sentence + " try=" + _transientAbortTries);
            Say(installRoot, nick, log, "agent-retry nick=" + nick + " reason=" + sentence + " try=" + _transientAbortTries);
            var relaunch = Launch(installRoot, shop, nick, _weights.Model, _job, log);
            if (relaunch.Length == 0)
            {
                return Task.FromResult<string?>(null);
            }
            return Task.FromResult<string?>(relaunch);
        }
        return Task.FromResult<string?>(sentence);
    }

    string ExitCode(Process agent, string installRoot, string nick)
    {
        if (_agentOwned)
        {
            try
            {
                return agent.ExitCode.ToString();
            }
            catch (Exception)
            {
            }
        }
        var path = Path.Combine(installRoot, "home", "cloud-seats", nick, "run", "agent.exit");
        if (File.Exists(path))
        {
            var text = File.ReadAllText(path).Trim();
            if (text.Length > 0)
            {
                return text;
            }
        }
        // FR #13881: interactive-task wrapper may omit agent.exit; Process still records exit.
        try
        {
            if (agent.HasExited)
            {
                return agent.ExitCode.ToString();
            }
        }
        catch (Exception)
        {
        }
        return "unknown";
    }

    static string ReadShared(string path)
    {
        using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
        using var reader = new StreamReader(stream, Encoding.UTF8);
        return reader.ReadToEnd();
    }

    static void WriteShared(string path, string text)
    {
        using var stream = new FileStream(path, FileMode.Append, FileAccess.Write, FileShare.ReadWrite);
        var bytes = Encoding.UTF8.GetBytes(text);
        stream.Write(bytes, 0, bytes.Length);
    }

    static string CurrentRun(string logPath)
    {
        if (!File.Exists(logPath))
        {
            return "";
        }
        using var stream = new FileStream(logPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
        var take = (int)Math.Min(stream.Length, 65536);
        if (take <= 0)
        {
            return "";
        }
        stream.Seek(-take, SeekOrigin.End);
        var buf = new byte[take];
        var read = stream.Read(buf, 0, take);
        var blob = Encoding.UTF8.GetString(buf, 0, read);
        var matches = Regex.Matches(blob, @"--- \d\d:\d\d:\d\d pid=");
        return matches.Count == 0 ? blob : blob[matches[matches.Count - 1].Index..];
    }

    static bool SkipGiveUpIntakeWhenDoneAlreadyWritten(
        string installRoot,
        string nick,
        SeatJob job,
        string stdout,
        Action<string> log)
    {
        foreach (var source in new[] { ("stdout", stdout), ("outbox", ReadSeatOutboxBlob(installRoot, nick)) })
        {
            if (string.IsNullOrEmpty(source.Item2))
            {
                continue;
            }
            if (SeatWire.TerminalWireInBlob(source.Item2, job) is not { } recovered
                || !recovered.StartsWith("DONE ", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            Say(
                installRoot,
                nick,
                log,
                "GIVEUP-intake-skipped nick=" + nick + " job=" + job.Repo + "#" + job.Num
                    + " reason=" + source.Item1 + "-had-done");
            return true;
        }
        return false;
    }

    static string ReadSeatOutboxBlob(string installRoot, string nick)
    {
        var parts = new List<string>();
        foreach (var path in SeatOutboxCandidates(installRoot, nick))
        {
            if (!File.Exists(path))
            {
                continue;
            }
            try
            {
                parts.Add(ReadShared(path));
            }
            catch (Exception)
            {
            }
        }
        return string.Join("\n", parts);
    }

    static void ReportGiveUp(string installRoot, string nick, SeatJob job, string reason, Action<string> log)
    {
        var agentLog = Path.Combine(installRoot, "home", "cloud-seats", nick, "agent.log");
        // FR #13751: match PollAgent CurrentRun window so TUI-glued DONE near run end is visible.
        var stdout = CurrentRun(agentLog);
        var note = "GIVEUP-intake nick=" + nick + " job=" + job.Repo + "#" + job.Num + " reason=" + reason + " stdout_bytes=" + stdout.Length;
        Say(installRoot, nick, log, note);
        try
        {
            var seatLog = Path.Combine(installRoot, "home", "cloud-seats", nick, "seat.log");
            Directory.CreateDirectory(Path.GetDirectoryName(seatLog)!);
            File.AppendAllText(seatLog, note + "\n" + stdout + "\n");
        }
        catch (Exception)
        {
        }
        if (Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT") == "1")
        {
            return;
        }
        // FR #14026: transport GIVEUP (e.g. IRC WebSocket closed) after agent.log already has DONE.
        if (SkipGiveUpIntakeWhenDoneAlreadyWritten(installRoot, nick, job, stdout, log))
        {
            return;
        }
        try
        {
            var payload = JsonSerializer.Serialize(new Dictionary<string, string>
            {
                ["kind"] = "issue",
                ["repo"] = "SimonBarnett/bobiverse",
                ["title"] = "GIVEUP " + job.Task + " " + job.Repo + "#" + job.Num + " " + reason + " nick=" + nick,
                ["body"] = "Seat " + nick + " gave up " + job.Task + " " + job.Repo + "#" + job.Num + " because " + reason + ".\n\nstdout:\n" + stdout,
                ["dedupe_key"] = "giveup|" + nick + "|" + job.Repo + "#" + job.Num + "|" + reason,
            });
            using var content = new StringContent(payload, Encoding.UTF8, "application/json");
            using var response = IntakeHttp.PostAsync("https://bob.ntsa.uk/bob/v1/intake", content).GetAwaiter().GetResult();
            Say(installRoot, nick, log, "GIVEUP-intake nick=" + nick + " http=" + ((int)response.StatusCode));
        }
        catch (Exception ex)
        {
            Say(installRoot, nick, log, "GIVEUP-intake nick=" + nick + " error=" + ex.GetType().Name);
        }
    }

    static string Tail(string path, int max)
    {
        if (!File.Exists(path))
        {
            return "";
        }
        string text;
        try
        {
            text = ReadShared(path);
        }
        catch (Exception)
        {
            return "";
        }
        return text.Length <= max ? text : text[^max..];
    }

    bool StdoutStopped(string logPath)
    {
        long length = 0;
        if (File.Exists(logPath))
        {
            length = new FileInfo(logPath).Length;
        }
        var now = DateTime.UtcNow;
        if (length != _logBytes)
        {
            _logBytes = length;
            _logMovedUtc = now;
            return false;
        }
        if (_logMovedUtc == DateTime.MinValue)
        {
            _logMovedUtc = now;
            return false;
        }
        return now - _logMovedUtc >= StdoutQuiet;
    }

    static void StopAgent(Process agent)
    {
        try
        {
            if (!agent.HasExited)
            {
                agent.Kill(entireProcessTree: true);
            }
        }
        catch (Exception)
        {
        }
    }

    static IEnumerable<string> SeatOutboxCandidates(string installRoot, string nick)
    {
        var seatDir = Path.Combine(installRoot, "home", "cloud-seats", nick);
        yield return Path.Combine(seatDir, "outbox.txt");
        yield return Path.Combine(seatDir, "run", "outbox.txt");
    }

    static string Relay(string installRoot, string shop, string nick, SeatJob? job, Func<string, Task> send, Action<string> log)
    {
        var terminal = "";
        foreach (var outboxPath in SeatOutboxCandidates(installRoot, nick))
        {
            var text = ReadNew(outboxPath);
            if (text.Length == 0)
            {
                continue;
            }
            terminal = RelayText(text, installRoot, shop, nick, job, send, log, terminal);
        }
        return terminal;
    }

    static string RelayText(string text, string installRoot, string shop, string nick, SeatJob? job, Func<string, Task> send, Action<string> log, string priorTerminal)
    {
        var terminal = priorTerminal;
        foreach (var line in text.Split('\n'))
        {
            var body = line.Trim();
            if (body.Length == 0)
            {
                continue;
            }
            var payload = body.StartsWith("PRIVMSG ", StringComparison.OrdinalIgnoreCase)
                ? SeatWire.PrivmsgBody(body) ?? body
                : body;
            payload = payload.Replace('\r', ' ');
            var refuse = SeatWire.OutboxSendRefuseReason(body);
            if (refuse is not null)
            {
                Say(installRoot, nick, log, "relay-skip outbox-refused nick=" + nick + " reason=" + refuse + " text=" + payload);
                continue;
            }
            if (SeatWire.IsBareHttpShopPayload(payload))
            {
                Say(installRoot, nick, log, "relay-skip bare-http nick=" + nick + " text=" + payload);
                continue;
            }
            var terminalLine = payload.StartsWith("DONE ", StringComparison.OrdinalIgnoreCase)
                || payload.StartsWith("GIVEUP ", StringComparison.OrdinalIgnoreCase)
                || payload.StartsWith("NACK ", StringComparison.OrdinalIgnoreCase);
            var finishes = job != null && terminalLine && SeatWire.MatchesJobTerminal(payload, job);
            if (terminalLine && !finishes)
            {
                continue;
            }
            send("PRIVMSG " + shop + " :" + payload).GetAwaiter().GetResult();
            if (finishes)
            {
                terminal = payload;
            }
        }
        return terminal;
    }

    static string ReadNew(string outboxPath)
    {
        var path = outboxPath;
        var posPath = path + ".seatpos";
        if (!File.Exists(path))
        {
            return "";
        }
        long pos = 0;
        if (File.Exists(posPath) && long.TryParse(File.ReadAllText(posPath).Trim(), out var parsed))
        {
            pos = parsed;
        }
        using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
        if (pos > stream.Length)
        {
            pos = 0;
        }
        stream.Position = pos;
        using var reader = new StreamReader(stream, Encoding.UTF8);
        var text = reader.ReadToEnd();
        File.WriteAllText(posPath, stream.Position.ToString());
        return text;
    }

    void NoteScreen(int pid, string installRoot, string nick, Action<string> log)
    {
        string text;
        try
        {
            text = SeatConsole.Read(pid);
        }
        catch (Exception)
        {
            return;
        }
        if (text.Length == 0 || text == _screen)
        {
            return;
        }
        _screen = text;
        var path = Path.Combine(installRoot, "home", "cloud-seats", nick, "agent.log");
        Append(path, "--- " + DateTime.Now.ToString("HH:mm:ss") + " ---");
        Append(path, text);
        var preview = "";
        foreach (var raw in text.Split('\n'))
        {
            var line = raw.Trim();
            if (line.Length == 0)
            {
                continue;
            }
            preview = line;
        }
        if (preview.Length > 160)
        {
            preview = preview[..157] + "...";
        }
        if (preview.Length > 0)
        {
            Say(installRoot, nick, log, "agent-out nick=" + nick + " text=" + preview);
        }
    }

    static readonly Regex AgentControl = new(@"\u001b\[[0-9;?]*[A-Za-z]|\u001b\][^\u0007]*\u0007|\u001b.", RegexOptions.Compiled);
    static readonly object LogGate = new();

    static void CopyAgent(Stream stream, string logPath, Action<string> onLine, Action<string>? each = null)
    {
        var buf = new byte[4096];
        var pending = new StringBuilder();
        var lastSaid = DateTime.MinValue;
        try
        {
            while (true)
            {
                var n = stream.Read(buf, 0, buf.Length);
                if (n <= 0)
                {
                    break;
                }
                var text = AgentControl.Replace(Encoding.UTF8.GetString(buf, 0, n), "").Replace('\r', '\n');
                if (text.Length == 0)
                {
                    continue;
                }
                lock (LogGate)
                {
                    WriteShared(logPath, text);
                }
                pending.Append(text);
                var rendered = pending.ToString();
                var cut = rendered.LastIndexOf('\n');
                if (cut < 0)
                {
                    continue;
                }
                var lines = rendered[..cut].Split('\n');
                pending.Clear();
                pending.Append(rendered[(cut + 1)..]);
                string? last = null;
                foreach (var line in lines)
                {
                    var trimmed = line.Trim();
                    if (trimmed.Length == 0)
                    {
                        continue;
                    }
                    last = trimmed;
                    each?.Invoke(trimmed);
                }
                if (last != null && DateTime.UtcNow - lastSaid > TimeSpan.FromSeconds(1))
                {
                    lastSaid = DateTime.UtcNow;
                    if (last.Length > 160)
                    {
                        last = last[..157] + "...";
                    }
                    onLine(last);
                }
            }
        }
        catch (Exception)
        {
        }
    }

    static void Append(string path, string? line)
    {
        if (string.IsNullOrWhiteSpace(line))
        {
            return;
        }
        try
        {
            lock (LogGate)
            {
            var dir = Path.GetDirectoryName(path);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }
            WriteShared(path, line + Environment.NewLine);
            }
        }
        catch (Exception)
        {
        }
    }

    static void Say(string installRoot, string nick, Action<string> log, string line)
    {
        log(line);
        try
        {
            var path = Path.Combine(installRoot, "home", "logs", "seat-" + nick + ".log");
            var dir = Path.GetDirectoryName(path);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }
            File.AppendAllText(path, line + Environment.NewLine);
        }
        catch (Exception)
        {
        }
    }
}
