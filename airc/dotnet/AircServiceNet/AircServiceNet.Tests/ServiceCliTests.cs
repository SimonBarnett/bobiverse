namespace Bobiverse.AircServiceNet.Tests;

public sealed class ServiceCliTests
{
    [Fact]
    public void Default_service_name_is_AircNet()
    {
        Assert.Equal("AircNet", ServiceCli.DefaultServiceName);
        Assert.True(ServiceCli.IsValidServiceName(ServiceCli.DefaultServiceName));
    }

    [Theory]
    [InlineData("AircNetCi_ab")]
    [InlineData("a.b-c_1")]
    public void Valid_service_names_accepted(string name)
    {
        Assert.True(ServiceCli.IsValidServiceName(name));
    }

    [Theory]
    [InlineData("")]
    [InlineData(" ")]
    [InlineData("a/b")]
    [InlineData(@"a\b")]
    [InlineData("name with space")]
    [InlineData("a\u0001b")]
    public void Invalid_service_names_rejected(string name)
    {
        Assert.False(ServiceCli.IsValidServiceName(name));
    }

    [Fact]
    public void Long_name_rejected()
    {
        var name = new string('x', 65);
        Assert.False(ServiceCli.IsValidServiceName(name));
    }

    [Fact]
    public void Unknown_switch_fails_parse()
    {
        var ok = ServiceCli.TryParse(["--nope"], out _, out var err);
        Assert.False(ok);
        Assert.Contains("unknown", err);
    }

    [Fact]
    public void Service_switch_parses_optional_name()
    {
        var ok = ServiceCli.TryParse(
            ["--service", "--service-name", "AircNetCi_x"],
            out var cli,
            out var err);
        Assert.True(ok, err);
        Assert.True(cli.Service);
        Assert.Equal("AircNetCi_x", cli.ServiceName);
    }

    [Fact]
    public void Service_rejects_invalid_name()
    {
        var ok = ServiceCli.TryParse(
            ["--service", "--service-name", "bad name"],
            out _,
            out var err);
        Assert.False(ok);
        Assert.Contains("invalid", err);
    }
}