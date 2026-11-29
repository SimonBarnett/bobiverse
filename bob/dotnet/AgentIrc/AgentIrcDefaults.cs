namespace Bobiverse.AgentIrc;

/// <summary>FR #9974: default IRC-over-WebSocket endpoint (bridge to irc.ntsa.uk).</summary>
public static class AgentIrcDefaults
{
    public const string WssUri = "wss://wsirc.ntsa.uk/";
    public const int WssPort = 443;
}