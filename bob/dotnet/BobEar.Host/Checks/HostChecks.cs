namespace BobEar.Host.Checks;

public static class HostChecks
{
    public static int Run(string[] args)
    {
        var name = args.Length == 0 ? "service" : args[0];
        switch (name)
        {
            case "service":
                Console.WriteLine("service=" + EarBoot.ServiceName);
                Console.WriteLine("windows-service=yes");
                var src = File.ReadAllText(FindSource("Program.cs"));
                Console.WriteLine(src.Contains("AddWindowsService", StringComparison.Ordinal) ? "scm-direct=yes" : "scm-direct=no");
                Console.WriteLine(src.Contains("AppDirectory", StringComparison.Ordinal) ? "wrapper=yes" : "wrapper=no");
                return 0;
            case "channels":
                var machine = args.ElementAtOrDefault(1) ?? "redqueen";
                Console.WriteLine(EarBoot.EarNick(machine));
                Console.WriteLine(string.Join(",", EarBoot.Channels(machine)));
                return 0;
            case "outbox":
                return Outbox(args.ElementAtOrDefault(1) ?? Path.Combine(Path.GetTempPath(), "bob-ear-outbox-" + Guid.NewGuid().ToString("N")));
            case "transcript":
                Console.WriteLine(EarBehavior.TranscriptLine(DateTime.Parse("2026-12-05T14:00:00Z").ToUniversalTime(), "#redqueen", "simon", "hello\rthere"));
                Console.WriteLine(EarBehavior.IsAircReply("redqueen_console", "UPDATE running") ? "airc=yes" : "airc=no");
                Console.WriteLine(EarBehavior.IsAircReply("simon", "DONE") ? "airc-stray=yes" : "airc-stray=no");
                return 0;
            case "handshake":
                Console.WriteLine(EarBehavior.FileHandshake("FILE v1 name=note"));
                Console.WriteLine(EarBehavior.FileHandshake("FILE v0 name=note"));
                return 0;
            case "shopop":
                Console.WriteLine(EarBehavior.ShopOpAllowed("MODE #redqueen +o bob-redqueen", "redqueen") ? "shop=yes" : "shop=no");
                Console.WriteLine(EarBehavior.ShopOpAllowed("MODE #bobiverse +o bob-redqueen", "redqueen") ? "other=yes" : "other=no");
                Console.WriteLine(EarBehavior.ShopOpAllowed("KICK #wonderland someone", "redqueen") ? "kick-other=yes" : "kick-other=no");
                return 0;
            case "ping":
                Console.WriteLine(EarBehavior.PingReply("ping") ?? "none");
                Console.WriteLine(EarBehavior.PingReply("!ping") ?? "none");
                Console.WriteLine(EarBehavior.ShopPingReply("ping bob-redqueen", "Bob-redqueen", "redqueen") ?? "none");
                Console.WriteLine(EarBehavior.ShopPingReply("ping jeeves", "Bob-redqueen", "redqueen") ?? "none");
                return 0;
            case "auth":
                return Auth(args.ElementAtOrDefault(1) ?? Path.Combine(Path.GetTempPath(), "auth-" + Guid.NewGuid().ToString("N") + ".json"));
            case "store":
                return Store(args.ElementAtOrDefault(1) ?? Path.Combine(Path.GetTempPath(), "store-" + Guid.NewGuid().ToString("N")));
            case "spawn":
                return Spawn();
            case "dial":
                return DialChecks.Run();
            default:
                Console.Error.WriteLine("unknown host check");
                return 1;
        }
    }

