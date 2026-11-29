using System.Diagnostics;

namespace Bobiverse.WorkerNet;

internal sealed class FuelAcquisitionResult
{
    internal required FuelReading Fuel { get; init; }
    internal required string Source { get; init; }
    internal long TotalDurationMs { get; init; }
    internal IReadOnlyDictionary<string, long> ProviderDurationMs { get; init; } =
        new Dictionary<string, long>();
}

internal sealed class FuelService
{
    internal const double PerProviderSeconds = 8.0;
    private static readonly string[] Providers = { "cursor", "grok", "opencode" };

    private readonly IFuelPowerShellRunner _runner;
    private readonly Action<string>? _log;

    internal FuelService(IFuelPowerShellRunner runner, Action<string>? log = null)
    {
        _runner = runner;
        _log = log;
    }

    internal async Task<FuelAcquisitionResult> AcquireAsync(
        string installRoot,
        string cachePath,
        double nowUnix,
        bool forceRefresh,
        CancellationToken cancel = default)
    {
        if (!forceRefresh)
        {
            var cached = FuelCache.TryLoadFresh(cachePath, nowUnix);
            if (cached is not null)
            {
                _log?.Invoke("startup-step fuel source=cache duration_ms=0");
                return new FuelAcquisitionResult
                {
                    Fuel = cached,
                    Source = "cache",
                    TotalDurationMs = 0,
                };
            }
        }

        var totalSw = Stopwatch.StartNew();
        var providerMs = new Dictionary<string, long>(StringComparer.OrdinalIgnoreCase);
        var parts = new Dictionary<string, FuelReading>(StringComparer.OrdinalIgnoreCase);
        var perProvider = TimeSpan.FromSeconds(PerProviderSeconds);

        var tasks = Providers.Select(async name =>
        {
            var sw = Stopwatch.StartNew();
            try
            {
                var text = await _runner.InvokeProviderAsync(installRoot, name, perProvider, cancel);
                parts[name] = FuelParse.ParseHelperOutput(text);
            }
            catch
            {
                parts[name] = FuelReading.Empty;
            }
            finally
            {
                sw.Stop();
                lock (providerMs)
                {
                    providerMs[name] = sw.ElapsedMilliseconds;
                }
            }
        }).ToArray();

        await Task.WhenAll(tasks);
        totalSw.Stop();

        var merged = MergeParts(parts);
        FuelCache.TrySave(cachePath, merged, nowUnix);

        foreach (var kv in providerMs)
        {
            _log?.Invoke("fuel provider=" + kv.Key + " duration_ms=" + kv.Value);
        }

        _log?.Invoke("startup-step fuel source=live duration_ms=" + totalSw.ElapsedMilliseconds);

        return new FuelAcquisitionResult
        {
            Fuel = merged,
            Source = "live",
            TotalDurationMs = totalSw.ElapsedMilliseconds,
            ProviderDurationMs = providerMs,
        };
    }

    internal static FuelReading MergeParts(IReadOnlyDictionary<string, FuelReading> parts)
    {
        var cursor = parts.GetValueOrDefault("cursor") ?? FuelReading.Empty;
        var grok = parts.GetValueOrDefault("grok") ?? FuelReading.Empty;
        var opencode = parts.GetValueOrDefault("opencode") ?? FuelReading.Empty;

        return new FuelReading
        {
            CursorHigh = cursor.CursorHigh,
            CursorLow = cursor.CursorLow,
            GrokPct = grok.GrokPct,
            GrokState = grok.GrokState,
            OnDemandUsedCents = cursor.OnDemandUsedCents,
            OnDemandLimitCents = cursor.OnDemandLimitCents,
            OnDemandRemainingPct = cursor.OnDemandRemainingPct,
            OverspendState = cursor.OverspendState,
            OpencodeFree = opencode.OpencodeFree,
            OpencodeGo = opencode.OpencodeGo,
            OpencodeModels = new Dictionary<string, int?>(opencode.OpencodeModels),
            OpencodeFreeModelIds = opencode.OpencodeFreeModelIds.ToList(),
        };
    }
}