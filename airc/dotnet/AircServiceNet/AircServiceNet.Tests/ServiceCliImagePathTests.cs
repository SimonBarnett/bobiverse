namespace Bobiverse.AircServiceNet.Tests;

public sealed class ServiceCliImagePathTests
{
    [Fact]
    public void Service_with_imagepath_irc_switches_parses()
    {
        var args = new[]
        {
            "--service",
            "--home",
            @"C:\ai\airc",
            "--machine",
            "marchhare",
            "--password-file",
            @"C:\ai\airc\home\password.json",
            "--shop-mode",
            "shop",
            "--sasl",
        };
        var ok = ServiceCli.TryParse(args, out var cli, out var err);
        Assert.True(ok, err);
        Assert.True(cli.Service);
        Assert.Equal(ServiceCli.DefaultServiceName, cli.ServiceName);
    }

    [Theory]
    [InlineData("--home")]
    [InlineData("--machine")]
    [InlineData("--password-file")]
    [InlineData("--shop-mode")]
    [InlineData("--sasl")]
    [InlineData("--no-sasl")]
    [InlineData("--host")]
    [InlineData("--port")]
    [InlineData("--log-file")]
    public void ImagePath_irc_switch_is_recognized(string flag)
    {
        Assert.True(ServiceCli.IsImagePathIrcSwitch(flag));
    }

    [Fact]
    public void Main_cli_switch_is_not_imagepath_irc_switch()
    {
        Assert.False(ServiceCli.IsImagePathIrcSwitch("--service"));
        Assert.False(ServiceCli.IsImagePathIrcSwitch("--help"));
    }

    [Fact]
    public void Unknown_switch_after_imagepath_still_fails_closed()
    {
        var args = new[] { "--service", "--home", @"C:\ai\airc", "--bogus" };
        var ok = ServiceCli.TryParse(args, out _, out var err);
        Assert.False(ok);
        Assert.Contains("bogus", err, StringComparison.OrdinalIgnoreCase);
    }
}