using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Shopwire;
[Export(typeof(IJeevesCommand))]

public sealed class ShopwireCommand : IJeevesCommand
{
    public string Name => "shopwire";
    public string Description => "Shop channel bored, ACK, DONE, NACK, and GIVEUP.";
    public string Syntax => "!bored\nACK <FR|MRB|UAT|FIX> <owner/name>#<N>\nDONE FR <owner/name>#<N> <url>\nDONE MRB <owner/name>#<N> PASS|FAIL <url>\nDONE UAT <owner/name>#<N> PASS|FAIL\nNACK <FR|MRB|UAT|FIX> <owner/name>#<N>\nGIVEUP <FR|MRB|UAT|FIX> <owner/name>#<N>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (request.IsPm) return Array.Empty<string>();
        var text = request.Text.Trim();
        var seat = new SeatView(request.Nick, request.Machine, "idle", true, false, request.Account);
        if (text.Equals("!bored", StringComparison.OrdinalIgnoreCase))
        {
            var offer = api.Queue.OfferBored(seat);
            if (!offer.Sent || offer.Row is null) return new[] { request.Nick + ": nothing queued" };
            var task = offer.Row.Kind.ToUpperInvariant();
            var path = task is "MRB" or "FIX" ? "pull" : "issues";
            var url = "https://github.com/" + offer.Row.Repo + "/" + path + "/" + offer.Row.Number;
            return new[] { request.Nick + ": " + task + " " + offer.Row.Repo + "#" + offer.Row.Number + " " + url };
        }
        var bits = text.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length < 3) return Array.Empty<string>();
        var verb = bits[0].ToUpperInvariant();
        if (verb is not ("ACK" or "DONE" or "NACK" or "GIVEUP")) return Array.Empty<string>();
        var kind = bits[1].ToUpperInvariant();
        var id = bits.FirstOrDefault(b => b.Contains('#')) ?? "";
        if (!id.Contains('/')) return Array.Empty<string>();
        var hash = id.LastIndexOf('#');
        var repo = id[..hash];
        var number = int.Parse(id[(hash + 1)..]);
        if (verb == "ACK")
        {
            api.Queue.Accept(seat, kind, repo, number);
            return Array.Empty<string>();
        }
        api.Queue.Finish(seat, verb, kind, repo, number, text);
        return Array.Empty<string>();
    }
}
