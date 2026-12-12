namespace Bobiverse.SeatWorker.Contracts;

public interface ISeatWorkerMetadata
{
    string WorkerKind { get; }
}

public interface ISeatWorker
{
    /// <summary>0 success, 2 no_cloud_key, 4 api failure.</summary>
    int Run(SeatWorkerContext context);
}

public sealed class SeatWorkerContext
{
    public required string InstallRoot { get; init; }
    public required string SeatDir { get; init; }
    public required string JobConfigPath { get; init; }
    public TextWriter Out { get; init; } = Console.Out;
    public TextWriter Err { get; init; } = Console.Error;
}