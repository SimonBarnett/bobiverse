using System.ComponentModel.Composition;
using BobEar.Contracts;

namespace BobEar.Seat.Copilot;

public sealed record CopilotStart(string Executable, string Workspace, bool FuelKnown, bool ModelReady);

[PartCreationPolicy(CreationPolicy.NonShared)]
[Export(typeof(ISeatType))]
[ExportMetadata("SeatType", "copilot")]
[ExportMetadata("Syntax", "{machine}-copilotNN")]
[ExportMetadata("Help", "The ear maintains the copilot seat. Preflight runs before the model starts. Empty copilot fuel sets the copilot target to 0.")]
public sealed class CopilotSeat : ISeatType
{
    public const string Identity = "interactive-user";

    public int GetTarget(IEarHost host) => host.StoredTarget("copilot") ?? 0;

    public void SetTarget(IEarHost host, int target) => host.WriteTarget("copilot", target);

    public IReadOnlyList<string> LiveNicks(IEarHost host) => host.LiveNicks("copilot");

    public void OnFuelEmpty(IEarHost host) => host.WriteTarget("copilot", 0);

    public SeatPreflight Preflight(IEarHost host, CopilotStart start)
    {
        if (!start.FuelKnown || host.CopilotPoolWord() == "Not Available")
        {
            return new SeatPreflight(false, "copilot fuel is empty (pool not available); seat target set to 0");
        }
        if (string.IsNullOrWhiteSpace(start.Executable) || string.IsNullOrWhiteSpace(start.Workspace) || !start.ModelReady)
        {
            return new SeatPreflight(false, "copilot preflight failed, so the model was not started");
        }
        return new SeatPreflight(true, "");
    }
}

public sealed record SeatPreflight(bool Ok, string Sentence);
