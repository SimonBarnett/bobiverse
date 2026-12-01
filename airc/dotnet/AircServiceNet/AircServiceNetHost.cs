// FR #11049: empty OWN_PROCESS host; OnStart returns immediately so SCM reports RUNNING.
using System.ServiceProcess;

namespace Bobiverse.AircServiceNet;

public sealed class AircServiceNetHost : ServiceBase
{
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
    }

    protected override void OnStop()
    {
    }

    protected override void OnShutdown()
    {
    }
}