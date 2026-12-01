using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>Strip bobtalk / Heard: wrappers before verb routing (FR #2570).</summary>
public static partial class ConsoleOperatorText
{
    [GeneratedRegex(@"(?i)Heard:\s*(.+)$", RegexOptions.Compiled)]
    private static partial Regex HeardPayload();

    public static string Sanitize(string? text)
    {
        var raw = (text ?? "").Trim();
        if (string.IsNullOrEmpty(raw))
        {
            return raw;
        }

        var heard = HeardPayload().Match(raw);
        if (heard.Success)
        {
            return (heard.Groups[1].Value ?? "").Trim();
        }

        if (raw.StartsWith('@') && raw.Length > 1 && raw[1] is not ('(' or '\'' or '"'))
        {
            return "";
        }

        return raw;
    }
}