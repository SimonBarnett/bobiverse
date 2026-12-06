using System.Diagnostics;

namespace BobEar.Host.Checks;

public static class SeatUserChecks
{
    public static int Run(string[] args)
    {
        var name = args.Length == 0 ? "select" : args[0];
        return name switch
        {
            "select" => SelectCases(),
            "wire" => WireGiveUp(),
            "exports" => ExportCases(),
            "wts-exports" => WtsExports(),
            _ => Unknown(name),
        };
    }

    static int Unknown(string name)
    {
        Console.Error.WriteLine("unknown seat-user check " + name);
        return 1;
    }

    static int ExportCases()
    {
        var src = File.ReadAllText(HostChecks.FindSource("SeatUserSession.cs"));
        var ok = src.Contains("EntryPoint = \"WTSGetActiveConsoleSessionId\"", StringComparison.Ordinal)
            && src.Contains("EntryPoint = \"WTSEnumerateSessions\"", StringComparison.Ordinal)
            && src.Contains("EntryPoint = \"WTSFreeMemory\"", StringComparison.Ordinal)
            && src.Contains("EntryPoint = \"WTSQueryUserToken\"", StringComparison.Ordinal);
        Console.WriteLine(ok ? "wts-entrypoints=yes" : "wts-entrypoints=no");
        if (!ok)
        {
            return 1;
        }
        if (OperatingSystem.IsWindows())
        {
            try
            {
                _ = SeatUserSession.SelectLoggedOnLive();
                Console.WriteLine("wts-load-live=yes");
            }
            catch (EntryPointNotFoundException)
            {
                Console.WriteLine("wts-load-live=no");
                return 1;
            }
        }
        else
        {
            Console.WriteLine("wts-load-live=skip");
        }
        return 0;
    }

    static int SelectCases()
    {
        var tokens = new HashSet<uint> { 2u, 3u, 5u };

        bool Has(uint session) => tokens.Contains(session);

        Console.WriteLine(SeatUserSession.Select(3u, Array.Empty<SeatUserSessionRow>(), Has) == 3u ? "console-wins=yes" : "console-wins=no");
        Console.WriteLine(SeatUserSession.Select(3u, new[] { new SeatUserSessionRow(9u, SeatUserSession.StateActive) }, Has) == 3u ? "console-skip-enum=yes" : "console-skip-enum=no");

        tokens = new HashSet<uint> { 2u };
        Console.WriteLine(SeatUserSession.Select(1u, new[] { new SeatUserSessionRow(2u, SeatUserSession.StateActive) }, Has) == 2u ? "rdp-fallback=yes" : "rdp-fallback=no");

        tokens = new HashSet<uint>();
        Console.WriteLine(SeatUserSession.Select(1u, new[] { new SeatUserSessionRow(2u, SeatUserSession.StateActive) }, Has) == SeatUserSession.Missing ? "no-token=yes" : "no-token=no");

        Console.WriteLine(SeatUserSession.Select(0u, new[] { new SeatUserSessionRow(2u, SeatUserSession.StateActive) }, _ => true) == 2u ? "skip-session0=yes" : "skip-session0=no");
        Console.WriteLine(SeatUserSession.Select(1u, new[] { new SeatUserSessionRow(0u, SeatUserSession.StateActive), new SeatUserSessionRow(2u, SeatUserSession.StateActive) }, s => s == 2u) == 2u ? "enum-skip0=yes" : "enum-skip0=no");
        Console.WriteLine(SeatUserSession.Select(1u, new[] { new SeatUserSessionRow(2u, 1), new SeatUserSessionRow(3u, SeatUserSession.StateActive) }, s => s == 3u) == 3u ? "skip-disconnected=yes" : "skip-disconnected=no");

        tokens = new HashSet<uint> { 2u };
        Console.WriteLine(SeatUserSession.Select(1u, new[] { new SeatUserSessionRow(1u, SeatUserSession.StateActive), new SeatUserSessionRow(2u, SeatUserSession.StateActive) }, Has) == 2u ? "retry-console-in-enum=yes" : "retry-console-in-enum=no");

        Console.WriteLine(SeatUserSession.Select(SeatUserSession.Missing, Array.Empty<SeatUserSessionRow>(), _ => true) == SeatUserSession.Missing ? "invalid-console=yes" : "invalid-console=no");
        Console.WriteLine(SeatUserSession.Select(1u, Array.Empty<SeatUserSessionRow>(), _ => false) == SeatUserSession.Missing ? "empty-enum=yes" : "empty-enum=no");

        var src = File.ReadAllText(HostChecks.FindSource("SeatUser.cs"));
        Console.WriteLine(src.Contains("no interactive user is logged on", StringComparison.Ordinal) ? "wire-text=yes" : "wire-text=no");
        Console.WriteLine(src.Contains("new Win32Exception(Marshal.GetLastWin32Error()).Message", StringComparison.Ordinal) && src.Contains("WTSQueryUserToken(session, out var token)") ? "raw-wts-start=no" : "raw-wts-start=yes");
        Console.WriteLine(src.Contains("LoggedOnSession", StringComparison.Ordinal) ? "stale-logged-on-session=yes" : "stale-logged-on-session=no");
        var startProgram = src.AsSpan(src.IndexOf("StartProgram", StringComparison.Ordinal));
        var startIdx = startProgram.IndexOf("public static SeatUserStart Start", StringComparison.Ordinal);
        var startProgramBody = startIdx > 0 ? startProgram[..startIdx] : startProgram;
        Console.WriteLine(startProgramBody.Contains("SeatUserSession.SelectLoggedOnLive()", StringComparison.Ordinal) ? "start-program-session=yes" : "start-program-session=no");
        return 0;
    }

