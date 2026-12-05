using System.ComponentModel.Composition;
using BobEar.Contracts;

namespace BobEar.Command.Help;

[Export(typeof(IEarCommand))]
[ExportMetadata("CommandName", "help")]
[ExportMetadata("Syntax", "!help | !help <command>")]
[ExportMetadata("Help", "Only the ear's own shop channel. Silent in a private message and in every other channel. Lists each loaded command and seat type from its Syntax export. A name shows that part's Syntax and Help.")]
public sealed class HelpCommand : IEarCommand
{
    public const string Usage = "usage: !help | !help <command>";

    public IReadOnlyList<string> Execute(IEarHost host, EarRequest request)
    {
        if (request.IsPm || !EarChannels.IsShop(request.Channel, request.Machine))
        {
            return Array.Empty<string>();
        }
        var commands = host.CommandExports().Where(row => row.Syntax.Length > 0 && row.Help.Length > 0).ToList();
        var seats = host.SeatExports().Where(row => row.Syntax.Length > 0 && row.Help.Length > 0).ToList();
        var parts = (request.Text ?? "").Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length == 0 || !parts[0].Equals("!help", StringComparison.OrdinalIgnoreCase))
        {
            return new[] { Usage };
        }
        if (parts.Length == 1)
        {
            var lines = commands.Select(row => "!" + row.Name + " " + row.Syntax).ToList();
            lines.AddRange(seats.Select(row => row.Name + " " + row.Syntax));
            return lines;
        }
        if (parts.Length != 2)
        {
            return new[] { Usage + " " + Names(commands, seats) };
        }
        var want = parts[1].TrimStart('!').ToLowerInvariant();
        var hit = commands.FirstOrDefault(row => row.Name.Equals(want, StringComparison.OrdinalIgnoreCase))
            ?? seats.FirstOrDefault(row => row.Name.Equals(want, StringComparison.OrdinalIgnoreCase));
        if (hit == null)
        {
            return new[] { Usage + " " + Names(commands, seats) };
        }
        return new[] { hit.Syntax, hit.Help };
    }

    static string Names(IEnumerable<ExportText> commands, IEnumerable<ExportText> seats)
    {
        var names = commands.Select(row => "!" + row.Name).Concat(seats.Select(row => row.Name));
        return string.Join(" ", names);
    }
}
