namespace Bobiverse.WorkerNet.Tests;

internal sealed class FakeFuelPowerShellRunner : IFuelPowerShellRunner
{
    private readonly Dictionary<string, string> _outputs;
    private readonly Dictionary<string, TimeSpan> _delays;
    private readonly object _gate = new();

    internal int InvocationCount { get; private set; }
    internal IReadOnlyList<(string provider, long startOffsetMs)> StartOffsets => _starts;
    private readonly List<(string provider, long startOffsetMs)> _starts = new();
    private readonly long _t0 = Environment.TickCount64;

    internal FakeFuelPowerShellRunner(
        Dictionary<string, string>? outputs = null,
        Dictionary<string, TimeSpan>? delays = null)
    {
        _outputs = outputs ?? new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        _delays = delays ?? new Dictionary<string, TimeSpan>(StringComparer.OrdinalIgnoreCase);
    }

    public async Task<string> InvokeProviderAsync(
        string installRoot,
        string provider,
        TimeSpan timeout,
        CancellationToken cancel)
    {
        lock (_gate)
        {
            InvocationCount++;
            _starts.Add((provider, Environment.TickCount64 - _t0));
        }

        if (_delays.TryGetValue(provider, out var delay) && delay > TimeSpan.Zero)
        {
            try
            {
                await Task.Delay(delay, cancel);
            }
            catch (OperationCanceledException)
            {
                return "";
            }
        }

        return _outputs.GetValueOrDefault(provider) ?? "";
    }
}