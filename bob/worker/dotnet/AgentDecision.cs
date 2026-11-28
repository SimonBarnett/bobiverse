// Shared FR #9808+ spawn gate verdict (kind cursor|opencode|grok|refuse).
namespace Bobiverse.WorkerNet;

internal sealed record AgentDecision(string Kind, string Reason, string? Account = null);