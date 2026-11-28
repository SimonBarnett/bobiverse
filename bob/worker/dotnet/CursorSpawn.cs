// FR #9808: Cursor agent.cmd spawn via prompt file + PowerShell launcher (parity with Python build_launch).
using System.Diagnostics;

namespace Bobiverse.WorkerNet;

internal sealed class CursorLaunchSpec
{
    internal required string CursorCmd { get; init; }
    internal required string Cwd { get; init; }
    internal required string Prompt { get; init; }
    internal string Mode { get; init; } = "agent";
    internal required string RunDir { get; init; }
}

internal static class CursorSpawn
{
    internal static (string PromptPath, string LauncherPath, string LauncherBody) WriteLauncherFiles(
        CursorLaunchSpec spec)
    {
        Directory.CreateDirectory(spec.RunDir);
        var promptPath = Path.Combine(spec.RunDir, "prompt.txt");
        var launcherPath = Path.Combine(spec.RunDir, "launch-cursor.ps1");
        File.WriteAllText(promptPath, spec.Prompt, System.Text.Encoding.UTF8);

        static string Esc(string s) => s.Replace("'", "''");

        var mode = (spec.Mode ?? "agent").Trim().ToLowerInvariant();
        var agentLine = mode == "plan"
            ? $"& '{Esc(spec.CursorCmd)}' --plan --approve-mcps --workspace '{Esc(spec.Cwd)}' $prompt"
            : $"& '{Esc(spec.CursorCmd)}' --trust --force --approve-mcps --workspace '{Esc(spec.Cwd)}' -- $prompt";

        var body = string.Join(
            Environment.NewLine,
            "$ErrorActionPreference = 'Stop'",
            $"$prompt = [IO.File]::ReadAllText('{Esc(promptPath)}')",
            $"Set-Location -LiteralPath '{Esc(spec.Cwd)}'",
            agentLine,
            "exit $LASTEXITCODE");
        File.WriteAllText(launcherPath, body, System.Text.Encoding.UTF8);
        return (promptPath, launcherPath, body);
    }

    internal static List<string> BuildArgv(CursorLaunchSpec spec)
    {
        var (_, launcherPath, _) = WriteLauncherFiles(spec);
        return new List<string>
        {
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            launcherPath,
        };
    }

    internal static SpawnedAgent Start(CursorLaunchSpec spec, StartupProgress? progress = null)
    {
        var argv = BuildArgv(spec);
        AssertFresh.Assert(argv, null);
        progress?.Stop();

        const uint creationFlags = 0;
        var psi = new ProcessStartInfo
        {
            FileName = argv[0],
            WorkingDirectory = spec.Cwd,
            UseShellExecute = false,
            RedirectStandardInput = false,
            RedirectStandardOutput = false,
            RedirectStandardError = false,
            CreateNoWindow = false,
        };
        for (var i = 1; i < argv.Count; i++)
        {
            psi.ArgumentList.Add(argv[i]);
        }

        var proc = Process.Start(psi)
                   ?? throw new InvalidOperationException("Process.Start returned null for cursor launcher");
        return new SpawnedAgent
        {
            Process = proc,
            CreationFlags = creationFlags,
            SessionId = Guid.NewGuid().ToString("D"),
            Argv = argv,
        };
    }
}