using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class OperatorShellTests
{
    [Fact]
    public void Parse_ps_default()
    {
        Assert.True(OperatorShell.TryParse("Write-Output ping", out var jid, out var req, out var err));
        Assert.Null(err);
        Assert.NotNull(req);
        Assert.Equal(OperatorShellKind.PowerShell, req!.Kind);
        Assert.Equal("Write-Output ping", req.Body);
        Assert.False(string.IsNullOrEmpty(jid));
    }

    [Fact]
    public void Parse_cmd_prefix()
    {
        Assert.True(OperatorShell.TryParse("cmd: echo hello", out _, out var req, out var err));
        Assert.Null(err);
        Assert.Equal(OperatorShellKind.Cmd, req!.Kind);
        Assert.Equal("echo hello", req.Body);
    }

    [Fact]
    public void Run_powershell_ping()
    {
        var req = new OperatorShellRequest
        {
            Kind = OperatorShellKind.PowerShell,
            Body = "Write-Output ping",
            JobId = "abcd1234",
        };
        var outcome = OperatorShell.RunAsync(req).GetAwaiter().GetResult();
        Assert.Equal(0, outcome.ExitCode);
        Assert.Contains("ping", outcome.Stdout, StringComparison.OrdinalIgnoreCase);
        var reply = OperatorShell.FormatReply(outcome);
        Assert.Contains("out id=abcd1234", reply, StringComparison.Ordinal);
        Assert.Contains("DONE id=abcd1234 exit=0", reply, StringComparison.Ordinal);
    }

    [Fact]
    public void Run_cmd_echo()
    {
        var req = new OperatorShellRequest
        {
            Kind = OperatorShellKind.Cmd,
            Body = "echo hi-cmd",
            JobId = "11223344",
        };
        var outcome = OperatorShell.RunAsync(req).GetAwaiter().GetResult();
        Assert.Equal(0, outcome.ExitCode);
        Assert.Contains("hi-cmd", outcome.Stdout, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void Run_powershell_uses_working_directory_and_stays_warm()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-shell-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(home);
        try
        {
            var first = new OperatorShellRequest
            {
                Kind = OperatorShellKind.PowerShell,
                Body = "(Get-Location).Path",
                JobId = "cwd00001",
            };
            var started = OperatorShell.RunAsync(first, home).GetAwaiter().GetResult();
            Assert.Equal(0, started.ExitCode);
            Assert.Contains(Path.GetFileName(home), started.Stdout, StringComparison.OrdinalIgnoreCase);

            var second = new OperatorShellRequest
            {
                Kind = OperatorShellKind.PowerShell,
                Body = "Write-Output warm-ok",
                JobId = "cwd00002",
            };
            var again = OperatorShell.RunAsync(second, home).GetAwaiter().GetResult();
            Assert.Equal(0, again.ExitCode);
            Assert.Contains("warm-ok", again.Stdout, StringComparison.Ordinal);
        }
        finally
        {
            try { Directory.Delete(home, true); } catch { /* temp */ }
        }
    }

    [Fact]
    public void Run_powershell_dir_uses_console_home_fr11810()
    {
        var home = Path.Combine(Path.GetTempPath(), "airc-fr11810-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(home);
        try
        {
            File.WriteAllText(Path.Combine(home, "fr11810-marker.txt"), "ok");
            var req = new OperatorShellRequest
            {
                Kind = OperatorShellKind.PowerShell,
                Body = "dir",
                JobId = "abcd1180",
            };
            var outcome = OperatorShell.RunAsync(req, home).GetAwaiter().GetResult();
            Assert.Equal(0, outcome.ExitCode);
            Assert.Contains("fr11810-marker.txt", outcome.Stdout, StringComparison.OrdinalIgnoreCase);
        }
        finally
        {
            try { Directory.Delete(home, recursive: true); } catch { /* ignore */ }
        }
    }
}