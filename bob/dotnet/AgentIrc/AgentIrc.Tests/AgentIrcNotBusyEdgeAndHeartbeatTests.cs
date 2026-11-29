using Bobiverse.AgentIrc;
using Microsoft.Extensions.Time.Testing;

namespace Bobiverse.AgentIrc.Tests;

public sealed class AgentIrcNotBusyEdgeAndHeartbeatTests
{
    [Fact]
    [Trait("Fr", "9976")]
    public void BusyToNotBusy_FiresNotBusyImmediately()
    {
        var time = new FakeTimeProvider();
        var tracker = new AgentIrcCliBusyTracker(timeProvider: time);
        var count = 0;
        tracker.NotBusy += () => count++;

        tracker.ProcessStreamLine("status=busy");
        tracker.ProcessStreamLine("status=idle");

        Assert.Equal(1, count);
        Assert.False(tracker.IsBusy);
    }

    [Fact]
    [Trait("Fr", "9976")]
    public void StayNotBusy_Advances60s_FiresHeartbeat()
    {
        var time = new FakeTimeProvider();
        var tracker = new AgentIrcCliBusyTracker(timeProvider: time);
        var count = 0;
        tracker.NotBusy += () => count++;

        tracker.ProcessStreamLine("status=idle");
        Assert.Equal(1, count);

        time.Advance(TimeSpan.FromSeconds(59));
        Assert.Equal(1, count);

        time.Advance(TimeSpan.FromSeconds(1));
        Assert.Equal(2, count);

        time.Advance(TimeSpan.FromMinutes(1));
        Assert.Equal(3, count);
    }

    [Fact]
    [Trait("Fr", "9976")]
    public void ReenterBusyBefore60s_CancelsHeartbeat_LeaveBusyAgain_FiresEdge()
    {
        var time = new FakeTimeProvider();
        var tracker = new AgentIrcCliBusyTracker(timeProvider: time);
        var count = 0;
        tracker.NotBusy += () => count++;

        tracker.ProcessStreamLine("not-busy: ok");
        Assert.Equal(1, count);

        time.Advance(TimeSpan.FromSeconds(30));
        tracker.ProcessStreamLine("busy: working");
        Assert.True(tracker.IsBusy);

        time.Advance(TimeSpan.FromMinutes(2));
        Assert.Equal(1, count);

        tracker.ProcessStreamLine("status=not-busy");
        Assert.Equal(2, count);
    }

    [Fact]
    [Trait("Fr", "9976")]
    public void CustomMarkers_Respected()
    {
        var markers = new AgentIrcBusyMarkers
        {
            Busy = new List<string> { "<<BUSY>>" },
            NotBusy = new List<string> { "<<IDLE>>" },
        };
        var tracker = new AgentIrcCliBusyTracker(markers);
        var count = 0;
        tracker.NotBusy += () => count++;

        tracker.ProcessStreamLine("noise");
        tracker.ProcessStreamLine("<<BUSY>>");
        tracker.ProcessStreamLine("<<IDLE>>");

        Assert.Equal(1, count);
    }
}