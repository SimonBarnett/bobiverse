namespace Bobiverse.AgentIrc.Listen;

public sealed class ListenLoadResult
{
    public IReadOnlyList<ListenRule> Rules { get; init; } = Array.Empty<ListenRule>();

    public IReadOnlyList<string> Diagnostics { get; init; } = Array.Empty<string>();
}