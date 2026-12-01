namespace Bobiverse.AircServiceNet;

/// <summary>FR #11053: background IRC worker (lives outside ServiceBase host file for CI pin).</summary>
public sealed class IrcServiceCoordinator : IDisposable
{
    private CancellationTokenSource? _cts;
    private Task? _workerTask;

    public void Start(string[]? serviceArgs)
    {
        var options = AircServiceOptions.Resolve(serviceArgs);
        var transportError = TransportPlan.ValidateConfiguration(options);
        if (transportError is not null)
        {
            var earlyLog = new AircServiceLog(
                options.LogFile,
                Array.Empty<string?>());
            earlyLog.Info($"ERROR invalid transport config: {transportError}");
            return;
        }

        var creds = AircCredentials.Load(options);
        var log = new AircServiceLog(
            options.LogFile,
            new[] { creds.ServerPassword, creds.NickServPassword });

        if (!string.IsNullOrEmpty(creds.ServerPassword))
        {
            log.InfoServerPass(creds.ServerPasswordSource);
        }

        _cts = new CancellationTokenSource();
        var worker = new Irc.IrcConnectionWorker(
            options,
            creds,
            log,
            kind => kind == Irc.IrcTransportKind.Wss
                ? new Irc.IrcWssTransport()
                : new Irc.IrcTlsTransport(),
            _cts.Token);

        _workerTask = Task.Run(() => worker.RunAsync(), _cts.Token);
    }

    public async Task StopAsync(TimeSpan wait)
    {
        if (_cts is null)
        {
            return;
        }

        try
        {
            _cts.Cancel();
        }
        catch (ObjectDisposedException)
        {
        }

        if (_workerTask is not null)
        {
            try
            {
                await _workerTask.WaitAsync(wait).ConfigureAwait(false);
            }
            catch (TimeoutException)
            {
            }
            catch (OperationCanceledException)
            {
            }
        }

        _cts.Dispose();
        _cts = null;
        _workerTask = null;
    }

    public void Dispose()
    {
        _ = StopAsync(TimeSpan.FromSeconds(10));
    }
}