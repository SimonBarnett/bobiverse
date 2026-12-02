using System.Diagnostics;
using System.Text;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>
/// FR #11799: a console-nick query runs a real shell. Shop-channel text stays
/// on the Write-Output ping allowlist in ShellVerb.
/// </summary>
internal static class ShellRunner
{
    private const int TimeoutMs = 20000;
    private const int MaxLines = 12;
    private const int MaxLineChars = 300;

    public static string Execute(string jobId, string body, string? workingDirectory = null)
    {
        var command = (body ?? "").Trim();
        if (command.Length == 0)
        {
            return $"err id={jobId} seq=1 code=usage shell {ShellVerb.UsageAllowed}\r\nDONE id={jobId} exit=2";
        }

        string file;
        string args;
        if (command.StartsWith("cmd:", StringComparison.OrdinalIgnoreCase))
        {
            file = Environment.GetEnvironmentVariable("COMSPEC") ?? "cmd.exe";
            args = "/d /s /c " + command[4..].Trim();
        }
        else
        {
            file = "powershell.exe";
            var encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(command));
            args = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand " + encoded;
        }

        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = file,
                Arguments = args,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
            };
            OperatorShell.ApplyWorkingDirectory(psi, workingDirectory);
            using var proc = new Process { StartInfo = psi };
            var stdout = new StringBuilder();
            var stderr = new StringBuilder();
            var gate = new object();
            proc.OutputDataReceived += (_, e) =>
            {
                if (e.Data is not null)
                {
                    lock (gate)
                    {
                        stdout.AppendLine(e.Data);
                    }
                }
            };
            proc.ErrorDataReceived += (_, e) =>
            {
                if (e.Data is not null)
                {
                    lock (gate)
                    {
                        stderr.AppendLine(e.Data);
                    }
                }
            };
            if (!proc.Start())
            {
                return $"err id={jobId} seq=1 code=shell-start\r\nDONE id={jobId} exit=1";
            }

            proc.BeginOutputReadLine();
            proc.BeginErrorReadLine();
            if (!proc.WaitForExit(TimeoutMs))
            {
                try { proc.Kill(entireProcessTree: true); } catch { /* already gone */ }
                try { proc.WaitForExit(2000); } catch { /* ignore */ }
                string outText;
                string errText;
                lock (gate)
                {
                    outText = stdout.ToString();
                    errText = stderr.ToString();
                }

                return FormatTimeout(jobId, outText, errText);
            }

            proc.WaitForExit();
            string stdoutFinal;
            string stderrFinal;
            lock (gate)
            {
                stdoutFinal = stdout.ToString();
                stderrFinal = stderr.ToString();
            }

            return Format(jobId, proc.ExitCode, stdoutFinal, stderrFinal);
        }
        catch (Exception ex)
        {
            var msg = ex.Message.Replace("\r", " ").Replace("\n", " ");
            if (msg.Length > MaxLineChars)
            {
                msg = msg[..MaxLineChars];
            }

            return $"err id={jobId} seq=1 code=shell-start {msg}\r\nDONE id={jobId} exit=1";
        }
    }

    private static string FormatTimeout(string jobId, string stdout, string stderr)
    {
        var sb = new StringBuilder();
        var seq = 1;
        var emitted = 0;
        emitted = Append(sb, jobId, "out", stdout, ref seq, emitted);
        emitted = Append(sb, jobId, "err", stderr, ref seq, emitted);
        sb.Append("err id=").Append(jobId).Append(" seq=").Append(seq).Append(" code=timeout\r\n");
        sb.Append("DONE id=").Append(jobId).Append(" exit=1");
        return sb.ToString();
    }

    private static string Format(string jobId, int exitCode, string stdout, string stderr)
    {
        var sb = new StringBuilder();
        var seq = 1;
        var emitted = 0;
        emitted = Append(sb, jobId, "out", stdout, ref seq, emitted);
        emitted = Append(sb, jobId, "err", stderr, ref seq, emitted);
        if (emitted >= MaxLines)
        {
            sb.Append("err id=").Append(jobId).Append(" seq=").Append(seq).Append(" code=truncated\r\n");
        }

        sb.Append("DONE id=").Append(jobId).Append(" exit=").Append(exitCode);
        return sb.ToString();
    }

    private static int Append(StringBuilder sb, string jobId, string stream, string text, ref int seq, int emitted)
    {
        foreach (var raw in (text ?? "").Replace("\r\n", "\n").Replace('\r', '\n').Split('\n'))
        {
            if (raw.Length == 0 || emitted >= MaxLines)
            {
                continue;
            }

            var line = raw.Length > MaxLineChars ? raw[..MaxLineChars] : raw;
            sb.Append(stream).Append(" id=").Append(jobId).Append(" seq=").Append(seq).Append(' ').Append(line).Append("\r\n");
            seq++;
            emitted++;
        }

        return emitted;
    }
}