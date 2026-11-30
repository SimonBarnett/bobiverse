namespace Bobiverse.AgentIrc.Host;

public sealed class AgentIrcListenOptions
{
  /// <summary>Directory containing listen.txt when ListenPath is relative.</summary>
    public string HostBaseDirectory { get; set; } = Directory.GetCurrentDirectory();

  /// <summary>Relative or absolute path to listen rules (default listen.txt in base dir).</summary>
    public string ListenPath { get; set; } = "listen.txt";
}