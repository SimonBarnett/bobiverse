namespace BobEar.Host.Checks;

public static class WireChecks
{
    public static int Run(string[] args)
    {
        Console.WriteLine(SeatWire.IsBareHttpShopPayload("408") ? "bare408=yes" : "bare408=no");
        Console.WriteLine(SeatWire.IsBareHttpShopPayload("provider-http-408") ? "provider408=yes" : "provider408=no");
        Console.WriteLine(SeatWire.IsBareHttpShopPayload("HTTP 408") ? "http408=yes" : "http408=no");
        Console.WriteLine(SeatWire.IsBareHttpShopPayload("ACK FR SimonBarnett/bobiverse#13600") ? "ack=yes" : "ack=no");
        Console.WriteLine(
            SeatWire.IsBareHttpShopPayload("DONE FR SimonBarnett/bobiverse#1 https://github.com/SimonBarnett/bobiverse/pull/1")
                ? "done=yes"
                : "done=no");
        var session = File.ReadAllText(HostChecks.FindSource("SeatSession.cs"));
        Console.WriteLine(session.Contains("IsBareHttpShopPayload", StringComparison.Ordinal) ? "relay-guard=yes" : "relay-guard=no");
        Console.WriteLine(session.Contains("relay-skip bare-http", StringComparison.Ordinal) ? "relay-log=yes" : "relay-log=no");
        var wire = File.ReadAllText(HostChecks.FindSource("SeatWire.cs"));
        Console.WriteLine(wire.Contains("IsBareHttpShopPayload(line)", StringComparison.Ordinal) ? "failure-skip=yes" : "failure-skip=no");
        return 0;
    }
}