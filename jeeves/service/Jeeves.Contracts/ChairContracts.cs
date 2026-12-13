namespace Jeeves.Contracts;

public sealed record CommandRequest(
    string Nick,
    string Account,
    string Text,
    string Channel,
    bool IsPm,
    string Machine);

public interface IJeevesCommand
{
    string Name { get; }
    string Description { get; }
    string Syntax { get; }
    IReadOnlyList<string> Execute(IHostApi api, CommandRequest request);
}

public sealed record JobRow(
    string Repo,
    string Kind,
    int Number,
    string Title,
    string State,
    string OfferedTo,
    string RequireMachine,
    bool OperatorPin,
    bool HardPin,
    bool NeedsHuman,
    string GiveupSeats,
    bool DependsOpen,
    bool DigestHeld,
    string Author,
    int Priority,
    bool PriorityCustomer,
    int OpenIssues,
    int OpenPrs,
    IReadOnlyList<string> Labels);

public sealed record SeatView(
    string Nick,
    string Machine,
    string State,
    bool InShop,
    bool OutOfFuel,
    string Account);

public sealed record AssignMark(string Repo, string Kind, int Number, string Assigner);

public sealed record OfferDecision(bool Sent, string Reason, JobRow? Row);

public interface IQueueEngine
{
    OfferDecision OfferBored(SeatView seat);
    string Accept(SeatView seat, string kind, string repo, int number);
    string Finish(SeatView seat, string verb, string kind, string repo, int number, string detail);
    void SetShopMember(string nick, bool present);
    void NoteWorkerList(string nick);
    bool Joined { get; set; }
    AssignMark? Pending { get; }
    string TryAssign(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate);
    string TryAssignTo(string assigner, string repo, string kind, int number, Func<JobRow, string?> gate, string target)
        => TryAssign(assigner, repo, kind, number, gate);
    IReadOnlyList<JobRow> Rows { get; }
    void Upsert(JobRow row);
    int ClearGiveup(string repo, int number, string? seat);
    string Pin(string repo, int number, string machine);
    string Unpin(string repo, int number);
    void Ignore(string repo);
    void Unignore(string repo);
    IReadOnlyList<string> Ignored { get; }
    int PurgeIgnored();
    bool Strict { get; set; }
    bool BuildJeevesLock { get; set; }
    void AddFocus(string repo, int? number, int rank);
    void RemoveFocus(string repo, int? number);
    void ClearFocus();
    IReadOnlyList<string> FocusLines();
    IReadOnlyList<JobRow> List(string? repo, string? kind);
    (int Unaccepted, int Accepted, int Busy) Counts();
    IReadOnlyList<string> StuckLines(DateTime utc);
}

public interface IAuthEngine
{
    string Classify(string nick, string account);
    bool May(string command, string nick, string account);
    string DeniedLine(string command);
    bool RegisterAllowed(bool opOrHalfop);
}

public interface IResyncEngine
{
    (int Unaccepted, int Accepted, int Purged) Run();
}

public interface IWebhookEngine
{
    void Store(string repo, string payload, DateTime utc);
    void Gap(string repo, string detail);
    IReadOnlyList<(string Repo, int AgeSeconds)> Ages(DateTime utc);
}

public interface IRosterEngine
{
    string Refresh();
    int Replan(string? channel);
    string Register(string target);
    string Unregister(string target, bool confirm, bool dryRun, DateTime utc);
    bool IsOpped(string channel);
    void OnNames(string channel, IReadOnlyList<string> prefixedNicks, bool includesSelf);
    void OnMode(string channel, string mode, string nick);
    IReadOnlyList<string> Sent { get; }
    int MachineCount { get; }
    string MachineIds { get; }
    int? SecondsSinceRefresh(DateTime utc);
}

public interface IHostApi
{
    string Version { get; }
    int UptimeSeconds { get; }
    void Log(string line);
    void Intake(string signature, string body);
    void Announce(string line);
    IReadOnlyList<IJeevesCommand> Commands { get; }
    IQueueEngine Queue { get; }
    IAuthEngine Auth { get; }
    IResyncEngine Resync { get; }
    IWebhookEngine Webhooks { get; }
    IRosterEngine Roster { get; }
    string ChairNick { get; }
    string CatalogPath { get; }
    DateTime Utc { get; }
}
