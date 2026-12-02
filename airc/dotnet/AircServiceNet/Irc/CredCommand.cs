using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

internal sealed class CredPersistCommand
{
    public string JobId { get; init; } = "";
    public string Target { get; init; } = "";
    public string Via { get; init; } = "";
    public string Url { get; init; } = "";
    public bool Persist { get; init; }
}

internal sealed class CredSealCommand
{
    public string JobId { get; init; } = "";
    public string Token { get; init; } = "";
    public string Seq { get; init; } = "";
    public string Ct { get; init; } = "";
}

internal static partial class CredCommand
{
    [GeneratedRegex(@"^(?:id=([0-9a-f]{8})\s+)?CRED(?:\s+(.*))?$", RegexOptions.IgnoreCase)]
    private static partial Regex CredLine();

    [GeneratedRegex(@"^(?:id=([0-9a-f]{8})\s+)?CRED-SEAL(?:\s+(.*))?$", RegexOptions.IgnoreCase)]
    private static partial Regex CredSealLine();

    public static bool TryParsePersist(string sanitized, out CredPersistCommand? command)
    {
        command = null;
        var m = CredLine().Match((sanitized ?? "").Trim());
        if (!m.Success)
        {
            return false;
        }

        var qid = (m.Groups[1].Value ?? "").ToLowerInvariant();
        var rest = (m.Groups[2].Value ?? "").Trim();
        var via = "";
        var target = "";
        var url = "";
        var persist = false;
        foreach (var part in rest.Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            if (part.Equals("persist", StringComparison.OrdinalIgnoreCase))
            {
                persist = true;
                continue;
            }

            var eq = part.IndexOf('=');
            if (eq < 1)
            {
                continue;
            }

            var key = part[..eq];
            var val = part[(eq + 1)..];
            if (key.Equals("id", StringComparison.OrdinalIgnoreCase)
                && Regex.IsMatch(val, "^[0-9a-f]{8}$", RegexOptions.IgnoreCase))
            {
                qid = val.ToLowerInvariant();
            }
            else if (key.Equals("via", StringComparison.OrdinalIgnoreCase))
            {
                via = val.ToLowerInvariant();
            }
            else if (key.Equals("target", StringComparison.OrdinalIgnoreCase))
            {
                target = val.Trim();
            }
            else if (key.Equals("url", StringComparison.OrdinalIgnoreCase))
            {
                url = val.Trim();
            }
        }

        command = new CredPersistCommand
        {
            JobId = string.IsNullOrEmpty(qid) ? "" : qid,
            Target = target,
            Via = via,
            Url = url,
            Persist = persist,
        };
        return true;
    }

    public static bool TryParseSeal(string sanitized, out CredSealCommand? command)
    {
        command = null;
        var m = CredSealLine().Match((sanitized ?? "").Trim());
        if (!m.Success)
        {
            return false;
        }

        var qid = (m.Groups[1].Value ?? "").ToLowerInvariant();
        var rest = (m.Groups[2].Value ?? "").Trim();
        var token = "";
        var seq = "";
        var ct = "";
        foreach (var part in rest.Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            var eq = part.IndexOf('=');
            if (eq < 1)
            {
                continue;
            }

            var key = part[..eq];
            var val = part[(eq + 1)..];
            if (key.Equals("id", StringComparison.OrdinalIgnoreCase)
                && Regex.IsMatch(val, "^[0-9a-f]{8}$", RegexOptions.IgnoreCase))
            {
                qid = val.ToLowerInvariant();
            }
            else if (key.Equals("token", StringComparison.OrdinalIgnoreCase))
            {
                token = val.ToLowerInvariant();
            }
            else if (key.Equals("seq", StringComparison.OrdinalIgnoreCase))
            {
                seq = val.Trim();
            }
            else if (key.Equals("ct", StringComparison.OrdinalIgnoreCase))
            {
                ct = val.Trim();
            }
        }

        command = new CredSealCommand
        {
            JobId = qid,
            Token = token,
            Seq = seq,
            Ct = ct,
        };
        return true;
    }
}