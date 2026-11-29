namespace Bobiverse.WorkerNet.Tests;

public sealed class AgentSelectorTests
{
    [Fact]
    public void Selects_grok_when_available()
    {
        var dec = AgentSelector.SelectAutomatic(
            new FuelReading { GrokPct = 20, GrokState = "available" },
            grokInstalled: true,
            cursorInstalled: true,
            opencodeInstalled: true);
        Assert.Equal("grok", dec.Kind);
    }

    [Fact]
    public void Falls_back_to_cursor_then_opencode()
    {
        var exhaustedGrok = new FuelReading { GrokPct = 0, GrokState = "exhausted", CursorHigh = 5, OpencodeFree = 3 };
        var cur = AgentSelector.SelectAutomatic(exhaustedGrok, true, true, true);
        Assert.Equal("cursor", cur.Kind);

        var noCursor = new FuelReading { GrokPct = 0, GrokState = "exhausted", OpencodeFree = 3 };
        var op = AgentSelector.SelectAutomatic(noCursor, true, true, true);
        Assert.Equal("opencode", op.Kind);
    }

    [Fact]
    public void Dialog_when_all_exhausted_and_grok_installed()
    {
        var empty = new FuelReading { GrokPct = 0, GrokState = "exhausted" };
        var dec = AgentSelector.SelectAutomatic(empty, grokInstalled: true, cursorInstalled: true, opencodeInstalled: true);
        Assert.Equal("dialog", dec.Kind);
    }
}