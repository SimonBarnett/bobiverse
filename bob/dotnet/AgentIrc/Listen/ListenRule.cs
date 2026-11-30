namespace Bobiverse.AgentIrc.Listen;

/// <summary>One non-comment line from listen.txt (pattern not yet nick-substituted).</summary>
public sealed record ListenRule(int LineNumber, string PatternText);