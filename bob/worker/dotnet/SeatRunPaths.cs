// FR #9805: canonical seat run-dir paths (parity with Python outbox_path_for_run).
namespace Bobiverse.WorkerNet;

internal static class SeatRunPaths
{
    /// <summary>Assigned seat outbox under the worker run directory (never the ear home outbox).</summary>
    internal static string OutboxFilePath(string runDir) =>
        Path.Combine(runDir, "outbox.txt");

    internal static string DefaultStateRoot()
    {
        var local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        return Path.Combine(string.IsNullOrWhiteSpace(local) ? Path.GetTempPath() : local, "Bobiverse", "worker");
    }

    /// <summary>Shape: run/{mode}-{machine}-{pid}-{guid8} (parity with Python _new_run_dir).</summary>
    internal static string NewRunDir(string machine, string mode, int pid)
    {
        var slug = string.IsNullOrWhiteSpace(machine) ? "unknown" : machine.Trim().ToLowerInvariant();
        var m = string.IsNullOrWhiteSpace(mode) ? "agent" : mode.Trim().ToLowerInvariant();
        var tail = Guid.NewGuid().ToString("N")[..8];
        return Path.Combine(DefaultStateRoot(), "run", $"{m}-{slug}-{pid}-{tail}");
    }
}