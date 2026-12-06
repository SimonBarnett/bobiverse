using System.Text;

namespace BobEar.Host.Checks;

public static class AuthPathChecks
{
    const string LiveSlot = """
        {"https://accounts.x.ai::b1a00492-073a-47ea-816f-4c329264a828":{"key":"tok","expires_at":"2099-01-01T00:00:00Z"}}
        """;

    public static int Run(string[] args)
    {
        var root = args.Length > 0 ? args[0] : Path.Combine(Path.GetTempPath(), "bob-auth-path-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var run = Path.Combine(root, "run");
        Directory.CreateDirectory(run);
        var seatUser = Path.Combine(root, "seat-user", ".grok");
        Directory.CreateDirectory(seatUser);
        var seatAuth = Path.Combine(seatUser, "auth.json");
        File.WriteAllText(seatAuth, LiveSlot);

        var savedInstall = Environment.GetEnvironmentVariable("BOB_INSTALL_ROOT");
        var savedBob = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        var savedGro = Environment.GetEnvironmentVariable("GROK_AUTH_PATH");
        var savedWeekly = Environment.GetEnvironmentVariable("BOB_GROK_WEEKLY_USER_HOME");
        Environment.SetEnvironmentVariable("BOB_INSTALL_ROOT", root);
        Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", null);
        Environment.SetEnvironmentVariable("GROK_AUTH_PATH", null);
        Environment.SetEnvironmentVariable("BOB_GROK_WEEKLY_USER_HOME", null);
        try
        {
            File.WriteAllText(
                Path.Combine(run, SeatAuth.GrokAuthPathStampFileName),
                seatAuth + Environment.NewLine,
                new UTF8Encoding(encoderShouldEmitUTF8Identifier: true));
            SeatAuth.ReadMachineText();
            Console.WriteLine(SeatAuth.MachinePath().Equals(seatAuth, StringComparison.OrdinalIgnoreCase) ? "stamp-wins=yes" : "stamp-wins=no");

            File.WriteAllText(Path.Combine(run, SeatAuth.GrokAuthPathStampFileName), Path.Combine(root, "missing", "auth.json") + Environment.NewLine);
            Environment.SetEnvironmentVariable("BOB_GROK_WEEKLY_USER_HOME", Path.Combine(root, "seat-user"));
            SeatAuth.ReadMachineText();
            Console.WriteLine(SeatAuth.MachinePath().Equals(seatAuth, StringComparison.OrdinalIgnoreCase) ? "missing-stamp-fallthrough=yes" : "missing-stamp-fallthrough=no");
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_INSTALL_ROOT", savedInstall);
            Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", savedBob);
            Environment.SetEnvironmentVariable("GROK_AUTH_PATH", savedGro);
            Environment.SetEnvironmentVariable("BOB_GROK_WEEKLY_USER_HOME", savedWeekly);
        }

        var src = File.ReadAllText(HostChecks.FindSource("SeatAuth.cs"));
        Console.WriteLine(src.Contains(SeatAuth.GrokAuthPathStampFileName, StringComparison.Ordinal) ? "stamp-literal=yes" : "stamp-literal=no");
        var needle = Encoding.Unicode.GetBytes(SeatAuth.GrokAuthPathStampFileName);
        var built = File.ReadAllBytes(typeof(SeatAuth).Assembly.Location);
        var found = false;
        for (var i = 0; i <= built.Length - needle.Length; i++)
        {
            if (built.AsSpan(i, needle.Length).SequenceEqual(needle))
            {
                found = true;
                break;
            }
        }
        Console.WriteLine(found ? "stamp-utf16=yes" : "stamp-utf16=no");
        return 0;
    }
}