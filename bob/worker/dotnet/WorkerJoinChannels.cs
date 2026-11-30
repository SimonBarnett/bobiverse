// FR #9977: host join callback — worker seats join shop #<machine> only.
namespace Bobiverse.WorkerNet;

internal static class WorkerJoinChannels
{
    internal static string NormalizeMachineId(string machineId) =>
        (machineId ?? "").Trim().TrimStart('#').ToLowerInvariant();

    internal static string ShopChannel(string machineId) =>
        "#" + NormalizeMachineId(machineId);

    /// <summary>Channels AgentIRC must JOIN before CLI start for a bob-worker seat.</summary>
    internal static IReadOnlyList<string> ChannelsForWorkerSeat(string machineId) =>
        new[] { ShopChannel(machineId) };
}