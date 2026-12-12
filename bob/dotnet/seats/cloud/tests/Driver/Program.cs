using BobEar.Seat.Cloud;

var mode = args.FirstOrDefault() ?? "help";
var outbox = args.ElementAtOrDefault(1) ?? Path.Combine(Path.GetTempPath(), "bob-cloud-outbox-" + Guid.NewGuid().ToString("N") + ".txt");
var repo = "SimonBarnett/bobiverse";
var pr = "https://github.com/SimonBarnett/bobiverse/pull/14438";

if (mode == "help")
{
    Console.WriteLine("modes: monitor done nack meta");
    return 0;
}

if (mode == "meta")
{
    Console.WriteLine("CloudCursorWorker=yes");
    Console.WriteLine("outbox-writer=yes");
    return 0;
}

var worker = new CloudCursorWorker(new CloudSeatOutboxWriter());
worker.StartJob(outbox, "#flamingo", "FR", repo, "14438");

if (mode == "monitor")
{
    _ = worker.OnStreamEvent("status", """{"status":"RUNNING"}""");
    _ = worker.OnStreamEvent("assistant", """{"text":"hello"}""");
    _ = worker.OnStreamEvent("tool_call", """{"name":"shell","status":"started","args":{"token":"sekret"}}""");
    _ = worker.OnStreamEvent("heartbeat", "{}");
    var lines = File.ReadAllLines(outbox);
    Console.WriteLine("lines=" + lines.Length);
    Console.WriteLine("redacted=" + (File.ReadAllText(outbox).Contains("sekret") ? "no" : "yes"));
    Console.WriteLine("cloud=" + (File.ReadAllText(outbox).Contains("cloud:") ? "yes" : "no"));
    return 0;
}

if (mode == "done")
{
    var wire = worker.FinishJob("FINISHED", pr);
    Console.WriteLine(wire ?? "");
    Console.WriteLine("dup=" + (worker.FinishJob("FINISHED", pr) == null ? "suppressed" : "unexpected"));
    return 0;
}

if (mode == "nack")
{
    var wire = worker.FinishJob("FAILED", "");
    Console.WriteLine(wire ?? "");
    return 0;
}

Console.Error.WriteLine("unknown mode " + mode);
return 2;