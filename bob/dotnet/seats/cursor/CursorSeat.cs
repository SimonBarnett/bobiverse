using System.ComponentModel.Composition;
using BobEar.Contracts;

namespace BobEar.Seat.Cursor;

public sealed record CursorStart(string AgentPath, bool ModelListEmpty, bool SignatureOk, string Workspace, bool SkillDagReachable, int ElapsedSeconds);

[PartCreationPolicy(CreationPolicy.NonShared)]
[Export(typeof(ISeatType))]
[ExportMetadata("SeatType", "cursor")]
[ExportMetadata("Syntax", "{machine}-cursorNN")]
[ExportMetadata("Help", "The ear maintains the cursor seat. Preflight runs before the model starts. Empty cursor fuel sets the cursor target to 0.")]
public sealed class CursorSeat : ISeatType
{
    public const string Identity = "interactive-user";

    public int GetTarget(IEarHost host) => host.StoredTarget("cursor") ?? 2;

    public void SetTarget(IEarHost host, int target) => host.WriteTarget("cursor", target);

    public IReadOnlyList<string> LiveNicks(IEarHost host) =>
        host.LiveNicks("cursor").Where(nick => !nick.Contains("-cloud", StringComparison.OrdinalIgnoreCase)).ToList();

    public void OnFuelEmpty(IEarHost host) => host.WriteTarget("cursor", 0);

    public SeatPreflight Preflight(IEarHost host, CursorStart start)
    {
        if (string.IsNullOrWhiteSpace(start.AgentPath))
        {
            return new SeatPreflight(false, "cursor agent exited 1 after " + start.ElapsedSeconds + "s: launch-cursor reported CommandNotFoundException for agent.cmd");
        }
        if (string.IsNullOrWhiteSpace(start.Workspace))
        {
            return new SeatPreflight(false, "workspace path was empty, so cursor was not started");
        }
        if (start.ModelListEmpty)
        {
            return new SeatPreflight(false, "cursor model list was empty, so the model was not started");
        }
        if (!start.SignatureOk)
        {
            return new SeatPreflight(false, "cursor executable failed the signature gate, so the model was not started");
        }
        if (!start.SkillDagReachable)
        {
            return new SeatPreflight(false, "skill-dag MCP was down, so the cursor prompt was not built");
        }
        return new SeatPreflight(true, "");
    }
}

public sealed record SeatPreflight(bool Ok, string Sentence);
