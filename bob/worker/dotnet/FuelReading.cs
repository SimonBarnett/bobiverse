namespace Bobiverse.WorkerNet;

/// <summary>Parity with Python <c>Fuel</c> / cache document (FR #9803).</summary>
internal sealed class FuelReading
{
    internal int? CursorHigh { get; init; }
    internal int? CursorLow { get; init; }
    internal int? GrokPct { get; init; }
    internal string GrokState { get; init; } = "unknown";
    internal int? OnDemandUsedCents { get; init; }
    internal int? OnDemandLimitCents { get; init; }
    internal int? OnDemandRemainingPct { get; init; }
    internal string OverspendState { get; init; } = "unknown";
    internal int? OpencodeFree { get; init; }
    internal int? OpencodeGo { get; init; }
    internal Dictionary<string, int?> OpencodeModels { get; init; } = new(StringComparer.OrdinalIgnoreCase);
    internal IReadOnlyList<string> OpencodeFreeModelIds { get; init; } = Array.Empty<string>();

    internal static FuelReading Empty { get; } = new();
}