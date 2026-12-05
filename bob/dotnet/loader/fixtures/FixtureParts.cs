using System.ComponentModel.Composition;
using BobEar.Contracts;

namespace BobEar.FixtureParts;

[Export(typeof(IEarCommand))]
[ExportMetadata("CommandName", "lazy")]
[ExportMetadata("Syntax", "!lazy")]
[ExportMetadata("Help", "Constructed on first use.")]
public sealed class LazyCommand : IEarCommand
{
    public LazyCommand()
    {
        var path = Environment.GetEnvironmentVariable("BOB_EAR_LAZY_MARK");
        if (!string.IsNullOrEmpty(path))
        {
            File.WriteAllText(path, "ctor");
        }
    }

    public IReadOnlyList<string> Execute(IEarHost host, EarRequest request) => new[] { "ran" };
}

[Export(typeof(IEarCommand))]
[ExportMetadata("CommandName", "blank")]
[ExportMetadata("Syntax", "")]
[ExportMetadata("Help", "")]
public sealed class BlankCommand : IEarCommand
{
    public IReadOnlyList<string> Execute(IEarHost host, EarRequest request) => new[] { "no" };
}

[Export(typeof(IEarCommand))]
[ExportMetadata("CommandName", "bored")]
[ExportMetadata("Syntax", "!bored")]
[ExportMetadata("Help", "not a command")]
public sealed class BoredCommand : IEarCommand
{
    public IReadOnlyList<string> Execute(IEarHost host, EarRequest request) => new[] { "no" };
}

[Export(typeof(ISeatType))]
[ExportMetadata("SeatType", "sample")]
[ExportMetadata("Syntax", "{machine}-sampleN")]
[ExportMetadata("Help", "sample seat")]
public sealed class SampleSeat : ISeatType
{
    public int GetTarget(IEarHost host) => 0;
    public void SetTarget(IEarHost host, int target) { }
    public IReadOnlyList<string> LiveNicks(IEarHost host) => Array.Empty<string>();
    public void OnFuelEmpty(IEarHost host) { }
}
