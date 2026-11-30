// FR #9809: start model from BOB_OPENCODE_MODEL and pool classification (parity with seat_fuel_pool).
namespace Bobiverse.WorkerNet;

internal static class OpenCodeModelResolve
{
    internal static string ResolveStartModel(IReadOnlyDictionary<string, string>? env = null)
    {
        env ??= Environment.GetEnvironmentVariables()
            .Cast<System.Collections.DictionaryEntry>()
            .ToDictionary(
                e => (string)e.Key!,
                e => e.Value?.ToString() ?? string.Empty,
                StringComparer.OrdinalIgnoreCase);

        return (env.GetValueOrDefault("BOB_OPENCODE_MODEL") ?? "").Trim();
    }

    internal static string SeatFuelPool(string startModel)
    {
        var mid = (startModel ?? "").Trim().ToLowerInvariant();
        if (mid.StartsWith("opencode-go/", StringComparison.Ordinal)
            || mid.StartsWith("opencode/pro/", StringComparison.Ordinal))
        {
            return "opencode_go";
        }

        if (mid.Length > 0)
        {
            return "opencode_free";
        }

        return "opencode";
    }
}