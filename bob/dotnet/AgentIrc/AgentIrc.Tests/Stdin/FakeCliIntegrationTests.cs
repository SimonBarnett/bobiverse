using System.Diagnostics;
using System.Text;
using Bobiverse.AgentIrc.Host;
using Bobiverse.AgentIrc.Listen;

namespace Bobiverse.AgentIrc.Tests.Stdin;

[Trait("Category", "Stdin")]
[Trait("Fr", "9975")]
public sealed class FakeCliIntegrationTests
{
    [Fact]
    public async Task FakeCli_receives_matching_stdin_lines_in_order()
    {
        var fakeCliDir = Path.GetFullPath(
            Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "FakeCli"));
        var proj = Path.Combine(fakeCliDir, "FakeCli.csproj");
        Assert.True(File.Exists(proj));

        var psiBuild = new ProcessStartInfo("dotnet", $"build \"{proj}\" -c Release -v q")
        {
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
        };
        using var build = Process.Start(psiBuild) ?? throw new InvalidOperationException("dotnet build failed to start");
        await build.WaitForExitAsync();
        Assert.Equal(0, build.ExitCode);

        var dll = Path.Combine(fakeCliDir, "bin", "Release", "net8.0", "FakeCli.dll");
        Assert.True(File.Exists(dll));

        var listenDir = Path.Combine(Path.GetTempPath(), "agentirc-fr9975-" + Guid.NewGuid().ToString("n"));
        Directory.CreateDirectory(listenDir);
        var listenPath = Path.Combine(listenDir, "listen.txt");
        await File.WriteAllTextAsync(listenPath, "^task:.*$", new UTF8Encoding(false));

        var host = new AgentIrcCliHost(new AgentIrcListenOptions
        {
            HostBaseDirectory = listenDir,
            ListenPath = "listen.txt",
        });

        var proc = host.StartCli("dotnet", $"\"{dll}\"");
        var (sink, relay) = host.AttachListenRelay(proc, "seat");
        relay.HandleWireLine(":jeeves!u@h PRIVMSG #marchhare :task:ship it");
        proc.StandardInput.Close();

        var stdout = new StringBuilder();
        var err = proc.StandardError.ReadToEndAsync();
        var read = Task.Run(async () =>
        {
            while (!proc.HasExited)
            {
                var line = await proc.StandardOutput.ReadLineAsync().ConfigureAwait(false);
                if (line is null)
                {
                    await Task.Delay(10).ConfigureAwait(false);
                    continue;
                }

                stdout.AppendLine(line);
            }
        });

        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        try
        {
            await proc.WaitForExitAsync(cts.Token).ConfigureAwait(false);
        }
        catch (OperationCanceledException)
        {
            KillTree(proc);
            throw;
        }

        await read.ConfigureAwait(false);
        await err.ConfigureAwait(false);
        sink.Dispose();

        Assert.Contains("IN:task:ship it", stdout.ToString(), StringComparison.Ordinal);
    }

    private static void KillTree(Process p)
    {
        try
        {
            if (!p.HasExited)
            {
                p.Kill(entireProcessTree: true);
            }
        }
        catch
        {
            // best effort
        }
    }
}