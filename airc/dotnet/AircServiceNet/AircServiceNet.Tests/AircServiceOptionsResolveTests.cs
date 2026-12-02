namespace Bobiverse.AircServiceNet.Tests;

public class AircServiceOptionsResolveTests
{
    [Fact]
    public void Fr11631_ServiceModeWithoutLogFileDefaultsFleetConsoleLog()
    {
        var args = new[]
        {
            @"C:\ai\airc\airc\airc-service-net.exe",
            "--service",
            "--service-name",
            "Airc",
        };
        var options = AircServiceOptions.Resolve(args);
        Assert.NotNull(options.LogFile);
        Assert.EndsWith(@"logs\airc-console.log", options.LogFile!, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void ExplicitLogFileOverridesServiceDefault()
    {
        var args = new[]
        {
            "airc-service-net.exe",
            "--service",
            "--log-file",
            @"D:\tmp\custom.log",
        };
        var options = AircServiceOptions.Resolve(args);
        Assert.Equal(@"D:\tmp\custom.log", options.LogFile);
    }
}