// FR #9977: bob-worker-net composes AgentIrc.dll (join callback, Send, stdin relay, argv passthrough).
using System.Diagnostics;
using Bobiverse.AgentIrc;
using Bobiverse.AgentIrc.Host;

namespace Bobiverse.WorkerNet;

internal sealed class WorkerAgentIrcComposition
{
    internal WorkerAgentIrcComposition(
        AgentIrcSession session,
        AgentIrcCliHost cliHost,
        string machineId)
    {
        Session = session ?? throw new ArgumentNullException(nameof(session));
        CliHost = cliHost ?? throw new ArgumentNullException(nameof(cliHost));
        MachineId = WorkerJoinChannels.NormalizeMachineId(machineId);
        ShopChannel = WorkerJoinChannels.ShopChannel(MachineId);
        CliHost.Session = Session;
    }

    internal AgentIrcSession Session { get; }
    internal AgentIrcCliHost CliHost { get; }
    internal string MachineId { get; }
    internal string ShopChannel { get; }

    internal static WorkerAgentIrcComposition Create(
        string machineId,
        string nick,
        AgentIrcSessionOptions? options = null,
        IIrcWebSocket? socket = null,
        bool ownsSocket = false)
    {
        var opt = options ?? new AgentIrcSessionOptions();
        if (string.IsNullOrWhiteSpace(opt.Nick))
        {
            opt = new AgentIrcSessionOptions
            {
                WssUri = opt.WssUri,
                Nick = nick,
                UserName = opt.UserName,
                RealName = opt.RealName,
                Password = opt.Password,
                MaxConnectAttempts = opt.MaxConnectAttempts,
                RetryDelay = opt.RetryDelay,
            };
        }

        var session = socket is null
            ? new AgentIrcSession(opt)
            : new AgentIrcSession(opt, socket, ownsSocket);
        session.JoinChannelProvider = () => WorkerJoinChannels.ChannelsForWorkerSeat(machineId);
        var host = new AgentIrcCliHost();
        return new WorkerAgentIrcComposition(session, host, machineId);
    }

    internal ProcessStartInfo BuildCliProcessStartInfo(string fileName, IReadOnlyList<string> fullArgv)
    {
        Session.EnsureReadyForCliStart();
        var argv = AgentArgvPassthrough.StripHostReserved(fullArgv);
        return CliProcessStart.BuildRedirectedStdin(fileName, argv);
    }

    internal Process StartCli(string fileName, IReadOnlyList<string> fullArgv)
    {
        var psi = BuildCliProcessStartInfo(fileName, fullArgv);
        return Process.Start(psi) ?? throw new InvalidOperationException("CLI Process.Start returned null.");
    }
}