// FR #11049 host + FR #11053 IRC connect path (background worker via IrcServiceCoordinator).
using System.ServiceProcess;

namespace Bobiverse.AircServiceNet;

public sealed class AircServiceNetHost : ServiceBase
{
    private IrcServiceCoordinator? _irc;

    public AircServiceNetHost(string serviceName)
    {
        ServiceName = serviceName;
        CanStop = true;
        CanShutdown = true;
        CanPauseAndContinue = false;
        AutoLog = false;
    }

    protected override void OnStart(string[]? args)
    {
        _irc = new IrcServiceCoordinator();
        _irc.Start(Environment.GetCommandLineArgs());
    }

    protected override void OnStop()
    {
        _irc?.Dispose();
        _irc = null;
    }

    protected override void OnShutdown()
    {
        OnStop();
    }
}