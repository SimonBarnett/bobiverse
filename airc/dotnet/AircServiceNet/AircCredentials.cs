namespace Bobiverse.AircServiceNet;

public sealed class AircCredentials
{
    public string? ServerPassword { get; init; }
    public string ServerPasswordSource { get; init; } = "none";
    public string? NickServPassword { get; init; }
    public bool NickServPasswordMinted { get; init; }
    public bool NickServAccountKnown { get; init; }
    public string Home { get; init; } = "";

    public static AircCredentials Load(AircServiceOptions options)
    {
        var home = Directory.CreateDirectory(options.Home).FullName;
        var nickservOk = Path.Combine(home, "console.nickserv-ok");
        var mintMarker = Path.Combine(home, "console.password-minted");
        var nickservPath = !string.IsNullOrWhiteSpace(options.PasswordFile)
            ? Path.GetFullPath(options.PasswordFile!)
            : Path.Combine(home, "console.password");

        var (serverPw, serverSrc) = ResolveServerPassword(home, options.PasswordFile);
        var pwExisted = File.Exists(nickservPath) && !string.IsNullOrWhiteSpace(ReadOneLine(nickservPath));
        var installMinted = File.Exists(mintMarker);

        string? nickservPw = null;
        var minted = false;

        var existing = ReadOneLine(nickservPath);
        if (!string.IsNullOrWhiteSpace(existing))
        {
            nickservPw = existing;
        }
        else if (File.Exists(nickservOk))
        {
            // Install guard: refuse mint when marker exists without a password file.
            nickservPw = null;
            minted = false;
        }
        else
        {
            nickservPw = Guid.NewGuid().ToString();
            AtomicWrite(nickservPath, nickservPw + Environment.NewLine);
            AtomicWrite(mintMarker, "minted\n");
            minted = true;
        }

        var known = File.Exists(nickservOk)
            || (nickservPw is not null && pwExisted && !installMinted && !minted);

        return new AircCredentials
        {
            Home = home,
            ServerPassword = serverPw,
            ServerPasswordSource = serverSrc,
            NickServPassword = nickservPw,
            NickServPasswordMinted = minted || installMinted,
            NickServAccountKnown = known,
        };
    }

    public void MarkNickServOk(string reason)
    {
        var path = Path.Combine(Home, "console.nickserv-ok");
        AtomicWrite(path, reason + Environment.NewLine);
        var mint = Path.Combine(Home, "console.password-minted");
        try
        {
            if (File.Exists(mint))
            {
                File.Delete(mint);
            }
        }
        catch (IOException)
        {
        }
    }

    private static (string? pw, string source) ResolveServerPassword(string home, string? passwordFile)
    {
        foreach (var key in new[]
                 {
                     "AIRC_CONSOLE_SERVER_PASSWORD", "BOB_IRC_PASSWORD", "AGENTIC_IRC_PASSWORD",
                     "AIRC_CONSOLE_PASSWORD",
                 })
        {
            var env = Environment.GetEnvironmentVariable(key);
            if (!string.IsNullOrWhiteSpace(env))
            {
                return (env.Trim(), "env:" + key);
            }
        }

        if (!string.IsNullOrWhiteSpace(passwordFile)
            && !string.Equals(Path.GetFileName(passwordFile), "console.password", StringComparison.OrdinalIgnoreCase)
            && File.Exists(passwordFile))
        {
            var t = ReadOneLine(passwordFile);
            if (!string.IsNullOrWhiteSpace(t))
            {
                return (t, "file:password-file");
            }
        }

        foreach (var name in new[] { "ergo.password", "connect.password" })
        {
            var p = Path.Combine(home, name);
            if (File.Exists(p))
            {
                var t = ReadOneLine(p);
                if (!string.IsNullOrWhiteSpace(t))
                {
                    return (t, "home-file:" + name);
                }
            }
        }

        var grok = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
            ".grok", "ergo", "connect.password");
        if (File.Exists(grok))
        {
            var t = ReadOneLine(grok);
            if (!string.IsNullOrWhiteSpace(t))
            {
                return (t, "grok-connect");
            }
        }

        return (null, "none");
    }

    private static string? ReadOneLine(string path)
    {
        try
        {
            using var sr = new StreamReader(path);
            return sr.ReadLine()?.Trim();
        }
        catch (IOException)
        {
            return null;
        }
    }

    private static void AtomicWrite(string path, string content)
    {
        var dir = Path.GetDirectoryName(path)!;
        Directory.CreateDirectory(dir);
        var tmp = path + ".tmp";
        File.WriteAllText(tmp, content);
        if (File.Exists(path))
        {
            File.Replace(tmp, path, null);
        }
        else
        {
            File.Move(tmp, path);
        }
    }
}