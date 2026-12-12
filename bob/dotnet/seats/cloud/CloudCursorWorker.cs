using System.ComponentModel.Composition;

namespace BobEar.Seat.Cloud;

/// <summary>Cloud seat MEF worker slice: provider stream to seat outbox (FR #14438). POST path: FR #14436.</summary>
[Export(typeof(CloudCursorWorker))]
public sealed class CloudCursorWorker
{
    readonly CloudSeatOutboxWriter _writer;

    [ImportingConstructor]
    public CloudCursorWorker(CloudSeatOutboxWriter writer)
    {
        _writer = writer;
    }

    public void StartJob(string outboxPath, string shop, string task, string repo, string num) =>
        _writer.BeginJob(outboxPath, shop, task, repo, num);

    public IReadOnlyList<string> OnStreamEvent(string eventName, string dataJson) =>
        _writer.AppendMonitoring(eventName, dataJson);

    public string? FinishJob(string status, string? pullUrl) =>
        _writer.AppendTerminal(status, pullUrl);
}