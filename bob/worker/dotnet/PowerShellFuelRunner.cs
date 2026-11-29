using System.Diagnostics;

namespace Bobiverse.WorkerNet;

/// <summary>Runs Get-BobAgentFuel.ps1 per provider with a hard timeout (FR #9803).</summary>
internal sealed class PowerShellFuelRunner : IFuelPowerShellRunner
{
    internal int InvocationCount { get; private set; }

    public async Task<string> InvokeProviderAsync(
        string installRoot,
        string provider,
        TimeSpan timeout,
        CancellationToken cancel)
    {
        InvocationCount++;
        var helper = Path.Combine(installRoot, "tools", "Get-BobAgentFuel.ps1");
        if (!File.Exists(helper))
        {
            return "";
        }

        var psi = new ProcessStartInfo
        {
            FileName = "powershell.exe",
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
        };
        psi.ArgumentList.Add("-NoProfile");
        psi.ArgumentList.Add("-ExecutionPolicy");
        psi.ArgumentList.Add("Bypass");
        psi.ArgumentList.Add("-File");
        psi.ArgumentList.Add(helper);
        psi.ArgumentList.Add("-InstallRoot");
        psi.ArgumentList.Add(installRoot);
        psi.ArgumentList.Add("-Provider");
        psi.ArgumentList.Add(provider);

        using var proc = new Process { StartInfo = psi, EnableRaisingEvents = true };
        if (!proc.Start())
        {
            return "";
        }

        var stdoutTask = proc.StandardOutput.ReadToEndAsync(cancel);
        var stderrTask = proc.StandardError.ReadToEndAsync(cancel);

        using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        timeoutCts.CancelAfter(timeout);
        try
        {
            await proc.WaitForExitAsync(timeoutCts.Token);
        }
        catch (OperationCanceledException) when (!cancel.IsCancellationRequested)
        {
            try
            {
                proc.Kill(entireProcessTree: true);
            }
            catch
            {
                // ignore
            }

            return "";
        }

        var stdout = await stdoutTask;
        _ = await stderrTask;
        return stdout ?? "";
    }
}