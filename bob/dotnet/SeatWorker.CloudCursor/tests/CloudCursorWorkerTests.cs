using Bobiverse.SeatWorker.CloudCursor;
using Bobiverse.SeatWorker.Contracts;

namespace SeatWorker.CloudCursor.Tests;

public class CloudCursorWorkerTests
{
    [Fact]
    public void ReadApiKey_from_config_file()
    {
        string root = Path.Combine(Path.GetTempPath(), "sw-" + Guid.NewGuid().ToString("n"));
        Directory.CreateDirectory(Path.Combine(root, "config"));
        File.WriteAllText(Path.Combine(root, "config", "cursor.api.key"), "  key-line\n");
        try
        {
            Assert.Equal("key-line", CloudCursorWorker.ReadApiKey(root));
        }
        finally
        {
            Directory.Delete(root, true);
        }
    }

    [Fact]
    public void Run_returns_no_cloud_key_when_missing()
    {
        string root = Path.Combine(Path.GetTempPath(), "sw-" + Guid.NewGuid().ToString("n"));
        string seat = Path.Combine(root, "seat");
        string cfg = Path.Combine(seat, "job.json");
        Directory.CreateDirectory(seat);
        File.WriteAllText(cfg, "{}");
        var worker = new CloudCursorWorker();
        int code = worker.Run(new SeatWorkerContext
        {
            InstallRoot = root,
            SeatDir = seat,
            JobConfigPath = cfg,
        });
        Assert.Equal(CloudCursorWorker.ExitNoCloudKey, code);
        Directory.Delete(root, true);
    }

    [Fact]
    public void AgentIdFromLaunch_reads_nested_agent()
    {
        string raw = """{"agent":{"id":"ag_123","status":"RUNNING"}}""";
        Assert.Equal("ag_123", CloudCursorWorker.AgentIdFromLaunch(raw));
    }
}