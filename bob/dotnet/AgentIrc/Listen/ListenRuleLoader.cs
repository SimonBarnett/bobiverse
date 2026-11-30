using System.Text;

namespace Bobiverse.AgentIrc.Listen;

/// <summary>Loads listen.txt rules (UTF-8, BOM stripped, # comments).</summary>
public static class ListenRuleLoader
{
    public static ListenLoadResult ParseText(string? text)
    {
        var rules = new List<ListenRule>();
        if (string.IsNullOrEmpty(text))
        {
            return new ListenLoadResult { Rules = rules };
        }

        var lineNo = 0;
        foreach (var raw in text.Replace("\r\n", "\n", StringComparison.Ordinal).Split('\n'))
        {
            lineNo++;
            var line = raw.Trim();
            if (line.Length == 0)
            {
                continue;
            }

            var i = 0;
            while (i < line.Length && char.IsWhiteSpace(line[i]))
            {
                i++;
            }

            if (i < line.Length && line[i] == '#')
            {
                continue;
            }

            rules.Add(new ListenRule(lineNo, line));
        }

        return new ListenLoadResult { Rules = rules };
    }

    public static ListenLoadResult LoadFromFile(string? path)
    {
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
        {
            return new ListenLoadResult
            {
                Diagnostics = new[] { $"listen file missing: {path ?? "(null)"}" },
            };
        }

        var bytes = File.ReadAllBytes(path);
        if (bytes.Length >= 3 && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF)
        {
            bytes = bytes.AsSpan(3).ToArray();
        }

        var text = Encoding.UTF8.GetString(bytes);
        return ParseText(text);
    }
}