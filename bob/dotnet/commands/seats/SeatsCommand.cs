using System.ComponentModel.Composition;
using System.Globalization;
using BobEar.Contracts;

namespace BobEar.Command.Seats;

[Export(typeof(IEarCommand))]
[ExportMetadata("CommandName", "seats")]
[ExportMetadata("Syntax", "!seats | !seats <type> ON | !seats <type> OFF | !seats <type> <n>")]
[ExportMetadata("Help", "Only the ear's own shop channel. Silent in a private message and in every other channel. Bare lists the cursor pool and the copilot pool, one type per line. Copilot shows tokens left and that count as a percent of max_recorded_usage. The unlimited flag is not a token balance. ON restores the last positive target (cursor defaults to 2, others to 1). OFF and 0 set that type to 0 and drain the highest suffix first. A seat on a task stays until that task finishes, then the seat stops. An idle seat stops at once. n sets the max. Only a nick with ops in that shop may run it. A missing type or an old line gets usage and no store write.")]
public sealed class SeatsCommand : IEarCommand
{
    public const string Usage = "usage: !seats | !seats <type> ON | !seats <type> OFF | !seats <type> <n>";

    public IReadOnlyList<string> Execute(IEarHost host, EarRequest request)
    {
        if (request.IsPm || !EarChannels.IsShop(request.Channel, request.Machine))
        {
            return Array.Empty<string>();
        }
        var text = (request.Text ?? "").Trim();
        if (IsOldLine(text))
        {
            return new[] { Usage };
        }
        var parts = text.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length == 0 || !parts[0].Equals("!seats", StringComparison.OrdinalIgnoreCase))
        {
            return new[] { Usage };
        }
        if (!request.OpOrHalfOp)
        {
            return new[] { "NACK seats: not op" };
        }
        if (string.IsNullOrWhiteSpace(request.Machine))
        {
            return new[] { "NACK seats: this ear has no machine id" };
        }
        var loaded = host.LoadedSeatTypeNames();
        if (parts.Length == 1)
        {
            var order = new List<string> { "cursor", "copilot" };
            foreach (var name in loaded)
            {
                if (!order.Contains(name, StringComparer.OrdinalIgnoreCase))
                {
                    order.Add(name);
                }
            }
            return order.Select(type => Status(host, type)).ToArray();
        }
        var type = parts[1].ToLowerInvariant();
        if (!loaded.Contains(type, StringComparer.OrdinalIgnoreCase))
        {
            return new[] { Usage + " loaded: " + string.Join(", ", loaded) };
        }
        if (parts.Length == 2)
        {
            return new[] { Status(host, type) };
        }
        if (parts.Length != 3)
        {
            return new[] { Usage };
        }
        if (!TryTarget(host, type, parts[2], out var target))
        {
            return new[] { Usage };
        }
        return new[] { Apply(host, type, target) };
    }

    public static bool IsOldLine(string text)
    {
        var parts = text.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (parts.Length == 0)
        {
            return false;
        }
        var verb = parts[0].ToLowerInvariant();
        if (verb is "!copilot" or "!startworker" or "!recycleseat")
        {
            return true;
        }
        if (!verb.Equals("!seats"))
        {
            return false;
        }
        if (parts.Length == 2 && parts[1].Equals("ON", StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }
        if (parts.Length == 2 && parts[1].Equals("OFF", StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }
        return parts.Length == 2 && int.TryParse(parts[1], out _);
    }

    static bool TryTarget(IEarHost host, string type, string raw, out int target)
    {
        target = 0;
        if (raw.Equals("OFF", StringComparison.OrdinalIgnoreCase))
        {
            return true;
        }
        if (raw.Equals("ON", StringComparison.OrdinalIgnoreCase))
        {
            var last = host.LastPositive(type);
            if (last is > 0)
            {
                target = last.Value;
                return true;
            }
            var stored = host.StoredTarget(type);
            if (stored is > 0)
            {
                target = stored.Value;
                return true;
            }
            target = type == "cursor" ? 2 : 1;
            return true;
        }
        return int.TryParse(raw, NumberStyles.None, CultureInfo.InvariantCulture, out target) && target >= 0;
    }

    static string Apply(IEarHost host, string type, int target)
    {
        var live = host.LiveNicks(type).Where(nick => NickIndex(nick, type) is not null).ToList();
        var draining = new List<string>();
        if (live.Count > target)
        {
            draining = live
                .OrderByDescending(nick => NickIndex(nick, type) ?? 0)
                .Take(live.Count - target)
                .ToList();
            host.Drain(draining);
        }
        host.WriteTarget(type, target);
        if (target > 0)
        {
            host.NotePositive(type, target);
        }
        var spawning = target > live.Count - draining.Count
            ? host.SpawnUpTo(type, target).ToList()
            : new List<string>();
        if (!type.Equals("cursor", StringComparison.OrdinalIgnoreCase))
        {
            return "ACK seats " + type + " max " + target;
        }
        if (draining.Count > 0)
        {
            return "ACK seats " + type + " max " + target + " draining " + string.Join(",", draining);
        }
        if (spawning.Count > 0)
        {
            return "ACK seats " + type + " max " + target + " spawning " + string.Join(",", spawning);
        }
        return "ACK seats " + type + " max " + target + " " + host.Running(type) + "/" + target;
    }

    public static int? NickIndex(string nick, string type)
    {
        var mark = "-" + type;
        var at = nick.LastIndexOf(mark, StringComparison.OrdinalIgnoreCase);
        if (at < 0)
        {
            return null;
        }
        var suffix = nick[(at + mark.Length)..];
        return int.TryParse(suffix, out var n) ? n : null;
    }

    static string Status(IEarHost host, string type)
    {
        var running = host.Running(type);
        var stored = host.StoredTarget(type);
        var seats = stored is null ? "seats " + running : "seats " + running + "/" + stored.Value;
        if (type == "cursor")
        {
            var pct = host.CursorPoolPercent();
            var pool = pct is null ? "unknown" : pct.Value + "% left";
            return "cursor pool " + pool + " " + seats;
        }
        if (!type.Equals("copilot", StringComparison.OrdinalIgnoreCase))
        {
            return type + " pool unknown " + seats;
        }
        var word = host.CopilotPoolWord();
        if (string.IsNullOrWhiteSpace(word))
        {
            word = "unknown";
        }
        return "copilot pool " + word + " " + seats;
    }
}
