namespace Bobiverse.AgentIrc;

/// <summary>Thrown when CLI start is attempted before IRC JOIN completed (FR #9974).</summary>
public sealed class AgentIrcNotJoinedException : Exception
{
    public AgentIrcNotJoinedException()
        : base("AgentIRC session is not joined; CLI start refused.")
    {
    }
}