    static int Outbox(string home)
    {
        Directory.CreateDirectory(home);
        var box = Path.Combine(home, "outbox.txt");
        var pos = Path.Combine(home, "outbox.txt.pos");
        var longCmd = new string('x', 500);
        File.WriteAllText(box, "PRIVMSG #redqueen :hello\nPRIVMSG redqueen_console :" + longCmd + "\nPRIVMSG #redqueen :tail");
        var lines = new List<string>();
        var result = OutboxPump.Drain(box, pos, (target, body) => lines.Add(target + "=" + body));
        Console.WriteLine("sent=" + result.Sent);
        Console.WriteLine("dropped=" + result.Dropped);
        Console.WriteLine(result.Held > 0 ? "held=yes" : "held=no");
        Console.WriteLine("lines=" + lines.Count);
        Console.WriteLine(lines.Contains("#redqueen=hello") ? "hello=yes" : "hello=no");
        return 0;
    }

    static int Auth(string path)
    {
        File.WriteAllText(path, "{\"ok\":true}\n");
        var before = AuthJsonGuard.Acl(path);
        var text = AuthJsonGuard.Read(path);
        var after = AuthJsonGuard.Acl(path);
        Console.WriteLine(text.Contains("ok", StringComparison.Ordinal) ? "read=yes" : "read=no");
        Console.WriteLine(before == after ? "dacl=same" : "dacl=changed");
        var src = File.ReadAllText(FindSource("AuthJsonGuard.cs"));
        Console.WriteLine(src.Contains("SetAccessControl", StringComparison.Ordinal) ? "setacl=yes" : "setacl=no");
        Console.WriteLine(src.Contains("icacls", StringComparison.OrdinalIgnoreCase) ? "icacls=yes" : "icacls=no");
        return 0;
    }

    static int Spawn()
    {
        var catalog = CommandCatalog.Load(AppContext.BaseDirectory);
        var lines = new List<string>();
        var ear = new LiveEar("MarchHare", Path.GetTempPath(), Path.GetTempPath(), catalog, lines.Add);
        var cursor = ear.SpawnUpTo("cursor", 2);
        var copilot = ear.SpawnUpTo("copilot", 1);
        var cloud = ear.SpawnUpTo("cloud", 1);
        Console.WriteLine("cursor=" + string.Join(",", cursor));
        Console.WriteLine("copilot=" + string.Join(",", copilot));
        Console.WriteLine(cloud.Count == 0 ? "cloud=none" : "cloud=" + string.Join(",", cloud));
        Console.WriteLine("loaded=" + string.Join(",", ear.LoadedSeatTypeNames()));
        var ids = lines.Where(line => line.Contains("part=CursorSeat", StringComparison.Ordinal)).Select(line => line.Split(" id=").Last()).ToList();
        Console.WriteLine(ids.Count == 2 && ids[0] != ids[1] ? "distinct=yes" : "distinct=no");
        Console.WriteLine(lines.Any(line => line.Contains("ear_cloud_workers", StringComparison.OrdinalIgnoreCase)) ? "script=yes" : "script=no");
        Console.WriteLine("running-cursor=" + ear.Running("cursor"));
        Console.WriteLine("running-copilot=" + ear.Running("copilot"));
        foreach (var line in lines)
        {
            Console.WriteLine(line);
        }
        return 0;
    }

    static int Store(string root)
    {
        var store = new SeatStore(root);
        store.Write("cursor", 2);
        store.Write("copilot", 1);
        store.Write("cursor", 0);
        Console.WriteLine("cursor=" + store.Read("cursor"));
        Console.WriteLine("copilot=" + store.Read("copilot"));
        Console.WriteLine(File.Exists(Path.Combine(root, "run", "seat_target.0")) ? "marker=yes" : "marker=no");
        Console.WriteLine("last=" + store.LastPositive("cursor"));
        return 0;
    }

    public static string FindSource(string name)
    {
        var dir = AppContext.BaseDirectory;
        for (var i = 0; i < 8; i++)
        {
            var candidate = Path.Combine(dir, name);
            if (File.Exists(candidate))
            {
                return candidate;
            }
            var parent = Directory.GetParent(dir);
            if (parent == null)
            {
                break;
            }
            dir = parent.FullName;
        }
        throw new FileNotFoundException(name);
    }
}
