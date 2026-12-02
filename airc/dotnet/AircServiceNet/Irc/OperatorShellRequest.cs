using System.Diagnostics;
using System.IO.Pipes;
using System.Text;
using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>Parse and run operator shell lines (FR #75 / #11799).</summary>
public enum OperatorShellKind
{
    PowerShell,
    Cmd,
    PsB64,
}

public sealed class OperatorShellRequest
{
    public OperatorShellKind Kind { get; init; }
    public string Body { get; init; } = "";
    public string JobId { get; init; } = "";
}

public sealed class OperatorShellOutcome
{
    public required string JobId { get; init; }
    public int ExitCode { get; init; }
    public string Stdout { get; init; } = "";
    public string Stderr { get; init; } = "";
}

public static partial class OperatorShell
{
    public const int PsB64MaxChars = 24_000;
    public const int OutputMaxBytes = 64_000;
    public const int IrcSafePayload = 350;
    public const int ReplyMaxIrcLines = 48;
    public static readonly TimeSpan DefaultTimeout = TimeSpan.FromSeconds(120);

    private const string PsUtf8Preamble =
        "$ProgressPreference = 'SilentlyContinue'\n"
        + "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false\n"
        + "$OutputEncoding = [Console]::OutputEncoding\n";

    public static bool TryParse(string sanitized, out string jobId, out OperatorShellRequest? request, out string? error)
    {
        request = null;
        error = null;
        OperatorJobId.Split(sanitized, out jobId, out var rest);
        if (string.IsNullOrWhiteSpace(rest))
        {
            return false;
        }

        if (JobsVerb.LooksLikeJobVerb(rest))
        {
            return false;
        }

        try
        {
            request = ParseBody(jobId, rest);
            jobId = request.JobId;
            return true;
        }
        catch (OperatorShellParseException ex)
        {
            error = ex.Message;
            if (string.IsNullOrEmpty(jobId))
            {
                jobId = OperatorJobId.EnsureJobId("");
            }

            return true;
        }
    }

    private static OperatorShellRequest ParseBody(string jobId, string raw)
    {
        jobId = OperatorJobId.EnsureJobId(jobId);
        var low = raw.ToLowerInvariant();
        if (low.StartsWith("psb64:", StringComparison.Ordinal))
        {
            var payload = raw[6..];
            if (string.IsNullOrWhiteSpace(payload))
            {
                throw new OperatorShellParseException("malformed psb64: empty");
            }

            if (payload.Length > PsB64MaxChars)
            {
                throw new OperatorShellParseException("psb64 too large");
            }

            PreparePsB64(payload);
            return new OperatorShellRequest { Kind = OperatorShellKind.PsB64, Body = payload, JobId = jobId };
        }

        if (low.StartsWith("cmd:", StringComparison.Ordinal))
        {
            var body = raw[4..].TrimStart();
            if (string.IsNullOrWhiteSpace(body))
            {
                throw new OperatorShellParseException("empty cmd:");
            }

            return new OperatorShellRequest { Kind = OperatorShellKind.Cmd, Body = body, JobId = jobId };
        }

        return new OperatorShellRequest { Kind = OperatorShellKind.PowerShell, Body = raw, JobId = jobId };
    }

    public static string FormatParseErrorReply(string jobId, string message)
    {
        var qid = OperatorJobId.EnsureJobId(jobId);
        var err = $"err id={qid} seq=1 code=bad_shell {message.Trim()}";
        return $"{err}\r\nDONE id={qid} exit=2";
    }

    internal static ProcessStartInfo BuildStartInfo(OperatorShellRequest req, string? workingDirectory = null)
    {
        if (req.Kind == OperatorShellKind.Cmd)
        {
            var com = ResolveComspec();
            var prepared = PrepareCmdBody(req.Body);
            var psi = new ProcessStartInfo
            {
                FileName = com,
                Arguments = $"/d /s /c \"{prepared.Replace("\"", "\\\"")}\"",
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true,
            };
            ApplyWorkingDirectory(psi, workingDirectory);
            return psi;
        }

        var enc = req.Kind == OperatorShellKind.PsB64
            ? PreparePsB64(req.Body)
            : EncodePsCommand(req.Body);
        var ps = ResolvePowerShell();
        var psInfo = new ProcessStartInfo
        {
            FileName = ps,
            ArgumentList =
            {
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-EncodedCommand",
                enc,
            },
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
        };
        ApplyWorkingDirectory(psInfo, workingDirectory);
        return psInfo;
    }

    public static Task<OperatorShellOutcome> RunAsync(
        OperatorShellRequest req,
        CancellationToken cancel = default) =>
        RunAsync(req, null, cancel);

    public static async Task<OperatorShellOutcome> RunAsync(
        OperatorShellRequest req,
        string? workingDirectory,
        CancellationToken cancel = default)
    {
        if (req.Kind is OperatorShellKind.PowerShell or OperatorShellKind.PsB64)
        {
            var script = req.Kind == OperatorShellKind.PsB64
                ? DecodePsB64Script(req.Body)
                : req.Body;
            return await WarmPowerShell.RunAsync(req.JobId, script, workingDirectory, cancel);
        }

        using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        timeoutCts.CancelAfter(DefaultTimeout);
        var psi = BuildStartInfo(req, workingDirectory);
        using var proc = new Process { StartInfo = psi, EnableRaisingEvents = true };
        if (!proc.Start())
        {
            return new OperatorShellOutcome
            {
                JobId = req.JobId,
                ExitCode = 1,
                Stderr = "failed to start shell",
            };
        }

        var stdoutTask = ReadLimitedAsync(proc.StandardOutput.BaseStream, cancel);
        var stderrTask = ReadLimitedAsync(proc.StandardError.BaseStream, cancel);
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

            var partialOut = await stdoutTask;
            var partialErr = await stderrTask;
            var extra = $"killed: timeout (timeout after {(int)DefaultTimeout.TotalSeconds}s)";
            if (string.IsNullOrWhiteSpace(partialOut) && string.IsNullOrWhiteSpace(partialErr))
            {
                extra += "\nkilled: no-output";
            }

            return new OperatorShellOutcome
            {
                JobId = req.JobId,
                ExitCode = 124,
                Stdout = partialOut,
                Stderr = MergeStderr(partialErr, extra),
            };
        }

        var stdout = await stdoutTask;
        var stderr = await stderrTask;
        if (req.Kind is OperatorShellKind.PowerShell or OperatorShellKind.PsB64)
        {
            stderr = PlainTextPowerShellStderr(stderr);
        }

        return new OperatorShellOutcome
        {
            JobId = req.JobId,
            ExitCode = proc.ExitCode,
            Stdout = stdout,
            Stderr = stderr,
        };
    }

    public static string FormatReply(OperatorShellOutcome outcome)
    {
        var lines = new List<string>();
        var seq = 0;
        foreach (var part in SplitLines(outcome.Stdout))
        {
            seq++;
            lines.Add(FormatPiece("out", outcome.JobId, seq, part));
            if (lines.Count >= ReplyMaxIrcLines)
            {
                break;
            }
        }

        foreach (var part in SplitLines(outcome.Stderr))
        {
            if (lines.Count >= ReplyMaxIrcLines)
            {
                break;
            }

            seq++;
            lines.Add(FormatPiece("err", outcome.JobId, seq, part));
        }

        if (seq >= ReplyMaxIrcLines && HasMoreContent(outcome, seq))
        {
            seq++;
            var marker =
                $"err id={outcome.JobId} seq={seq} output truncated; CONT id={outcome.JobId}";
            if (marker.Length > IrcSafePayload)
            {
                marker = marker[..(IrcSafePayload - 3)] + "...";
            }

            lines.Add(marker);
        }

        lines.Add($"DONE id={outcome.JobId} exit={outcome.ExitCode}");
        return string.Join("\r\n", lines);
    }

    private static bool HasMoreContent(OperatorShellOutcome outcome, int emitted)
    {
        var total = SplitLines(outcome.Stdout).Count + SplitLines(outcome.Stderr).Count;
        return total > emitted;
    }

    private static string FormatPiece(string label, string jobId, int seq, string text)
    {
        var prefix = $"{label} id={jobId} seq={seq} ";
        var room = Math.Max(8, IrcSafePayload - prefix.Length);
        var chunk = SanitizeIrcPiece(text);
        if (chunk.Length > room)
        {
            chunk = chunk[..room];
        }

        return prefix + chunk;
    }

    private static string SanitizeIrcPiece(string text) =>
        (text ?? "").Replace('\r', ' ').Replace('\n', ' ').Replace('\0', '\uFFFD');

    private static List<string> SplitLines(string text)
    {
        if (string.IsNullOrEmpty(text))
        {
            return [];
        }

        return text.Replace("\r\n", "\n").Replace('\r', '\n').Split('\n').ToList();
    }

    private static async Task<string> ReadLimitedAsync(Stream stream, CancellationToken cancel)
    {
        var buf = new byte[OutputMaxBytes + 1];
        var read = 0;
        while (read < buf.Length)
        {
            var n = await stream.ReadAsync(buf.AsMemory(read, buf.Length - read), cancel);
            if (n == 0)
            {
                break;
            }

            read += n;
        }

        var clipped = read > OutputMaxBytes;
        var slice = read > OutputMaxBytes ? OutputMaxBytes : read;
        var text = Encoding.UTF8.GetString(buf, 0, slice);
        if (clipped)
        {
            text += "\n[clipped]";
        }

        return text;
    }

    private static string MergeStderr(string stderr, string extra)
    {
        if (string.IsNullOrWhiteSpace(stderr))
        {
            return extra;
        }

        return stderr.TrimEnd() + "\n" + extra;
    }

    private static string ResolvePowerShell()
    {
        var env = (Environment.GetEnvironmentVariable("AIRC_POWERSHELL") ?? "").Trim();
        if (!string.IsNullOrEmpty(env))
        {
            return env;
        }

        return "powershell.exe";
    }

    private static string ResolveComspec() =>
        (Environment.GetEnvironmentVariable("COMSPEC") ?? "").Trim() is { Length: > 0 } c
            ? c
            : "cmd.exe";

    internal static void ApplyWorkingDirectory(ProcessStartInfo psi, string? workingDirectory)
    {
        if (string.IsNullOrWhiteSpace(workingDirectory))
        {
            return;
        }

        try
        {
            var full = Path.GetFullPath(workingDirectory.Trim());
            if (Directory.Exists(full))
            {
                psi.WorkingDirectory = full;
            }
        }
        catch
        {
            // FR #11810: keep OS default when home path is unusable.
        }
    }

    private static string PrepareCmdBody(string body)
    {
        var text = body ?? "";
        if (!text.TrimStart().StartsWith("chcp ", StringComparison.OrdinalIgnoreCase))
        {
            text = "chcp 65001>nul & " + text;
        }

        return text;
    }

    private static string EncodePsCommand(string script) =>
        Convert.ToBase64String(Encoding.Unicode.GetBytes(WrapPsScript(script)));

    private static string WrapPsScript(string script) => PsUtf8Preamble + (script ?? "");

    private static string PreparePsB64(string payload) =>
        EncodePsCommand(DecodePsB64Script(payload));

    private static string DecodePsB64Script(string payload)
    {
        byte[] raw;
        try
        {
            raw = Convert.FromBase64String(payload.Trim());
        }
        catch (FormatException)
        {
            throw new OperatorShellParseException("malformed psb64");
        }

        if (LooksLikeUtf16Le(raw))
        {
            return Encoding.Unicode.GetString(raw);
        }

        try
        {
            return Encoding.UTF8.GetString(raw);
        }
        catch
        {
            throw new OperatorShellParseException("malformed psb64");
        }
    }

    /// <summary>
    /// One PowerShell process for the console. The next command skips process startup.
    /// </summary>
    private static class WarmPowerShell
    {
        private static readonly SemaphoreSlim Gate = new(1, 1);
        private static readonly StringBuilder Err = new();
        private static Process? _proc;
        private static NamedPipeServerStream? _pipe;
        private static StreamWriter? _writer;
        private static string _dir = "";
        private static string _loopPath = "";

        public static async Task<OperatorShellOutcome> RunAsync(
            string jobId,
            string script,
            string? workingDirectory,
            CancellationToken cancel)
        {
            await Gate.WaitAsync(cancel);
            var stdout = new StringBuilder();
            try
            {
                using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(cancel);
                timeoutCts.CancelAfter(DefaultTimeout);
                var dir = string.IsNullOrWhiteSpace(workingDirectory) ? "" : workingDirectory;
                EnsureStarted(dir);
                lock (Err)
                {
                    Err.Clear();
                }

                var wrapped = WrapPsScript(script);
                var b64 = Convert.ToBase64String(Encoding.Unicode.GetBytes(wrapped));
                var line =
                    "Invoke-Expression ([Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('"
                    + b64
                    + "')))";
                await _writer!.WriteLineAsync(line).WaitAsync(timeoutCts.Token);
                var exit = 0;
                while (true)
                {
                    var read = await _proc!.StandardOutput.ReadLineAsync(timeoutCts.Token);
                    if (read is null)
                    {
                        Kill();
                        return new OperatorShellOutcome
                        {
                            JobId = jobId,
                            ExitCode = 1,
                            Stdout = stdout.ToString(),
                            Stderr = "shell exited before DONE",
                        };
                    }

                    if (read.StartsWith("__AIRC_DONE_", StringComparison.Ordinal))
                    {
                        var digits = read["__AIRC_DONE_".Length..].TrimEnd('_');
                        if (!int.TryParse(digits, out exit))
                        {
                            exit = 0;
                        }

                        break;
                    }

                    if (stdout.Length > 0)
                    {
                        stdout.Append('\n');
                    }

                    stdout.Append(read);
                }

                string stderr;
                lock (Err)
                {
                    stderr = Err.ToString();
                }

                return new OperatorShellOutcome
                {
                    JobId = jobId,
                    ExitCode = exit,
                    Stdout = stdout.ToString(),
                    Stderr = PlainTextPowerShellStderr(stderr),
                };
            }
            catch (OperationCanceledException) when (!cancel.IsCancellationRequested)
            {
                var partialOut = stdout.ToString();
                string partialErr;
                lock (Err)
                {
                    partialErr = Err.ToString();
                }

                Kill();
                var extra = $"killed: timeout (timeout after {(int)DefaultTimeout.TotalSeconds}s)";
                if (string.IsNullOrWhiteSpace(partialOut) && string.IsNullOrWhiteSpace(partialErr))
                {
                    extra += "\nkilled: no-output";
                }

                return new OperatorShellOutcome
                {
                    JobId = jobId,
                    ExitCode = 124,
                    Stdout = partialOut,
                    Stderr = MergeStderr(PlainTextPowerShellStderr(partialErr), extra),
                };
            }
            finally
            {
                Gate.Release();
            }
        }

        private static void EnsureStarted(string dir)
        {
            if (_proc is { HasExited: false } && string.Equals(_dir, dir, StringComparison.OrdinalIgnoreCase))
            {
                return;
            }

            Kill();
            var pipeName = "airc-sh-" + Guid.NewGuid().ToString("N");
            var pipe = new NamedPipeServerStream(
                pipeName,
                PipeDirection.Out,
                1,
                PipeTransmissionMode.Byte,
                PipeOptions.Asynchronous);
            var psi = new ProcessStartInfo
            {
                FileName = ResolvePowerShell(),
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                CreateNoWindow = true,
            };
            psi.ArgumentList.Add("-NoLogo");
            psi.ArgumentList.Add("-NoProfile");
            psi.ArgumentList.Add("-NonInteractive");
            psi.ArgumentList.Add("-ExecutionPolicy");
            psi.ArgumentList.Add("Bypass");
            var loopPath = Path.Combine(Path.GetTempPath(), pipeName + ".ps1");
            File.WriteAllText(loopPath,
                "$ProgressPreference='SilentlyContinue'\r\n" +
                "$c = New-Object System.IO.Pipes.NamedPipeClientStream('.', '" + pipeName + "', 'In')\r\n" +
                "$c.Connect(5000)\r\n" +
                "$sr = New-Object System.IO.StreamReader($c)\r\n" +
                "while ($true) {\r\n" +
                "  $l = $sr.ReadLine()\r\n" +
                "  if ($null -eq $l) { break }\r\n" +
                "  $global:__ec=0\r\n" +
                "  try { $o = Invoke-Expression $l | Out-String -Width 200; [Console]::Write($o) }\r\n" +
                "  catch { $global:__ec=1; [Console]::WriteLine($_.Exception.Message) }\r\n" +
                "  [Console]::WriteLine(('__AIRC_DONE_' + $global:__ec + '__'))\r\n" +
                "  [Console]::Out.Flush()\r\n" +
                "}\r\n");
            psi.ArgumentList.Add("-OutputFormat");
            psi.ArgumentList.Add("Text");
            psi.ArgumentList.Add("-File");
            psi.ArgumentList.Add(loopPath);
            ApplyWorkingDirectory(psi, string.IsNullOrWhiteSpace(dir) ? null : dir);

            var proc = new Process { StartInfo = psi };
            if (!proc.Start())
            {
                pipe.Dispose();
                throw new InvalidOperationException("failed to start shell");
            }

            if (!pipe.WaitForConnectionAsync().Wait(TimeSpan.FromSeconds(15)))
            {
                var err = proc.HasExited ? proc.StandardError.ReadToEnd() : "still-running";
                try { proc.Kill(entireProcessTree: true); } catch { /* gone */ }
                pipe.Dispose();
                throw new InvalidOperationException("shell pipe did not connect " + err);
            }

            var writer = new StreamWriter(pipe) { AutoFlush = true };
            _proc = proc;
            _pipe = pipe;
            _writer = writer;
            _dir = dir;
            _loopPath = loopPath;
            var errReader = proc.StandardError;
            _ = Task.Run(async () =>
            {
                try
                {
                    while (await errReader.ReadLineAsync() is { } line)
                    {
                        lock (Err)
                        {
                            if (Err.Length > 0)
                            {
                                Err.Append('\n');
                            }

                            Err.Append(line);
                        }
                    }
                }
                catch
                {
                    // process gone
                }
            });
        }

        private static void Kill()
        {
            try
            {
                if (_proc is { HasExited: false })
                {
                    _proc.Kill(entireProcessTree: true);
                }
            }
            catch
            {
                // already gone
            }

            try { _pipe?.Dispose(); } catch { /* gone */ }
            _proc = null;
            _pipe = null;
            _writer = null;
            _dir = "";
            try
            {
                if (_loopPath.Length > 0 && File.Exists(_loopPath))
                {
                    File.Delete(_loopPath);
                }
            }
            catch
            {
                // temp script
            }

            _loopPath = "";
        }
    }

    private static bool LooksLikeUtf16Le(byte[] raw)
    {
        if (raw.Length < 2 || raw.Length % 2 != 0)
        {
            return false;
        }

        var zeros = 0;
        for (var i = 1; i < raw.Length; i += 2)
        {
            if (raw[i] == 0)
            {
                zeros++;
            }
        }

        return zeros >= Math.Max(1, raw.Length / 4);
    }

    private static string PlainTextPowerShellStderr(string stderr)
    {
        var raw = stderr ?? "";
        if (raw.Contains("#< CLIXML", StringComparison.Ordinal)
            || (raw.Contains("<Objs", StringComparison.Ordinal) && raw.Contains("S=\"Error\"", StringComparison.Ordinal)))
        {
            var matches = ClixmlError().Matches(raw);
            if (matches.Count > 0)
            {
                var parts = matches
                    .Select(m => UnescapeClixml(m.Groups[1].Value))
                    .Where(p => !string.IsNullOrWhiteSpace(p));
                var joined = string.Join("\n", parts).Trim();
                if (!string.IsNullOrEmpty(joined))
                {
                    return joined;
                }
            }
        }

        return raw;
    }

    private static string UnescapeClixml(string text) =>
        ClixmlHexEsc().Replace(text ?? "", m =>
        {
            try
            {
                return ((char)Convert.ToInt32(m.Groups[1].Value, 16)).ToString();
            }
            catch
            {
                return m.Value;
            }
        });

    [GeneratedRegex(@"<S\s+S=""Error"">(.*?)</S>", RegexOptions.IgnoreCase | RegexOptions.Singleline)]
    private static partial Regex ClixmlError();

    [GeneratedRegex(@"_x([0-9A-Fa-f]{4})_", RegexOptions.IgnoreCase)]
    private static partial Regex ClixmlHexEsc();
}

public sealed class OperatorShellParseException(string message) : Exception(message);