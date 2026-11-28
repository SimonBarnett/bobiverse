namespace Bobiverse.WorkerNet;

internal interface IFuelPowerShellRunner
{
    Task<string> InvokeProviderAsync(string installRoot, string provider, TimeSpan timeout, CancellationToken cancel);
}