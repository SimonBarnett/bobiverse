// FR #9809: OpenCode spawn via launch-opencode.ps1 + BOB_OPENCODE_MODEL (Phase 3 scaffold).
using System.Diagnostics;

namespace Bobiverse.WorkerNet;

internal sealed class OpenCodeLaunchSpec
{
    internal required string OpenCodeExe { get; init; }
    internal required string Cwd { get; init; }
    internal required string Prompt { get; init; }
    internal required string RunDir { get; init; }
    internal string StartModel { get; init; } = "";
}

internal static class OpenCodeSpawn
{
    internal static (string PromptPath, string LauncherPath, string LauncherBody) WriteLauncherFiles(
        OpenCodeLaunchSpec spec)
    {
        Directory.CreateDirectory(spec.RunDir);
        var promptPath = Path.Combine(spec.RunDir, "prompt.txt");
        var launcherPath = Path.Combine(spec.RunDir, "launch-opencode.ps1");
        File.WriteAllText(promptPath, spec.Prompt, System.Text.Encoding.UTF8);

        static string Esc(string s) => s.Replace("'", "''");
        var model = (spec.StartModel ?? "").Trim();
        var modelLine = model.Length > 0
            ? $"$model = '{Esc(model)}'"
            : "$model = $env:BOB_OPENCODE_MODEL";
        var body = string.Join(
            Environment.NewLine,
            "$ErrorActionPreference = 'Stop'",
            modelLine,
            $"$exe = '{Esc(spec.OpenCodeExe)}'",
            $"$prompt = [IO.File]::ReadAllText('{Esc(promptPath)}')",
            $"Set-Location -LiteralPath '{Esc(spec.Cwd)}'",
            "if ([string]::IsNullOrWhiteSpace($model)) { throw 'BOB_OPENCODE_MODEL unset' }",
            "& $exe run --dir $PWD --model $model $prompt",
            "exit $LASTEXITCODE");
        File.WriteAllText(launcherPath, body, System.Text.Encoding.UTF8);
        return (promptPath, launcherPath, body);
    }

    internal static List<string> BuildArgv(OpenCodeLaunchSpec spec)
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

    internal static SpawnedAgent Start(OpenCodeLaunchSpec spec, StartupProgress? progress = null)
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
                   ?? throw new InvalidOperationException("Process.Start returned null for opencode launcher");
        return new SpawnedAgent
        {
            Process = proc,
            CreationFlags = creationFlags,
            SessionId = Guid.NewGuid().ToString("D"),
            Argv = argv,
        };
    }
}