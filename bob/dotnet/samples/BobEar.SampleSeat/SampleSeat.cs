using System.ComponentModel.Composition;
using BobEar.Contracts;

namespace BobEar.SampleSeat;

[Export(typeof(ISeatType))]
[ExportMetadata("SeatType", "sample")]
[ExportMetadata("Syntax", "{machine}-sampleN")]
[ExportMetadata("Help", "Contract sample seat. No sockets.")]
public sealed class SampleSeat : ISeatType
{
    public int GetTarget(IEarHost host) => host.StoredTarget("sample") ?? 0;

    public void SetTarget(IEarHost host, int target) => host.WriteTarget("sample", target);

    public IReadOnlyList<string> LiveNicks(IEarHost host) => host.LiveNicks("sample");

    public void OnFuelEmpty(IEarHost host) => host.WriteTarget("sample", 0);
}
