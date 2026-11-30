namespace Bobiverse.AgentIrc.ConsumerFixture;

/// <summary>Sample host wiring for JeevesAgent / PriorityAgent (FR #9978). No forked IRC.</summary>
public static class ConsumerContractHost
{
    public static void WireJoinCallback(AgentIrcSession session, Func<IReadOnlyList<string>> joinChannels)
    {
        ArgumentNullException.ThrowIfNull(session);
        ArgumentNullException.ThrowIfNull(joinChannels);
        session.JoinChannelProvider = joinChannels;
    }

    public static async Task ConnectAndSendAsync(
        AgentIrcSessionOptions options,
        Func<IReadOnlyList<string>> joinChannels,
        string target,
        string text,
        CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(options);
        ArgumentNullException.ThrowIfNull(joinChannels);
        await using var session = new AgentIrcSession(options);
        WireJoinCallback(session, joinChannels);
        await session.ConnectWithRetriesAsync(cancellationToken).ConfigureAwait(false);
        await session.SendAsync(target, text, cancellationToken).ConfigureAwait(false);
    }
}