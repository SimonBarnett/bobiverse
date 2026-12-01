using Bobiverse.AircServiceNet.Irc;

namespace Bobiverse.AircServiceNet.Tests;

public sealed class NamesNumericChannelTests
{
    [Fact]
    public void Numeric_366_uses_second_arg_as_channel()
    {
        var msg = IrcMessage.Parse(":ergo 366 flamingo_console #wonderland :End of /NAMES list");
        var chan = IrcSession.NamesNumericChannel(msg);
        Assert.Equal("#wonderland", chan);
        Assert.NotEqual("flamingo_console", chan);
    }

    [Fact]
    public void Numeric_353_uses_third_arg_when_second_is_equals()
    {
        var msg = IrcMessage.Parse(":ergo 353 flamingo_console = #wonderland :flamingo_console");
        var chan = IrcSession.NamesNumericChannel(msg);
        Assert.Equal("#wonderland", chan);
    }
}