namespace Bobiverse.AircServiceNet.Irc;

public sealed class IrcConnectionWorker
{
    private readonly AircServiceOptions _options;
    private readonly AircCredentials _creds;
    private readonly AircServiceLog _log;
    private readonly Func<IrcTransportKind, IIrcTransport> _transportFactory;
    private readonly CancellationToken _stopToken;
    private int _failuresBefore001;

    public IrcConnectionWorker(
        AircServiceOptions options,
        AircCredentials creds,
        AircServiceLog log,
        Func<IrcTransportKind, IIrcTransport> transportFactory,
        CancellationToken stopToken)
    {
        _options = options;
        _creds = creds;
        _log = log;
        _transportFactory = transportFactory;
        _stopToken = stopToken;
    }

    public async Task RunAsync()
    {
        while (!_stopToken.IsCancellationRequested)
        {
            try
            {
                var reached001 = await RunOneRoundAsync(_stopToken).ConfigureAwait(false);
                _failuresBefore001 = reached001 ? 0 : _failuresBefore001 + 1;
                var delay = reached001
                    ? TimeSpan.FromSeconds(3)
                    : BackoffBeforeRegistration(_failuresBefore001);
                if (delay > TimeSpan.Zero)
                {
                    await Task.Delay(delay, _stopToken).ConfigureAwait(false);
                }
            }
            catch (OperationCanceledException) when (_stopToken.IsCancellationRequested)
            {
                return;
            }
            catch (Exception ex)
            {
                _log.InfoException(ex);
                _failuresBefore001++;
                await Task.Delay(BackoffBeforeRegistration(_failuresBefore001), _stopToken).ConfigureAwait(false);
            }
        }
    }

    private async Task<bool> RunOneRoundAsync(CancellationToken ct)
    {
        foreach (var target in TransportPlan.Resolve(_options))
        {
            if (ct.IsCancellationRequested)
            {
                return false;
            }

            await using var transport = _transportFactory(target.Kind);
            try
            {
                await transport.ConnectAsync(
                    target,
                    _options.ConnectTimeout,
                    _options.TlsHandshakeTimeout,
                    _options.TlsInsecure,
                    ct).ConfigureAwait(false);

                var session = new IrcSession(_options, _creds, _log, transport, target, ct);
                await session.RunUntilEndAsync(ct).ConfigureAwait(false);
                await session.SendQuitBestEffortAsync(ct).ConfigureAwait(false);
                return session.IsRegistered;
            }
            catch (Exception ex)
            {
                if (transport is IrcWssTransport wss && !string.IsNullOrEmpty(wss.LastDiagnostic))
                {
                    _log.Info(wss.LastDiagnostic);
                }

                if (!IsBenignTransportCandidateFailure(ex))
                {
                    _log.InfoException(ex);
                }
            }
        }

        return false;
    }

    private static bool IsBenignTransportCandidateFailure(Exception ex) =>
        ex is InvalidOperationException ioe
        && string.Equals(ioe.Message, "not connected", StringComparison.Ordinal);

    internal static bool IsBenignTransportCandidateFailureForTests(Exception ex) =>
        IsBenignTransportCandidateFailure(ex);

    private static TimeSpan BackoffBeforeRegistration(int failures)
    {
        if (failures <= 0)
        {
            return TimeSpan.FromSeconds(3);
        }

        if (failures == 1)
        {
            return TimeSpan.FromSeconds(6);
        }

        if (failures == 2)
        {
            return TimeSpan.FromSeconds(12);
        }

        if (failures == 3)
        {
            return TimeSpan.FromSeconds(24);
        }

        var baseSec = Math.Min(1800, 600 * Math.Pow(2, Math.Min(failures - 4, 2)));
        var jitter = Random.Shared.NextDouble() * 0.1 * baseSec;
        return TimeSpan.FromSeconds(baseSec + jitter);
    }
}