    static int WtsExports()
    {
        var src = File.ReadAllText(HostChecks.FindSource("SeatUserSession.cs"));
        static bool Ok(string text, string good, string bad) =>
            text.Contains(good, StringComparison.Ordinal) && !text.Contains(bad, StringComparison.Ordinal);

        var ok = Ok(src, "WTSGetActiveConsoleSessionId", "WtsGetActiveConsoleSessionId")
            && Ok(src, "WTSEnumerateSessions", "WtsEnumerateSessions")
            && Ok(src, "WTSFreeMemory", "WtsFreeMemory")
            && Ok(src, "WTSQueryUserToken", "WtsQueryUserToken");
        Console.WriteLine(ok ? "wts-exports=yes" : "wts-exports=no");
        return ok ? 0 : 1;
    }

    static int WireGiveUp()
    {
        var root = Path.Combine(Path.GetTempPath(), "seat-user-wire-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        Directory.CreateDirectory(Path.Combine(root, ".git"));
        File.WriteAllText(Path.Combine(root, "VERSION"), "3.0.2065\n");
        var models = Path.Combine(root, "models.json");
        File.WriteAllText(models, "{\"agents\":[{\"agent\":\"Bob\",\"cli\":\"Grok Build\",\"model\":\"composer-2.5\",\"effort\":\"\"}]}");
        var seatUser = Path.Combine(root, "seat-user", ".grok");
        Directory.CreateDirectory(seatUser);
        File.WriteAllText(Path.Combine(seatUser, "auth.json"), "{\"https://accounts.x.ai::b1a00492-073a-47ea-816f-4c329264a828\":{\"key\":\"tok\",\"expires_at\":\"2099-01-01T00:00:00Z\"}}\n");
        var run = Path.Combine(root, "run");
        Directory.CreateDirectory(run);
        File.WriteAllText(Path.Combine(run, SeatAuth.GrokAuthPathStampFileName), Path.Combine(seatUser, "auth.json") + Environment.NewLine);

        var frames = new[]
        {
            ":irc 001 marchhare-cursor2 :welcome\n",
            ":marchhare-cursor2!u@h JOIN #marchhare\n",
            ":Jeeves!j@h PRIVMSG #marchhare :marchhare-cursor2: FR SimonBarnett/bobiverse#13579 https://github.com/SimonBarnett/bobiverse/issues/13579\n",
        };
        var socket = new WireSocket(frames);
        var savedModels = Environment.GetEnvironmentVariable("BOB_MODELS_FIXTURE");
        var savedInstall = Environment.GetEnvironmentVariable("BOB_INSTALL_ROOT");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        var savedSeatUser = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_USER_ERROR");
        var savedAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE");
        var agentDir = Path.Combine(root, "bin");
        Directory.CreateDirectory(agentDir);
        var agentExe = Path.Combine(agentDir, "agent.exe");
        WriteStubAgent(agentExe);
        Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", models);
        Environment.SetEnvironmentVariable("BOB_INSTALL_ROOT", root);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", null);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_USER_ERROR", "no interactive user is logged on");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE", agentExe);
        try
        {
            SeatSession.Exercise(socket, root, "marchhare", "marchhare-cursor2", _ => { }, CancellationToken.None).GetAwaiter().GetResult();
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", savedModels);
            Environment.SetEnvironmentVariable("BOB_INSTALL_ROOT", savedInstall);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_USER_ERROR", savedSeatUser);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE", savedAgent);
        }

