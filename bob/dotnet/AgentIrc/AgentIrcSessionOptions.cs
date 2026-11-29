namespace Bobiverse.AgentIrc;

/// <summary>Connection options for <see cref="AgentIrcSession"/> (FR #9974).</summary>
public sealed class AgentIrcSessionOptions
{
    public Uri WssUri { get; init; } = new(AgentIrcDefaults.WssUri);

    public string Nick { get; init; } = "";

    public string UserName { get; init; } = "agent";

    public string RealName { get; init; } = "AgentIRC";

    public string? Password { get; init; }

    public int MaxConnectAttempts { get; init; } = 3;

    public TimeSpan RetryDelay { get; init; } = TimeSpan.FromMilliseconds(50);
}