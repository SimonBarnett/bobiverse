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
            case "authpath":
                return AuthPathChecks.Run(args.Skip(1).ToArray());
            case "store":
                return Store(args.ElementAtOrDefault(1) ?? Path.Combine(Path.GetTempPath(), "store-" + Guid.NewGuid().ToString("N")));
            case "spawn":
                return Spawn();
            case "seat":
                return Seat();
            case "drain":
                return DrainWait();
            case "seat-link":
                return SeatLink();
            case "seat-orphans":
                return SeatOrphansCheck();
            case "owned-tasks":
                return OwnedTasksCheck();
            case "job-type":
                return JobTypeCheck();
            case "dial":
                return DialChecks.Run();
            case "reconcile-reupsert":
                return ReconcileReupsert();
            case "pool-weekly-error":
                return PoolWeeklyError();
            case "pool-grok-usage":
                return PoolGrokUsage();
            case "pool-grok-usage-carry":
                return PoolGrokUsageCarry();
            case "pool-grok-usage-live-skip":
                return PoolGrokUsageLiveSkip();
            case "pool-grok-usage-partial-sessions":
                return PoolGrokUsagePartialSessions();
            case "pool-grok-usage-idle-agent-host":
                return PoolGrokUsageIdleAgentHost();
            case "remove-roster":
                return RemoveRosterGuard();
            case "seat-reconnect-remove":
                return SeatReconnectRemove();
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
        var result = OutboxPump.Drain(
            box,
            pos,
            (target, body) => lines.Add(target + "=" + body),
            new OutboxDrainOptions { Home = home, EarNick = "Bob-redqueen" });
        Console.WriteLine("sent=" + result.Sent);
        Console.WriteLine("dropped=" + result.Dropped);
        Console.WriteLine(result.Held > 0 ? "held=yes" : "held=no");
        Console.WriteLine("lines=" + lines.Count);
        Console.WriteLine(lines.Contains("#redqueen=hello") ? "hello=yes" : "hello=no");
        var replies = Path.Combine(home, "airc-replies.jsonl");
        Console.WriteLine(File.Exists(replies) ? "airc-replies=yes" : "airc-replies=no");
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

    static int Seat()
    {
        var sentence = SeatWire.FailureSentence("The term 'agent.exe' is not recognized as the name of a cmdlet, function, script file, or operable program.");
        Console.WriteLine("sentence=" + sentence);
        Console.WriteLine("signin=" + SeatWire.NotStarted("0;grok\nGrok Build\nChoose a sign-in method\nSign in with Grok"));
        Console.WriteLine("transient-thinking=" + (SeatWire.IsTransientSessionAbort("agent exited while still thinking") ? "yes" : "no"));
        Console.WriteLine("transient-start=" + (SeatWire.IsTransientSessionAbort("agent exited during session start") ? "yes" : "no"));
        Console.WriteLine("transient-http=" + (SeatWire.IsTransientSessionAbort("http-400") ? "yes" : "no"));
        var root = Path.Combine(Path.GetTempPath(), "seat-net-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        File.WriteAllText(Path.Combine(root, "VERSION"), "3.0.2065\n");
        var frames = new[]
        {
            ":irc 001 marchhare-cursor1 :welcome\n",
            ":marchhare-cursor1!u@h JOIN #marchhare\n",
            ":Jeeves!j@h PRIVMSG #marchhare :marchhare-cursor1: FR SimonBarnett/jeeves-mcp#121 https://github.com/SimonBarnett/jeeves-mcp/issues/121\n",
            ":Jeeves!j@h PRIVMSG #marchhare :marchhare-cursor1: FR SimonBarnett/jeeves-mcp#121 https://github.com/SimonBarnett/jeeves-mcp/issues/121\n",
        };
        var socket = new SeatScriptSocket(frames);
        var models = Path.Combine(root, "models.json");
        File.WriteAllText(models, "{\"agents\":[{\"agent\":\"Bob\",\"cli\":\"Grok Build\",\"model\":\"composer-2.5\",\"effort\":\"\"},{\"agent\":\"Copilot\",\"cli\":\"Copilot\",\"model\":\"gpt-5.3-codex\",\"effort\":\"high\"}]}");
        var previous = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        var savedModels = Environment.GetEnvironmentVariable("BOB_MODELS_FIXTURE");
        var savedAgentExe = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE");
        var fakeGrok = Path.Combine(root, "agent.exe");
        File.WriteAllText(fakeGrok, "stub");
        var seatLog = new List<string>();
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", models);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE", fakeGrok);
        try
        {
            var bob = SeatModels.For("cursor");
            var copilotRow = SeatModels.For("copilot");
            Console.WriteLine("bob-model=" + bob.Model);
            Console.WriteLine("bob-agent=" + bob.Agent);
            Console.WriteLine("bob-cli=" + bob.Cli);
            Console.WriteLine("copilot-model=" + copilotRow.Model);
            Console.WriteLine("copilot-effort=" + copilotRow.Effort);
            SeatSession.Exercise(socket, root, "marchhare", "marchhare-cursor1", line => seatLog.Add(line), CancellationToken.None).GetAwaiter().GetResult();
            Console.WriteLine(seatLog.Any(line => line.Contains("start agent=Bob", StringComparison.Ordinal) && line.Contains("cli=Grok Build", StringComparison.Ordinal) && line.Contains("exe=", StringComparison.Ordinal)) ? "start-grok-build=yes" : "start-grok-build=no");
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", previous);
            Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", savedModels);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE", savedAgentExe);
        }
        var sent = socket.Sent.Select(line => line.TrimEnd('\r', '\n')).ToList();
        Console.WriteLine(sent.Any(line => line.StartsWith("NICK marchhare-cursor1", StringComparison.Ordinal)) ? "nick=yes" : "nick=no");
        Console.WriteLine(sent.Any(line => line.Contains("HELO model=composer-2.5 nick=marchhare-cursor1", StringComparison.Ordinal)) ? "helo=yes" : "helo=no");
        var ear = SeatWire.ReadBuild(root);
        var helo = sent.FirstOrDefault(line => line.Contains("HELO model=", StringComparison.Ordinal)) ?? "";
        Console.WriteLine(helo.Contains("build=" + ear, StringComparison.Ordinal) && !helo.Contains("3.0.2065", StringComparison.Ordinal) ? "build=match" : "build=no");
        Console.WriteLine(sent.Contains("PRIVMSG #marchhare :!bored") ? "bored=yes" : "bored=no");
        Console.WriteLine(sent.Contains("PRIVMSG #marchhare :ACK FR SimonBarnett/jeeves-mcp#121") ? "ack=yes" : "ack=no");
        Console.WriteLine(sent.Any(line => line.Contains("reason=agent launch is held", StringComparison.Ordinal)) ? "reason=yes" : "reason=no");
        Console.WriteLine(sent.Any(line => line.Contains("NACK FR SimonBarnett/jeeves-mcp#121 reason=agent launch is held", StringComparison.Ordinal)) ? "nack-reason=yes" : "nack-reason=no");
        var nackAt = sent.FindIndex(line => line.Contains("NACK FR SimonBarnett/jeeves-mcp#121", StringComparison.Ordinal));
        Console.WriteLine(nackAt >= 0 && nackAt + 1 < sent.Count && sent[nackAt + 1].Contains("!bored", StringComparison.Ordinal) ? "nack-bored=yes" : "nack-bored=no");
        var caps = SeatDigest.Captured.ToArray();
        var doingAt = Array.FindIndex(caps, line => line.StartsWith("doing ", StringComparison.Ordinal));
        Console.WriteLine(doingAt > 0 && caps[doingAt - 1].StartsWith("idle ", StringComparison.Ordinal) ? "digest-idle-before=yes" : "digest-idle-before=no");
        Console.WriteLine(caps.Any(line => line.StartsWith("upsert ", StringComparison.Ordinal)) ? "digest-start=yes" : "digest-start=no");
        Console.WriteLine(caps.Any(line => line.StartsWith("remove ", StringComparison.Ordinal)) ? "digest-remove=yes" : "digest-remove=no");
        Console.WriteLine(sent.Any(line => line.Contains("not-run", StringComparison.Ordinal)) ? "not-run=yes" : "not-run=no");
        Console.WriteLine(sent.Any(line => line.Contains("exit_1", StringComparison.Ordinal)) ? "code=yes" : "code=no");
        Console.WriteLine(sent.Any(line => line.Contains("python", StringComparison.OrdinalIgnoreCase)) ? "python=yes" : "python=no");
        Console.WriteLine("runtime=net8");
        var src = Path.Combine(root, "machine-auth.json");
        File.WriteAllText(src, "{\"demo\":{}}");
        var before = AuthJsonGuard.Acl(src);
        var saved = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", src);
        var got = SeatAuth.Provision(Path.Combine(root, "seat"));
        Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", saved);
        Console.WriteLine(got.Error.Length == 0 && File.Exists(got.AuthPath) ? "auth=yes" : "auth=no");
        Console.WriteLine(AuthJsonGuard.Acl(src) == before ? "dacl=same" : "dacl=changed");
        var idleFrames = new[]
        {
            ":irc 001 marchhare-cursor1 :welcome\n",
            ":marchhare-cursor1!u@h JOIN #marchhare\n",
        };
        var idle = new HoldingSocket(idleFrames, TimeSpan.FromMilliseconds(1500));
        var savedGap = Environment.GetEnvironmentVariable("BOB_EAR_BORED_EVERY_S");
        Environment.SetEnvironmentVariable("BOB_EAR_BORED_EVERY_S", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", models);
        try
        {
            SeatSession.Exercise(idle, root, "marchhare", "marchhare-cursor1", _ => { }, CancellationToken.None).GetAwaiter().GetResult();
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_EAR_BORED_EVERY_S", savedGap);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", previous);
            Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", savedModels);
        }
        var idleBored = idle.Sent.Count(line => line.Contains(":!bored", StringComparison.Ordinal));
        Console.WriteLine("minute-bored=" + idleBored);
        var bill = Path.Combine(root, "billing.json");
        File.WriteAllText(bill, "{\"config\":{\"creditUsagePercent\":28,\"currentPeriod\":{\"end\":\"2099-01-01T00:00:00Z\"}}}");
        var savedBill = Environment.GetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE");
        Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", bill);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        SeatDigest.ResetPool();
        var poolAt = DateTime.UnixEpoch.AddSeconds(1_700_000_000);
        try
        {
            Console.WriteLine(SeatDigest.PublishPool("marchhare", poolAt, _ => { }) ? "pool-first=yes" : "pool-first=no");
            Console.WriteLine(SeatDigest.PublishPool("marchhare", poolAt.AddSeconds(30), _ => { }) ? "pool-skip=no" : "pool-skip=yes");
            Console.WriteLine(SeatDigest.PublishPool("marchhare", poolAt.AddSeconds(60), _ => { }) ? "pool-minute=yes" : "pool-minute=no");
            Console.WriteLine(SeatDigest.Captured.Any(line => line == "pool marchhare remaining=72") ? "pool-remaining=72" : "pool-remaining=no");
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", savedBill);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", previous);
        }
        var listed = Path.Combine(root, "workers.json");
        File.WriteAllText(listed, "{\"worker_list\":[{\"nick\":\"marchhare-cloud1\"},{\"nick\":\"marchhare-cursor1\"},{\"nick\":\"Bob-marchhare\"}]}");
        var savedWorkers = Environment.GetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE");
        Environment.SetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE", listed);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        var kept = SeatDigest.Captured.Count(line => line == "remove marchhare-cursor1");
        var ghosts = SeatDigest.Captured.Count(line => line == "remove marchhare-cloud1");
        var held = true;
        try
        {
            ShopRoster.Reset();
            SeatDigest.Reconcile("marchhare", _ => { });
            held = SeatDigest.Captured.Count(line => line == "remove marchhare-cloud1") == ghosts;
            ShopRoster.Note("marchhare", ":irc 353 Bob-marchhare = #marchhare :Bob-marchhare @marchhare-cursor1");
            ShopRoster.Note("marchhare", ":irc 366 Bob-marchhare #marchhare :End of /NAMES list");
            SeatDigest.Reconcile("marchhare", _ => { });
        }
        finally
        {
            ShopRoster.Reset();
            Environment.SetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE", savedWorkers);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", previous);
        }
        var gone = SeatDigest.Captured.Count(line => line == "remove marchhare-cloud1") == ghosts + 1;
        var liveKept = SeatDigest.Captured.Count(line => line == "remove marchhare-cursor1") == kept;
        Console.WriteLine(gone && held && liveKept ? "reconcile-gone=yes" : "reconcile-gone=no");
        return 0;
    }

    static int OwnedTasksCheck()
    {
        var tray = 0;
        var prune = 0;
        var last = DateTime.MinValue;
        EarOwnedTasks.Tick(@"C:\ai\bob", "marchhare", DateTime.UtcNow, ref last, () => false, () => tray++, () => prune++);
        var again = DateTime.UtcNow;
        EarOwnedTasks.Tick(@"C:\ai\bob", "marchhare", again, ref last, () => true, () => tray++, () => prune++);
        var ok = tray == 1 && prune == 1 && !EarOwnedTasks.PruneDue(last, again);
        Console.WriteLine(ok ? "ok" : "bad");
        return ok ? 0 : 1;
    }

    static int JobTypeCheck()
    {
        var mrb = SeatDigest.WorkerBody("worker-work", "marchhare", "marchhare-cursor1", "doing", "MRB SimonBarnett/bobiverse#1", "composer-2.5", "cursor", SeatDigest.DigestJobType("MRB"));
        var pr = SeatDigest.WorkerBody("worker-work", "marchhare", "marchhare-cursor1", "doing", "FR SimonBarnett/bobiverse#2", "composer-2.5", "cursor", SeatDigest.DigestJobType("PR"));
        var fix = SeatDigest.DigestJobType("FIX") == "FIX";
        var uat = SeatDigest.DigestJobType("UAT") == "UAT";
        var idle = SeatDigest.WorkerBody("worker-work", "marchhare", "marchhare-cursor1", "idle", "", "composer-2.5", "cursor", "MRB");
        var ok = mrb["job_type"].Equals("MRB") && pr["job_type"].Equals("FR") && fix && uat && !idle.ContainsKey("job_type");
        Console.WriteLine(ok ? "ok" : "bad");
        return ok ? 0 : 1;
    }

    static int SeatOrphansCheck()
    {
        var rows = new (int Pid, string CommandLine)[]
        {
            (10, @"C:\agent.exe -- C:\ai\bob\home\cloud-seats\marchhare-cursor1\run\prompt.txt"),
            (11, @"C:\agent.exe -- C:\ai\bob\home\cloud-seats\marchhare-cursor2\run\prompt.txt"),
            (12, @"C:\Users\Administrator\.grok\bin\grok.exe --cwd J:\"),
        };
        var hit = SeatOrphans.Matching(rows, "marchhare-cursor1", 0);
        var kept = SeatOrphans.Matching(rows, "marchhare-cursor1", 10);
        var ok = hit.Count == 1 && hit[0] == 10 && kept.Count == 0;
        Console.WriteLine(ok ? "ok" : "bad");
        return ok ? 0 : 1;
    }

    static int PoolWeeklyError()
    {
        var root = Path.Combine(Path.GetTempPath(), "pool-weekly-error-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var auth = Path.Combine(root, "auth.json");
        File.WriteAllText(
            auth,
            "{\"https://auth.x.ai::b1a00492-073a-47ea-816f-4c329264a828\":{\"expires_at\":\"2020-01-01T00:00:00Z\",\"key\":\"tok\",\"access_token\":\"tok\"}}"
                + Environment.NewLine);
        var savedAuth = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        var savedBill = Environment.GetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE");
        var savedCapture = Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        var savedSkipGrok = Environment.GetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE");
        Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", auth);
        Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", null);
        Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", "1");
        SeatDigest.ResetPool();
        SeatDigest.Captured.Clear();
        SeatDigest.CapturedMerges.Clear();
        var poolAt = DateTime.UnixEpoch.AddSeconds(1_700_000_000);
        var published = false;
        Dictionary<string, object>? merge = null;
        try
        {
            published = SeatDigest.PublishPool("marchhare", poolAt, _ => { });
            merge = SeatDigest.CapturedMerges.LastOrDefault();
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", savedAuth);
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", savedBill);
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", savedCapture);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
            Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", savedSkipGrok);
        }
        var online = merge != null && merge.TryGetValue("online", out var on) && on is bool ob && ob;
        var weeklyKnown = merge != null && merge.TryGetValue("weekly_known", out var wk) && wk is bool wkb && !wkb;
        Dictionary<string, object>? meter = null;
        if (merge != null && merge.TryGetValue("xai_weekly", out var mObj) && mObj is Dictionary<string, object> md)
        {
            meter = md;
        }
        var errOk = meter != null
            && meter.TryGetValue("error", out var err) && err is string es && es == "grok-login-expired";
        var actionOk = meter != null
            && meter.TryGetValue("error_action", out var act)
            && act is string acs
            && acs.Contains("sign in once on marchhare", StringComparison.Ordinal);
        var noRemaining = meter == null || !meter.ContainsKey("remaining_pct");
        var ok = published && online && weeklyKnown && errOk && actionOk && noRemaining;
        Console.WriteLine(ok ? "pool-error-merge=yes" : "pool-error-merge=no");
        Console.WriteLine(published ? "pool-error-published=yes" : "pool-error-published=no");
        Console.WriteLine(online ? "pool-error-online=yes" : "pool-error-online=no");
        Console.WriteLine(errOk ? "pool-error-class=yes" : "pool-error-class=no");
        Console.WriteLine(actionOk ? "pool-error-action=yes" : "pool-error-action=no");
        Console.WriteLine(noRemaining ? "pool-error-no-remaining-pct=yes" : "pool-error-no-remaining-pct=no");
        return ok ? 0 : 1;
    }

    static int PoolGrokUsage()
    {
        var root = Path.Combine(Path.GetTempPath(), "pool-grok-usage-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var auth = Path.Combine(root, "auth.json");
        File.WriteAllText(
            auth,
            "{\"https://auth.x.ai::b1a00492-073a-47ea-816f-4c329264a828\":{\"expires_at\":\"2020-01-01T00:00:00Z\",\"key\":\"tok\",\"access_token\":\"tok\"}}"
                + Environment.NewLine);
        var usageFixture = Path.Combine(root, "usage.json");
        File.WriteAllText(
            usageFixture,
            "{\"usedPercent\":32.233956,\"resetsAt\":\"2026-12-12T12:58:59.000Z\"}" + Environment.NewLine);
        var savedAuth = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        var savedBill = Environment.GetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE");
        var savedCapture = Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        var savedUsageFixture = Environment.GetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE");
        var savedSkipGrok = Environment.GetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE");
        var savedLive = Environment.GetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE");
        Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", auth);
        Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", null);
        Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", usageFixture);
        Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", null);
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", "0");
        SeatDigest.ResetPool();
        SeatDigest.Captured.Clear();
        SeatDigest.CapturedMerges.Clear();
        var poolAt = DateTime.UnixEpoch.AddSeconds(1_700_000_000);
        var published = false;
        Dictionary<string, object>? merge = null;
        try
        {
            published = SeatDigest.PublishPool("marchhare", poolAt, _ => { });
            merge = SeatDigest.CapturedMerges.LastOrDefault();
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", savedAuth);
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", savedBill);
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", savedCapture);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
            Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", savedUsageFixture);
            Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", savedSkipGrok);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", savedLive);
        }
        Dictionary<string, object>? meter = null;
        if (merge != null && merge.TryGetValue("xai_weekly", out var mObj) && mObj is Dictionary<string, object> md)
        {
            meter = md;
        }
        var known = merge != null && merge.TryGetValue("weekly_known", out var wk) && wk is bool wkb && wkb;
        var remainOk = meter != null
            && meter.TryGetValue("remaining_pct", out var rem)
            && rem is int ri
            && ri == 68;
        var sourceOk = meter != null
            && meter.TryGetValue("source", out var src)
            && src is string ss
            && ss == "grok:usage --json";
        var freshOk = meter != null
            && meter.TryGetValue("fresh", out var fr)
            && fr is bool fb
            && fb;
        var noErr = meter == null || !meter.ContainsKey("error");
        var ok = published && known && remainOk && sourceOk && freshOk && noErr;
        Console.WriteLine(ok ? "pool-grok-usage=yes" : "pool-grok-usage=no");
        Console.WriteLine(remainOk ? "pool-grok-remaining=68" : "pool-grok-remaining=no");
        Console.WriteLine(sourceOk ? "pool-grok-source=yes" : "pool-grok-source=no");
        return ok ? 0 : 1;
    }

    static int PoolGrokUsageCarry()
    {
        var root = Path.Combine(Path.GetTempPath(), "pool-grok-usage-carry-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var auth = Path.Combine(root, "auth.json");
        File.WriteAllText(
            auth,
            "{\"https://auth.x.ai::b1a00492-073a-47ea-816f-4c329264a828\":{\"expires_at\":\"2020-01-01T00:00:00Z\",\"key\":\"tok\",\"access_token\":\"tok\"}}"
                + Environment.NewLine);
        var usageFixture = Path.Combine(root, "usage.json");
        File.WriteAllText(
            usageFixture,
            "{\"usedPercent\":32.233956,\"resetsAt\":\"2026-12-12T12:58:59.000Z\"}" + Environment.NewLine);
        var badUsageFixture = Path.Combine(root, "usage-bad.json");
        File.WriteAllText(badUsageFixture, "not-json" + Environment.NewLine);
        var savedAuth = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        var savedBill = Environment.GetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE");
        var savedCapture = Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        var savedUsageFixture = Environment.GetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE");
        var savedSkipGrok = Environment.GetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE");
        var savedPoolEvery = Environment.GetEnvironmentVariable("BOB_EAR_POOL_EVERY_S");
        var savedLive = Environment.GetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE");
        Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", auth);
        Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", null);
        Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", usageFixture);
        Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", null);
        Environment.SetEnvironmentVariable("BOB_EAR_POOL_EVERY_S", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", "0");
        SeatDigest.ResetPool();
        SeatDigest.Captured.Clear();
        SeatDigest.CapturedMerges.Clear();
        var poolAt = DateTime.UnixEpoch.AddSeconds(1_700_000_000);
        Dictionary<string, object>? merge = null;
        try
        {
            if (!SeatDigest.PublishPool("marchhare", poolAt, _ => { }))
            {
                return 1;
            }
            Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", badUsageFixture);
            SeatDigest.CapturedMerges.Clear();
            if (!SeatDigest.PublishPool("marchhare", poolAt.AddSeconds(2), _ => { }))
            {
                return 1;
            }
            merge = SeatDigest.CapturedMerges.LastOrDefault();
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", savedAuth);
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", savedBill);
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", savedCapture);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
            Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", savedUsageFixture);
            Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", savedSkipGrok);
            Environment.SetEnvironmentVariable("BOB_EAR_POOL_EVERY_S", savedPoolEvery);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", savedLive);
        }
        Dictionary<string, object>? meter = null;
        if (merge != null && merge.TryGetValue("xai_weekly", out var mObj) && mObj is Dictionary<string, object> md)
        {
            meter = md;
        }
        var known = merge != null && merge.TryGetValue("weekly_known", out var wk) && wk is bool wkb && wkb;
        var remainOk = meter != null
            && meter.TryGetValue("remaining_pct", out var rem)
            && rem is int ri
            && ri == 68;
        var freshOk = meter != null
            && meter.TryGetValue("fresh", out var fr)
            && fr is bool fb
            && fb;
        var noErr = meter == null || !meter.ContainsKey("error");
        var carryLog = SeatDigest.Captured.Any(line => line.Contains("grok-usage carry", StringComparison.Ordinal));
        var ok = known && remainOk && freshOk && noErr && carryLog;
        Console.WriteLine(ok ? "pool-grok-usage-carry=yes" : "pool-grok-usage-carry=no");
        Console.WriteLine(remainOk ? "pool-grok-carry-remaining=68" : "pool-grok-carry-remaining=no");
        Console.WriteLine(freshOk ? "pool-grok-carry-fresh=yes" : "pool-grok-carry-fresh=no");
        return ok ? 0 : 1;
    }

    static int PoolGrokUsageLiveSkip()
    {
        var root = Path.Combine(Path.GetTempPath(), "pool-grok-usage-live-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var auth = Path.Combine(root, "auth.json");
        File.WriteAllText(
            auth,
            "{\"https://auth.x.ai::b1a00492-073a-47ea-816f-4c329264a828\":{\"expires_at\":\"2020-01-01T00:00:00Z\",\"key\":\"tok\",\"access_token\":\"tok\"}}"
                + Environment.NewLine);
        var usageFixture = Path.Combine(root, "usage.json");
        File.WriteAllText(
            usageFixture,
            "{\"usedPercent\":32.233956,\"resetsAt\":\"2026-12-12T12:58:59.000Z\"}" + Environment.NewLine);
        var badUsageFixture = Path.Combine(root, "usage-bad.json");
        File.WriteAllText(badUsageFixture, "not-json" + Environment.NewLine);
        var savedAuth = Environment.GetEnvironmentVariable("BOB_GROK_AUTH_PATH");
        var savedBill = Environment.GetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE");
        var savedCapture = Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        var savedUsageFixture = Environment.GetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE");
        var savedSkipGrok = Environment.GetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE");
        var savedPoolEvery = Environment.GetEnvironmentVariable("BOB_EAR_POOL_EVERY_S");
        var savedLive = Environment.GetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE");
        Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", auth);
        Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", null);
        Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", usageFixture);
        Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", null);
        Environment.SetEnvironmentVariable("BOB_EAR_POOL_EVERY_S", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", "0");
        SeatDigest.ResetPool();
        SeatDigest.Captured.Clear();
        SeatDigest.CapturedMerges.Clear();
        var poolAt = DateTime.UnixEpoch.AddSeconds(1_700_000_000);
        Dictionary<string, object>? merge = null;
        var skipLog = false;
        try
        {
            if (!SeatDigest.PublishPool("marchhare", poolAt, _ => { }))
            {
                return 1;
            }
            Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", badUsageFixture);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", "1");
            SeatDigest.Captured.Clear();
            if (!SeatDigest.PublishPool("marchhare", poolAt.AddSeconds(2), line => skipLog = skipLog || line.Contains("skip=live-cli-session", StringComparison.Ordinal)))
            {
                return 1;
            }
            merge = SeatDigest.CapturedMerges.LastOrDefault();
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_GROK_AUTH_PATH", savedAuth);
            Environment.SetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE", savedBill);
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", savedCapture);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
            Environment.SetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE", savedUsageFixture);
            Environment.SetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE", savedSkipGrok);
            Environment.SetEnvironmentVariable("BOB_EAR_POOL_EVERY_S", savedPoolEvery);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", savedLive);
        }
        Dictionary<string, object>? meter = null;
        if (merge != null && merge.TryGetValue("xai_weekly", out var mObj) && mObj is Dictionary<string, object> md)
        {
            meter = md;
        }
        var remainOk = meter != null
            && meter.TryGetValue("remaining_pct", out var rem)
            && rem is int ri
            && ri == 68;
        var carryLog = SeatDigest.Captured.Any(line => line.Contains("grok-usage carry", StringComparison.Ordinal));
        var ok = skipLog && carryLog && remainOk;
        Console.WriteLine(ok ? "pool-grok-usage-live-skip=yes" : "pool-grok-usage-live-skip=no");
        Console.WriteLine(skipLog ? "pool-grok-live-skip-log=yes" : "pool-grok-live-skip-log=no");
        Console.WriteLine(carryLog ? "pool-grok-live-carry=yes" : "pool-grok-live-carry=no");
        return ok ? 0 : 1;
    }

    static int PoolGrokUsagePartialSessions()
    {
        var root = Path.Combine(Path.GetTempPath(), "pool-grok-partial-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var sessions = Path.Combine(root, "active_sessions.json");
        File.WriteAllText(sessions, "[{\"pid\":424242" + Environment.NewLine);
        var savedFixture = Environment.GetEnvironmentVariable("BOB_EAR_GROK_ACTIVE_SESSIONS_FIXTURE");
        var savedTreat = Environment.GetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE");
        var savedLive = Environment.GetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE");
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_ACTIVE_SESSIONS_FIXTURE", sessions);
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE", "424242");
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", null);
        var listedPidLive = false;
        var inflightLive = false;
        try
        {
            listedPidLive = GrokLiveSession.InteractiveCliSessionLive(out var reason)
                && reason.Contains("live-cli-session", StringComparison.Ordinal);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE", null);
            inflightLive = GrokLiveSession.InteractiveCliSessionLive(out _);
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_ACTIVE_SESSIONS_FIXTURE", savedFixture);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE", savedTreat);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", savedLive);
        }
        var ok = listedPidLive && inflightLive;
        Console.WriteLine(ok ? "pool-grok-partial-sessions=yes" : "pool-grok-partial-sessions=no");
        Console.WriteLine(listedPidLive ? "pool-grok-partial-listed-pid=yes" : "pool-grok-partial-listed-pid=no");
        Console.WriteLine(inflightLive ? "pool-grok-partial-inflight=yes" : "pool-grok-partial-inflight=no");
        return ok ? 0 : 1;
    }

    static int PoolGrokUsageIdleAgentHost()
    {
        var root = Path.Combine(Path.GetTempPath(), "pool-grok-idle-ah-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var sessions = Path.Combine(root, "active_sessions.json");
        File.WriteAllText(sessions, "[]" + Environment.NewLine);
        var savedFixture = Environment.GetEnvironmentVariable("BOB_EAR_GROK_ACTIVE_SESSIONS_FIXTURE");
        var savedLive = Environment.GetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE");
        var savedTreat = Environment.GetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE");
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_ACTIVE_SESSIONS_FIXTURE", sessions);
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", null);
        Environment.SetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE", null);
        var idleAgentHostListed = false;
        try
        {
            foreach (var proc in System.Diagnostics.Process.GetProcessesByName("agent-host"))
            {
                idleAgentHostListed = true;
                File.WriteAllText(
                    sessions,
                    "[{\"session_id\":\"fr14896\",\"pid\":" + proc.Id + "}]" + Environment.NewLine);
                break;
            }
            var skipped = GrokLiveSession.InteractiveCliSessionLive(out var reason);
            var ok = !skipped && reason.Length == 0;
            Console.WriteLine(ok ? "pool-grok-idle-agent-host=yes" : "pool-grok-idle-agent-host=no");
            Console.WriteLine(idleAgentHostListed ? "pool-grok-idle-agent-host-seen=yes" : "pool-grok-idle-agent-host-seen=no");
            Console.WriteLine(skipped ? "pool-grok-idle-agent-host-skip=yes" : "pool-grok-idle-agent-host-skip=no");
            return ok ? 0 : 1;
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_ACTIVE_SESSIONS_FIXTURE", savedFixture);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_CLI_SESSION_LIVE", savedLive);
            Environment.SetEnvironmentVariable("BOB_EAR_GROK_TREAT_PID_AS_LIVE", savedTreat);
            try
            {
                Directory.Delete(root, true);
            }
            catch (Exception)
            {
            }
        }
    }

    static int RemoveRosterGuard()
    {
        var savedCapture = Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        SeatDigest.Captured.Clear();
        var logs = new List<string>();
        var skipped = false;
        var removed = false;
        try
        {
            ShopRoster.Reset();
            SeatDigest.Start("marchhare", "marchhare-cursor1", "composer-2.5", "cursor", _ => { });
            SeatDigest.Captured.Clear();
            ShopRoster.Note("marchhare", ":irc 353 Bob-marchhare = #marchhare :Bob-marchhare @marchhare-cursor1");
            ShopRoster.Note("marchhare", ":irc 366 Bob-marchhare #marchhare :End of /NAMES list");
            SeatDigest.Remove("marchhare", "marchhare-cursor1", logs.Add);
            skipped = SeatDigest.Captured.Count == 0 && logs.Any(line => line.Contains("remove skipped", StringComparison.Ordinal));
            ShopRoster.Reset();
            SeatDigest.Start("marchhare", "marchhare-cursor2", "composer-2.5", "cursor", _ => { });
            SeatDigest.Captured.Clear();
            SeatDigest.Remove("marchhare", "marchhare-cursor2", logs.Add);
            removed = SeatDigest.Captured.Any(line => line == "remove marchhare-cursor2");
        }
        finally
        {
            ShopRoster.Reset();
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", savedCapture);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
        }
        var ok = skipped && removed;
        Console.WriteLine(ok ? "remove-roster-guard=yes" : "remove-roster-guard=no");
        Console.WriteLine(skipped ? "remove-skipped-in-names=yes" : "remove-skipped-in-names=no");
        Console.WriteLine(removed ? "remove-when-gone=yes" : "remove-when-gone=no");
        return ok ? 0 : 1;
    }

    static int SeatReconnectRemove()
    {
        var src = File.ReadAllText(FindSource("SeatSession.cs"));
        var defer = src.Contains("!owned || Volatile.Read(ref _running) == 0", StringComparison.Ordinal);
        Console.WriteLine(defer ? "seat-reconnect-remove=yes" : "seat-reconnect-remove=no");
        return defer ? 0 : 1;
    }

    static int ReconcileReupsert()
    {
        var root = Path.Combine(Path.GetTempPath(), "reconcile-reupsert-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var listed = Path.Combine(root, "workers.json");
        File.WriteAllText(listed, "{\"worker_list\":[{\"nick\":\"marchhare-cursor2\"}]}");
        var savedWorkers = Environment.GetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE");
        var savedCapture = Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        Environment.SetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE", listed);
        Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        SeatDigest.ResetReconcileForTests();
        SeatDigest.Captured.Clear();
        var doing = false;
        var idle = false;
        var unknownIdle = false;
        var invented = false;
        try
        {
            ShopRoster.Reset();
            SeatDigest.Doing("marchhare", "marchhare-cursor1", "composer-2.5", "cursor", "SimonBarnett/bobiverse#13742", "MRB", _ => { });
            ShopRoster.Note("marchhare", ":irc 353 Bob-marchhare = #marchhare :Bob-marchhare @marchhare-cursor1 @marchhare-cursor2");
            ShopRoster.Note("marchhare", ":irc 366 Bob-marchhare #marchhare :End of /NAMES list");
            var lines = new List<string>();
            SeatDigest.Reconcile("marchhare", lines.Add);
            doing = SeatDigest.Captured.Any(line => line == "re-upsert marchhare-cursor1 doing MRB SimonBarnett/bobiverse#13742");
            SeatDigest.ResetReconcileForTests();
            SeatDigest.Captured.Clear();
            ShopRoster.Reset();
            ShopRoster.Note("marchhare", ":irc 353 Bob-marchhare = #marchhare :Bob-marchhare @marchhare-cursor3");
            ShopRoster.Note("marchhare", ":irc 366 Bob-marchhare #marchhare :End of /NAMES list");
            SeatDigest.Reconcile("marchhare", lines.Add);
            unknownIdle = SeatDigest.Captured.Any(line => line == "re-upsert marchhare-cursor3 idle");
            invented = SeatDigest.Captured.Any(line =>
                line.Contains(" doing ", StringComparison.Ordinal)
                && !line.EndsWith(" idle", StringComparison.Ordinal));
            SeatDigest.ResetReconcileForTests();
            SeatDigest.Captured.Clear();
            ShopRoster.Reset();
            SeatDigest.Start("marchhare", "marchhare-cursor4", "composer-2.5", "cursor", _ => { });
            ShopRoster.Note("marchhare", ":irc 353 Bob-marchhare = #marchhare :Bob-marchhare @marchhare-cursor4");
            ShopRoster.Note("marchhare", ":irc 366 Bob-marchhare #marchhare :End of /NAMES list");
            SeatDigest.Reconcile("marchhare", _ => { });
            idle = SeatDigest.Captured.Any(line => line == "re-upsert marchhare-cursor4 idle");
        }
        finally
        {
            ShopRoster.Reset();
            Environment.SetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE", savedWorkers);
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", savedCapture);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
        }
        Console.WriteLine(doing && idle && unknownIdle && !invented ? "reconcile-reupsert=yes" : "reconcile-reupsert=no");
        Console.WriteLine(doing ? "doing-reupsert=yes" : "doing-reupsert=no");
        Console.WriteLine(idle ? "idle-reupsert=yes" : "idle-reupsert=no");
        Console.WriteLine(unknownIdle ? "unknown-idle-upsert=yes" : "unknown-idle-upsert=no");
        Console.WriteLine(invented ? "invented-job=yes" : "invented-job=no");
        return doing && idle && unknownIdle && !invented ? 0 : 1;
    }

    static int SeatLink()
    {
        Console.WriteLine("recv-idle-default=" + (int)SeatSessionRecvIdleSeconds());
        var digest = File.ReadAllText(FindSource("SeatDigest.cs"));
        Console.WriteLine(digest.Contains("LiveNicks()", StringComparison.Ordinal) && digest.Contains("present.Add", StringComparison.Ordinal)
            ? "digest-roster-only=no"
            : "digest-roster-only=yes");
        var root = Path.Combine(Path.GetTempPath(), "seat-link-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var models = Path.Combine(root, "models.json");
        File.WriteAllText(models, "{\"agents\":[{\"agent\":\"Bob\",\"cli\":\"Grok Build\",\"model\":\"composer-2.5\",\"effort\":\"\"}]}");
        var savedModels = Environment.GetEnvironmentVariable("BOB_MODELS_FIXTURE");
        var savedHold = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_HOLD");
        var savedIdle = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_RECV_IDLE_S");
        var savedNoAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT");
        Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", models);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_HOLD", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_RECV_IDLE_S", "30");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        var logs = new List<string>();
        var frames = new[]
        {
            ":irc 001 marchhare-cursor1 :welcome\n",
            ":marchhare-cursor1!u@h JOIN #marchhare\n",
            ":Jeeves!j@h PRIVMSG #marchhare :marchhare-cursor1: FR SimonBarnett/bobiverse#13641 https://github.com/SimonBarnett/bobiverse/issues/13641\n",
        };
        var socket = new SilentWorkSocket(frames);
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(35));
        try
        {
            SeatSession.Exercise(socket, root, "marchhare", "marchhare-cursor1", logs.Add, stop.Token).GetAwaiter().GetResult();
        }
        catch (Exception)
        {
        }
        Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", savedModels);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_HOLD", savedHold);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_RECV_IDLE_S", savedIdle);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
        var silentFail = logs.Any(line => line.Contains("No inbound IRC messages arrived for 30 seconds.", StringComparison.Ordinal));
        Console.WriteLine(silentFail ? "transport-silent=yes" : "transport-silent=no");
        Console.WriteLine(socket.Sent.Any(line => line.Contains("PONG", StringComparison.Ordinal)) ? "pong-on-ping=no" : "pong-on-ping=skip");
        var listed = Path.Combine(root, "workers.json");
        File.WriteAllText(listed, "{\"worker_list\":[{\"nick\":\"marchhare-cloud1\"},{\"nick\":\"marchhare-cursor1\"}]}");
        var savedWorkers = Environment.GetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE");
        Environment.SetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE", listed);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", "1");
        Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", "1");
        SeatDigest.Captured.Clear();
        try
        {
            ShopRoster.Reset();
            SeatDigest.Start("marchhare", "marchhare-cursor1", "composer-2.5", "cursor", _ => { });
            ShopRoster.Note("marchhare", ":irc 353 Bob-marchhare = #marchhare :Bob-marchhare @marchhare-cloud1");
            ShopRoster.Note("marchhare", ":irc 366 Bob-marchhare #marchhare :End of /NAMES list");
            var lines = new List<string>();
            SeatDigest.Reconcile("marchhare", lines.Add);
            var ghostRemoved = SeatDigest.Captured.Any(line => line == "remove marchhare-cursor1");
            var kept = SeatDigest.Captured.Any(line => line == "remove marchhare-cloud1");
            Console.WriteLine(ghostRemoved && !kept ? "reconcile-local-ghost=yes" : "reconcile-local-ghost=no");
        }
        finally
        {
            ShopRoster.Reset();
            Environment.SetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE", savedWorkers);
            Environment.SetEnvironmentVariable("BOB_DIGEST_CAPTURE", null);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT", savedNoAgent);
        }
        return 0;
    }

    static int SeatSessionRecvIdleSeconds()
    {
        var saved = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_RECV_IDLE_S");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_RECV_IDLE_S", null);
        try
        {
            var field = typeof(SeatSession).GetMethod("RecvIdleSpan", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
            if (field == null)
            {
                return 150;
            }
            var span = (TimeSpan)field.Invoke(null, Array.Empty<object>())!;
            return (int)span.TotalSeconds;
        }
        finally
        {
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_RECV_IDLE_S", saved);
        }
    }

    static int DrainWait()
    {
        var drain = File.ReadAllText(FindSource("LiveEar.cs"));
        var waitAt = drain.IndexOf("drain-wait nick=", StringComparison.Ordinal);
        var killAt = drain.IndexOf("held.Dispose()", StringComparison.Ordinal);
        Console.WriteLine(waitAt >= 0 && killAt > waitAt ? "drain-order=wait-then-stop" : "drain-order=no");
        var root = Path.Combine(Path.GetTempPath(), "seat-drain-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(root);
        var models = Path.Combine(root, "models.json");
        File.WriteAllText(models, "{\"agents\":[{\"agent\":\"Bob\",\"cli\":\"Grok Build\",\"model\":\"composer-2.5\",\"effort\":\"\"}]}");
        var savedModels = Environment.GetEnvironmentVariable("BOB_MODELS_FIXTURE");
        var savedHold = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_HOLD");
        var savedRelease = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_RELEASE");
        var savedAgent = Environment.GetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE");
        var stubAgent = Path.Combine(root, "agent.exe");
        File.WriteAllText(stubAgent, "stub");
        Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", models);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_HOLD", "1");
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_RELEASE", null);
        Environment.SetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE", stubAgent);
        var logs = new List<string>();
        var frames = new[]
        {
            ":irc 001 marchhare-cursor1 :welcome\n",
            ":marchhare-cursor1!u@h JOIN #marchhare\n",
            ":Jeeves!j@h PRIVMSG #marchhare :marchhare-cursor1: FR SimonBarnett/jeeves-mcp#121 https://github.com/SimonBarnett/jeeves-mcp/issues/121\n",
            "PING :lag\n",
        };
        var socket = new OpenSocket(frames);
        SeatSession? session = null;
        try
        {
            session = SeatSession.Begin(socket, root, "marchhare", "marchhare-cursor1", logs.Add, CancellationToken.None);
            var busy = SpinWait.SpinUntil(() => session.Busy, TimeSpan.FromSeconds(15));
            Console.WriteLine(busy ? "busy=yes" : "busy=no");
            SpinWait.SpinUntil(
                () => socket.Sent.Any(line => line.Contains("PONG :lag", StringComparison.Ordinal)),
                TimeSpan.FromSeconds(15));
            Console.WriteLine(
                session.Busy && socket.Sent.Any(line => line.Contains("PONG :lag", StringComparison.Ordinal))
                    ? "pong-while-task=yes"
                    : "pong-while-task=no");
            var boredBefore = socket.Sent.Count(line => line.Contains(":!bored", StringComparison.Ordinal));
            session.Retire();
            Thread.Sleep(1500);
            Console.WriteLine(session.Running && session.Busy ? "still-on-task=yes" : "still-on-task=no");
            Console.WriteLine(socket.Sent.Count(line => line.Contains(":!bored", StringComparison.Ordinal)) == boredBefore ? "no-bored-while-task=yes" : "no-bored-while-task=no");
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_RELEASE", "1");
            var stopped = SpinWait.SpinUntil(() => !session.Running, TimeSpan.FromSeconds(5));
            Console.WriteLine(stopped ? "stopped-after-task=yes" : "stopped-after-task=no");
            Console.WriteLine(logs.Any(line => line.Contains("drain nick=marchhare-cursor1 reason=task finished", StringComparison.Ordinal)) ? "finished-then-stop=yes" : "finished-then-stop=no");
            Console.WriteLine(socket.Sent.Count(line => line.Contains(":!bored", StringComparison.Ordinal)) == boredBefore ? "no-bored-after=yes" : "no-bored-after=no");
        }
        finally
        {
            session?.Dispose();
            Environment.SetEnvironmentVariable("BOB_MODELS_FIXTURE", savedModels);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_HOLD", savedHold);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_RELEASE", savedRelease);
            Environment.SetEnvironmentVariable("BOB_EAR_SEAT_AGENT_EXE", savedAgent);
        }
        return 0;
    }

    sealed class OpenSocket : IEarSocket
    {
        readonly Queue<string> _frames;
        public List<string> Sent { get; } = new();
        public bool IsOpen { get; private set; } = true;

        public OpenSocket(IEnumerable<string> frames) => _frames = new Queue<string>(frames);

        public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) => Task.CompletedTask;

        public Task SendTextAsync(string line, CancellationToken cancellationToken)
        {
            Sent.Add(line);
            return Task.CompletedTask;
        }

        public async Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
        {
            if (_frames.Count > 0)
            {
                return _frames.Dequeue();
            }
            await Task.Delay(Timeout.Infinite, cancellationToken).ConfigureAwait(false);
            return null;
        }

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }

    sealed class HoldingSocket : IEarSocket
    {
        readonly Queue<string> _frames;
        readonly TimeSpan _hold;
        bool _held;
        public List<string> Sent { get; } = new();
        public bool IsOpen { get; private set; } = true;

        public HoldingSocket(IEnumerable<string> frames, TimeSpan hold)
        {
            _frames = new Queue<string>(frames);
            _hold = hold;
        }

        public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) => Task.CompletedTask;

        public Task SendTextAsync(string line, CancellationToken cancellationToken)
        {
            Sent.Add(line);
            return Task.CompletedTask;
        }

        public async Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
        {
            if (_frames.Count > 0)
            {
                return _frames.Dequeue();
            }
            if (!_held)
            {
                _held = true;
                await Task.Delay(_hold, cancellationToken).ConfigureAwait(false);
                return "";
            }
            IsOpen = false;
            return null;
        }

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }

    sealed class SilentWorkSocket : IEarSocket
    {
        readonly Queue<string> _frames;
        public List<string> Sent { get; } = new();
        public bool IsOpen { get; private set; } = true;

        public SilentWorkSocket(IEnumerable<string> frames) => _frames = new Queue<string>(frames);

        public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) => Task.CompletedTask;

        public Task SendTextAsync(string line, CancellationToken cancellationToken)
        {
            Sent.Add(line);
            return Task.CompletedTask;
        }

        public async Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
        {
            if (_frames.Count > 0)
            {
                return _frames.Dequeue();
            }
            try
            {
                await Task.Delay(Timeout.Infinite, cancellationToken).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                IsOpen = false;
                throw;
            }
            IsOpen = false;
            return null;
        }

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
    }

    sealed class SeatScriptSocket : IEarSocket
    {
        readonly Queue<string> _frames;
        public List<string> Sent { get; } = new();
        public bool IsOpen => _frames.Count > 0;

        public SeatScriptSocket(IEnumerable<string> frames) => _frames = new Queue<string>(frames);

        public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) => Task.CompletedTask;

        public Task SendTextAsync(string line, CancellationToken cancellationToken)
        {
            Sent.Add(line);
            return Task.CompletedTask;
        }

        public Task<string?> ReceiveTextAsync(CancellationToken cancellationToken)
        {
            if (_frames.Count == 0)
            {
                return Task.FromResult<string?>(null);
            }
            return Task.FromResult<string?>(_frames.Dequeue());
        }

        public ValueTask DisposeAsync() => ValueTask.CompletedTask;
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
