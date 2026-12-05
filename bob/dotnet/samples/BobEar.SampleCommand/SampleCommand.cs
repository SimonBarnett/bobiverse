using System.ComponentModel.Composition;
using BobEar.Contracts;

namespace BobEar.SampleCommand;

[Export(typeof(IEarCommand))]
[ExportMetadata("CommandName", "sample")]
[ExportMetadata("Syntax", "!sample")]
[ExportMetadata("Help", "Contract sample. No sockets.")]
public sealed class SampleCommand : IEarCommand
{
    public IReadOnlyList<string> Execute(IEarHost host, EarRequest request) => new[] { "ok" };
}
