namespace BobEar.Contracts;

public interface IIrcSession
{
    string Nick { get; }
    void Join(string channel);
    void PrivMsg(string target, string text);
    void Notice(string target, string text);
    void SetNick(string nick);
    void Disconnect();
}

public interface ICommandMetadata
{
    string CommandName { get; }
    string Syntax { get; }
    string Help { get; }
}

public interface IEarCommand
{
    IReadOnlyList<string> Execute(IEarHost host, EarRequest request);
}

public sealed record EarRequest(
    string Nick,
    string Account,
    string Text,
    string Channel,
    bool IsPm,
    string Machine,
    bool OpOrHalfOp);

public interface ISeatMetadata
{
    string SeatType { get; }
    string Syntax { get; }
    string Help { get; }
}

public interface ISeatType
{
    int GetTarget(IEarHost host);
    void SetTarget(IEarHost host, int target);
    IReadOnlyList<string> LiveNicks(IEarHost host);
    void OnFuelEmpty(IEarHost host);
}

public sealed record ExportText(string Name, string Syntax, string Help);

public sealed record SeatAdjust(
    int Target,
    int Running,
    IReadOnlyList<string> Draining,
    IReadOnlyList<string> Spawning);

public interface IEarHost
{
    string Machine { get; }
    string InstallRoot { get; }
    string Home { get; }
    int? StoredTarget(string seatType);
    void WriteTarget(string seatType, int target);
    int? LastPositive(string seatType);
    void NotePositive(string seatType, int target);
    int Running(string seatType);
    IReadOnlyList<string> LiveNicks(string seatType);
    void Drain(IReadOnlyList<string> nicksHighestFirst);
    IReadOnlyList<string> SpawnUpTo(string seatType, int target);
    int? CursorPoolPercent();
    string CopilotPoolWord();
    IReadOnlyList<string> LoadedSeatTypeNames();
    IReadOnlyList<ExportText> CommandExports();
    IReadOnlyList<ExportText> SeatExports();
}

public static class EarChannels
{
    public static bool IsShop(string? channel, string? machine)
    {
        if (string.IsNullOrWhiteSpace(machine) || string.IsNullOrWhiteSpace(channel))
        {
            return false;
        }
        var chan = channel.Trim().TrimStart('#');
        return string.Equals(chan, machine.Trim(), StringComparison.OrdinalIgnoreCase);
    }
}
