using Bobiverse.WorkerNet;
using Xunit;

namespace Bobiverse.WorkerNet.Tests;

public sealed class OpenCodeSpawnTests
{
    [Fact]
    public void Launcher_uses_model_and_opencode_run()
    {
        var dir = Path.Combine(Path.GetTempPath(), "bw-net-opencode-" + Guid.NewGuid().ToString("n"));
        try
        {
            var spec = new OpenCodeLaunchSpec
            {
                OpenCodeExe = @"C:\app\opencode.exe",
                Cwd = @"C:\ai\bob\worker",
                Prompt = "hello seat",
                RunDir = dir,
                StartModel = "opencode/gpt-5",
            };
            var (_, _, body) = OpenCodeSpawn.WriteLauncherFiles(spec);
            Assert.Contains("opencode/gpt-5", body);
            Assert.Contains(" run ", body);
            Assert.Contains("--model", body);
            Assert.Contains("hello seat", File.ReadAllText(Path.Combine(dir, "prompt.txt")));
            var argv = OpenCodeSpawn.BuildArgv(spec);
            Assert.Equal("powershell.exe", argv[0]);
            Assert.Contains("-File", argv);
        }
        finally
        {
            if (Directory.Exists(dir))
            {
                Directory.Delete(dir, recursive: true);
            }
        }
    }
}