        var sent = socket.Sent.Select(line => line.TrimEnd('\r', '\n')).ToList();
        Console.WriteLine(sent.Contains("PRIVMSG #marchhare :ACK FR SimonBarnett/bobiverse#13579") ? "ack=yes" : "ack=no");
        Console.WriteLine(sent.Any(line => line.Contains("GIVEUP FR SimonBarnett/bobiverse#13579 reason=no interactive user is logged on", StringComparison.Ordinal)) ? "giveup-reason=yes" : "giveup-reason=no");
        Console.WriteLine(sent.Any(line => line.Contains("token that does not exist", StringComparison.OrdinalIgnoreCase)) ? "raw-win32=no" : "raw-win32=yes");
        var ackAt = sent.FindIndex(line => line.Contains("ACK FR SimonBarnett/bobiverse#13579", StringComparison.Ordinal));
        var giveAt = sent.FindIndex(line => line.Contains("GIVEUP FR SimonBarnett/bobiverse#13579", StringComparison.Ordinal));
        Console.WriteLine(ackAt >= 0 && giveAt > ackAt ? "ack-before-giveup=yes" : "ack-before-giveup=no");
        Console.WriteLine(sent.Contains("PRIVMSG #marchhare :!bored") ? "bored-after=yes" : "bored-after=no");
        return 0;
    }

    static void WriteStubAgent(string path)
    {
        if (OperatingSystem.IsWindows())
        {
            var shell = Environment.GetEnvironmentVariable("ComSpec") ?? @"C:\Windows\System32\cmd.exe";
            File.Copy(shell, path, overwrite: true);
            return;
        }
        File.WriteAllText(path, "#!/bin/sh\nexit 0\n");
        using var chmod = Process.Start(new ProcessStartInfo("chmod", "+x " + path) { UseShellExecute = false });
        chmod?.WaitForExit();
    }

    sealed class WireSocket : IEarSocket
    {
        readonly Queue<string> _frames;
        public List<string> Sent { get; } = new();

        public WireSocket(IEnumerable<string> frames) => _frames = new Queue<string>(frames);

        public bool IsOpen => true;

        public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) => Task.CompletedTask;

        public Task SendTextAsync(string line, CancellationToken cancellationToken)
        {
            Sent.Add(line);
            return Task.CompletedTask;
        }

        public Task<string?> ReceiveTextAsync(CancellationToken cancellationToken) =>
            Task.FromResult(_frames.Count == 0 ? null : _frames.Dequeue());

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }
}