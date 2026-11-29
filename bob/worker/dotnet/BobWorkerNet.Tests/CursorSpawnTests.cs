using Bobiverse.WorkerNet;
using Xunit;

namespace Bobiverse.WorkerNet.Tests;

public sealed class CursorSpawnTests
{
    [Fact]
    public void Launcher_includes_trust_force_workspace()
    {
        var dir = Path.Combine(Path.GetTempPath(), "bw-net-cursor-" + Guid.NewGuid().ToString("n"));
        try
        {
            var spec = new CursorLaunchSpec
            {
                CursorCmd = @"C:\app\agent.cmd",
                Cwd = @"C:\ai\bob\worker",
                Prompt = "hello seat",
                RunDir = dir,
                Mode = "agent",
            };
            var (_, _, body) = CursorSpawn.WriteLauncherFiles(spec);
            Assert.Contains("--trust", body);
            Assert.Contains("--force", body);
            Assert.Contains("--workspace", body);
            Assert.Contains("hello seat", File.ReadAllText(Path.Combine(dir, "prompt.txt")));
            var argv = CursorSpawn.BuildArgv(spec);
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