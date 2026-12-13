namespace BobEar.Host;

public static class OutboxPump
{
    public sealed record Result(int Sent, int Dropped, int Held);

    public static Result Drain(
        string outboxPath,
        string posPath,
        Action<string, string> send,
        OutboxDrainOptions? options = null,
        int maxPayload = EarBehavior.MaxPayload)
    {
        var text = File.Exists(outboxPath) ? File.ReadAllText(outboxPath) : "";
        var offset = 0;
        if (File.Exists(posPath) && int.TryParse(File.ReadAllText(posPath).Trim(), out var parsed))
        {
            offset = Math.Clamp(parsed, 0, text.Length);
        }
        var rest = text[offset..];
        var lastNl = rest.LastIndexOf('\n');
        if (lastNl < 0)
        {
            return new Result(0, 0, rest.Length);
        }
        var block = rest[..(lastNl + 1)];
        var sent = 0;
        var dropped = 0;
        foreach (var raw in block.Split('\n'))
        {
            var line = raw.TrimEnd('\r');
            if (line.Length == 0)
            {
                continue;
            }
            if (!TryPrivMsg(line, out var target, out var body))
            {
                if (EarBehavior.ShopOpAllowed(line, MachineFrom(line)))
                {
                    send("", line);
                    sent++;
                }
                continue;
            }
            if (EarBehavior.DropConsoleLine(target, body, maxPayload))
            {
                dropped++;
                if (options != null)
                {
                    AircReplies.NoteOverlongConsoleDrop(options.Home, options.EarNick, target, body, maxPayload);
                }
                continue;
            }
            send(target, body);
            sent++;
        }
        Directory.CreateDirectory(Path.GetDirectoryName(posPath)!);
        File.WriteAllText(posPath, (offset + block.Length).ToString());
        return new Result(sent, dropped, rest.Length - block.Length);
    }

    public static bool TryPrivMsg(string line, out string target, out string body)
    {
        target = "";
        body = "";
        if (!line.StartsWith("PRIVMSG ", StringComparison.OrdinalIgnoreCase))
        {
            return false;
        }
        var rest = line["PRIVMSG ".Length..];
        var colon = rest.IndexOf(" :", StringComparison.Ordinal);
        if (colon <= 0)
        {
            return false;
        }
        target = rest[..colon].Trim();
        body = rest[(colon + 2)..];
        return target.Length > 0;
    }

    static string MachineFrom(string line)
    {
        foreach (var part in line.Split(' '))
        {
            if (part.StartsWith('#'))
            {
                return part.TrimStart('#');
            }
        }
        return "";
    }
}
