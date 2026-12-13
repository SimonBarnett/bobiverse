using Jeeves.Contracts;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

namespace Jeeves.Host;

public static class Program
{
    public static int Main(string[] args)
    {
        if (args.Length > 0 && args[0] == "--self-check")
        {
            return SelfCheck(args.Skip(1).ToArray());
        }
        var mode = ChairBoot.ModeGate(args);
        if (mode is int code)
        {
            ChairBoot.Exit(code);
            return code;
        }
        var hostGate = ChairBoot.HostGate();
        if (hostGate is int hostCode)
        {
            ChairBoot.Exit(hostCode);
            return hostCode;
        }
        var mutex = ChairBoot.MutexGate();
        if (mutex is int mutexCode)
        {
            ChairBoot.Exit(mutexCode);
            return mutexCode;
        }
        var settings = Path.Combine(AppContext.BaseDirectory, "appliance-settings.json");
        ChairBoot.ApplyAppliance(settings);
        var irc = new IrcSession();
        var url = Environment.GetEnvironmentVariable("JEEVES_IRC_URL");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = IrcLink.DefaultUrl;
        }
        if (!irc.TryOpen(url))
        {
            Console.Error.WriteLine(irc.TransportRefusal);
            ChairBoot.Exit(6);
            return 6;
        }
        using var callback = ChairBoot.BindCallback();
        var builder = Microsoft.Extensions.Hosting.Host.CreateApplicationBuilder(args);
        builder.Services.AddWindowsService(o => o.ServiceName = "ircJeeves");
        builder.Services.AddHostedService<ChairWorker>();
        builder.Build().Run();
        return 0;
    }

    static int SelfCheck(string[] args)
    {
        var name = args.Length == 0 ? "" : args[0];
        switch (name)
        {
            case "bare-argv":
                Console.WriteLine(ChairBoot.ModeGate(Array.Empty<string>()) == 2 ? "exit 2" : "fail");
                return 0;
            case "host-pin":
                ChairBoot.MachineName = () => args.ElementAtOrDefault(1) ?? "redqueen";
                Environment.SetEnvironmentVariable("JEEVES_CHAIR_HOST", args.ElementAtOrDefault(2) ?? "walrus");
                var gate = ChairBoot.HostGate();
                Console.WriteLine(gate is null ? "allowed" : $"exit {gate}");
                return 0;
            case "nick-taken":
                var nick = new IrcSession();
                nick.TryOpen("wss://irc.example:443/");
                nick.OnNickTaken();
                Console.WriteLine(nick.State);
                Console.WriteLine(nick.State.Contains('`') ? "suffixed" : "no-suffix");
                return 0;
            case "reader-1":
                var s1 = new IrcSession();
                s1.TryOpen("wss://irc.example:443/");
                s1.OnReaderStale(1);
                Console.WriteLine(s1.State);
                Console.WriteLine(s1.SocketOpen ? "socket-open" : "socket-closed");
                Console.WriteLine("reconnects=" + s1.Reconnects);
                return 0;
            case "reader-2":
                var s2 = new IrcSession();
                s2.TryOpen("wss://irc.example:443/");
                s2.JoinShops();
                s2.OnReaderStale(2);
                Console.WriteLine(s2.State);
                Console.WriteLine(s2.Joined ? "joined" : "not-joined");
                Console.WriteLine("reconnects=" + s2.Reconnects);
                return 0;
            case "transport":
                foreach (var url in new[] { "irc://irc.example:6667/", "ircs://irc.example:6697/", "wss://irc.example:6697/", "wss://irc.example:443/" })
                {
                    var why = IrcSession.RefuseTransport(url);
                    Console.WriteLine(why is null ? "ok " + url : "refuse " + url);
                }
                return 0;
            case "appliance":
                var dir = Path.Combine(Path.GetTempPath(), "jeeves-appliance-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(dir);
                Environment.SetEnvironmentVariable("JEEVES_KEEP", "from-env");
                Environment.SetEnvironmentVariable("JEEVES_FILE_ONLY", null);
                File.WriteAllText(Path.Combine(dir, "appliance-settings.json"), "{\"JEEVES_KEEP\":\"from-file\",\"JEEVES_FILE_ONLY\":\"from-file\"}");
                var prev = Directory.GetCurrentDirectory();
                Directory.SetCurrentDirectory(dir);
                ChairBoot.ApplyAppliance(Path.Combine(dir, "appliance-settings.json"));
                Directory.SetCurrentDirectory(prev);
                Console.WriteLine(Environment.GetEnvironmentVariable("JEEVES_KEEP"));
                Console.WriteLine(Environment.GetEnvironmentVariable("JEEVES_FILE_ONLY"));
                return 0;
            case "catalog":
                var commandsDir = args.ElementAtOrDefault(1) ?? "";
                var parts = CommandCatalog.Load(commandsDir);
                var api = new HostApi { Commands = parts, Roster = new StubRoster() };
                Console.WriteLine("parts=" + parts.Count);
                if (parts.Count == 0)
                {
                    return 1;
                }
                var reply = parts[0].Execute(api, new CommandRequest("fixture", "", "ping", "#shop", false, "walrus"));
                Console.WriteLine(string.Join(" | ", reply));
                Console.WriteLine(api.Roster.Refresh());
                return 0;
            case "failure":
                var failApi = new HostApi();
                FailurePath.CommandThrew(failApi, new InvalidOperationException("boom"));
                FailurePath.CommandThrew(failApi, new InvalidOperationException("boom"));
                FailurePath.ServiceStop(failApi, ircUp: false);
                FailurePath.ServiceFault(failApi, "reader", new IOException("stale"), ircUp: true);
                Console.WriteLine("logs=" + failApi.Logs.Count);
                Console.WriteLine("intakes=" + string.Join(",", failApi.Intakes));
                Console.WriteLine("announces=" + failApi.Announcements.Count);
                return 0;
            case "join-hold":
                var q = new StubQueue { Joined = false };
                Console.WriteLine(q.Joined ? "offered" : "held");
                q.Joined = true;
                Console.WriteLine(q.Joined ? "ready" : "held");
                return 0;
            case "runtime":
                var loaded = EngineCatalog.Load(args.ElementAtOrDefault(1) ?? "");
                Console.WriteLine(ChairRuntime.Summary(0, loaded));
                return loaded.Queue is null ? 1 : 0;
            case "irc-plan":
                Console.WriteLine(IrcLink.DefaultUrl);
                Console.WriteLine(IrcSession.RefuseTransport(IrcLink.DefaultUrl) is null ? "url-ok" : "url-refuse");
                foreach (var line in IrcLink.RegistrationLines("Jeeves"))
                {
                    Console.WriteLine(line);
                }
                Console.WriteLine(IrcLink.Reply("PING :x") ?? "");
                Console.WriteLine(IrcLink.Classify(":irc.example 433 * Jeeves :Nickname is already in use"));
                Console.WriteLine(IrcLink.Classify(":irc.example 001 Jeeves :Welcome"));
                var joined = IrcLink.ChannelsFromRegistry("{\"channels\":[\"#bobiverse\",\"#walrus\"]}");
                Console.WriteLine(string.Join(",", joined));
                foreach (var line in OperCred.OpLines(true, joined, "Jeeves"))
                {
                    Console.WriteLine(line);
                }
                return 0;
            case "self-op":
                var mine = new SelfOps("Jeeves");
                foreach (var irc in new[]
                {
                    ":irc 353 Jeeves = #bobiverse :@Jeeves simon",
                    ":irc 366 Jeeves #bobiverse :End of /NAMES list",
                    ":irc 353 Jeeves = #walrus :simon Jeeves",
                    ":irc 366 Jeeves #walrus :End of /NAMES list",
                })
                {
                    mine.Apply(irc);
                }
                Console.WriteLine(mine.Holds("#bobiverse") ? "skip #bobiverse" : "need #bobiverse");
                var granted = mine.Grants(new[] { "#bobiverse", "#walrus", "#flamingo" }, true);
                foreach (var line in granted)
                {
                    Console.WriteLine(line);
                }
                Console.WriteLine("again=" + mine.Grants(new[] { "#bobiverse", "#walrus", "#flamingo" }, true).Count);
                return 0;
            case "help-reply":
                var ops = new FleetOps();
                ops.Apply(":irc 353 Jeeves = #bobiverse :@simon %half +voice");
                ops.Apply(":irc 366 Jeeves #bobiverse :End of /NAMES list");
                var helpApi = new HostApi { Commands = new[] { new PlanHelp() }, Utc = DateTime.UnixEpoch };
                foreach (var line in IrcLink.Whisper(helpApi, ":simon!a@b PRIVMSG #bobiverse :!help", "Jeeves", ops.IsOp))
                {
                    Console.WriteLine(line);
                }
                foreach (var line in IrcLink.Whisper(helpApi, ":half!a@b PRIVMSG Jeeves :!help", "Jeeves", ops.IsOp))
                {
                    Console.WriteLine(line);
                }
                foreach (var line in IrcLink.Whisper(helpApi, ":voice!a@b PRIVMSG #bobiverse :!help", "Jeeves", ops.IsOp))
                {
                    Console.WriteLine(line);
                }
                var shop = IrcLink.Whisper(helpApi, ":simon!a@b PRIVMSG #flamingo :!help", "Jeeves", ops.IsOp);
                var own = IrcLink.Whisper(helpApi, ":Jeeves!a@b PRIVMSG #bobiverse :!help", "Jeeves", ops.IsOp);
                Console.WriteLine("shop=" + shop.Count);
                Console.WriteLine("own=" + own.Count);
                return 0;
            case "bored-reply":
                var boredApi = new HostApi { Commands = new IJeevesCommand[] { new PlanShop() }, Queue = new StubQueue() };
                foreach (var line in IrcLink.Whisper(boredApi, ":marchhare-cursor1!a@b PRIVMSG #marchhare :!bored", "Jeeves", _ => false))
                {
                    Console.WriteLine(line);
                }
                var helpShop = IrcLink.Whisper(boredApi, ":marchhare-cursor1!a@b PRIVMSG #marchhare :!help", "Jeeves", _ => false);
                Console.WriteLine("help-shop=" + helpShop.Count);
                var doneShop = IrcLink.Whisper(boredApi, ":marchhare-cursor1!a@b PRIVMSG #marchhare :DONE MRB SimonBarnett/jeeves-mcp#122 https://github.com/SimonBarnett/jeeves-mcp/pull/122", "Jeeves", _ => false);
                Console.WriteLine("done-shop=" + doneShop.Count);
                var boredDir = Path.Combine(Path.GetTempPath(), "jeeves-bored-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(boredDir);
                File.WriteAllText(Path.Combine(boredDir, "queue.json"), "{\"unaccepted\":[{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#2\"},{\"repo\":\"SimonBarnett/other\",\"task\":\"MRB\",\"id\":\"#1\"},{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"MRB\",\"id\":\"#9\"}]}");
                File.WriteAllText(Path.Combine(boredDir, "focus.json"), "{\"strict\":true,\"repos\":{\"SimonBarnett/bobiverse\":{\"priority\":1}}}");
                Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", Path.Combine(boredDir, "queue.json"));
                Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", Path.Combine(boredDir, "focus.json"));
                var picked = StatusFacts.NextUnaccepted();
                Console.WriteLine("disk=" + (picked is null ? "" : picked.Kind + " " + picked.Repo + "#" + picked.Number));
                Console.WriteLine(StatusFacts.NoteDone("MRB", "SimonBarnett/bobiverse", 9, "MERGED") ? "noted" : "miss");
                var after = StatusFacts.NextUnaccepted();
                Console.WriteLine("after=" + (after is null ? "" : after.Kind + " " + after.Repo + "#" + after.Number));
                File.WriteAllText(Path.Combine(boredDir, "work.json"), "{\"work\":[{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"issue_id\":\"#13160\",\"title\":\"Digest: live digest websocket\"},{\"repo\":\"SimonBarnett/priority-mcp\",\"task\":\"FR\",\"issue_id\":\"#875\"},{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"issue_id\":\"#3\"}]}");
                Environment.SetEnvironmentVariable("JEEVES_WORK_FILE", Path.Combine(boredDir, "work.json"));
                var fed = StatusFacts.NextFromWork();
                Console.WriteLine("feed=" + (fed is null ? "" : fed.Kind + " " + fed.Repo + "#" + fed.Number));
                if (fed is not null)
                {
                    StatusFacts.HoldOffer(fed.Repo, fed.Kind, fed.Number, "marchhare-cursor1");
                }
                var again = StatusFacts.NextFromWork();
                Console.WriteLine("again=" + (again is null ? "" : again.Kind + " " + again.Repo + "#" + again.Number));
                if (fed is not null)
                {
                    StatusFacts.KeepIssued(fed.Repo, fed.Kind, fed.Number, "giveup");
                }
                var still = StatusFacts.NextFromWork();
                Console.WriteLine("giveup-still=" + (still is null ? "" : still.Kind + " " + still.Repo + "#" + still.Number));
                StatusFacts.ReleaseOffer("SimonBarnett/bobiverse", "FR", 3);
                StatusFacts.HoldOffer("SimonBarnett/bobiverse", "FR", 3, "marchhare-cursor1");
                StatusFacts.NotePending("marchhare-cursor1", "SimonBarnett/bobiverse", "FR", 3);
                var quitPinned = StatusFacts.NextFromWork();
                Console.WriteLine("quit-pinned=" + (quitPinned is null ? "" : quitPinned.Kind + " " + quitPinned.Repo + "#" + quitPinned.Number));
                Console.WriteLine("quit-release=" + (StatusFacts.DropPending("marchhare-cursor1") ? "true" : "false"));
                var quitAfterRelease = StatusFacts.NextFromWork();
                Console.WriteLine("quit-after-release=" + (quitAfterRelease is null ? "" : quitAfterRelease.Kind + " " + quitAfterRelease.Repo + "#" + quitAfterRelease.Number));
                var members = new ShopMembers();
                members.Apply(":marchhare-cursor1!a@b JOIN #marchhare");
                members.Apply(":marchhare-cursor1!a@b QUIT :connection closed");
                IrcLink.Shop = members;
                var absent = IrcLink.Whisper(boredApi, ":marchhare-cursor1!a@b PRIVMSG #marchhare :!bored", "Jeeves", _ => false);
                Console.WriteLine("absent=" + absent.Count);
                IrcLink.Shop = null;
                Console.WriteLine(StatusFacts.NoteDone("FR", "SimonBarnett/bobiverse", 2, "NACK") ? "nack-noted" : "nack-skip");
                var nackLeft = StatusFacts.NextUnaccepted();
                Console.WriteLine("nack-left=" + (nackLeft is null ? "" : nackLeft.Kind + " " + nackLeft.Repo + "#" + nackLeft.Number));
                return 0;
            case "premature-done-open-pr":
                var pdDir = Path.Combine(Path.GetTempPath(), "jeeves-pdop-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(pdDir);
                File.WriteAllText(
                    Path.Combine(pdDir, "queue.json"),
                    "{\"unaccepted\":["
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"MRB\",\"id\":\"#14013\",\"state\":\"open\",\"url\":\"https://github.com/SimonBarnett/bobiverse/pull/14013\"}"
                    + "],\"done\":[]}");
                Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", Path.Combine(pdDir, "queue.json"));
                File.WriteAllText(Path.Combine(pdDir, "work.json"), "{\"work\":[]}");
                Environment.SetEnvironmentVariable("JEEVES_WORK_FILE", Path.Combine(pdDir, "work.json"));
                File.WriteAllText(Path.Combine(pdDir, "focus.json"), "{\"strict\":false,\"repos\":{}}");
                Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", Path.Combine(pdDir, "focus.json"));
                var openMrb = StatusFacts.NextUnaccepted();
                Console.WriteLine("open-mrb=" + (openMrb is null ? "" : openMrb.Kind + "#" + openMrb.Number));
                Console.WriteLine(StatusFacts.NoteDone("MRB", "SimonBarnett/bobiverse", 14013) ? "premature-noted" : "premature-blocked");
                var stillOpen = StatusFacts.NextUnaccepted();
                Console.WriteLine("still-open=" + (stillOpen is null ? "" : stillOpen.Kind + "#" + stillOpen.Number));
                return 0;
            case "bored-reoffer-own":
                var reDir = Path.Combine(Path.GetTempPath(), "jeeves-reoffer-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(reDir);
                File.WriteAllText(
                    Path.Combine(reDir, "queue.json"),
                    "{\"unaccepted\":["
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#12193\",\"offered_to\":\"marchhare-cursor1\"},"
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#2\"},"
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"MRB\",\"id\":\"#13742\",\"offered_to\":\"flamingo-cursor2\"},"
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#13411\",\"title\":\"Digest: child\"}"
                    + "]}");
                File.WriteAllText(Path.Combine(reDir, "work.json"), "{\"work\":[]}");
                Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", Path.Combine(reDir, "queue.json"));
                Environment.SetEnvironmentVariable("JEEVES_WORK_FILE", Path.Combine(reDir, "work.json"));
                Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", Path.Combine(reDir, "focus.json"));
                File.WriteAllText(Path.Combine(reDir, "focus.json"), "{\"strict\":false,\"repos\":{}}");
                var diskQ = StatusFacts.WithDiskCounts(new StubQueue());
                var mh = diskQ.OfferBored(new SeatView("marchhare-cursor1", "marchhare", "idle", true, false, ""));
                Console.WriteLine("own-mh=" + (mh.Row is null ? "" : mh.Row.Kind + "#" + mh.Row.Number));
                var fl = diskQ.OfferBored(new SeatView("flamingo-cursor2", "flamingo", "idle", true, false, ""));
                Console.WriteLine("own-fl=" + (fl.Row is null ? "" : fl.Row.Kind + "#" + fl.Row.Number));
                var fresh = diskQ.OfferBored(new SeatView("flamingo-cursor3", "flamingo", "idle", true, false, ""));
                Console.WriteLine("fresh=" + (fresh.Row is null ? "" : fresh.Row.Kind + "#" + fresh.Row.Number));
                return 0;
            case "bored-one-seat":
                var oneDir = Path.Combine(Path.GetTempPath(), "jeeves-one-seat-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(oneDir);
                File.WriteAllText(
                    Path.Combine(oneDir, "work.json"),
                    "{\"work\":["
                    + "{\"repo\":\"SimonBarnett/hours-mcp\",\"task\":\"MRB\",\"issue_id\":\"#2\"},"
                    + "{\"repo\":\"SimonBarnett/hours-mcp\",\"task\":\"MRB\",\"issue_id\":\"#65\"}"
                    + "]}");
                File.WriteAllText(Path.Combine(oneDir, "queue.json"), "{\"unaccepted\":[],\"done\":[]}");
                File.WriteAllText(Path.Combine(oneDir, "focus.json"), "{\"strict\":false,\"repos\":{}}");
                Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", Path.Combine(oneDir, "queue.json"));
                Environment.SetEnvironmentVariable("JEEVES_WORK_FILE", Path.Combine(oneDir, "work.json"));
                Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", Path.Combine(oneDir, "focus.json"));
                var oneQ = StatusFacts.WithDiskCounts(new StubQueue());
                var first = oneQ.OfferBored(new SeatView("redqueen-cursor1", "redqueen", "idle", true, false, ""));
                var second = oneQ.OfferBored(new SeatView("redqueen-cursor2", "redqueen", "idle", true, false, ""));
                Console.WriteLine("first=" + (first.Row is null ? "" : first.Row.Kind + "#" + first.Row.Number));
                Console.WriteLine("second=" + (second.Row is null ? "" : second.Row.Kind + "#" + second.Row.Number));
                var fbDir = Path.Combine(Path.GetTempPath(), "jeeves-one-seat-fb-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(fbDir);
                File.WriteAllText(Path.Combine(fbDir, "work.json"), "{\"work\":[]}");
                File.WriteAllText(
                    Path.Combine(fbDir, "queue.json"),
                    "{\"unaccepted\":["
                    + "{\"repo\":\"SimonBarnett/hours-mcp-fb\",\"task\":\"MRB\",\"id\":\"#2\"},"
                    + "{\"repo\":\"SimonBarnett/hours-mcp-fb\",\"task\":\"MRB\",\"id\":\"#65\"}"
                    + "],\"done\":[]}");
                File.WriteAllText(Path.Combine(fbDir, "focus.json"), "{\"strict\":false,\"repos\":{}}");
                Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", Path.Combine(fbDir, "queue.json"));
                Environment.SetEnvironmentVariable("JEEVES_WORK_FILE", Path.Combine(fbDir, "work.json"));
                Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", Path.Combine(fbDir, "focus.json"));
                var fbQ = StatusFacts.WithDiskCounts(new StubQueue());
                var fbFirst = fbQ.OfferBored(new SeatView("marchhare-cursor1", "marchhare", "idle", true, false, ""));
                File.WriteAllText(
                    Path.Combine(fbDir, "queue.json"),
                    "{\"unaccepted\":["
                    + "{\"repo\":\"SimonBarnett/hours-mcp-fb\",\"task\":\"MRB\",\"id\":\"#2\"},"
                    + "{\"repo\":\"SimonBarnett/hours-mcp-fb\",\"task\":\"MRB\",\"id\":\"#65\"}"
                    + "],\"done\":[]}");
                var fbSecond = fbQ.OfferBored(new SeatView("marchhare-cursor2", "marchhare", "idle", true, false, ""));
                Console.WriteLine("fallback-first=" + (fbFirst.Row is null ? "" : fbFirst.Row.Kind + "#" + fbFirst.Row.Number));
                Console.WriteLine("fallback-second=" + (fbSecond.Row is null ? "" : fbSecond.Row.Kind + "#" + fbSecond.Row.Number));
                var workOk = first.Row is not null && second.Row is not null && first.Row.Number != second.Row.Number;
                var fbOk = fbFirst.Row is not null && fbSecond.Row is not null && fbFirst.Row.Number != fbSecond.Row.Number;
                return workOk && fbOk ? 0 : 1;
            case "bored-stale-pin":
                var pinDir = Path.Combine(Path.GetTempPath(), "jeeves-stale-pin-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(pinDir);
                File.WriteAllText(
                    Path.Combine(pinDir, "queue.json"),
                    "{\"unaccepted\":["
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#13763\",\"title\":\"Digest: gated\",\"labels\":[\"fr-digest\",\"hold\"]},"
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"MRB\",\"id\":\"#14010\",\"mergeable_state\":\"clean\"}"
                    + "],\"done\":[]}");
                File.WriteAllText(
                    Path.Combine(pinDir, "offer-pins.json"),
                    "[\"SimonBarnett/bobiverse|MRB|14010\"]");
                File.WriteAllText(Path.Combine(pinDir, "work.json"), "{\"work\":[]}");
                File.WriteAllText(Path.Combine(pinDir, "focus.json"), "{\"strict\":false,\"repos\":{}}");
                Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", Path.Combine(pinDir, "queue.json"));
                Environment.SetEnvironmentVariable("JEEVES_WORK_FILE", Path.Combine(pinDir, "work.json"));
                Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", Path.Combine(pinDir, "focus.json"));
                var staleQ = StatusFacts.WithDiskCounts(new StubQueue());
                var stale = staleQ.OfferBored(new SeatView("marchhare-cursor1", "marchhare", "idle", true, false, ""));
                Console.WriteLine("stale-mrb=" + (stale.Row is null ? "" : stale.Row.Kind + "#" + stale.Row.Number));
                File.WriteAllText(
                    Path.Combine(pinDir, "queue.json"),
                    "{\"unaccepted\":[{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#99\"}],\"done\":[]}");
                StatusFacts.HoldOffer("SimonBarnett/bobiverse", "FR", 99, "marchhare-cursor1");
                StatusFacts.NoteDone("FR", "SimonBarnett/bobiverse", 99, "CLOSED");
                StatusFacts.KeepIssued("SimonBarnett/bobiverse", "FR", 99, "marchhare-cursor1");
                var pinAfter = File.ReadAllText(Path.Combine(pinDir, "offer-pins.json"));
                Console.WriteLine("done-pin=" + (pinAfter.Contains("|99", StringComparison.Ordinal) ? "held" : "clear"));
                return 0;
            case "bored-already-finished":
                var afDir = Path.Combine(Path.GetTempPath(), "jeeves-af-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(afDir);
                File.WriteAllText(
                    Path.Combine(afDir, "queue.json"),
                    "{\"unaccepted\":["
                    + "{\"repo\":\"SimonBarnett/hours-mcp\",\"task\":\"MRB\",\"id\":\"#67\",\"offered_to\":\"marchhare-cursor1\"},"
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"id\":\"#2\"}"
                    + "],\"done\":[]}");
                File.WriteAllText(
                    Path.Combine(afDir, "work.json"),
                    "{\"work\":["
                    + "{\"repo\":\"SimonBarnett/hours-mcp\",\"task\":\"MRB\",\"issue_id\":\"#67\"},"
                    + "{\"repo\":\"SimonBarnett/bobiverse\",\"task\":\"FR\",\"issue_id\":\"#3\"}"
                    + "]}");
                File.WriteAllText(Path.Combine(afDir, "focus.json"), "{\"strict\":false,\"repos\":{}}");
                Environment.SetEnvironmentVariable("JEEVES_QUEUE_FILE", Path.Combine(afDir, "queue.json"));
                Environment.SetEnvironmentVariable("JEEVES_WORK_FILE", Path.Combine(afDir, "work.json"));
                Environment.SetEnvironmentVariable("JEEVES_FOCUS_FILE", Path.Combine(afDir, "focus.json"));
                var afQ = StatusFacts.WithDiskCounts(new StubQueue());
                var mhSeat = new SeatView("marchhare-cursor1", "marchhare", "idle", true, false, "");
                afQ.Finish(
                    mhSeat,
                    "NACK",
                    "MRB",
                    "SimonBarnett/hours-mcp",
                    67,
                    "reason=already finished SimonBarnett/hours-mcp#67");
                var queueAfter = File.ReadAllText(Path.Combine(afDir, "queue.json"));
                Console.WriteLine("pin-clear=" + (queueAfter.Contains("marchhare-cursor1", StringComparison.Ordinal) ? "held" : "clear"));
                var mhNext = afQ.OfferBored(mhSeat);
                Console.WriteLine("mh-next=" + (mhNext.Row is null ? "" : mhNext.Row.Kind + "#" + mhNext.Row.Number + "@" + mhNext.Row.Repo));
                var flNext = afQ.OfferBored(new SeatView("flamingo-cursor1", "flamingo", "idle", true, false, ""));
                Console.WriteLine("fl-mrb=" + (flNext.Row is null ? "" : flNext.Row.Kind + "#" + flNext.Row.Number));
                var mhAgain = afQ.OfferBored(mhSeat);
                Console.WriteLine("mh-again=" + (mhAgain.Row is null ? "" : mhAgain.Row.Kind + "#" + mhAgain.Row.Number));
                if (mhNext.Row is null || mhNext.Row.Number == 67)
                {
                    return 1;
                }
                if (flNext.Row is null || flNext.Row.Number != 67)
                {
                    return 1;
                }
                if (mhAgain.Row is not null && mhAgain.Row.Number == 67)
                {
                    return 1;
                }
                return 0;
            case "note-done":
                if (!int.TryParse(args.ElementAtOrDefault(3), out var doneNumber))
                {
                    return 2;
                }
                Console.WriteLine(StatusFacts.NoteDone(args.ElementAtOrDefault(1) ?? "", args.ElementAtOrDefault(2) ?? "", doneNumber) ? "noted" : "miss");
                return 0;
            case "ping-reply":
                var pingApi = new HostApi { Commands = new IJeevesCommand[] { new PlanPing() } };
                foreach (var line in IrcLink.Whisper(pingApi, ":op!a@b PRIVMSG #bobiverse :ping", "Jeeves", _ => true))
                {
                    Console.WriteLine(line);
                }
                foreach (var line in IrcLink.Whisper(pingApi, ":op!a@b PRIVMSG Jeeves :!ping", "Jeeves", _ => true))
                {
                    Console.WriteLine(line);
                }
                foreach (var line in IrcLink.Whisper(pingApi, ":voice!a@b PRIVMSG #bobiverse :ping", "Jeeves", _ => false))
                {
                    Console.WriteLine(line);
                }
                var pingShop = IrcLink.Whisper(pingApi, ":simon!a@b PRIVMSG #flamingo :ping", "Jeeves", _ => true);
                Console.WriteLine("shop=" + pingShop.Count);
                return 0;
            case "join-priv":
                var priv = new JoinPrivSession("Jeeves", new[] { "flamingo", "walrus" }, new[] { "simon" });
                foreach (var irc in new[]
                {
                    ":bob-flamingo!a@b JOIN #flamingo",
                    ":bob-flamingo!a@b JOIN #bobiverse",
                    ":bob-flamingo!a@b JOIN #wonderland",
                    ":bob-nope!a@b JOIN #nope",
                    ":bob-flamingo_console!a@b JOIN #flamingo",
                    ":simon!a@b JOIN #bobiverse",
                    ":irc 330 Jeeves simon simon :is logged in as",
                    ":irc 353 Jeeves = #walrus :bob-walrus @Jeeves",
                })
                {
                    foreach (var line in priv.OnLine(irc, true))
                    {
                        Console.WriteLine(line);
                    }
                }
                var already = new JoinPrivSession("Jeeves", new[] { "flamingo" }, new[] { "simon" });
                var alreadySent = 0;
                foreach (var irc in new[]
                {
                    ":irc 353 Jeeves = #bobiverse :~simon",
                    ":irc 353 Jeeves = #redqueen :@simon",
                    ":irc 353 Jeeves = #wonderland :@bob-flamingo",
                    ":irc 330 Jeeves simon simon :is logged in as",
                })
                {
                    foreach (var line in already.OnLine(irc, true))
                    {
                        if (line.StartsWith("SAMODE ", StringComparison.Ordinal))
                        {
                            alreadySent++;
                        }
                    }
                }
                Console.WriteLine("already-op-samode=" + alreadySent);
                return 0;
            case "status-facts":
                var counts = StatusFacts.ParseQueue("{\"unaccepted\":[{},{}],\"accepted\":[{}]}");
                Console.WriteLine("unaccepted=" + counts.Unaccepted + " accepted=" + counts.Accepted);
                var when = DateTimeOffset.FromUnixTimeSeconds(1090).UtcDateTime;
                Console.WriteLine("roster_age=" + StatusFacts.ParseRosterAge("{\"refreshed_ts\":1000}", when));
                var statusApi = new HostApi
                {
                    Commands = new IJeevesCommand[] { new ProbeStatus() },
                    Version = "1.0.8",
                    Started = DateTime.UtcNow.AddSeconds(-42),
                };
                foreach (var line in IrcLink.Whisper(statusApi, ":simon!u@h PRIVMSG #bobiverse :!status", "Jeeves", _ => true))
                {
                    Console.WriteLine(line);
                }
                return 0;
            case "status-live":
                var liveQueue = StatusFacts.ReadQueue();
                Console.WriteLine(liveQueue is { } hit
                    ? "unaccepted=" + hit.Unaccepted + " accepted=" + hit.Accepted
                    : "queue=missing");
                Console.WriteLine("version=" + StatusFacts.ReadVersion());
                Console.WriteLine("roster_age=" + (StatusFacts.ReadRosterAge(DateTime.UtcNow)?.ToString() ?? "n/a"));
                return 0;
            default:
                Console.Error.WriteLine("unknown self-check");
                return 1;
        }
    }
}

public sealed class ChairWorker : BackgroundService
{
    readonly IHostApplicationLifetime _lifetime;
    HostApi? _api;

    public ChairWorker(IHostApplicationLifetime lifetime)
    {
        _lifetime = lifetime;
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        IDisposable? onStop = null;
        try
        {
            _api = ChairRuntime.Compose();
            if (ChairBoot.CallbackBindError is Exception bindEx)
            {
                FailurePath.ServiceFault(_api, "webhook", bindEx, ircUp: false);
            }
            onStop = _lifetime.ApplicationStopping.Register(() =>
            {
                if (_api is { } api)
                {
                    FailurePath.ServiceStop(api, IrcLink.IrcAnnounceReady);
                }
            });
            Console.WriteLine("loaded " + _api.CatalogPath);
            await IrcLink.RunAsync(_api, stoppingToken);
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            throw;
        }
        catch (Exception ex)
        {
            if (_api is { } api)
            {
                FailurePath.ServiceFault(api, "worker", ex, IrcLink.IrcAnnounceReady);
            }
            throw;
        }
        finally
        {
            onStop?.Dispose();
        }
    }
}
